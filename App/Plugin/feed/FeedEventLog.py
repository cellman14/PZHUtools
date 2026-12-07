"""FeedEventLog：检测事件追加式存档。

事件是通知信号（新作业、临近截止、数据清除…），不是档案：
- 只追加，不修改不删除；按月分文件 `events_<YYYY-MM>.json`；
- 默认可见期由生命周期规则（event_retention_days）在读取侧过滤，
  物理文件同样只有显式配置的清除才会动；
- 事件类型是开放字符串，由适配器定义（todo_new / todo_submitted /
  todo_deadline_soon / todo_deadline_changed / todo_expired / data_purged …）。
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from Kernel.AtomicWrite import atomic_write_text
from Kernel.Log import get_logger

SCHEMA_VERSION = 1
_log = get_logger("plugin.feed", tool_id="feed")
_EVENT_FILE = re.compile(r"^events_(\d{4}-\d{2})\.json$")


class FeedEventLog:
    """线程安全，原子写。单月事件量个人级（日均几十条），整文件重写可接受。"""

    def __init__(self, feed_dir: Path) -> None:
        self._dir = Path(feed_dir)
        self._lock = threading.Lock()

    def _file(self, month: str) -> Path:
        return self._dir / f"events_{month}.json"

    def _read_month(self, month: str) -> list[dict]:
        try:
            text = self._file(month).read_text(encoding="utf-8")
        except FileNotFoundError:
            return []  # 当月还没有事件文件：正常情况，不是损坏
        try:
            if text.startswith("\ufeff"):
                text = text[1:]
            payload = json.loads(text)
            events = payload.get("events") if isinstance(payload, dict) else None
            if isinstance(events, list):
                return [e for e in events if isinstance(e, dict)]
        except Exception as exc:  # noqa: BLE001 - 坏档降级空，留痕
            _log.warning("feed_event_archive_corrupt", file=f"events_{month}",
                         error=f"{type(exc).__name__}: {exc}")
        return []

    def _write_month(self, month: str, events: list[dict]) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._file(month)
        payload = {"version": SCHEMA_VERSION, "events": events}
        atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=1))

    def _months(self) -> list[str]:
        try:
            names = [p.name for p in self._dir.iterdir()]
        except OSError:
            return []
        months = []
        for name in names:
            match = _EVENT_FILE.match(name)
            if match:
                months.append(match.group(1))
        return sorted(months)

    def append(
        self,
        event_type: str,
        *,
        source: str = "",
        item_key: str = "",
        summary: str = "",
        detail: dict | None = None,
        ts_ms: int | None = None,
    ) -> dict:
        """追加一条事件并落盘。事件体为 JSON 兼容纯数据。"""
        ts = int(ts_ms if ts_ms is not None else time.time() * 1000)
        event = {
            "type": str(event_type or ""),
            "source": str(source or ""),
            "item_key": str(item_key or ""),
            "summary": str(summary or "")[:200],
            "detail": dict(detail or {}),
            "ts": ts,
        }
        month = time.strftime("%Y-%m", time.localtime(ts / 1000))
        with self._lock:
            events = self._read_month(month)
            events.append(event)
            self._write_month(month, events)
        return event

    def recent(self, *, limit: int = 50, now_ms: int | None = None,
               retention_days: int | None = None) -> list[dict]:
        """跨月倒序取最近事件。retention_days 提供时只回可见期内的事件。"""
        limit = max(1, int(limit or 1))
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        with self._lock:
            rows: list[dict] = []
            for month in reversed(self._months()):
                for event in reversed(self._read_month(month)):
                    if retention_days is not None:
                        if now - int(event.get("ts") or 0) > retention_days * 86_400_000:
                            continue
                    rows.append(dict(event))
                    if len(rows) >= limit:
                        return rows
            return rows
