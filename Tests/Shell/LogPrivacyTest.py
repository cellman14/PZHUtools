"""日志隐私：HTTP 请求与旧数据导入不把 L2 凭据或 L1 正文写进日志。"""
from __future__ import annotations

import io
import json
import logging
import unittest

from Tests.Shell.support import ShellTestBase

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Data import LegacyImport
from Kernel import Log, Sqlite

SECRET = "synthetic-cookie-value"
TOKEN = "synthetic-token-value"
L1_TITLE = "L1-SENTINEL-TITLE"
L1_BODY = "L1-SENTINEL-BODY-" + ("x" * 300)
L1_BODY_PREFIX = "L1-SENTINEL-BODY-"


class FakeXuexitong:
    """返回带 L1 标记的合成待办与消息。"""

    def ready(self) -> bool:
        return True

    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        return [
            {
                "title": L1_TITLE,
                "status": "未提交",
                "course": "数据结构",
                "url": "https://example.test/work/1",
                "taskref_id": "w1",
                "deadline": "2026-12-10T23:59:00+08:00",
            }
        ]

    def pending_exams(self, *, include_done: bool = False) -> list[dict]:
        return []

    def messages(self, *, limit: int = 50) -> list[dict]:
        return [
            {
                "message_id": "m1",
                "title": "合成通知",
                "sender": "教务处",
                "sent_at": "2026-12-05 09:00",
                "unread": True,
                "content": L1_BODY,
                "url": "https://example.test/m/1",
            }
        ][:limit]

    def courses(self) -> list:
        return []


class LogPrivacyTest(ShellTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.stream = io.StringIO()
        self.addCleanup(self._restore)
        Log.configure(level="debug", fmt="kv", stream=self.stream)
        self.sources.xuexitong = FakeXuexitong()

    def _restore(self) -> None:
        root = logging.getLogger("pzhutools")
        for handler in list(root.handlers):
            root.removeHandler(handler)
        root.setLevel(logging.NOTSET)
        root.propagate = True

    def _insert_audit(self, detail: str) -> None:
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    ("demo/tool", "http", "https://example.test", detail,
                     "2026-12-08T00:00:00+08:00"),
                )
        finally:
            conn.close()

    def test_http_logs_do_not_contain_secrets_or_l1_body(self):
        self.vault.write_payload(
            slot("xuexitong", "cookies"),
            {"cookies": {"SESSID": SECRET}, "saved_time": "2026-12-08T00:00:00+08:00"},
        )
        self._insert_audit(f"cookie={SECRET} token={TOKEN} password={SECRET}")

        status = self.body(self.client.get("/api/status"))
        todos = self.body(self.client.get("/api/data/todos"))
        messages = self.body(self.client.get("/api/data/messages"))
        self.body(self.client.get("/api/audit"))
        self.body(self.client.get(f"/api/data/messages?since={SECRET}"))

        self.assertEqual(status["data"]["accounts"]["chaoxing"], "logged_in")
        self.assertIn(L1_TITLE, json.dumps(todos, ensure_ascii=False))
        self.assertIn(L1_BODY_PREFIX, json.dumps(messages, ensure_ascii=False))

        logs = self.stream.getvalue()
        self.assertIn("http_request", logs, "访问日志应实际写出")
        for value in (SECRET, TOKEN, L1_TITLE, L1_BODY_PREFIX):
            self.assertNotIn(value, logs)

    def test_legacy_import_logs_only_counts(self):
        legacy = self.tmp / "legacy"
        feed = legacy / "feed"
        feed.mkdir(parents=True)
        (feed / "chaoxing_todo_2026-12.json").write_text(
            json.dumps(
                {
                    "items": [
                        {
                            "native_id": "n1",
                            "text": L1_BODY,
                            "state": {"status": "未提交"},
                        }
                    ]
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        db = self.tmp / "import.db"
        Sqlite.migrate(db)
        conn = Sqlite.connect(db)
        try:
            result = LegacyImport.migrate_legacy_json(
                conn,
                dirs={"feed": feed},
                timestamp="2026-12-08T00:00:00+08:00",
            )
        finally:
            conn.close()

        self.assertEqual(result.feed.added, 1)
        logs = self.stream.getvalue()
        self.assertIn("legacy_import_done", logs)
        self.assertNotIn(L1_BODY_PREFIX, logs)


if __name__ == "__main__":
    unittest.main()
