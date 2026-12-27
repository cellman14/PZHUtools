"""教务系统门面：按学期读取理论与实验课表、学生考试安排与课程成绩。

只读；课表缓存不在这里（归 Data 能力的快照层）。登录态来自 vault 的 Cookie 文件；
Cookie 过期时请 Accounts 用本机已保存的账密续期一次，凭据读写不经过本模块。
学期为空抛 ``ConfigError``，登录失效抛 ``AuthRequired``，读取失败抛 ``UpstreamError``。
"""
from __future__ import annotations

from dataclasses import asdict
from typing import Callable, TypeVar

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import AuthRequired, ConfigError
from Capabilities.Data.base import SourceFacade, raise_expired, raise_upstream
from Adapters.jwci.Src.Boot.JwciBoot import (
    JwciAuthError,
    JwciClient,
    JwciError,
    load_session_from_cookie_json,
)

_COOKIES = slot("academic", "cookies")
_T = TypeVar("_T")


class AcademicSource(SourceFacade):
    key = "academic"
    label = "教务系统"
    auth_kind = "cookies"
    capabilities = ("schedule", "exams", "grades")
    login_slot = _COOKIES

    def __init__(self, vault: Vault, *, accounts=None) -> None:
        super().__init__(vault, accounts=accounts)

    def check(self) -> None:
        """在线校验教务会话；过期抛 ``AuthExpired``，网络故障抛 ``UpstreamError``。"""
        try:
            session = load_session_from_cookie_json(self._vault.slot_path(_COOKIES))
            JwciClient(session).check_session()
        except JwciAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired("教务系统", exc)
        except JwciError as exc:
            raise_upstream("教务系统", exc)
        self._mark_active()

    def _renew(self) -> bool:
        """请 Accounts 用已保存账密续期；没有账密或续期失败时返回 ``False``。"""
        if self._accounts is None:
            return False
        try:
            self._accounts.refresh("academic")
        except Exception:  # noqa: BLE001 - 续期失败仍按原来的过期错误返回
            return False
        return self._vault.exists(_COOKIES)

    def _client_call(self, fn: Callable[[JwciClient], _T]) -> _T:
        """用保存的会话读教务；Cookie 过期时自动续期一次再重试。"""
        for attempt in (1, 2):
            try:
                session = load_session_from_cookie_json(self._vault.slot_path(_COOKIES))
                return fn(JwciClient(session))
            except JwciAuthError as exc:
                self._mark_expired(type(exc).__name__)
                if attempt == 1 and self._renew():
                    self._mark_active()
                    continue
                raise_expired("教务系统", exc)
            except JwciError as exc:
                raise_upstream("教务系统", exc)
            except Exception as exc:  # noqa: BLE001 - 解析等未归类失败按上游异常处理
                raise_upstream("教务系统", exc)
        self._mark_expired("JwciAuthError")
        raise_expired("教务系统", JwciAuthError("教务会话已过期"))

    def fetch_schedule(self, semester: str) -> dict:
        """返回 ``{"semester", "theory": [...], "experimental": [...]}``（原始行）。"""
        semester = str(semester or "").strip()
        if not semester:
            raise ConfigError("请先指定教务学期（形如 2025-2026-1）")
        if not self._vault.exists(_COOKIES):
            self._mark_active()
            raise AuthRequired("教务系统尚未登录，请先在连接管理页完成教务登录")
        theory, experimental = self._client_call(lambda client: (
            client.fetch_theory_schedule(semester) or [],
            client.fetch_experimental_schedule(semester) or [],
        ))
        return {
            "semester": semester,
            "theory": [asdict(row) for row in theory],
            "experimental": [asdict(row) for row in experimental],
        }

    def fetch_exams(self, semester: str) -> dict:
        """返回 ``{"semester", "exams": [...]}``（原始行）；学期为空抛 ``ConfigError``。"""
        semester = str(semester or "").strip()
        if not semester:
            raise ConfigError("请先指定教务学期（形如 2025-2026-1）")
        if not self._vault.exists(_COOKIES):
            self._mark_active()
            raise AuthRequired("教务系统尚未登录，请先在连接管理页完成教务登录")
        rows = self._client_call(lambda client: client.fetch_exam_schedule(semester))
        return {"semester": semester, "exams": [asdict(row) for row in rows]}

    def fetch_grades(self) -> dict:
        """返回 ``{"grades": [...]}``（原始行，全部学期）；未登录抛 ``AuthRequired``。"""
        if not self._vault.exists(_COOKIES):
            self._mark_active()
            raise AuthRequired("教务系统尚未登录，请先在连接管理页完成教务登录")
        rows = self._client_call(lambda client: client.fetch_grades(""))
        return {"grades": [asdict(row) for row in rows]}
