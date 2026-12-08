"""能力层对工具抛出的异常。

Capabilities 不依赖 Runtime，因此这里只继承 ``Kernel.exceptions.AppError``；
``Runtime/Errors.py`` 会把它们与工具运行时异常一起重新导出，工具作者仍然
只需要从 ``Runtime`` 取异常类型。
"""
from __future__ import annotations

from Kernel.exceptions import AppError


class CapabilityError(AppError):
    """能力调用失败的基类；默认按工具错误 422 返回。"""

    status = 422
    code = "tool_error"


class DomainNotAllowed(CapabilityError):
    """``ctx.http`` 请求的域名不在 ``requires.http`` 白名单内。"""


class SensitivePayload(CapabilityError):
    """请求或响应命中 L1 / L2 敏感数据扫描。"""

    status = 403
    code = "forbidden_level"


class StorageLimitError(CapabilityError):
    """工具存储超过单值、总量或文件大小上限。"""


class JobError(CapabilityError):
    """定时任务注册或执行失败。"""


class RateLimited(CapabilityError):
    """调用超过频率上限（例如 notify 每小时 10 条）。"""

    status = 429
    code = "rate_limited"


class UiError(CapabilityError):
    """页面、动作、块或回调不符合 UI Schema 契约。"""


__all__ = [
    "CapabilityError",
    "DomainNotAllowed",
    "JobError",
    "RateLimited",
    "SensitivePayload",
    "StorageLimitError",
    "UiError",
]
