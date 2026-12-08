"""``ctx.jobs``：工具注册周期任务。

三个方法分别注册 ``daily`` / ``every`` / ``cron``，返回 ``ScheduledJob``
（只读用途：``id``、``next_run``、``failures``）。实际执行、超时、退避、
并发与故障计数都在 ``Runtime/Scheduler.py``；本模块只做参数校验，并把
无参数的调度回调包装成 ``fn(ctx)``。
"""
from __future__ import annotations

from collections.abc import Callable

from Capabilities.Errors import JobError
from Runtime.Scheduler import JobSpec, ScheduledJob, Scheduler


class Jobs:
    """``ctx.jobs`` 的实现；一个工具一个实例。"""

    def __init__(
        self,
        tool_id: str,
        scheduler: Scheduler | None,
        context_provider: Callable[[str], object],
    ) -> None:
        """
        ``scheduler`` 为 ``None`` 时（例如未启用后台任务的 dev 模式），任何
        注册都会抛 ``JobError``；``context_provider`` 取当前工具上下文。
        """
        if not tool_id:
            raise ValueError("tool_id 必须是非空字符串")
        self._tool_id = tool_id
        self._scheduler = scheduler
        self._context_provider = context_provider

    def daily(self, at: str, fn: Callable[[object], None]) -> ScheduledJob:
        """每天本机时间 ``at``（``HH:MM``）执行一次。"""
        return self._register(JobSpec("daily", at), fn)

    def every(self, seconds: int, fn: Callable[[object], None]) -> ScheduledJob:
        """每隔至少 60 秒执行一次；从上次完成时间重新计时。"""
        return self._register(JobSpec("every", str(seconds)), fn)

    def cron(self, expr: str, fn: Callable[[object], None]) -> ScheduledJob:
        """按 5 段 cron 表达式执行（分 时 日 月 周，本机时区）。"""
        return self._register(JobSpec("cron", expr), fn)

    def _register(self, spec: JobSpec, fn: Callable[[object], None]) -> ScheduledJob:
        if not callable(fn):
            raise JobError("任务 fn 必须可调用")
        scheduler = self._scheduler
        if scheduler is None:
            raise JobError("宿主没有启用任务调度（dev 模式需显式 --jobs）")

        def run() -> None:
            fn(self._context_provider(self._tool_id))

        return scheduler.schedule(self._tool_id, spec, run)


__all__ = ["Jobs"]
