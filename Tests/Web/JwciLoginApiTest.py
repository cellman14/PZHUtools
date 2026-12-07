"""教务纯 HTTP 登录 API：成功、凭据错误、验证码拒绝与网络错误的状态码。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
for _path in (APP,):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.DpapiStore import DpapiStore  # noqa: E402
from Adapters.jwci.Src.Boot.JwciBoot import (  # noqa: E402
    JwciCaptchaRequired,
    JwciLoginRejected,
    JwciRequestError,
)
from Tests.support import AppTestBase  # noqa: E402


class FakeHttpSession:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class JwciHttpLoginApiTest(AppTestBase):
    def test_success_reports_done_and_saves_cookies(self):
        session = FakeHttpSession()
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http", return_value=session
        ), patch(
            "Capabilities.Accounts.providers.academic.save_session_cookies", return_value=2
        ) as save, patch.object(
            DpapiStore, "save"
        ):
            response = self.client.post(
                "/api/jwci/login/http",
                json={"username": "20230001", "password": "secret"},
            )
        data = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertTrue(data["ok"])
        self.assertTrue(data["done"])
        self.assertEqual(data["cookie_count"], 2)
        self.assertEqual(
            save.call_args.args[1],
            self.vault.slot_path(slot("academic", "cookies")),
        )
        self.assertTrue(session.closed)

    def test_partial_credentials_400(self):
        response = self.client.post(
            "/api/jwci/login/http", json={"username": "20230001"}
        )
        self.assertEqual(response.status_code, 400)

    def test_rejected_credentials_401(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciLoginRejected("用户名或密码错误"),
        ), patch.object(DpapiStore, "save"):
            response = self.client.post(
                "/api/jwci/login/http",
                json={"username": "20230001", "password": "wrong"},
            )
        self.assertEqual(response.status_code, 401)
        self.assertIn("用户名或密码错误", response.get_json()["error"])

    def test_captcha_is_400(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciCaptchaRequired("要求验证码"),
        ), patch.object(DpapiStore, "save"):
            response = self.client.post(
                "/api/jwci/login/http",
                json={"username": "20230001", "password": "secret"},
            )
        self.assertEqual(response.status_code, 400)
        self.assertIn("验证码", response.get_json()["error"])

    def test_network_error_502(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciRequestError("timeout"),
        ), patch.object(DpapiStore, "save"):
            response = self.client.post(
                "/api/jwci/login/http",
                json={"username": "20230001", "password": "secret"},
            )
        self.assertEqual(response.status_code, 502)


if __name__ == "__main__":
    unittest.main()
