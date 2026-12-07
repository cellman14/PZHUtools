"""TtlCache：命中、过期、容量与非法参数。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Data.Cache import TtlCache  # noqa: E402


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TtlCacheTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.cache = TtlCache(ttl=30.0, clock=self.clock)

    def test_miss_returns_none(self):
        self.assertIsNone(self.cache.get(("todos", False)))

    def test_hit_within_ttl(self):
        self.cache.set(("todos", False), ["a"])
        self.clock.advance(29.9)
        self.assertEqual(self.cache.get(("todos", False)), ["a"])

    def test_expires_after_ttl(self):
        self.cache.set("k", "v")
        self.clock.advance(30.0)
        self.assertIsNone(self.cache.get("k"))

    def test_zero_ttl_never_hits(self):
        cache = TtlCache(ttl=0.0, clock=self.clock)
        cache.set("k", "v")
        self.assertIsNone(cache.get("k"))

    def test_keys_are_independent(self):
        self.cache.set(("messages", "", 50), ["a"])
        self.assertIsNone(self.cache.get(("messages", "", 10)))

    def test_none_is_not_cached(self):
        self.cache.set("k", None)
        self.assertIsNone(self.cache.get("k"))

    def test_clear(self):
        self.cache.set("k", "v")
        self.cache.clear()
        self.assertIsNone(self.cache.get("k"))

    def test_evicts_when_full(self):
        cache = TtlCache(ttl=30.0, clock=self.clock, max_entries=2)
        cache.set("a", 1)
        self.clock.advance(1)
        cache.set("b", 2)
        self.clock.advance(1)
        cache.set("c", 3)
        self.assertIsNone(cache.get("a"))
        self.assertEqual(cache.get("b"), 2)
        self.assertEqual(cache.get("c"), 3)

    def test_negative_ttl_rejected(self):
        with self.assertRaises(ValueError):
            TtlCache(ttl=-1)


if __name__ == "__main__":
    unittest.main()
