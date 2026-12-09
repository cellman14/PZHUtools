"""教务一体化系统课表与考试安排读取、解析。"""

from .client import (
    EXAM_SCHEDULE_PATH,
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
from .exams import ExamRow, parse_exam_schedule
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
    "EXAM_SCHEDULE_PATH",
    "EXPERIMENT_SCHEDULE_PATH",
    "THEORY_SCHEDULE_PATH",
    "DailyCourse",
    "ExamRow",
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
    "parse_exam_schedule",
    "parse_experimental_schedule",
    "parse_theory_schedule",
    "parse_week_numbers",
    "save_session_cookies",
]
