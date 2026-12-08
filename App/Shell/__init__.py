"""Shell：HTTP 外壳、路由表、Origin 守卫与 CLI 的装配位置。

依赖方向：Shell 可以调用 Runtime 与 Capabilities，不直接调用 Adapters。
旧插件的蓝图由 ``create_app`` 注册，作为 P1.4 之前的兼容层。
"""
from __future__ import annotations

from Shell.App import (
    CAPABILITIES_KEY, MANAGER_KEY, create_app, error_response,
    get_capabilities, get_manager, json_response, stop_plugins,
)
from Shell.Http import ApiError, fail_response, ok_response, response_for_error
from Shell.Origin import DeviceRegistry, guard, origin_allowed, preflight_headers

__all__ = [
    "CAPABILITIES_KEY", "MANAGER_KEY", "ApiError", "DeviceRegistry",
    "create_app", "error_response", "fail_response", "get_capabilities",
    "get_manager", "guard", "json_response", "ok_response",
    "origin_allowed", "preflight_headers", "response_for_error", "stop_plugins",
]
