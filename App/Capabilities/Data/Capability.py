"""Data 能力：工具唯一的只读数据入口，组合四个适配器。

| 方法 | 上游 | 级别 |
|---|---|---|
| ``todos`` | chaoxing（作业 + 考试） | L1 |
| ``messages`` | chaoxing（收件箱） | L1 |
| ``schedule`` | zx 实时 → SQLite 课表缓存 | L1 |
| ``courses`` | chaoxing（已选课程） | L1 |
| ``news`` | pzhunews 频道 + SQLite 公告归档 | L0 |
| ``calendar`` | 暂无来源 | L0 |

三条规则：

- **只读。** 能力层不发登录、不改上游、不写库。
- **未登录不抛异常。** 返回空集合；课表用 ``Schedule.reason`` 说明原因。
  上游故障（``UpstreamError``）照常抛，让调用方知道「不是没数据，是拿不到」。
- **同一请求 30 秒内复用缓存**（见 ``Cache.TtlCache``），只缓存成功结果。
"""
from __future__ import annotations

import hashlib
import re
from typing import Callable

from Models import Course, Message, News, Schedule, Term, Todo

from Capabilities.Data import DataSources
from Capabilities.Data.Archive import Archive
from Capabilities.Data.Cache import TtlCache
from Capabilities.Data.news import NewsSource
from Kernel.Log import get_logger
from Kernel.exceptions import AppError, AuthRequired

_log = get_logger("capabilities.data")
_SUMMARY_LIMIT = 120


# ── 小工具 ──────────────────────────────────────────────────────────
def _opt_str(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None


def _as_int(value: object) -> int | None:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def _row_id(prefix: str, native: object, title: str, url: object) -> str:
    """条目主键：优先用上游 ID，没有就用标题 + 链接的短哈希，保证稳定。"""
    key = str(native or "").strip()
    if not key:
        key = hashlib.sha1(f"{title}|{url}".encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{key}"


def _summary(text: object) -> str:
    collapsed = " ".join(str(text or "").split())
    return collapsed[:_SUMMARY_LIMIT]


def _stamp_key(text: str) -> str:
    """把各种时间写法压成可比较的数字串（``2026-12-01T09:00`` → ``202612010900``）。

    上游消息时间是 ``YYYY-MM-DD HH:MM``，而调用方传进来的 ``since`` 多半是
    ISO 8601；直接比字符串会在第 11 位（``T`` vs 空格）出错。
    """
    return re.sub(r"\D", "", text or "")[:14]


# ── 行 → 模型 ───────────────────────────────────────────────────────
def _todo_from_work(row: dict, url: str | None) -> Todo:
    title = str(row.get("title") or "")
    return Todo(
        id=_row_id("chaoxing:work", row.get("taskref_id"), title, url),
        title=title,
        course=str(row.get("course") or ""),
        kind="work",
        status=str(row.get("status") or ""),
        deadline=_opt_str(row.get("deadline")),
        url=url,
    )


def _todo_from_exam(row: dict, url: str | None) -> Todo:
    title = str(row.get("title") or "")
    return Todo(
        id=_row_id("chaoxing:exam", row.get("taskref_id"), title, url),
        title=title,
        course=str(row.get("course_name") or ""),
        kind="exam",
        status=str(row.get("status") or ""),
        deadline=_opt_str(row.get("deadline")),
        url=url,
    )


def _desktop_url(links: dict, row: dict, class_key: str, kind: str) -> str | None:
    """待办链接取桌面课程入口（作业 pageHeader=8 / 考试 9），不用手机端 URL。"""
    key = (
        f"{str(row.get('course_id') or '').strip()}:"
        f"{str(row.get(class_key) or '').strip()}"
    )
    return _opt_str((links.get(key) or {}).get(kind))


def _todo_order(todo: Todo) -> tuple:
    """截止时间升序，没有截止时间的排最后。"""
    return (todo.deadline is None, todo.deadline or "", todo.title)


def _message_from_row(row: dict) -> Message:
    title = str(row.get("title") or "")
    url = _opt_str(row.get("url"))
    return Message(
        id=_row_id("chaoxing:msg", row.get("message_id"), title, url),
        title=title,
        sender=str(row.get("sender") or ""),
        sent_at=_opt_str(row.get("sent_at")),
        unread=bool(row.get("unread")),
        summary=_summary(row.get("content")),
        url=url,
    )


def _zx_event(row: dict) -> dict | None:
    """智行事件行 → 课表事件；缺周次/日期/星期视为坏行。"""
    week = _as_int(row.get("week"))
    day_index = _as_int(row.get("day_index"))
    date = str(row.get("date") or "")
    if not week or week <= 0 or day_index is None or not date:
        return None
    return {
        "week": week,
        "day_index": day_index,
        "date": date,
        "time": str(row.get("time") or ""),
        "period": str(row.get("period") or ""),
        "course": str(row.get("title") or ""),
        "room": str(row.get("location") or ""),
    }


def _events(rows: list, week: int | None) -> list[dict]:
    events = [
        event
        for event in (_zx_event(row) for row in rows if isinstance(row, dict))
        if event is not None
    ]
    if week is None:
        return events
    return [event for event in events if event["week"] == week]


def _daily(events: list[dict]) -> list[dict]:
    return sorted(events, key=lambda e: (e["date"], e["time"], e["course"]))


def _weekly(events: list[dict]) -> list[dict]:
    return sorted(events, key=lambda e: (e["week"], e["day_index"], e["time"], e["course"]))


def _latest_semester(semesters: dict) -> dict:
    entries = [entry for entry in semesters.values() if isinstance(entry, dict)]
    if not entries:
        return {}
    return max(entries, key=lambda entry: str(entry.get("updated_at") or ""))


def _matches_week(row: dict, week: int | None) -> bool:
    if week is None:
        return True
    return _as_int(row.get("week")) == week


class Data:
    """``ctx.data`` 的实现：六个只读方法。"""

    def __init__(
        self,
        sources: DataSources | None = None,
        archive: Archive | None = None,
        *,
        cache: TtlCache | None = None,
    ) -> None:
        self._sources = sources if sources is not None else DataSources()
        self._archive = archive if archive is not None else Archive()
        self._news = NewsSource(self._archive)
        self._cache = cache if cache is not None else TtlCache()

    # ── 待办 ──────────────────────────────────────────────────────
    def todos(self, include_done: bool = False) -> list[Todo]:
        """未完成作业与考试，按截止时间升序；``include_done`` 含已完成。L1。"""
        return self._cached(("todos", bool(include_done)), lambda: self._todos(include_done))

    def _todos(self, include_done: bool) -> list[Todo]:
        source = self._sources.xuexitong
        if not source.ready():
            return []
        try:
            works = source.pending_works(include_done=include_done)
            exams = source.pending_exams(include_done=include_done)
            links = source.course_links() if (works or exams) else {}
        except AuthRequired:
            return []
        rows = [
            _todo_from_work(row, _desktop_url(links, row, "clazz_id", "work"))
            for row in works
        ]
        rows += [
            _todo_from_exam(row, _desktop_url(links, row, "class_id", "exam"))
            for row in exams
        ]
        return sorted(rows, key=_todo_order)

    # ── 消息 ──────────────────────────────────────────────────────
    def messages(self, since: str | None = None, limit: int = 50) -> list[Message]:
        """最近消息，新的在前；``since`` 是 ISO 时间下界。L1。"""
        return self._cached(
            ("messages", since or "", int(limit)),
            lambda: self._messages(since, limit),
        )

    def _messages(self, since: str | None, limit: int) -> list[Message]:
        source = self._sources.xuexitong
        limit = max(0, int(limit))
        if limit == 0 or not source.ready():
            return []
        try:
            rows = source.messages(limit=limit)
        except AuthRequired:
            return []
        floor = _stamp_key(since) if since else ""
        messages = []
        for row in rows:
            message = _message_from_row(row)
            if floor and message.sent_at and _stamp_key(message.sent_at) < floor:
                continue
            messages.append(message)
        return messages[:limit]

    # ── 课表 ──────────────────────────────────────────────────────
    def schedule(self, week: int | None = None) -> Schedule:
        """课表：智行实时，失败回退最近一次 SQLite 缓存。``week`` 为空表示整学期。L1。

        永远不抛异常：拿不到数据时返回空课表，原因写在 ``reason``。
        """
        target = _as_int(week)
        return self._cached(("schedule", target), lambda: self._schedule(target))

    def _schedule(self, week: int | None) -> Schedule:
        try:
            overview = self._sources.wecom.term_overview()
        except AppError as exc:
            reason = str(exc)
        except Exception as exc:  # noqa: BLE001 - 实时链路异常不能挡缓存回退
            _log.warning("schedule_live_failed", error_type=type(exc).__name__)
            reason = f"智行课表读取异常：{type(exc).__name__}"
        else:
            return self._schedule_from_overview(overview, week)
        entry = self._archive.schedule()
        if entry is not None:
            return self._schedule_from_cache(entry, week, reason=reason)
        return Schedule(None, None, [], [], reason=reason)

    def _schedule_from_overview(self, overview: dict, week: int | None) -> Schedule:
        rows = overview.get("rows")
        events = _events(rows if isinstance(rows, list) else [], week)
        return Schedule(
            semester=_opt_str(overview.get("semester")),
            week1_monday=_opt_str(overview.get("week1_monday")),
            weekly=_weekly(events),
            daily=_daily(events),
        )

    def _schedule_from_cache(self, entry: dict, week: int | None, *, reason: str) -> Schedule:
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            return Schedule(None, None, [], [], reason=reason)
        semesters = payload.get("semesters")
        if isinstance(semesters, dict) and semesters:
            payload = _latest_semester(semesters)
        semester = _opt_str(payload.get("semester")) or _opt_str(entry.get("semester"))
        week1_monday = _opt_str(payload.get("week1_monday")) or _opt_str(
            entry.get("week1_monday")
        )
        rows = payload.get("rows")
        if isinstance(rows, list):
            events = _events(rows, week)
            return Schedule(
                semester, week1_monday, _weekly(events), _daily(events), reason=reason
            )
        weekly_rows = payload.get("weekly")
        if isinstance(weekly_rows, list):
            events = [
                dict(row)
                for row in weekly_rows
                if isinstance(row, dict) and _matches_week(row, week)
            ]
            return Schedule(semester, week1_monday, events, [], reason=reason)
        return Schedule(semester, week1_monday, [], [], reason=reason)

    # ── 课程 ──────────────────────────────────────────────────────
    def courses(self) -> list[Course]:
        """已选课程；上游只给课程名与教师，其余字段为空。L1。"""
        return self._cached(("courses",), self._courses)

    def _courses(self) -> list[Course]:
        source = self._sources.xuexitong
        if not source.ready():
            return []
        try:
            items = source.courses()
        except AuthRequired:
            return []
        return [
            Course(
                id=f"chaoxing:course:{course.course_id}:{course.class_id}",
                name=str(course.name or ""),
                teacher=_opt_str(course.teacher),
                room=None,
                weekday=None,
                periods=None,
                weeks=None,
            )
            for course in items
        ]

    # ── 公告 ──────────────────────────────────────────────────────
    def news(self, channel: str | None = None, limit: int = 50) -> list[News]:
        """公告列表，按发布时间倒序；未知频道抛 ``ValueError``。L0。"""
        return self._cached(
            ("news", channel or "", int(limit)),
            lambda: self._news.items(channel=channel, limit=limit),
        )

    # ── 校历 ──────────────────────────────────────────────────────
    def calendar(self) -> list[Term]:
        """校历。L0。

        四个适配器都没有校历接口，P0.4 固定返回空表；等公告/教务侧接入校历
        数据源时再填。返回空而不是抛异常，是为了让「按学期渲染」的工具可以
        先跑起来。
        """
        return []

    # ── 缓存 ──────────────────────────────────────────────────────
    def _cached(self, key: tuple, build: Callable[[], object]):
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        value = build()
        self._cache.set(key, value)
        return value


__all__ = ["Data"]
