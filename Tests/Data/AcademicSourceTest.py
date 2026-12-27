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
from Kernel.exceptions import AuthExpired, AuthRequired, ConfigError, UpstreamError  # noqa: E402
from Capabilities.Data.academic import AcademicSource  # noqa: E402
from Adapters.jwci.Src.Boot.JwciBoot import (  # noqa: E402
    ExamRow,
    ExperimentalSession,
    GradeRow,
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

    def fetch_exam_schedule(self, semester):
        return [
            ExamRow(
                identifier="12",
                course="高等数学期末",
                date="2026-12-23",
                start="15:00",
                end="17:00",
                room="2-114",
                seat="23",
                semester=semester,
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

    def fetch_grades(self, semester=""):
        return [
            GradeRow(
                identifier="1",
                semester="2025-2026-1",
                course_code="201900016",
                course="数据结构",
                score="84",
                score_flag="",
                credits=3.5,
                hours=56,
                gpa=3.2,
                retake_semester="",
                assessment="考试",
                exam_type="正常考试",
                attribute="必修",
                category="学科基础",
            )
        ]


class RaisingClient(FakeClient):
    def __init__(self, error):
        super().__init__()
        self.error = error

    def fetch_theory_schedule(self, semester):
        raise self.error

    def fetch_exam_schedule(self, semester):
        raise self.error

    def fetch_grades(self, semester=""):
        raise self.error


class FakeAccounts:
    """记录续期调用；``fail`` 非空时模拟账密已失效。"""

    def __init__(self, fail: Exception | None = None) -> None:
        self.calls: list[str] = []
        self.expired: list[str] = []
        self.active: list[str] = []
        self.fail = fail

    def mark_expired(self, source: str, *, reason: str = "") -> None:
        self.expired.append(source)

    def mark_active(self, source: str) -> None:
        self.active.append(source)

    def refresh(self, source: str) -> dict:
        self.calls.append(source)
        if self.fail is not None:
            raise self.fail
        return {"ok": True}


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
        self.assertEqual(status["capabilities"], ["schedule", "exams", "grades"])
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

    def test_exams_shape(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", FakeClient):
            payload = self.source.fetch_exams(" 2025-2026-1 ")
        self.assertEqual(payload["semester"], "2025-2026-1")
        self.assertEqual(payload["exams"][0]["course"], "高等数学期末")
        self.assertEqual(payload["exams"][0]["seat"], "23")

    def test_grades_shape(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", FakeClient):
            payload = self.source.fetch_grades()
        self.assertEqual(len(payload["grades"]), 1)
        self.assertEqual(payload["grades"][0]["course"], "数据结构")
        self.assertEqual(payload["grades"][0]["score"], "84")
        self.assertEqual(payload["grades"][0]["credits"], 3.5)

    def test_grades_missing_cookies_raise_auth(self):
        with self.assertRaises(AuthRequired):
            self.source.fetch_grades()

    def test_grades_error_maps_to_upstream(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", lambda session: RaisingClient(JwciRequestError("500"))):
            with self.assertRaises(UpstreamError):
                self.source.fetch_grades()

    def test_exams_empty_semester_rejected(self):
        with self.assertRaises(ConfigError):
            self.source.fetch_exams("  ")

    def test_exams_missing_cookies_raise_auth(self):
        with self.assertRaises(AuthRequired):
            self.source.fetch_exams("2025-2026-1")

    def test_exams_error_maps_to_upstream(self):
        self._login()
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", lambda session: RaisingClient(JwciRequestError("500"))):
            with self.assertRaises(UpstreamError):
                self.source.fetch_exams("2025-2026-1")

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

    def test_expired_cookie_renews_once_then_retries(self):
        self._login()
        accounts = FakeAccounts()
        source = AcademicSource(self.vault, accounts=accounts)
        attempts: list[object] = []

        def client_factory(session):
            attempts.append(session)
            if len(attempts) == 1:
                raise JwciAuthError("cookie expired")
            return FakeClient()

        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", client_factory):
            payload = source.fetch_exams("2025-2026-1")
        self.assertEqual(accounts.calls, ["academic"])
        self.assertEqual(len(attempts), 2)
        self.assertEqual(payload["exams"][0]["course"], "高等数学期末")

    def test_renewal_failure_keeps_auth_required(self):
        self._login()
        accounts = FakeAccounts(ConfigError("账密失效"))
        source = AcademicSource(self.vault, accounts=accounts)

        def client_factory(session):
            raise JwciAuthError("cookie expired")

        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient", client_factory):
            with self.assertRaises(AuthRequired):
                source.fetch_exams("2025-2026-1")
        self.assertEqual(accounts.calls, ["academic"])
        self.assertEqual(accounts.expired, ["academic"])

    def test_check_marks_expired_and_recovery_clears_it(self):
        self._login()
        accounts = FakeAccounts()
        source = AcademicSource(self.vault, accounts=accounts)
        with patch(f"{MODULE}.load_session_from_cookie_json", return_value=object()), \
                patch(f"{MODULE}.JwciClient") as client:
            client.return_value.check_session.side_effect = JwciAuthError("expired")
            with self.assertRaises(AuthExpired):
                source.check()
            self.assertEqual(accounts.expired, ["academic"])
            client.return_value.check_session.side_effect = None
            source.check()
        self.assertEqual(accounts.active, ["academic"])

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
