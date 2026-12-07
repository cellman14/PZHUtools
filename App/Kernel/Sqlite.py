"""SQLite 连接、事务、版本迁移与备份/恢复。

单文件 ``data/pzhutools.db``，WAL 模式，``foreign_keys=ON``。本模块只提供
机制：表结构在 ``Kernel.Schema``，旧数据搬运在 ``Capabilities.Data.LegacyImport``，
本模块不认识任何表名与业务字段。

三条不变量：

- **连接一律 autocommit（``isolation_level=None``）**，写操作必须显式进
  ``transaction()``。sqlite3 模块默认的隐式事务会把 DDL 与 DML 混在一个
  延迟开启的事务里，迁移中途失败时「到底回滚了什么」无法确定。
- **迁移是全有或全无**：所有待执行版本跑在一个事务里；失败先回滚事务，
  再按迁移前备份恢复文件，保证磁盘上不会留下半升级的库。
- **备份用 SQLite 在线备份 API**，不复制文件。WAL 模式下 ``.db`` 文件本身
  可能落后于 ``-wal``，直接 copy 拿到的是旧快照。

线程：``sqlite3`` 连接默认 ``check_same_thread=True``，一个连接只在一个线程
里用。需要跨线程时由调用方自己开新连接——不要 ``check_same_thread=False``
绕过，那只是把竞争从报错变成数据损坏。
"""
from __future__ import annotations

import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from Kernel import Schema
from Kernel.Clock import now_iso as _clock_now_iso
from Kernel.exceptions import MigrationError
from Kernel.Log import get_logger

_log = get_logger("kernel.sqlite")

# 锁等待：5 秒足够覆盖本机多线程写与杀软扫描的抖动，又不至于让请求卡死。
_BUSY_TIMEOUT_MS = 5000

# 备份文件名里的时间戳精度到秒；同一秒内多次备份时追加序号。
_BACKUP_STAMP = "%Y%m%d-%H%M%S"


@dataclass(frozen=True)
class MigrationResult:
    """一次 ``migrate()`` 的结果。``applied`` 为空表示本来就已是最新版本。"""

    from_version: int
    to_version: int
    applied: tuple[int, ...] = ()
    backup_path: Path | None = None


# ── 连接 ────────────────────────────────────────────────────────────
def connect(db_path: str | Path) -> sqlite3.Connection:
    """打开（必要时创建）数据库，应用 WAL 与外键约束。

    父目录不存在时自动创建。``row_factory`` 设为 ``sqlite3.Row``，调用方可以
    按列名取值，也可以 ``dict(row)``。
    """
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=_BUSY_TIMEOUT_MS / 1000, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(f"PRAGMA busy_timeout={_BUSY_TIMEOUT_MS}")
    # NORMAL：WAL 下崩溃最多丢最后一个事务，不会损坏库；FULL 的代价是每次
    # 提交一次 fsync，对「本机个人数据」这个量级不值得。
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn


@contextmanager
def transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """把一段写操作包进 ``BEGIN IMMEDIATE``，异常则整体回滚。

    不支持嵌套：SQLite 没有真正的嵌套事务，第二层 ``BEGIN`` 会抛
    ``OperationalError``。需要分段时用 ``SAVEPOINT`` 自行管理。
    """
    conn.execute("BEGIN IMMEDIATE")
    try:
        yield conn
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    else:
        conn.execute("COMMIT")


# ── 版本 ────────────────────────────────────────────────────────────
def schema_version(conn: sqlite3.Connection) -> int:
    """当前库结构版本；尚未建库（没有 ``meta`` 表）时为 0。"""
    try:
        row = conn.execute("SELECT value FROM meta WHERE key = 'schema_version'").fetchone()
    except sqlite3.OperationalError:
        return 0  # meta 还不存在：空库
    if row is None:
        return 0
    try:
        return int(row["value"])
    except (TypeError, ValueError) as exc:
        raise MigrationError(f"meta.schema_version 不是整数：{row['value']!r}", cause=exc) from exc


def _set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )


def _stamp(conn: sqlite3.Connection, version: int, app_version: str, timestamp: str) -> None:
    _set_meta(conn, "schema_version", str(version))
    conn.execute(
        "INSERT INTO meta (key, value) VALUES ('created_at', ?) ON CONFLICT(key) DO NOTHING",
        (timestamp,),
    )
    if app_version:
        _set_meta(conn, "app_version", app_version)


# ── 备份与恢复 ──────────────────────────────────────────────────────
def backup(conn: sqlite3.Connection, backups_dir: str | Path, *, label: str = "manual") -> Path:
    """在线备份到 ``backups_dir``，返回备份文件路径。

    ``label`` 进文件名（如 ``pre-migrate-v1``），便于人眼辨认来源。
    必须在事务之外调用：备份 API 会自己开读事务，套在写事务里会互相阻塞。
    """
    directory = Path(backups_dir)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime(_BACKUP_STAMP)
    target = directory / f"pzhutools-{stamp}-{label}.db"
    seq = 2
    while target.exists():
        target = directory / f"pzhutools-{stamp}-{label}-{seq}.db"
        seq += 1
    dest = sqlite3.connect(str(target))
    try:
        conn.backup(dest)
    finally:
        dest.close()
    _log.info("db_backup_created", path=str(target), label=label)
    return target


def restore(db_path: str | Path, backup_path: str | Path) -> None:
    """用备份覆盖 ``db_path``，并清掉残留的 ``-wal`` / ``-shm``。

    调用方必须先关闭指向 ``db_path`` 的所有连接，否则 Windows 上
    ``shutil.copy2`` 会因文件占用失败。覆盖后原库的 WAL 文件属于旧库，
    留着会被新库当成自己的日志回放，因此一并删除。
    """
    path = Path(db_path)
    source = Path(backup_path)
    if not source.is_file():
        raise MigrationError(f"备份文件不存在：{source}")
    path.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("-wal", "-shm"):
        Path(f"{path}{suffix}").unlink(missing_ok=True)
    shutil.copy2(source, path)
    _log.warning("db_restored_from_backup", path=str(path), backup=str(source))


# ── 迁移 ────────────────────────────────────────────────────────────
def migrate(
    db_path: str | Path,
    *,
    backups_dir: str | Path | None = None,
    app_version: str = "",
    timestamp: str | None = None,
) -> MigrationResult:
    """把库升级到 ``Schema.SCHEMA_VERSION``，返回本次执行了哪些版本。

    - 库比程序新（``schema_version > SCHEMA_VERSION``）直接抛
      ``MigrationError``：降级迁移没有设计，硬跑会毁数据。
    - 已有数据的库在升级前自动备份到 ``backups_dir``（省略时用
      ``Paths.backups_dir()``）；空库不备份，没东西可丢。
    - 任一版本失败：回滚事务 → 用备份恢复文件（空库则删除文件）→ 抛
      ``MigrationError``。调用方拿到的库一定是迁移前的状态。

    ``timestamp`` 只用于测试与回放，省略时取 ``Kernel.Clock.now_iso()``。
    """
    path = Path(db_path)
    stamp = timestamp or _clock_now_iso()
    Schema.validate(Schema.MIGRATIONS)
    target_version = Schema.SCHEMA_VERSION
    had_content = path.is_file() and path.stat().st_size > 0

    conn = connect(path)
    try:
        current = schema_version(conn)
        if current > target_version:
            raise MigrationError(
                f"数据库版本 {current} 高于本程序支持的 {target_version}，请升级程序"
            )
        if current == target_version:
            _stamp(conn, target_version, app_version, stamp)
            return MigrationResult(current, target_version)

        backup_path: Path | None = None
        if had_content and current > 0:
            directory = Path(backups_dir) if backups_dir is not None else None
            if directory is None:
                from Kernel import Paths

                directory = Paths.backups_dir()
            backup_path = backup(conn, directory, label=f"pre-migrate-v{current}")

        pending = tuple(m for m in Schema.MIGRATIONS if m.version > current)
        try:
            with transaction(conn):
                for migration in pending:
                    for statement in migration.statements:
                        conn.execute(statement)
                    if migration.run is not None:
                        migration.run(conn)
                _stamp(conn, target_version, app_version, stamp)
        except Exception as exc:  # noqa: BLE001 - 任何失败都要回滚，不挑异常类型
            conn.close()
            if not _rollback_file(path, backup_path):
                raise MigrationError(
                    f"数据库迁移失败（{current} → {target_version}），自动回滚未完成："
                    f"请用备份 {backup_path} 手工覆盖 {path}。原因：{exc}",
                    cause=exc,
                ) from exc
            raise MigrationError(
                f"数据库迁移失败（{current} → {target_version}），已回滚：{exc}", cause=exc
            ) from exc

        # 提交成功后才记「已应用」：写在事务里的话，回滚后日志会撒谎。
        for migration in pending:
            _log.info("db_migration_applied", version=migration.version, name=migration.name)
        _log.info(
            "db_migrated",
            from_version=current,
            to_version=target_version,
            applied=len(pending),
            backup=str(backup_path) if backup_path else "",
        )
        return MigrationResult(
            from_version=current,
            to_version=target_version,
            applied=tuple(m.version for m in pending),
            backup_path=backup_path,
        )
    finally:
        conn.close()


def _rollback_file(path: Path, backup_path: Path | None) -> bool:
    """事务回滚之后的兜底：有备份就覆盖回去，空库就直接删掉半成品。

    返回 ``False`` 表示磁盘状态没能复原——调用方必须把这件事说出来，
    不能一边回滚失败一边告诉用户「已回滚」。
    """
    if backup_path is not None:
        try:
            restore(path, backup_path)
            return True
        except Exception as exc:  # noqa: BLE001 - 恢复失败要显式留痕，不能静默
            _log.error("db_restore_failed", path=str(path), backup=str(backup_path), error=str(exc))
            return False
    try:
        for candidate in (path, Path(f"{path}-wal"), Path(f"{path}-shm")):
            candidate.unlink(missing_ok=True)
    except OSError as exc:
        _log.error("db_cleanup_failed", path=str(path), error=str(exc))
        return False
    return True
