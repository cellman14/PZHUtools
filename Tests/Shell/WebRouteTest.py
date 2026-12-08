"""Shell 的 Web 入口：构建产物、构建提示与旧路由共存。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from flask import Flask

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Shell.Web import build_blueprint  # noqa: E402


class WebRouteTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        (self.tmp / "assets").mkdir()
        (self.tmp / "index.html").write_text(
            '<!DOCTYPE html><html><body><div id="app"></div></body></html>', encoding="utf-8"
        )
        (self.tmp / "assets" / "app.css").write_text("body{}", encoding="utf-8")
        app = Flask(__name__)
        app.register_blueprint(build_blueprint(self.tmp))
        self.client = app.test_client()

    def test_index_serves_built_shell(self) -> None:
        response = self.client.get("/")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'id="app"', response.data)
        finally:
            response.close()

    def test_asset_served_from_dist(self) -> None:
        response = self.client.get("/web-assets/assets/app.css")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.data, b"body{}")
        finally:
            response.close()

    def test_missing_asset_returns_404(self) -> None:
        response = self.client.get("/web-assets/assets/missing.js")
        try:
            self.assertEqual(response.status_code, 404)
        finally:
            response.close()


class WebFallbackTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        app = Flask(__name__)
        app.register_blueprint(build_blueprint(self.tmp))
        self.client = app.test_client()

    def test_fallback_explains_build_step(self) -> None:
        response = self.client.get("/")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn("前端尚未构建".encode("utf-8"), response.data)
            self.assertIn(b"<!DOCTYPE", response.data[:120].upper())
        finally:
            response.close()


if __name__ == "__main__":
    unittest.main()
