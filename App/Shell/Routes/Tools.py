"""工具路由：``/api/tools`` 与工具生命周期、页面、动作入口。

P1 起页面与动作走 UI 能力：``GET /api/tools/<id>/page/<name>`` 返回 UI
Schema，``POST /api/tools/<id>/action/<name>`` 执行已注册动作。安装与卸载
仍属于 P2，未开放端点返回 ``tool_error`` 而不是假数据。
"""
from __future__ import annotations

from flask import Blueprint, request

from Runtime.Errors import ActionNotFound, PageNotFound, ToolError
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
        """渲染工具页面，返回 UI Schema 字典（级别由页面块自行声明）。"""
        try:
            schema = _runtime().invoke_page(tool_id, name)
        except PageNotFound as exc:
            raise ApiError("not_found", str(exc)) from exc
        except ToolError as exc:
            raise ApiError("tool_error", str(exc)) from exc
        return ok_response(schema)

    @bp.post("/api/tools/<path:tool_id>/action/<name>")
    def action(tool_id: str, name: str):
        """触发工具动作；请求体作为 ``dict`` 传给 ``on_submit``。"""
        payload = request.get_json(silent=True)
        try:
            result = _runtime().invoke_action(
                tool_id, name, payload if isinstance(payload, dict) else None
            )
        except ActionNotFound as exc:
            raise ApiError("not_found", str(exc)) from exc
        except ToolError as exc:
            raise ApiError("tool_error", str(exc)) from exc
        return ok_response({"result": result})

    return bp


__all__ = ["build_blueprint"]
