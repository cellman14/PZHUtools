"""数据库结构的版本化登记处：迁移脚本的唯一来源。

一个 ``Migration`` 就是一个版本，按 ``version`` 严格递增（1 起、无空洞）。
每个版本可以做三件事：执行若干 DDL 语句、跑一段数据变换函数、或者两者都做。
版本号写入 ``meta.schema_version``，由 ``Kernel.Sqlite.migrate()`` 按顺序补齐。

为什么把 DDL 放在 Python 模块里而不是 ``.sql`` 文件：PyInstaller 打包时
``.py`` 一定会被收进 bundle，``.sql`` 需要额外 ``datas`` 配置，漏配就是
运行时「找不到迁移脚本」。迁移语句本身是常量，不随环境变化。

改表纪律：
- 已发布的版本只读。要改结构就追加新版本，不要回头改旧版本的语句——
  已经升过级的数据库不会再执行它，改它只会让新库与旧库结构分叉。
- 每个版本必须能在一个事务里跑完；``migrate()`` 用单个事务包住全部待执行
  版本，任何一步抛异常都整体回滚，再按备份恢复文件。
"""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Migration:
    """一个数据库版本。

    ``statements`` 按顺序执行，``run`` 在其后执行；两者都可为空，但不能同时为空。
    """

    version: int
    name: str
    statements: tuple[str, ...] = ()
    run: Callable[[sqlite3.Connection], None] | None = None


# ── v1：初始表结构（Docs/Design/模块划分.md 第 5.1 节） ──────────────────
_V1_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE meta (
      key   TEXT PRIMARY KEY,
      value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE feed_items (
      id          TEXT PRIMARY KEY,
      channel     TEXT NOT NULL,
      kind        TEXT NOT NULL,
      native_id   TEXT NOT NULL,
      title       TEXT NOT NULL,
      body        TEXT,
      status      TEXT,
      deadline    TEXT,
      url         TEXT,
      payload     TEXT,
      created_at  TEXT NOT NULL,
      updated_at  TEXT NOT NULL,
      archived_at TEXT,
      UNIQUE (channel, kind, native_id)
    )
    """,
    "CREATE INDEX idx_feed_channel_kind ON feed_items(channel, kind)",
    "CREATE INDEX idx_feed_deadline ON feed_items(deadline)",
    """
    CREATE TABLE feed_events (
      id         INTEGER PRIMARY KEY AUTOINCREMENT,
      item_id    TEXT NOT NULL REFERENCES feed_items(id) ON DELETE CASCADE,
      type       TEXT NOT NULL,
      payload    TEXT,
      created_at TEXT NOT NULL
    )
    """,
    # 设计文档未列此索引：feed_events 按 item_id 级联删除与按条目取事件
    # 都走这一列，缺索引时级联退化为全表扫描。
    "CREATE INDEX idx_feed_events_item ON feed_events(item_id)",
    """
    CREATE TABLE news (
      id           TEXT PRIMARY KEY,
      channel      TEXT NOT NULL,
      native_id    TEXT NOT NULL,
      title        TEXT NOT NULL,
      url          TEXT NOT NULL,
      published_at TEXT,
      department   TEXT,
      status       TEXT,
      summary      TEXT,
      fetched_at   TEXT NOT NULL,
      UNIQUE (channel, native_id)
    )
    """,
    """
    CREATE TABLE schedule_cache (
      id            TEXT PRIMARY KEY,
      source        TEXT NOT NULL,
      semester      TEXT,
      week1_monday  TEXT,
      payload       TEXT NOT NULL,
      updated_at    TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE tool_installs (
      tool_id      TEXT PRIMARY KEY,
      version      TEXT NOT NULL,
      path         TEXT NOT NULL,
      enabled      INTEGER NOT NULL DEFAULT 1,
      verified     INTEGER NOT NULL DEFAULT 0,
      installed_at TEXT NOT NULL,
      updated_at   TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE audit_log (
      id         INTEGER PRIMARY KEY AUTOINCREMENT,
      tool_id    TEXT,
      action     TEXT NOT NULL,
      target     TEXT,
      detail     TEXT,
      created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_audit_tool ON audit_log(tool_id, created_at)",
    """
    CREATE TABLE settings (
      key   TEXT PRIMARY KEY,
      value TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE devices (
      id         TEXT PRIMARY KEY,
      name       TEXT NOT NULL,
      token_hash TEXT NOT NULL,
      paired_at  TEXT NOT NULL,
      last_seen  TEXT
    )
    """,
)

V1 = Migration(version=1, name="初始表结构", statements=_V1_STATEMENTS)

# ── v2：学习通学习统计快照（Docs/Design/模块划分.md 第 5.1 节） ──────────
_V2_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE study_snapshot (
      course_id   TEXT PRIMARY KEY,
      class_id    TEXT NOT NULL,
      name        TEXT NOT NULL,
      payload     TEXT NOT NULL,
      scanned_at  TEXT NOT NULL
    )
    """,
    "CREATE INDEX idx_study_scanned ON study_snapshot(scanned_at)",
)

V2 = Migration(version=2, name="学习统计快照", statements=_V2_STATEMENTS)

# ── v3：数据集快照（Docs/Design/模块划分.md 第 5.1 节） ──────────────────
_V3_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE data_snapshot (
      key        TEXT PRIMARY KEY,
      payload    TEXT NOT NULL,
      fetched_at TEXT NOT NULL
    )
    """,
)

V3 = Migration(version=3, name="数据集快照", statements=_V3_STATEMENTS)

# ── v4：学习统计选课、候选课程与签到明细缓存（设计见 Docs/Design/模块划分.md） ──
_V4_STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE study_tracked (
      course_id  TEXT PRIMARY KEY,
      class_id   TEXT NOT NULL,
      name       TEXT NOT NULL,
      added_at   TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE study_courses (
      course_id  TEXT PRIMARY KEY,
      class_id   TEXT NOT NULL,
      name       TEXT NOT NULL,
      teacher    TEXT NOT NULL DEFAULT '',
      ended      INTEGER NOT NULL DEFAULT 0,
      scanned_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE study_detail_cache (
      course_id    TEXT PRIMARY KEY,
      sign_records TEXT NOT NULL DEFAULT '[]',
      task_points  TEXT NOT NULL DEFAULT '[]',
      fetched_at   TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE study_meta (
      key   TEXT PRIMARY KEY,
      value TEXT NOT NULL
    )
    """,
)

V4 = Migration(version=4, name="学习统计选课与签到缓存", statements=_V4_STATEMENTS)

# ── v5：公告详情字段（设计见 Docs/Design/模块划分.md） ────────────────
_V5_STATEMENTS: tuple[str, ...] = (
    "ALTER TABLE news ADD COLUMN content_text TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE news ADD COLUMN attachments TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE news ADD COLUMN images TEXT NOT NULL DEFAULT '[]'",
    "ALTER TABLE news ADD COLUMN pdf_url TEXT NOT NULL DEFAULT ''",
)

V5 = Migration(version=5, name="公告详情字段", statements=_V5_STATEMENTS)

MIGRATIONS: tuple[Migration, ...] = (V1, V2, V3, V4, V5)

SCHEMA_VERSION = MIGRATIONS[-1].version


def validate(migrations: tuple[Migration, ...] | None = None) -> None:
    """校验迁移链自洽：从 1 开始、严格递增、每个版本都有内容。

    在 ``migrate()`` 里显式传入将要执行的链。默认参数不绑定 ``MIGRATIONS``，
    否则测试替换整条链后校验的仍是原始常量。
    """
    chain = MIGRATIONS if migrations is None else migrations
    expected = 1
    for migration in chain:
        if migration.version != expected:
            raise ValueError(
                f"迁移版本必须从 1 起连续递增：期望 {expected}，实际 {migration.version}"
            )
        if not migration.statements and migration.run is None:
            raise ValueError(f"迁移 v{migration.version} 既没有语句也没有数据变换")
        expected += 1
