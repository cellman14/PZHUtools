"""路由快照：旧 21 条（含 /static）全部保留，新增 /api/sources 与 /api/plugins。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2]
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Accounts.Manager import AccountManager  # noqa: E402
from Accounts.storage.Vault import Vault  # noqa: E402
from Data import DataSources  # noqa: E402
from Plugin.base import create_app, get_manager  # noqa: E402

LEGACY_ROUTES = {
    ("/", "GET"),
    ("/static/<path:filename>", "GET"),
    ("/api/time", "GET"),
    ("/api/feed/sources", "GET"),
    ("/api/feed/items", "GET"),
    ("/api/feed/events", "GET"),
    ("/api/feed/sources/<path:source_key>/pull", "POST"),
    ("/api/pending", "GET"),
    ("/api/messages", "GET"),
    ("/api/schedule", "GET"),
    ("/api/jwci/status", "GET"),
    ("/api/jwci/login/start", "POST"),
    ("/api/jwci/login/poll", "GET"),
    ("/api/jwci/credentials", "DELETE"),
    ("/api/jwci/sync", "POST"),
    ("/api/news/sources", "GET"),
    ("/api/news", "GET"),
    ("/api/news/refresh", "POST"),
    ("/api/login/password", "POST"),
    ("/api/qr/start", "POST"),
    ("/api/qr/poll", "GET"),
}

NEW_ROUTES = {
    ("/api/sources", "GET"),
    ("/api/plugins", "GET"),
    ("/api/zx/qr/start", "POST"),
    ("/api/zx/qr/poll", "GET"),
    ("/api/zx/refresh", "POST"),
}

PLUGIN_KEYS = {"dashboard", "feed", "news", "schedule"}


class RouteSnapshotTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            os.environ, {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.vault = Vault(self.tmp / "data" / "vault")
        self.accounts = AccountManager(self.vault)
        self.addCleanup(self.accounts.close)
        self.app = create_app(self.accounts, DataSources(self.vault))
        self.manager = get_manager(self.app)
        self.addCleanup(self._purge_plugin_modules)

    @staticmethod
    def _purge_plugin_modules():
        for name in [n for n in sys.modules if n.startswith("pzhutools_plugin_")]:
            sys.modules.pop(name, None)

    def _routes(self) -> set[tuple[str, str]]:
        found = set()
        for rule in self.app.url_map.iter_rules():
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                found.add((rule.rule, method))
        return found

    def test_legacy_routes_preserved(self):
        missing = LEGACY_ROUTES - self._routes()
        self.assertEqual(missing, set())

    def test_new_framework_routes_present(self):
        missing = NEW_ROUTES - self._routes()
        self.assertEqual(missing, set())

    def test_all_bundled_plugins_loaded(self):
        states = {row["key"]: row["state"] for row in self.manager.report()}
        self.assertEqual(set(states), PLUGIN_KEYS)
        self.assertEqual({key for key, state in states.items() if state != "loaded"}, set())

    def test_dashboard_serves_index_and_static(self):
        client = self.app.test_client()
        page = client.get("/")
        try:
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"<!DOCTYPE", page.data[:200].upper())
        finally:
            page.close()
        asset = client.get("/static/index.html")
        try:
            self.assertEqual(asset.status_code, 200)
        finally:
            asset.close()

    def test_api_sources_and_plugins_shape(self):
        client = self.app.test_client()
        sources = client.get("/api/sources").get_json()
        self.assertTrue(sources["ok"])
        keys = {row["key"] for row in sources["items"]}
        self.assertEqual(keys, {"xuexitong", "academic", "wecom"})
        self.assertIn("accounts", sources)
        plugins = client.get("/api/plugins").get_json()
        self.assertTrue(plugins["ok"])
        self.assertEqual({row["key"] for row in plugins["items"]}, PLUGIN_KEYS)

    def test_feed_sources_served_from_plugin_storage(self):
        client = self.app.test_client()
        body = client.get("/api/feed/sources").get_json()
        self.assertTrue(body["ok"])
        keys = {row["key"] for row in body["items"]}
        self.assertEqual(keys, {"chaoxing:message", "chaoxing:todo"})
        self.assertTrue(all(row["items"] == 0 for row in body["items"]))
        self.assertEqual(body["retention_months"], 0)

    def test_unknown_api_returns_json_404(self):
        client = self.app.test_client()
        resp = client.get("/api/definitely-missing")
        self.assertEqual(resp.status_code, 404)
        self.assertFalse(resp.get_json()["ok"])


if __name__ == "__main__":
    unittest.main()
