"""Shell：HTTP 外壳、路由表、Origin 守卫与 CLI 的装配位置。

依赖方向：Shell 可以调用 Runtime 与 Capabilities，不直接调用 Adapters。
"""
from __future__ import annotations

from Shell.App import CAPABILITIES_KEY, create_app, get_capabilities
from Shell.Http import ApiError, fail_response, ok_response, response_for_error
from Shell.Origin import DeviceRegistry, guard, origin_allowed, preflight_headers

__all__ = [
    "CAPABILITIES_KEY", "ApiError", "DeviceRegistry",
    "create_app", "fail_response", "get_capabilities", "guard", "ok_response",
    "origin_allowed", "preflight_headers", "response_for_error",
]
