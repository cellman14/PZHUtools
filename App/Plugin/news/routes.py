"""News 插件路由：/api/news/sources、/api/news、POST /api/news/refresh。"""
from __future__ import annotations

from flask import Blueprint, request

from Plugin.base import json_response

from .PzhuNewsImport import channel_specs

_NEWS_SNIPPET_LEN = 300


def _news_public(row: dict) -> dict:
    content = str(row.get("content_text") or "")
    snippet = content[:_NEWS_SNIPPET_LEN] + ("…" if len(content) > _NEWS_SNIPPET_LEN else "")
    return {
        "channel": row.get("channel") or "",
        "site": row.get("site") or "",
        "native_id": row.get("native_id") or "",
        "title": row.get("title") or "",
        "url": row.get("url") or "",
        "published_at": row.get("published_at") or "",
        "published_ts": row.get("published_ts") or 0,
        "department": row.get("department") or "",
        "source": row.get("source") or "",
        "summary": row.get("summary") or "",
        "snippet": snippet,
        "status": row.get("status") or "",
        "attachments": row.get("attachments") or [],
        "pdf_url": row.get("pdf_url") or "",
    }


def build_blueprint(plugin) -> Blueprint:
    bp = Blueprint("news_routes", __name__)

    @bp.get("/api/news/sources")
    def api_news_sources():
        """公告频道健康态 + 刷新线程状态。"""
        status = plugin.refresher.status()
        return json_response(
            {
                "ok": True,
                "items": status["channels"],
                "refresher": {
                    "running": status["running"],
                    "last_run": status["last_run"],
                    "last_error": status["last_error"],
                    "interval_sec": status["interval_sec"],
                },
            }
        )

    @bp.get("/api/news")
    def api_news():
        """公告条目（新→旧）。channel 缺省时合并三频道。"""
        channel = request.args.get("channel", "").strip()
        try:
            limit = max(1, min(int(request.args.get("limit", "30")), 200))
        except ValueError:
            limit = 30
        keys = [channel] if channel else [spec["key"] for spec in channel_specs()]
        rows: list[dict] = []
        for key in keys:
            rows.extend(_news_public(row) for row in plugin.store.items(key, limit=limit))
        rows.sort(key=lambda row: row.get("published_ts") or 0, reverse=True)
        rows = rows[:limit]
        return json_response({"ok": True, "items": rows, "count": len(rows)})

    @bp.post("/api/news/refresh")
    def api_news_refresh():
        """异步触发公告刷新；执行中返回 started=False。JSON: {channel?, max_pages?}"""
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        channel = str(body.get("channel") or "").strip()
        try:
            pages = int(body.get("max_pages") or 2)
        except (TypeError, ValueError):
            pages = 2
        result = plugin.refresher.trigger(
            keys=[channel] if channel else None,
            max_pages=max(1, min(pages, 5)),
        )
        return json_response({"ok": True, **result})

    return bp


__all__ = ["build_blueprint", "_news_public"]
