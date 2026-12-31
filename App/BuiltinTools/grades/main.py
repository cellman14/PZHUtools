"""成绩查询工具：按学期查看教务系统课程成绩与加权统计。

后台定时任务读取 ``ctx.data.grades()`` 的快照，与 kv 里记录的已见成绩 ID 对比；
首次拿到非空成绩时只建立基线不提醒，之后出现新成绩（含分数更新）时调用
``ctx.notify`` 并写入待确认列表，成绩页顶部展示「新增成绩」提醒。手动刷新
成绩后宿主会调用 ``check-grades`` 动作立即检测一次。
"""
from __future__ import annotations

import threading
from datetime import datetime

ALL_SEMESTERS = "全部"
KV_SEEN = "seen_grades"
KV_PENDING = "new_grades"
CHECK_SECONDS = 300
TITLE_LIMIT = 80
BODY_LIMIT = 500
PENDING_LIMIT = 50

_state: dict = {"semester": None}
_CHECK_LOCK = threading.Lock()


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


# ── 新成绩检测 ────────────────────────────────────────────────────
def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: max(1, limit - 1)] + "…"


def _seen_ids(ctx) -> tuple[bool, set[str]]:
    raw = ctx.storage.kv.get(KV_SEEN)
    if not isinstance(raw, list):
        return False, set()
    return True, {str(item) for item in raw if isinstance(item, str)}


def _pending(ctx) -> list[dict]:
    raw = ctx.storage.kv.get(KV_PENDING, [])
    if not isinstance(raw, list):
        return []
    rows: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        course = str(item.get("course") or "").strip()
        if not course:
            continue
        rows.append({
            "id": str(item.get("id") or ""),
            "course": course,
            "score": str(item.get("score") or "").strip() or "—",
            "semester": str(item.get("semester") or "").strip(),
            "credits": item.get("credits"),
            "gpa": item.get("gpa"),
            "detected_at": str(item.get("detected_at") or ""),
        })
    return rows


def _save_pending(ctx, rows: list[dict]) -> None:
    if rows:
        ctx.storage.kv.set(KV_PENDING, rows)
    else:
        ctx.storage.kv.delete(KV_PENDING)


def _pending_entry(grade) -> dict:
    return {
        "id": grade.id,
        "course": grade.course,
        "score": _score_text(grade),
        "semester": grade.semester,
        "credits": grade.credits,
        "gpa": grade.gpa,
        "detected_at": _now_iso(),
    }


def _merge_pending(pending: list[dict], new, current: set[str]) -> list[dict]:
    """合并待确认列表：同一学期同一课程只保留最新一条，过期条目移除。"""
    fresh_by_key: dict[tuple[str, str], dict] = {}
    for grade in new:
        row = _pending_entry(grade)
        fresh_by_key[(row["semester"], row["course"])] = row
    fresh = list(fresh_by_key.values())
    replaced = set(fresh_by_key)
    kept = [
        row for row in pending
        if row["id"] in current
        and (row["semester"], row["course"]) not in replaced
    ]
    return (fresh + kept)[:PENDING_LIMIT]


def _detected_label(value: object) -> str:
    text = str(value or "")
    if len(text) >= 16 and text[4] == "-" and text[7] == "-" and text[10] in ("T", " "):
        return f"{text[5:10].replace('-', '/')} {text[11:16]} 检测"
    return "新检测到"


def _notification_text(new) -> tuple[str, str]:
    labels = [f"{grade.course} {_score_text(grade)}" for grade in new]
    if len(labels) > 3:
        title = f"新成绩：{'、'.join(labels[:3])} 等 {len(labels)} 门"
    else:
        title = f"新成绩：{'、'.join(labels)}"
    lines: list[str] = []
    for grade in new[:10]:
        line = f"{grade.semester} · {grade.course}：{_score_text(grade)}"
        extras: list[str] = []
        if grade.credits > 0:
            extras.append(f"{grade.credits:g} 学分")
        if grade.gpa > 0:
            extras.append(f"绩点 {grade.gpa:g}")
        if extras:
            line += f"（{'，'.join(extras)}）"
        lines.append(line)
    if len(new) > 10:
        lines.append(f"另有 {len(new) - 10} 门新成绩，请打开成绩页查看。")
    return _clip(title, TITLE_LIMIT), _clip("\n".join(lines), BODY_LIMIT)


def _check_new_grades(ctx) -> None:
    """对比快照与已见成绩 ID；首次拿到非空成绩只建立基线，新出现的成绩发通知。"""
    with _CHECK_LOCK:
        grades = list(ctx.data.grades())
        if not grades:
            # 空快照无法区分“尚未抓取”与“确实没有成绩”，不提前落基线，
            # 避免首次同步历史成绩时把全部课程误报成新成绩。
            return
        has_seen, seen = _seen_ids(ctx)
        current = {grade.id for grade in grades}
        if not has_seen:
            ctx.storage.kv.set(KV_SEEN, sorted(current))
            return
        new = [grade for grade in grades if grade.id not in seen]
        if not new:
            return
        title, body = _notification_text(new)
        pending = _merge_pending(_pending(ctx), new, current)
        try:
            _save_pending(ctx, pending)
        except Exception:  # noqa: BLE001 - 提醒列表写入失败不阻塞基线推进
            pass
        ctx.storage.kv.set(KV_SEEN, sorted(seen | current))
        try:
            ctx.notify.send(title, body, level="success")
        except Exception:  # noqa: BLE001 - 通知失败不阻塞基线推进，也不应停用工具
            pass


def _dismiss_new(ctx) -> dict:
    ctx.storage.kv.delete(KV_PENDING)
    return {"reload": True}


def _check_action(ctx) -> dict:
    _check_new_grades(ctx)
    return {"reload": True}


# ── 页面 ──────────────────────────────────────────────────────────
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
    pending = _pending(ctx)
    if pending:
        entries: list[dict] = []
        for row in pending:
            parts: list[str] = []
            if row["semester"]:
                parts.append(row["semester"])
            credits_value = _as_float(row.get("credits"))
            if credits_value:
                parts.append(f"{credits_value:g} 学分")
            gpa_value = _as_float(row.get("gpa"))
            if gpa_value:
                parts.append(f"绩点 {gpa_value:g}")
            entries.append({
                "title": f"{row['course']} · {row['score']}",
                "subtitle": " · ".join(parts) or "新成绩",
                "meta": _detected_label(row["detected_at"]),
                "level": "L1",
            })
        blocks.append(ctx.ui.card("新增成绩", [
            ctx.ui.text(f"检测到 {len(pending)} 条新成绩（含分数更新）："),
            ctx.ui.list(entries),
            ctx.ui.button("知道了", _dismiss_new),
        ]))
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
        "数据来自教务系统，后台每 24 小时刷新；正式运行时出分后会自动提醒"
        "（开发模式需加 --jobs）。可在「设置 → 数据刷新」或本页右上角手动刷新。"
    ))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册成绩查询页面、手动检测动作与定时新成绩检查。"""
    ctx.ui.register_page("index", title="成绩查询", render=_render)
    ctx.ui.on_action("check-grades", _check_action)
    try:
        ctx.jobs.every(CHECK_SECONDS, _check_new_grades)
    except Exception:  # noqa: BLE001 - 工具不能导入宿主异常类型；dev 无调度器时仅保留手动检测
        pass


__all__ = ["setup"]
