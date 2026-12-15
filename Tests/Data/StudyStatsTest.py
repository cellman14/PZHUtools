"""学习通官方统计解析器：令牌、摘要、签到明细与任务点分页。

夹具全部为合成数据，不读真实 Cookie，不发真实请求。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from typing import Any

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Adapters.chaoxing.courses import Course  # noqa: E402
from Adapters.chaoxing.session import SessionError  # noqa: E402
from Adapters.chaoxing.study_stats import (  # noqa: E402
    CaptchaRequired,
    StudyTokens,
    fetch_course_study,
    fetch_sign_records,
    fetch_study_tokens,
    fetch_task_points,
)

COURSE = Course("100000001", "200000001", "300000001", "k", "示例课程", "示例教师")


class Response:
    """最小响应替身。"""

    def __init__(self, status_code: int = 200, text: str = "", payload: Any = None) -> None:
        self.status_code = status_code
        self.text = text
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload


class Session:
    """按 URL 后缀返回预设响应的会话替身。"""

    def __init__(self, gets: dict[str, Response], posts: dict[str, Response] | None = None) -> None:
        self._gets = gets
        self._posts = posts or {}
        self.cookies = {"_uid": "999"}

    def get(self, url: str, **kwargs) -> Response:
        for suffix, response in self._gets.items():
            if url.endswith(suffix):
                return response
        raise AssertionError(f"unexpected GET {url}")

    def post(self, url: str, **kwargs) -> Response:
        for suffix, response in self._posts.items():
            if url.endswith(suffix):
                return response
        raise AssertionError(f"unexpected POST {url}")


PAGE = (
    '<html><input type="hidden" id="pEnc" value="abc123">'
    "<script>var jobEnc = 'def456';</script></html>"
)


class StudyTokensTest(unittest.TestCase):
    def test_tokens_are_parsed(self):
        tokens = fetch_study_tokens(Session({"/study-data/index": Response(text=PAGE)}), COURSE)
        self.assertEqual((tokens.p_enc, tokens.job_enc), ("abc123", "def456"))

    def test_session_error_page_is_rejected(self):
        page = "您长时间没有操作，或没有此页面访问权限"
        with self.assertRaises(SessionError):
            fetch_study_tokens(
                Session({"/study-data/index": Response(status_code=403, text=page)}), COURSE
            )

    def test_captcha_page_is_rejected(self):
        page = "<html><title>提示页面</title><p>【9010】操作异常，请输入图片中的验证码</p></html>"
        with self.assertRaises(CaptchaRequired):
            fetch_study_tokens(
                Session({"/study-data/index": Response(status_code=202, text=page)}), COURSE
            )

    def test_404_debug_page_is_rejected(self):
        page = "<html><body>404 mooc-statistics2-abc</body></html>"
        with self.assertRaises(CaptchaRequired):
            fetch_study_tokens(
                Session({"/study-data/index": Response(status_code=404, text=page)}), COURSE
            )


class CourseStudyTest(unittest.TestCase):
    def test_summary_maps_official_fields(self):
        session = Session(
            {
                "/study-data/job": Response(payload={
                    "data": {
                        "publishJobNum": 86, "job": 52, "jobPer": 60,
                        "jobRank": 35, "studentCount": 43,
                    }
                }),
                "/study-data/work": Response(payload={
                    "data": {"receivedNum": 14, "finishCount": 13, "workScore": "93.8"}
                }),
            },
            {
                "/study-data/sign": Response(payload={
                    "allCount": 2, "attendanceCount": 2,
                    "realAbsenceCount": 0, "signPer": 100.0,
                })
            },
        )
        row = fetch_course_study(session, COURSE, fetch_study_tokens(
            Session({"/study-data/index": Response(text=PAGE)}), COURSE
        ))
        self.assertEqual(row.task_total, 86)
        self.assertEqual(row.task_done, 52)
        self.assertEqual(row.task_percent, 60.0)
        self.assertEqual((row.task_rank, row.class_size), (35, 43))
        self.assertEqual((row.sign_total, row.sign_attended, row.sign_absent), (2, 2, 0))
        self.assertEqual((row.work_total, row.work_done, row.work_score), (14, 13, 93.8))

    def test_captcha_page_is_rejected(self):
        page = "【9010】操作异常，请输入图片中的验证码"
        session = Session({"/study-data/job": Response(status_code=202, text=page)})
        with self.assertRaises(CaptchaRequired):
            fetch_course_study(session, COURSE, StudyTokens("p", "j"))


class SignRecordTest(unittest.TestCase):
    def test_status_and_teacher_are_mapped(self):
        payload = {
            "result": 1,
            "data": {
                "list": [
                    {
                        "activeid": 1, "name": "第十次课签到", "creatorName": "张老师",
                        "starttime": "2026-12-08 10:05:33.911", "userStatus": 1,
                        "other_id": 2,
                    },
                    {
                        "activeid": 2, "name": "补签", "creatorName": "张老师",
                        "starttime": "2026-12-01 09:00:00", "userStatus": 2,
                        "other_id": 3,
                    },
                    {
                        "activeid": 3, "name": "签到", "creatorName": "李老师",
                        "starttime": "2026-11-24 14:00:00", "userStatus": 0,
                        "other_id": 4,
                    },
                    {
                        "activeid": 4, "name": "", "creatorName": "李老师",
                        "starttime": "2026-11-17 14:00:00", "userStatus": 1,
                    },
                ]
            },
        }
        rows = fetch_sign_records(
            Session({"/v2/apis/signStat/getActiveList": Response(payload=payload)}), COURSE
        )
        self.assertEqual([row.status for row in rows], ["已签", "代签", "缺勤", "已签"])
        self.assertEqual(rows[0].teacher, "张老师")
        self.assertEqual(rows[0].started_at, "2026-12-08 10:05:33")
        self.assertEqual([row.sign_type for row in rows], ["二维码签到", "手势签到", "位置签到", "签到"])
        self.assertEqual(rows[3].name, "签到")

    def test_no_sign_data_is_empty(self):
        payload = {"result": 0, "msg": None, "data": None, "errorMsg": "无此用户数据"}
        rows = fetch_sign_records(
            Session({"/v2/apis/signStat/getActiveList": Response(payload=payload)}), COURSE
        )
        self.assertEqual(rows, [])


class TaskPointTest(unittest.TestCase):
    def test_pages_are_followed(self):
        first = {
            "data": {
                "results": [{
                    "name": "第一章", "label": "1.1",
                    "list": [{
                        "name": "a.mp4", "type": "视频", "status": "未完成",
                        "intro": "5.6分钟", "completeTime": "-",
                        "list": [{"watchTimeStr": "0.0分钟"}],
                    }],
                }],
                "pageInfo": {"totalPage": 2},
            }
        }
        second = {
            "data": {
                "results": [{
                    "name": "第二章", "label": "2.1",
                    "list": [{
                        "name": "b.mp4", "type": "视频", "status": "已完成",
                        "intro": "4.0分钟", "completeTime": "2026-12-01 20:14",
                        "list": [{"watchTimeStr": "4.0分钟"}],
                    }],
                }],
                "pageInfo": {"totalPage": 2},
            }
        }
        calls: list[int] = []

        class PagedSession(Session):
            def get(self, url, **kwargs):
                calls.append(int(kwargs["params"]["page"]))
                return Response(payload=first if len(calls) == 1 else second)

        tokens = fetch_study_tokens(
            Session({"/study-data/index": Response(text=PAGE)}), COURSE
        )
        rows = fetch_task_points(PagedSession({}), COURSE, tokens)
        self.assertEqual(calls, [1, 2])
        self.assertEqual([row.chapter for row in rows], ["第一章", "第二章"])
        self.assertEqual(rows[0].complete_time, "")
        self.assertEqual(rows[1].complete_time, "2026-12-01 20:14")


if __name__ == "__main__":
    unittest.main()
