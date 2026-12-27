"""Flask 应用工厂：来源守卫、统一信封与路由表。

P0.6 把应用工厂从 ``Runtime/Factory.py`` 迁到 Shell：HTTP 是外壳的职责，
Runtime 只负责加载与生命周期。工厂做三件事：

1. 装配请求上下文、访问日志、CORS 与 Origin 守卫；
2. 注册模块划分第 6 节的 ``/api`` 路由（统一信封、``no-store``）；
3. 把能力、工具运行时与设备注册表挂到 ``app.extensions``。
"""
from __future__ import annotations

import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

from flask import Flask, Response, g, request

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Accounts.storage.Vault import Vault
from Capabilities.Assembly import build_capabilities
from Capabilities.Data import DataSources
from Kernel import Paths
from Kernel.Log import get_logger, push, reset
from Shell.Http import (
    AUTH_PROBE_KEY, CAPABILITIES_KEY, DB_PATH_KEY, DEVICES_KEY, REFRESH_WORKER_KEY,
    STUDY_WORKER_KEY, TOOLS_KEY, ApiError, fail_response, response_for_error,
)
from Shell.Origin import DeviceRegistry, guard, install_cors, preflight_headers
from Shell.Routes import register_routes
from Shell.Web import build_blueprint as build_web_blueprint

if TYPE_CHECKING:
    from Capabilities.Assembly import Capabilities
    from Runtime.Loader import ToolRuntime

_log = get_logger("shell.http")


def create_app(
    accounts: AccountManager,
    data: DataSources,
    *,
    capabilities: Capabilities | None = None,
    tools: ToolRuntime | None = None,
    vault: Vault | None = None,
    db_path: str | Path | None = None,
    study_worker: object | None = None,
    refresh_worker: object | None = None,
    auth_probe: object | None = None,
) -> Flask:
    """装配宿主应用。

    ``capabilities`` 省略时自动装配能力层；``tools`` 是工具运行时，可省略。
    """
    app = Flask(__name__, static_folder=None)
    database = Path(db_path) if db_path is not None else Paths.db_path()
    capability_set = capabilities if capabilities is not None else build_capabilities(
        accounts, data, vault=vault
    )

    app.extensions[CAPABILITIES_KEY] = capability_set
    app.extensions["pzhutools_accounts"] = accounts
    app.extensions["pzhutools_data"] = data
    app.extensions[DB_PATH_KEY] = database
    app.extensions[DEVICES_KEY] = DeviceRegistry(database)
    if study_worker is not None:
        app.extensions[STUDY_WORKER_KEY] = study_worker
    if refresh_worker is not None:
        app.extensions[REFRESH_WORKER_KEY] = refresh_worker
    if auth_probe is not None:
        app.extensions[AUTH_PROBE_KEY] = auth_probe
    if tools is not None:
        app.extensions[TOOLS_KEY] = tools

    _wire_login_notifications(accounts, auth_probe, refresh_worker)
    _install_guards(app, app.extensions[DEVICES_KEY])
    register_routes(app)
    app.register_blueprint(build_web_blueprint())
    return app


def _wire_login_notifications(
    accounts: object, auth_probe: object | None, refresh_worker: object | None
) -> None:
    """登录或刷新成功后立即唤醒在线巡检，并重排受影响的数据集。

    只依赖对象上的公开方法，未装配对应后台任务时安全跳过。
    """
    add_listener = getattr(accounts, "add_login_listener", None)
    if add_listener is None:
        return
    probe_kick = getattr(auth_probe, "kick", None)
    refresh_updated = getattr(refresh_worker, "on_credentials_updated", None)
    if probe_kick is None and refresh_updated is None:
        return

    def _on_login(source: str, _result: dict) -> None:
        if probe_kick is not None:
            probe_kick()
        if refresh_updated is not None:
            refresh_updated(source)

    add_listener(_on_login)


def get_capabilities(app: Flask) -> Capabilities | None:
    """取能力层装配结果；未装配时返回 ``None``。"""
    return app.extensions.get(CAPABILITIES_KEY)


def _install_guards(app: Flask, registry: DeviceRegistry) -> None:
    """安装请求上下文、来源守卫、CORS、``no-store`` 与错误映射。"""

    @app.before_request
    def _bind_request() -> None:
        g.request_id = uuid.uuid4().hex[:12]
        g.started_at = time.perf_counter()
        g.log_token = push(request_id=g.request_id)
        g.access_subject = "local"
        return None

    @app.teardown_request
    def _release_request(exc) -> None:  # noqa: ARG001 - Flask 固定签名
        token = g.pop("log_token", None)
        if token is not None:
            reset(token)

    @app.before_request
    def _origin_guard():
        if not request.path.startswith("/api/"):
            return None
        if request.method == "OPTIONS":
            return Response(status=204, headers=preflight_headers(
                request.headers.get("Origin") or ""
            ))
        result = guard(request, registry)
        g.access_subject = result.subject
        if result.response is not None:
            return result.response, result.status
        return None

    @app.after_request
    def _headers(response: Response) -> Response:
        if request.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            install_cors(response, subject=g.get("access_subject", "local"))
        return response

    @app.after_request
    def _access_log(response: Response) -> Response:
        if not request.path.startswith("/api/"):
            return response
        started = g.get("started_at")
        _log.info(
            "http_request",
            method=request.method,
            path=request.path,
            status=response.status_code,
            ms=round((time.perf_counter() - started) * 1000) if started else -1,
            subject=g.get("access_subject", "local"),
        )
        return response

    @app.errorhandler(404)
    def _handle_404(err):
        if request.path.startswith("/api/"):
            return fail_response("not_found", "接口不存在")
        return err

    @app.errorhandler(405)
    def _handle_405(err):
        if request.path.startswith("/api/"):
            return fail_response("invalid_request", "请求方法不允许", status=405)
        return err

    @app.errorhandler(500)
    def _handle_500(err):
        _log.exception("unhandled_error")
        if request.path.startswith("/api/"):
            return response_for_error(ApiError("internal_error", "服务内部错误"))
        return err


__all__ = ["CAPABILITIES_KEY", "create_app", "get_capabilities"]
