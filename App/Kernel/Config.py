"""进程生命周期内不变的配置：环境变量、生命周期常量与插件启停清单。

环境变量在 import 时一次性解析（与旧行为一致）。非法值不抛异常：回落到默认值
并记一条 warning，避免一个打错的端口号让整个宿主起不来，同时也不至于静默。

运行期可变的数据源配置属于运行数据，放在各插件 ``storage/``（例如
``feed/sources_config.json``），不是本模块。
"""
from __future__ import annotations

import logging
import os

_log = logging.getLogger("pzhutools.kernel.config")


def _env_str(name: str, default: str) -> str:
    value = os.environ.get(name)
    return value if value else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        _log.warning("环境变量不是整数，回落默认值", extra={"fields": {
            "name": name, "value": raw, "default": default,
        }})
        return default


HOST = _env_str("PZHUTOOLS_HOST", "127.0.0.1")
PORT = _env_int("PZHUTOOLS_PORT", 8768)

# debug / info / warning / error；由 Main 在启动时交给 Log.configure()
LOG_LEVEL = _env_str("PZHUTOOLS_LOG_LEVEL", "info").lower()
# kv（人读、可 grep）或 json（机器消费）
LOG_FORMAT = _env_str("PZHUTOOLS_LOG_FORMAT", "kv").lower()

QR_SESSION_TTL = 300.0
ZX_LOGIN_TTL = 300.0

FEED_FLUSH_INTERVAL = 0.5
TODO_POLL_SEC = 3600
INBOX_POLL_SEC = 1800

JWCI_CACHE_FILE_NAME = "jwci_schedule_cache.json"
ZX_CACHE_FILE_NAME = "zx_schedule_cache.json"

NEWS_REFRESH_SEC = 1800

# 能力层后台刷新节奏（秒）：数据变化慢，不按实时请求上游。
DATA_REFRESH_TODOS_SEC = 7200
DATA_REFRESH_HISTORY_SEC = 86400
DATA_REFRESH_MESSAGES_SEC = 7200
DATA_REFRESH_COURSES_SEC = 604800
DATA_REFRESH_SCHEDULE_SEC = 86400
DATA_REFRESH_EXAMS_SEC = 86400
DATA_REFRESH_NEWS_SEC = 7200
# 手动/查看触发的冷却：课表 10 分钟，其余 30 秒，防止连点打上游。
DATA_REFRESH_SCHEDULE_COOLDOWN_SEC = 600
DATA_REFRESH_COOLDOWN_SEC = 30

# 插件启停清单：卸载或临时停用插件时，把它的 key 加进来即可；
# 加载器只看这份清单，不需要改发现逻辑或 Main.py。
DISABLED_PLUGINS: frozenset[str] = frozenset()
