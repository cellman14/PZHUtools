"""强智教务「学生考试安排」页的纯解析器。

页面是 ``jsxsd/xsks/xsksap_list`` 返回的 HTML：考试在 ``#dataList`` 表格里。
本校表头把日期与起止时间写在同一列「考试时间」（``2026-12-23 15:00~16:59``），
考场列叫「考场」；其它强智部署可能拆成日期/开始/结束三列。优先按表头名映射，
没有可识别表头时退回常见的 12 列固定下标。

本模块不请求网络，不接触凭据；日期与时间统一成 ``YYYY-MM-DD`` / ``HH:MM``。
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from datetime import date

from bs4 import BeautifulSoup

_DATE = re.compile(r"(20\d{2})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})")
_TIME = re.compile(r"(\d{1,2})\s*:\s*(\d{2})")

_FIELDS = (
    ("course", ("课程名称", "课程", "科目")),
    ("date", ("考试日期", "日期")),
    ("start", ("开始时间", "开始")),
    ("end", ("结束时间", "结束")),
    # 本校把日期和起止时间写在同一列："2026-12-23 15:00~16:59"。
    ("when", ("考试时间", "时间")),
    ("room", ("考场", "考试地点", "地点", "教室")),
    ("seat", ("座位号", "座位")),
    ("identifier", ("序号", "编号")),
)
_FALLBACK = {
    "identifier": 0,
    "course": 1,
    "date": 2,
    "start": 3,
    "end": 4,
    "room": 5,
    "seat": 6,
}


@dataclass(frozen=True)
class ExamRow:
    """考试安排表的一行；``semester`` 是查询时用的学期。"""

    identifier: str
    course: str
    date: str
    start: str
    end: str
    room: str
    seat: str
    semester: str


def _date(text: str) -> str:
    match = _DATE.search(text)
    if match is None:
        return ""
    year, month, day = (int(part) for part in match.groups())
    try:
        date(year, month, day)
    except ValueError:
        return ""
    return f"{year:04d}-{month:02d}-{day:02d}"


def _time(text: str) -> str:
    match = _TIME.search(text)
    if match is None:
        return ""
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return ""
    return f"{hour:02d}:{minute:02d}"


def _match_headers(headers: list[str]) -> dict[str, int]:
    """按表头逐字段定列：整词匹配优先，再按关键词从具体到宽泛包含匹配。

    逐关键词尝试而不是逐表头尝试，避免「课程」这类宽泛关键词先命中
    「课程代码」，「课程名称」反而选不中。
    """
    found: dict[str, int] = {}
    used: set[int] = set()
    for exact in (True, False):
        for field, keywords in _FIELDS:
            if field in found:
                continue
            for word in keywords:
                index = next(
                    (
                        position
                        for position, text in enumerate(headers)
                        if position not in used
                        and (text == word if exact else word in text)
                    ),
                    None,
                )
                if index is not None:
                    found[field] = index
                    used.add(index)
                    break
    return found


def _columns(table) -> dict[str, int]:
    """从表头反推列下标；只有考试相关列齐全时才采用。"""
    for row in table.find_all("tr"):
        headers = [th.get_text(" ", strip=True) for th in row.find_all("th")]
        if len(headers) < 5:
            continue
        found = _match_headers(headers)
        has_when = "when" in found
        has_split = {"date", "start", "end"}.issubset(found)
        if "course" in found and (has_when or has_split):
            return found
    return dict(_FALLBACK)


def _cell(cells: list[str], columns: dict[str, int], field: str) -> str:
    index = columns.get(field)
    if index is None or index >= len(cells):
        return ""
    return cells[index]


def _range(text: str) -> tuple[str, str]:
    """从 ``15:00~16:59`` 这类文本中取起止时间。"""
    found = _TIME.findall(text or "")
    times = [f"{int(hour):02d}:{int(minute):02d}" for hour, minute in found]
    return (times[0] if times else "", times[1] if len(times) > 1 else "")


def _identifier(course: str, day: str, start: str, semester: str, raw: str) -> str:
    if raw and raw not in {"—", "-"}:
        return raw
    seed = f"jwci|{semester}|{course}|{day}|{start}".encode("utf-8")
    return "jwci-" + hashlib.sha1(seed, usedforsecurity=False).hexdigest()[:12]


def parse_exam_schedule(html: str, *, semester: str = "") -> list[ExamRow]:
    """把考试安排 HTML 转成行列表，按日期与开始时间升序。

    表格不存在或命中「未查询到数据」时返回空表；坏行（无课程名或日期不合法）
    跳过，不让整页失败。
    """
    soup = BeautifulSoup(html or "", "html.parser")
    table = soup.find(id="dataList")
    if table is None or "未查询到数据" in soup.get_text(" ", strip=True):
        return []
    columns = _columns(table)
    rows: list[ExamRow] = []
    for tr in table.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if not cells:
            continue
        course = _cell(cells, columns, "course").strip()
        when = _cell(cells, columns, "when")
        day = _date(_cell(cells, columns, "date") or when)
        start, end = _range(when)
        start = start or _time(_cell(cells, columns, "start"))
        end = end or _time(_cell(cells, columns, "end"))
        if not course or not day:
            continue
        rows.append(ExamRow(
            identifier=_identifier(
                course, day, start, semester, _cell(cells, columns, "identifier").strip()
            ),
            course=course,
            date=day,
            start=start,
            end=end,
            room=_cell(cells, columns, "room").strip(),
            seat=_cell(cells, columns, "seat").strip(),
            semester=semester,
        ))
    rows.sort(key=lambda row: (row.date, row.start, row.course))
    return rows


__all__ = ["ExamRow", "parse_exam_schedule"]
