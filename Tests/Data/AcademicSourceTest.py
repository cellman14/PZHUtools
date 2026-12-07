"""教务门面：学期校验、Cookie 缺失与上游错误翻译。"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
for path in (APP,):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Capabilities.Accounts.models.Credential import slot  # noqa: E402
from Capabilities.Accounts.storage.CookieStore import CookieStore  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Kernel.exceptions import AuthRequired, ConfigError, UpstreamError  # noqa: E402
from Capabilities.Data.academic import AcademicSource  # noqa: E402
from Adapters.jwci.Src.Boot.JwciBoot import (  # noqa: E402
    ExperimentalSession,
    JwciAuthError,
    JwciParseError,
    JwciRequestError,
    TheoryCourse,
)

COOKIES = slot("academic", "cookies")
MODULE = "Capabilities.Data.academic.AcademicSource"


class FakeClient:
    def __init__(self, session=None):
        self.session = session

    def fetch_theory_schedule(self, semester):
        return [
            TheoryCourse(
                semester=semester,
                day_index=1,
                day="周一",
                period="01-02",
                time="08:00-09:40",
                course="高等数学",
                teacher="张老师",
                weeks="1-16",
                room="A101",
                raw_lines=("第一行",),
            )
        ]

    def fetch_experimental_schedule(self, semester):
        return [
            ExperimentalSession(
                semester=semester,
                week=3,
                day_index=2,
                day="周二",
                period="05-06",
                course="物理实验",
                experiment="示波器",
                class_name="1班",
                course_code="PHY101",
                room="B203",
                sections="",
                raw_lines=(),
                time="15:00-16:40",
            )
        ]


class RaisingClient(FakeClient):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def fetch_theory_schedule(self, semester):
        raise self.error


class AcademicSourceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.vault = Vault(self.tmp / "vault")
        self.source = AcademicSource(self.vault)

    def _login(self):
        CookieStore(self.vault).save(COOKIES, {"JSESSIONID": "j1"})

    def test_status(self):
        status = self.source.status()
        self.assertEqual(status["key"], "academic")
        self.assertEqual(status["label"], "教务系统")
        self.assertEqual(status["capabilities"], ["schedule"])
        self.assertFalse(status["ready"])

    def test_empty_semester_rejected(self):
        with self.assertRaises(ConfigError):
            self.source.fetch_schedule("  ")

    def test_missing_cookies_raise_auth(self):
        with self.assertRaises(AuthRequired):
            self.source.fetch_schedule("2025-2026-1")

    def test_schedule_shape(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", FakeClient):
            schedule = self.source.fetch_schedule(" 2025-2026-1 ")
        self.assertEqual(schedule["semester"], "2025-2026-1")
        self.assertEqual(schedule["theory"][0]["course"], "高等数学")
        self.assertEqual(schedule["theory"][0]["raw_lines"], ("第一行",))
        self.assertEqual(schedule["experimental"][0]["week"], 3)
        self.assertEqual(schedule["experimental"][0]["time"], "15:00-16:40")

    def test_auth_error_maps_to_auth_required(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", lambda session: RaisingClient(JwciAuthError("401"))):
            with self.assertRaises(AuthRequired):
                self.source.fetch_schedule("2025-2026-1")

    def test_request_error_maps_to_upstream(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", lambda session: RaisingClient(JwciRequestError("500"))):
            with self.assertRaises(UpstreamError):
                self.source.fetch_schedule("2025-2026-1")

    def test_parse_error_maps_to_upstream(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", lambda session: RaisingClient(JwciParseError("bad html"))):
            with self.assertRaises(UpstreamError):
                self.source.fetch_schedule("2025-2026-1")

    def test_real_client_detects_login_page(self):
        """真实 JwciClient._read 识别登录页标记 → AuthRequired。"""

        class Response:
            status_code = 200
            apparent_encoding = "utf-8"
            encoding = "utf-8"
            text = '<input id="userAccount"><button class="btn-login"></button>'

        class Session:
            def post(self, url, data=None, timeout=None):
                return Response()

        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=Session()):
            with self.assertRaises(AuthRequired):
                self.source.fetch_schedule("2025-2026-1")


if __name__ == "__main__":
    unittest.main()
