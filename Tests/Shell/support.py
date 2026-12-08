"""Shell 测试的临时宿主：合成数据、临时库、无真实凭据。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Capabilities.Assembly import build_capabilities  # noqa: E402
from Capabilities.Data import DataSources  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Runtime import ToolRuntime  # noqa: E402
from Shell.App import create_app  # noqa: E402


class ShellTestBase(unittest.TestCase):
    """每个用例一套全新的 vault、SQLite 与空插件目录。"""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            "os.environ", {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.db = self.tmp / "data" / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.vault = Vault(self.tmp / "data" / "vault")
        self.accounts = AccountManager(self.vault)
        self.addCleanup(self.accounts.close)
        self.sources = DataSources(self.vault)
        self.capabilities = build_capabilities(self.accounts, self.sources, vault=self.vault)
        self.tools = ToolRuntime(
            {"accounts": self.capabilities.accounts, "data": self.capabilities.data},
            roots=[self.tmp / "no-tools"],
        )
        self.app = create_app(
            self.accounts,
            self.sources,
            capabilities=self.capabilities,
            tools=self.tools,
            vault=self.vault,
            db_path=self.db,
            plugin_root=self.tmp / "no-plugins",
        )
        self.client = self.app.test_client()

    def body(self, response) -> dict:
        """取信封；顺带断言形状。"""
        payload = response.get_json()
        self.assertIsInstance(payload, dict)
        self.assertIn("ok", payload)
        self.assertIn("data", payload)
        self.assertIn("error", payload)
        self.assertIn("ts", payload["meta"])
        return payload
