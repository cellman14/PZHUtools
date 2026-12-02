"""Feed HTTP API。

用换入/换出模块单例的方式打真实路由，不写真实 Data/feed。
"""
from __future__ import annotations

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
    MODE_PULL, MODE_PUSH, FetchResult, FeedSourceRegistry, SourceSpec,
)
from Domain.Service.FeedStore import FeedStore  # noqa: E402
from Domain.Value.FeedItem import FeedItem  # noqa: E402

NOW_MS = 1_800_000_000_000
DAY = 86_400_000


def message(native_id, *, channel="demo", kind="message", ts=NOW_MS, state=None):
    return FeedItem(channel=channel, kind=kind, chat_key="c", native_id=native_id,
                    ts=ts, text=f"内容 {native_id}", state=dict(state or {}))


class FeedApiTestBase(unittest.TestCase):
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
        self.pull_items = [message("s1", channel="demo")]
        self.registry.register(SourceSpec(channel="demo", kind="message", mode=MODE_PULL,
                                          label="演示源", fetch=self._demo_fetch,
                                          poll_interval_sec=60))
        self.registry.register(SourceSpec(channel="pushc", kind="message", mode=MODE_PUSH,
                                          label="推送源"))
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

    def _demo_fetch(self, store):
        items, self.pull_items = self.pull_items, []
        return FetchResult(items=items,
                           events=[{"type": "demo_event", "item_key": "s1", "summary": "演示"}])

    def tearDown(self):
        (self.web._feed_store, self.web._feed_event_log,
         self.web._feed_registry, self.web._feed_poller) = self._saved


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
        self.store.ingest(message("a"), now_ms=NOW_MS)
        data = self.client.get("/api/feed/items?channel=demo&scope=all").get_json()
        self.assertEqual(data["count"], 1)
        self.assertEqual(data["items"][0]["native_id"], "a")

    def test_bad_scope_rejected(self):
        r = self.client.get("/api/feed/items?scope=everything")
        self.assertEqual(r.status_code, 400)
        self.assertIn("scope", r.get_json()["error"])

    def test_default_scope_hides_archived(self):
        import time as _time
        now = int(_time.time() * 1000)   # 生命周期判定用真实时钟，锚点跟着走
        self.store.ingest(message("old", ts=now - 20 * DAY), now_ms=now)
        self.store.ingest(message("new", ts=now), now_ms=now)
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
        def boom(store):
            raise RuntimeError("接口改版")
        self.registry.register(SourceSpec(channel="bad", kind="message", mode=MODE_PULL,
                                          fetch=boom))
        r = self.client.post("/api/feed/sources/bad:message/pull")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["ok"])
        sources = self.client.get("/api/feed/sources").get_json()["items"]
        bad = [s for s in sources if s["key"] == "bad:message"][0]
        self.assertIn("接口改版", bad["last_error"])


class FrontendWiringTest(unittest.TestCase):
    """数据源面板的静态接线：页面挂载点、脚本函数与导航触发缺一不可见。"""

    @classmethod
    def setUpClass(cls):
        import Boot.WebServer as web
        cls.client = web.app.test_client()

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
