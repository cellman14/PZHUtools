"""登录态在线校验元数据：跨进程保存「已确认失效」的状态与时间。

文件只记来源、失效时间、错误类型与凭据保存时间，不读、不写、不打印
vault 中的 Cookie、token 或账密正文；坏档按空状态处理，写盘失败不阻断业务。
"""
from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any

from Kernel.Clock import now_iso
from Kernel.Json import read_json, write_json
from Kernel.Paths import data_dir

_FILENAME = "auth_state.json"
_REASON_MAX = 80
_STAMP_MAX = 120


class AuthStateStore:
    """``data/auth_state.json`` 的元数据读写口；只保存失效标记。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self._path = Path(path) if path is not None else data_dir() / _FILENAME
        self._lock = Lock()

    @property
    def path(self) -> Path:
        return self._path

    def _load(self) -> dict[str, Any]:
        data = read_json(self._path, default={})
        if not isinstance(data, dict):
            return {}
        expired = data.get("expired")
        return expired if isinstance(expired, dict) else {}

    def _save(self, records: dict[str, Any]) -> None:
        try:
            write_json(self._path, {"expired": records})
        except OSError:
            pass

    def get(self, source: str) -> dict[str, Any] | None:
        """返回该来源的失效元数据；未确认失效返回 ``None``。"""
        with self._lock:
            record = self._load().get(source)
            return dict(record) if isinstance(record, dict) else None

    def mark_expired(
        self, source: str, *, credential_stamp: str = "", reason: str = ""
    ) -> None:
        """记录上游明确拒绝了该来源的凭据；``reason`` 只放错误类型名。"""
        with self._lock:
            records = self._load()
            records[source] = {
                "at": now_iso(),
                "reason": str(reason)[:_REASON_MAX],
                "credential_stamp": str(credential_stamp)[:_STAMP_MAX],
            }
            self._save(records)

    def clear(self, source: str) -> None:
        """清除该来源的失效标记（登录、刷新成功或凭据已删除）。"""
        with self._lock:
            records = self._load()
            if source not in records:
                return
            records.pop(source, None)
            self._save(records)
