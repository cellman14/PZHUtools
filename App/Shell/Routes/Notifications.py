"""本机通知中心路由：``GET /api/notifications``。

返回最近的工具通知（来自 ``ctx.notify``）。标题、级别与时间读自 ``audit_log``
的 ``notify`` 记录；正文只在当前进程内存里保留，不落盘。只对本机页面开放，
配对设备无权访问。
"""
from __future__ import annotations

from flask import Blueprint, request

from Capabilities.Notify import list_notifications
from Shell.Http import DB_PATH_KEY, ApiError, extension, ok_response


def build_blueprint() -> Blueprint:
    """构造通知蓝图。"""
    bp = Blueprint("shell_notifications", __name__)

    @bp.get("/api/notifications")
    def notifications():
        """最近的工具通知，新的在前；``limit`` 限定 1~100 条。"""
        try:
            limit = max(1, min(int(request.args.get("limit", "20")), 100))
        except ValueError as exc:
            raise ApiError("invalid_request", "limit 须为整数") from exc
        items = list_notifications(extension(DB_PATH_KEY), limit=limit)
        return ok_response(items, level="L1")

    return bp


__all__ = ["build_blueprint"]
