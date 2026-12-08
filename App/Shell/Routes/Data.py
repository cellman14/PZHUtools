"""结构化数据路由：``/api/data/*`` 六个只读端点。

全部经 ``Capabilities.Data`` 取数，返回的模型带 ``level`` 标记；Shell 不直接
调用任何适配器，也不接触 vault。配对设备只能访问本组路由（见 ``Shell.Origin``）。
"""
from __future__ import annotations

from typing import Callable

from flask import Blueprint, request

from Models import to_dict
from Shell.Http import CAPABILITIES_KEY, ApiError, extension, ok_response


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

    return bp


__all__ = ["build_blueprint"]
