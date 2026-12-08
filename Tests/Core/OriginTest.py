"""Origin：本机来源判定与 CORS 预检头（P0.6 起归 Shell）。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Shell.Origin import origin_allowed, preflight_headers  # noqa: E402


class OriginAllowedTest(unittest.TestCase):
    def test_missing_origin_is_native_client(self):
        self.assertTrue(origin_allowed(""))

    def test_local_hosts_allowed_with_any_port(self):
        for origin in ("http://127.0.0.1:8768", "http://localhost:5000",
                       "https://127.0.0.1", "http://[::1]:8768"):
            self.assertTrue(origin_allowed(origin), origin)

    def test_remote_and_opaque_origins_rejected(self):
        for origin in ("http://evil.example", "http://127.0.0.1.evil.example",
                       "https://pzhu.cn", "null"):
            self.assertFalse(origin_allowed(origin), origin)


class PreflightHeadersTest(unittest.TestCase):
    def test_shape(self):
        headers = preflight_headers("http://127.0.0.1:8768")
        self.assertEqual(headers["Access-Control-Allow-Origin"], "http://127.0.0.1:8768")
        self.assertEqual(headers["Access-Control-Allow-Methods"], "GET, POST, PUT, DELETE, OPTIONS")
        self.assertEqual(headers["Access-Control-Allow-Headers"], "Accept, Content-Type, Authorization")
        self.assertEqual(headers["Access-Control-Max-Age"], "86400")

    def test_wildcard_without_origin(self):
        self.assertEqual(preflight_headers("")["Access-Control-Allow-Origin"], "*")


if __name__ == "__main__":
    unittest.main()
