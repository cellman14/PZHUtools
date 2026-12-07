"""跨层共享内核：配置、路径、日志、时钟、原子写、SQLite 与异常。

依赖方向：``Kernel`` 不 import 任何上层（``Adapters``/``Capabilities``/``Runtime``/
``Plugin``），也不认识任何渠道名。上层只能依赖本包的公开面：

- ``Config`` —— 环境变量与生命周期常量（``from Kernel import Config``）
- ``Paths``  —— 运行数据路径解析与 ``safe_join``（``from Kernel import Paths``）
- ``Log``    —— 结构化日志（``from Kernel.Log import get_logger``）
- ``Clock``  —— 唯一时间来源（``from Kernel.Clock import now_ms``）
- ``Sqlite`` / ``Schema`` —— 连接、事务、迁移与备份；表结构登记
- ``AtomicWrite`` / ``Json`` —— 落盘纪律
- ``exceptions`` —— 跨层统一异常

``Sqlite`` 与 ``Schema`` 不在本文件导入：它们自身要 ``from Kernel import ...``，
在此处再反向导入会让包的初始化与子模块互相等待。用 ``from Kernel import Sqlite``
按子模块取，效果一样。
"""
from __future__ import annotations

from Kernel import Config, Paths

__all__ = ["Config", "Paths"]
