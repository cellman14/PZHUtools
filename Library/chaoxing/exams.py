from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from html import unescape
from typing import Any
from urllib.parse import parse_qs, urlparse

import requests
from bs4 import BeautifulSoup

from .courses import fetch_courses
from .session import SessionError

URL_EXAM_LIST = "https://mooc1-api.chaoxing.com/exam-ans/exam/phone/examcode"
URL_EXAM_NOTES = "https://mooc1.chaoxing.com/exam-ans/exam/test/examcode/examnotes"

_EXAM_DONE = frozenset({"已完成", "待批阅"})

# 从无障碍文案里取「考试状态：xxx」（部分页面 ks_state 为空或结构变化）
_RE_STATUS_ARIA = re.compile(r"考试状态\s*[：:]\s*([^；;\n\r]+)")
# 列表项无障碍文案或正文中常带《课程名》（未开始等条目有时无完整跳转 URL 参数）
_RE_BOOK_TITLE = re.compile(r"《([^》\n]{1,120})》")

# PC 详情页 examnotes 中的起止时间（全角冒号）
_RE_EXAM_START = re.compile(
    r"开始时间\s*[：:]\s*(\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?::\d{2})?)"
)
_RE_EXAM_END = re.compile(
    r"结束时间\s*[：:]\s*(\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?::\d{2})?)"
)
_RE_EXAM_COURSE_LABEL = re.compile(
    r"(?:课程名称|所属课程|课程)\s*[：:]\s*([^\n\r<]{1,100})"
)


def _extract_status_from_attrs(li: Any, dl: Any) -> str:
    for node in (dl, li):
        if not node:
            continue
        for attr in ("aria-label", "title"):
            raw = node.get(attr) or ""
            if not raw:
                continue
            m = _RE_STATUS_ARIA.search(raw)
            if m:
                return m.group(1).strip()
    return ""


def _parse_exam_status(li: Any, dl: Any) -> str:
    """优先 span.ks_state，否则从 aria-label / title 解析考试状态（如 未开始）。"""
    st = li.select_one("span.ks_state")
    if st:
        t = st.get_text(strip=True)
        if t:
            return t
    return _extract_status_from_attrs(li, dl)


def _exam_is_pending(status: str) -> bool:
    s = (status or "").strip()
    if not s:
        return False
    return s not in _EXAM_DONE


@dataclass(frozen=True)
class ExamItem:
    title: str
    status: str
    time_left: str
    url: str
    course_id: str
    class_id: str
    taskref_id: str
    expired: bool
    exam_start: str = ""
    exam_end: str = ""
    course_name: str = ""

    def to_json_dict(self) -> dict[str, Any]:
        return asdict(self)


def _absolute(href: str) -> str:
    if href.startswith("http"):
        return href
    base = "https://mooc1-api.chaoxing.com"
    return base + href if href.startswith("/") else base + "/" + href


def _query_first(q: dict[str, list[str]], *keys: str) -> str:
    """取查询串中第一个非空值，并做一次不区分大小写的键名回退。"""
    for k in keys:
        if k in q and q[k] and (q[k][0] or "").strip():
            return q[k][0].strip()
    by_lower = {a.lower(): a for a in q}
    for k in keys:
        orig = by_lower.get(k.lower())
        if orig and q[orig] and (q[orig][0] or "").strip():
            return q[orig][0].strip()
    return ""


def _exam_link_raw(li: Any) -> str:
    """
    考试行跳转地址：优先 ``li[data]``（部分「未开始」只有 ``<a href>``）。
    """
    d = (li.get("data") or "").strip()
    if d:
        return unescape(d)
    for a in li.find_all("a", href=True):
        h = unescape((a.get("href") or "").strip())
        if not h:
            continue
        hl = h.lower()
        if any(
            x in hl
            for x in ("courseid", "classid", "clazzid", "taskrefid", "cpi=", "exam")
        ):
            return h
    return ""


def _course_hint_from_li(li: Any, exam_title: str) -> str:
    """从 aria-label / title / 文本中提取《课程名》，排除与考试标题相同的片段。"""
    et = (exam_title or "").strip()
    chunks: list[str] = []
    for node in (li, li.find("dl") if li else None):
        if not node:
            continue
        for attr in ("aria-label", "title"):
            raw = node.get(attr) or ""
            if raw.strip():
                chunks.append(raw)
    chunks.append(li.get_text(" ", strip=True) if li else "")
    for block in chunks:
        for m in _RE_BOOK_TITLE.finditer(block):
            s = m.group(1).strip()
            if s and s != et and not et.startswith(s) and not s.startswith(et):
                return s
    return ""


def _parse_exam_li(li: Any) -> ExamItem | None:
    dl = li.find("dl", class_="ks_text")
    title = ""
    time_left = ""
    if dl:
        dt = dl.find("dt")
        title = dt.get_text(strip=True) if dt else ""
        dd = dl.find("dd")
        time_left = dd.get_text(strip=True) if dd else ""
    status = _parse_exam_status(li, dl)
    img = li.find("div", class_="ks_pic")
    expired = False
    if img:
        im = img.find("img")
        if im and im.get("src"):
            expired = "ks_02" in im.get("src", "")
    raw = _exam_link_raw(li)
    url = _absolute(raw) if raw else ""
    q = parse_qs(urlparse(raw).query) if raw else {}
    cid = _query_first(
        q, "courseId", "courseid", "course_id", "cid", "knowledgeCourseId"
    )
    bid = _query_first(
        q,
        "classId",
        "clazzId",
        "classid",
        "clazzid",
        "clazz_id",
    )
    tid = _query_first(q, "taskrefId", "taskrefid", "examId", "examid", "id")
    hint = _course_hint_from_li(li, title)
    return ExamItem(
        title=title,
        status=status,
        time_left=time_left,
        url=url,
        course_id=cid,
        class_id=bid,
        taskref_id=tid,
        expired=expired,
        exam_start="",
        exam_end="",
        course_name=hint,
    )


def enrich_exams_with_course_names(
    session: requests.Session, exams: list[ExamItem]
) -> list[ExamItem]:
    """
    用 ``backclazzdata`` 课程列表按 (courseId, classId) 填入 ``course_name``；
    匹配不到班级时回退为同 courseId 下任意一门课名；再按链接里的 ``cpi`` 对齐课程；
    最后保留解析阶段从《》等得到的 ``course_name``。
    """
    if not exams:
        return exams
    try:
        courses = fetch_courses(session)
    except SessionError:
        return exams
    pair_name: dict[tuple[str, str], str] = {}
    first_by_course: dict[str, str] = {}
    cpi_name: dict[str, str] = {}
    for c in courses:
        cid_k = (c.course_id or "").strip()
        bid_k = (c.class_id or "").strip()
        nm = (c.name or "").strip()
        if cid_k and bid_k:
            pair_name[(cid_k, bid_k)] = nm
        if cid_k and nm and cid_k not in first_by_course:
            first_by_course[cid_k] = nm
        cp = (c.cpi or "").strip()
        if cp and cp not in cpi_name and nm:
            cpi_name[cp] = nm
    out: list[ExamItem] = []
    for ex in exams:
        ec = (ex.course_id or "").strip()
        eb = (ex.class_id or "").strip()
        nm = (
            pair_name.get((ec, eb), "")
            or first_by_course.get(ec, "")
        ).strip()
        if not nm and ex.url:
            qu = parse_qs(urlparse(ex.url).query)
            cpi_k = _query_first(qu, "cpi")
            if cpi_k:
                nm = cpi_name.get(cpi_k, "").strip()
        hint = (ex.course_name or "").strip()
        out.append(
            ExamItem(
                title=ex.title,
                status=ex.status,
                time_left=ex.time_left,
                url=ex.url,
                course_id=ec or ex.course_id,
                class_id=eb or ex.class_id,
                taskref_id=ex.taskref_id,
                expired=ex.expired,
                exam_start=ex.exam_start,
                exam_end=ex.exam_end,
                course_name=nm or hint,
            )
        )
    return out


def fetch_examnotes_times(
    session: requests.Session,
    course_id: str,
    class_id: str,
    exam_id: str,
    cpi: str,
) -> tuple[str | None, str | None, str | None]:
    """
    请求 PC 端考试说明页，解析「开始时间」「结束时间」及页面中的课程名（《》或「课程：」类文案）。

    ``exam_id`` 与列表页 ``taskrefId`` 一致。
    """
    if not (course_id and class_id and exam_id and cpi):
        return None, None, None

    def _course_from_notes_html(text: str) -> str | None:
        mb = _RE_BOOK_TITLE.search(text)
        if mb:
            s = mb.group(1).strip()
            if s:
                return s
        mc = _RE_EXAM_COURSE_LABEL.search(text)
        if mc:
            s = mc.group(1).strip()
            if s:
                return s
        return None

    def _try(class_key: str) -> tuple[str | None, str | None, str | None]:
        r = session.get(
            URL_EXAM_NOTES,
            params={
                "courseId": course_id,
                class_key: class_id,
                "examId": exam_id,
                "cpi": cpi,
            },
            timeout=45,
            allow_redirects=True,
        )
        if r.status_code != 200:
            return None, None, None
        text = r.text
        if "用户登录" in text and "忘记密码" in text:
            return None, None, None
        ms = _RE_EXAM_START.search(text)
        me = _RE_EXAM_END.search(text)
        start = ms.group(1).strip() if ms else None
        end = me.group(1).strip() if me else None
        cnote = _course_from_notes_html(text)
        if start or end:
            return start, end, cnote
        return None, None, cnote

    st, en, cn = _try("classId")
    if st or en:
        return st, en, cn
    st2, en2, cn2 = _try("clazzId")
    return st2, en2, (cn2 or cn)


def enrich_pending_exams_with_examnotes(
    session: requests.Session, exams: list[ExamItem], *, delay_sec: float = 0.25
) -> list[ExamItem]:
    """
    对尚无明确「结束时间」的待考项请求 PC 端 ``examnotes``，写入 ``exam_start`` / ``exam_end``。
    列表里的「剩余…」只是近似；已开考、进行中同样拉详细页拿站点给出的起止时间。
    需 ``backclazzdata`` 中的 ``cpi``（按 courseId+classId 匹配）。
    """
    try:
        courses = fetch_courses(session)
    except SessionError:
        return exams
    lookup: dict[tuple[str, str], str] = {}
    for c in courses:
        lookup[(c.course_id, c.class_id)] = c.cpi

    import time as _time

    out: list[ExamItem] = []
    for ex in exams:
        qu = parse_qs(urlparse(ex.url).query) if ex.url else {}
        ec = _query_first(
            qu, "courseId", "courseid", "course_id", "cid", "knowledgeCourseId"
        ) or (ex.course_id or "").strip()
        eb = _query_first(
            qu, "classId", "clazzId", "classid", "clazzid", "clazz_id"
        ) or (ex.class_id or "").strip()
        et = _query_first(
            qu, "taskrefId", "taskrefid", "examId", "examid", "id"
        ) or (ex.taskref_id or "").strip()
        cpi = (lookup.get((ec, eb), "") or "").strip()
        if not cpi:
            cpi = _query_first(qu, "cpi")
        # 已有详细页解析出的结束时间则不再请求
        need_detail = (not ex.exam_end.strip()) and cpi and et
        if need_detail:
            st, en, cnote = fetch_examnotes_times(session, ec, eb, et, cpi)
            _time.sleep(delay_sec)
            cnm = ((ex.course_name or "").strip() or (cnote or "").strip())
            ex = ExamItem(
                title=ex.title,
                status=ex.status,
                time_left=ex.time_left,
                url=ex.url,
                course_id=ec or ex.course_id,
                class_id=eb or ex.class_id,
                taskref_id=et or ex.taskref_id,
                expired=ex.expired,
                exam_start=(st or ex.exam_start or "").strip(),
                exam_end=(en or ex.exam_end or "").strip(),
                course_name=cnm,
            )
        out.append(ex)
    return out


def fetch_pending_exams(
    session: requests.Session,
    *,
    hide_expired: bool = False,
    enrich_examnotes: bool = False,
    include_done: bool = False,
) -> list[ExamItem]:
    """
    Parse the mobile「全部考试」page: ``/exam-ans/exam/phone/examcode``.

    Excludes 已完成 / 待批阅 by default (same idea as GreasyFork Chaoxing Assignment script).
    If ``hide_expired`` is True, drops rows whose icon indicates the exam period has ended.
    ``include_done=True`` keeps done rows too (for the feed todo archive).
    """
    r = session.get(URL_EXAM_LIST, timeout=60)
    if r.status_code != 200:
        raise SessionError(f"HTTP {r.status_code} from {URL_EXAM_LIST}")
    soup = BeautifulSoup(r.text, "lxml")
    out: list[ExamItem] = []
    seen: set[str] = set()
    for li in soup.select("ul.ks_list > li"):
        row = _parse_exam_li(li)
        if not row:
            continue
        if not include_done and not _exam_is_pending(row.status):
            continue
        if hide_expired and row.expired:
            continue
        key = row.taskref_id or row.url
        if key in seen:
            continue
        seen.add(key)
        out.append(row)
    if out:
        out = enrich_exams_with_course_names(session, out)
    if enrich_examnotes and out:
        out = enrich_pending_exams_with_examnotes(session, out)
    return out
