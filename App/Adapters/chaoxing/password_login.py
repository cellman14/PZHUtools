"""
超星 Web 账号密码登录：POST passport2 ``fanyalogin``，用户名与密码经 AES-CBC 加密（与前端 / alist 一致）。

参考：``alist`` drivers/chaoxing ``EncryptByAES`` + ``Login``。
"""

from __future__ import annotations

import base64
from typing import Any

import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad

from .qr_login import PAGE_LOGIN
from .session import DEFAULT_UA, SessionError, check_session, save_session_to_cookies_file

URL_FANYALOGIN = "https://passport2.chaoxing.com/fanyalogin"
TRANSFER_KEY = "u2oh6Vu^HWe4_AES"


def _encrypt_for_transfer(plain: str) -> str:
    key = TRANSFER_KEY.encode("utf-8")
    if len(key) != 16:
        raise SessionError("内部错误：传输密钥长度异常")
    iv = key[: AES.block_size]
    cipher = AES.new(key, AES.MODE_CBC, iv)
    raw = pad(plain.encode("utf-8"), AES.block_size)
    return base64.b64encode(cipher.encrypt(raw)).decode("ascii")


def _truthy_status(v: Any) -> bool:
    return v is True or v == 1 or v == "1" or v == "true"


def login_with_password(uname: str, password: str) -> requests.Session:
    """
    使用手机号/账号与密码登录，返回已带 Cookie 的 Session。

    Raises:
        SessionError: 网络错误、接口非 JSON、账号密码错误或登录后课程接口校验失败。
    """
    uname = (uname or "").strip()
    if not uname or not password:
        raise SessionError("用户名与密码不能为空")

    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": DEFAULT_UA,
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "zh-CN,zh;q=0.9",
            "X-Requested-With": "XMLHttpRequest",
        }
    )
    r0 = session.get(PAGE_LOGIN, timeout=30)
    if r0.status_code != 200:
        raise SessionError(f"无法打开登录页 HTTP {r0.status_code}")

    data = {
        "fid": "-1",
        "uname": _encrypt_for_transfer(uname),
        "password": _encrypt_for_transfer(password),
        "refer": "",
        "t": "true",
        "forbidotherlogin": "0",
        "validate": "",
        "doubleFactorLogin": "0",
        "independentId": "0",
        "independentNameId": "0",
    }
    r = session.post(
        URL_FANYALOGIN,
        data=data,
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
        timeout=30,
    )
    if r.status_code != 200:
        raise SessionError(f"登录请求失败 HTTP {r.status_code}")
    try:
        j: dict[str, Any] = r.json()
    except Exception as e:
        raise SessionError(f"登录接口返回非 JSON: {e}") from e

    if not _truthy_status(j.get("status")):
        for k in ("msg2", "mes", "message", "msg"):
            m = j.get(k)
            if m:
                raise SessionError(str(m))
        raise SessionError(f"登录失败: {j!r}")

    try:
        check_session(session)
    except SessionError as e:
        raise SessionError(
            f"登录响应成功但课程接口校验未通过（可能需验证码或二次验证）: {e}"
        ) from e
    return session


def run_password_login_and_save(
    uname: str, password: str, path: str, *, silent: bool = False
) -> None:
    """登录并写入与 :func:`chaoxing.session.load_session_from_cookies_file` 兼容的 JSON。"""
    session = login_with_password(uname, password)
    save_session_to_cookies_file(session, path)
    if not silent:
        print(f"登录成功，已保存 Cookie 到: {path}")
