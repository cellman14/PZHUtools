"""AccountManager：来源枚举、状态汇总、凭据删除与 zx-login 桥接。"""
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

from Accounts.Manager import AccountManager  # noqa: E402
from Accounts.models.Credential import slot  # noqa: E402
from Accounts.storage.Vault import Vault  # noqa: E402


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
        self.assertFalse(rows["academic"]["logged_in"])
        self.assertEqual(
            {item["kind"] for item in rows["academic"]["credentials"]},
            {"cookies", "password", "profile"},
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

    def test_zx_login_delegates_to_wecom_provider(self):
        provider = self.manager.provider("wecom")
        with patch.object(provider, "cli", return_value=7) as cli:
            self.assertEqual(self.manager.zx_login(["--probe"]), 7)
        cli.assert_called_once_with(["--probe"])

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
        provider = self.manager.provider("academic")
        with patch.object(provider, "poll", return_value={"ok": False, "expired": True}):
            self.manager.poll("academic", "t")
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
