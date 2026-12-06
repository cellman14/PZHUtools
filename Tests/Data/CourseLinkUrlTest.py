"""课程桌面入口 URL 的纯函数语义：查询参数形状、身份缺失与编码。"""
from __future__ import annotations

import sys
import unittest
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from chaoxing.courses import Course, course_module_url  # noqa: E402

COURSES = [
    Course("100000001", "200000001", "300000001", "synthetic-key", "示例课程A", ""),
    Course("100000002", "200000002", "300000001", "synthetic-key", "示例课程B", ""),
    Course("100000003", "200000003", "300000001", "synthetic-key", "示例课程C", ""),
]


class CourseModuleUrlTest(unittest.TestCase):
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
                self.assertEqual(
                    course_module_url(replace(COURSES[0], **{field: value}), "work"), ""
                )
        self.assertEqual(course_module_url(COURSES[0], "unknown"), "")

    def test_query_values_are_encoded(self):
        course = replace(COURSES[0], cpi="a&x=1")
        query = parse_qs(urlparse(course_module_url(course, "work")).query)
        self.assertEqual(query["cpi"], ["a&x=1"])
        self.assertNotIn("x", query)


if __name__ == "__main__":
    unittest.main()
