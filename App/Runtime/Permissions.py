"""能力声明：把 ``tool.toml`` 的 ``[requires]`` 解析成权限集合。

``accounts`` 不在清单里声明：它只返回登录状态，不接触凭据，宿主默认提供。
其余六个能力按需声明，空列表表示不要该能力。

取值约定（``api = 1``）：

- ``data``：``todo`` / ``message`` / ``schedule`` / ``course`` / ``exam`` / ``grade`` / ``news`` / ``calendar``
- ``http``：域名白名单，只写主机名，不带协议、端口与路径
- ``storage``：``kv`` / ``files``
- ``jobs`` / ``notify``：布尔值
- ``ui``：``page`` / ``card`` / ``settings`` / ``iframe``

未知字段只记 warning 不拒绝，保证 ``api = 1`` 内新增字段不会让旧宿主拒绝新工具。
"""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass

from Kernel.Log import get_logger
from Runtime.Errors import ManifestError

_log = get_logger("runtime.permissions")

#: 七个能力的名字；``accounts`` 隐式提供，其余按清单声明。
CAPABILITY_NAMES = ("accounts", "data", "http", "storage", "jobs", "notify", "ui")

DATA_TYPES = frozenset(
    {"todo", "message", "schedule", "course", "exam", "grade", "news", "calendar"}
)
STORAGE_KINDS = frozenset({"kv", "files"})
UI_KINDS = frozenset({"page", "card", "settings", "iframe"})

_REQUIRES_FIELDS = frozenset({"data", "http", "storage", "jobs", "notify", "ui"})
_LABEL_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _where(source: str) -> str:
    return f"（{source}）" if source else ""


def _string_list(
    table: Mapping[str, object],
    key: str,
    *,
    source: str,
    allowed: frozenset[str] | None = None,
) -> tuple[str, ...]:
    """读取字符串列表，校验取值并去重；缺失与 ``None`` 视为空。"""
    value = table.get(key)
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ManifestError(f"[requires].{key} 必须是字符串列表{_where(source)}")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ManifestError(f"[requires].{key} 的每一项都必须是非空字符串{_where(source)}")
        text = item.strip()
        if allowed is not None and text not in allowed:
            choices = "、".join(sorted(allowed))
            raise ManifestError(
                f"[requires].{key} 不支持 {text!r}（可选：{choices}）{_where(source)}"
            )
        if text not in result:
            result.append(text)
    return tuple(result)


def _boolean(table: Mapping[str, object], key: str, *, source: str) -> bool:
    value = table.get(key)
    if value is None:
        return False
    if not isinstance(value, bool):
        raise ManifestError(f"[requires].{key} 必须是布尔值{_where(source)}")
    return value


def _domain(value: str, *, source: str) -> str:
    """域名归一化：小写、去掉末尾点，拒绝协议、端口、路径与通配符。"""
    domain = value.strip().lower().rstrip(".")
    if not domain or any(ch in domain for ch in "/:@* \t\r\n"):
        raise ManifestError(f"[requires].http 的域名非法：{value!r}{_where(source)}")
    labels = domain.split(".")
    if not all(_LABEL_PATTERN.match(label) for label in labels):
        raise ManifestError(f"[requires].http 的域名非法：{value!r}{_where(source)}")
    return domain


def _domains(table: Mapping[str, object], *, source: str) -> tuple[str, ...]:
    value = table.get("http")
    if value is None:
        return ()
    if not isinstance(value, list):
        raise ManifestError(f"[requires].http 必须是字符串列表{_where(source)}")
    result: list[str] = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ManifestError(f"[requires].http 的每一项都必须是非空字符串{_where(source)}")
        domain = _domain(item, source=source)
        if domain not in result:
            result.append(domain)
    return tuple(result)


@dataclass(frozen=True)
class Permissions:
    """一份清单声明的能力集合；空集合表示不要该能力。"""

    data: tuple[str, ...] = ()
    http: tuple[str, ...] = ()
    storage: tuple[str, ...] = ()
    jobs: bool = False
    notify: bool = False
    ui: tuple[str, ...] = ()

    @classmethod
    def from_dict(cls, data: Mapping[str, object], *, source: str = "") -> "Permissions":
        """解析 ``[requires]`` 表；未知字段只记 warning。"""
        if not isinstance(data, Mapping):
            raise ManifestError(f"[requires] 必须是表{_where(source)}")
        for key in sorted(set(data) - _REQUIRES_FIELDS):
            _log.warning(
                "manifest_unknown_field",
                table="requires",
                field=str(key),
                source=source,
            )
        return cls(
            data=_string_list(data, "data", source=source, allowed=DATA_TYPES),
            http=_domains(data, source=source),
            storage=_string_list(data, "storage", source=source, allowed=STORAGE_KINDS),
            jobs=_boolean(data, "jobs", source=source),
            notify=_boolean(data, "notify", source=source),
            ui=_string_list(data, "ui", source=source, allowed=UI_KINDS),
        )

    def capabilities(self) -> frozenset[str]:
        """本清单需要的非隐式能力名（不含 ``accounts``）。"""
        names: set[str] = set()
        if self.data:
            names.add("data")
        if self.http:
            names.add("http")
        if self.storage:
            names.add("storage")
        if self.jobs:
            names.add("jobs")
        if self.notify:
            names.add("notify")
        if self.ui:
            names.add("ui")
        return frozenset(names)

    def as_dict(self) -> dict[str, object]:
        """给 ``/api/tools`` 与安装界面展示的普通字典。"""
        return {
            "data": list(self.data),
            "http": list(self.http),
            "storage": list(self.storage),
            "jobs": self.jobs,
            "notify": self.notify,
            "ui": list(self.ui),
        }


__all__ = [
    "CAPABILITY_NAMES",
    "DATA_TYPES",
    "Permissions",
    "STORAGE_KINDS",
    "UI_KINDS",
]
