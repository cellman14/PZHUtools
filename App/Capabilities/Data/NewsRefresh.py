"""公告的增量抓取：pzhunews 与 dormitory 两个来源写进 ``news`` 表。

每 2 小时由 ``RefreshWorker`` 触发。每个频道最多翻 2 页；遇到整页都是已知
``native_id`` 就停止。只保留列表字段（标题、链接、发布时间、部门、摘要），
不抓详情正文——公告是 L0 数据，工具需要正文时自行打开链接。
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

    def _crawl(self, key: str, stamp: str) -> dict:
        if key in _DORM_KEYS:
            fetcher = fetch_dorm_list_page
            client = self._dorm_client
        else:
            fetcher = fetch_list_page
            client = self._client

        known = self._store.news_ids(key)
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
            for row in page_rows:
                native_id = str(row.get("native_id") or "").strip()
                if not native_id or native_id in known or native_id in seen:
                    continue
                seen.add(native_id)
                fresh += 1
                rows.append(
                    {
                        "channel": key,
                        "native_id": native_id,
                        "title": str(row.get("title") or ""),
                        "url": str(row.get("url") or ""),
                        "published_at": str(row.get("published_at") or ""),
                        "department": str(row.get("department") or ""),
                        "summary": str(row.get("summary") or ""),
                        "status": "list",
                    }
                )
            if fresh == 0 and (known or page > 1):
                break
        written = self._store.upsert_news(rows, fetched_at=stamp)
        return {"added": written, "pages": pages}


__all__ = ["CHANNEL_SPECS", "NewsRefresh"]
