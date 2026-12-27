"""存活与总览路由：``/api/health`` 与 ``/api/status``。

只返回登录状态、工具数、迁移标记与后台刷新器队列状态，不返回凭据、Cookie
或任何 L1 正文。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from flask import Blueprint

from Models import to_dict
from Capabilities.Accounts.Capability import PROVIDER_SOURCES
from Shell.Http import (
    ACCOUNTS_KEY, AUTH_PROBE_KEY, CAPABILITIES_KEY, DB_PATH_KEY,
    REFRESH_WORKER_KEY, TOOLS_KEY, extension, ok_response, optional_extension,
)

APP_VERSION = "0.6.0"


def _migration_state(db_path: Path) -> dict:
    """读 ``meta`` 表；库尚未初始化时返回零值而不是让总览接口失败。"""
    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row
    except sqlite3.Error:
        return {"schema_version": 0, "legacy_import_at": None}
    try:
        row = conn.execute(
            "SELECT value FROM meta WHERE key = 'schema_version'"
        ).fetchone()
        imported = conn.execute(
            "SELECT value FROM meta WHERE key = 'legacy_import_at'"
        ).fetchone()
        return {
            "schema_version": int(row["value"]) if row else 0,
            "legacy_import_at": imported["value"] if imported else None,
        }
    except (sqlite3.Error, TypeError, ValueError):
        return {"schema_version": 0, "legacy_import_at": None}
    finally:
        conn.close()


def build_blueprint() -> Blueprint:
    """构造存活与总览蓝图。"""
    bp = Blueprint("shell_health", __name__)

    @bp.get("/api/health")
    def health():
        """存活探针：不依赖数据库与能力层。"""
        return ok_response({"status": "ok", "version": APP_VERSION})

    @bp.get("/api/status")
    def status():
        """登录状态、工具数、迁移状态与后台刷新器队列；不含凭据与 L1 正文。"""
        capabilities = extension(CAPABILITIES_KEY)
        providers = [to_dict(provider) for provider in capabilities.accounts.providers()]
        states = {
            info["id"]: capabilities.accounts.status(info["id"]) for info in providers
        }
        tools = optional_extension(TOOLS_KEY)
        tools_report = tools.report() if tools is not None else []
        refresh = optional_extension(REFRESH_WORKER_KEY)
        probe = optional_extension(AUTH_PROBE_KEY)
        manager = extension(ACCOUNTS_KEY)
        expiry = {
            info["id"]: manager.expiry_info(PROVIDER_SOURCES[info["id"]])
            for info in providers
        }
        db_path = Path(extension(DB_PATH_KEY))
        return ok_response({
            "accounts": states,
            "providers": providers,
            "expiry": expiry,
            "auth_probe": probe.status() if probe is not None else None,
            "tools": len(tools_report),
            "migration": _migration_state(db_path),
            "refresh": refresh.status() if refresh is not None else None,
        })

    return bp


__all__ = ["APP_VERSION", "build_blueprint"]
