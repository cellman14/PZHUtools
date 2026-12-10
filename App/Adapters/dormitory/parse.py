"""APIFactory 列表结果 → 公告行。

只取列表字段（标题、链接、发布时间、摘要），不请求详情：``news`` 表只存
列表列，正文由用户点开 ``url`` 查看。摘要从列表自带的 ``Content`` HTML
里抽纯文本，避免把整页 HTML 写进库。
"""
from __future__ import annotations

import html
import re
from datetime import date
from html.parser import HTMLParser

from .client import DormitoryParseError
from .specs import detail_url

_BLOCK_TAGS = frozenset(
    {
        "p", "div", "br", "li", "ul", "ol", "tr", "td", "th", "table",
        "h1", "h2", "h3", "h4", "h5", "h6", "section", "article",
    }
)
_SPACE = re.compile(r"\s+")
_DATE = re.compile(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})")
_SUMMARY_LIMIT = 160


class _TextExtractor(HTMLParser):
    """把正文 HTML 压成空格分隔的纯文本；跳过脚本与样式。"""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in _BLOCK_TAGS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        elif tag in _BLOCK_TAGS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def text_of(value: object, limit: int | None = None) -> str:
    """HTML 或纯文本 → 单行纯文本；``limit`` 为 0 表示不截断。"""
    raw = str(value or "")
    if "<" in raw:
        parser = _TextExtractor()
        parser.feed(raw)
        parser.close()
        text = "".join(parser.parts)
    else:
        text = html.unescape(raw)
    text = _SPACE.sub(" ", text).strip()
    if limit and limit > 0:
        return text[:limit]
    return text


def parse_date(value: object) -> str:
    """``2026-11-24T00:00:00`` → ``2026-11-24``；坏值返回空串。"""
    match = _DATE.match(str(value or "").strip())
    if not match:
        return ""
    try:
        return date(
            int(match.group(1)), int(match.group(2)), int(match.group(3))
        ).isoformat()
    except ValueError:
        return ""


def parse_list(node: dict, spec: dict[str, str], page: int = 1) -> tuple[list[dict], int]:
    """把一个栏目对象转成 ``(rows, total_pages)``。

    ``node`` 至少要有 ``Items`` 与 ``TotalPages``；缺一个就说明上游返回的
    不是列表结构（如 API 名写错），抛 ``DormitoryParseError``。
    """
    if "Items" not in node or "TotalPages" not in node:
        raise DormitoryParseError("栏目结构不完整")
    raw_items = node.get("Items") or []
    if not isinstance(raw_items, list):
        raise DormitoryParseError("栏目 Items 不是数组")
    try:
        total_pages = max(0, int(node.get("TotalPages") or 0))
    except (TypeError, ValueError):
        total_pages = 0

    rows = [
        row
        for item in raw_items
        if isinstance(item, dict) and (row := row_of(item, spec, page)) is not None
    ]
    return rows, total_pages


def row_of(item: dict, spec: dict[str, str], page: int = 1) -> dict | None:
    """单条列表项 → 公告行；缺少 Id 或标题视为坏条目。"""
    native_id = str(item.get("Id") or "").strip()
    title = text_of(item.get("NewsTitle"))
    if not native_id or not title:
        return None
    return {
        "site": spec["site"],
        "channel": spec["key"],
        "native_id": native_id,
        "title": title,
        "url": detail_url(spec["node"], native_id),
        "published_at": parse_date(item.get("InputDate")),
        "department": text_of(item.get("NewsFrom")),
        "summary": text_of(item.get("Content"), _SUMMARY_LIMIT),
        "list_page": int(page),
    }


__all__ = ["parse_date", "parse_list", "row_of", "text_of"]
