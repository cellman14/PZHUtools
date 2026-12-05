"""智行校园（企业微信）课表与扫码登录库。"""

from .client import (
    ZxScheduleError,
    clear_cache,
    fetch_month,
    fetch_teaching_weeks,
)
from .login import (
    CdpError,
    ZxLoginError,
    cli,
    run_login,
)
from .schedule import (
    current_semester,
    period_fields,
    period_slots,
    query_day,
    query_week,
    term_overview,
)

__all__ = [
    "CdpError",
    "ZxLoginError",
    "ZxScheduleError",
    "clear_cache",
    "cli",
    "current_semester",
    "fetch_month",
    "fetch_teaching_weeks",
    "period_fields",
    "period_slots",
    "query_day",
    "query_week",
    "run_login",
    "term_overview",
]
