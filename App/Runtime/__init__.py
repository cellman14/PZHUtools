"""运行时公开面：工具上下文、清单、权限、隔离与加载器。

工具作者只应接触 ``ToolContext`` 递过来的能力；``ToolRuntime`` 由宿主装配。
应用工厂属于 Shell：``create_app`` 等请从 ``Shell`` 导入。
"""
from __future__ import annotations

from Runtime.Context import ToolContext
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
from Runtime.Isolation import DEFAULT_FAULT_THRESHOLD, FaultTracker
from Runtime.Loader import (
    LoadedTool,
    TOOL_STATES,
    ToolRuntime,
    tool_module_name,
)
from Runtime.Manifest import (
    TOOL_API_VERSION,
    Presentation,
    ToolManifest,
    load_tool_manifest,
)
from Runtime.Permissions import CAPABILITY_NAMES, Permissions

__all__ = [
    "CAPABILITY_NAMES",
    "DEFAULT_FAULT_THRESHOLD",
    "TOOL_API_VERSION",
    "TOOL_STATES",
    "ActionNotFound",
    "CapabilityError",
    "CapabilityNotDeclared",
    "DomainNotAllowed",
    "FaultTracker",
    "JobError",
    "LoadedTool",
    "ManifestError",
    "PageNotFound",
    "Permissions",
    "Presentation",
    "SensitivePayload",
    "StorageLimitError",
    "ToolContext",
    "ToolError",
    "ToolLoadError",
    "ToolManifest",
    "ToolRuntime",
    "UiError",
    "load_tool_manifest",
    "tool_module_name",
]
