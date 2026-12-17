"""学习统计的本地分析：课表匹配、签到时机与按老师聚合。

只处理本机已有的签到缓存和课表事件，不访问上游，也不写数据库。签到时机
需要课程名与日期同时匹配上课表事件；匹配不上时归入「未匹配课表」，不猜测
课程身份。
"""
from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import datetime
from typing import Iterable

_WEEK = ["一", "二", "三", "四", "五", "六", "日"]
_PERIODS: tuple[tuple[str, float, float], ...] = (
    ("凌晨", 0.0, 6.0),
    ("上午", 6.0, 12.0),
    ("下午", 12.0, 18.0),
    ("晚上", 18.0, 24.0),
)
_PUNCT = str.maketrans({"（": "(", "）": ")", "【": "[", "】": "]", "：": ":"})


def normalize_course(name: str) -> str:
    """课程名归一化：全角转半角、去空白、统一括号与大小写。"""
    text = unicodedata.normalize("NFKC", str(name or "")).translate(_PUNCT)
    return re.sub(r"\s+", "", text).casefold()


def _clock(text: str) -> int | None:
    """``HH:MM`` → 当天的分钟数；格式不对返回 ``None``。"""
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", str(text or "").strip())
    if match is None:
        return None
    hour, minute = int(match.group(1)), int(match.group(2))
    if hour > 23 or minute > 59:
        return None
    return hour * 60 + minute


def _started(text: str) -> datetime | None:
    """解析签到开始时间，兼容 ``YYYY-MM-DD HH:MM:SS`` 与 ISO 8601。"""
    raw = str(text or "").strip()
    try:
        return datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        pass
    raw = re.sub(r"\.\d+$", "", raw.replace("T", " "))
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt)
        except ValueError:
            continue
    return None


def _common_words(left: str, right: str) -> bool:
    """归一化名称是否算同一门课：相等，或一方包含另一方且不短于 3 字。"""
    if not left or not right:
        return False
    if left == right:
        return True
    shorter, longer = sorted((left, right), key=len)
    return len(shorter) >= 3 and shorter in longer


def timing_of(started_at: str, course: str, events: Iterable[dict]) -> tuple[str, int | None]:
    """判断一次签到相对课表的时机。

    返回 ``(phase, minutes)``：``phase`` 为课前/课中/课后/未匹配课表，
    ``minutes`` 是提前、已进行或延后的分钟数；匹配不到课表时为 ``None``。
    """
    start = _started(started_at)
    if start is None:
        return "未匹配课表", None
    day = start.date().isoformat()
    name = normalize_course(course)
    start_minute = start.hour * 60 + start.minute
    best: tuple[int, int, int] | None = None
    for event in events:
        if str(event.get("date") or "") != day:
            continue
        if not _common_words(name, normalize_course(str(event.get("course") or ""))):
            continue
        span = str(event.get("time") or "")
        if "-" not in span:
            continue
        left_text, right_text = span.split("-", 1)
        class_start, class_end = _clock(left_text), _clock(right_text)
        if class_start is None or class_end is None or class_end <= class_start:
            continue
        distance = 0 if class_start <= start_minute <= class_end else min(
            abs(start_minute - class_start), abs(start_minute - class_end)
        )
        candidate = (distance, class_start, class_end)
        if best is None or candidate < best:
            best = candidate
    if best is None:
        return "未匹配课表", None
    _, class_start, class_end = best
    if start_minute < class_start:
        return "课前", class_start - start_minute
    if start_minute <= class_end:
        return "课中", start_minute - class_start
    return "课后", start_minute - class_end


def enrich_signs(records: list[dict], course: str, events: Iterable[dict]) -> list[dict]:
    """给签到记录补上 ``timing_phase`` 与 ``timing_minutes``，不改入参。"""
    rows = list(events)
    out: list[dict] = []
    for record in records:
        phase, minutes = timing_of(str(record.get("started_at") or ""), course, rows)
        out.append({**record, "timing_phase": phase, "timing_minutes": minutes})
    return out


def classify_candidate(summary: dict | None, ended: bool) -> str:
    """按摘要把候选课程归为 active / completed / ended / unknown。"""
    if ended:
        return "ended"
    if not isinstance(summary, dict) or not summary:
        return "unknown"
    task_total = int(summary.get("task_total") or 0)
    task_done = int(summary.get("task_done") or 0)
    if task_total > 0:
        return "completed" if task_done >= task_total else "active"
    sign_total = int(summary.get("sign_total") or 0)
    sign_attended = int(summary.get("sign_attended") or 0)
    work_total = int(summary.get("work_total") or 0)
    work_done = int(summary.get("work_done") or 0)
    if sign_total + work_total == 0:
        return "active"
    signs_ok = sign_total == 0 or sign_attended >= sign_total
    works_ok = work_total == 0 or work_done >= work_total
    return "completed" if signs_ok and works_ok else "active"


def _mode(values: list[int]) -> int | None:
    """出现次数最多的整数；没有样本时返回 ``None``。"""
    if not values:
        return None
    return Counter(values).most_common(1)[0][0]


def teacher_habits(records: Iterable[dict]) -> list[dict]:
    """按发起人聚合签到记录，返回老师习惯字典列表（按次数降序）。

    每条记录可带 ``course``、``timing_phase``、``timing_minutes``；缺失时对应
    统计留空。输出字段与 ``Models.StudyTeacherHabit`` 一致。
    """
    groups: dict[str, list[dict]] = {}
    for record in records:
        if not isinstance(record, dict):
            continue
        teacher = str(record.get("teacher") or "").strip() or "未记录"
        groups.setdefault(teacher, []).append(record)

    habits: list[dict] = []
    for teacher, rows in groups.items():
        stamps = sorted(
            at
            for at in (_started(str(row.get("started_at") or "")) for row in rows)
            if at is not None
        )
        dates = [at.date() for at in stamps]
        gaps = [
            (later - earlier).days
            for earlier, later in zip(dates, dates[1:])
        ]
        phase_minutes: dict[str, list[int]] = {}
        for row in rows:
            phase = str(row.get("timing_phase") or "")
            minutes = row.get("timing_minutes")
            if phase in ("课前", "课中", "课后") and isinstance(minutes, int):
                phase_minutes.setdefault(phase, []).append(minutes)
        starts = Counter(
            str(row.get("started_at") or "")[11:16]
            for row in rows
            if len(str(row.get("started_at") or "")) >= 16
        )
        habits.append({
            "teacher": teacher,
            "total": len(rows),
            "courses": sorted({
                str(row.get("course") or "")
                for row in rows
                if str(row.get("course") or "")
            }),
            "methods": [
                {"label": label, "count": count}
                for label, count in Counter(
                    str(row.get("sign_type") or "").strip() or "签到" for row in rows
                ).most_common()
            ],
            "statuses": [
                {"label": label, "count": count}
                for label, count in Counter(
                    str(row.get("status") or "其他") for row in rows
                ).most_common()
            ],
            "phases": [
                {"label": label, "count": count}
                for label, count in Counter(
                    str(row.get("timing_phase") or "未匹配课表") for row in rows
                ).most_common()
            ],
            "typical_before_minutes": _mode(phase_minutes.get("课前", [])),
            "typical_during_minutes": _mode(phase_minutes.get("课中", [])),
            "typical_after_minutes": _mode(phase_minutes.get("课后", [])),
            "common_starts": [
                {"label": label, "count": count}
                for label, count in starts.most_common(5)
            ],
            "weekdays": [
                {"label": f"周{name}", "count": sum(
                    1 for at in dates if at.weekday() == index
                )}
                for index, name in enumerate(_WEEK)
            ],
            "periods": [
                {"label": name, "count": sum(
                    1 for at in stamps if low <= at.hour + at.minute / 60 < high
                )}
                for name, low, high in _PERIODS
            ],
            "last": max(
                (str(row.get("started_at") or "") for row in rows), default=None
            ),
            "average_gap_days": round(sum(gaps) / len(gaps), 1) if gaps else None,
            "recent": [
                {
                    "name": str(row.get("name") or ""),
                    "course": str(row.get("course") or ""),
                    "started_at": str(row.get("started_at") or ""),
                    "status": str(row.get("status") or ""),
                    "sign_type": str(row.get("sign_type") or ""),
                    "timing_phase": str(row.get("timing_phase") or ""),
                    "timing_minutes": row.get("timing_minutes"),
                }
                for row in sorted(
                    rows,
                    key=lambda item: str(item.get("started_at") or ""),
                    reverse=True,
                )[:8]
            ],
            "level": "L1",
        })
    habits.sort(key=lambda item: (-item["total"], item["teacher"]))
    return habits


__all__ = [
    "classify_candidate",
    "enrich_signs",
    "normalize_course",
    "teacher_habits",
    "timing_of",
]
