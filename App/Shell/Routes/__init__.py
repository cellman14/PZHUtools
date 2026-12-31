"""Shell 新路由表：模块划分第 6 节的端点。

按模块拆成 Health / Auth / Data / Tools / Devices / Settings / Notifications
七组，统一在 ``register_routes(app)`` 里注册。所有新路由使用 ``Shell.Http``
的信封；Web 蓝图由 ``Shell.App`` 另行注册，不共用序列化格式。
"""
from __future__ import annotations

from flask import Flask

from Shell.Http import ApiError, response_for_error
from Shell.Routes.Auth import build_blueprint as build_auth
from Shell.Routes.Data import build_blueprint as build_data
from Shell.Routes.Devices import build_blueprint as build_devices
from Shell.Routes.Health import build_blueprint as build_health
from Shell.Routes.Notifications import build_blueprint as build_notifications
from Shell.Routes.Settings import build_blueprint as build_settings
from Shell.Routes.Tools import build_blueprint as build_tools


def register_routes(app: Flask) -> None:
    """把七组新路由挂到应用；重复注册会被 Flask 拒绝，调用方负责只调一次。"""
    for blueprint in (
        build_health(), build_auth(), build_data(),
        build_tools(), build_devices(), build_settings(),
        build_notifications(),
    ):
        app.register_blueprint(blueprint)

    @app.errorhandler(ApiError)
    def _api_error(exc: ApiError):
        return response_for_error(exc)


__all__ = ["register_routes"]
