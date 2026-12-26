"""公告增量刷新：两个来源的频道遍历、去重、分页上限与失败降级。

``fetch_list_page``（pzhunews）与 ``fetch_dorm_list_page``（学生社区）都被
替换成合成分页夹具，不访问网络、不读真实响应。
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

from Adapters.dormitory.Src.Boot.DormitoryBoot import (  # noqa: E402
    CHANNEL_SPECS as DORM_SPECS,
    DormitoryFetchError,
)
from Adapters.pzhunews.Src.Boot.PzhuNewsBoot import (  # noqa: E402
    CHANNEL_SPECS as PZHU_SPECS,
    PzhuFetchError,
    PzhuParseError,
)
from Capabilities.Data.Archive import Archive  # noqa: E402
from Capabilities.Data.NewsRefresh import CHANNEL_SPECS, NewsRefresh  # noqa: E402
from Capabilities.Data.RefreshStore import RefreshStore  # noqa: E402
from Kernel import Sqlite  # noqa: E402
from Kernel.exceptions import UpstreamError  # noqa: E402

PZHU_KEYS = tuple(str(spec["key"]) for spec in PZHU_SPECS)
DORM_KEYS = tuple(str(spec["key"]) for spec in DORM_SPECS)
ALL_KEYS = tuple(str(spec["key"]) for spec in CHANNEL_SPECS)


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


class FakeDetail:
    """按 native_id 给出详情；值是异常实例时该条详情失败。"""

    def __init__(self, results: dict[str, object] | None = None) -> None:
        self._results = results or {}
        self.calls: list[tuple[str, str]] = []

    def __call__(self, client, key, row):
        native_id = str(row.get("native_id") or "")
        self.calls.append((key, native_id))
        result = self._results.get(native_id)
        if isinstance(result, Exception):
            raise result
        detail = dict(result) if isinstance(result, dict) else {}
        return {
            "title": detail.get("title", row.get("title")),
            "published_at": detail.get("published_at", row.get("published_at")),
            "source": detail.get("source", ""),
            "author": detail.get("author", ""),
            "content_text": detail.get("content_text", f"正文 {native_id}"),
            "attachments": detail.get("attachments", []),
            "images": detail.get("images", []),
            "pdf_url": detail.get("pdf_url", ""),
            "status": detail.get("status", "ok"),
        }


class NewsRefreshTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.db = self.tmp / "pzhutools.db"
        Sqlite.migrate(self.db)
        self.store = RefreshStore(self.db)
        self.archive = Archive(self.db)

    def _run(
        self,
        feed: FakeFeed,
        *,
        max_pages: int = 2,
        channels: tuple[dict[str, str], ...] = PZHU_SPECS,
        dorm_feed: FakeFeed | None = None,
        detail: FakeDetail | None = None,
    ) -> dict:
        with mock.patch(
            "Capabilities.Data.NewsRefresh.fetch_list_page", new=feed
        ), mock.patch(
            "Capabilities.Data.NewsRefresh.fetch_dorm_list_page",
            new=dorm_feed if dorm_feed is not None else FakeFeed(
                {key: [[]] for key in DORM_KEYS}
            ),
        ), mock.patch(
            "Capabilities.Data.NewsRefresh.fetch_detail",
            new=detail if detail is not None else FakeDetail(),
        ):
            return NewsRefresh(
                self.store,
                client=object(),
                dorm_client=object(),
                max_pages=max_pages,
                channels=channels,
            ).run()

    def test_incremental_crawl_stops_on_a_known_page(self):
        self.store.upsert_news([row("n1", channel="board", status="ok", content_text="旧正文")])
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
                for key in PZHU_KEYS
            }
        )

        result = self._run(feed, max_pages=2)

        self.assertEqual(result["added"], len(PZHU_KEYS) * 2)
        self.assertEqual(len(feed.calls), len(PZHU_KEYS) * 2)
        self.assertTrue(
            all(result["channels"][key]["pages"] == 2 for key in PZHU_KEYS)
        )

    def test_total_pages_stops_before_the_cap(self):
        feed = FakeFeed(
            {key: [[row(f"{key}-1")], [row(f"{key}-2")]] for key in PZHU_KEYS},
            total_pages=1,
        )

        result = self._run(feed)

        self.assertEqual(result["added"], len(PZHU_KEYS))
        self.assertEqual(len(feed.calls), len(PZHU_KEYS))
        self.assertTrue(
            all(result["channels"][key]["pages"] == 1 for key in PZHU_KEYS)
        )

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
        feed = FakeFeed({key: PzhuFetchError(f"{key} 挂了") for key in PZHU_KEYS})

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

    # ── 详情补抓 ──────────────────────────────────────────────────
    def test_pzhunews_detail_fields_are_stored(self):
        attachments = [
            {"name": "通知.pdf", "url": "https://example.test/n.pdf", "ext": "pdf"}
        ]
        detail = FakeDetail({
            "b1": {
                "title": "紧急停水通知",
                "published_at": "2026-12-22",
                "content_text": "因管网检修，全校停水。",
                "attachments": attachments,
                "images": ["https://example.test/a.png"],
                "pdf_url": "https://example.test/original.pdf",
                "status": "ok",
            }
        })
        feed = FakeFeed({
            "board": [[row("b1", title="列表标题")]],
            "pdyw": [[]],
            "tzgg": [[]],
        })

        self._run(feed, detail=detail)

        self.assertEqual(detail.calls, [("board", "b1")])
        stored = self.archive.news("board")[0]
        self.assertEqual(stored["title"], "紧急停水通知")
        self.assertEqual(stored["published_at"], "2026-12-22")
        self.assertEqual(stored["content_text"], "因管网检修，全校停水。")
        self.assertEqual(stored["attachments"], attachments)
        self.assertEqual(stored["images"], ["https://example.test/a.png"])
        self.assertEqual(stored["pdf_url"], "https://example.test/original.pdf")
        self.assertEqual(stored["status"], "ok")

    def test_detail_failure_stores_partial_then_retries(self):
        feed = FakeFeed({
            "board": [[row("b1")]],
            "pdyw": [[]],
            "tzgg": [[]],
        })

        self._run(feed, detail=FakeDetail({"b1": PzhuParseError("详情挂了")}))

        stored = self.archive.news("board")[0]
        self.assertEqual(stored["status"], "partial")
        self.assertEqual(stored["content_text"], "")
        self.assertEqual(stored["title"], "公告 b1")

        retry = FakeDetail({
            "b1": {"content_text": "补抓的正文", "status": "ok"}
        })
        self._run(feed, detail=retry)

        self.assertEqual(retry.calls, [("board", "b1")])
        stored = self.archive.news("board")[0]
        self.assertEqual(stored["status"], "ok")
        self.assertEqual(stored["content_text"], "补抓的正文")

    def test_existing_ok_entry_without_body_is_backfilled(self):
        self.store.upsert_news([row("b1", channel="board", status="ok")])
        feed = FakeFeed({
            "board": [[row("b1")]],
            "pdyw": [[]],
            "tzgg": [[]],
        })
        detail = FakeDetail({"b1": {"content_text": "旧档补抓正文"}})

        self._run(feed, detail=detail)

        self.assertEqual(detail.calls, [("board", "b1")])
        self.assertEqual(
            self.archive.news("board")[0]["content_text"], "旧档补抓正文"
        )

    def test_partial_does_not_overwrite_existing_content(self):
        self.store.upsert_news([
            row("b1", channel="board", status="ok", content_text="已有正文")
        ])

        written = self.store.upsert_news([
            row("b1", channel="board", status="partial", content_text="")
        ])

        self.assertEqual(written, 0)
        stored = self.archive.news("board")[0]
        self.assertEqual(stored["status"], "ok")
        self.assertEqual(stored["content_text"], "已有正文")

    def test_failed_detail_retry_preserves_existing_partial_row(self):
        self.store.upsert_news([
            row("b1", channel="board", status="partial", department="后勤处")
        ])
        feed = FakeFeed({
            "board": [[row("b1", title="列表里的新标题")]],
            "pdyw": [[]],
            "tzgg": [[]],
        })

        self._run(feed, detail=FakeDetail({"b1": PzhuFetchError("又挂了")}))

        stored = self.archive.news("board")[0]
        self.assertEqual(stored["title"], "公告 b1")
        self.assertEqual(stored["department"], "后勤处")
        self.assertEqual(stored["status"], "partial")

    # ── 学生社区 ──────────────────────────────────────────────────
    def test_channel_keys_are_unique_across_sources(self):
        keys = [str(spec["key"]) for spec in CHANNEL_SPECS]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertTrue(set(PZHU_KEYS).isdisjoint(DORM_KEYS))
        self.assertEqual(set(ALL_KEYS), set(PZHU_KEYS) | set(DORM_KEYS))

    def test_default_run_covers_both_sources_with_the_right_fetchers(self):
        pzhu = FakeFeed({key: [[]] for key in PZHU_KEYS})
        dorm = FakeFeed({key: [[]] for key in DORM_KEYS})

        result = self._run(
            pzhu,
            channels=CHANNEL_SPECS,
            max_pages=1,
            dorm_feed=dorm,
        )

        self.assertEqual(set(result["channels"]), set(ALL_KEYS))
        self.assertEqual({key for key, _ in pzhu.calls}, set(PZHU_KEYS))
        self.assertEqual({key for key, _ in dorm.calls}, set(DORM_KEYS))

    def test_dormitory_rows_are_stored_under_their_channel(self):
        dorm = FakeFeed(
            {key: [[]] for key in DORM_KEYS}
            | {"dorm-notice": [[row("d1", title="社区通知")]]}
        )
        result = self._run(
            FakeFeed({key: [[]] for key in PZHU_KEYS}),
            channels=CHANNEL_SPECS,
            dorm_feed=dorm,
        )

        self.assertEqual(result["added"], 1)
        self.assertEqual(self.store.news_ids("dorm-notice"), {"d1"})
        self.assertEqual(self.archive.news("dorm-notice")[0]["title"], "社区通知")

    def test_dormitory_rows_do_not_fetch_details(self):
        dorm = FakeFeed(
            {key: [[]] for key in DORM_KEYS}
            | {"dorm-notice": [[row("d1", title="社区通知")]]}
        )
        detail = FakeDetail()

        self._run(
            FakeFeed({key: [[]] for key in PZHU_KEYS}),
            channels=CHANNEL_SPECS,
            dorm_feed=dorm,
            detail=detail,
        )

        self.assertEqual(detail.calls, [])
        self.assertEqual(self.archive.news("dorm-notice")[0]["status"], "list")

    def test_dormitory_failure_does_not_fail_a_healthy_pzhunews_source(self):
        dorm = FakeFeed(
            {
                "dorm-notice": [[row("d1")]],
                **{
                    key: DormitoryFetchError(f"{key} 挂了")
                    for key in DORM_KEYS
                    if key != "dorm-notice"
                },
            }
        )
        result = self._run(
            FakeFeed({key: [[]] for key in PZHU_KEYS}),
            channels=CHANNEL_SPECS,
            dorm_feed=dorm,
        )

        self.assertEqual(result["added"], 1)
        self.assertIn("error", result["channels"]["dorm-news"])


if __name__ == "__main__":
    unittest.main()
