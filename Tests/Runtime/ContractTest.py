"""SDK 契约冻结：api=1、能力方法预算（业务 24 / UI 14）与工具清单一致性。"""
from __future__ import annotations

import inspect
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.Capability import Accounts  # noqa: E402
from Capabilities.Data.Capability import Data  # noqa: E402
from Capabilities.Http import Http  # noqa: E402
from Capabilities.Jobs import Jobs  # noqa: E402
from Capabilities.Notify import Notify  # noqa: E402
from Capabilities.Storage import Storage, _Files, _Kv  # noqa: E402
from Capabilities.Ui import Ui  # noqa: E402
from Runtime.Manifest import TOOL_API_VERSION  # noqa: E402
from Runtime.Permissions import CAPABILITY_NAMES  # noqa: E402

TOOL_ID = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")


def _public_functions(cls) -> set[str]:
    return {
        name
        for name, member in inspect.getmembers(cls, predicate=inspect.isfunction)
        if not name.startswith("_")
    }


class SurfaceBudgetTest(unittest.TestCase):
    """方法预算：业务能力合计 24，UI 14。新增公开方法必须先改这里的账本。"""

    def test_ui_surface_is_fourteen(self):
        expected = {
            "page", "heading", "text", "list", "table", "card", "stat",
            "countdown", "form", "chart", "button", "divider",
            "register_page", "on_action",
        }
        self.assertEqual(_public_functions(Ui), expected)
        self.assertEqual(len(expected), 14)

    def test_business_surface_is_twenty_four(self):
        surface = {
            "accounts": _public_functions(Accounts),
            "data": _public_functions(Data),
            "http": _public_functions(Http),
            "storage": _public_functions(_Kv) | _public_functions(_Files),
            "jobs": _public_functions(Jobs),
            "notify": _public_functions(Notify),
        }
        expected = {
            "accounts": {"providers", "status"},
            "data": {
                "todos", "messages", "schedule", "courses", "news", "calendar",
                "study_overview", "study_detail", "exams", "grades",
            },
            "http": {"get", "post"},
            "storage": {"get", "set", "delete", "read", "write", "list"},
            "jobs": {"daily", "every", "cron"},
            "notify": {"send"},
        }
        self.assertEqual(surface, expected)
        self.assertEqual(sum(len(names) for names in surface.values()), 24)
        self.assertEqual(_public_functions(Storage), set())  # 只经 kv / files 两个属性暴露

    def test_capability_names_and_api_version(self):
        self.assertEqual(TOOL_API_VERSION, 1)
        self.assertEqual(
            CAPABILITY_NAMES,
            ("accounts", "data", "http", "storage", "jobs", "notify", "ui"),
        )


class ManifestConsistencyTest(unittest.TestCase):
    def _read(self, path: Path) -> dict:
        return tomllib.loads((path / "tool.toml").read_text(encoding="utf-8"))

    def test_builtin_tools_are_api_one_and_directory_matches(self):
        tools_dir = APP / "BuiltinTools"
        entries = [path for path in tools_dir.iterdir() if path.is_dir()]
        self.assertEqual(
            sorted(path.name for path in entries),
            ["grades", "inbox", "links", "news", "tasks", "timetable"],
        )
        for directory in entries:
            tool = self._read(directory)["tool"]
            self.assertEqual(tool["api"], 1, directory.name)
            self.assertRegex(tool["id"], TOOL_ID, directory.name)
            self.assertEqual(tool["id"].split("/", 1)[1], directory.name)
            self.assertIn("summary", tool)
            self.assertIn("author", tool)

    def test_hello_example_is_api_one_and_directory_matches(self):
        directory = ROOT / "Examples" / "hello"
        tool = self._read(directory)["tool"]
        self.assertEqual(tool["api"], 1)
        self.assertEqual(tool["id"], "pzhutools/hello")
        requires = self._read(directory)["requires"]
        self.assertEqual(requires["data"], ["todo"])
        self.assertEqual(requires["ui"], ["page"])

    def test_toolbox_example_is_an_iframe_tool(self):
        directory = ROOT / "Examples" / "toolbox"
        data = self._read(directory)
        self.assertEqual(data["tool"]["api"], 1)
        self.assertEqual(data["tool"]["id"], "pzhutools/toolbox")
        self.assertEqual(data["requires"]["ui"], ["iframe"])
        # 入口由清单声明，宿主不按工具 ID 硬编码侧边栏
        self.assertEqual(
            data["presentation"],
            {"label": "格式转换", "group": "platform", "icon": "convert", "order": 40},
        )
        self.assertTrue((directory / "static" / "index.html").is_file())

    def test_template_manifest_is_valid_shape(self):
        directory = ROOT / "pzhutools-tool-template"
        data = self._read(directory)
        self.assertRegex(data["tool"]["id"], TOOL_ID)
        self.assertEqual(data["tool"]["api"], 1)
        self.assertTrue((directory / "main.py").is_file())
        self.assertTrue((directory / "tests" / "test_smoke.py").is_file())
        self.assertTrue((directory / ".github" / "workflows" / "ci.yml").is_file())


if __name__ == "__main__":
    unittest.main()
