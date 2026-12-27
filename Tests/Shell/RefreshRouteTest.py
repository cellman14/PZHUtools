"""``POST /api/data/refresh``：未装配刷新器、参数校验与转发。

刷新器只记录参数并立即返回，不真正抓取上游。
"""
from __future__ import annotations

import unittest

from Tests.Shell.support import ShellTestBase

from Shell.Http import REFRESH_WORKER_KEY


class FakeWorker:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str] | None, bool]] = []
        self.reject: str = ""

    def kick(self, targets: list[str] | None = None, *, force: bool = False) -> dict:
        if self.reject:
            raise ValueError(self.reject)
        self.calls.append((targets, force))
        names = list(targets) if targets is not None else ["todos"]
        return {"started": True, "targets": names, "reason": None}

    def status(self) -> dict:
        return {
            "running": True,
            "active": "todos",
            "pending": ["messages"],
            "targets": {},
        }


class RefreshRouteTest(ShellTestBase):
    def test_without_worker_reports_not_started(self):
        response = self.client.post("/api/data/refresh", json={})
        self.assertEqual(response.status_code, 200)
        body = self.body(response)
        self.assertFalse(body["data"]["started"])
        self.assertEqual(body["data"]["targets"], [])
        self.assertTrue(body["data"]["reason"])

    def test_forwards_targets_and_force(self):
        worker = FakeWorker()
        self.app.extensions[REFRESH_WORKER_KEY] = worker

        body = self.body(
            self.client.post(
                "/api/data/refresh", json={"targets": ["todos"], "force": True}
            )
        )
        self.assertTrue(body["data"]["started"])
        self.assertEqual(body["data"]["targets"], ["todos"])
        self.assertEqual(worker.calls, [(["todos"], True)])

        body = self.body(self.client.post("/api/data/refresh", json={}))
        self.assertTrue(body["data"]["started"])
        self.assertEqual(worker.calls[-1], (None, False))

    def test_invalid_targets_are_rejected(self):
        self.app.extensions[REFRESH_WORKER_KEY] = FakeWorker()
        for payload in (
            {"targets": []},
            {"targets": "todos"},
            {"targets": [1, 2]},
            ["todos"],
        ):
            response = self.client.post("/api/data/refresh", json=payload)
            self.assertEqual(response.status_code, 400, payload)
            body = self.body(response)
            self.assertFalse(body["ok"])
            self.assertEqual(body["error"]["code"], "invalid_request")

    def test_worker_value_error_maps_to_400(self):
        worker = FakeWorker()
        worker.reject = "未知刷新目标：bogus"
        self.app.extensions[REFRESH_WORKER_KEY] = worker

        response = self.client.post(
            "/api/data/refresh", json={"targets": ["bogus"]}
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.body(response)["error"]["code"], "invalid_request")

    def test_status_exposes_refresh_queue_for_ui_polling(self):
        body = self.body(self.client.get("/api/status"))
        self.assertIsNone(body["data"]["refresh"])

        worker = FakeWorker()
        self.app.extensions[REFRESH_WORKER_KEY] = worker
        body = self.body(self.client.get("/api/status"))
        self.assertEqual(
            body["data"]["refresh"],
            {"running": True, "active": "todos", "pending": ["messages"], "targets": {}},
        )


if __name__ == "__main__":
    unittest.main()
