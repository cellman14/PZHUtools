"""应用工厂：新路由表、统一信封、no-store 与旧面板兼容层。"""
from __future__ import annotations

from Tests.Shell.support import APP, ShellTestBase
from Kernel import Schema
from Shell.App import create_app

NEW_ROUTES = {
    ("/api/health", "GET"), ("/api/status", "GET"),
    ("/api/settings", "GET"), ("/api/settings", "PUT"),
    ("/api/audit", "GET"),
    ("/api/auth/<provider>/qr/start", "POST"),
    ("/api/auth/<provider>/qr/poll", "GET"),
    ("/api/auth/<provider>/password", "POST"),
    ("/api/auth/<provider>/refresh", "POST"),
    ("/api/auth/<provider>", "DELETE"),
    ("/api/data/todos", "GET"), ("/api/data/messages", "GET"),
    ("/api/data/schedule", "GET"), ("/api/data/courses", "GET"),
    ("/api/data/news", "GET"), ("/api/data/calendar", "GET"),
    ("/api/data/study/overview", "GET"), ("/api/data/study/<course_id>", "GET"),
    ("/api/data/study/refresh", "POST"),
    ("/api/tools", "GET"), ("/api/tools/install", "POST"),
    ("/api/tools/<path:tool_id>/enable", "POST"),
    ("/api/tools/<path:tool_id>/disable", "POST"),
    ("/api/tools/<path:tool_id>", "DELETE"),
    ("/api/tools/<path:tool_id>/page/<name>", "GET"),
    ("/api/tools/<path:tool_id>/action/<name>", "POST"),
    ("/api/devices/pair/start", "POST"), ("/api/devices/pair/confirm", "POST"),
    ("/api/devices", "GET"), ("/api/devices/<device_id>", "DELETE"),
}

LEGACY_ROUTES = {
    ("/", "GET"), ("/api/time", "GET"), ("/api/sources", "GET"),
    ("/api/plugins", "GET"), ("/api/pending", "GET"), ("/api/messages", "GET"),
    ("/api/feed/items", "GET"), ("/api/qr/start", "POST"),
    ("/api/login/password", "POST"),
}


def _routes(app):
    found = set()
    for rule in app.url_map.iter_rules():
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            found.add((rule.rule, method))
    return found


class RouteTableTest(ShellTestBase):
    def test_new_routes_registered(self):
        missing = NEW_ROUTES - _routes(self.app)
        self.assertEqual(missing, set())

    def test_health_envelope(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.status_code, 200)
        body = self.body(response)
        self.assertTrue(body["ok"])
        self.assertIsNone(body["error"])
        self.assertEqual(body["data"]["status"], "ok")
        self.assertTrue(body["data"]["version"])

    def test_status_has_no_credentials(self):
        body = self.body(self.client.get("/api/status"))
        data = body["data"]
        self.assertEqual(
            set(data["accounts"]), {"chaoxing", "jwci", "zx"}
        )
        self.assertEqual(data["tools"], 0)
        self.assertEqual(data["migration"]["schema_version"], Schema.SCHEMA_VERSION)
        self.assertTrue(
            set(data["accounts"].values()) <= {"missing", "expired", "logged_in"}
        )
        for provider in data["providers"]:
            self.assertEqual(set(provider), {"id", "label", "auth"})
        self.assertNotIn("username", str(data))
        self.assertNotIn("password", str(data))

    def test_api_responses_are_no_store(self):
        response = self.client.get("/api/health")
        self.assertEqual(response.headers["Cache-Control"], "no-store")

    def test_unknown_api_and_wrong_method_use_envelope(self):
        missing = self.client.get("/api/does-not-exist")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(self.body(missing)["error"]["code"], "not_found")

        wrong = self.client.post("/api/health")
        self.assertEqual(wrong.status_code, 405)
        self.assertEqual(wrong.get_json()["error"]["message"], "请求方法不允许")

    def test_tool_id_with_slash_matches_route(self):
        response = self.client.post("/api/tools/cellman14%2Ftodo/enable")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.body(response)["error"]["code"], "tool_error")


class LegacyCompatibilityTest(ShellTestBase):
    def setUp(self):
        super().setUp()
        self.app = create_app(
            self.accounts, self.sources,
            capabilities=self.capabilities, tools=self.tools,
            vault=self.vault, db_path=self.db, plugin_root=APP / "Plugin",
        )
        self.client = self.app.test_client()

    def test_legacy_routes_preserved(self):
        missing = LEGACY_ROUTES - _routes(self.app)
        self.assertEqual(missing, set())

    def test_dashboard_index_still_served(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"<!DOCTYPE", response.data[:200].upper())

    def test_legacy_time_response_is_not_envelope(self):
        body = self.client.get("/api/time").get_json()
        self.assertTrue(body["ok"])
        self.assertIn("iso", body)
        self.assertNotIn("meta", body)
