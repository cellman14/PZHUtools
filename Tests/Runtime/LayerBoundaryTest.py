"""依赖方向与工具边界的静态守护。

分层（P0.1 目录重排后）：

- ``Kernel`` 不 import ``Adapters`` / ``Capabilities`` / ``Runtime`` / ``Shell`` /
  ``BuiltinTools``，且不出现任何渠道名；
- ``Adapters`` 不 import App 层任何模块，只经 ``Src/Boot/*Boot.py`` 对外；
- ``Capabilities`` 不 import ``Runtime`` / ``Shell`` / ``BuiltinTools``；
- ``Runtime`` 不 import ``BuiltinTools`` 或 ``Shell``（工具由加载器按目录发现，不被反向依赖）；
- ``Shell`` 不直接 import ``Adapters`` 或具体工具，只经 Runtime 与 Capabilities；
- 内置工具之间互不 import，不直接 import 宿主层，也不绕过 ``ctx.http`` 使用网络库。
"""
from __future__ import annotations

import ast
import re
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

ADAPTER_PACKAGES = {"chaoxing", "dormitory", "jwci", "pzhunews", "zx"}
BUILTIN_ROOT = APP / "BuiltinTools"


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
            APP / "Kernel",
            {
                "Adapters", "Capabilities", "Runtime", "Shell",
                "BuiltinTools", "App", "Main",
            },
            "Kernel",
        )

    def test_kernel_contains_no_channel_names(self):
        """渠道名只属于 Adapters；Kernel 不感知任何上游。"""
        pattern = re.compile(r"\b(chaoxing|dormitory|jwci|pzhunews|zx)\b", re.IGNORECASE)
        offenders = []
        for path in _py_files(APP / "Kernel"):
            text = path.read_text(encoding="utf-8")
            for match in pattern.finditer(text):
                line = text.count("\n", 0, match.start()) + 1
                offenders.append(
                    f"{path.relative_to(APP)}:{line}: {match.group(0)}"
                )
        self.assertEqual(offenders, [], "Kernel 中不允许出现渠道名")

    def test_adapters_do_not_import_app_layers(self):
        self._assert_no_imports(
            APP / "Adapters",
            {
                "Kernel", "Capabilities", "Runtime", "Shell",
                "BuiltinTools", "App", "Main",
            },
            "Adapters",
        )

    def test_app_imports_adapters_only_through_boot(self):
        """Adapters 的跨模块入站面只有 ``Src/Boot/*Boot.py``。"""
        offenders = []
        for path in _py_files(APP):
            if "Adapters" in path.relative_to(APP).parts:
                continue
            for root in _imported_roots(path):
                parts = root.split(".")
                if parts[0] != "Adapters":
                    continue
                if len(parts) < 5 or parts[2:4] != ["Src", "Boot"]:
                    offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "Adapters 只能经 Src/Boot 被引用")

    def test_accounts_capability_does_not_import_upward(self):
        self._assert_no_imports(
            APP / "Capabilities" / "Accounts",
            {"Runtime", "Shell", "BuiltinTools", "App", "Main"},
            "Capabilities/Accounts",
        )

    def test_data_capability_does_not_import_upward(self):
        self._assert_no_imports(
            APP / "Capabilities" / "Data",
            {"Runtime", "Shell", "BuiltinTools", "App", "Main"},
            "Capabilities/Data",
        )

    def test_runtime_does_not_import_tools(self):
        self._assert_no_imports(
            APP / "Runtime",
            {"BuiltinTools", "Adapters", "Shell", "App", "Main"},
            "Runtime",
        )

    def test_shell_does_not_call_adapters_or_tools(self):
        self._assert_no_imports(
            APP / "Shell", {"Adapters", "BuiltinTools"}, "Shell"
        )

    def test_capabilities_do_not_import_shell_or_tools(self):
        self._assert_no_imports(
            APP / "Capabilities",
            {"Shell", "BuiltinTools"},
            "Capabilities",
        )


class AdapterBoundaryTest(unittest.TestCase):
    def test_capabilities_call_every_adapter_through_boot(self):
        """能力层必须经 Boot 使用全部适配器，不能绕过入站面。"""
        used: dict[str, set[str]] = {}
        for path in _py_files(APP / "Capabilities"):
            for root in _imported_roots(path):
                parts = root.split(".")
                if parts[0] != "Adapters" or len(parts) < 2:
                    continue
                used.setdefault(parts[1], set()).add(str(path.relative_to(APP)))
                self.assertEqual(
                    parts[2:4],
                    ["Src", "Boot"],
                    f"{path.relative_to(APP)} 必须经 Src/Boot 引用 {parts[1]}",
                )
        self.assertEqual(
            set(used),
            ADAPTER_PACKAGES,
            "能力层未覆盖全部适配器",
        )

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

    def _tool_dirs(self) -> list[Path]:
        if not BUILTIN_ROOT.is_dir():
            return []
        return sorted(
            path
            for path in BUILTIN_ROOT.iterdir()
            if path.is_dir()
            and path.name != "__pycache__"
            and not path.name.startswith(".")
        )

    def test_builtin_tools_only_use_context(self):
        forbidden = {
            "Kernel", "Adapters", "Capabilities", "Runtime",
            "Shell", "App", "Main",
        }
        offenders = []
        for path in _py_files(BUILTIN_ROOT):
            for root in _imported_roots(path):
                top = root.split(".", 1)[0]
                if top in forbidden:
                    offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "内置工具只能经 ctx 使用平台能力")

    def test_builtin_tools_do_not_import_each_other(self):
        tool_dirs = self._tool_dirs()
        offenders = []
        for tool in tool_dirs:
            for path in _py_files(tool):
                for root in _imported_roots(path):
                    parts = root.split(".")
                    if len(parts) < 2 or parts[0] != "BuiltinTools":
                        continue
                    if parts[1] != tool.name:
                        offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "工具之间禁止互相 import")

    def test_builtin_tools_do_not_bypass_ctx_http(self):
        """联网必须走 ctx.http；工具内不得直接用网络库。"""
        banned = {"requests", "aiohttp", "httpx", "socket"}
        banned_prefixes = ("urllib.request", "http.client")
        offenders = []
        for path in _py_files(BUILTIN_ROOT):
            for root in _imported_roots(path):
                if root.split(".", 1)[0] in banned or root.startswith(banned_prefixes):
                    offenders.append(f"{path.relative_to(APP)}: {root}")
        self.assertEqual(offenders, [], "工具联网必须走 ctx.http")


if __name__ == "__main__":
    unittest.main()
