"""依赖方向与插件边界的静态守护。

分层（P0.1 目录重排后）：
- ``Kernel`` 不 import ``Adapters`` / ``Capabilities`` / ``Runtime`` / ``Plugin``；
- ``Adapters`` 不 import App 层任何模块，只经 ``Src/Boot/*Boot.py`` 对外；
- ``Capabilities`` 不 import ``Runtime`` / ``Plugin``；
- ``Runtime`` 不 import ``Plugin``（工具由加载器按目录发现，不被反向依赖）；
- 插件之间互不 import，也不越过 ctx 直接 import ``Capabilities`` 内部或 ``Main``；
- 插件使用 ``Adapters`` 下的库必须在 ``manifest.requires`` 中声明。

已知欠账（P1 处理，本文件暂不守护）：插件仍直接 import ``Kernel`` 的异常与
原子写工具，以及 ``Adapters`` 的解析辅助函数，尚未收敛到 ``Context``。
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

ADAPTER_PACKAGES = {"chaoxing", "jwci", "pzhunews", "zx"}
PLUGIN_ROOT = APP / "Plugin"
BUILTIN_ROOT = APP / "BuiltinTools"
APP_LAYERS = {"Kernel", "Adapters", "Capabilities", "Runtime", "Plugin", "BuiltinTools", "App", "Main"}


def _py_files(directory: Path):
    return sorted(path for path in directory.rglob("*.py") if "__pycache__" not in path.parts)


def _imported_roots(path: Path) -> set[str]:
    """返回文件里所有绝对导入的模块名；相对导入属于包内部，忽略。"""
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
        if path.is_dir() and path.name not in {"__pycache__"} and not path.name.startswith(".")
    )


def _adapter_imports(path: Path) -> set[str]:
    """``Adapters.<pkg>....`` → ``<pkg>``。"""
    found: set[str] = set()
    for root in _imported_roots(path):
        parts = root.split(".")
        if len(parts) >= 2 and parts[0] == "Adapters":
            found.add(parts[1])
    return found


class DependencyDirectionTest(unittest.TestCase):
    def _assert_no_imports(self, directory: Path, forbidden: set[str], label: str) -> None:
        offenders = []
        for path in _py_files(directory):
            for root in _imported_roots(path):
                top = root.split(".", 1)[0]
                if top in forbidden:
                    offenders.append(f"{path.relative_to(APP.parent)}: {root}")
        self.assertEqual(offenders, [], f"{label} 违反依赖方向")

    def test_kernel_imports_nothing_outward(self):
        self._assert_no_imports(
            APP / "Kernel", {"Adapters", "Capabilities", "Runtime", "Plugin", "App", "Main"}, "Kernel"
        )

    def test_adapters_do_not_import_app_layers(self):
        self._assert_no_imports(
            APP / "Adapters", {"Kernel", "Capabilities", "Runtime", "Plugin", "App", "Main"}, "Adapters"
        )

    def test_accounts_capability_does_not_import_upward(self):
        self._assert_no_imports(
            APP / "Capabilities" / "Accounts",
            {"Runtime", "Plugin", "App", "Main"},
            "Capabilities/Accounts",
        )

    def test_data_capability_does_not_import_upward(self):
        self._assert_no_imports(
            APP / "Capabilities" / "Data",
            {"Runtime", "Plugin", "App", "Main"},
            "Capabilities/Data",
        )

    def test_runtime_does_not_import_tools(self):
        self._assert_no_imports(
            APP / "Runtime",
            {"Plugin", "BuiltinTools", "Adapters", "App", "Main"},
            "Runtime",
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

    def test_plugins_use_context_not_capability_internals(self):
        offenders = []
        for key in _plugin_keys():
            for path in _py_files(PLUGIN_ROOT / key):
                for root in _imported_roots(path):
                    top = root.split(".", 1)[0]
                    if top in {"Capabilities", "Main", "App"}:
                        offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "插件只能经 ctx 使用平台能力")

    def test_plugin_adapter_imports_declared_in_manifest(self):
        offenders = []
        for key in _plugin_keys():
            support.load_plugin_package(key)
            manifest = importlib.import_module(
                f"pzhutools_plugin_{key}.manifest"
            ).MANIFEST
            used: set[str] = set()
            for path in _py_files(PLUGIN_ROOT / key):
                used |= _adapter_imports(path)
            missing = used - set(manifest.requires)
            if missing:
                offenders.append(f"{key}: {sorted(missing)} 未在 requires 声明")
        self.assertEqual(offenders, [])

    def test_plugin_directories_exist_for_all_manifests(self):
        keys = _plugin_keys()
        self.assertIn("dashboard", keys)
        self.assertIn("feed", keys)
        self.assertIn("news", keys)
        self.assertIn("schedule", keys)


class AdapterBoundaryTest(unittest.TestCase):
    def test_every_adapter_exposes_a_boot_file(self):
        missing = [
            name
            for name in sorted(ADAPTER_PACKAGES)
            if not (APP / "Adapters" / name / "Src" / "Boot").is_dir()
        ]
        self.assertEqual(missing, [], "每个适配器必须有 Src/Boot 入站面")

    def test_no_top_level_adapter_packages_remain(self):
        for name in ADAPTER_PACKAGES:
            self.assertFalse((APP.parent / name).exists(), f"{name} 仍残留在仓库根目录")


class BuiltinToolBoundaryTest(unittest.TestCase):
    """内置工具只能通过 Context 使用平台能力，不能反向 import 宿主层。"""

    def test_builtin_tools_only_use_context(self):
        if not BUILTIN_ROOT.is_dir():
            return
        forbidden = {"Kernel", "Adapters", "Capabilities", "Runtime", "Plugin", "App", "Main"}
        offenders = []
        for path in _py_files(BUILTIN_ROOT):
            for root in _imported_roots(path):
                top = root.split(".", 1)[0]
                if top in forbidden:
                    offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "内置工具只能经 ctx 使用平台能力")


if __name__ == "__main__":
    unittest.main()
