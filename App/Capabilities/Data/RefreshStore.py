"""刷新任务的写库门面：数据集快照、课表缓存与公告归档。

写入方只有 ``RefreshWorker``（以及测试夹具）；读取方是 ``SnapshotStore`` /
``Archive``。所有写入都走 ``Kernel.Sqlite`` 的事务，失败整体回滚，调用方
（后台任务）决定是否重试。
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import STATUS_RANK
from Kernel import Paths, Sqlite
from Kernel.Clock import now_iso


def _status_rank(status: object) -> int:
    return int(STATUS_RANK.get(str(status or ""), 0))


def _json_list(value: object) -> str:
    """附件/图片列统一存 JSON 数组文本。"""
    if isinstance(value, str):
        return value if value.strip() else "[]"
    if not isinstance(value, (list, tuple)):
        return "[]"
    try:
        return json.dumps(list(value), ensure_ascii=False)
    except TypeError:
        return "[]"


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

    def news_row(self, news_id: str) -> dict | None:
        """按主键读取单条公告，供按需补抓详情；不存在返回 ``None``。"""
        conn = Sqlite.connect(self._path)
        conn.row_factory = sqlite3.Row
        try:
            row = conn.execute(
                "SELECT * FROM news WHERE id = ?", (str(news_id),)
            ).fetchone()
            return dict(row) if row is not None else None
        except sqlite3.Error:
            return None
        finally:
            conn.close()

    def news_pending_details(self, channel: str) -> set[str]:
        """某频道需要补抓详情的 ``native_id``。

        包括从未抓过详情的列表条目（``list``）、详情失败待重试的 ``partial``，
        以及旧数据里只有状态没有正文的条目；已确认 ``empty`` 或已抓到
        正文/附件/PDF 的条目不再重试。
        """
        conn = Sqlite.connect(self._path)
        try:
            rows = conn.execute(
                "SELECT native_id, status, content_text, pdf_url, attachments"
                " FROM news WHERE channel = ?",
                (str(channel),),
            ).fetchall()
        except sqlite3.Error:
            return set()
        finally:
            conn.close()
        pending: set[str] = set()
        for row in rows:
            native_id = str(row["native_id"] or "").strip()
            if not native_id:
                continue
            status = str(row["status"] or "").strip()
            if status in ("", "list", "list_only", "partial"):
                pending.add(native_id)
            elif status == "ok" and not str(row["content_text"] or "").strip():
                pending.add(native_id)
            elif status == "pdf_only" and not str(row["pdf_url"] or "").strip():
                pending.add(native_id)
            elif status == "attachment_only" and str(row["attachments"] or "").strip() in ("", "[]"):
                pending.add(native_id)
        return pending

    def upsert_news(self, rows: list[dict], *, fetched_at: str | None = None) -> int:
        """写入公告列表与详情字段；同一 ``native_id`` 覆盖更新，返回实际写入条数。

        完整度低的行不会覆盖已有更完整的正文（例如 ``partial`` 不回退
        ``ok`` 的正文），避免一次详情抓取失败抹掉旧内容。
        """
        if not rows:
            return 0
        stamp = fetched_at or now_iso()
        conn = Sqlite.connect(self._path)
        written = 0
        try:
            with Sqlite.transaction(conn):
                existing = {
                    str(row["id"]): str(row["status"] or "")
                    for row in conn.execute("SELECT id, status FROM news").fetchall()
                }
                for row in rows:
                    channel = str(row.get("channel") or "")
                    native_id = str(row.get("native_id") or "")
                    if not channel or not native_id:
                        continue
                    row_id = f"{channel}:{native_id}"
                    status = str(row.get("status") or "list")
                    if row_id in existing and _status_rank(status) < _status_rank(existing[row_id]):
                        continue
                    conn.execute(
                        "INSERT INTO news"
                        " (id, channel, native_id, title, url, published_at,"
                        " department, status, summary, content_text, attachments,"
                        " images, pdf_url, fetched_at)"
                        " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
                        " ON CONFLICT(id) DO UPDATE SET"
                        " title=excluded.title, url=excluded.url,"
                        " published_at=excluded.published_at,"
                        " department=excluded.department, status=excluded.status,"
                        " summary=excluded.summary,"
                        " content_text=excluded.content_text,"
                        " attachments=excluded.attachments,"
                        " images=excluded.images, pdf_url=excluded.pdf_url,"
                        " fetched_at=excluded.fetched_at",
                        (
                            row_id,
                            channel,
                            native_id,
                            str(row.get("title") or ""),
                            str(row.get("url") or ""),
                            str(row.get("published_at") or ""),
                            str(row.get("department") or ""),
                            status,
                            str(row.get("summary") or ""),
                            str(row.get("content_text") or ""),
                            _json_list(row.get("attachments")),
                            _json_list(row.get("images")),
                            str(row.get("pdf_url") or ""),
                            stamp,
                        ),
                    )
                    existing[row_id] = status
                    written += 1
        finally:
            conn.close()
        return written


__all__ = ["RefreshStore"]
