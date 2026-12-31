"""后台刷新器：快照写入、未登录跳过、失败退避与手动冷却。

上游全部是合成假门面；断言落在 ``data_snapshot`` / ``schedule_cache`` 的
实际内容与 ``status()`` 暴露的调度状态上。
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.Archive import Archive  # noqa: E402
from Capabilities.Data.Capability import Data  # noqa: E402
from Capabilities.Data.RefreshStore import RefreshStore  # noqa: E402
from Capabilities.Data.RefreshWorker import RefreshWorker, TARGETS  # noqa: E402
from Capabilities.Data.SnapshotStore import SnapshotStore  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.Clock import now_iso  # noqa: E402
from Kernel.exceptions import AuthExpired, UpstreamError  # noqa: E402

WORK_ROW = {
    "title": "合成作业",
    "status": "未提交",
    "course": "数据结构",
    "course_id": "c1",
    "clazz_id": "k1",
    "taskref_id": "w1",
    "deadline": "2026-12-10T23:59:00+08:00",
}
EXAM_ROW = {
    "title": "合成考试",
    "status": "未开始",
    "course_name": "编译原理",
    "course_id": "c2",
    "class_id": "k2",
    "taskref_id": "e1",
    "deadline": "2026-12-12T09:00:00+08:00",
}
LINKS = {
    "c1:k1": {"work": "https://desktop.test/work/1"},
    "c2:k2": {"exam": "https://desktop.test/exam/1"},
}


class FakeXuexitong:
    def __init__(self, *, ready: bool = True, fail_with: Exception | None = None) -> None:
        self._ready = ready
        self._fail = fail_with
        self.work_calls: list[bool] = []
        self.exam_calls: list[dict] = []
        self.link_calls = 0
        self.message_calls: list[int] = []
        self.course_calls = 0

    def ready(self) -> bool:
        return self._ready

    def _check(self) -> None:
        if self._fail is not None:
            raise self._fail

    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        self._check()
        self.work_calls.append(include_done)
        return [dict(WORK_ROW)]

    def pending_exams(
        self, *, include_done: bool = False, hide_expired: bool = False
    ) -> list[dict]:
        self._check()
        self.exam_calls.append(
            {"include_done": include_done, "hide_expired": hide_expired}
        )
        return [dict(EXAM_ROW)]

    def course_links(self) -> dict:
        self.link_calls += 1
        return dict(LINKS)

    def messages(self, *, limit: int = 50) -> list[dict]:
        self._check()
        self.message_calls.append(limit)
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
        ]

    def courses(self) -> list:
        self._check()
        self.course_calls += 1
        return [
            SimpleNamespace(
                course_id="c1", class_id="k1", name="数据结构", teacher="张老师"
            )
        ]


class FakeWecom:
    def __init__(
        self,
        overview: dict | None = None,
        *,
        ready: bool = True,
        semester: str = "",
        fail_with: Exception | None = None,
    ) -> None:
        self._overview = overview or {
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
        self._ready = ready
        self._semester = semester
        self._fail = fail_with
        self.overview_calls = 0

    def ready(self) -> bool:
        return self._ready

    def _check(self) -> None:
        if self._fail is not None:
            raise self._fail

    def term_overview(self) -> dict:
        self._check()
        self.overview_calls += 1
        return dict(self._overview)

    def current_semester(self) -> dict:
        self._check()
        return {"semester": self._semester} if self._semester else {}


class FakeAcademic:
    def __init__(self, *, ready: bool = True, fail_with: Exception | None = None) -> None:
        self._ready = ready
        self._fail = fail_with
        self.calls: list[str] = []

    def ready(self) -> bool:
        return self._ready

    def fetch_exams(self, semester: str) -> dict:
        if self._fail is not None:
            raise self._fail
        self.calls.append(semester)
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
        if self._fail is not None:
            raise self._fail
        self.calls.append("grades")
        return {
            "grades": [
                {
                    "identifier": "1",
                    "semester": "2025-2026-1",
                    "course_code": "C1",
                    "course": "合成课程",
                    "score": "88",
                    "score_flag": "",
                    "credits": 3.0,
                    "hours": 48,
                    "gpa": 3.6,
                    "retake_semester": "",
                    "assessment": "考试",
                    "exam_type": "正常考试",
                    "attribute": "必修",
                    "category": "学科基础",
                }
            ]
        }


class FakeNews:
    def __init__(self, result: dict | None = None, *, fail_with: Exception | None = None) -> None:
        self._result = result or {"added": 2, "channels": {"board": {"added": 2, "pages": 1}}}
        self._fail = fail_with
        self.runs = 0

    def run(self) -> dict:
        self.runs += 1
        if self._fail is not None:
            raise self._fail
        return dict(self._result)


class RefreshWorkerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.archive = Archive(self.db)
        self.snapshot = SnapshotStore(self.db)
        self.store = RefreshStore(self.db)

    def _worker(self, *, xuexitong=None, wecom=None, academic=None, news=None) -> RefreshWorker:
        sources = SimpleNamespace(
            xuexitong=xuexitong if xuexitong is not None else FakeXuexitong(),
            wecom=wecom if wecom is not None else FakeWecom(),
            academic=academic if academic is not None else FakeAcademic(),
        )
        return RefreshWorker(
            sources,
            archive=self.archive,
            store=self.store,
            snapshot=self.snapshot,
            news=news if news is not None else FakeNews(),
            start_delay_sec=0,
            tick_sec=0.05,
        )

    def _data(self) -> Data:
        return Data(SimpleNamespace(), self.archive, snapshot=self.snapshot)

    # ── 待办 ──────────────────────────────────────────────────────
    def test_todos_run_writes_open_snapshot_with_links(self):
        xuexitong = FakeXuexitong()
        worker = self._worker(xuexitong=xuexitong)

        result = worker.run(["todos"])
        self.assertEqual(result[0]["target"], "todos")
        self.assertTrue(result[0]["ok"])

        stamp, payload = self.snapshot.load("todos:open")
        self.assertTrue(stamp)
        self.assertEqual(len(payload["works"]), 1)
        self.assertEqual(len(payload["exams"]), 1)
        self.assertEqual(payload["links"], LINKS)
        self.assertEqual(xuexitong.exam_calls, [{"include_done": False, "hide_expired": True}])

        todos = self._data().todos()
        self.assertEqual([todo.kind for todo in todos], ["work", "exam"])
        self.assertEqual(todos[0].url, "https://desktop.test/work/1")
        self.assertEqual(todos[1].url, "https://desktop.test/exam/1")

    def test_history_run_writes_all_snapshot(self):
        xuexitong = FakeXuexitong()
        worker = self._worker(xuexitong=xuexitong)

        worker.run(["todos_history"])

        _, payload = self.snapshot.load("todos:all")
        self.assertIsNotNone(payload)
        self.assertIsNone(self.snapshot.load("todos:open")[1])
        self.assertEqual(
            xuexitong.exam_calls, [{"include_done": True, "hide_expired": False}]
        )

    def test_not_logged_in_is_a_skip_not_a_failure(self):
        worker = self._worker(xuexitong=FakeXuexitong(ready=False))

        result = worker.run(["todos"])[0]
        self.assertTrue(result["ok"])
        self.assertIn("未登录", result["skipped"])
        self.assertIsNone(self.snapshot.load("todos:open")[1])

        state = worker.status()["targets"]["todos"]
        self.assertEqual(state["failures"], 0)
        self.assertIsNone(state["last_error"])
        self.assertIsNotNone(state["last_success"])

    def test_expired_credentials_are_a_visible_failure_not_a_skip(self):
        worker = self._worker(
            xuexitong=FakeXuexitong(fail_with=AuthExpired("学习通登录失效"))
        )

        result = worker.run(["todos"])[0]
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "AuthExpired")

        state = worker.status()["targets"]["todos"]
        self.assertEqual(state["failures"], 1)
        self.assertEqual(state["last_error"], "AuthExpired")
        self.assertIsNone(state["last_success"])
        self.assertGreater(state["next_auto_in"], 250)

    def test_failure_keeps_previous_snapshot_and_backs_off(self):
        self.store.save_snapshot("todos:open", {"works": [], "exams": [], "links": {}})
        old_stamp = self.snapshot.fetched_at("todos:open")

        worker = self._worker(
            xuexitong=FakeXuexitong(fail_with=UpstreamError("上游挂了"))
        )
        result = worker.run(["todos"], force=False)[0]

        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "UpstreamError")
        self.assertEqual(self.snapshot.fetched_at("todos:open"), old_stamp)

        state = worker.status()["targets"]["todos"]
        self.assertEqual(state["failures"], 1)
        self.assertEqual(state["last_error"], "UpstreamError")
        self.assertGreater(state["next_auto_in"], 250)

        worker.run(["todos"], force=False)
        state = worker.status()["targets"]["todos"]
        self.assertEqual(state["failures"], 2)
        self.assertGreater(state["next_auto_in"], 500)

    # ── 课表与考试 ────────────────────────────────────────────────
    def test_schedule_run_writes_schedule_cache(self):
        worker = self._worker()

        result = worker.run(["schedule"])[0]
        self.assertTrue(result["ok"])

        entry = self.archive.schedule()
        self.assertEqual(entry["semester"], "2026-2027-1")
        schedule = self._data().schedule()
        self.assertEqual(schedule.semester, "2026-2027-1")
        self.assertEqual(schedule.weekly[0]["course"], "合成课程")

    def test_exams_run_uses_schedule_semester(self):
        academic = FakeAcademic()
        worker = self._worker(academic=academic)
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []}
        )

        worker.run(["exams"])

        self.assertEqual(academic.calls, ["2026-2027-1"])
        stamp, payload = self.snapshot.load("exams:2026-2027-1")
        self.assertTrue(stamp)
        self.assertEqual(payload["semester"], "2026-2027-1")

    def test_exams_run_falls_back_to_wecom_current_semester(self):
        academic = FakeAcademic()
        worker = self._worker(
            academic=academic, wecom=FakeWecom(semester="2026-2027-1")
        )

        result = worker.run(["exams"])[0]
        self.assertTrue(result["ok"])
        self.assertEqual(academic.calls, ["2026-2027-1"])
        self.assertIsNotNone(self.snapshot.load("exams:2026-2027-1")[1])

    def test_exams_without_semester_is_skipped(self):
        academic = FakeAcademic()
        worker = self._worker(
            academic=academic, wecom=FakeWecom(ready=False)
        )

        result = worker.run(["exams"])[0]
        self.assertTrue(result["ok"])
        self.assertIn("无法确定当前学期", result["skipped"])
        self.assertEqual(academic.calls, [])

    def test_grades_run_writes_snapshot(self):
        academic = FakeAcademic()
        worker = self._worker(academic=academic)

        result = worker.run(["grades"])[0]
        self.assertTrue(result["ok"])
        self.assertEqual(academic.calls, ["grades"])
        stamp, payload = self.snapshot.load("grades")
        self.assertTrue(stamp)
        self.assertEqual(len(payload["grades"]), 1)
        self.assertEqual(self._data().grades()[0].course, "合成课程")

    def test_grades_not_logged_in_is_skipped(self):
        worker = self._worker(academic=FakeAcademic(ready=False))
        result = worker.run(["grades"])[0]
        self.assertTrue(result["ok"])
        self.assertIn("未登录", result["skipped"])
        self.assertIsNone(self.snapshot.load("grades")[1])

    def test_credentials_updated_clears_auth_expired_and_queues_refresh(self):
        worker = self._worker(wecom=FakeWecom(fail_with=AuthExpired("智行 token 失效")))
        result = worker.run(["schedule"], force=False)[0]
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "AuthExpired")
        self.assertEqual(worker.status()["targets"]["schedule"]["last_error"], "AuthExpired")

        worker.on_credentials_updated("wecom")
        state = worker.status()["targets"]["schedule"]
        self.assertEqual(state["failures"], 0)
        self.assertIsNone(state["last_error"])
        self.assertEqual(state["next_auto_in"], 0.0)
        self.assertIn("schedule", worker.status()["pending"])

    def test_credentials_updated_maps_academic_targets_only(self):
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []}
        )
        worker = self._worker(academic=FakeAcademic(fail_with=AuthExpired("教务过期")))
        worker.run(["exams", "grades"], force=False)
        worker.on_credentials_updated("academic")
        pending = worker.status()["pending"]
        self.assertEqual(pending, ["exams", "grades"])
        self.assertNotIn("schedule", pending)

    def test_credentials_updated_queues_targets_without_previous_error(self):
        worker = self._worker()
        worker.on_credentials_updated("academic")
        self.assertEqual(sorted(worker.status()["pending"]), ["exams", "grades"])
        worker.on_credentials_updated("xuexitong")
        self.assertIn("courses", worker.status()["pending"])

    # ── 消息、课程、公告 ──────────────────────────────────────────
    def test_messages_run_requests_two_hundred_rows(self):
        xuexitong = FakeXuexitong()
        worker = self._worker(xuexitong=xuexitong)

        worker.run(["messages"])

        self.assertEqual(xuexitong.message_calls, [200])
        _, payload = self.snapshot.load("messages")
        self.assertEqual([row["message_id"] for row in payload], ["m1"])
        self.assertEqual([m.id for m in self._data().messages()], ["chaoxing:msg:m1"])

    def test_courses_run_stores_plain_dicts(self):
        worker = self._worker()

        worker.run(["courses"])

        _, payload = self.snapshot.load("courses")
        self.assertEqual(
            payload,
            [
                {
                    "course_id": "c1",
                    "class_id": "k1",
                    "name": "数据结构",
                    "teacher": "张老师",
                }
            ],
        )
        self.assertEqual(self._data().courses()[0].id, "chaoxing:course:c1:k1")

    def test_news_run_stores_refresh_marker(self):
        news = FakeNews()
        worker = self._worker(news=news)

        result = worker.run(["news"])[0]
        self.assertTrue(result["ok"])
        self.assertEqual(news.runs, 1)
        _, payload = self.snapshot.load("news")
        self.assertEqual(payload["added"], 2)

    def test_news_failure_is_reported(self):
        worker = self._worker(news=FakeNews(fail_with=UpstreamError("公告挂了")))

        result = worker.run(["news"])[0]
        self.assertFalse(result["ok"])
        self.assertEqual(result["error"], "UpstreamError")

    # ── 调度与手动触发 ────────────────────────────────────────────
    def test_init_schedule_respects_fresh_snapshots(self):
        self.store.save_snapshot("messages", [], fetched_at=now_iso())
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []},
            fetched_at=now_iso(),
        )
        worker = self._worker()

        worker._init_schedule()
        targets = worker.status()["targets"]

        self.assertGreater(targets["messages"]["next_auto_in"], 7000)
        self.assertGreater(targets["schedule"]["next_auto_in"], 86000)
        self.assertEqual(targets["courses"]["next_auto_in"], 0.0)
        self.assertEqual(targets["todos"]["next_auto_in"], 0.0)

    def test_kick_respects_cooldown_and_force_bypasses_it(self):
        worker = self._worker(
            xuexitong=FakeXuexitong(fail_with=UpstreamError("boom"))
        )
        worker.run(["todos"], force=False)

        cooling = worker.kick(["todos"], force=False)
        self.assertFalse(cooling["started"])
        self.assertEqual(cooling["cooling"], ["todos"])
        self.assertTrue(cooling["reason"])

        forced = worker.kick(["todos"], force=True)
        self.assertTrue(forced["started"])
        self.assertEqual(forced["targets"], ["todos"])
        self.assertIn("todos", worker.status()["pending"])
        self.assertEqual(worker.status()["targets"]["todos"]["failures"], 0)

    def test_kick_without_targets_queues_everything(self):
        worker = self._worker()
        result = worker.kick()

        self.assertTrue(result["started"])
        self.assertEqual(result["targets"], list(TARGETS))
        self.assertEqual(sorted(worker.status()["pending"]), sorted(TARGETS))

    def test_unknown_target_is_rejected(self):
        worker = self._worker()
        with self.assertRaises(ValueError):
            worker.kick(["bogus"])
        with self.assertRaises(ValueError):
            worker.run(["bogus"])

    def test_status_lists_all_targets(self):
        worker = self._worker()
        state = worker.status()
        self.assertFalse(state["running"])
        self.assertEqual(set(state["targets"]), set(TARGETS))


if __name__ == "__main__":
    unittest.main()
