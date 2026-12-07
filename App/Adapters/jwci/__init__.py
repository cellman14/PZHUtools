"""教务一体化系统课表读取与解析。"""

from .client import (
    EXPERIMENT_SCHEDULE_PATH,
    THEORY_SCHEDULE_PATH,
    JwciAuthError,
    JwciClient,
    JwciError,
    JwciRequestError,
    load_session_from_cookie_json,
)
from .http_login import (
    JwciCaptchaRequired,
    JwciHttpLoginError,
    JwciLoginRejected,
    login_via_http,
    save_session_cookies,
)
from .parser import (
    DailyCourse,
    ExperimentalSession,
    TheoryCourse,
    JwciParseError,
    expand_daily_schedule,
    parse_experimental_schedule,
    parse_theory_schedule,
    parse_week_numbers,
)

__all__ = [
    "EXPERIMENT_SCHEDULE_PATH",
    "THEORY_SCHEDULE_PATH",
    "DailyCourse",
    "ExperimentalSession",
    "JwciAuthError",
    "JwciCaptchaRequired",
    "JwciClient",
    "JwciError",
    "JwciHttpLoginError",
    "JwciLoginRejected",
    "JwciParseError",
    "JwciRequestError",
    "TheoryCourse",
    "expand_daily_schedule",
    "load_session_from_cookie_json",
    "login_via_http",
    "parse_experimental_schedule",
    "parse_theory_schedule",
    "parse_week_numbers",
    "save_session_cookies",
]
