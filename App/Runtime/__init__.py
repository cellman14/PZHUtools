"""稳定插件契约：第三方插件只允许依赖本包公开导出的名字。

公开面：``PLUGIN_API_VERSION``、``PluginManifest``、``PluginContext``、
``Plugin`` 基类、``PluginManager`` 与 Flask 工厂辅助函数。
"""
from __future__ import annotations

from Runtime.Context import PluginContext, PluginPaths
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
from Runtime.Loader import LoadedPlugin, PluginManager, plugin_module_name
from Runtime.Manifest import PLUGIN_API_VERSION, PluginManifest
from Runtime.Plugin import Plugin

__all__ = [
    "CAPABILITIES_KEY",
    "LOADED_PLUGIN_STATES",
    "MANAGER_KEY",
    "PLUGIN_API_VERSION",
    "LoadedPlugin",
    "Plugin",
    "PluginContext",
    "PluginManager",
    "PluginPaths",
    "PluginManifest",
    "create_app",
    "error_response",
    "get_capabilities",
    "get_manager",
    "json_response",
    "plugin_module_name",
    "stop_plugins",
]

LOADED_PLUGIN_STATES = ("loaded", "failed", "disabled")
