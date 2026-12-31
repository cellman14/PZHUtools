"""Origin 守卫：本机放行、跨站拒绝、配对设备只读写 L0/L1 数据。"""
from __future__ import annotations

from Tests.Shell.support import ShellTestBase

REMOTE = "192.168.1.20"
REMOTE_ORIGIN = "http://192.168.1.20:8768"


class OriginGuardTest(ShellTestBase):
    def _enable_lan(self) -> None:
        response = self.client.put("/api/settings", json={"lan_enabled": True})
        self.assertEqual(response.status_code, 200)

    def _pair(self) -> dict:
        self._enable_lan()
        started = self.body(self.client.post(
            "/api/devices/pair/start", json={"name": "我的手机"}
        ))
        self.assertEqual(len(started["data"]["code"]), 6)
        issued = self.body(self.client.post(
            "/api/devices/pair/confirm",
            json={"code": started["data"]["code"], "name": "我的手机"},
        ))
        return issued["data"]

    def test_local_and_originless_requests_allowed(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        response = self.client.get(
            "/api/health", headers={"Origin": "http://127.0.0.1:9999"}
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:9999"
        )

    def test_cross_site_origin_rejected(self):
        response = self.client.get(
            "/api/health", headers={"Origin": "http://evil.example"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.body(response)["error"]["code"], "forbidden_level")

    def test_remote_without_token_rejected(self):
        response = self.client.get(
            "/api/health",
            headers={"Origin": REMOTE_ORIGIN},
            environ_base={"REMOTE_ADDR": REMOTE},
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.body(response)["error"]["code"], "forbidden_level")

    def test_preflight_allows_authorization_header(self):
        response = self.client.options(
            "/api/data/todos", headers={"Origin": REMOTE_ORIGIN}
        )
        self.assertEqual(response.status_code, 204)
        self.assertIn("Authorization", response.headers["Access-Control-Allow-Headers"])

    def test_lan_disabled_blocks_pairing(self):
        response = self.client.post("/api/devices/pair/start", json={})
        self.assertEqual(response.status_code, 403)

    def test_wrong_pair_code_rejected(self):
        self._enable_lan()
        response = self.client.post(
            "/api/devices/pair/confirm", json={"code": "000000"}
        )
        self.assertEqual(response.status_code, 400)

    def test_paired_device_can_read_l0_l1_only(self):
        issued = self._pair()
        self.assertEqual(len(issued["token"]), 64)
        headers = {
            "Authorization": f"Bearer {issued['token']}",
            "Origin": REMOTE_ORIGIN,
        }
        remote = {"REMOTE_ADDR": REMOTE}
        for path in (
            "/api/health",
            "/api/data/todos",
            "/api/data/messages",
            "/api/data/schedule",
            "/api/data/courses",
            "/api/data/news",
            "/api/data/calendar",
        ):
            response = self.client.get(path, headers=headers, environ_base=remote)
            self.assertEqual(response.status_code, 200, path)
        for path in ("/api/status", "/api/settings", "/api/audit", "/api/notifications", "/api/tools", "/api/devices"):
            response = self.client.get(path, headers=headers, environ_base=remote)
            self.assertEqual(response.status_code, 403, path)
            self.assertEqual(self.body(response)["error"]["code"], "forbidden_level")
        for path in ("/api/auth/chaoxing/qr/start", "/api/auth/chaoxing/refresh"):
            response = self.client.post(path, headers=headers, environ_base=remote)
            self.assertEqual(response.status_code, 403, path)
            self.assertEqual(self.body(response)["error"]["code"], "forbidden_level")

    def test_pair_list_and_revoke(self):
        issued = self._pair()
        listed = self.body(self.client.get("/api/devices"))["data"]["items"]
        self.assertEqual(len(listed), 1)
        self.assertEqual(listed[0]["id"], issued["id"])
        self.assertNotIn("token_hash", listed[0])

        revoke = self.client.delete(f"/api/devices/{issued['id']}")
        self.assertEqual(revoke.status_code, 200)
        self.assertEqual(self.body(self.client.get("/api/devices"))["data"]["items"], [])
        denied = self.client.get(
            "/api/data/news",
            headers={"Authorization": f"Bearer {issued['token']}"},
            environ_base={"REMOTE_ADDR": REMOTE},
        )
        self.assertEqual(denied.status_code, 403)
