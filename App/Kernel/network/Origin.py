"""本机来源校验与 CORS 头：Web 层跨站防护规则的唯一定义。

服务只绑定 127.0.0.1，前端同源提供；只放行本机来源，拒绝其它站点调用
``/api/*``（无 Origin 的本机 curl/脚本不受影响）。
"""
from __future__ import annotations

from urllib.parse import urlparse

LOCAL_HOSTS = ("127.0.0.1", "localhost", "::1")

ALLOW_METHODS = "GET, POST, OPTIONS"
ALLOW_HEADERS = "Accept, Content-Type"
MAX_AGE = "86400"


def origin_allowed(origin: str) -> bool:
    if not origin:
        return True
    host = (urlparse(origin).hostname or "").lower()
    return host in LOCAL_HOSTS


def preflight_headers(origin: str) -> dict[str, str]:
    return {
        "Access-Control-Allow-Origin": origin or "*",
        "Access-Control-Allow-Methods": ALLOW_METHODS,
        "Access-Control-Allow-Headers": ALLOW_HEADERS,
        "Access-Control-Max-Age": MAX_AGE,
    }
