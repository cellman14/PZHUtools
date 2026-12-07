"""通用工具：原子写、JSON 读写与墙上时钟。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Kernel.utils.AtomicWrite import atomic_write_text  # noqa: E402
from Kernel.utils.Json import read_json, write_json  # noqa: E402
from Kernel.utils.WallClock import format_now, now_stamp, weekday_cn  # noqa: E402


class AtomicWriteTest(unittest.TestCase):
    def test_creates_parents_and_overwrites(self):
        tmp = Path(tempfile.mkdtemp())
        path = tmp / "deep" / "dir" / "file.json"
        atomic_write_text(path, "第一版")
        self.assertEqual(path.read_text(encoding="utf-8"), "第一版")
        atomic_write_text(path, "第二版")
        self.assertEqual(path.read_text(encoding="utf-8"), "第二版")
        self.assertEqual(list(path.parent.glob("*.tmp")), [], "无残留临时文件")


class JsonTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_roundtrip_keeps_chinese(self):
        path = self.tmp / "data.json"
        write_json(path, {"标题": "公告", "items": [1, 2]})
        self.assertEqual(read_json(path), {"标题": "公告", "items": [1, 2]})
        self.assertIn("公告", path.read_text(encoding="utf-8"), "不转义为 \\uXXXX")

    def test_missing_or_corrupt_returns_default(self):
        self.assertIsNone(read_json(self.tmp / "missing.json"))
        self.assertEqual(read_json(self.tmp / "missing.json", {}), {})
        bad = self.tmp / "bad.json"
        bad.write_text("{坏档", encoding="utf-8")
        self.assertEqual(read_json(bad, []), [])


class WallClockTest(unittest.TestCase):
    def test_stamp_fields(self):
        stamp = now_stamp(datetime(2026, 3, 2, 8, 5, 9))
        self.assertEqual(stamp["date"], "2026-03-02")
        self.assertEqual(stamp["time"], "08:05:09")
        self.assertEqual(stamp["weekday"], "星期一")
        self.assertIsInstance(stamp["ts"], int)

    def test_format_and_weekday(self):
        self.assertEqual(format_now(datetime(2026, 3, 2, 8, 5, 9)),
                         "2026-03-02 08:05:09 星期一")
        self.assertEqual(weekday_cn(datetime(2026, 3, 8)), "星期日")


if __name__ == "__main__":
    unittest.main()
