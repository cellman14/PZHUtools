"""数据源门面基类：只读、不登录、不落凭据。

门面经 Accounts 的 Vault 读取已保存的登录态，经 Adapters 的 Boot 表面读取数据；
依赖方向 Data → Accounts → Kernel 与 Data → Adapters，不依赖 Flask 或 Runtime。
"""
from __future__ import annotations

from Capabilities.Accounts.models.Credential import CredentialSlot
from Capabilities.Accounts.storage.Vault import Vault


class SourceFacade:
    """一个外部数据源的只读 API。

    子类声明 ``key/label/auth_kind/capabilities/login_slot``；
    ``status()`` 只报告能力与凭据是否就绪，不发起网络请求。
    """

    key: str = ""
    label: str = ""
    auth_kind: str = "cookies"  # cookies | token | none
    capabilities: tuple[str, ...] = ()
    login_slot: CredentialSlot | None = None

    def __init__(self, vault: Vault, *, accounts=None) -> None:
        if not self.key or not self.label:
            raise ValueError("数据源门面必须声明 key 与 label")
        if self.login_slot is not None and self.login_slot.source != self.key:
            raise ValueError(
                f"门面 {self.key} 的凭据槽位属于 {self.login_slot.source}"
            )
        self._vault = vault
        self._accounts = accounts

    def _mark_expired(self, reason: str = "") -> None:
        """把上游明确的登录失效回写到 Accounts（含跨进程持久化）。"""
        accounts = getattr(self, "_accounts", None)
        if accounts is None:
            return
        try:
            accounts.mark_expired(self.key, reason=reason)
        except Exception:  # noqa: BLE001 - 状态回写失败不改变原始业务错误
            return

    def _mark_active(self) -> None:
        """把最近一次请求成功回写到 Accounts，清除失效标记。"""
        accounts = getattr(self, "_accounts", None)
        if accounts is None:
            return
        try:
            accounts.mark_active(self.key)
        except Exception:  # noqa: BLE001 - 状态回写失败不改变原始业务结果
            return

    def ready(self) -> bool:
        """必需凭据是否已保存（只查文件，不验证有效性）。"""
        return self.login_slot is not None and self._vault.exists(self.login_slot)

    def status(self) -> dict:
        return {
            "key": self.key,
            "label": self.label,
            "auth_kind": self.auth_kind,
            "capabilities": list(self.capabilities),
            "ready": self.ready(),
        }
