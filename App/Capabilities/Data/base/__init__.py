"""数据源门面公共契约：基类与 Adapters 异常翻译。"""
from __future__ import annotations

from Capabilities.Data.base.Errors import raise_auth, raise_expired, raise_upstream
from Capabilities.Data.base.SourceFacade import SourceFacade

__all__ = ["SourceFacade", "raise_auth", "raise_expired", "raise_upstream"]
