"""登录态在线巡检：启动即校验已保存凭据，并按周期复查，不读凭据正文。

巡检只输出元数据（状态、检查时间、错误类型名），不写日志正文；
上游明确拒绝凭据时回写 Accounts 的持久化失效标记，网络故障只记
``error``，不误标为登录失效。
"""
from __future__ import annotations

import threading

from Kernel.Clock import now_iso
from Kernel.Log import get_logger
from Kernel.exceptions import AuthExpired, AuthRequired

_log = get_logger("capabilities.data.auth_probe")

_PROBES: dict[str, str] = {
    "xuexitong": "check",
    "academic": "check",
    "wecom": "verify_token",
}
_INTERVAL_SEC = 900.0
_START_DELAY_SEC = 1.0


class AuthProbe:
    """后台巡检线程：``run()`` 同步校验一轮，``start()`` 周期执行。"""

    def __init__(
        self,
        sources,
        *,
        accounts=None,
        interval_sec: float = _INTERVAL_SEC,
        start_delay_sec: float = _START_DELAY_SEC,
    ) -> None:
        self._sources = sources
        self._accounts = accounts
        self._interval = max(60.0, float(interval_sec))
        self._start_delay = max(0.0, float(start_delay_sec))
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        self._last_run: str | None = None
        self._results: dict[str, dict] = {
            key: {"state": "unknown", "error": None, "checked_at": None}
            for key in _PROBES
        }

    def start(self) -> None:
        """启动后台线程；重复调用安全。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="pzhutools-auth-probe", daemon=True
        )
        self._thread.start()

    def kick(self) -> None:
        """唤醒巡检线程立即复查，不等下一轮 15 分钟周期。

        登录、免扫码刷新或扫码成功后调用，用户不必再等旧结果过期。
        """
        self._wake.set()

    def stop(self, *, wait: bool = False) -> None:
        """请求停止；``wait`` 为真时等待线程退出。"""
        self._stop.set()
        self._wake.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=2.0)

    def status(self) -> dict:
        """巡检结果（不含任何凭据或 L1 正文）。"""
        with self._lock:
            return {
                "running": bool(self._thread is not None and self._thread.is_alive()),
                "last_run": self._last_run,
                "sources": {key: dict(value) for key, value in self._results.items()},
            }

    def _loop(self) -> None:
        if self._start_delay and self._stop.wait(self._start_delay):
            return
        while not self._stop.is_set():
            self.run()
            self._wake.wait(self._interval)
            self._wake.clear()

    def run(self) -> dict:
        """同步校验所有已保存凭据的来源，返回本轮结果。"""
        results = {key: self._probe_one(key) for key in _PROBES}
        stamp = now_iso()
        with self._lock:
            self._results = results
            self._last_run = stamp
        return results

    def _probe_one(self, key: str) -> dict:
        source = getattr(self._sources, key, None)
        if source is None:
            return {"state": "missing", "error": None, "checked_at": now_iso()}
        if not source.ready():
            if self._accounts is not None:
                self._accounts.mark_active(key)
            return {"state": "missing", "error": None, "checked_at": now_iso()}
        try:
            result = getattr(source, _PROBES[key])()
        except (AuthExpired, AuthRequired) as exc:
            reason = type(exc).__name__
            if self._accounts is not None:
                self._accounts.mark_expired(key, reason=reason)
            _log.warning("auth_probe_expired", source=key, error_type=reason)
            return {"state": "expired", "error": reason, "checked_at": now_iso()}
        except Exception as exc:  # noqa: BLE001 - 巡检不能因单来源故障退出
            reason = type(exc).__name__
            _log.warning("auth_probe_error", source=key, error_type=reason)
            return {"state": "error", "error": reason, "checked_at": now_iso()}
        if result is False:
            reason = "AuthExpired"
            if self._accounts is not None:
                self._accounts.mark_expired(key, reason=reason)
            _log.warning("auth_probe_expired", source=key, error_type=reason)
            return {"state": "expired", "error": reason, "checked_at": now_iso()}
        if self._accounts is not None:
            self._accounts.mark_active(key)
        return {"state": "ok", "error": None, "checked_at": now_iso()}


__all__ = ["AuthProbe"]
