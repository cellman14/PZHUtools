"""故障计数：连续失败、成功清零、阈值校验与线程安全。"""
from __future__ import annotations

import sys
import threading
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Runtime.Isolation import DEFAULT_FAULT_THRESHOLD, FaultTracker  # noqa: E402


class FaultTrackerTest(unittest.TestCase):
    def test_default_threshold(self):
        self.assertEqual(DEFAULT_FAULT_THRESHOLD, 5)
        self.assertEqual(FaultTracker().threshold, 5)

    def test_consecutive_failures_and_success_reset(self):
        tracker = FaultTracker()
        self.assertEqual(tracker.consecutive("a"), 0)
        self.assertEqual([tracker.record_failure("a") for _ in range(4)], [1, 2, 3, 4])
        tracker.record_success("a")
        self.assertEqual(tracker.consecutive("a"), 0)
        self.assertEqual(tracker.record_failure("a"), 1)

    def test_counts_are_per_tool(self):
        tracker = FaultTracker()
        tracker.record_failure("a")
        tracker.record_failure("a")
        tracker.record_failure("b")
        self.assertEqual(tracker.consecutive("a"), 2)
        self.assertEqual(tracker.consecutive("b"), 1)

    def test_reset_and_clear(self):
        tracker = FaultTracker()
        tracker.record_failure("a")
        tracker.record_failure("b")
        tracker.reset("a")
        self.assertEqual(tracker.consecutive("a"), 0)
        self.assertEqual(tracker.consecutive("b"), 1)
        tracker.clear()
        self.assertEqual(tracker.consecutive("b"), 0)

    def test_invalid_threshold(self):
        for bad in (0, -1, 1.5, True, "5"):
            with self.assertRaises(ValueError, msg=repr(bad)):
                FaultTracker(bad)  # type: ignore[arg-type]

    def test_thread_safe_increment(self):
        tracker = FaultTracker(threshold=1000)
        barrier = threading.Barrier(8)

        def worker():
            barrier.wait()
            for _ in range(100):
                tracker.record_failure("a")

        threads = [threading.Thread(target=worker) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(tracker.consecutive("a"), 800)


if __name__ == "__main__":
    unittest.main()
