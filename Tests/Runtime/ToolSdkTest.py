"""工具 SDK 运行时：按工具能力工厂、页面/动作调用、崩溃隔离与清理。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Ui import UiRegistry  # noqa: E402
from Runtime import PageNotFound, ActionNotFound, ToolError, ToolRuntime  # noqa: E402
from Runtime.Toolbox import build_toolbox  # noqa: E402


class FakeAccounts:
    def status(self, provider: str) -> str:
        return "missing"

    def providers(self) -> list:
        return []


class FakeData:
    def todos(self, include_done: bool = False) -> list:
        return []


STORAGE_TOOL = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _render(ctx):
    return ctx.ui.page([ctx.ui.text(str(ctx.storage.kv.get("who")))])


def setup(ctx):
    ctx.storage.kv.set("who", ctx.tool_id)
    ctx.ui.register_page("index", title="存储", render=_render)
'''

CRASH_TOOL = '''
def _render(ctx):
    raise RuntimeError("render boom")


def _explode(ctx):
    raise RuntimeError("action boom")


def setup(ctx):
    ctx.ui.register_page("index", title="崩溃", render=_render)
    ctx.ui.on_action("explode", _explode)
'''

FORM_TOOL = '''
def setup(ctx):
    ctx.ui.register_page(
        "index",
        title="表单",
        render=lambda ctx: ctx.ui.page([
            ctx.ui.form(
                [{"name": "x", "label": "X"}],
                "提交",
                lambda ctx, data: {"got": data},
            )
        ]),
    )
'''

JOB_TOOL = '''
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _job(ctx):
    (HERE / "job.txt").write_text(ctx.tool_id, encoding="utf-8")


def setup(ctx):
    ctx.jobs.every(60, _job)
'''

CARD_TOOL = '''
def _render(ctx):
    return ctx.ui.page([ctx.ui.text("card")])


def setup(ctx):
    ctx.ui.register_page("card", title="卡片", render=_render)
'''

USE_UI_UNDECLARED = '''
def setup(ctx):
    ctx.ui
'''

USE_HTTP_UNDECLARED = '''
def setup(ctx):
    ctx.http.get("https://example.com/")
'''


class ToolSdkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            os.environ, {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.root = self.tmp / "tools"
        self.root.mkdir()
        self.addCleanup(self._purge)

    @staticmethod
    def _purge() -> None:
        for name in [n for n in sys.modules if n.startswith("pzhutools_tool_")]:
            sys.modules.pop(name, None)

    def _write(self, name: str, requires: str, source: str) -> Path:
        directory = self.root / name
        directory.mkdir()
        (directory / "tool.toml").write_text(
            "[tool]\n"
            f'id = "tester/{name}"\n'
            f'name = "{name}"\n'
            'version = "0.1.0"\n'
            "api = 1\n"
            'summary = "test"\n'
            'author = "tester"\n'
            "\n"
            f"{requires}",
            encoding="utf-8",
        )
        (directory / "main.py").write_text(source, encoding="utf-8")
        return directory

    def _toolbox(self, **kwargs):
        return build_toolbox(
            {"accounts": FakeAccounts(), "data": FakeData()},
            roots=self.root,
            db_path=self.tmp / "data" / "pzhutools.db",
            **kwargs,
        )

    def test_storage_factory_isolated_between_tools(self):
        self._write("alpha", '[requires]\nstorage = ["kv"]\nui = ["page"]\n', STORAGE_TOOL)
        self._write("beta", '[requires]\nstorage = ["kv"]\nui = ["page"]\n', STORAGE_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        alpha = toolbox.runtime.invoke_page("tester/alpha", "index")
        beta = toolbox.runtime.invoke_page("tester/beta", "index")
        self.assertEqual(alpha["blocks"][0]["text"], "tester/alpha")
        self.assertEqual(beta["blocks"][0]["text"], "tester/beta")
        self.assertNotEqual(
            self.tmp / "data" / "storage" / "tester" / "alpha",
            self.tmp / "data" / "storage" / "tester" / "beta",
        )

    def test_report_includes_pages(self):
        self._write("alpha", '[requires]\nstorage = ["kv"]\nui = ["page"]\n', STORAGE_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        item = toolbox.runtime.report()[0]
        self.assertEqual(item["pages"], [{"name": "index", "title": "存储"}])

    def test_card_page_requires_card_kind(self):
        self._write("card", '[requires]\nui = ["card"]\n', CARD_TOOL)
        self._write("pageonly", '[requires]\nui = ["page"]\n', CARD_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        self.assertEqual(toolbox.runtime.get("tester/card").state, "enabled")
        page = toolbox.runtime.invoke_page("tester/card", "card")
        self.assertEqual(page["blocks"][0]["text"], "card")
        record = toolbox.runtime.get("tester/pageonly")
        self.assertEqual(record.state, "failed")
        self.assertIn("card", record.error)

    def test_action_receives_payload_and_returns_result(self):
        self._write("form", '[requires]\nui = ["page"]\n', FORM_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        schema = toolbox.runtime.invoke_page("tester/form", "index")
        action_id = schema["blocks"][0]["action"]
        self.assertEqual(
            toolbox.runtime.invoke_action("tester/form", action_id, {"x": "1"}),
            {"got": {"x": "1"}},
        )
        self.assertEqual(
            toolbox.runtime.invoke_action("tester/form", action_id, None),
            {"got": {}},
        )

    def test_undeclared_ui_is_absent(self):
        self._write("noui", "", USE_UI_UNDECLARED)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        record = toolbox.runtime.get("tester/noui")
        self.assertEqual(record.state, "failed")
        self.assertIn("CapabilityNotDeclared", record.error)

    def test_undeclared_http_cannot_network(self):
        self._write("nohttp", "", USE_HTTP_UNDECLARED)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        record = toolbox.runtime.get("tester/nohttp")
        self.assertEqual(record.state, "failed")
        self.assertIn("CapabilityNotDeclared", record.error)
        self.assertIn("http", record.error)

    def test_missing_page_and_action(self):
        self._write("alpha", '[requires]\nstorage = ["kv"]\nui = ["page"]\n', STORAGE_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        with self.assertRaises(PageNotFound):
            toolbox.runtime.invoke_page("tester/alpha", "missing")
        with self.assertRaises(ActionNotFound):
            toolbox.runtime.invoke_action("tester/alpha", "missing")

    def test_page_crash_is_contained_and_counted(self):
        self._write("crash", '[requires]\nui = ["page"]\n', CRASH_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        with self.assertRaises(ToolError):
            toolbox.runtime.invoke_page("tester/crash", "index")
        record = toolbox.runtime.get("tester/crash")
        self.assertEqual(record.state, "enabled")
        self.assertEqual(record.faults, 1)

    def test_action_crash_is_contained(self):
        self._write("crash", '[requires]\nui = ["page"]\n', CRASH_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        with self.assertRaises(ToolError):
            toolbox.runtime.invoke_action("tester/crash", "explode")
        self.assertEqual(toolbox.runtime.get("tester/crash").faults, 1)

    def test_five_faults_disable_and_clean_up(self):
        self._write("crash", '[requires]\nui = ["page"]\n', CRASH_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        for _ in range(5):
            with self.assertRaises(ToolError):
                toolbox.runtime.invoke_page("tester/crash", "index")
        record = toolbox.runtime.get("tester/crash")
        self.assertEqual(record.state, "failed")
        self.assertIn("连续失败 5 次", record.error)
        self.assertEqual(toolbox.ui.items("tester/crash"), [])
        self.assertEqual(toolbox.ui.action_names("tester/crash"), [])
        with self.assertRaises(ToolError):
            toolbox.runtime.context_for("tester/crash")

    def test_jobs_factory_uses_live_context_and_teardown_cancels(self):
        self._write("job", "[requires]\njobs = true\n", JOB_TOOL)
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        jobs = toolbox.scheduler.jobs("tester/job")
        self.assertEqual(len(jobs), 1)
        jobs[0].fn()
        self.assertEqual(
            (self.root / "job" / "job.txt").read_text(encoding="utf-8"), "tester/job"
        )
        toolbox.runtime.teardown_all()
        self.assertEqual(toolbox.scheduler.jobs(), [])
        with self.assertRaises(ToolError):
            toolbox.runtime.context_for("tester/job")

    def test_context_for_rejects_unknown(self):
        toolbox = self._toolbox()
        toolbox.runtime.load_all()
        with self.assertRaises(ToolError):
            toolbox.runtime.context_for("tester/none")


if __name__ == "__main__":
    unittest.main()
