"""工具运行时：发现、校验、Context、生命周期、故障停用与命名空间隔离。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Runtime import (  # noqa: E402
    CapabilityNotDeclared,
    ToolContext,
    ToolError,
    ToolRuntime,
    tool_module_name,
)
from Runtime.Permissions import Permissions  # noqa: E402


class FakeAccounts:
    def status(self, provider: str) -> str:
        return "missing"

    def providers(self) -> list:
        return []


class FakeData:
    def todos(self, include_done: bool = False) -> list:
        return []


RECORD_SETUP = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def setup(ctx):
    (HERE / "setup.txt").write_text(
        f"{ctx.tool_id}|{type(ctx.accounts).__name__}",
        encoding="utf-8",
    )
'''

RECORD_WITH_DATA = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def setup(ctx):
    (HERE / "setup.txt").write_text(
        f"{ctx.tool_id}|{type(ctx.accounts).__name__}|{type(ctx.data).__name__}",
        encoding="utf-8",
    )
'''

USE_DATA = '''
def setup(ctx):
    ctx.data.todos()
'''

USE_HTTP = '''
def setup(ctx):
    ctx.http.get("https://api.example.com")
'''

FAIL_SETUP = '''
def setup(ctx):
    raise RuntimeError("setup boom")
'''

FAIL_IMPORT = 'raise RuntimeError("import boom")\n'

CONTEXT_RULES = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def setup(ctx):
    assert ctx.tool_id
    try:
        ctx.tool_id = "changed"
    except AttributeError:
        pass
    else:
        raise AssertionError("ToolContext 可修改")
    try:
        ctx.unknown
    except AttributeError:
        pass
    else:
        raise AssertionError("未知属性没有抛 AttributeError")
    (HERE / "ok.txt").write_text("ok", encoding="utf-8")
'''

TEARDOWN_TOOL = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


def setup(ctx):
    with (ROOT / "order.log").open("a", encoding="utf-8") as fh:
        fh.write("setup:" + HERE.name + "\\n")


def teardown():
    with (ROOT / "order.log").open("a", encoding="utf-8") as fh:
        fh.write("teardown:" + HERE.name + "\\n")
'''

TEARDOWN_RAISES = '''
def setup(ctx):
    pass


def teardown():
    raise RuntimeError("teardown boom")
'''

COUNT_TOOL = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def setup(ctx):
    path = HERE / "setup.count"
    count = int(path.read_text(encoding="utf-8")) if path.exists() else 0
    path.write_text(str(count + 1), encoding="utf-8")


def teardown():
    path = HERE / "teardown.count"
    count = int(path.read_text(encoding="utf-8")) if path.exists() else 0
    path.write_text(str(count + 1), encoding="utf-8")
'''

RELATIVE_TOOL = '''
from pathlib import Path

from .helper import VALUE

HERE = Path(__file__).resolve().parent


def setup(ctx):
    (HERE / "value.txt").write_text(VALUE, encoding="utf-8")
'''


class ToolRuntimeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / "tools"
        self.root.mkdir()
        self.addCleanup(self._purge_tool_modules)

    @staticmethod
    def _purge_tool_modules() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    # ── 夹具 ──────────────────────────────────────────────────────
    def _write_tool(
        self,
        directory_name: str,
        *,
        root: Path | None = None,
        tool_id: str | None = None,
        requires: str = "",
        main_src: str | None = RECORD_SETUP,
        extra: dict[str, str] | None = None,
    ) -> Path:
        directory = (root or self.root) / directory_name
        directory.mkdir()
        tool_id = tool_id or f"tester/{directory_name}"
        (directory / "tool.toml").write_text(
            "[tool]\n"
            f'id = "{tool_id}"\n'
            f'name = "{directory_name}"\n'
            'version = "0.1.0"\n'
            "api = 1\n"
            'summary = "test"\n'
            'author = "tester"\n'
            "\n"
            f"{requires}",
            encoding="utf-8",
        )
        if main_src is not None:
            (directory / "main.py").write_text(main_src, encoding="utf-8")
        for name, content in (extra or {}).items():
            (directory / name).write_text(content, encoding="utf-8")
        return directory

    def _runtime(self, **kwargs) -> ToolRuntime:
        return ToolRuntime(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=self.root,
            **kwargs,
        )

    def _state(self, runtime: ToolRuntime, tool_id: str) -> dict:
        return next(item for item in runtime.report() if item["id"] == tool_id)
    # ── 正常加载 ──────────────────────────────────────────────────
    def test_valid_tool_loads_and_receives_context(self):
        directory = self._write_tool("demo")
        runtime = self._runtime()
        runtime.load_all()
        record = runtime.get("tester/demo")
        self.assertIsNotNone(record)
        self.assertEqual(record.state, "enabled")
        self.assertEqual(record.error, "")
        self.assertEqual(
            (directory / "setup.txt").read_text(encoding="utf-8"),
            "tester/demo|FakeAccounts",
        )
        self.assertIn(tool_module_name("tester/demo"), sys.modules)
        report = self._state(runtime, "tester/demo")
        self.assertEqual(report["name"], "demo")
        self.assertEqual(report["version"], "0.1.0")
        self.assertEqual(report["api"], 1)
        self.assertEqual(report["faults"], 0)
        self.assertEqual(report["capabilities"]["data"], [])

    def test_data_capability_only_when_declared(self):
        self._write_tool("withdata", requires='[requires]\ndata = ["todo"]\n', main_src=RECORD_WITH_DATA)
        self._write_tool("nodata", main_src=RECORD_WITH_DATA)
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/withdata").state, "enabled")
        self.assertEqual(
            (self.root / "withdata" / "setup.txt").read_text(encoding="utf-8"),
            "tester/withdata|FakeAccounts|FakeData",
        )
        self.assertEqual(runtime.get("tester/nodata").state, "failed")
        self.assertIn("CapabilityNotDeclared", runtime.get("tester/nodata").error)

    def test_accounts_is_implicit(self):
        directory = self._write_tool("demo")
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/demo").state, "enabled")
        self.assertTrue((directory / "setup.txt").is_file())

    def test_relative_import_and_namespace_isolation(self):
        self._write_tool(
            "one",
            main_src=RELATIVE_TOOL,
            extra={"helper.py": 'VALUE = "one"\n'},
        )
        self._write_tool(
            "two",
            main_src=RELATIVE_TOOL,
            extra={"helper.py": 'VALUE = "two"\n'},
        )
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/one").state, "enabled")
        self.assertEqual(runtime.get("tester/two").state, "enabled")
        self.assertEqual((self.root / "one" / "value.txt").read_text(encoding="utf-8"), "one")
        self.assertEqual((self.root / "two" / "value.txt").read_text(encoding="utf-8"), "two")
        self.assertNotEqual(
            tool_module_name("tester/one"), tool_module_name("tester/two")
        )

    def test_context_is_frozen_and_unknown_attrs_raise(self):
        directory = self._write_tool("rules", main_src=CONTEXT_RULES)
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/rules").state, "enabled")
        self.assertTrue((directory / "ok.txt").is_file())

    # ── 清单与加载失败隔离 ────────────────────────────────────────
    def test_invalid_manifest_isolated(self):
        self._write_tool("broken", main_src=FAIL_IMPORT)
        (self.root / "broken" / "tool.toml").write_text("[tool\n", encoding="utf-8")
        self._write_tool("healthy")
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(self._state(runtime, "broken")["state"], "invalid")
        self.assertEqual(runtime.get("tester/healthy").state, "enabled")
        self.assertTrue((self.root / "healthy" / "setup.txt").is_file())

    def test_missing_manifest_and_main(self):
        missing_manifest = self.root / "nomanifest"
        missing_manifest.mkdir()
        (missing_manifest / "main.py").write_text("x = 1\n", encoding="utf-8")
        self._write_tool("nomain", main_src=None)
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(self._state(runtime, "nomanifest")["state"], "invalid")
        self.assertEqual(runtime.get("tester/nomain").state, "failed")
        self.assertIn("main.py", runtime.get("tester/nomain").error)

    def test_missing_setup(self):
        self._write_tool("nosetup", main_src="x = 1\n")
        runtime = self._runtime()
        runtime.load_all()
        record = runtime.get("tester/nosetup")
        self.assertEqual(record.state, "failed")
        self.assertIn("setup", record.error)
        self.assertNotIn(tool_module_name("tester/nosetup"), sys.modules)

    def test_setup_exception_isolated_and_module_purged(self):
        self._write_tool("boom", main_src=FAIL_SETUP)
        self._write_tool("healthy")
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/boom").state, "failed")
        self.assertIn("setup boom", runtime.get("tester/boom").error)
        self.assertEqual(runtime.get("tester/healthy").state, "enabled")
        self.assertNotIn(tool_module_name("tester/boom"), sys.modules)

    def test_import_exception_isolated(self):
        self._write_tool("importboom", main_src='raise RuntimeError("import boom")\n')
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/importboom").state, "failed")
        self.assertIn("import boom", runtime.get("tester/importboom").error)
        self.assertNotIn(tool_module_name("tester/importboom"), sys.modules)

    def test_directory_name_must_match_id(self):
        self._write_tool("wrong", tool_id="tester/right")
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(self._state(runtime, "tester/right")["state"], "invalid")
        self.assertIn("不一致", self._state(runtime, "tester/right")["error"])

    def test_duplicate_id_is_invalid(self):
        other_root = self.tmp / "tools2"
        other_root.mkdir()
        self._write_tool("same", tool_id="tester/same")
        self._write_tool("same", tool_id="tester/same", root=other_root)
        runtime = ToolRuntime(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=[self.root, other_root],
        )
        runtime.load_all()
        states = [item["state"] for item in runtime.report()]
        self.assertEqual(states, ["enabled", "invalid"])
        self.assertIn("冲突", runtime.report()[1]["error"])

    def test_unavailable_declared_capability_is_invalid(self):
        directory = self._write_tool(
            "needshttp",
            requires='[requires]\nhttp = ["api.example.com"]\n',
            main_src=RECORD_SETUP,
        )
        runtime = self._runtime()
        runtime.load_all()
        record = runtime.get("tester/needshttp")
        self.assertEqual(record.state, "invalid")
        self.assertIn("http", record.error)
        self.assertFalse((directory / "setup.txt").exists())

    def test_undeclared_capability_raises(self):
        self._write_tool("useshttp", main_src=USE_HTTP)
        runtime = self._runtime()
        runtime.load_all()
        record = runtime.get("tester/useshttp")
        self.assertEqual(record.state, "failed")
        self.assertIn("CapabilityNotDeclared", record.error)

    def test_use_data_without_declaration_fails(self):
        self._write_tool("usesdata", main_src=USE_DATA)
        runtime = self._runtime()
        runtime.load_all()
        self.assertEqual(runtime.get("tester/usesdata").state, "failed")
        self.assertIn("CapabilityNotDeclared", runtime.get("tester/usesdata").error)

    def test_disabled_tool_is_not_imported(self):
        self._write_tool("off", main_src='raise RuntimeError("must not import")\n')
        runtime = self._runtime(disabled={"tester/off"})
        runtime.load_all()
        record = runtime.get("tester/off")
        self.assertEqual(record.state, "disabled")
        self.assertEqual(record.error, "")
        self.assertNotIn(tool_module_name("tester/off"), sys.modules)

    def test_missing_root_is_fine(self):
        runtime = ToolRuntime(
            {"accounts": FakeAccounts()},
            roots=self.tmp / "missing",
        )
        self.assertEqual(runtime.load_all(), [])

    # ── 生命周期 ──────────────────────────────────────────────────
    def test_teardown_reverse_order(self):
        for name in ("alpha", "beta", "gamma"):
            self._write_tool(name, main_src=TEARDOWN_TOOL)
        runtime = self._runtime()
        runtime.load_all()
        runtime.teardown_all()
        lines = (self.root / "order.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, [
            "setup:alpha", "setup:beta", "setup:gamma",
            "teardown:gamma", "teardown:beta", "teardown:alpha",
        ])
        self.assertNotIn(tool_module_name("tester/alpha"), sys.modules)

    def test_teardown_exception_does_not_block_others(self):
        self._write_tool("boom", main_src=TEARDOWN_RAISES)
        self._write_tool("fine", main_src=TEARDOWN_TOOL)
        runtime = self._runtime()
        runtime.load_all()
        runtime.teardown_all()  # 不应抛异常
        lines = (self.root / "order.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, ["setup:fine", "teardown:fine"])
        self.assertIn("teardown 失败", runtime.get("tester/boom").error)

    def test_disable_and_enable(self):
        directory = self._write_tool("count", main_src=COUNT_TOOL)
        runtime = self._runtime()
        runtime.load_all()
        runtime.disable("tester/count")
        self.assertEqual(runtime.get("tester/count").state, "disabled")
        self.assertEqual((directory / "teardown.count").read_text(encoding="utf-8"), "1")
        self.assertNotIn(tool_module_name("tester/count"), sys.modules)
        runtime.enable("tester/count")
        self.assertEqual(runtime.get("tester/count").state, "enabled")
        self.assertEqual((directory / "setup.count").read_text(encoding="utf-8"), "2")

    def test_disable_unknown_tool_raises(self):
        runtime = self._runtime()
        with self.assertRaises(ToolError):
            runtime.disable("tester/missing")

    def test_enable_invalid_state_raises(self):
        self._write_tool("demo")
        runtime = self._runtime()
        runtime.load_all()
        with self.assertRaises(ToolError):
            runtime.enable("tester/demo")

    # ── 故障计数与停用 ────────────────────────────────────────────
    def test_faults_below_threshold_keep_tool_enabled(self):
        directory = self._write_tool("demo", main_src=TEARDOWN_TOOL)
        runtime = self._runtime()
        runtime.load_all()
        for index in range(4):
            self.assertEqual(runtime.record_fault("tester/demo", "boom"), index + 1)
        self.assertEqual(runtime.get("tester/demo").state, "enabled")
        self.assertEqual(runtime.get("tester/demo").faults, 4)
        self.assertFalse((directory.parent / "order.log").read_text(encoding="utf-8").count("teardown:"))

    def test_fifth_fault_disables_and_tears_down(self):
        directory = self._write_tool("demo", main_src=TEARDOWN_TOOL)
        runtime = self._runtime()
        runtime.load_all()
        for _ in range(4):
            runtime.record_fault("tester/demo", "boom")
        self.assertEqual(runtime.record_fault("tester/demo", "boom"), 5)
        record = runtime.get("tester/demo")
        self.assertEqual(record.state, "failed")
        self.assertEqual(record.faults, 5)
        self.assertIn("连续失败 5 次", record.error)
        self.assertNotIn(tool_module_name("tester/demo"), sys.modules)
        lines = (directory.parent / "order.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, ["setup:demo", "teardown:demo"])
        # 已经 failed 后不再计数
        self.assertEqual(runtime.record_fault("tester/demo", "boom"), 5)

    def test_success_resets_faults(self):
        self._write_tool("demo")
        runtime = self._runtime()
        runtime.load_all()
        for _ in range(4):
            runtime.record_fault("tester/demo", "boom")
        runtime.record_success("tester/demo")
        self.assertEqual(runtime.get("tester/demo").faults, 0)
        for _ in range(4):
            runtime.record_fault("tester/demo", "boom")
        self.assertEqual(runtime.get("tester/demo").state, "enabled")
        runtime.record_fault("tester/demo", "boom")
        self.assertEqual(runtime.get("tester/demo").state, "failed")

    def test_record_fault_unknown_tool(self):
        runtime = self._runtime()
        self.assertEqual(runtime.record_fault("tester/missing", "boom"), 0)
        runtime.record_success("tester/missing")  # 不应抛异常

    # ── Context 单元行为 ─────────────────────────────────────────
    def test_tool_context_rejects_missing_provided_capability(self):
        with self.assertRaises(ToolError):
            ToolContext("tester/demo", Permissions(data=("todo",)), {"accounts": FakeAccounts()})

    def test_tool_context_undeclared_capability(self):
        ctx = ToolContext("tester/demo", Permissions(), {"accounts": FakeAccounts()})
        with self.assertRaises(CapabilityNotDeclared):
            _ = ctx.data
        with self.assertRaises(AttributeError):
            _ = ctx.logger

    def test_tool_context_is_frozen(self):
        ctx = ToolContext("tester/demo", Permissions(), {"accounts": FakeAccounts()})
        with self.assertRaises(AttributeError):
            ctx.tool_id = "other"  # type: ignore[misc]


if __name__ == "__main__":
    unittest.main()
