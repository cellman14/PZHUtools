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

from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Kernel.exceptions import AuthRequired  # noqa: E402


class AccountManagerTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.vault = Vault(Path(self._tmp.name))
        self.manager = AccountManager(self.vault)
        self.addCleanup(self.manager.close)

    def test_status_lists_three_sources(self):
        rows = {row["source"]: row for row in self.manager.status()}
        self.assertEqual(set(rows), {"xuexitong", "academic", "wecom"})
        self.assertEqual(rows["xuexitong"]["label"], "学习通")
        self.assertIn("qr", rows["xuexitong"]["methods"])
        self.assertEqual(rows["academic"]["methods"], ["http"])
        self.assertFalse(rows["academic"]["logged_in"])
        self.assertEqual(
            {item["kind"] for item in rows["academic"]["credentials"]},
            {"cookies", "password"},
        )

    def test_unknown_source(self):
        with self.assertRaises(KeyError):
            self.manager.provider("missing")

    def test_credential_state_and_delete(self):
        password = slot("academic", "password")
        self.vault.write_bytes(password, b"blob")
        state = self.manager.credential_state("academic", "password")
        self.assertTrue(state.present)
        self.manager.delete_credential("academic", "password")
        self.assertFalse(self.manager.credential_state("academic", "password").present)

    # ── 登录成功监听（feed 退避重置用）────────────────────────────
    def test_listener_fires_on_password_completion(self):
        calls = []
        self.manager.add_login_listener(lambda source, result: calls.append((source, result)))
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "start", return_value={"ok": True, "error": None}):
            self.manager.start("xuexitong", "password", username="u", password="p")
        self.assertEqual(calls, [("xuexitong", {"ok": True, "error": None})])

    def test_listener_skips_qr_start_and_waiting_poll(self):
        calls = []
        self.manager.add_login_listener(lambda source, result: calls.append(source))
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "start", return_value={"ok": True, "token": "t", "qr_png": "p"}):
            self.manager.start("xuexitong", "qr")
        with patch.object(provider, "poll", return_value={"ok": True, "done": False}):
            self.manager.poll("xuexitong", "t")
        self.assertEqual(calls, [])

    def test_listener_fires_on_qr_done(self):
        calls = []
        self.manager.add_login_listener(lambda source, result: calls.append(source))
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "poll", return_value={"ok": True, "done": True}):
            self.manager.poll("xuexitong", "t")
        self.assertEqual(calls, ["xuexitong"])

    def test_listener_skips_failed_login(self):
        calls = []
        self.manager.add_login_listener(lambda source, result: calls.append(source))
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "poll", return_value={"ok": False, "expired": True}):
            self.manager.poll("xuexitong", "t")
        self.assertEqual(calls, [])

    def test_refresh_delegates_and_notifies(self):
        calls = []
        self.manager.add_login_listener(lambda source, result: calls.append(source))
        provider = self.manager.provider("wecom")
        with patch.object(
            provider, "refresh", return_value={"ok": True, "token_saved": True}
        ) as refresh:
            result = self.manager.refresh("wecom")
        self.assertTrue(result["ok"])
        refresh.assert_called_once_with()
        self.assertEqual(calls, ["wecom"])
        self.assertFalse(self.manager.is_expired("wecom"))

    def test_refresh_auth_failure_marks_expired_until_login_succeeds(self):
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "synthetic"})
        provider = self.manager.provider("wecom")
        with patch.object(
            provider, "refresh", side_effect=AuthRequired("登录会话已失效")
        ):
            with self.assertRaises(AuthRequired):
                self.manager.refresh("wecom")
        self.assertTrue(self.manager.is_expired("wecom"))
        with patch.object(
            provider, "poll", return_value={"ok": True, "done": True, "token_saved": True}
        ):
            self.manager.poll("wecom", "token-1")
        self.assertFalse(self.manager.is_expired("wecom"))

    def test_expiry_survives_restart_and_clears_on_new_credentials(self):
        token = slot("wecom", "token")
        self.vault.write_payload(token, {
            "access_token": "synthetic-old",
            "saved_time": "2026-12-26T10:00:00+08:00",
        })
        self.manager.mark_expired("wecom", reason="ZxAuthError")
        info = self.manager.expiry_info("wecom")
        self.assertEqual(info["reason"], "ZxAuthError")
        self.assertTrue(info["at"])

        restarted = AccountManager(self.vault)
        self.addCleanup(restarted.close)
        self.assertTrue(restarted.is_expired("wecom"))
        self.assertEqual(restarted.expiry_info("wecom")["reason"], "ZxAuthError")

        # 用户重新登录后凭据保存时间变化，旧失效标记自动作废。
        self.vault.write_payload(token, {
            "access_token": "synthetic-new",
            "saved_time": "2026-12-27T10:00:00+08:00",
        })
        fresh = AccountManager(self.vault)
        self.addCleanup(fresh.close)
        self.assertFalse(fresh.is_expired("wecom"))

    def test_mark_expired_without_credentials_is_ignored(self):
        self.manager.mark_expired("wecom", reason="ZxAuthError")
        self.assertFalse(self.manager.is_expired("wecom"))
        self.assertIsNone(self.manager.expiry_info("wecom"))

    def test_logout_clears_expired_mark(self):
        self.manager.mark_expired("wecom")
        self.manager.logout("wecom")
        self.assertFalse(self.manager.is_expired("wecom"))

    def test_listener_exception_does_not_break_login(self):
        def boom(source, result):
            raise RuntimeError("listener 故障")

        self.manager.add_login_listener(boom)
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "start", return_value={"ok": True, "error": None}):
            result = self.manager.start("xuexitong", "password", username="u", password="p")
        self.assertTrue(result["ok"])

    def test_remove_listener(self):
        calls = []
        listener = lambda source, result: calls.append(source)  # noqa: E731
        self.manager.add_login_listener(listener)
        self.manager.remove_login_listener(listener)
        provider = self.manager.provider("xuexitong")
        with patch.object(provider, "start", return_value={"ok": True, "error": None}):
            self.manager.start("xuexitong", "password", username="u", password="p")
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
