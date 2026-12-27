"""chaoxing 库唯一跨模块入站表面（BootFile）。

App 侧 Import 层只允许经由本文件使用 chaoxing 库；
库内部扁平模块（session/courses/works/exams/messages/time_parse/qr_login/password_login）
保持冻结，不对外直接暴露。
"""
from __future__ import annotations

from Adapters.chaoxing.session import (
    SessionAuthError,
    SessionError,
    check_session,
    load_session_from_cookies_file,
    save_session_to_cookies_file,
)
from Adapters.chaoxing.courses import Course, course_module_url, fetch_courses
from Adapters.chaoxing.works import WorkItem, fetch_pending_works
from Adapters.chaoxing.exams import ExamItem, fetch_pending_exams
from Adapters.chaoxing.messages import MessageItem, fetch_messages, parse_message_rows
from Adapters.chaoxing.study_stats import (
    CaptchaRequired,
    CourseStudy,
    SignRecord,
    StudyTokens,
    TaskPoint,
    fetch_course_study,
    fetch_sign_records,
    fetch_study_tokens,
    fetch_task_points,
)
from Adapters.chaoxing.time_parse import (
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
    parse_work_deadline_text,
)
from Adapters.chaoxing.qr_login import (
    QRExpiredError,
    QRLoginError,
    is_qr_login_ok,
    poll_qr_login_once,
    prepare_qr_login,
    run_qr_login_and_save,
    wait_qr_login,
)
from Adapters.chaoxing.password_login import login_with_password, run_password_login_and_save

__all__ = [
    "SessionAuthError",
    "SessionError",
    "check_session",
    "load_session_from_cookies_file",
    "save_session_to_cookies_file",
    "Course",
    "course_module_url",
    "fetch_courses",
    "WorkItem",
    "fetch_pending_works",
    "ExamItem",
    "fetch_pending_exams",
    "MessageItem",
    "fetch_messages",
    "parse_message_rows",
    "CaptchaRequired",
    "CourseStudy",
    "SignRecord",
    "StudyTokens",
    "TaskPoint",
    "fetch_course_study",
    "fetch_sign_records",
    "fetch_study_tokens",
    "fetch_task_points",
    "parse_examnotes_datetime",
    "parse_remaining_to_deadline",
    "parse_work_deadline_text",
    "QRExpiredError",
    "QRLoginError",
    "is_qr_login_ok",
    "poll_qr_login_once",
    "prepare_qr_login",
    "run_qr_login_and_save",
    "wait_qr_login",
    "login_with_password",
    "run_password_login_and_save",
]