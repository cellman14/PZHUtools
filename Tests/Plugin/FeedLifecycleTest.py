"""Feed 生命周期：各 kind 失效边界、规则覆盖、媒体 TTL、清除清单。

失效语义是读取层的真值来源（默认查询过滤就靠它），边界必须钉死：
14 天内外、待办终态即时归档且不随时间过期、事件 30 天、清除默认关闭。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Tests.support import plugin_module  # noqa: E402

FeedItem = plugin_module("feed", "FeedItem").FeedItem
validate = plugin_module("feed", "FeedItem").validate
_lifecycle = plugin_module("feed", "FeedLifecycle")
DAY_MS = _lifecycle.DAY_MS
SCOPE_ACTIVE = _lifecycle.SCOPE_ACTIVE
SCOPE_ARCHIVED = _lifecycle.SCOPE_ARCHIVED
LifecycleRules = _lifecycle.LifecycleRules
classify = _lifecycle.classify
is_final = _lifecycle.is_final
media_alive = _lifecycle.media_alive
purge_due = _lifecycle.purge_due
rules_for_kind = _lifecycle.rules_for_kind

NOW = 1_800_000_000_000


def item(kind: str, *, ts=None, status=None, media=(), **kw) -> FeedItem:
    state = {}
    if status is not None:
        state["status"] = status
    return FeedItem(channel="c", kind=kind, chat_key="k", native_id="n",
                    ts=NOW if ts is None else ts, state=state, media=media, **kw)


class ClassifyMessageTest(unittest.TestCase):
    def test_within_hot_window_active(self):
        self.assertEqual(classify(item("message", ts=NOW - 14 * DAY_MS + 1), NOW), SCOPE_ACTIVE)

    def test_beyond_hot_window_archived(self):
        # 边界语义：窗口内含边界（<= 14 天仍 active），超出 1ms 即归档
        self.assertEqual(classify(item("message", ts=NOW - 14 * DAY_MS - 1), NOW), SCOPE_ARCHIVED)
        self.assertEqual(classify(item("message", ts=NOW - 90 * DAY_MS), NOW), SCOPE_ARCHIVED)

    def test_hot_days_override(self):
        rules = rules_for_kind("message", {"hot_days": 3})
        self.assertEqual(classify(item("message", ts=NOW - 4 * DAY_MS), NOW, rules), SCOPE_ARCHIVED)
        self.assertEqual(classify(item("message", ts=NOW - 2 * DAY_MS), NOW, rules), SCOPE_ACTIVE)

    def test_unknown_kind_follows_message_window(self):
        """新 kind 不需要改生命周期代码：按 message 时间窗保守处理。"""
        self.assertEqual(classify(item("rss_entry", ts=NOW - 1 * DAY_MS), NOW), SCOPE_ACTIVE)
        self.assertEqual(classify(item("rss_entry", ts=NOW - 60 * DAY_MS), NOW), SCOPE_ARCHIVED)


class ClassifyTodoTest(unittest.TestCase):
    def test_pending_todo_never_expires_by_time(self):
        """一个月前布置但未提交的作业仍是当前待办：待办活性由状态决定。"""
        self.assertEqual(classify(item("todo", ts=NOW - 40 * DAY_MS, status="未提交"), NOW), SCOPE_ACTIVE)

    def test_final_state_archives_immediately(self):
        for status in ("已提交", "待批阅", "已完成", "已截止"):
            self.assertEqual(classify(item("todo", ts=NOW, status=status), NOW), SCOPE_ARCHIVED, status)

    def test_pending_without_status_is_active(self):
        self.assertEqual(classify(item("todo", ts=NOW), NOW), SCOPE_ACTIVE)

    def test_custom_final_states(self):
        rules = rules_for_kind("todo", {"final_states": ["done"]})
        self.assertTrue(is_final(item("todo", status="done"), rules))
        self.assertFalse(is_final(item("todo", status="已提交"), rules))


class ClassifyEventTest(unittest.TestCase):
    def test_recent_event_active(self):
        self.assertEqual(classify(item("event", ts=NOW - 29 * DAY_MS), NOW), SCOPE_ACTIVE)

    def test_old_event_archived(self):
        self.assertEqual(classify(item("event", ts=NOW - 30 * DAY_MS - 1), NOW), SCOPE_ARCHIVED)


class MediaAliveTest(unittest.TestCase):
    def test_no_media_always_alive(self):
        self.assertTrue(media_alive(item("message", ts=NOW - 400 * DAY_MS), NOW))

    def test_media_ttl_boundary(self):
        m = ({"kind": "image", "url": "http://x"},)
        self.assertTrue(media_alive(item("message", ts=NOW - 30 * DAY_MS, media=m), NOW))
        self.assertFalse(media_alive(item("message", ts=NOW - 30 * DAY_MS - 1, media=m), NOW))

    def test_media_ttl_override(self):
        rules = rules_for_kind("message", {"media_ttl_days": 7})
        m = ({"kind": "image"},)
        self.assertFalse(media_alive(item("message", ts=NOW - 8 * DAY_MS, media=m), NOW, rules))


class RulesOverrideTest(unittest.TestCase):
    def test_bad_overrides_ignored(self):
        rules = rules_for_kind("message", {"hot_days": "abc", "media_ttl_days": -5,
                                           "hot_days_x": 1, "final_states": "x"})
        self.assertEqual(rules, LifecycleRules())

    def test_bool_is_not_int(self):
        self.assertEqual(rules_for_kind("message", {"hot_days": True}), LifecycleRules())

    def test_upper_limit_enforced(self):
        self.assertEqual(rules_for_kind("message", {"hot_days": 10 ** 9}), LifecycleRules())


class PurgeDueTest(unittest.TestCase):
    def test_disabled_by_default(self):
        self.assertEqual(purge_due(["2026-01", "2026-09"], NOW, 0), [])

    def test_old_months_selected(self):
        # NOW = 2027-01-15（1_800_000_000_000ms）；保留 3 个月 → 截止线约 2026-10-14
        due = purge_due(["2026-11", "2026-12", "2026-05"], NOW, 3)
        self.assertEqual(due, ["2026-05"])

    def test_empty_months(self):
        self.assertEqual(purge_due([], NOW, 6), [])


class FeedItemValidateTest(unittest.TestCase):
    def _base(self, **kw):
        d = {"channel": "c", "kind": "message", "chat_key": "k", "native_id": "n",
             "ts": 1700000000000}
        d.update(kw)
        return d

    def test_valid_minimal(self):
        self.assertEqual(validate(self._base()), [])

    def test_missing_required(self):
        errors = validate({"kind": "message", "native_id": "n", "ts": 1})
        self.assertTrue(any("channel" in e for e in errors))

    def test_bad_ts(self):
        self.assertTrue(validate(self._base(ts="x")))
        self.assertTrue(validate(self._base(ts=0)))

    def test_state_whitelist_enforced(self):
        self.assertTrue(validate(self._base(state={"likes": 3})))
        self.assertEqual(validate(self._base(state={"unread": True})), [])
        self.assertTrue(validate(self._base(state={"unread": "yes"})))

    def test_rating_range(self):
        self.assertEqual(validate(self._base(rating=10)), [])
        self.assertEqual(validate(self._base(rating=None)), [])
        self.assertTrue(validate(self._base(rating=11)))
        self.assertTrue(validate(self._base(rating=True)))

    def test_roundtrip_dict(self):
        original = item("todo", status="未提交", tags=("#考试",), media=({"kind": "image"},))
        restored = FeedItem.from_dict(original.to_dict())
        self.assertEqual(restored.key, original.key)
        self.assertEqual(restored.state, {"status": "未提交"})
        self.assertEqual(restored.tags, ("#考试",))

    def test_from_dict_tolerates_unknown_state(self):
        """坏档里的越权状态键在读回时丢弃，而不是带着它们继续跑。"""
        d = item("message").to_dict()
        d["state"]["secret"] = 1
        self.assertNotIn("secret", FeedItem.from_dict(d).state)


if __name__ == "__main__":
    unittest.main()
