"""公告增量刷新：已知条目去重、分页上限、单频道失败与全失败。

``fetch_list_page`` 被替换成合成分页夹具，不访问网络、不读真实响应。
"""
from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import (  # noqa: E402
    CHANNEL_SPECS,
    PzhuFetchError,
)
from Capabilities.Data.Archive import Archive  # noqa: E402
from Capabilities.Data.NewsRefresh import NewsRefresh  # noqa: E402
from Capabilities.Data.RefreshStore import RefreshStore  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.exceptions import UpstreamError  # noqa: E402

KEYS = tuple(str(spec["key"]) for spec in CHANNEL_SPECS)


def row(native_id: str, **overrides) -> dict:
    data = {
        "native_id": native_id,
        "title": f"公告 {native_id}",
        "url": f"https://example.test/{native_id}",
        "published_at": "2026-12-05T10:00:00+08:00",
        "department": "宣传部",
        "summary": "摘要",
    }
    data.update(overrides)
    return data


class FakeFeed:
    """按频道给出分页；值是异常实例时该频道直接失败。"""

    def __init__(self, pages: dict[str, object], total_pages: int | None = None) -> None:
        self._pages = pages
        self._total_pages = total_pages
        self.calls: list[tuple[str, int]] = []

    def __call__(self, client, key, page=1, total_pages=None):
        self.calls.append((key, page))
        spec = self._pages[key]
        if isinstance(spec, Exception):
            raise spec
        page_rows = spec[page - 1] if page <= len(spec) else []
        total = self._total_pages or len(spec)
        return page_rows, total


class NewsRefreshTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.store = RefreshStore(self.db)
        self.archive = Archive(self.db)

    def _run(self, feed: FakeFeed, *, max_pages: int = 2) -> dict:
        with mock.patch(
            "Capabilities.Data.NewsRefresh.fetch_list_page", new=feed
        ):
            return NewsRefresh(
                self.store, client=object(), max_pages=max_pages
            ).run()

    def test_incremental_crawl_stops_on_a_known_page(self):
        self.store.upsert_news([row("n1", channel="board")])
        feed = FakeFeed(
            {
                "board": [[row("n2"), row("n1")], [row("n1")]],
                "pdyw": [[row("p1")], [row("p1")]],
                "tzgg": [[row("t1")], [row("t1")]],
            }
        )

        result = self._run(feed)

        self.assertEqual(result["added"], 3)
        self.assertEqual(result["channels"]["board"], {"added": 1, "pages": 2})
        self.assertEqual(result["channels"]["pdyw"], {"added": 1, "pages": 2})
        self.assertEqual(self.store.news_ids("board"), {"n1", "n2"})
        self.assertEqual(self.store.news_ids("pdyw"), {"p1"})
        self.assertEqual(len(feed.calls), 6)

        stored = self.archive.news("board")
        self.assertEqual([item["title"] for item in stored], ["公告 n2", "公告 n1"])

    def test_page_cap_limits_requests_per_channel(self):
        feed = FakeFeed(
            {
                key: [[row(f"{key}-1")], [row(f"{key}-2")], [row(f"{key}-3")]]
                for key in KEYS
            }
        )

        result = self._run(feed, max_pages=2)

        self.assertEqual(result["added"], len(KEYS) * 2)
        self.assertEqual(len(feed.calls), len(KEYS) * 2)
        self.assertTrue(all(result["channels"][key]["pages"] == 2 for key in KEYS))

    def test_total_pages_stops_before_the_cap(self):
        feed = FakeFeed({key: [[row(f"{key}-1")], [row(f"{key}-2")]] for key in KEYS},
                        total_pages=1)

        result = self._run(feed)

        self.assertEqual(result["added"], len(KEYS))
        self.assertEqual(len(feed.calls), len(KEYS))
        self.assertTrue(all(result["channels"][key]["pages"] == 1 for key in KEYS))

    def test_bad_rows_and_duplicates_are_skipped(self):
        feed = FakeFeed(
            {
                "board": [[row("b1"), {"title": "没有 ID"}, row("b1")], []],
                "pdyw": [[]],
                "tzgg": [[]],
            }
        )

        result = self._run(feed)

        self.assertEqual(result["added"], 1)
        self.assertEqual(self.store.news_ids("board"), {"b1"})

    def test_single_channel_failure_does_not_stop_the_rest(self):
        feed = FakeFeed(
            {
                "board": PzhuFetchError("板块挂了"),
                "pdyw": [[row("p1")]],
                "tzgg": [[row("t1")]],
            }
        )

        result = self._run(feed)

        self.assertEqual(result["added"], 2)
        self.assertIn("板块挂了", result["channels"]["board"]["error"])
        self.assertEqual(self.store.news_ids("board"), set())
        self.assertEqual(self.store.news_ids("pdyw"), {"p1"})

    def test_all_channels_failing_raises_upstream_error(self):
        feed = FakeFeed({key: PzhuFetchError(f"{key} 挂了") for key in KEYS})

        with self.assertRaises(UpstreamError):
            self._run(feed)

    def test_stored_rows_keep_list_fields(self):
        feed = FakeFeed(
            {
                "board": [[row("b1", title="停水通知", department="后勤处")]],
                "pdyw": [[]],
                "tzgg": [[]],
            }
        )

        self._run(feed)

        stored = self.archive.news("board")[0]
        self.assertEqual(stored["title"], "停水通知")
        self.assertEqual(stored["department"], "后勤处")
        self.assertEqual(stored["url"], "https://example.test/b1")


if __name__ == "__main__":
    unittest.main()
