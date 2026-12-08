"""工具定时任务调度：按工具串行、超时、退避与故障上报。

规则来自模块划分 4.3：

- 同一工具同时只跑一个任务；排队超过 10 个丢弃最旧；
- 单次执行超时默认 60 秒，上限 300 秒；
- 失败退避从 1 分钟起按 2 的幂增长，上限 30 分钟；
- 连续失败 5 次由 ``ToolRuntime.record_fault`` 标记工具 failed 并停用，
  停用时 ``cancel_tool`` 清掉该工具的全部任务。

Python 无法安全地杀死线程：超时只把任务标记为失败并进入退避，工作线程
跑完后才释放「该工具正在执行」的槽位。慢任务因此会拖延同一工具的下一个
任务，但不会让宿主无限堆积线程。

调度时间一律按本机时区（``Kernel.Clock``）；``daily`` / ``cron`` 用墙钟，
``every`` 以完成时间重新计时。
"""
from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from Capabilities.Errors import JobError
from Kernel.Log import get_logger

_log = get_logger("runtime.scheduler")

MIN_EVERY_SECONDS = 60
DEFAULT_TIMEOUT = 60.0
MAX_TIMEOUT = 300.0
MAX_QUEUE = 10
BACKOFF_BASE = 60.0
BACKOFF_CAP = 1800.0
_CRON_HORIZON = timedelta(days=366)

_CRON_FIELDS = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


def _parse_daily(value: str) -> tuple[int, int]:
    text = value.strip()
    parts = text.split(":")
    if len(parts) != 2 or not all(part.isdigit() for part in parts):
        raise JobError(f"daily 时间必须是 HH:MM：{value!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise JobError(f"daily 时间超出范围：{value!r}")
    return hour, minute


def _parse_cron_field(text: str, low: int, high: int) -> frozenset[int]:
    values: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            raise JobError(f"cron 字段为空：{text!r}")
        step = 1
        if "/" in part:
            base, step_text = part.split("/", 1)
            if not step_text.isdigit() or int(step_text) <= 0:
                raise JobError(f"cron 步长非法：{part!r}")
            step = int(step_text)
        else:
            base = part
        if base == "*":
            start, end = low, high
        elif "-" in base:
            start_text, end_text = base.split("-", 1)
            if not start_text.isdigit() or not end_text.isdigit():
                raise JobError(f"cron 范围非法：{part!r}")
            start, end = int(start_text), int(end_text)
        elif base.isdigit():
            start = end = int(base)
        else:
            raise JobError(f"cron 字段非法：{part!r}")
        if start < low or end > high or start > end:
            raise JobError(f"cron 取值超出 {low}-{high}：{part!r}")
        values.update(range(start, end + 1, step))
    return frozenset(values)


def _parse_cron(expr: str) -> tuple[frozenset[int], ...]:
    parts = expr.split()
    if len(parts) != 5:
        raise JobError(f"cron 表达式必须是 5 段：{expr!r}")
    return tuple(
        _parse_cron_field(part, low, high)
        for part, (low, high) in zip(parts, _CRON_FIELDS)
    )


def _cron_matches(
    parsed: tuple[frozenset[int], ...], moment: datetime
) -> bool:
    minutes, hours, days, months, weekdays = parsed
    cron_weekday = (moment.weekday() + 1) % 7
    if moment.minute not in minutes or moment.hour not in hours:
        return False
    if moment.month not in months:
        return False
    dom_ok = moment.day in days
    dow_ok = cron_weekday in weekdays
    if len(days) == 31 and len(weekdays) == 7:
        return True
    if len(days) < 31 and len(weekdays) < 7:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


@dataclass(frozen=True)
class JobSpec:
    """一条调度规则：``daily`` / ``every`` / ``cron`` 之一。"""

    kind: str
    value: str
    _parsed: object = field(default=None, repr=False, compare=False)

    def __post_init__(self) -> None:
        if self.kind == "daily":
            parsed = _parse_daily(self.value)
        elif self.kind == "every":
            if not str(self.value).isdigit():
                raise JobError(f"every 必须是整数秒：{self.value!r}")
            seconds = int(self.value)
            if seconds < MIN_EVERY_SECONDS:
                raise JobError(f"every 最小间隔为 {MIN_EVERY_SECONDS} 秒")
            parsed = seconds
        elif self.kind == "cron":
            parsed = _parse_cron(self.value)
        else:
            raise JobError(f"未知调度类型：{self.kind!r}")
        object.__setattr__(self, "_parsed", parsed)

    def next_after(self, now: datetime) -> datetime:
        """严格晚于 ``now`` 的下一次执行时间（本机时区）。"""
        if self.kind == "daily":
            hour, minute = self._parsed  # type: ignore[misc]
            candidate = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if candidate <= now:
                candidate += timedelta(days=1)
            return candidate
        if self.kind == "every":
            return now + timedelta(seconds=int(self._parsed))  # type: ignore[arg-type]
        parsed = self._parsed  # type: ignore[assignment]
        candidate = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
        limit = now + _CRON_HORIZON
        while candidate <= limit:
            if _cron_matches(parsed, candidate):  # type: ignore[arg-type]
                return candidate
            candidate += timedelta(minutes=1)
        raise JobError(f"cron 表达式在一年内没有匹配时间：{self.value!r}")


@dataclass
class ScheduledJob:
    """一个已注册任务；``next_run`` 与 ``failures`` 由调度器维护。"""

    id: str
    tool_id: str
    spec: JobSpec
    fn: Callable[[], None]
    next_run: datetime
    failures: int = 0
    running: bool = False
    cancelled: bool = False
    timed_out: bool = False
    last_error: str = ""


@dataclass
class _Execution:
    future: Future
    started: float
    timed_out: bool = False


class Scheduler:
    """任务队列与执行器；一个进程一个实例。"""

    def __init__(
        self,
        *,
        timeout: float = DEFAULT_TIMEOUT,
        max_queue: int = MAX_QUEUE,
        backoff_base: float = BACKOFF_BASE,
        backoff_cap: float = BACKOFF_CAP,
        workers: int = 4,
        tick: float = 1.0,
        on_fault: Callable[[str, BaseException], None] | None = None,
        on_success: Callable[[str], None] | None = None,
        now_fn: Callable[[], datetime] | None = None,
    ) -> None:
        self._timeout = max(1.0, min(float(timeout), MAX_TIMEOUT))
        self._max_queue = max(1, int(max_queue))
        self._backoff_base = max(1.0, float(backoff_base))
        self._backoff_cap = max(self._backoff_base, float(backoff_cap))
        self._workers = max(1, int(workers))
        self._tick = max(0.05, float(tick))
        self._on_fault = on_fault
        self._on_success = on_success
        self._now_fn = now_fn or (lambda: datetime.now().astimezone())
        self._lock = threading.RLock()
        self._jobs: dict[str, ScheduledJob] = {}
        self._by_tool: dict[str, list[ScheduledJob]] = {}
        self._queues: dict[str, deque[ScheduledJob]] = {}
        self._active: dict[str, _Execution] = {}
        self._running_tools: set[str] = set()
        self._stop = threading.Event()
        self._loop: threading.Thread | None = None
        self._pool: ThreadPoolExecutor | None = None

    # ── 注册与取消 ────────────────────────────────────────────────
    def schedule(
        self,
        tool_id: str,
        spec: JobSpec,
        fn: Callable[[], None],
    ) -> ScheduledJob:
        """注册一个任务；``fn`` 无参数，异常与超时由调度器上报。"""
        if not isinstance(tool_id, str) or not tool_id:
            raise JobError("tool_id 必须是非空字符串")
        if not isinstance(spec, JobSpec):
            raise JobError("spec 必须是 JobSpec")
        if not callable(fn):
            raise JobError("任务 fn 必须可调用")
        job = ScheduledJob(
            id=uuid.uuid4().hex[:12],
            tool_id=tool_id,
            spec=spec,
            fn=fn,
            next_run=spec.next_after(self._now()),
        )
        with self._lock:
            self._jobs[job.id] = job
            self._by_tool.setdefault(tool_id, []).append(job)
        _log.info(
            "job_scheduled",
            tool_id=tool_id,
            job_id=job.id,
            kind=spec.kind,
            schedule=spec.value,
        )
        return job

    def cancel(self, job: ScheduledJob | str) -> None:
        """取消一个任务；正在执行的任务会在本轮结束后停止重排。"""
        job_id = job if isinstance(job, str) else job.id
        with self._lock:
            target = self._jobs.pop(job_id, None)
            if target is None:
                return
            target.cancelled = True
            queue = self._queues.get(target.tool_id)
            if queue is not None:
                self._queues[target.tool_id] = deque(
                    item for item in queue if item.id != job_id
                )
            siblings = self._by_tool.get(target.tool_id, [])
            self._by_tool[target.tool_id] = [
                item for item in siblings if item.id != job_id
            ]

    def cancel_tool(self, tool_id: str) -> None:
        """取消某工具的全部任务（停用/故障时调用）。"""
        with self._lock:
            jobs = list(self._by_tool.get(tool_id, []))
        for job in jobs:
            self.cancel(job)

    def jobs(self, tool_id: str | None = None) -> list[ScheduledJob]:
        """当前注册的任务快照，按下次运行时间排序。"""
        with self._lock:
            items = [
                job
                for job in self._jobs.values()
                if not job.cancelled and (tool_id is None or job.tool_id == tool_id)
            ]
        return sorted(items, key=lambda job: (job.next_run, job.id))

    # ── 生命周期 ──────────────────────────────────────────────────
    def start(self) -> None:
        """启动调度线程与线程池；重复调用安全。"""
        with self._lock:
            if self._loop is not None and self._loop.is_alive():
                return
            self._stop.clear()
            self._pool = ThreadPoolExecutor(
                max_workers=self._workers, thread_name_prefix="pzhutools-job"
            )
            self._loop = threading.Thread(
                target=self._run_loop, name="pzhutools-scheduler", daemon=True
            )
            self._loop.start()

    def stop(self, *, wait: bool = True, timeout: float = 5.0) -> None:
        """停止调度；``wait`` 为假时不等工作线程收尾。"""
        self._stop.set()
        loop = self._loop
        if loop is not None and loop.is_alive():
            loop.join(timeout=timeout)
        self._loop = None
        pool = self._pool
        self._pool = None
        if pool is not None:
            pool.shutdown(wait=wait, cancel_futures=True)

    @property
    def running(self) -> bool:
        loop = self._loop
        return loop is not None and loop.is_alive()

    def tick(self, now: datetime | None = None) -> None:
        """处理一次到期与超时检查；测试可直接调用。"""
        moment = now if now is not None else self._now()
        self._check_timeouts()
        due: list[ScheduledJob] = []
        with self._lock:
            for job in self._jobs.values():
                if job.cancelled or job.running:
                    continue
                if job.next_run <= moment:
                    due.append(job)
        for job in due:
            with self._lock:
                if job.cancelled or job.running:
                    continue
                if job.tool_id in self._running_tools:
                    queue = self._queues.setdefault(
                        job.tool_id, deque(maxlen=self._max_queue)
                    )
                    if len(queue) == queue.maxlen:
                        dropped = queue.popleft()
                        _log.warning(
                            "job_queue_dropped",
                            tool_id=job.tool_id,
                            job_id=dropped.id,
                        )
                    queue.append(job)
                    continue
            self._submit(job)

    # ── 执行 ──────────────────────────────────────────────────────
    def _run_loop(self) -> None:
        while not self._stop.wait(self._tick):
            try:
                self.tick()
            except Exception:  # noqa: BLE001 - 调度线程不能因单次异常退出
                _log.exception("scheduler_tick_failed")

    def _submit(self, job: ScheduledJob) -> None:
        with self._lock:
            if job.cancelled or job.running:
                return
            pool = self._pool
            if pool is None:
                return
            job.running = True
            self._running_tools.add(job.tool_id)
            try:
                future = pool.submit(self._invoke, job)
            except RuntimeError:
                job.running = False
                self._running_tools.discard(job.tool_id)
                return
            self._active[job.id] = _Execution(future, time.monotonic())
            future.add_done_callback(lambda done, target=job: self._finished(target, done))

    def _invoke(self, job: ScheduledJob) -> None:
        job.fn()

    def _finished(self, job: ScheduledJob, future: Future) -> None:
        with self._lock:
            execution = self._active.pop(job.id, None)
            job.running = False
            self._running_tools.discard(job.tool_id)
            cancelled = job.cancelled or job.id not in self._jobs
        now = self._now()
        if execution is not None and execution.timed_out:
            pass
        elif cancelled:
            pass
        else:
            error = future.exception()
            if error is not None:
                self._fail(job, error, now)
            else:
                job.failures = 0
                job.last_error = ""
                job.next_run = job.spec.next_after(now)
                self._success(job.tool_id)
        self._drain(job.tool_id)

    def _fail(self, job: ScheduledJob, error: BaseException, now: datetime) -> None:
        job.failures += 1
        job.last_error = f"{type(error).__name__}: {error}"
        job.next_run = now + timedelta(seconds=self._backoff(job.failures))
        _log.warning(
            "job_failed",
            tool_id=job.tool_id,
            job_id=job.id,
            failures=job.failures,
            error_type=type(error).__name__,
            error=str(error),
        )
        self._fault(job.tool_id, error)

    def _backoff(self, failures: int) -> float:
        exponent = max(0, failures - 1)
        return min(self._backoff_base * (2 ** exponent), self._backoff_cap)

    def _check_timeouts(self) -> None:
        now_mono = time.monotonic()
        expired: list[ScheduledJob] = []
        with self._lock:
            for job_id, execution in self._active.items():
                if execution.timed_out:
                    continue
                if now_mono - execution.started < self._timeout:
                    continue
                execution.timed_out = True
                job = self._jobs.get(job_id)
                if job is not None:
                    expired.append(job)
        for job in expired:
            job.timed_out = True
            self._fail(job, TimeoutError(f"超过 {self._timeout:g} 秒未完成"), self._now())

    def _drain(self, tool_id: str) -> None:
        while True:
            with self._lock:
                if tool_id in self._running_tools:
                    return
                queue = self._queues.get(tool_id)
                if not queue:
                    return
                job = queue.popleft()
            if job.cancelled:
                continue
            self._submit(job)
            return

    def _fault(self, tool_id: str, error: BaseException) -> None:
        if self._on_fault is None:
            return
        try:
            self._on_fault(tool_id, error)
        except Exception:  # noqa: BLE001 - 故障回调失败不能反噬调度线程
            _log.exception("scheduler_fault_hook_failed", tool_id=tool_id)

    def _success(self, tool_id: str) -> None:
        if self._on_success is None:
            return
        try:
            self._on_success(tool_id)
        except Exception:  # noqa: BLE001
            _log.exception("scheduler_success_hook_failed", tool_id=tool_id)

    def _now(self) -> datetime:
        return self._now_fn()


__all__ = [
    "BACKOFF_BASE",
    "BACKOFF_CAP",
    "DEFAULT_TIMEOUT",
    "JobSpec",
    "MAX_QUEUE",
    "MAX_TIMEOUT",
    "MIN_EVERY_SECONDS",
    "ScheduledJob",
    "Scheduler",
]
