"""账号模块统一入口：工具与路由只依赖 Manager，不直接持有 Vault 路径。

依赖方向：Manager → providers/storage/session → Kernel 与 Adapters；
本模块不 import Data/Runtime。
"""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any, Callable

from Capabilities.Accounts.models.Credential import SOURCE_LABELS, CredentialState, slot
from Capabilities.Accounts.providers import (
    AccountProvider,
    AcademicProvider,
    WecomProvider,
    XuexitongProvider,
)
from Capabilities.Accounts.storage.AuthState import AuthStateStore
from Capabilities.Accounts.storage.DpapiStore import DpapiStore
from Capabilities.Accounts.storage.Vault import Vault
from Kernel import Paths
from Kernel.exceptions import AuthRequired

LoginListener = Callable[[str, dict], None]


def _default_state_path(vault: Vault) -> Path:
    """元数据默认落在运行数据目录；临时 vault 测试则落在其同级，避免污染真实数据。"""
    if os.environ.get("PZHUTOOLS_DATA_DIR") or vault.root == Paths.vault_dir():
        return Paths.data_dir() / "auth_state.json"
    return vault.root.parent / "auth_state.json"


def login_completed(result: dict) -> bool:
    """start/poll 的返回值是否意味「登录态已写入」。

    扫码 start 只拿到 token/qr_png，poll 的 ``done`` 才是完成；
    密码登录直接返回 ``{"ok": True}``。失败与
    过期/取消（``ok`` False）一律不算。
    """
    if not isinstance(result, dict) or not result.get("ok"):
        return False
    if "done" in result:
        return result.get("done") is True
    return "token" not in result and "qr_png" not in result


class AccountManager:
    def __init__(
        self, vault: Vault | None = None, *, state_path: str | Path | None = None
    ) -> None:
        self._vault = vault if vault is not None else Vault()
        self._providers: dict[str, AccountProvider] = {
            "xuexitong": XuexitongProvider(self._vault),
            "academic": AcademicProvider(self._vault),
            "wecom": WecomProvider(self._vault),
        }
        self._listeners: list[LoginListener] = []
        self._listeners_lock = threading.Lock()
        self._state = AuthStateStore(
            state_path if state_path is not None else _default_state_path(self._vault)
        )
        self._state_lock = threading.Lock()
        self._expired: set[str] = self._load_expired()

    def _load_expired(self) -> set[str]:
        """载入上次进程确认的失效标记；凭据已被换掉时自动作废旧标记。"""
        out: set[str] = set()
        for source in self._providers:
            record = self._state.get(source)
            if not record:
                continue
            stamp = record.get("credential_stamp")
            current = self._vault.saved_time(self.provider(source).login_slot())
            if stamp and current and stamp != current:
                self._state.clear(source)
                continue
            out.add(source)
        return out

    # ── 登录成功通知（刷新 worker 订阅）────────────────────────────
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

    def is_expired(self, source: str) -> bool:
        """该来源是否被上游判定为登录失效（跨进程持久化，成功登录后清除）。"""
        self.provider(source)
        with self._state_lock:
            return source in self._expired

    def expiry_info(self, source: str) -> dict[str, Any] | None:
        """失效元数据（时间、错误类型）；未确认失效返回 ``None``。"""
        self.provider(source)
        if not self.is_expired(source):
            return None
        return self._state.get(source)

    def mark_expired(self, source: str, *, reason: str = "") -> None:
        """记录上游已拒绝当前登录态；``reason`` 只放错误类型名，不记凭据正文。"""
        provider = self.provider(source)
        slot = provider.login_slot()
        if not self._vault.exists(slot):
            self.mark_active(source)
            return
        with self._state_lock:
            self._expired.add(source)
        self._state.mark_expired(
            source,
            credential_stamp=self._vault.saved_time(slot),
            reason=reason,
        )

    def mark_active(self, source: str) -> None:
        """记录该来源最近一次登录或请求成功，清除失效标记。"""
        self.provider(source)
        with self._state_lock:
            self._expired.discard(source)
        self._state.clear(source)

    def start(self, source: str, method: str, **params) -> dict:
        result = self.provider(source).start(method, **params)
        if login_completed(result):
            self.mark_active(source)
            self._notify_login(source, result)
        return result

    def poll(self, source: str, token: str) -> dict:
        result = self.provider(source).poll(token)
        if login_completed(result):
            self.mark_active(source)
            self._notify_login(source, result)
        return result

    def refresh(self, source: str) -> dict:
        """免扫码刷新登录态（当前仅 wecom 支持）；会话失效抛 AuthRequired。"""
        provider = self.provider(source)
        try:
            result = provider.refresh()
        except AuthRequired as exc:
            self.mark_expired(source, reason=type(exc).__name__)
            raise
        if login_completed(result):
            self.mark_active(source)
            self._notify_login(source, result)
        return result

    def logout(self, source: str) -> None:
        self.provider(source).logout()
        self.mark_active(source)

    def credential_state(self, source: str, kind: str) -> CredentialState:
        return self._vault.state(slot(source, kind))

    def delete_credential(self, source: str, kind: str) -> None:
        """删除单个凭据（目前用于教务 DPAPI 账密），不影响登录 Cookie。"""
        self._vault.delete(slot(source, kind))

    def close(self) -> None:
        for provider in self._providers.values():
            provider.close()

    def labels(self) -> dict[str, str]:
        return dict(SOURCE_LABELS)
