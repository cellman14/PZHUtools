"""模板自带 smoke test：不装宿主也能验证工具的最小契约。

运行：python -m unittest discover -s tests -v
"""
from __future__ import annotations

import importlib.util
import re
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL_ID = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")


class FakeTodo:
    def __init__(self, title: str, course: str, deadline: str | None, url: str | None):
        self.title = title
        self.course = course
        self.deadline = deadline
        self.url = url


class FakeData:
    def __init__(self, todos: list[FakeTodo]):
        self._todos = todos

    def todos(self, include_done: bool = False) -> list[FakeTodo]:
        return list(self._todos)


class FakeUi:
    """记录注册结果的 Ui 替身；块形状与宿主一致。"""

    def __init__(self) -> None:
        self.pages: dict[str, dict] = {}
        self.actions: dict[str, object] = {}

    def page(self, blocks: list[dict]) -> dict:
        return {"type": "page", "blocks": blocks}

    def heading(self, text: str, level: int = 1) -> dict:
        return {"type": "heading", "text": text, "level": level}

    def text(self, text: str) -> dict:
        return {"type": "text", "text": text}

    def list(self, items: list[dict]) -> dict:
        return {"type": "list", "items": items}

    def stat(self, label: str, value: str) -> dict:
        return {"type": "stat", "label": label, "value": value}

    def button(self, label: str, on_click) -> dict:
        name = f"button-{len(self.actions) + 1}"
        self.actions[name] = on_click
        return {"type": "button", "label": label, "action": name}

    def register_page(self, name: str, *, title: str, render) -> None:
        self.pages[name] = {"title": title, "render": render}


class FakeContext:
    def __init__(self, todos: list[FakeTodo]):
        self.data = FakeData(todos)
        self.ui = FakeUi()


def load_main():
    spec = importlib.util.spec_from_file_location("template_main", ROOT / "main.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


class ManifestTest(unittest.TestCase):
    def test_manifest_fields(self):
        data = tomllib.loads((ROOT / "tool.toml").read_text(encoding="utf-8"))
        tool = data["tool"]
        self.assertRegex(tool["id"], TOOL_ID)
        self.assertEqual(tool["api"], 1)
        for field in ("name", "version", "summary", "author"):
            self.assertTrue(str(tool[field]).strip(), f"{field} 不能为空")
        self.assertIn("requires", data)


class PageTest(unittest.TestCase):
    def test_setup_registers_index_page(self):
        module = load_main()
        ctx = FakeContext([])
        module.setup(ctx)
        self.assertIn("index", ctx.ui.pages)

    def test_render_with_todos(self):
        module = load_main()
        ctx = FakeContext([FakeTodo("交作业", "高等数学", "2026-12-10", "https://example.test/1")])
        module.setup(ctx)
        page = ctx.ui.pages["index"]["render"](ctx)
        self.assertEqual(page["type"], "page")
        kinds = [block["type"] for block in page["blocks"]]
        self.assertIn("list", kinds)
        items = next(block for block in page["blocks"] if block["type"] == "list")["items"]
        self.assertEqual(items[0]["title"], "交作业")

    def test_render_empty(self):
        module = load_main()
        ctx = FakeContext([])
        module.setup(ctx)
        page = ctx.ui.pages["index"]["render"](ctx)
        self.assertNotIn("list", [block["type"] for block in page["blocks"]])

    def test_refresh_action(self):
        module = load_main()
        ctx = FakeContext([])
        module.setup(ctx)
        page = ctx.ui.pages["index"]["render"](ctx)
        button = next(block for block in page["blocks"] if block["type"] == "button")
        self.assertEqual(ctx.ui.actions[button["action"]](ctx), {"reload": True})


if __name__ == "__main__":
    unittest.main()
