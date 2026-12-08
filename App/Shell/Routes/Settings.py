"""设置与审计路由：``/api/settings`` 与 ``/api/audit``。

数据库 ``settings`` 表只存非敏感项；任何字段名命中凭据关键词的写入直接拒绝。
审计只读元数据，不返回 L1 正文。
"""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from flask import Blueprint, request

from Shell.Http import DB_PATH_KEY, ApiError, extension, ok_response

#: 允许读写的非敏感设置与默认值；类型也在这里约束。
SETTING_DEFAULTS: dict[str, Any] = {
    "lan_enabled": False,
    "theme": "system",
    "language": "zh-CN",
    "notifications": True,
    "port": 8768,
}
_SENSITIVE = ("cookie", "token", "password", "passwd", "secret", "credential", "authorization")
_SECRET_VALUE = re.compile(
    r"(?i)\b(cookie|token|password|secret|credential|authorization)\s*[=:]\s*[^\s,;]+"
)


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(Path(extension(DB_PATH_KEY))), timeout=5.0)
    conn.row_factory = sqlite3.Row
    return conn


def _ready(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)
    ).fetchone()
    return row is not None


def get_setting(name: str, default: Any = None) -> Any:
    """读取一项设置；库未初始化或键不存在时返回 ``default``。"""
    conn = _connect()
    try:
        if not _ready(conn, "settings"):
            return default
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (name,)).fetchone()
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except (TypeError, ValueError):
            return default
    except sqlite3.Error:
        return default
    finally:
        conn.close()


def _scrub_detail(text: str) -> str:
    """审计详情兜底脱敏，防止误把 ``token=...`` 之类的片段写进响应。"""
    return _SECRET_VALUE.sub(r"\1=***", text or "")


def build_blueprint() -> Blueprint:
    """构造设置与审计蓝图。"""
    bp = Blueprint("shell_settings", __name__)

    @bp.get("/api/settings")
    def read_settings():
        """返回全部允许的设置项；敏感项根本不在白名单里。"""
        conn = _connect()
        try:
            if not _ready(conn, "settings"):
                return ok_response(dict(SETTING_DEFAULTS))
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        except sqlite3.Error as exc:
            raise ApiError("internal_error", "设置读取失败") from exc
        finally:
            conn.close()
        values = dict(SETTING_DEFAULTS)
        for row in rows:
            if row["key"] not in values:
                continue
            try:
                values[row["key"]] = json.loads(row["value"])
            except (TypeError, ValueError):
                continue
        return ok_response(values)

    @bp.put("/api/settings")
    def write_settings():
        """按白名单与类型修改设置；一次请求可以改多项。"""
        body = request.get_json(silent=True)
        if not isinstance(body, dict) or not body:
            raise ApiError("invalid_request", "请求体须为非空 JSON 对象")
        updates: dict[str, Any] = {}
        for key, value in body.items():
            name = str(key)
            lowered = name.lower()
            if name not in SETTING_DEFAULTS:
                if any(word in lowered for word in _SENSITIVE):
                    raise ApiError("forbidden_level", "敏感项不通过公开接口修改")
                raise ApiError("invalid_request", f"未知设置项：{name}")
            expected = SETTING_DEFAULTS[name]
            if isinstance(expected, bool) and not isinstance(value, bool):
                raise ApiError("invalid_request", f"{name} 须为布尔值")
            if isinstance(expected, int) and not isinstance(expected, bool):
                if not isinstance(value, int) or isinstance(value, bool):
                    raise ApiError("invalid_request", f"{name} 须为整数")
            if isinstance(expected, str) and not isinstance(value, str):
                raise ApiError("invalid_request", f"{name} 须为字符串")
            updates[name] = value
        conn = _connect()
        try:
            if not _ready(conn, "settings"):
                raise ApiError("internal_error", "数据库尚未初始化")
            with conn:
                for name, value in updates.items():
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (name, json.dumps(value, ensure_ascii=False)),
                    )
        except sqlite3.Error as exc:
            raise ApiError("internal_error", "设置写入失败") from exc
        finally:
            conn.close()
        return ok_response({"updated": sorted(updates)})

    @bp.get("/api/audit")
    def audit():
        """最近审计记录；``limit`` 限定 1~200 条。"""
        try:
            limit = max(1, min(int(request.args.get("limit", "50")), 200))
        except ValueError as exc:
            raise ApiError("invalid_request", "limit 须为整数") from exc
        conn = _connect()
        try:
            if not _ready(conn, "audit_log"):
                return ok_response([])
            rows = conn.execute(
                "SELECT id, tool_id, action, target, detail, created_at "
                "FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        except sqlite3.Error as exc:
            raise ApiError("internal_error", "审计读取失败") from exc
        finally:
            conn.close()
        items = [
            {**dict(row), "detail": _scrub_detail(str(row["detail"] or ""))}
            for row in rows
        ]
        return ok_response(items)

    return bp


__all__ = ["SETTING_DEFAULTS", "build_blueprint", "get_setting"]
