"""登录路由：刷新登录态区分会话失效与上游故障，并回写登录状态。"""
from __future__ import annotations

from unittest.mock import patch

from Tests.Shell.support import ShellTestBase
from Capabilities.Accounts.models.Credential import slot
from Kernel.exceptions import AuthRequired, UpstreamError
from Shell.App import create_app

TOKEN = slot("wecom", "token")


class RefreshRouteTest(ShellTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.vault.write_payload(TOKEN, {"access_token": "synthetic-token-value"})
        self.provider = self.accounts.provider("wecom")

    def test_refresh_uses_saved_credentials_and_returns_message(self):
        with patch.object(
            self.provider,
            "refresh",
            return_value={"ok": True, "token_saved": True, "message": "智行 Token 已免扫码刷新"},
        ) as refresh:
            response = self.client.post("/api/auth/zx/refresh")
        self.assertEqual(response.status_code, 200)
        body = self.body(response)
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["message"], "智行 Token 已免扫码刷新")
        refresh.assert_called_once_with()
        status = self.body(self.client.get("/api/status"))["data"]
        self.assertEqual(status["accounts"]["zx"], "logged_in")
        self.assertIsNone(status["expiry"]["zx"])
        self.assertIsNone(status["auth_probe"])

    def test_status_exposes_expiry_metadata_and_probe(self):
        from types import SimpleNamespace

        from Capabilities.Data.AuthProbe import AuthProbe

        self.accounts.mark_expired("wecom", reason="ZxAuthError")
        probe = AuthProbe(
            SimpleNamespace(
                xuexitong=SimpleNamespace(ready=lambda: False),
                academic=SimpleNamespace(ready=lambda: False),
                wecom=SimpleNamespace(ready=lambda: True, verify_token=lambda: False),
            ),
            accounts=self.accounts,
        )
        probe.run()
        self.app.extensions["pzhutools_auth_probe"] = probe

        status = self.body(self.client.get("/api/status"))["data"]
        self.assertEqual(status["accounts"]["zx"], "expired")
        self.assertEqual(status["expiry"]["zx"]["reason"], "AuthExpired")
        self.assertEqual(status["auth_probe"]["sources"]["wecom"]["state"], "expired")
        self.assertNotIn("synthetic-token-value", str(status))

    def test_refresh_session_expired_marks_status_expired(self):
        with patch.object(
            self.provider,
            "refresh",
            side_effect=AuthRequired("登录会话已失效，请扫码更新。"),
        ):
            response = self.client.post("/api/auth/zx/refresh")
        self.assertEqual(response.status_code, 401)
        body = self.body(response)
        self.assertEqual(body["error"]["code"], "not_logged_in")
        self.assertIn("扫码登录", body["error"]["message"])
        self.assertNotIn("synthetic-token-value", str(body))
        status = self.body(self.client.get("/api/status"))["data"]
        self.assertEqual(status["accounts"]["zx"], "expired")

    def test_refresh_upstream_failure_keeps_logged_in_status(self):
        with patch.object(
            self.provider,
            "refresh",
            side_effect=UpstreamError("SSO 刷新请求失败：timeout"),
        ):
            response = self.client.post("/api/auth/zx/refresh")
        self.assertEqual(response.status_code, 502)
        body = self.body(response)
        self.assertEqual(body["error"]["code"], "upstream_error")
        status = self.body(self.client.get("/api/status"))["data"]
        self.assertEqual(status["accounts"]["zx"], "logged_in")

    def test_successful_login_wakes_probe_and_refresh_worker(self):
        from types import SimpleNamespace

        calls: list[object] = []
        probe = SimpleNamespace(kick=lambda: calls.append("probe"))
        worker = SimpleNamespace(
            on_credentials_updated=lambda source: calls.append(("worker", source))
        )
        app = create_app(
            self.accounts,
            self.sources,
            capabilities=self.capabilities,
            vault=self.vault,
            db_path=self.db,
            auth_probe=probe,
            refresh_worker=worker,
        )
        client = app.test_client()
        with patch.object(
            self.provider,
            "refresh",
            return_value={"ok": True, "token_saved": True, "message": "已刷新"},
        ):
            self.assertEqual(client.post("/api/auth/zx/refresh").status_code, 200)
        self.assertEqual(calls, ["probe", ("worker", "wecom")])

        calls.clear()
        with patch.object(
            self.provider,
            "refresh",
            side_effect=AuthRequired("登录会话已失效"),
        ):
            self.assertEqual(client.post("/api/auth/zx/refresh").status_code, 401)
        self.assertEqual(calls, [])
