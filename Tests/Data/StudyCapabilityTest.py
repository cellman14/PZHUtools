"""学习统计：选课、候选分类、分范围扫描、详情缓存与按老师聚合。

夹具全部是合成数据；临时库在用例结束时删除。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.Archive import Archive  # noqa: E402
from Capabilities.Data.Capability import Data  # noqa: E402
from Capabilities.Data.RefreshStore import RefreshStore  # noqa: E402
from Capabilities.Data.SnapshotStore import SnapshotStore  # noqa: E402
from Capabilities.Data.StudyService import StudyService  # noqa: E402
from Capabilities.Data.StudyStore import StudyStore  # noqa: E402
from Capabilities.Data.StudyWorker import StudyWorker  # noqa: E402
from Capabilities.Data.xuexitong.XuexitongSource import (  # noqa: E402
    XuexitongSource,
    _study_row,
)
from Adapters.chaoxing.courses import Course  # noqa: E402
from Adapters.chaoxing.study_stats import CourseStudy, StudyTokens  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.exceptions import CaptchaRequired  # noqa: E402
from Models import StudyDetail, StudyOverview, StudyTeacherOverview  # noqa: E402


def summary(course_id: str, name: str, *, task_done: int = 6) -> dict:
    return {
        "course_id": course_id,
        "class_id": f"class-{course_id}",
        "name": name,
        "task_total": 10,
        "task_done": task_done,
        "task_percent": task_done * 10.0,
        "task_rank": 3,
        "class_size": 30,
        "sign_total": 4,
        "sign_attended": 3,
        "sign_absent": 1,
        "sign_percent": 75.0,
        "work_total": 5,
        "work_done": 4,
        "work_score": 88.5,
        "ended": False,
    }


def sign_record() -> dict:
    return {
        "active_id": "a1",
        "name": "二维码签到",
        "teacher": "张老师",
        "started_at": "2026-12-08 10:05:00",
        "status": "已签",
        "sign_type": "二维码签到",
    }


class FakeSource:
    def __init__(self) -> None:
        self.rows = [summary("c1", "课程一"), summary("c2", "课程二", task_done=10)]
        self.course_rows = [
            SimpleNamespace(course_id="c1", class_id="class-c1", name="课程一", teacher="张老师", state=0),
            SimpleNamespace(course_id="c2", class_id="class-c2", name="课程二", teacher="李老师", state=0),
            SimpleNamespace(course_id="c3", class_id="class-c3", name="课程三", teacher="王老师", state=1),
        ]
        self.batches: list[set[str]] = []
        self.scans: list[set[str] | None] = []

    def courses(self):
        return list(self.course_rows)

    def study_summaries(self, only=None, progress=None):
        self.scans.append(set(only) if only is not None else None)
        if progress is not None:
            progress(1, 1, "课程一")
        return [dict(row) for row in self.rows if only is None or row["course_id"] in only]

    def study_batch(self, course_ids, progress=None):
        self.batches.append(set(course_ids))
        if progress is not None:
            progress(1, len(course_ids), "课程一")
        return [
            {"summary": dict(row), "sign_records": [sign_record()]}
            for row in self.rows if row["course_id"] in course_ids
        ]

    def study_detail(self, course_id: str) -> dict:
        if course_id != "c1":
            raise ValueError(f"没有找到课程 {course_id}")
        return {
            "summary": dict(self.rows[0]),
            "sign_records": [sign_record()],
            "task_points": [{
                "chapter": "第一章", "label": "1.1", "name": "视频",
                "kind": "视频", "status": "已完成", "duration": "5分钟",
                "watched": "5分钟", "complete_time": "2026-12-01 20:00",
            }],
        }

    def study_signs(self, course_id: str) -> dict:
        return {"course_id": course_id, "class_id": "class-c1", "name": "课程一",
                "sign_records": [sign_record()]}


class FakeAcademic:
    def __init__(self) -> None:
        self.rows: list[dict] = []

    def fetch_schedule(self, semester: str) -> dict:
        return {"semester": semester, "theory": list(self.rows), "experimental": []}


class StudyCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.source = FakeSource()
        self.store = StudyStore(self.db)
        self.refresh_store = RefreshStore(self.db)
        self.refresh_store.save_schedule({
            "semester": "2026-2027-1",
            "week1_monday": "2026-09-07",
            "rows": [],
        })
        self.sources = SimpleNamespace(xuexitong=self.source, academic=None, wecom=None)
        self.data = Data(
            self.sources,
            Archive(self.db),
            snapshot=SnapshotStore(self.db),
            study_store=self.store,
        )
        self.service = StudyService(self.data, self.sources, self.store)

    def test_overview_is_empty_before_selection(self):
        self.store.replace([summary("c1", "课程一")])
        self.assertIsInstance(self.data.study_overview(), StudyOverview)
        self.assertEqual(self.data.study_overview().items, [])

    def test_selected_courses_are_the_only_ones_in_overview(self):
        self.store.replace([summary("c1", "课程一"), summary("c2", "课程二")])
        self.service.confirm_tracked(["c1"])
        overview = self.data.study_overview()
        self.assertEqual([item.course_id for item in overview.items], ["c1"])
        self.assertTrue(all(item.level == "L1" for item in overview.items))

    def test_scan_all_saves_candidates_and_classifies(self):
        count = self.service.scan_all()
        self.assertGreaterEqual(count, 2)
        rows = {item.course_id: item for item in self.service.candidates()}
        self.assertEqual(rows["c1"].status, "active")
        self.assertEqual(rows["c2"].status, "completed")
        self.assertEqual(rows["c3"].status, "ended")
        self.assertTrue(rows["c3"].ended)

    def test_confirm_tracked_rejects_unknown_course(self):
        self.service.scan_all()
        with self.assertRaises(ValueError):
            self.service.confirm_tracked(["missing"])

    def test_scan_tracked_only_touches_selected_courses(self):
        self.service.scan_all()
        self.service.confirm_tracked(["c1"])
        self.service.scan_tracked()
        self.assertEqual(self.source.batches, [{"c1"}])
        self.assertEqual(len(self.store.detail("c1")["sign_records"]), 1)
        self.assertIsNone(self.store.detail("c2"))

    def test_daily_scan_preserves_cached_task_points(self):
        self.store.replace([summary("c1", "课程一")])
        self.store.set_tracked([summary("c1", "课程一")])
        self.store.save_detail("c1", [], [{
            "chapter": "第一章", "label": "1.1", "name": "视频",
            "kind": "视频", "status": "已完成", "duration": "5分钟",
            "watched": "5分钟", "complete_time": "",
        }])
        self.service.scan_tracked()
        self.assertEqual(len(self.store.detail("c1")["task_points"]), 1)

    def test_ended_tracked_course_is_not_scanned(self):
        self.store.replace([{**summary("c3", "课程三"), "ended": True}])
        self.store.set_tracked([summary("c3", "课程三")])
        self.assertEqual(self.service.scan_tracked(), 0)
        self.assertEqual(self.source.batches, [])

    def test_detail_reads_cache_and_attaches_habits(self):
        self.store.replace([summary("c1", "课程一")])
        self.store.save_detail("c1", [sign_record()], [])
        detail = self.data.study_detail("c1")
        self.assertIsInstance(detail, StudyDetail)
        self.assertEqual(detail.sign_records[0].sign_type, "二维码签到")
        self.assertEqual(detail.sign_records[0].timing_phase, "未匹配课表")
        self.assertEqual(detail.habits[0].teacher, "张老师")
        self.assertEqual(detail.habits[0].total, 1)

    def test_refresh_detail_updates_cache(self):
        self.store.replace([summary("c1", "课程一")])
        detail = self.service.refresh_detail("c1")
        self.assertEqual(len(detail.sign_records), 1)
        self.assertEqual(len(detail.task_points), 1)
        self.assertEqual(len(self.store.detail("c1")["task_points"]), 1)

    def test_captcha_fallback_keeps_cached_summary_and_signs(self):
        self.store.replace([summary("c1", "课程一")])
        self.store.save_detail("c1", [sign_record()], [])

        class BlockedSource(FakeSource):
            def study_detail(self, course_id):
                raise CaptchaRequired("学习通要求验证码")

        sources = SimpleNamespace(xuexitong=BlockedSource(), academic=None, wecom=None)
        service = StudyService(self.data, sources, self.store)
        detail = service.refresh_detail("c1")
        self.assertEqual(detail.summary.course_id, "c1")
        self.assertEqual(len(detail.sign_records), 1)
        self.assertTrue(any("验证码" in text for text in detail.warnings))

    def test_teachers_aggregates_across_tracked_courses(self):
        self.store.replace([summary("c1", "课程一"), summary("c2", "课程二")])
        self.store.set_tracked([summary("c1", "课程一"), summary("c2", "课程二")])
        self.store.save_detail("c1", [sign_record()], [])
        self.store.save_detail("c2", [{**sign_record(), "active_id": "a2"}], [])
        result = self.service.teachers()
        self.assertIsInstance(result, StudyTeacherOverview)
        self.assertEqual(result.sign_total, 2)
        self.assertEqual(result.habits[0].teacher, "张老师")
        self.assertCountEqual(result.habits[0].courses, ["课程一", "课程二"])

    def test_detail_keeps_api_one_compat_for_untracked_snapshot(self):
        self.store.replace([summary("c1", "课程一"), summary("c2", "课程二")])
        self.store.set_tracked([summary("c1", "课程一")])
        detail = self.data.study_detail("c2")
        self.assertEqual(detail.summary.course_id, "c2")

    def test_scan_backfills_ended_for_old_rows(self):
        old = summary("c3", "课程三")
        old.pop("ended")
        self.store.replace([old])
        self.service.scan_all()
        _, rows = self.store.load()
        row = next(item for item in rows if item["course_id"] == "c3")
        self.assertTrue(row["ended"])

    def test_no_task_course_is_not_completed(self):
        row = summary("c9", "活动课程")
        row.update({"task_total": 0, "task_done": 0, "task_percent": 0.0,
                    "sign_total": 5, "sign_attended": 5, "work_total": 2, "work_done": 2})
        self.store.replace([row])
        item = next(c for c in self.service.candidates() if c.course_id == "c9")
        self.assertEqual(item.status, "active")

    def test_in_term_matches_timetable(self):
        self.refresh_store.save_schedule({
            "semester": "2026-2027-1",
            "week1_monday": "2026-09-07",
            "rows": [{
                "week": 14, "day_index": 2, "date": "2026-12-08",
                "time": "10:00-11:40", "period": "1-2",
                "title": "课程一", "location": "A101",
            }],
        })
        self.service.scan_all()
        rows = {item.course_id: item for item in self.service.candidates()}
        self.assertTrue(rows["c1"].in_term)
        self.assertFalse(rows["c2"].in_term)

    def test_in_term_matches_course_name_variants(self):
        source = FakeSource()
        source.rows = [summary("c1", "形势政策2025-2026-1")]
        source.course_rows = [SimpleNamespace(
            course_id="c1", class_id="class-c1", name="形势政策2025-2026-1",
            teacher="", state=0,
        )]
        sources = SimpleNamespace(xuexitong=source, academic=None, wecom=None)
        data = Data(
            sources, Archive(self.db),
            snapshot=SnapshotStore(self.db), study_store=self.store,
        )
        service = StudyService(data, sources, self.store)
        self.refresh_store.save_schedule({
            "semester": "2026-2027-1",
            "week1_monday": "2026-09-07",
            "rows": [{
                "week": 14, "day_index": 2, "date": "2026-12-08",
                "time": "10:00-11:40", "period": "1-2",
                "title": "形势与政策", "location": "A101",
            }],
        })
        service.scan_all()
        item = next(c for c in service.candidates() if c.course_id == "c1")
        self.assertTrue(item.in_term)

    def test_candidates_fallback_teacher_uses_course_snapshot(self):
        self.store.replace([summary("c1", "形势政策2025-2026-1")])
        self.store.set_meta("study_timetable", json.dumps([{
            "date": "2026-12-08", "time": "10:00-11:40",
            "course": "完全不同的课程名", "teacher": "王老师",
        }], ensure_ascii=False))
        course = SimpleNamespace(id="chaoxing:course:c1:class-c1", teacher="王老师")
        with patch.object(self.data, "courses", return_value=[course]):
            item = next(c for c in self.service.candidates() if c.course_id == "c1")
        self.assertEqual(item.teacher, "王老师")
        self.assertTrue(item.in_term)

    def test_sign_timing_matches_name_variant(self):
        source = FakeSource()
        source.rows = [summary("c1", "形势政策2025-2026-1")]
        source.course_rows = [SimpleNamespace(
            course_id="c1", class_id="class-c1", name="形势政策2025-2026-1",
            teacher="", state=0,
        )]
        academic = FakeAcademic()
        academic.rows = [{
            "course": "形势与政策", "teacher": "",
            "day_index": 2, "time": "10:00-11:40", "weeks": "14",
        }]
        sources = SimpleNamespace(xuexitong=source, academic=academic, wecom=None)
        data = Data(
            sources, Archive(self.db),
            snapshot=SnapshotStore(self.db), study_store=self.store,
        )
        service = StudyService(data, sources, self.store)
        service.scan_all()
        self.store.save_detail(
            "c1", [{**sign_record(), "started_at": "2026-12-08 10:10:00"}], []
        )
        detail = data.study_detail("c1")
        self.assertEqual(detail.sign_records[0].timing_phase, "课中")
        self.assertEqual(detail.sign_records[0].timing_minutes, 10)

    def test_sign_timing_matches_by_teacher(self):
        source = FakeSource()
        source.rows = [summary("c1", "机器学习方法")]
        source.course_rows = [SimpleNamespace(
            course_id="c1", class_id="class-c1", name="机器学习方法",
            teacher="王老师", state=0,
        )]
        academic = FakeAcademic()
        academic.rows = [{
            "course": "实用机器学习", "teacher": "王老师",
            "day_index": 2, "time": "10:00-11:40", "weeks": "14",
        }]
        sources = SimpleNamespace(xuexitong=source, academic=academic, wecom=None)
        data = Data(
            sources, Archive(self.db),
            snapshot=SnapshotStore(self.db), study_store=self.store,
        )
        service = StudyService(data, sources, self.store)
        service.scan_all()
        self.store.save_detail("c1", [{**sign_record(), "started_at": "2026-12-08 10:10:00"}], [])
        detail = data.study_detail("c1")
        self.assertEqual(detail.sign_records[0].timing_phase, "课中")
        self.assertEqual(detail.sign_records[0].timing_minutes, 10)

    def test_unknown_course_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.data.study_detail("missing")

    def test_worker_kick_and_scan(self):
        worker = StudyWorker(self.service, interval_sec=60, start_delay_sec=0)
        self.assertTrue(worker.kick())
        worker._run_once()
        status = worker.status()
        self.assertFalse(status["scanning"])
        self.assertIsNotNone(status["last_run"])
        self.assertEqual(self.source.batches, [])

    def test_ended_flag_from_course_state(self):
        course = Course("c1", "b1", "p1", "k", "课程一", "张老师", state=1)
        study = CourseStudy(
            task_total=10, task_done=10, task_percent=100.0, task_rank=1,
            class_size=30, sign_total=4, sign_attended=4, sign_absent=0,
            sign_percent=100.0, work_total=5, work_done=5, work_score=90.0,
        )
        self.assertTrue(_study_row(course, study)["ended"])

    def test_ended_courses_are_skipped_in_source_scan(self):
        source = XuexitongSource.__new__(XuexitongSource)
        courses = [
            Course("c1", "b1", "p", "k", "进行中", "张老师", state=0),
            Course("c2", "b2", "p", "k", "已结课", "李老师", state=1),
        ]
        study = CourseStudy(
            task_total=10, task_done=6, task_percent=60.0, task_rank=3,
            class_size=30, sign_total=4, sign_attended=3, sign_absent=1,
            sign_percent=75.0, work_total=5, work_done=4, work_score=88.5,
        )
        with (
            patch.object(source, "_session", return_value=object()),
            patch(
                "Capabilities.Data.xuexitong.XuexitongSource.fetch_courses",
                return_value=courses,
            ),
            patch(
                "Capabilities.Data.xuexitong.XuexitongSource.fetch_study_tokens",
                return_value=StudyTokens("p", "j"),
            ),
            patch(
                "Capabilities.Data.xuexitong.XuexitongSource.fetch_course_study",
                return_value=study,
            ),
        ):
            rows = source.study_summaries()
        self.assertEqual([row["course_id"] for row in rows], ["c1"])


if __name__ == "__main__":
    unittest.main()
