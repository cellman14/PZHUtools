"""学习通门面：TODO 待办、收件箱与课程入口。

只读；登录态来自 vault 的 Cookie 文件，登录动作在 Accounts。
调用方应先 ``check()`` 再取数（与旧路由“先校验登录再抓取”的顺序一致）；
取数方法不重复校验会话，网络/HTTP 失败抛 ``UpstreamError``。
"""
from __future__ import annotations

from datetime import datetime

import requests

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.storage.CookieStore import CookieStore
from Capabilities.Accounts.storage.Vault import Vault
from Adapters.chaoxing.Src.Boot.ChaoxingBoot import (
    Course,
    SessionError,
    check_session,
    course_module_url,
    fetch_courses,
    fetch_messages,
    fetch_pending_exams,
    fetch_pending_works,
    load_session_from_cookies_file,
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
)
from Kernel.exceptions import AuthRequired, UpstreamError
from Capabilities.Data.base import SourceFacade, raise_auth, raise_upstream

_COOKIES = slot("xuexitong", "cookies")


def _work_deadline(item) -> tuple[datetime | None, float]:
    if item.deadline_iso:
        try:
            deadline = datetime.fromisoformat(str(item.deadline_iso))
        except ValueError:
            deadline = None
        if deadline is not None:
            return deadline, deadline.timestamp()
    return parse_remaining_to_deadline(str(item.left_time or ""), expired=False)


def _exam_deadline(item) -> tuple[datetime | None, float]:
    end_at = parse_examnotes_datetime(str(item.exam_end or ""))
    if end_at is not None:
        return end_at, end_at.timestamp()
    return parse_remaining_to_deadline(
        str(item.time_left or ""), expired=bool(item.expired)
    )


def _with_deadline(row: dict, item, deadline_of) -> dict:
    deadline, sort_key = deadline_of(item)
    row["deadline"] = deadline.isoformat(timespec="seconds") if deadline else None
    row["sort_key"] = sort_key
    return row


class XuexitongSource(SourceFacade):
    key = "xuexitong"
    label = "学习通"
    auth_kind = "cookies"
    capabilities = ("todo", "inbox", "courses")
    login_slot = _COOKIES

    def __init__(self, vault: Vault) -> None:
        super().__init__(vault)
        self._cookies = CookieStore(vault)

    # ── 会话 ──────────────────────────────────────────────────────
    def _session(self) -> requests.Session:
        self._cookies.require(_COOKIES)
        try:
            return load_session_from_cookies_file(self._vault.slot_path(_COOKIES))
        except SessionError as exc:
            raise AuthRequired(f"学习通 Cookie 无法加载：{exc}", cause=exc) from exc

    def check(self) -> None:
        """校验登录态；失效抛 ``AuthRequired``。"""
        try:
            check_session(self._session())
        except SessionError as exc:
            raise_auth("学习通", exc)

    # ── 待办 ──────────────────────────────────────────────────────
    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        """未提交作业；行携带 ``deadline``（ISO，可空）与 ``sort_key``。"""
        session = self._session()
        try:
            works = fetch_pending_works(session, include_done=include_done)
        except SessionError as exc:
            raise_upstream("学习通", exc)
        return [
            _with_deadline(item.to_json_dict(), item, _work_deadline)
            for item in works
        ]

    def pending_exams(
        self,
        *,
        hide_expired: bool = False,
        enrich_examnotes: bool = False,
        include_done: bool = False,
    ) -> list[dict]:
        """未完成考试；行携带 ``deadline``（ISO，可空）与 ``sort_key``。"""
        session = self._session()
        try:
            exams = fetch_pending_exams(
                session,
                hide_expired=hide_expired,
                enrich_examnotes=enrich_examnotes,
                include_done=include_done,
            )
        except SessionError as exc:
            raise_upstream("学习通", exc)
        return [
            _with_deadline(item.to_json_dict(), item, _exam_deadline)
            for item in exams
        ]

    # ── 收件箱 ────────────────────────────────────────────────────
    def messages(self, *, limit: int = 50) -> list[dict]:
        session = self._session()
        try:
            items = fetch_messages(session, limit=int(limit))
        except SessionError as exc:
            raise_upstream("学习通", exc)
        return [item.to_json_dict() for item in items]

    # ── 课程入口 ──────────────────────────────────────────────────
    def courses(self) -> list[Course]:
        """已选课程列表；登录失效抛 ``AuthRequired``，读取失败抛 ``UpstreamError``。"""
        session = self._session()
        try:
            return fetch_courses(session)
        except (SessionError, requests.RequestException) as exc:
            raise_upstream("学习通", exc)

    def course_links(self) -> dict[str, dict[str, str]]:
        """课程桌面入口：``"course_id:class_id"`` → ``{"work": url, "exam": url}``。

        课程列表读取失败时返回空表（链接只是锦上添花，不阻断待办）；
        身份重复且冲突的课程不猜，直接排除。
        """
        try:
            courses = self.courses()
        except UpstreamError:
            return {}
        links: dict[str, dict[str, str]] = {}
        ambiguous: set[str] = set()
        for course in courses:
            key = f"{course.course_id.strip()}:{course.class_id.strip()}"
            urls = {kind: course_module_url(course, kind) for kind in ("work", "exam")}
            if key in links and links[key] != urls:
                ambiguous.add(key)
            links[key] = urls
        return {key: urls for key, urls in links.items() if key not in ambiguous}
