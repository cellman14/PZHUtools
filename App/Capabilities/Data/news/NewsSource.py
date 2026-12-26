"""公告源：pzhunews 与 dormitory 两个适配器的能力化封装。

频道清单来自两个适配器 Boot 的 ``CHANNEL_SPECS``；条目来自 SQLite 归档——
能力层不在这里发网络请求，刷新由 ``NewsRefresh`` 写入归档后再读。

公告是 L0 数据，不需要登录，因此本类不持有 vault。
"""
from __future__ import annotations

from Models import News

from Adapters.dormitory.Src.Boot.DormitoryBoot import (
    CHANNEL_SPECS as DORM_CHANNEL_SPECS,
)
from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import (
    CHANNEL_SPECS as PZHU_CHANNEL_SPECS,
)
from Capabilities.Data.Archive import Archive

CHANNEL_SPECS: tuple[dict[str, str], ...] = PZHU_CHANNEL_SPECS + DORM_CHANNEL_SPECS
_CHANNELS: dict[str, dict[str, str]] = {spec["key"]: dict(spec) for spec in CHANNEL_SPECS}


def _opt_str(value: object) -> str | None:
    text = str(value or "").strip()
    return text or None


class NewsSource:
    """校园公告的只读入口。"""

    key = "news"
    label = "校园公告"

    def __init__(self, archive: Archive) -> None:
        self._archive = archive

    def channels(self) -> list[dict]:
        """可用频道：``[{key, label, site}]``，顺序与适配器声明一致。"""
        return [
            {"key": key, "label": spec["label"], "site": spec["site"]}
            for key, spec in _CHANNELS.items()
        ]

    def items(self, channel: str | None = None, limit: int = 50) -> list[News]:
        """按发布时间倒序取公告；未知频道抛 ``ValueError``。"""
        if channel is not None and channel not in _CHANNELS:
            known = "、".join(_CHANNELS)
            raise ValueError(f"未知公告频道：{channel!r}（可选：{known}）")
        return [
            News(
                id=str(row.get("id") or ""),
                channel=str(row.get("channel") or ""),
                title=str(row.get("title") or ""),
                url=str(row.get("url") or ""),
                published_at=_opt_str(row.get("published_at")),
                department=_opt_str(row.get("department")),
                summary=str(row.get("summary") or ""),
                content_text=str(row.get("content_text") or ""),
                attachments=[
                    dict(item)
                    for item in (row.get("attachments") or [])
                    if isinstance(item, dict)
                ],
                images=[
                    str(item) for item in (row.get("images") or []) if item
                ],
                pdf_url=str(row.get("pdf_url") or ""),
            )
            for row in self._archive.news(channel=channel, limit=limit)
        ]


__all__ = ["CHANNEL_SPECS", "NewsSource"]
