"""能力层装配：把内部实现组合成 Runtime 递给工具的那两个对象。

P0.4 只有 ``accounts`` 与 ``data``；其余五个能力（http / storage / jobs /
notify / ui）随 P1.3 落地，装配点仍然在这里。

``build_capabilities`` 只接线，不做 IO：Vault 只建目录，Archive 只记路径，
数据库连接在真正查询时才打开。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from Capabilities.Accounts.Capability import Accounts
from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Accounts.storage.Vault import Vault
from Capabilities.Data import DataSources
from Capabilities.Data.Archive import Archive
from Capabilities.Data.Capability import Data
from Capabilities.Data.RefreshStore import RefreshStore
from Capabilities.Data.SnapshotStore import SnapshotStore
from Capabilities.Data.StudyService import StudyService
from Capabilities.Data.StudyStore import StudyStore


@dataclass(frozen=True)
class Capabilities:
    """一次装配产出的能力集合。"""

    accounts: Accounts
    data: Data
    study_store: StudyStore
    study_service: StudyService
    snapshot: SnapshotStore
    refresh_store: RefreshStore


def build_capabilities(
    manager: AccountManager,
    sources: DataSources | None = None,
    *,
    vault: Vault | None = None,
    db_path: str | Path | None = None,
) -> Capabilities:
    """按现有实现组装能力层。

    ``vault`` 必须与 ``manager`` 用的是同一个根目录，否则 ``accounts.status``
    会看错凭据；省略时两者都用默认 vault，一致。
    """
    shared_vault = vault if vault is not None else Vault()
    data_sources = (
        sources if sources is not None else DataSources(shared_vault, accounts=manager)
    )
    study_store = StudyStore(db_path)
    snapshot = SnapshotStore(db_path)
    data = Data(
        data_sources,
        Archive(db_path),
        snapshot=snapshot,
        study_store=study_store,
    )
    return Capabilities(
        accounts=Accounts(manager, shared_vault),
        data=data,
        study_store=study_store,
        study_service=StudyService(data, data_sources, study_store),
        snapshot=snapshot,
        refresh_store=RefreshStore(db_path),
    )


__all__ = ["Capabilities", "build_capabilities"]
