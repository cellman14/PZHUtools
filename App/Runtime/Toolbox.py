"""工具运行时的装配点：共享能力 + 按工具能力 + 调度器 + UI 注册表。

``build_toolbox`` 只接线、不启动后台线程：调用方决定是否
``toolbox.scheduler.start()``（dev 模式默认不启动，除非显式 ``--jobs``）。

调度器的故障回调经 holder 指向运行时：``ToolRuntime`` 在构造时需要
调度器，调度器又需要在任务失败时调用 ``record_fault``，两者用一个可变
字典打破构造顺序的环。
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from Capabilities.Http import Http
from Capabilities.Jobs import Jobs
from Capabilities.Notify import Notify
from Capabilities.Storage import Storage
from Capabilities.Ui import Ui, UiRegistry
from Runtime.Loader import ToolRuntime
from Runtime.Scheduler import Scheduler


@dataclass(frozen=True)
class Toolbox:
    """一套可直接挂到 Shell 的工具服务。"""

    runtime: ToolRuntime
    scheduler: Scheduler
    ui: UiRegistry


def build_toolbox(
    capabilities: Mapping[str, object],
    *,
    roots: Sequence[str | Path] | str | Path | None = None,
    include: Sequence[str] | None = None,
    db_path: str | Path | None = None,
    debug: bool = False,
) -> Toolbox:
    """装配工具运行时；``capabilities`` 至少包含共享的 ``accounts``。"""
    registry = UiRegistry()
    holder: dict[str, ToolRuntime] = {}

    def on_fault(tool_id: str, error: BaseException) -> None:
        runtime = holder.get("runtime")
        if runtime is not None:
            runtime.record_fault(tool_id, error)

    def on_success(tool_id: str) -> None:
        runtime = holder.get("runtime")
        if runtime is not None:
            runtime.record_success(tool_id)

    scheduler = Scheduler(on_fault=on_fault, on_success=on_success)

    def http_factory(tool_id: str, permissions, _runtime: ToolRuntime) -> Http:
        return Http(tool_id, permissions.http, db_path=db_path)

    def storage_factory(tool_id: str, permissions, _runtime: ToolRuntime) -> Storage:
        return Storage(tool_id, permissions.storage)

    def jobs_factory(tool_id: str, permissions, runtime: ToolRuntime) -> Jobs:
        return Jobs(tool_id, scheduler, runtime.context_for)

    def notify_factory(tool_id: str, permissions, _runtime: ToolRuntime) -> Notify:
        return Notify(tool_id, db_path=db_path)

    def ui_factory(tool_id: str, permissions, _runtime: ToolRuntime) -> Ui:
        return Ui(tool_id, permissions.ui, registry)

    runtime = ToolRuntime(
        capabilities,
        factories={
            "http": http_factory,
            "storage": storage_factory,
            "jobs": jobs_factory,
            "notify": notify_factory,
            "ui": ui_factory,
        },
        scheduler=scheduler,
        ui_registry=registry,
        roots=roots,
        include=include,
        debug=debug,
    )
    holder["runtime"] = runtime
    return Toolbox(runtime=runtime, scheduler=scheduler, ui=registry)


__all__ = ["Toolbox", "build_toolbox"]
