"""FeedSourceRegistry 与 FeedPoller：注册契约、健康态持久化、退避、互斥、每日清除。

调度纪律（互斥、单源失败不外溢、退避封顶、物理清除三步留痕）在这里钉死。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Tests.support import plugin_module  # noqa: E402

_poller = plugin_module("feed", "FeedPoller")
FeedPoller = _poller.FeedPoller
PollError = _poller.PollError
FeedEventLog = plugin_module("feed", "FeedEventLog").FeedEventLog
_registry = plugin_module("feed", "FeedSourceRegistry")
MODE_PULL = _registry.MODE_PULL
MODE_PUSH = _registry.MODE_PUSH
FetchResult = _registry.FetchResult
FeedSourceRegistry = _registry.FeedSourceRegistry
SourceSpec = _registry.SourceSpec
FeedStore = plugin_module("feed", "FeedStore").FeedStore
FeedItem = plugin_module("feed", "FeedItem").FeedItem

NOW_SEC = 1_800_000_000.0
NOW_MS = 1_800_000_000_000


def message(native_id: str, ts: int = NOW_MS) -> FeedItem:
    return FeedItem(channel="c", kind="k", chat_key="chat", native_id=native_id, ts=ts)


class RegistryTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.registry = FeedSourceRegistry(self.tmp / "sources_state.json")

    def test_register_and_list(self):
        self.registry.register(SourceSpec(channel="qq", kind="message", mode=MODE_PUSH, label="QQ"))
        self.registry.register(SourceSpec(channel="chaoxing", kind="todo", mode=MODE_PULL,
                                          label="待办", fetch=lambda store: FetchResult(),
                                          poll_interval_sec=600))
        keys = [s.key for s in self.registry.list_specs()]
        self.assertEqual(keys, ["chaoxing:todo", "qq:message"])

    def test_contract_violations_rejected(self):
        with self.assertRaises(ValueError):
            SourceSpec(channel="x", kind="y", mode="both")            # 非法 mode
        with self.assertRaises(ValueError):
            SourceSpec(channel="x", kind="y", mode=MODE_PULL)         # pull 缺 fetch
        with self.assertRaises(ValueError):
            SourceSpec(channel="x", kind="y", mode=MODE_PUSH, fetch=lambda s: FetchResult())
        spec = SourceSpec(channel="x", kind="y", mode=MODE_PULL, fetch=lambda s: FetchResult(),
                          poll_interval_sec=1)
        self.assertEqual(spec.poll_interval_sec, 30, "间隔下限保护")

    def test_duplicate_register_replaces(self):
        self.registry.register(SourceSpec("a", "b", MODE_PULL, fetch=lambda s: FetchResult()))
        self.registry.register(SourceSpec("a", "b", MODE_PULL, label="新版",
                                          fetch=lambda s: FetchResult()))
        self.assertEqual(self.registry.get("a:b").label, "新版")
        self.assertEqual(len(self.registry.list_specs()), 1)

    def test_status_persists_across_instances(self):
        self.registry.mark_success("c:k", NOW_SEC, interval_sec=120)
        again = FeedSourceRegistry(self.tmp / "sources_state.json")
        status = again.status("c:k")
        self.assertEqual(status["last_pull"], int(NOW_SEC))
        self.assertEqual(status["next_due"], int(NOW_SEC) + 120)

    def test_failure_backoff_doubles_and_caps(self):
        self.registry.register(SourceSpec("c", "k", MODE_PULL, fetch=lambda s: FetchResult(),
                                          poll_interval_sec=300))
        first = self.registry.mark_failure("c:k", NOW_SEC, "网络错误")
        second = self.registry.mark_failure("c:k", NOW_SEC, "还是错")
        self.assertEqual(first, 600)
        self.assertEqual(second, 1200)
        for _ in range(8):
            backoff = self.registry.mark_failure("c:k", NOW_SEC, "x")
        self.assertLessEqual(backoff, 1800, "退避封顶 30 分钟")
        # 成功后计数清零、错误清空
        self.registry.mark_success("c:k", NOW_SEC, interval_sec=300)
        status = self.registry.status("c:k")
        self.assertEqual(status["failures"], 0)
        self.assertEqual(status["last_error"], "")


class PollerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")
        self.events = FeedEventLog(self.tmp / "feed")
        self.registry = FeedSourceRegistry(self.tmp / "sources_state.json")
        self.now = [NOW_SEC]
        self.poller = FeedPoller(self.registry, self.store, self.events,
                                 clock=lambda: self.now[0], tick_seconds=0.01,
                                 trash_dir=self.tmp / "trash")

    def _register(self, fetch, interval=300, channel="c", kind="k"):
        self.registry.register(SourceSpec(channel, kind, MODE_PULL, fetch=fetch,
                                          poll_interval_sec=interval))

    def test_pull_ingests_items_and_emits_events(self):
        calls = {"n": 0}

        def fetch(store):
            calls["n"] += 1
            return FetchResult(items=[message("m1")],
                               events=[{"type": "demo_new", "item_key": "m1", "summary": "来了"}])

        self._register(fetch)
        self.assertEqual(self.poller.run_due(self.now[0]), ["c:k"])
        self.assertEqual(calls["n"], 1)
        self.assertIsNotNone(self.store.get("c", "k", "m1"))
        rows = self.events.recent(limit=5, now_ms=NOW_MS)
        self.assertEqual(rows[0]["type"], "demo_new")
        self.assertEqual(rows[0]["source"], "c:k")

    def test_not_due_again_until_interval(self):
        self._register(lambda store: FetchResult(items=[message("m1")]), interval=300)
        self.poller.run_due(self.now[0])
        self.now[0] += 100
        self.assertEqual(self.poller.run_due(self.now[0]), [], "间隔未到不重复拉")
        self.now[0] += 201
        self.assertEqual(self.poller.run_due(self.now[0]), ["c:k"])

    def test_push_source_never_pulled(self):
        self.registry.register(SourceSpec("qq", "message", MODE_PUSH))
        self.assertEqual(self.poller.run_due(self.now[0]), [])

    def test_failure_isolated_and_backoff_applied(self):
        ok_fetch_calls = {"n": 0}

        def ok_fetch(store):
            ok_fetch_calls["n"] += 1
            return FetchResult(items=[message("ok", ts=NOW_MS)])

        def bad_fetch(store):
            raise RuntimeError("登录失效")

        self.registry.register(SourceSpec("good", "k", MODE_PULL, fetch=ok_fetch,
                                          poll_interval_sec=300))
        self.registry.register(SourceSpec("bad", "k", MODE_PULL, fetch=bad_fetch,
                                          poll_interval_sec=300))
        done = self.poller.run_due(self.now[0])
        self.assertEqual(sorted(done), ["bad:k", "good:k"], "一个坏源不拖垮好源")
        self.assertEqual(ok_fetch_calls["n"], 1)
        self.assertIn("登录失效", self.registry.status("bad:k")["last_error"])
        self.assertEqual(self.registry.status("bad:k")["next_due"], int(NOW_SEC) + 600)

    def test_invalid_item_from_adapter_fails_source(self):
        """适配器产出非法条目 = 适配器缺陷：整源记失败，不静默吞。"""

        def bad(store):
            return FetchResult(items=[message("")])   # native_id 为空 → ValueError

        self._register(bad)
        self.assertEqual(self.poller.run_due(self.now[0]), ["c:k"])
        self.assertTrue(self.registry.status("c:k")["last_error"])

    def test_pull_now_and_busy(self):
        def fetch(store):
            return FetchResult(items=[message("m1")])

        self._register(fetch)
        result = self.poller.pull_now("c:k")
        self.assertTrue(result["ok"])
        # 模拟正在执行：claim 后 pull_now 应拒绝
        self.assertTrue(self.poller._claim("c:k"))
        with self.assertRaises(PollError):
            self.poller.pull_now("c:k")
        self.poller._release("c:k")
        with self.assertRaises(PollError):
            self.poller.pull_now("missing:k")

    def test_claim_prevents_reentrant_run_due(self):
        self._register(lambda store: FetchResult())
        self.assertTrue(self.poller._claim("c:k"))
        self.assertEqual(self.poller.run_due(self.now[0]), [], "执行中的源不被 tick 重复认领")
        self.poller._release("c:k")

    def test_empty_event_type_dropped_silently(self):
        def fetch(store):
            return FetchResult(items=[], events=[{"type": "  "}, {"type": "ok_event"}])

        self._register(fetch)
        self.poller.run_due(self.now[0])
        rows = self.events.recent(limit=5, now_ms=NOW_MS)
        self.assertEqual([r["type"] for r in rows], ["ok_event"])


class DailyMaintenanceTest(unittest.TestCase):
    def _make(self, retention):
        tmp = Path(tempfile.mkdtemp())
        store = FeedStore(tmp / "feed")
        events = FeedEventLog(tmp / "feed")
        registry = FeedSourceRegistry(tmp / "sources_state.json")
        now = [NOW_SEC]
        poller = FeedPoller(registry, store, events, clock=lambda: now[0],
                            retention_provider=lambda: retention, trash_dir=tmp / "trash")
        return tmp, store, events, poller, now

    def test_retention_zero_never_touches_files(self):
        tmp, store, events, poller, now = self._make(0)
        store.ingest(message("ancient", ts=NOW_MS - 400 * 86_400_000), now_ms=NOW_MS)
        poller._daily_maintenance(now[0])
        poller._daily_maintenance(now[0] + 86_400)   # 第二天也不会
        self.assertEqual(store.counts()["c:k"], 1)
        self.assertEqual(events.recent(limit=5, now_ms=NOW_MS + 86_400_000), [])

    def test_purge_moves_and_logs(self):
        tmp, store, events, poller, now = self._make(1)
        store.ingest(message("ancient", ts=NOW_MS - 400 * 86_400_000), now_ms=NOW_MS)
        store.ingest(message("fresh", ts=NOW_MS), now_ms=NOW_MS)
        poller._daily_maintenance(now[0])
        moved = list((tmp / "trash").glob("*.json"))
        self.assertEqual(len(moved), 1, "旧月份进 trash")
        self.assertEqual(store.counts()["c:k"], 1, "新数据不受影响")
        rows = events.recent(limit=5, now_ms=NOW_MS)
        self.assertEqual(rows[0]["type"], "data_purged")
        self.assertIn("trash", rows[0]["summary"])


if __name__ == "__main__":
    unittest.main()
