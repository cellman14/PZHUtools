"""工具运行时异常：清单、加载与权限错误。

这些异常只属于新的工具运行时（P0.5）。旧插件的 ``PluginError`` 留在
``Kernel.exceptions``，等 P1.4 删除旧插件后一起清理。HTTP 层统一把
``ToolError`` 映射为 ``tool_error``（422），不新增错误码。
"""
from __future__ import annotations

from Kernel.exceptions import AppError


class ToolError(AppError):
    """工具运行时错误的基类；Shell 层映射为 ``tool_error``。"""

    status = 422
    code = "tool_error"


class ManifestError(ToolError):
    """``tool.toml`` 缺失、语法错误或字段非法。"""


class ToolLoadError(ToolError):
    """工具目录、``main.py`` 或生命周期加载失败。"""


class CapabilityNotDeclared(ToolError):
    """工具访问了清单未声明的能力。"""


__all__ = [
    "CapabilityNotDeclared",
    "ManifestError",
    "ToolError",
    "ToolLoadError",
]
