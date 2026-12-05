"""进程生命周期内不变的装配常量（ConfigFile）。

环境变量在 import 时一次性解析；运行期可变的数据源配置属于运行数据，
放在各插件 storage/（例如 feed/sources_config.json），不是 ConfigFile。
"""
from __future__ import annotations

import os

HOST = os.environ.get("PZHUTOOLS_HOST") or "127.0.0.1"
PORT = int(os.environ.get("PZHUTOOLS_PORT") or 8768)

QR_SESSION_TTL = 300.0
ZX_LOGIN_TTL = 300.0

FEED_FLUSH_INTERVAL = 0.5
TODO_POLL_SEC = 3600
INBOX_POLL_SEC = 1800

JWCI_LOGIN_TTL = 900.0
JWCI_CACHE_FILE_NAME = "jwci_schedule_cache.json"
ZX_CACHE_FILE_NAME = "zx_schedule_cache.json"

NEWS_REFRESH_SEC = 1800
