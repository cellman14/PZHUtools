"""刷新任务的写库门面：数据集快照、课表缓存与公告归档。

写入方只有 ``RefreshWorker``（以及测试夹具）；读取方是 ``SnapshotStore`` /
``Archive``。所有写入都走 ``Kernel.Sqlite`` 的事务，失败整体回滚，调用方
（后台任务）决定是否重试。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from Kernel import Paths, Sqlite
from Kernel.Clock import now_iso


class RefreshStore:
    """``data_snapshot`` / ``schedule_cache`` / ``news`` 的写入口。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path is not None else Paths.db_path()

    @property
    def db_path(self) -> Path:
        return self._path

    def save_snapshot(self, key: str, payload: object, *, fetched_at: str | None = None) -> None:
        """整体覆盖一个数据集快照。"""
        stamp = fetched_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO data_snapshot (key, payload, fetched_at) VALUES (?, ?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET"
                    " payload=excluded.payload, fetched_at=excluded.fetched_at",
                    (str(key), json.dumps(payload, ensure_ascii=False), stamp),
                )
        finally:
            conn.close()

    def save_schedule(
        self,
        overview: dict,
        *,
        source: str = "zx",
        fetched_at: str | None = None,
    ) -> str:
        """写入一份课表缓存，返回行 ID（``<source>:<学期>``）。"""
        stamp = fetched_at or now_iso()
        semester = str(overview.get("semester") or "").strip()
        week1_monday = str(overview.get("week1_monday") or "").strip()
        row_id = f"{source}:{semester or 'current'}"
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO schedule_cache"
                    " (id, source, semester, week1_monday, payload, updated_at)"
                    " VALUES (?, ?, ?, ?, ?, ?)"
                    " ON CONFLICT(id) DO UPDATE SET"
                    " source=excluded.source, semester=excluded.semester,"
                    " week1_monday=excluded.week1_monday,"
                    " payload=excluded.payload, updated_at=excluded.updated_at",
                    (
                        row_id,
                        source,
                        semester,
                        week1_monday,
                        json.dumps(overview, ensure_ascii=False),
                        stamp,
                    ),
                )
        finally:
            conn.close()
        return row_id

    def news_ids(self, channel: str) -> set[str]:
        """某频道已归档的 ``native_id``，供增量抓取跳过旧条目。"""
        conn = Sqlite.connect(self._path)
        try:
            rows = conn.execute(
                "SELECT native_id FROM news WHERE channel = ?", (str(channel),)
            ).fetchall()
        except sqlite3.Error:
            return set()
        finally:
            conn.close()
        return {str(row[0]) for row in rows}

    def upsert_news(self, rows: list[dict], *, fetched_at: str | None = None) -> int:
        """写入公告列表字段；同一 ``native_id`` 覆盖更新，返回写入条数。"""
        if not rows:
            return 0
        stamp = fetched_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                for row in rows:
                    channel = str(row.get("channel") or "")
                    native_id = str(row.get("native_id") or "")
                    if not channel or not native_id:
                        continue
                    conn.execute(
                        "INSERT INTO news"
                        " (id, channel, native_id, title, url, published_at,"
                        " department, status, summary, fetched_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                        " ON CONFLICT(id) DO UPDATE SET"
                        " title=excluded.title, url=excluded.url,"
                        " published_at=excluded.published_at,"
                        " department=excluded.department, status=excluded.status,"
                        " summary=excluded.summary, fetched_at=excluded.fetched_at",
                        (
                            f"{channel}:{native_id}",
                            channel,
                            native_id,
                            str(row.get("title") or ""),
                            str(row.get("url") or ""),
                            str(row.get("published_at") or ""),
                            str(row.get("department") or ""),
                            str(row.get("status") or "list"),
                            str(row.get("summary") or ""),
                            stamp,
                        ),
                    )
        finally:
            conn.close()
        return len(rows)


__all__ = ["RefreshStore"]
