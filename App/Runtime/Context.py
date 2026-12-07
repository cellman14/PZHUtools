"""插件上下文：插件能接触到的稳定面。

``ctx.config`` 是 Kernel 的只读常量模块，``ctx.paths`` 是三个只读路径根；
``ctx.accounts`` 是 Accounts/Manager（状态与登录，不暴露 vault 原始路径）；
``ctx.data`` 是三个 Data 门面；``ctx.storage_dir`` 是插件独占可写目录；
``ctx.logger`` 是已带 ``tool_id`` 的结构化日志门面。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Data import DataSources
from Kernel.Log import StructuredLogger
from Runtime.Manifest import PluginManifest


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
