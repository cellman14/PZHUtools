"""NewsRefresher：校园公告后台刷新（定时 + 手动触发）。

- 单 daemon 线程：启动后先等 initial_delay，再做首轮全频道刷新，之后每 interval 一轮；
- 手动 trigger 不阻塞 HTTP：已有任务在跑时返回 started=False；
- 单频道失败只记该频道 last_error，不影响其它频道，更不冒到线程循环；
- 不在 import 期启动：由 Main 经 WebServer 显式调用 start()。
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Callable

from Domain.Service.NewsStore import NewsStore


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


class NewsRefresher:
    def __init__(
        self,
        store: NewsStore,
        specs_provider: Callable[[], list[dict]],
        crawl: Callable[[str, set[str], int], dict],
        *,
        interval_sec: float = 1800.0,
        initial_delay_sec: float = 15.0,
        max_pages: int = 2,
    ) -> None:
        self._store = store
        self._specs_provider = specs_provider
        self._crawl = crawl
        self._interval = max(60.0, float(interval_sec))
        self._initial_delay = max(0.0, float(initial_delay_sec))
        self._max_pages = max(1, int(max_pages))
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._run_lock = threading.Lock()
        self._last_run = ""
        self._last_error = ""

    # ── 生命周期 ──────────────────────────────────────────────────
    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="pzhutools-news-refresher", daemon=True
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=10)

    def _loop(self) -> None:
        if self._stop.wait(self._initial_delay):
            return
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception as exc:  # noqa: BLE001 - 调度循环兜底
                self._last_error = f"{type(exc).__name__}: {exc}"
            if self._stop.wait(self._interval):
                return

    # ── 刷新 ──────────────────────────────────────────────────────
    def trigger(self, keys: list[str] | None = None, max_pages: int | None = None) -> dict:
        """异步触发一轮刷新；已有任务执行中则拒绝。"""
        if self._run_lock.locked():
            return {"started": False, "reason": "公告刷新正在执行中，请稍候"}
        pages = max(1, int(max_pages or self._max_pages))

        def _run() -> None:
            try:
                self.run_once(keys=keys, max_pages=pages)
            except Exception:  # noqa: BLE001 - 后台线程兜底
                pass

        threading.Thread(
            target=_run, name="pzhutools-news-manual", daemon=True
        ).start()
        return {"started": True, "reason": ""}

    def run_once(self, keys: list[str] | None = None, max_pages: int | None = None) -> dict:
        """同步执行一轮刷新。同进程单飞：已有人执行时直接返回 skipped。"""
        if not self._run_lock.acquire(blocking=False):
            return {"ok": False, "skipped": True, "results": []}
        pages = max(1, int(max_pages or self._max_pages))
        results: list[dict] = []
        try:
            specs = self._specs_provider()
            wanted = set(keys or [])
            for spec in specs:
                key = str(spec.get("key") or "")
                if not key or (wanted and key not in wanted):
                    continue
                label = str(spec.get("label") or key)
                site = str(spec.get("site") or "")
                attempted_at = _now_iso()
                try:
                    known = self._store.known_ids(key, exclude_partial=True)
                    crawled = self._crawl(key, known, pages)
                    error_note = "; ".join(crawled.get("errors") or [])
                    counts = self._store.upsert(
                        key,
                        label=label,
                        site=site,
                        incoming=crawled.get("items") or [],
                        attempted_at=attempted_at,
                        error=error_note,
                    )
                    results.append({"channel": key, "ok": True, **counts, "error": error_note})
                except Exception as exc:  # noqa: BLE001 - 单频道失败不外溢
                    note = f"{type(exc).__name__}: {exc}"
                    self._store.record_error(
                        key, label=label, site=site, attempted_at=attempted_at, error=note
                    )
                    results.append({"channel": key, "ok": False, "error": note})
            self._last_run = _now_iso()
            self._last_error = "; ".join(
                f"{row['channel']}: {row['error']}" for row in results if not row["ok"]
            )
            return {"ok": not self._last_error, "skipped": False, "results": results}
        finally:
            self._run_lock.release()

    def status(self) -> dict:
        return {
            "running": self._run_lock.locked(),
            "last_run": self._last_run,
            "last_error": self._last_error,
            "interval_sec": int(self._interval),
            "channels": self._store.status(),
        }
