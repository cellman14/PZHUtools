"""宿主内部的学习统计选课、扫描与缓存服务。

工具只能通过 ``Data`` 读摘要与详情；选课、全量扫描、进度与按老师聚合属于
宿主 UI 的职责，放在这里，不扩大工具 SDK 的方法预算。写入全部落 SQLite，
读路径不访问上游。
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import fields
from typing import TYPE_CHECKING, Any

from Capabilities.Data.StudyAnalysis import (
    classify_candidate,
    enrich_signs,
    teacher_habits,
)
from Kernel.Clock import now_iso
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


def _from_row(model: type[Any], row: dict) -> Any:
    """只取模型声明的字段，容忍缓存里的多余键。"""
    allowed = {field.name for field in fields(model)}
    return model(**{key: value for key, value in row.items() if key in allowed})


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
        """候选课程及其状态（进行中/已完成/已结课/未知）。"""
        summaries = self._summary_rows()
        rows = self._store.candidates()
        if not rows:
            rows = [
                {
                    **dict(summary),
                    "teacher": "",
                    "ended": 1 if summary.get("ended") else 0,
                }
                for summary in summaries.values()
            ]
        out: list[StudyCandidate] = []
        for row in rows:
            cid = str(row.get("course_id") or "")
            if not cid:
                continue
            summary = summaries.get(cid)
            ended = bool(row.get("ended"))
            out.append(StudyCandidate(
                course_id=cid,
                class_id=str(row.get("class_id") or ""),
                name=str(row.get("name") or ""),
                teacher=str(row.get("teacher") or ""),
                ended=ended,
                status=classify_candidate(summary, ended),
                scanned_at=str((summary or {}).get("scanned_at") or row.get("scanned_at") or ""),
                task_total=int((summary or {}).get("task_total") or 0),
                task_done=int((summary or {}).get("task_done") or 0),
                task_percent=float((summary or {}).get("task_percent") or 0.0),
                sign_total=int((summary or {}).get("sign_total") or 0),
                sign_attended=int((summary or {}).get("sign_attended") or 0),
                work_total=int((summary or {}).get("work_total") or 0),
                work_done=int((summary or {}).get("work_done") or 0),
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
        courses = self._sources.xuexitong.courses()
        rows = [
            {
                "course_id": str(getattr(course, "course_id", "") or ""),
                "class_id": str(getattr(course, "class_id", "") or ""),
                "name": str(getattr(course, "name", "") or ""),
                "teacher": str(getattr(course, "teacher", "") or ""),
                "ended": int(getattr(course, "state", 0) or 0) == 1,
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
        signs_rows = enrich_signs(
            [row for row in raw_signs if isinstance(row, dict)], summary.name, events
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
                for row in enrich_signs(signs, name, events)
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

    def _events(self) -> list[dict]:
        """课表事件；课表不可用时返回空表，不阻断分析。"""
        try:
            return list(self._data.schedule().daily)
        except Exception as exc:  # noqa: BLE001 - 课表缓存损坏不应让统计页失败
            _log.warning("study_schedule_unavailable", error_type=type(exc).__name__)
            return []


__all__ = ["StudyService"]
