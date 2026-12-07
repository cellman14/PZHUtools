"""智行校园课表语义层：日期解析、五段大节归一化与按日/周/学期展开。

事件行结构与教务课表输出保持一致，上层（Data 门面、课表面板）不用区分来源。
五段大节表复用 jwci 库的权威定义（``jwci.Src.Boot.JwciBoot.PERIOD_SLOTS``）。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path

from Adapters.jwci.Src.Boot.JwciBoot import PERIOD_SLOTS
from Adapters.zx.client import _TIMEOUT, ZxScheduleError, fetch_month, fetch_teaching_weeks

_WEEKDAY_NAMES = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_WEEKDAY_ALIASES: dict[str, int] = {
    "周一": 1, "星期一": 1, "礼拜一": 1, "一": 1,
    "周二": 2, "星期二": 2, "礼拜二": 2, "二": 2,
    "周三": 3, "星期三": 3, "礼拜三": 3, "三": 3,
    "周四": 4, "星期四": 4, "礼拜四": 4, "四": 4,
    "周五": 5, "星期五": 5, "礼拜五": 5, "五": 5,
    "周六": 6, "星期六": 6, "礼拜六": 6, "六": 6,
    "周日": 7, "星期日": 7, "星期天": 7, "礼拜天": 7, "周天": 7, "日": 7, "七": 7,
}
_TERM_NUMBERS = {"第一学期": 1, "第二学期": 2, "上学期": 1, "下学期": 2}


def _parse_date(value: object) -> date | None:
    try:
        return datetime.strptime(str(value or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return None


def _parse_when(when: str, today: date) -> date:
    """把 today/tomorrow/昨天/周三/2026-09-16 解析成具体日期。"""
    raw = str(when or "").strip()
    if not raw or raw in ("今天", "today", "今日"):
        return today
    if raw in ("明天", "tomorrow", "明日"):
        return today + timedelta(days=1)
    if raw in ("后天",):
        return today + timedelta(days=2)
    if raw in ("昨天", "yesterday"):
        return today - timedelta(days=1)
    if raw in ("前天",):
        return today - timedelta(days=2)
    if raw in _WEEKDAY_ALIASES:
        target = _WEEKDAY_ALIASES[raw]
        delta = (target - today.isoweekday()) % 7
        return today + timedelta(days=delta)
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%m-%d", "%m/%d"):
        try:
            parsed = datetime.strptime(raw, fmt)
        except ValueError:
            continue
        if fmt in ("%m-%d", "%m/%d"):
            return parsed.date().replace(year=today.year)
        return parsed.date()
    raise ZxScheduleError(f"看不懂日期「{when}」，可用：今天/明天/周三/2026-09-16")


def _week1_monday(start: date) -> date:
    """学期开始日之后（含当天）的第一个周一。"""
    return start + timedelta(days=(8 - start.isoweekday()) % 7)


def _semester_name(entry: dict, index: int) -> str:
    school_year = str(entry.get("schoolYear") or "").strip()
    term = str(entry.get("term") or "").strip()
    number = _TERM_NUMBERS.get(term) or (index + 1)
    return f"{school_year}-{number}" if school_year else (term or f"term-{number}")


def _all_terms(
    token_path: str | Path,
    when: date,
    *,
    timeout: float = _TIMEOUT,
) -> list[dict]:
    """收集覆盖 when 的学年所涉及的全部学期。"""
    terms: list[dict] = []
    seen: set[str] = set()
    for year in (when.year, when.year - 1):
        try:
            weeks = fetch_teaching_weeks(token_path, year, timeout=timeout)
        except ZxScheduleError:
            if year == when.year:
                raise
            continue
        for index, entry in enumerate(weeks):
            if not isinstance(entry, dict):
                continue
            start = _parse_date(entry.get("startDate"))
            end = _parse_date(entry.get("endDate"))
            if not start or not end:
                continue
            name = _semester_name(entry, index)
            if name in seen:
                continue
            seen.add(name)
            monday = _week1_monday(start)
            terms.append(
                {
                    "semester": name,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                    "week1_monday": monday.isoformat(),
                    "week": (when - monday).days // 7 + 1,
                    "term": str(entry.get("term") or ""),
                }
            )
    return terms


def current_semester(
    token_path: str | Path,
    *,
    today: date | None = None,
    timeout: float = _TIMEOUT,
) -> dict | None:
    """返回 today 所在学期（含周次与第一周周一）；不在学期内返回 None。

    按学年由近到远查询，命中即返回，避免时间类工具多等一次网络请求。
    """
    base = today or date.today()
    for year in (base.year, base.year - 1):
        try:
            weeks = fetch_teaching_weeks(token_path, year, timeout=timeout)
        except ZxScheduleError:
            if year == base.year:
                raise
            continue
        for index, entry in enumerate(weeks):
            if not isinstance(entry, dict):
                continue
            start = _parse_date(entry.get("startDate"))
            end = _parse_date(entry.get("endDate"))
            if not start or not end or not (start <= base <= end):
                continue
            monday = _week1_monday(start)
            return {
                "semester": _semester_name(entry, index),
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
                "week1_monday": monday.isoformat(),
                "week": (base - monday).days // 7 + 1,
                "term": str(entry.get("term") or ""),
            }
    return None


def _nearest_term(token_path: str | Path, when: date) -> dict | None:
    """假期里也尽量给出一份可看的学期（最近的过去学期，否则最近的未来学期）。"""
    terms = _all_terms(token_path, when)
    if not terms:
        return None
    covering = [
        term for term in terms
        if term["start_date"] <= when.isoformat() <= term["end_date"]
    ]
    if covering:
        return covering[0]
    past = [term for term in terms if term["start_date"] <= when.isoformat()]
    if past:
        return max(past, key=lambda term: term["start_date"])
    return min(terms, key=lambda term: term["start_date"])


def _event_start(row: dict) -> date | None:
    return _parse_date(row.get("startDate"))


def _event_end(row: dict) -> date | None:
    return _parse_date(row.get("endDate")) or _event_start(row)


def _time_range(row: dict) -> str:
    if bool(row.get("allDay")):
        return "全天"
    start = str(row.get("startTime") or "").strip()
    end = str(row.get("endTime") or "").strip()
    if start and end:
        return f"{start}-{end}"
    return start or end or ""


def _clock_minutes(value: str) -> int | None:
    try:
        hour_text, minute_text = str(value or "").strip().split(":", 1)
        hour, minute = int(hour_text), int(minute_text)
    except (TypeError, ValueError):
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _minute_span(time_text: str) -> tuple[int, int] | None:
    text = str(time_text or "").strip()
    if "-" not in text:
        return None
    start_text, end_text = text.split("-", 1)
    start = _clock_minutes(start_text)
    end = _clock_minutes(end_text)
    if start is None or end is None or end <= start:
        return None
    return start, end


def period_slots(time_text: str) -> list[dict]:
    """返回事件时间覆盖的标准大节；只认五段权威大节表。"""
    span = _minute_span(time_text)
    if span is None:
        return []
    event_start, event_end = span
    slots: list[dict] = []
    for sections, (period, slot_time) in PERIOD_SLOTS.items():
        slot_span = _minute_span(slot_time)
        if slot_span is None:
            continue
        slot_start, slot_end = slot_span
        if event_start < slot_end and event_end > slot_start:
            slots.append({"period": period, "sections": sections, "time": slot_time})
    return slots


def _sections_span(slots: list[dict]) -> str:
    if not slots:
        return ""
    first = str(slots[0].get("sections") or "").split("-")[0]
    last = str(slots[-1].get("sections") or "").split("-")[-1]
    if not first or not last:
        return ""
    return f"{first}-{last}"


def period_fields(time_text: str) -> dict:
    """把事件时间整理成可直接展示的大节标签与小节区间。"""
    slots = period_slots(time_text)
    if not slots:
        return {"period": "", "periods": [], "sections": ""}
    return {
        "period": "、".join(str(slot["period"]) for slot in slots),
        "periods": [str(slot["period"]) for slot in slots],
        "sections": _sections_span(slots),
    }


def _course_row(row: dict) -> dict:
    time_text = _time_range(row)
    fields = period_fields(time_text)
    return {
        "period": fields["period"],
        "periods": fields["periods"],
        "sections": fields["sections"],
        "time": time_text,
        "course": str(row.get("title") or ""),
        "teacher": "",
        "room": str(row.get("location") or ""),
        "kind": "",
        "weeks": "",
    }


def _time_key(row: dict) -> str:
    time_text = str(row.get("time") or "")
    return time_text.split("-")[0].strip() or "99:99"


def _events_between(
    token_path: str | Path,
    start: date,
    end: date,
) -> list[dict]:
    months: list[tuple[int, int]] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        months.append((year, month))
        month += 1
        if month > 12:
            month = 1
            year += 1
    out: list[dict] = []
    if not months:
        return out
    with ThreadPoolExecutor(max_workers=min(6, len(months))) as pool:
        batches = list(pool.map(lambda item: fetch_month(token_path, item[0], item[1]), months))
    for rows in batches:
        for row in rows:
            event_start = _event_start(row)
            event_end = _event_end(row)
            if event_start and event_end and event_start <= end and event_end >= start:
                out.append(row)
    return out


def query_day(
    token_path: str | Path,
    *,
    when: str = "today",
    today: date | None = None,
) -> dict:
    """查询某一天的课程；when 支持 今天/明天/周三/2026-09-16。"""
    base = today or date.today()
    target = _parse_when(when, base)
    try:
        semester = current_semester(token_path, today=target)
    except ZxScheduleError:
        semester = None  # 教学周接口异常不应挡住课程本身；token 问题会在拉事件时暴露

    courses = []
    for row in fetch_month(token_path, target.year, target.month):
        start = _event_start(row)
        end = _event_end(row)
        if start and end and start <= target <= end:
            courses.append(_course_row(row))
    courses.sort(key=lambda row: (_time_key(row), str(row.get("course") or "")))
    return {
        "查询日期": target.isoformat(),
        "星期": _WEEKDAY_NAMES[target.isoweekday() - 1],
        "学期": semester["semester"] if semester else "",
        "周次": semester["week"] if semester else None,
        "第一周周一": semester["week1_monday"] if semester else "",
        "课程数": len(courses),
        "课程": courses,
        "来源": "智行校园",
    }


def query_week(
    token_path: str | Path,
    *,
    offset: int = 0,
    today: date | None = None,
) -> dict:
    """查询某一周的课程；offset=0 本周，1 下周，-1 上周。"""
    base = today or date.today()
    monday = base - timedelta(days=base.isoweekday() - 1) + timedelta(weeks=int(offset))
    days: list[dict] = []
    for index in range(7):
        day = monday + timedelta(days=index)
        info = query_day(token_path, when=day.isoformat(), today=base)
        days.append(
            {
                "日期": info["查询日期"],
                "星期": info["星期"],
                "课程": info["课程"],
            }
        )
    total = sum(len(day["课程"]) for day in days)
    return {
        "周一": monday.isoformat(),
        "周日": (monday + timedelta(days=6)).isoformat(),
        "周次偏移": int(offset),
        "课程总数": total,
        "每天": days,
        "来源": "智行校园",
    }


def term_overview(
    token_path: str | Path,
    *,
    today: date | None = None,
) -> dict:
    """整学期事件展开，供面板周课表使用。"""
    base = today or date.today()
    term = _nearest_term(token_path, base)
    if term is None:
        raise ZxScheduleError("智行校园没有可用的学期数据")
    start = _parse_date(term["start_date"])
    end = _parse_date(term["end_date"])
    if not start or not end:
        raise ZxScheduleError("智行校园学期起止日期无效")
    monday = _parse_date(term["week1_monday"])
    if not monday:
        raise ZxScheduleError("智行校园第一周周一无效")

    rows: list[dict] = []
    seen: set[tuple] = set()
    for event in _events_between(token_path, start, end):
        event_start = _event_start(event)
        event_end = _event_end(event)
        if not event_start or not event_end:
            continue
        fingerprint = event.get("eventId") or (
            event.get("title"),
            event.get("location"),
            event.get("startTime"),
            event.get("endTime"),
        )
        day = max(event_start, start)
        last = min(event_end, end)
        time_text = _time_range(event)
        fields = period_fields(time_text)
        while day <= last:
            marker = (fingerprint, day.isoformat())
            if marker not in seen:
                seen.add(marker)
                rows.append(
                    {
                        "date": day.isoformat(),
                        "week": (day - monday).days // 7 + 1,
                        "day_index": day.isoweekday(),
                        "day": _WEEKDAY_NAMES[day.isoweekday() - 1],
                        "period": fields["period"],
                        "periods": fields["periods"],
                        "sections": fields["sections"],
                        "time": time_text,
                        "start_time": str(event.get("startTime") or "").strip(),
                        "end_time": str(event.get("endTime") or "").strip(),
                        "title": str(event.get("title") or ""),
                        "location": str(event.get("location") or ""),
                        "all_day": bool(event.get("allDay")),
                        "event_id": event.get("eventId"),
                        "type_name": str(event.get("typeName") or ""),
                    }
                )
            day += timedelta(days=1)
    rows.sort(key=lambda row: (row["date"], row["start_time"] or "99:99", row["title"]))
    return {
        "semester": term["semester"],
        "week1_monday": term["week1_monday"],
        "start_date": term["start_date"],
        "end_date": term["end_date"],
        "rows": rows,
    }
