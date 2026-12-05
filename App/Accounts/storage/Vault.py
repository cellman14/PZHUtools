"""凭据存储目录：槽位 → 文件路径，原子读写与删除。"""
from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from Accounts.models.Credential import CredentialSlot, CredentialState
from Core.config import Paths
from Core.utils.AtomicWrite import atomic_write_bytes
from Core.utils.Json import read_json, write_json

_DEFAULT_METHODS = {"password": "dpapi", "profile": "browser"}


class Vault:
    """vault 根目录的唯一读写入口；不解释业务，只保证文件纪律。"""

    def __init__(self, root: str | Path | None = None) -> None:
        self._root = Path(root) if root is not None else Paths.vault_dir()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def slot_path(self, slot: CredentialSlot) -> Path:
        return self._root / slot.filename

    def exists(self, slot: CredentialSlot) -> bool:
        path = self.slot_path(slot)
        return path.is_dir() if slot.is_dir else path.is_file()

    def read_payload(self, slot: CredentialSlot) -> dict | None:
        if slot.is_dir:
            return None
        payload = read_json(self.slot_path(slot))
        return payload if isinstance(payload, dict) else None

    def write_payload(self, slot: CredentialSlot, payload: dict) -> None:
        if slot.is_dir:
            raise ValueError(f"{slot.source}/{slot.kind} 是目录槽位，不能写 JSON")
        write_json(self.slot_path(slot), payload)

    def read_bytes(self, slot: CredentialSlot) -> bytes | None:
        try:
            return self.slot_path(slot).read_bytes()
        except OSError:
            return None

    def write_bytes(self, slot: CredentialSlot, data: bytes) -> None:
        if slot.is_dir:
            raise ValueError(f"{slot.source}/{slot.kind} 是目录槽位，不能写字节")
        atomic_write_bytes(self.slot_path(slot), data)

    def delete(self, slot: CredentialSlot) -> None:
        path = self.slot_path(slot)
        if slot.is_dir:
            shutil.rmtree(path, ignore_errors=True)
            return
        try:
            path.unlink()
        except FileNotFoundError:
            return

    def saved_time(self, slot: CredentialSlot) -> str:
        payload = self.read_payload(slot)
        if payload:
            stamp = payload.get("saved_time")
            if stamp:
                return str(stamp)
        path = self.slot_path(slot)
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return ""
        return datetime.fromtimestamp(mtime).astimezone().isoformat(timespec="seconds")

    def method(self, slot: CredentialSlot) -> str:
        payload = self.read_payload(slot)
        if payload:
            method = payload.get("source") or payload.get("method")
            if method:
                return str(method)
        return _DEFAULT_METHODS.get(slot.kind, "")

    def state(self, slot: CredentialSlot) -> CredentialState:
        present = self.exists(slot)
        return CredentialState(
            source=slot.source,
            kind=slot.kind,
            present=present,
            saved_time=self.saved_time(slot) if present else "",
            method=self.method(slot) if present else "",
        )
