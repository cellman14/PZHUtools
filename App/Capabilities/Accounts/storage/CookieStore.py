"""Cookie 文件兼容层：统一 ``{"cookies": {name: value}}`` 形状。

历史文件（学习通、教务、智行）都用这一形状；本模块只负责读写与缺失判断，
不构造 requests.Session（那是 Data 门面/库的职责）。
"""
from __future__ import annotations

from datetime import datetime

from Capabilities.Accounts.models.Credential import SOURCE_LABELS, CredentialSlot
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import AuthRequired


class CookieStore:
    def __init__(self, vault: Vault) -> None:
        self._vault = vault

    def load(self, slot: CredentialSlot) -> dict[str, str]:
        payload = self._vault.read_payload(slot)
        cookies = (payload or {}).get("cookies")
        if not isinstance(cookies, dict):
            return {}
        return {
            str(name): str(value)
            for name, value in cookies.items()
            if name and value is not None
        }

    def require(self, slot: CredentialSlot) -> dict[str, str]:
        cookies = self.load(slot)
        if not cookies:
            label = SOURCE_LABELS.get(slot.source, slot.source)
            raise AuthRequired(
                f"{label}尚未登录或 Cookie 已失效，请先在连接管理页完成登录"
            )
        return cookies

    def save(
        self,
        slot: CredentialSlot,
        cookies: dict[str, str],
        *,
        method: str = "",
        extra: dict | None = None,
    ) -> None:
        clean = {
            str(name): str(value)
            for name, value in cookies.items()
            if name and value is not None
        }
        if not clean:
            raise ValueError("拒绝保存空 Cookie")
        payload = dict(extra or {})
        payload["cookies"] = clean
        payload["saved_time"] = datetime.now().astimezone().isoformat(timespec="seconds")
        if method:
            payload["source"] = method
        self._vault.write_payload(slot, payload)

    def delete(self, slot: CredentialSlot) -> None:
        self._vault.delete(slot)
