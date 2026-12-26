"""SQLite 归档的只读入口：公告列表与课表缓存。

能力层读库只走这里，且一律只读打开（``?mode=ro``）：

- 只读连接不会创建库文件、不会升级结构、不会持有写锁；
- 库不存在或结构未就绪时返回空结果，由能力层决定怎么表达「没有数据」，
  不把 ``sqlite3`` 异常抛给工具。

表结构见 ``Docs/Design/模块划分.md`` 第 5.1 节；写入方是 ``LegacyImport``
与后续的刷新任务，本模块只读。
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from Kernel import Paths
from Kernel.Log import get_logger

_log = get_logger("capabilities.data.archive")

_NEWS_COLUMNS = (
    "id, channel, title, url, published_at, department, summary, status,"
    " content_text, attachments, images, pdf_url"
)


def _parse_list(raw: object) -> list:
    if isinstance(raw, list):
        return raw
    try:
        value = json.loads(str(raw or "[]"))
    except ValueError:
        return []
    return value if isinstance(value, list) else []


class Archive:
    """``data/pzhutools.db`` 的只读视图。"""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self._path = Path(db_path) if db_path is not None else Paths.db_path()

    @property
    def db_path(self) -> Path:
        return self._path

    def news(self, channel: str | None = None, limit: int = 50) -> list[dict]:
        """按发布时间倒序取公告；``channel`` 为空表示全部频道。"""
        limit = max(0, int(limit))
        if limit == 0:
            return []
        sql = (
            f"SELECT {_NEWS_COLUMNS} FROM news "
            "WHERE (:channel IS NULL OR channel = :channel) "
            "ORDER BY COALESCE(published_at, '') DESC, id DESC LIMIT :limit"
        )
        rows = self._rows(sql, {"channel": channel, "limit": limit})
        for row in rows:
            row["content_text"] = str(row.get("content_text") or "")
            row["attachments"] = [
                item for item in _parse_list(row.get("attachments"))
                if isinstance(item, dict)
            ]
            row["images"] = [
                str(item) for item in _parse_list(row.get("images")) if item
            ]
            row["pdf_url"] = str(row.get("pdf_url") or "")
        return rows

    def schedule(self) -> dict | None:
        """最近一次课表缓存。

        返回 ``{"source", "semester", "week1_monday", "updated_at", "payload"}``；
        ``payload`` 是缓存文档原文（智行是事件行，教务是按周展开的行）。
        没有可用缓存时返回 ``None``。
        """
        rows = self._rows(
            "SELECT id, source, semester, week1_monday, payload, updated_at "
            "FROM schedule_cache ORDER BY updated_at DESC",
            {},
        )
        for row in rows:
            try:
                payload = json.loads(str(row.get("payload") or ""))
            except ValueError:
                continue
            if not isinstance(payload, dict):
                continue
            return {
                "source": str(row.get("source") or ""),
                "semester": str(row.get("semester") or ""),
                "week1_monday": str(row.get("week1_monday") or ""),
                "updated_at": str(row.get("updated_at") or ""),
                "payload": payload,
            }
        return None

    # ── 连接 ──────────────────────────────────────────────────────
    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection | None]:
        if not self._path.is_file():
            yield None
            return
        uri = self._path.resolve().as_uri() + "?mode=ro"
        try:
            conn = sqlite3.connect(uri, uri=True)
        except sqlite3.Error as exc:
            _log.warning("archive_open_failed", path=str(self._path), error=str(exc))
            yield None
            return
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def _rows(self, sql: str, params: dict) -> list[dict]:
        with self._connect() as conn:
            if conn is None:
                return []
            try:
                return [dict(row) for row in conn.execute(sql, params).fetchall()]
            except sqlite3.Error as exc:
                _log.warning("archive_query_failed", path=str(self._path), error=str(exc))
                return []


__all__ = ["Archive"]
