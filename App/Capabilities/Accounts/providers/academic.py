"""教务 provider：纯 HTTP 账密登录，成功后把会话 Cookie 写入 vault。"""
from __future__ import annotations

from Adapters.jwci.Src.Boot.JwciBoot import (
    JwciCaptchaRequired,
    JwciHttpLoginError,
    JwciLoginRejected,
    JwciRequestError,
    login_via_http,
    save_session_cookies,
)

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.providers.base import AccountProvider
from Capabilities.Accounts.storage.DpapiStore import DpapiStore
from Kernel.exceptions import AuthRequired, ConfigError, UpstreamError

_COOKIES = slot("academic", "cookies")
_PASSWORD = slot("academic", "password")


class AcademicProvider(AccountProvider):
    source = "academic"
    methods = ("http",)

    def __init__(self, vault) -> None:
        super().__init__(vault)
        self._dpapi = DpapiStore(vault)

    def login_slot(self):
        return _COOKIES

    def start(self, method: str, **params) -> dict:
        if method != "http":
            raise ConfigError(f"{self.label}不支持登录方式：{method}")
        return self._start_http(params)

    def _start_http(self, params: dict) -> dict:
        username = str(params.get("username") or "").strip()
        password = str(params.get("password") or "")
        if bool(username) != bool(password):
            raise ConfigError("账号和密码必须同时填写")
        if username and password:
            self._dpapi.save(_PASSWORD, username, password)
        else:
            try:
                username, password = self._dpapi.load(_PASSWORD)
            except ConfigError:
                raise ConfigError("尚未保存教务账密，请填写账号和密码") from None

        try:
            session = login_via_http(username, password)
        except JwciCaptchaRequired as exc:
            raise ConfigError(
                f"教务系统要求验证码，纯 HTTP 登录无法继续：{exc}。请稍后重试。"
            ) from exc
        except JwciLoginRejected as exc:
            raise AuthRequired(f"教务登录失败：{exc}") from exc
        except JwciRequestError as exc:
            raise UpstreamError(f"教务登录请求失败：{exc}") from exc

        try:
            count = save_session_cookies(session, self.vault.slot_path(_COOKIES))
        except JwciHttpLoginError as exc:
            raise UpstreamError(f"教务登录成功但 Cookie 保存失败：{exc}") from exc
        except OSError as exc:
            raise UpstreamError(f"教务登录成功但 Cookie 写入失败：{exc}") from exc
        finally:
            session.close()
        return {
            "ok": True,
            "done": True,
            "cookie_count": count,
            "message": "教务登录成功，Cookie 已保存，可以同步课表了。",
        }

    def refresh(self) -> dict:
        """用本机已保存的账密续期教务会话并覆盖 Cookie。

        没有保存账密或上游要求验证码时抛 ``ConfigError``，账密被拒抛
        ``AuthRequired``，网络与写盘失败抛 ``UpstreamError``。
        """
        return self.start("http")

    def logout(self) -> None:
        self.vault.delete(_COOKIES)
