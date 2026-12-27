"""企业微信/智行 provider：看板二维码扫码登录（纯 HTTP）。"""
from __future__ import annotations

import base64
import secrets
import threading

from Adapters.zx.Src.Boot.ZxBoot import (
    ZxLoginError,
    ZxSessionExpired,
    complete_login,
    poll_qr_login_once,
    prepare_qr_login,
    refresh_login,
)

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.providers.base import AccountProvider
from Capabilities.Accounts.session.SessionRegistry import SessionRegistry
from Kernel.Config import ZX_LOGIN_TTL
from Kernel.exceptions import AuthRequired, ConfigError, UpstreamError

_TOKEN = slot("wecom", "token")
_COOKIES = slot("wecom", "cookies")

_COMPLETING_MESSAGE = "扫码成功，正在获取登录凭据…"


class WecomProvider(AccountProvider):
    source = "wecom"
    methods = ("qr",)

    def __init__(self, vault, *, qr_ttl: float = ZX_LOGIN_TTL) -> None:
        super().__init__(vault)
        self._qr = SessionRegistry(
            qr_ttl, closer=lambda context: context["session"].close()
        )

    def login_slot(self):
        return _TOKEN

    def start(self, method: str, **params) -> dict:
        if method != "qr":
            raise ConfigError(f"{self.label}不支持登录方式：{method}")
        return self._start_qr()

    def poll(self, token: str) -> dict:
        age = self._qr.age(token)
        if age is None:
            raise ConfigError("无效或已过期的扫码会话，请点击重新获取二维码")
        if age > self._qr.ttl:
            self._qr.close(token)
            raise ConfigError("扫码会话已过期，请重新获取二维码")
        context = self._qr.get(token)
        if context is None:
            raise ConfigError("无效或已过期的扫码会话，请点击重新获取二维码")

        lock = context["lock"]
        if not lock.acquire(blocking=False):
            return {"ok": True, "done": False, "message": _COMPLETING_MESSAGE}
        try:
            if context.get("completing"):
                return {"ok": True, "done": False, "message": _COMPLETING_MESSAGE}
            try:
                data = poll_qr_login_once(context)
            except ZxLoginError as exc:
                raise UpstreamError(str(exc)) from exc
            state = str(data.get("state") or "")
            if state == "success":
                context["auth_code"] = str(data.get("auth_code") or "")
                context["completing"] = True
            elif state in ("waiting", "scanned", "confirmed"):
                return {
                    "ok": True,
                    "done": False,
                    "message": str(data.get("message") or ""),
                }
            else:
                self._qr.close(token)
                return {
                    "ok": False,
                    "expired": True,
                    "message": str(
                        data.get("message") or "二维码已失效，请重新获取。"
                    ),
                }
        finally:
            lock.release()

        try:
            result = complete_login(
                context,
                cookies_path=self.vault.slot_path(_COOKIES),
                token_path=self.vault.slot_path(_TOKEN),
            )
        except (ZxLoginError, OSError) as exc:
            return {"ok": False, "expired": True, "message": str(exc)}
        finally:
            self._qr.close(token)
        return {
            "ok": True,
            "done": True,
            "token_saved": True,
            "cookie_count": int(result.get("cookie_count") or 0),
            "message": "智行校园登录成功，Token 已保存。",
        }

    def refresh(self) -> dict:
        """用 vault 中的登录 Cookie 经门户 SSO 免扫码换发 token。

        保存的 Cookie 缺失或已被上游拒绝时抛 ``AuthRequired``（需要重新扫码）；
        网络、Cookie 读取或写盘等上游故障抛 ``UpstreamError``。
        """
        try:
            result = refresh_login(
                cookies_path=self.vault.slot_path(_COOKIES),
                token_path=self.vault.slot_path(_TOKEN),
            )
        except ZxSessionExpired as exc:
            raise AuthRequired(str(exc)) from exc
        except ZxLoginError as exc:
            raise UpstreamError(str(exc)) from exc
        return {
            "ok": True,
            "token_saved": bool(result.get("token_saved")),
            "cookie_refreshed": bool(result.get("cookie_refreshed")),
            "message": "智行 Token 已免扫码刷新",
        }

    def logout(self) -> None:
        self._qr.close_all()
        self.vault.delete(_TOKEN)
        self.vault.delete(_COOKIES)

    def close(self) -> None:
        self._qr.close_all()

    def _start_qr(self) -> dict:
        try:
            context, png = prepare_qr_login()
        except ZxLoginError as exc:
            raise UpstreamError(str(exc)) from exc
        token = secrets.token_urlsafe(24)
        context["lock"] = threading.Lock()
        context["completing"] = False
        context["auth_code"] = ""
        self._qr.put(token, context)
        b64 = base64.b64encode(png).decode("ascii")
        return {
            "ok": True,
            "token": token,
            "qr_png": f"data:image/png;base64,{b64}",
        }
