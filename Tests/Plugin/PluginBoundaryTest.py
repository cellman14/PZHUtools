"""依赖方向与插件边界的静态守护。

这些规则由架构约定钉死，违规时测试先红：
- Core 不 import Accounts/Data/Plugin（最内层）；
- Accounts 不 import Data/Plugin；
- Data 不 import Plugin；
- 插件之间互不 import，也不越过 ctx 直接 import Accounts 内部或 App.Main；
- 插件使用 Library 包必须在 manifest.requires 中声明。
"""
from __future__ import annotations

import ast
import importlib
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

import Tests.support as support  # noqa: E402

LIBRARY_PACKAGES = {"chaoxing", "jwci", "pzhunews", "zx"}
PLUGIN_ROOT = APP / "Plugin"


def _py_files(directory: Path):
    return sorted(path for path in directory.rglob("*.py") if "__pycache__" not in path.parts)


def _imported_roots(path: Path) -> set[str]:
    """返回文件里所有绝对导入的顶层模块名；相对导入属于插件内部，忽略。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                continue
            if node.module:
                roots.add(node.module)
    return roots


def _plugin_keys() -> list[str]:
    return sorted(
        path.name
        for path in PLUGIN_ROOT.iterdir()
        if path.is_dir() and path.name not in {"base", "__pycache__"} and not path.name.startswith(".")
    )


class DependencyDirectionTest(unittest.TestCase):
    def _assert_no_imports(self, directory: Path, forbidden: set[str], label: str) -> None:
        offenders = []
        for path in _py_files(directory):
            for root in _imported_roots(path):
                top = root.split(".", 1)[0]
                if top in forbidden:
                    offenders.append(f"{path.relative_to(directory.parent)}: {root}")
        self.assertEqual(offenders, [], f"{label} 违反依赖方向")

    def test_core_imports_nothing_outward(self):
        self._assert_no_imports(
            APP / "Core", {"Accounts", "Data", "Plugin", "App"}, "Core"
        )

    def test_accounts_does_not_import_data_or_plugin(self):
        self._assert_no_imports(
            APP / "Accounts", {"Data", "Plugin", "App"}, "Accounts"
        )

    def test_data_does_not_import_plugin(self):
        self._assert_no_imports(APP / "Data", {"Plugin", "App"}, "Data")

    def test_library_does_not_import_app(self):
        self._assert_no_imports(
            APP.parent / "Library",
            {"App", "Core", "Accounts", "Data", "Plugin"},
            "Library",
        )


class PluginIsolationTest(unittest.TestCase):
    def test_plugins_do_not_import_each_other(self):
        keys = _plugin_keys()
        offenders = []
        for key in keys:
            own = f"pzhutools_plugin_{key}"
            others = {f"Plugin.{other}" for other in keys if other != key}
            other_modules = {f"pzhutools_plugin_{other}" for other in keys if other != key}
            for path in _py_files(PLUGIN_ROOT / key):
                for root in _imported_roots(path):
                    if root == own or root.startswith(own + "."):
                        continue
                    if root in others or any(root.startswith(name + ".") for name in others):
                        offenders.append(f"{path.relative_to(APP)}: {root}")
                    if root in other_modules or any(
                        root.startswith(name + ".") for name in other_modules
                    ):
                        offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "插件之间不允许互相 import")

    def test_plugins_use_context_not_accounts_internals(self):
        offenders = []
        for key in _plugin_keys():
            for path in _py_files(PLUGIN_ROOT / key):
                for root in _imported_roots(path):
                    top = root.split(".", 1)[0]
                    if top in {"Accounts", "Main", "App"}:
                        offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "插件只能经 ctx.accounts 使用账号能力")

    def test_plugin_library_imports_declared_in_manifest(self):
        offenders = []
        for key in _plugin_keys():
            support.load_plugin_package(key)
            manifest = importlib.import_module(
                f"pzhutools_plugin_{key}.manifest"
            ).MANIFEST
            used: set[str] = set()
            for path in _py_files(PLUGIN_ROOT / key):
                used |= {root.split(".", 1)[0] for root in _imported_roots(path)}
            missing = (used & LIBRARY_PACKAGES) - set(manifest.requires)
            if missing:
                offenders.append(f"{key}: {sorted(missing)} 未在 requires 声明")
        self.assertEqual(offenders, [])

    def test_plugin_directories_exist_for_all_manifests(self):
        keys = _plugin_keys()
        self.assertIn("dashboard", keys)
        self.assertIn("feed", keys)
        self.assertIn("news", keys)
        self.assertIn("schedule", keys)


if __name__ == "__main__":
    unittest.main()
