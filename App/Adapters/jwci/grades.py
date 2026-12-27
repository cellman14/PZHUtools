"""强智教务「学生个人考试成绩」页的纯解析器。

页面是 ``jsxsd/kscj/cjcx_list`` 返回的 HTML：成绩在 ``#dataList`` 表格里。
优先按表头名映射列，没有可识别表头时退回本校实测的 14 列固定下标。
本模块不请求网络，不接触凭据；坏行跳过，不让整页失败。
"""
from __future__ import annotations

from dataclasses import dataclass

from bs4 import BeautifulSoup

_FIELDS = (
    ("identifier", ("序号", "编号")),
    ("semester", ("开课学期", "学期")),
    ("course_code", ("课程编号", "课程代码", "课程号")),
    ("course", ("课程名称", "课程名", "科目")),
    ("score", ("成绩", "总评成绩")),
    ("score_flag", ("成绩标识", "标识")),
    ("credits", ("学分",)),
    ("hours", ("总学时", "学时")),
    ("gpa", ("绩点",)),
    ("retake_semester", ("补重学期", "重修学期")),
    ("assessment", ("考核方式",)),
    ("exam_type", ("考试性质",)),
    ("attribute", ("课程属性",)),
    ("category", ("课程性质",)),
)

_FALLBACK = {
    "identifier": 0,
    "semester": 1,
    "course_code": 2,
    "course": 3,
    "score": 4,
    "score_flag": 5,
    "credits": 6,
    "hours": 7,
    "gpa": 8,
    "retake_semester": 9,
    "assessment": 10,
    "exam_type": 11,
    "attribute": 12,
    "category": 13,
}


@dataclass(frozen=True)
class GradeRow:
    """成绩表的一行；``score`` 保留上游文本（百分制或「良 / 优」）。"""

    identifier: str
    semester: str
    course_code: str
    course: str
    score: str
    score_flag: str
    credits: float
    hours: float
    gpa: float
    retake_semester: str
    assessment: str
    exam_type: str
    attribute: str
    category: str


def _number(text: str) -> float:
    value = (text or "").strip()
    if not value or value in {"—", "-", "--"}:
        return 0.0
    try:
        return float(value)
    except ValueError:
        return 0.0


def _match_headers(headers: list[str]) -> dict[str, int]:
    """按表头逐字段定列：整词匹配优先，再按关键词从具体到宽泛包含匹配。"""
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
    for row in table.find_all("tr"):
        headers = [th.get_text(" ", strip=True) for th in row.find_all("th")]
        if len(headers) < 5:
            continue
        found = _match_headers(headers)
        if "course" in found and "semester" in found:
            return found
    return dict(_FALLBACK)


def _cell(cells: list[str], columns: dict[str, int], field: str) -> str:
    index = columns.get(field)
    if index is None or index >= len(cells):
        return ""
    return cells[index]


def parse_grades(html: str) -> list[GradeRow]:
    """把成绩查询 HTML 转成行列表，保留上游顺序；空表或坏行跳过。"""
    soup = BeautifulSoup(html or "", "html.parser")
    table = soup.find(id="dataList")
    if table is None or "未查询到数据" in soup.get_text(" ", strip=True):
        return []
    columns = _columns(table)
    rows: list[GradeRow] = []
    for tr in table.find_all("tr"):
        cells = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if not cells:
            continue
        course = _cell(cells, columns, "course").strip()
        semester = _cell(cells, columns, "semester").strip()
        if not course or not semester:
            continue
        rows.append(
            GradeRow(
                identifier=_cell(cells, columns, "identifier").strip(),
                semester=semester,
                course_code=_cell(cells, columns, "course_code").strip(),
                course=course,
                score=_cell(cells, columns, "score").strip(),
                score_flag=_cell(cells, columns, "score_flag").strip(),
                credits=_number(_cell(cells, columns, "credits")),
                hours=_number(_cell(cells, columns, "hours")),
                gpa=_number(_cell(cells, columns, "gpa")),
                retake_semester=_cell(cells, columns, "retake_semester").strip(),
                assessment=_cell(cells, columns, "assessment").strip(),
                exam_type=_cell(cells, columns, "exam_type").strip(),
                attribute=_cell(cells, columns, "attribute").strip(),
                category=_cell(cells, columns, "category").strip(),
            )
        )
    return rows


__all__ = ["GradeRow", "parse_grades"]
