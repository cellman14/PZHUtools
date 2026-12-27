"""``data_snapshot`` 表的只读入口。

一行一个数据集（``todos:open`` / ``todos:all`` / ``messages`` / ``courses`` /
``exams:<学期>`` / ``grades`` / ``news``），``payload`` 是完整 JSON，``fetched_at`` 是最后
一次成功刷新时间。写入方是 ``RefreshStore``，读取方是 ``Data`` 与
``RefreshWorker``（判断快照是否新鲜）。

与 ``Archive`` 一样只读打开：库不存在或结构未就绪时返回空，不创建文件。
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from Kernel import Paths
from Kernel.Log import get_logger

_log = get_logger("capabilities.data.snapshot")


class SnapshotStore:
    """``data_snapshot`` 的只读视图。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path is not None else Paths.db_path()

    @property
    def db_path(self) -> Path:
        return self._path

    def load(self, key: str) -> tuple[str | None, object | None]:
        """返回 ``(fetched_at, payload)``；没有快照或 JSON 损坏时 payload 为 ``None``。"""
        with self._read_connection() as conn:
            if conn is None:
                return None, None
            try:
                row = conn.execute(
                    "SELECT payload, fetched_at FROM data_snapshot WHERE key = ?",
                    (str(key),),
                ).fetchone()
            except sqlite3.Error as exc:
                _log.warning("snapshot_query_failed", key=str(key), error=str(exc))
                return None, None
        if row is None:
            return None, None
        try:
            payload = json.loads(str(row["payload"] or ""))
        except ValueError:
            _log.warning("snapshot_payload_bad", key=str(key))
            payload = None
        return str(row["fetched_at"] or ""), payload

    def fetched_at(self, key: str) -> str | None:
        """只取最后成功刷新时间，读不到返回 ``None``。"""
        stamp, _ = self.load(key)
        return stamp or None

    @contextmanager
    def _read_connection(self) -> Iterator[sqlite3.Connection | None]:
        if not self._path.is_file():
            yield None
            return
        uri = self._path.resolve().as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
        except sqlite3.Error as exc:
            _log.warning("snapshot_open_failed", error=str(exc))
            yield None
            return
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()


__all__ = ["SnapshotStore"]
