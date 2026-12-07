"""旧 JSON 分片 → SQLite 的一次性迁移。

旧档是迁移前唯一的历史数据来源，搬错就是永久丢数据。测试覆盖：
形状映射（标题/状态/截止时间/正文）、事件挂载点、坏档不中断、
重复执行幂等、预演不写库、整批失败整体回滚。
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data import LegacyImport  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.exceptions import MigrationError  # noqa: E402

STAMP = "2026-12-07T18:00:00+08:00"
CREATED_MS = 1_796_352_679_601  # 2026-12-04 前后
DEADLINE_MS = 1_797_177_483_000


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


class LegacyCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        self.legacy = self.tmp / "legacy"
        self.dirs = {
            "feed": self.legacy / "feed",
            "news": self.legacy / "news",
            "schedule": self.legacy / "schedule",
        }
        self.backups = self.tmp / "backups"
        Sqlite.migrate(self.db, backups_dir=self.backups)

    # ── 夹具：形状照抄旧 Store 的落盘格式 ────────────────────────────
    def write_feed(self):
        write_json(
            self.dirs["feed"] / "chaoxing_todo_2026-12.json",
            {
                "version": 1,
                "items": [
                    {
                        "schema_version": 1,
                        "channel": "chaoxing",
                        "kind": "todo",
                        "chat_key": "todo",
                        "native_id": "c:1:1",
                        "ts": CREATED_MS,
                        "sender_id": "1",
                        "sender_name": "老师",
                        "text": "【作业】实验六\n截止 12-20 23:55",
                        "media": [{"url": "https://example.test/a.png"}],
                        "link": "https://example.test/work/1",
                        "state": {"status": "已完成", "deadline": DEADLINE_MS,
                                  "deadline_warned": False},
                        "state_updated_at": CREATED_MS + 1000,
                        "category": "",
                        "tags": ["实验"],
                        "rating": 5,
                        "rating_ts": None,
                        "created_at": CREATED_MS,
                    },
                    # 缺 native_id：坏条目，计数但不入库
                    {"channel": "chaoxing", "kind": "todo", "native_id": "", "text": "x"},
                ],
            },
        )
        write_json(
            self.dirs["feed"] / "events_2026-12.json",
            {
                "version": 1,
                "events": [
                    {"type": "todo_new", "source": "chaoxing:todo", "item_key": "c:1:1",
                     "summary": "新作业", "detail": {"course": "算法"}, "ts": CREATED_MS},
                    # 条目不存在：事件失去挂载点
                    {"type": "todo_new", "source": "chaoxing:todo", "item_key": "missing",
                     "summary": "", "detail": {}, "ts": CREATED_MS},
                    # 类型为空：坏事件
                    {"type": "", "source": "chaoxing:todo", "item_key": "c:1:1", "ts": 1},
                ],
            },
        )

    def write_news(self):
        write_json(
            self.dirs["news"] / "tzgg.json",
            {
                "schema_version": 1,
                "channel": "tzgg",
                "label": "通知公告",
                "site": "www.pzhu.cn",
                "updated_at": "2026-12-04T10:47:58+08:00",
                "items": [
                    {
                        "native_id": "1471/113821",
                        "title": "关于立项的通知",
                        "url": "https://www.pzhu.cn/info/1471/113821.htm",
                        "published_at": "2026-12-02",
                        "published_ts": 1_796_140_800_000,
                        "department": "",
                        "source": "研究生处",
                        "status": "ok",
                        "summary": "各单位：",
                        "content_text": "很长的正文",
                        "crawled_at": "2026-12-04T10:47:58+08:00",
                    },
                    # 缺 url：坏条目
                    {"native_id": "n2", "title": "无链接", "url": ""},
                ],
            },
        )

    def write_schedule(self):
        write_json(
            self.dirs["schedule"] / "zx_schedule_cache.json",
            {
                "saved_time": "2026-12-07T17:58:13+08:00",
                "semester": "2026-2027-1",
                "week1_monday": "2026-09-07",
                "rows": [{"date": "2026-09-07", "week": 1, "title": "linux"}],
            },
        )

    def write_all(self):
        self.write_feed()
        self.write_news()
        self.write_schedule()

    # ── 便捷读取 ────────────────────────────────────────────────────
    def query(self, sql, params=()):
        conn = Sqlite.connect(self.db)
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()

    def run_import(self, **kwargs):
        kwargs.setdefault("dirs", self.dirs)
        conn = Sqlite.connect(self.db)
        try:
            return LegacyImport.migrate_legacy_json(
                conn, backups_dir=self.backups, timestamp=STAMP, **kwargs
            )
        finally:
            conn.close()


class FeedMappingTest(LegacyCase):
    def setUp(self):
        super().setUp()
        self.write_feed()
        self.result = self.run_import()

    def test_counts(self):
        self.assertTrue(self.result.ran)
        self.assertEqual(self.result.feed.added, 1)
        self.assertEqual(self.result.feed.failed, 1)
        self.assertEqual(self.result.events.added, 1)
        self.assertEqual(self.result.events.skipped, 1)
        self.assertEqual(self.result.events.failed, 1)

    def test_row_fields(self):
        row = self.query("SELECT * FROM feed_items")[0]
        self.assertEqual(row["id"], "chaoxing:todo:c:1:1")
        self.assertEqual(row["channel"], "chaoxing")
        self.assertEqual(row["kind"], "todo")
        self.assertEqual(row["native_id"], "c:1:1")
        self.assertEqual(row["title"], "【作业】实验六")
        self.assertIn("截止 12-20 23:55", row["body"])
        self.assertEqual(row["status"], "已完成")
        self.assertEqual(row["url"], "https://example.test/work/1")
        # 旧档的毫秒截止时间要转成本机时区的 ISO 8601，且不丢时刻
        self.assertEqual(
            datetime.fromisoformat(row["deadline"]),
            datetime.fromtimestamp(DEADLINE_MS / 1000).astimezone(),
        )
        self.assertTrue(row["created_at"].startswith("2026-"))
        self.assertIsNone(row["archived_at"])

    def test_payload_keeps_everything_else(self):
        payload = json.loads(self.query("SELECT payload FROM feed_items")[0]["payload"])
        self.assertEqual(payload["chat_key"], "todo")
        self.assertEqual(payload["tags"], ["实验"])
        self.assertEqual(payload["rating"], 5)
        self.assertEqual(payload["media"], [{"url": "https://example.test/a.png"}])
        self.assertEqual(payload["state"]["deadline"], DEADLINE_MS)  # 原始毫秒未失真

    def test_event_hangs_on_item(self):
        event = self.query("SELECT * FROM feed_events")[0]
        self.assertEqual(event["item_id"], "chaoxing:todo:c:1:1")
        self.assertEqual(event["type"], "todo_new")
        detail = json.loads(event["payload"])
        self.assertEqual(detail["source"], "chaoxing:todo")
        self.assertEqual(detail["detail"], {"course": "算法"})


class NewsAndScheduleTest(LegacyCase):
    def setUp(self):
        super().setUp()
        self.write_news()
        self.write_schedule()
        self.result = self.run_import()

    def test_news_counts_and_fields(self):
        self.assertEqual(self.result.news.added, 1)
        self.assertEqual(self.result.news.failed, 1)
        row = self.query("SELECT * FROM news")[0]
        self.assertEqual(row["id"], "tzgg:1471/113821")
        self.assertEqual(row["channel"], "tzgg")
        self.assertEqual(row["published_at"], "2026-12-02")
        self.assertEqual(row["department"], "研究生处")  # department 为空时回落 source
        self.assertEqual(row["status"], "ok")
        self.assertEqual(row["summary"], "各单位：")
        self.assertEqual(row["fetched_at"], "2026-12-04T10:47:58+08:00")

    def test_schedule_payload_round_trip(self):
        self.assertEqual(self.result.schedule.added, 1)
        row = self.query("SELECT * FROM schedule_cache")[0]
        self.assertEqual(row["id"], "zx:2026-2027-1")
        self.assertEqual(row["source"], "zx")
        self.assertEqual(row["semester"], "2026-2027-1")
        self.assertEqual(row["week1_monday"], "2026-09-07")
        self.assertEqual(row["updated_at"], "2026-12-07T17:58:13+08:00")
        self.assertEqual(json.loads(row["payload"])["rows"][0]["title"], "linux")


class IdempotencyTest(LegacyCase):
    def setUp(self):
        super().setUp()
        self.write_all()

    def test_marker_skips_second_run(self):
        self.assertTrue(self.run_import().ran)
        again = self.run_import()
        self.assertFalse(again.ran)
        self.assertEqual(len(self.query("SELECT * FROM feed_items")), 1)

    def test_force_reruns_without_duplicates(self):
        self.run_import()
        forced = self.run_import(force=True)
        self.assertTrue(forced.ran)
        self.assertEqual(forced.feed.added, 0)
        self.assertEqual(forced.feed.skipped, 1)
        self.assertEqual(len(self.query("SELECT * FROM feed_items")), 1)
        # 重跑前库里有数据：必须有备份
        self.assertIsNotNone(forced.backup_path)
        self.assertIn("pre-legacy-import", forced.backup_path.name)

    def test_marker_written_to_meta(self):
        self.run_import()
        rows = self.query("SELECT key, value FROM meta WHERE key LIKE 'legacy_import%'")
        keys = {row["key"] for row in rows}
        self.assertEqual(keys, {"legacy_import_at", "legacy_import_summary"})
        at = self.query("SELECT value FROM meta WHERE key = 'legacy_import_at'")[0]["value"]
        self.assertEqual(at, STAMP)


class DryRunTest(LegacyCase):
    def test_preview_writes_nothing(self):
        self.write_all()
        preview = self.run_import(dry_run=True)
        self.assertTrue(preview.ran)
        self.assertGreater(preview.feed.added, 0)
        self.assertIsNone(preview.backup_path)
        self.assertEqual(self.query("SELECT * FROM feed_items"), [])
        self.assertEqual(self.query("SELECT * FROM news"), [])
        self.assertEqual(
            self.query("SELECT * FROM meta WHERE key = 'legacy_import_at'"), []
        )

    def test_preview_runs_even_after_real_import(self):
        self.write_all()
        self.run_import()
        preview = self.run_import(dry_run=True)
        self.assertTrue(preview.ran)


class RobustnessTest(LegacyCase):
    def test_corrupt_file_is_reported_not_fatal(self):
        self.write_all()
        (self.dirs["feed"] / "chaoxing_message_2026-01.json").write_text("{oops", encoding="utf-8")
        result = self.run_import()
        self.assertTrue(result.ran)
        self.assertTrue(any("chaoxing_message_2026-01.json" in p for p in result.problems))
        self.assertEqual(result.feed.added, 1)  # 同目录其它文件照常迁移

    def test_missing_directories_are_tolerated(self):
        result = self.run_import(dirs={"feed": self.tmp / "nope"})
        self.assertTrue(result.ran)
        self.assertEqual(result.feed.added, 0)
        self.assertEqual(result.problems, ())

    def test_failure_rolls_back_everything(self):
        self.write_all()
        boom = mock.patch.object(
            LegacyImport, "_import_schedule", side_effect=RuntimeError("boom")
        )
        with boom:
            with self.assertRaises(MigrationError):
                self.run_import()
        self.assertEqual(self.query("SELECT * FROM feed_items"), [])
        self.assertEqual(self.query("SELECT * FROM news"), [])
        self.assertEqual(self.query("SELECT * FROM meta WHERE key = 'legacy_import_at'"), [])

    def test_requires_migrated_database(self):
        fresh = self.tmp / "empty.db"
        conn = Sqlite.connect(fresh)
        try:
            with self.assertRaises(MigrationError):
                LegacyImport.migrate_legacy_json(conn, dirs=self.dirs)
        finally:
            conn.close()

    def test_sources_state_is_not_imported(self):
        self.write_feed()
        write_json(
            self.dirs["feed"] / "sources_state.json",
            {"version": 1, "sources": {"chaoxing:todo": {"last_pull": 1}}},
        )
        result = self.run_import()
        self.assertEqual(result.feed.added, 1)
        self.assertEqual(result.problems, ())


if __name__ == "__main__":
    unittest.main()
