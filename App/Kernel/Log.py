"""结构化日志：全项目唯一的日志出口。

字段约定（见 ``AGENTS.md``）：每条记录必须带 ``component``；工具内日志另带
``tool_id``；HTTP 请求内另带 ``request_id``。三者分别来自 logger 名、构造参数与
``request_context()`` 上下文，调用方不需要手动补。

脱敏：字段名命中 cookie / token / password / secret / credential / authorization
时值一律替换为 ``***``；所有值超过 200 字截断，避免完整 L1 正文落进日志。

用法::

    log = get_logger("runtime.loader")
    log.info("tool_enabled", tool_id="pzhutools/news", state="enabled")

    with request_context(request_id="9f2c"):
        log.warning("upstream_slow", ms=2100)

输出格式由 ``configure()`` 决定：``kv``（人读、可 grep）或 ``json``（机器消费）。
未调用 ``configure()`` 时只输出 WARNING 及以上（走 stdlib lastResort），
测试与库内嵌场景因此不会被打扰。
"""
from __future__ import annotations

import contextlib
import contextvars
import json
import logging
import sys
from datetime import datetime
from typing import Iterator

_ROOT = "pzhutools"
_MAX_FIELD = 200
_SENSITIVE = ("cookie", "token", "password", "passwd", "secret", "credential", "authorization")

_CTX: contextvars.ContextVar[dict[str, object]] = contextvars.ContextVar(
    "pzhutools_log_context", default={}
)
_CONFIGURED = False


def _render(value: object) -> str:
    if isinstance(value, str):
        text = value
    elif value is None or isinstance(value, (int, float, bool)):
        text = str(value)
    else:
        try:
            text = json.dumps(value, ensure_ascii=False, default=str)
        except (TypeError, ValueError):
            text = repr(value)
    return text if len(text) <= _MAX_FIELD else text[:_MAX_FIELD] + "…"


def _scrub(key: str, value: object) -> str:
    lowered = key.lower()
    if any(word in lowered for word in _SENSITIVE):
        return "***"
    return _render(value)


def _quote(text: str) -> str:
    """kv 输出里含空白或等号的值加引号，保证一行可被空格切分。"""
    if not text or any(ch in text for ch in ' "=\n\t'):
        return json.dumps(text, ensure_ascii=False)
    return text


class _StructuredFormatter(logging.Formatter):
    def __init__(self, fmt: str = "kv") -> None:
        super().__init__()
        self._json = str(fmt).lower() == "json"

    def format(self, record: logging.LogRecord) -> str:
        fields = dict(_CTX.get())
        fields.update(getattr(record, "fields", None) or {})
        component = (
            record.name[len(_ROOT) + 1:]
            if record.name.startswith(_ROOT + ".")
            else record.name
        )
        event = record.getMessage()
        stamp = datetime.fromtimestamp(record.created).astimezone().isoformat(
            timespec="seconds"
        )
        exc = self.formatException(record.exc_info) if record.exc_info else ""

        if self._json:
            payload: dict[str, object] = {
                "ts": stamp,
                "level": record.levelname,
                "component": component,
                "event": _render(event),
            }
            payload.update({key: _scrub(key, value) for key, value in fields.items()})
            if exc:
                payload["exc"] = exc
            return json.dumps(payload, ensure_ascii=False)

        parts = [stamp, f"{record.levelname:<7}", component, f"event={_quote(_render(event))}"]
        parts.extend(f"{key}={_quote(_scrub(key, value))}" for key, value in sorted(fields.items()))
        if exc:
            parts.append("exc=" + _quote(exc.replace("\n", " | ")))
        return " ".join(parts)


def _level_value(level: str) -> int:
    return getattr(logging, str(level).upper(), logging.INFO)


def configure(*, level: str = "info", fmt: str = "kv", stream=None) -> None:
    """装配 ``pzhutools`` 日志树。可重复调用（改级别或换格式时重建 handler）。"""
    global _CONFIGURED
    root = logging.getLogger(_ROOT)
    root.setLevel(_level_value(level))
    for handler in list(root.handlers):
        root.removeHandler(handler)
    handler = logging.StreamHandler(stream if stream is not None else sys.stderr)
    handler.setFormatter(_StructuredFormatter(fmt))
    root.addHandler(handler)
    root.propagate = False
    # Werkzeug 的默认访问日志会把完整 URL（含 qr/poll?token=…）直接打到 stderr；
    # 宿主自己已有结构化 http_request 日志，这里压掉默认日志避免凭据外泄。
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    _CONFIGURED = True


def is_configured() -> bool:
    return _CONFIGURED


@contextlib.contextmanager
def bind(**fields: object) -> Iterator[None]:
    """在当前执行上下文里临时补充日志字段（协程/线程安全，退出即还原）。"""
    token = _CTX.set({**_CTX.get(), **fields})
    try:
        yield
    finally:
        _CTX.reset(token)


def push(**fields: object) -> contextvars.Token:
    """手动压入字段，返回凭据；供无法使用 ``with`` 的框架钩子（如 Flask 请求）配对使用。"""
    return _CTX.set({**_CTX.get(), **fields})


def reset(token: contextvars.Token) -> None:
    """按 ``push()`` 返回的凭据还原上下文。"""
    _CTX.reset(token)


def request_context(request_id: str) -> contextlib.AbstractContextManager[None]:
    """绑定一次 HTTP 请求的 ``request_id``。"""
    return bind(request_id=request_id)


def current_fields() -> dict[str, object]:
    """当前上下文里的字段快照（审计与测试用）。"""
    return dict(_CTX.get())


class StructuredLogger:
    """带固定 ``tool_id`` 的日志门面；字段由关键字参数给出。"""

    __slots__ = ("_log", "_tool_id")

    def __init__(self, logger: logging.Logger, tool_id: str | None = None) -> None:
        self._log = logger
        self._tool_id = tool_id

    def _emit(self, level: int, event: str, fields: dict, exc_info: bool = False) -> None:
        # 上下文（request_id 等）在发出时合并进 record，使 record 自描述：
        # 任何 handler 或 assertLogs 拿到的记录都带齐字段，不依赖格式化器补。
        merged = dict(_CTX.get())
        if self._tool_id is not None:
            merged.setdefault("tool_id", self._tool_id)
        merged.update(fields)
        self._log.log(level, event, extra={"fields": merged}, exc_info=exc_info)

    def debug(self, event: str, **fields: object) -> None:
        self._emit(logging.DEBUG, event, fields)

    def info(self, event: str, **fields: object) -> None:
        self._emit(logging.INFO, event, fields)

    def warning(self, event: str, **fields: object) -> None:
        self._emit(logging.WARNING, event, fields)

    def error(self, event: str, **fields: object) -> None:
        self._emit(logging.ERROR, event, fields)

    def exception(self, event: str, **fields: object) -> None:
        """在 ``except`` 块内调用，自动附带当前异常堆栈。"""
        self._emit(logging.ERROR, event, fields, exc_info=True)


def get_logger(component: str, *, tool_id: str | None = None) -> StructuredLogger:
    """取 ``component`` 对应的日志门面；``component`` 用点分层（``runtime.loader``）。"""
    name = f"{_ROOT}.{component}" if component else _ROOT
    return StructuredLogger(logging.getLogger(name), tool_id)


__all__ = [
    "StructuredLogger",
    "bind",
    "configure",
    "current_fields",
    "get_logger",
    "is_configured",
    "push",
    "request_context",
    "reset",
]
