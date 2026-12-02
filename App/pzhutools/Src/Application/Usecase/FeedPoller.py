"""FeedPoller：拉取源的调度线程 + 每日维护任务。

- 单 daemon 线程按 tick 轮询注册表：next_due 到期的 pull 源 → claim → fetch →
  逐条 store.ingest → 适配器事件写 EventLog → 更新健康态；
- 执行互斥：同一源在 tick 与手动 pull_now 之间不重入（重复拉取无意义且费对方接口）；
- 单源失败只记该源健康态与退避，不影响其它源，更不冒到线程循环；
- 每日一次：按 retention_months 做物理清除（移 trash/ + data_purged 事件留痕）；
  retention <= 0（默认）时不动任何文件。
- 不在 import 期启动：由 Boot 在 Main 显式调 start()，与 TaskScheduler 同款纪律。
"""
from __future__ import annotations

import threading
import time
from datetime import date
from pathlib import Path
from typing import Callable

from Domain.Service.FeedEventLog import FeedEventLog
from Domain.Service.FeedSourceRegistry import MODE_PULL, FeedSourceRegistry, SourceSpec
from Domain.Service.FeedStore import FeedStore


class PollError(Exception):
    """手动拉取失败（源不存在 / 正在执行）。"""


class FeedPoller:
    def __init__(
        self,
        registry: FeedSourceRegistry,
        store: FeedStore,
        event_log: FeedEventLog,
        *,
        clock: Callable[[], float] = time.time,
        tick_seconds: float = 30.0,
        retention_provider: Callable[[], int] = lambda: 0,
        trash_dir: Path | None = None,
    ) -> None:
        self._registry = registry
        self._store = store
        self._events = event_log
        self._clock = clock
        self._tick = tick_seconds
        self._retention_provider = retention_provider
        self._trash_dir = trash_dir
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._running: set[str] = set()
        self._last_daily: date | None = None

    # ── 生命周期 ──────────────────────────────────────────────────
    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="pzhutools-feed-poller", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        t = self._thread
        if t is not None and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=self._tick + 1)

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                now = self._clock()
                self.run_due(now)
                self._daily_maintenance(now)
            except Exception as exc:  # noqa: BLE001 - 调度循环兜底
                print(f"[feed] poller tick 出错: {exc}", file=__import__("sys").stderr)
            self._stop.wait(self._tick)

    # ── 拉取 ──────────────────────────────────────────────────────
    def run_due(self, now_sec: float) -> list[str]:
        """执行所有到期 pull 源，返回执行过的源 key。"""
        done: list[str] = []
        for spec in self._registry.list_specs():
            if spec.mode != MODE_PULL:
                continue
            status = self._registry.status(spec.key)
            if float(status.get("next_due") or 0) > now_sec:
                continue
            if self._pull(spec, now_sec) is not None:
                done.append(spec.key)
        return done

    def pull_now(self, key: str) -> dict:
        """手动立即拉取一个源（API 用）。返回 {ok, key, result}。"""
        spec = self._registry.get(key)
        if spec is None:
            raise PollError(f"数据源不存在: {key}")
        if spec.mode != MODE_PULL:
            raise PollError(f"推送型源不支持手动拉取: {key}")
        now = self._clock()
        outcome = self._pull(spec, now)
        if outcome is None:
            raise PollError(f"源 {key} 正在执行中，请稍候")
        return {"ok": outcome == "success", "key": key, "result": outcome}

    def _claim(self, key: str) -> bool:
        with self._lock:
            if key in self._running:
                return False
            self._running.add(key)
            return True

    def _release(self, key: str) -> None:
        with self._lock:
            self._running.discard(key)

    def _pull(self, spec: SourceSpec, now_sec: float) -> str | None:
        """执行一次拉取。返回 success | failure | None(执行中)。"""
        if not self._claim(spec.key):
            return None
        try:
            result = spec.fetch(self._store)
            for item in result.items:
                self._store.ingest(item)  # ValueError 视为适配器缺陷 → 整源失败
            for event in result.events:
                self._emit(event, source=spec.key, now_sec=now_sec)
            self._registry.mark_success(spec.key, now_sec)
            return "success"
        except Exception as exc:  # noqa: BLE001 - 单源失败不外溢
            self._registry.mark_failure(spec.key, now_sec, f"{type(exc).__name__}: {exc}")
            return "failure"
        finally:
            self._release(spec.key)

    def _emit(self, event: dict, *, source: str, now_sec: float) -> None:
        """适配器事件 → EventLog。形状：{type, item_key?, summary?, detail?}。"""
        if not isinstance(event, dict) or not str(event.get("type") or "").strip():
            return  # 事件类型为空：适配器 bug，静默丢弃不打断拉取
        self._events.append(
            str(event["type"]),
            source=source,
            item_key=str(event.get("item_key") or ""),
            summary=str(event.get("summary") or ""),
            detail=event.get("detail") if isinstance(event.get("detail"), dict) else None,
            ts_ms=int(now_sec * 1000),
        )

    # ── 每日维护 ──────────────────────────────────────────────────
    def _daily_maintenance(self, now_sec: float) -> None:
        today = date.fromtimestamp(now_sec)
        if self._last_daily == today:
            return
        self._last_daily = today
        retention = int(self._retention_provider() or 0)
        if retention <= 0:
            return
        trash = self._trash_dir
        if trash is None:
            return
        try:
            moved = self._store.purge(retention_months=retention,
                                      now_ms=int(now_sec * 1000), trash_dir=trash)
            for filename in moved:
                self._events.append("data_purged", source="maintenance",
                                    summary=f"已移入 trash: {filename}",
                                    ts_ms=int(now_sec * 1000))
        except Exception as exc:  # noqa: BLE001 - 维护失败不影响拉取循环
            print(f"[feed] 清除任务出错: {exc}", file=__import__("sys").stderr)
