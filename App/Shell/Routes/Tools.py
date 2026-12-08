"""工具路由：``/api/tools`` 与工具生命周期、页面、动作入口。

P0.6 的工具运行时只有 P0.5 的 MVP：列表、启用、停用可用；安装/卸载属于
P2，页面与动作依赖 P1.3 的 UI 能力。未开放的端点返回明确错误码，不放空实现。
"""
from __future__ import annotations

from flask import Blueprint

from Runtime.Errors import ToolError
from Shell.Http import TOOLS_KEY, ApiError, ok_response, optional_extension


def _runtime():
    tools = optional_extension(TOOLS_KEY)
    if tools is None:
        raise ApiError("tool_error", "工具运行时未装配")
    return tools


def build_blueprint() -> Blueprint:
    """构造工具蓝图。"""
    bp = Blueprint("shell_tools", __name__)

    @bp.get("/api/tools")
    def list_tools():
        """已发现工具及其状态、能力声明。"""
        return ok_response({"items": _runtime().report()})

    @bp.post("/api/tools/install")
    def install():
        """安装入口；安装器在 P2 落地。"""
        raise ApiError("tool_error", "工具安装将在 P2 开放")

    @bp.post("/api/tools/<path:tool_id>/enable")
    def enable(tool_id: str):
        """启用一个已停用或故障的工具。"""
        try:
            _runtime().enable(tool_id)
        except ToolError as exc:
            raise ApiError("tool_error", "启用失败") from exc
        return ok_response({"id": tool_id, "enabled": True})

    @bp.post("/api/tools/<path:tool_id>/disable")
    def disable(tool_id: str):
        """停用工具并调用其 ``teardown``。"""
        try:
            _runtime().disable(tool_id)
        except ToolError as exc:
            raise ApiError("tool_error", "停用失败") from exc
        return ok_response({"id": tool_id, "enabled": False})

    @bp.delete("/api/tools/<path:tool_id>")
    def uninstall(tool_id: str):
        """卸载入口；卸载器在 P2 落地。"""
        raise ApiError("tool_error", "工具卸载将在 P2 开放")

    @bp.get("/api/tools/<path:tool_id>/page/<name>")
    def page(tool_id: str, name: str):
        """UI Schema 页面；UI 能力在 P1.3 落地。"""
        raise ApiError("not_found", "工具页面需要 UI 能力，将在 P1 开放")

    @bp.post("/api/tools/<path:tool_id>/action/<name>")
    def action(tool_id: str, name: str):
        """工具动作；动作注册在 P1 落地。"""
        raise ApiError("not_found", "工具动作需要 UI 能力，将在 P1 开放")

    return bp


__all__ = ["build_blueprint"]
