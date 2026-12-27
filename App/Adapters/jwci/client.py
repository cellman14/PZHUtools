"""Authenticated reader for the JWCi timetable pages."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import requests

from .exams import ExamRow, parse_exam_schedule
from .grades import GradeRow, parse_grades
from .parser import (
    ExperimentalSession,
    TheoryCourse,
    parse_experimental_schedule,
    parse_theory_schedule,
)

BASE_URL = "http://jwci.pzhu.cn"
THEORY_SCHEDULE_PATH = "/jsxsd/xskb/xskb_list.do"
EXPERIMENT_SCHEDULE_PATH = "/jsxsd/syjx/toXskb.do"
EXAM_SCHEDULE_PATH = "/jsxsd/xsks/xsksap_list"
GRADE_LIST_PATH = "/jsxsd/kscj/cjcx_list"


class JwciError(RuntimeError):
    """Base error for reading the JWCi system."""


class JwciAuthError(JwciError):
    """The session is unauthenticated or has expired."""


class JwciRequestError(JwciError):
    """The timetable endpoint could not be read."""


_LOGIN_MARKERS = ("userAccount", "btn-login")
_AUTHENTICATED_MARKERS = (
    "NEW_XSD_PYGL_WDKB_XQLLKB",
    "学期理论课表",
    "实验课表查询",
)


def is_authenticated_page(html: str) -> bool:
    """Return whether the given JWCi page is the authenticated main page."""
    if all(marker in html for marker in _LOGIN_MARKERS):
        return False
    return any(marker in html for marker in _AUTHENTICATED_MARKERS)


def load_session_from_cookie_json(path: str | Path) -> requests.Session:
    """Load a local ``{"cookies": {name: value}}`` file without credentials."""
    cookie_path = Path(path)
    try:
        payload: dict[str, Any] = json.loads(cookie_path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise JwciAuthError(f"cookie file not found: {cookie_path}") from exc
    except json.JSONDecodeError as exc:
        raise JwciAuthError(f"invalid cookie JSON: {cookie_path}") from exc
    cookies = payload.get("cookies")
    if not isinstance(cookies, dict):
        raise JwciAuthError("cookie JSON must contain an object named 'cookies'")
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }
    )
    for name, value in cookies.items():
        if value is not None:
            session.cookies.set(str(name), str(value))
    return session


class JwciClient:
    """Read-only client using a caller-owned, already authenticated session."""

    def __init__(self, session: requests.Session, *, base_url: str = BASE_URL):
        self.session = session
        self.base_url = base_url.rstrip("/")

    def _read(self, path: str, data: dict[str, str]) -> str:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.post(url, data=data, timeout=30)
        except requests.RequestException as exc:
            raise JwciRequestError(f"network error reading {url}: {exc}") from exc
        if response.status_code in {401, 403}:
            raise JwciAuthError(f"HTTP {response.status_code} from {url}")
        if response.status_code != 200:
            raise JwciRequestError(f"HTTP {response.status_code} from {url}")
        response.encoding = response.apparent_encoding or response.encoding
        text = response.text
        if "userAccount" in text and "btn-login" in text:
            raise JwciAuthError("JWCi session is not logged in or has expired")
        return text

    def _get(self, path: str, params: dict[str, str]) -> str:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=30)
        except requests.RequestException as exc:
            raise JwciRequestError(f"network error reading {url}: {exc}") from exc
        if response.status_code in {401, 403}:
            raise JwciAuthError(f"HTTP {response.status_code} from {url}")
        if response.status_code != 200:
            raise JwciRequestError(f"HTTP {response.status_code} from {url}")
        response.encoding = response.apparent_encoding or response.encoding
        text = response.text
        if "userAccount" in text and "btn-login" in text:
            raise JwciAuthError("JWCi session is not logged in or has expired")
        return text

    def check_session(self) -> None:
        """Confirm the saved session can read an authenticated page."""
        html = self._read(
            THEORY_SCHEDULE_PATH,
            {
                "xnxq01id": "",
                "zc": "",
                "kbjcmsid": "",
                "cj0701id": "",
                "demo": "",
                "wkbkc": "1",
            },
        )
        if not is_authenticated_page(html):
            raise JwciAuthError("JWCi session is not logged in or has expired")

    def fetch_theory_schedule(
        self,
        semester: str,
        *,
        week: str = "",
        mode: str = "",
    ) -> list[TheoryCourse]:
        html = self._read(
            THEORY_SCHEDULE_PATH,
            {
                "xnxq01id": semester,
                "zc": week,
                "kbjcmsid": mode,
                "cj0701id": "",
                "demo": "",
                "wkbkc": "1",
            },
        )
        return parse_theory_schedule(html, semester=semester)

    def fetch_experimental_schedule(
        self,
        semester: str,
        *,
        week: str = "",
    ) -> list[ExperimentalSession]:
        html = self._read(
            EXPERIMENT_SCHEDULE_PATH,
            {"xnxq01id": semester, "zc": week, "xs0101id": ""},
        )
        return parse_experimental_schedule(html, semester=semester)

    def fetch_exam_schedule(
        self,
        semester: str,
        *,
        exam_type: str = "",
    ) -> list[ExamRow]:
        """只读查询指定学期的学生考试安排；``exam_type`` 为空表示全部类别。"""
        html = self._read(
            EXAM_SCHEDULE_PATH,
            {"xqlbmc": exam_type, "xnxqid": semester, "xqlb": ""},
        )
        return parse_exam_schedule(html, semester=semester)

    def fetch_grades(self, semester: str = "") -> list[GradeRow]:
        """只读查询课程成绩；``semester`` 为空表示全部学期。"""
        html = self._get(
            GRADE_LIST_PATH,
            {"kksj": semester, "kcxz": "", "kcmc": "", "xsfs": "max"},
        )
        return parse_grades(html)
