"""provider：扫码/账密/浏览器登录流程与凭据落盘（网络与浏览器全部打桩）。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2]
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Accounts.models.Credential import slot  # noqa: E402
from Accounts.providers.academic import AcademicProvider  # noqa: E402
from Accounts.providers.wecom import WecomProvider  # noqa: E402
from Accounts.providers.xuexitong import XuexitongProvider  # noqa: E402
from Accounts.storage.DpapiStore import DpapiStore  # noqa: E402
from Accounts.storage.Vault import Vault  # noqa: E402
from chaoxing.Src.Boot.ChaoxingBoot import SessionError  # noqa: E402
from Core.exceptions import AuthRequired, ConfigError, UpstreamError  # noqa: E402
from jwci.Src.Boot.JwciBoot import JwciBrowserLoginError  # noqa: E402
from zx.Src.Boot.ZxBoot import ZxLoginError  # noqa: E402

XUEXITONG_COOKIES = slot("xuexitong", "cookies")
ACADEMIC_COOKIES = slot("academic", "cookies")


class FakeDriver:
    def __init__(self) -> None:
        self.quit_called = False
        self.current_url = "http://jwci.pzhu.cn/jsxsd/framework/xsMain.jsp"
        self.title = "学生综合管理系统"
        self.page_source = "<html>学期理论课表</html>"

    def quit(self) -> None:
        self.quit_called = True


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
            "Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "uuid", "enc", b"\x89PNG-rest"),
        ):
            result = provider.start("qr")
        self.assertTrue(result["ok"])
        self.assertTrue(result["token"])
        self.assertTrue(result["qr_png"].startswith("data:image/png;base64,"))

    def test_qr_poll_success_saves_cookies(self):
        provider = self.make()
        with patch(
            "Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "uuid", "enc", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"status": True},
        ), patch("Accounts.providers.xuexitong.check_session"), patch(
            "Accounts.providers.xuexitong.save_session_to_cookies_file"
        ) as save:
            result = provider.poll(token)
        self.assertEqual(result, {"ok": True, "done": True})
        self.assertEqual(save.call_args.args[1], self.vault.slot_path(XUEXITONG_COOKIES))
        with self.assertRaises(ConfigError):
            provider.poll(token)

    def test_qr_poll_expired_and_cancelled(self):
        provider = self.make()
        with patch(
            "Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "2", "mes": "二维码已失效"},
        ):
            self.assertTrue(provider.poll(token)["expired"])

        with patch(
            "Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "6", "mes": "用户取消"},
        ):
            self.assertTrue(provider.poll(token)["cancelled"])

    def test_qr_poll_waiting_message(self):
        provider = self.make()
        with patch(
            "Accounts.providers.xuexitong.prepare_qr_login",
            return_value=(object(), "u", "e", b"\x89PNG"),
        ):
            token = provider.start("qr")["token"]
        with patch(
            "Accounts.providers.xuexitong.poll_qr_login_once",
            return_value={"type": "4", "mes": "未扫描"},
        ):
            result = provider.poll(token)
        self.assertEqual(result, {"ok": True, "done": False, "message": "未扫描"})

    def test_password_login_requires_fields(self):
        with self.assertRaises(ConfigError):
            self.make().start("password", username="u")

    def test_password_login_maps_session_error(self):
        with patch(
            "Accounts.providers.xuexitong.login_with_password",
            side_effect=SessionError("账号或密码错误"),
        ):
            with self.assertRaises(AuthRequired):
                self.make().start("password", username="u", password="p")

    def test_password_login_writes_cookie_file(self):
        with patch(
            "Accounts.providers.xuexitong.login_with_password",
            return_value=object(),
        ) as login, patch(
            "Accounts.providers.xuexitong.save_session_to_cookies_file"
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
    def test_start_uses_saved_credentials_and_poll_saves_cookies(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ) as launch, patch(
            "Accounts.providers.academic.submit_saved_credentials"
        ) as submit, patch.object(
            DpapiStore, "load", return_value=("20230001", "secret")
        ):
            started = provider.start("browser")
        self.assertTrue(started["ok"])
        self.assertTrue(started["auto_login"])
        self.assertIsNone(started["warning"])
        launch.assert_called_once_with(self.vault.slot_path(slot("academic", "profile")))
        submit.assert_called_once_with(driver, "20230001", "secret")

        with patch(
            "Accounts.providers.academic.is_authenticated_page", return_value=False
        ):
            waiting = provider.poll(started["token"])
        self.assertEqual(waiting["ok"], True)
        self.assertFalse(waiting["done"])

        with patch(
            "Accounts.providers.academic.is_authenticated_page", return_value=True
        ), patch(
            "Accounts.providers.academic.save_browser_cookies", return_value=4
        ) as save:
            done = provider.poll(started["token"])
        self.assertTrue(done["done"])
        self.assertEqual(done["cookie_count"], 4)
        self.assertEqual(save.call_args.args[1], self.vault.slot_path(ACADEMIC_COOKIES))
        self.assertTrue(driver.quit_called)

    def test_start_without_credentials_opens_manual_window(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ), patch(
            "Accounts.providers.academic.submit_saved_credentials"
        ) as submit, patch.object(
            DpapiStore, "load", side_effect=ConfigError("尚未保存")
        ):
            started = provider.start("browser")
        self.assertFalse(started["auto_login"])
        submit.assert_not_called()

    def test_start_keeps_window_when_autofill_fails(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ), patch(
            "Accounts.providers.academic.submit_saved_credentials",
            side_effect=JwciBrowserLoginError("弹窗"),
        ), patch.object(
            DpapiStore, "load", return_value=("u", "p")
        ):
            started = provider.start("browser")
        self.assertFalse(started["auto_login"])
        self.assertIn("自动登录失败", started["message"])
        self.assertFalse(driver.quit_called, "自动填表失败不应关闭窗口")

    def test_start_reuses_open_session(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ) as launch, patch(
            "Accounts.providers.academic.submit_saved_credentials"
        ), patch.object(
            DpapiStore, "load", return_value=("u", "p")
        ):
            first = provider.start("browser")
            second = provider.start("browser")
        self.assertEqual(first["token"], second["token"])
        launch.assert_called_once()

    def test_start_rejects_partial_credentials(self):
        with self.assertRaises(ConfigError):
            AcademicProvider(self.vault).start("browser", username="u")

    def test_driver_crash_reports_upstream_error(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ), patch(
            "Accounts.providers.academic.submit_saved_credentials",
            side_effect=RuntimeError("窗口被关闭"),
        ), patch.object(
            DpapiStore, "load", return_value=("u", "p")
        ):
            with self.assertRaises(UpstreamError):
                provider.start("browser")
        self.assertTrue(driver.quit_called)

    def test_poll_unknown_token(self):
        with self.assertRaises(ConfigError):
            AcademicProvider(self.vault).poll("missing")

    def test_poll_ttl_expired(self):
        provider = AcademicProvider(self.vault, login_ttl=-1.0)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ), patch(
            "Accounts.providers.academic.submit_saved_credentials"
        ), patch.object(
            DpapiStore, "load", side_effect=ConfigError("无")
        ):
            token = provider.start("browser")["token"]
        result = provider.poll(token)
        self.assertEqual(result, {"ok": False, "expired": True, "message": "教务登录等待已过期"})
        self.assertTrue(driver.quit_called)

    def test_logout_closes_browser_and_cookies(self):
        provider = AcademicProvider(self.vault)
        driver = FakeDriver()
        with patch(
            "Accounts.providers.academic.launch_login_browser", return_value=driver
        ), patch(
            "Accounts.providers.academic.submit_saved_credentials"
        ), patch.object(
            DpapiStore, "load", side_effect=ConfigError("无")
        ):
            provider.start("browser")
        self.vault.write_payload(ACADEMIC_COOKIES, {"cookies": {"a": "1"}})
        provider.logout()
        self.assertTrue(driver.quit_called)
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
            "Accounts.providers.wecom.prepare_qr_login",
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
            "Accounts.providers.wecom.prepare_qr_login",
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
            "Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "waiting", "message": "请用企业微信扫码…"},
        ):
            result = provider.poll(token)
        self.assertTrue(result["ok"])
        self.assertFalse(result["done"])
        self.assertIn("扫码", result["message"])
        with patch(
            "Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "scanned", "message": "已扫码，请在手机上确认…"},
        ):
            result = provider.poll(token)
        self.assertFalse(result["done"])
        self.assertIn("确认", result["message"])

    def test_poll_expired_pops_session(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Accounts.providers.wecom.poll_qr_login_once",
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
            "Accounts.providers.wecom.poll_qr_login_once",
            side_effect=ZxLoginError("网络不通"),
        ):
            with self.assertRaises(UpstreamError):
                provider.poll(token)

    def test_poll_success_completes_with_vault_paths(self):
        provider = self.make()
        token = self._start(provider)
        with patch(
            "Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "success", "auth_code": "code-1"},
        ), patch(
            "Accounts.providers.wecom.complete_login",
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
            "Accounts.providers.wecom.poll_qr_login_once",
            return_value={"state": "success", "auth_code": "code-1"},
        ), patch(
            "Accounts.providers.wecom.complete_login",
            side_effect=ZxLoginError("学校回调失败"),
        ):
            result = provider.poll(token)
        self.assertFalse(result["ok"])
        self.assertTrue(result["expired"])
        self.assertIn("学校回调失败", result["message"])

    def test_refresh_calls_library_with_vault_paths(self):
        provider = self.make()
        with patch(
            "Accounts.providers.wecom.refresh_login",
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

    def test_refresh_failure_maps_to_auth_required(self):
        provider = self.make()
        with patch(
            "Accounts.providers.wecom.refresh_login",
            side_effect=ZxLoginError("登录会话已失效，请扫码更新。"),
        ):
            with self.assertRaises(AuthRequired) as ctx:
                provider.refresh()
        self.assertIn("扫码", str(ctx.exception))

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
