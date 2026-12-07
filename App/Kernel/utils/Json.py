"""JSON 文件读写：写入统一走原子替换，读取对坏档降级为调用方默认值。"""
from __future__ import annotations

import json
from pathlib import Path

from Kernel.utils.AtomicWrite import atomic_write_text


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data, *, indent: int = 2) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=indent))
