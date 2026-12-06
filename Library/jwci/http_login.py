"""Pure-HTTP JWCi login for the Qiangzhi jsxsd form (no browser)."""

from __future__ import annotations

import base64
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, NoReturn

import requests

from .client import BASE_URL, JwciRequestError, is_authenticated_page

LOGIN_PAGE_PATH = "/jsxsd/framework/xsMain.jsp"
LOGIN_POST_PATH = "/jsxsd/xk/LoginToXk"

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "Chrome/120 Safari/537.36"
)
_SHOW_MSG = re.compile(r'id="showMsg"[^>]*>(.*?)</(?:font|span|div)>', re.S)


class JwciHttpLoginError(RuntimeError):
    """HTTP login cannot continue (rejected, captcha, or unexpected page)."""


class JwciLoginRejected(JwciHttpLoginError):
    """The server explicitly rejected the account or password."""


class JwciCaptchaRequired(JwciHttpLoginError):
    """The server demands a captcha; use the visible-browser login instead."""


def encode_field(value: str) -> str:
    """Equal to the page's ``encodeInp`` for ASCII input (standard Base64)."""
    return base64.b64encode(value.encode("utf-8")).decode("ascii")


def login_via_http(
    account: str,
    password: str,
    *,
    base_url: str = BASE_URL,
    timeout: float = 30,
    session: requests.Session | None = None,
) -> requests.Session:
    """Log in with account/password and return the authenticated session."""
    own_session = session is None
    client = session if session is not None else requests.Session()
    client.headers.update(
        {"User-Agent": _USER_AGENT, "Accept-Language": "zh-CN,zh;q=0.9"}
    )
    try:
        _check_captcha(_get(client, f"{base_url}{LOGIN_PAGE_PATH}", timeout).text)
        encoded = f"{encode_field(account)}%%%{encode_field(password)}"
        response = _post(
            client,
            f"{base_url}{LOGIN_POST_PATH}",
            timeout,
            {
                "userAccount": account,
                "userPassword": password,
                "loginMethod": "LoginToXk",
                "encoded": encoded,
            },
        )
        if is_authenticated_page(response.text):
            return client
        message = _extract_show_msg(response.text)
        if not message:
            confirm = _get(client, f"{base_url}{LOGIN_PAGE_PATH}", timeout)
            if is_authenticated_page(confirm.text):
                return client
            _check_captcha(confirm.text)
            message = _extract_show_msg(confirm.text) or "登录失败：教务系统未返回可识别结果"
        _raise_login_error(message)
    except BaseException:
        if own_session:
            client.close()
        raise


def save_session_cookies(
    session: requests.Session, path: str | Path, *, source: str = "http_login"
) -> int:
    """Atomically save session cookies in the vault JSON shape."""
    details = [
        {
            "name": cookie.name,
            "value": cookie.value,
            "domain": cookie.domain,
            "path": cookie.path,
        }
        for cookie in session.cookies
        if cookie.name and cookie.value is not None
    ]
    if not details:
        raise JwciHttpLoginError("登录会话没有可保存的 Cookie")
    cookies = {item["name"]: str(item["value"]) for item in details}

    cookie_path = Path(path)
    cookie_path.parent.mkdir(parents=True, exist_ok=True)
    payload: dict[str, Any] = {
        "cookies": cookies,
        "cookie_details": details,
        "saved_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": source,
    }
    temporary = cookie_path.with_suffix(cookie_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    temporary.replace(cookie_path)
    return len(cookies)


def _get(
    client: requests.Session, url: str, timeout: float
) -> requests.Response:
    try:
        response = client.get(url, timeout=timeout)
    except requests.RequestException as exc:
        raise JwciRequestError(f"network error reading {url}: {exc}") from exc
    if response.status_code >= 400:
        raise JwciRequestError(f"HTTP {response.status_code} from {url}")
    return response


def _post(
    client: requests.Session, url: str, timeout: float, data: dict[str, str]
) -> requests.Response:
    try:
        response = client.post(url, data=data, timeout=timeout)
    except requests.RequestException as exc:
        raise JwciRequestError(f"network error posting {url}: {exc}") from exc
    if response.status_code >= 400:
        raise JwciRequestError(f"HTTP {response.status_code} from {url}")
    return response


def _check_captcha(html: str) -> None:
    if 'name="RANDOMCODE"' in html or 'id="SafeCodeImg"' in html:
        raise JwciCaptchaRequired("教务登录页要求验证码")


def _extract_show_msg(html: str) -> str:
    match = _SHOW_MSG.search(html)
    return match.group(1).strip() if match else ""


def _raise_login_error(message: str) -> NoReturn:
    if "验证码" in message:
        raise JwciCaptchaRequired(message)
    raise JwciLoginRejected(message)


__all__ = [
    "JwciCaptchaRequired",
    "JwciHttpLoginError",
    "JwciLoginRejected",
    "LOGIN_PAGE_PATH",
    "LOGIN_POST_PATH",
    "encode_field",
    "login_via_http",
    "save_session_cookies",
]
