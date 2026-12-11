"""旧 JSON 分片 → SQLite 的一次性迁移（feed / news / schedule cache）。

旧插件系统已删除，本模块只保留读取历史数据的能力，供老用户升级时搬运：

- ``<旧数据根>/feed/storage/<channel>_<kind>_YYYY-MM.json`` → ``feed_items``
- ``<旧数据根>/feed/storage/events_YYYY-MM.json`` → ``feed_events``
- ``<旧数据根>/news/storage/<channel>.json`` → ``news``
- ``<旧数据根>/schedule/storage/<source>_schedule_cache.json`` → ``schedule_cache``

``sources_state.json`` 是轮询调度状态，不是档案，不进库（拉取状态由
``Capabilities/Data`` 自己重建）。

本模块按 JSON 形状宽容读取——形状以旧 Store 的落盘格式为准，缺字段按默认值
处理，坏档记一条 problem 后跳过，不中断整批迁移。

一致性：整批在一个事务里。失败即整体回滚，库停在空表；旧 JSON 只读不改，
所以「回滚」不需要碰源数据。已有数据时（``force`` 重跑）先做文件备份。
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from Kernel import Paths, Sqlite
from Kernel.Clock import now_iso as _now_iso
from Kernel.exceptions import MigrationError
from Kernel.Log import get_logger

_log = get_logger("capabilities.data.legacy_import")

# 与 FeedStore / FeedEventLog / ScheduleService 的落盘命名保持一致。
_FEED_FILE = re.compile(r"^(?P<head>[a-z0-9_]+)_(?P<month>\d{4}-\d{2})\.json$", re.IGNORECASE)
_EVENT_FILE = re.compile(r"^events_(?P<month>\d{4}-\d{2})\.json$", re.IGNORECASE)
_SCHEDULE_FILE = re.compile(r"^(?P<source>[a-z0-9]+)_schedule_cache\.json$", re.IGNORECASE)

# 标题不是旧档字段：待办与消息只有正文。取正文首个非空行做标题，够看且可逆
# （全文仍在 body 与 payload 里）。
_TITLE_LIMIT = 120

_IMPORT_AT = "legacy_import_at"
_IMPORT_SUMMARY = "legacy_import_summary"


class _DryRunRollback(Exception):
    """dry_run 用它把事务整体回滚；不向外传播。"""


@dataclass
class Counts:
    """单类数据的搬运计数。``skipped`` 指键已存在，``failed`` 指条目本身不合法。"""

    added: int = 0
    skipped: int = 0
    failed: int = 0

    def as_dict(self) -> dict:
        return {"added": self.added, "skipped": self.skipped, "failed": self.failed}


@dataclass(frozen=True)
class LegacyImportResult:
    """一次迁移的结果。``ran=False`` 表示此前已迁过，什么都没做。"""

    ran: bool
    backup_path: Path | None = None
    feed: Counts = field(default_factory=Counts)
    events: Counts = field(default_factory=Counts)
    news: Counts = field(default_factory=Counts)
    schedule: Counts = field(default_factory=Counts)
    problems: tuple[str, ...] = ()

    def summary(self) -> dict:
        """可 JSON 序列化的摘要，供日志、CLI 与 ``/api/status`` 消费。"""
        return {
            "ran": self.ran,
            "backup": str(self.backup_path) if self.backup_path else "",
            "feed": self.feed.as_dict(),
            "events": self.events.as_dict(),
            "news": self.news.as_dict(),
            "schedule": self.schedule.as_dict(),
            "problems": list(self.problems),
        }


# ── 入口 ────────────────────────────────────────────────────────────
def _legacy_plugin_storage(key: str) -> Path:
    """旧插件系统（已删除）运行数据的历史落点；只读，供一次性迁移。"""
    if Paths.is_frozen():
        return Paths.safe_join(Paths.app_root(), "plugins", key)
    override = os.environ.get("PZHUTOOLS_DATA_DIR")
    if override:
        return Paths.safe_join(Path(override).resolve(), "plugins", key)
    return Paths.safe_join(Paths.app_root(), "Plugin", key, "storage")


def default_legacy_dirs() -> dict[str, Path]:
    """三个旧存储目录的默认位置（随 ``PZHUTOOLS_DATA_DIR`` 一起移动）。"""
    return {
        "feed": _legacy_plugin_storage("feed"),
        "news": _legacy_plugin_storage("news"),
        "schedule": _legacy_plugin_storage("schedule"),
    }


def migrate_legacy_json(
    conn: sqlite3.Connection,
    *,
    dirs: dict[str, str | Path] | None = None,
    backups_dir: str | Path | None = None,
    dry_run: bool = False,
    force: bool = False,
    timestamp: str | None = None,
) -> LegacyImportResult:
    """把旧 JSON 分片搬进已建库的 SQLite，返回各类计数。

    参数：
        conn: 已执行过 ``Sqlite.migrate()`` 的连接（表必须已存在）。
        dirs: ``{"feed": ..., "news": ..., "schedule": ...}``，省略时取
            ``default_legacy_dirs()``；目录不存在按「没有旧数据」处理。
        backups_dir: 已有数据时的备份落点，省略时取 ``Paths.backups_dir()``。
        dry_run: 真跑一遍再整体回滚，用于迁移前预演；此时不写标记、不备份。
        force: 忽略 ``meta.legacy_import_at`` 重新搬一次（``INSERT OR IGNORE``，
            已存在的条目只会被跳过）。
        timestamp: 覆盖写入的时间戳，仅测试与回放使用。

    异常：
        MigrationError: 库未建表，或事务执行失败（此时已回滚）。
    """
    _require_schema(conn)
    stamp = timestamp or _now_iso()
    if not force and not dry_run and _already_done(conn):
        return LegacyImportResult(ran=False)

    source_dirs = default_legacy_dirs() if dirs is None else dirs
    resolved = {key: Path(value) for key, value in source_dirs.items()}
    backup_path: Path | None = None
    if not dry_run and _has_rows(conn):
        directory = Path(backups_dir) if backups_dir is not None else Paths.backups_dir()
        backup_path = Sqlite.backup(conn, directory, label="pre-legacy-import")

    feed, events, news, schedule = Counts(), Counts(), Counts(), Counts()
    problems: list[str] = []
    try:
        with Sqlite.transaction(conn):
            _import_feed(conn, resolved.get("feed"), feed, problems, stamp)
            _import_events(conn, resolved.get("feed"), events, problems, stamp)
            _import_news(conn, resolved.get("news"), news, problems, stamp)
            _import_schedule(conn, resolved.get("schedule"), schedule, problems, stamp)
            if dry_run:
                raise _DryRunRollback
            _mark_done(conn, feed, events, news, schedule, problems, stamp)
    except _DryRunRollback:
        pass
    except Exception as exc:  # noqa: BLE001 - 整批失败要回滚并翻译成领域异常
        raise MigrationError(f"旧数据迁移失败，已回滚：{exc}", cause=exc) from exc

    result = LegacyImportResult(
        ran=True,
        backup_path=backup_path,
        feed=feed,
        events=events,
        news=news,
        schedule=schedule,
        problems=tuple(problems),
    )
    _log.info(
        "legacy_import_done",
        feed=feed.added,
        events=events.added,
        news=news.added,
        schedule=schedule.added,
        skipped=feed.skipped + events.skipped + news.skipped + schedule.skipped,
        failed=feed.failed + events.failed + news.failed + schedule.failed,
        problem_count=len(problems),
        backup=str(backup_path) if backup_path else "",
    )
    return result


# ── feed ────────────────────────────────────────────────────────────
def _import_feed(
    conn: sqlite3.Connection, directory: Path | None, counts: Counts,
    problems: list[str], stamp: str,
) -> None:
    for path, head in _feed_files(directory, problems):
        channel, _, kind = head.rpartition("_")
        if not channel or not kind:
            problems.append(f"{path.name}: 文件名无法拆出 channel/kind")
            continue
        payload = _read_json(path, problems)
        items = payload.get("items") if isinstance(payload, dict) else None
        if not isinstance(items, list):
            problems.append(f"{path.name}: 缺少 items 列表")
            continue
        for raw in items:
            row = _feed_row(raw, channel, kind, stamp)
            if row is None:
                counts.failed += 1
                continue
            cur = conn.execute(
                "INSERT OR IGNORE INTO feed_items ("
                " id, channel, kind, native_id, title, body, status, deadline, url,"
                " payload, created_at, updated_at, archived_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                row,
            )
            if cur.rowcount:
                counts.added += 1
            else:
                counts.skipped += 1


def _feed_files(directory: Path | None, problems: list[str]):
    """按月分片文件，排除 events_* 与其它非条目 JSON。"""
    if directory is None or not directory.is_dir():
        return
    for path in sorted(directory.iterdir()):
        if not path.is_file():
            continue
        match = _FEED_FILE.match(path.name)
        if match is None:
            continue
        if _EVENT_FILE.match(path.name):
            continue
        yield path, match.group("head")


def _feed_row(raw, channel: str, kind: str, stamp: str) -> tuple | None:
    """旧 FeedItem → ``feed_items`` 一行。``native_id`` 缺失即视为坏条目。"""
    if not isinstance(raw, dict):
        return None
    native_id = str(raw.get("native_id") or "").strip()
    if not native_id:
        return None
    text = str(raw.get("text") or "")
    state = raw.get("state") if isinstance(raw.get("state"), dict) else {}
    created = _ms_to_iso(raw.get("created_at")) or _ms_to_iso(raw.get("ts")) or stamp
    updated = _ms_to_iso(raw.get("state_updated_at")) or created
    return (
        f"{channel}:{kind}:{native_id}",
        channel,
        kind,
        native_id,
        _title_of(text, native_id),
        text,
        _opt_str(state.get("status")),
        _ms_to_iso(state.get("deadline")),
        _opt_str(raw.get("link")),
        json.dumps(raw, ensure_ascii=False, sort_keys=True),
        created,
        updated,
    )


# ── feed_events ─────────────────────────────────────────────────────
def _import_events(
    conn: sqlite3.Connection, directory: Path | None, counts: Counts,
    problems: list[str], stamp: str,
) -> None:
    if directory is None or not directory.is_dir():
        return
    for path in sorted(directory.iterdir()):
        if not path.is_file() or _EVENT_FILE.match(path.name) is None:
            continue
        payload = _read_json(path, problems)
        events = payload.get("events") if isinstance(payload, dict) else None
        if not isinstance(events, list):
            problems.append(f"{path.name}: 缺少 events 列表")
            continue
        for raw in events:
            if not isinstance(raw, dict) or not str(raw.get("type") or "").strip():
                counts.failed += 1
                continue
            item_id = _event_item_id(conn, raw)
            if item_id is None:
                counts.skipped += 1  # 条目没迁进来：事件失去挂载点
                continue
            detail = {
                "source": str(raw.get("source") or ""),
                "item_key": str(raw.get("item_key") or ""),
                "summary": str(raw.get("summary") or ""),
                "detail": raw.get("detail") if isinstance(raw.get("detail"), dict) else {},
            }
            conn.execute(
                "INSERT INTO feed_events (item_id, type, payload, created_at) VALUES (?, ?, ?, ?)",
                (
                    item_id,
                    str(raw["type"]),
                    json.dumps(detail, ensure_ascii=False, sort_keys=True),
                    _ms_to_iso(raw.get("ts")) or stamp,
                ),
            )
            counts.added += 1


def _event_item_id(conn: sqlite3.Connection, raw: dict) -> str | None:
    """旧事件的 ``source`` 形如 ``chaoxing:todo``，``item_key`` 是 native_id。

    两段拼回 ``feed_items.id``；拼不出或条目不存在时返回 ``None``。
    """
    source = str(raw.get("source") or "")
    native_id = str(raw.get("item_key") or "").strip()
    channel, _, kind = source.partition(":")
    if not (channel and kind and native_id):
        return None
    item_id = f"{channel}:{kind}:{native_id}"
    row = conn.execute("SELECT 1 FROM feed_items WHERE id = ?", (item_id,)).fetchone()
    return item_id if row is not None else None


# ── news ────────────────────────────────────────────────────────────
def _import_news(
    conn: sqlite3.Connection, directory: Path | None, counts: Counts,
    problems: list[str], stamp: str,
) -> None:
    if directory is None or not directory.is_dir():
        return
    for path in sorted(directory.glob("*.json")):
        payload = _read_json(path, problems)
        if not isinstance(payload, dict):
            continue
        items = payload.get("items")
        if not isinstance(items, list):
            problems.append(f"{path.name}: 缺少 items 列表")
            continue
        channel = str(payload.get("channel") or path.stem)
        file_updated = _opt_str(payload.get("updated_at"))
        for raw in items:
            row = _news_row(raw, channel, file_updated, stamp)
            if row is None:
                counts.failed += 1
                continue
            cur = conn.execute(
                "INSERT OR IGNORE INTO news ("
                " id, channel, native_id, title, url, published_at, department,"
                " status, summary, fetched_at"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                row,
            )
            if cur.rowcount:
                counts.added += 1
            else:
                counts.skipped += 1


def _news_row(raw, channel: str, file_updated: str | None, stamp: str) -> tuple | None:
    """旧公告条目 → ``news`` 一行。``native_id`` 与 ``url`` 缺失即视为坏条目。

    ``content_text`` / ``attachments`` / ``images`` 不进表：设计里的 ``news``
    只有列表字段。旧目录按约定保留一个版本周期，正文仍可从那里取。
    """
    if not isinstance(raw, dict):
        return None
    native_id = str(raw.get("native_id") or "").strip()
    url = str(raw.get("url") or "").strip()
    if not native_id or not url:
        return None
    published = _opt_str(raw.get("published_at")) or _ms_to_iso(raw.get("published_ts"))
    fetched = (
        _opt_str(raw.get("crawled_at"))
        or _opt_str(raw.get("first_seen"))
        or file_updated
        or stamp
    )
    return (
        f"{channel}:{native_id}",
        channel,
        native_id,
        str(raw.get("title") or ""),
        url,
        published,
        _opt_str(raw.get("department")) or _opt_str(raw.get("source")),
        _opt_str(raw.get("status")),
        str(raw.get("summary") or ""),
        fetched,
    )


# ── schedule_cache ──────────────────────────────────────────────────
def _import_schedule(
    conn: sqlite3.Connection, directory: Path | None, counts: Counts,
    problems: list[str], stamp: str,
) -> None:
    if directory is None or not directory.is_dir():
        return
    for path in sorted(directory.iterdir()):
        match = _SCHEDULE_FILE.match(path.name) if path.is_file() else None
        if match is None:
            continue
        payload = _read_json(path, problems)
        if not isinstance(payload, dict):
            continue
        source = match.group("source").lower()
        semester = _opt_str(payload.get("semester"))
        updated = _opt_str(payload.get("saved_time")) or stamp
        row_id = f"{source}:{semester or 'current'}"
        cur = conn.execute(
            "INSERT OR IGNORE INTO schedule_cache ("
            " id, source, semester, week1_monday, payload, updated_at"
            ") VALUES (?, ?, ?, ?, ?, ?)",
            (
                row_id,
                source,
                semester,
                _opt_str(payload.get("week1_monday")),
                json.dumps(payload, ensure_ascii=False, sort_keys=True),
                updated,
            ),
        )
        if cur.rowcount:
            counts.added += 1
        else:
            counts.skipped += 1


# ── 标记与工具 ──────────────────────────────────────────────────────
def _require_schema(conn: sqlite3.Connection) -> None:
    try:
        version = Sqlite.schema_version(conn)
    except sqlite3.Error as exc:
        raise MigrationError(f"数据库不可用：{exc}", cause=exc) from exc
    if version < 1:
        raise MigrationError("数据库尚未建表，请先执行 Sqlite.migrate()")


def _already_done(conn: sqlite3.Connection) -> bool:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (_IMPORT_AT,)).fetchone()
    return row is not None and bool(row["value"])


def _has_rows(conn: sqlite3.Connection) -> bool:
    """库里是否已有可丢的数据（决定要不要备份）。"""
    for table in ("feed_items", "news", "schedule_cache"):
        if conn.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone() is not None:
            return True
    return False


def _mark_done(
    conn: sqlite3.Connection,
    feed: Counts, events: Counts, news: Counts, schedule: Counts,
    problems: list[str], stamp: str,
) -> None:
    summary = {
        "feed": feed.as_dict(),
        "events": events.as_dict(),
        "news": news.as_dict(),
        "schedule": schedule.as_dict(),
        "problem_count": len(problems),
    }
    for key, value in ((_IMPORT_AT, stamp), (_IMPORT_SUMMARY, json.dumps(summary, ensure_ascii=False))):
        conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, value),
        )


def _read_json(path: Path, problems: list[str]) -> dict | None:
    """读旧档；坏档记 problem 并返回 ``None``，不抛异常。"""
    try:
        text = path.read_text(encoding="utf-8")
        if text.startswith("\ufeff"):
            text = text[1:]
        payload = json.loads(text)
    except (OSError, ValueError) as exc:
        problems.append(f"{path.name}: {type(exc).__name__}: {exc}")
        _log.warning("legacy_file_unreadable", file=path.name, error=str(exc))
        return None
    if not isinstance(payload, dict):
        problems.append(f"{path.name}: 顶层不是对象")
        return None
    return payload


def _title_of(text: str, native_id: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line:
            return line[:_TITLE_LIMIT]
    return native_id[:_TITLE_LIMIT]


def _opt_int(value) -> int | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def _opt_str(value) -> str | None:
    text = str(value or "").strip()
    return text or None


def _ms_to_iso(value) -> str | None:
    """毫秒时间戳 → 带本机时区的 ISO 8601（秒级）。"""
    ms = _opt_int(value)
    if ms is None or ms <= 0:
        return None
    return datetime.fromtimestamp(ms / 1000).astimezone().isoformat(timespec="seconds")

