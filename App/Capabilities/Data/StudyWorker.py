"""学习统计的后台每日快照任务。

只扫描摘要（每门课 4 次只读请求，已结课课程跳过），不抓任务点与签到明细；
明细留给详情页实时拉取。进程内单线程，启动后延迟几秒跑首轮，之后每 24 小时
一次；页面上的「立即更新」通过 :meth:`StudyWorker.kick` 提前触发下一轮。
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
    """每日刷新学习统计快照；``data`` 由能力层装配注入。"""

    def __init__(
        self,
        data,
        *,
        interval_sec: float = _DEFAULT_INTERVAL,
        start_delay_sec: float = _START_DELAY,
    ) -> None:
        self._data = data
        self._interval = max(60.0, float(interval_sec))
        self._start_delay = max(0.0, float(start_delay_sec))
        self._stop = threading.Event()
        self._kick = threading.Event()
        self._busy = threading.Lock()
        self._thread: threading.Thread | None = None
        self._last_run: str | None = None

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
        """请求下一轮立即开始，返回是否真的排上（已在扫描中返回 False）。"""
        if not self._busy.acquire(blocking=False):
            return False
        self._busy.release()
        self._kick.set()
        return True

    def status(self) -> dict:
        """给页面展示的任务状态。"""
        return {
            "running": bool(self._thread is not None and self._thread.is_alive()),
            "scanning": self._busy.locked(),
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
                self._run_once()
                next_at = now().timestamp() + self._interval
            self._stop.wait(_TICK)

    def _run_once(self) -> None:
        if not self._busy.acquire(blocking=False):
            return
        try:
            count = self._data._scan_study()
            self._last_run = now_iso()
            _log.info("study_scan_done", courses=count)
        except Exception as exc:  # noqa: BLE001 - 后台任务不能因单次故障退出
            _log.warning("study_scan_failed", error_type=type(exc).__name__)
        finally:
            self._busy.release()

    def _is_fresh(self) -> bool:
        stamp, rows = self._data._study.load()
        if not stamp or not rows:
            return False
        # 旧快照没有 ended 字段：强制补扫一次，页面才能正确收起已结课课程。
        if any("ended" not in row for row in rows):
            return False
        try:
            at = datetime.fromisoformat(stamp).replace(tzinfo=None)
        except ValueError:
            return False
        return (datetime.now() - at).total_seconds() < self._interval


__all__ = ["StudyWorker"]
