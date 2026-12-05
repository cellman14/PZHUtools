"""账号模块统一入口：插件与路由只依赖 Manager，不直接持有 Vault 路径。

依赖方向：Manager → providers/storage/session → Core 与 Library；
本模块不 import Data/Plugin。
"""
from __future__ import annotations

import threading
from typing import Callable

from Accounts.models.Credential import SOURCE_LABELS, CredentialState, slot
from Accounts.providers import (
    AccountProvider,
    AcademicProvider,
    WecomProvider,
    XuexitongProvider,
)
from Accounts.storage.DpapiStore import DpapiStore
from Accounts.storage.Vault import Vault

LoginListener = Callable[[str, dict], None]


def login_completed(result: dict) -> bool:
    """start/poll 的返回值是否意味「登录态已写入」。

    扫码 start 只拿到 token/qr_png，poll 的 ``done`` 才是完成；
    密码登录与浏览器登录直接返回 ``{"ok": True}``。失败与
    过期/取消（``ok`` False）一律不算。
    """
    if not isinstance(result, dict) or not result.get("ok"):
        return False
    if "done" in result:
        return result.get("done") is True
    return "token" not in result and "qr_png" not in result


class AccountManager:
    def __init__(self, vault: Vault | None = None) -> None:
        self._vault = vault if vault is not None else Vault()
        self._providers: dict[str, AccountProvider] = {
            "xuexitong": XuexitongProvider(self._vault),
            "academic": AcademicProvider(self._vault),
            "wecom": WecomProvider(self._vault),
        }
        self._listeners: list[LoginListener] = []
        self._listeners_lock = threading.Lock()

    # ── 登录成功通知（插件订阅，避免跨插件依赖）──────────────────
    def add_login_listener(self, listener: LoginListener) -> None:
        with self._listeners_lock:
            if listener not in self._listeners:
                self._listeners.append(listener)

    def remove_login_listener(self, listener: LoginListener) -> None:
        with self._listeners_lock:
            try:
                self._listeners.remove(listener)
            except ValueError:
                pass

    def _notify_login(self, source: str, result: dict) -> None:
        with self._listeners_lock:
            listeners = list(self._listeners)
        for listener in listeners:
            try:
                listener(source, result)
            except Exception:  # noqa: BLE001 - 监听方故障不能回滚已完成的登录
                pass

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(self._providers)

    def provider(self, source: str) -> AccountProvider:
        try:
            return self._providers[source]
        except KeyError:
            raise KeyError(f"未知账号来源：{source}") from None

    def status(self) -> list[dict]:
        return [self._providers[source].status() for source in self._providers]

    def source_status(self, source: str) -> dict:
        return self.provider(source).status()

    def start(self, source: str, method: str, **params) -> dict:
        result = self.provider(source).start(method, **params)
        if login_completed(result):
            self._notify_login(source, result)
        return result

    def poll(self, source: str, token: str) -> dict:
        result = self.provider(source).poll(token)
        if login_completed(result):
            self._notify_login(source, result)
        return result

    def refresh(self, source: str) -> dict:
        """免扫码刷新登录态（当前仅 wecom 支持）；会话失效抛 AuthRequired。"""
        result = self.provider(source).refresh()
        if login_completed(result):
            self._notify_login(source, result)
        return result

    def logout(self, source: str) -> None:
        self.provider(source).logout()

    def credential_state(self, source: str, kind: str) -> CredentialState:
        return self._vault.state(slot(source, kind))

    def delete_credential(self, source: str, kind: str) -> None:
        """删除单个凭据（目前用于教务 DPAPI 账密），不影响登录 Cookie。"""
        self._vault.delete(slot(source, kind))

    def zx_login(self, argv: list[str] | None = None) -> int:
        """`python Main.py zx-login` 的桥接；默认保存到 vault 槽位。"""
        provider = self.provider("wecom")
        if not isinstance(provider, WecomProvider):
            raise RuntimeError("wecom provider 未装配")
        return provider.cli(argv)

    def close(self) -> None:
        for provider in self._providers.values():
            provider.close()

    def labels(self) -> dict[str, str]:
        return dict(SOURCE_LABELS)
