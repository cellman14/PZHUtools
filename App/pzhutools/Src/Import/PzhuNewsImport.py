"""校园公告/要闻导入封装：按频道增量抓取列表与详情。

只做网络读取与解析（pzhunews 库），不落盘；归档由 Domain.Service.NewsStore
在 NewsRefresher 中完成。
"""
from __future__ import annotations

import hashlib

from pzhunews.Src.Boot.PzhuNewsBoot import (
    CHANNEL_SPECS,
    HttpClient,
    PzhuFetchError,
    PzhuParseError,
    channel_spec,
    date_to_ts,
    fetch_detail,
    fetch_list_page,
    now_iso,
)


def channel_specs() -> list[dict]:
    """三个公告频道（board/pdyw/tzgg）的 {key, site, channel, label} 描述。"""
    return [dict(spec) for spec in CHANNEL_SPECS]


class PzhuNewsImportError(Exception):
    """列表页抓取失败（网络或解析）。详情级失败降级为 partial 条目。"""


def make_client() -> HttpClient:
    """串行限速客户端；进程内共享一个实例即可（限速按实例计时）。"""
    return HttpClient()


def _content_hash(title: str, content_text: str) -> str:
    payload = f"{title}\n{content_text}".encode("utf-8", errors="replace")
    return hashlib.sha1(payload).hexdigest()[:16]


def crawl(
    client: HttpClient,
    key: str,
    *,
    known_ids: set[str] | frozenset[str] = frozenset(),
    max_pages: int = 2,
) -> dict:
    """抓取一个频道。

    返回 {channel, label, site, pages, items, errors, reached_known}。
    列表页失败抛 PzhuNewsImportError；详情失败记入 errors 并生成 partial 条目。
    """
    spec = channel_spec(key)
    known = set(known_ids)
    items: list[dict] = []
    errors: list[str] = []
    total_pages: int | None = None
    pages = 0
    reached_known = False

    for page in range(1, max(1, int(max_pages)) + 1):
        if total_pages is not None and page > total_pages:
            break
        try:
            rows, total_pages = fetch_list_page(client, key, page, total_pages)
        except (PzhuFetchError, PzhuParseError) as exc:
            raise PzhuNewsImportError(f"{spec['label']}列表第 {page} 页读取失败：{exc}") from exc
        pages += 1
        page_all_known = True
        for row in rows:
            native_id = str(row.get("native_id") or "")
            if not native_id:
                continue
            if native_id in known:
                continue
            page_all_known = False
            detail: dict = {}
            status = "partial"
            try:
                detail = fetch_detail(client, key, row)
                status = str(detail.get("status") or "ok")
            except (PzhuFetchError, PzhuParseError) as exc:
                errors.append(f"{native_id}: {exc}")
            crawled_at = now_iso()
            title = str(detail.get("title") or row.get("title") or "")
            content_text = str(detail.get("content_text") or "")
            published_at = str(detail.get("published_at") or row.get("published_at") or "")
            items.append(
                {
                    "site": str(row.get("site") or spec["site"]),
                    "channel": str(row.get("channel") or spec["channel"]),
                    "native_id": native_id,
                    "title": title,
                    "url": str(row.get("url") or ""),
                    "published_at": published_at,
                    "published_ts": date_to_ts(published_at),
                    "date_estimated": bool(row.get("date_estimated")),
                    "department": str(row.get("department") or ""),
                    "source": str(detail.get("source") or ""),
                    "author": str(detail.get("author") or ""),
                    "summary": str(row.get("summary") or ""),
                    "content_text": content_text,
                    "attachments": detail.get("attachments") or [],
                    "images": detail.get("images") or [],
                    "pdf_url": str(detail.get("pdf_url") or ""),
                    "status": status,
                    "list_page": int(row.get("list_page") or page),
                    "crawled_at": crawled_at,
                    "content_hash": _content_hash(title, content_text),
                }
            )
        if page_all_known and known:
            reached_known = True
            break

    return {
        "channel": spec["channel"],
        "label": spec["label"],
        "site": spec["site"],
        "pages": pages,
        "items": items,
        "errors": errors,
        "reached_known": reached_known,
    }
