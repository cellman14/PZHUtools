"""宿主内部的学习统计选课、扫描与缓存服务。

工具只能通过 ``Data`` 读摘要与详情；选课、全量扫描、进度与按老师聚合属于
宿主 UI 的职责，放在这里，不扩大工具 SDK 的方法预算。写入全部落 SQLite，
读路径不访问上游；教务课表缓存只在用户触发全量扫描时刷新。
"""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import fields
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Any

from Adapters.jwci.Src.Boot.JwciBoot import parse_week_numbers
from Capabilities.Data.StudyAnalysis import (
    classify_candidate,
    enrich_signs,
    normalize_course,
    similar_names,
    teacher_habits,
    teacher_match,
)
from Kernel.Clock import now, now_iso
from Kernel.Log import get_logger
from Kernel.exceptions import CaptchaRequired
from Models import (
    StudyCandidate,
    StudyDetail,
    StudySignRecord,
    StudySummary,
    StudyTaskPoint,
    StudyTeacherHabit,
    StudyTeacherOverview,
)

if TYPE_CHECKING:
    from Capabilities.Data import DataSources
    from Capabilities.Data.Capability import Data
    from Capabilities.Data.StudyStore import StudyStore

_log = get_logger("capabilities.data.study")
Progress = Callable[[int, int, str], None]
_MODEL_META = "selection_confirmed"
_META_LAST_FULL = "last_full_scan_at"
_META_LAST_SCAN = "last_scan_at"
_META_WARNING = "last_scan_warning"
_META_TIMETABLE = "study_timetable"
_META_TIMETABLE_AT = "study_timetable_at"
_TIMETABLE_INTERVAL = 86_400.0


def _from_row(model: type[Any], row: dict) -> Any:
    """只取模型声明的字段，容忍缓存里的多余键。"""
    allowed = {field.name for field in fields(model)}
    return model(**{key: value for key, value in row.items() if key in allowed})


def _int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default


def _float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default


def _opt_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def _opt_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def _expand_timetable(rows: list[dict], week1_monday: str) -> list[dict]:
    """教务理论课表 → 按日期的课程事件（含教师与起止时间）。"""
    try:
        monday = datetime.strptime(str(week1_monday or "").strip(), "%Y-%m-%d").date()
    except ValueError:
        return []
    events: list[dict] = []
    seen: set[tuple[str, str, str, str]] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        course = str(row.get("course") or "").strip()
        teacher = str(row.get("teacher") or "").strip()
        time_text = str(row.get("time") or "").strip()
        day_index = _int(row.get("day_index"), 0)
        if not course or "-" not in time_text or not (1 <= day_index <= 7):
            continue
        try:
            weeks = parse_week_numbers(str(row.get("weeks") or ""))
        except Exception:  # noqa: BLE001 - 坏行只跳过，不影响其它课程
            continue
        for week in weeks:
            if week < 1:
                continue
            day = monday + timedelta(days=(week - 1) * 7 + (day_index - 1))
            key = (day.isoformat(), time_text, course, teacher)
            if key in seen:
                continue
            seen.add(key)
            events.append({
                "date": key[0], "time": time_text, "course": course, "teacher": teacher,
            })
    events.sort(key=lambda item: (item["date"], item["time"], item["course"]))
    return events


class StudyService:
    """宿主侧的选课与扫描门面；``data`` 用于读课表事件，``store`` 管持久化。"""

    def __init__(self, data: "Data", sources: "DataSources", store: "StudyStore") -> None:
        self._data = data
        self._sources = sources
        self._store = store

    # ── 选课 ──────────────────────────────────────────────────────
    def selection_confirmed(self) -> bool:
        """用户是否已完成首次选课确认。"""
        return self._store.meta(_MODEL_META) == "1"

    def tracked(self) -> list[dict]:
        """已确认跟踪的课程行。"""
        return self._store.tracked()

    def candidates(self) -> list[StudyCandidate]:
        """候选课程及其状态（本学期/进行中/已完成/已结课/未知）。"""
        summaries = self._summary_rows()
        rows = self._store.candidates()
        if not rows:
            teachers = self._course_teachers()
            rows = [
                {
                    **dict(summary),
                    "teacher": teachers.get(str(summary.get("course_id") or ""), ""),
                    "ended": 1 if summary.get("ended") else 0,
                }
                for summary in summaries.values()
            ]
        names, teachers, semester = self._term_context()
        out: list[StudyCandidate] = []
        for row in rows:
            cid = str(row.get("course_id") or "")
            if not cid:
                continue
            summary = summaries.get(cid)
            ended = bool(row.get("ended"))
            name = str(row.get("name") or "")
            teacher = str(row.get("teacher") or "")
            out.append(StudyCandidate(
                course_id=cid,
                class_id=str(row.get("class_id") or ""),
                name=name,
                teacher=teacher,
                ended=ended,
                status=classify_candidate(summary, ended),
                scanned_at=str((summary or {}).get("scanned_at") or row.get("scanned_at") or ""),
                task_total=_int((summary or {}).get("task_total")),
                task_done=_int((summary or {}).get("task_done")),
                task_percent=_float((summary or {}).get("task_percent")),
                task_rank=_opt_int((summary or {}).get("task_rank")),
                class_size=_opt_int((summary or {}).get("class_size")),
                sign_total=_int((summary or {}).get("sign_total")),
                sign_attended=_int((summary or {}).get("sign_attended")),
                sign_percent=_float((summary or {}).get("sign_percent")),
                work_total=_int((summary or {}).get("work_total")),
                work_done=_int((summary or {}).get("work_done")),
                work_score=_opt_float((summary or {}).get("work_score")),
                in_term=(not ended) and self._in_term(
                    name, teacher, names, teachers, semester
                ),
            ))
        return out

    def confirm_tracked(self, course_ids: list[str]) -> int:
        """保存用户勾选的课程并标记已完成选课；返回保存的条数。"""
        candidates = {item.course_id: item for item in self.candidates()}
        rows: list[dict] = []
        for raw in course_ids:
            cid = str(raw or "").strip()
            if not cid:
                continue
            item = candidates.get(cid)
            if item is None:
                raise ValueError(f"未知课程 {cid}")
            if any(row["course_id"] == cid for row in rows):
                continue
            rows.append({
                "course_id": cid,
                "class_id": item.class_id,
                "name": item.name,
                "added_at": now_iso(),
            })
        count = self._store.set_tracked(rows)
        self._store.set_meta(_MODEL_META, "1")
        _log.info("study_tracked_saved", courses=count)
        return count

    # ── 扫描 ──────────────────────────────────────────────────────
    def scan_all(self, progress: Progress | None = None) -> int:
        """全量扫描全部课程，保存候选列表与摘要；返回快照总条数。"""
        self._refresh_timetable(force=True)
        courses = self._sources.xuexitong.courses()
        rows = [
            {
                "course_id": str(getattr(course, "course_id", "") or ""),
                "class_id": str(getattr(course, "class_id", "") or ""),
                "name": str(getattr(course, "name", "") or ""),
                "teacher": str(getattr(course, "teacher", "") or ""),
                "ended": _int(getattr(course, "state", 0)) == 1,
            }
            for course in courses
        ]
        self._store.save_candidates(rows)
        summaries = self._sources.xuexitong.study_summaries(progress=progress)
        count = self._merge(summaries, rows)
        self._store.set_meta(_META_LAST_FULL, now_iso())
        _log.info("study_full_scan_done", scanned=len(summaries), total=count)
        return count

    def scan_tracked(self, progress: Progress | None = None) -> int:
        """只扫描已跟踪且未结课的课程，并缓存签到明细；返回快照总条数。"""
        tracked = self._store.tracked()
        if not tracked:
            return 0
        self._refresh_timetable(force=False)
        summaries = self._summary_rows()
        ids = {
            str(row.get("course_id") or "")
            for row in tracked
            if not (summaries.get(str(row.get("course_id") or "")) or {}).get("ended")
        }
        if not ids:
            return 0
        rows = self._sources.xuexitong.study_batch(ids, progress=progress)
        for item in rows:
            cid = str((item.get("summary") or {}).get("course_id") or "")
            if not cid:
                continue
            previous = self._store.detail(cid) or {}
            self._store.save_detail(
                cid,
                [row for row in (item.get("sign_records") or []) if isinstance(row, dict)],
                previous.get("task_points") or [],
            )
        count = self._merge([dict(item.get("summary") or {}) for item in rows])
        warning = "部分课程未完成，可能要求验证码" if len(rows) < len(ids) else ""
        self._store.set_meta(_META_WARNING, warning)
        self._store.set_meta(_META_LAST_SCAN, now_iso())
        _log.info("study_tracked_scan_done", scanned=len(rows), total=count)
        return count

    def status(self) -> dict:
        """给状态接口用的选课与扫描摘要。"""
        tracked = self._store.tracked()
        return {
            "confirmed": self.selection_confirmed(),
            "tracked": len(tracked),
            "tracked_ids": [str(row.get("course_id") or "") for row in tracked],
            "last_full_scan_at": self._store.meta(_META_LAST_FULL),
            "last_scan_at": self._store.meta(_META_LAST_SCAN),
            "warning": self._store.meta(_META_WARNING) or "",
        }

    def _merge(self, rows: list[dict], courses: list[dict] | None = None) -> int:
        """把扫描结果按课程 ID 并入旧快照，部分扫描不清空历史。"""
        _, existing = self._store.load()
        needs_states = any("ended" not in row for row in [*existing, *rows])
        if not rows and not needs_states:
            return 0
        stamp = now_iso()
        for row in rows:
            row["scanned_at"] = stamp
        merged: dict[str, dict] = {}
        for row in existing:
            cid = str(row.get("course_id") or "")
            if cid:
                merged[cid] = row
        for row in rows:
            cid = str(row.get("course_id") or "")
            if cid:
                merged[cid] = row
        if needs_states:
            source = courses if courses is not None else self._store.candidates()
            states = {
                str(row.get("course_id") or ""): bool(row.get("ended"))
                for row in source
                if row.get("course_id")
            }
            for row in merged.values():
                cid = str(row.get("course_id") or "")
                if cid in states:
                    row["ended"] = states[cid]
        if not merged:
            return 0
        return self._store.replace(list(merged.values()), scanned_at=stamp)

    # ── 详情与聚合 ────────────────────────────────────────────────
    def read_detail(
        self, course_id: str, *, warnings: list[str] | None = None
    ) -> StudyDetail:
        """从摘要与缓存拼出详情，按课表补上签到时机与老师习惯。"""
        cid = str(course_id or "").strip()
        if not cid:
            raise ValueError("course_id 不能为空")
        summary_row = self._summary_rows().get(cid)
        if summary_row is None:
            raise ValueError(f"没有找到课程 {cid}")
        summary = _from_row(StudySummary, summary_row)
        cached = self._store.detail(cid)
        raw_signs = (cached or {}).get("sign_records") or []
        raw_tasks = (cached or {}).get("task_points") or []
        events = self._events()
        teacher = self._teacher_of(cid)
        signs_rows = enrich_signs(
            [row for row in raw_signs if isinstance(row, dict)],
            summary.name,
            events,
            teacher=teacher,
        )
        signs = [_from_row(StudySignRecord, row) for row in signs_rows]
        tasks = [
            _from_row(StudyTaskPoint, row)
            for row in raw_tasks if isinstance(row, dict)
        ]
        habits_rows = teacher_habits(
            [{**row, "course": summary.name} for row in signs_rows]
        )
        habits = [_from_row(StudyTeacherHabit, row) for row in habits_rows]
        messages = list(warnings or [])
        if cached is None:
            messages.append("这门课还没有签到明细缓存，可点「刷新这门课」实时拉取。")
        return StudyDetail(
            summary=summary,
            sign_records=signs,
            task_points=tasks,
            warnings=messages,
            habits=habits,
        )

    def refresh_detail(self, course_id: str) -> StudyDetail:
        """实时拉取单门课的摘要、签到与任务点并写缓存。"""
        cid = str(course_id or "").strip()
        if not cid:
            raise ValueError("course_id 不能为空")
        try:
            row = self._sources.xuexitong.study_detail(cid)
        except CaptchaRequired as exc:
            return self._fallback_detail(cid, exc)
        raw_summary = dict(row.get("summary") or {})
        stamp = now_iso()
        raw_summary["scanned_at"] = stamp
        self._store.upsert(raw_summary, scanned_at=stamp)
        signs = [item for item in (row.get("sign_records") or []) if isinstance(item, dict)]
        tasks = [item for item in (row.get("task_points") or []) if isinstance(item, dict)]
        self._store.save_detail(cid, signs, tasks)
        return self.read_detail(cid)

    def teachers(self) -> StudyTeacherOverview:
        """跨所有已跟踪课程按老师聚合签到习惯。"""
        summaries = self._summary_rows()
        events = self._events()
        records: list[dict] = []
        for tracked in self._store.tracked():
            cid = str(tracked.get("course_id") or "")
            name = str((summaries.get(cid) or {}).get("name") or tracked.get("name") or "")
            cached = self._store.detail(cid) or {}
            signs = [
                row for row in (cached.get("sign_records") or [])
                if isinstance(row, dict)
            ]
            records.extend(
                {**row, "course": name}
                for row in enrich_signs(
                    signs, name, events, teacher=self._teacher_of(cid)
                )
            )
        habits = [
            _from_row(StudyTeacherHabit, row) for row in teacher_habits(records)
        ]
        return StudyTeacherOverview(
            habits=habits,
            courses=len(self._store.tracked()),
            sign_total=len(records),
            unmatched=sum(
                1 for row in records if row.get("timing_phase") == "未匹配课表"
            ),
        )

    def _fallback_detail(self, course_id: str, exc: CaptchaRequired) -> StudyDetail:
        """统计接口被风控时，用缓存摘要与仍可取的签到明细返回部分详情。"""
        summary_row = self._summary_rows().get(course_id)
        if summary_row is None:
            raise exc
        warnings = ["学习通统计接口要求验证码：摘要来自每日快照，任务点明细暂不可用。"]
        cached = self._store.detail(course_id) or {}
        try:
            signs_row = self._sources.xuexitong.study_signs(course_id)
            signs = [
                row for row in (signs_row.get("sign_records") or [])
                if isinstance(row, dict)
            ]
            self._store.save_detail(
                course_id, signs, cached.get("task_points") or []
            )
        except Exception as sign_exc:  # noqa: BLE001 - 签到失败也保留缓存摘要
            _log.warning(
                "study_signs_fallback_failed",
                course_id=course_id,
                error_type=type(sign_exc).__name__,
            )
            warnings.append("签到明细暂不可用，可刷新登录态后重试。")
        return self.read_detail(course_id, warnings=warnings)

    def _summary_rows(self) -> dict[str, dict]:
        """按课程 ID 索引当前摘要快照。"""
        _, rows = self._store.load()
        return {
            str(row.get("course_id") or ""): row
            for row in rows if row.get("course_id")
        }

    # ── 课表与学期匹配 ────────────────────────────────────────────
    def _cached_timetable(self) -> list[dict]:
        """读本机缓存的教务课表事件；没有或损坏时返回空表。"""
        raw = self._store.meta(_META_TIMETABLE)
        if not raw:
            return []
        try:
            rows = json.loads(raw)
        except ValueError:
            return []
        if not isinstance(rows, list):
            return []
        return [row for row in rows if isinstance(row, dict)]

    def _timeteable_fresh(self) -> bool:
        stamp = self._store.meta(_META_TIMETABLE_AT)
        if not stamp:
            return False
        try:
            at = datetime.fromisoformat(str(stamp))
        except ValueError:
            return False
        if at.tzinfo is None:
            at = at.astimezone()
        return (now() - at).total_seconds() < _TIMETABLE_INTERVAL

    def _refresh_timetable(self, *, force: bool = False) -> list[dict]:
        """刷新教务课表缓存；拉取失败时保留已有缓存，不抛异常。"""
        cached = self._cached_timetable()
        if cached and not force and self._timeteable_fresh():
            return cached
        try:
            schedule = self._data.schedule()
            semester = str(schedule.semester or "")
            week1 = str(schedule.week1_monday or "")
            academic = getattr(self._sources, "academic", None)
            if not semester or not week1 or academic is None:
                return cached
            payload = academic.fetch_schedule(semester)
            rows = payload.get("theory") if isinstance(payload, dict) else None
            events = _expand_timetable(rows or [], week1)
            if not events:
                return cached
            self._store.set_meta(
                _META_TIMETABLE, json.dumps(events, ensure_ascii=False)
            )
            self._store.set_meta(_META_TIMETABLE_AT, now_iso())
            return events
        except Exception as exc:  # noqa: BLE001 - 教务课表可缺，不影响学习统计扫描
            _log.warning(
                "study_timetable_unavailable", error_type=type(exc).__name__
            )
            return cached

    def _events(self) -> list[dict]:
        """签到时机匹配用的课表事件：优先教务课表，再叠加智行课表。"""
        events = list(self._cached_timetable())
        try:
            events.extend(list(self._data.schedule().daily))
        except Exception as exc:  # noqa: BLE001 - 课表缓存损坏不应让统计页失败
            _log.warning("study_schedule_unavailable", error_type=type(exc).__name__)
        return events

    def _term_context(self) -> tuple[list[str], list[str], str]:
        """本学期匹配上下文：课表/待办里的课程名、教师名与本学期名。"""
        names: list[str] = []
        teachers: list[str] = []
        for event in self._events():
            course = normalize_course(str(event.get("course") or ""))
            if course:
                names.append(course)
            teacher = str(event.get("teacher") or "").strip()
            if teacher:
                teachers.append(teacher)
        try:
            for todo in self._data.todos():
                course = normalize_course(str(getattr(todo, "course", "") or ""))
                if course:
                    names.append(course)
        except Exception as exc:  # noqa: BLE001 - 待办快照缺失不影响选课
            _log.warning("study_todos_unavailable", error_type=type(exc).__name__)
        try:
            semester = normalize_course(str(self._data.schedule().semester or ""))
        except Exception:  # noqa: BLE001 - 课表不可读时不做学期名匹配
            semester = ""
        return names, teachers, semester

    @staticmethod
    def _in_term(
        name: str,
        teacher: str,
        names: list[str],
        teachers: list[str],
        semester: str,
    ) -> bool:
        """课程是否匹配到本学期课表、待办或学期名。"""
        norm_name = normalize_course(name)
        if semester:
            compact = semester.replace("-", "")
            if compact and compact in norm_name.replace("-", ""):
                return True
        if any(similar_names(norm_name, item) for item in names):
            return True
        if teacher and any(teacher_match(teacher, item) for item in teachers):
            return True
        return False

    def _course_teachers(self) -> dict[str, str]:
        """学习通课程快照里的课程 ID → 教师名；读不到时返回空表。"""
        teachers: dict[str, str] = {}
        try:
            for course in self._data.courses():
                parts = str(getattr(course, "id", "") or "").split(":")
                if len(parts) >= 4 and parts[2]:
                    teacher = str(getattr(course, "teacher", "") or "").strip()
                    if teacher and parts[2] not in teachers:
                        teachers[parts[2]] = teacher
        except Exception as exc:  # noqa: BLE001 - 课程快照不可读时教师留空
            _log.warning("study_teacher_lookup_failed", error_type=type(exc).__name__)
        return teachers

    def _teacher_of(self, course_id: str) -> str:
        """从候选课程或课程快照里找一门课的教师名；找不到返回空串。"""
        for row in self._store.candidates():
            if str(row.get("course_id") or "") == course_id:
                teacher = str(row.get("teacher") or "").strip()
                if teacher:
                    return teacher
        return self._course_teachers().get(course_id, "")


__all__ = ["StudyService"]
