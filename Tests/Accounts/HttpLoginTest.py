"""jwci 纯 HTTP 登录：表单编码、成功判定、失败/验证码/网络错误与 Cookie 存档。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import requests  # noqa: E402

from jwci.http_login import (  # noqa: E402
    JwciCaptchaRequired,
    JwciHttpLoginError,
    JwciLoginRejected,
    encode_field,
    login_via_http,
    save_session_cookies,
)
from jwci.client import JwciRequestError  # noqa: E402

LOGIN_PAGE = '<html><input id="userAccount"><a id="btn-login">登录</a></html>'
AUTH_PAGE = "<html>学期理论课表</html>"


class FakeCookie:
    def __init__(self, name, value, domain="jwci.pzhu.cn", path="/jsxsd"):
        self.name = name
        self.value = value
        self.domain = domain
        self.path = path


class FakeResponse:
    def __init__(self, text, url, status_code=200):
        self.text = text
        self.url = url
        self.status_code = status_code


class FakeSession:
    def __init__(self, get_texts, post_text, *, cookies=None, post_status=200):
        self._gets = list(get_texts)
        self._post_text = post_text
        self._post_status = post_status
        self.cookies = (
            cookies
            if cookies is not None
            else [FakeCookie("JSESSIONID", "session-1"), FakeCookie("SERVERID", "122", path="/")]
        )
        self.headers = {}
        self.posted = None
        self.closed = False

    def get(self, url, timeout=None):
        return FakeResponse(self._gets.pop(0), url)

    def post(self, url, data=None, timeout=None):
        self.posted = (url, data)
        return FakeResponse(self._post_text, url, self._post_status)

    def close(self):
        self.closed = True


class RaisingGetSession(FakeSession):
    def get(self, url, timeout=None):
        raise requests.ConnectionError("boom")


class EncodeFieldTest(unittest.TestCase):
    def test_matches_page_encode_inp_for_ascii(self):
        self.assertEqual(encode_field("test"), "dGVzdA==")
        self.assertEqual(encode_field("a"), "YQ==")


class LoginViaHttpTest(unittest.TestCase):
    def test_success_returns_authenticated_session(self):
        session = FakeSession([LOGIN_PAGE], AUTH_PAGE)
        result = login_via_http("20230001", "secret", session=session)
        self.assertIs(result, session)
        url, data = session.posted
        self.assertTrue(url.endswith("/jsxsd/xk/LoginToXk"))
        self.assertEqual(data["userAccount"], "20230001")
        self.assertEqual(data["userPassword"], "secret")
        self.assertEqual(data["loginMethod"], "LoginToXk")
        self.assertEqual(
            data["encoded"], "MjAyMzAwMDE=%%%c2VjcmV0"
        )
        self.assertFalse(session.closed, "调用方持有的会话不在这里关闭")

    def test_rejected_credentials_raise_with_server_message(self):
        page = (
            '<html><font id="showMsg"> 用户名或密码错误</font>'
            '<input id="userAccount"><a id="btn-login"></a></html>'
        )
        session = FakeSession([LOGIN_PAGE], page)
        with self.assertRaises(JwciLoginRejected) as ctx:
            login_via_http("20230001", "wrong", session=session)
        self.assertIn("用户名或密码错误", str(ctx.exception))

    def test_captcha_widget_on_login_page(self):
        session = FakeSession(
            ['<html><input name="RANDOMCODE"/></html>'], AUTH_PAGE
        )
        with self.assertRaises(JwciCaptchaRequired):
            login_via_http("20230001", "secret", session=session)
        self.assertIsNone(session.posted, "验证码页面不应提交登录表单")

    def test_captcha_message_from_server(self):
        session = FakeSession([LOGIN_PAGE], '<font id="showMsg">验证码错误</font>')
        with self.assertRaises(JwciCaptchaRequired):
            login_via_http("20230001", "secret", session=session)

    def test_success_confirmed_by_followup_get(self):
        session = FakeSession([LOGIN_PAGE, AUTH_PAGE], "<html>跳转中</html>")
        result = login_via_http("20230001", "secret", session=session)
        self.assertIs(result, session)

    def test_captcha_on_confirm_page(self):
        session = FakeSession(
            [LOGIN_PAGE, '<html><input name="RANDOMCODE"/></html>'],
            "<html>跳转中</html>",
        )
        with self.assertRaises(JwciCaptchaRequired):
            login_via_http("20230001", "secret", session=session)

    def test_network_error_raises_request_error(self):
        session = RaisingGetSession([], AUTH_PAGE)
        with self.assertRaises(JwciRequestError):
            login_via_http("20230001", "secret", session=session)

    def test_failure_closes_owned_session(self):
        session = FakeSession([LOGIN_PAGE], '<font id="showMsg">用户名或密码错误</font>')
        with patch("jwci.http_login.requests.Session", return_value=session):
            with self.assertRaises(JwciLoginRejected):
                login_via_http("20230001", "wrong")
        self.assertTrue(session.closed)

    def test_http_error_status_raises_request_error(self):
        session = FakeSession([LOGIN_PAGE], AUTH_PAGE, post_status=502)
        with self.assertRaises(JwciRequestError):
            login_via_http("20230001", "secret", session=session)


class SaveSessionCookiesTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.path = Path(self._tmp.name) / "vault" / "jwci_cookies.json"

    def test_writes_vault_shape(self):
        session = FakeSession([], "")
        count = save_session_cookies(session, self.path)
        self.assertEqual(count, 2)
        payload = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(payload["cookies"]["JSESSIONID"], "session-1")
        self.assertEqual(payload["source"], "http_login")
        self.assertTrue(payload["saved_time"])
        self.assertEqual(len(payload["cookie_details"]), 2)

    def test_empty_cookies_rejected(self):
        session = FakeSession([], "", cookies=[])
        with self.assertRaises(JwciHttpLoginError):
            save_session_cookies(session, self.path)


if __name__ == "__main__":
    unittest.main()
