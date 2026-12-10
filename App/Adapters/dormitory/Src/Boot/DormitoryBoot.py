"""dormitory 库跨模块出入口：频道枚举与学生社区公告列表抓取。"""
from __future__ import annotations

from Adapters.dormitory.client import (
    DormitoryClient,
    DormitoryFetchError,
    DormitoryParseError,
)
from Adapters.dormitory.parse import parse_list
from Adapters.dormitory.specs import (
    API_URL,
    BASE_URL,
    CHANNEL_SPECS,
    SITE,
    channel_spec,
    detail_url,
)

PAGE_SIZE = 20


def fetch_list_page(
    client: DormitoryClient,
    key: str,
    page: int = 1,
    total_pages: int | None = None,
) -> tuple[list[dict], int]:
    """抓一个频道的一页，返回 ``(rows, total_pages)``。

    ``total_pages`` 仅用于与 pzhunews 的抓取接口保持同一签名；学生社区
    每次响应都自带 ``TotalPages``，传入值不参与计算。
    """
    spec = channel_spec(key)
    page_index = max(1, int(page))
    calls = [
        {
            "APIName": "GetNewsList",
            "ReqName": key,
            "NodeNum": spec["node"],
            "PageIndex": str(page_index),
            "PageSize": str(PAGE_SIZE),
        }
    ]
    nodes = client.post_batch(calls)
    return parse_list(nodes[key], spec, page_index)


__all__ = [
    "API_URL",
    "BASE_URL",
    "CHANNEL_SPECS",
    "PAGE_SIZE",
    "SITE",
    "DormitoryClient",
    "DormitoryFetchError",
    "DormitoryParseError",
    "channel_spec",
    "detail_url",
    "fetch_list_page",
]
