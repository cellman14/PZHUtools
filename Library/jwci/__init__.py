"""教务一体化系统课表读取与解析。"""

from .browser_login import (
    JwciBrowserLoginError,
    is_authenticated_page,
    launch_login_browser,
    save_browser_cookies,
    submit_saved_credentials,
)
from .credentials import (
    JwciCredentialError,
    credentials_exist,
    delete_credentials,
    load_credentials,
    save_credentials,
)
from .client import (
    EXPERIMENT_SCHEDULE_PATH,
    THEORY_SCHEDULE_PATH,
    JwciAuthError,
    JwciClient,
    JwciError,
    JwciRequestError,
    load_session_from_cookie_json,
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
    "JwciBrowserLoginError",
    "JwciCredentialError",
    "JwciClient",
    "JwciError",
    "JwciParseError",
    "JwciRequestError",
    "TheoryCourse",
    "expand_daily_schedule",
    "is_authenticated_page",
    "credentials_exist",
    "delete_credentials",
    "launch_login_browser",
    "load_session_from_cookie_json",
    "load_credentials",
    "parse_experimental_schedule",
    "parse_theory_schedule",
    "parse_week_numbers",
    "save_browser_cookies",
    "submit_saved_credentials",
    "save_credentials",
]
