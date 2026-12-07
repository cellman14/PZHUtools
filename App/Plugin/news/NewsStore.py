"""NewsStore：校园公告/要闻的按频道 JSON 归档。

- 每频道一个文件：``<storage>/<channel>.json``，原子写；
- 去重键 native_id；重抓按抓取完整度等级合并，partial 不回退已有正文；
- 每频道最多保留 MAX_ITEMS 条，按发布时间倒序截断；
- last_attempt / last_error 记录最近一次刷新尝试，供连接管理页展示。
"""
from __future__ import annotations

import json
import threading
from datetime import datetime
from pathlib import Path

from Kernel.utils.AtomicWrite import atomic_write_text

SCHEMA_VERSION = 1
MAX_ITEMS = 600

# 与抓取完整度等级一致：partial/list_only 0，empty/attachment_only 1，pdf_only 2，ok 3。
_STATUS_RANK = {
    "partial": 0,
    "list_only": 0,
    "empty": 1,
    "attachment_only": 1,
    "pdf_only": 2,
    "ok": 3,
}


def _rank(value: object) -> int:
    return _STATUS_RANK.get(str(value or ""), 0)


def _sort_key(item: dict) -> tuple:
    try:
        ts = int(item.get("published_ts") or 0)
    except (TypeError, ValueError):
        ts = 0
    return (ts, str(item.get("native_id") or ""))


def _read_payload(path: Path) -> dict | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


class NewsStore:
    def __init__(self, directory: str | Path) -> None:
        self._dir = Path(directory)
        self._lock = threading.RLock()

    def _path(self, channel: str) -> Path:
        return self._dir / f"{channel}.json"

    def load(self, channel: str) -> dict:
        payload = _read_payload(self._path(channel))
        if payload is None:
            payload = {}
        items = payload.get("items")
        return {
            "schema_version": SCHEMA_VERSION,
            "channel": channel,
            "label": str(payload.get("label") or ""),
            "site": str(payload.get("site") or ""),
            "updated_at": str(payload.get("updated_at") or ""),
            "last_attempt": str(payload.get("last_attempt") or ""),
            "last_error": str(payload.get("last_error") or ""),
            "items": [row for row in items if isinstance(row, dict)] if isinstance(items, list) else [],
        }

    def items(self, channel: str, limit: int | None = None) -> list[dict]:
        rows = self.load(channel)["items"]
        rows.sort(key=_sort_key, reverse=True)
        return rows if limit is None else rows[: max(0, int(limit))]

    def known_ids(self, channel: str, *, exclude_partial: bool = False) -> set[str]:
        """已归档的 native_id 集合；exclude_partial=True 时 partial 条目留给下次重试。"""
        ids: set[str] = set()
        for row in self.load(channel)["items"]:
            native_id = str(row.get("native_id") or "")
            if not native_id:
                continue
            if exclude_partial and _rank(row.get("status")) <= 0:
                continue
            ids.add(native_id)
        return ids

    def upsert(
        self,
        channel: str,
        *,
        label: str,
        site: str,
        incoming: list[dict],
        attempted_at: str,
        error: str = "",
    ) -> dict:
        """合并一次抓取结果，返回 {added, updated, total, skipped}。"""
        with self._lock:
            payload = self.load(channel)
            existing = {
                str(row.get("native_id") or ""): row
                for row in payload["items"]
                if row.get("native_id")
            }
            added = 0
            updated = 0
            for row in incoming:
                native_id = str(row.get("native_id") or "")
                if not native_id:
                    continue
                old = existing.get(native_id)
                if old is None:
                    row.setdefault("first_seen", attempted_at)
                    existing[native_id] = row
                    added += 1
                    continue
                if _rank(row.get("status")) >= _rank(old.get("status")):
                    merged = {**old, **row}
                    merged["first_seen"] = old.get("first_seen") or attempted_at
                    existing[native_id] = merged
                    updated += 1
                # 新的完整度更低：保留旧条目（partial 不回退已有正文）
            rows = sorted(existing.values(), key=_sort_key, reverse=True)[:MAX_ITEMS]
            payload.update(
                {
                    "schema_version": SCHEMA_VERSION,
                    "channel": channel,
                    "label": label or payload.get("label") or "",
                    "site": site or payload.get("site") or "",
                    "updated_at": attempted_at if incoming else payload.get("updated_at") or "",
                    "last_attempt": attempted_at,
                    "last_error": error or "",
                    "items": rows,
                }
            )
            self._save(channel, payload)
            return {"added": added, "updated": updated, "total": len(rows)}

    def record_error(
        self,
        channel: str,
        *,
        label: str,
        site: str,
        attempted_at: str,
        error: str,
    ) -> None:
        with self._lock:
            payload = self.load(channel)
            payload.update(
                {
                    "schema_version": SCHEMA_VERSION,
                    "channel": channel,
                    "label": label or payload.get("label") or "",
                    "site": site or payload.get("site") or "",
                    "last_attempt": attempted_at,
                    "last_error": error,
                }
            )
            self._save(channel, payload)

    def status(self) -> list[dict]:
        with self._lock:
            if not self._dir.is_dir():
                return []
            rows: list[dict] = []
            for path in sorted(self._dir.glob("*.json")):
                payload = _read_payload(path)
                if payload is None:
                    continue
                items = payload.get("items")
                rows.append(
                    {
                        "channel": str(payload.get("channel") or path.stem),
                        "label": str(payload.get("label") or ""),
                        "site": str(payload.get("site") or ""),
                        "items": len(items) if isinstance(items, list) else 0,
                        "updated_at": str(payload.get("updated_at") or ""),
                        "last_attempt": str(payload.get("last_attempt") or ""),
                        "last_error": str(payload.get("last_error") or ""),
                    }
                )
            return rows

    def _save(self, channel: str, payload: dict) -> None:
        atomic_write_text(
            self._path(channel),
            json.dumps(payload, ensure_ascii=False, indent=2),
        )


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
