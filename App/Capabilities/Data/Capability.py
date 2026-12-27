"""Data 能力：工具唯一的只读数据入口，组合五个适配器。

| 方法 | 上游 | 级别 |
|---|---|---|
| ``todos`` | chaoxing（作业 + 考试） | L1 |
| ``messages`` | chaoxing（收件箱） | L1 |
| ``schedule`` | zx（后台写入 SQLite 课表缓存） | L1 |
| ``courses`` | chaoxing（已选课程） | L1 |
| ``exams`` | jwci（学生考试安排） | L1 |
| ``grades`` | jwci（课程成绩，全部学期） | L1 |
| ``news`` | pzhunews + dormitory 频道 + SQLite 公告归档 | L0 |
| ``calendar`` | 暂无来源 | L0 |

三条规则：

- **只读。** 请求路径不访问上游：待办、消息、课程、考试读 ``data_snapshot``，
  课表读 ``schedule_cache``，公告读 ``news`` 表，学习统计读 ``study_snapshot``
  与 ``study_detail_cache``；刷新由 ``RefreshWorker`` / ``StudyWorker`` 在后台
  完成，单课实时刷新由宿主 ``POST /api/data/study/<course_id>/refresh`` 触发。
- **未登录或快照缺失不抛异常。** 返回空集合；课表用 ``Schedule.reason``
  说明原因。上游故障只影响后台刷新，不会传到工具。
- **失败保留旧数据。** 刷新失败的退避与快照保留由 ``RefreshWorker`` 负责。
"""
from __future__ import annotations

import hashlib
import re

from Models import (
    Course,
    Exam,
    Grade,
    Message,
    News,
    Schedule,
    StudyDetail,
    StudyOverview,
    StudySummary,
    Term,
    Todo,
)

from Capabilities.Data import DataSources
from Capabilities.Data.Archive import Archive
from Capabilities.Data.SnapshotStore import SnapshotStore
from Capabilities.Data.StudyStore import StudyStore
from Capabilities.Data.news import NewsSource
from Kernel.Log import get_logger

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


def _as_float(value: object) -> float:
    text = str(value or "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except (TypeError, ValueError, OverflowError):
        return 0.0


def _row_id(prefix: str, native: object, title: str, url: object) -> str:
    """条目主键：优先用上游 ID，没有就用标题 + 链接的短哈希，保证稳定。"""
    key = str(native or "").strip()
    if not key:
        key = hashlib.sha1(f"{title}|{url}".encode("utf-8")).hexdigest()[:12]
    return f"{prefix}:{key}"


def _exam_from_row(row: dict, semester: str) -> Exam | None:
    """考试原始行 → 模型；课程名或日期缺失时视为坏行。"""
    if not isinstance(row, dict):
        return None
    course = str(row.get("course") or "").strip()
    day = str(row.get("date") or "").strip()
    if not course or not day:
        return None
    identifier = str(row.get("identifier") or "").strip()
    if not identifier:
        identifier = hashlib.sha1(
            f"jwci|{semester}|{course}|{day}|{row.get('start') or ''}".encode("utf-8")
        ).hexdigest()[:12]
    return Exam(
        id=f"jwci:{identifier}",
        course=course,
        date=day,
        start=str(row.get("start") or ""),
        end=str(row.get("end") or ""),
        room=str(row.get("room") or ""),
        seat=str(row.get("seat") or ""),
    )


def _grade_from_row(row: dict) -> Grade | None:
    """成绩原始行 → 模型；课程名或学期缺失时视为坏行。"""
    if not isinstance(row, dict):
        return None
    course = str(row.get("course") or "").strip()
    semester = str(row.get("semester") or "").strip()
    if not course or not semester:
        return None
    code = str(row.get("course_code") or "").strip()
    score = str(row.get("score") or "").strip()
    key = code or course
    return Grade(
        id=f"jwci:grade:{semester}:{key}:{score}",
        semester=semester,
        course_code=code,
        course=course,
        score=score,
        credits=_as_float(row.get("credits")),
        gpa=_as_float(row.get("gpa")),
        hours=_as_float(row.get("hours")),
        score_flag=str(row.get("score_flag") or "").strip(),
        retake_semester=str(row.get("retake_semester") or "").strip(),
        assessment=str(row.get("assessment") or "").strip(),
        exam_type=str(row.get("exam_type") or "").strip(),
        attribute=str(row.get("attribute") or "").strip(),
        category=str(row.get("category") or "").strip(),
    )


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
        "type_name": str(row.get("type_name") or ""),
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
    """``ctx.data`` 的实现：十个只读方法。"""

    def __init__(
        self,
        sources: DataSources | None = None,
        archive: Archive | None = None,
        *,
        snapshot: SnapshotStore | None = None,
        study_store: StudyStore | None = None,
    ) -> None:
        self._sources = sources if sources is not None else DataSources()
        self._archive = archive if archive is not None else Archive()
        self._snapshot = snapshot if snapshot is not None else SnapshotStore()
        self._news = NewsSource(self._archive)
        self._study = study_store if study_store is not None else StudyStore()

    # ── 待办 ──────────────────────────────────────────────────────
    def todos(self, include_done: bool = False) -> list[Todo]:
        """未完成作业与考试，按截止时间升序；``include_done`` 含已完成。L1。

        读后台快照：默认用 ``todos:open``（隐藏上游标记为已结束的考试），
        ``include_done=True`` 用 ``todos:all`` 历史归档；历史快照缺失时退回
        未完成快照，避免升级后的第一个 24 小时内历史视图为空。
        """
        return self._todos(include_done)

    def _todos(self, include_done: bool) -> list[Todo]:
        key = "todos:all" if include_done else "todos:open"
        _, payload = self._snapshot.load(key)
        if not isinstance(payload, dict) and include_done:
            _, payload = self._snapshot.load("todos:open")
        if not isinstance(payload, dict):
            return []
        works = payload.get("works")
        exams = payload.get("exams")
        links = payload.get("links")
        works = works if isinstance(works, list) else []
        exams = exams if isinstance(exams, list) else []
        links = links if isinstance(links, dict) else {}
        rows = [
            _todo_from_work(row, _desktop_url(links, row, "clazz_id", "work"))
            for row in works
            if isinstance(row, dict)
        ]
        rows += [
            _todo_from_exam(row, _desktop_url(links, row, "class_id", "exam"))
            for row in exams
            if isinstance(row, dict)
        ]
        return sorted(rows, key=_todo_order)

    # ── 消息 ──────────────────────────────────────────────────────
    def messages(self, since: str | None = None, limit: int = 50) -> list[Message]:
        """最近消息，新的在前；``since`` 是 ISO 时间下界。L1。"""
        limit = max(0, int(limit))
        if limit == 0:
            return []
        _, payload = self._snapshot.load("messages")
        rows = payload if isinstance(payload, list) else []
        floor = _stamp_key(since) if since else ""
        messages = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            message = _message_from_row(row)
            if floor and message.sent_at and _stamp_key(message.sent_at) < floor:
                continue
            messages.append(message)
            if len(messages) >= limit:
                break
        return messages

    # ── 课表 ──────────────────────────────────────────────────────
    def schedule(self, week: int | None = None) -> Schedule:
        """课表：读后台写入的 SQLite 缓存；``week`` 为空表示整学期。L1。

        永远不抛异常：没有缓存或缓存不可读时返回空课表，原因写在 ``reason``。
        """
        target = _as_int(week)
        entry = self._archive.schedule()
        if entry is None:
            return Schedule(None, None, [], [], reason="课表尚未刷新")
        return self._schedule_from_cache(entry, target, reason=None)

    def _schedule_from_cache(
        self, entry: dict, week: int | None, *, reason: str | None
    ) -> Schedule:
        payload = entry.get("payload")
        if not isinstance(payload, dict):
            return Schedule(None, None, [], [], reason=reason or "课表快照不可读")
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
        _, payload = self._snapshot.load("courses")
        rows = payload if isinstance(payload, list) else []
        return [
            Course(
                id=f"chaoxing:course:{row.get('course_id')}:{row.get('class_id')}",
                name=str(row.get("name") or ""),
                teacher=_opt_str(row.get("teacher")),
                room=None,
                weekday=None,
                periods=None,
                weeks=None,
            )
            for row in rows
            if isinstance(row, dict)
        ]

    # ── 考试安排 ──────────────────────────────────────────────────
    def exams(self, semester: str | None = None) -> list[Exam]:
        """教务系统的学生考试安排，按日期与开始时间升序。L1。

        与 ``todos()`` 里的学习通考试、``schedule()`` 里的考务事件都是不同来源。
        ``semester`` 留空时沿用课表学期；当前学期由后台每 24 小时刷新，
        其他学期只读已有快照，没有快照返回空表。
        """
        term = str(semester or "").strip() or _opt_str(self.schedule().semester)
        if not term:
            return []
        _, payload = self._snapshot.load(f"exams:{term}")
        rows = payload.get("exams") if isinstance(payload, dict) else None
        exams = [
            exam for exam in (_exam_from_row(row, term) for row in rows or [])
            if exam is not None
        ]
        exams.sort(key=lambda exam: (exam.date, exam.start, exam.course))
        return exams

    # ── 课程成绩 ──────────────────────────────────────────────────
    def grades(self, semester: str | None = None) -> list[Grade]:
        """教务系统的课程成绩，按上游顺序返回。L1。

        ``semester`` 为空返回全部学期；数据读后台每 24 小时刷新的 ``grades``
        快照，未登录或快照缺失返回空表。
        """
        _, payload = self._snapshot.load("grades")
        rows = payload.get("grades") if isinstance(payload, dict) else None
        term = str(semester or "").strip()
        grades: list[Grade] = []
        for row in rows or []:
            grade = _grade_from_row(row)
            if grade is None:
                continue
            if term and grade.semester != term:
                continue
            grades.append(grade)
        return grades

    # ── 学习统计 ──────────────────────────────────────────────────
    def study_overview(self) -> StudyOverview:
        """已选课程的学习统计摘要，读本机缓存；未选课时返回空。L1。

        官方页面标注「数据次日更新」，所以这里的结果可能滞后一天；
        ``scanned_at`` 是本机最近一次扫描时间。选课与扫描由宿主内部服务
        负责，工具只能读结果。
        """
        scanned_at, rows = self._study.load()
        tracked = {
            str(row.get("course_id") or "") for row in self._study.tracked()
        }
        items: list[StudySummary] = []
        for row in rows:
            cid = str(row.get("course_id") or "")
            if cid not in tracked:
                continue
            try:
                items.append(StudySummary(**row))
            except TypeError:
                _log.warning("study_snapshot_bad_row", course_id=cid)
                continue
        return StudyOverview(scanned_at=scanned_at, items=items)

    def study_detail(self, course_id: str) -> StudyDetail:
        """单门课的摘要、签到与任务点，读本机缓存。L1。

        ``course_id`` 是学习通课程 ID（不含 ``chaoxing:course:`` 前缀）；
        找不到课程抛 ``ValueError``。实时刷新由宿主的
        ``POST /api/data/study/<course_id>/refresh`` 完成。为保持 ``api = 1``
        工具兼容，这里仍可读快照里的任意课程；宿主页面只展示用户勾选的课程。
        """
        from Capabilities.Data.StudyService import StudyService

        return StudyService(self, self._sources, self._study).read_detail(course_id)

    # ── 公告 ──────────────────────────────────────────────────────
    def news(self, channel: str | None = None, limit: int = 50) -> list[News]:
        """公告列表，按发布时间倒序；未知频道抛 ``ValueError``。L0。"""
        return self._news.items(channel=channel, limit=limit)

    # ── 校历 ──────────────────────────────────────────────────────
    def calendar(self) -> list[Term]:
        """校历。L0。

        五个适配器都没有校历接口，P0.4 固定返回空表；等公告/教务侧接入校历
        数据源时再填。返回空而不是抛异常，是为了让「按学期渲染」的工具可以
        先跑起来。
        """
        return []


__all__ = ["Data"]
