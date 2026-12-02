"""NewsRefresher：单飞互斥、单频道失败隔离、已知 id 过滤与状态形状。"""
from __future__ import annotations

import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[6]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Application.Usecase.NewsRefresher import NewsRefresher  # noqa: E402
from Domain.Service.NewsStore import NewsStore  # noqa: E402


SPECS = [
    {"key": "board", "label": "公告栏", "site": "board.pzhu.cn"},
    {"key": "pdyw", "label": "攀大要闻", "site": "www.pzhu.cn"},
]


def make_item(native_id: str, ts: int) -> dict:
    return {
        "native_id": native_id,
        "title": f"标题 {native_id}",
        "published_ts": ts,
        "status": "ok",
        "content_text": "正文",
    }


class NewsRefresherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = NewsStore(self.tmp / "news")
        self.seen: list[tuple[str, set[str], int]] = []

    def _crawl(self, key, known, pages):
        self.seen.append((key, set(known), pages))
        return {"items": [make_item(f"{key}-1", 100)], "errors": []}

    def _refresher(self, crawl=None, **kwargs):
        return NewsRefresher(
            self.store,
            lambda: [dict(spec) for spec in SPECS],
            crawl or self._crawl,
            **kwargs,
        )

    def test_run_once_upserts_each_channel(self):
        result = self._refresher().run_once()
        self.assertTrue(result["ok"])
        self.assertFalse(result["skipped"])
        by_channel = {row["channel"]: row for row in result["results"]}
        self.assertEqual(by_channel["board"]["added"], 1)
        self.assertEqual(by_channel["pdyw"]["added"], 1)
        self.assertEqual(len(self.store.items("board")), 1)
        self.assertEqual(len(self.store.items("pdyw")), 1)

    def test_known_ids_skip_partial(self):
        self.store.upsert(
            "board", label="", site="",
            incoming=[{"native_id": "done", "status": "ok"},
                      {"native_id": "todo", "status": "partial"}],
            attempted_at="t1",
        )
        self._refresher().run_once(keys=["board"])
        key, known, _pages = self.seen[0]
        self.assertEqual(key, "board")
        self.assertIn("done", known)
        self.assertNotIn("todo", known)

    def test_failure_isolated_per_channel(self):
        def crawl(key, known, pages):
            if key == "board":
                raise RuntimeError("连接被拒绝")
            return {"items": [make_item("pdyw-1", 1)], "errors": []}

        result = self._refresher(crawl).run_once()
        self.assertFalse(result["ok"])
        by_channel = {row["channel"]: row for row in result["results"]}
        self.assertFalse(by_channel["board"]["ok"])
        self.assertIn("RuntimeError", by_channel["board"]["error"])
        self.assertTrue(by_channel["pdyw"]["ok"])
        self.assertIn("连接被拒绝", self.store.load("board")["last_error"])
        self.assertEqual(len(self.store.items("pdyw")), 1)

    def test_trigger_refused_and_run_skipped_while_busy(self):
        refresher = self._refresher()
        self.assertTrue(refresher._run_lock.acquire(blocking=False))
        try:
            result = refresher.trigger()
            self.assertEqual(
                result, {"started": False, "reason": "公告刷新正在执行中，请稍候"}
            )
            skipped = refresher.run_once()
            self.assertTrue(skipped["skipped"])
            self.assertEqual(skipped["results"], [])
        finally:
            refresher._run_lock.release()

    def test_trigger_starts_async_round(self):
        refresher = self._refresher()
        result = refresher.trigger(keys=["board"], max_pages=3)
        self.assertTrue(result["started"])
        deadline = time.time() + 5
        while time.time() < deadline and not refresher.status()["last_run"]:
            time.sleep(0.02)
        self.assertTrue(refresher.status()["last_run"])
        self.assertEqual(len(self.store.items("board")), 1)
        self.assertEqual(self.seen[0][0], "board")
        self.assertEqual(self.seen[0][2], 3)

    def test_status_shape_and_interval_floor(self):
        refresher = self._refresher(interval_sec=5)
        status = refresher.status()
        for field in ("running", "last_run", "last_error", "interval_sec", "channels"):
            self.assertIn(field, status)
        self.assertEqual(status["interval_sec"], 60, "间隔下限保护")
        self.assertFalse(status["running"])


if __name__ == "__main__":
    unittest.main()
