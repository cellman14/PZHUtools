"""工具路由：``/api/tools`` 与工具生命周期、页面、动作入口。

P1 起页面与动作走 UI 能力：``GET /api/tools/<id>/page/<name>`` 返回 UI
Schema，``POST /api/tools/<id>/action/<name>`` 执行已注册动作。安装与卸载
仍属于 P2，未开放端点返回 ``tool_error`` 而不是假数据。

声明 ``ui = ["iframe"]`` 的工具另外获得 ``GET /tools/<作者>/<工具>/<路径>``：
宿主把工具目录下的 ``static/`` 原样提供，入口是 ``static/index.html``。
响应带 CSP ``sandbox``，页面在浏览器里是不透明源——即使被直接打开，也读不到
宿主的 ``/api`` 与浏览器存储。这是设计文档 8.3 的「高级模式」。
"""
from __future__ import annotations

from flask import Blueprint, Response, request, send_from_directory
from werkzeug.exceptions import NotFound

from Runtime.Errors import ActionNotFound, PageNotFound, ToolError
from Shell.Http import TOOLS_KEY, ApiError, ok_response, optional_extension

#: iframe 页面的沙箱策略：给脚本、表单、模态与下载，但不给同源身份。
_IFRAME_CSP = (
    "sandbox allow-scripts allow-forms allow-modals allow-downloads allow-popups"
)


def _runtime():
    tools = optional_extension(TOOLS_KEY)
    if tools is None:
        raise ApiError("tool_error", "工具运行时未装配")
    return tools


def _mark_sandboxed(response: Response) -> Response:
    """给 iframe 页面的响应加沙箱与缓存头。

    ``Cache-Control`` 用 ``no-cache`` 而不是 ``no-store``：静态资源有 ETag，
    允许浏览器复用但要回源校验，工具升级后立刻生效。
    """
    response.headers["Content-Security-Policy"] = _IFRAME_CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-cache"
    return response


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

    @bp.get("/tools/<author>/<name>", strict_slashes=False)
    @bp.get("/tools/<author>/<name>/<path:filename>")
    def iframe_asset(author: str, name: str, filename: str = "index.html"):
        """工具 iframe 页面的静态资源；未声明 ``ui = ["iframe"]`` 时返回 404。"""
        root = _runtime().iframe_root(f"{author}/{name}")
        if root is None:
            raise ApiError("not_found", "工具没有可用的 iframe 页面")
        try:
            response = send_from_directory(root, filename)
        except NotFound as exc:
            raise ApiError("not_found", "文件不存在") from exc
        return _mark_sandboxed(response)

    return bp


__all__ = ["build_blueprint"]
