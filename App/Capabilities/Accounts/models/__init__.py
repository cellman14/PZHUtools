"""账号值对象：凭据槽位、槽位状态与本地账号摘要。"""
from __future__ import annotations

from Capabilities.Accounts.models.Account import Account
from Capabilities.Accounts.models.Credential import (
    SLOTS,
    SOURCE_LABELS,
    CredentialSlot,
    CredentialState,
    slot,
)

__all__ = [
    "Account",
    "CredentialSlot",
    "CredentialState",
    "SLOTS",
    "SOURCE_LABELS",
    "slot",
]
