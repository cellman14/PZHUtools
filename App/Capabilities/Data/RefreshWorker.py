"""能力层的后台刷新器：按数据集节奏抓上游，写 SQLite 快照。

设计见 ``Docs/Design/模块划分.md`` 4.3：``Data`` 的请求路径只读快照，刷新
全部由本线程完成。节奏按数据变化速度定——未完成待办、消息与公告 2 小时，
历史待办、课表、考试与成绩 24 小时，课程 7 天。课表额外支持「打开页面即刷新」，
由 ``kick`` 触发并受 10 分钟冷却约束。

失败处理：保留上一份成功快照，按 5 分钟 × 2^(n-1) 退避，上限为该数据集的
刷新间隔；尚未登录不算失败，跳过等待下一轮，已保存凭据被上游明确拒绝则记为
``AuthExpired`` 失败并上报 ``last_error``，避免静默漏同步。同一时刻只跑一个
数据集，避免多路上游请求互相拖慢。
"""
from __future__ import annotations

import threading
import time
from datetime import datetime

from Capabilities.Data.Archive import Archive
from Capabilities.Data import DataSources
from Capabilities.Data.NewsRefresh import NewsRefresh
from Capabilities.Data.RefreshStore import RefreshStore
from Capabilities.Data.SnapshotStore import SnapshotStore
from Kernel import Config
from Kernel.Clock import now, now_iso
from Kernel.Log import get_logger
from Kernel.exceptions import AuthExpired, AuthRequired

_log = get_logger("capabilities.data.refresh")

TARGETS: tuple[str, ...] = (
    "schedule",
    "todos",
    "todos_history",
    "messages",
    "courses",
    "exams",
    "grades",
    "news",
)

_SNAPSHOT_KEYS = {
    "todos": "todos:open",
    "todos_history": "todos:all",
    "messages": "messages",
    "courses": "courses",
    "grades": "grades",
    "news": "news",
}

_BACKOFF_BASE = 300.0
_START_DELAY = 3.0
_TICK = 1.0

#: 凭据更新后需要重排刷新的数据集；与三个 provider 一一对应。
_SOURCE_TARGETS: dict[str, tuple[str, ...]] = {
    "wecom": ("schedule",),
    "academic": ("exams", "grades"),
    "xuexitong": ("todos", "todos_history", "messages", "courses"),
}


def _default_intervals() -> dict[str, float]:
    return {
        "todos": float(Config.DATA_REFRESH_TODOS_SEC),
        "todos_history": float(Config.DATA_REFRESH_HISTORY_SEC),
        "messages": float(Config.DATA_REFRESH_MESSAGES_SEC),
        "courses": float(Config.DATA_REFRESH_COURSES_SEC),
        "schedule": float(Config.DATA_REFRESH_SCHEDULE_SEC),
        "exams": float(Config.DATA_REFRESH_EXAMS_SEC),
        "grades": float(Config.DATA_REFRESH_GRADES_SEC),
        "news": float(Config.DATA_REFRESH_NEWS_SEC),
    }


def _default_cooldowns() -> dict[str, float]:
    seconds = float(Config.DATA_REFRESH_COOLDOWN_SEC)
    cooldowns = {name: seconds for name in TARGETS}
    cooldowns["schedule"] = float(Config.DATA_REFRESH_SCHEDULE_COOLDOWN_SEC)
    return cooldowns


def _age_seconds(stamp: str | None) -> float | None:
    if not stamp:
        return None
    try:
        at = datetime.fromisoformat(str(stamp))
    except ValueError:
        return None
    return now().timestamp() - at.timestamp()


class RefreshWorker:
    """后台刷新线程：``start()`` 后按节奏运行，``kick()`` 排入手动目标。"""

    def __init__(
        self,
        sources: DataSources,
        *,
        archive: Archive | None = None,
        store: RefreshStore | None = None,
        snapshot: SnapshotStore | None = None,
        news: NewsRefresh | None = None,
        intervals: dict[str, float] | None = None,
        cooldowns: dict[str, float] | None = None,
        start_delay_sec: float = _START_DELAY,
        tick_sec: float = _TICK,
    ) -> None:
        self._sources = sources
        self._archive = archive if archive is not None else Archive()
        self._store = store if store is not None else RefreshStore()
        self._snapshot = snapshot if snapshot is not None else SnapshotStore()
        self._news = news if news is not None else NewsRefresh(self._store)
        self._intervals = {**_default_intervals(), **(intervals or {})}
        self._cooldowns = {**_default_cooldowns(), **(cooldowns or {})}
        self._start_delay = max(0.0, float(start_delay_sec))
        self._tick = max(0.05, float(tick_sec))
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._pending: set[str] = set()
        self._last_attempt: dict[str, float] = {}
        self._next_auto: dict[str, float] = {}
        self._failures: dict[str, int] = {}
        self._last_success: dict[str, str] = {}
        self._last_error: dict[str, str] = {}
        self._active: str | None = None
        self._thread: threading.Thread | None = None
        self._last_semester: str = ""

    # ── 生命周期 ──────────────────────────────────────────────────
    def start(self) -> None:
        """启动后台线程；重复调用安全。"""
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop, name="pzhutools-refresh", daemon=True
        )
        self._thread.start()

    def stop(self, *, wait: bool = False) -> None:
        """请求停止；``wait`` 为真时等待线程退出。"""
        self._stop.set()
        if wait and self._thread is not None:
            self._thread.join(timeout=self._tick * 5)

    def status(self) -> dict:
        """给接口与日志用的运行状态（不含任何 L1 内容）。"""
        with self._lock:
            return {
                "running": bool(self._thread is not None and self._thread.is_alive()),
                "active": self._active,
                "pending": sorted(self._pending),
                "targets": {
                    name: {
                        "last_success": self._last_success.get(name),
                        "last_error": self._last_error.get(name),
                        "failures": self._failures.get(name, 0),
                        "next_auto_in": max(
                            0.0, self._next_auto.get(name, 0.0) - time.monotonic()
                        ),
                    }
                    for name in TARGETS
                },
            }

    # ── 手动触发 ──────────────────────────────────────────────────
    def kick(self, targets: list[str] | None = None, *, force: bool = False) -> dict:
        """把目标排入后台队列并立即返回。

        ``force=False`` 时受冷却约束（课表 10 分钟，其余 30 秒）；``force=True``
        忽略冷却并清除失败退避，用于用户主动点击刷新。
        """
        names = self._parse_targets(targets)
        accepted: list[str] = []
        cooling: list[str] = []
        now_mono = time.monotonic()
        with self._lock:
            for name in names:
                last = self._last_attempt.get(name)
                if not force and last is not None and now_mono - last < self._cooldowns[name]:
                    cooling.append(name)
                    continue
                self._pending.add(name)
                if force:
                    self._failures[name] = 0
                    self._next_auto[name] = 0.0
                accepted.append(name)
        result = {
            "started": bool(accepted),
            "targets": accepted,
            "reason": None if accepted else "冷却中，稍后再试",
        }
        if cooling:
            result["cooling"] = cooling
        return result

    def run(self, targets: list[str] | None = None, *, force: bool = True) -> list[dict]:
        """同步刷新指定目标（测试与命令行用），逐个执行并返回结果。"""
        names = self._parse_targets(targets)
        results: list[dict] = []
        for name in names:
            if force:
                with self._lock:
                    self._failures[name] = 0
                    self._next_auto[name] = 0.0
            results.append(self._run_one(name))
        return results

    def on_credentials_updated(self, source: str) -> None:
        """登录/刷新成功后，清除该来源遗留的登录失效失败并安排立即刷新。"""
        names = _SOURCE_TARGETS.get(str(source), ())
        with self._lock:
            for name in names:
                if self._last_error.get(name) == "AuthExpired":
                    self._failures[name] = 0
                    self._last_error.pop(name, None)
                    self._next_auto[name] = 0.0
                    self._pending.add(name)

    @staticmethod
    def _parse_targets(targets: list[str] | None) -> list[str]:
        if targets is None:
            return list(TARGETS)
        names = [str(name).strip() for name in targets if str(name).strip()]
        unknown = [name for name in names if name not in TARGETS]
        if unknown:
            known = "、".join(TARGETS)
            raise ValueError(f"未知刷新目标：{'、'.join(unknown)}（可选：{known}）")
        return list(dict.fromkeys(names))

    # ── 线程主循环 ────────────────────────────────────────────────
    def _loop(self) -> None:
        if self._start_delay and self._stop.wait(self._start_delay):
            return
        self._init_schedule()
        while not self._stop.is_set():
            now_mono = time.monotonic()
            with self._lock:
                run = [
                    name for name in TARGETS
                    if name in self._pending
                    or now_mono >= self._next_auto.get(name, 0.0)
                ]
            for name in run:
                if self._stop.is_set():
                    return
                with self._lock:
                    self._pending.discard(name)
                self._run_one(name)
            self._stop.wait(self._tick)

    def _init_schedule(self) -> None:
        now_mono = time.monotonic()
        with self._lock:
            for name in TARGETS:
                age = _age_seconds(self._latest_stamp(name))
                interval = self._intervals[name]
                if age is None or age >= interval:
                    self._next_auto[name] = 0.0
                else:
                    self._next_auto[name] = now_mono + (interval - age)

    def _latest_stamp(self, name: str) -> str | None:
        if name == "schedule":
            entry = self._archive.schedule()
            return str(entry.get("updated_at") or "") if entry else None
        if name == "exams":
            semester = self._semester()
            return self._snapshot.fetched_at(f"exams:{semester}") if semester else None
        key = _SNAPSHOT_KEYS.get(name)
        return self._snapshot.fetched_at(key) if key else None

    def _semester(self) -> str:
        if self._last_semester:
            return self._last_semester
        entry = self._archive.schedule()
        if entry:
            self._last_semester = str(entry.get("semester") or "")
        return self._last_semester

    def _run_one(self, name: str) -> dict:
        with self._lock:
            self._active = name
        result: dict = {"target": name, "ok": False}
        try:
            data = _HANDLERS[name](self)
        except AuthExpired as exc:
            message = str(exc)[:200]
            result.update(ok=False, error=type(exc).__name__, message=message)
            self._mark(name, failed=True, error=type(exc).__name__)
            _log.warning("refresh_auth_expired", target=name, error=message)
        except AuthRequired as exc:
            result.update(ok=True, skipped=str(exc) or "未登录")
            self._mark(name, failed=False)
            _log.info("refresh_skipped", target=name, reason="auth_required")
        except Exception as exc:  # noqa: BLE001 - 后台任务不能因单次故障退出
            message = str(exc)[:200]
            result.update(error=type(exc).__name__, message=message)
            self._mark(name, failed=True, error=type(exc).__name__)
            _log.warning(
                "refresh_failed",
                target=name,
                error_type=type(exc).__name__,
                error=message,
            )
        else:
            if isinstance(data, dict) and data.get("skipped"):
                result.update(ok=True, skipped=str(data["skipped"]))
            else:
                result.update(ok=True, data=data if isinstance(data, dict) else {})
            self._mark(name, failed=False)
            _log.info("refresh_done", target=name)
        finally:
            with self._lock:
                self._active = None
        return result

    def _mark(self, name: str, *, failed: bool, error: str = "") -> None:
        now_mono = time.monotonic()
        with self._lock:
            self._last_attempt[name] = now_mono
            if failed:
                count = self._failures.get(name, 0) + 1
                self._failures[name] = count
                delay = min(_BACKOFF_BASE * (2 ** (count - 1)), self._intervals[name])
                self._next_auto[name] = now_mono + delay
                self._last_error[name] = error
            else:
                self._failures[name] = 0
                self._next_auto[name] = now_mono + self._intervals[name]
                self._last_success[name] = now_iso()
                self._last_error.pop(name, None)

    # ── 各数据集的刷新实现 ────────────────────────────────────────
    def _refresh_schedule(self) -> dict:
        source = self._sources.wecom
        if not source.ready():
            return {"skipped": "智行未连接"}
        overview = source.term_overview()
        if not isinstance(overview, dict):
            raise ValueError("智行课表返回结构异常")
        row_id = self._store.save_schedule(overview)
        self._last_semester = str(overview.get("semester") or "")
        return {
            "id": row_id,
            "semester": self._last_semester,
            "rows": len(overview.get("rows") or []),
        }

    def _refresh_todos(self) -> dict:
        return self._refresh_todo_set(include_done=False, key="todos:open")

    def _refresh_history(self) -> dict:
        return self._refresh_todo_set(include_done=True, key="todos:all")

    def _refresh_todo_set(self, *, include_done: bool, key: str) -> dict:
        source = self._sources.xuexitong
        if not source.ready():
            return {"skipped": "学习通未登录"}
        works = source.pending_works(include_done=include_done)
        exams = source.pending_exams(
            include_done=include_done, hide_expired=not include_done
        )
        links = source.course_links() if (works or exams) else {}
        payload = {"works": works, "exams": exams, "links": links}
        self._store.save_snapshot(key, payload)
        return {"works": len(works), "exams": len(exams)}

    def _refresh_messages(self) -> dict:
        source = self._sources.xuexitong
        if not source.ready():
            return {"skipped": "学习通未登录"}
        rows = source.messages(limit=200)
        self._store.save_snapshot("messages", rows)
        return {"messages": len(rows)}

    def _refresh_courses(self) -> dict:
        source = self._sources.xuexitong
        if not source.ready():
            return {"skipped": "学习通未登录"}
        rows = [
            {
                "course_id": str(getattr(course, "course_id", "") or ""),
                "class_id": str(getattr(course, "class_id", "") or ""),
                "name": str(getattr(course, "name", "") or ""),
                "teacher": str(getattr(course, "teacher", "") or ""),
            }
            for course in source.courses()
        ]
        self._store.save_snapshot("courses", rows)
        return {"courses": len(rows)}

    def _refresh_exams(self) -> dict:
        source = self._sources.academic
        if not source.ready():
            return {"skipped": "教务系统未登录"}
        semester = self._semester()
        if not semester and self._sources.wecom.ready():
            current = self._sources.wecom.current_semester() or {}
            semester = str(current.get("semester") or "")
        if not semester:
            return {"skipped": "无法确定当前学期"}
        payload = source.fetch_exams(semester)
        self._store.save_snapshot(f"exams:{semester}", payload)
        self._last_semester = semester
        return {"semester": semester, "exams": len(payload.get("exams") or [])}

    def _refresh_grades(self) -> dict:
        source = self._sources.academic
        if not source.ready():
            return {"skipped": "教务系统未登录"}
        payload = source.fetch_grades()
        self._store.save_snapshot("grades", payload)
        return {"grades": len(payload.get("grades") or [])}

    def _refresh_news(self) -> dict:
        result = self._news.run()
        self._store.save_snapshot("news", result)
        return result


_HANDLERS = {
    "schedule": RefreshWorker._refresh_schedule,
    "todos": RefreshWorker._refresh_todos,
    "todos_history": RefreshWorker._refresh_history,
    "messages": RefreshWorker._refresh_messages,
    "courses": RefreshWorker._refresh_courses,
    "exams": RefreshWorker._refresh_exams,
    "grades": RefreshWorker._refresh_grades,
    "news": RefreshWorker._refresh_news,
}


__all__ = ["RefreshWorker", "TARGETS"]
