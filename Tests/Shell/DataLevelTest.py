"""数据级别：全部数据端点、模型标记与 L2 凭据的出站边界。

P0.7 的数据级别守护分三层：

- 模型层：每个能力模型都带 ``level``，默认值与设计第 4 节一致；
- HTTP 层：``/api/data/*`` 的 ``meta.level`` 与条目的 ``level`` 一致；
- 出站层：``/api/status``、``/api/audit`` 与数据响应都不出现 L2 凭据键。

夹具全部为合成数据，不读取真实 vault 或上游响应。
"""
from __future__ import annotations

import json
import unittest
from dataclasses import fields
from types import SimpleNamespace

from Tests.Shell.support import ShellTestBase

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Data.Archive import Archive
from Capabilities.Data.RefreshWorker import RefreshWorker
from Kernel import Sqlite
from Models import Course, Exam, Grade, Level, Message, News, ProviderInfo, Schedule, Term, Todo

L1_ENDPOINTS = (
    "/api/data/todos",
    "/api/data/messages",
    "/api/data/schedule",
    "/api/data/courses",
    "/api/data/exams",
    "/api/data/grades",
)
L0_ENDPOINTS = (
    "/api/data/news",
    "/api/data/calendar",
)
ALL_DATA_ENDPOINTS = L1_ENDPOINTS + L0_ENDPOINTS

#: 键名命中这些词就视为 L2 泄露；``auth``（凭据类型）与 ``accounts``（状态）不算。
_SECRET_WORDS = (
    "cookie",
    "token",
    "password",
    "passwd",
    "secret",
    "credential",
    "authorization",
)


def _secret_keys(value: object) -> set[str]:
    """递归收集响应里命中 L2 关键词的键名。"""
    found: set[str] = set()
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = str(key).lower()
            if any(word in lowered for word in _SECRET_WORDS):
                found.add(str(key))
            found |= _secret_keys(child)
    elif isinstance(value, list):
        for child in value:
            found |= _secret_keys(child)
    return found


class DataLevelModelTest(unittest.TestCase):
    """模型契约：级别只有 L0/L1，L2 不进入能力层。"""

    def test_level_type_has_no_l2(self):
        self.assertEqual(set(Level.__args__), {"L0", "L1"})

    def test_leveled_models_default_to_design_levels(self):
        expected = {
            Todo: "L1",
            Message: "L1",
            Course: "L1",
            Exam: "L1",
            Grade: "L1",
            Schedule: "L1",
            News: "L0",
            Term: "L0",
        }
        for model, level in expected.items():
            field = next(item for item in fields(model) if item.name == "level")
            self.assertEqual(field.default, level, model.__name__)

    def test_provider_info_exposes_no_credentials(self):
        self.assertEqual(
            {item.name for item in fields(ProviderInfo)},
            {"id", "label", "auth"},
        )


class FakeXuexitong:
    """只返回合成行的学习通门面。"""

    def ready(self) -> bool:
        return True

    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        return [
            {
                "title": "合成作业",
                "status": "未提交",
                "course": "数据结构",
                "url": "https://example.test/work/1",
                "taskref_id": "w1",
                "deadline": "2026-12-10T23:59:00+08:00",
            }
        ]

    def pending_exams(
        self, *, include_done: bool = False, hide_expired: bool = False
    ) -> list[dict]:
        rows = [
            {
                "title": "合成考试",
                "status": "未开始",
                "course_name": "编译原理",
                "url": "https://example.test/exam/1",
                "taskref_id": "e1",
                "deadline": "2026-12-12T09:00:00+08:00",
            },
            {
                "title": "已结束考试",
                "status": "未交",
                "course_name": "国防教育",
                "url": "https://example.test/exam/old",
                "taskref_id": "e-old",
                "expired": True,
                "deadline": None,
            },
        ]
        return [row for row in rows if not (hide_expired and row.get("expired"))]

    def course_links(self) -> dict:
        return {}

    def messages(self, *, limit: int = 50) -> list[dict]:
        return [
            {
                "message_id": "m1",
                "title": "合成通知",
                "sender": "教务处",
                "sent_at": "2026-12-05 09:00",
                "unread": True,
                "content": "合成正文",
                "url": "https://example.test/m/1",
            }
        ][:limit]

    def courses(self) -> list:
        return [
            SimpleNamespace(
                course_id="c1", class_id="k1", name="数据结构", teacher="张老师"
            )
        ]


class FakeWecom:
    """只返回一份合成课表的智行门面。"""

    def ready(self) -> bool:
        return True

    def term_overview(self) -> dict:
        return {
            "semester": "2026-2027-1",
            "week1_monday": "2026-09-07",
            "rows": [
                {
                    "week": 3,
                    "day_index": 1,
                    "date": "2026-09-22",
                    "time": "08:00-09:40",
                    "period": "1-2",
                    "title": "合成课程",
                    "location": "A101",
                }
            ],
        }


class FakeAcademic:
    """只返回一份合成考试安排的教务门面。"""

    def ready(self) -> bool:
        return True

    def fetch_exams(self, semester: str) -> dict:
        return {
            "semester": semester,
            "exams": [
                {
                    "identifier": "11",
                    "course": "合成考试安排",
                    "date": "2026-12-23",
                    "start": "15:00",
                    "end": "17:00",
                    "room": "2-114",
                    "seat": "23",
                }
            ],
        }

    def fetch_grades(self) -> dict:
        return {
            "grades": [
                {
                    "identifier": "1",
                    "semester": "2025-2026-1",
                    "course_code": "C1",
                    "course": "合成课程成绩",
                    "score": "88",
                    "credits": 3.0,
                    "gpa": 3.6,
                    "category": "学科基础",
                }
            ],
        }


class FakeNews:
    """公告已由用例直接写库，这里只返回空增量。"""

    def run(self) -> dict:
        return {"added": 0, "channels": {}}


class DataLevelApiTest(ShellTestBase):
    def setUp(self) -> None:
        super().setUp()
        # Data 持有 DataSources 的引用；替换门面即可喂入合成数据。
        self.sources.xuexitong = FakeXuexitong()
        self.sources.wecom = FakeWecom()
        self.sources.academic = FakeAcademic()
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO news (id, channel, native_id, title, url,"
                    " published_at, department, status, summary, fetched_at)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        "board:n1",
                        "board",
                        "n1",
                        "合成公告",
                        "https://example.test/news/1",
                        "2026-12-05T10:00:00+08:00",
                        "宣传部",
                        "ok",
                        "合成摘要",
                        "2026-12-08T10:00:00+08:00",
                    ),
                )
        finally:
            conn.close()
        # 数据端点只读快照：先让后台刷新器按合成门面写一轮。
        worker = RefreshWorker(
            self.sources,
            archive=Archive(self.db),
            store=self.capabilities.refresh_store,
            snapshot=self.capabilities.snapshot,
            news=FakeNews(),
        )
        for result in worker.run():
            self.assertTrue(result["ok"], result)

    def test_all_data_endpoints_declare_design_levels(self):
        for path in L1_ENDPOINTS:
            body = self.body(self.client.get(path))
            self.assertEqual(body["meta"]["level"], "L1", path)
        for path in L0_ENDPOINTS:
            body = self.body(self.client.get(path))
            self.assertEqual(body["meta"]["level"], "L0", path)

    def test_items_carry_the_same_level_as_their_envelope(self):
        for path in ALL_DATA_ENDPOINTS:
            body = self.body(self.client.get(path))
            if isinstance(body["data"], list):
                # 校历当前没有上游来源，按设计返回空表。
                if not body["data"]:
                    self.assertEqual(path, "/api/data/calendar")
                    continue
                items = body["data"]
            else:
                items = [body["data"]]
            for item in items:
                self.assertEqual(item["level"], body["meta"]["level"], path)

    def test_expired_exams_are_absent_from_the_default_todo_list(self):
        body = self.body(self.client.get("/api/data/todos"))
        titles = [item["title"] for item in body["data"]]
        self.assertIn("合成考试", titles)
        self.assertNotIn("已结束考试", titles)

        history = self.body(self.client.get("/api/data/todos?include_done=1"))
        self.assertIn("已结束考试", [item["title"] for item in history["data"]])

    def test_all_data_responses_are_free_of_credential_keys(self):
        for path in ALL_DATA_ENDPOINTS:
            body = self.body(self.client.get(path))
            self.assertEqual(_secret_keys(body), set(), path)

    def test_status_reports_login_state_without_cookie_values(self):
        self.vault.write_payload(
            slot("xuexitong", "cookies"),
            {
                "cookies": {"SESSID": "synthetic-cookie-value"},
                "saved_time": "2026-12-08T00:00:00+08:00",
            },
        )
        response = self.client.get("/api/status")
        body = self.body(response)
        self.assertEqual(body["data"]["accounts"]["chaoxing"], "logged_in")
        self.assertNotIn(
            "synthetic-cookie-value", json.dumps(body, ensure_ascii=False)
        )
        self.assertEqual(_secret_keys(body), set(), "/api/status")

    def test_audit_scrubs_secret_values(self):
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at)"
                    " VALUES (?, ?, ?, ?, ?)",
                    (
                        "demo/tool",
                        "http",
                        "https://example.test",
                        "cookie=SESSID123 token=abc456 password=hunter2",
                        "2026-12-08T00:00:00+08:00",
                    ),
                )
        finally:
            conn.close()
        body = self.body(self.client.get("/api/audit"))
        text = json.dumps(body, ensure_ascii=False)
        for secret in ("SESSID123", "abc456", "hunter2"):
            self.assertNotIn(secret, text)
        self.assertEqual(_secret_keys(body), set(), "/api/audit")
