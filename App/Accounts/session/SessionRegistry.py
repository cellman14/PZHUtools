"""交互式登录会话：TTL 由创建时刻决定，关闭动作由持有者注入。"""
from __future__ import annotations

import threading
import time
from collections.abc import Callable


class SessionRegistry:
    """线程安全的有期会话表。

    典型上下文：学习通扫码（requests.Session + uuid/enc）、教务 Selenium driver。
    ``closer`` 负责释放资源（关闭 driver、丢弃会话）；异常一律吞掉，
    过期清理不能让 HTTP 请求失败。
    """

    def __init__(
        self,
        ttl: float,
        *,
        closer: Callable[[dict], None] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = float(ttl)
        self._closer = closer
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: dict[str, dict] = {}
        self._born: dict[str, float] = {}

    @property
    def ttl(self) -> float:
        return self._ttl

    def put(self, token: str, context: dict) -> None:
        if not token:
            raise ValueError("会话 token 不能为空")
        with self._lock:
            self._sessions[token] = context
            self._born[token] = self._clock()

    def get(self, token: str) -> dict | None:
        with self._lock:
            born = self._born.get(token)
            if born is None:
                return None
            if self._clock() - born <= self._ttl:
                return self._sessions[token]
            context = self._sessions.pop(token)
            self._born.pop(token, None)
        self._close(context)
        return None

    def tokens(self) -> list[str]:
        """返回当前存活会话的 token（先清理过期项）。"""
        self.sweep()
        with self._lock:
            return list(self._sessions)

    def age(self, token: str) -> float | None:
        """返回会话已存活秒数；未知 token 返回 None，不触发过期清理。"""
        with self._lock:
            born = self._born.get(token)
        return None if born is None else self._clock() - born

    def pop(self, token: str) -> dict | None:
        with self._lock:
            born = self._born.pop(token, None)
            context = self._sessions.pop(token, None)
        if born is None:
            return None
        if self._clock() - born > self._ttl:
            self._close(context)
            return None
        return context

    def sweep(self) -> list[str]:
        now = self._clock()
        with self._lock:
            expired = [token for token, born in self._born.items() if now - born > self._ttl]
            contexts = [self._sessions.pop(token) for token in expired]
            for token in expired:
                self._born.pop(token, None)
        for context in contexts:
            self._close(context)
        return expired

    def close(self, token: str) -> None:
        context = self.pop(token)
        if context is not None:
            self._close(context)

    def close_all(self) -> None:
        with self._lock:
            contexts = list(self._sessions.values())
            self._sessions.clear()
            self._born.clear()
        for context in contexts:
            self._close(context)

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)

    def _close(self, context: dict | None) -> None:
        if context is None or self._closer is None:
            return
        try:
            self._closer(context)
        except Exception:  # noqa: BLE001 - 清理失败不阻塞请求路径
            pass
