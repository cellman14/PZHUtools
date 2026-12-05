"""账号来源 provider 公共骨架：凭据状态、登录入口与登出入口。"""
from __future__ import annotations

from Accounts.models.Credential import (
    SLOTS,
    SOURCE_LABELS,
    CredentialSlot,
    CredentialState,
)
from Accounts.models.Account import Account
from Accounts.storage.Vault import Vault
from Core.exceptions import ConfigError


class AccountProvider:
    """每个外源一个 provider：单账号、按槽位读写凭据。

    子类实现 ``login_slot`` 并覆盖 ``start``/``poll``/``logout``；
    ``start``/``poll`` 返回可直接并入 HTTP 响应的字典（含 ``ok`` 字段），
    失败一律抛 Core 异常，由路由层决定状态码。
    """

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
        """释放交互式登录会话；应用退出时由 Manager 调用。"""
