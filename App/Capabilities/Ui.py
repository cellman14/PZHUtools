"""``ctx.ui``：13 个 UI Schema 构造器与按工具隔离的页面/动作注册表。

构造器只生成纯字典，不做渲染；``button`` / ``form`` 里的可调用对象由宿主
注册成动作 ID，前端回调 ``POST /api/tools/<id>/action/<name>``。

注册表以工具 ID 隔离：一个工具看不到另一个工具的页面与动作，停用时整体清除。
页面与动作名只允许小写字母、数字与连字符，避免 URL 编码歧义。
"""
from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from urllib.parse import urlsplit

from Capabilities.Errors import UiError

LIST_ITEM_FIELDS = ("title", "subtitle", "meta", "url", "level")
FIELD_TYPES = frozenset({"text", "password", "number", "select", "date", "checkbox"})
CHART_TYPES = frozenset({"bar", "line", "pie"})
LEVELS = frozenset({"L0", "L1"})

_NAME = re.compile(r"^[a-z][a-z0-9-]{0,63}$")
_FIELD_NAME = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def _require_text(value: object, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise UiError(f"{label}必须是字符串")
    if not allow_empty and not value.strip():
        raise UiError(f"{label}不能为空")
    return value


def _require_dicts(value: object, label: str) -> list[dict]:
    if not isinstance(value, list):
        raise UiError(f"{label}必须是列表")
    if not all(isinstance(item, dict) for item in value):
        raise UiError(f"{label}的每一项必须是字典")
    return value


def _check_block(block: object) -> dict:
    if not isinstance(block, dict) or not isinstance(block.get("type"), str):
        raise UiError("UI 块必须是带 type 字段的字典")
    return block


@dataclass(frozen=True)
class Page:
    """一个已注册页面：``render(ctx)`` 返回 UI Schema 字典。"""

    name: str
    title: str
    render: Callable[[object], dict]


class UiRegistry:
    """全部工具的页面与动作；线程安全，按工具 ID 隔离。"""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._pages: dict[str, dict[str, Page]] = {}
        self._actions: dict[str, dict[str, Callable[[object, dict], object]]] = {}
        #: 表单/按钮动作按渲染轮次分层，只保留最近两轮，避免每次渲染无限增长。
        self._transient: dict[str, list[dict[str, Callable[[object, dict], object]]]] = {}

    def register_page(self, tool_id: str, name: str, title: str, render: Callable) -> None:
        with self._lock:
            self._pages.setdefault(tool_id, {})[name] = Page(name, title, render)

    def begin_page_render(self, tool_id: str) -> None:
        """开始一次页面渲染：瞬态动作换到新一层，旧层只留一轮兼容并发展开。"""
        with self._lock:
            layers = self._transient.setdefault(tool_id, [])
            self._transient[tool_id] = layers[-1:] + [{}]

    def register_action(
        self, tool_id: str, name: str, fn: Callable, *, transient: bool = False
    ) -> None:
        with self._lock:
            if transient:
                self._transient.setdefault(tool_id, [{}])[-1][name] = fn
            else:
                self._actions.setdefault(tool_id, {})[name] = fn

    def page(self, tool_id: str, name: str) -> Page | None:
        with self._lock:
            return self._pages.get(tool_id, {}).get(name)

    def action(self, tool_id: str, name: str) -> Callable[[object, dict], object] | None:
        with self._lock:
            fn = self._actions.get(tool_id, {}).get(name)
            if fn is not None:
                return fn
            for layer in reversed(self._transient.get(tool_id, [])):
                fn = layer.get(name)
                if fn is not None:
                    return fn
            return None

    def items(self, tool_id: str) -> list[dict]:
        """已注册页面的 ``[{name, title}]``，按名称排序。"""
        with self._lock:
            pages = self._pages.get(tool_id, {})
        return [
            {"name": page.name, "title": page.title}
            for page in sorted(pages.values(), key=lambda item: item.name)
        ]

    def action_names(self, tool_id: str) -> list[str]:
        with self._lock:
            names = set(self._actions.get(tool_id, {}))
            for layer in self._transient.get(tool_id, []):
                names.update(layer)
        return sorted(names)

    def clear(self, tool_id: str) -> None:
        """清除某工具的全部页面与动作（停用/故障时调用）。"""
        with self._lock:
            self._pages.pop(tool_id, None)
            self._actions.pop(tool_id, None)
            self._transient.pop(tool_id, None)


class Ui:
    """``ctx.ui`` 的实现；一个工具一个实例。"""

    def __init__(self, tool_id: str, kinds: tuple[str, ...], registry: UiRegistry) -> None:
        if not tool_id:
            raise ValueError("tool_id 必须是非空字符串")
        self._tool_id = tool_id
        self._kinds = frozenset(kinds)
        self._registry = registry

    # ── 11 个构造器 ─────────────────────────────────────────────
    def page(self, blocks: list[dict]) -> dict:
        """页面根块：``{"type": "page", "blocks": [...]}``。"""
        checked = [_check_block(block) for block in _require_dicts(blocks, "blocks")]
        return {"type": "page", "blocks": checked}

    def heading(self, text: str, level: int = 1) -> dict:
        """标题块；``level`` 取 1–6。"""
        if not isinstance(level, int) or not 1 <= level <= 6:
            raise UiError("heading 的 level 必须是 1–6 的整数")
        return {"type": "heading", "text": _require_text(text, "标题"), "level": level}

    def text(self, text: str) -> dict:
        """普通段落块。"""
        return {"type": "text", "text": _require_text(text, "正文")}

    def list(self, items: list[dict]) -> dict:
        """列表块；每项固定字段 ``title`` / ``subtitle`` / ``meta`` / ``url`` / ``level``。"""
        normalized: list[dict] = []
        for item in _require_dicts(items, "items"):
            entry = {"title": _require_text(item.get("title", ""), "列表项 title", allow_empty=True)}
            for key in ("subtitle", "meta", "url"):
                if item.get(key) is not None:
                    entry[key] = _require_text(item[key], f"列表项 {key}", allow_empty=key == "url")
            if "url" in entry:
                if not entry["url"]:
                    del entry["url"]
                else:
                    parts = urlsplit(entry["url"])
                    if parts.scheme not in ("http", "https") or not parts.netloc:
                        raise UiError("列表项 url 必须是 http(s) 绝对地址")
            if item.get("level") is not None:
                if item["level"] not in LEVELS:
                    raise UiError("列表项 level 只能是 L0 或 L1")
                entry["level"] = item["level"]
            normalized.append(entry)
        return {"type": "list", "items": normalized}

    def table(self, columns: list[dict], rows: list[list]) -> dict:
        """表格块；列是 ``{"key", "label"}``，每行长度必须与列数一致。"""
        checked_columns: list[dict] = []
        for column in _require_dicts(columns, "columns"):
            checked_columns.append({
                "key": _require_text(column.get("key"), "列 key"),
                "label": _require_text(column.get("label"), "列 label"),
            })
        if not isinstance(rows, list):
            raise UiError("rows 必须是列表")
        for row in rows:
            if not isinstance(row, list) or len(row) != len(checked_columns):
                raise UiError("rows 的每一行必须是长度与列数一致的列表")
            for cell in row:
                if cell is not None and not isinstance(cell, (str, int, float, bool)):
                    raise UiError("表格单元格只能是字符串、数字、布尔或空")
        return {"type": "table", "columns": checked_columns, "rows": rows}

    def card(self, title: str, blocks: list[dict]) -> dict:
        """卡片块：标题 + 子块列表。"""
        checked = [_check_block(block) for block in _require_dicts(blocks, "blocks")]
        return {"type": "card", "title": _require_text(title, "卡片标题"), "blocks": checked}

    def stat(self, label: str, value: str) -> dict:
        """指标块：一个标签与一个已格式化好的值。"""
        return {
            "type": "stat",
            "label": _require_text(label, "指标标签"),
            "value": _require_text(str(value), "指标值", allow_empty=True),
        }

    def form(
        self,
        fields: list[dict],
        submit_label: str,
        on_submit: Callable[[object, dict], dict | None],
    ) -> dict:
        """表单块；提交时调用 ``on_submit(ctx, data)``。"""
        if not callable(on_submit):
            raise UiError("form 的 on_submit 必须可调用")
        checked: list[dict] = []
        for field in _require_dicts(fields, "fields"):
            name = _require_text(field.get("name"), "字段 name")
            if not _FIELD_NAME.match(name):
                raise UiError(f"字段名非法：{name!r}")
            kind = field.get("type", "text")
            if kind not in FIELD_TYPES:
                raise UiError(f"字段类型非法：{kind!r}")
            entry = {
                "name": name,
                "label": _require_text(field.get("label"), "字段 label"),
                "type": kind,
                "required": bool(field.get("required", False)),
            }
            if kind == "select":
                options = field.get("options")
                if not isinstance(options, list) or not options:
                    raise UiError("select 字段必须提供非空 options 列表")
                entry["options"] = [
                    _require_text(option, "select option") for option in options
                ]
            if field.get("default") is not None:
                entry["default"] = field["default"]
            checked.append(entry)
        action = self._register_callback("form", on_submit)
        return {
            "type": "form",
            "fields": checked,
            "submit_label": _require_text(submit_label, "提交按钮文案"),
            "action": action,
        }

    def chart(self, spec: dict) -> dict:
        """图表块：``{"type": "bar"|"line"|"pie", "labels": [...], "series": [...]}``。"""
        if not isinstance(spec, dict):
            raise UiError("chart 的 spec 必须是字典")
        kind = spec.get("type")
        if kind not in CHART_TYPES:
            raise UiError(f"图表类型非法：{kind!r}")
        labels = spec.get("labels")
        if not isinstance(labels, list) or not all(isinstance(item, str) for item in labels):
            raise UiError("图表 labels 必须是字符串列表")
        series = _require_dicts(spec.get("series"), "图表 series")
        checked_series: list[dict] = []
        for item in series:
            data = item.get("data")
            if not isinstance(data, list) or len(data) != len(labels):
                raise UiError("每条 series 的 data 长度必须与 labels 一致")
            checked_series.append({
                "name": _require_text(item.get("name"), "series name"),
                "data": data,
            })
        return {"type": "chart", "chart": kind, "labels": labels, "series": checked_series}

    def button(self, label: str, action: Callable[[object], dict | None]) -> dict:
        """按钮块；点击时调用 ``action(ctx)``。"""
        if not callable(action):
            raise UiError("button 的 action 必须可调用")
        name = self._register_callback("button", lambda ctx, _payload: action(ctx))
        return {"type": "button", "label": _require_text(label, "按钮文案"), "action": name}

    def divider(self) -> dict:
        """分隔线块。"""
        return {"type": "divider"}

    # ── 2 个注册方法 ────────────────────────────────────────────
    def register_page(
        self,
        name: str,
        *,
        title: str,
        render: Callable[[object], dict],
    ) -> None:
        """注册页面；``render(ctx)`` 返回 ``page(...)`` 构造的字典。"""
        if not _NAME.match(str(name)):
            raise UiError(f"页面名非法：{name!r}（小写字母开头，可含数字与连字符）")
        if "page" not in self._kinds and not (
            "settings" in self._kinds and name == "settings"
        ):
            raise UiError("清单未声明 ui = [\"page\"]，不能注册页面")
        if not callable(render):
            raise UiError("页面的 render 必须可调用")
        self._registry.register_page(
            self._tool_id, name, _require_text(title, "页面标题"), render
        )

    def on_action(self, name: str, fn: Callable[[object], dict | None]) -> None:
        """注册命名动作；调用时执行 ``fn(ctx)``。"""
        if not _NAME.match(str(name)):
            raise UiError(f"动作名非法：{name!r}（小写字母开头，可含数字与连字符）")
        if not self._kinds:
            raise UiError("清单未声明 ui，不能注册动作")
        if not callable(fn):
            raise UiError("动作 fn 必须可调用")
        self._registry.register_action(
            self._tool_id, name, lambda ctx, _payload: fn(ctx)
        )

    # ── 内部 ────────────────────────────────────────────────────
    def _register_callback(self, prefix: str, fn: Callable) -> str:
        name = f"{prefix}-{uuid.uuid4().hex[:10]}"
        self._registry.register_action(self._tool_id, name, fn, transient=True)
        return name


__all__ = [
    "CHART_TYPES",
    "FIELD_TYPES",
    "LIST_ITEM_FIELDS",
    "Page",
    "Ui",
    "UiRegistry",
]
