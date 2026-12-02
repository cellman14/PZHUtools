"""登录与扫码 API：401 引导、账密/扫码成功写 cookie、失效/取消分支、跨站防护。

全部 mock 网络函数（不碰真实超星接口）；cookie 写入走临时目录。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import requests  # noqa: E402

import Boot.WebServer as web  # noqa: E402
from Import.ChaoxingSessionImport import SessionError  # noqa: E402


class LoginApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = web.app.test_client()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cookies = self.tmp / "cookies.json"

    def _url(self, path):
        return f"{path}?cookies={self.cookies}"

    # ── 未登录引导 ──────────────────────────────────────────────
    def test_pending_without_cookies_returns_401_guide(self):
        r = self.client.get(self._url("/api/pending"))
        self.assertEqual(r.status_code, 401)
        data = r.get_json()
        self.assertTrue(data["need_qr_refresh"])
        self.assertEqual(data["items"], [])

    def test_messages_without_cookies_returns_401_guide(self):
        r = self.client.get(self._url("/api/messages"))
        self.assertEqual(r.status_code, 401)
        self.assertTrue(r.get_json()["need_qr_refresh"])

    # ── 账密登录 ────────────────────────────────────────────────
    def test_password_bad_body_rejected(self):
        r = self.client.post(self._url("/api/login/password"), data="not json",
                             content_type="text/plain")
        self.assertEqual(r.status_code, 400)

    def test_password_missing_fields_rejected(self):
        r = self.client.post(self._url("/api/login/password"), json={"username": "x"})
        self.assertEqual(r.status_code, 400)

    def test_password_session_error_returns_401(self):
        with patch.object(web, "login_with_password", side_effect=SessionError("需要验证码")):
            r = self.client.post(self._url("/api/login/password"),
                                 json={"username": "u", "password": "p"})
        self.assertEqual(r.status_code, 401)
        self.assertIn("验证码", r.get_json()["error"])
        self.assertFalse(self.cookies.exists())

    def test_password_success_writes_cookies_and_resets_backoff(self):
        from Domain.Service.FeedSourceRegistry import FeedSourceRegistry
        session = requests.Session()
        session.cookies.set("UID", "synthetic", domain=".chaoxing.com")
        registry = FeedSourceRegistry(self.tmp / "sources_state.json")
        registry.register(web._feed_registry.get("chaoxing:todo"))
        registry.mark_failure("chaoxing:todo", 1_000_000.0, "登录失效")
        saved = web._feed_registry
        web._feed_registry = registry
        try:
            with patch.object(web, "login_with_password", return_value=session):
                r = self.client.post(self._url("/api/login/password"),
                                     json={"username": "u", "password": "p"})
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.get_json()["ok"])
            self.assertTrue(self.cookies.exists(), "成功后 cookie 落盘")
            status = registry.status("chaoxing:todo")
            self.assertEqual(status["failures"], 0, "登录成功重置退避")
            self.assertEqual(status["last_error"], "")
        finally:
            web._feed_registry = saved

    # ── 扫码登录 ────────────────────────────────────────────────
    def test_qr_start_returns_token_and_png(self):
        fake = (requests.Session(), "uuid-1", "enc-1", b"\x89PNG-fake")
        with patch.object(web, "prepare_qr_login", return_value=fake):
            r = self.client.post("/api/qr/start")
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(data["token"])
        self.assertTrue(data["qr_png"].startswith("data:image/png;base64,"))
        with web._qr_lock:
            web._qr_sessions.pop(data["token"], None)

    def test_qr_start_failure_returns_500(self):
        with patch.object(web, "prepare_qr_login", side_effect=SessionError("网络不可达")):
            r = self.client.post("/api/qr/start")
        self.assertEqual(r.status_code, 500)
        self.assertIn("网络不可达", r.get_json()["error"])

    def test_qr_poll_missing_or_unknown_token(self):
        self.assertEqual(self.client.get("/api/qr/poll").status_code, 400)
        self.assertEqual(self.client.get("/api/qr/poll?token=nope").status_code, 400)

    def _put_session(self, token="tok-1", age=0.0):
        import time as _time
        with web._qr_lock:
            web._qr_sessions[token] = {
                "session": requests.Session(), "uuid": "u", "enc": "e",
                "t": _time.monotonic() - age,
            }
        return token

    def test_qr_poll_expired_session(self):
        token = self._put_session(age=web.QR_SESSION_TTL + 1)
        r = self.client.get(f"/api/qr/poll?token={token}")
        self.assertEqual(r.status_code, 400)
        self.assertIn("过期", r.get_json()["error"])

    def test_qr_poll_waiting(self):
        token = self._put_session()
        try:
            with patch.object(web, "poll_qr_login_once", return_value={"type": "1", "mes": "等待扫码"}), \
                 patch.object(web, "is_qr_login_ok", return_value=False):
                r = self.client.get(f"/api/qr/poll?token={token}")
            data = r.get_json()
            self.assertTrue(data["ok"])
            self.assertFalse(data["done"])
        finally:
            with web._qr_lock:
                web._qr_sessions.pop(token, None)

    def test_qr_poll_success_writes_cookies(self):
        token = self._put_session()
        session = requests.Session()
        session.cookies.set("UID", "synthetic", domain=".chaoxing.com")
        with web._qr_lock:
            web._qr_sessions[token]["session"] = session
        try:
            with patch.object(web, "poll_qr_login_once", return_value={"type": "0"}), \
                 patch.object(web, "is_qr_login_ok", return_value=True), \
                 patch.object(web, "check_session", return_value=None):
                r = self.client.get(f"/api/qr/poll?token={token}&cookies={self.cookies}")
            self.assertEqual(r.status_code, 200)
            self.assertTrue(r.get_json()["done"])
            self.assertTrue(self.cookies.exists())
            with web._qr_lock:
                self.assertNotIn(token, web._qr_sessions, "成功后会话弹出")
        finally:
            with web._qr_lock:
                web._qr_sessions.pop(token, None)

    def test_qr_poll_invalid_and_cancelled(self):
        token = self._put_session()
        try:
            with patch.object(web, "poll_qr_login_once", return_value={"type": "2", "mes": "二维码失效"}), \
                 patch.object(web, "is_qr_login_ok", return_value=False):
                r = self.client.get(f"/api/qr/poll?token={token}")
            self.assertTrue(r.get_json()["expired"])
            token = self._put_session(token="tok-2")
            with patch.object(web, "poll_qr_login_once", return_value={"type": "6", "mes": "用户取消"}), \
                 patch.object(web, "is_qr_login_ok", return_value=False):
                r = self.client.get(f"/api/qr/poll?token={token}")
            self.assertTrue(r.get_json()["cancelled"])
        finally:
            with web._qr_lock:
                web._qr_sessions.pop("tok-1", None)
                web._qr_sessions.pop("tok-2", None)

    # ── 跨站防护 ────────────────────────────────────────────────
    def test_cross_origin_api_rejected(self):
        r = self.client.post("/api/login/password", json={"username": "u", "password": "p"},
                             headers={"Origin": "http://evil.example"})
        self.assertEqual(r.status_code, 403)

    def test_local_origin_allowed(self):
        r = self.client.get("/api/time", headers={"Origin": "http://127.0.0.1:8767"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:8767")


if __name__ == "__main__":
    unittest.main()