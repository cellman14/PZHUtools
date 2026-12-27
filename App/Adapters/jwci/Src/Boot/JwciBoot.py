"""jwci 库唯一跨模块入站表面（BootFile）。

App 侧 Data 门面与 Accounts provider 只允许经由本文件使用教务库；
库内部模块（client/parser/http_login）保持冻结，不对外直接暴露。
DPAPI 账密存储已迁往 Accounts；本文件不导出凭据读写。
"""
from __future__ import annotations

from Adapters.jwci.client import (
    EXAM_SCHEDULE_PATH,
    EXPERIMENT_SCHEDULE_PATH,
    GRADE_LIST_PATH,
    THEORY_SCHEDULE_PATH,
    JwciAuthError,
    JwciClient,
    JwciError,
    JwciRequestError,
    load_session_from_cookie_json,
)
from Adapters.jwci.http_login import (
    JwciCaptchaRequired,
    JwciHttpLoginError,
    JwciLoginRejected,
    login_via_http,
    save_session_cookies,
)
from Adapters.jwci.exams import ExamRow, parse_exam_schedule
from Adapters.jwci.grades import GradeRow, parse_grades
from Adapters.jwci.parser import (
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
    "EXAM_SCHEDULE_PATH",
    "EXPERIMENT_SCHEDULE_PATH",
    "GRADE_LIST_PATH",
    "THEORY_SCHEDULE_PATH",
    "PERIOD_SLOTS",
    "DailyCourse",
    "ExamRow",
    "ExperimentalSession",
    "GradeRow",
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
    "parse_grades",
    "parse_experimental_schedule",
    "parse_theory_schedule",
    "parse_week_numbers",
    "save_session_cookies",
]
