"""Visible browser login that exports only the JWCi session cookies."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .client import BASE_URL

LOGIN_URL = f"{BASE_URL}/jsxsd/framework/xsMain.jsp"
_LOGIN_MARKERS = ("userAccount", "btn-login")
_AUTHENTICATED_MARKERS = (
    "NEW_XSD_PYGL_WDKB_XQLLKB",
    "学期理论课表",
    "实验课表查询",
)


class JwciBrowserLoginError(RuntimeError):
    """The dedicated JWCi login browser could not be started or inspected."""


def launch_login_browser(profile_dir: str | Path):
    """Open a visible, dedicated browser profile on the JWCi login page."""
    try:
        from selenium import webdriver
        from selenium.common.exceptions import WebDriverException
    except ImportError as exc:
        raise JwciBrowserLoginError(
            "缺少 Selenium，请执行 pip install -r requirements.txt"
        ) from exc

    profile = Path(profile_dir).resolve()
    profile.mkdir(parents=True, exist_ok=True)

    errors: list[str] = []
    for browser_name, options_factory, driver_factory in (
        ("Edge", webdriver.EdgeOptions, webdriver.Edge),
        ("Chrome", webdriver.ChromeOptions, webdriver.Chrome),
    ):
        browser_profile = profile / browser_name.lower()
        browser_profile.mkdir(parents=True, exist_ok=True)
        options = options_factory()
        options.add_argument(f"--user-data-dir={browser_profile}")
        options.add_argument("--no-first-run")
        options.add_argument("--no-default-browser-check")
        options.add_argument("--disable-popup-blocking")
        driver = None
        try:
            driver = driver_factory(options=options)
            driver.set_page_load_timeout(30)
            driver.get(LOGIN_URL)
            return driver
        except WebDriverException as exc:
            errors.append(f"{browser_name}: {exc.msg or exc}")
            if driver is not None:
                try:
                    driver.quit()
                except Exception:
                    pass
    raise JwciBrowserLoginError("无法启动教务登录浏览器；" + "；".join(errors))


def is_authenticated_page(url: str, title: str, html: str) -> bool:
    """Return whether the visible page is the authenticated JWCi main page."""
    if all(marker in html for marker in _LOGIN_MARKERS):
        return False
    if title.strip() == "登录":
        return False
    return any(marker in html for marker in _AUTHENTICATED_MARKERS)


_FILL_SCRIPT = """
var account = document.getElementById('userAccount');
var secret = document.getElementById('userPassword');
if (!account || !secret) { throw new Error('login inputs missing'); }
account.value = arguments[0];
secret.value = arguments[1];
account.dispatchEvent(new Event('input', {bubbles: true}));
secret.dispatchEvent(new Event('input', {bubbles: true}));
return true;
"""

_SUBMIT_SCRIPT = """
if (typeof submitForm1 === 'function') { submitForm1(); return 'submitForm1'; }
var button = document.getElementById('btn-login');
if (!button) { throw new Error('btn-login missing'); }
button.click();
return 'click';
"""


def _describe_driver_error(exc: BaseException) -> str:
    """Return ``TypeName: first line of message`` without driver stack traces."""
    message = getattr(exc, "msg", None) or str(exc)
    first_line = str(message).strip().splitlines()[0].strip() if str(message).strip() else ""
    if first_line.startswith("Message:"):
        first_line = first_line[len("Message:"):].strip()
    if not first_line or first_line.lower().startswith("stacktrace"):
        first_line = "浏览器驱动未返回原因"
    return f"{type(exc).__name__}: {first_line}"


def _read_alert_text(driver: Any, timeout: float) -> str | None:
    """Accept a login-page alert if one appears and return its text."""
    try:
        from selenium.webdriver.support import expected_conditions as ec
        from selenium.webdriver.support.ui import WebDriverWait
    except ImportError:
        return None
    try:
        alert = WebDriverWait(driver, timeout).until(ec.alert_is_present())
    except Exception:
        return None
    try:
        text = str(alert.text or "").strip()
    except Exception:
        text = ""
    try:
        alert.accept()
    except Exception:
        pass
    return text or "登录页弹出了未说明内容的提示"


def submit_saved_credentials(driver: Any, username: str, password: str) -> None:
    """Fill the JWCi login form and invoke the page's own login handler.

    Inputs are filled through the page script and submitted via ``submitForm1``
    (falling back to clicking ``#btn-login``). CAPTCHA/second-factor controls
    are not solved. On failure the driver is left open so the caller can keep
    the visible window for a manual login; the raised error names the Selenium
    exception type and its first message line only.
    """
    try:
        from selenium.common.exceptions import (
            TimeoutException,
            UnexpectedAlertPresentException,
            WebDriverException,
        )
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support import expected_conditions as ec
        from selenium.webdriver.support.ui import WebDriverWait
    except ImportError as exc:
        raise JwciBrowserLoginError(
            "缺少 Selenium，请执行 pip install -r requirements.txt"
        ) from exc

    prefix = "自动填写教务登录表单失败"
    try:
        wait = WebDriverWait(driver, 20)
        wait.until(ec.presence_of_element_located((By.ID, "userAccount")))
        wait.until(ec.presence_of_element_located((By.ID, "userPassword")))
    except TimeoutException as exc:
        raise JwciBrowserLoginError(
            f"{prefix}（{_describe_driver_error(exc)}）: 20 秒内未找到登录表单"
        ) from exc
    except WebDriverException as exc:
        raise JwciBrowserLoginError(f"{prefix}（{_describe_driver_error(exc)}）") from exc

    try:
        driver.execute_script(_FILL_SCRIPT, username, password)
    except UnexpectedAlertPresentException as exc:
        raise JwciBrowserLoginError(
            f"{prefix}（{_describe_driver_error(exc)}）: 登录页有未关闭的弹窗"
        ) from exc
    except WebDriverException:
        try:
            account = driver.find_element(By.ID, "userAccount")
            secret = driver.find_element(By.ID, "userPassword")
            account.clear()
            account.send_keys(username)
            secret.clear()
            secret.send_keys(password)
        except WebDriverException as exc:
            raise JwciBrowserLoginError(f"{prefix}（{_describe_driver_error(exc)}）") from exc

    try:
        driver.execute_script(_SUBMIT_SCRIPT)
    except UnexpectedAlertPresentException as exc:
        alert_text = getattr(exc, "alert_text", None) or _read_alert_text(driver, 1) or "内容已被浏览器关闭"
        raise JwciBrowserLoginError(
            f"{prefix}（{_describe_driver_error(exc)}）: 登录页提示“{alert_text}”"
        ) from exc
    except WebDriverException:
        try:
            button = wait.until(ec.element_to_be_clickable((By.ID, "btn-login")))
            button.click()
        except WebDriverException as exc:
            raise JwciBrowserLoginError(f"{prefix}（{_describe_driver_error(exc)}）") from exc

    alert_text = _read_alert_text(driver, 2)
    if alert_text is not None:
        raise JwciBrowserLoginError(f"{prefix}: 登录页提示“{alert_text}”")


def save_browser_cookies(driver: Any, path: str | Path) -> int:
    """Atomically save JWCi cookies from a caller-owned Selenium driver."""
    details = list(driver.get_cookies())
    cookies = {
        str(item["name"]): str(item["value"])
        for item in details
        if item.get("name") and item.get("value") is not None
    }
    if not cookies:
        raise JwciBrowserLoginError("浏览器没有返回可用的教务 Cookie")

    cookie_path = Path(path)
    cookie_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "cookies": cookies,
        "cookie_details": details,
        "saved_time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "source": "dedicated_browser_login",
    }
    temporary = cookie_path.with_suffix(cookie_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temporary.replace(cookie_path)
    return len(cookies)
