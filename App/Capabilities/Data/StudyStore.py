"""学习统计快照的 SQLite 读写。

快照只存摘要（``StudySummary`` 的 JSON），不存签到与任务点明细；明细在
打开课程时实时拉取。写入方只有每日后台扫描与详情页回写，读取方是
``Data.study_overview()``。

读连接与 ``Archive`` 一样用 ``?mode=ro``：库不存在或表未建时返回空，
不创建文件、不把 ``sqlite3`` 异常抛给上层。
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from Kernel import Paths, Sqlite
from Kernel.Clock import now_iso
from Kernel.Log import get_logger

_log = get_logger("capabilities.data.study")


class StudyStore:
    """``study_snapshot`` 表的读写门面。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path is not None else Paths.db_path()

    @property
    def db_path(self) -> Path:
        return self._path

    def load(self) -> tuple[str | None, list[dict]]:
        """返回 ``(最新扫描时间, 摘要列表)``；没有快照时是 ``(None, [])``。"""
        with self._read_connection() as conn:
            if conn is None:
                return None, []
            try:
                rows = conn.execute(
                    "SELECT payload, scanned_at FROM study_snapshot"
                    " ORDER BY name, course_id"
                ).fetchall()
            except sqlite3.Error as exc:
                _log.warning("study_snapshot_query_failed", error=str(exc))
                return None, []
        items: list[dict] = []
        latest = ""
        for row in rows:
            try:
                payload = json.loads(str(row["payload"] or ""))
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            items.append(payload)
            latest = max(latest, str(row["scanned_at"] or ""))
        return (latest or None), items

    def replace(self, rows: list[dict], *, scanned_at: str | None = None) -> int:
        """整体替换快照；``rows`` 为空时保持原样，避免一次失败扫描清空历史。"""
        if not rows:
            return 0
        stamp = scanned_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute("DELETE FROM study_snapshot")
                for row in rows:
                    self._insert(conn, row, stamp)
        finally:
            conn.close()
        return len(rows)

    def upsert(self, row: dict, *, scanned_at: str | None = None) -> None:
        """写入或更新单门课的摘要（详情页回写）。"""
        stamp = scanned_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                self._insert(conn, row, stamp)
        finally:
            conn.close()

    @staticmethod
    def _insert(conn: sqlite3.Connection, row: dict, stamp: str) -> None:
        payload = dict(row)
        payload["scanned_at"] = str(payload.get("scanned_at") or stamp)
        conn.execute(
            "INSERT INTO study_snapshot (course_id, class_id, name, payload, scanned_at)"
            " VALUES (?, ?, ?, ?, ?)"
            " ON CONFLICT(course_id) DO UPDATE SET"
            " class_id=excluded.class_id, name=excluded.name,"
            " payload=excluded.payload, scanned_at=excluded.scanned_at",
            (
                str(row.get("course_id") or ""),
                str(row.get("class_id") or ""),
                str(row.get("name") or ""),
                json.dumps(payload, ensure_ascii=False),
                payload["scanned_at"],
            ),
        )

    @contextmanager
    def _read_connection(self) -> Iterator[sqlite3.Connection | None]:
        if not self._path.is_file():
            yield None
            return
        uri = self._path.resolve().as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
        except sqlite3.Error as exc:
            _log.warning("study_snapshot_open_failed", error=str(exc))
            yield None
            return
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()


__all__ = ["StudyStore"]
