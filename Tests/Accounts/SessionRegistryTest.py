"""SessionRegistry：TTL、关闭动作、批量清理与异常吞掉。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.session.SessionRegistry import SessionRegistry  # noqa: E402


class SessionRegistryTest(unittest.TestCase):
    def setUp(self):
        self.now = [100.0]
        self.closed: list[dict] = []
        self.registry = SessionRegistry(
            300.0, closer=lambda ctx: self.closed.append(ctx), clock=lambda: self.now[0]
        )

    def test_put_get_same_object(self):
        context = {"session": object()}
        self.registry.put("t1", context)
        self.assertIs(self.registry.get("t1"), context)
        self.assertEqual(len(self.registry), 1)

    def test_expiry_closes_and_returns_none(self):
        self.registry.put("t1", {"session": 1})
        self.now[0] += 300.0
        self.assertIsNotNone(self.registry.get("t1"), "边界含 TTL")
        self.now[0] += 0.1
        self.assertIsNone(self.registry.get("t1"))
        self.assertEqual(self.closed, [{"session": 1}])
        self.assertEqual(len(self.registry), 0)

    def test_pop_and_close(self):
        self.registry.put("t1", {"a": 1})
        self.assertEqual(self.registry.pop("t1"), {"a": 1})
        self.assertIsNone(self.registry.pop("t1"))
        self.registry.put("t2", {"b": 2})
        self.registry.close("t2")
        self.assertEqual(self.closed, [{"b": 2}])

    def test_sweep_removes_only_expired(self):
        self.registry.put("old", {"x": 1})
        self.now[0] += 200.0
        self.registry.put("new", {"x": 2})
        self.now[0] += 200.0
        self.assertEqual(self.registry.sweep(), ["old"])
        self.assertEqual(len(self.registry), 1)

    def test_close_all(self):
        self.registry.put("a", {"x": 1})
        self.registry.put("b", {"x": 2})
        self.registry.close_all()
        self.assertEqual(len(self.closed), 2)
        self.assertEqual(len(self.registry), 0)

    def test_closer_exception_swallowed(self):
        registry = SessionRegistry(1.0, closer=lambda ctx: (_ for _ in ()).throw(RuntimeError("boom")),
                                   clock=lambda: self.now[0])
        registry.put("t", {"x": 1})
        self.now[0] += 2.0
        self.assertIsNone(registry.get("t"))

    def test_empty_token_rejected(self):
        with self.assertRaises(ValueError):
            self.registry.put("", {})

    def test_age_and_tokens(self):
        self.registry.put("t1", {"a": 1})
        self.now[0] += 42.0
        self.assertEqual(self.registry.age("t1"), 42.0)
        self.assertIsNone(self.registry.age("missing"))
        self.registry.put("t2", {"b": 2})
        self.assertEqual(sorted(self.registry.tokens()), ["t1", "t2"])
        self.now[0] += 300.0
        self.assertEqual(self.registry.tokens(), ["t2"], "tokens 会先清理过期项")
        self.assertEqual(self.closed, [{"a": 1}])


if __name__ == "__main__":
    unittest.main()
