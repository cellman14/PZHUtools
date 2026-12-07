"""DataSources 装配与门面基类校验。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
for path in (APP,):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Capabilities.Data import AcademicSource, DataSources, WecomSource, XuexitongSource  # noqa: E402
from Capabilities.Data.base import SourceFacade  # noqa: E402


class DataSourcesTest(unittest.TestCase):
    def setUp(self):
        self.vault = Vault(Path(tempfile.mkdtemp()) / "vault")

    def test_assembly_shares_vault_and_order(self):
        box = DataSources(self.vault)
        self.assertIsInstance(box.xuexitong, XuexitongSource)
        self.assertIsInstance(box.academic, AcademicSource)
        self.assertIsInstance(box.wecom, WecomSource)
        for facade in (box.xuexitong, box.academic, box.wecom):
            self.assertIs(facade._vault, self.vault)
        self.assertEqual(
            [row["key"] for row in box.statuses()],
            ["xuexitong", "academic", "wecom"],
        )

    def test_facade_requires_key_and_label(self):
        class Nameless(SourceFacade):
            pass

        with self.assertRaises(ValueError):
            Nameless(self.vault)

    def test_facade_rejects_mismatched_slot(self):
        class WrongSlot(SourceFacade):
            key = "academic"
            label = "教务"
            login_slot = slot("xuexitong", "cookies")

        with self.assertRaises(ValueError):
            WrongSlot(self.vault)


if __name__ == "__main__":
    unittest.main()
