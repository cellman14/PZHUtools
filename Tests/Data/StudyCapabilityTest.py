"""学习统计能力：快照读写、详情实时拉取与后台重扫。

夹具为合成数据；临时库在用例结束时删除。
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.Capability import Data  # noqa: E402
from Capabilities.Data.StudyStore import StudyStore  # noqa: E402
from Capabilities.Data.StudyWorker import StudyWorker  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Models import StudyDetail, StudyOverview, StudySummary  # noqa: E402


def summary(course_id: str, name: str) -> dict:
    return {
        "course_id": course_id,
        "class_id": f"class-{course_id}",
        "name": name,
        "task_total": 10,
        "task_done": 6,
        "task_percent": 60.0,
        "task_rank": 3,
        "class_size": 30,
        "sign_total": 4,
        "sign_attended": 3,
        "sign_absent": 1,
        "sign_percent": 75.0,
        "work_total": 5,
        "work_done": 4,
        "work_score": 88.5,
    }


class FakeSource:
    def __init__(self) -> None:
        self.summaries = [summary("c1", "课程一"), summary("c2", "课程二")]
        self.detail_row = {
            "summary": summary("c1", "课程一"),
            "sign_records": [{
                "active_id": "a1", "name": "二维码签到", "teacher": "张老师",
                "started_at": "2026-12-08 10:05:00", "status": "已签",
            }],
            "task_points": [{
                "chapter": "第一章", "label": "1.1", "name": "视频",
                "kind": "视频", "status": "已完成", "duration": "5分钟",
                "watched": "5分钟", "complete_time": "2026-12-01 20:00",
            }],
        }
        self.scans = 0

    def study_summaries(self) -> list[dict]:
        self.scans += 1
        return list(self.summaries)

    def study_detail(self, course_id: str) -> dict:
        if course_id != "c1":
            raise ValueError(f"没有找到课程 {course_id}")
        return self.detail_row


class StudyCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.source = FakeSource()
        self.store = StudyStore(self.db)
        sources = SimpleNamespace(xuexitong=self.source, academic=None, wecom=None)
        self.data = Data(sources, study_store=self.store)

    def test_overview_is_empty_before_first_scan(self):
        overview = self.data.study_overview()
        self.assertIsInstance(overview, StudyOverview)
        self.assertIsNone(overview.scanned_at)
        self.assertEqual(overview.items, [])

    def test_scan_writes_snapshot_and_overview_reads_it(self):
        count = self.data._scan_study()
        self.assertEqual(count, 2)
        overview = self.data.study_overview()
        self.assertEqual([item.course_id for item in overview.items], ["c1", "c2"])
        self.assertTrue(all(isinstance(item, StudySummary) for item in overview.items))
        self.assertIsNotNone(overview.scanned_at)
        self.assertTrue(all(item.level == "L1" for item in overview.items))

    def test_detail_is_typed_and_updates_snapshot(self):
        detail = self.data.study_detail("c1")
        self.assertIsInstance(detail, StudyDetail)
        self.assertEqual(detail.summary.course_id, "c1")
        self.assertEqual(len(detail.sign_records), 1)
        self.assertEqual(detail.sign_records[0].status, "已签")
        self.assertEqual(detail.task_points[0].status, "已完成")
        self.assertEqual([item.course_id for item in self.data.study_overview().items], ["c1"])

    def test_unknown_course_raises_value_error(self):
        with self.assertRaises(ValueError):
            self.data.study_detail("missing")

    def test_worker_kick_and_scan(self):
        worker = StudyWorker(self.data, interval_sec=60, start_delay_sec=0)
        self.assertTrue(worker.kick())
        worker._run_once()
        status = worker.status()
        self.assertFalse(status["scanning"])
        self.assertIsNotNone(status["last_run"])
        self.assertEqual(self.source.scans, 1)


if __name__ == "__main__":
    unittest.main()
