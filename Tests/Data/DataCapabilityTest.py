"""Data 能力：六方法形状、数据级别、未登录降级、缓存与课表回退。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.Archive import Archive  # noqa: E402
from Capabilities.Data.Cache import TtlCache  # noqa: E402
from Capabilities.Data.Capability import Data  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.exceptions import AuthRequired, UpstreamError  # noqa: E402
from Models import Course, Message, News, Schedule, Term, Todo  # noqa: E402
from Shell.App import create_app, get_capabilities  # noqa: E402


class FakeXuexitong:
    def __init__(
        self,
        *,
        ready: bool = True,
        works: list[dict] | None = None,
        exams: list[dict] | None = None,
        messages: list[dict] | None = None,
        courses: list | None = None,
        fail_with: Exception | None = None,
    ) -> None:
        self._ready = ready
        self._works = works or []
        self._exams = exams or []
        self._messages = messages or []
        self._courses = courses or []
        self._fail_with = fail_with
        self.calls: list[str] = []

    def ready(self) -> bool:
        return self._ready

    def _check(self, name: str) -> None:
        self.calls.append(name)
        if self._fail_with is not None:
            raise self._fail_with

    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        self._check("works")
        return list(self._works)

    def pending_exams(self, *, include_done: bool = False) -> list[dict]:
        self._check("exams")
        return list(self._exams)

    def messages(self, *, limit: int = 50) -> list[dict]:
        self._check("messages")
        return list(self._messages)[:limit]

    def courses(self) -> list:
        self._check("courses")
        return list(self._courses)


class FakeWecom:
    def __init__(self, overview: dict | None = None, *, fail_with: Exception | None = None) -> None:
        self._overview = overview or {}
        self._fail_with = fail_with
        self.calls = 0

    def term_overview(self) -> dict:
        self.calls += 1
        if self._fail_with is not None:
            raise self._fail_with
        return self._overview


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class DataCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.conn = Sqlite.connect(self.db)
        self.archive = Archive(self.db)

    def tearDown(self):
        self.conn.close()

    def _data(self, xuexitong=None, wecom=None, cache=None) -> Data:
        sources = SimpleNamespace(
            xuexitong=xuexitong if xuexitong is not None else FakeXuexitong(),
            academic=None,
            wecom=wecom if wecom is not None else FakeWecom(),
        )
        return Data(sources, self.archive, cache=cache)

    # ── 待办 ──────────────────────────────────────────────────────
    def test_todos_map_models_and_sort_by_deadline(self):
        xuexitong = FakeXuexitong(
            works=[
                {
                    "title": "实验报告",
                    "status": "未提交",
                    "course": "数据结构",
                    "url": "https://example/1",
                    "taskref_id": "w1",
                    "deadline": "2026-12-10T23:59:00+08:00",
                },
                {
                    "title": "无截止作业",
                    "status": "未提交",
                    "course": "算法",
                    "url": "https://example/2",
                    "taskref_id": "",
                    "deadline": None,
                },
            ],
            exams=[
                {
                    "title": "期末考试",
                    "status": "未开始",
                    "course_name": "编译原理",
                    "url": "https://example/3",
                    "taskref_id": "e1",
                    "deadline": "2026-12-08T09:00:00+08:00",
                }
            ],
        )
        todos = self._data(xuexitong).todos()

        self.assertTrue(all(isinstance(todo, Todo) for todo in todos))
        self.assertEqual([todo.kind for todo in todos], ["exam", "work", "work"])
        self.assertEqual(todos[0].course, "编译原理")
        self.assertEqual(todos[-1].deadline, None)
        self.assertTrue(all(todo.level == "L1" for todo in todos))
        self.assertTrue(todos[1].id.startswith("chaoxing:work:"))
        self.assertTrue(todos[2].id.startswith("chaoxing:work:"))
        self.assertNotEqual(todos[1].id, todos[2].id)

    def test_not_logged_in_returns_empty_without_calling_upstream(self):
        xuexitong = FakeXuexitong(ready=False)
        data = self._data(xuexitong)
        self.assertEqual(data.todos(), [])
        self.assertEqual(data.messages(), [])
        self.assertEqual(data.courses(), [])
        self.assertEqual(xuexitong.calls, [])

    def test_upstream_error_is_not_swallowed(self):
        xuexitong = FakeXuexitong(fail_with=UpstreamError("上游挂了"))
        with self.assertRaises(UpstreamError):
            self._data(xuexitong).todos()

    # ── 消息 ──────────────────────────────────────────────────────
    def test_messages_since_compares_normalized_timestamps(self):
        xuexitong = FakeXuexitong(
            messages=[
                {
                    "message_id": "m1",
                    "title": "新通知",
                    "sender": "教务处",
                    "sent_at": "2026-12-05 09:00",
                    "unread": True,
                    "content": "  正文   很长  ",
                    "url": "https://example/m1",
                },
                {
                    "message_id": "m2",
                    "title": "旧通知",
                    "sender": "学工部",
                    "sent_at": "2026-11-01 09:00",
                    "unread": False,
                    "content": "旧",
                    "url": "https://example/m2",
                },
            ]
        )
        messages = self._data(xuexitong).messages(since="2026-12-01T00:00:00+08:00")

        self.assertEqual([message.id for message in messages], ["chaoxing:msg:m1"])
        self.assertIsInstance(messages[0], Message)
        self.assertEqual(messages[0].summary, "正文 很长")
        self.assertTrue(messages[0].unread)
        self.assertEqual(messages[0].level, "L1")

    # ── 课程 ──────────────────────────────────────────────────────
    def test_courses_map_models(self):
        course = SimpleNamespace(
            course_id="c1", class_id="k1", name="数据结构", teacher="张老师"
        )
        courses = self._data(FakeXuexitong(courses=[course])).courses()

        self.assertEqual(len(courses), 1)
        self.assertIsInstance(courses[0], Course)
        self.assertEqual(courses[0].id, "chaoxing:course:c1:k1")
        self.assertEqual(courses[0].teacher, "张老师")
        self.assertIsNone(courses[0].room)
        self.assertEqual(courses[0].level, "L1")

    # ── 公告 ──────────────────────────────────────────────────────
    def _insert_news(self, native_id: str, channel: str, published: str, title: str) -> None:
        self.conn.execute(
            "INSERT INTO news (id, channel, native_id, title, url, published_at,"
            " department, status, summary, fetched_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                f"{channel}:{native_id}",
                channel,
                native_id,
                title,
                f"https://example/{native_id}",
                published,
                "宣传部",
                "ok",
                "摘要",
                "2026-12-07T10:00:00+08:00",
            ),
        )

    def test_news_reads_archive_with_l0(self):
        self._insert_news("n1", "board", "2026-12-05T10:00:00+08:00", "校历发布")
        self._insert_news("n2", "board", "2026-12-06T10:00:00+08:00", "停水通知")
        self._insert_news("n3", "tzgg", "2026-12-04T10:00:00+08:00", "招标公告")

        data = self._data()
        rows = data.news()

        self.assertEqual([row.title for row in rows], ["停水通知", "校历发布", "招标公告"])
        self.assertTrue(all(isinstance(row, News) and row.level == "L0" for row in rows))
        self.assertEqual(len(data.news(channel="board")), 2)
        self.assertEqual(len(data.news(limit=1)), 1)
        self.assertEqual(data.news(limit=0), [])

    def test_news_rejects_unknown_channel(self):
        with self.assertRaises(ValueError):
            self._data().news(channel="unknown")

    def test_news_without_database_is_empty(self):
        archive = Archive(self.tmp / "missing.db")
        data = Data(SimpleNamespace(xuexitong=FakeXuexitong(), academic=None, wecom=FakeWecom()), archive)
        self.assertEqual(data.news(), [])
        self.assertFalse((self.tmp / "missing.db").exists(), "只读打开不应创建库文件")

    def test_calendar_is_empty_but_typed(self):
        self.assertEqual(self._data().calendar(), [])

    def test_models_carry_data_levels(self):
        levels = {
            model.__name__: model.__dataclass_fields__["level"].default
            for model in (Todo, Message, Course, Schedule, News, Term)
        }
        self.assertEqual(
            levels,
            {
                "Todo": "L1",
                "Message": "L1",
                "Course": "L1",
                "Schedule": "L1",
                "News": "L0",
                "Term": "L0",
            },
        )

    # ── 课表 ──────────────────────────────────────────────────────
    def test_schedule_from_live_overview_filters_week(self):
        overview = {
            "semester": "2025-2026-1",
            "week1_monday": "2025-09-01",
            "rows": [
                {
                    "week": 3,
                    "day_index": 1,
                    "date": "2025-09-16",
                    "time": "08:00-09:40",
                    "period": "1-2",
                    "title": "高等数学",
                    "location": "A101",
                },
                {
                    "week": 4,
                    "day_index": 2,
                    "date": "2025-09-24",
                    "time": "10:00-11:40",
                    "period": "3-4",
                    "title": "大学物理",
                    "location": "B202",
                },
                {"week": 0, "day_index": 1, "date": "坏行", "title": "忽略"},
            ],
        }
        data = self._data(wecom=FakeWecom(overview))

        schedule = data.schedule()
        self.assertIsInstance(schedule, Schedule)
        self.assertEqual(schedule.semester, "2025-2026-1")
        self.assertEqual(len(schedule.weekly), 2)
        self.assertEqual(schedule.reason, None)
        self.assertEqual(schedule.weekly[0]["course"], "高等数学")
        self.assertEqual(schedule.daily[0]["date"], "2025-09-16")

        week3 = data.schedule(week=3)
        self.assertEqual([row["course"] for row in week3.weekly], ["高等数学"])

    def test_schedule_falls_back_to_cache_with_reason(self):
        payload = {
            "saved_time": "2026-12-01T10:00:00+08:00",
            "semester": "2025-2026-1",
            "week1_monday": "2025-09-01",
            "rows": [
                {
                    "week": 5,
                    "day_index": 0,
                    "date": "2025-09-29",
                    "time": "08:00-09:40",
                    "period": "1-2",
                    "title": "缓存课",
                    "location": "C303",
                }
            ],
        }
        self.conn.execute(
            "INSERT INTO schedule_cache (id, source, semester, week1_monday, payload, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (
                "zx:2025-2026-1",
                "zx",
                "2025-2026-1",
                "2025-09-01",
                json.dumps(payload),
                "2026-12-01T10:00:00+08:00",
            ),
        )
        data = self._data(wecom=FakeWecom(fail_with=AuthRequired("智行未连接")))

        schedule = data.schedule()
        self.assertEqual(schedule.semester, "2025-2026-1")
        self.assertEqual([row["course"] for row in schedule.weekly], ["缓存课"])
        self.assertIn("智行未连接", schedule.reason or "")

    def test_schedule_without_source_or_cache_is_empty_with_reason(self):
        data = self._data(wecom=FakeWecom(fail_with=AuthRequired("智行未连接")))
        schedule = data.schedule()
        self.assertEqual(schedule.weekly, [])
        self.assertTrue(schedule.reason)

    def test_schedule_swallows_unexpected_live_error(self):
        data = self._data(wecom=FakeWecom(fail_with=RuntimeError("socket exploded")))
        schedule = data.schedule()
        self.assertEqual(schedule.weekly, [])
        self.assertIn("RuntimeError", schedule.reason or "")

    def test_jwci_cache_payload_is_understood(self):
        payload = {
            "semesters": {
                "2025-2026-1": {
                    "updated_at": "2026-11-01T10:00:00+08:00",
                    "week1_monday": "2025-09-01",
                    "weekly": [
                        {"week": 2, "day_index": 0, "time": "08:00", "course": "教务课"}
                    ],
                }
            }
        }
        self.conn.execute(
            "INSERT INTO schedule_cache (id, source, semester, week1_monday, payload, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            ("jwci:2025-2026-1", "jwci", "2025-2026-1", "", json.dumps(payload),
             "2026-11-01T10:00:00+08:00"),
        )
        schedule = self._data(wecom=FakeWecom(fail_with=AuthRequired("未登录"))).schedule()

        self.assertEqual(schedule.week1_monday, "2025-09-01")
        self.assertEqual([row["course"] for row in schedule.weekly], ["教务课"])

    # ── 缓存 ──────────────────────────────────────────────────────
    def test_cache_reuses_result_within_ttl(self):
        clock = FakeClock()
        xuexitong = FakeXuexitong()
        data = self._data(xuexitong, cache=TtlCache(ttl=30.0, clock=clock))

        data.todos()
        data.todos()
        self.assertEqual(xuexitong.calls, ["works", "exams"])

        clock.advance(30.0)
        data.todos()
        self.assertEqual(xuexitong.calls, ["works", "exams", "works", "exams"])

    def test_app_carries_capabilities_for_later_routes(self):
        caps = SimpleNamespace(accounts=object(), data=object())
        plugin_root = self.tmp / "plugins"
        plugin_root.mkdir()
        app = create_app(
            SimpleNamespace(),
            SimpleNamespace(),
            plugin_root=plugin_root,
            capabilities=caps,
        )
        self.assertIs(get_capabilities(app), caps)

    def test_failed_call_is_not_cached(self):
        clock = FakeClock()
        xuexitong = FakeXuexitong(fail_with=UpstreamError("boom"))
        data = self._data(xuexitong, cache=TtlCache(ttl=30.0, clock=clock))

        for _ in range(2):
            with self.assertRaises(UpstreamError):
                data.todos()
        self.assertEqual(xuexitong.calls, ["works", "works"])


if __name__ == "__main__":
    unittest.main()
