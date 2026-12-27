"""登录路由：``/api/auth/<provider>/*``。

登录动作由用户在设置页触发，因此 Shell 可以持有 ``AccountManager``；工具层
永远拿不到它。路由只把结果状态码与安全文案透出，不记录用户名、密码、Cookie
或二维码令牌。
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any

from flask import Blueprint, request

from Capabilities.Accounts.Capability import PROVIDER_SOURCES
from Kernel.Clock import now_iso
from Kernel.exceptions import AppError, AuthRequired, ConfigError
from Shell.Http import ACCOUNTS_KEY, DB_PATH_KEY, ApiError, extension, ok_response

_PASSWORD_METHODS = {"chaoxing": "password", "jwci": "http"}


def _source(provider: str) -> str:
    """对外 provider → 内部 source；未知 provider 按 404 处理。"""
    try:
        return PROVIDER_SOURCES[provider]
    except KeyError as exc:
        raise ApiError("not_found", f"未知登录来源：{provider}") from exc


def _audit(action: str, target: str, detail: str = "") -> None:
    """写一条审计元数据；失败不影响登录本身。"""
    try:
        conn = sqlite3.connect(str(Path(extension(DB_PATH_KEY))), timeout=5.0)
    except sqlite3.Error:
        return
    try:
        ready = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'audit_log'"
        ).fetchone()
        if ready is not None:
            with conn:
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at) "
                    "VALUES (NULL, ?, ?, ?, ?)",
                    (action, target, detail[:120], now_iso()),
                )
    except sqlite3.Error:
        pass
    finally:
        conn.close()


_REFRESH_AUTH_MESSAGES = {
    "zx": "保存的智行登录会话已失效，请点击「扫码登录」重新获取",
    "jwci": "保存的教务登录会话已失效，请点击「账密登录」重新登录",
}


def _call(action: str, provider: str, fn, *, auth_message: str = "尚未登录或登录已失效") -> Any:
    """执行登录动作并统一错误码；异常文本不回显。"""
    source = _source(provider)
    try:
        result = fn(source)
    except AuthRequired as exc:
        _audit(action, provider, "not_logged_in")
        raise ApiError("not_logged_in", auth_message) from exc
    except ConfigError as exc:
        _audit(action, provider, "invalid_request")
        raise ApiError("invalid_request", "该登录方式不可用") from exc
    except AppError as exc:
        _audit(action, provider, "upstream_error")
        raise ApiError("upstream_error", "上游服务暂不可用") from exc
    except Exception as exc:  # noqa: BLE001 - 登录链路不让未知异常带文本外泄
        _audit(action, provider, "internal_error")
        raise ApiError("internal_error", "登录失败") from exc
    _audit(action, provider, "ok")
    return ok_response(result)


def build_blueprint() -> Blueprint:
    """构造登录蓝图。"""
    bp = Blueprint("shell_auth", __name__)

    @bp.post("/api/auth/<provider>/qr/start")
    def qr_start(provider: str):
        """生成二维码，返回一次性 token 与 data URI。"""
        manager = extension(ACCOUNTS_KEY)
        return _call("auth.qr.start", provider, lambda source: manager.start(source, "qr"))

    @bp.get("/api/auth/<provider>/qr/poll")
    def qr_poll(provider: str):
        """轮询扫码结果；``token`` 来自 ``qr/start``。"""
        token = request.args.get("token", "").strip()
        if not token:
            raise ApiError("invalid_request", "缺少 token")
        manager = extension(ACCOUNTS_KEY)
        return _call("auth.qr.poll", provider, lambda source: manager.poll(source, token))

    @bp.post("/api/auth/<provider>/password")
    def password(provider: str):
        """账密登录；密码只传给账号管理器，不进日志与审计。"""
        method = _PASSWORD_METHODS.get(provider)
        if method is None:
            raise ApiError("invalid_request", f"{provider} 不支持账密登录")
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise ApiError("invalid_request", "请求体须为 JSON 对象")
        username = str(body.get("username") or "").strip()
        secret_value = str(body.get("password") or "")
        if bool(username) != bool(secret_value):
            raise ApiError("invalid_request", "账号和密码必须同时填写")
        if not username and provider != "jwci":
            raise ApiError("invalid_request", "请填写账号与密码")
        manager = extension(ACCOUNTS_KEY)
        return _call(
            "auth.password", provider,
            lambda source: manager.start(
                source, method, username=username, password=secret_value
            ),
        )

    @bp.post("/api/auth/<provider>/refresh")
    def refresh(provider: str):
        """用本机保存的凭据免扫码刷新；会话失效时提示重新登录。"""
        manager = extension(ACCOUNTS_KEY)
        return _call(
            "auth.refresh",
            provider,
            manager.refresh,
            auth_message=_REFRESH_AUTH_MESSAGES.get(
                provider, "保存的登录会话已失效，请重新登录"
            ),
        )

    @bp.delete("/api/auth/<provider>")
    def logout(provider: str):
        """退出登录并清除本地凭据。"""
        source = _source(provider)
        manager = extension(ACCOUNTS_KEY)
        try:
            manager.logout(source)
        except AppError as exc:
            raise ApiError("internal_error", "退出失败") from exc
        _audit("auth.logout", provider, "ok")
        return ok_response({"provider": provider, "logged_in": False})

    return bp


__all__ = ["build_blueprint"]
