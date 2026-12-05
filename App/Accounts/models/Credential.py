"""凭据槽位：每数据源每类凭据恰好一个文件（或目录），文件名保持历史兼容。"""
from __future__ import annotations

from dataclasses import dataclass

KINDS = ("cookies", "token", "password", "profile")

SOURCE_LABELS = {
    "xuexitong": "学习通",
    "academic": "教务系统",
    "wecom": "企业微信/智行",
}


@dataclass(frozen=True)
class CredentialSlot:
    source: str
    kind: str
    filename: str

    def __post_init__(self) -> None:
        if not self.source or not self.filename:
            raise ValueError("凭据槽位必须包含 source 与 filename")
        if self.kind not in KINDS:
            raise ValueError(f"未知凭据类型：{self.kind!r}")
        if "/" in self.filename or "\\" in self.filename:
            raise ValueError(f"凭据文件名不能包含路径分隔符：{self.filename!r}")

    @property
    def is_dir(self) -> bool:
        return self.kind == "profile"


@dataclass(frozen=True)
class CredentialState:
    source: str
    kind: str
    present: bool
    saved_time: str = ""
    method: str = ""

    def to_dict(self) -> dict:
        return {
            "source": self.source,
            "kind": self.kind,
            "present": self.present,
            "saved_time": self.saved_time,
            "method": self.method,
        }


SLOTS = (
    CredentialSlot("xuexitong", "cookies", "chaoxing_cookies.json"),
    CredentialSlot("academic", "cookies", "jwci_cookies.json"),
    CredentialSlot("academic", "password", "jwci_credentials.bin"),
    CredentialSlot("academic", "profile", "jwci_browser_profile"),
    CredentialSlot("wecom", "token", "zx_token.json"),
    CredentialSlot("wecom", "cookies", "zx_cookies.json"),
)

_BY_KEY = {(item.source, item.kind): item for item in SLOTS}


def slot(source: str, kind: str) -> CredentialSlot:
    try:
        return _BY_KEY[(source, kind)]
    except KeyError as exc:
        raise ValueError(f"未定义的凭据槽位：{source}/{kind}") from exc
