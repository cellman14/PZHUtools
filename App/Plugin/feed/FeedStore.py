"""FeedStore：统一条目分月存档（渠道无关）。

存储布局：`<storage>/<channel>_<kind>_<YYYY-MM>.json`，每月一文件：
    {"version": 1, "items": [FeedItem.to_dict()...]}

锁不变量：单把 _lock 保护内存缓存；文件写入走 临时文件 + os.replace 原子替换。
坏档降级为空并打 stderr 痕迹。

一致性不变量：
- 去重键 (channel, kind, native_id) 全源唯一；同键再达：
  正文差异一律忽略，仅白名单状态字段 diff 更新并记 state_updated_at。
- created_at 只在首次入库时写定，此后不变。
- 物理清除（purge）按月文件整体移入 trash/，不在本层删除数据内容。
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from Kernel.AtomicWrite import atomic_replace, atomic_write_text  # noqa: F401  (re-export: 既有导入方)
from Kernel.Log import get_logger

from .FeedItem import FeedItem, validate
from .FeedLifecycle import (
    SCOPE_ACTIVE,
    SCOPE_ALL,
    SCOPES,
    classify,
    purge_due,
    rules_for_kind,
)

SCHEMA_VERSION = 1
_log = get_logger("plugin.feed", tool_id="feed")
_SAFE_NAME = re.compile(r"[^a-z0-9_]", re.IGNORECASE)
# "<channel>_<kind>_YYYY-MM.json"：锚定尾部月份，channel/kind 只含安全字符
_FILE_NAME = re.compile(r"^(?P<head>[a-z0-9_]+)_(?P<month>\d{4}-\d{2})\.json$", re.IGNORECASE)


def month_of(ts_ms: int) -> str:
    """毫秒时间戳 → 本地"YYYY-MM"。"""
    return time.strftime("%Y-%m", time.localtime(int(ts_ms) / 1000))


class FeedStore:
    """统一条目存档。线程安全，原子写，惰性按源加载。"""

    def __init__(self, feed_dir: Path, *, flush_interval: float = 0.0) -> None:
        self._dir = Path(feed_dir)
        self._lock = threading.Lock()
        # (channel, kind) -> {"months": {month: {key: item_dict}}, "index": {key: month}, "loaded": bool}
        self._sources: dict[tuple[str, str], dict] = {}
        # 写合并：高频 ingest 时每条消息都会触发一次，而单月文件是全量重写
        # （约 1 MB 时 17 ms/条）。内存态才是准的，落盘按 flush_interval 合并；
        # 0 表示每条立即落盘（测试与一次性工具用）。
        self._flush_interval = max(0.0, float(flush_interval or 0.0))
        self._pending: set[tuple[str, str, str]] = set()
        self._last_flush = 0.0

    # ── 内部：文件与缓存 ──────────────────────────────────────────
    def _prefix(self, channel: str, kind: str) -> str:
        safe = lambda s: _SAFE_NAME.sub("_", str(s or ""))  # noqa: E731
        return f"{safe(channel)}_{safe(kind)}_"

    def _source(self, channel: str, kind: str) -> dict:
        """调用方须已持 _lock。惰性扫描目录加载该源全部月份。"""
        ck = (channel, kind)
        st = self._sources.get(ck)
        if st is not None and st["loaded"]:
            return st
        if st is None:
            st = {"months": {}, "index": {}, "loaded": False}
            self._sources[ck] = st
        prefix = self._prefix(channel, kind)
        try:
            names = sorted(p.name for p in self._dir.iterdir() if p.name.startswith(prefix))
        except OSError:
            names = []
        for name in names:
            month = name[len(prefix):-len(".json")] if name.endswith(".json") else ""
            if not month:
                continue
            try:
                text = (self._dir / name).read_text(encoding="utf-8")
                if text.startswith("\ufeff"):
                    text = text[1:]
                payload = json.loads(text)
                items = payload.get("items") if isinstance(payload, dict) else None
                if not isinstance(items, list):
                    raise ValueError("items 不是列表")
            except Exception as exc:  # noqa: BLE001 - 坏档降级空，留痕
                _log.warning("feed_archive_corrupt", file=name, error=f"{type(exc).__name__}: {exc}")
                continue
            bucket = st["months"].setdefault(month, {})
            for raw in items:
                item = FeedItem.from_dict(raw if isinstance(raw, dict) else {})
                if not item.key[2] or item.key in st["index"]:
                    continue  # 键不完整或跨月重复：保留先见，忽略后到
                bucket[item.key[2]] = item.to_dict()
                st["index"][item.key[2]] = month
        st["loaded"] = True
        return st

    def _queue_month(self, channel: str, kind: str, month: str, bucket: dict) -> None:
        """调用方须已持 _lock。登记待落盘月份，按 flush_interval 合并写。"""
        self._pending.add((channel, kind, month))
        if self._flush_interval <= 0 or time.time() - self._last_flush >= self._flush_interval:
            self._flush_locked()

    def _flush_locked(self) -> None:
        """调用方须已持 _lock。把待写月份逐个落盘（一次 O(1) 次全量重写）。"""
        if not self._pending:
            return
        pending = sorted(self._pending)
        self._pending.clear()
        for channel, kind, month in pending:
            bucket = (self._sources.get((channel, kind)) or {}).get("months", {}).get(month)
            if bucket is not None:
                self._save_month(channel, kind, month, bucket)
        self._last_flush = time.time()

    def flush(self) -> None:
        """把内存里尚未落盘的条目写入月份文件。进程退出/维护检查前调用。"""
        with self._lock:
            self._flush_locked()

    def _save_month(self, channel: str, kind: str, month: str, bucket: dict) -> None:
        """调用方须已持 _lock。原子写单月文件。"""
        self._dir.mkdir(parents=True, exist_ok=True)
        path = self._dir / f"{self._prefix(channel, kind)}{month}.json"
        payload = {"version": SCHEMA_VERSION, "items": list(bucket.values())}
        atomic_write_text(path, json.dumps(payload, ensure_ascii=False, indent=1))

    # ── 写入 ──────────────────────────────────────────────────────
    def ingest(self, item: FeedItem, *, now_ms: int | None = None) -> str:
        """入库一条。返回 created | state_changed | ignored。非法条目抛 ValueError。"""
        errors = validate(item.to_dict())
        if errors:
            raise ValueError("; ".join(errors))
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        stored = item.to_dict()
        with self._lock:
            st = self._source(item.channel, item.kind)
            month = month_of(item.ts)
            old_month = st["index"].get(item.native_id)
            if old_month is None:
                if not stored["created_at"]:
                    stored["created_at"] = now
                bucket = st["months"].setdefault(month, {})
                bucket[item.native_id] = stored
                st["index"][item.native_id] = month
                self._queue_month(item.channel, item.kind, month, bucket)
                return "created"
            # 已存在：正文不可变，只比白名单状态
            old = st["months"][old_month][item.native_id]
            changed = {
                k: v for k, v in (stored["state"] or {}).items()
                if old.get("state", {}).get(k) != v
            }
            if not changed:
                return "ignored"
            old.setdefault("state", {}).update(changed)
            old["state_updated_at"] = now
            self._queue_month(item.channel, item.kind, old_month, st["months"][old_month])
            return "state_changed"

    # ── 读取 ──────────────────────────────────────────────────────
    def get(self, channel: str, kind: str, native_id: str) -> dict | None:
        with self._lock:
            st = self._source(channel, kind)
            month = st["index"].get(str(native_id or ""))
            if month is None:
                return None
            return dict(st["months"][month][str(native_id)])

    def query(
        self,
        *,
        channel: str | None = None,
        kind: str | None = None,
        chat_key: str | None = None,
        since_ms: int | None = None,
        until_ms: int | None = None,
        scope: str = SCOPE_ACTIVE,
        limit: int = 50,
        offset: int = 0,
        now_ms: int | None = None,
        rules_overrides: dict | None = None,
    ) -> list[dict]:
        """跨源跨月查询，按 ts 倒序。scope 由生命周期纯函数过滤（默认 active）。"""
        if scope not in SCOPES:
            scope = SCOPE_ALL if scope == "all" else SCOPE_ACTIVE
        now = int(now_ms if now_ms is not None else time.time() * 1000)
        with self._lock:
            keys = [ck for ck in self._known_sources(channel, kind)]
            rows: list[tuple[int, str, dict]] = []
            for ck in keys:
                st = dict(self._source(*ck))
                rules = rules_for_kind(ck[1], rules_overrides)
                for bucket in st["months"].values():
                    for item in bucket.values():
                        if chat_key and item.get("chat_key") != chat_key:
                            continue
                        ts = int(item.get("ts") or 0)
                        if since_ms is not None and ts < since_ms:
                            continue
                        if until_ms is not None and ts > until_ms:
                            continue
                        if scope != SCOPE_ALL:
                            row = FeedItem.from_dict(item)
                            if classify(row, now, rules) != scope:
                                continue
                        rows.append((ts, str(item.get("native_id") or ""), item))
        rows.sort(key=lambda r: (r[0], r[1]), reverse=True)
        start = max(0, int(offset or 0))
        end = start + max(1, int(limit or 1))
        return [dict(r[2]) for r in rows[start:end]]

    def _known_sources(self, channel: str | None, kind: str | None) -> list[tuple[str, str]]:
        """调用方须已持 _lock。目录里出现过的源键（含未加载的）。

        文件名形状 "<channel>_<kind>_YYYY-MM.json"（channel/kind 已被安全化，
        只含字母数字下划线）；用尾部月份正则定位，再从头里拆出 channel 与 kind。
        """
        found: set[tuple[str, str]] = set(self._sources.keys())
        try:
            names = list(self._dir.iterdir())
        except OSError:
            names = []
        for p in names:
            match = _FILE_NAME.match(p.name)
            if match is None:
                continue
            ch, _, kd = match.group("head").rpartition("_")
            if ch and kd:
                found.add((ch, kd))
        result = sorted(found)
        if channel:
            result = [ck for ck in result if ck[0] == channel]
        if kind:
            result = [ck for ck in result if ck[1] == kind]
        return result

    def counts(self) -> dict[str, int]:
        """每源条目总数（不分 scope），供数据源面板显示。"""
        with self._lock:
            out: dict[str, int] = {}
            for ck in self._known_sources(None, None):
                st = self._source(*ck)
                out[f"{ck[0]}:{ck[1]}"] = len(st["index"])
            return out

    def months(self, channel: str, kind: str) -> list[str]:
        with self._lock:
            return sorted(self._source(channel, kind)["months"].keys())

    # ── 物理清除 ──────────────────────────────────────────────────
    def purge(self, *, retention_months: int, now_ms: int, trash_dir: Path) -> list[str]:
        """把超出保留期的月份文件整体移入 trash/（不删除内容）。返回被移动的文件名。

        retention_months <= 0（默认）时不动任何文件。调用方负责为每个移动的
        文件写 data_purged 事件留痕。
        """
        if retention_months is None or retention_months <= 0:
            return []
        moved: list[str] = []
        with self._lock:
            self._flush_locked()
            sources = [ck for ck in self._known_sources(None, None)]
            for ck in sources:
                st = self._source(*ck)
                due = purge_due(list(st["months"].keys()), int(now_ms), int(retention_months))
                for month in due:
                    bucket = st["months"].pop(month)
                    for key in bucket:
                        st["index"].pop(key, None)
                    filename = f"{self._prefix(*ck)}{month}.json"
                    src = self._dir / filename
                    if src.exists():
                        Path(trash_dir).mkdir(parents=True, exist_ok=True)
                        atomic_replace(src, Path(trash_dir) / filename)
                        moved.append(filename)
        return moved
