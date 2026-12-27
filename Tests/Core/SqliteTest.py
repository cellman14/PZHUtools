"""SQLite：建库、WAL、迁移顺序、备份与失败回滚。

迁移是本项目唯一会批量改写用户数据的路径，纪律全部钉在这里：
空库一次建到最新、重复调用无副作用、已有数据的库升级前必有备份、
任一版本失败后磁盘上的库必须回到迁移前。
"""
from __future__ import annotations

import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Kernel import Schema, Sqlite  # noqa: E402
from Kernel.exceptions import MigrationError  # noqa: E402

DESIGN_TABLES = {
    "meta",
    "feed_items",
    "feed_events",
    "news",
    "schedule_cache",
    "data_snapshot",
    "tool_installs",
    "audit_log",
    "settings",
    "devices",
    "study_snapshot",
    "study_tracked",
    "study_courses",
    "study_detail_cache",
    "study_meta",
}

DESIGN_INDEXES = {
    "idx_feed_channel_kind",
    "idx_feed_deadline",
    "idx_feed_events_item",
    "idx_audit_tool",
    "idx_study_scanned",
}


class DbCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        self.backups = self.tmp / "backups"

    def migrate(self, **kwargs):
        return Sqlite.migrate(self.db, backups_dir=self.backups, **kwargs)

    def rows(self, sql, params=()):
        conn = Sqlite.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def meta(self, key):
        rows = self.rows("SELECT value FROM meta WHERE key = ?", (key,))
        return rows[0]["value"] if rows else None


class FreshDatabaseTest(DbCase):
    def test_creates_schema_and_records_version(self):
        result = self.migrate(timestamp="2026-12-07T18:00:00+08:00")
        self.assertEqual(result.from_version, 0)
        self.assertEqual(result.to_version, Schema.SCHEMA_VERSION)
        self.assertEqual(result.applied, (1, 2, 3, 4, 5))
        self.assertIsNone(result.backup_path)  # 空库没有可丢的数据，不备份
        self.assertEqual(self.meta("schema_version"), "5")
        self.assertEqual(self.meta("created_at"), "2026-12-07T18:00:00+08:00")

    def test_all_design_tables_exist(self):
        self.migrate()
        names = {
            row["name"]
            for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        self.assertTrue(DESIGN_TABLES.issubset(names), names)

    def test_all_design_indexes_exist(self):
        self.migrate()
        names = {
            row["name"]
            for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        self.assertTrue(DESIGN_INDEXES.issubset(names), names)

    def test_news_detail_columns_exist(self):
        self.migrate()
        columns = {row["name"] for row in self.rows("PRAGMA table_info(news)")}
        self.assertTrue(
            {"content_text", "attachments", "images", "pdf_url"}.issubset(columns),
            columns,
        )

    def test_identity_columns_are_unique(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            conn.execute(
                "INSERT INTO feed_items (id, channel, kind, native_id, title,"
                " created_at, updated_at) VALUES ('i1', 'c', 'todo', 'n1', 't', 'now', 'now')"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO feed_items (id, channel, kind, native_id, title,"
                    " created_at, updated_at) VALUES ('i2', 'c', 'todo', 'n1', 't2', 'now', 'now')"
                )
            conn.execute(
                "INSERT INTO news (id, channel, native_id, title, url, fetched_at)"
                " VALUES ('n1', 'board', 'b1', 't', 'https://example/1', 'now')"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO news (id, channel, native_id, title, url, fetched_at)"
                    " VALUES ('n2', 'board', 'b1', 't2', 'https://example/2', 'now')"
                )
        finally:
            conn.close()

    def test_wal_and_foreign_keys_enabled(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        finally:
            conn.close()

    def test_second_run_is_noop(self):
        self.migrate()
        again = self.migrate()
        self.assertEqual(again.applied, ())
        self.assertIsNone(again.backup_path)
        self.assertFalse(self.backups.exists() and any(self.backups.iterdir()))

    def test_app_version_only_written_when_given(self):
        self.migrate()
        self.assertIsNone(self.meta("app_version"))
        self.migrate(app_version="1.2.3")
        self.assertEqual(self.meta("app_version"), "1.2.3")


class GuardTest(DbCase):
    def test_database_newer_than_program_is_rejected(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            conn.execute("UPDATE meta SET value = '99' WHERE key = 'schema_version'")
        finally:
            conn.close()
        with self.assertRaises(MigrationError):
            self.migrate()

    def test_non_numeric_version_is_rejected(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            conn.execute("UPDATE meta SET value = 'v1' WHERE key = 'schema_version'")
        finally:
            conn.close()
        with self.assertRaises(MigrationError):
            self.migrate()

    def test_validate_rejects_gap_and_empty_version(self):
        gap = (
            Schema.Migration(version=1, name="a", statements=("CREATE TABLE a (id)",)),
            Schema.Migration(version=3, name="c", statements=("CREATE TABLE c (id)",)),
        )
        with self.assertRaises(ValueError):
            Schema.validate(gap)
        empty = (Schema.Migration(version=1, name="a"),)
        with self.assertRaises(ValueError):
            Schema.validate(empty)

    def test_shipped_chain_is_valid(self):
        Schema.validate(Schema.MIGRATIONS)


class TransactionTest(DbCase):
    def test_rollback_on_exception(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with self.assertRaises(RuntimeError):
                with Sqlite.transaction(conn):
                    conn.execute("INSERT INTO settings (key, value) VALUES ('k', 'v')")
                    raise RuntimeError("boom")
        finally:
            conn.close()
        self.assertEqual(self.rows("SELECT * FROM settings"), [])

    def test_commit_persists(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute("INSERT INTO settings (key, value) VALUES ('k', 'v')")
        finally:
            conn.close()
        self.assertEqual(len(self.rows("SELECT * FROM settings")), 1)


class ForeignKeyTest(DbCase):
    def test_events_cascade_with_item(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO feed_items (id, channel, kind, native_id, title,"
                    " created_at, updated_at) VALUES ('i1', 'c', 'todo', 'n1', 't', 'now', 'now')"
                )
                conn.execute(
                    "INSERT INTO feed_events (item_id, type, created_at)"
                    " VALUES ('i1', 'todo_new', 'now')"
                )
                conn.execute("DELETE FROM feed_items WHERE id = 'i1'")
        finally:
            conn.close()
        self.assertEqual(self.rows("SELECT * FROM feed_events"), [])

    def test_event_requires_existing_item(self):
        self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(
                    "INSERT INTO feed_events (item_id, type, created_at)"
                    " VALUES ('nope', 'todo_new', 'now')"
                )
        finally:
            conn.close()


class BackupRestoreTest(DbCase):
    def _seed_v1(self):
        with mock.patch.object(Schema, "MIGRATIONS", (Schema.V1,)), \
                mock.patch.object(Schema, "SCHEMA_VERSION", 1):
            self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute("INSERT INTO settings (key, value) VALUES ('theme', 'dark')")
        finally:
            conn.close()

    def test_upgrade_backs_up_before_writing(self):
        self._seed_v1()
        ok = Schema.Migration(version=2, name="add", statements=("CREATE TABLE extra (id INTEGER)",))
        with mock.patch.object(Schema, "MIGRATIONS", (Schema.V1, ok)), \
                mock.patch.object(Schema, "SCHEMA_VERSION", 2):
            result = self.migrate()
        self.assertEqual(result.applied, (2,))
        self.assertIsNotNone(result.backup_path)
        self.assertTrue(result.backup_path.is_file())
        self.assertIn("pre-migrate-v1", result.backup_path.name)
        self.assertEqual(self.meta("schema_version"), "2")

    def test_v5_upgrade_keeps_news_and_adds_empty_details(self):
        with mock.patch.object(
            Schema, "MIGRATIONS", (Schema.V1, Schema.V2, Schema.V3, Schema.V4)
        ), mock.patch.object(Schema, "SCHEMA_VERSION", 4):
            self.migrate()
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO news (id, channel, native_id, title, url, fetched_at)"
                    " VALUES ('board:1', 'board', '1', '合成公告',"
                    " 'https://example.test/news/1', 'now')"
                )
        finally:
            conn.close()

        result = self.migrate()

        self.assertEqual(result.applied, (5,))
        row = self.rows("SELECT * FROM news")[0]
        self.assertEqual(row["title"], "合成公告")
        self.assertEqual(row["content_text"], "")
        self.assertEqual(row["attachments"], "[]")
        self.assertEqual(row["images"], "[]")
        self.assertEqual(row["pdf_url"], "")

    def test_failed_upgrade_restores_previous_state(self):
        self._seed_v1()
        broken = Schema.Migration(
            version=2,
            name="boom",
            statements=(
                "CREATE TABLE half (id INTEGER)",
                "INSERT INTO half (missing_column) VALUES (1)",
            ),
        )
        with mock.patch.object(Schema, "MIGRATIONS", (Schema.V1, broken)), \
                mock.patch.object(Schema, "SCHEMA_VERSION", 2):
            with self.assertRaises(MigrationError):
                self.migrate()

        self.assertEqual(self.meta("schema_version"), "1")
        self.assertEqual(self.rows("SELECT value FROM settings WHERE key = 'theme'")[0]["value"], "dark")
        names = {
            row["name"]
            for row in self.rows("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
        self.assertNotIn("half", names)  # 失败版本的建表也回滚了
        self.assertTrue(any(self.backups.iterdir()))  # 备份仍在，可人工恢复

    def test_failed_first_migration_leaves_no_database(self):
        broken = Schema.Migration(
            version=1, name="boom", statements=("CREATE TABLE half (id INTEGER)", "SELEC 1")
        )
        with mock.patch.object(Schema, "MIGRATIONS", (broken,)), \
                mock.patch.object(Schema, "SCHEMA_VERSION", 1):
            with self.assertRaises(MigrationError):
                self.migrate()
        self.assertFalse(self.db.exists())

    def test_rollback_failure_is_reported_not_hidden(self):
        """自动恢复也失败时，异常必须说「未完成回滚」，不能谎报已回滚。"""
        self._seed_v1()
        broken = Schema.Migration(
            version=2, name="boom", statements=("CREATE TABLE half (id INTEGER)", "SELEC 1")
        )
        with mock.patch.object(Schema, "MIGRATIONS", (Schema.V1, broken)), \
                mock.patch.object(Schema, "SCHEMA_VERSION", 2), \
                mock.patch.object(Sqlite, "restore", side_effect=OSError("locked")):
            with self.assertRaises(MigrationError) as ctx:
                self.migrate()
        self.assertIn("自动回滚未完成", str(ctx.exception))

    def test_restore_brings_data_back(self):
        self._seed_v1()
        conn = Sqlite.connect(self.db)
        try:
            backup = Sqlite.backup(conn, self.backups, label="manual")
            with Sqlite.transaction(conn):
                conn.execute("DELETE FROM settings")
        finally:
            conn.close()
        self.assertEqual(self.rows("SELECT * FROM settings"), [])
        Sqlite.restore(self.db, backup)
        self.assertEqual(len(self.rows("SELECT * FROM settings")), 1)

    def test_backup_names_do_not_collide_within_one_second(self):
        self._seed_v1()
        conn = Sqlite.connect(self.db)
        try:
            first = Sqlite.backup(conn, self.backups, label="same")
            second = Sqlite.backup(conn, self.backups, label="same")
        finally:
            conn.close()
        self.assertNotEqual(first, second)
        self.assertTrue(first.is_file() and second.is_file())


if __name__ == "__main__":
    unittest.main()
