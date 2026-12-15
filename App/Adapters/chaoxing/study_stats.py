"""学习通官方「学习记录」统计：任务点、签到、作业与分数。

数据来自 ``stat2-ans.chaoxing.com`` 与 ``mobilelearn.chaoxing.com`` 的只读
接口，全部经已登录的 ``requests.Session`` 访问：

- ``/study-data/index`` 只用来取本次会话的 ``pEnc`` / ``jobEnc`` 令牌；
- ``/study-data/job``、``/study-data/sign``、``/study-data/work`` 给课程摘要；
- ``/v2/apis/signStat/getActiveList`` 给逐次签到记录（含发起教师）；
- ``/stat2/task/s/progress/detail`` 给按章节分组的任务点明细。

官方页面标注「数据次日更新」，所以摘要天然滞后一天；本模块不做任何写操作。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import requests

from .courses import Course
from .session import SessionError

URL_STUDY_DATA = "https://stat2-ans.chaoxing.com/study-data/index"
URL_STUDY_JOB = "https://stat2-ans.chaoxing.com/study-data/job"
URL_STUDY_SIGN = "https://stat2-ans.chaoxing.com/study-data/sign"
URL_STUDY_WORK = "https://stat2-ans.chaoxing.com/study-data/work"
URL_SIGN_LIST = "https://mobilelearn.chaoxing.com/v2/apis/signStat/getActiveList"
URL_TASK_DETAIL = "https://stat2-ans.chaoxing.com/stat2/task/s/progress/detail"

TASK_PAGE_SIZE = 16
TASK_MAX_PAGES = 20

_SIGN_STATUS = {
    0: "缺勤",
    1: "已签",
    2: "代签",
    4: "请假",
    5: "缺勤",
    7: "病假",
    8: "事假",
}

#: ``other_id`` / ``activeType`` → 签到类型；官方 JS 用同一组编号。
_SIGN_TYPE = {
    2: "二维码签到",
    3: "手势签到",
    4: "位置签到",
}

_CAPTCHA_MARKERS = ("请输入图片中的验证码", "操作异常", "【9010】")


class CaptchaRequired(SessionError):
    """统计接口被风控拦截并要求图片验证码；继续自动请求只会加重限制。"""


@dataclass(frozen=True)
class StudyTokens:
    """一次统计会话的令牌；``job_enc`` 只用于任务点明细。"""

    p_enc: str
    job_enc: str


@dataclass(frozen=True)
class CourseStudy:
    """一门课的统计摘要，字段与官方「学习记录」卡片一一对应。"""

    task_total: int
    task_done: int
    task_percent: float
    task_rank: int | None
    class_size: int | None
    sign_total: int
    sign_attended: int
    sign_absent: int
    sign_percent: float
    work_total: int
    work_done: int
    work_score: float | None


@dataclass(frozen=True)
class SignRecord:
    """一次签到记录；``status`` 已翻译成「已签 / 缺勤 / 代签 …」。"""

    active_id: str
    name: str
    teacher: str
    started_at: str
    status: str
    sign_type: str = "签到"


@dataclass(frozen=True)
class TaskPoint:
    """一个任务点；``watched`` 是官方给的已看时长文案。"""

    chapter: str
    label: str
    name: str
    kind: str
    status: str
    duration: str
    watched: str
    complete_time: str


def _as_int(value: object, default: int = 0) -> int:
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default


def _as_float(value: object, default: float = 0.0) -> float:
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return default


def _opt_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def _opt_float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return None


def _uid(session: requests.Session) -> str:
    uid = session.cookies.get("_uid") or session.cookies.get("UID") or ""
    if not str(uid).strip():
        raise SessionError("学习通 Cookie 缺少用户 ID")
    return str(uid).strip()


def _course_referer(course: Course) -> str:
    return (
        "https://mooc1.chaoxing.com/mycourse/studentcourse?"
        f"courseId={course.course_id}&clazzid={course.class_id}"
    )


def _common(course: Course, tokens: StudyTokens) -> dict[str, str]:
    return {
        "clazzid": course.class_id,
        "courseid": course.course_id,
        "cpi": course.cpi,
        "ut": "s",
        "pEnc": tokens.p_enc,
    }


def _looks_blocked(response: requests.Response) -> bool:
    """识别学习通统计接口的验证码/风控提示页。

    命中时返回 ``202``，也可能返回 ``404`` 的调试页或 ``200`` 的提示页；
    这些响应都不是业务 JSON，继续请求只会加重限制。
    """
    text = response.text or ""
    if response.status_code == 202:
        return True
    if response.status_code == 404 and (
        "mooc-statistics" in text or "操作异常" in text
    ):
        return True
    return any(marker in text for marker in _CAPTCHA_MARKERS)


def _raise_if_blocked(response: requests.Response, what: str) -> None:
    if _looks_blocked(response):
        raise CaptchaRequired(f"学习通统计页要求验证码（{what}）")


def _json(response: requests.Response, what: str) -> dict[str, Any]:
    _raise_if_blocked(response, what)
    if response.status_code != 200:
        raise SessionError(f"HTTP {response.status_code} from {what}")
    try:
        payload = response.json()
    except ValueError as exc:
        raise SessionError(f"Invalid JSON from {what}: {exc}") from exc
    if not isinstance(payload, dict):
        raise SessionError(f"Invalid {what} response object")
    return payload


def fetch_study_tokens(session: requests.Session, course: Course) -> StudyTokens:
    """读取「学习记录」页，解析本次会话的 ``pEnc`` 与 ``jobEnc``。

    页面本身要求已登录 Cookie 且带课程页 Referer；拿不到令牌说明会话失效
    或上游改版，抛 :class:`SessionError`，由能力层翻译成 401/502。
    """
    response = session.get(
        URL_STUDY_DATA,
        params={
            "courseid": course.course_id,
            "clazzid": course.class_id,
            "cpi": course.cpi,
            "ut": "s",
        },
        headers={"Referer": _course_referer(course)},
        timeout=45,
    )
    _raise_if_blocked(response, "study-data")
    if response.status_code != 200:
        raise SessionError(f"HTTP {response.status_code} from study-data")
    text = response.text
    p_match = re.search(r'id="pEnc"\s+value="([0-9a-fA-F]+)"', text)
    job_match = re.search(r"jobEnc\s*=\s*'([0-9a-fA-F]+)'", text)
    if not p_match or not job_match:
        if "长时间没有操作" in text or "没有此页面访问权限" in text:
            raise SessionError("学习通统计页拒绝访问，请重新登录")
        raise SessionError("学习通统计页缺少 pEnc/jobEnc 令牌")
    return StudyTokens(p_enc=p_match.group(1), job_enc=job_match.group(1))


def fetch_course_study(
    session: requests.Session, course: Course, tokens: StudyTokens
) -> CourseStudy:
    """拉取一门课的任务点、签到与作业摘要（3 次只读请求）。"""
    common = _common(course, tokens)
    referer = _course_referer(course)

    job = _json(
        session.get(URL_STUDY_JOB, params=common, headers={"Referer": referer}, timeout=45),
        "study-data/job",
    )
    sign = _json(
        session.post(URL_STUDY_SIGN, data=common, headers={"Referer": referer}, timeout=45),
        "study-data/sign",
    )
    work = _json(
        session.get(URL_STUDY_WORK, params=common, headers={"Referer": referer}, timeout=45),
        "study-data/work",
    )

    job_data = job.get("data") if isinstance(job.get("data"), dict) else {}
    sign_data = sign.get("data") if isinstance(sign.get("data"), dict) else sign
    work_data = work.get("data") if isinstance(work.get("data"), dict) else {}

    task_total = _as_int(job_data.get("publishJobNum"))
    task_done = _as_int(job_data.get("job"))
    task_percent = _as_float(job_data.get("jobPer"))
    if task_percent <= 0 and task_total > 0:
        task_percent = round(task_done * 100.0 / task_total, 2)

    return CourseStudy(
        task_total=task_total,
        task_done=task_done,
        task_percent=task_percent,
        task_rank=_opt_int(job_data.get("jobRank")),
        class_size=_opt_int(job_data.get("studentCount")),
        sign_total=_as_int(sign_data.get("allCount")),
        sign_attended=_as_int(sign_data.get("attendanceCount")),
        sign_absent=_as_int(sign_data.get("realAbsenceCount")),
        sign_percent=_as_float(sign_data.get("signPer")),
        work_total=_as_int(work_data.get("receivedNum")),
        work_done=_as_int(work_data.get("finishCount")),
        work_score=_opt_float(work_data.get("workScore")),
    )


def fetch_sign_records(
    session: requests.Session, course: Course
) -> list[SignRecord]:
    """拉取一门课的全部签到记录（含发起教师与我的状态）。"""
    response = session.get(
        URL_SIGN_LIST,
        params={
            "classId": course.class_id,
            "courseId": course.course_id,
            "puid": _uid(session),
            "pageSize": "9999",
        },
        headers={"Referer": "https://mobilelearn.chaoxing.com/page/sign/signStatisticsDetail"},
        timeout=45,
    )
    payload = _json(response, "signStat/getActiveList")
    if payload.get("result") != 1:
        message = str(payload.get("errorMsg") or payload.get("msg") or "")
        # 没有签到活动的课程会返回 result=0 + 「无此用户数据」，按空明细处理。
        if payload.get("result") == 0 and (
            "无此用户数据" in message or "没有数据" in message
        ):
            return []
        raise SessionError(f"signStat/getActiveList result={payload.get('result')!r}")
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    rows = data.get("list") if isinstance(data.get("list"), list) else []
    out: list[SignRecord] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        status_code = row.get("userStatus")
        type_code = _opt_int(row.get("other_id"))
        if type_code is None:
            type_code = _opt_int(row.get("activeType"))
        sign_type = _SIGN_TYPE.get(type_code, "签到")
        out.append(
            SignRecord(
                active_id=str(row.get("activeid") or ""),
                name=str(row.get("name") or "").strip() or sign_type,
                teacher=str(row.get("creatorName") or ""),
                started_at=str(row.get("starttime") or "").split(".")[0],
                status=_SIGN_STATUS.get(_opt_int(status_code), "其他"),
                sign_type=sign_type,
            )
        )
    return out


def fetch_task_points(
    session: requests.Session, course: Course, tokens: StudyTokens
) -> list[TaskPoint]:
    """逐页拉取任务点明细，最多 ``TASK_MAX_PAGES`` 页（每页 16 条）。"""
    stat_url = (
        "https://stat2-ans.chaoxing.com/stat2/task/s/index?"
        f"courseid={course.course_id}&cpi={course.cpi}"
        f"&clazzid={course.class_id}&ut=s&pEnc={tokens.job_enc}"
    )
    out: list[TaskPoint] = []
    page = 1
    while page <= TASK_MAX_PAGES:
        payload = _json(
            session.get(
                URL_TASK_DETAIL,
                params={
                    "clazzid": course.class_id,
                    "courseid": course.course_id,
                    "cpi": course.cpi,
                    "ut": "s",
                    "pEnc": tokens.job_enc,
                    "page": str(page),
                    "pageSize": str(TASK_PAGE_SIZE),
                    "status": "0",
                },
                headers={"Referer": stat_url},
                timeout=45,
            ),
            "task/progress/detail",
        )
        data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
        chapters = data.get("results") if isinstance(data.get("results"), list) else []
        if not chapters:
            break
        for chapter in chapters:
            if not isinstance(chapter, dict):
                continue
            chapter_name = str(chapter.get("name") or "")
            label = str(chapter.get("label") or "")
            points = chapter.get("list") if isinstance(chapter.get("list"), list) else []
            for point in points:
                if not isinstance(point, dict):
                    continue
                watches = point.get("list") if isinstance(point.get("list"), list) else []
                watched = ""
                if watches and isinstance(watches[0], dict):
                    watched = str(watches[0].get("watchTimeStr") or "")
                complete = str(point.get("completeTime") or "").strip()
                out.append(
                    TaskPoint(
                        chapter=chapter_name,
                        label=label,
                        name=str(point.get("name") or ""),
                        kind=str(point.get("type") or ""),
                        status=str(point.get("status") or ""),
                        duration=str(point.get("intro") or ""),
                        watched=watched,
                        complete_time="" if complete in ("-", "—") else complete,
                    )
                )
        info = data.get("pageInfo") if isinstance(data.get("pageInfo"), dict) else {}
        total_page = _as_int(info.get("totalPage"), default=1)
        if page >= total_page:
            break
        page += 1
    return out


__all__ = [
    "CaptchaRequired",
    "CourseStudy",
    "SignRecord",
    "StudyTokens",
    "TaskPoint",
    "fetch_course_study",
    "fetch_sign_records",
    "fetch_study_tokens",
    "fetch_task_points",
]
