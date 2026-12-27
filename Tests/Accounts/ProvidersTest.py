"""provider：扫码/账密登录流程与凭据落盘（网络调用全部打桩）。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
for path in (APP,):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.providers.academic import AcademicProvider  # noqa: E402
from Capabilities.Accounts.providers.wecom import WecomProvider  # noqa: E402
from Capabilities.Accounts.providers.xuexitong import XuexitongProvider  # noqa: E402
from Capabilities.Accounts.storage.DpapiStore import DpapiStore  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Adapters.chaoxing.Src.Boot.ChaoxingBoot import SessionError  # noqa: E402
from Kernel.exceptions import AuthRequired, ConfigError, UpstreamError  # noqa: E402
from Adapters.jwci.Src.Boot.JwciBoot import (  # noqa: E402
    JwciCaptchaRequired,
    JwciHttpLoginError,
    JwciLoginRejected,
    JwciRequestError,
)
from Adapters.zx.Src.Boot.ZxBoot import ZxLoginError, ZxSessionExpired  # noqa: E402

XUEXITONG_COOKIES = slot("xuexitong", "cookies")
ACADEMIC_COOKIES = slot("academic", "cookies")


class FakeHttpLoginSession:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class ProviderCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = Vault(Path(self._tmp.name))


class XuexitongProviderTest(ProviderCase):
    def make(self) -> XuexitongProvider:
        return XuexitongProvider(self.vault)

    def test_qr_start_returns_data_url(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "uuid", "enc", b"\x89PNG-rest"),
        ):
            result = provider.start("qr")
        self.assertTrue(result["ok"])
        self.assertTrue(result["token"])
        self.assertTrue(result["qr_png"].startswith("data:image/png;base64,"))

    def test_qr_poll_success_saves_cookies(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "uuid", "enc", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Capabilities.Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"status": True},
        ), patch("Capabilities.Accounts.providers.xuexitong.check_session"), patch(
            "Capabilities.Accounts.providers.xuexitong.save_session_to_cookies_file"
        ) as save:
            result = provider.poll(token)
        self.assertEqual(result, {"ok": True, "done": True})
        self.assertEqual(save.call_args.args[1], self.vault.slot_path(XUEXITONG_COOKIES))
        with self.assertRaises(ConfigError):
            provider.poll(token)

    def test_qr_poll_expired_and_cancelled(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Capabilities.Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "2", "mes": "二维码已失效"},
        ):
            self.assertTrue(provider.poll(token)["expired"])

        with patch(
            "Capabilities.Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Capabilities.Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "6", "mes": "用户取消"},
        ):
            self.assertTrue(provider.poll(token)["cancelled"])

    def test_qr_poll_waiting_message(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Capabilities.Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "4", "mes": "未扫描"},
        ):
            result = provider.poll(token)
        self.assertEqual(result, {"ok": True, "done": False, "message": "未扫描"})

    def test_password_login_requires_fields(self):
        with self.assertRaises(ConfigError):
            self.make().start("password", username="u")

    def test_password_login_maps_session_error(self):
        with patch(
            "Capabilities.Accounts.providers.xuexitong.login_with_password",
            side_effect=SessionError("账号或密码错误"),
        ):
            with self.assertRaises(AuthRequired):
                self.make().start("password", username="u", password="p")

    def test_password_login_writes_cookie_file(self):
        with patch(
            "Capabilities.Accounts.providers.xuexitong.login_with_password",
            return_value=object(),
        ) as login, patch(
            "Capabilities.Accounts.providers.xuexitong.save_session_to_cookies_file"
        ) as save:
            result = self.make().start("password", username="u", password="p")
        self.assertEqual(result, {"ok": True, "error": None})
        login.assert_called_once_with("u", "p")
        self.assertEqual(save.call_args.args[1], self.vault.slot_path(XUEXITONG_COOKIES))

    def test_logout_removes_cookies(self):
        provider = self.make()
        self.vault.write_payload(XUEXITONG_COOKIES, {"cookies": {"a": "1"}})
        provider.logout()
        self.assertFalse(self.vault.exists(XUEXITONG_COOKIES))


class AcademicProviderTest(ProviderCase):
    def test_http_login_writes_cookies_and_closes_session(self):
        provider = AcademicProvider(self.vault)
        session = FakeHttpLoginSession()
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http", return_value=session
        ) as login, patch(
            "Capabilities.Accounts.providers.academic.save_session_cookies", return_value=3
        ) as save, patch.object(
            DpapiStore, "save"
        ) as dpapi_save:
            result = provider.start("http", username="20230001", password="secret")
        self.assertEqual(
            result,
            {
                "ok": True,
                "done": True,
                "cookie_count": 3,
                "message": "教务登录成功，Cookie 已保存，可以同步课表了。",
            },
        )
        login.assert_called_once_with("20230001", "secret")
        dpapi_save.assert_called_once()
        self.assertEqual(save.call_args.args[0], session)
        self.assertEqual(save.call_args.args[1], self.vault.slot_path(ACADEMIC_COOKIES))
        self.assertTrue(session.closed)

    def test_http_login_uses_saved_credentials(self):
        provider = AcademicProvider(self.vault)
        session = FakeHttpLoginSession()
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http", return_value=session
        ) as login, patch(
            "Capabilities.Accounts.providers.academic.save_session_cookies", return_value=1
        ), patch.object(
            DpapiStore, "load", return_value=("20230001", "secret")
        ):
            result = provider.start("http")
        self.assertTrue(result["done"])
        login.assert_called_once_with("20230001", "secret")

    def test_refresh_uses_saved_credentials(self):
        provider = AcademicProvider(self.vault)
        with patch.object(provider, "start", return_value={"ok": True, "done": True}) as start:
            result = provider.refresh()
        start.assert_called_once_with("http")
        self.assertTrue(result["done"])

    def test_http_login_requires_credentials(self):
        with patch.object(DpapiStore, "load", side_effect=ConfigError("尚未保存")):
            with self.assertRaises(ConfigError) as ctx:
                AcademicProvider(self.vault).start("http")
        self.assertIn("账密", str(ctx.exception))

    def test_http_login_rejects_partial_credentials(self):
        with self.assertRaises(ConfigError):
            AcademicProvider(self.vault).start("http", username="u")

    def test_http_login_maps_rejected_to_auth_required(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciLoginRejected("用户名或密码错误"),
        ), patch.object(DpapiStore, "save"):
            with self.assertRaises(AuthRequired) as ctx:
                AcademicProvider(self.vault).start(
                    "http", username="u", password="p"
                )
        self.assertIn("用户名或密码错误", str(ctx.exception))

    def test_http_login_maps_captcha_to_config_error(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciCaptchaRequired("要求验证码"),
        ), patch.object(DpapiStore, "save"):
            with self.assertRaises(ConfigError) as ctx:
                AcademicProvider(self.vault).start(
                    "http", username="u", password="p"
                )
        self.assertIn("验证码", str(ctx.exception))

    def test_http_login_maps_network_to_upstream(self):
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http",
            side_effect=JwciRequestError("timeout"),
        ), patch.object(DpapiStore, "save"):
            with self.assertRaises(UpstreamError):
                AcademicProvider(self.vault).start(
                    "http", username="u", password="p"
                )

    def test_http_login_maps_cookie_save_failure_to_upstream(self):
        session = FakeHttpLoginSession()
        with patch(
            "Capabilities.Accounts.providers.academic.login_via_http", return_value=session
        ), patch(
            "Capabilities.Accounts.providers.academic.save_session_cookies",
            side_effect=JwciHttpLoginError("登录会话没有可保存的 Cookie"),
        ), patch.object(DpapiStore, "save"):
            with self.assertRaises(UpstreamError) as ctx:
                AcademicProvider(self.vault).start(
                    "http", username="u", password="p"
                )
        self.assertIn("Cookie 保存失败", str(ctx.exception))
        self.assertTrue(session.closed)

    def test_logout_removes_cookies(self):
        provider = AcademicProvider(self.vault)
        self.vault.write_payload(ACADEMIC_COOKIES, {"cookies": {"a": "1"}})
        provider.logout()
        self.assertFalse(self.vault.exists(ACADEMIC_COOKIES))


class FakeRequestsSession:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class WecomProviderTest(ProviderCase):
    def make(self) -> WecomProvider:
        provider = WecomProvider(self.vault)
        self.addCleanup(provider.close)
        return provider

    def _start(self, provider: WecomProvider, session=None) -> str:
        context = {"session": session or FakeRequestsSession()}
        with patch(
            "Capabilities.Accounts.providers.wecom.prepare_qr_login",
            return_value=(context, b"\x89PNG-fake"),
        ):
            return provider.start("qr")["token"]

    def test_status_follows_token_slot(self):
        provider = self.make()
        self.assertFalse(provider.status()["logged_in"])
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "x"})
        self.assertTrue(provider.status()["logged_in"])

    def test_qr_start_returns_token_and_png(self):
        provider = self.make()
        context = {"session": FakeRequestsSession()}
        with patch(
            "Capabilities.Accounts.providers.wecom.prepare_qr_login",
            return_value=(context, b"\x89PNG-fake"),
        ):
            result = provider.start("qr")
        self.assertTrue(result["ok"])
        self.assertTrue(result["token"])
        self.assertTrue(result["qr_png"].startswith("data:image/png;base64,"))
        self.assertIn("lock", context)

    def test_poll_unknown_token(self):
        with self.assertRaises(ConfigError):
            self.make().poll("missing")

    def test_poll_waiting_and_scanned(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "waiting", "message": "请用企业微信扫码…"},
        ):
            result = provider.poll(token)
        self.assertTrue(result["ok"])
        self.assertFalse(result["done"])
        self.assertIn("扫码", result["message"])
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "scanned", "message": "已扫码，请在手机上确认…"},
        ):
            result = provider.poll(token)
        self.assertFalse(result["done"])
        self.assertIn("确认", result["message"])

    def test_poll_expired_pops_session(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "expired", "message": "二维码已失效，请重新获取。"},
        ):
            result = provider.poll(token)
        self.assertFalse(result["ok"])
        self.assertTrue(result["expired"])
        with self.assertRaises(ConfigError):
            provider.poll(token)

    def test_poll_upstream_error_type(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            side_effect=ZxLoginError("网络不通"),
        ):
            with self.assertRaises(UpstreamError):
                provider.poll(token)

    def test_poll_success_completes_with_vault_paths(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "success", "auth_code": "code-1"},
        ), patch(
            "Capabilities.Accounts.providers.wecom.complete_login",
            return_value={"token_saved": True, "cookie_count": 3},
        ) as complete:
            result = provider.poll(token)
        self.assertTrue(result["done"])
        self.assertTrue(result["token_saved"])
        self.assertEqual(result["cookie_count"], 3)
        kwargs = complete.call_args.kwargs
        self.assertEqual(
            kwargs["cookies_path"], self.vault.slot_path(slot("wecom", "cookies"))
        )
        self.assertEqual(
            kwargs["token_path"], self.vault.slot_path(slot("wecom", "token"))
        )
        with self.assertRaises(ConfigError):
            provider.poll(token)

    def test_poll_completion_failure_returns_expired(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Capabilities.Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "success", "auth_code": "code-1"},
        ), patch(
            "Capabilities.Accounts.providers.wecom.complete_login",
            side_effect=ZxLoginError("学校回调失败"),
        ):
            result = provider.poll(token)
        self.assertFalse(result["ok"])
        self.assertTrue(result["expired"])
        self.assertIn("学校回调失败", result["message"])

    def test_refresh_calls_library_with_vault_paths(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.wecom.refresh_login",
            return_value={"token_saved": True, "cookie_refreshed": True},
        ) as refresh:
            result = provider.refresh()
        self.assertTrue(result["ok"])
        self.assertTrue(result["token_saved"])
        self.assertTrue(result["cookie_refreshed"])
        kwargs = refresh.call_args.kwargs
        self.assertEqual(
            kwargs["cookies_path"], self.vault.slot_path(slot("wecom", "cookies"))
        )
        self.assertEqual(
            kwargs["token_path"], self.vault.slot_path(slot("wecom", "token"))
        )

    def test_refresh_session_expired_maps_to_auth_required(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.wecom.refresh_login",
            side_effect=ZxSessionExpired("登录会话已失效，请扫码更新。"),
        ):
            with self.assertRaises(AuthRequired) as ctx:
                provider.refresh()
        self.assertIn("扫码", str(ctx.exception))

    def test_refresh_network_failure_maps_to_upstream_error(self):
        provider = self.make()
        with patch(
            "Capabilities.Accounts.providers.wecom.refresh_login",
            side_effect=ZxLoginError("SSO 刷新请求失败：timeout"),
        ):
            with self.assertRaises(UpstreamError):
                provider.refresh()

    def test_logout_removes_token_and_cookies(self):
        provider = self.make()
        session = FakeRequestsSession()
        self._start(provider, session)
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "x"})
        self.vault.write_payload(slot("wecom", "cookies"), {"cookies": {"a": "1"}})
        provider.logout()
        self.assertTrue(session.closed)
        self.assertFalse(self.vault.exists(slot("wecom", "token")))
        self.assertFalse(self.vault.exists(slot("wecom", "cookies")))


if __name__ == "__main__":
    unittest.main()
