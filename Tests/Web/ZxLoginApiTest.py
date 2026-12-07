"""智行扫码 API：二维码 start/poll 的成功、等待、过期分支与凭据状态字段。

网络调用全部打桩；Cookie/token 写入临时 vault，不碰真实运行数据。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
for _path in (APP,):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from Adapters.zx.Src.Boot.ZxBoot import ZxLoginError  # noqa: E402

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Tests.support import AppTestBase  # noqa: E402

ZX_TOKEN = slot("wecom", "token")


class FakeSession:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class ZxLoginApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.wecom = self.accounts.provider("wecom")

    def _start(self, session=None) -> dict:
        context = {"session": session or FakeSession()}
        with patch(
            "Capabilities.Accounts.providers.wecom.prepare_qr_login",
            return_value=(context, b"\x89PNG-fake"),
        ):
            response = self.client.post("/api/zx/qr/start")
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_start_returns_qr_and_token(self):
        data = self._start()
        self.assertTrue(data["ok"])
        self.assertTrue(data["token"])
        self.assertTrue(data["qr_png"].startswith("data:image/png;base64,"))

    def test_start_failure_returns_500(self):
        with patch(
            "Capabilities.Accounts.providers.wecom.prepare_qr_login",
            side_effect=ZxLoginError("连不上企业微信登录页"),
        ):
            response = self.client.post("/api/zx/qr/start")
        self.assertEqual(response.status_code, 500)
        self.assertIn("连不上企业微信登录页", response.get_json()["error"])

    def test_poll_missing_or_unknown_token(self):
        self.assertEqual(self.client.get("/api/zx/qr/poll").status_code, 400)
        response = self.client.get("/api/zx/qr/poll?token=nope")
        self.assertEqual(response.status_code, 400)
        self.assertIn("扫码会话", response.get_json()["error"])

    def test_poll_waiting(self):
        token = self._start()["token"]
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "waiting", "message": "请用企业微信扫码…"},
        ):
            response = self.client.get(f"/api/zx/qr/poll?token={token}")
        data = response.get_json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["done"])
        self.assertIn("扫码", data["message"])

    def test_poll_success_writes_login_state(self):
        session = FakeSession()
        token = self._start(session)["token"]
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "success", "auth_code": "code-1"},
        ), patch(
            "Capabilities.Accounts.providers.wecom.complete_login",
            return_value={"token_saved": True, "cookie_count": 2},
        ) as complete:
            response = self.client.get(f"/api/zx/qr/poll?token={token}")
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["done"])
        self.assertTrue(data["token_saved"])
        self.assertEqual(complete.call_args.kwargs["cookies_path"], self.vault.slot_path(slot("wecom", "cookies")))
        self.assertTrue(session.closed, "完成后关闭扫码会话")

    def test_poll_expired_stops_session(self):
        token = self._start()["token"]
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "expired", "message": "二维码已失效，请重新获取。"},
        ):
            response = self.client.get(f"/api/zx/qr/poll?token={token}")
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["expired"])
        self.assertIn("失效", data["message"])

    def test_status_reports_token_slot(self):
        data = self.client.get("/api/jwci/status").get_json()
        self.assertFalse(data["zx_token_saved"])
        self.assertEqual(data["zx_token_saved_time"], "")
        self.vault.write_payload(
            ZX_TOKEN,
            {"access_token": "x", "saved_time": "2026-12-06T10:00:00+08:00"},
        )
        data = self.client.get("/api/jwci/status").get_json()
        self.assertTrue(data["zx_token_saved"])
        self.assertTrue(data["zx_token_saved_time"])

    def test_refresh_success_reports_cookie_rollover(self):
        with patch(
            "Capabilities.Accounts.providers.wecom.refresh_login",
            return_value={"token_saved": True, "cookie_refreshed": True},
        ) as refresh:
            response = self.client.post("/api/zx/refresh")
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["token_saved"])
        self.assertTrue(data["cookie_refreshed"])
        self.assertEqual(
            refresh.call_args.kwargs["cookies_path"],
            self.vault.slot_path(slot("wecom", "cookies")),
        )
        self.assertEqual(
            refresh.call_args.kwargs["token_path"], self.vault.slot_path(ZX_TOKEN)
        )

    def test_refresh_session_expired_returns_401(self):
        with patch(
            "Capabilities.Accounts.providers.wecom.refresh_login",
            side_effect=ZxLoginError("登录会话已失效，无法免扫码刷新，请扫码更新。"),
        ):
            response = self.client.post("/api/zx/refresh")
        self.assertEqual(response.status_code, 401)
        self.assertIn("扫码", response.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
