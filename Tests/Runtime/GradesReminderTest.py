"""成绩工具的新成绩自动提醒：基线、去重、分数更新与页面提醒。"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Notify import list_notifications  # noqa: E402
from Capabilities.Storage import Storage  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Models import Grade  # noqa: E402
from Runtime.Toolbox import build_toolbox  # noqa: E402

TOOL_ID = "pzhutools/grades"


def _grade(semester: str, code: str, course: str, score: str, credits=3.0, gpa=3.0) -> Grade:
    return Grade(
        id=f"jwci:grade:{semester}:{code}:{score}",
        semester=semester,
        course_code=code,
        course=course,
        score=score,
        credits=credits,
        gpa=gpa,
    )


class FakeAccounts:
    def __init__(self, state: str = "logged_in") -> None:
        self.state = state

    def status(self, provider: str) -> str:
        return self.state

    def providers(self) -> list:
        return []


class FakeData:
    def __init__(self, grades: list[Grade] | None = None) -> None:
        self.grades_list = list(grades or [])

    def grades(self, semester: str | None = None) -> list[Grade]:
        if semester:
            return [item for item in self.grades_list if item.semester == semester]
        return list(self.grades_list)


class GradesReminderTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            "os.environ", {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._purge)
        self.db = self.tmp / "data" / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.accounts = FakeAccounts()
        self.data = FakeData()
        self.toolbox = build_toolbox(
            {"accounts": self.accounts, "data": self.data},
            roots=APP / "BuiltinTools",
            include=("grades",),
            db_path=self.db,
        )
        self.toolbox.runtime.load_all()
        self.addCleanup(self.toolbox.runtime.teardown_all)

    @staticmethod
    def _purge() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    def _storage(self) -> Storage:
        return Storage(TOOL_ID, ("kv",))

    def _run_job(self) -> None:
        jobs = self.toolbox.scheduler.jobs(TOOL_ID)
        self.assertEqual(len(jobs), 1)
        jobs[0].fn()

    def test_first_run_builds_baseline_without_notifying(self):
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()
        self.assertEqual(list_notifications(self.db), [])
        seen = self._storage().kv.get("seen_grades")
        self.assertEqual(seen, ["jwci:grade:2025-2026-1:C1:84"])

    def test_new_grade_notifies_once_and_shows_page_banner(self):
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()

        self.data.grades_list.append(_grade("2025-2026-1", "C2", "线性代数", "92", 4.0, 3.8))
        self._run_job()

        items = list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertIn("新成绩", items[0]["title"])
        self.assertIn("线性代数", items[0]["title"])
        self.assertIn("92", items[0]["title"])
        self.assertEqual(items[0]["level"], "success")
        self.assertIn("2025-2026-1 · 线性代数：92", items[0]["body"])
        self.assertIn("4 学分", items[0]["body"])
        # 正文不落盘：审计详情里没有课程名与分数
        conn = Sqlite.connect(self.db)
        try:
            row = conn.execute(
                "SELECT detail FROM audit_log WHERE action = 'notify'"
            ).fetchone()
        finally:
            conn.close()
        self.assertNotIn("线性代数", row[0])
        self.assertEqual(
            json.loads(row[0])["body_length"], len(items[0]["body"])
        )

        self._run_job()
        self.assertEqual(len(list_notifications(self.db)), 1, "同一成绩不重复提醒")

        page = self.toolbox.runtime.invoke_page(TOOL_ID, "index")
        card = next(block for block in page["blocks"] if block["type"] == "card")
        self.assertEqual(card["title"], "新增成绩")
        list_block = next(block for block in card["blocks"] if block["type"] == "list")
        self.assertEqual(list_block["items"][0]["title"], "线性代数 · 92")
        button = next(block for block in card["blocks"] if block["type"] == "button")
        self.assertEqual(
            self.toolbox.runtime.invoke_action(TOOL_ID, button["action"]), {"reload": True}
        )
        page = self.toolbox.runtime.invoke_page(TOOL_ID, "index")
        self.assertFalse(any(block["type"] == "card" for block in page["blocks"]))

    def test_score_update_counts_as_new_grade_and_replaces_pending(self):
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "90")]
        self._run_job()
        items = list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertIn("数据结构", items[0]["title"])
        self.assertIn("90", items[0]["title"])
        pending = self._storage().kv.get("new_grades")
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["score"], "90")
        page = self.toolbox.runtime.invoke_page(TOOL_ID, "index")
        card = next(block for block in page["blocks"] if block["type"] == "card")
        list_block = next(block for block in card["blocks"] if block["type"] == "list")
        self.assertEqual([item["title"] for item in list_block["items"]], ["数据结构 · 90"])

    def test_empty_snapshot_then_first_grades_builds_baseline_without_notifying(self):
        self._run_job()
        self.assertIsNone(self._storage().kv.get("seen_grades"))
        self.data.grades_list = [
            _grade("2025-2026-1", "C1", "数据结构", "84"),
            _grade("2025-2026-1", "C2", "线性代数", "92"),
        ]
        self._run_job()
        self.assertEqual(list_notifications(self.db), [])
        self.assertEqual(
            self._storage().kv.get("seen_grades"),
            ["jwci:grade:2025-2026-1:C1:84", "jwci:grade:2025-2026-1:C2:92"],
        )
        self.data.grades_list.append(_grade("2025-2026-1", "C3", "概率论", "88"))
        self._run_job()
        items = list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertIn("概率论", items[0]["title"])

    def test_notify_failure_keeps_baseline_and_does_not_repeat(self):
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()
        self.data.grades_list.append(_grade("2025-2026-1", "C2", "线性代数", "92"))
        record = self.toolbox.runtime.get(TOOL_ID)
        notify = record.capabilities["notify"]
        with mock.patch.object(notify, "send", side_effect=RuntimeError("notify boom")):
            self._run_job()
        self.assertEqual(list_notifications(self.db), [])
        seen = self._storage().kv.get("seen_grades")
        self.assertIn("jwci:grade:2025-2026-1:C2:92", seen)
        pending = self._storage().kv.get("new_grades")
        self.assertEqual([row["course"] for row in pending], ["线性代数"])
        # 下一次检测不会因为上次通知失败而重复发送
        self._run_job()
        self.assertEqual(list_notifications(self.db), [])

    def test_concurrent_checks_only_notify_once(self):
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()
        self.data.grades_list.append(_grade("2025-2026-1", "C2", "线性代数", "92"))
        job = self.toolbox.scheduler.jobs(TOOL_ID)[0]
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(lambda _: job.fn(), range(2)))
        self.assertEqual(len(list_notifications(self.db)), 1)

    def test_logged_out_empty_snapshot_does_not_seed_baseline(self):
        self.accounts.state = "missing"
        self._run_job()
        self.assertIsNone(self._storage().kv.get("seen_grades"))
        self.accounts.state = "logged_in"
        self.data.grades_list = [_grade("2025-2026-1", "C1", "数据结构", "84")]
        self._run_job()
        self.assertEqual(list_notifications(self.db), [])
        self.assertEqual(
            self._storage().kv.get("seen_grades"),
            ["jwci:grade:2025-2026-1:C1:84"],
        )


if __name__ == "__main__":
    unittest.main()
