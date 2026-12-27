"""智行门面：token 就绪、委托调用、auth/upstream 翻译与在线验证。"""
from __future__ import annotations

import json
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
from Capabilities.Accounts.Capability import Accounts  # noqa: E402
from Kernel.exceptions import AuthExpired, AuthRequired, UpstreamError  # noqa: E402
from Capabilities.Data.wecom import WecomSource  # noqa: E402
from Adapters.zx.Src.Boot.ZxBoot import ZxAuthError, ZxScheduleError  # noqa: E402

MODULE = "Capabilities.Data.wecom.WecomSource"


class WecomSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")
        self.source = WecomSource(self.vault)

    def _save_token(self, token="token-1"):
        self.vault.write_payload(self.source.login_slot, {"access_token": token})

    def test_status_and_ready(self):
        status = self.source.status()
        self.assertEqual(status["key"], "wecom")
        self.assertEqual(status["label"], "企业微信/智行")
        self.assertEqual(status["auth_kind"], "token")
        self.assertEqual(status["capabilities"], ["schedule", "semester"])
        self.assertFalse(status["ready"])
        self._save_token()
        self.assertTrue(self.source.ready())

    def test_missing_token_raises_auth(self):
        with self.assertRaises(AuthRequired):
            self.source.term_overview()
        self.assertFalse(self.source.verify_token())

    def test_delegates_with_token_path(self):
        self._save_token()
        token_path = self.source.token_path
        with patch(f"{MODULE}.zx_term_overview", return_value={"semester": "x"}) as term, \
                patch(f"{MODULE}.zx_current_semester", return_value=None) as current:
            self.assertEqual(self.source.term_overview(), {"semester": "x"})
            self.assertIsNone(self.source.current_semester())
        term.assert_called_once_with(token_path)
        current.assert_called_once_with(token_path)
        with patch(f"{MODULE}.fetch_teaching_weeks", return_value=[{"year": 2026}]) as weeks, \
                patch(f"{MODULE}.fetch_month", return_value=[{"id": 1}]) as month:
            self.assertEqual(self.source.teaching_weeks("2026"), [{"year": 2026}])
            self.assertEqual(self.source.month_events("2026", "12"), [{"id": 1}])
        weeks.assert_called_once_with(token_path, 2026)
        month.assert_called_once_with(token_path, 2026, 12)

    def test_auth_error_maps_to_auth_required(self):
        self._save_token()
        with patch(f"{MODULE}.zx_term_overview", side_effect=ZxAuthError("expired")):
            with self.assertRaises(AuthRequired):
                self.source.term_overview()

    def test_auth_error_reports_expired_status_to_accounts(self):
        self._save_token()
        manager = AccountManager(self.vault)
        self.addCleanup(manager.close)
        accounts = Accounts(manager, self.vault)
        source = WecomSource(self.vault, accounts=manager)
        self.assertEqual(accounts.status("zx"), "logged_in")
        with patch(f"{MODULE}.zx_term_overview", side_effect=ZxAuthError("401")):
            with self.assertRaises(AuthExpired):
                source.term_overview()
        self.assertEqual(accounts.status("zx"), "expired")
        with patch(f"{MODULE}.zx_verify_token", return_value=True):
            self.assertTrue(source.verify_token())
        self.assertEqual(accounts.status("zx"), "logged_in")

    def test_schedule_error_does_not_mark_account_expired(self):
        self._save_token()
        manager = AccountManager(self.vault)
        self.addCleanup(manager.close)
        accounts = Accounts(manager, self.vault)
        source = WecomSource(self.vault, accounts=manager)
        with patch(f"{MODULE}.zx_term_overview", side_effect=ZxScheduleError("HTTP 500")):
            with self.assertRaises(UpstreamError):
                source.term_overview()
        self.assertEqual(accounts.status("zx"), "logged_in")

    def test_schedule_error_maps_to_upstream(self):
        self._save_token()
        with patch(f"{MODULE}.fetch_teaching_weeks", side_effect=ZxScheduleError("HTTP 500")):
            with self.assertRaises(UpstreamError):
                self.source.teaching_weeks(2026)

    def test_verify_token_outcomes(self):
        self._save_token()
        token_path = self.source.token_path
        with patch(f"{MODULE}.zx_verify_token", return_value=True) as verify:
            self.assertTrue(self.source.verify_token())
        verify.assert_called_once_with(token_path)
        with patch(f"{MODULE}.zx_verify_token", side_effect=ZxAuthError("401")):
            self.assertFalse(self.source.verify_token())
        with patch(f"{MODULE}.zx_verify_token", side_effect=ZxScheduleError("offline")):
            with self.assertRaises(UpstreamError):
                self.source.verify_token()

    def test_corrupt_token_file_still_reported_ready(self):
        """ready 只查文件存在；token 内容问题由调用或验证时报出。"""
        self.vault.slot_path(self.source.login_slot).parent.mkdir(parents=True, exist_ok=True)
        self.vault.slot_path(self.source.login_slot).write_text("{bad json", encoding="utf-8")
        self.assertTrue(self.source.ready())
        with self.assertRaises(AuthRequired):
            self.source.month_events(2026, 12)


if __name__ == "__main__":
    unittest.main()
