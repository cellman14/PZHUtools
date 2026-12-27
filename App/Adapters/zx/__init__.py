"""智行校园（企业微信）课表与扫码登录库。"""

from .client import (
    ZxScheduleError,
    clear_cache,
    fetch_month,
    fetch_teaching_weeks,
)
from .qr_login import ZxLoginError, ZxSessionExpired
from .schedule import (
    current_semester,
    period_fields,
    period_slots,
    query_day,
    query_week,
    term_overview,
)

__all__ = [
    "ZxLoginError",
    "ZxScheduleError",
    "ZxSessionExpired",
    "clear_cache",
    "current_semester",
    "fetch_month",
    "fetch_teaching_weeks",
    "period_fields",
    "period_slots",
    "query_day",
    "query_week",
    "term_overview",
]
