"""Flask 应用工厂：本机 Origin 防护、JSON 错误、插件装载与 ``/api/plugins``。

插件通过各自的 Blueprint 注册路由与静态目录；工厂只负责跨插件共享的
Web 层规则，不包含任何业务路由。
"""
from __future__ import annotations

import json
from pathlib import Path

from flask import Flask, Response, request

from Capabilities.Accounts.Manager import AccountManager
from Kernel.network.Origin import origin_allowed, preflight_headers
from Capabilities.Data import DataSources
from Runtime.Loader import PluginManager

MANAGER_KEY = "pzhutools_plugins"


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
) -> Flask:
    app = Flask(__name__, static_folder=None)
    _install_guards(app)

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


def stop_plugins(app: Flask) -> None:
    get_manager(app).stop_all()


def _install_guards(app: Flask) -> None:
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
        if request.path.startswith("/api/"):
            return json_response({"ok": False, "error": f"服务内部错误：{err}"}), 500
        return err


def error_response(error) -> tuple[Response, int]:
    """路由公共出口：把 Kernel 异常映射为 ``(JSON, status)``。"""
    return json_response(error.payload()), int(getattr(error, "status", 500))


__all__ = [
    "MANAGER_KEY",
    "create_app",
    "error_response",
    "get_manager",
    "json_response",
    "stop_plugins",
]
