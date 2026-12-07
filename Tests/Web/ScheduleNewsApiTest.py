"""课表与公告 HTTP API：参数校验、频道合并排序与触发整形。

路由打真实 Flask test_client；教务状态函数按模块名打桩，公告只换入
NewsStore/刷新器，不碰真实运行数据与网络。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Tests.support import AppTestBase  # noqa: E402
from Kernel.exceptions import ConfigError, UpstreamError  # noqa: E402


class ScheduleApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.routes = self.plugin_module("schedule", "routes")

    def test_bad_source_rejected(self):
        r = self.client.get("/api/schedule?source=both")
        self.assertEqual(r.status_code, 400)
        self.assertIn("source", r.get_json()["error"])

    def test_default_query_forwarded(self):
        payload = {"ok": True, "source": "zx", "cached": False, "items": {}}
        with patch.object(
            self.routes, "query_schedule", return_value=(payload, 200)
        ) as fake:
            r = self.client.get("/api/schedule")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["source"], "zx")
        kwargs = fake.call_args.kwargs
        self.assertEqual(kwargs["source"], "")
        self.assertFalse(kwargs["refresh"])
        self.assertIs(kwargs["data"], self.data)

    def test_jwci_source_and_refresh_forwarded(self):
        with patch.object(
            self.routes, "query_schedule", return_value=({"ok": True, "items": {}}, 200)
        ) as fake:
            self.client.get("/api/schedule?source=jwci&refresh=1")
        kwargs = fake.call_args.kwargs
        self.assertEqual(kwargs["source"], "jwci")
        self.assertTrue(kwargs["refresh"])


class JwciApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.routes = self.plugin_module("schedule", "routes")

    def test_status_payload(self):
        state = lambda source, kind: SimpleNamespace(
            present=kind in ("password", "cookies", "token"),
            saved_time="2026-12-05 10:00:00" if kind == "token" else None,
        )
        with patch.object(self.accounts, "credential_state", side_effect=state), \
                patch.object(self.routes, "jwci_cache_summary",
                             return_value={"semesters": []}), \
                patch.object(self.routes, "cached_semester", return_value=""), \
                patch.object(self.routes, "suggest_semester",
                             return_value="2025-2026-2"):
            data = self.client.get("/api/jwci/status").get_json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["credentials_configured"])
        self.assertTrue(data["cookies_saved"])
        self.assertTrue(data["zx_token_saved"])
        self.assertEqual(data["zx_token_saved_time"], "2026-12-05 10:00:00")
        self.assertEqual(data["suggested_semester"], "2025-2026-2")
        self.assertIn("cache", data)

    def test_sync_missing_semester_is_400(self):
        with patch.object(
            self.routes, "sync_jwci", side_effect=ConfigError("请先指定教务学期")
        ):
            r = self.client.post("/api/jwci/sync", json={})
        self.assertEqual(r.status_code, 400)
        self.assertIn("学期", r.get_json()["error"])

    def test_sync_fetch_error_is_502(self):
        with patch.object(
            self.routes, "sync_jwci", side_effect=UpstreamError("cookie 失效")
        ):
            r = self.client.post("/api/jwci/sync", json={"semester": "2025-2026-2"})
        self.assertEqual(r.status_code, 502)

    def test_sync_success_payload(self):
        result = {
            "ok": True,
            "semester": "2025-2026-2",
            "counts": {"theory": 1, "experimental": 0},
        }
        with patch.object(self.routes, "sync_jwci", return_value=result) as fake:
            data = self.client.post(
                "/api/jwci/sync",
                json={"semester": "2025-2026-2", "week1_monday": "2026-03-02"},
            ).get_json()
        self.assertTrue(data["ok"])
        kwargs = fake.call_args.kwargs
        self.assertEqual(kwargs["semester"], "2025-2026-2")
        self.assertEqual(kwargs["week1_monday"], "2026-03-02")
        self.assertIs(fake.call_args.args[1], self.data)


class NewsApiTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.news = self.plugin("news")
        NewsStore = self.plugin_module("news", "NewsStore").NewsStore
        self.store = NewsStore(self.tmp / "news-api")
        self.news.store = self.store

    def _seed(self):
        self.store.upsert(
            "board", label="公告栏", site="board.pzhu.cn",
            incoming=[{"native_id": "b1", "title": "公告一", "published_ts": 100,
                       "status": "ok", "content_text": "x" * 400}],
            attempted_at="t1",
        )
        self.store.upsert(
            "pdyw", label="攀大要闻", site="www.pzhu.cn",
            incoming=[{"native_id": "n1", "title": "要闻一", "published_ts": 300,
                       "status": "ok"}],
            attempted_at="t1",
        )
        self.store.upsert(
            "tzgg", label="通知公告", site="www.pzhu.cn",
            incoming=[{"native_id": "t1", "title": "通知一", "published_ts": 200,
                       "status": "ok"}],
            attempted_at="t1",
        )

    def test_merges_all_channels_sorted_desc(self):
        self._seed()
        data = self.client.get("/api/news").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["count"], 3)
        self.assertEqual(
            [item["native_id"] for item in data["items"]], ["n1", "t1", "b1"]
        )
        self.assertEqual(data["items"][0]["snippet"], "")
        self.assertEqual(len(data["items"][2]["snippet"]), 301, "300 字 + 省略号")

    def test_channel_filter_and_limit(self):
        self._seed()
        data = self.client.get("/api/news?channel=board").get_json()
        self.assertEqual([item["native_id"] for item in data["items"]], ["b1"])
        limited = self.client.get("/api/news?limit=1").get_json()
        self.assertEqual(limited["count"], 1)
        self.assertEqual(limited["items"][0]["native_id"], "n1")

    def test_refresh_trigger_shape(self):
        calls = []

        class FakeRefresher:
            def trigger(self, keys=None, max_pages=None):
                calls.append((keys, max_pages))
                return {"started": True, "reason": ""}

        self.news.refresher = FakeRefresher()
        data = self.client.post(
            "/api/news/refresh", json={"channel": "board", "max_pages": 9}
        ).get_json()
        self.assertTrue(data["ok"])
        self.assertTrue(data["started"])
        self.assertEqual(calls, [(["board"], 5)], "pages 上限 5")

    def test_news_sources_shape(self):
        class FakeRefresher:
            def status(self):
                return {
                    "running": False,
                    "last_run": "2026-03-01T07:00:00+08:00",
                    "last_error": "",
                    "interval_sec": 1800,
                    "channels": [{"channel": "board", "items": 1}],
                }

        self.news.refresher = FakeRefresher()
        data = self.client.get("/api/news/sources").get_json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["refresher"]["interval_sec"], 1800)
        self.assertEqual(data["items"][0]["channel"], "board")


if __name__ == "__main__":
    unittest.main()
