"""DpapiStore：Windows 密文往返、缺失与坏档映射为 ConfigError。"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.DpapiStore import DpapiStore  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Kernel.exceptions import ConfigError  # noqa: E402


class DpapiStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")
        self.store = DpapiStore(self.vault)
        self.target = slot("academic", "password")

    def test_missing_file(self):
        self.assertFalse(self.store.exists(self.target))
        with self.assertRaises(ConfigError):
            self.store.load(self.target)

    def test_empty_fields_rejected(self):
        with self.assertRaises(ConfigError):
            self.store.save(self.target, "", "p")
        with self.assertRaises(ConfigError):
            self.store.save(self.target, "u", "")

    @unittest.skipUnless(os.name == "nt", "DPAPI 仅 Windows")
    def test_roundtrip_and_delete(self):
        self.store.save(self.target, " 20230001 ", "p@ss\nword")
        self.assertTrue(self.store.exists(self.target))
        raw = self.vault.read_bytes(self.target)
        self.assertNotIn(b"20230001", raw, "密文不包含明文账号")
        self.assertEqual(self.store.load(self.target), ("20230001", "p@ss\nword"))
        self.store.delete(self.target)
        self.assertFalse(self.store.exists(self.target))

    def test_corrupt_blob_is_config_error(self):
        self.vault.write_bytes(self.target, b"not-a-dpapi-blob")
        with self.assertRaises(ConfigError):
            self.store.load(self.target)


if __name__ == "__main__":
    unittest.main()
