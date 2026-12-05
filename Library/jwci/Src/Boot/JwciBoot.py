"""jwci 库唯一跨模块入站表面（BootFile）。

App 侧 Data 门面与 Accounts provider 只允许经由本文件使用教务库；
库内部模块（client/parser/browser_login）保持冻结，不对外直接暴露。
DPAPI 账密存储已迁往 Accounts；本文件不导出凭据读写。
"""
from __future__ import annotations

from jwci.browser_login import (
    JwciBrowserLoginError,
    is_authenticated_page,
    launch_login_browser,
    save_browser_cookies,
    submit_saved_credentials,
)
from jwci.client import (
    EXPERIMENT_SCHEDULE_PATH,
    THEORY_SCHEDULE_PATH,
    JwciAuthError,
    JwciClient,
    JwciError,
    JwciRequestError,
    load_session_from_cookie_json,
)
from jwci.parser import (
    PERIOD_SLOTS,
    DailyCourse,
    ExperimentalSession,
    JwciParseError,
    TheoryCourse,
    expand_daily_schedule,
    parse_experimental_schedule,
    parse_theory_schedule,
    parse_week_numbers,
)

__all__ = [
    "EXPERIMENT_SCHEDULE_PATH",
    "THEORY_SCHEDULE_PATH",
    "PERIOD_SLOTS",
    "DailyCourse",
    "ExperimentalSession",
    "JwciAuthError",
    "JwciBrowserLoginError",
    "JwciClient",
    "JwciError",
    "JwciParseError",
    "JwciRequestError",
    "TheoryCourse",
    "expand_daily_schedule",
    "is_authenticated_page",
    "launch_login_browser",
    "load_session_from_cookie_json",
    "parse_experimental_schedule",
    "parse_theory_schedule",
    "parse_week_numbers",
    "save_browser_cookies",
    "submit_saved_credentials",
]
