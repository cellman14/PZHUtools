"""Shell 的 HTTP 契约：统一信封、错误码与异常映射。

模块划分第 6 节规定的响应形状在这里落地：

- 成功 ``{"ok": true, "data": ..., "error": null, "meta": {"ts": ...}}``；
- 失败 ``{"ok": false, "data": null, "error": {"code": ..., "message": ...}}``。
"""
from __future__ import annotations

import sqlite3
from typing import Any

from flask import Response, current_app, jsonify

from Kernel.Clock import now_iso
from Kernel.exceptions import (
    AppError,
    AuthRequired,
    CaptchaRequired,
    ConfigError,
    UpstreamError,
)

#: ``app.extensions`` 的键；路由只经这里取宿主装配的对象。
CAPABILITIES_KEY = "pzhutools_capabilities"
ACCOUNTS_KEY = "pzhutools_accounts"
DATA_KEY = "pzhutools_data"
TOOLS_KEY = "pzhutools_tools"
DEVICES_KEY = "pzhutools_devices"
DB_PATH_KEY = "pzhutools_db_path"
STUDY_WORKER_KEY = "pzhutools_study_worker"
REFRESH_WORKER_KEY = "pzhutools_refresh_worker"
AUTH_PROBE_KEY = "pzhutools_auth_probe"

#: 设计文档第 6.3 节的错误码 → HTTP 状态。
ERROR_STATUS: dict[str, int] = {
    "invalid_request": 400,
    "captcha_required": 400,
    "not_logged_in": 401,
    "forbidden_level": 403,
    "not_found": 404,
    "tool_error": 422,
    "rate_limited": 429,
    "upstream_error": 502,
    "internal_error": 500,
}


class ApiError(Exception):
    """路由层可预期的失败；``code`` 必须是设计文档里的错误码。"""

    def __init__(self, code: str, message: str, *, status: int | None = None) -> None:
        if code not in ERROR_STATUS and status is None:
            raise ValueError(f"未知错误码：{code}")
        self.code = code
        self.message = message
        self.status = status if status is not None else ERROR_STATUS[code]
        super().__init__(message)


def ok_response(data: Any = None, *, level: str | None = None) -> Response:
    """构造成功信封；``level`` 写入 ``meta.level`` 标明数据级别。"""
    meta: dict[str, Any] = {"ts": now_iso()}
    if level is not None:
        meta["level"] = level
    return jsonify({"ok": True, "data": data, "error": None, "meta": meta})


def fail_response(
    code: str, message: str, *, status: int | None = None
) -> tuple[Response, int]:
    """构造失败信封与 HTTP 状态码。"""
    resolved = status if status is not None else ERROR_STATUS.get(code, 500)
    response = jsonify({
        "ok": False,
        "data": None,
        "error": {"code": code, "message": message},
        "meta": {"ts": now_iso()},
    })
    return response, resolved


def response_for_error(exc: Exception) -> tuple[Response, int]:
    """把异常映射为失败信封。

    底层异常文本不回显：它可能包含上游响应片段或凭据。调用方需要给用户的
    细节，请主动抛 ``ApiError`` 并写明安全文案。
    """
    if isinstance(exc, ApiError):
        return fail_response(exc.code, exc.message, status=exc.status)
    if isinstance(exc, AuthRequired):
        return fail_response("not_logged_in", "尚未登录或登录已失效")
    if isinstance(exc, CaptchaRequired):
        return fail_response("captcha_required", exc.message)
    if isinstance(exc, UpstreamError):
        return fail_response("upstream_error", "上游服务暂不可用")
    if isinstance(exc, ConfigError):
        return fail_response("invalid_request", "配置缺失或不合法")
    if isinstance(exc, AppError):
        return fail_response("internal_error", "服务内部错误")
    if isinstance(exc, ValueError):
        return fail_response("invalid_request", "参数错误")
    if isinstance(exc, KeyError):
        return fail_response("not_found", "资源不存在")
    if isinstance(exc, sqlite3.Error):
        return fail_response("internal_error", "数据库暂不可用")
    return fail_response("internal_error", "服务内部错误")


def extension(name: str) -> Any:
    """取宿主装配的对象；缺失时按内部错误返回，不让路由拿到 ``None``。"""
    value = current_app.extensions.get(name)
    if value is None:
        raise ApiError("internal_error", "宿主尚未装配该能力")
    return value


def optional_extension(name: str) -> Any | None:
    """取可选装配对象；未装配返回 ``None``。"""
    return current_app.extensions.get(name)


__all__ = [
    "ACCOUNTS_KEY", "CAPABILITIES_KEY", "DATA_KEY", "DB_PATH_KEY", "DEVICES_KEY",
    "ERROR_STATUS", "REFRESH_WORKER_KEY", "STUDY_WORKER_KEY", "TOOLS_KEY",
    "ApiError", "extension",
    "fail_response", "ok_response", "optional_extension", "response_for_error",
]
