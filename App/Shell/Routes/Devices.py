"""设备配对路由：``/api/devices/*``。

本机开启「受信设备」后才能生成配对码；确认时一次性返回令牌，数据库只留哈希。
配对设备自身不能调用本组路由（由 ``Shell.Origin.guard`` 拒绝）。
"""
from __future__ import annotations

from flask import Blueprint, request

from Shell.Http import DEVICES_KEY, ApiError, extension, ok_response
from Shell.Origin import DeviceRegistry
from Shell.Routes.Settings import get_setting


def _registry() -> DeviceRegistry:
    return extension(DEVICES_KEY)


def _require_lan() -> None:
    if not get_setting("lan_enabled", False):
        raise ApiError("forbidden_level", "请先在设置中开启受信设备访问")


def build_blueprint() -> Blueprint:
    """构造设备配对蓝图。"""
    bp = Blueprint("shell_devices", __name__)

    @bp.post("/api/devices/pair/start")
    def pair_start():
        """生成 6 位配对码，2 分钟内有效。"""
        _require_lan()
        body = request.get_json(silent=True) or {}
        name = str(body.get("name") or "") if isinstance(body, dict) else ""
        return ok_response(_registry().start_pair(name))

    @bp.post("/api/devices/pair/confirm")
    def pair_confirm():
        """确认配对码并返回一次性令牌；码错、过期或尝试过多按 400 处理。"""
        _require_lan()
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise ApiError("invalid_request", "请求体须为 JSON 对象")
        code = str(body.get("code") or "").strip()
        name = str(body.get("name") or "").strip()
        if not code:
            raise ApiError("invalid_request", "缺少配对码")
        issued = _registry().confirm_pair(code, name)
        if issued is None:
            raise ApiError("invalid_request", "配对码错误或已过期")
        return ok_response(issued)

    @bp.get("/api/devices")
    def list_devices():
        """已配对设备列表；不含令牌哈希。"""
        return ok_response({"items": _registry().list_devices()})

    @bp.delete("/api/devices/<device_id>")
    def revoke(device_id: str):
        """吊销一台设备；不存在按 404 处理。"""
        if not _registry().revoke(device_id):
            raise ApiError("not_found", "设备不存在")
        return ok_response({"id": device_id, "revoked": True})

    return bp


__all__ = ["build_blueprint"]
