"""学习通作业/考试拉取源：快照 diff 状态机 + 检测事件。

这是"多渠道个人信息检测"在待办线上的实现：每次拉取是全量快照，
与存档逐条 diff 产出事件——

    todo_new             新作业/新考试出现（首次同步不刷屏，见 _first 语义）
    todo_submitted       未提交 → 已提交/待批阅/已完成（迟交也算）
    todo_deadline_soon   截止前 24h 且此前未提醒过（deadline_warned 置位防重）
    todo_deadline_changed 截止时间修正（漂移超 1 小时才算真变化，吸收"剩余X小时"近似抖动）
    todo_expired         过了截止仍未提交（expired_notified 置位后不重报；状态按当前
                         快照派生，没有截止时间就不算"已截止"，截止延后到未来会清除
                         标记，再次过期可重新提醒）

防重标记存在条目 state 白名单里，重启/重拉都不会重复发事件。
数据来自 ``ctx.data.xuexitong``（Data 门面），本适配器不再持有 Cookie 路径。
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Callable

from ..FeedItem import FeedItem
from ..FeedSourceRegistry import MODE_PULL, FetchResult, SourceSpec

CHANNEL = "chaoxing"
KIND = "todo"
DEFAULT_INTERVAL_SEC = 3600

# 学习通源站报告的完成态（"已截止"是本地派生态，不在源站词表里）
SOURCE_FINAL_STATES = frozenset({"已提交", "待批阅", "已完成"})
DERIVED_EXPIRED = "已截止"
DEADLINE_DRIFT_MS = 3600 * 1000      # 1 小时内的截止时间漂动视为近似噪声
DEADLINE_SOON_MS = 24 * 3600 * 1000  # 截止前 24 小时内提醒

_TYPE_LABEL = {"work": "作业", "exam": "考试"}


def _effective_status(row: dict, now_ms: int) -> str:
    """源站状态 + 本地派生（有截止时间且已过 → 已截止）。

    优先级：源站真实终态 > 过截止派生 > 源站状态。
    没有截止时间时不派生"已截止"：源站未提供截止时间，不能拿其他时间
    （例如详情页的开始时间）当作截止时间。
    """
    status = str(row.get("status") or "")
    if status in SOURCE_FINAL_STATES:
        return status
    deadline = row.get("deadline")
    if isinstance(deadline, int) and deadline > 0 and now_ms > deadline:
        return DERIVED_EXPIRED
    return status or "未提交"


def _build_item(row: dict, effective_status: str, deadline: int | None,
                now_ms: int, warned: bool, expired: bool) -> FeedItem:
    type_label = _TYPE_LABEL.get(str(row.get("type") or ""), "待办")
    course = str(row.get("course") or "")
    title = str(row.get("title") or "")
    state = {
        "status": effective_status,
        "deadline": deadline,
        "deadline_warned": bool(warned),
        "expired_notified": bool(expired),
    }
    return FeedItem(
        channel=CHANNEL,
        kind=KIND,
        chat_key="todo",
        native_id=str(row.get("native_id") or ""),
        ts=now_ms,
        sender_id=str(row.get("course_id") or ""),
        sender_name=course,
        text=f"【{type_label}】{title}" + (f"（{course}）" if course else ""),
        link=str(row.get("url") or ""),
        state=state,
    )


def _deadline_ms(iso: str | None) -> int | None:
    if not iso:
        return None
    try:
        return int(datetime.fromisoformat(str(iso)).timestamp() * 1000)
    except (TypeError, ValueError):
        return None


def snapshot_rows(xuexitong) -> list[dict]:
    """全量快照（含已完成项），保留原始身份字段，供状态机 diff。"""
    xuexitong.check()
    works = xuexitong.pending_works(include_done=True)
    exams = xuexitong.pending_exams(
        hide_expired=False, enrich_examnotes=True, include_done=True
    )
    rows: list[dict] = []
    for w in works:
        rows.append({
            "type": "work",
            "native_id": f"{w.get('course_id')}:{w.get('clazz_id')}:{w.get('taskref_id')}",
            "title": str(w.get("title") or ""),
            "course": str(w.get("course") or ""),
            "status": str(w.get("status") or ""),
            "course_id": str(w.get("course_id") or ""),
            "class_id": str(w.get("clazz_id") or ""),
            "deadline": _deadline_ms(w.get("deadline")),
            "url": str(w.get("url") or ""),
        })
    for e in exams:
        rows.append({
            "type": "exam",
            "native_id": f"{e.get('course_id')}:{e.get('class_id')}:{e.get('taskref_id')}",
            "title": str(e.get("title") or ""),
            "course": str(e.get("course_name") or ""),
            "status": str(e.get("status") or ""),
            "course_id": str(e.get("course_id") or ""),
            "class_id": str(e.get("class_id") or ""),
            "deadline": _deadline_ms(e.get("deadline")),
            "url": str(e.get("url") or ""),
        })
    return rows


def make_source(
    xuexitong,
    *,
    snapshot_provider: Callable[[object], list[dict]] | None = None,
    now_ms: Callable[[], int] | None = None,
    poll_interval_sec: int = DEFAULT_INTERVAL_SEC,
    label: str = "学习通作业与考试",
) -> SourceSpec:
    """构造待办源。snapshot_provider / now_ms 为测试注入点。"""
    provider = snapshot_provider or snapshot_rows
    now = now_ms or (lambda: int(time.time() * 1000))
    # 首次同步标记：第一次成功拉取只建档案不刷 todo_new（否则存量待办人手一条事件）。
    first = {"yes": True}

    def fetch(store) -> FetchResult:
        rows = provider(xuexitong) or []
        current = now()
        items: list[FeedItem] = []
        events: list[dict] = []
        for row in rows:
            native_id = str(row.get("native_id") or "")
            if not native_id:
                continue
            old = store.get(CHANNEL, KIND, native_id)
            old_state = (old or {}).get("state") or {}
            effective = _effective_status(row, current)
            deadline = row.get("deadline") if isinstance(row.get("deadline"), int) else None
            warned = bool(old_state.get("deadline_warned"))
            expired = bool(old_state.get("expired_notified"))
            old_status = str(old_state.get("status") or "")
            old_deadline = old_state.get("deadline")
            was_expired = expired or old_status == DERIVED_EXPIRED
            extended = isinstance(deadline, int) and deadline > current
            if extended:
                # 截止时间被延后：旧事件的"迟交"语义失效，新截止重新计时。
                expired = False
            elif effective == DERIVED_EXPIRED:
                expired = True

            if old is None:
                item = _build_item(row, effective, deadline, current, warned, expired)
                items.append(item)
                if not first["yes"]:
                    events.append({
                        "type": "todo_new",
                        "item_key": native_id,
                        "summary": item.text[:120],
                        "detail": {"deadline": deadline},
                    })
                continue

            # —— 状态机 diff（只在非首次同步产生事件）——
            if not first["yes"]:
                if old_status not in SOURCE_FINAL_STATES and effective in SOURCE_FINAL_STATES:
                    late = was_expired and not extended
                    events.append({"type": "todo_submitted", "item_key": native_id,
                                   "summary": f"{'迟交完成' if late else '已提交'}：{str(row.get('title') or '')[:100]}"})
                if effective == DERIVED_EXPIRED:
                    if not was_expired:
                        events.append({"type": "todo_expired", "item_key": native_id,
                                       "summary": f"已截止未提交：{str(row.get('title') or '')[:100]}"})
                if effective not in SOURCE_FINAL_STATES and effective != DERIVED_EXPIRED \
                        and isinstance(deadline, int) and 0 < deadline - current <= DEADLINE_SOON_MS \
                        and not warned:
                    warned = True
                    events.append({"type": "todo_deadline_soon", "item_key": native_id,
                                   "summary": f"24 小时内截止：{str(row.get('title') or '')[:100]}",
                                   "detail": {"deadline": deadline}})
                if isinstance(deadline, int) and deadline > 0 and isinstance(old_deadline, int) \
                        and abs(deadline - int(old_deadline)) > DEADLINE_DRIFT_MS:
                    events.append({"type": "todo_deadline_changed", "item_key": native_id,
                                   "summary": f"截止时间修正：{str(row.get('title') or '')[:100]}",
                                   "detail": {"old": old_deadline, "new": deadline}})

            items.append(_build_item(row, effective, deadline, current, warned, expired))

        first["yes"] = False
        return FetchResult(items=items, events=events)

    return SourceSpec(channel=CHANNEL, kind=KIND, mode=MODE_PULL, label=label,
                      fetch=fetch, poll_interval_sec=poll_interval_sec)
