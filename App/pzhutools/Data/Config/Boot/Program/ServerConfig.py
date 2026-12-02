"""进程生命周期内不变的装配常量（ConfigFile）。

环境变量在 import 时一次性解析；运行期可变的数据源配置在
Data/feed/sources_config.json（运行数据，不是 ConfigFile）。
"""
from __future__ import annotations

import os

HOST = os.environ.get("PZHUTOOLS_HOST") or "127.0.0.1"
PORT = int(os.environ.get("PZHUTOOLS_PORT") or 8768)

COOKIES_FILE_NAME = "chaoxing_cookies.json"
QR_SESSION_TTL = 300.0

FEED_FLUSH_INTERVAL = 0.5
TODO_POLL_SEC = 3600
INBOX_POLL_SEC = 1800

JWCI_COOKIES_FILE_NAME = "jwci_cookies.json"
JWCI_CREDENTIALS_FILE_NAME = "jwci_credentials.bin"
JWCI_PROFILE_DIR_NAME = "jwci_browser_profile"
JWCI_LOGIN_TTL = 900.0
JWCI_CACHE_FILE_NAME = "jwci_schedule_cache.json"
ZX_TOKEN_FILE_NAME = "zx_token.json"
ZX_COOKIES_FILE_NAME = "zx_cookies.json"
ZX_CACHE_FILE_NAME = "zx_schedule_cache.json"

NEWS_REFRESH_SEC = 1800
