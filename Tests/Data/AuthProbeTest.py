"""登录态在线巡检：启动复查、失效回写与网络故障不误标。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Capabilities.Data.AuthProbe import AuthProbe  # noqa: E402
from Kernel.exceptions import AuthExpired, UpstreamError  # noqa: E402


class _Source:
    def __init__(self, *, ready: bool = True, effect=None, result=None) -> None:
        self._ready = ready
        self._effect = effect
        self._result = result
        self.calls = 0

    def ready(self) -> bool:
        return self._ready

    def check(self) -> None:
        self.calls += 1
        if self._effect is not None:
            raise self._effect

    def verify_token(self) -> bool:
        self.calls += 1
        if self._effect is not None:
            raise self._effect
        return bool(self._result)


class AuthProbeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.vault = Vault(self.tmp / "vault")
        self.manager = AccountManager(self.vault)
        self.addCleanup(self.manager.close)
        for source, kind, payload in (
            ("xuexitong", "cookies", {"cookies": {"_uid": "1"}}),
            ("academic", "cookies", {"cookies": {"JSESSIONID": "s"}}),
            ("wecom", "token", {"access_token": "t"}),
        ):
            self.vault.write_payload(slot(source, kind), payload)

    def _probe(self, xuexitong, academic, wecom) -> AuthProbe:
        sources = SimpleNamespace(
            xuexitong=xuexitong, academic=academic, wecom=wecom
        )
        return AuthProbe(sources, accounts=self.manager)

    def test_expired_sources_are_marked_and_reported(self):
        probe = self._probe(
            _Source(effect=AuthExpired("学习通登录失效")),
            _Source(),
            _Source(result=False),
        )
        results = probe.run()
        self.assertEqual(results["xuexitong"]["state"], "expired")
        self.assertEqual(results["xuexitong"]["error"], "AuthExpired")
        self.assertEqual(results["wecom"]["state"], "expired")
        self.assertEqual(results["academic"]["state"], "ok")
        self.assertEqual(self.manager.expiry_info("xuexitong")["reason"], "AuthExpired")
        self.assertEqual(self.manager.expiry_info("wecom")["reason"], "AuthExpired")
        self.assertIsNone(self.manager.expiry_info("academic"))
        self.assertEqual(probe.status()["last_run"], results["academic"]["checked_at"])

    def test_network_error_does_not_mark_expired(self):
        probe = self._probe(
            _Source(effect=UpstreamError("timeout")),
            _Source(effect=UpstreamError("502")),
            _Source(effect=UpstreamError("timeout")),
        )
        results = probe.run()
        self.assertTrue(all(row["state"] == "error" for row in results.values()))
        self.assertIsNone(self.manager.expiry_info("xuexitong"))
        self.assertIsNone(self.manager.expiry_info("academic"))
        self.assertIsNone(self.manager.expiry_info("wecom"))

    def test_probe_recovery_clears_persisted_expiry(self):
        self.manager.mark_expired("wecom", reason="AuthExpired")
        self.manager.mark_expired("xuexitong", reason="AuthExpired")
        probe = self._probe(_Source(), _Source(), _Source(result=True))
        results = probe.run()
        self.assertTrue(all(row["state"] == "ok" for row in results.values()))
        self.assertFalse(self.manager.is_expired("wecom"))
        self.assertFalse(self.manager.is_expired("xuexitong"))

    def test_missing_credentials_are_not_probed(self):
        self.vault.delete(slot("wecom", "token"))
        probe = self._probe(_Source(), _Source(), _Source(ready=False, result=False))
        results = probe.run()
        self.assertEqual(results["wecom"]["state"], "missing")
        self.assertIsNone(self.manager.expiry_info("wecom"))

    def test_kick_wakes_probe_loop_immediately(self):
        wecom = _Source(result=True)
        probe = AuthProbe(
            SimpleNamespace(xuexitong=_Source(), academic=_Source(), wecom=wecom),
            accounts=self.manager,
            interval_sec=3600,
            start_delay_sec=0,
        )
        probe.start()
        self.addCleanup(probe.stop, wait=True)
        deadline = time.monotonic() + 2
        while probe.status()["last_run"] is None and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(probe.status()["sources"]["wecom"]["state"], "ok")
        self.assertEqual(wecom.calls, 1)

        wecom._result = False
        probe.kick()
        deadline = time.monotonic() + 2
        while probe.status()["sources"]["wecom"]["state"] != "expired" and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual(probe.status()["sources"]["wecom"]["state"], "expired")
        self.assertGreaterEqual(wecom.calls, 2)


if __name__ == "__main__":
    unittest.main()
