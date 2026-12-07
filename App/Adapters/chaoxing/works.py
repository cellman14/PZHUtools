from __future__ import annotations

from dataclasses import dataclass, asdict, replace
from datetime import datetime
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from .session import SessionError
from .time_parse import parse_work_deadline_text

URL_STU_WORK = "https://mooc1-api.chaoxing.com/work/stu-work"

# Student-side "done" or waiting for grade only — no further submission expected.
_WORK_DONE = frozenset({"已完成", "待批阅", "已提交"})
_KNOWN_WORK_STATUS = _WORK_DONE | frozenset({"未提交", "待重做"})


def _work_is_pending(status: str) -> bool:
    s = (status or "").strip()
    if not s:
        return False
    return s not in _WORK_DONE


@dataclass(frozen=True)
class WorkItem:
    title: str
    status: str
    course: str
    left_time: str
    url: str
    course_id: str
    clazz_id: str
    taskref_id: str
    deadline_iso: str = ""

    def to_json_dict(self) -> dict[str, Any]:
        return asdict(self)


def _absolute_url(href: str) -> str:
    if href.startswith("http"):
        return href
    return "https://mooc1-api.chaoxing.com" + href if href.startswith("/") else href


def _parse_work_li(li: Any) -> WorkItem | None:
    opt = li.find("div", attrs={"role": "option"})
    if not opt:
        return None
    title_el = opt.find("p")
    title = title_el.get_text(strip=True) if title_el else ""
    status = ""
    course = ""
    left_time = ""
    for sp in opt.find_all("span", attrs={"aria-hidden": "true"}):
        cls = sp.get("class") or []
        t = sp.get_text(strip=True)
        if "fr" in cls:
            left_time = t
        elif t.startswith("《") and t.endswith("》"):
            course = t.strip("《》")
        elif "status" in cls and t:
            status = t
        elif t in _KNOWN_WORK_STATUS:
            status = t
    raw = li.get("data") or ""
    url = _absolute_url(raw)
    q = parse_qs(urlparse(raw).query)
    course_id = (q.get("courseId") or [""])[0]
    clazz_id = (q.get("clazzId") or [""])[0]
    taskref_id = (q.get("taskrefId") or [""])[0]
    return WorkItem(
        title=title,
        status=status,
        course=course,
        left_time=left_time,
        url=url,
        course_id=course_id,
        clazz_id=clazz_id,
        taskref_id=taskref_id,
    )


def _detail_deadline(response: requests.Response) -> str:
    """Read an explicitly labelled deadline from a work detail page."""
    text = BeautifulSoup(response.text, "lxml").get_text(" ", strip=True)
    deadline = parse_work_deadline_text(text, now=datetime.now())
    return deadline.isoformat(timespec="seconds") if deadline else ""


def _load_detail_deadline(session: requests.Session, row: WorkItem) -> WorkItem:
    if row.left_time or not row.url:
        return row
    try:
        response = session.get(row.url, timeout=20)
    except requests.RequestException:
        return row
    if response.status_code != 200:
        return row
    deadline_iso = _detail_deadline(response)
    return replace(row, deadline_iso=deadline_iso) if deadline_iso else row


def fetch_pending_works(
    session: requests.Session, *, include_done: bool = False
) -> list[WorkItem]:
    """
    Parse the mobile「全部作业」page: ``/work/stu-work``.

    Rows with status in {已完成, 待批阅, 已提交} are excluded by default; e.g. 未提交、待重做 stay.
    ``include_done=True`` keeps done rows too (for the feed todo archive, which needs history).
    """
    r = session.get(URL_STU_WORK, timeout=60)
    if r.status_code != 200:
        raise SessionError(f"HTTP {r.status_code} from {URL_STU_WORK}")
    soup = BeautifulSoup(r.text, "lxml")
    items: list[WorkItem] = []
    seen: set[str] = set()
    for li in soup.select("ul.nav > li"):
        row = _parse_work_li(li)
        if not row:
            continue
        if not include_done and not _work_is_pending(row.status):
            continue
        key = row.taskref_id or row.url
        if key in seen:
            continue
        seen.add(key)
        items.append(_load_detail_deadline(session, row))
    return items
