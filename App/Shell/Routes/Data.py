"""结构化数据路由：``/api/data/*`` 只读端点。

全部经 ``Capabilities.Data`` 取数，返回的模型带 ``level`` 标记；Shell 不直接
调用任何适配器，也不接触 vault。配对设备只能访问本组路由（见 ``Shell.Origin``）。
"""
from __future__ import annotations

from typing import Callable

from flask import Blueprint, request

from Kernel.exceptions import AuthRequired, CaptchaRequired, UpstreamError
from Models import to_dict
from Shell.Http import (
    CAPABILITIES_KEY, REFRESH_WORKER_KEY, STUDY_WORKER_KEY, ApiError, extension,
    ok_response, optional_extension,
)


def _int_arg(name: str, default: int, *, low: int, high: int) -> int:
    """解析整数查询参数并夹到合法区间；坏值按 400 处理。"""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ApiError("invalid_request", f"{name} 须为整数") from exc
    return max(low, min(value, high))


def _bool_arg(name: str, default: bool = False) -> bool:
    """解析布尔查询参数；只接受 1/0/true/false。"""
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    lowered = raw.strip().lower()
    if lowered in ("1", "true", "yes"):
        return True
    if lowered in ("0", "false", "no"):
        return False
    raise ApiError("invalid_request", f"{name} 须为布尔值")


def _read(fn: Callable[[], object], level: str, *, single: bool = False):
    """调用能力方法并套信封；模型统一字典化。"""
    try:
        value = fn()
    except ValueError as exc:
        raise ApiError("invalid_request", "查询参数不合法") from exc
    except ApiError:
        raise
    except CaptchaRequired as exc:
        raise ApiError("captcha_required", exc.message) from exc
    except AuthRequired as exc:
        raise ApiError("not_logged_in", "尚未登录或登录已失效") from exc
    except UpstreamError as exc:
        raise ApiError("upstream_error", "上游服务暂不可用") from exc
    except Exception as exc:  # noqa: BLE001 - 不把上游异常文本写进响应
        raise ApiError("upstream_error", "数据暂不可用") from exc
    data = to_dict(value) if single else [to_dict(item) for item in value]  # type: ignore[arg-type]
    return ok_response(data, level=level)


def build_blueprint() -> Blueprint:
    """构造数据蓝图。"""
    bp = Blueprint("shell_data", __name__)

    @bp.get("/api/data/todos")
    def todos():
        """待办与考试（L1）。"""
        data = extension(CAPABILITIES_KEY).data
        include_done = _bool_arg("include_done")
        return _read(lambda: data.todos(include_done=include_done), "L1")

    @bp.get("/api/data/messages")
    def messages():
        """收件箱消息（L1）。"""
        data = extension(CAPABILITIES_KEY).data
        since = request.args.get("since") or None
        limit = _int_arg("limit", 50, low=1, high=200)
        return _read(lambda: data.messages(since=since, limit=limit), "L1")

    @bp.get("/api/data/schedule")
    def schedule():
        """整学期或指定周的课表（L1）。"""
        data = extension(CAPABILITIES_KEY).data
        week = _int_arg("week", 0, low=0, high=60) or None
        return _read(lambda: data.schedule(week=week), "L1", single=True)

    @bp.get("/api/data/courses")
    def courses():
        """已选课程（L1）。"""
        data = extension(CAPABILITIES_KEY).data
        return _read(data.courses, "L1")

    @bp.get("/api/data/exams")
    def exams():
        """教务系统考试安排（L1）；留空学期时沿用课表学期。"""
        data = extension(CAPABILITIES_KEY).data
        semester = request.args.get("semester") or None
        return _read(lambda: data.exams(semester=semester), "L1")

    @bp.get("/api/data/grades")
    def grades():
        """教务系统课程成绩（L1）；留空学期返回全部学期。"""
        data = extension(CAPABILITIES_KEY).data
        semester = request.args.get("semester") or None
        return _read(lambda: data.grades(semester=semester), "L1")

    @bp.get("/api/data/news")
    def news():
        """校园公告（L0）。"""
        data = extension(CAPABILITIES_KEY).data
        channel = request.args.get("channel") or None
        limit = _int_arg("limit", 50, low=1, high=200)
        return _read(lambda: data.news(channel=channel, limit=limit), "L0")

    @bp.get("/api/data/calendar")
    def calendar():
        """校历（L0）；当前没有上游来源，返回空表。"""
        return _read(extension(CAPABILITIES_KEY).data.calendar, "L0")

    @bp.get("/api/data/study/overview")
    def study_overview():
        """已选课程的学习统计摘要（读本机缓存，L1）。"""
        data = extension(CAPABILITIES_KEY).data
        return _read(data.study_overview, "L1", single=True)

    @bp.get("/api/data/study/candidates")
    def study_candidates():
        """选课用的全部候选课程及状态（L1）。"""
        service = extension(CAPABILITIES_KEY).study_service
        return _read(service.candidates, "L1")

    @bp.get("/api/data/study/teachers")
    def study_teachers():
        """按老师聚合的签到习惯（L1）。"""
        service = extension(CAPABILITIES_KEY).study_service
        return _read(service.teachers, "L1", single=True)

    @bp.get("/api/data/study/status")
    def study_status():
        """选课确认状态与后台扫描进度。"""
        service = extension(CAPABILITIES_KEY).study_service
        worker = optional_extension(STUDY_WORKER_KEY)
        status = service.status()
        status.update(worker.status() if worker is not None else {
            "running": False, "scanning": False, "scope": None,
            "last_scope": None, "done": 0, "total": 0, "course": None,
            "last_run": None,
        })
        return ok_response(status)

    @bp.post("/api/data/study/scan")
    def study_scan():
        """触发全量扫描所有课程，立即返回。"""
        worker = optional_extension(STUDY_WORKER_KEY)
        started = bool(worker is not None and worker.kick_all())
        return ok_response({"started": started})

    @bp.put("/api/data/study/tracked")
    def study_tracked():
        """保存用户勾选的跟踪课程。"""
        body = request.get_json(silent=True)
        if not isinstance(body, dict):
            raise ApiError("invalid_request", "请求体须为 JSON 对象")
        ids = body.get("course_ids")
        if not isinstance(ids, list) or not all(isinstance(item, str) for item in ids):
            raise ApiError("invalid_request", "course_ids 须为字符串数组")
        service = extension(CAPABILITIES_KEY).study_service
        try:
            saved = service.confirm_tracked(ids)
        except ValueError as exc:
            raise ApiError("invalid_request", str(exc)) from exc
        return ok_response({"saved": saved})

    @bp.post("/api/data/study/refresh")
    def study_refresh():
        """触发后台重扫已选课程，立即返回；没有装配任务时返回 started=false。"""
        worker = optional_extension(STUDY_WORKER_KEY)
        started = bool(worker is not None and worker.kick())
        return ok_response({"started": started})

    @bp.post("/api/data/study/<course_id>/refresh")
    def study_detail_refresh(course_id):
        """实时刷新单门课并写缓存；失败时保留旧缓存（L1）。"""
        service = extension(CAPABILITIES_KEY).study_service
        return _read(lambda: service.refresh_detail(course_id), "L1", single=True)

    @bp.get("/api/data/study/<course_id>")
    def study_detail(course_id):
        """单门课的任务点与签到明细（读本机缓存，L1）。"""
        data = extension(CAPABILITIES_KEY).data
        return _read(lambda: data.study_detail(course_id), "L1", single=True)

    @bp.post("/api/data/refresh")
    def refresh():
        """把数据集排入后台刷新队列，立即返回；``force`` 忽略冷却。"""
        worker = optional_extension(REFRESH_WORKER_KEY)
        if worker is None:
            return ok_response({
                "started": False, "targets": [], "reason": "刷新任务未启动",
            })
        body = request.get_json(silent=True)
        if body is None:
            body = {}
        if not isinstance(body, dict):
            raise ApiError("invalid_request", "请求体须为 JSON 对象")
        targets = body.get("targets")
        if targets is not None:
            if (
                not isinstance(targets, list)
                or not targets
                or not all(isinstance(item, str) for item in targets)
            ):
                raise ApiError("invalid_request", "targets 须为非空字符串数组")
        try:
            result = worker.kick(targets, force=bool(body.get("force", False)))
        except ValueError as exc:
            raise ApiError("invalid_request", str(exc)) from exc
        return ok_response(result)

    return bp


__all__ = ["build_blueprint"]
