"""学习通 provider：扫码与账号密码登录，成功后写入 Cookie 槽位。"""
from __future__ import annotations

import base64
import secrets

from Adapters.chaoxing.Src.Boot.ChaoxingBoot import (
    SessionError,
    check_session,
    is_qr_login_ok,
    login_with_password,
    poll_qr_login_once,
    prepare_qr_login,
    save_session_to_cookies_file,
)

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.providers.base import AccountProvider
from Capabilities.Accounts.session.SessionRegistry import SessionRegistry
from Kernel.config.ServerConfig import QR_SESSION_TTL
from Kernel.exceptions import AuthRequired, ConfigError, UpstreamError

_COOKIES = slot("xuexitong", "cookies")


class XuexitongProvider(AccountProvider):
    source = "xuexitong"
    methods = ("qr", "password")

    def __init__(self, vault, *, qr_ttl: float = QR_SESSION_TTL) -> None:
        super().__init__(vault)
        self._qr = SessionRegistry(qr_ttl)

    def login_slot(self):
        return _COOKIES

    def start(self, method: str, **params) -> dict:
        if method == "qr":
            return self._start_qr()
        if method == "password":
            return self._login_password(params.get("username"), params.get("password"))
        raise ConfigError(f"{self.label}不支持登录方式：{method}")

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

        try:
            data = poll_qr_login_once(
                context["session"], context["uuid"], context["enc"]
            )
        except Exception as exc:  # noqa: BLE001 - 轮询接口的任何失败都按上游错误返回
            raise UpstreamError(str(exc)) from exc

        if is_qr_login_ok(data):
            try:
                check_session(context["session"])
            except SessionError as exc:
                raise UpstreamError(str(exc)) from exc
            try:
                save_session_to_cookies_file(
                    context["session"], self.vault.slot_path(_COOKIES)
                )
            except OSError as exc:
                raise ConfigError(str(exc)) from exc
            self._qr.pop(token)
            return {"ok": True, "done": True}

        mes = str(data.get("mes") or "")
        typ = str(data.get("type") or "")
        if "失效" in mes or typ == "2":
            self._qr.pop(token)
            return {"ok": False, "expired": True, "message": mes}
        if typ == "6" or "取消" in mes:
            self._qr.pop(token)
            return {"ok": False, "cancelled": True, "message": mes}
        return {"ok": True, "done": False, "message": mes}

    def logout(self) -> None:
        self._qr.close_all()
        self.vault.delete(_COOKIES)

    def close(self) -> None:
        self._qr.close_all()

    def _start_qr(self) -> dict:
        try:
            session, uuid, enc, png = prepare_qr_login()
        except SessionError as exc:
            raise UpstreamError(str(exc)) from exc
        token = secrets.token_urlsafe(24)
        self._qr.put(token, {"session": session, "uuid": uuid, "enc": enc})
        b64 = base64.b64encode(png).decode("ascii")
        return {
            "ok": True,
            "token": token,
            "qr_png": f"data:image/png;base64,{b64}",
        }

    def _login_password(self, username, password) -> dict:
        username = str(username or "").strip()
        password = str(password or "")
        if not username or not password:
            raise ConfigError("请填写账号与密码")
        try:
            session = login_with_password(username, password)
        except SessionError as exc:
            raise AuthRequired(str(exc)) from exc
        try:
            save_session_to_cookies_file(session, self.vault.slot_path(_COOKIES))
        except OSError as exc:
            raise ConfigError(str(exc)) from exc
        return {"ok": True, "error": None}
