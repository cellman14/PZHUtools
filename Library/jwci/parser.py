"""Pure parsers for the two JWCi timetable pages."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

from bs4 import BeautifulSoup


class JwciParseError(ValueError):
    """The response is not a timetable page that this parser understands."""


@dataclass(frozen=True)
class TheoryCourse:
    semester: str
    day_index: int
    day: str
    period: str
    time: str
    course: str
    teacher: str
    weeks: str
    room: str
    raw_lines: tuple[str, ...]


@dataclass(frozen=True)
class ExperimentalSession:
    semester: str
    week: int
    day_index: int
    day: str
    period: str
    course: str
    experiment: str
    class_name: str
    course_code: str
    room: str
    sections: str
    raw_lines: tuple[str, ...]
    time: str = ""

    def __post_init__(self) -> None:
        # Normalize records loaded from caches written before the shared slot field existed.
        canonical_period, canonical_time = _canonical_experimental_period(
            self.period, self.sections
        )
        if canonical_period != self.period:
            object.__setattr__(self, "period", canonical_period)
        if not self.time and canonical_time:
            object.__setattr__(self, "time", canonical_time)


@dataclass(frozen=True)
class DailyCourse:
    semester: str
    date: str
    week: int
    day_index: int
    day: str
    source: str
    period: str
    time: str
    course: str
    teacher: str
    weeks: str
    room: str
    experiment: str
    class_name: str
    course_code: str
    sections: str
    raw_lines: tuple[str, ...]


_DAYS = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
_SEPARATOR = re.compile(r"^-{3,}$")
_COURSE_CODE = re.compile(r"(?<!\d)(\d{8,})(?!\d)")
_SECTIONS = re.compile(r"\[节次：([^]]+)\]")
_WEEK_PART = re.compile(r"^(\d+)(?:-(\d+))?$")
_STANDARD_PERIODS = {
    "01-02": ("第一节", "08:00-09:40"),
    "03-04": ("第二节", "10:10-11:50"),
    "05-06": ("第三节", "15:00-16:40"),
    "07-08": ("第四节", "17:00-18:40"),
    "09-10": ("第五节", "19:40-21:20"),
}
PERIOD_SLOTS = _STANDARD_PERIODS
_STANDARD_PERIOD_KEYS = tuple(_STANDARD_PERIODS)
_CHINESE_PERIOD_INDEX = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}


def _lines(node) -> list[str]:
    return [text.strip() for text in node.stripped_strings if text.strip()]


def _semester(soup: BeautifulSoup, fallback: str | None) -> str:
    select = soup.select_one("#xnxq01id")
    if select is not None:
        selected = select.select_one("option[selected]") or select.find("option")
        if selected and selected.get("value"):
            return str(selected["value"]).strip()
        if selected:
            value = selected.get_text(" ", strip=True)
            if value:
                return value
    return fallback or ""


def _split_course_blocks(lines: Iterable[str]) -> list[list[str]]:
    blocks: list[list[str]] = []
    current: list[str] = []
    for line in lines:
        if _SEPARATOR.fullmatch(line):
            if current:
                blocks.append(current)
                current = []
        else:
            current.append(line)
    if current:
        blocks.append(current)
    return blocks


def _canonical_theory_period(period_lines: list[str]) -> tuple[str, str]:
    """Normalize the school period header to the timetable's five fixed slots."""
    label = period_lines[0].strip() if period_lines else ""
    time = next(
        (line.strip() for line in period_lines if re.fullmatch(r"\d{2}:\d{2}-\d{2}:\d{2}", line.strip())),
        "",
    )
    for line in period_lines:
        numbers = re.findall(r"\d{1,2}", unicodedata.normalize("NFKC", line))
        if len(numbers) < 2:
            continue
        key = f"{int(numbers[0]):02d}-{int(numbers[1]):02d}"
        if key in _STANDARD_PERIODS:
            canonical_label, canonical_time = _STANDARD_PERIODS[key]
            return canonical_label, canonical_time
    if time:
        for canonical_label, canonical_time in _STANDARD_PERIODS.values():
            if time == canonical_time:
                return canonical_label, canonical_time
    match = re.search(r"(?:第|等)\s*([一二三四五六七八九十]+)\s*节", label)
    if match:
        return f"第{match.group(1)}节", time
    return label, time


def _period_from_sections(sections: str) -> tuple[str, str] | None:
    """Infer a standard slot from compact experimental section codes."""
    digits = re.sub(r"\D", "", unicodedata.normalize("NFKC", sections))
    candidates = [digits]
    if len(digits) > 1 and digits[0] in "12345":
        candidates.insert(0, digits[1:])
    for candidate in candidates:
        for key in _STANDARD_PERIOD_KEYS:
            if key.replace("-", "") in candidate:
                return _STANDARD_PERIODS[key]
    return None


def _canonical_experimental_period(period: str, sections: str) -> tuple[str, str]:
    """Map an experimental row's original big-period label to the shared slots."""
    normalized = unicodedata.normalize("NFKC", period).strip()
    match = re.search(r"第\s*([一二三四五1-5])\s*(?:大)?节", normalized)
    if match:
        token = match.group(1)
        index = _CHINESE_PERIOD_INDEX.get(token)
        if index is None:
            index = int(token)
        if 1 <= index <= len(_STANDARD_PERIOD_KEYS):
            return _STANDARD_PERIODS[_STANDARD_PERIOD_KEYS[index - 1]]
    inferred = _period_from_sections(sections)
    return inferred or (normalized, "")


def _find_theory_table(soup: BeautifulSoup):
    table = soup.select_one("table.timetable")
    if table is not None:
        return table
    for candidate in soup.select("table"):
        first_row = candidate.find("tr")
        if first_row is None:
            continue
        headers = [
            cell.get_text(" ", strip=True)
            for cell in first_row.find_all(["th", "td"], recursive=False)
        ]
        if sum(day in headers for day in _DAYS) >= 5:
            return candidate
    return None


def _theory_record(
    semester: str,
    day_index: int,
    day: str,
    period_lines: list[str],
    block: list[str],
) -> TheoryCourse:
    week_index = next(
        (i for i, line in enumerate(block) if "周" in line and re.search(r"\d", line)),
        None,
    )
    if week_index is None:
        raise JwciParseError(f"theory course has no week marker: {block!r}")
    teacher_index = week_index - 1
    while teacher_index > 0 and re.fullmatch(r"\([^)]*\)", block[teacher_index]):
        teacher_index -= 1
    teacher = block[teacher_index] if teacher_index > 0 else ""
    room = block[week_index + 1] if week_index + 1 < len(block) else ""
    period, time = _canonical_theory_period(period_lines)
    return TheoryCourse(
        semester=semester,
        day_index=day_index,
        day=day,
        period=period,
        time=time,
        course=block[0],
        teacher=teacher,
        weeks=block[week_index],
        room=room,
        raw_lines=tuple(block),
    )


def parse_theory_schedule(
    html: str, *, semester: str | None = None
) -> list[TheoryCourse]:
    """Parse ``xskb_list.do`` HTML into one record per course block."""
    soup = BeautifulSoup(html, "lxml")
    table = _find_theory_table(soup)
    if table is None:
        raise JwciParseError("theory timetable table not found")
    rows = table.select(":scope > tbody > tr") or table.select(":scope > tr")
    if len(rows) < 2:
        raise JwciParseError("theory timetable has no data rows")
    header_cells = rows[0].find_all(["th", "td"], recursive=False)
    days = [cell.get_text(" ", strip=True) for cell in header_cells[1:8]]
    if len(days) != 7:
        days = list(_DAYS)

    result: list[TheoryCourse] = []
    selected_semester = _semester(soup, semester)
    for row in rows[1:]:
        cells = row.find_all(["th", "td"], recursive=False)
        if len(cells) < 2:
            continue
        period_lines = _lines(cells[0])
        if not period_lines or period_lines[0].startswith("备注"):
            continue
        for day_offset, cell in enumerate(cells[1:8]):
            for block in _split_course_blocks(_lines(cell)):
                result.append(
                    _theory_record(
                        selected_semester,
                        day_offset + 1,
                        days[day_offset],
                        period_lines,
                        block,
                    )
                )
    return result


def _find_experimental_table(soup: BeautifulSoup):
    table = soup.select_one("table#tblHead")
    if table is not None:
        return table
    for candidate in soup.select("table"):
        first_row = candidate.find("tr")
        if first_row is None:
            continue
        headers = [
            cell.get_text(" ", strip=True)
            for cell in first_row.find_all(["th", "td"], recursive=False)
        ]
        if "周次" in headers and "节次/星期" in headers:
            return candidate
    return None


def _experimental_record(
    semester: str,
    week: int,
    day_index: int,
    period: str,
    lines: list[str],
) -> ExperimentalSession:
    if len(lines) < 4:
        raise JwciParseError(f"experimental cell has too few lines: {lines!r}")
    section_match = _SECTIONS.search(lines[-1])
    if section_match is None:
        raise JwciParseError(f"experimental cell has no section marker: {lines!r}")
    info = lines[2]
    code_match = _COURSE_CODE.search(info)
    if code_match is None:
        raise JwciParseError(f"experimental cell has no course code: {lines!r}")
    code_start, code_end = code_match.span(1)
    sections = section_match.group(1).strip()
    canonical_period, time = _canonical_experimental_period(period, sections)
    return ExperimentalSession(
        semester=semester,
        week=week,
        day_index=day_index,
        day=_DAYS[day_index - 1],
        period=canonical_period,
        course=lines[0],
        experiment=lines[1],
        class_name=info[:code_start].strip(),
        course_code=code_match.group(1),
        room=info[code_end:].strip(),
        sections=sections,
        raw_lines=tuple(lines),
        time=time,
    )


def parse_experimental_schedule(
    html: str, *, semester: str | None = None
) -> list[ExperimentalSession]:
    """Parse ``toXskb.do`` HTML into one record per occupied schedule cell."""
    soup = BeautifulSoup(html, "lxml")
    table = _find_experimental_table(soup)
    if table is None:
        raise JwciParseError("experimental timetable table not found")
    rows = table.select(":scope > tbody > tr") or table.select(":scope > tr")
    if len(rows) < 2:
        raise JwciParseError("experimental timetable has no data rows")

    selected_semester = _semester(soup, semester)
    result: list[ExperimentalSession] = []
    current_week: int | None = None
    for row in rows[1:]:
        cells = row.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        first_lines = _lines(cells[0])
        has_week_cell = bool(first_lines and first_lines[0].isdigit())
        if has_week_cell:
            current_week = int(first_lines[0])
            period_index = 1
            first_day_index = 2
        else:
            period_index = 0
            first_day_index = 1
        if current_week is None or len(cells) <= period_index:
            continue
        period_lines = _lines(cells[period_index])
        period = period_lines[0] if period_lines else ""
        if period in {"中午", "下午", "晚上"} or not period:
            continue
        for day_index, cell in enumerate(
            cells[first_day_index : first_day_index + 7], start=1
        ):
            lines = _lines(cell)
            if lines:
                result.append(
                    _experimental_record(
                        selected_semester,
                        current_week,
                        day_index,
                        period,
                        lines,
                    )
                )
    return result


def parse_week_numbers(value: str) -> tuple[int, ...]:
    """Expand a JWCi theory week expression into concrete week numbers."""
    text = unicodedata.normalize("NFKC", value).strip()
    text = re.sub(r"\[[^]]*\]", "", text)
    odd = "单" in text
    even = "双" in text
    if odd and even:
        raise JwciParseError(f"week expression contains both odd and even: {value!r}")

    text = text.replace("至", "-").replace("~", "-")
    text = text.replace("—", "-").replace("–", "-").replace("－", "-")
    text = text.replace("、", ",").replace("，", ",")
    text = re.sub(r"[第周单双()（）\s]", "", text).strip(",")
    if not text:
        raise JwciParseError(f"empty week expression: {value!r}")

    weeks: set[int] = set()
    for part in text.split(","):
        match = _WEEK_PART.fullmatch(part)
        if match is None:
            raise JwciParseError(f"unsupported week expression: {value!r}")
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start < 1 or end < start:
            raise JwciParseError(f"invalid week range: {value!r}")
        weeks.update(range(start, end + 1))

    if odd:
        weeks = {week for week in weeks if week % 2 == 1}
    elif even:
        weeks = {week for week in weeks if week % 2 == 0}
    if not weeks:
        raise JwciParseError(f"week expression has no matching weeks: {value!r}")
    return tuple(sorted(weeks))


def _first_week_date(value: date | str) -> date:
    if isinstance(value, str):
        try:
            result = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("first_week_monday must use YYYY-MM-DD") from exc
    elif isinstance(value, date):
        result = value
    else:
        raise TypeError("first_week_monday must be a date or YYYY-MM-DD string")
    if result.weekday() != 0:
        raise ValueError("first_week_monday must be a Monday")
    return result


def _course_date(first_week_monday: date, week: int, day_index: int) -> str:
    if week < 1:
        raise ValueError("week must be positive")
    if day_index < 1 or day_index > 7:
        raise ValueError("day_index must be between 1 and 7")
    offset = (week - 1) * 7 + day_index - 1
    return (first_week_monday + timedelta(days=offset)).isoformat()


def expand_daily_schedule(
    theory: Iterable[TheoryCourse],
    experimental: Iterable[ExperimentalSession],
    *,
    first_week_monday: date | str,
) -> list[DailyCourse]:
    """Expand parsed timetable rules into one record per calendar date."""
    first_day = _first_week_date(first_week_monday)
    result: list[DailyCourse] = []

    for theory_row in theory:
        for week in parse_week_numbers(theory_row.weeks):
            result.append(
                DailyCourse(
                    semester=theory_row.semester,
                    date=_course_date(first_day, week, theory_row.day_index),
                    week=week,
                    day_index=theory_row.day_index,
                    day=theory_row.day,
                    source="theory",
                    period=theory_row.period,
                    time=theory_row.time,
                    course=theory_row.course,
                    teacher=theory_row.teacher,
                    weeks=theory_row.weeks,
                    room=theory_row.room,
                    experiment="",
                    class_name="",
                    course_code="",
                    sections="",
                    raw_lines=theory_row.raw_lines,
                )
            )

    for experimental_row in experimental:
        result.append(
            DailyCourse(
                semester=experimental_row.semester,
                date=_course_date(
                    first_day,
                    experimental_row.week,
                    experimental_row.day_index,
                ),
                week=experimental_row.week,
                day_index=experimental_row.day_index,
                day=experimental_row.day,
                source="experimental",
                period=experimental_row.period,
                time=experimental_row.time,
                course=experimental_row.course,
                teacher="",
                weeks=str(experimental_row.week),
                room=experimental_row.room,
                experiment=experimental_row.experiment,
                class_name=experimental_row.class_name,
                course_code=experimental_row.course_code,
                sections=experimental_row.sections,
                raw_lines=experimental_row.raw_lines,
            )
        )

    return sorted(
        result,
        key=lambda row: (
            row.date,
            not bool(row.time),
            row.time,
            row.period,
            row.course,
            row.source,
        ),
    )
