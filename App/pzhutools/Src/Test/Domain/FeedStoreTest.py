"""FeedStore 与 FeedEventLog：去重三态、状态白名单、跨月、查询 scope、清除与回填。

存档是数据层的唯一真值来源，纪律（不可变正文、白名单更新、原子写、坏档降级）
全部钉在测试里。
"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Domain.Service.FeedEventLog import FeedEventLog  # noqa: E402
from Domain.Service.FeedStore import FeedStore, month_of  # noqa: E402
from Domain.Value.FeedItem import FeedItem  # noqa: E402

NOW = 1_800_000_000_000  # 2027-01-15 前后，测试内的"现在"


def msg(native_id="n1", *, ts=NOW, text="hi", channel="qq", chat="group:1",
        sender="张三", state=None, tags=(), category=""):
    return FeedItem(channel=channel, kind="message", chat_key=chat, native_id=native_id,
                    ts=ts, sender_id="1", sender_name=sender, text=text,
                    state=dict(state or {}), tags=tags, category=category)


class IngestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")

    def test_created_writes_file_and_sets_created_at(self):
        self.assertEqual(self.store.ingest(msg(), now_ms=NOW), "created")
        files = list((self.tmp / "feed").glob("qq_message_*.json"))
        self.assertEqual(len(files), 1)
        payload = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertEqual(payload["version"], 1)
        self.assertEqual(payload["items"][0]["created_at"], NOW)

    def test_same_key_same_state_ignored(self):
        self.store.ingest(msg(), now_ms=NOW)
        self.assertEqual(self.store.ingest(msg(), now_ms=NOW + 5), "ignored")

    def test_body_difference_still_ignored(self):
        """不可变纪律：同键正文变化一律忽略，不产生任何写入。"""
        self.store.ingest(msg(text="第一版"), now_ms=NOW)
        self.assertEqual(self.store.ingest(msg(text="第二版"), now_ms=NOW + 5), "ignored")
        self.assertEqual(self.store.query(scope="all", now_ms=NOW)[0]["text"], "第一版")

    def test_state_change_updates_whitelist_and_stamp(self):
        self.store.ingest(msg(state={"unread": True}), now_ms=NOW)
        self.assertEqual(
            self.store.ingest(msg(state={"unread": False}), now_ms=NOW + 1000), "state_changed")
        row = self.store.get("qq", "message", "n1")
        self.assertFalse(row["state"]["unread"])
        self.assertEqual(row["state_updated_at"], NOW + 1000)
        self.assertEqual(row["created_at"], NOW, "created_at 首次写定后不变")

    def test_invalid_item_raises(self):
        bad = msg(native_id="")
        with self.assertRaises(ValueError):
            self.store.ingest(bad)
        with self.assertRaises(ValueError):
            self.store.ingest(msg(state={"hacked": 1}))

    def test_cross_month_files_and_query_order(self):
        old_ts = NOW - 40 * 86_400_000   # 约 40 天前 → 上一个月文件
        self.store.ingest(msg("old", ts=old_ts), now_ms=NOW)
        self.store.ingest(msg("new", ts=NOW), now_ms=NOW)
        self.assertEqual(len(self.store.months("qq", "message")), 2)
        rows = self.store.query(scope="all", now_ms=NOW)
        self.assertEqual([r["native_id"] for r in rows], ["new", "old"])


class QueryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")
        day = 86_400_000
        self.store.ingest(msg("today", ts=NOW, chat="group:1"), now_ms=NOW)
        self.store.ingest(msg("old", ts=NOW - 20 * day, chat="group:1"), now_ms=NOW)
        self.store.ingest(msg("other", ts=NOW, chat="private:9", channel="chaoxing"), now_ms=NOW)
        self.store.ingest(
            FeedItem(channel="chaoxing", kind="todo", chat_key="todo", native_id="t1",
                     ts=NOW, state={"status": "已提交"}, text="作业A"), now_ms=NOW)
        self.store.ingest(
            FeedItem(channel="chaoxing", kind="todo", chat_key="todo", native_id="t2",
                     ts=NOW - 30 * day, state={"status": "未提交"}, text="作业B"), now_ms=NOW)

    def test_default_scope_hides_archived(self):
        rows = self.store.query(now_ms=NOW)
        ids = {r["native_id"] for r in rows}
        self.assertIn("today", ids)
        self.assertNotIn("old", ids, "超窗消息默认不可见")

    def test_scope_all_returns_everything(self):
        rows = self.store.query(scope="all", now_ms=NOW)
        self.assertIn("old", {r["native_id"] for r in rows})

    def test_scope_archived_only(self):
        rows = self.store.query(scope="archived", now_ms=NOW)
        self.assertEqual({r["native_id"] for r in rows}, {"old", "t1"},
                         "超窗消息与终态待办都属 archived")

    def test_todo_active_by_state_not_time(self):
        todos = self.store.query(kind="todo", scope="active", now_ms=NOW)
        self.assertEqual({r["native_id"] for r in todos}, {"t2"},
                         "未终态待办不随时间过期；终态立即归档")

    def test_channel_and_chat_filters(self):
        rows = self.store.query(channel="chaoxing", scope="all", now_ms=NOW)
        self.assertEqual({r["kind"] for r in rows}, {"message", "todo"})
        rows = self.store.query(chat_key="group:1", scope="all", now_ms=NOW)
        self.assertEqual({r["native_id"] for r in rows}, {"today", "old"})

    def test_since_until_and_paging(self):
        rows = self.store.query(since_ms=NOW - 86_400_000, scope="all", now_ms=NOW)
        self.assertNotIn("old", {r["native_id"] for r in rows})
        rows = self.store.query(scope="all", now_ms=NOW, limit=2, offset=1)
        self.assertEqual(len(rows), 2)

    def test_counts(self):
        counts = self.store.counts()
        self.assertEqual(counts["qq:message"], 2)
        self.assertEqual(counts["chaoxing:message"], 1)
        self.assertEqual(counts["chaoxing:todo"], 2)


class RobustnessTest(unittest.TestCase):
    def test_corrupt_file_degrades_to_empty(self):
        import contextlib
        import io
        tmp = Path(tempfile.mkdtemp())
        (tmp / "feed").mkdir()
        (tmp / "feed" / "qq_message_2026-09.json").write_text("{坏档", encoding="utf-8")
        store = FeedStore(tmp / "feed")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(store.counts().get("qq:message"), 0)
            store.ingest(msg("n1", ts=1_750_000_000_000), now_ms=NOW)  # 落在 2025-06
        self.assertIn("存档损坏", err.getvalue())

    def test_get_missing(self):
        store = FeedStore(Path(tempfile.mkdtemp()) / "feed")
        self.assertIsNone(store.get("qq", "message", "nope"))


class PurgeTest(unittest.TestCase):
    def test_disabled_by_default(self):
        tmp = Path(tempfile.mkdtemp())
        store = FeedStore(tmp / "feed")
        store.ingest(msg("old", ts=NOW - 200 * 86_400_000), now_ms=NOW)
        self.assertEqual(store.purge(retention_months=0, now_ms=NOW, trash_dir=tmp / "trash"), [])
        self.assertEqual(store.counts()["qq:message"], 1)

    def test_purge_moves_old_months_to_trash(self):
        tmp = Path(tempfile.mkdtemp())
        store = FeedStore(tmp / "feed")
        store.ingest(msg("ancient", ts=NOW - 400 * 86_400_000), now_ms=NOW)  # ~2025-12
        store.ingest(msg("fresh", ts=NOW), now_ms=NOW)
        moved = store.purge(retention_months=3, now_ms=NOW, trash_dir=tmp / "trash")
        self.assertEqual(len(moved), 1)
        self.assertTrue((tmp / "trash" / moved[0]).exists(), "清除=移动到 trash，不是删除")
        self.assertFalse((tmp / "feed" / moved[0]).exists())
        self.assertEqual(store.counts()["qq:message"], 1, "未到期月份不受影响")


class EventLogTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.log = FeedEventLog(self.tmp / "feed")

    def test_append_and_recent_desc(self):
        self.log.append("todo_new", source="chaoxing:todo", item_key="x", summary="新作业", ts_ms=NOW)
        self.log.append("todo_expired", source="chaoxing:todo", item_key="y", ts_ms=NOW + 1)
        rows = self.log.recent(limit=10)
        self.assertEqual([r["type"] for r in rows], ["todo_expired", "todo_new"])
        self.assertEqual(rows[0]["item_key"], "y")

    def test_retention_filter(self):
        self.log.append("todo_new", ts_ms=NOW - 40 * 86_400_000)
        self.log.append("todo_new2", ts_ms=NOW)
        rows = self.log.recent(limit=10, now_ms=NOW, retention_days=30)
        self.assertEqual([r["type"] for r in rows], ["todo_new2"])

    def test_corrupt_events_file_degrades(self):
        import contextlib
        import io
        (self.tmp / "feed").mkdir(parents=True, exist_ok=True)
        (self.tmp / "feed" / f"events_{month_of(NOW)}.json").write_text("not json", encoding="utf-8")
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.log.append("x", ts_ms=NOW)   # 坏档当空，追加仍成功
            rows = self.log.recent(limit=5, now_ms=NOW)
        self.assertEqual(rows[0]["type"], "x")
        self.assertIn("损坏", err.getvalue())


if __name__ == "__main__":
    unittest.main()
