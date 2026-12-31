"""storage / notify / http / jobs 四个能力的行为与闸门。"""
from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Errors import (  # noqa: E402
    DomainNotAllowed,
    JobError,
    RateLimited,
    SensitivePayload,
    StorageLimitError,
)
from Capabilities.Http import Http, scan_sensitive  # noqa: E402
from Capabilities.Jobs import Jobs  # noqa: E402
from Capabilities.Notify import NOTIFY_HOURLY_LIMIT, Notify, list_notifications  # noqa: E402
from Capabilities.Storage import (  # noqa: E402
    KV_VALUE_LIMIT,
    Storage,
)
from Kernel import Paths, Sqlite  # noqa: E402
from Runtime.Scheduler import JobSpec, Scheduler  # noqa: E402

NOW = datetime(2026, 12, 8, 10, 30, 0)


class CapabilityTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(os.environ, {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.db = self.tmp / "data" / "pzhutools.db"
        Sqlite.migrate(self.db)


class StorageTest(CapabilityTestBase):
    def test_kv_roundtrip_and_delete(self):
        storage = Storage("tester/alpha", ("kv",))
        self.assertIsNone(storage.kv.get("missing"))
        self.assertEqual(storage.kv.get("missing", "d"), "d")
        storage.kv.set("name", {"中文": [1, 2, 3]})
        self.assertEqual(storage.kv.get("name"), {"中文": [1, 2, 3]})
        storage.kv.delete("name")
        self.assertIsNone(storage.kv.get("name"))
        storage.kv.delete("name")  # 不存在时为空操作

    def test_tool_directories_are_isolated(self):
        one = Storage("tester/one", ("kv", "files"))
        two = Storage("tester/two", ("kv", "files"))
        one.kv.set("k", "one")
        two.kv.set("k", "two")
        one.files.write("a.txt", b"one")
        self.assertEqual(two.kv.get("k"), "two")
        self.assertEqual(two.files.list(), [])
        self.assertEqual(Paths.tool_storage("tester/one"), Paths.tool_storage("tester/one"))
        self.assertNotEqual(Paths.tool_storage("tester/one"), Paths.tool_storage("tester/two"))
        with self.assertRaises(FileNotFoundError):
            two.files.read("a.txt")

    def test_kv_limits(self):
        storage = Storage("tester/limits", ("kv",))
        with self.assertRaises(StorageLimitError):
            storage.kv.set("", 1)
        with self.assertRaises(StorageLimitError):
            storage.kv.set("k", object())
        with self.assertRaises(StorageLimitError):
            storage.kv.set("big", "x" * (KV_VALUE_LIMIT + 1))

    def test_files_roundtrip_and_escape(self):
        storage = Storage("tester/files", ("files",))
        storage.files.write("sub/dir/a.bin", b"\x00\x01")
        self.assertEqual(storage.files.read("sub/dir/a.bin"), b"\x00\x01")
        self.assertEqual(storage.files.list(), ["sub/dir/a.bin"])
        with self.assertRaises(StorageLimitError):
            storage.files.write("../escape.bin", b"x")
        with self.assertRaises(StorageLimitError):
            storage.files.write("a.txt", "text")  # 只收 bytes
        with self.assertRaises(StorageLimitError):
            storage.files.read("")

    def test_undeclared_kind_is_unavailable(self):
        storage = Storage("tester/none", ())
        with self.assertRaises(StorageLimitError):
            _ = storage.kv
        with self.assertRaises(StorageLimitError):
            _ = storage.files


class NotifyTest(CapabilityTestBase):
    def _notify(self, tool_id: str = "tester/notify") -> Notify:
        return Notify(tool_id, db_path=self.db, now_fn=lambda: NOW)

    def test_send_records_audit_without_body(self):
        notify = self._notify()
        notify.send("同步完成", "正文含学号 20230001 不应落盘", level="success")
        conn = Sqlite.connect(self.db)
        try:
            row = conn.execute(
                "SELECT tool_id, action, target, detail FROM audit_log WHERE action = 'notify'"
            ).fetchone()
        finally:
            conn.close()
        self.assertEqual(row[0], "tester/notify")
        self.assertEqual(row[2], "同步完成")
        detail = json.loads(row[3])
        self.assertEqual(detail, {"level": "success", "body_length": len("正文含学号 20230001 不应落盘")})
        self.assertNotIn("20230001", row[3])

    def test_list_notifications_returns_body_only_from_process_memory(self):
        notify = self._notify()
        notify.send("同步完成", "正文只在内存", level="warning")
        items = list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["tool_id"], "tester/notify")
        self.assertEqual(items[0]["title"], "同步完成")
        self.assertEqual(items[0]["body"], "正文只在内存")
        self.assertEqual(items[0]["level"], "warning")
        self.assertEqual(items[0]["body_length"], len("正文只在内存"))
        self.assertTrue(items[0]["created_at"])
        # 库不存在时返回空表，也不创建文件
        missing = self.tmp / "missing.db"
        self.assertEqual(list_notifications(missing), [])
        self.assertFalse(missing.exists())

    def test_list_notifications_tolerates_bad_detail(self):
        conn = Sqlite.connect(self.db)
        try:
            with Sqlite.transaction(conn):
                conn.execute(
                    "INSERT INTO audit_log (tool_id, action, target, detail, created_at) "
                    "VALUES (?, 'notify', ?, ?, ?)",
                    ("tester/notify", "坏详情", '{"level":"loud","body_length":"x"}',
                     "2026-12-08T10:00:00+08:00"),
                )
        finally:
            conn.close()
        items = list_notifications(self.db)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["level"], "info")
        self.assertEqual(items[0]["body_length"], 0)
        self.assertEqual(items[0]["body"], "")

    def test_validation(self):
        notify = self._notify()
        for args in (
            ("", "x"),
            ("   ", "x"),
            ("t" * 81, "x"),
            ("t", "b" * 501),
        ):
            with self.assertRaises(ValueError, msg=args):
                notify.send(args[0], args[1])
        with self.assertRaises(ValueError):
            notify.send("t", level="loud")

    def test_hourly_limit(self):
        notify = self._notify("tester/rate")
        for index in range(NOTIFY_HOURLY_LIMIT):
            notify.send(f"第 {index} 条")
        with self.assertRaises(RateLimited):
            notify.send("超限")
        # 另一个工具不受影响（按工具计数）
        self._notify("tester/other").send("别的工具")


class HttpGateTest(CapabilityTestBase):
    def _http(self, domains=("api.example.com",)) -> Http:
        return Http("tester/http", domains, db_path=self.db)

    def test_undeclared_domain_rejected_without_network(self):
        with self.assertRaises(DomainNotAllowed):
            self._http().get("https://evil.example/x")

    def test_scheme_and_port_rules(self):
        http = self._http()
        with self.assertRaises(DomainNotAllowed):
            http.get("http://api.example.com/x")
        with self.assertRaises(DomainNotAllowed):
            http.get("ftp://api.example.com/x")
        with self.assertRaises(DomainNotAllowed):
            http.get("https://api.example.com:8443/x")
        with self.assertRaises(DomainNotAllowed):
            http.get("https://user:pw@api.example.com/x")
        with self.assertRaises(DomainNotAllowed):
            http.get("")

    def test_sensitive_header_and_body_rejected_before_network(self):
        http = self._http()
        with self.assertRaises(SensitivePayload):
            http.get("https://api.example.com/x", headers={"Authorization": "Bearer abc"})
        with self.assertRaises(SensitivePayload):
            http.post("https://api.example.com/x", json={"phone": "13800138000"})
        with self.assertRaises(SensitivePayload):
            http.post("https://api.example.com/x", data={"id": "110101199001011234"})
        with self.assertRaises(SensitivePayload):
            http.get("https://api.example.com/x", headers={"X-Note": "sessionid=abc"})

    def test_scan_sensitive_describes_hit_without_value(self):
        self.assertEqual(scan_sensitive({"token": "x"}), "L2:字段 token")
        hit = scan_sensitive("联系 13800138000")
        self.assertEqual(hit, "L1:手机号")
        self.assertNotIn("13800138000", hit or "")
        self.assertIsNone(scan_sensitive({"ok": [1, 2, 3]}))


class JobsTest(unittest.TestCase):
    def test_requires_scheduler(self):
        jobs = Jobs("tester/jobs", None, lambda tool_id: object())
        with self.assertRaises(JobError):
            jobs.daily("08:00", lambda ctx: None)

    def test_registers_and_wraps_context(self):
        scheduler = Scheduler(now_fn=lambda: NOW)
        self.addCleanup(scheduler.stop, wait=False)
        marker = object()
        seen = []
        jobs = Jobs("tester/jobs", scheduler, lambda tool_id: marker)
        job = jobs.every(60, lambda ctx: seen.append(ctx))
        self.assertIsInstance(job.spec, JobSpec)
        self.assertEqual([item.id for item in scheduler.jobs()], [job.id])
        job.fn()
        self.assertEqual(seen, [marker])

    def test_invalid_arguments(self):
        scheduler = Scheduler(now_fn=lambda: NOW)
        self.addCleanup(scheduler.stop, wait=False)
        jobs = Jobs("tester/jobs", scheduler, lambda tool_id: object())
        with self.assertRaises(JobError):
            jobs.every(30, lambda ctx: None)
        with self.assertRaises(JobError):
            jobs.cron("bad", lambda ctx: None)
        with self.assertRaises(JobError):
            jobs.daily("08:00", "not-callable")


if __name__ == "__main__":
    unittest.main()
