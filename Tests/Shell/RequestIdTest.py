"""Shell 请求上下文：每个 /api 请求分配独立 request_id，且不跨请求泄漏。"""
from __future__ import annotations

import unittest

from Kernel import Log
from Tests.Shell.support import ShellTestBase


class RequestIdTest(ShellTestBase):
    def test_each_request_gets_fresh_id(self):
        with self.assertLogs("pzhutools.shell.http", level="INFO") as captured:
            self.client.get("/api/health")
            self.client.get("/api/health")

        ids = [record.fields.get("request_id") for record in captured.records]
        self.assertEqual(len(ids), 2, "每个请求一条访问日志")
        self.assertTrue(all(ids), "访问日志必须带 request_id")
        self.assertNotEqual(ids[0], ids[1], "request_id 必须逐请求唯一")

    def test_access_log_carries_component_and_status(self):
        with self.assertLogs("pzhutools.shell.http", level="INFO") as captured:
            self.client.get("/api/health")
        record = captured.records[-1]
        self.assertEqual(record.name, "pzhutools.shell.http")
        self.assertEqual(record.getMessage(), "http_request")
        self.assertEqual(record.fields["path"], "/api/health")
        self.assertEqual(record.fields["status"], 200)

    def test_context_is_clean_after_request(self):
        with self.assertLogs("pzhutools.shell.http", level="INFO"):
            self.client.get("/api/health")
        self.assertEqual(Log.current_fields(), {}, "请求结束后不得残留 request_id")

    def test_non_api_requests_are_not_logged(self):
        with self.assertLogs("pzhutools.shell.http", level="INFO") as captured:
            self.client.get("/api/health")
        before = len(captured.records)
        self.client.get("/missing-page")
        self.assertEqual(len(captured.records), before, "非 /api 路径不记访问日志")


if __name__ == "__main__":
    unittest.main()
