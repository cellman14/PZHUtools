"""新 API 契约：数据级别、错误码、设置白名单与未开放端点。"""
from __future__ import annotations

from Tests.Shell.support import ShellTestBase


class DataApiTest(ShellTestBase):
    def test_todos_empty_without_login_and_marked_l1(self):
        response = self.client.get("/api/data/todos")
        self.assertEqual(response.status_code, 200)
        body = self.body(response)
        self.assertEqual(body["data"], [])
        self.assertEqual(body["meta"]["level"], "L1")

    def test_news_is_l0(self):
        body = self.body(self.client.get("/api/data/news"))
        self.assertEqual(body["meta"]["level"], "L0")
        self.assertIsInstance(body["data"], list)

    def test_schedule_is_single_l1_model(self):
        body = self.body(self.client.get("/api/data/schedule?week=3"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(set(body["data"]), {
            "semester", "week1_monday", "weekly", "daily", "reason", "level"
        })

    def test_bad_limit_returns_invalid_request(self):
        response = self.client.get("/api/data/messages?limit=oops")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "invalid_request")

    def test_unknown_provider_is_not_found(self):
        response = self.client.get("/api/auth/nope/qr/poll?token=x")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(self.body(response)["error"]["code"], "not_found")


class SettingsApiTest(ShellTestBase):
    def test_defaults_then_update(self):
        before = self.body(self.client.get("/api/settings"))["data"]
        self.assertFalse(before["lan_enabled"])
        response = self.client.put("/api/settings", json={"lan_enabled": True})
        self.assertEqual(response.status_code, 200)
        after = self.body(self.client.get("/api/settings"))["data"]
        self.assertTrue(after["lan_enabled"])

    def test_sensitive_key_rejected(self):
        response = self.client.put("/api/settings", json={"password": "x"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.body(response)["error"]["code"], "forbidden_level")

    def test_unknown_key_rejected(self):
        response = self.client.put("/api/settings", json={"anything": 1})
        self.assertEqual(response.status_code, 400)

    def test_audit_is_envelope_list(self):
        body = self.body(self.client.get("/api/audit"))
        self.assertEqual(body["data"], [])


class ToolsApiTest(ShellTestBase):
    def test_install_returns_tool_error(self):
        response = self.client.post("/api/tools/install", json={"url": "x"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.body(response)["error"]["code"], "tool_error")

    def test_unknown_tool_returns_tool_error(self):
        response = self.client.get("/api/tools/cellman14%2Ftodo/page/main")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.body(response)["error"]["code"], "tool_error")

    def test_list_tools_is_envelope(self):
        body = self.body(self.client.get("/api/tools"))
        self.assertEqual(body["data"], {"items": []})
