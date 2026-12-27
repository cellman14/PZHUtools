"""Data 能力：十方法形状、数据级别、只读快照与缺失降级。

P1.10 起请求路径不访问上游：待办、消息、课程、考试读 ``data_snapshot``，
课表读 ``schedule_cache``。夹具直接写库，并用一访问属性就报错的 ``sources``
证明读路径没有隐式的实时调用。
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
from Capabilities.Data.SnapshotStore import SnapshotStore  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Models import Course, Exam, Grade, Message, News, Schedule, Term, Todo  # noqa: E402
from Shell.App import create_app, get_capabilities  # noqa: E402


class NoUpstream:
    """任何属性访问都失败：证明 Data 的请求路径只读本机快照。"""

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"请求路径不应访问上游：{name}")


class DataCapabilityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.conn = Sqlite.connect(self.db)
        self.addCleanup(self.conn.close)
        self.archive = Archive(self.db)
        self.snapshot = SnapshotStore(self.db)
        self.store = RefreshStore(self.db)

    def _data(self, sources=None) -> Data:
        return Data(
            sources if sources is not None else NoUpstream(),
            self.archive,
            snapshot=self.snapshot,
        )

    # ── 待办 ──────────────────────────────────────────────────────
    def test_todos_map_models_and_sort_by_deadline(self):
        self.store.save_snapshot(
            "todos:open",
            {
                "works": [
                    {
                        "title": "实验报告",
                        "status": "未提交",
                        "course": "数据结构",
                        "course_id": "c1",
                        "clazz_id": "k1",
                        "taskref_id": "w1",
                        "deadline": "2026-12-10T23:59:00+08:00",
                    },
                    {
                        "title": "无截止作业",
                        "status": "未提交",
                        "course": "算法",
                        "taskref_id": "",
                        "deadline": None,
                    },
                ],
                "exams": [
                    {
                        "title": "期末考试",
                        "status": "未开始",
                        "course_name": "编译原理",
                        "course_id": "c2",
                        "class_id": "k2",
                        "taskref_id": "e1",
                        "deadline": "2026-12-08T09:00:00+08:00",
                    }
                ],
                "links": {
                    "c1:k1": {"work": "https://desktop.test/work/1"},
                    "c2:k2": {"exam": "https://desktop.test/exam/1"},
                },
            },
        )
        todos = self._data().todos()

        self.assertTrue(all(isinstance(todo, Todo) for todo in todos))
        self.assertEqual([todo.kind for todo in todos], ["exam", "work", "work"])
        self.assertEqual(todos[0].course, "编译原理")
        self.assertEqual(todos[0].url, "https://desktop.test/exam/1")
        self.assertEqual(todos[1].url, "https://desktop.test/work/1")
        self.assertEqual(todos[-1].deadline, None)
        self.assertTrue(all(todo.level == "L1" for todo in todos))
        self.assertTrue(todos[1].id.startswith("chaoxing:work:"))
        self.assertTrue(todos[2].id.startswith("chaoxing:work:"))
        self.assertNotEqual(todos[1].id, todos[2].id)

    def test_todos_history_prefers_history_and_falls_back_to_open(self):
        self.store.save_snapshot(
            "todos:open",
            {
                "works": [
                    {
                        "title": "待交作业",
                        "status": "未提交",
                        "course": "数据结构",
                        "taskref_id": "w1",
                        "deadline": None,
                    }
                ],
                "exams": [],
                "links": {},
            },
        )
        data = self._data()

        self.assertEqual(
            [todo.title for todo in data.todos(include_done=True)], ["待交作业"]
        )

        self.store.save_snapshot(
            "todos:all",
            {
                "works": [],
                "exams": [
                    {
                        "title": "已结束考试",
                        "status": "未交",
                        "course_name": "国防教育",
                        "taskref_id": "e-old",
                        "deadline": None,
                    }
                ],
                "links": {},
            },
        )
        self.assertEqual(
            [todo.title for todo in data.todos(include_done=True)], ["已结束考试"]
        )
        self.assertEqual([todo.title for todo in data.todos()], ["待交作业"])

    def test_todos_without_snapshot_returns_empty(self):
        self.assertEqual(self._data().todos(), [])

    # ── 消息 ──────────────────────────────────────────────────────
    def test_messages_since_compares_normalized_timestamps(self):
        self.store.save_snapshot(
            "messages",
            [
                {
                    "message_id": "m1",
                    "title": "新通知",
                    "sender": "教务处",
                    "sent_at": "2026-12-05 09:00",
                    "unread": True,
                    "content": "  正文   很长  ",
                    "url": "https://example.test/m1",
                },
                {
                    "message_id": "m2",
                    "title": "旧通知",
                    "sender": "学工部",
                    "sent_at": "2026-11-01 09:00",
                    "unread": False,
                    "content": "旧",
                    "url": "https://example.test/m2",
                },
                "坏行",
            ],
        )
        data = self._data()

        messages = data.messages(since="2026-12-01T00:00:00+08:00")
        self.assertEqual([message.id for message in messages], ["chaoxing:msg:m1"])
        self.assertIsInstance(messages[0], Message)
        self.assertEqual(messages[0].summary, "正文 很长")
        self.assertTrue(messages[0].unread)
        self.assertEqual(messages[0].level, "L1")

        self.assertEqual(len(data.messages()), 2)
        self.assertEqual(len(data.messages(limit=1)), 1)
        self.assertEqual(data.messages(limit=0), [])

    # ── 考试安排 ──────────────────────────────────────────────────
    def test_exams_map_models_and_sort(self):
        self.store.save_snapshot(
            "exams:2026-2027-1",
            {
                "semester": "2026-2027-1",
                "exams": [
                    {
                        "identifier": "13",
                        "course": "算法",
                        "date": "2026-12-24",
                        "start": "17:00",
                        "end": "19:00",
                        "room": "2-216",
                        "seat": "31",
                    },
                    {
                        "identifier": "11",
                        "course": "高等数学",
                        "date": "2026-12-23",
                        "start": "15:00",
                        "end": "17:00",
                        "room": "2-114",
                        "seat": "23",
                    },
                    {"identifier": "", "course": "", "date": "2026-12-25"},
                ],
            },
        )
        exams = self._data().exams("2026-2027-1")

        self.assertEqual([exam.course for exam in exams], ["高等数学", "算法"])
        self.assertEqual(exams[0].id, "jwci:11")
        self.assertEqual((exams[0].start, exams[0].end), ("15:00", "17:00"))
        self.assertTrue(all(isinstance(exam, Exam) for exam in exams))
        self.assertTrue(all(exam.level == "L1" for exam in exams))

    def test_exams_uses_schedule_semester_when_omitted(self):
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []}
        )
        self.store.save_snapshot(
            "exams:2026-2027-1",
            {
                "semester": "2026-2027-1",
                "exams": [
                    {"identifier": "11", "course": "合成考试", "date": "2026-12-23"}
                ],
            },
        )

        exams = self._data().exams()
        self.assertEqual([exam.course for exam in exams], ["合成考试"])

    def test_exams_without_semester_or_snapshot_returns_empty(self):
        self.assertEqual(self._data().exams(), [])
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []}
        )
        self.assertEqual(self._data().exams(), [])

    # ── 课程成绩 ──────────────────────────────────────────────────
    def test_grades_map_models_filter_semester_and_keep_level(self):
        self.store.save_snapshot(
            "grades",
            {
                "grades": [
                    {
                        "identifier": "1",
                        "semester": "2025-2026-1",
                        "course_code": "C1",
                        "course": "数据结构",
                        "score": "84",
                        "score_flag": "",
                        "credits": 3.5,
                        "hours": 56,
                        "gpa": 3.2,
                        "retake_semester": "",
                        "assessment": "考试",
                        "exam_type": "正常考试",
                        "attribute": "必修",
                        "category": "学科基础",
                    },
                    {
                        "semester": "2025-2026-2",
                        "course": "实训",
                        "score": "良",
                        "credits": 1,
                    },
                    {"semester": "", "course": "坏行"},
                    "坏行",
                ]
            },
        )
        data = self._data()
        grades = data.grades()

        self.assertEqual([item.course for item in grades], ["数据结构", "实训"])
        self.assertEqual(grades[0].id, "jwci:grade:2025-2026-1:C1:84")
        self.assertEqual(grades[0].credits, 3.5)
        self.assertEqual(grades[0].gpa, 3.2)
        self.assertEqual(grades[0].category, "学科基础")
        self.assertEqual(grades[1].score, "良")
        self.assertEqual(grades[1].gpa, 0.0)
        self.assertTrue(all(isinstance(item, Grade) and item.level == "L1" for item in grades))
        self.assertEqual([item.course for item in data.grades("2025-2026-2")], ["实训"])
        self.assertEqual(data.grades("2024-2025-1"), [])

    def test_grades_without_snapshot_returns_empty(self):
        self.assertEqual(self._data().grades(), [])

    # ── 课程 ──────────────────────────────────────────────────────
    def test_courses_map_models(self):
        self.store.save_snapshot(
            "courses",
            [
                {
                    "course_id": "c1",
                    "class_id": "k1",
                    "name": "数据结构",
                    "teacher": "张老师",
                },
                "坏行",
            ],
        )
        courses = self._data().courses()

        self.assertEqual(len(courses), 1)
        self.assertIsInstance(courses[0], Course)
        self.assertEqual(courses[0].id, "chaoxing:course:c1:k1")
        self.assertEqual(courses[0].teacher, "张老师")
        self.assertIsNone(courses[0].room)
        self.assertEqual(courses[0].level, "L1")

    # ── 公告 ──────────────────────────────────────────────────────
    def test_news_reads_archive_with_l0(self):
        self.store.upsert_news(
            [
                {
                    "channel": "board",
                    "native_id": "n1",
                    "title": "校历发布",
                    "url": "https://example.test/n1",
                    "published_at": "2026-12-05T10:00:00+08:00",
                },
                {
                    "channel": "board",
                    "native_id": "n2",
                    "title": "停水通知",
                    "url": "https://example.test/n2",
                    "published_at": "2026-12-06T10:00:00+08:00",
                },
                {
                    "channel": "tzgg",
                    "native_id": "n3",
                    "title": "招标公告",
                    "url": "https://example.test/n3",
                    "published_at": "2026-12-04T10:00:00+08:00",
                },
            ]
        )
        data = self._data()
        rows = data.news()

        self.assertEqual(
            [row.title for row in rows], ["停水通知", "校历发布", "招标公告"]
        )
        self.assertTrue(
            all(isinstance(row, News) and row.level == "L0" for row in rows)
        )
        self.assertEqual(len(data.news(channel="board")), 2)
        self.assertEqual(len(data.news(limit=1)), 1)
        self.assertEqual(data.news(limit=0), [])

    def test_news_exposes_detail_fields(self):
        self.store.upsert_news([
            {
                "channel": "board",
                "native_id": "d1",
                "title": "紧急停水通知",
                "url": "https://example.test/d1",
                "published_at": "2026-12-22",
                "content_text": "因管网检修，全校停水。\n请提前储水。",
                "attachments": [
                    {"name": "通知.pdf", "url": "https://example.test/d1.pdf", "ext": "pdf"}
                ],
                "images": ["https://example.test/d1.png"],
                "pdf_url": "https://example.test/d1.pdf",
                "status": "ok",
            }
        ])

        row = self._data().news(channel="board")[0]

        self.assertEqual(row.content_text, "因管网检修，全校停水。\n请提前储水。")
        self.assertEqual(
            row.attachments,
            [{"name": "通知.pdf", "url": "https://example.test/d1.pdf", "ext": "pdf"}],
        )
        self.assertEqual(row.images, ["https://example.test/d1.png"])
        self.assertEqual(row.pdf_url, "https://example.test/d1.pdf")
        self.assertEqual(row.level, "L0")

    def test_news_accepts_dormitory_channel(self):
        self.store.upsert_news(
            [
                {
                    "channel": "dorm-notice",
                    "native_id": "d1",
                    "title": "社区通知",
                    "url": "http://example.test/d1",
                    "published_at": "2026-12-08",
                }
            ]
        )

        rows = self._data().news(channel="dorm-notice")

        self.assertEqual([row.title for row in rows], ["社区通知"])
        self.assertEqual(rows[0].level, "L0")

    def test_news_rejects_unknown_channel(self):
        with self.assertRaises(ValueError):
            self._data().news(channel="unknown")

    def test_news_without_database_is_empty(self):
        missing = self.tmp / "missing.db"
        data = Data(NoUpstream(), Archive(missing), snapshot=SnapshotStore(missing))
        self.assertEqual(data.news(), [])
        self.assertFalse(missing.exists(), "只读打开不应创建库文件")

    def test_calendar_is_empty_but_typed(self):
        self.assertEqual(self._data().calendar(), [])

    def test_models_carry_data_levels(self):
        levels = {
            model.__name__: model.__dataclass_fields__["level"].default
            for model in (Todo, Message, Course, Schedule, News, Term, Exam, Grade)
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
                "Exam": "L1",
                "Grade": "L1",
            },
        )

    # ── 课表 ──────────────────────────────────────────────────────
    def test_schedule_from_cache_filters_week(self):
        self.store.save_schedule(
            {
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
        )
        data = self._data()

        schedule = data.schedule()
        self.assertIsInstance(schedule, Schedule)
        self.assertEqual(schedule.semester, "2025-2026-1")
        self.assertEqual(len(schedule.weekly), 2)
        self.assertEqual(schedule.reason, None)
        self.assertEqual(schedule.weekly[0]["course"], "高等数学")
        self.assertEqual(schedule.daily[0]["date"], "2025-09-16")
        self.assertEqual(schedule.level, "L1")

        week3 = data.schedule(week=3)
        self.assertEqual([row["course"] for row in week3.weekly], ["高等数学"])

    def test_schedule_without_cache_is_empty_with_reason(self):
        schedule = self._data().schedule()
        self.assertEqual(schedule.weekly, [])
        self.assertEqual(schedule.semester, None)
        self.assertTrue(schedule.reason)

    def test_schedule_bad_payload_is_empty_with_reason(self):
        with Sqlite.transaction(self.conn):
            self.conn.execute(
                "INSERT INTO schedule_cache (id, source, semester, week1_monday,"
                " payload, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("zx:broken", "zx", "", "", "{not-json", "2026-12-01T10:00:00+08:00"),
            )
        schedule = self._data().schedule()
        self.assertEqual(schedule.weekly, [])
        self.assertTrue(schedule.reason)

    def test_jwci_cache_payload_is_understood(self):
        self.store.save_schedule(
            {
                "semesters": {
                    "2025-2026-1": {
                        "updated_at": "2026-11-01T10:00:00+08:00",
                        "week1_monday": "2025-09-01",
                        "weekly": [
                            {
                                "week": 2,
                                "day_index": 0,
                                "time": "08:00",
                                "course": "教务课",
                            }
                        ],
                    }
                }
            },
            source="jwci",
        )
        schedule = self._data().schedule()

        self.assertEqual(schedule.week1_monday, "2025-09-01")
        self.assertEqual([row["course"] for row in schedule.weekly], ["教务课"])

    # ── 读路径与装配 ──────────────────────────────────────────────
    def test_request_path_never_touches_upstream(self):
        self.store.save_snapshot(
            "todos:open", {"works": [], "exams": [], "links": {}}
        )
        self.store.save_snapshot("messages", [])
        self.store.save_snapshot("courses", [])
        self.store.save_snapshot("exams:2026-2027-1", {"exams": []})
        self.store.save_snapshot("grades", {"grades": []})
        self.store.save_schedule(
            {"semester": "2026-2027-1", "week1_monday": "2026-09-07", "rows": []}
        )
        data = self._data()

        self.assertEqual(data.todos(), [])
        self.assertEqual(data.messages(), [])
        self.assertEqual(data.courses(), [])
        self.assertEqual(data.exams(), [])
        self.assertEqual(data.grades(), [])
        self.assertEqual(data.schedule().semester, "2026-2027-1")
        self.assertEqual(data.news(), [])
        self.assertEqual(data.calendar(), [])

    def test_app_carries_capabilities_for_later_routes(self):
        caps = SimpleNamespace(accounts=object(), data=object())
        app = create_app(
            SimpleNamespace(),
            SimpleNamespace(),
            capabilities=caps,
        )
        self.assertIs(get_capabilities(app), caps)


if __name__ == "__main__":
    unittest.main()
