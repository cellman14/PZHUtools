from __future__ import annotations

from Capabilities.Accounts.models.Credential import (
    SLOTS,
    SOURCE_LABELS,
    CredentialSlot,
    CredentialState,
)
from Capabilities.Accounts.models.Account import Account
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import ConfigError


class AccountProvider:

    source: str = ""
    methods: tuple[str, ...] = ()

    def __init__(self, vault: Vault) -> None:
        self.vault = vault

    @property
    def label(self) -> str:
        return SOURCE_LABELS.get(self.source, self.source)

    def login_slot(self) -> CredentialSlot:
        """判断「已登录」所依据的凭据槽位。"""
        raise NotImplementedError

    def credential_states(self) -> list[CredentialState]:
        return [self.vault.state(item) for item in SLOTS if item.source == self.source]

    def status(self) -> dict:
        account = Account(
            source=self.source,
            label=self.label,
            methods=self.methods,
            credentials=tuple(self.credential_states()),
            logged_in=self.vault.exists(self.login_slot()),
        )
        return account.to_dict()

    def start(self, method: str, **params) -> dict:
        raise ConfigError(f"{self.label}不支持登录方式：{method}")

    def poll(self, token: str) -> dict:
        raise ConfigError(f"{self.label}不支持登录轮询")

    def refresh(self) -> dict:
        raise ConfigError(f"{self.label}不支持免扫码刷新")

    def logout(self) -> None:
        self.vault.delete(self.login_slot())

    def close(self) -> None:
        pass
