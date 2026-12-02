"""可扩展性验收：新渠道全链路接入不改任何核心模块。

这条测试就是"渠道可扩展"的验收标准本体：
1. 只写一个适配器闭包 + register 一个 SourceSpec（与真实渠道完全同等待遇），
   走完 注册 → 拉取 → 去重 → 状态变迁 → 事件 → API 可查 全链路；
2. 静态守护：核心模块（Store/Registry/Poller/Item/Lifecycle/EventLog）的代码里
   不允许出现渠道名字符串字面量——谁把渠道写死进核心，这条测试就红。
"""
from __future__ import annotations

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Domain.Service.FeedEventLog import FeedEventLog  # noqa: E402
from Domain.Service.FeedSourceRegistry import (  # noqa: E402
    MODE_PULL, FetchResult, FeedSourceRegistry, SourceSpec,
)
from Domain.Service.FeedStore import FeedStore  # noqa: E402
from Domain.Value.FeedItem import FeedItem  # noqa: E402

NOW_MS = 1_800_000_000_000

CORE_MODULES = [
    "Src/Domain/Service/FeedStore.py",
    "Src/Domain/Service/FeedEventLog.py",
    "Src/Domain/Service/FeedSourceRegistry.py",
    "Src/Domain/Value/FeedItem.py",
    "Src/Domain/Value/FeedLifecycle.py",
    "Src/Application/Usecase/FeedPoller.py",
]
CHANNEL_LITERALS = re.compile(r"[\"'](chaoxing|jwci|wecom|napcat|qq)[\"']", re.IGNORECASE)


def fake_item(native_id, *, ts=NOW_MS, unread=True):
    return FeedItem(channel="wecom", kind="message", chat_key="app",
                    native_id=native_id, ts=ts, text=f"企微消息 {native_id}",
                    state={"unread": unread})


class FakeChannelEndToEndTest(unittest.TestCase):
    """假渠道（we-com 风格）全链路：全程未修改任何核心模块源码。"""

    @classmethod
    def setUpClass(cls):
        import Boot.WebServer as web
        cls.web = web
        cls.client = web.app.test_client()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = FeedStore(self.tmp / "feed")
        self.events = FeedEventLog(self.tmp / "feed")
        self.registry = FeedSourceRegistry(self.tmp / "sources_state.json")
        self.snapshot = [fake_item("w1"), fake_item("w2", unread=False)]
        self.pulls = {"n": 0}

        # —— 这里就是"接入一个新渠道"的全部代码 ——
        def fetch(store):
            self.pulls["n"] += 1
            return FetchResult(
                items=list(self.snapshot),
                events=[{"type": "wecom_first_pull", "summary": f"第 {self.pulls['n']} 次拉取"}],
            )

        self.registry.register(SourceSpec(channel="wecom", kind="message", mode=MODE_PULL,
                                          label="企业微信（假）", fetch=fetch,
                                          poll_interval_sec=120))
        from Application.Usecase.FeedPoller import FeedPoller
        self.now = [NOW_MS / 1000]
        self.poller = FeedPoller(self.registry, self.store, self.events,
                                 clock=lambda: self.now[0])
        self._saved = (self.web._feed_store, self.web._feed_event_log,
                       self.web._feed_registry, self.web._feed_poller)
        self.web._feed_store = self.store
        self.web._feed_event_log = self.events
        self.web._feed_registry = self.registry
        self.web._feed_poller = self.poller

    def tearDown(self):
        (self.web._feed_store, self.web._feed_event_log,
         self.web._feed_registry, self.web._feed_poller) = self._saved

    def test_full_chain_without_core_changes(self):
        # 1) 源自动出现在 API（前端连接页也照此渲染，无需改前端）
        sources = self.client.get("/api/feed/sources").get_json()["items"]
        self.assertIn("wecom:message", [s["key"] for s in sources])

        # 2) 手动拉取 → 条目入库、事件进日志
        r = self.client.post("/api/feed/sources/wecom:message/pull")
        self.assertTrue(r.get_json()["ok"])
        items = self.client.get("/api/feed/items?channel=wecom&scope=all").get_json()
        self.assertEqual(items["count"], 2)

        # 3) 去重：再拉一次不产生新条目
        self.client.post("/api/feed/sources/wecom:message/pull")
        self.assertEqual(self.store.counts()["wecom:message"], 2)

        # 4) 状态变迁：w1 已读
        self.snapshot = [fake_item("w1", unread=False), fake_item("w2", unread=False)]
        self.client.post("/api/feed/sources/wecom:message/pull")
        row = self.store.get("wecom", "message", "w1")
        self.assertFalse(row["state"]["unread"])

        # 5) 事件可查
        events = self.client.get("/api/feed/events").get_json()["items"]
        self.assertTrue(any(e["type"] == "wecom_first_pull" for e in events))

    def test_channel_is_just_a_feature_in_queries(self):
        self.client.post("/api/feed/sources/wecom:message/pull")
        mixed = self.store.ingest(
            FeedItem(channel="qq", kind="message", chat_key="group:1",
                     native_id="q1", ts=NOW_MS, text="qq 消息"), now_ms=NOW_MS)
        self.assertEqual(mixed, "created")
        everything = self.client.get("/api/feed/items?scope=all").get_json()
        channels = {row["channel"] for row in everything["items"]}
        self.assertEqual(channels, {"qq", "wecom"}, "不同渠道在同一查询面汇合")


class CoreHasNoChannelNamesTest(unittest.TestCase):
    """静态守护：核心模块里不允许出现渠道名字符串字面量。"""

    def test_core_modules_free_of_channel_literals(self):
        app_dir = ROOT / "App" / "pzhutools"
        offenders = []
        for rel in CORE_MODULES:
            text = (app_dir / rel).read_text(encoding="utf-8")
            for match in CHANNEL_LITERALS.finditer(text):
                offenders.append(f"{rel}: {match.group(0)}")
        self.assertEqual(offenders, [], "渠道名只能出现在适配器与装配层，不能进核心")


if __name__ == "__main__":
    unittest.main()
