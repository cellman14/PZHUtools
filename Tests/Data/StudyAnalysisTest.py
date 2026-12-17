"""学习统计本地分析：课表匹配、签到时机与按老师聚合（纯函数、合成数据）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.StudyAnalysis import (  # noqa: E402
    classify_candidate,
    enrich_signs,
    normalize_course,
    teacher_habits,
    timing_of,
)


EVENTS = [
    {"date": "2026-12-08", "time": "10:00-11:40", "course": "JAVA WEB应用开发实训"},
    {"date": "2026-12-08", "time": "14:00-15:40", "course": "数据结构"},
]


class StudyAnalysisTest(unittest.TestCase):
    def test_normalize_course(self):
        self.assertEqual(
            normalize_course(" JAVA WEB （实训） "),
            normalize_course("javaweb(实训)"),
        )

    def test_timing_before_during_after(self):
        self.assertEqual(timing_of("2026-12-08 09:55:00", "JAVA WEB应用开发实训", EVENTS), ("课前", 5))
        self.assertEqual(timing_of("2026-12-08 10:12:00", "JAVA WEB应用开发实训", EVENTS), ("课中", 12))
        self.assertEqual(timing_of("2026-12-08 11:50:00", "JAVA WEB应用开发实训", EVENTS), ("课后", 10))

    def test_timing_unmatched(self):
        self.assertEqual(timing_of("2026-12-09 09:55:00", "JAVA WEB应用开发实训", EVENTS), ("未匹配课表", None))
        self.assertEqual(timing_of("bad-time", "JAVA WEB应用开发实训", EVENTS), ("未匹配课表", None))

    def test_enrich_signs_keeps_input(self):
        rows = [{"active_id": "a1", "started_at": "2026-12-08 09:55:00"}]
        out = enrich_signs(rows, "JAVA WEB应用开发实训", EVENTS)
        self.assertEqual(out[0]["timing_phase"], "课前")
        self.assertEqual(out[0]["timing_minutes"], 5)
        self.assertNotIn("timing_phase", rows[0])

    def test_classify_candidate(self):
        self.assertEqual(classify_candidate(None, True), "ended")
        self.assertEqual(classify_candidate(None, False), "unknown")
        self.assertEqual(classify_candidate({"task_total": 10, "task_done": 10}, False), "completed")
        self.assertEqual(classify_candidate({"task_total": 10, "task_done": 4}, False), "active")
        self.assertEqual(classify_candidate({"sign_total": 3, "sign_attended": 3, "work_total": 0}, False), "completed")

    def test_teacher_habits_group_and_timing(self):
        records = [
            {"teacher": "张老师", "course": "课程一", "started_at": "2026-12-08 09:55:00",
             "sign_type": "二维码签到", "status": "已签", "timing_phase": "课前", "timing_minutes": 5},
            {"teacher": "张老师", "course": "课程一", "started_at": "2026-12-15 09:58:00",
             "sign_type": "二维码签到", "status": "已签", "timing_phase": "课前", "timing_minutes": 2},
            {"teacher": "李老师", "course": "课程二", "started_at": "2026-12-08 14:10:00",
             "sign_type": "位置签到", "status": "缺勤", "timing_phase": "课中", "timing_minutes": 10},
        ]
        habits = teacher_habits(records)
        self.assertEqual([item["teacher"] for item in habits], ["张老师", "李老师"])
        first = habits[0]
        self.assertEqual(first["total"], 2)
        self.assertEqual(first["methods"][0], {"label": "二维码签到", "count": 2})
        self.assertEqual(first["phases"][0], {"label": "课前", "count": 2})
        self.assertIn(first["typical_before_minutes"], (2, 5))
        self.assertEqual(first["common_starts"][0]["count"], 1)
        self.assertEqual(len(first["recent"]), 2)
        self.assertEqual(habits[1]["statuses"][0]["label"], "缺勤")


if __name__ == "__main__":
    unittest.main()
