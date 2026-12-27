"""学习通门面：登录校验、待办截止时间、消息、课程入口与错误翻译。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
for path in (APP,):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Capabilities.Accounts.Capability import Accounts  # noqa: E402
from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.CookieStore import CookieStore  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Adapters.chaoxing.Src.Boot.ChaoxingBoot import (  # noqa: E402
    Course,
    ExamItem,
    MessageItem,
    SessionAuthError,
    SessionError,
    WorkItem,
)
from Kernel.exceptions import AuthExpired, AuthRequired, UpstreamError  # noqa: E402
from Capabilities.Data.xuexitong import XuexitongSource  # noqa: E402

COOKIES = slot("xuexitong", "cookies")
MODULE = "Capabilities.Data.xuexitong.XuexitongSource"


def _work(**overrides) -> WorkItem:
    fields = dict(
        title="第一次作业",
        status="未提交",
        course="高等数学",
        left_time="",
        url="https://example.test/work",
        course_id="100",
        clazz_id="200",
        taskref_id="300",
        deadline_iso="",
    )
    fields.update(overrides)
    return WorkItem(**fields)


def _exam(**overrides) -> ExamItem:
    fields = dict(
        title="期中考试",
        status="未开始",
        time_left="",
        url="https://example.test/exam",
        course_id="100",
        class_id="200",
        taskref_id="400",
        expired=False,
        exam_start="",
        exam_end="",
        course_name="线性代数",
    )
    fields.update(overrides)
    return ExamItem(**fields)


class XuexitongSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")
        self.source = XuexitongSource(self.vault)
        self.cookies = CookieStore(self.vault)

    def _login(self):
        self.cookies.save(COOKIES, {"UID": "u1"})

    def test_status_reflects_cookie_presence(self):
        status = self.source.status()
        self.assertEqual(status["key"], "xuexitong")
        self.assertEqual(status["label"], "学习通")
        self.assertEqual(status["auth_kind"], "cookies")
        self.assertEqual(status["capabilities"], ["todo", "inbox", "courses"])
        self.assertFalse(status["ready"])
        self._login()
        self.assertTrue(self.source.ready())
        self.assertTrue(self.source.status()["ready"])

    def test_missing_cookies_raise_auth(self):
        with self.assertRaises(AuthRequired):
            self.source.check()
        with self.assertRaises(AuthRequired):
            self.source.pending_works()
        with self.assertRaises(AuthRequired):
            self.source.messages()

    def test_check_translates_session_error(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.check_session", side_effect=SessionAuthError("expired")):
            with self.assertRaises(AuthRequired) as ctx:
                self.source.check()
        self.assertIn("登录失效", str(ctx.exception))

    def test_check_network_error_is_upstream_not_expired(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.check_session", side_effect=SessionError("Network error")):
            with self.assertRaises(UpstreamError):
                self.source.check()

    def test_check_expiry_writeback_and_recovery(self):
        self._login()
        manager = AccountManager(self.vault)
        self.addCleanup(manager.close)
        accounts = Accounts(manager, self.vault)
        source = XuexitongSource(self.vault, accounts=manager)
        self.assertEqual(accounts.status("chaoxing"), "logged_in")
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.check_session", side_effect=SessionAuthError("result=0")):
            with self.assertRaises(AuthExpired):
                source.check()
        self.assertEqual(accounts.status("chaoxing"), "expired")
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.check_session"):
            source.check()
        self.assertEqual(accounts.status("chaoxing"), "logged_in")

    def test_check_ok(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.check_session") as check:
            self.source.check()
        check.assert_called_once()

    def test_check_detects_unauthorized_via_real_library(self):
        """真实 check_session 解析 result != 1 → AuthRequired。"""

        class Response:
            status_code = 200

            def json(self):
                return {"result": 0}

        class Session:
            def get(self, url, timeout=None):
                return Response()

        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=Session()):
            with self.assertRaises(AuthRequired):
                self.source.check()

    def test_pending_works_deadline_from_iso(self):
        self._login()
        item = _work(deadline_iso="2026-12-31T23:59:00")
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_pending_works", return_value=[item]):
            rows = self.source.pending_works()
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["deadline"], "2026-12-31T23:59:00")
        self.assertGreater(rows[0]["sort_key"], 0)
        self.assertEqual(rows[0]["taskref_id"], "300")

    def test_pending_works_deadline_from_left_time_and_include_done(self):
        self._login()
        item = _work(left_time="剩余3天")
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_pending_works", return_value=[item]) as fetch:
            rows = self.source.pending_works(include_done=True)
        fetch.assert_called_once()
        self.assertTrue(fetch.call_args.kwargs["include_done"])
        self.assertIsNotNone(rows[0]["deadline"])
        self.assertGreater(rows[0]["sort_key"], 0)

    def test_pending_exams_deadline_and_expired(self):
        self._login()
        exams = [
            _exam(exam_end="2026-12-31 23:59"),
            _exam(expired=True, time_left="已截止"),
        ]
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_pending_exams", return_value=exams) as fetch:
            rows = self.source.pending_exams(hide_expired=True, enrich_examnotes=True)
        kwargs = fetch.call_args.kwargs
        self.assertTrue(kwargs["hide_expired"])
        self.assertTrue(kwargs["enrich_examnotes"])
        self.assertEqual(rows[0]["deadline"], "2026-12-31T23:59:00")
        self.assertIsNone(rows[1]["deadline"])
        self.assertGreater(rows[1]["sort_key"], 3.25e10, "已截止排在正常条目之后")

    def test_fetch_error_is_upstream(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_pending_works", side_effect=SessionError("HTTP 500")):
            with self.assertRaises(UpstreamError) as ctx:
                self.source.pending_works()
        self.assertIn("读取失败", str(ctx.exception))

    def test_messages_rows(self):
        self._login()
        item = MessageItem(
            message_id="m1",
            title="通知",
            content="正文",
            sender="老师",
            sent_at="2026-12-01T08:00:00",
            unread=True,
            url="https://example.test/m1",
        )
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_messages", return_value=[item]) as fetch:
            rows = self.source.messages(limit=10)
        self.assertEqual(fetch.call_args.kwargs["limit"], 10)
        self.assertEqual(rows[0]["message_id"], "m1")
        self.assertTrue(rows[0]["unread"])

    def test_course_links_builds_and_excludes_ambiguous(self):
        self._login()
        courses = [
            Course("100", "200", "cpi1", "k1", "数学", "张老师"),
            Course("100", "200", "cpi2", "k2", "数学", "张老师"),
            Course("300", "400", "cpi3", "k3", "英语", "李老师"),
        ]
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_courses", return_value=courses):
            links = self.source.course_links()
        self.assertNotIn("100:200", links, "身份冲突的课程不猜")
        self.assertIn("courseid=300", links["300:400"]["work"])
        self.assertIn("pageHeader=9", links["300:400"]["exam"])

    def test_course_links_failure_returns_empty(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookies_file", return_value=object()), \
                patch(f"{MODULE}.fetch_courses", side_effect=SessionError("boom")):
            self.assertEqual(self.source.course_links(), {})


if __name__ == "__main__":
    unittest.main()
