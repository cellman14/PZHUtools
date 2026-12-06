"""chaoxing 库：include_done 参数与作业截止时间解析。

这些是库级行为（不经过 App 门面）：默认只返回未完成项；开启后保留完成项；
详情页只把显式"截止时间"标签当截止时间，开始时间不能冒充。
"""
from __future__ import annotations

import sys
import unittest
from datetime import datetime
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from chaoxing.time_parse import parse_work_deadline_text  # noqa: E402
from chaoxing.works import fetch_pending_works  # noqa: E402


class LibraryIncludeDoneTest(unittest.TestCase):
    """library 的 include_done 参数：默认行为不变，开启后保留完成项。"""

    pending_html = ('<ul class="nav"><li data="/work/detail?courseId=1&clazzId=2&taskrefId=3">'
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
                text = LibraryIncludeDoneTest.pending_html
            return R()

    def test_works_include_done(self):
        default = fetch_pending_works(self.FakeSession())
        self.assertEqual([w.title for w in default], ["作业A"])
        everything = fetch_pending_works(self.FakeSession(), include_done=True)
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
        text = "作业 开始时间：11-03 11:06 共包含4道题目，其中单选题3道，多选题1道。"
        self.assertIsNone(parse_work_deadline_text(text, now=datetime(2026, 11, 3, 11, 30)))

    def test_explicit_deadline_is_parsed(self):
        text = "作业 第1、2章作业 开始时间：10-30 14:45 截止时间：11-07 14:45 共包含19道题目"
        self.assertEqual(
            parse_work_deadline_text(text, now=datetime(2026, 11, 3, 11, 30)),
            datetime(2026, 11, 7, 14, 45),
        )

    def test_unlabelled_datetime_is_not_a_deadline(self):
        self.assertIsNone(
            parse_work_deadline_text("作业 11-07 14:45 提交", now=datetime(2026, 11, 3))
        )

    def test_fetch_keeps_unknown_deadline_empty(self):
        detail = "<html><body>作业 开始时间：11-03 11:06 共包含4道题目</body></html>"
        rows = fetch_pending_works(self.FakeSession(detail))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].title, "作业A")
        self.assertEqual(rows[0].deadline_iso, "")


if __name__ == "__main__":
    unittest.main()
