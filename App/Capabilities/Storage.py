"""``ctx.storage``：工具独占的键值与文件空间。

根目录由 ``Paths.tool_storage(tool_id)`` 给出，默认
``data/storage/<作者>/<工具名>/``。两个子空间：

- ``kv``：一个 JSON 字典，单值 64 KB、总量 1 MB；
- ``files``：``files/`` 下的普通文件，单文件 10 MB、总量 100 MB。

所有路径拼接走 ``Paths.safe_join``；并发写由实例锁串行化。宿主永远不会
把 ``vault/`` 或别的工具目录交给这里。
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from Capabilities.Errors import StorageLimitError
from Kernel.AtomicWrite import atomic_write_text
from Kernel import Paths

KV_VALUE_LIMIT = 64 * 1024
KV_TOTAL_LIMIT = 1024 * 1024
FILE_LIMIT = 10 * 1024 * 1024
FILES_TOTAL_LIMIT = 100 * 1024 * 1024


class _Kv:
    """``ctx.storage.kv``：三个方法，底层是 ``kv.json``。"""

    def __init__(self, root: Path, lock: threading.Lock) -> None:
        self._path = root / "kv.json"
        self._lock = lock

    def get(self, key: str, default=None):
        """读取一个键；不存在时返回 ``default``。"""
        self._require_key(key)
        with self._lock:
            data = self._load()
        return data.get(key, default)

    def set(self, key: str, value) -> None:
        """写入一个 JSON 值；单值与总量超限抛 ``StorageLimitError``。"""
        self._require_key(key)
        encoded = self._encode(value)
        with self._lock:
            data = self._load()
            candidate = {**data, key: value}
            total = sum(len(self._encode(item)) for item in candidate.values())
            if total > KV_TOTAL_LIMIT:
                raise StorageLimitError(
                    f"kv 总量超过 {KV_TOTAL_LIMIT // 1024} KB 上限"
                )
            atomic_write_text(self._path, json.dumps(candidate, ensure_ascii=False))
            self._ensure_root()
        _ = encoded

    def delete(self, key: str) -> None:
        """删除一个键；不存在时为空操作。"""
        self._require_key(key)
        with self._lock:
            data = self._load()
            if key not in data:
                return
            data.pop(key)
            atomic_write_text(self._path, json.dumps(data, ensure_ascii=False))

    # ── 内部 ─────────────────────────────────────────────────────
    def _load(self) -> dict:
        try:
            raw = self._path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {}
        try:
            data = json.loads(raw)
        except ValueError:
            return {}
        return data if isinstance(data, dict) else {}

    def _encode(self, value) -> str:
        try:
            encoded = json.dumps(value, ensure_ascii=False)
        except (TypeError, ValueError) as exc:
            raise StorageLimitError(f"kv 值不是可 JSON 序列化的数据：{exc}") from exc
        if len(encoded.encode("utf-8")) > KV_VALUE_LIMIT:
            raise StorageLimitError(
                f"kv 单值超过 {KV_VALUE_LIMIT // 1024} KB 上限"
            )
        return encoded

    @staticmethod
    def _require_key(key: str) -> None:
        if not isinstance(key, str) or not key or len(key) > 200:
            raise StorageLimitError("kv 键必须是 1–200 字符的字符串")

    def _ensure_root(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)


class _Files:
    """``ctx.storage.files``：三个方法，底层是 ``files/`` 目录。"""

    def __init__(self, root: Path, lock: threading.Lock) -> None:
        self._root = root / "files"
        self._lock = lock

    def read(self, name: str) -> bytes:
        """读取一个文件；不存在时抛 ``FileNotFoundError``。"""
        return self._path(name).read_bytes()

    def write(self, name: str, data: bytes) -> None:
        """写入一个文件；单文件或总量超限抛 ``StorageLimitError``。"""
        if not isinstance(data, (bytes, bytearray)):
            raise StorageLimitError("files.write 只接受 bytes")
        blob = bytes(data)
        if len(blob) > FILE_LIMIT:
            raise StorageLimitError(f"单文件超过 {FILE_LIMIT // (1024 * 1024)} MB 上限")
        target = self._path(name)
        with self._lock:
            existing = target.stat().st_size if target.exists() else 0
            total = sum(path.stat().st_size for path in self._iter_files()) - existing
            if total + len(blob) > FILES_TOTAL_LIMIT:
                raise StorageLimitError(
                    f"files 总量超过 {FILES_TOTAL_LIMIT // (1024 * 1024)} MB 上限"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(blob)

    def list(self) -> list[str]:
        """列出已存储的文件名，按字典序排序。"""
        with self._lock:
            return sorted(
                path.relative_to(self._root).as_posix()
                for path in self._iter_files()
            )

    # ── 内部 ─────────────────────────────────────────────────────
    def _path(self, name: str) -> Path:
        if not isinstance(name, str) or not name.strip():
            raise StorageLimitError("文件名必须是非空字符串")
        try:
            return Paths.safe_join(self._root, name)
        except ValueError as exc:
            raise StorageLimitError(f"非法文件名：{name!r}") from exc

    def _iter_files(self):
        if not self._root.is_dir():
            return []
        return [path for path in self._root.rglob("*") if path.is_file()]


class Storage:
    """``ctx.storage`` 的实现；一个工具一个实例。"""

    def __init__(self, tool_id: str, kinds: tuple[str, ...]) -> None:
        self._lock = threading.Lock()
        root = Paths.tool_storage(tool_id)
        root.mkdir(parents=True, exist_ok=True)
        self._kinds = frozenset(kinds)
        self._kv = _Kv(root, self._lock) if "kv" in self._kinds else None
        self._files = _Files(root, self._lock) if "files" in self._kinds else None

    @property
    def kv(self) -> _Kv:
        """键值空间；清单未声明 ``storage = ["kv"]`` 时不可用。"""
        if self._kv is None:
            raise StorageLimitError("未声明 storage = [\"kv\"]")
        return self._kv

    @property
    def files(self) -> _Files:
        """文件空间；清单未声明 ``storage = ["files"]`` 时不可用。"""
        if self._files is None:
            raise StorageLimitError("未声明 storage = [\"files\"]")
        return self._files


__all__ = [
    "FILE_LIMIT",
    "FILES_TOTAL_LIMIT",
    "KV_TOTAL_LIMIT",
    "KV_VALUE_LIMIT",
    "Storage",
]
