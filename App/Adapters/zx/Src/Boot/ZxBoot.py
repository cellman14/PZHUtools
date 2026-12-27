"""zx 库唯一跨模块入站表面（BootFile）。

App 侧 Import 层与 Accounts provider 只允许经由本文件使用 zx 库；
库内部模块（client/schedule/qr_login）保持冻结，不对外直接暴露。
"""
from __future__ import annotations

from Adapters.zx.client import (
    ZxAuthError,
    ZxScheduleError,
    clear_cache,
    fetch_month,
    fetch_teaching_weeks,
    verify_token,
)
from Adapters.zx.qr_login import (
    ZxLoginError,
    ZxSessionExpired,
    complete_login,
    poll_qr_login_once,
    prepare_qr_login,
    refresh_login,
)
from Adapters.zx.schedule import (
    current_semester,
    period_fields,
    period_slots,
    query_day,
    query_week,
    term_overview,
)

__all__ = [
    "ZxAuthError",
    "ZxLoginError",
    "ZxScheduleError",
    "ZxSessionExpired",
    "clear_cache",
    "complete_login",
    "current_semester",
    "fetch_month",
    "fetch_teaching_weeks",
    "period_fields",
    "period_slots",
    "poll_qr_login_once",
    "prepare_qr_login",
    "query_day",
    "query_week",
    "refresh_login",
    "term_overview",
    "verify_token",
]
