"""Adapters 异常 → Kernel 异常的翻译点：工具与路由只处理 AppError。

门面在调用 Adapters 的边界处使用这两个函数：
登录态缺失/过期 → ``AuthRequired``（401），其余上游失败 → ``UpstreamError``（502）。
"""
from __future__ import annotations

from typing import NoReturn

from Kernel.exceptions import AuthRequired, UpstreamError


def raise_auth(label: str, exc: BaseException) -> NoReturn:
    raise AuthRequired(f"{label}登录失效：{exc}", cause=exc) from exc


def raise_upstream(label: str, exc: BaseException) -> NoReturn:
    raise UpstreamError(f"{label}读取失败：{exc}", cause=exc) from exc
