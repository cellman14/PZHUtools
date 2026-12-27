"""数据源 API 门面：工具经 ``ctx.data`` 读取学习通/教务/智行数据。

门面只读、不登录、不落凭据；登录动作在 Accounts，原始接口在 Adapters。
"""
from __future__ import annotations

from Capabilities.Accounts.storage.Vault import Vault
from Capabilities.Data.academic import AcademicSource
from Capabilities.Data.wecom import WecomSource
from Capabilities.Data.xuexitong import XuexitongSource


class DataSources:
    """三个数据源门面的装配容器（注入工具上下文 ctx.data）。"""

    def __init__(self, vault: Vault | None = None, accounts=None) -> None:
        self._vault = vault if vault is not None else Vault()
        self.xuexitong = XuexitongSource(self._vault, accounts=accounts)
        self.academic = AcademicSource(self._vault, accounts=accounts)
        self.wecom = WecomSource(self._vault, accounts=accounts)

    def statuses(self) -> list[dict]:
        return [
            source.status()
            for source in (self.xuexitong, self.academic, self.wecom)
        ]


__all__ = ["DataSources", "XuexitongSource", "AcademicSource", "WecomSource"]
