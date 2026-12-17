"""学习统计路由：信封、L1 标记、选课、扫描与详情刷新。"""
from __future__ import annotations

from types import SimpleNamespace

from Kernel.exceptions import CaptchaRequired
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
    "ended": False,
}
SIGN = {
    "active_id": "a1", "name": "签到", "teacher": "张老师",
    "started_at": "2026-12-08 10:00:00", "status": "已签", "sign_type": "二维码签到",
}


class FakeSource:
    def __init__(self) -> None:
        self.rows = [dict(SUMMARY)]

    def courses(self):
        return [SimpleNamespace(
            course_id="c1", class_id="b1", name="合成课程", teacher="张老师", state=0
        )]

    def study_summaries(self, only=None, progress=None):
        if progress is not None:
            progress(1, 1, "合成课程")
        return [dict(row) for row in self.rows]

    def study_batch(self, course_ids, progress=None):
        if progress is not None:
            progress(1, 1, "合成课程")
        return [{"summary": dict(row), "sign_records": [dict(SIGN)]} for row in self.rows]

    def study_detail(self, course_id: str):
        if course_id != "c1":
            raise ValueError(f"没有找到课程 {course_id}")
        return {
            "summary": dict(SUMMARY),
            "sign_records": [dict(SIGN)],
            "task_points": [{
                "chapter": "第一章", "label": "1.1", "name": "视频",
                "kind": "视频", "status": "已完成", "duration": "5分钟",
                "watched": "5分钟", "complete_time": "2026-12-01 20:00",
            }],
        }

    def study_signs(self, course_id: str):
        return {"course_id": course_id, "class_id": "b1", "name": "合成课程",
                "sign_records": [dict(SIGN)]}


class CaptchaSource(FakeSource):
    def study_detail(self, course_id: str):
        raise CaptchaRequired("学习通要求验证码")


class FallbackSource(FakeSource):
    def study_detail(self, course_id: str):
        raise CaptchaRequired("学习通要求验证码")


class FakeWorker:
    def __init__(self) -> None:
        self.kicks = 0
        self.all_kicks = 0

    def kick(self) -> bool:
        self.kicks += 1
        return True

    def kick_all(self) -> bool:
        self.all_kicks += 1
        return True

    def status(self) -> dict:
        return {
            "running": False, "scanning": False, "scope": None, "last_scope": None,
            "done": 0, "total": 0, "course": None, "last_run": None,
        }


class StudyApiTest(ShellTestBase):
    def setUp(self) -> None:
        super().setUp()
        self.sources.xuexitong = FakeSource()

    def _track(self):
        self.sources.xuexitong.study_summaries()
        self.capabilities.data._study.replace([dict(SUMMARY)])
        return self.client.put("/api/data/study/tracked", json={"course_ids": ["c1"]})

    def test_overview_envelope_and_level(self):
        body = self.body(self.client.get("/api/data/study/overview"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertIsNone(body["data"]["scanned_at"])
        self.assertEqual(body["data"]["items"], [])

    def test_candidates_are_l1_and_classified(self):
        self.sources.xuexitong.study_summaries()
        self.capabilities.data._study.replace([dict(SUMMARY)])
        body = self.body(self.client.get("/api/data/study/candidates"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(body["data"][0]["name"], "合成课程")
        self.assertEqual(body["data"][0]["level"], "L1")

    def test_overview_only_contains_tracked_courses(self):
        self._track()
        body = self.body(self.client.get("/api/data/study/overview"))
        self.assertEqual(len(body["data"]["items"]), 1)
        self.assertEqual(body["data"]["items"][0]["name"], "合成课程")

    def test_tracked_rejects_unknown_course(self):
        self.sources.xuexitong.study_summaries()
        self.capabilities.data._study.replace([dict(SUMMARY)])
        response = self.client.put("/api/data/study/tracked", json={"course_ids": ["missing"]})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json()["error"]["code"], "invalid_request")

    def test_scan_and_status_routes(self):
        worker = FakeWorker()
        self.app.extensions[STUDY_WORKER_KEY] = worker
        body = self.body(self.client.post("/api/data/study/scan"))
        self.assertTrue(body["data"]["started"])
        self.assertEqual(worker.all_kicks, 1)
        status = self.body(self.client.get("/api/data/study/status"))
        self.assertFalse(status["data"]["confirmed"])
        self.assertEqual(status["data"]["tracked"], 0)

    def test_detail_returns_nested_models(self):
        self._track()
        self.capabilities.data._study.save_detail("c1", [dict(SIGN)], [])
        body = self.body(self.client.get("/api/data/study/c1"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(body["data"]["summary"]["course_id"], "c1")
        self.assertFalse(body["data"]["summary"]["ended"])
        self.assertEqual(body["data"]["sign_records"][0]["teacher"], "张老师")
        self.assertEqual(body["data"]["habits"][0]["teacher"], "张老师")

    def test_detail_refresh_writes_cache(self):
        self._track()
        body = self.body(self.client.post("/api/data/study/c1/refresh"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(len(body["data"]["sign_records"]), 1)
        self.assertEqual(len(self.capabilities.data._study.detail("c1")["task_points"]), 1)

    def test_captcha_maps_to_400_without_snapshot(self):
        self.sources.xuexitong = CaptchaSource()
        response = self.client.post("/api/data/study/c1/refresh")
        self.assertEqual(response.status_code, 400)
        body = response.get_json()
        self.assertEqual(body["error"]["code"], "captcha_required")
        self.assertIn("验证码", body["error"]["message"])

    def test_captcha_fallback_returns_partial_detail(self):
        self._track()
        self.capabilities.data._study.save_detail("c1", [dict(SIGN)], [])
        self.sources.xuexitong = FallbackSource()
        body = self.body(self.client.post("/api/data/study/c1/refresh"))
        self.assertEqual(body["data"]["summary"]["course_id"], "c1")
        self.assertEqual(len(body["data"]["sign_records"]), 1)
        self.assertEqual(body["data"]["task_points"], [])
        self.assertTrue(any("验证码" in text for text in body["data"]["warnings"]))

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

    def test_teachers_route_is_l1(self):
        self._track()
        self.capabilities.data._study.save_detail("c1", [dict(SIGN)], [])
        body = self.body(self.client.get("/api/data/study/teachers"))
        self.assertEqual(body["meta"]["level"], "L1")
        self.assertEqual(body["data"]["habits"][0]["teacher"], "张老师")
