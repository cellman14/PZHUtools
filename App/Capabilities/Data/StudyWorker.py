"""学习统计的后台扫描任务。

两种扫描：``tracked`` 只扫已选且未结课的课程，并缓存签到明细；``all`` 是
用户主动要求的全量扫描，刷新候选课程与全部摘要。进程内单线程串行，启动
后延迟几秒跑首轮，之后每 24 小时一次；页面按钮通过 ``kick`` / ``kick_all``
提前排入任务。
"""
from __future__ import annotations

import threading
from datetime import datetime

from Kernel.Clock import now, now_iso
from Kernel.Log import get_logger

_log = get_logger("capabilities.data.study")

_DEFAULT_INTERVAL = 86_400.0
_START_DELAY = 3.0
_TICK = 1.0


class StudyWorker:
    """按宿主内部 ``StudyService`` 调度学习统计扫描。"""

    def __init__(
        self,
        service,
        *,
        interval_sec: float = _DEFAULT_INTERVAL,
        start_delay_sec: float = _START_DELAY,
    ) -> None:
        self._service = service
        self._interval = max(60.0, float(interval_sec))
        self._start_delay = max(0.0, float(start_delay_sec))
        self._stop = threading.Event()
        self._kick = threading.Event()
        self._busy = threading.Lock()
        self._state_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._pending = "tracked"
        self._scope: str | None = None
        self._last_run: str | None = None
        self._last_scope: str | None = None
        self._done = 0
        self._total = 0
        self._course: str | None = None

    def start(self) -> None:
        """启动后台线程；重复调用安全。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="pzhutools-study", daemon=True
        )
        self._thread.start()

    def stop(self, *, wait: bool = False) -> None:
        """请求停止；``wait`` 为真时等待线程退出。"""
        self._stop.set()
        self._kick.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=_TICK * 5)

    def kick(self) -> bool:
        """排入一次已选课程扫描；已在扫描中返回 ``False``。"""
        return self._request("tracked")

    def kick_all(self) -> bool:
        """排入一次全量扫描；已在扫描中返回 ``False``。"""
        return self._request("all")

    def _request(self, scope: str) -> bool:
        if not self._busy.acquire(blocking=False):
            return False
        self._busy.release()
        self._pending = scope
        self._kick.set()
        return True

    def status(self) -> dict:
        """给页面展示的任务状态。"""
        with self._state_lock:
            return {
                "running": bool(self._thread is not None and self._thread.is_alive()),
                "scanning": self._busy.locked(),
                "scope": self._scope,
                "last_scope": self._last_scope,
                "done": self._done,
                "total": self._total,
                "course": self._course,
                "last_run": self._last_run,
            }

    def _loop(self) -> None:
        if self._start_delay and self._stop.wait(self._start_delay):
            return
        next_at = now().timestamp() + self._interval if self._is_fresh() else 0.0
        while not self._stop.is_set():
            if self._kick.is_set():
                self._kick.clear()
                next_at = 0.0
            if now().timestamp() >= next_at:
                self._run_once(self._pending)
                self._pending = "tracked"
                next_at = now().timestamp() + self._interval
            self._stop.wait(_TICK)

    def _run_once(self, scope: str = "tracked") -> None:
        if not self._busy.acquire(blocking=False):
            return
        with self._state_lock:
            self._scope = scope
            self._done, self._total, self._course = 0, 0, None
        try:
            if scope == "all":
                count = self._service.scan_all(self._progress)
            else:
                count = self._service.scan_tracked(self._progress)
            with self._state_lock:
                self._last_run = now_iso()
                self._last_scope = scope
            _log.info("study_scan_done", scope=scope, courses=count)
        except Exception as exc:  # noqa: BLE001 - 后台任务不能因单次故障退出
            _log.warning("study_scan_failed", scope=scope, error_type=type(exc).__name__)
        finally:
            with self._state_lock:
                self._scope = None
                self._course = None
            self._busy.release()

    def _progress(self, done: int, total: int, course: str) -> None:
        """服务层每处理一门课回调一次，更新页面可见的进度。"""
        with self._state_lock:
            self._done, self._total, self._course = done, total, course

    def _is_fresh(self) -> bool:
        """最近一次已选课程扫描是否在间隔内；没有则首轮立即开始。"""
        stamp = self._service.status().get("last_scan_at")
        if not stamp:
            return False
        try:
            at = datetime.fromisoformat(str(stamp))
        except ValueError:
            return False
        if at.tzinfo is None:
            at = at.astimezone()
        return (now() - at).total_seconds() < self._interval


__all__ = ["StudyWorker"]
