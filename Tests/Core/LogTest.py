"""Kernel/Log：格式、必备字段、脱敏与上下文还原。"""
from __future__ import annotations

import io
import json
import logging
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Kernel import Log  # noqa: E402


class _LogTestBase(unittest.TestCase):
    def setUp(self):
        self.stream = io.StringIO()
        self.addCleanup(self._restore)
        Log.configure(level="debug", fmt="kv", stream=self.stream)

    def _restore(self):
        root = logging.getLogger("pzhutools")
        for handler in list(root.handlers):
            root.removeHandler(handler)
        root.setLevel(logging.NOTSET)
        root.propagate = True

    def lines(self) -> list[str]:
        return [line for line in self.stream.getvalue().splitlines() if line]

    def last_fields(self) -> dict[str, str]:
        """把 kv 行解析成字段字典；带引号的值按 JSON 还原。"""
        out: dict[str, str] = {}
        for token in self.lines()[-1].split(" "):
            if "=" not in token:
                continue
            key, _, value = token.partition("=")
            if value.startswith('"'):
                value = json.loads(value)
            out[key] = value
        return out


class KvFormatTest(_LogTestBase):
    def test_component_and_event_present(self):
        Log.get_logger("runtime.loader").info("tool_enabled", state="enabled")
        line = self.lines()[-1]
        self.assertIn("runtime.loader", line)
        self.assertIn("event=tool_enabled", line)
        self.assertIn("INFO", line)

    def test_tool_id_filled_from_logger(self):
        Log.get_logger("runtime.loader", tool_id="pzhutools/news").info("pulled")
        self.assertEqual(self.last_fields()["tool_id"], "pzhutools/news")

    def test_request_id_from_context(self):
        with Log.request_context("req-42"):
            Log.get_logger("shell.http").info("http_request", status=200)
        self.assertEqual(self.last_fields()["request_id"], "req-42")
        self.assertEqual(Log.current_fields(), {}, "退出 with 后上下文必须还原")

    def test_explicit_field_wins_over_context(self):
        with Log.request_context("req-42"):
            Log.get_logger("shell.http").info("x", request_id="req-99")
        self.assertEqual(self.last_fields()["request_id"], "req-99")

    def test_sensitive_fields_scrubbed(self):
        Log.get_logger("capability.accounts").info(
            "login", token="abc123", password="hunter2", cookie="SESS=1", user="cellman"
        )
        fields = self.last_fields()
        self.assertEqual(fields["token"], "***")
        self.assertEqual(fields["password"], "***")
        self.assertEqual(fields["cookie"], "***")
        self.assertEqual(fields["user"], "cellman", "非敏感字段保持原值")

    def test_long_value_truncated(self):
        Log.get_logger("demo").info("dump", body="x" * 500)
        self.assertLessEqual(len(self.last_fields()["body"]), 201)

    def test_exception_carries_traceback(self):
        try:
            raise RuntimeError("boom")
        except RuntimeError:
            Log.get_logger("demo").exception("failed")
        self.assertIn("exc=", self.lines()[-1])
        self.assertIn("RuntimeError", self.lines()[-1])


class JsonFormatTest(_LogTestBase):
    def test_json_is_parseable(self):
        Log.configure(level="debug", fmt="json", stream=self.stream)
        Log.get_logger("runtime.loader", tool_id="pzhutools/news").info("tool_enabled", version="1.0.0")
        payload = json.loads(self.lines()[-1])
        self.assertEqual(payload["component"], "runtime.loader")
        self.assertEqual(payload["event"], "tool_enabled")
        self.assertEqual(payload["tool_id"], "pzhutools/news")
        self.assertEqual(payload["version"], "1.0.0")
        self.assertIn("ts", payload)
        self.assertIn("level", payload)


class WerkzeugLogTest(unittest.TestCase):
    def test_default_access_log_is_suppressed(self):
        """Werkzeug 默认访问日志会打印含 token 的完整 URL，必须关闭。"""
        Log.configure(level="debug", fmt="kv", stream=io.StringIO())
        self.assertGreaterEqual(logging.getLogger("werkzeug").level, logging.ERROR)


class LevelTest(unittest.TestCase):
    def test_default_threshold_drops_info(self):
        """未 configure 时 INFO 不落地，WARNING 仍然可见（stdlib lastResort）。"""
        with self.assertLogs("pzhutools.demo", level="WARNING") as captured:
            log = Log.get_logger("demo")
            log.info("quiet")
            log.warning("loud")
        self.assertEqual([record.getMessage() for record in captured.records], ["loud"])


if __name__ == "__main__":
    unittest.main()
