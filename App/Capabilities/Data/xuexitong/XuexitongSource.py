"""学习通门面：TODO 待办、收件箱与课程入口。

只读；登录态来自 vault 的 Cookie 文件，登录动作在 Accounts。
调用方应先 ``check()`` 再取数（与旧路由“先校验登录再抓取”的顺序一致）；
取数方法不重复校验会话，网络/HTTP 失败抛 ``UpstreamError``，上游明确
拒绝凭据抛 ``AuthExpired`` 并回写 Accounts 失效标记。
"""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime

import requests

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.storage.CookieStore import CookieStore
from Capabilities.Accounts.storage.Vault import Vault
from Adapters.chaoxing.Src.Boot.ChaoxingBoot import (
    CaptchaRequired as StudyCaptchaRequired,
    Course,
    CourseStudy,
    SessionAuthError,
    SessionError,
    check_session,
    course_module_url,
    fetch_course_study,
    fetch_courses,
    fetch_messages,
    fetch_pending_exams,
    fetch_pending_works,
    fetch_sign_records,
    fetch_study_tokens,
    fetch_task_points,
    load_session_from_cookies_file,
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
)
from Kernel.exceptions import AuthRequired, CaptchaRequired, UpstreamError
from Kernel.Log import get_logger
from Capabilities.Data.base import SourceFacade, raise_expired, raise_upstream

_COOKIES = slot("xuexitong", "cookies")
_log = get_logger("capabilities.data.xuexitong")
#: 每日扫描每门课至少 4 个统计请求；留出间隔，避免短时间连续请求触发风控。
_SCAN_GAP_SEC = 0.6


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

    def __init__(self, vault: Vault, *, accounts=None) -> None:
        super().__init__(vault, accounts=accounts)
        self._cookies = CookieStore(vault)

    # ── 会话 ──────────────────────────────────────────────────────
    def _session(self) -> requests.Session:
        try:
            self._cookies.require(_COOKIES)
        except AuthRequired:
            self._mark_active()
            raise
        try:
            return load_session_from_cookies_file(self._vault.slot_path(_COOKIES))
        except SessionError as exc:
            self._mark_expired(type(exc).__name__)
            raise AuthRequired(f"学习通 Cookie 无法加载：{exc}", cause=exc) from exc

    def _call(self, func, *args, **kwargs):
        """Adapters 边界：明确拒绝凭据 → AuthExpired；其余故障 → UpstreamError。"""
        try:
            result = func(*args, **kwargs)
        except SessionAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired("学习通", exc)
        except (SessionError, requests.RequestException) as exc:
            raise_upstream("学习通", exc)
        self._mark_active()
        return result

    def check(self) -> None:
        """在线校验登录态；过期抛 ``AuthExpired``，网络故障抛 ``UpstreamError``。"""
        self._call(check_session, self._session())

    # ── 待办 ──────────────────────────────────────────────────────
    def pending_works(self, *, include_done: bool = False) -> list[dict]:
        """未提交作业；行携带 ``deadline``（ISO，可空）与 ``sort_key``。"""
        session = self._session()
        works = self._call(fetch_pending_works, session, include_done=include_done)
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
        exams = self._call(
            fetch_pending_exams,
            session,
            hide_expired=hide_expired,
            enrich_examnotes=enrich_examnotes,
            include_done=include_done,
        )
        return [
            _with_deadline(item.to_json_dict(), item, _exam_deadline)
            for item in exams
        ]

    # ── 收件箱 ────────────────────────────────────────────────────
    def messages(self, *, limit: int = 50) -> list[dict]:
        session = self._session()
        items = self._call(fetch_messages, session, limit=int(limit))
        return [item.to_json_dict() for item in items]

    # ── 课程入口 ──────────────────────────────────────────────────
    def courses(self) -> list[Course]:
        """已选课程列表；登录失效抛 ``AuthRequired``，读取失败抛 ``UpstreamError``。"""
        session = self._session()
        return self._call(fetch_courses, session)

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

    # ── 学习统计 ──────────────────────────────────────────────────
    def study_summaries(
        self,
        only: set[str] | None = None,
        progress: Callable[[int, int, str], None] | None = None,
    ) -> list[dict]:
        """学习统计摘要；``only`` 非空时只扫指定课程。

        单门课失败只跳过该课；遇到验证码立即停止，保留已拿到的部分；
        已结课课程跳过，沿用旧快照。课程之间留出间隔，降低风控概率。
        """
        session = self._session()
        courses = self._call(fetch_courses, session)
        selected: list = []
        seen: set[tuple[str, str]] = set()
        for course in courses:
            key = (course.course_id, course.class_id)
            if not all(key) or key in seen:
                continue
            seen.add(key)
            if only is not None and course.course_id not in only:
                continue
            # 已结课课程保留最后一次快照即可，不再消耗统计接口的请求预算。
            if course.state == 1:
                continue
            selected.append(course)
        out: list[dict] = []
        for index, course in enumerate(selected, start=1):
            if index > 1:
                time.sleep(_SCAN_GAP_SEC)
            try:
                tokens = fetch_study_tokens(session, course)
                study = fetch_course_study(session, course, tokens)
            except StudyCaptchaRequired as exc:
                # 验证码出现后继续扫只会加重风控；保留已拿到的部分，交给合并逻辑。
                _log.warning(
                    "study_summary_captcha",
                    course_id=course.course_id,
                    error_type=type(exc).__name__,
                )
                break
            except SessionAuthError as exc:
                self._mark_expired(type(exc).__name__)
                break
            except SessionError as exc:
                _log.warning(
                    "study_summary_skipped",
                    course_id=course.course_id,
                    error_type=type(exc).__name__,
                )
            else:
                out.append(_study_row(course, study))
            if progress is not None:
                progress(index, len(selected), str(course.name or ""))
        return out

    def study_batch(
        self,
        course_ids: set[str],
        progress: Callable[[int, int, str], None] | None = None,
    ) -> list[dict]:
        """批量抓指定课程的摘要与签到明细，课程列表只请求一次。

        遇到验证码立即停止并保留已拿到的部分；单门课的会话故障只跳过该课。
        """
        session = self._session()
        courses = self._call(fetch_courses, session)
        selected = [
            course for course in courses
            if course.course_id in course_ids and course.course_id and course.class_id
            and course.state != 1
        ]
        out: list[dict] = []
        for index, course in enumerate(selected, start=1):
            if index > 1:
                time.sleep(_SCAN_GAP_SEC)
            try:
                tokens = fetch_study_tokens(session, course)
                study = fetch_course_study(session, course, tokens)
                signs = fetch_sign_records(session, course)
            except StudyCaptchaRequired as exc:
                _log.warning(
                    "study_batch_captcha",
                    course_id=course.course_id,
                    error_type=type(exc).__name__,
                )
                break
            except SessionAuthError as exc:
                self._mark_expired(type(exc).__name__)
                break
            except SessionError as exc:
                _log.warning(
                    "study_batch_skipped",
                    course_id=course.course_id,
                    error_type=type(exc).__name__,
                )
            else:
                out.append({
                    "summary": _study_row(course, study),
                    "sign_records": [asdict(item) for item in signs],
                })
            if progress is not None:
                progress(index, len(selected), str(course.name or ""))
        return out

    def study_detail(self, course_id: str) -> dict:
        """单门课的摘要、签到记录与任务点；课程不存在抛 ``ValueError``。"""
        session = self._session()
        courses = self._call(fetch_courses, session)
        course = next(
            (item for item in courses if item.course_id == str(course_id).strip()),
            None,
        )
        if course is None:
            raise ValueError(f"没有找到课程 {course_id}")
        try:
            tokens = fetch_study_tokens(session, course)
            study = fetch_course_study(session, course, tokens)
            signs = fetch_sign_records(session, course)
            tasks = fetch_task_points(session, course, tokens)
        except StudyCaptchaRequired as exc:
            raise CaptchaRequired(
                "学习通要求验证码，请稍后在设置里刷新学习通登录态，或稍后重试",
                cause=exc,
            ) from exc
        except SessionAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired("学习通", exc)
        except SessionError as exc:
            raise_upstream("学习通", exc)
        return {
            "summary": _study_row(course, study),
            "sign_records": [asdict(item) for item in signs],
            "task_points": [asdict(item) for item in tasks],
        }

    def study_signs(self, course_id: str) -> dict:
        """单门课的签到明细，不依赖 ``stat2-ans`` 令牌。

        ``stat2-ans`` 触发验证码时，``mobilelearn`` 的签到接口通常仍可用，
        用它给详情页保留「任课老师签到习惯」的数据；课程不存在抛 ``ValueError``。
        """
        session = self._session()
        courses = self._call(fetch_courses, session)
        course = next(
            (item for item in courses if item.course_id == str(course_id).strip()),
            None,
        )
        if course is None:
            raise ValueError(f"没有找到课程 {course_id}")
        try:
            signs = fetch_sign_records(session, course)
        except StudyCaptchaRequired as exc:
            raise CaptchaRequired(
                "学习通签到接口要求验证码，请稍后重试", cause=exc
            ) from exc
        except SessionAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired("学习通", exc)
        except SessionError as exc:
            raise_upstream("学习通", exc)
        return {
            "course_id": course.course_id,
            "class_id": course.class_id,
            "name": course.name,
            "sign_records": [asdict(item) for item in signs],
        }


def _study_row(course: Course, study: CourseStudy) -> dict:
    """适配器摘要 + 课程身份 → 能力层行。"""
    row = asdict(study)
    row.update(
        course_id=course.course_id,
        class_id=course.class_id,
        name=course.name,
        ended=course.state == 1,
    )
    return row
