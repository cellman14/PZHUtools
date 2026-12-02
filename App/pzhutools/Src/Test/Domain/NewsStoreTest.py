"""NewsStore：按频道 JSON 归档的合并守卫、排序截断与健康态。

partial 不回退、first_seen 保留、MAX_ITEMS 截断、known_ids 过滤在这里钉死。
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import Domain.Service.NewsStore as news_store_module  # noqa: E402
from Domain.Service.NewsStore import NewsStore  # noqa: E402


def row(native_id: str, ts: int, *, status: str = "ok", **extra) -> dict:
    return {
        "native_id": native_id,
        "title": f"标题 {native_id}",
        "url": f"https://example.com/{native_id}",
        "published_ts": ts,
        "status": status,
        "content_text": f"正文 {native_id}",
        **extra,
    }


class NewsStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = NewsStore(self.tmp)

    def test_upsert_counts_dedupes_and_sorts_desc(self):
        result = self.store.upsert(
            "board",
            label="公告栏",
            site="board.pzhu.cn",
            incoming=[row("a", 100), row("b", 300), {"title": "缺 id"}],
            attempted_at="t1",
        )
        self.assertEqual(result["added"], 2)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["total"], 2)
        rows = self.store.items("board")
        self.assertEqual([r["native_id"] for r in rows], ["b", "a"])

    def test_first_seen_kept_on_repeat(self):
        self.store.upsert("board", label="", site="",
                          incoming=[row("a", 100)], attempted_at="t1")
        self.store.upsert("board", label="", site="",
                          incoming=[row("a", 100, title="新标题")], attempted_at="t2")
        item = self.store.items("board")[0]
        self.assertEqual(item["first_seen"], "t1")
        self.assertEqual(item["title"], "新标题")

    def test_lower_rank_does_not_regress(self):
        self.store.upsert("board", label="", site="",
                          incoming=[row("a", 100, content_text="完整正文")],
                          attempted_at="t1")
        result = self.store.upsert(
            "board", label="", site="",
            incoming=[row("a", 100, status="partial", content_text="")],
            attempted_at="t2",
        )
        self.assertEqual(result["updated"], 0)
        item = self.store.items("board")[0]
        self.assertEqual(item["status"], "ok")
        self.assertEqual(item["content_text"], "完整正文")

    def test_known_ids_excludes_partial_on_demand(self):
        self.store.upsert(
            "board", label="", site="",
            incoming=[
                row("ok1", 1),
                row("part", 2, status="partial"),
                row("list", 3, status="list_only"),
                row("empty", 4, status="empty"),
            ],
            attempted_at="t1",
        )
        self.assertEqual(
            self.store.known_ids("board"), {"ok1", "part", "list", "empty"}
        )
        self.assertEqual(
            self.store.known_ids("board", exclude_partial=True), {"ok1", "empty"}
        )

    def test_empty_incoming_keeps_updated_at(self):
        self.store.upsert("board", label="", site="",
                          incoming=[row("a", 1)], attempted_at="t1")
        result = self.store.upsert("board", label="", site="",
                                   incoming=[], attempted_at="t2")
        self.assertEqual(result["total"], 1)
        payload = self.store.load("board")
        self.assertEqual(payload["updated_at"], "t1")
        self.assertEqual(payload["last_attempt"], "t2")

    def test_record_error_keeps_items(self):
        self.store.upsert("board", label="公告栏", site="s",
                          incoming=[row("a", 1)], attempted_at="t1")
        self.store.record_error("board", label="公告栏", site="s",
                                attempted_at="t2", error="连接超时")
        payload = self.store.load("board")
        self.assertEqual(payload["last_attempt"], "t2")
        self.assertEqual(payload["last_error"], "连接超时")
        self.assertEqual(payload["updated_at"], "t1")
        self.assertEqual(len(payload["items"]), 1)

    def test_status_lists_channels(self):
        self.store.upsert("board", label="公告栏", site="s",
                          incoming=[row("a", 1)], attempted_at="t1")
        self.store.record_error("pdyw", label="要闻", site="s",
                                attempted_at="t2", error="404")
        rows = {r["channel"]: r for r in self.store.status()}
        self.assertEqual(rows["board"]["items"], 1)
        self.assertEqual(rows["pdyw"]["items"], 0)
        self.assertEqual(rows["pdyw"]["last_error"], "404")

    def test_max_items_truncation(self):
        with patch.object(news_store_module, "MAX_ITEMS", 3):
            self.store.upsert("board", label="", site="",
                              incoming=[row(str(i), i) for i in range(5)],
                              attempted_at="t1")
        rows = self.store.items("board")
        self.assertEqual([r["native_id"] for r in rows], ["4", "3", "2"])


if __name__ == "__main__":
    unittest.main()
