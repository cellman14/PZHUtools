from __future__ import annotations

from flask import Blueprint, request

from Core.exceptions import AppError, ConfigError
from Plugin.base import json_response

from .ScheduleService import (
    cached_semester,
    empty_items,
    jwci_cache_summary,
    query_schedule,
    suggest_semester,
    sync_jwci,
)


def build_blueprint(plugin) -> Blueprint:
    bp = Blueprint("schedule_routes", __name__)

    def _storage():
        return plugin.ctx.storage_dir

    def _data():
        return plugin.ctx.data

    @bp.get("/api/schedule")
    def api_schedule():
        """智行实时课表；失败时回退智行缓存，再回退教务缓存（source=jwci 只看教务）。"""
        source = request.args.get("source", "").strip().lower()
        if source not in ("", "zx", "jwci"):
            return (
                json_response(
                    {
                        "ok": False,
                        "error": "source 只支持 zx / jwci",
                        "items": empty_items(),
                    }
                ),
                400,
            )
        refresh = request.args.get("refresh", "").strip().lower() in {"1", "true", "yes"}
        payload, status = query_schedule(
            _storage(),
            data=_data(),
            source=source,
            refresh=refresh,
        )
        return json_response(payload), status

    @bp.get("/api/jwci/status")
    def api_jwci_status():
        """登录与缓存概况；suggested_semester 供同步表单预填。"""
        accounts = plugin.ctx.accounts
        zx_token = accounts.credential_state("wecom", "token")
        return json_response(
            {
                "ok": True,
                "cookies_saved": accounts.credential_state("academic", "cookies").present,
                "credentials_configured": accounts.credential_state(
                    "academic", "password"
                ).present,
                "zx_token_saved": zx_token.present,
                "zx_token_saved_time": zx_token.saved_time,
                "cache": jwci_cache_summary(_storage()),
                "suggested_semester": cached_semester(_storage())
                or suggest_semester(_data()),
            }
        )

    @bp.post("/api/jwci/sync")
    def api_jwci_sync():
        """实时拉取教务课表并写缓存。JSON: {semester?, week1_monday?}"""
        body = request.get_json(silent=True)
        body = body if isinstance(body, dict) else {}
        semester = str(body.get("semester") or "").strip()
        week1_monday = str(body.get("week1_monday") or "").strip()
        try:
            result = sync_jwci(
                _storage(),
                _data(),
                semester=semester,
                week1_monday=week1_monday,
            )
        except ConfigError as exc:
            return json_response({"ok": False, "error": str(exc)}), 400
        except AppError as exc:
            return json_response({"ok": False, "error": str(exc)}), 502
        return json_response(result)

    return bp


__all__ = ["build_blueprint"]
