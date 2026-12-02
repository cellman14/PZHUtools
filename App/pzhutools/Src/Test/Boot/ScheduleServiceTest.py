"""ScheduleService：智行事件映射、缓存校验与三级回退链。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import Boot.ScheduleService as sched  # noqa: E402
from Config.Boot.Program.ServerConfig import ZX_CACHE_FILE_NAME  # noqa: E402
from Import.JwciImport import ExperimentalSession, TheoryCourse  # noqa: E402
from Import.ZxSchedule import ZxScheduleError  # noqa: E402

SEMESTER = "2025-2026-2"


def zx_row(**overrides) -> dict:
    row = {
        "week": 3,
        "day_index": 1,
        "day": "星期一",
        "date": "2026-03-16",
        "time": "08:00-09:40",
        "title": "高等数学",
        "location": "A101",
    }
    row.update(overrides)
    return row


def zx_overview(rows=None) -> dict:
    return {
        "semester": SEMESTER,
        "week1_monday": "2026-03-02",
        "start_date": "2026-03-02",
        "end_date": "2026-07-05",
        "rows": [zx_row()] if rows is None else rows,
    }


def theory_course(**overrides) -> TheoryCourse:
    data = {
        "semester": SEMESTER,
        "day_index": 2,
        "day": "星期二",
        "period": "第一节",
        "time": "08:00-09:40",
        "course": "线性代数",
        "teacher": "李老师",
        "weeks": "1-2,4",
        "room": "B202",
        "raw_lines": (),
    }
    data.update(overrides)
    return TheoryCourse(**data)


class ZxItemsTest(unittest.TestCase):
    def test_maps_event_to_daily_and_weekly(self):
        items = sched.zx_items(zx_overview())
        self.assertEqual(items["theory"], [])
        self.assertEqual(items["experimental"], [])
        daily = items["daily"][0]
        self.assertEqual(daily["source"], "zx")
        self.assertEqual(daily["period"], "第一节")
        self.assertEqual(daily["sections"], "01-02")
        self.assertEqual(daily["date"], "2026-03-16")
        weekly = items["weekly"][0]
        self.assertEqual(weekly["time"], "08:00-09:40")
        self.assertEqual(weekly["period"], "第一节")
        self.assertEqual(weekly["course"], "高等数学")

    def test_cross_slot_event_expands_to_each_slot(self):
        items = sched.zx_items(zx_overview([zx_row(time="08:00-11:50")]))
        self.assertEqual(len(items["daily"]), 1)
        self.assertEqual(
            [row["period"] for row in items["weekly"]], ["第一节", "第二节"]
        )

    def test_invalid_rows_skipped(self):
        items = sched.zx_items(
            zx_overview([zx_row(week=0), {"week": "x"}, zx_row()])
        )
        self.assertEqual(len(items["daily"]), 1)


class ZxCacheTest(unittest.TestCase):
    def test_roundtrip(self):
        tmp = Path(tempfile.mkdtemp())
        sched.save_zx_cache(tmp, zx_overview(), "2026-03-01T08:00:00+08:00")
        cached = sched.load_zx_cache(tmp)
        self.assertEqual(cached["semester"], SEMESTER)
        self.assertEqual(cached["week1_monday"], "2026-03-02")
        self.assertEqual(len(cached["rows"]), 1)

    def test_empty_rows_do_not_overwrite(self):
        tmp = Path(tempfile.mkdtemp())
        sched.save_zx_cache(tmp, zx_overview(), "t1")
        sched.save_zx_cache(tmp, zx_overview(rows=[]), "t2")
        cached = sched.load_zx_cache(tmp)
        self.assertEqual(cached["saved_time"], "t1")

    def test_missing_anchor_rejected(self):
        tmp = Path(tempfile.mkdtemp())
        sched.save_zx_cache(tmp, zx_overview(), "t1")
        path = tmp / ZX_CACHE_FILE_NAME
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["week1_monday"] = ""
        path.write_text(json.dumps(payload), encoding="utf-8")
        self.assertIsNone(sched.load_zx_cache(tmp))


class WeeklyItemsTest(unittest.TestCase):
    def test_expands_weeks_and_tags_source(self):
        theory = [theory_course()]
        experimental = [
            ExperimentalSession(
                semester=SEMESTER,
                week=5,
                day_index=3,
                day="星期三",
                period="第五节",
                course="大学物理实验",
                experiment="光学",
                class_name="1班",
                course_code="12345678",
                room="实验楼301",
                sections="9-10",
                raw_lines=(),
                time="19:40-21:20",
            )
        ]
        rows = sched.weekly_items(theory, experimental)
        self.assertEqual([row["week"] for row in rows], [1, 2, 4, 5])
        self.assertEqual(rows[0]["source"], "theory")
        self.assertEqual(rows[-1]["source"], "experimental")
        self.assertEqual(rows[-1]["time"], "19:40-21:20")


class SyncJwciTest(unittest.TestCase):
    def test_writes_cache_and_counts(self):
        tmp = Path(tempfile.mkdtemp())
        fetched = {"theory": [theory_course()], "experimental": []}
        with patch.object(sched, "fetch_schedule", return_value=fetched) as fake:
            result = sched.sync_jwci(
                tmp, "cookies.json", semester=SEMESTER, week1_monday="2026-03-02"
            )
        fake.assert_called_once_with("cookies.json", SEMESTER)
        self.assertEqual(result["counts"], {"theory": 1, "experimental": 0})
        self.assertEqual(result["week1_monday"], "2026-03-02")
        self.assertEqual(sched.cached_semester(tmp), SEMESTER)
        loaded = sched.load_jwci_cache(tmp, SEMESTER)
        self.assertIsNotNone(loaded)
        self.assertEqual(len(loaded[0]["weekly"]), 3)

    def test_requires_semester_without_cache(self):
        tmp = Path(tempfile.mkdtemp())
        with self.assertRaises(ValueError):
            sched.sync_jwci(tmp, "cookies.json")


class QueryScheduleFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_realtime_zx_preferred_and_cached(self):
        with patch.object(
            sched, "zx_term_overview", return_value=zx_overview()
        ) as fake:
            payload, status = sched.query_schedule(self.tmp, zx_token_path="token.json")
        self.assertEqual(status, 200)
        self.assertFalse(payload["cached"])
        self.assertEqual(payload["source"], "zx")
        self.assertEqual(len(payload["items"]["daily"]), 1)
        self.assertTrue((self.tmp / ZX_CACHE_FILE_NAME).is_file())
        fake.assert_called_once_with("token.json")

    def test_refresh_clears_zx_cache_first(self):
        with patch.object(sched, "zx_clear_cache") as clear_fake, patch.object(
            sched, "zx_term_overview", return_value=zx_overview()
        ):
            sched.query_schedule(self.tmp, zx_token_path="token.json", refresh=True)
        clear_fake.assert_called_once_with("token.json")

    def test_falls_back_to_zx_cache(self):
        sched.save_zx_cache(self.tmp, zx_overview(), "2026-03-01T08:00:00+08:00")
        with patch.object(
            sched, "zx_term_overview", side_effect=ZxScheduleError("令牌失效")
        ):
            payload, status = sched.query_schedule(self.tmp, zx_token_path="token.json")
        self.assertEqual(status, 200)
        self.assertTrue(payload["cached"])
        self.assertEqual(payload["source"], "zx")
        self.assertIn("令牌失效", payload["error"])
        self.assertEqual(payload["updated_at"], "2026-03-01T08:00:00+08:00")

    def test_falls_back_to_jwci_cache_last(self):
        with patch.object(
            sched, "fetch_schedule", return_value={"theory": [theory_course()], "experimental": []}
        ):
            sched.sync_jwci(
                self.tmp, "cookies.json", semester=SEMESTER, week1_monday="2026-03-02"
            )
        with patch.object(
            sched, "zx_term_overview", side_effect=ZxScheduleError("未登录")
        ):
            payload, status = sched.query_schedule(self.tmp, zx_token_path="token.json")
        self.assertEqual(status, 200)
        self.assertEqual(payload["source"], "jwci")
        self.assertTrue(payload["cached"])
        self.assertEqual(payload["semester"], SEMESTER)
        self.assertTrue(payload["items"]["weekly"])

    def test_all_sources_unavailable_returns_502(self):
        with patch.object(
            sched, "zx_term_overview", side_effect=ZxScheduleError("未登录")
        ):
            payload, status = sched.query_schedule(self.tmp, zx_token_path="token.json")
        self.assertEqual(status, 502)
        self.assertFalse(payload["ok"])
        self.assertIn("未登录", payload["error"])
        self.assertEqual(payload["items"], sched.empty_items())

    def test_source_jwci_reads_cache_only(self):
        with patch.object(sched, "zx_term_overview") as zx_fake:
            payload, status = sched.query_schedule(
                self.tmp, zx_token_path="token.json", source="jwci"
            )
        self.assertEqual(status, 502)
        zx_fake.assert_not_called()

        with patch.object(
            sched, "fetch_schedule", return_value={"theory": [], "experimental": []}
        ):
            sched.sync_jwci(self.tmp, "cookies.json", semester=SEMESTER)
        with patch.object(sched, "zx_term_overview") as zx_fake:
            payload, status = sched.query_schedule(
                self.tmp, zx_token_path="token.json", source="jwci"
            )
        self.assertEqual(status, 200)
        self.assertEqual(payload["source"], "jwci")
        zx_fake.assert_not_called()


if __name__ == "__main__":
    unittest.main()
