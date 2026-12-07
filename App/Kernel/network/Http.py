"""共享 HTTP 会话工厂与默认网络参数。

所有对校外侧的请求共用同一默认 UA/超时口径；需要特殊头的调用方在
``make_session(headers=...)`` 覆盖，而不是各自复制粘贴一套默认值。
重定向是否跟随由具体请求决定（``allow_redirects``），本模块只提供常量。
"""
from __future__ import annotations

from collections.abc import Mapping

import requests

DEFAULT_TIMEOUT = 20.0
DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)


def make_session(headers: Mapping[str, str] | None = None) -> requests.Session:
    session = requests.Session()
    session.headers.update({
        "User-Agent": DEFAULT_USER_AGENT,
        "Accept-Language": "zh-CN,zh;q=0.9",
    })
    if headers:
        session.headers.update(dict(headers))
    return session
