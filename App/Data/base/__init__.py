"""数据源门面公共契约：基类与 Library 异常翻译。"""
from __future__ import annotations

from Data.base.Errors import raise_auth, raise_upstream
from Data.base.SourceFacade import SourceFacade

__all__ = ["SourceFacade", "raise_auth", "raise_upstream"]
