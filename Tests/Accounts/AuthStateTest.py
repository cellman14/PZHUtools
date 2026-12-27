"""登录态失效元数据：持久化、坏档降级与不泄露凭据正文。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.storage.AuthState import AuthStateStore  # noqa: E402


class AuthStateStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.store = AuthStateStore(self.tmp / "auth_state.json")

    def test_mark_and_clear(self):
        self.assertIsNone(self.store.get("wecom"))
        self.store.mark_expired("wecom", credential_stamp="2026-12-26T10:00:00", reason="ZxAuthError")
        record = self.store.get("wecom")
        self.assertEqual(record["reason"], "ZxAuthError")
        self.assertEqual(record["credential_stamp"], "2026-12-26T10:00:00")
        self.assertTrue(record["at"])

        reloaded = AuthStateStore(self.store.path)
        self.assertEqual(reloaded.get("wecom")["reason"], "ZxAuthError")
        reloaded.clear("wecom")
        self.assertIsNone(self.store.get("wecom"))

    def test_corrupt_file_degrades_to_empty(self):
        self.store.path.write_text("{坏档", encoding="utf-8")
        self.assertIsNone(self.store.get("wecom"))
        self.store.mark_expired("wecom", reason="AuthExpired")
        self.assertEqual(self.store.get("wecom")["reason"], "AuthExpired")

    def test_only_metadata_is_written(self):
        self.store.mark_expired("wecom", credential_stamp="2026-12-26T10:00:00", reason="ZxAuthError")
        text = self.store.path.read_text(encoding="utf-8")
        self.assertIn("ZxAuthError", text)
        self.assertNotIn("access_token", text)
        self.assertNotIn("cookies", text)


if __name__ == "__main__":
    unittest.main()
