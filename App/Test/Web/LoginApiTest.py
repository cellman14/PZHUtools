"""登录与扫码 API：401 引导、账密/扫码成功写 cookie、失效/取消分支、跨站防护。

网络与浏览器调用全部打桩；Cookie 写入临时 vault，不碰真实运行数据。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import requests  # noqa: E402

import Accounts.providers.xuexitong as xuexitong_module  # noqa: E402
from Accounts.models.Credential import slot  # noqa: E402
from chaoxing.Src.Boot.ChaoxingBoot import SessionError  # noqa: E402
from Core.exceptions import ConfigError, UpstreamError  # noqa: E402
from Test.support import AppTestBase  # noqa: E402

XUEXITONG_COOKIES = slot("xuexitong", "cookies")
ACADEMIC_COOKIES = slot("academic", "cookies")
ACADEMIC_PASSWORD = slot("academic", "password")


class LoginApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.xuexitong = self.accounts.provider("xuexitong")
        self.academic = self.accounts.provider("academic")

    # ── 未登录引导 ──────────────────────────────────────────────
    def test_pending_without_cookies_returns_401_guide(self):
        r = self.client.get("/api/pending")
        self.assertEqual(r.status_code, 401)
        data = r.get_json()
        self.assertTrue(data["need_qr_refresh"])
        self.assertEqual(data["items"], [])

    def test_messages_without_cookies_returns_401_guide(self):
        r = self.client.get("/api/messages")
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.get_json()["need_qr_refresh"])

    # ── 账密登录 ────────────────────────────────────────────────
    def test_password_bad_body_rejected(self):
        r = self.client.post("/api/login/password", data="not json",
                             content_type="text/plain")
        self.assertEqual(r.status_code, 400)

    def test_password_missing_fields_rejected(self):
        r = self.client.post("/api/login/password", json={"username": "x"})
        self.assertEqual(r.status_code, 400)

    def test_password_session_error_returns_401(self):
        with patch.object(
            xuexitong_module, "login_with_password",
            side_effect=SessionError("需要验证码"),
        ):
            r = self.client.post("/api/login/password",
                                 json={"username": "u", "password": "p"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("验证码", r.get_json()["error"])
        self.assertFalse(self.vault.exists(XUEXITONG_COOKIES))

    def test_password_success_writes_cookies(self):
        session = requests.Session()
        session.cookies.set("UID", "synthetic", domain=".chaoxing.com")
        with patch.object(
            xuexitong_module, "login_with_password", return_value=session
        ) as login:
            r = self.client.post("/api/login/password",
                                 json={"username": "u", "password": "p"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["ok"])
        login.assert_called_once_with("u", "p")
        self.assertTrue(self.vault.exists(XUEXITONG_COOKIES), "成功后 cookie 落盘")

    # ── 扫码登录 ────────────────────────────────────────────────
    def test_qr_start_returns_token_and_png(self):
        with patch.object(
            xuexitong_module, "prepare_qr_login",
            return_value=(requests.Session(), "uuid-1", "enc-1", b"\x89PNG-fake"),
        ):
            r = self.client.post("/api/qr/start")
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(data["token"])
        self.assertTrue(data["qr_png"].startswith("data:image/png;base64,"))
        self.xuexitong._qr.close_all()

    def test_qr_start_failure_returns_500(self):
        with patch.object(
            xuexitong_module, "prepare_qr_login",
            side_effect=SessionError("网络不可达"),
        ):
            r = self.client.post("/api/qr/start")
        self.assertEqual(r.status_code, 500)
        self.assertIn("网络不可达", r.get_json()["error"])

    def test_qr_poll_missing_or_unknown_token(self):
        self.assertEqual(self.client.get("/api/qr/poll").status_code, 400)
        r = self.client.get("/api/qr/poll?token=nope")
        self.assertEqual(r.status_code, 400)
        self.assertIn("扫码会话", r.get_json()["error"])

    def _seed_qr(self, token="tok-1"):
        session = requests.Session()
        session.cookies.set("UID", "synthetic", domain=".chaoxing.com")
        self.xuexitong._qr.put(token, {"session": session, "uuid": "u", "enc": "e"})
        return token

    def test_qr_poll_expired_session(self):
        token = self._seed_qr()
        self.xuexitong._qr._born[token] = (
            self.xuexitong._qr._clock() - self.xuexitong._qr.ttl - 1
        )
        r = self.client.get(f"/api/qr/poll?token={token}")
        self.assertEqual(r.status_code, 400)
        self.assertIn("过期", r.get_json()["error"])

    def test_qr_poll_waiting(self):
        token = self._seed_qr()
        with patch.object(
            xuexitong_module, "poll_qr_login_once",
            return_value={"type": "1", "mes": "等待扫码"},
        ):
            r = self.client.get(f"/api/qr/poll?token={token}")
        data = r.get_json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["done"])

    def test_qr_poll_success_writes_cookies(self):
        token = self._seed_qr()
        with patch.object(
            xuexitong_module, "poll_qr_login_once", return_value={"type": "0"}
        ), patch.object(
            xuexitong_module, "is_qr_login_ok", return_value=True
        ), patch.object(
            xuexitong_module, "check_session", return_value=None
        ):
            r = self.client.get(f"/api/qr/poll?token={token}")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["done"])
        self.assertTrue(self.vault.exists(XUEXITONG_COOKIES))
        self.assertIsNone(self.xuexitong._qr.age(token), "成功后会话弹出")

    def test_qr_poll_invalid_and_cancelled(self):
        token = self._seed_qr()
        with patch.object(
            xuexitong_module, "poll_qr_login_once",
            return_value={"type": "2", "mes": "二维码失效"},
        ):
            r = self.client.get(f"/api/qr/poll?token={token}")
        self.assertTrue(r.get_json()["expired"])

        token = self._seed_qr("tok-2")
        with patch.object(
            xuexitong_module, "poll_qr_login_once",
            return_value={"type": "6", "mes": "用户取消"},
        ):
            r = self.client.get(f"/api/qr/poll?token={token}")
        self.assertTrue(r.get_json()["cancelled"])

    # ── 教务登录 ────────────────────────────────────────────────
    def test_jwci_start_rejects_partial_credentials(self):
        r = self.client.post(
            "/api/jwci/login/start", json={"username": "u"}
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("同时", r.get_json()["error"])

    def test_jwci_start_config_error_is_400(self):
        with patch.object(
            self.academic, "start", side_effect=ConfigError("教务浏览器不可用")
        ):
            r = self.client.post(
                "/api/jwci/login/start", json={"username": "u", "password": "p"}
            )
        self.assertEqual(r.status_code, 400)

    def test_jwci_start_upstream_error_is_502(self):
        with patch.object(
            self.academic, "start", side_effect=UpstreamError("驱动崩溃")
        ):
            r = self.client.post(
                "/api/jwci/login/start", json={"username": "u", "password": "p"}
            )
        self.assertEqual(r.status_code, 502)

    def test_jwci_start_success_passthrough(self):
        result = {
            "ok": True,
            "token": "jw-1",
            "message": "教务登录窗口已打开",
            "auto_login": False,
            "warning": None,
        }
        with patch.object(self.academic, "start", return_value=result):
            data = self.client.post(
                "/api/jwci/login/start", json={}
            ).get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["token"], "jw-1")

    def test_jwci_poll_missing_token(self):
        self.assertEqual(self.client.get("/api/jwci/login/poll").status_code, 400)

    def test_jwci_poll_expired_is_400(self):
        with patch.object(
            self.academic, "poll",
            return_value={"ok": False, "expired": True, "message": "教务登录等待已过期"},
        ):
            r = self.client.get("/api/jwci/login/poll?token=t")
        self.assertEqual(r.status_code, 400)
        self.assertTrue(r.get_json()["expired"])

    def test_jwci_poll_done_passthrough(self):
        with patch.object(
            self.academic, "poll",
            return_value={"ok": True, "done": True, "cookie_count": 4},
        ):
            data = self.client.get("/api/jwci/login/poll?token=t").get_json()
        self.assertTrue(data["done"])
        self.assertEqual(data["cookie_count"], 4)

    def test_delete_saved_credentials_only(self):
        self.vault.write_bytes(ACADEMIC_PASSWORD, b"cipher")
        self.vault.write_payload(ACADEMIC_COOKIES, {"cookies": {"a": "1"}})
        data = self.client.delete("/api/jwci/credentials").get_json()
        self.assertTrue(data["ok"])
        self.assertFalse(data["configured"])
        self.assertFalse(self.vault.exists(ACADEMIC_PASSWORD))
        self.assertTrue(self.vault.exists(ACADEMIC_COOKIES), "只删账密，不动 Cookie")

    # ── 跨站防护 ────────────────────────────────────────────────
    def test_cross_origin_api_rejected(self):
        r = self.client.post(
            "/api/login/password",
            json={"username": "u", "password": "p"},
            headers={"Origin": "http://evil.example"},
        )
        self.assertEqual(r.status_code, 403)

    def test_local_origin_allowed(self):
        r = self.client.get("/api/time", headers={"Origin": "http://127.0.0.1:8767"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(
            r.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:8767"
        )


if __name__ == "__main__":
    unittest.main()
