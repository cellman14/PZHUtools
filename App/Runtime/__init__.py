"""运行时公开面：旧插件契约（P1.4 前保留）与工具运行时（P0.5 起）。

工具作者只应接触 ``ToolContext`` 递过来的能力；``ToolRuntime`` 由宿主装配。
旧插件继续使用 ``Plugin`` / ``PluginManifest`` / ``PluginManager``，直到 P1.4
四个内置工具迁移完成。
"""
from __future__ import annotations

from Runtime.Context import PluginContext, PluginPaths, ToolContext
from Runtime.Errors import CapabilityNotDeclared, ManifestError, ToolError, ToolLoadError
from Runtime.Factory import (
    CAPABILITIES_KEY,
    MANAGER_KEY,
    create_app,
    error_response,
    get_capabilities,
    get_manager,
    json_response,
    stop_plugins,
)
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
    "CAPABILITIES_KEY",
    "CAPABILITY_NAMES",
    "DEFAULT_FAULT_THRESHOLD",
    "LOADED_PLUGIN_STATES",
    "MANAGER_KEY",
    "PLUGIN_API_VERSION",
    "TOOL_API_VERSION",
    "TOOL_STATES",
    "CapabilityNotDeclared",
    "FaultTracker",
    "LoadedPlugin",
    "LoadedTool",
    "ManifestError",
    "Permissions",
    "Plugin",
    "PluginContext",
    "PluginManager",
    "PluginPaths",
    "PluginManifest",
    "ToolContext",
    "ToolError",
    "ToolLoadError",
    "ToolManifest",
    "ToolRuntime",
    "create_app",
    "error_response",
    "get_capabilities",
    "get_manager",
    "json_response",
    "load_tool_manifest",
    "plugin_module_name",
    "stop_plugins",
    "tool_module_name",
]
