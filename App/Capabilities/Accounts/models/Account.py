"""本地单账号摘要：聚合某数据源的可用登录方式与凭据状态。"""
from __future__ import annotations

from dataclasses import dataclass, field

from Capabilities.Accounts.models.Credential import CredentialState


@dataclass(frozen=True)
class Account:
    source: str
    label: str
    methods: tuple[str, ...] = ()
    credentials: tuple[CredentialState, ...] = field(default_factory=tuple)
    logged_in: bool = False

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "label": self.label,
            "methods": list(self.methods),
            "logged_in": self.logged_in,
            "credentials": [state.to_dict() for state in self.credentials],
        }
