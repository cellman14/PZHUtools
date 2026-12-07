"""DPAPI 凭据槽位：账密的加密保存、读取与删除。"""
from __future__ import annotations

from Capabilities.Accounts.models.Credential import CredentialSlot
from Capabilities.Accounts.storage import Dpapi
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import ConfigError


class DpapiStore:
    def __init__(self, vault: Vault) -> None:
        self._vault = vault

    def exists(self, slot: CredentialSlot) -> bool:
        return self._vault.exists(slot)

    def save(self, slot: CredentialSlot, username: str, password: str) -> None:
        username = str(username).strip()
        password = str(password)
        if not username or not password:
            raise ConfigError("账号和密码不能为空")
        payload = (username + "\n" + password).encode("utf-8")
        try:
            blob = Dpapi.protect(payload)
        except Dpapi.DpapiError as exc:
            raise ConfigError(str(exc)) from exc
        self._vault.write_bytes(slot, blob)

    def load(self, slot: CredentialSlot) -> tuple[str, str]:
        raw = self._vault.read_bytes(slot)
        if raw is None:
            raise ConfigError("尚未保存教务账号密码")
        try:
            username, password = Dpapi.unprotect(raw).decode("utf-8").split("\n", 1)
        except Dpapi.DpapiError as exc:
            raise ConfigError(str(exc)) from exc
        except (UnicodeDecodeError, ValueError) as exc:
            raise ConfigError("教务账号密码文件损坏") from exc
        if not username or not password:
            raise ConfigError("教务账号密码文件为空")
        return username, password

    def delete(self, slot: CredentialSlot) -> None:
        self._vault.delete(slot)
