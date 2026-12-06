"""待办与消息 API：桌面入口链接与截止过滤。

Data 门面用假对象注入，不碰网络、Cookie 或真实抓取。
"""
from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from chaoxing.courses import Course, course_module_url  # noqa: E402
from Core.exceptions import AuthRequired, UpstreamError  # noqa: E402
from Tests.support import AppTestBase  # noqa: E402

COURSES = [
    Course("100000001", "200000001", "300000001", "synthetic-key", "示例课程A", ""),
    Course("100000002", "200000002", "300000001", "synthetic-key", "示例课程B", ""),
]

WORK = {
    "title": "作业",
    "status": "未提交",
    "course": COURSES[0].name,
    "url": "https://mooc1-api.chaoxing.com/work/detail?taskrefId=1",
    "left_time": "",
    "deadline": "2099-01-02T12:00:00",
    "sort_key": 4_070_983_200.0,
    "course_id": COURSES[0].course_id,
    "clazz_id": COURSES[0].class_id,
}
EXAM = {
    "title": "考试",
    "status": "未开始",
    "course_name": COURSES[1].name,
    "expired": False,
    "url": "https://mooc1-api.chaoxing.com/exam-ans/exam/phone/detail?taskrefId=2",
    "time_left": "",
    "exam_start": None,
    "exam_end": "2099-01-03 12:00:00",
    "deadline": "2099-01-03T12:00:00",
    "sort_key": 4_070_169_600.0,
    "course_id": COURSES[1].course_id,
    "class_id": COURSES[1].class_id,
}


class FakeXuexitong:
    def __init__(self) -> None:
        self.works: list[dict] = []
        self.exams: list[dict] = []
        self.links: dict[str, dict[str, str]] = {}
        self.check_error: Exception | None = None
        self.works_error: Exception | None = None
        self.links_error: Exception | None = None
        self.message_rows: list[dict] = []
        self.messages_error: Exception | None = None
        self.works_calls = 0
        self.links_calls = 0
        self.exams_kwargs: dict | None = None
        self.messages_limit: int | None = None

    def check(self) -> None:
        if self.check_error is not None:
            raise self.check_error

    def pending_works(self, **kwargs) -> list[dict]:
        self.works_calls += 1
        if self.works_error is not None:
            raise self.works_error
        return self.works

    def pending_exams(self, **kwargs) -> list[dict]:
        self.exams_kwargs = kwargs
        return self.exams

    def course_links(self) -> dict[str, dict[str, str]]:
        self.links_calls += 1
        if self.links_error is not None:
            raise self.links_error
        return self.links

    def messages(self, *, limit: int = 50) -> list[dict]:
        self.messages_limit = limit
        if self.messages_error is not None:
            raise self.messages_error
        return self.message_rows


class PendingApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.fake = FakeXuexitong()
        self.data.xuexitong = self.fake
        self.work = dict(WORK)
        self.exam = dict(EXAM)
        self.fake.works = [self.work]
        self.fake.exams = [self.exam]
        self.fake.links = {
            f"{COURSES[0].course_id}:{COURSES[0].class_id}": {
                "work": course_module_url(COURSES[0], "work"),
                "exam": course_module_url(COURSES[0], "exam"),
            },
            f"{COURSES[1].course_id}:{COURSES[1].class_id}": {
                "work": course_module_url(COURSES[1], "work"),
                "exam": course_module_url(COURSES[1], "exam"),
            },
        }

    def test_api_uses_course_links_without_mutating_scraper_urls(self):
        response = self.client.get("/api/pending")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        rows = {row["type"]: row for row in data["items"]}
        work, exam = rows["work"], rows["exam"]
        self.assertEqual(work["url"], course_module_url(COURSES[0], "work"))
        self.assertEqual(exam["url"], course_module_url(COURSES[1], "exam"))
        self.assertEqual(work["deadline_approx"], self.work["deadline"])
        self.assertEqual(exam["deadline_approx"], "2099-01-03T12:00:00")
        self.assertIn("mooc1-api", self.work["url"], "门面行本身不被修改")
        self.assertIn("/phone/", self.exam["url"])
        self.assertEqual(
            self.fake.exams_kwargs,
            {"hide_expired": True, "enrich_examnotes": True},
        )

    def test_tasks_without_deadline_are_retained(self):
        self.fake.works = [
            {**self.work, "title": "无截止作业", "deadline": None, "sort_key": None}
        ]
        self.fake.exams = [
            {**self.exam, "title": "无截止考试", "deadline": None, "sort_key": None}
        ]
        data = self.client.get("/api/pending").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["items"]), 2, "无截止时间不等于已过期")
        for row in data["items"]:
            self.assertIsNone(row["deadline_approx"])
            self.assertEqual(row["left_raw"], "")

    def test_expired_work_is_still_dropped(self):
        self.fake.works = [
            {**self.work, "title": "已截止作业", "deadline": "2000-01-01T00:00:00"}
        ]
        self.fake.exams = []
        self.assertEqual(self.client.get("/api/pending").get_json()["items"], [])

    def test_course_lookup_failure_or_mismatch_keeps_tasks_without_mobile_fallback(self):
        mismatched = {
            f"{COURSES[0].course_id}:wrong-class": {
                "work": course_module_url(COURSES[0], "work"),
                "exam": course_module_url(COURSES[0], "exam"),
            }
        }
        for links in ({}, mismatched):
            with self.subTest(links=links):
                self.fake.links = links
                data = self.client.get("/api/pending").get_json()
                self.assertTrue(data["ok"])
                self.assertEqual(len(data["items"]), 2)
                self.assertTrue(all(row["url"] == "" for row in data["items"]))

    def test_empty_tasks_do_not_load_course_links(self):
        self.fake.works = []
        self.fake.exams = []
        self.assertEqual(self.client.get("/api/pending").get_json()["items"], [])
        self.assertEqual(self.fake.links_calls, 0)

    def test_existing_session_error_still_returns_401(self):
        self.fake.check_error = AuthRequired("expired")
        response = self.client.get("/api/pending")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["need_qr_refresh"])
        self.assertEqual(self.fake.works_calls, 0)

    def test_course_links_failure_is_502(self):
        self.fake.links_error = UpstreamError("课程列表读取失败")
        response = self.client.get("/api/pending")
        self.assertEqual(response.status_code, 502)
        self.assertIn("课程列表", response.get_json()["error"])


class MessagesApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.fake = FakeXuexitong()
        self.data.xuexitong = self.fake

    def test_messages_success_and_limit_clamped(self):
        self.fake.message_rows = [{"message_id": "m1", "title": "通知"}]
        data = self.client.get("/api/messages?limit=999").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["items"][0]["message_id"], "m1")
        self.assertEqual(self.fake.messages_limit, 100)

    def test_messages_upstream_error_is_502(self):
        self.fake.messages_error = UpstreamError("通知接口改版")
        response = self.client.get("/api/messages")
        self.assertEqual(response.status_code, 502)
        self.assertTrue(response.get_json()["source_unavailable"])


if __name__ == "__main__":
    unittest.main()
