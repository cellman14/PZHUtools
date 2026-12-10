"""学生社区站点的接口常量与频道表。

`NodeNum` 是站点栏目号，`Id` 是栏目内条目号。频道 key 统一加 `dorm-`
前缀，避免与 pzhunews 的 `board` / `pdyw` / `tzgg` 冲突。
"""
from __future__ import annotations

import base64

BASE_URL = "http://172.31.129.65/PzhuXGNew/DormitoryWeb"
API_URL = f"{BASE_URL}/api/publicfun/APIFactory"
SITE = "172.31.129.65"

CHANNEL_SPECS: tuple[dict[str, str], ...] = (
    {"key": "dorm-notice", "node": "00980901", "label": "社区通知公告", "site": SITE},
    {"key": "dorm-news", "node": "00980906", "label": "社区新闻动态", "site": SITE},
    {"key": "dorm-safety", "node": "00980903", "label": "社区安全通报", "site": SITE},
    {"key": "dorm-culture", "node": "00980902", "label": "社区文化", "site": SITE},
    {"key": "dorm-publicity", "node": "00980904", "label": "社区公示", "site": SITE},
    {"key": "dorm-life", "node": "00980905", "label": "社区生活", "site": SITE},
)


def channel_spec(key: str) -> dict[str, str]:
    """按频道 key 取规格；未知频道抛 ``ValueError``。"""
    for spec in CHANNEL_SPECS:
        if spec["key"] == key:
            return dict(spec)
    raise ValueError(f"未知学生社区频道：{key}")


def detail_url(node: str, native_id: str) -> str:
    """条目的可读详情页地址。

    站点把 ``PNodeNum=<栏目号>&Id=<条目号>`` 做标准 Base64 放进查询串，
    页面在浏览器里解码后请求 `GetNewsInfo`。
    """
    token = base64.b64encode(
        f"PNodeNum={node}&Id={native_id}".encode("utf-8")
    ).decode("ascii")
    return f"{BASE_URL}/newsDetail.html?{token}"


__all__ = [
    "API_URL",
    "BASE_URL",
    "CHANNEL_SPECS",
    "SITE",
    "channel_spec",
    "detail_url",
]
