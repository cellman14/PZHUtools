"""企业微信/智行 provider：扫码登录是终端 CLI 流程，本类桥接并报告凭据状态。"""
from __future__ import annotations

from Accounts.models.Credential import slot
from Accounts.providers.base import AccountProvider
from Core.exceptions import ConfigError

_TOKEN = slot("wecom", "token")
_COOKIES = slot("wecom", "cookies")


class WecomProvider(AccountProvider):
    source = "wecom"
    methods = ("qr",)

    def login_slot(self):
        return _TOKEN

    def start(self, method: str, **params) -> dict:
        raise ConfigError("企业微信扫码登录需在终端运行：python Main.py zx-login")

    def cli(self, argv: list[str] | None = None) -> int:
        from zx.Src.Boot.ZxBoot import cli as zx_cli

        return zx_cli(
            argv,
            default_cookies=self.vault.slot_path(_COOKIES),
            default_token=self.vault.slot_path(_TOKEN),
        )

    def logout(self) -> None:
        self.vault.delete(_TOKEN)
        self.vault.delete(_COOKIES)
