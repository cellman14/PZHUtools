"""学习统计路由：信封、L1 标记、详情参数与后台刷新开关。"""
from __future__ import annotations

from Tests.Shell.support import ShellTestBase
from Shell.Http import STUDY_WORKER_KEY


SUMMARY = {
    "course_id": "c1",
    "class_id": "b1",
    "name": "合成课程",
    "task_total": 10,
    "task_done": 6,
    "task_percent": 60.0,
    "task_rank": 3,
    "class_size": 30,
    "sign_total": 4,
    "sign_attended": 3,
    "sign_absent": 1,
    "sign_percent": 75.0,
    "work_total": 5,
    "work_done": 4,
    "work_score": 88.5,
}


class FakeSource:
    def study_summaries(self) -> list[dict]:
        return [dict(SUMMARY)]

    def study_detail(self, course_id: str) -> dict:
        if course_id != "c1":
            raise ValueError(f"没有找到课程 {course_id}")
        return {
            "summary": dict(SUMMARY),
            "sign_records": [{
                "active_id": "a1", "name": "签到", "teacher": "张老师",
                "started_at": "2026-12-08 10:00:00", "status": "已签",
            }],
            "task_points": [{
                "chapter": "第一章", "label": "1.1", "name": "视频",
                "kind": "视频", "status": "已完成", "duration": "5分钟",
                "watched": "5分钟", "complete_time": "2026-12-01 20:00",
            }],
        }


class FakeWorker:
    def __init__(self) -> None:
        self.kicks = 0

    def kick(self) -> bool:
        self.kicks += 1
        return True


class StudyApiTest(ShellTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.sources.xuexitong = FakeSource()

    def test_overview_envelope_and_level(self):
        body = self.body(self.client.get("/api/data/study/overview"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertIsNone(body["data"]["scanned_at"])
        self.assertEqual(body["data"]["items"], [])

    def test_overview_reads_snapshot(self):
        self.capabilities.data._study.upsert(dict(SUMMARY))
        body = self.body(self.client.get("/api/data/study/overview"))
        self.assertEqual(len(body["data"]["items"]), 1)
        self.assertEqual(body["data"]["items"][0]["name"], "合成课程")
        self.assertEqual(body["data"]["level"], "L1")

    def test_detail_returns_nested_models(self):
        body = self.body(self.client.get("/api/data/study/c1"))
        data = body["data"]
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(data["summary"]["course_id"], "c1")
        self.assertEqual(data["sign_records"][0]["teacher"], "张老师")
        self.assertEqual(data["task_points"][0]["status"], "已完成")

    def test_unknown_course_is_bad_request(self):
        response = self.client.get("/api/data/study/missing")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_request")

    def test_refresh_without_worker_reports_not_started(self):
        body = self.body(self.client.post("/api/data/study/refresh"))
        self.assertFalse(body["data"]["started"])

    def test_refresh_kicks_worker(self):
        worker = FakeWorker()
        self.app.extensions[STUDY_WORKER_KEY] = worker
        body = self.body(self.client.post("/api/data/study/refresh"))
        self.assertTrue(body["data"]["started"])
        self.assertEqual(worker.kicks, 1)
