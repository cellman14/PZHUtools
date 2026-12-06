"""ScheduleService：智行事件映射、缓存校验与三级回退链。

Data 门面用假对象注入（data.academic / data.wecom），不碰网络与凭据。
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Tests.support import plugin_module  # noqa: E402

sched = plugin_module("schedule", "ScheduleService")
from Core.config.ServerConfig import ZX_CACHE_FILE_NAME  # noqa: E402
from Core.exceptions import ConfigError, UpstreamError  # noqa: E402
from jwci.Src.Boot.JwciBoot import ExperimentalSession, TheoryCourse  # noqa: E402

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


class FakeAcademic:
    def __init__(self) -> None:
        self.schedule = {"semester": SEMESTER, "theory": [], "experimental": []}
        self.error: Exception | None = None
        self.calls: list[str] = []

    def fetch_schedule(self, semester: str) -> dict:
        self.calls.append(semester)
        if self.error is not None:
            raise self.error
        return self.schedule


class FakeWecom:
    def __init__(self) -> None:
        self.overview = zx_overview()
        self.error: Exception | None = None
        self.cleared = 0
        self.calls = 0

    def clear_cache(self) -> None:
        self.cleared += 1

    def term_overview(self) -> dict:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.overview

    def current_semester(self):
        return {"semester": SEMESTER}


class FakeData:
    def __init__(self) -> None:
        self.academic = FakeAcademic()
        self.wecom = FakeWecom()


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
        data = FakeData()
        data.academic.schedule = {
            "semester": SEMESTER,
            "theory": [asdict(theory_course())],
            "experimental": [],
        }
        result = sched.sync_jwci(
            tmp, data, semester=SEMESTER, week1_monday="2026-03-02"
        )
        self.assertEqual(data.academic.calls, [SEMESTER])
        self.assertEqual(result["counts"], {"theory": 1, "experimental": 0})
        self.assertEqual(result["week1_monday"], "2026-03-02")
        self.assertEqual(sched.cached_semester(tmp), SEMESTER)
        loaded = sched.load_jwci_cache(tmp, SEMESTER)
        self.assertIsNotNone(loaded)
        self.assertEqual(len(loaded[0]["weekly"]), 3)

    def test_requires_semester_without_cache(self):
        tmp = Path(tempfile.mkdtemp())
        with self.assertRaises(ConfigError):
            sched.sync_jwci(tmp, FakeData())


class QueryScheduleFallbackTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_realtime_zx_preferred_and_cached(self):
        data = FakeData()
        payload, status = sched.query_schedule(self.tmp, data=data)
        self.assertEqual(status, 200)
        self.assertFalse(payload["cached"])
        self.assertEqual(payload["source"], "zx")
        self.assertEqual(len(payload["items"]["daily"]), 1)
        self.assertTrue((self.tmp / ZX_CACHE_FILE_NAME).is_file())
        self.assertEqual(data.wecom.calls, 1)

    def test_refresh_clears_zx_cache_first(self):
        data = FakeData()
        sched.query_schedule(self.tmp, data=data, refresh=True)
        self.assertEqual(data.wecom.cleared, 1)

    def test_falls_back_to_zx_cache(self):
        data = FakeData()
        sched.save_zx_cache(self.tmp, zx_overview(), "2026-03-01T08:00:00+08:00")
        data.wecom.error = UpstreamError("令牌失效")
        payload, status = sched.query_schedule(self.tmp, data=data)
        self.assertEqual(status, 200)
        self.assertTrue(payload["cached"])
        self.assertEqual(payload["source"], "zx")
        self.assertIn("令牌失效", payload["error"])
        self.assertEqual(payload["updated_at"], "2026-03-01T08:00:00+08:00")

    def test_falls_back_to_jwci_cache_last(self):
        data = FakeData()
        data.academic.schedule = {
            "semester": SEMESTER,
            "theory": [asdict(theory_course())],
            "experimental": [],
        }
        sched.sync_jwci(
            self.tmp, data, semester=SEMESTER, week1_monday="2026-03-02"
        )
        data.wecom.error = UpstreamError("未登录")
        payload, status = sched.query_schedule(self.tmp, data=data)
        self.assertEqual(status, 200)
        self.assertEqual(payload["source"], "jwci")
        self.assertTrue(payload["cached"])
        self.assertEqual(payload["semester"], SEMESTER)
        self.assertTrue(payload["items"]["weekly"])

    def test_all_sources_unavailable_returns_502(self):
        data = FakeData()
        data.wecom.error = UpstreamError("未登录")
        payload, status = sched.query_schedule(self.tmp, data=data)
        self.assertEqual(status, 502)
        self.assertFalse(payload["ok"])
        self.assertIn("未登录", payload["error"])
        self.assertEqual(payload["items"], sched.empty_items())

    def test_source_jwci_reads_cache_only(self):
        data = FakeData()
        payload, status = sched.query_schedule(self.tmp, data=data, source="jwci")
        self.assertEqual(status, 502)
        self.assertEqual(data.wecom.calls, 0)

        data.academic.schedule = {"semester": SEMESTER, "theory": [], "experimental": []}
        sched.sync_jwci(self.tmp, data, semester=SEMESTER)
        payload, status = sched.query_schedule(self.tmp, data=data, source="jwci")
        self.assertEqual(status, 200)
        self.assertEqual(payload["source"], "jwci")
        self.assertEqual(data.wecom.calls, 0)


if __name__ == "__main__":
    unittest.main()
