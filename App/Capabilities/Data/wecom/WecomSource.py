from __future__ import annotations

from datetime import date

from Capabilities.Accounts.models.Credential import slot
from Capabilities.Accounts.storage.Vault import Vault
from Kernel.exceptions import AuthRequired
from Capabilities.Data.base import SourceFacade, raise_expired, raise_upstream
from Adapters.zx.Src.Boot.ZxBoot import (
    ZxAuthError,
    ZxScheduleError,
    clear_cache as zx_clear_cache,
    current_semester as zx_current_semester,
    fetch_month,
    fetch_teaching_weeks,
    term_overview as zx_term_overview,
    verify_token as zx_verify_token,
)

_TOKEN = slot("wecom", "token")


class WecomSource(SourceFacade):
    key = "wecom"
    label = "企业微信/智行"
    auth_kind = "token"
    capabilities = ("schedule", "semester")
    login_slot = _TOKEN

    def __init__(self, vault: Vault, *, accounts=None) -> None:
        super().__init__(vault, accounts=accounts)

    @property
    def token_path(self):
        return self._vault.slot_path(_TOKEN)

    def _require_token(self) -> None:
        if not self._vault.exists(_TOKEN):
            self._mark_active()
            raise AuthRequired(
                "智行校园未连接，请在连接管理页点击「扫码更新」用企业微信扫码；"
            )

    def _call(self, func, *args, **kwargs):
        try:
            result = func(*args, **kwargs)
        except ZxAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired(self.label, exc)
        except ZxScheduleError as exc:
            raise_upstream(self.label, exc)
        self._mark_active()
        return result

    # ── 查询 ──────────────────────────────────────────────────────
    def clear_cache(self) -> None:
        """清空进程内的智行实时缓存（refresh=true 时由刷新 worker 调用）。"""
        try:
            zx_clear_cache(self.token_path)
        except ZxAuthError as exc:
            self._mark_expired(type(exc).__name__)
            raise_expired(self.label, exc)
        except ZxScheduleError as exc:
            raise_upstream(self.label, exc)

    def verify_token(self) -> bool:
        """在线验证 token：可用 True；缺失/被拒 False；网络失败抛 UpstreamError。"""
        if not self._vault.exists(_TOKEN):
            return False
        try:
            valid = zx_verify_token(self.token_path)
        except ZxAuthError as exc:
            self._mark_expired(type(exc).__name__)
            return False
        except ZxScheduleError as exc:
            raise_upstream(self.label, exc)
        if valid:
            self._mark_active()
        else:
            self._mark_expired("verify_token")
        return valid

    def term_overview(self) -> dict:
        """整学期事件展开（含 semester / week1_monday / rows）。"""
        self._require_token()
        return self._call(zx_term_overview, self.token_path)

    def current_semester(self) -> dict | None:
        """今天所在学期；不在学期内返回 None。"""
        self._require_token()
        return self._call(zx_current_semester, self.token_path)

    def teaching_weeks(self, year: int) -> list[dict]:
        self._require_token()
        return self._call(fetch_teaching_weeks, self.token_path, int(year))

    def month_events(self, year: int, month: int) -> list[dict]:
        self._require_token()
        return self._call(fetch_month, self.token_path, int(year), int(month))
