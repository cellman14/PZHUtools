"""工具路由：真实能力层 + 内置工具，页面渲染、动作调用与错误映射。"""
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

CRASH_TOOL = '''
def _render(ctx):
    raise RuntimeError("render boom")


def setup(ctx):
    ctx.ui.register_page("index", title="崩溃", render=_render)
'''


class ToolsRouteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            "os.environ", {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self._purge)

        crash_dir = self.tmp / "extra-tools" / "crash"
        crash_dir.mkdir(parents=True)
        (crash_dir / "tool.toml").write_text(
            "[tool]\n"
            'id = "tester/crash"\n'
            'name = "crash"\n'
            'version = "0.1.0"\n'
            "api = 1\n"
            'summary = "test"\n'
            'author = "tester"\n'
            "\n"
            '[requires]\nui = ["page"]\n',
            encoding="utf-8",
        )
        (crash_dir / "main.py").write_text(CRASH_TOOL, encoding="utf-8")

        self.db = self.tmp / "data" / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.vault = Vault(self.tmp / "data" / "vault")
        self.accounts = AccountManager(self.vault)
        self.addCleanup(self.accounts.close)
        self.sources = DataSources(self.vault)
        self.capabilities = build_capabilities(self.accounts, self.sources, vault=self.vault)
        self.toolbox = build_toolbox(
            {"accounts": self.capabilities.accounts, "data": self.capabilities.data},
            roots=[APP / "BuiltinTools", self.tmp / "extra-tools"],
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
            plugin_root=self.tmp / "no-plugins",
        )
        self.client = self.app.test_client()

    @staticmethod
    def _purge() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    def _body(self, response) -> dict:
        payload = response.get_json()
        self.assertIsInstance(payload, dict)
        self.assertIn("ok", payload)
        return payload

    def test_list_tools_reports_builtins(self):
        body = self._body(self.client.get("/api/tools"))
        items = {item["id"]: item for item in body["data"]["items"]}
        for tool_id in ("pzhutools/tasks", "pzhutools/news", "pzhutools/timetable", "pzhutools/inbox"):
            self.assertEqual(items[tool_id]["state"], "enabled")
            self.assertEqual([page["name"] for page in items[tool_id]["pages"]], ["index"])
            self.assertTrue(items[tool_id]["pages"][0]["title"])
            self.assertEqual(items[tool_id]["api"], 1)
        countdown = items["pzhutools/countdown"]
        self.assertEqual(countdown["state"], "enabled")
        self.assertEqual([page["name"] for page in countdown["pages"]], ["card", "index"])

    def test_every_builtin_page_renders(self):
        for tool_id, page_name in (
            ("pzhutools/tasks", "index"),
            ("pzhutools/news", "index"),
            ("pzhutools/timetable", "index"),
            ("pzhutools/inbox", "index"),
            ("pzhutools/countdown", "index"),
            ("pzhutools/countdown", "card"),
        ):
            response = self.client.get(f"/api/tools/{tool_id}/page/{page_name}")
            self.assertEqual(response.status_code, 200, f"{tool_id}/{page_name}")
            body = self._body(response)
            self.assertTrue(body["ok"], f"{tool_id}/{page_name}")
            self.assertEqual(body["data"]["type"], "page", f"{tool_id}/{page_name}")

    def test_action_roundtrip(self):
        schema = self._body(self.client.get("/api/tools/pzhutools/tasks/page/index"))["data"]
        button = next(block for block in schema["blocks"] if block["type"] == "button")
        response = self.client.post(
            f"/api/tools/pzhutools/tasks/action/{button['action']}", json={}
        )
        self.assertEqual(response.status_code, 200)
        body = self._body(response)
        self.assertEqual(body["data"]["result"], {"reload": True})

    def test_unknown_page_and_action_are_404(self):
        page = self.client.get("/api/tools/pzhutools/tasks/page/missing")
        self.assertEqual(page.status_code, 404)
        self.assertEqual(self._body(page)["error"]["code"], "not_found")
        action = self.client.post("/api/tools/pzhutools/tasks/action/missing", json={})
        self.assertEqual(action.status_code, 404)
        self.assertEqual(self._body(action)["error"]["code"], "not_found")

    def test_unknown_tool_is_tool_error(self):
        response = self.client.get("/api/tools/tester%2Fmissing/page/index")
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self._body(response)["error"]["code"], "tool_error")

    def test_crashing_page_maps_to_tool_error(self):
        response = self.client.get("/api/tools/tester%2Fcrash/page/index")
        self.assertEqual(response.status_code, 422)
        body = self._body(response)
        self.assertEqual(body["error"]["code"], "tool_error")
        self.assertIn("render boom", body["error"]["message"])
        # 宿主继续服务其它工具
        self.assertEqual(
            self.client.get("/api/tools/pzhutools/tasks/page/index").status_code, 200
        )


if __name__ == "__main__":
    unittest.main()
