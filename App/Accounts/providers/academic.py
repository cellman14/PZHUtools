"""教务 provider：Selenium 可见浏览器登录与 DPAPI 账密维护。

登录窗口由用户在浏览器里完成（验证码人工处理）；本 provider 只负责
打开窗口、尽力自动填表、轮询认证结果并把 Cookie 写入 vault。
所有交互式会话登记在 SessionRegistry（TTL JWCI_LOGIN_TTL，过期即关浏览器）。
"""
from __future__ import annotations

import secrets
import threading

from jwci.Src.Boot.JwciBoot import (
    JwciBrowserLoginError,
    is_authenticated_page,
    launch_login_browser,
    save_browser_cookies,
    submit_saved_credentials,
)

from Accounts.models.Credential import slot
from Accounts.providers.base import AccountProvider
from Accounts.session.SessionRegistry import SessionRegistry
from Accounts.storage.DpapiStore import DpapiStore
from Core.config.ServerConfig import JWCI_LOGIN_TTL
from Core.exceptions import ConfigError, UpstreamError

_COOKIES = slot("academic", "cookies")
_PASSWORD = slot("academic", "password")
_PROFILE = slot("academic", "profile")


def _close_driver(context: dict) -> None:
    driver = context.get("driver")
    if driver is not None:
        try:
            driver.quit()
        except Exception:  # noqa: BLE001 - 清理失败不阻塞请求路径
            pass


class AcademicProvider(AccountProvider):
    source = "academic"
    methods = ("browser",)

    def __init__(self, vault, *, login_ttl: float = JWCI_LOGIN_TTL) -> None:
        super().__init__(vault)
        self._dpapi = DpapiStore(vault)
        self._logins = SessionRegistry(login_ttl, closer=_close_driver)
        self._lock = threading.Lock()

    def login_slot(self):
        return _COOKIES

    def credentials_configured(self) -> bool:
        return self._dpapi.exists(_PASSWORD)

    def save_credentials(self, username: str, password: str) -> None:
        self._dpapi.save(_PASSWORD, username, password)

    def clear_credentials(self) -> None:
        self._dpapi.delete(_PASSWORD)

    def start(self, method: str, **params) -> dict:
        if method != "browser":
            raise ConfigError(f"{self.label}不支持登录方式：{method}")
        username = str(params.get("username") or "").strip()
        password = str(params.get("password") or "")
        if bool(username) != bool(password):
            raise ConfigError("账号和密码必须同时填写")
        auto_login = bool(username and password)
        if auto_login:
            self._dpapi.save(_PASSWORD, username, password)
        else:
            try:
                username, password = self._dpapi.load(_PASSWORD)
                auto_login = True
            except ConfigError:
                username = password = ""

        with self._lock:
            existing = self._logins.tokens()
            if existing:
                return {
                    "ok": True,
                    "token": existing[0],
                    "message": "教务登录窗口已打开，请在窗口中完成登录。",
                }
            try:
                driver = launch_login_browser(self.vault.slot_path(_PROFILE))
            except JwciBrowserLoginError as exc:
                raise ConfigError(str(exc)) from exc
            token = secrets.token_urlsafe(24)
            context = {"driver": driver, "completing": False}
            self._logins.put(token, context)

        warning = None
        if auto_login:
            try:
                submit_saved_credentials(driver, username, password)
            except JwciBrowserLoginError as exc:
                # 保留可见窗口：用户仍可手动登录，轮询会照常保存 Cookie。
                auto_login = False
                warning = str(exc)
            except Exception as exc:  # noqa: BLE001 - 驱动崩溃/窗口被关闭
                closed = self._logins.pop(token)
                if closed is not None:
                    _close_driver(closed)
                detail = str(exc).splitlines()[0] if str(exc).strip() else "无详细信息"
                raise UpstreamError(
                    f"教务登录窗口不可用（{type(exc).__name__}）: {detail}"
                ) from exc
        message = "教务登录窗口已打开，请在窗口中完成登录。"
        if warning:
            message = f"自动登录失败：{warning}。请在已打开的教务窗口中手动完成登录。"
        return {
            "ok": True,
            "token": token,
            "message": message,
            "auto_login": auto_login,
            "warning": warning,
        }

    def poll(self, token: str) -> dict:
        age = self._logins.age(token)
        if age is None:
            raise ConfigError("教务登录会话不存在或已结束")
        if age > self._logins.ttl:
            self._logins.close(token)
            return {"ok": False, "expired": True, "message": "教务登录等待已过期"}
        context = self._logins.get(token)
        if context is None:
            raise ConfigError("教务登录会话不存在或已结束")

        driver = context["driver"]
        try:
            url = driver.current_url
            title = driver.title
            html = driver.page_source
        except Exception as exc:  # noqa: BLE001 - 窗口被关闭或驱动崩溃
            closed = self._logins.pop(token)
            if closed is not None:
                _close_driver(closed)
            raise UpstreamError(f"读取登录窗口失败: {exc}") from exc

        if not is_authenticated_page(url, title, html):
            return {
                "ok": True,
                "done": False,
                "message": "请在教务登录窗口中输入账号和密码并完成登录。",
            }

        with self._lock:
            current = self._logins.get(token)
            if current is None:
                raise ConfigError("教务登录会话已结束")
            if current.get("completing"):
                return {
                    "ok": True,
                    "done": False,
                    "message": "正在保存教务登录状态。",
                }
            current["completing"] = True

        try:
            count = save_browser_cookies(driver, self.vault.slot_path(_COOKIES))
        except JwciBrowserLoginError as exc:
            with self._lock:
                current = self._logins.get(token)
                if current is not None:
                    current["completing"] = False
            raise UpstreamError(str(exc)) from exc
        with self._lock:
            closed = self._logins.pop(token)
        if closed is not None:
            _close_driver(closed)
        return {
            "ok": True,
            "done": True,
            "cookie_count": count,
            "message": "教务登录成功，Cookie 已保存，可以同步课表了。",
        }

    def logout(self) -> None:
        self._logins.close_all()
        self.vault.delete(_COOKIES)

    def close(self) -> None:
        self._logins.close_all()
