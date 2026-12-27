"""成绩查询工具：按学期查看教务系统课程成绩与加权统计。"""
from __future__ import annotations

ALL_SEMESTERS = "全部"

_state: dict = {"semester": None}


def _as_float(value) -> float | None:
    text = str(value if value is not None else "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _select_semester(ctx, data: dict) -> dict:
    value = str(data.get("semester") or ALL_SEMESTERS)
    _state["semester"] = None if value == ALL_SEMESTERS else value
    return {"reload": True}


def _semesters(grades) -> list[str]:
    return sorted({grade.semester for grade in grades if grade.semester}, reverse=True)


def _stats(grades) -> tuple[str, str, str, str]:
    credits = sum(grade.credits for grade in grades)
    numeric_credits = 0.0
    numeric_sum = 0.0
    gpa_credits = 0.0
    gpa_sum = 0.0
    for grade in grades:
        score = _as_float(grade.score)
        if score is not None and grade.credits > 0:
            numeric_credits += grade.credits
            numeric_sum += score * grade.credits
        if grade.gpa > 0 and grade.credits > 0:
            gpa_credits += grade.credits
            gpa_sum += grade.gpa * grade.credits
    average = f"{numeric_sum / numeric_credits:.2f}" if numeric_credits else "—"
    gpa = f"{gpa_sum / gpa_credits:.2f}" if gpa_credits else "—"
    return str(len(grades)), f"{credits:g}", average, gpa


def _score_text(grade) -> str:
    score = grade.score or "—"
    if grade.score_flag:
        return f"{score}（{grade.score_flag}）"
    return score


def _render(ctx) -> dict:
    everything = ctx.data.grades()
    semesters = _semesters(everything)
    selected = _state["semester"]
    if selected and selected not in semesters:
        selected = None
        _state["semester"] = None
    items = ctx.data.grades(semester=selected) if selected else everything
    count, credits, average, gpa = _stats(items)
    blocks = [
        ctx.ui.heading("考试成绩", 1),
        ctx.ui.stat("课程数", count),
        ctx.ui.stat("总学分", credits),
        ctx.ui.stat("加权平均分", average),
        ctx.ui.stat("加权绩点", gpa),
    ]
    if semesters:
        blocks.append(ctx.ui.form(
            [{
                "name": "semester",
                "label": "学期",
                "type": "select",
                "options": [ALL_SEMESTERS] + semesters,
                "required": True,
                "default": selected or ALL_SEMESTERS,
            }],
            "筛选",
            _select_semester,
        ))
    if not items:
        blocks.append(ctx.ui.text(
            "还没有成绩数据；请先在设置里登录教务系统，再手动刷新成绩。"
        ))
        return ctx.ui.page(blocks)
    groups: dict[str, list] = {}
    for grade in items:
        groups.setdefault(grade.semester, []).append(grade)
    for semester in sorted(groups, reverse=True):
        blocks.append(ctx.ui.heading(semester, 2))
        blocks.append(ctx.ui.table(
            [
                {"key": "course", "label": "课程"},
                {"key": "score", "label": "成绩"},
                {"key": "credits", "label": "学分"},
                {"key": "gpa", "label": "绩点"},
                {"key": "category", "label": "课程性质"},
            ],
            [
                [
                    grade.course,
                    _score_text(grade),
                    f"{grade.credits:g}",
                    f"{grade.gpa:g}" if grade.gpa else "—",
                    grade.category or grade.attribute or "—",
                ]
                for grade in groups[semester]
            ],
        ))
    blocks.append(ctx.ui.text(
        "数据来自教务系统，后台每 24 小时刷新；可在「设置 → 数据刷新」手动刷新。"
    ))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册成绩查询页面。"""
    ctx.ui.register_page("index", title="成绩查询", render=_render)


__all__ = ["setup"]
