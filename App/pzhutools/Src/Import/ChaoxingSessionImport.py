"""chaoxing（学习通）导入封装：会话、登录与运行路径。

Import 层：Boot（WebServer）与入口脚本（RefreshCookies）经由本文件使用
chaoxing 库的会话/登录/路径能力，不直接 import 库内部模块；
唯一入站表面为 Library/chaoxing/Src/Boot/ChaoxingBoot.py。

待办/收件箱查询语义见同层 ChaoxingImport。
"""
from __future__ import annotations

from chaoxing.Src.Boot.ChaoxingBoot import (
    QRExpiredError,
    QRLoginError,
    SessionError,
    app_data_dir,
    check_session,
    fetch_messages,
    fetch_pending_exams,
    fetch_pending_works,
    is_qr_login_ok,
    load_session_from_cookies_file,
    login_with_password,
    parse_examnotes_datetime,
    parse_remaining_to_deadline,
    poll_qr_login_once,
    prepare_qr_login,
    run_qr_login_and_save,
    save_session_to_cookies_file,
    web_static_dir,
)

__all__ = [
    "QRExpiredError",
    "QRLoginError",
    "SessionError",
    "app_data_dir",
    "check_session",
    "fetch_messages",
    "fetch_pending_exams",
    "fetch_pending_works",
    "is_qr_login_ok",
    "load_session_from_cookies_file",
    "login_with_password",
    "parse_examnotes_datetime",
    "parse_remaining_to_deadline",
    "poll_qr_login_once",
    "prepare_qr_login",
    "run_qr_login_and_save",
    "save_session_to_cookies_file",
    "web_static_dir",
]