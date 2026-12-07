"""请求级 TTL 缓存：同一请求 30 秒内复用上一次结果。

为什么不是「按数据源缓存」：一次 ``todos()`` 会打好几个上游接口，分开缓存
反而更难判断「这份待办是不是同一时刻的」。按（方法, 参数）整块缓存，
语义简单、失败可重试。

只缓存成功结果。异常不写缓存，下一次调用会重新打上游——把一次 502 缓存
30 秒，只会让用户多等半分钟才看到重试生效。

时钟可注入（默认 ``time.monotonic``）：测试用假时钟推进过期，不 sleep。
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Hashable

DEFAULT_TTL = 30.0


class TtlCache:
    """线程安全的键值缓存，``ttl`` 秒后过期。"""

    def __init__(
        self,
        ttl: float = DEFAULT_TTL,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_entries: int = 64,
    ) -> None:
        if ttl < 0:
            raise ValueError("ttl 不能为负")
        self._ttl = float(ttl)
        self._clock = clock
        self._max_entries = max(1, int(max_entries))
        self._lock = threading.Lock()
        self._items: dict[Hashable, tuple[float, Any]] = {}

    def get(self, key: Hashable) -> Any | None:
        """命中且未过期返回缓存值；未命中返回 ``None``（本类不缓存 ``None``）。"""
        with self._lock:
            entry = self._items.get(key)
            if entry is None:
                return None
            stored_at, value = entry
            if self._clock() - stored_at >= self._ttl:
                del self._items[key]
                return None
            return value

    def set(self, key: Hashable, value: Any) -> None:
        """写入并清理过期项；超出容量时丢最早写入的一条。"""
        if value is None:
            return
        with self._lock:
            now = self._clock()
            if len(self._items) >= self._max_entries:
                self._evict(now)
            self._items[key] = (now, value)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    def _evict(self, now: float) -> None:
        expired = [key for key, (at, _) in self._items.items() if now - at >= self._ttl]
        for key in expired:
            del self._items[key]
        while len(self._items) >= self._max_entries:
            oldest = min(self._items, key=lambda key: self._items[key][0])
            del self._items[oldest]


__all__ = ["DEFAULT_TTL", "TtlCache"]
