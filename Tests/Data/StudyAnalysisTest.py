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
    similar_names,
    teacher_habits,
    teacher_match,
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

    def test_similar_names_tolerates_name_differences(self):
        pairs = [
            ("形势政策2025-2026-1", "形势与政策"),
            ("Linux操作系统原理及应用", "Linux操作系统原理及实训"),
            ("机器学习方法", "实用机器学习"),
            ("算法设计与分析实验", "算法设计与分析课程实验"),
            ("线性代数（大数据专业）", "线性代数"),
            ("中国近现代史纲要（2024-2025学年第二学期）", "中国近现代史纲要"),
            ("中国近现代史纲要2024-2025学年第二学期", "中国近现代史纲要"),
            ("大学物理1:2024-2025-1", "大学物理1"),
        ]
        for left, right in pairs:
            self.assertTrue(similar_names(left, right), f"{left} 应匹配 {right}")

    def test_similar_names_rejects_different_courses(self):
        self.assertFalse(similar_names("Java程序设计", "JAVA WEB应用开发实训"))
        self.assertFalse(similar_names("大学英语1", "大学英语2"))
        self.assertFalse(similar_names("C实验", "C语言程序设计实验"))

    def test_teacher_match_handles_lists_and_titles(self):
        self.assertTrue(teacher_match("胡敏", "林宗兵副教授,胡敏讲师（高校）"))
        self.assertTrue(teacher_match("林宗兵、胡敏", "林宗兵副教授,胡敏讲师（高校）"))
        self.assertFalse(teacher_match("林宗兵", "胡敏讲师（高校）"))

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

    def test_timing_matches_by_teacher_when_name_differs(self):
        events = [
            {"date": "2026-12-08", "time": "10:00-11:40", "course": "实用机器学习", "teacher": "王老师"},
            {"date": "2026-12-08", "time": "14:00-15:40", "course": "数据结构", "teacher": "张老师"},
        ]
        self.assertEqual(
            timing_of("2026-12-08 10:10:00", "机器学习方法", events, teacher="王老师"),
            ("课中", 10),
        )

    def test_timing_matches_name_variant_without_teacher(self):
        events = [
            {"date": "2026-12-08", "time": "10:00-11:40", "course": "形势与政策", "teacher": ""},
            {"date": "2026-12-08", "time": "10:00-11:40", "course": "数据结构", "teacher": ""},
        ]
        self.assertEqual(
            timing_of("2026-12-08 10:10:00", "形势政策2025-2026-1", events),
            ("课中", 10),
        )

    def test_timing_falls_back_to_nearest_time(self):
        events = [
            {"date": "2026-12-08", "time": "10:00-11:40", "course": "完全不同的标题", "teacher": "老师甲"},
        ]
        self.assertEqual(
            timing_of("2026-12-08 09:55:00", "某门课", events, teacher="老师乙"),
            ("课前", 5),
        )
        self.assertEqual(
            timing_of("2026-12-08 20:00:00", "某门课", events, teacher="老师乙"),
            ("未匹配课表", None),
        )

    def test_classify_candidate(self):
        self.assertEqual(classify_candidate(None, True), "ended")
        self.assertEqual(classify_candidate(None, False), "unknown")
        self.assertEqual(classify_candidate({"task_total": 10, "task_done": 10}, False), "completed")
        self.assertEqual(classify_candidate({"task_total": 10, "task_done": 4}, False), "active")
        self.assertEqual(
            classify_candidate({"task_total": 0, "sign_total": 3, "sign_attended": 3, "work_total": 1, "work_done": 1}, False),
            "active",
        )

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
