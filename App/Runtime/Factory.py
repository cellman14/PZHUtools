"""Flask 应用工厂：本机 Origin 防护、JSON 错误、插件装载与 ``/api/plugins``。

插件通过各自的 Blueprint 注册路由与静态目录；工厂只负责跨插件共享的
Web 层规则，不包含任何业务路由。

每个 ``/api/*`` 请求都会分配一个 ``request_id`` 并压入日志上下文，
访问日志与业务日志因此可以按同一 id 串起来；id 不写进响应体，
避免在未评审的情况下扩大对外契约。

``capabilities`` 是 P0.4 装配出来的能力层（``Capabilities``）。工厂只把它
挂到 ``app.extensions``，由 P0.6 的路由表取用；插件仍走旧的 ``ctx``。
"""
from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from flask import Flask, Response, g, request

if TYPE_CHECKING:
    from Capabilities.Assembly import Capabilities

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Data import DataSources
from Kernel.Log import get_logger, push, reset
from Kernel.network.Origin import origin_allowed, preflight_headers
from Runtime.Loader import PluginManager

MANAGER_KEY = "pzhutools_plugins"
CAPABILITIES_KEY = "pzhutools_capabilities"

_log = get_logger("shell.http")


def json_response(data: object) -> Response:
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        mimetype="application/json; charset=utf-8",
    )


def create_app(
    accounts: AccountManager,
    data: DataSources,
    *,
    plugin_root: str | Path | None = None,
    disabled: frozenset[str] | None = None,
    capabilities: Capabilities | None = None,
) -> Flask:
    app = Flask(__name__, static_folder=None)
    _install_guards(app)
    if capabilities is not None:
        app.extensions[CAPABILITIES_KEY] = capabilities

    manager = PluginManager(accounts, data, plugin_root=plugin_root, disabled=disabled)
    app.extensions[MANAGER_KEY] = manager
    manager.load_all()
    manager.register(app)

    def api_plugins() -> Response:
        return json_response({"ok": True, "items": manager.report()})

    app.add_url_rule("/api/plugins", "api_plugins", api_plugins, methods=["GET"])
    return app


def get_manager(app: Flask) -> PluginManager:
    return app.extensions[MANAGER_KEY]


def get_capabilities(app: Flask) -> Capabilities | None:
    """能力层装配结果；未装配（旧测试、旧调用）时返回 ``None``。"""
    return app.extensions.get(CAPABILITIES_KEY)


def stop_plugins(app: Flask) -> None:
    get_manager(app).stop_all()


def _install_guards(app: Flask) -> None:
    @app.before_request
    def _bind_request_id():
        """为本次请求分配 request_id，压入日志上下文并记录起始时刻。"""
        g.request_id = uuid.uuid4().hex[:12]
        g.started_at = time.perf_counter()
        g.log_token = push(request_id=g.request_id)
        return None

    @app.teardown_request
    def _release_request_id(exc):  # noqa: ARG001 - Flask 固定签名
        token = g.pop("log_token", None)
        if token is not None:
            reset(token)

    @app.after_request
    def _access_log(response: Response) -> Response:
        """``/api/*`` 记一行访问日志；静态资源不记，避免刷屏。"""
        if request.path.startswith("/api/"):
            started = g.get("started_at")
            _log.info(
                "http_request",
                method=request.method,
                path=request.path,
                status=response.status_code,
                ms=round((time.perf_counter() - started) * 1000) if started else -1,
            )
        return response

    @app.before_request
    def _api_origin_guard():
        if not request.path.startswith("/api/"):
            return None
        if origin_allowed(request.headers.get("Origin") or ""):
            return None
        return json_response({"ok": False, "error": "跨站请求被拒绝：本服务只允许本机页面调用"}), 403

    @app.before_request
    def _api_cors_preflight():
        if request.method == "OPTIONS" and request.path.startswith("/api/"):
            origin = request.headers.get("Origin") or ""
            return Response(status=204, headers=preflight_headers(origin))
        return None

    @app.after_request
    def _api_cors_headers(response: Response) -> Response:
        if request.path.startswith("/api/"):
            origin = request.headers.get("Origin") or ""
            if origin and origin_allowed(origin):
                response.headers["Access-Control-Allow-Origin"] = origin
        return response

    @app.errorhandler(404)
    def _handle_404(err):
        if request.path.startswith("/api/"):
            return json_response({
                "ok": False,
                "error": f"接口不存在：{request.path}",
                "hint": "如果是新加的接口，请重启本服务让代码生效",
            }), 404
        return err

    @app.errorhandler(405)
    def _handle_405(err):
        if request.path.startswith("/api/"):
            return json_response({
                "ok": False,
                "error": f"请求方法不允许：{request.method} {request.path}",
            }), 405
        return err

    @app.errorhandler(500)
    def _handle_500(err):
        _log.exception("unhandled_error")
        if request.path.startswith("/api/"):
            return json_response({"ok": False, "error": f"服务内部错误：{err}"}), 500
        return err


def error_response(error) -> tuple[Response, int]:
    """路由公共出口：把 Kernel 异常映射为 ``(JSON, status)``。"""
    return json_response(error.payload()), int(getattr(error, "status", 500))


__all__ = [
    "CAPABILITIES_KEY",
    "MANAGER_KEY",
    "create_app",
    "error_response",
    "get_capabilities",
    "get_manager",
    "json_response",
    "stop_plugins",
]
