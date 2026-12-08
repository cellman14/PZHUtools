"""``ctx.notify``：工具向用户发一条通知。

P1 没有桌面/推送通道，先把「发过什么」落到 ``audit_log``：``target`` 存标题
（上限 80 字），``detail`` 只存级别与正文长度——**正文不落盘**。每小时每个
工具最多 10 条，用同一张表按时间窗计数，重启后仍然有效。

发送本身是尽力而为：审计写失败只记日志，不让工具因为宿主磁盘问题崩溃。
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta
from pathlib import Path

from Capabilities.Errors import RateLimited
from Kernel import Clock, Paths, Sqlite
from Kernel.Log import get_logger

NOTIFY_HOURLY_LIMIT = 10
TITLE_LIMIT = 80
BODY_LIMIT = 500
LEVELS = frozenset({"info", "success", "warning", "error"})

_log = get_logger("capabilities.notify")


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
            self._record(now, title.strip(), level, len(body))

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

    def _record(self, now: datetime, title: str, level: str, body_length: int) -> None:
        detail = {"level": level, "body_length": body_length}
        conn = None
        try:
            conn = Sqlite.connect(self._db_path)
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at) "
                    "VALUES (?, 'notify', ?, ?, ?)",
                    (
                        self._tool_id,
                        title[:TITLE_LIMIT],
                        json.dumps(detail, ensure_ascii=False),
                        (now - timedelta(seconds=0)).isoformat(timespec="seconds"),
                    ),
                )
        except (sqlite3.Error, OSError) as exc:
            _log.warning(
                "notify_record_failed",
                tool_id=self._tool_id,
                error_type=type(exc).__name__,
            )
        finally:
            if conn is not None:
                conn.close()


__all__ = [
    "BODY_LIMIT",
    "LEVELS",
    "NOTIFY_HOURLY_LIMIT",
    "Notify",
    "TITLE_LIMIT",
]
