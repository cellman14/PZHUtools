"""运行时公开面：旧插件契约（P1.4 前保留）与工具运行时（P0.5 起）。

工具作者只应接触 ``ToolContext`` 递过来的能力；``ToolRuntime`` 由宿主装配。
旧插件继续使用 ``Plugin`` / ``PluginManifest`` / ``PluginManager``，直到 P1.4
四个内置工具迁移完成。

P0.6 起应用工厂属于 Shell：``create_app`` / ``get_manager`` 等请从 ``Shell``
导入。这里只保留插件共用的 ``json_response``（旧插件只能向下依赖 Runtime）。
"""
from __future__ import annotations

from Runtime.Context import PluginContext, PluginPaths, ToolContext
from Runtime.Errors import (
    ActionNotFound,
    CapabilityError,
    CapabilityNotDeclared,
    DomainNotAllowed,
    JobError,
    ManifestError,
    PageNotFound,
    SensitivePayload,
    StorageLimitError,
    ToolError,
    ToolLoadError,
    UiError,
)
from Runtime.Json import json_response
from Runtime.Isolation import DEFAULT_FAULT_THRESHOLD, FaultTracker
from Runtime.Loader import (
    LoadedPlugin,
    LoadedTool,
    PluginManager,
    TOOL_STATES,
    ToolRuntime,
    plugin_module_name,
    tool_module_name,
)
from Runtime.Manifest import (
    PLUGIN_API_VERSION,
    TOOL_API_VERSION,
    PluginManifest,
    ToolManifest,
    load_tool_manifest,
)
from Runtime.Permissions import CAPABILITY_NAMES, Permissions
from Runtime.Plugin import Plugin

LOADED_PLUGIN_STATES = ("loaded", "failed", "disabled")

__all__ = [
    "CAPABILITY_NAMES",
    "DEFAULT_FAULT_THRESHOLD",
    "LOADED_PLUGIN_STATES",
    "PLUGIN_API_VERSION",
    "TOOL_API_VERSION",
    "TOOL_STATES",
    "ActionNotFound",
    "CapabilityError",
    "CapabilityNotDeclared",
    "DomainNotAllowed",
    "FaultTracker",
    "JobError",
    "LoadedPlugin",
    "LoadedTool",
    "ManifestError",
    "PageNotFound",
    "Permissions",
    "Plugin",
    "PluginContext",
    "PluginManager",
    "PluginPaths",
    "PluginManifest",
    "SensitivePayload",
    "StorageLimitError",
    "ToolContext",
    "ToolError",
    "ToolLoadError",
    "ToolManifest",
    "ToolRuntime",
    "UiError",
    "json_response",
    "load_tool_manifest",
    "plugin_module_name",
    "tool_module_name",
]
