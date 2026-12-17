"""学习统计相关的 SQLite 读写。

除课程摘要快照外，还保存宿主内部状态：已选课程、全量扫描的候选课程、
签到与任务点缓存，以及选课确认等元数据。工具只能经 ``Data`` 读摘要与
详情缓存，选课与扫描状态只供 Shell 使用。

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

    def tracked(self) -> list[dict]:
        """返回已确认跟踪的课程；按加入时间升序。"""
        with self._read_connection() as conn:
            if conn is None:
                return []
            try:
                rows = conn.execute(
                    "SELECT course_id, class_id, name, added_at FROM study_tracked"
                    " ORDER BY added_at, course_id"
                ).fetchall()
            except sqlite3.Error as exc:
                _log.warning("study_tracked_query_failed", error=str(exc))
                return []
        return [dict(row) for row in rows]

    def set_tracked(self, rows: list[dict]) -> int:
        """整体替换已跟踪课程；空列表表示清空选择。"""
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute("DELETE FROM study_tracked")
                for row in rows:
                    conn.execute(
                        "INSERT INTO study_tracked"
                        " (course_id, class_id, name, added_at) VALUES (?, ?, ?, ?)",
                        (
                            str(row.get("course_id") or ""),
                            str(row.get("class_id") or ""),
                            str(row.get("name") or ""),
                            str(row.get("added_at") or now_iso()),
                        ),
                    )
        finally:
            conn.close()
        return len(rows)

    def candidates(self) -> list[dict]:
        """返回最近一次全量扫描看到的课程（含已结课）。"""
        with self._read_connection() as conn:
            if conn is None:
                return []
            try:
                rows = conn.execute(
                    "SELECT course_id, class_id, name, teacher, ended, scanned_at"
                    " FROM study_courses ORDER BY name, course_id"
                ).fetchall()
            except sqlite3.Error as exc:
                _log.warning("study_courses_query_failed", error=str(exc))
                return []
        return [dict(row) for row in rows]

    def save_candidates(self, rows: list[dict], *, scanned_at: str | None = None) -> int:
        """整体替换候选课程列表；``rows`` 为空时保留旧列表。"""
        if not rows:
            return 0
        stamp = scanned_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute("DELETE FROM study_courses")
                for row in rows:
                    conn.execute(
                        "INSERT INTO study_courses"
                        " (course_id, class_id, name, teacher, ended, scanned_at)"
                        " VALUES (?, ?, ?, ?, ?, ?)",
                        (
                            str(row.get("course_id") or ""),
                            str(row.get("class_id") or ""),
                            str(row.get("name") or ""),
                            str(row.get("teacher") or ""),
                            1 if row.get("ended") else 0,
                            stamp,
                        ),
                    )
        finally:
            conn.close()
        return len(rows)

    def detail(self, course_id: str) -> dict | None:
        """返回一门课的签到/任务点缓存；没有缓存返回 ``None``。"""
        with self._read_connection() as conn:
            if conn is None:
                return None
            try:
                row = conn.execute(
                    "SELECT sign_records, task_points, fetched_at FROM study_detail_cache"
                    " WHERE course_id = ?",
                    (str(course_id or ""),),
                ).fetchone()
            except sqlite3.Error as exc:
                _log.warning("study_detail_cache_query_failed", error=str(exc))
                return None
        if row is None:
            return None
        out: dict = {"fetched_at": str(row["fetched_at"] or "")}
        for key in ("sign_records", "task_points"):
            try:
                parsed = json.loads(str(row[key] or "[]"))
            except ValueError:
                parsed = []
            out[key] = parsed if isinstance(parsed, list) else []
        return out

    def save_detail(
        self,
        course_id: str,
        sign_records: list[dict],
        task_points: list[dict],
        *,
        fetched_at: str | None = None,
    ) -> None:
        """写入或更新单门课的签到/任务点缓存。"""
        stamp = fetched_at or now_iso()
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO study_detail_cache"
                    " (course_id, sign_records, task_points, fetched_at)"
                    " VALUES (?, ?, ?, ?)"
                    " ON CONFLICT(course_id) DO UPDATE SET"
                    " sign_records=excluded.sign_records,"
                    " task_points=excluded.task_points,"
                    " fetched_at=excluded.fetched_at",
                    (
                        str(course_id or ""),
                        json.dumps(sign_records, ensure_ascii=False),
                        json.dumps(task_points, ensure_ascii=False),
                        stamp,
                    ),
                )
        finally:
            conn.close()

    def meta(self, key: str, default: str | None = None) -> str | None:
        """读取一个宿主状态值；不存在时返回 ``default``。"""
        with self._read_connection() as conn:
            if conn is None:
                return default
            try:
                row = conn.execute(
                    "SELECT value FROM study_meta WHERE key = ?", (str(key),)
                ).fetchone()
            except sqlite3.Error as exc:
                _log.warning("study_meta_query_failed", error=str(exc))
                return default
        return None if row is None else str(row["value"])

    def set_meta(self, key: str, value: str) -> None:
        """写入一个宿主状态值。"""
        conn = Sqlite.connect(self._path)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO study_meta (key, value) VALUES (?, ?)"
                    " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                    (str(key), str(value)),
                )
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
