"""iframe 页面：声明 ``ui = ["iframe"]`` 的工具由宿主服务 ``static/``，且带沙箱头。

守护四件事：未声明的工具拿不到静态目录、``tool.toml`` 与源码不会被当成静态
文件、路径穿越被拒、响应带 CSP ``sandbox`` 且不含 ``allow-same-origin``。
"""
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
from Runtime.Toolbox import build_toolbox  # noqa: E402
from Shell.App import create_app  # noqa: E402

NOOP_MAIN = '''

def setup(ctx):
    """iframe 工具不注册 Schema 页面。"""
'''

PAGE_MAIN = '''
def _render(ctx):
    return ctx.ui.page([ctx.ui.text("ok")])


def setup(ctx):
    ctx.ui.register_page("index", title="plain", render=_render)
'''


def _manifest(tool_id: str, requires: str) -> str:
    return (
        "[tool]\n"
        f'id = "{tool_id}"\n'
        f'name = "{tool_id.split("/")[1]}"\n'
        'version = "0.1.0"\n'
        "api = 1\n"
        'summary = "test"\n'
        'author = "tester"\n'
        "\n"
        "[requires]\n"
        f"{requires}\n"
    )


class ToolsIframeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            "os.environ", {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._purge)

        root = self.tmp / "extra-tools"
        panel = root / "panel"
        (panel / "static").mkdir(parents=True)
        (panel / "tool.toml").write_text(
            _manifest("tester/panel", 'ui = ["iframe"]'), encoding="utf-8"
        )
        (panel / "main.py").write_text(NOOP_MAIN, encoding="utf-8")
        (panel / "static" / "index.html").write_text(
            "<!doctype html><title>panel</title>", encoding="utf-8"
        )
        (panel / "static" / "app.js").write_text("var ok = 1;\n", encoding="utf-8")
        (panel / "tool.toml").write_text(
            _manifest("tester/panel", 'ui = ["iframe"]')
            + "\n[presentation]\nlabel = \"面板\"\ngroup = \"community\"\n"
            "icon = \"tools\"\norder = 10\n",
            encoding="utf-8",
        )

        plain = root / "plain"
        plain.mkdir(parents=True)
        (plain / "tool.toml").write_text(
            _manifest("tester/plain", 'ui = ["page"]'), encoding="utf-8"
        )
        (plain / "main.py").write_text(PAGE_MAIN, encoding="utf-8")

        noentry = root / "noentry"
        (noentry / "static").mkdir(parents=True)
        (noentry / "tool.toml").write_text(
            _manifest("tester/noentry", 'ui = ["iframe"]'), encoding="utf-8"
        )
        (noentry / "main.py").write_text(NOOP_MAIN, encoding="utf-8")

        self.db = self.tmp / "data" / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.vault = Vault(self.tmp / "data" / "vault")
        self.accounts = AccountManager(self.vault)
        self.addCleanup(self.accounts.close)
        self.sources = DataSources(self.vault)
        self.capabilities = build_capabilities(self.accounts, self.sources, vault=self.vault)
        self.toolbox = build_toolbox(
            {"accounts": self.capabilities.accounts, "data": self.capabilities.data},
            roots=[root],
            db_path=self.db,
        )
        self.toolbox.runtime.load_all()
        self.addCleanup(self.toolbox.runtime.teardown_all)
        self.app = create_app(
            self.accounts,
            self.sources,
            capabilities=self.capabilities,
            tools=self.toolbox.runtime,
            vault=self.vault,
            db_path=self.db,
        )
        self.client = self.app.test_client()

    @staticmethod
    def _purge() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    def test_entry_page_is_served_with_sandbox(self):
        response = self.client.get("/tools/tester/panel/")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"panel", response.data)
            csp = response.headers["Content-Security-Policy"]
            self.assertIn("sandbox", csp)
            self.assertIn("allow-scripts", csp)
            self.assertIn("allow-downloads", csp)
            self.assertNotIn("allow-same-origin", csp)
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertEqual(response.headers["Referrer-Policy"], "no-referrer")
        finally:
            response.close()

    def test_nested_asset_is_served(self):
        response = self.client.get("/tools/tester/panel/app.js")
        try:
            self.assertEqual(response.status_code, 200)
            self.assertIn(b"var ok = 1", response.data)
            self.assertIn("sandbox", response.headers["Content-Security-Policy"])
        finally:
            response.close()

    def test_manifest_is_not_reachable_as_static(self):
        response = self.client.get("/tools/tester/panel/tool.toml")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "not_found")

    def test_path_traversal_is_rejected(self):
        response = self.client.get("/tools/tester/panel/..%2Ftool.toml")
        self.assertEqual(response.status_code, 404)

    def test_tool_without_iframe_declaration_is_404(self):
        response = self.client.get("/tools/tester/plain/")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["code"], "not_found")

    def test_iframe_tool_without_entry_is_404(self):
        response = self.client.get("/tools/tester/noentry/")
        self.assertEqual(response.status_code, 404)

    def test_unknown_tool_is_404(self):
        response = self.client.get("/tools/tester/missing/")
        self.assertEqual(response.status_code, 404)

    def test_disabled_tool_stops_serving(self):
        for expected, action in (
            (200, None),
            (404, "disable"),
            (200, "enable"),
        ):
            if action == "disable":
                self.toolbox.runtime.disable("tester/panel")
            elif action == "enable":
                self.toolbox.runtime.enable("tester/panel")
            response = self.client.get("/tools/tester/panel/")
            try:
                self.assertEqual(response.status_code, expected, action or "initial")
            finally:
                response.close()

    def test_report_exposes_iframe_capability(self):
        items = {
            item["id"]: item
            for item in self.client.get("/api/tools").get_json()["data"]["items"]
        }
        self.assertIn("iframe", items["tester/panel"]["capabilities"]["ui"])
        self.assertIn("page", items["tester/plain"]["capabilities"]["ui"])
        self.assertEqual(items["tester/panel"]["summary"], "test")

    def test_report_exposes_presentation(self):
        """入口元数据随 /api/tools 输出：宿主据此生成入口，不需要硬编码工具 ID。"""
        items = {
            item["id"]: item
            for item in self.client.get("/api/tools").get_json()["data"]["items"]
        }
        self.assertEqual(
            items["tester/panel"]["presentation"],
            {"label": "面板", "group": "community", "icon": "tools", "order": 10},
        )
        # 未声明入口与未声明的工具都输出 null，前端据此不生成入口
        self.assertIsNone(items["tester/noentry"]["presentation"])
        self.assertIsNone(items["tester/plain"]["presentation"])

    def test_presentation_survives_disable(self):
        """入口元数据是清单事实，不随启停变化；显隐由前端按 state 判断。"""
        self.toolbox.runtime.disable("tester/panel")
        items = {
            item["id"]: item
            for item in self.client.get("/api/tools").get_json()["data"]["items"]
        }
        self.assertEqual(items["tester/panel"]["state"], "disabled")
        self.assertEqual(items["tester/panel"]["presentation"]["label"], "面板")


if __name__ == "__main__":
    unittest.main()
