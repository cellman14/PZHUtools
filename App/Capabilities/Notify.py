"""``ctx.notify``：工具向用户发一条通知。

P1 没有桌面/推送通道，先把「发过什么」落到 ``audit_log``：``target`` 存标题
（上限 80 字），``detail`` 只存级别与正文长度——**正文不落盘**。每小时每个
工具最多 10 条，用同一张表按时间窗计数，重启后仍然有效。

发送本身是尽力而为：审计写失败只记日志，不让工具因为宿主磁盘问题崩溃。
正文只保留在当前进程内存里，供本机通知中心（``GET /api/notifications``）
即时展示；进程重启后只能看到标题与元数据。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from Capabilities.Errors import RateLimited
from Kernel import Clock, Paths, Sqlite
from Kernel.Log import get_logger

NOTIFY_HOURLY_LIMIT = 10
TITLE_LIMIT = 80
BODY_LIMIT = 500
LEVELS = frozenset({"info", "success", "warning", "error"})
_BODY_CACHE_LIMIT = 200

_log = get_logger("capabilities.notify")
_BODIES: dict[tuple[str, int], str] = {}
_BODIES_LOCK = threading.Lock()


def _db_key(db_path: str | Path) -> str:
    try:
        return str(Path(db_path).resolve())
    except OSError:
        return str(db_path)


def _remember_body(db_key: str, notification_id: int, body: str) -> None:
    with _BODIES_LOCK:
        _BODIES[(db_key, notification_id)] = body
        while len(_BODIES) > _BODY_CACHE_LIMIT:
            oldest = next(iter(_BODIES))
            _BODIES.pop(oldest, None)


def _body_for(db_key: str, notification_id: int) -> str:
    with _BODIES_LOCK:
        return _BODIES.get((db_key, notification_id), "")


def list_notifications(
    db_path: str | Path | None = None,
    *,
    limit: int = 20,
) -> list[dict]:
    """返回最近的工具通知，新的在前。

    标题、级别与时间来自 ``audit_log`` 的 ``notify`` 记录；正文只在当前进程
    内存中保留，不落盘，重启后为空字符串。数据库不存在或读取失败时返回空表。
    """
    path = Path(db_path) if db_path is not None else Paths.db_path()
    count = max(1, min(int(limit), 100))
    if not path.is_file():
        return []
    key = _db_key(path)
    conn = None
    try:
        conn = sqlite3.connect(str(path), timeout=5.0)
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT id, tool_id, target, detail, created_at FROM audit_log "
            "WHERE action = 'notify' ORDER BY id DESC LIMIT ?",
            (count,),
        ).fetchall()
    except sqlite3.Error:
        return []
    finally:
        if conn is not None:
            conn.close()
    items: list[dict] = []
    for row in rows:
        try:
            detail = json.loads(row["detail"] or "{}")
        except (TypeError, ValueError):
            detail = {}
        if not isinstance(detail, dict):
            detail = {}
        level = detail.get("level")
        if level not in LEVELS:
            level = "info"
        try:
            body_length = max(0, int(detail.get("body_length") or 0))
        except (TypeError, ValueError):
            body_length = 0
        notification_id = int(row["id"])
        items.append({
            "id": notification_id,
            "tool_id": row["tool_id"],
            "title": str(row["target"] or ""),
            "body": _body_for(key, notification_id),
            "level": level,
            "body_length": body_length,
            "created_at": row["created_at"],
        })
    return items


class Notify:
    """``ctx.notify`` 的实现；一个工具一个实例。"""

    def __init__(
        self,
        tool_id: str,
        *,
        db_path: str | Path | None = None,
        now_fn=None,
    ) -> None:
        if not tool_id:
            raise ValueError("tool_id 必须是非空字符串")
        self._tool_id = tool_id
        self._db_path = Path(db_path) if db_path is not None else Paths.db_path()
        self._now_fn = now_fn or Clock.now
        self._lock = threading.Lock()

    def send(self, title: str, body: str = "", *, level: str = "info") -> None:
        """发一条通知；级别为 ``info`` / ``success`` / ``warning`` / ``error``。

        标题最长 80 字、正文最长 500 字；超过每小时 10 条抛 ``RateLimited``。
        """
        if not isinstance(title, str) or not title.strip():
            raise ValueError("通知标题必须是非空字符串")
        if not isinstance(body, str):
            raise ValueError("通知正文必须是字符串")
        if level not in LEVELS:
            raise ValueError(f"通知级别非法：{level!r}")
        if len(title) > TITLE_LIMIT:
            raise ValueError(f"通知标题不能超过 {TITLE_LIMIT} 字")
        if len(body) > BODY_LIMIT:
            raise ValueError(f"通知正文不能超过 {BODY_LIMIT} 字")
        now = self._now_fn()
        window_start = now.replace(minute=0, second=0, microsecond=0)
        with self._lock:
            sent = self._count_since(window_start)
            if sent >= NOTIFY_HOURLY_LIMIT:
                raise RateLimited(
                    f"工具 {self._tool_id} 每小时最多发送 {NOTIFY_HOURLY_LIMIT} 条通知"
                )
            notification_id = self._record(now, title.strip(), level, len(body))
            if notification_id is not None:
                _remember_body(_db_key(self._db_path), notification_id, body)

    # ── 内部 ─────────────────────────────────────────────────────
    def _count_since(self, start: datetime) -> int:
        conn = None
        try:
            conn = Sqlite.connect(self._db_path)
            row = conn.execute(
                "SELECT COUNT(*) FROM audit_log "
                "WHERE tool_id = ? AND action = 'notify' AND created_at >= ?",
                (self._tool_id, start.isoformat(timespec="seconds")),
            ).fetchone()
            return int(row[0]) if row else 0
        except (sqlite3.Error, OSError) as exc:
            _log.warning(
                "notify_count_failed",
                tool_id=self._tool_id,
                error_type=type(exc).__name__,
            )
            return 0
        finally:
            if conn is not None:
                conn.close()

    def _record(
        self, now: datetime, title: str, level: str, body_length: int
    ) -> int | None:
        detail = {"level": level, "body_length": body_length}
        conn = None
        try:
            conn = Sqlite.connect(self._db_path)
            with Sqlite.transaction(conn):
                cursor = conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at) "
                    "VALUES (?, 'notify', ?, ?, ?)",
                    (
                        self._tool_id,
                        title[:TITLE_LIMIT],
                        json.dumps(detail, ensure_ascii=False),
                        now.isoformat(timespec="seconds"),
                    ),
                )
                return int(cursor.lastrowid) if cursor.lastrowid is not None else None
        except (sqlite3.Error, OSError) as exc:
            _log.warning(
                "notify_record_failed",
                tool_id=self._tool_id,
                error_type=type(exc).__name__,
            )
            return None
        finally:
            if conn is not None:
                conn.close()


__all__ = [
    "BODY_LIMIT",
    "LEVELS",
    "NOTIFY_HOURLY_LIMIT",
    "Notify",
    "TITLE_LIMIT",
    "list_notifications",
]
