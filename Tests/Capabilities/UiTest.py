"""ctx.ui：14 个公开方法、块形状校验与页面/动作注册表隔离。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Errors import UiError  # noqa: E402
from Capabilities.Ui import Ui, UiRegistry  # noqa: E402


def _ui(kinds=("page",), tool_id: str = "tester/ui", registry: UiRegistry | None = None) -> Ui:
    return Ui(tool_id, kinds, registry or UiRegistry())


class ConstructorTest(unittest.TestCase):
    def test_block_shapes(self):
        ui = _ui()
        self.assertEqual(ui.heading("标题", 2), {"type": "heading", "text": "标题", "level": 2})
        self.assertEqual(ui.text("正文"), {"type": "text", "text": "正文"})
        self.assertEqual(
            ui.list([{"title": "一", "subtitle": "s", "level": "L1"}]),
            {"type": "list", "items": [{"title": "一", "subtitle": "s", "level": "L1"}]},
        )
        self.assertEqual(
            ui.table([{"key": "k", "label": "列"}], [["v"]]),
            {"type": "table", "columns": [{"key": "k", "label": "列"}], "rows": [["v"]]},
        )
        self.assertEqual(
            ui.card("卡片", [ui.text("x")]),
            {"type": "card", "title": "卡片", "blocks": [{"type": "text", "text": "x"}]},
        )
        self.assertEqual(ui.stat("指标", 3), {"type": "stat", "label": "指标", "value": "3"})
        self.assertEqual(
            ui.countdown("2026-12-12T09:00:00+08:00", "距离最近考试"),
            {
                "type": "countdown",
                "target": "2026-12-12T09:00:00+08:00",
                "label": "距离最近考试",
            },
        )
        self.assertEqual(
            ui.countdown("2026-12-12T09:00:00"),
            {"type": "countdown", "target": "2026-12-12T09:00:00"},
        )
        self.assertEqual(ui.divider(), {"type": "divider"})
        page = ui.page([ui.divider()])
        self.assertEqual(page, {"type": "page", "blocks": [{"type": "divider"}]})

    def test_list_item_action_registers_and_validates(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        seen = []
        block = ui.list([
            {"title": "下一场", "action": lambda ctx: seen.append(ctx) or {"reload": True}},
        ])
        item = block["items"][0]
        self.assertTrue(item["action"].startswith("item-"))
        action = registry.action("tester/ui", item["action"])
        self.assertEqual(action("CTX", {"ignored": 1}), {"reload": True})
        self.assertEqual(seen, ["CTX"])
        with self.assertRaises(UiError):
            ui.list([{"title": "x", "action": "not-callable"}])
        with self.assertRaises(UiError):
            ui.list([
                {
                    "title": "x",
                    "url": "https://example.test/",
                    "action": lambda ctx: None,
                }
            ])

    def test_validation_errors(self):
        ui = _ui()
        with self.assertRaises(UiError):
            ui.heading("x", 0)
        with self.assertRaises(UiError):
            ui.heading("", 1)
        with self.assertRaises(UiError):
            ui.list([{"title": "x", "level": "L2"}])
        with self.assertRaises(UiError):
            ui.list(["not-a-dict"])
        with self.assertRaises(UiError):
            ui.table([{"key": "k", "label": "l"}], [["a", "b"]])
        with self.assertRaises(UiError):
            ui.table([{"key": "k", "label": "l"}], [[object()]])
        with self.assertRaises(UiError):
            ui.page(["not-a-dict"])
        with self.assertRaises(UiError):
            ui.countdown("")
        with self.assertRaises(UiError):
            ui.countdown("明天")

    def test_form_registers_action_and_validates_fields(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        form = ui.form(
            [
                {"name": "week", "label": "周次", "type": "number", "required": False},
                {"name": "mode", "label": "方式", "type": "select", "options": ["a", "b"]},
            ],
            "提交",
            lambda ctx, data: {"got": data},
        )
        self.assertEqual(form["type"], "form")
        self.assertTrue(form["action"].startswith("form-"))
        action = registry.action("tester/ui", form["action"])
        self.assertEqual(action(object(), {"week": "3"}), {"got": {"week": "3"}})
        with self.assertRaises(UiError):
            ui.form([{"name": "x", "label": "x", "type": "select"}], "s", lambda c, d: None)
        with self.assertRaises(UiError):
            ui.form([{"name": "Bad Name", "label": "x"}], "s", lambda c, d: None)
        with self.assertRaises(UiError):
            ui.form([{"name": "x", "label": "x", "type": "unknown"}], "s", lambda c, d: None)
        with self.assertRaises(UiError):
            ui.form([], "s", "not-callable")

    def test_chart(self):
        ui = _ui()
        chart = ui.chart({
            "type": "bar",
            "labels": ["一", "二"],
            "series": [{"name": "周", "data": [1, 2]}],
        })
        self.assertEqual(chart["type"], "chart")
        self.assertEqual(chart["chart"], "bar")
        with self.assertRaises(UiError):
            ui.chart({"type": "radar", "labels": [], "series": []})
        with self.assertRaises(UiError):
            ui.chart({"type": "bar", "labels": ["一"], "series": [{"name": "s", "data": [1, 2]}]})
        with self.assertRaises(UiError):
            ui.chart({"type": "bar", "labels": [1], "series": []})

    def test_button_action_payload_is_ignored(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        seen = []
        block = ui.button("刷新", lambda ctx: seen.append(ctx) or {"reload": True})
        self.assertTrue(block["action"].startswith("button-"))
        action = registry.action("tester/ui", block["action"])
        self.assertEqual(action("CTX", {"ignored": 1}), {"reload": True})
        self.assertEqual(seen, ["CTX"])
        with self.assertRaises(UiError):
            ui.button("", lambda ctx: None)


class RegistrationGateTest(unittest.TestCase):
    def test_register_page_requires_page_kind(self):
        with self.assertRaises(UiError):
            _ui(kinds=()).register_page("index", title="t", render=lambda ctx: {})
        with self.assertRaises(UiError):
            _ui(kinds=("settings",)).register_page("index", title="t", render=lambda ctx: {})
        registry = UiRegistry()
        _ui(kinds=("settings",), registry=registry).register_page(
            "settings", title="设置", render=lambda ctx: {}
        )
        self.assertIsNotNone(registry.page("tester/ui", "settings"))

    def test_page_and_action_names(self):
        ui = _ui()
        for name in ("Index", "1x", "a b", "a_b"[:1] + "_b", "x" * 65):
            with self.assertRaises(UiError, msg=name):
                ui.register_page(name, title="t", render=lambda ctx: {})
        with self.assertRaises(UiError):
            _ui(kinds=()).on_action("run", lambda ctx: None)
        with self.assertRaises(UiError):
            ui.on_action("Bad", lambda ctx: None)
        with self.assertRaises(UiError):
            ui.on_action("ok", "not-callable")

    def test_on_action_wraps_named_action(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        ui.on_action("run", lambda ctx: {"ok": True})
        self.assertEqual(registry.action_names("tester/ui"), ["run"])
        self.assertEqual(registry.action("tester/ui", "run")("CTX", {}), {"ok": True})

    def test_registry_isolated_per_tool_and_clears(self):
        registry = UiRegistry()
        one = _ui(tool_id="tester/one", registry=registry)
        two = _ui(tool_id="tester/two", registry=registry)
        one.register_page("index", title="一", render=lambda ctx: {})
        two.register_page("index", title="二", render=lambda ctx: {})
        self.assertEqual(registry.items("tester/one"), [{"name": "index", "title": "一"}])
        self.assertEqual(registry.items("tester/two"), [{"name": "index", "title": "二"}])
        registry.clear("tester/one")
        self.assertEqual(registry.items("tester/one"), [])
        self.assertEqual(len(registry.items("tester/two")), 1)

    def test_pages_list_keeps_registration_order(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        ui.register_page("manage", title="管理", render=lambda ctx: {})
        ui.register_page("index", title="常用", render=lambda ctx: {})
        ui.register_page("academic", title="教务", render=lambda ctx: {})
        self.assertEqual(
            [item["name"] for item in registry.items("tester/ui")],
            ["manage", "index", "academic"],
        )

    def test_action_ids_are_unique(self):
        registry = UiRegistry()
        ui = _ui(registry=registry)
        ids = {ui.button("b", lambda ctx: None)["action"] for _ in range(5)}
        self.assertEqual(len(ids), 5)
        self.assertEqual(len(registry.action_names("tester/ui")), 5)


if __name__ == "__main__":
    unittest.main()
