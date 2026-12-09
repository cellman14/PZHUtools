"""考试倒计时：合并教务考试安排与智行课表考务事件，显示最近一场与待考列表。"""
from __future__ import annotations

from datetime import date, datetime, time

_SPLIT = " · "

_picked: tuple[str, str, str] | None = None
_open = False


def _now() -> datetime:
    return datetime.now().astimezone()


def _today() -> date:
    return _now().date()


def _date_part(value) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def _clock(value) -> str:
    text = str(value or "").strip()
    return text[:5] if len(text) >= 5 and text[2] == ":" else text


def _time_range(value) -> tuple[str, str]:
    start, _, end = str(value or "").partition("-")
    return _clock(start), _clock(end)


def _course(value) -> str:
    return str(value or "").split(_SPLIT, 1)[0].strip() or "未命名考试"


def _row(*, course: str, day: date, start: str, end: str, room: str, seat: str) -> dict:
    return {
        "course": course,
        "date": day,
        "start": start,
        "end": end,
        "room": room,
        "seat": seat,
    }


def _from_exams(ctx) -> list[dict]:
    rows: list[dict] = []
    for exam in ctx.data.exams():
        day = _date_part(getattr(exam, "date", ""))
        if day is None:
            continue
        rows.append(_row(
            course=_course(getattr(exam, "course", "")),
            day=day,
            start=_clock(getattr(exam, "start", "")),
            end=_clock(getattr(exam, "end", "")),
            room=str(getattr(exam, "room", "") or ""),
            seat=str(getattr(exam, "seat", "") or ""),
        ))
    return rows


def _from_schedule(ctx) -> list[dict]:
    rows: list[dict] = []
    for event in ctx.data.schedule().weekly:
        if str(event.get("type_name") or "") != "考务类":
            continue
        day = _date_part(event.get("date"))
        if day is None:
            continue
        start, end = _time_range(event.get("time"))
        rows.append(_row(
            course=_course(event.get("course")),
            day=day,
            start=start,
            end=end,
            room=str(event.get("room") or ""),
            seat="",
        ))
    return rows


def _merge(ctx) -> list[dict]:
    merged: dict[tuple[str, str, str], dict] = {}
    for row in _from_schedule(ctx) + _from_exams(ctx):
        key = (row["date"].isoformat(), row["start"], row["course"])
        current = merged.get(key)
        if current is None:
            merged[key] = row
            continue
        for field in ("end", "room", "seat"):
            if row[field] and not current[field]:
                current[field] = row[field]
    return sorted(
        merged.values(),
        key=lambda row: (row["date"], row["start"], row["course"]),
    )


def _moment_at(row: dict, clock: str, fallback: time) -> datetime:
    try:
        hour, minute = (int(part) for part in clock.split(":")[:2])
        moment = time(hour, minute)
    except (TypeError, ValueError):
        moment = fallback
    return datetime.combine(row["date"], moment).astimezone()


def _start_at(row: dict) -> datetime:
    return _moment_at(row, row["start"], time(0, 0))


def _end_at(row: dict) -> datetime:
    return _moment_at(row, row["end"] or row["start"], time(23, 59))


def _upcoming(ctx) -> list[dict]:
    now = _now()
    return [row for row in _merge(ctx) if _end_at(row) >= now]


def _days(row: dict) -> int:
    return (row["date"] - _today()).days


def _countdown(row: dict) -> str:
    days = _days(row)
    if days <= 0:
        return f"今天 {row['start']}".strip()
    if days == 1:
        return f"明天 {row['start']}".strip()
    return f"{days} 天后"


def _day_label(row: dict) -> str:
    day = row["date"]
    year = f"{day.year} 年 " if day.year != _today().year else ""
    return f"{year}{day.month} 月 {day.day} 日"


def _detail(row: dict) -> str:
    parts = [_day_label(row)]
    if row["start"]:
        parts.append(f"{row['start']}-{row['end']}" if row["end"] else row["start"])
    if row["room"]:
        parts.append(row["room"])
    if row["seat"]:
        parts.append(f"{row['seat']} 号座")
    return " · ".join(parts)


def _key(row: dict) -> tuple[str, str, str]:
    return (row["date"].isoformat(), row["start"], row["course"])


def _selected(exams: list[dict]) -> int:
    if _picked is not None:
        for index, row in enumerate(exams):
            if _key(row) == _picked:
                return index
    return 0


def _toggle(ctx) -> dict:
    global _open
    _open = not _open
    return {"reload": True}


def _choose(ctx, key: tuple[str, str, str]) -> dict:
    global _picked, _open
    _picked = key
    _open = False
    return {"reload": True}


def _render_page(ctx) -> dict:
    exams = _upcoming(ctx)
    blocks = [ctx.ui.heading("考试倒计时", 1)]
    if not exams:
        blocks.append(ctx.ui.text("暂无待考安排。登录教务并同步课表后，这里会显示最近的考试。"))
        return ctx.ui.page(blocks)
    blocks.append(ctx.ui.stat("待考", f"{len(exams)} 场"))
    blocks.append(ctx.ui.countdown(_start_at(exams[0]).isoformat(), "距离最近考试"))
    blocks.append(ctx.ui.list([
        {
            "title": row["course"],
            "subtitle": _detail(row),
            "meta": _countdown(row),
            "level": "L1",
        }
        for row in exams
    ]))
    blocks.append(ctx.ui.text("数据来自教务系统考试安排与智行课表考务事件，只读，不回写上游。"))
    return ctx.ui.page(blocks)


def _render_card(ctx) -> dict:
    exams = _upcoming(ctx)
    if not exams:
        return ctx.ui.page([ctx.ui.text("暂无待考安排")])
    index = _selected(exams)
    chosen = exams[index]
    if _open and len(exams) > 1:
        rows = [
            {
                "title": row["course"],
                "subtitle": _detail(row),
                "meta": "已选" if position == index else _countdown(row),
                "level": "L1",
                "action": lambda ctx, key=_key(row): _choose(ctx, key),
            }
            for position, row in enumerate(exams)
        ]
        card = ctx.ui.list(rows)
    else:
        item = {
            "title": chosen["course"],
            "subtitle": _detail(chosen),
            "level": "L1",
        }
        if len(exams) > 1:
            item["meta"] = f"{index + 1}/{len(exams)} 场 · 点击选择"
            item["action"] = _toggle
        card = ctx.ui.list([item])
    return ctx.ui.page([
        card,
        ctx.ui.countdown(_start_at(chosen).isoformat(), "距离考试"),
    ])


def setup(ctx) -> None:
    """注册完整页面与首页卡片。"""
    ctx.ui.register_page("index", title="考试倒计时", render=_render_page)
    ctx.ui.register_page("card", title="考试倒计时", render=_render_card)


__all__ = ["setup"]
