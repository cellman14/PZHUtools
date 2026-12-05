"""Vault：槽位路径、原子读写、状态与删除。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Accounts.models.Credential import CredentialSlot, SLOTS, slot  # noqa: E402
from Accounts.storage.Vault import Vault  # noqa: E402


class SlotCatalogTest(unittest.TestCase):
    def test_filenames_keep_history(self):
        expected = {
            ("xuexitong", "cookies"): "chaoxing_cookies.json",
            ("academic", "cookies"): "jwci_cookies.json",
            ("academic", "password"): "jwci_credentials.bin",
            ("academic", "profile"): "jwci_browser_profile",
            ("wecom", "token"): "zx_token.json",
            ("wecom", "cookies"): "zx_cookies.json",
        }
        self.assertEqual({(s.source, s.kind): s.filename for s in SLOTS}, expected)

    def test_lookup_and_validation(self):
        self.assertEqual(slot("wecom", "token").filename, "zx_token.json")
        with self.assertRaises(ValueError):
            slot("wecom", "password")
        with self.assertRaises(ValueError):
            CredentialSlot("x", "unknown", "f.json")
        with self.assertRaises(ValueError):
            CredentialSlot("x", "cookies", "../escape.json")
        self.assertTrue(slot("academic", "profile").is_dir)


class VaultTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")

    def test_json_roundtrip_and_state(self):
        target = slot("xuexitong", "cookies")
        self.assertFalse(self.vault.exists(target))
        self.vault.write_payload(target, {
            "cookies": {"UID": "u1"},
            "saved_time": "2026-03-01T08:00:00+08:00",
            "source": "qr",
        })
        self.assertTrue(self.vault.exists(target))
        self.assertEqual(self.vault.read_payload(target)["cookies"], {"UID": "u1"})
        state = self.vault.state(target)
        self.assertTrue(state.present)
        self.assertEqual(state.saved_time, "2026-03-01T08:00:00+08:00")
        self.assertEqual(state.method, "qr")
        self.assertEqual(state.to_dict()["kind"], "cookies")

    def test_default_methods_for_binary_and_profile(self):
        password = slot("academic", "password")
        self.vault.write_bytes(password, b"cipher")
        self.assertEqual(self.vault.state(password).method, "dpapi")
        self.assertTrue(self.vault.state(password).saved_time)

        profile = slot("academic", "profile")
        self.assertFalse(self.vault.exists(profile))
        self.vault.slot_path(profile).mkdir(parents=True)
        self.assertTrue(self.vault.exists(profile))
        self.assertEqual(self.vault.state(profile).method, "browser")

    def test_delete_file_and_directory(self):
        target = slot("wecom", "token")
        self.vault.write_payload(target, {"access_token": "t"})
        self.vault.delete(target)
        self.assertFalse(self.vault.exists(target))
        self.vault.delete(target)  # 幂等

        profile = slot("academic", "profile")
        (self.vault.slot_path(profile) / "edge").mkdir(parents=True)
        self.vault.delete(profile)
        self.assertFalse(self.vault.slot_path(profile).exists())

    def test_directory_slot_rejects_json(self):
        profile = slot("academic", "profile")
        with self.assertRaises(ValueError):
            self.vault.write_payload(profile, {})
        with self.assertRaises(ValueError):
            self.vault.write_bytes(profile, b"x")

    def test_corrupt_payload_degrades(self):
        target = slot("xuexitong", "cookies")
        self.vault.slot_path(target).parent.mkdir(parents=True, exist_ok=True)
        self.vault.slot_path(target).write_text("{坏档", encoding="utf-8")
        self.assertIsNone(self.vault.read_payload(target))
        self.assertTrue(self.vault.exists(target))


if __name__ == "__main__":
    unittest.main()
