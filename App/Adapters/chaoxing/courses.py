from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import requests

from .session import SessionError

URL_BACKCLAZZ = "https://mooc1-api.chaoxing.com/mycourse/backclazzdata"


@dataclass(frozen=True)
class Course:
    """One enrolled class / course row from ``backclazzdata``."""

    course_id: str
    class_id: str
    cpi: str
    key: str
    name: str
    teacher: str
    #: ``content.state == 1`` 表示课程已开启结课模式（学习不再统计成绩）。
    state: int = 0


def course_module_url(course: Course, kind: str) -> str:
    """Build a desktop entry; Chaoxing supplies fresh enc/t during the redirect.

    The desktop course-stu.js maps homework to pageHeader=8 and exams to 9.
    Mobile backclazzdata.key is NOT the desktop enc. Missing identity or an
    unknown kind returns no link; never guess another class or use a mobile URL.
    """
    page_header = {"work": "8", "exam": "9"}.get(kind)
    identity = tuple(str(value or "").strip() for value in
                     (course.course_id, course.class_id, course.cpi))
    if page_header is None or not all(identity):
        return ""
    course_id, class_id, cpi = identity
    return "https://mooc1.chaoxing.com/visit/stucoursemiddle?" + urlencode({
        "courseid": course_id,
        "clazzid": class_id,
        "cpi": cpi,
        "ismooc2": "1",
        "v": "2",
        "pageHeader": page_header,
    })


def fetch_courses(session: requests.Session) -> list[Course]:
    """GET ``backclazzdata`` and parse ``channelList`` (same as chaoxingsign / CxKitty)."""
    r = session.get(URL_BACKCLAZZ, timeout=30)
    if r.status_code != 200:
        raise SessionError(f"HTTP {r.status_code} from {URL_BACKCLAZZ}")
    try:
        data: dict[str, Any] = r.json()
    except Exception as e:
        raise SessionError(f"Invalid JSON from backclazzdata: {e}") from e
    if not isinstance(data, dict):
        raise SessionError("Invalid backclazzdata response object")
    if data.get("result") != 1:
        raise SessionError(f"backclazzdata result={data.get('result')!r}")
    channels = data.get("channelList")
    if channels is None:
        channels = []
    if not isinstance(channels, list):
        raise SessionError("Invalid backclazzdata channelList")
    out: list[Course] = []
    for ch in channels:
        if not isinstance(ch, dict):
            continue
        content = ch.get("content") or {}
        if not isinstance(content, dict) or "course" not in content:
            continue
        try:
            course_blob = content["course"]["data"][0]
            if not isinstance(course_blob, dict):
                continue
            try:
                state = int(content.get("state") or 0)
            except (TypeError, ValueError):
                state = 0
            out.append(
                Course(
                    course_id=str(course_blob["id"] or "").strip(),
                    class_id=str(content["id"] or "").strip(),
                    cpi=str(ch.get("cpi") or "").strip(),
                    key=str(ch.get("key", "")),
                    name=str(course_blob.get("name", "")).strip(),
                    teacher=str(course_blob.get("teacherfactor", "")).strip(),
                    state=state,
                )
            )
        except (KeyError, IndexError, TypeError):
            continue
    return out
