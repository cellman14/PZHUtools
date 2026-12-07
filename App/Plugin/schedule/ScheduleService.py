"""课表聚合服务：智行实时 → 智行缓存 → 教务缓存 的回退链与缓存读写。

缓存根由插件注入（ctx.storage_dir）；上游访问经由 Data 门面
（``data.wecom`` / ``data.academic``），本模块不持有凭据路径。
输出形状与原项目面板一致：items = {theory, experimental, daily, weekly}。
"""
from __future__ import annotations

import json
import threading
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from Kernel.config.ServerConfig import (
    JWCI_CACHE_FILE_NAME,
    ZX_CACHE_FILE_NAME,
)
from Kernel.exceptions import AppError, ConfigError
from Kernel.utils.AtomicWrite import atomic_write_text
from Adapters.jwci.Src.Boot.JwciBoot import (
    ExperimentalSession,
    JwciParseError,
    TheoryCourse,
    expand_daily_schedule,
    parse_week_numbers,
)
from Adapters.zx.Src.Boot.ZxBoot import period_fields, period_slots

_cache_lock = threading.Lock()


def empty_items() -> dict[str, list]:
    return {"theory": [], "experimental": [], "daily": [], "weekly": []}


# ── 智行：事件 → 课表行 ─────────────────────────────────────────────────
def zx_items(overview: dict) -> dict[str, list[dict]]:
    """把智行事件映射成 jwci 课表形状。

    daily 保留事件完整时间与合并大节；weekly 按标准大节展开，
    跨大节事件会在每个大节行各出现一次。
    """
    daily: list[dict] = []
    weekly: list[dict] = []
    semester = str(overview.get("semester") or "")
    raw_rows = overview.get("rows")
    if not isinstance(raw_rows, list):
        raw_rows = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        try:
            week = int(row.get("week") or 0)
            day_index = int(row.get("day_index"))
        except (TypeError, ValueError, OverflowError):
            continue
        date = row.get("date")
        day = row.get("day")
        if (
            week <= 0
            or not isinstance(date, str)
            or not date
            or not isinstance(day, str)
            or not day
        ):
            continue
        time_text = str(row.get("time") or "")
        fields = period_fields(time_text)
        period = str(row.get("period") or fields["period"])
        periods = row.get("periods") or fields["periods"]
        sections = str(row.get("sections") or fields["sections"])
        base = {
            "semester": semester,
            "week": week,
            "day_index": day_index,
            "day": day,
            "source": "zx",
            "period": period or "其他",
            "periods": list(periods) if isinstance(periods, list) else [],
            "time": time_text,
            "course": str(row.get("title") or ""),
            "teacher": "",
            "weeks": "",
            "room": str(row.get("location") or ""),
            "experiment": "",
            "class_name": "",
            "course_code": "",
            "sections": sections,
            "raw_lines": [],
        }
        daily.append({**base, "date": date})
        slots = period_slots(time_text)
        if slots:
            for slot in slots:
                weekly.append(
                    {
                        **base,
                        "period": slot["period"],
                        "periods": [slot["period"]],
                        "time": slot["time"],
                        "sections": slot["sections"],
                    }
                )
        else:
            weekly.append({**base, "period": "其他", "periods": [], "sections": ""})
    daily.sort(key=lambda item: (item["date"], item["time"]))
    weekly.sort(
        key=lambda item: (
            item["week"],
            item["day_index"],
            item["time"],
            item["course"],
        )
    )
    return {"theory": [], "experimental": [], "daily": daily, "weekly": weekly}


# ── 智行缓存 ────────────────────────────────────────────────────────────
def save_zx_cache(storage_dir: str | Path, overview: dict, saved_time: str) -> None:
    rows = overview.get("rows")
    # 空 rows 不覆盖上次成功缓存：实时偶发空响应不应抹掉可回退的课表。
    if not isinstance(rows, list) or not rows:
        return
    payload = {
        "saved_time": saved_time,
        "semester": str(overview.get("semester") or ""),
        "week1_monday": str(overview.get("week1_monday") or ""),
        "start_date": str(overview.get("start_date") or ""),
        "end_date": str(overview.get("end_date") or ""),
        "rows": rows,
    }
    cache_path = Path(storage_dir) / ZX_CACHE_FILE_NAME
    with _cache_lock:
        atomic_write_text(cache_path, json.dumps(payload, ensure_ascii=False, indent=2))


def load_zx_cache(storage_dir: str | Path) -> dict | None:
    cache_path = Path(storage_dir) / ZX_CACHE_FILE_NAME
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    if not isinstance(payload, dict):
        return None
    rows = payload.get("rows")
    semester = payload.get("semester")
    week1_monday = payload.get("week1_monday")
    if not isinstance(rows, list) or not rows:
        return None
    if not isinstance(semester, str) or not semester:
        return None
    if not isinstance(week1_monday, str) or not week1_monday:
        return None
    sanitized_rows = []
    for row in rows:
        if not isinstance(row, dict):
            return None
        try:
            week = int(row.get("week") or 0)
            day_index = int(row.get("day_index"))
        except (TypeError, ValueError, OverflowError):
            return None
        date = row.get("date")
        day = row.get("day")
        if (
            week <= 0
            or not isinstance(date, str)
            or not date
            or not isinstance(day, str)
            or not day
            or not isinstance(row.get("time"), str)
        ):
            return None
        periods = row.get("periods")
        if periods is not None and not isinstance(periods, list):
            return None
        sanitized_rows.append({**row, "week": week, "day_index": day_index})
    return {
        "saved_time": str(payload.get("saved_time") or ""),
        "semester": semester,
        "week1_monday": week1_monday,
        "start_date": str(payload.get("start_date") or ""),
        "end_date": str(payload.get("end_date") or ""),
        "rows": sanitized_rows,
    }


# ── 教务：课表行与缓存 ──────────────────────────────────────────────────
def weekly_items(
    theory: list[TheoryCourse],
    experimental: list[ExperimentalSession],
) -> list[dict]:
    """按周次展开，不依赖日历锚点。"""
    items: list[dict] = []
    for row in theory:
        for week in parse_week_numbers(row.weeks):
            items.append(
                {
                    "semester": row.semester,
                    "week": week,
                    "day_index": row.day_index,
                    "day": row.day,
                    "source": "theory",
                    "period": row.period,
                    "time": row.time,
                    "course": row.course,
                    "teacher": row.teacher,
                    "weeks": row.weeks,
                    "room": row.room,
                    "experiment": "",
                    "class_name": "",
                    "course_code": "",
                    "sections": "",
                    "raw_lines": list(row.raw_lines),
                }
            )
    for row in experimental:
        items.append(
            {
                "semester": row.semester,
                "week": row.week,
                "day_index": row.day_index,
                "day": row.day,
                "source": "experimental",
                "period": row.period,
                "time": row.time,
                "course": row.course,
                "teacher": "",
                "weeks": str(row.week),
                "room": row.room,
                "experiment": row.experiment,
                "class_name": row.class_name,
                "course_code": row.course_code,
                "sections": row.sections,
                "raw_lines": list(row.raw_lines),
            }
        )
    return sorted(
        items,
        key=lambda row: (
            int(row["week"]),
            int(row["day_index"]),
            str(row["period"]),
            str(row["course"]),
        ),
    )


def schedule_items(
    theory: list[TheoryCourse],
    experimental: list[ExperimentalSession],
    first_week_monday: str,
) -> dict[str, list[dict]]:
    daily = (
        expand_daily_schedule(
            theory,
            experimental,
            first_week_monday=first_week_monday,
        )
        if first_week_monday
        else []
    )
    return {
        "theory": [asdict(row) for row in theory],
        "experimental": [asdict(row) for row in experimental],
        "daily": [asdict(row) for row in daily],
        "weekly": weekly_items(theory, experimental),
    }


def save_jwci_cache(
    storage_dir: str | Path,
    semester: str,
    theory: list[TheoryCourse],
    experimental: list[ExperimentalSession],
    first_week_monday: str = "",
) -> str:
    """写入一学期教务课表缓存，返回 updated_at。"""
    cache_path = Path(storage_dir) / JWCI_CACHE_FILE_NAME
    updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            payload = {"semesters": {}}
        if not isinstance(payload, dict):
            payload = {"semesters": {}}
        semesters = payload.setdefault("semesters", {})
        if not isinstance(semesters, dict):
            semesters = {}
            payload["semesters"] = semesters
        previous = semesters.get(semester)
        previous_week1_monday = previous.get("week1_monday") if isinstance(previous, dict) else None
        semesters[semester] = {
            "updated_at": updated_at,
            "week1_monday": first_week_monday or previous_week1_monday or None,
            "theory": [asdict(row) for row in theory],
            "experimental": [asdict(row) for row in experimental],
            "weekly": weekly_items(theory, experimental),
        }
        atomic_write_text(cache_path, json.dumps(payload, ensure_ascii=False, indent=2))
    return updated_at


def load_jwci_cache(
    storage_dir: str | Path,
    semester: str,
    first_week_monday: str = "",
) -> tuple[dict[str, list[dict]], str] | None:
    cache_path = Path(storage_dir) / JWCI_CACHE_FILE_NAME
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
    if not isinstance(payload, dict):
        return None
    semesters = payload.get("semesters", {})
    if not isinstance(semesters, dict):
        return None
    entry = semesters.get(semester)
    if not isinstance(entry, dict):
        return None
    try:
        theory = [
            TheoryCourse(**{**row, "raw_lines": tuple(row.get("raw_lines", []))})
            for row in entry.get("theory", [])
        ]
        experimental = [
            ExperimentalSession(
                **{**row, "raw_lines": tuple(row.get("raw_lines", []))}
            )
            for row in entry.get("experimental", [])
        ]
        effective_week1_monday = first_week_monday or str(entry.get("week1_monday") or "")
        return schedule_items(theory, experimental, effective_week1_monday), str(
            entry.get("updated_at") or ""
        )
    except (TypeError, ValueError, JwciParseError):
        return None


def cached_week1_monday(storage_dir: str | Path, semester: str) -> str:
    """最近一次用户提供的日历锚点；不加载课程行。"""
    cache_path = Path(storage_dir) / JWCI_CACHE_FILE_NAME
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ""
    semesters = payload.get("semesters", {}) if isinstance(payload, dict) else {}
    entry = semesters.get(semester) if isinstance(semesters, dict) else None
    return str(entry.get("week1_monday") or "") if isinstance(entry, dict) else ""


def cached_semester(storage_dir: str | Path) -> str:
    """最近一次成功缓存的教务学期。"""
    cache_path = Path(storage_dir) / JWCI_CACHE_FILE_NAME
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return ""
    semesters = payload.get("semesters", {}) if isinstance(payload, dict) else {}
    if not isinstance(semesters, dict):
        return ""
    entries = [
        (str(entry.get("updated_at") or ""), name)
        for name, entry in semesters.items()
        if isinstance(entry, dict)
    ]
    return max(entries)[1] if entries else ""


def jwci_cache_summary(storage_dir: str | Path) -> dict:
    """连接管理页展示：已缓存学期、更新时间、周锚点。"""
    cache_path = Path(storage_dir) / JWCI_CACHE_FILE_NAME
    with _cache_lock:
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"semesters": []}
    semesters = payload.get("semesters", {}) if isinstance(payload, dict) else {}
    if not isinstance(semesters, dict):
        return {"semesters": []}
    rows = [
        {
            "semester": name,
            "updated_at": str(entry.get("updated_at") or ""),
            "week1_monday": str(entry.get("week1_monday") or ""),
            "theory": len(entry.get("theory") or []),
            "experimental": len(entry.get("experimental") or []),
        }
        for name, entry in semesters.items()
        if isinstance(entry, dict)
    ]
    rows.sort(key=lambda row: row["updated_at"], reverse=True)
    return {"semesters": rows}


# ── 同步与查询 ──────────────────────────────────────────────────────────
def sync_jwci(
    storage_dir: str | Path,
    data,
    *,
    semester: str = "",
    week1_monday: str = "",
) -> dict:
    """实时拉取教务课表并写缓存。学期缺省时沿用最近缓存学期。"""
    target_semester = semester.strip() or cached_semester(storage_dir)
    if not target_semester:
        raise ConfigError("请先指定教务学期（形如 2025-2026-1）后再同步")
    schedule = data.academic.fetch_schedule(target_semester)
    theory = [
        TheoryCourse(**{**row, "raw_lines": tuple(row.get("raw_lines", []))})
        for row in schedule["theory"]
    ]
    experimental = [
        ExperimentalSession(**{**row, "raw_lines": tuple(row.get("raw_lines", []))})
        for row in schedule["experimental"]
    ]
    updated_at = save_jwci_cache(
        storage_dir, target_semester, theory, experimental, week1_monday
    )
    effective_anchor = week1_monday or cached_week1_monday(storage_dir, target_semester)
    return {
        "ok": True,
        "semester": target_semester,
        "updated_at": updated_at,
        "week1_monday": effective_anchor,
        "counts": {
            "theory": len(theory),
            "experimental": len(experimental),
        },
        "items": schedule_items(theory, experimental, effective_anchor),
    }


def query_schedule(
    storage_dir: str | Path,
    *,
    data,
    source: str = "",
    refresh: bool = False,
) -> tuple[dict, int]:
    """课表查询回退链。返回 (payload, http_status)。

    默认：智行实时 → 智行缓存 → 教务缓存；source=jwci 时只看教务缓存。
    """
    if source == "jwci":
        semester = cached_semester(storage_dir)
        if not semester:
            return {
                "ok": False,
                "error": "教务课表还没有缓存，请先在连接管理完成教务登录与同步",
                "source": "jwci",
                "items": empty_items(),
            }, 502
        cached = load_jwci_cache(storage_dir, semester)
        if cached is None:
            return {
                "ok": False,
                "error": "教务课表缓存损坏或缺少数据，请重新同步",
                "source": "jwci",
                "items": empty_items(),
            }, 502
        items, updated_at = cached
        return {
            "ok": True,
            "error": None,
            "cached": True,
            "source": "jwci",
            "semester": semester,
            "updated_at": updated_at,
            "week1_monday": cached_week1_monday(storage_dir, semester),
            "items": items,
        }, 200

    zx_error = ""
    try:
        if refresh:
            data.wecom.clear_cache()
        overview = data.wecom.term_overview()
    except AppError as exc:
        zx_error = str(exc)
    except Exception as exc:  # noqa: BLE001 - 实时链路异常不应挡缓存回退
        zx_error = f"智行课表同步异常: {type(exc).__name__}: {exc}"
    else:
        updated_at = datetime.now().astimezone().isoformat(timespec="seconds")
        cache_error = ""
        try:
            save_zx_cache(storage_dir, overview, updated_at)
        except OSError as exc:
            cache_error = f"课表已读取，但缓存写入失败: {exc}"
        return {
            "ok": True,
            "error": cache_error or None,
            "cached": False,
            "source": "zx",
            "updated_at": updated_at,
            "semester": overview.get("semester") or "",
            "week1_monday": overview.get("week1_monday") or "",
            "items": zx_items(overview),
        }, 200

    cached_zx = load_zx_cache(storage_dir)
    if cached_zx is not None:
        return {
            "ok": True,
            "error": zx_error or None,
            "cached": True,
            "source": "zx",
            "updated_at": cached_zx["saved_time"],
            "semester": cached_zx["semester"],
            "week1_monday": cached_zx["week1_monday"],
            "items": zx_items(cached_zx),
        }, 200

    semester = cached_semester(storage_dir)
    if semester:
        cached_jwci = load_jwci_cache(storage_dir, semester)
        if cached_jwci is not None:
            items, updated_at = cached_jwci
            return {
                "ok": True,
                "error": zx_error or None,
                "cached": True,
                "source": "jwci",
                "semester": semester,
                "updated_at": updated_at,
                "week1_monday": cached_week1_monday(storage_dir, semester),
                "items": items,
            }, 200

    return {
        "ok": False,
        "error": zx_error or "课表不可用：智行与教务均无数据",
        "source": "zx",
        "items": empty_items(),
    }, 502


def suggest_semester(data) -> str:
    """尽力从智行推断当前学期，作为教务同步表单的预填值；失败返回空。"""
    try:
        term = data.wecom.current_semester()
    except AppError:
        return ""
    return str((term or {}).get("semester") or "")
