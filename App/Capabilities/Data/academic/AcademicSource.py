"""教务系统门面：按学期读取理论与实验课表。

只读；课表缓存不在这里（归 schedule 插件）。登录态来自 vault 的 Cookie 文件；
学期为空抛 ``ConfigError``，登录失效抛 ``AuthRequired``，读取失败抛 ``UpstreamError``。
"""
from __future__ import annotations

from dataclasses import asdict

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import AuthRequired, ConfigError
from Capabilities.Data.base import SourceFacade, raise_auth, raise_upstream
from Adapters.jwci.Src.Boot.JwciBoot import (
    JwciAuthError,
    JwciClient,
    JwciError,
    load_session_from_cookie_json,
)

_COOKIES = slot("academic", "cookies")


class AcademicSource(SourceFacade):
    key = "academic"
    label = "教务系统"
    auth_kind = "cookies"
    capabilities = ("schedule",)
    login_slot = _COOKIES

    def fetch_schedule(self, semester: str) -> dict:
        """返回 ``{"semester", "theory": [...], "experimental": [...]}``（原始行）。"""
        semester = str(semester or "").strip()
        if not semester:
            raise ConfigError("请先指定教务学期（形如 2025-2026-1）")
        if not self._vault.exists(_COOKIES):
            raise AuthRequired("教务系统尚未登录，请先在连接管理页完成教务登录")
        try:
            session = load_session_from_cookie_json(self._vault.slot_path(_COOKIES))
            client = JwciClient(session)
            theory = client.fetch_theory_schedule(semester) or []
            experimental = client.fetch_experimental_schedule(semester) or []
        except JwciAuthError as exc:
            raise_auth("教务系统", exc)
        except JwciError as exc:
            raise_upstream("教务系统", exc)
        except Exception as exc:  # noqa: BLE001 - 解析等未归类失败按上游异常处理
            raise_upstream("教务系统", exc)
        return {
            "semester": semester,
            "theory": [asdict(row) for row in theory],
            "experimental": [asdict(row) for row in experimental],
        }
