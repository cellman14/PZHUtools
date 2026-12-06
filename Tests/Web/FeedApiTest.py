"""Feed HTTP API 与前端接线。

用换入/换出 feed 插件内部对象的方式打真实路由，不写真实运行数据。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Tests.support import AppTestBase  # noqa: E402

NOW_MS = 1_800_000_000_000
DAY = 86_400_000


class FeedApiTestBase(AppTestBase):
    def setUp(self):
        super().setUp()
        self.FeedItem = self.plugin_module("feed", "FeedItem").FeedItem
        FeedStore = self.plugin_module("feed", "FeedStore").FeedStore
        FeedEventLog = self.plugin_module("feed", "FeedEventLog").FeedEventLog
        registry_module = self.plugin_module("feed", "FeedSourceRegistry")
        FeedPoller = self.plugin_module("feed", "FeedPoller").FeedPoller

        self.store = FeedStore(self.tmp / "feed-api")
        self.events = FeedEventLog(self.tmp / "feed-api")
        self.registry = registry_module.FeedSourceRegistry(self.tmp / "sources_state.json")
        self.pull_items = [self.message("s1", channel="demo")]
        self.registry.register(
            registry_module.SourceSpec(
                channel="demo",
                kind="message",
                mode=registry_module.MODE_PULL,
                label="演示源",
                fetch=self._demo_fetch,
                poll_interval_sec=60,
            )
        )
        self.registry.register(
            registry_module.SourceSpec(
                channel="pushc",
                kind="message",
                mode=registry_module.MODE_PUSH,
                label="推送源",
            )
        )
        self.now = [NOW_MS / 1000]
        self.poller = FeedPoller(
            self.registry, self.store, self.events, clock=lambda: self.now[0]
        )
        feed = self.plugin("feed")
        feed.store = self.store
        feed.events = self.events
        feed.registry = self.registry
        feed.poller = self.poller

    def message(self, native_id, *, channel="demo", kind="message", ts=NOW_MS, state=None):
        return self.FeedItem(
            channel=channel,
            kind=kind,
            chat_key="c",
            native_id=native_id,
            ts=ts,
            text=f"内容 {native_id}",
            state=dict(state or {}),
        )

    def _demo_fetch(self, store):
        items, self.pull_items = self.pull_items, []
        return self.plugin_module("feed", "FeedSourceRegistry").FetchResult(
            items=items,
            events=[{"type": "demo_event", "item_key": "s1", "summary": "演示"}],
        )


class SourcesRouteTest(FeedApiTestBase):
    def test_lists_registered_sources_dynamically(self):
        data = self.client.get("/api/feed/sources").get_json()
        self.assertTrue(data["ok"])
        keys = [i["key"] for i in data["items"]]
        self.assertEqual(keys, ["demo:message", "pushc:message"])

    def test_source_fields(self):
        item = self.client.get("/api/feed/sources").get_json()["items"][0]
        for field in ("mode", "label", "poll_interval_sec", "last_pull",
                      "next_due", "last_error", "items"):
            self.assertIn(field, item)


class ItemsRouteTest(FeedApiTestBase):
    def test_items_via_api(self):
        self.store.ingest(self.message("a"), now_ms=NOW_MS)
        data = self.client.get("/api/feed/items?channel=demo&scope=all").get_json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["items"][0]["native_id"], "a")

    def test_bad_scope_rejected(self):
        r = self.client.get("/api/feed/items?scope=everything")
        self.assertEqual(r.status_code, 400)
        self.assertIn("scope", r.get_json()["error"])

    def test_default_scope_hides_archived(self):
        import time as _time

        now = int(_time.time() * 1000)  # 生命周期判定用真实时钟，锚点跟着走
        self.store.ingest(self.message("old", ts=now - 20 * DAY), now_ms=now)
        self.store.ingest(self.message("new", ts=now), now_ms=now)
        hidden = self.client.get("/api/feed/items?channel=demo").get_json()
        self.assertEqual(hidden["count"], 1, "超窗隐藏、新消息可见")
        self.assertEqual(hidden["items"][0]["native_id"], "new")
        visible = self.client.get("/api/feed/items?channel=demo&scope=all").get_json()
        self.assertEqual(visible["count"], 2)


class EventsAndPullRouteTest(FeedApiTestBase):
    def test_manual_pull_runs_source_end_to_end(self):
        r = self.client.post("/api/feed/sources/demo:message/pull")
        data = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertTrue(data["ok"])
        self.assertEqual(self.store.counts()["demo:message"], 1)
        events = self.client.get("/api/feed/events").get_json()
        self.assertEqual(events["items"][0]["type"], "demo_event")
        sources = self.client.get("/api/feed/sources").get_json()["items"]
        demo = [s for s in sources if s["key"] == "demo:message"][0]
        self.assertEqual(demo["last_error"], "")

    def test_pull_unknown_and_push_rejected(self):
        self.assertEqual(self.client.post("/api/feed/sources/none:x/pull").status_code, 400)
        r = self.client.post("/api/feed/sources/pushc:message/pull")
        self.assertEqual(r.status_code, 400)
        self.assertIn("推送型", r.get_json()["error"])

    def test_failing_source_reports_error_not_500(self):
        registry_module = self.plugin_module("feed", "FeedSourceRegistry")

        def boom(store):
            raise RuntimeError("接口改版")

        self.registry.register(
            registry_module.SourceSpec(
                channel="bad", kind="message", mode=registry_module.MODE_PULL, fetch=boom
            )
        )
        r = self.client.post("/api/feed/sources/bad:message/pull")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["ok"])
        sources = self.client.get("/api/feed/sources").get_json()["items"]
        bad = [s for s in sources if s["key"] == "bad:message"][0]
        self.assertIn("接口改版", bad["last_error"])


class FrontendWiringTest(AppTestBase):
    """数据源面板的静态接线：页面挂载点、脚本函数与导航触发缺一不可见。"""

    def _get(self, path):
        r = self.client.get(path)
        self.assertEqual(r.status_code, 200, path)
        return r.get_data(as_text=True)

    def test_connections_page_has_feed_section(self):
        page = self._get("/static/pages/connections.html")
        self.assertIn('id="feed-sources-list"', page)
        self.assertIn('id="feed-sources-refresh"', page)

    def test_connections_script_and_navigation_wired(self):
        js = self._get("/static/scripts/connections.js")
        self.assertIn("loadFeedSources", js)
        self.assertIn("/api/feed/sources", js)
        nav = self._get("/static/scripts/navigation.js")
        self.assertIn('name === "connections"', nav)
        app_js = self._get("/static/app.js")
        self.assertIn("loadFeedSources()", app_js)

    def test_feed_css_served(self):
        css = self._get("/static/styles/05-connections.css")
        self.assertIn(".feed-source-row", css)

    def test_schedule_page_and_scripts_wired(self):
        page = self._get("/static/pages/schedule.html")
        self.assertIn('id="schedule-results"', page)
        self.assertIn('id="refresh-schedule"', page)
        js = self._get("/static/scripts/schedule.js")
        self.assertIn("/api/schedule", js)
        nav = self._get("/static/scripts/navigation.js")
        self.assertIn('name === "schedule"', nav)
        app_js = self._get("/static/app.js")
        self.assertIn("loadSchedule(", app_js)

    def test_news_page_and_scripts_wired(self):
        page = self._get("/static/pages/news.html")
        self.assertIn('id="news-list"', page)
        self.assertIn('id="refresh-news"', page)
        js = self._get("/static/scripts/news.js")
        self.assertIn("/api/news", js)
        nav = self._get("/static/scripts/navigation.js")
        self.assertIn('name === "news"', nav)
        app_js = self._get("/static/app.js")
        self.assertIn("loadNews(", app_js)

    def test_schedule_news_css_served(self):
        self.assertIn(".weekly-grid", self._get("/static/styles/08-schedule.css"))
        self.assertIn(".news-row", self._get("/static/styles/09-news.css"))


if __name__ == "__main__":
    unittest.main()
