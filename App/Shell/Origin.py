"""Shell 来源守卫：本机来源、配对设备令牌与 CORS。

P0.6 把 Origin 判定从 ``Kernel/network/Origin.py`` 迁到这里：它属于 Web 层，
不再是内核职责。守卫分两道：

1. 本机浏览器（``Origin`` 为 127.0.0.1 / localhost / ::1）或无 Origin 的
   本机脚本，按旧规则放行；
2. 局域网设备必须带 ``Authorization: Bearer <token>``，且只能读 L0 / L1
   数据（``/api/health`` 与 ``/api/data/*``）。设置、审计、登录、工具管理
   与配对管理一律拒绝。

配对码只存进程内存，2 分钟有效；令牌只在确认时返回一次，数据库只存 SHA-256
哈希。令牌不进入日志、不写进任何响应信封之外的地方。
"""
from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from dataclasses import dataclass

from flask import Request, Response, g, request

from Kernel.Clock import now_iso
from Shell.Http import fail_response

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")
ALLOW_METHODS = "GET, POST, PUT, DELETE, OPTIONS"
ALLOW_HEADERS = "Accept, Content-Type, Authorization"
MAX_AGE = "86400"

PAIR_CODE_TTL = 120.0
PAIR_CODE_DIGITS = 6
PAIR_MAX_ATTEMPTS = 5
PAIR_ALLOWED_PREFIXES = ("/api/health", "/api/data/")

_PAIR_DIGITS = "0123456789"


def origin_allowed(origin: str) -> bool:
    """``Origin`` 是否来自本机；空串代表无 Origin 的本机脚本，视为允许。"""
    if not origin:
        return True
    host = (urlparse(origin).hostname or "").lower()
    return host in LOCAL_HOSTS


def preflight_headers(origin: str) -> dict[str, str]:
    """CORS 预检响应头；配对设备需要带 ``Authorization``。"""
    return {
        "Access-Control-Allow-Origin": origin or "*",
        "Access-Control-Allow-Methods": ALLOW_METHODS,
        "Access-Control-Allow-Headers": ALLOW_HEADERS,
        "Access-Control-Max-Age": MAX_AGE,
    }


def remote_is_local(address: str) -> bool:
    """直连地址是否属于本机；IPv6 回环可能带 ``::ffff:`` 前缀。"""
    host = (address or "").strip().lower()
    return host in LOCAL_HOSTS or host.startswith("::ffff:127.0.0.1")


def paired_path_allowed(path: str) -> bool:
    """配对设备是否被允许访问该路径（仅 L0 / L1 读取）。"""
    for prefix in PAIR_ALLOWED_PREFIXES:
        base = prefix.rstrip("/")
        if path == base or path.startswith(base + "/"):
            return True
    return False


class DeviceRegistry:
    """配对码与设备令牌的持久化门面；只访问 ``devices`` 表。"""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        self._lock = threading.Lock()
        self._codes: dict[str, tuple[str, float, int]] = {}

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        return conn

    @staticmethod
    def _ready(conn: sqlite3.Connection) -> bool:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'devices'"
        ).fetchone()
        return row is not None

    def start_pair(self, name: str = "") -> dict[str, Any]:
        """生成 6 位配对码。码只在内存里，2 分钟内有效。"""
        code = "".join(secrets.choice(_PAIR_DIGITS) for _ in range(PAIR_CODE_DIGITS))
        with self._lock:
            self._codes[code] = (name.strip(), time.monotonic() + PAIR_CODE_TTL, 0)
        return {"code": code, "expires_in": int(PAIR_CODE_TTL)}

    def confirm_pair(self, code: str, name: str = "") -> dict[str, Any] | None:
        """用配对码换取一次性令牌；码错误、过期或尝试过多返回 ``None``。"""
        key = str(code or "").strip()
        with self._lock:
            entry = self._codes.get(key)
            if entry is None:
                return None
            label, expires, attempts = entry
            if time.monotonic() >= expires or attempts + 1 >= PAIR_MAX_ATTEMPTS:
                self._codes.pop(key, None)
                return None
            self._codes[key] = (label, expires, attempts + 1)

        token = secrets.token_hex(32)
        digest = hashlib.sha256(token.encode("ascii")).hexdigest()
        device_id = "dev-" + digest[:12]
        paired_at = now_iso()
        conn = self._connect()
        try:
            if not self._ready(conn):
                raise sqlite3.OperationalError("devices 表不存在")
            with conn:
                conn.execute(
                    "INSERT INTO devices (id, name, token_hash, paired_at) VALUES (?, ?, ?, ?)",
                    (device_id, (name.strip() or label or "配对设备")[:60], digest, paired_at),
                )
        finally:
            conn.close()
        with self._lock:
            self._codes.pop(key, None)
        return {"id": device_id, "name": name.strip() or label or "配对设备",
                "token": token, "paired_at": paired_at}

    def authenticate(self, token: str) -> str | None:
        """校验令牌并返回设备 ID；成功时更新 ``last_seen``。"""
        if not token:
            return None
        digest = hashlib.sha256(token.encode("utf-8", errors="replace")).hexdigest()
        conn = self._connect()
        try:
            if not self._ready(conn):
                return None
            row = conn.execute(
                "SELECT id FROM devices WHERE token_hash = ?", (digest,)
            ).fetchone()
            if row is None:
                return None
            with conn:
                conn.execute(
                    "UPDATE devices SET last_seen = ? WHERE id = ?", (now_iso(), row["id"])
                )
            return str(row["id"])
        except sqlite3.Error:
            return None
        finally:
            conn.close()

    def list_devices(self) -> list[dict[str, Any]]:
        """已配对设备；永不返回 ``token_hash``。"""
        conn = self._connect()
        try:
            if not self._ready(conn):
                return []
            rows = conn.execute(
                "SELECT id, name, paired_at, last_seen FROM devices ORDER BY paired_at"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def revoke(self, device_id: str) -> bool:
        """吊销设备；返回是否确实删除了一行。"""
        conn = self._connect()
        try:
            if not self._ready(conn):
                return False
            with conn:
                cursor = conn.execute("DELETE FROM devices WHERE id = ?", (device_id,))
            return cursor.rowcount > 0
        finally:
            conn.close()


def _bearer_token(req: Request) -> str:
    header = req.headers.get("Authorization") or ""
    if not header.lower().startswith("bearer "):
        return ""
    return header[7:].strip()


@dataclass(frozen=True)
class GuardResult:
    """一次来源校验的结果；``response`` 非空时路由不再执行。"""

    response: Response | None
    status: int
    subject: str


def guard(req: Request, registry: DeviceRegistry) -> GuardResult:
    """校验一次 API 请求。

    主体为 ``local`` 或 ``dev-...``；错误响应非空时不执行路由。
    调用方只需要在 ``/api/*`` 上调用本函数。
    """
    origin = req.headers.get("Origin") or ""
    device_id = registry.authenticate(_bearer_token(req))

    if device_id is None and not origin_allowed(origin):
        response, status = fail_response("forbidden_level", "跨站请求被拒绝：只允许本机页面调用")
        return GuardResult(response, status, "local")
    if device_id is None and not remote_is_local(req.remote_addr or ""):
        response, status = fail_response("forbidden_level", "局域网访问需要配对令牌")
        return GuardResult(response, status, "local")
    if device_id is not None and not paired_path_allowed(req.path):
        response, status = fail_response("forbidden_level", "配对设备只允许读取公开与个人数据")
        return GuardResult(response, status, device_id)
    return GuardResult(None, 200, device_id or "local")


def install_cors(response: Response, *, subject: str = "", preflight: bool = False) -> Response:
    """给响应补 CORS 头；预检放行所有来源，实际响应只对已授权来源回显。"""
    origin = request.headers.get("Origin") or ""
    if not origin:
        return response
    if preflight or origin_allowed(origin) or subject.startswith("dev-"):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
    return response


def current_subject() -> str:
    """当前请求的访问主体；守卫未运行时返回 ``local``。"""
    return g.get("access_subject", "local")


__all__ = [
    "ALLOW_HEADERS", "ALLOW_METHODS", "LOCAL_HOSTS", "MAX_AGE",
    "PAIR_ALLOWED_PREFIXES", "DeviceRegistry", "GuardResult", "current_subject", "guard",
    "install_cors", "origin_allowed", "paired_path_allowed", "preflight_headers",
    "remote_is_local",
]
