"""CookieStore：历史 JSON 形状、缺失判断与元数据保留。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.CookieStore import CookieStore  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Kernel.exceptions import AuthRequired  # noqa: E402


class CookieStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")
        self.store = CookieStore(self.vault)
        self.target = slot("xuexitong", "cookies")

    def test_save_shape_compatible_with_existing_loaders(self):
        self.store.save(self.target, {"UID": "u1", " _uid": None}, method="qr",
                        extra={"uid": "u1"})
        payload = json.loads(self.vault.slot_path(self.target).read_text(encoding="utf-8"))
        self.assertEqual(payload["cookies"], {"UID": "u1"}, "None 值不落盘")
        self.assertEqual(payload["uid"], "u1")
        self.assertEqual(payload["source"], "qr")
        self.assertIn("saved_time", payload)
        self.assertEqual(self.store.load(self.target), {"UID": "u1"})

    def test_require_missing_or_corrupt_raises_auth(self):
        with self.assertRaises(AuthRequired):
            self.store.require(self.target)
        self.vault.slot_path(self.target).parent.mkdir(parents=True, exist_ok=True)
        self.vault.slot_path(self.target).write_text('{"cookies": {}}', encoding="utf-8")
        with self.assertRaises(AuthRequired):
            self.store.require(self.target)

    def test_empty_save_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save(self.target, {})

    def test_delete(self):
        self.store.save(self.target, {"UID": "u1"})
        self.store.delete(self.target)
        self.assertFalse(self.vault.exists(self.target))


if __name__ == "__main__":
    unittest.main()
