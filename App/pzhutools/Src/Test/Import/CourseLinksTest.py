"""Desktop navigation regression; all network and login IO is mocked."""
from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[5]
for path in (ROOT / "Library", ROOT / "App/pzhutools/Src", ROOT / "App/pzhutools/Data"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from requests import Timeout
from chaoxing.courses import Course, course_module_url
from chaoxing.exams import ExamItem
from chaoxing.session import SessionError
from chaoxing.works import WorkItem
from Import.ChaoxingImport import fetch_course_module_links

COURSES = [
    Course("100000001", "200000001", "300000001", "synthetic-key", "示例课程A", ""),
    Course("100000002", "200000002", "300000001", "synthetic-key", "示例课程B", ""),
    Course("100000003", "200000003", "300000001", "synthetic-key", "示例课程C", ""),
]


class CourseLinksTest(unittest.TestCase):
    def test_examples_and_another_course_both_modules(self):
        for course in COURSES + [Course("42", "43", "44", "", "其它课程", "")]:
            for kind, header in (("work", "8"), ("exam", "9")):
                with self.subTest(course=course.course_id, kind=kind):
                    parsed = urlparse(course_module_url(course, kind))
                    self.assertEqual(parsed.scheme, "https")
                    self.assertEqual(parsed.netloc, "mooc1.chaoxing.com")
                    self.assertEqual(parsed.path, "/visit/stucoursemiddle")
                    self.assertEqual(parse_qs(parsed.query), {
                        "courseid": [course.course_id], "clazzid": [course.class_id],
                        "cpi": [course.cpi], "ismooc2": ["1"], "v": ["2"],
                        "pageHeader": [header],
                    })

    def test_missing_identity_or_unknown_kind_has_no_link(self):
        for field in ("course_id", "class_id", "cpi"):
            for value in ("", "  ", None):
                self.assertEqual(course_module_url(replace(COURSES[0], **{field: value}), "work"), "")
        self.assertEqual(course_module_url(COURSES[0], "unknown"), "")

    def test_real_course_parser_degrades_malformed_payloads(self):
        for payload in ([], None, {"result": 1, "channelList": "bad"},
                        {"result": 1, "channelList": [None, {"content": "bad"},
                         {"content": {"course": {"data": [None]}}}]}):
            session = Mock()
            session.get.return_value.status_code = 200
            session.get.return_value.json.return_value = payload
            self.assertEqual(fetch_course_module_links(session), {})

    def test_real_course_parser_null_identity_disables_link(self):
        for missing in ("course_id", "class_id", "cpi"):
            session = Mock()
            session.get.return_value.status_code = 200
            session.get.return_value.json.return_value = {
                "result": 1, "channelList": [{
                    "cpi": None if missing == "cpi" else "3",
                    "content": {"id": None if missing == "class_id" else "2",
                                "course": {"data": [{"id": None if missing == "course_id" else "1"}]}}
                }]
            }
            links = fetch_course_module_links(session)
            self.assertTrue(links)
            self.assertTrue(all(not url for urls in links.values() for url in urls.values()))

    def test_query_values_are_encoded(self):
        course = replace(COURSES[0], cpi="a&x=1")
        query = parse_qs(urlparse(course_module_url(course, "work")).query)
        self.assertEqual(query["cpi"], ["a&x=1"])
        self.assertNotIn("x", query)

    @patch("Import.ChaoxingImport.fetch_courses", return_value=COURSES)
    def test_exact_pair_not_shared_cpi_or_name(self, fetch):
        session = Mock()
        links = fetch_course_module_links(session)
        fetch.assert_called_once_with(session)
        self.assertEqual(len(links), 3)
        for course in COURSES:
            self.assertEqual(links[(course.course_id, course.class_id)]["work"], course_module_url(course, "work"))
        self.assertNotIn((COURSES[0].course_id, "wrong-class"), links)

    def test_duplicate_conflicting_identity_is_not_chosen(self):
        with patch("Import.ChaoxingImport.fetch_courses", return_value=[COURSES[0], replace(COURSES[0], cpi="other")]):
            self.assertEqual(fetch_course_module_links(Mock()), {})
        with patch("Import.ChaoxingImport.fetch_courses", return_value=[COURSES[0], COURSES[0]]):
            self.assertEqual(len(fetch_course_module_links(Mock())), 1)

    def test_course_failure_disables_links(self):
        for error in (SessionError("expired"), Timeout("network")):
            with patch("Import.ChaoxingImport.fetch_courses", side_effect=error):
                self.assertEqual(fetch_course_module_links(Mock()), {})
        with patch("Import.ChaoxingImport.fetch_courses", return_value=[]):
            self.assertEqual(fetch_course_module_links(Mock()), {})


class PendingLinksApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from Boot import WebServer
        cls.web = WebServer
        cls.client = WebServer.app.test_client()

    def setUp(self):
        self.work = WorkItem("作业", "未提交", COURSES[0].name, "", "https://mooc1-api.chaoxing.com/work/detail?taskrefId=1", COURSES[0].course_id, COURSES[0].class_id, "1", "2099-01-02T12:00:00")
        self.exam = ExamItem("考试", "未开始", "", "https://mooc1-api.chaoxing.com/exam-ans/exam/phone/detail?taskrefId=2", COURSES[1].course_id, COURSES[1].class_id, "2", False, exam_end="2099-01-03 12:00:00", course_name=COURSES[1].name)
        for name, value in (("load_session_from_cookies_file", Mock()), ("check_session", None), ("fetch_pending_works", [self.work]), ("fetch_pending_exams", [self.exam])):
            patcher = patch.object(self.web, name, return_value=value)
            setattr(self, name, patcher.start())
            self.addCleanup(patcher.stop)

    @patch("Import.ChaoxingImport.fetch_courses", return_value=COURSES)
    def test_api_uses_desktop_links_without_mutating_scraper_urls(self, fetch):
        response = self.client.get("/api/pending")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertTrue(data["ok"])
        work, exam = data["items"]
        self.assertEqual(work["url"], course_module_url(COURSES[0], "work"))
        self.assertEqual(exam["url"], course_module_url(COURSES[1], "exam"))
        self.assertEqual(work["deadline_approx"], self.work.deadline_iso)
        self.assertEqual(exam["deadline_approx"], "2099-01-03T12:00:00")
        self.assertIn("mooc1-api", self.work.url)
        self.assertIn("/phone/", self.exam.url)
        self.fetch_pending_exams.assert_called_once_with(self.load_session_from_cookies_file.return_value, hide_expired=True, enrich_examnotes=True)
        fetch.assert_called_once()

    @patch("Import.ChaoxingImport.fetch_courses", return_value=COURSES)
    def test_tasks_without_deadline_are_retained(self, _fetch):
        self.fetch_pending_works.return_value = [
            WorkItem("无截止作业", "未提交", "", "", "", COURSES[0].course_id,
                     COURSES[0].class_id, "3", "")
        ]
        self.fetch_pending_exams.return_value = [
            ExamItem("无截止考试", "未开始", "", "", COURSES[1].course_id,
                     COURSES[1].class_id, "4", False, course_name="")
        ]
        data = self.client.get("/api/pending").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(len(data["items"]), 2, "无截止时间不等于已过期")
        for row in data["items"]:
            self.assertIsNone(row["deadline_approx"])
            self.assertEqual(row["left_raw"], "")

    @patch("Import.ChaoxingImport.fetch_courses", return_value=[])
    def test_expired_work_is_still_dropped(self, _fetch):
        self.fetch_pending_works.return_value = [
            WorkItem("已截止作业", "未提交", "", "", "", COURSES[0].course_id,
                     COURSES[0].class_id, "5", "2000-01-01T00:00:00")
        ]
        self.fetch_pending_exams.return_value = []
        self.assertEqual(self.client.get("/api/pending").get_json()["items"], [])

    def test_course_lookup_failure_or_mismatch_keeps_tasks_without_mobile_fallback(self):
        for result, error in (([], None), ([replace(COURSES[0], class_id="wrong-class")], None), (None, Timeout()), (None, SessionError())):
            with patch("Import.ChaoxingImport.fetch_courses", return_value=result, side_effect=error):
                data = self.client.get("/api/pending").get_json()
                self.assertTrue(data["ok"])
                self.assertEqual(len(data["items"]), 2)
                self.assertTrue(all(row["url"] == "" for row in data["items"]))

    @patch("Import.ChaoxingImport.fetch_courses")
    def test_empty_tasks_do_not_load_course_links(self, fetch):
        self.fetch_pending_works.return_value = []
        self.fetch_pending_exams.return_value = []
        self.assertEqual(self.client.get("/api/pending").get_json()["items"], [])
        fetch.assert_not_called()

    def test_existing_session_error_still_returns_401(self):
        self.check_session.side_effect = SessionError("expired")
        response = self.client.get("/api/pending")
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.get_json()["need_qr_refresh"])
        self.fetch_pending_works.assert_not_called()


if __name__ == "__main__":
    unittest.main()
