"""FeedSourceRegistry：数据源注册表与运行健康态。

契约（核心零渠道名的机制保证）：
- SourceSpec 的 channel / kind 都是开放字符串，注册表不做枚举校验；
- pull 型源提供 fetch(store) -> FetchResult（items + events），
  push 型源不提供 fetch（由入站咽喉点直接调 store.ingest）；
- 健康态（last_pull / last_error / next_due / 连续失败数）持久化到
  sources_state.json，原子写；失败退避按 间隔×2^失败数 封顶 30 分钟。

新增渠道 = 写适配器 + register 一个 SourceSpec，不改任何核心模块；
这条约束由 test_feed_extensibility 钉死。
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from Domain.Service.AtomicWrite import atomic_write_text
from Domain.Service.FeedStore import FeedStore
from Domain.Value.FeedItem import FeedItem

MODE_PUSH = "push"
MODE_PULL = "pull"
BACKOFF_MAX_SEC = 1800  # 失败退避封顶：30 分钟


@dataclass
class FetchResult:
    """适配器一次拉取的产出：条目 + 检测事件（事件形状见 FeedPoller._emit）。"""

    items: list[FeedItem] = field(default_factory=list)
    events: list[dict] = field(default_factory=list)


@dataclass
class SourceSpec:
    channel: str
    kind: str
    mode: str = MODE_PULL
    label: str = ""
    fetch: Callable[[FeedStore], FetchResult] | None = None
    poll_interval_sec: int = 1800

    def __post_init__(self) -> None:
        if self.mode not in (MODE_PUSH, MODE_PULL):
            raise ValueError(f"mode 必须是 {MODE_PUSH}/{MODE_PULL}: {self.mode!r}")
        if self.mode == MODE_PULL and not callable(self.fetch):
            raise ValueError(f"pull 源必须提供 fetch: {self.key}")
        if self.mode == MODE_PUSH and self.fetch is not None:
            raise ValueError(f"push 源不提供 fetch: {self.key}")
        if self.poll_interval_sec < 30:
            self.poll_interval_sec = 30  # 下限保护：再快的源也别打爆对方

    @property
    def key(self) -> str:
        return f"{self.channel}:{self.kind}"


class FeedSourceRegistry:
    """源注册 + 健康态。线程安全；状态文件损坏按空处理。"""

    def __init__(self, state_file: Path | None) -> None:
        self._file = Path(state_file) if state_file else None
        self._lock = threading.Lock()
        self._specs: dict[str, SourceSpec] = {}
        self._state: dict[str, dict] = self._read_disk()

    # ── 注册 ──────────────────────────────────────────────────────
    def register(self, spec: SourceSpec) -> SourceSpec:
        with self._lock:
            self._specs[spec.key] = spec
        return spec

    def unregister(self, key: str) -> bool:
        with self._lock:
            return self._specs.pop(str(key), None) is not None

    def get(self, key: str) -> SourceSpec | None:
        with self._lock:
            return self._specs.get(str(key))

    def list_specs(self) -> list[SourceSpec]:
        with self._lock:
            return [self._specs[k] for k in sorted(self._specs)]

    # ── 健康态 ────────────────────────────────────────────────────
    def status(self, key: str) -> dict:
        base = {"last_pull": 0, "last_error": "", "next_due": 0, "failures": 0}
        with self._lock:
            found = dict(base)
            found.update(self._state.get(str(key), {}))
            return found

    def mark_success(self, key: str, now_sec: float, interval_sec: int | None = None) -> None:
        spec = self.get(key)
        interval = int(interval_sec if interval_sec is not None
                       else (spec.poll_interval_sec if spec else 1800))
        with self._lock:
            self._state[str(key)] = {"last_pull": int(now_sec), "last_error": "",
                                     "next_due": int(now_sec) + interval, "failures": 0}
            self._write_disk()

    def mark_failure(self, key: str, now_sec: float, error: str) -> int:
        """记失败并按退避推迟 next_due；返回本次退避秒数。"""
        spec = self.get(key)
        interval = int(spec.poll_interval_sec) if spec else 1800
        with self._lock:
            prev = self._state.get(str(key), {})
            failures = int(prev.get("failures") or 0) + 1
            backoff = min(interval * (2 ** min(failures, 6)), BACKOFF_MAX_SEC)
            self._state[str(key)] = {"last_pull": int(prev.get("last_pull") or 0),
                                     "last_error": str(error)[:300],
                                     "next_due": int(now_sec) + backoff,
                                     "failures": failures}
            self._write_disk()
            return backoff

    # ── 持久化 ────────────────────────────────────────────────────
    def _read_disk(self) -> dict[str, dict]:
        if self._file is None:
            return {}
        try:
            text = self._file.read_text(encoding="utf-8")
            if text.startswith("\ufeff"):
                text = text[1:]
            payload = json.loads(text)
            sources = payload.get("sources") if isinstance(payload, dict) else None
            if isinstance(sources, dict):
                return {str(k): dict(v) for k, v in sources.items() if isinstance(v, dict)}
        except (OSError, ValueError):
            pass
        return {}

    def _write_disk(self) -> None:
        """调用方须已持 _lock。原子写；写失败只降级（内存态仍是准的）。"""
        if self._file is None:
            return
        payload = {"version": 1, "sources": self._state}
        try:
            atomic_write_text(self._file, json.dumps(payload, ensure_ascii=False, indent=1))
        except OSError:
            pass
