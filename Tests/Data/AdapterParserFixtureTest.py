"""适配器解析夹具：课表与官网公告的纯解析路径。

夹具是合成的 HTML，只保留解析器依赖的结构与字段，不包含真实账号、Cookie
或上游抓包内容。登录与业务门面的等价性由 ``Tests/Data`` 下的其他用例覆盖；
这里钉死「HTML → 记录」这一层，并统一从 Boot 入站面调用，防止改版或重构时
静默丢失字段。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Adapters.jwci.Src.Boot.JwciBoot import (  # noqa: E402
    parse_exam_schedule,
    parse_experimental_schedule,
    parse_grades,
    parse_theory_schedule,
)
from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import (  # noqa: E402
    fetch_detail,
    fetch_list_page,
)

FIXTURES = Path(__file__).resolve().parents[1] / "Fixtures"


def fixture(relative: str) -> str:
    return (FIXTURES / relative).read_text(encoding="utf-8")


class StaticClient:
    """只返回一份合成 HTML 的假客户端，不碰网络。"""

    def __init__(self, html: str) -> None:
        self.html = html

    def get_text(self, url: str, referer: str | None = None) -> str:
        return self.html


class JwciParserFixtureTest(unittest.TestCase):
    def test_theory_schedule_keeps_course_fields(self):
        courses = parse_theory_schedule(fixture("jwci/theory.html"))

        self.assertEqual(len(courses), 1)
        course = courses[0]
        self.assertEqual(course.semester, "2026-2027-1")
        self.assertEqual((course.day_index, course.day), (1, "星期一"))
        self.assertEqual((course.period, course.time), ("第一节", "08:00-09:40"))
        self.assertEqual(course.course, "高等数学")
        self.assertEqual(course.teacher, "张老师")
        self.assertEqual(course.weeks, "1-16周")
        self.assertEqual(course.room, "A101")

    def test_experimental_schedule_keeps_session_fields(self):
        sessions = parse_experimental_schedule(fixture("jwci/experimental.html"))

        self.assertEqual(len(sessions), 1)
        session = sessions[0]
        self.assertEqual(session.semester, "2026-2027-1")
        self.assertEqual((session.week, session.day_index, session.day), (3, 1, "星期一"))
        self.assertEqual((session.period, session.time), ("第一节", "08:00-09:40"))
        self.assertEqual(session.course, "物理实验")
        self.assertEqual(session.experiment, "示波器")
        self.assertEqual(session.class_name, "1班")
        self.assertEqual(session.course_code, "12345678")
        self.assertEqual(session.room, "A101")
        self.assertEqual(session.sections, "01-02")


    def test_exam_schedule_keeps_fields_and_sorts(self):
        exams = parse_exam_schedule(
            fixture("jwci/exams.html"), semester="2026-2027-1"
        )

        self.assertEqual([exam.course for exam in exams], ["高等数学期末", "算法设计与分析"])
        first = exams[0]
        self.assertEqual(first.identifier, "11")
        self.assertEqual(first.date, "2026-12-23")
        self.assertEqual((first.start, first.end), ("15:00", "17:00"))
        self.assertEqual((first.room, first.seat), ("2-114", "23"))
        self.assertEqual(first.semester, "2026-2027-1")

    def test_exam_schedule_uses_course_name_not_code_column(self):
        html = """
        <table id="dataList"><thead><tr>
          <th>序号</th><th>课程代码</th><th>课程名称</th><th>考试时间</th>
          <th>考场</th><th>座位号</th><th>考试性质</th>
        </tr></thead><tbody>
          <tr><td>1</td><td>202000343</td><td>数学建模</td>
          <td>2026-12-23 15:00~16:59</td><td>2-114</td><td>23</td><td>期末</td></tr>
        </tbody></table>
        """
        exams = parse_exam_schedule(html, semester="2026-2027-1")

        self.assertEqual(len(exams), 1)
        exam = exams[0]
        self.assertEqual(exam.course, "数学建模")
        self.assertEqual(exam.identifier, "1")
        self.assertEqual((exam.date, exam.start, exam.end), ("2026-12-23", "15:00", "16:59"))
        self.assertEqual((exam.room, exam.seat), ("2-114", "23"))

    def test_exam_schedule_skips_empty_table(self):
        html = '<table id="dataList"><tr><td colspan="10">未查询到数据</td></tr></table>'
        self.assertEqual(parse_exam_schedule(html), [])

    def test_exam_schedule_skips_bad_rows(self):
        html = """
        <table id="dataList"><tbody>
          <tr><td>1</td><td>无日期</td><td>不是日期</td><td>09:00</td><td>11:00</td><td>A1</td><td>1</td></tr>
        </tbody></table>
        """
        self.assertEqual(parse_exam_schedule(html), [])

    def test_grades_keep_fields_and_skip_bad_rows(self):
        grades = parse_grades(fixture("jwci/grades.html"))

        self.assertEqual([row.course for row in grades], ["程序设计基础", "综合实训"])
        first = grades[0]
        self.assertEqual(first.identifier, "1")
        self.assertEqual(first.semester, "2025-2026-1")
        self.assertEqual(first.course_code, "201901057")
        self.assertEqual(first.score, "84")
        self.assertEqual((first.credits, first.hours, first.gpa), (3.5, 56.0, 2.2))
        self.assertEqual((first.assessment, first.exam_type), ("考试", "正常考试"))
        self.assertEqual((first.attribute, first.category), ("必修", "学科基础"))
        self.assertEqual(grades[1].score, "良")
        self.assertEqual(grades[1].gpa, 0.0)

    def test_grades_empty_table(self):
        html = '<table id="dataList"><tr><td colspan="14">未查询到数据</td></tr></table>'
        self.assertEqual(parse_grades(html), [])

    def test_grades_map_headers_by_name(self):
        html = """
        <table id="dataList"><tr>
          <th>课程性质</th><th>课程名称</th><th>开课学期</th><th>成绩</th><th>学分</th>
        </tr><tr>
          <td>通识必修</td><td>合成课程</td><td>2026-2027-1</td><td>91</td><td>2</td>
        </tr></table>
        """
        grades = parse_grades(html)
        self.assertEqual(len(grades), 1)
        self.assertEqual(grades[0].course, "合成课程")
        self.assertEqual(grades[0].semester, "2026-2027-1")
        self.assertEqual(grades[0].category, "通识必修")
        self.assertEqual(grades[0].credits, 2.0)


class BoardParserFixtureTest(unittest.TestCase):
    def test_list_keeps_identity_department_and_date(self):
        rows, total_pages = fetch_list_page(
            StaticClient(fixture("pzhunews/board_list.html")), "board", 1
        )

        self.assertEqual(total_pages, 2)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["channel"], "board")
        self.assertEqual(row["native_id"], "123")
        self.assertEqual(row["title"], "合成公告")
        self.assertEqual(row["department"], "宣传部")
        self.assertEqual(row["published_at"], "2026-12-05")
        self.assertTrue(row["date_estimated"])
        self.assertEqual(
            row["url"],
            "https://board.pzhu.cn/content.jsp?urltype=news.NewsContentUrl"
            "&wbtreeid=1&wbnewsid=123",
        )

    def test_detail_keeps_content_and_attachment(self):
        detail = fetch_detail(
            StaticClient(fixture("pzhunews/board_detail.html")),
            "board",
            {"url": "https://example.test/x", "list_url": "https://example.test/list"},
        )

        self.assertEqual(detail["title"], "合成公告")
        self.assertEqual(detail["published_at"], "2026-12-05")
        self.assertEqual(detail["source"], "宣传部")
        self.assertIn("合成正文", detail["content_text"])
        self.assertEqual(detail["status"], "ok")
        self.assertEqual(
            detail["attachments"],
            [
                {
                    "name": "通知.pdf",
                    "url": "https://example.test/attach/notice.pdf",
                    "ext": "pdf",
                }
            ],
        )

    def test_detail_keeps_inline_text_together(self):
        html = """
        <div id="vsb_content">
          <p>共<span>262</span>人参加，详见<span>附件</span>。</p>
          <p>第二段正文</p>
        </div>
        """

        detail = fetch_detail(
            StaticClient(html),
            "board",
            {"url": "https://example.test/x", "list_url": "https://example.test/list"},
        )

        self.assertIn("共262人参加，详见附件。", detail["content_text"])
        self.assertIn("第二段正文", detail["content_text"])


class NewsParserFixtureTest(unittest.TestCase):
    def test_list_keeps_identity_summary_and_label(self):
        rows, total_pages = fetch_list_page(
            StaticClient(fixture("pzhunews/news_list.html")), "pdyw", 1
        )

        self.assertEqual(total_pages, 2)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["channel"], "pdyw")
        self.assertEqual(row["native_id"], "1471/113821")
        self.assertEqual(row["title"], "合成要闻")
        self.assertEqual(row["summary"], "合成摘要")
        self.assertEqual(row["published_at"], "2026-12-05")
        self.assertEqual(row["label"], "攀大要闻")
        self.assertEqual(row["url"], "https://www.pzhu.cn/info/1471/113821.htm")

    def test_detail_keeps_source_author_and_content(self):
        detail = fetch_detail(
            StaticClient(fixture("pzhunews/news_detail.html")),
            "pdyw",
            {"url": "https://example.test/x", "list_url": "https://example.test/list"},
        )

        self.assertEqual(detail["title"], "合成要闻")
        self.assertEqual(detail["published_at"], "2026-12-05")
        self.assertEqual(detail["source"], "宣传部")
        self.assertEqual(detail["author"], "张三")
        self.assertIn("合成正文", detail["content_text"])
        self.assertEqual(detail["status"], "ok")


if __name__ == "__main__":
    unittest.main()
