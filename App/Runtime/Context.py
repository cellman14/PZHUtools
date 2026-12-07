"""上下文：旧插件与工具能接触到的稳定面。

旧插件：``ctx.config`` 是 Kernel 的只读常量模块，``ctx.paths`` 是三个只读路径根；
``ctx.accounts`` 是 Accounts/Manager；``ctx.data`` 是三个 Data 门面；
``ctx.storage_dir`` 是插件独占可写目录；``ctx.logger`` 是结构化日志门面。

工具（P0.5 起）：``ToolContext`` 按 ``tool.toml`` 的 ``[requires]`` 构建，
只暴露已声明且宿主已实现的能力；访问未声明能力抛 ``CapabilityNotDeclared``。
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Data import DataSources
from Kernel.Log import StructuredLogger
from Runtime.Errors import CapabilityNotDeclared, ToolError
from Runtime.Manifest import PluginManifest
from Runtime.Permissions import CAPABILITY_NAMES, Permissions


@dataclass(frozen=True)
class PluginPaths:
    """插件可见的只读路径根；不含 vault 与插件 storage 细节。"""

    app_root: Path
    project_root: Path
    library_root: Path


@dataclass(frozen=True)
class PluginContext:
    manifest: PluginManifest
    config: ModuleType
    paths: PluginPaths
    accounts: AccountManager
    data: DataSources
    storage_dir: Path
    logger: StructuredLogger


class ToolContext:
    """按清单构建的工具上下文，构造后不可修改。

    ``accounts`` 始终存在；其余能力只有声明且宿主提供时才出现在对象上。
    访问未声明的能力抛 ``CapabilityNotDeclared``，访问未知属性抛 ``AttributeError``。
    """

    __slots__ = (
        "tool_id",
        "accounts",
        "data",
        "http",
        "storage",
        "jobs",
        "notify",
        "ui",
        "_declared",
        "_frozen",
    )

    def __init__(
        self,
        tool_id: str,
        permissions: Permissions,
        provided: Mapping[str, object],
    ) -> None:
        if not isinstance(tool_id, str) or not tool_id:
            raise ValueError("tool_id 必须是非空字符串")
        if not isinstance(permissions, Permissions):
            raise TypeError("permissions 必须是 Permissions")
        if not isinstance(provided, Mapping):
            raise TypeError("provided 必须是能力映射")
        declared = frozenset({"accounts"}) | permissions.capabilities()
        missing = declared - frozenset(provided)
        if missing:
            names = "、".join(sorted(missing))
            raise ToolError(f"工具 {tool_id} 声明的能力没有实现：{names}")
        object.__setattr__(self, "tool_id", tool_id)
        for name in declared:
            object.__setattr__(self, name, provided[name])
        object.__setattr__(self, "_declared", declared)
        object.__setattr__(self, "_frozen", True)

    def __getattr__(self, name: str) -> object:
        if name in CAPABILITY_NAMES:
            try:
                tool_id = object.__getattribute__(self, "tool_id")
            except AttributeError:
                tool_id = "?"
            raise CapabilityNotDeclared(
                f"工具 {tool_id} 未声明能力 {name}；"
                "请在 tool.toml 的 [requires] 中补充"
            )
        raise AttributeError(name)

    def __setattr__(self, name: str, value: object) -> None:
        if getattr(self, "_frozen", False):
            raise AttributeError("ToolContext 不可修改")
        object.__setattr__(self, name, value)

    def __repr__(self) -> str:
        return (
            f"ToolContext(tool_id={self.tool_id!r}, "
            f"capabilities={sorted(self._declared)!r})"
        )


__all__ = ["PluginContext", "PluginPaths", "ToolContext"]
