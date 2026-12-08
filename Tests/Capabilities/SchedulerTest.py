"""调度器：规则解析、下一次运行时间、执行、退避、取消与队列上限。"""
from __future__ import annotations

import sys
import threading
import time
import unittest
from datetime import datetime, timedelta
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Errors import JobError  # noqa: E402
from Runtime.Scheduler import (  # noqa: E402
    BACKOFF_BASE,
    BACKOFF_CAP,
    JobSpec,
    Scheduler,
)

NOW = datetime(2026, 12, 8, 10, 30, 0)


def _wait(predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


class JobSpecTest(unittest.TestCase):
    def test_daily_before_and_after_time(self):
        spec = JobSpec("daily", "08:00")
        self.assertEqual(spec.next_after(NOW), datetime(2026, 12, 9, 8, 0))
        self.assertEqual(
            spec.next_after(datetime(2026, 12, 8, 7, 0)), datetime(2026, 12, 8, 8, 0)
        )

    def test_daily_rejects_bad_time(self):
        for value in ("8", "25:00", "08:60", "08:00:00", "ab:cd", ""):
            with self.assertRaises(JobError, msg=value):
                JobSpec("daily", value)

    def test_every_minimum_and_next(self):
        self.assertEqual(JobSpec("every", "60").next_after(NOW), NOW + timedelta(seconds=60))
        with self.assertRaises(JobError):
            JobSpec("every", "59")
        with self.assertRaises(JobError):
            JobSpec("every", "abc")

    def test_cron_step(self):
        spec = JobSpec("cron", "*/5 * * * *")
        self.assertEqual(spec.next_after(NOW), datetime(2026, 12, 8, 10, 35))

    def test_cron_weekday(self):
        spec = JobSpec("cron", "0 8 * * 1")
        nxt = spec.next_after(NOW)
        self.assertEqual(nxt.weekday(), 0)
        self.assertEqual((nxt.hour, nxt.minute), (8, 0))
        self.assertGreater(nxt, NOW)
        self.assertLessEqual(nxt - NOW, timedelta(days=7))

    def test_cron_list_and_range(self):
        spec = JobSpec("cron", "10,20 9-11 * * *")
        self.assertEqual(spec.next_after(datetime(2026, 12, 8, 9, 15)), datetime(2026, 12, 8, 9, 20))
        self.assertEqual(spec.next_after(datetime(2026, 12, 8, 11, 25)), datetime(2026, 12, 9, 9, 10))

    def test_cron_rejects_bad_expressions(self):
        for expr in ("* * * *", "60 * * * *", "*/0 * * * *", "0 0 * *", "x * * * *", "0 0 0 * *"):
            with self.assertRaises(JobError, msg=expr):
                JobSpec("cron", expr)

    def test_unknown_kind(self):
        with self.assertRaises(JobError):
            JobSpec("weekly", "1")


class SchedulerTest(unittest.TestCase):
    def _scheduler(self, **kwargs) -> Scheduler:
        options = {"tick": 0.05, "now_fn": lambda: NOW}
        options.update(kwargs)
        scheduler = Scheduler(**options)
        self.addCleanup(scheduler.stop, wait=False)
        return scheduler

    def test_runs_due_job_once_and_reschedules(self):
        scheduler = self._scheduler()
        scheduler.start()
        done = threading.Event()
        job = scheduler.schedule("tester/a", JobSpec("every", "60"), done.set)
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(done.wait(2))
        self.assertTrue(_wait(lambda: scheduler.jobs() and scheduler.jobs()[0].next_run > NOW))
        self.assertEqual(job.failures, 0)

    def test_failure_backoff_and_fault_hook(self):
        faults: list[tuple[str, BaseException]] = []
        scheduler = self._scheduler(on_fault=lambda tool_id, exc: faults.append((tool_id, exc)))
        scheduler.start()

        def boom() -> None:
            raise RuntimeError("task boom")

        job = scheduler.schedule("tester/fail", JobSpec("every", "60"), boom)
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(_wait(lambda: job.failures == 1))
        self.assertEqual(job.next_run, NOW + timedelta(seconds=BACKOFF_BASE))
        self.assertIn("task boom", job.last_error)
        self.assertEqual(faults[0][0], "tester/fail")

        scheduler.tick(NOW + timedelta(hours=2))
        self.assertTrue(_wait(lambda: job.failures == 2))
        self.assertEqual(job.next_run, NOW + timedelta(seconds=BACKOFF_BASE * 2))
        self.assertLessEqual(scheduler._backoff(30), BACKOFF_CAP)

    def test_success_after_failure_resets_counters(self):
        scheduler = self._scheduler()
        scheduler.start()
        state = {"fail": True}

        def flaky() -> None:
            if state["fail"]:
                raise RuntimeError("once")

        job = scheduler.schedule("tester/flaky", JobSpec("every", "60"), flaky)
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(_wait(lambda: job.failures == 1))
        state["fail"] = False
        scheduler.tick(NOW + timedelta(hours=2))
        self.assertTrue(_wait(lambda: job.failures == 0))
        self.assertEqual(job.next_run, NOW + timedelta(seconds=60))

    def test_cancel_and_cancel_tool(self):
        scheduler = self._scheduler()
        first = scheduler.schedule("tester/one", JobSpec("every", "60"), lambda: None)
        second = scheduler.schedule("tester/two", JobSpec("every", "60"), lambda: None)
        scheduler.cancel(first)
        self.assertEqual([job.id for job in scheduler.jobs()], [second.id])
        scheduler.cancel_tool("tester/two")
        self.assertEqual(scheduler.jobs(), [])

    def test_timeout_marks_failure_and_frees_slot_on_return(self):
        faults: list[str] = []
        scheduler = self._scheduler(
            timeout=1.0, on_fault=lambda tool_id, _exc: faults.append(tool_id)
        )
        scheduler.start()
        release = threading.Event()
        job = scheduler.schedule("tester/slow", JobSpec("every", "60"), release.wait)
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(_wait(lambda: job.running))
        with scheduler._lock:
            execution = scheduler._active[job.id]
            execution.started = time.monotonic() - 3600
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(job.timed_out)
        self.assertEqual(job.failures, 1)
        self.assertEqual(faults, ["tester/slow"])
        release.set()
        self.assertTrue(_wait(lambda: not job.running))
        self.assertEqual(job.failures, 1)  # 超时后完成不再重复计失败

    def test_same_tool_serial_and_queue_cap(self):
        scheduler = self._scheduler(max_queue=10)
        scheduler.start()
        release = threading.Event()
        blocker = scheduler.schedule("tester/serial", JobSpec("every", "60"), release.wait)
        scheduler.tick(NOW + timedelta(hours=1))
        self.assertTrue(_wait(lambda: blocker.running))

        extras = [
            scheduler.schedule("tester/serial", JobSpec("every", "60"), lambda: None)
            for _ in range(12)
        ]
        for job in extras:
            job.next_run = NOW - timedelta(seconds=1)
        scheduler.tick(NOW)
        queue = scheduler._queues["tester/serial"]
        self.assertEqual(len(queue), 10)
        dropped = [job.id for job in extras if job.id not in {item.id for item in queue}]
        self.assertEqual(len(dropped), 2)
        self.assertFalse(blocker.running is False)
        release.set()
        self.assertTrue(_wait(lambda: not blocker.running))
        scheduler.cancel_tool("tester/serial")

    def test_tick_without_start_does_not_submit(self):
        scheduler = self._scheduler()
        called = []
        job = scheduler.schedule("tester/idle", JobSpec("every", "60"), lambda: called.append(1))
        scheduler.tick(NOW + timedelta(hours=1))
        time.sleep(0.05)
        self.assertEqual(called, [])
        self.assertFalse(job.running)

    def test_stop_stops_loop(self):
        scheduler = self._scheduler()
        scheduler.start()
        self.assertTrue(scheduler.running)
        scheduler.stop()
        self.assertFalse(scheduler.running)


if __name__ == "__main__":
    unittest.main()
