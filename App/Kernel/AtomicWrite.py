"""原子写盘：临时文件 + os.replace，带 Windows 瞬时占用重试。

为什么需要重试：Windows 上杀软/索引器常在新建 tmp 后短暂占用句柄，
os.replace 抛 PermissionError；批量写入（历史回填、分月存档）尤其明显。
临时名带 pid + 随机后缀：同进程多实例或并发写不会互相覆盖半成品。

本模块是全项目唯一的原子写实现（凭据、配置、消息存档、Feed、公告共用），
不要在各 store 里另写一份——三份实现里只有一份带重试，另外两份就成了隐性缺陷源。
"""
from __future__ import annotations

import os
import time
import uuid
from pathlib import Path


def atomic_replace(tmp: Path, path: Path, attempts: int = 5) -> None:
    """os.replace + 短重试。调用方负责创建 tmp 与清理失败残留。"""
    tmp = Path(tmp)
    path = Path(path)
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.05 * (attempt + 1))


def atomic_write_text(path, text: str, *, encoding: str = "utf-8", attempts: int = 5) -> None:
    """先写唯一命名的 tmp，再原子替换目标文件；失败清理 tmp 后抛出。"""
    atomic_write_bytes(path, text.encode(encoding), attempts=attempts)


def atomic_write_bytes(path, data: bytes, *, attempts: int = 5) -> None:
    """字节版原子写：DPAPI 密文等二进制文件使用。"""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
    try:
        tmp.write_bytes(data)
        atomic_replace(tmp, path, attempts=attempts)
    except OSError:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
