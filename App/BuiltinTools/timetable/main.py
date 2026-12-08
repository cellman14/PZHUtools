"""课表工具：当前周次、今日课程与周课表。"""
from __future__ import annotations

from datetime import date, datetime

WEEKDAYS = ("一", "二", "三", "四", "五", "六", "日")

_state: dict = {"week": None}


def _today() -> date:
    return datetime.now().astimezone().date()


def _as_int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _week_number(week1_monday: str | None, today: date) -> int | None:
    if not week1_monday:
        return None
    try:
        start = date.fromisoformat(str(week1_monday)[:10])
    except ValueError:
        return None
    days = (today - start).days
    if days < 0:
        return None
    return days // 7 + 1


def _course_title(event: dict) -> str:
    return str(event.get("course") or "未命名课程")


def _course_meta(event: dict) -> str:
    parts = [str(event.get("time") or ""), str(event.get("room") or "")]
    text = " ".join(part for part in parts if part)
    return text or "时间地点未定"


def _weekday_label(event: dict) -> str:
    index = _as_int(event.get("day_index"))
    if index is None or not 1 <= index <= 7:
        return ""
    return f"周{WEEKDAYS[index - 1]}"


def _select_week(ctx, data: dict) -> dict:
    value = data.get("week")
    _state["week"] = _as_int(value) if str(value or "").strip() else None
    return {"reload": True}


def _reset_week(ctx) -> dict:
    _state["week"] = None
    return {"reload": True}


def _render(ctx) -> dict:
    today = _today()
    schedule = ctx.data.schedule(week=_state["week"])
    current_week = _week_number(schedule.week1_monday, today)
    today_events = [
        event
        for event in schedule.daily
        if str(event.get("date") or "")[:10] == today.isoformat()
    ]
    if not today_events:
        today_events = [
            event
            for event in schedule.weekly
            if _as_int(event.get("day_index")) == today.isoweekday()
        ]
    blocks = [
        ctx.ui.heading("课表", 1),
        ctx.ui.stat(
            "当前周次",
            f"第 {current_week} 周" if current_week is not None else "未知",
        ),
    ]
    if schedule.semester:
        blocks.append(ctx.ui.text(f"学期：{schedule.semester}"))
    if schedule.reason:
        blocks.append(ctx.ui.text(f"数据来源提示：{schedule.reason}"))
    blocks.append(ctx.ui.heading("今日课程", 2))
    if today_events:
        blocks.append(ctx.ui.list([
            {
                "title": _course_title(event),
                "subtitle": _course_meta(event),
                "meta": _weekday_label(event),
                "level": "L1",
            }
            for event in today_events
        ]))
    else:
        blocks.append(ctx.ui.text("今天没有课程。"))
    blocks.append(ctx.ui.heading("周课表", 2))
    if schedule.weekly:
        blocks.append(ctx.ui.table(
            [
                {"key": "week", "label": "周次"},
                {"key": "day", "label": "星期"},
                {"key": "time", "label": "时间"},
                {"key": "course", "label": "课程"},
                {"key": "room", "label": "地点"},
            ],
            [
                [
                    f"第 {event.get('week')} 周",
                    _weekday_label(event),
                    str(event.get("time") or ""),
                    _course_title(event),
                    str(event.get("room") or ""),
                ]
                for event in schedule.weekly
            ],
        ))
    else:
        blocks.append(ctx.ui.text("还没有课表数据；请先在宿主里登录并同步。"))
    blocks.append(ctx.ui.heading("查看指定周", 2))
    blocks.append(ctx.ui.form(
        [{
            "name": "week",
            "label": "周次",
            "type": "number",
            "required": False,
            "default": _state["week"] or "",
        }],
        "查看",
        _select_week,
    ))
    blocks.append(ctx.ui.button("回到全部周次", _reset_week))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册课表页面。"""
    ctx.ui.register_page("index", title="课表", render=_render)


__all__ = ["setup"]
