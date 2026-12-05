"""Feed 插件路由：数据源面板、条目/事件查询、手动拉取、待办与消息。

路由响应结构与旧 WebServer 保持一致；登录态改由 Data 门面从 vault 读取。
"""
from __future__ import annotations

from datetime import datetime, timezone

from flask import Blueprint, request

from Core.exceptions import AppError, AuthRequired
from Plugin.base import json_response

from .FeedLifecycle import SCOPES
from .FeedPoller import PollError
from .FeedSourceRegistry import MODE_PULL

_NEWS_LIKE_STATUS_MARKERS = ("已截止", "已结束", "已过期", "过期", "逾期")


def _drop_past_deadlines(items: list[dict]) -> list[dict]:
    """不返回已截止、已结束或近似截止时间已过的条目。"""
    out: list[dict] = []
    for it in items:
        if bool(it.get("expired")):
            continue
        status = str(it.get("status") or "").strip().lower()
        if any(marker in status for marker in _NEWS_LIKE_STATUS_MARKERS):
            continue
        iso = it.get("deadline_approx")
        if not iso:
            out.append(it)
            continue
        try:
            dt = datetime.fromisoformat(iso)
        except (TypeError, ValueError):
            out.append(it)
            continue
        # 外部解析器当前返回本地 naive 时间；只有带时区值才转 UTC，避免混比。
        if dt.tzinfo is not None:
            dt = dt.astimezone(timezone.utc).replace(tzinfo=None)
        if dt < datetime.now():
            continue
        out.append(it)
    return out


def _pending_payload(xuexitong) -> tuple[dict, int]:
    try:
        xuexitong.check()
    except AuthRequired as exc:
        return {"ok": False, "error": str(exc), "items": [], "need_qr_refresh": True}, 401
    try:
        works = xuexitong.pending_works()
        exams = xuexitong.pending_exams(hide_expired=True, enrich_examnotes=True)
        links = xuexitong.course_links() if (works or exams) else {}
    except AppError as exc:
        return {"ok": False, "error": str(exc), "items": []}, 502

    items: list[dict] = []
    for w in works:
        link = links.get(f"{str(w.get('course_id') or '').strip()}:{str(w.get('clazz_id') or '').strip()}", {})
        items.append({
            "type": "work",
            "title": w.get("title") or "",
            "status": w.get("status") or "",
            "course": w.get("course") or "",
            "url": link.get("work", ""),
            "left_raw": w.get("left_time") or "",
            "deadline_approx": w.get("deadline"),
            "sort_key": w.get("sort_key"),
        })
    for e in exams:
        link = links.get(f"{str(e.get('course_id') or '').strip()}:{str(e.get('class_id') or '').strip()}", {})
        items.append({
            "type": "exam",
            "title": e.get("title") or "",
            "status": e.get("status") or "",
            "course": e.get("course_name") or "",
            "expired": bool(e.get("expired")),
            "url": link.get("exam", ""),
            "left_raw": e.get("time_left") or "",
            "exam_start": e.get("exam_start") or None,
            "exam_end": e.get("exam_end") or None,
            "deadline_approx": e.get("deadline"),
            "sort_key": e.get("sort_key"),
        })

    items.sort(key=lambda x: (
        x.get("sort_key") is None,
        x.get("sort_key") if x.get("sort_key") is not None else float("inf"),
    ))
    items = _drop_past_deadlines(items)
    return {"ok": True, "error": None, "items": items}, 200


def _messages_payload(xuexitong, limit: int) -> tuple[dict, int]:
    try:
        xuexitong.check()
    except AuthRequired as exc:
        return {"ok": False, "error": str(exc), "items": [], "need_qr_refresh": True}, 401
    try:
        rows = xuexitong.messages(limit=limit)
    except AppError as exc:
        return {"ok": False, "error": str(exc), "items": [], "source_unavailable": True}, 502
    return {"ok": True, "error": None, "items": rows}, 200


def build_blueprint(plugin) -> Blueprint:
    bp = Blueprint("feed_routes", __name__)

    @bp.get("/api/feed/sources")
    def api_feed_sources():
        """已注册数据源 + 健康态 + 条目数。新渠道注册后自动出现在这里与前端。"""
        counts = plugin.store.counts()
        items = []
        for spec in plugin.registry.list_specs():
            status = plugin.registry.status(spec.key)
            items.append({
                "key": spec.key,
                "channel": spec.channel,
                "kind": spec.kind,
                "mode": spec.mode,
                "label": spec.label,
                "poll_interval_sec": spec.poll_interval_sec,
                "last_pull": status.get("last_pull") or 0,
                "next_due": status.get("next_due") or 0,
                "last_error": status.get("last_error") or "",
                "failures": status.get("failures") or 0,
                "items": counts.get(spec.key, 0),
            })
        return json_response({
            "ok": True,
            "items": items,
            "retention_months": plugin.retention_months(),
        })

    @bp.get("/api/feed/items")
    def api_feed_items():
        """统一条目查询。scope 默认 active（生命周期过滤），all 可搜历史。"""
        scope = request.args.get("scope", "active")
        if scope not in SCOPES:
            return json_response({"ok": False, "error": f"scope 必须是 {'/'.join(SCOPES)}",
                                  "items": []}), 400
        try:
            limit = max(1, min(int(request.args.get("limit", "100")), 500))
            offset = max(0, int(request.args.get("offset", "0")))
        except ValueError:
            limit, offset = 100, 0

        def _ms_arg(name: str) -> int | None:
            raw = request.args.get(name, "")
            if not raw:
                return None
            try:
                return int(raw)
            except ValueError:
                return None

        rows = plugin.store.query(
            channel=request.args.get("channel") or None,
            kind=request.args.get("kind") or None,
            chat_key=request.args.get("chat") or None,
            since_ms=_ms_arg("since"),
            until_ms=_ms_arg("until"),
            scope=scope,
            limit=limit,
            offset=offset,
        )
        return json_response({"ok": True, "items": rows, "count": len(rows)})

    @bp.get("/api/feed/events")
    def api_feed_events():
        """最近检测事件（事件是通知信号：读取侧按事件生命周期过滤）。"""
        try:
            limit = max(1, min(int(request.args.get("limit", "50")), 200))
        except ValueError:
            limit = 50
        rows = plugin.events.recent(limit=limit, retention_days=30)
        return json_response({"ok": True, "items": rows, "count": len(rows)})

    @bp.post("/api/feed/sources/<path:source_key>/pull")
    def api_feed_source_pull(source_key):
        """手动立即拉取一个数据源（正在执行/不存在/推送源返回 400 与原因）。"""
        try:
            result = plugin.poller.pull_now(source_key)
            if not result.get("ok"):
                result["error"] = plugin.registry.status(source_key).get("last_error") or "拉取失败"
            return json_response({"ok": True, **result})
        except PollError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400

    @bp.get("/api/pending")
    def api_pending():
        payload, status = _pending_payload(plugin.ctx.data.xuexitong)
        return json_response(payload), status

    @bp.get("/api/messages")
    def api_messages():
        """Return received Chaoxing messages without changing their read state."""
        try:
            limit = int(request.args.get("limit", "50"))
        except ValueError:
            limit = 50
        limit = max(1, min(limit, 100))
        payload, status = _messages_payload(plugin.ctx.data.xuexitong, limit)
        return json_response(payload), status

    return bp


__all__ = ["build_blueprint", "_drop_past_deadlines"]
