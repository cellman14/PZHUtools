"""Accounts 能力：对外只有 status / providers，且只报状态不吐凭据。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from unittest.mock import patch

from Capabilities.Accounts.Capability import PROVIDER_SOURCES, Accounts  # noqa: E402
from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Kernel.exceptions import AuthRequired  # noqa: E402


class AccountsCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.vault = Vault(Path(tempfile.mkdtemp()) / "vault")
        self.manager = AccountManager(self.vault)
        self.accounts = Accounts(self.manager, self.vault)

    def test_providers_use_upstream_names(self):
        self.assertEqual(
            [info.id for info in self.accounts.providers()],
            ["chaoxing", "jwci", "zx"],
        )
        labels = {info.id: info.label for info in self.accounts.providers()}
        self.assertEqual(labels["chaoxing"], "学习通")
        self.assertEqual(labels["jwci"], "教务系统")
        auth = {info.id: info.auth for info in self.accounts.providers()}
        self.assertEqual(auth, {"chaoxing": "cookies", "jwci": "cookies", "zx": "token"})

    def test_alias_maps_to_internal_sources(self):
        self.assertEqual(
            PROVIDER_SOURCES,
            {"chaoxing": "xuexitong", "jwci": "academic", "zx": "wecom"},
        )

    def test_status_missing_before_login(self):
        for provider in PROVIDER_SOURCES:
            self.assertEqual(self.accounts.status(provider), "missing")

    def test_status_logged_in_after_credentials_written(self):
        self.vault.write_payload(slot("xuexitong", "cookies"), {"cookies": {"_uid": "1"}})
        self.vault.write_payload(slot("academic", "cookies"), {"cookies": {"JSESSIONID": "x"}})
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "abc"})
        self.assertEqual(self.accounts.status("chaoxing"), "logged_in")
        self.assertEqual(self.accounts.status("jwci"), "logged_in")
        self.assertEqual(self.accounts.status("zx"), "logged_in")

    def test_status_expired_when_credential_file_is_empty(self):
        self.vault.write_payload(slot("xuexitong", "cookies"), {"cookies": {}})
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "  "})
        self.assertEqual(self.accounts.status("chaoxing"), "expired")
        self.assertEqual(self.accounts.status("zx"), "expired")

    def test_status_expired_after_upstream_rejects_saved_session(self):
        self.vault.write_payload(slot("wecom", "token"), {"access_token": "abc"})
        provider = self.manager.provider("wecom")
        with patch.object(provider, "refresh", side_effect=AuthRequired("会话失效")):
            with self.assertRaises(AuthRequired):
                self.manager.refresh("wecom")
        self.assertEqual(self.accounts.status("zx"), "expired")
        with patch.object(
            provider, "refresh", return_value={"ok": True, "token_saved": True}
        ):
            self.manager.refresh("wecom")
        self.assertEqual(self.accounts.status("zx"), "logged_in")

    def test_unknown_provider_raises(self):
        with self.assertRaises(ValueError) as ctx:
            self.accounts.status("xuexitong")
        self.assertIn("chaoxing", str(ctx.exception))

    def test_status_returns_only_state_not_credentials(self):
        self.vault.write_payload(
            slot("xuexitong", "cookies"),
            {"cookies": {"_uid": "secret-uid"}, "saved_time": "2026-12-07T10:00:00+08:00"},
        )
        result = self.accounts.status("chaoxing")
        self.assertIsInstance(result, str)
        self.assertNotIn("secret-uid", result)


if __name__ == "__main__":
    unittest.main()
