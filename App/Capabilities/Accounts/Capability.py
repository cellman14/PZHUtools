"""Accounts 能力：工具能看到的全部账号信息就是「登录状态」。

对外只有两个方法（``status`` / ``providers``），内部仍是现有的
``AccountManager``：登录动作永远由用户在设置页完成，能力层不发起登录、
不返回 Cookie、token 或用户名。

对外 provider 用上游产品名（``chaoxing`` / ``jwci`` / ``zx``），内部沿用历史
source 名（``xuexitong`` / ``academic`` / ``wecom``）。两套名字的映射只在这里，
换名不会牵动 vault 槽位文件名与旧面板路由。
"""
from __future__ import annotations

from typing import Literal

from Models import ProviderInfo

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Accounts.storage.Vault import Vault

#: 对外 provider → 内部 source。顺序即 ``providers()`` 的返回顺序。
PROVIDER_SOURCES: dict[str, str] = {
    "chaoxing": "xuexitong",
    "jwci": "academic",
    "zx": "wecom",
}

AccountStatus = Literal["logged_in", "expired", "missing"]

_LOGIN: AccountStatus = "logged_in"
_EXPIRED: AccountStatus = "expired"
_MISSING: AccountStatus = "missing"


def _credential_usable(payload: dict | None, kind: str) -> bool:
    """凭据文件存在时，内容是否还能用（纯本地判断，不联网）。

    ``expired`` 在本地凭据文件为空，或上游在线校验/请求已明确拒绝当前凭据时
    返回；失效标记跨进程持久化，由宿主后台巡检与数据源请求回写，成功登录后清除。
    """
    if kind == "cookies":
        cookies = (payload or {}).get("cookies")
        return isinstance(cookies, dict) and bool(cookies)
    if kind == "token":
        return bool(str((payload or {}).get("access_token") or "").strip())
    # password 是 DPAPI 密文，读不出 JSON；文件在即视为可用。
    return True


class Accounts:
    """``ctx.accounts`` 的实现：只读登录状态。"""

    def __init__(self, manager: AccountManager, vault: Vault | None = None) -> None:
        self._manager = manager
        self._vault = vault if vault is not None else Vault()

    def providers(self) -> list[ProviderInfo]:
        """已接入的登录来源，含展示名与凭据类型。"""
        return [
            ProviderInfo(
                id=provider_id,
                label=self._manager.provider(source).label,
                auth=self._manager.provider(source).login_slot().kind,
            )
            for provider_id, source in PROVIDER_SOURCES.items()
        ]

    def status(self, provider: str) -> AccountStatus:
        """``logged_in`` / ``expired`` / ``missing``；未知 provider 抛 ``ValueError``。

        先查本地凭据；若上游校验或后台刷新已确认该来源会话失效（含重启后），
        也报 ``expired``。
        """
        source = self._source(provider)
        slot = self._manager.provider(source).login_slot()
        if not self._vault.exists(slot):
            return _MISSING
        if self._manager.is_expired(source):
            return _EXPIRED
        return _LOGIN if _credential_usable(self._vault.read_payload(slot), slot.kind) else _EXPIRED

    def _source(self, provider: str) -> str:
        try:
            return PROVIDER_SOURCES[provider]
        except KeyError:
            known = "、".join(PROVIDER_SOURCES)
            raise ValueError(f"未知 provider：{provider!r}（可选：{known}）") from None


__all__ = ["AccountStatus", "Accounts", "PROVIDER_SOURCES"]
