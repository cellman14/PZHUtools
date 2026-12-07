"""PzhuItem：攀枝花学院公开站点的统一抓取条目。

去重键 = (site, channel, native_id)。正文与附件只读；重抓时由 ItemStore
按状态等级和内容哈希决定是否更新。status 是抓取完整度，不是站点的业务状态。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

SCHEMA_VERSION = 1

STATUS_PARTIAL = "partial"              # 详情抓取失败，仅保留列表元数据
STATUS_LIST_ONLY = "list_only"          # 显式 --no-details，未访问详情
STATUS_EMPTY = "empty"                  # 详情页无正文、无附件、无 PDF
STATUS_ATTACHMENT_ONLY = "attachment_only"  # 正文为空，但存在附件
STATUS_PDF_ONLY = "pdf_only"            # 正文以嵌入 PDF 形式存在
STATUS_OK = "ok"

STATUS_RANK: dict[str, int] = {
    STATUS_PARTIAL: 0,
    STATUS_LIST_ONLY: 0,
    STATUS_EMPTY: 1,
    STATUS_ATTACHMENT_ONLY: 1,
    STATUS_PDF_ONLY: 2,
    STATUS_OK: 3,
}

@dataclass(frozen=True)
class Attachment:
    name: str
    url: str
    ext: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "url": self.url, "ext": self.ext}

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Attachment":
        return cls(
            name=str(d.get("name") or ""),
            url=str(d.get("url") or ""),
            ext=str(d.get("ext") or ""),
        )


@dataclass(frozen=True)
class PzhuItem:
    site: str
    channel: str
    native_id: str
    title: str
    url: str
    published_at: str = ""
    published_ts: int = 0
    date_estimated: bool = False
    department: str = ""
    source: str = ""
    author: str = ""
    summary: str = ""
    content_text: str = ""
    attachments: tuple[Attachment, ...] = ()
    images: tuple[str, ...] = ()
    pdf_url: str = ""
    status: str = STATUS_OK
    list_page: int = 0
    crawled_at: str = ""
    content_hash: str = ""
    schema_version: int = SCHEMA_VERSION

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.site, self.channel, self.native_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "site": self.site,
            "channel": self.channel,
            "native_id": self.native_id,
            "title": self.title,
            "url": self.url,
            "published_at": self.published_at,
            "published_ts": int(self.published_ts or 0),
            "date_estimated": bool(self.date_estimated),
            "department": self.department,
            "source": self.source,
            "author": self.author,
            "summary": self.summary,
            "content_text": self.content_text,
            "attachments": [a.to_dict() for a in self.attachments],
            "images": list(self.images),
            "pdf_url": self.pdf_url,
            "status": self.status,
            "list_page": int(self.list_page or 0),
            "crawled_at": self.crawled_at,
            "content_hash": self.content_hash,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "PzhuItem":
        attachments = tuple(
            Attachment.from_dict(a)
            for a in (d.get("attachments") or [])
            if isinstance(a, dict)
        )
        images = tuple(str(x) for x in (d.get("images") or []) if x)
        return cls(
            site=str(d.get("site") or ""),
            channel=str(d.get("channel") or ""),
            native_id=str(d.get("native_id") or ""),
            title=str(d.get("title") or ""),
            url=str(d.get("url") or ""),
            published_at=str(d.get("published_at") or ""),
            published_ts=_opt_int(d.get("published_ts")) or 0,
            date_estimated=bool(d.get("date_estimated")),
            department=str(d.get("department") or ""),
            source=str(d.get("source") or ""),
            author=str(d.get("author") or ""),
            summary=str(d.get("summary") or ""),
            content_text=str(d.get("content_text") or ""),
            attachments=attachments,
            images=images,
            pdf_url=str(d.get("pdf_url") or ""),
            status=str(d.get("status") or STATUS_OK),
            list_page=_opt_int(d.get("list_page")) or 0,
            crawled_at=str(d.get("crawled_at") or ""),
            content_hash=str(d.get("content_hash") or ""),
            schema_version=_opt_int(d.get("schema_version")) or SCHEMA_VERSION,
        )


def _opt_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def validate(d: dict[str, Any] | PzhuItem) -> list[str]:
    """纯校验：返回错误文案列表，空列表即合法。"""
    item = d if isinstance(d, PzhuItem) else PzhuItem.from_dict(d)
    errors: list[str] = []
    for name in ("site", "channel", "native_id", "title", "url"):
        if not str(getattr(item, name) or "").strip():
            errors.append(f"{name} 不能为空")
    if not isinstance(item.published_ts, int) or item.published_ts <= 0:
        errors.append("published_ts 必须是正整数毫秒时间戳")
    if item.status not in STATUS_RANK:
        errors.append(f"未知 status: {item.status}")
    for a in item.attachments:
        if not a.url:
            errors.append("附件 url 不能为空")
    return errors
