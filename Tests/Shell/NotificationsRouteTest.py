"""``GET /api/notifications``：本机通知中心的读取入口。"""
from __future__ import annotations

from Tests.Shell.support import ShellTestBase

from Capabilities.Notify import Notify


class NotificationsRouteTest(ShellTestBase):
    def test_empty_without_notifications(self):
        body = self.body(self.client.get("/api/notifications"))
        self.assertEqual(body["data"], [])
        self.assertEqual(body["meta"]["level"], "L1")

    def test_returns_latest_first_with_in_memory_body(self):
        notify = Notify("pzhutools/grades", db_path=self.db)
        notify.send("新成绩：数据结构 84", "2025-2026-1 · 数据结构：84", level="success")
        notify.send("新成绩：线性代数 92", "2025-2026-1 · 线性代数：92", level="success")

        body = self.body(self.client.get("/api/notifications?limit=1"))
        items = body["data"]
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["title"], "新成绩：线性代数 92")
        self.assertEqual(items[0]["body"], "2025-2026-1 · 线性代数：92")
        self.assertEqual(items[0]["level"], "success")
        self.assertEqual(items[0]["tool_id"], "pzhutools/grades")

        all_items = self.body(self.client.get("/api/notifications"))["data"]
        self.assertEqual(
            [item["title"] for item in all_items],
            ["新成绩：线性代数 92", "新成绩：数据结构 84"],
        )

    def test_bad_limit_returns_invalid_request(self):
        response = self.client.get("/api/notifications?limit=oops")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "invalid_request")


if __name__ == "__main__":
    unittest.main()
