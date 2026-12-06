"""Feed 插件的登录联动：订阅 Accounts 登录成功，重置拉取退避。

Poller 换成哑对象，只验证监听器注册/移除与退避语义，不启动后台线程。
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Tests.support import AppTestBase  # noqa: E402


class DummyPoller:
    def __init__(self) -> None:
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop(self) -> None:
        self.stopped = True


class FeedPluginTest(AppTestBase):
    def setUp(self):
        super().setUp()
        self.feed = self.plugin("feed")
        self.poller = DummyPoller()
        self.feed.poller = self.poller
        self.addCleanup(self.feed.stop)

    def _break_sources(self) -> None:
        for key in ("chaoxing:message", "chaoxing:todo"):
            self.feed.registry.mark_failure(key, 1_000_000.0, "登录失效")

    def _failures(self, key: str) -> int:
        return self.feed.registry.status(key)["failures"]

    def test_start_registers_listener_and_stop_removes_it(self):
        self.feed.start()
        self.assertTrue(self.poller.started)

        self._break_sources()
        academic = self.accounts.provider("academic")
        with patch.object(
            academic, "start", return_value={"ok": True, "done": True}
        ):
            self.accounts.start("academic", "http")
        self.assertEqual(self._failures("chaoxing:todo"), 1, "非学习通登录不重置学习通退避")

        xuexitong = self.accounts.provider("xuexitong")
        with patch.object(
            xuexitong, "start", return_value={"ok": True, "error": None}
        ):
            self.accounts.start("xuexitong", "password", username="u", password="p")
        for key in ("chaoxing:message", "chaoxing:todo"):
            status = self.feed.registry.status(key)
            self.assertEqual(status["failures"], 0)
            self.assertEqual(status["last_error"], "")

        self.feed.stop()
        self.assertTrue(self.poller.stopped)
        self._break_sources()
        with patch.object(
            xuexitong, "start", return_value={"ok": True, "error": None}
        ):
            self.accounts.start("xuexitong", "password", username="u", password="p")
        self.assertEqual(self._failures("chaoxing:todo"), 1, "stop 后不再响应登录")

    def test_qr_poll_done_resets_but_waiting_does_not(self):
        self.feed.start()
        self._break_sources()
        xuexitong = self.accounts.provider("xuexitong")
        with patch.object(
            xuexitong, "poll", return_value={"ok": True, "done": False, "message": "未扫描"}
        ):
            self.accounts.poll("xuexitong", "tok")
        self.assertEqual(self._failures("chaoxing:todo"), 1, "等待扫码不算登录完成")

        with patch.object(
            xuexitong, "poll", return_value={"ok": True, "done": True}
        ):
            self.accounts.poll("xuexitong", "tok")
        self.assertEqual(self._failures("chaoxing:todo"), 0)

    def test_password_route_resets_backoff_end_to_end(self):
        self.feed.start()
        self._break_sources()
        xuexitong = self.accounts.provider("xuexitong")
        with patch.object(
            xuexitong, "start", return_value={"ok": True, "error": None}
        ):
            response = self.client.post(
                "/api/login/password", json={"username": "u", "password": "p"}
            )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.get_json()["ok"])
        self.assertEqual(self._failures("chaoxing:todo"), 0)


if __name__ == "__main__":
    unittest.main()
