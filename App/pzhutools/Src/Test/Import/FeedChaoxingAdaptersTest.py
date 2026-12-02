"""学习通两个 feed 拉取源：收件箱归档语义 + 待办状态机事件。

全部用注入的假抓取（不碰网络）：这些行为决定"检测"会不会误报/漏报，
每个事件类型的触发与防重都在这里钉死。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Import.FeedChaoxingInbox import make_source as make_inbox_source  # noqa: E402
from Import.FeedChaoxingTodo import make_source as make_todo_source  # noqa: E402
from Domain.Service.FeedStore import FeedStore  # noqa: E402

NOW_MS = 1_800_000_000_000
HOUR = 3600 * 1000
DAY = 24 * HOUR


def inbox_row(mid="m1", *, title="考试通知", unread=True, sent_at="2026-10-01T12:00:00"):
    return SimpleNamespace(message_id=mid, title=title, content="正文内容",
                           sender="学习通通知", sent_at=sent_at, unread=unread,
                           url="https://notice.chaoxing.com/x")


class InboxSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")

    def test_archive_and_unread_refresh_without_new_entries(self):
        rows = [inbox_row()]
        src = make_inbox_source("cookies.json", rows_provider=lambda: rows)
        first = src.fetch(self.store)
        self.assertEqual(len(first.items), 1)
        self.assertEqual(self.store.ingest(first.items[0], now_ms=NOW_MS), "created")
        self.assertTrue(self.store.get("chaoxing", "message", "m1")["state"]["unread"])

        # 已读回执：unread 变 False 只是状态刷新
        rows[0] = inbox_row("m1", unread=False)
        second = src.fetch(self.store)
        self.assertEqual(len(second.items), 1)
        self.assertEqual(self.store.ingest(second.items[0], now_ms=NOW_MS), "state_changed")
        self.assertFalse(self.store.get("chaoxing", "message", "m1")["state"]["unread"])
        self.assertEqual(self.store.counts()["chaoxing:message"], 1, "不产生新条目")

    def test_rows_provider_failure_wrapped(self):
        from Import.ChaoxingImport import ChaoxingImportError

        def boom():
            raise RuntimeError("网络断了")

        src = make_inbox_source("cookies.json", rows_provider=boom)
        with self.assertRaises(ChaoxingImportError):
            src.fetch(self.store)

    def test_item_shape(self):
        src = make_inbox_source("cookies.json", rows_provider=lambda: [inbox_row()])
        item = src.fetch(self.store).items[0]
        self.assertEqual(item.channel, "chaoxing")
        self.assertEqual(item.kind, "message")
        self.assertEqual(item.chat_key, "inbox")
        self.assertIn("考试通知", item.text)
        self.assertTrue(item.link)


def todo_row(nid="1:2:3", *, title="实验报告", status="未提交",
             deadline=NOW_MS + 3 * DAY, rtype="work", course="数据结构"):
    return {"type": rtype, "native_id": nid, "title": title, "course": course,
            "status": status, "course_id": nid.split(":")[0],
            "class_id": nid.split(":")[1], "deadline": deadline, "url": ""}


class TodoStateMachineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")
        self.rows = [todo_row()]
        self.now = [NOW_MS]
        self.src = make_todo_source(
            "cookies.json",
            snapshot_provider=lambda path: self.rows,
            now_ms=lambda: self.now[0],
        )

    def _pull(self):
        result = self.src.fetch(self.store)
        for item in result.items:
            self.store.ingest(item, now_ms=self.now[0])
        return result

    @staticmethod
    def types(result):
        return [e["type"] for e in result.events]

    def test_first_sync_archives_without_flood(self):
        """首次同步只建档案：存量待办不发 todo_new（否则人手一条事件刷屏）。"""
        result = self._pull()
        self.assertEqual(self.types(result), [])
        self.assertIsNotNone(self.store.get("chaoxing", "todo", "1:2:3"))

    def test_new_todo_after_first_sync(self):
        self._pull()
        self.rows.append(todo_row("9:9:9", title="新作业"))
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_new"])
        self.assertIn("新作业", result.events[0]["summary"])

    def test_submitted_transition(self):
        self._pull()
        self.rows[0] = todo_row(status="已提交")
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_submitted"])
        self.assertEqual(self.store.get("chaoxing", "todo", "1:2:3")["state"]["status"], "已提交")
        # 再拉一次：状态稳定，不重复发
        self.assertEqual(self.types(self._pull()), [])

    def test_expired_reported_once_without_repeat(self):
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY  # 过截止
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_expired"])
        row = self.store.get("chaoxing", "todo", "1:2:3")
        self.assertEqual(row["state"]["status"], "已截止")
        self.assertTrue(row["state"]["expired_notified"])
        # 源站仍报未提交：不重复报过期，状态维持派生结果
        self.assertEqual(self.types(self._pull()), [])
        self.assertEqual(self.store.get("chaoxing", "todo", "1:2:3")["state"]["status"], "已截止")

    def test_late_submission_after_expired(self):
        self.test_expired_reported_once_without_repeat()
        self.rows[0] = todo_row(status="已提交")
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_submitted"], "迟交也算提交事件")

    def test_deadline_soon_once(self):
        self._pull()
        self.now[0] = NOW_MS + 3 * DAY - 2 * HOUR  # 进入截止前 24h
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_deadline_soon"])
        self.assertTrue(self.store.get("chaoxing", "todo", "1:2:3")["state"]["deadline_warned"])
        self.assertEqual(self.types(self._pull()), [], "已提醒过不再发")

    def test_deadline_soon_not_emitted_when_already_expired(self):
        self._pull()
        self.now[0] = NOW_MS + 3 * DAY + HOUR  # 已过截止：只报 expired，不报 soon
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_expired"])

    def test_deadline_drift_absorbed_and_real_change_reported(self):
        self._pull()
        # 漂移 30 分钟（"剩余X小时"近似的自然抖动）：无事件、状态不跟着抖
        self.rows[0] = todo_row(deadline=NOW_MS + 3 * DAY - 30 * 60 * 1000)
        self.assertEqual(self.types(self._pull()), [])
        # 真修正（推后两天）：发事件
        self.rows[0] = todo_row(deadline=NOW_MS + 5 * DAY)
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_deadline_changed"])
        self.assertEqual(result.events[0]["detail"]["new"], NOW_MS + 5 * DAY)

    def test_done_items_are_archived(self):
        """已完成项照常入库（待办历史），并立即处于终态（生命周期归档）。"""
        self.rows = [todo_row("4:5:6", status="已完成", title="旧作业")]
        self._pull()
        row = self.store.get("chaoxing", "todo", "4:5:6")
        self.assertIsNotNone(row)
        self.assertEqual(row["state"]["status"], "已完成")

    def test_first_sync_expired_item_marked_without_event(self):
        self.rows = [todo_row("7:7:7", deadline=NOW_MS - DAY)]
        result = self._pull()
        self.assertEqual(self.types(result), [])
        row = self.store.get("chaoxing", "todo", "7:7:7")
        self.assertEqual(row["state"]["status"], "已截止")
        self.assertTrue(row["state"]["expired_notified"])

    def test_missing_deadline_does_not_stay_expired(self):
        """源站不再提供截止时间时，不能沿用旧的已截止粘滞。"""
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY
        self._pull()
        self.assertEqual(self.store.get("chaoxing", "todo", "1:2:3")["state"]["status"], "已截止")

        self.rows[0] = todo_row(deadline=None)
        result = self._pull()
        self.assertEqual(self.types(result), [])
        row = self.store.get("chaoxing", "todo", "1:2:3")
        self.assertEqual(row["state"]["status"], "未提交")
        self.assertIsNone(row["state"]["deadline"])

    def test_missing_deadline_does_not_repeat_expiry_or_lose_late_label(self):
        """截止时间短暂缺失再恢复：不重复报过期，提交后仍算迟交。"""
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY
        self.assertEqual(self.types(self._pull()), ["todo_expired"])

        self.rows[0] = todo_row(deadline=None)
        self.assertEqual(self.types(self._pull()), [])

        self.rows[0] = todo_row(deadline=NOW_MS + DAY)
        self.assertEqual(self.types(self._pull()), [], "已报过的过期不能重报")

        self.rows[0] = todo_row(status="已提交", deadline=NOW_MS + DAY)
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_submitted"])
        self.assertIn("迟交", result.events[0]["summary"])

    def test_extended_deadline_clears_late_label(self):
        """截止时间延后到未来：此前的过期事件不再给后续提交贴"迟交"。"""
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY
        self.assertEqual(self.types(self._pull()), ["todo_expired"])

        self.rows[0] = todo_row(deadline=NOW_MS + 7 * DAY)
        self.assertEqual(self.types(self._pull()), ["todo_deadline_changed"])
        self.assertFalse(self.store.get("chaoxing", "todo", "1:2:3")["state"]["expired_notified"])

        self.rows[0] = todo_row(status="已提交", deadline=NOW_MS + 7 * DAY)
        result = self._pull()
        self.assertEqual(self.types(result), ["todo_submitted"])
        self.assertNotIn("迟交", result.events[0]["summary"])

    def test_extension_and_submission_same_poll_not_late(self):
        """同一次拉取里既延后截止又提交：按新截止算，不贴迟交。"""
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY
        self.assertEqual(self.types(self._pull()), ["todo_expired"])

        self.rows[0] = todo_row(status="已提交", deadline=NOW_MS + 7 * DAY)
        result = self._pull()
        submitted = [e for e in result.events if e["type"] == "todo_submitted"]
        self.assertEqual(len(submitted), 1)
        self.assertNotIn("迟交", submitted[0]["summary"])
        self.assertFalse(self.store.get("chaoxing", "todo", "1:2:3")["state"]["expired_notified"])

    def test_restart_first_poll_clears_stale_late_flag(self):
        """重启后的首次拉取也要吸收延后截止，不能把后续提交误标迟交。"""
        self._pull()
        self.now[0] = NOW_MS + 4 * DAY
        self.assertEqual(self.types(self._pull()), ["todo_expired"])

        self.rows[0] = todo_row(status="已提交", deadline=NOW_MS + 7 * DAY)
        restarted = make_todo_source(
            "cookies.json",
            snapshot_provider=lambda path: self.rows,
            now_ms=lambda: self.now[0],
        )
        result = restarted.fetch(self.store)
        for item in result.items:
            self.store.ingest(item, now_ms=self.now[0])
        self.assertEqual(self.types(result), [], "首次拉取仍不刷事件")
        state = self.store.get("chaoxing", "todo", "1:2:3")["state"]
        self.assertEqual(state["status"], "已提交")
        self.assertFalse(state["expired_notified"])

        self.assertEqual(self.types(restarted.fetch(self.store)), [], "提交后不应补发迟交事件")


class LibraryIncludeDoneTest(unittest.TestCase):
    """library 的 include_done 参数：默认行为不变，开启后保留完成项。"""

    def _parse(self, html):
        from bs4 import BeautifulSoup
        return BeautifulSoup(html, "lxml")

    def test_works_include_done(self):
        from chaoxing.works import fetch_pending_works

        pending = ('<ul class="nav"><li data="/work/detail?courseId=1&clazzId=2&taskrefId=3">'
                   '<div role="option"><p>作业A</p>'
                   '<span class="status" aria-hidden="true">未提交</span>'
                   '<span aria-hidden="true">《数据结构》</span></div></li>'
                   '<li data="/work/detail?courseId=1&clazzId=2&taskrefId=4">'
                   '<div role="option"><p>作业B</p>'
                   '<span class="status" aria-hidden="true">已完成</span>'
                   '<span aria-hidden="true">《数据结构》</span></div></li></ul>')

        class FakeSession:
            def get(self, url, timeout=60):
                class R:
                    status_code = 200
                    text = pending
                return R()

        default = fetch_pending_works(FakeSession())
        self.assertEqual([w.title for w in default], ["作业A"])
        everything = fetch_pending_works(FakeSession(), include_done=True)
        self.assertEqual(sorted(w.title for w in everything), ["作业A", "作业B"])


class WorkDeadlineTest(unittest.TestCase):
    """作业详情页只把显式截止标签当截止时间，开始时间不能冒充。"""

    list_html = ('<ul class="nav"><li data="/work/detail?courseId=1&clazzId=2&taskrefId=3">'
                 '<div role="option"><p>作业A</p>'
                 '<span class="status" aria-hidden="true">未提交</span>'
                 '<span aria-hidden="true">《数据结构》</span></div></li></ul>')

    class FakeSession:
        def __init__(self, detail_html):
            self.detail_html = detail_html

        def get(self, url, timeout=60):
            class R:
                status_code = 200

                def __init__(self, text):
                    self.text = text

            return R(self.detail_html if "/work/detail" in url else WorkDeadlineTest.list_html)

    def test_start_time_only_is_not_a_deadline(self):
        from chaoxing.time_parse import parse_work_deadline_text

        text = "作业 开始时间：11-03 11:06 共包含4道题目，其中单选题3道，多选题1道。"
        self.assertIsNone(parse_work_deadline_text(text, now=datetime(2026, 11, 3, 11, 30)))

    def test_explicit_deadline_is_parsed(self):
        from chaoxing.time_parse import parse_work_deadline_text

        text = "作业 第1、2章作业 开始时间：10-30 14:45 截止时间：11-07 14:45 共包含19道题目"
        self.assertEqual(
            parse_work_deadline_text(text, now=datetime(2026, 11, 3, 11, 30)),
            datetime(2026, 11, 7, 14, 45),
        )

    def test_unlabelled_datetime_is_not_a_deadline(self):
        from chaoxing.time_parse import parse_work_deadline_text

        self.assertIsNone(
            parse_work_deadline_text("作业 11-07 14:45 提交", now=datetime(2026, 11, 3))
        )

    def test_fetch_keeps_unknown_deadline_empty(self):
        from chaoxing.works import fetch_pending_works

        detail = "<html><body>作业 开始时间：11-03 11:06 共包含4道题目</body></html>"
        rows = fetch_pending_works(self.FakeSession(detail))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].title, "作业A")
        self.assertEqual(rows[0].deadline_iso, "")


if __name__ == "__main__":
    unittest.main()
