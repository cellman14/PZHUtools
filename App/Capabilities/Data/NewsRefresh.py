"""公告的增量抓取与详情补抓：pzhunews 与 dormitory 两个来源写进 ``news`` 表。

每 2 小时由 ``RefreshWorker`` 触发。每个频道最多翻 2 页；遇到整页都是已知
``native_id`` 就停止。pzhunews 频道逐条请求详情页，存正文、附件、图片与 PDF
链接；详情失败标为 ``partial`` 并在下一轮重试，已有正文不会被失败结果覆盖。
学生社区列表自带摘要，不逐条抓详情。
"""
from __future__ import annotations

from Adapters.dormitory.Src.Boot.DormitoryBoot import (
    CHANNEL_SPECS as DORM_CHANNEL_SPECS,
    DormitoryClient,
    DormitoryFetchError,
    DormitoryParseError,
    fetch_list_page as fetch_dorm_list_page,
)
from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import (
    CHANNEL_SPECS as PZHU_CHANNEL_SPECS,
    HttpClient,
    PzhuFetchError,
    PzhuParseError,
    fetch_detail,
    fetch_list_page,
)
from Capabilities.Data.RefreshStore import RefreshStore
from Kernel.Clock import now_iso
from Kernel.Log import get_logger
from Kernel.exceptions import UpstreamError

_log = get_logger("capabilities.data.news")
_MAX_PAGES = 2

CHANNEL_SPECS: tuple[dict[str, str], ...] = PZHU_CHANNEL_SPECS + DORM_CHANNEL_SPECS
_DORM_KEYS = frozenset(str(spec["key"]) for spec in DORM_CHANNEL_SPECS)
_UPSTREAM_ERRORS = (
    PzhuFetchError,
    PzhuParseError,
    DormitoryFetchError,
    DormitoryParseError,
    ValueError,
)


class NewsRefresh:
    """pzhunews 与学生社区频道的增量刷新器。"""

    def __init__(
        self,
        store: RefreshStore,
        *,
        client: HttpClient | None = None,
        dorm_client: DormitoryClient | None = None,
        max_pages: int = _MAX_PAGES,
        channels: tuple[dict[str, str], ...] = CHANNEL_SPECS,
    ) -> None:
        self._store = store
        self._client = client if client is not None else HttpClient()
        self._dorm_client = (
            dorm_client if dorm_client is not None else DormitoryClient()
        )
        self._max_pages = max(1, int(max_pages))
        self._channels = tuple(channels)

    def run(self) -> dict:
        """抓取全部频道，返回 ``{"added", "channels"}``；全部频道失败抛 ``UpstreamError``。"""
        stamp = now_iso()
        channels: dict[str, dict] = {}
        added = 0
        failed = 0
        for spec in self._channels:
            key = str(spec["key"])
            try:
                result = self._crawl(key, stamp)
            except _UPSTREAM_ERRORS as exc:
                failed += 1
                channels[key] = {"added": 0, "pages": 0, "error": str(exc)}
                _log.warning("news_channel_failed", channel=key, error=str(exc))
                continue
            added += int(result["added"])
            channels[key] = result
        if self._channels and failed == len(self._channels):
            raise UpstreamError("公告刷新失败：所有频道都读不到")
        return {"added": added, "channels": channels}

    def refresh_item(self, news_id: str) -> dict:
        """按需补抓单条公告详情并写库，返回 ``{id, status, content_length, pdf_url}``。

        条目不存在或频道未知抛 ``ValueError``；上游抓取失败抛 ``UpstreamError``。
        """
        identifier = str(news_id or "").strip()
        if ":" not in identifier:
            raise ValueError("公告 ID 不合法")
        channel, native_id = identifier.split(":", 1)
        known = {str(spec["key"]) for spec in self._channels}
        if channel not in known or not native_id:
            raise ValueError("公告不存在")
        if channel in _DORM_KEYS:
            return {"id": identifier, "status": "skipped", "reason": "学生社区频道只提供摘要"}
        stored = self._store.news_row(identifier)
        if stored is None:
            raise ValueError("公告不存在")
        row = {
            "native_id": native_id,
            "title": str(stored.get("title") or ""),
            "url": str(stored.get("url") or ""),
            "published_at": str(stored.get("published_at") or ""),
            "department": str(stored.get("department") or ""),
            "summary": str(stored.get("summary") or ""),
        }
        try:
            detail = fetch_detail(self._client, channel, row)
        except (PzhuFetchError, PzhuParseError, ValueError) as exc:
            _log.warning(
                "news_detail_refresh_failed", channel=channel,
                native_id=native_id, error=str(exc),
            )
            raise UpstreamError("公告详情暂不可用") from exc
        record = {
            "channel": channel,
            "native_id": native_id,
            "title": str(detail.get("title") or row["title"]),
            "published_at": str(detail.get("published_at") or row["published_at"]),
            "department": row["department"],
            "summary": row["summary"],
            "status": str(detail.get("status") or "ok"),
            "content_text": str(detail.get("content_text") or ""),
            "attachments": detail.get("attachments") or [],
            "images": detail.get("images") or [],
            "pdf_url": str(detail.get("pdf_url") or ""),
        }
        self._store.upsert_news([record], fetched_at=now_iso())
        return {
            "id": identifier,
            "status": record["status"],
            "content_length": len(record["content_text"]),
            "pdf_url": record["pdf_url"],
        }

    def _crawl(self, key: str, stamp: str) -> dict:
        is_dorm = key in _DORM_KEYS
        if is_dorm:
            fetcher = fetch_dorm_list_page
            client = self._dorm_client
        else:
            fetcher = fetch_list_page
            client = self._client

        known = self._store.news_ids(key)
        pending = set() if is_dorm else self._store.news_pending_details(key)
        seen: set[str] = set()
        rows: list[dict] = []
        pages = 0
        total_pages: int | None = None
        for page in range(1, self._max_pages + 1):
            if total_pages is not None and page > total_pages:
                break
            page_rows, total_pages = fetcher(client, key, page, total_pages)
            pages += 1
            fresh = 0
            retried = 0
            for row in page_rows:
                native_id = str(row.get("native_id") or "").strip()
                if not native_id or native_id in seen:
                    continue
                is_new = native_id not in known
                if not is_new and native_id not in pending:
                    continue
                seen.add(native_id)
                if is_new:
                    fresh += 1
                else:
                    retried += 1
                record = {
                    "channel": key,
                    "native_id": native_id,
                    "title": str(row.get("title") or ""),
                    "url": str(row.get("url") or ""),
                    "published_at": str(row.get("published_at") or ""),
                    "department": str(row.get("department") or ""),
                    "summary": str(row.get("summary") or ""),
                    "status": "list",
                    "content_text": "",
                    "attachments": [],
                    "images": [],
                    "pdf_url": "",
                }
                if is_dorm:
                    rows.append(record)
                    continue
                try:
                    detail = fetch_detail(client, key, row)
                except (PzhuFetchError, PzhuParseError) as exc:
                    _log.warning(
                        "news_detail_failed",
                        channel=key,
                        native_id=native_id,
                        error=str(exc),
                    )
                    # 新条目保留列表字段待重试；已有条目原样保留，避免失败回退正文。
                    if is_new:
                        record["status"] = "partial"
                        rows.append(record)
                    continue
                record.update({
                    "title": str(detail.get("title") or record["title"]),
                    "published_at": str(
                        detail.get("published_at") or record["published_at"]
                    ),
                    "content_text": str(detail.get("content_text") or ""),
                    "attachments": detail.get("attachments") or [],
                    "images": detail.get("images") or [],
                    "pdf_url": str(detail.get("pdf_url") or ""),
                    "status": str(detail.get("status") or "ok"),
                })
                rows.append(record)
            if fresh == 0 and retried == 0 and (known or page > 1):
                break
        written = self._store.upsert_news(rows, fetched_at=stamp)
        return {"added": written, "pages": pages}


__all__ = ["CHANNEL_SPECS", "NewsRefresh"]
