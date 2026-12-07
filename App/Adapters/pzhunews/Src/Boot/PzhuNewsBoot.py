"""pzhunews 库跨模块出入口：频道枚举、分页列表与详情抓取、HTTP 客户端与值对象。"""
from __future__ import annotations

from Adapters.pzhunews import board, news
from Adapters.pzhunews.html_content import PzhuParseError
from Adapters.pzhunews.http_client import HttpClient, PzhuConnectionError, PzhuFetchError
from Adapters.pzhunews.pzhu_item import (
    STATUS_ATTACHMENT_ONLY,
    STATUS_EMPTY,
    STATUS_LIST_ONLY,
    STATUS_OK,
    STATUS_PARTIAL,
    STATUS_PDF_ONLY,
    STATUS_RANK,
    Attachment,
    PzhuItem,
    validate,
)
from Adapters.pzhunews.pzhu_time import date_to_ts, now_iso

CHANNEL_SPECS: tuple[dict[str, str], ...] = (
    {"key": "board", "site": board.SITE, "channel": board.CHANNEL, "label": board.LABEL},
    {"key": "pdyw", "site": news.SITE, "channel": "pdyw", "label": news.CHANNELS["pdyw"]["label"]},
    {"key": "tzgg", "site": news.SITE, "channel": "tzgg", "label": news.CHANNELS["tzgg"]["label"]},
)


def channel_spec(key: str) -> dict[str, str]:
    for spec in CHANNEL_SPECS:
        if spec["key"] == key:
            return dict(spec)
    raise ValueError(f"未知公告频道：{key}")


def fetch_list_page(client, key: str, page: int = 1, total_pages: int | None = None):
    """返回 (rows, total_pages)；row 含 site/channel/native_id/title/url/summary/published_at 等。"""
    if key == "board":
        return board.fetch_list_page(client, page, total_pages)
    if key in news.CHANNELS:
        return news.fetch_list_page(client, key, page, total_pages)
    raise ValueError(f"未知公告频道：{key}")


def fetch_detail(client, key: str, row: dict) -> dict:
    """返回 title/published_at/source/content_text/images/attachments/pdf_url/status。"""
    if key == "board":
        return board.fetch_detail(client, row)
    if key in news.CHANNELS:
        return news.fetch_detail(client, row)
    raise ValueError(f"未知公告频道：{key}")


__all__ = [
    "CHANNEL_SPECS",
    "channel_spec",
    "fetch_list_page",
    "fetch_detail",
    "HttpClient",
    "PzhuFetchError",
    "PzhuConnectionError",
    "PzhuParseError",
    "PzhuItem",
    "Attachment",
    "validate",
    "date_to_ts",
    "now_iso",
    "STATUS_OK",
    "STATUS_PARTIAL",
    "STATUS_LIST_ONLY",
    "STATUS_EMPTY",
    "STATUS_ATTACHMENT_ONLY",
    "STATUS_PDF_ONLY",
    "STATUS_RANK",
]
