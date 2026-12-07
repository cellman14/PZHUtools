"""插件清单：每个插件在 ``manifest.py`` 里导出一个 ``MANIFEST``。

版本规则：``api_version`` 必须等于本程序的 ``PLUGIN_API_VERSION``；
不兼容改动递增该常量，旧插件会被加载器拒绝并显示为 failed。
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from Kernel.exceptions import PluginError

PLUGIN_API_VERSION = 1

_KEY_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,39}$")


@dataclass(frozen=True)
class PluginManifest:
    key: str
    name: str
    version: str
    api_version: int = PLUGIN_API_VERSION
    author: str = ""
    description: str = ""
    requires: tuple[str, ...] = field(default_factory=tuple)
    static_url_path: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.key, str) or not _KEY_PATTERN.match(self.key):
            raise PluginError(
                f"插件 key 非法：{self.key!r}（须为小写字母开头的 [a-z0-9_]，最长 40）"
            )
        if not str(self.name or "").strip():
            raise PluginError(f"插件 {self.key} 缺少 name")
        if not str(self.version or "").strip():
            raise PluginError(f"插件 {self.key} 缺少 version")
        if self.api_version != PLUGIN_API_VERSION:
            raise PluginError(
                f"插件 {self.key} 的 api_version={self.api_version} 与本程序 "
                f"{PLUGIN_API_VERSION} 不兼容，请更新插件"
            )
        if isinstance(self.requires, list):
            object.__setattr__(self, "requires", tuple(self.requires))
        if not isinstance(self.requires, tuple) or any(
            not isinstance(item, str) or not item for item in self.requires
        ):
            raise PluginError(f"插件 {self.key} 的 requires 必须是字符串元组")
        if self.static_url_path is not None:
            if not isinstance(self.static_url_path, str) or not self.static_url_path.startswith("/"):
                raise PluginError(
                    f"插件 {self.key} 的 static_url_path 必须以 / 开头"
                )
            object.__setattr__(self, "static_url_path", self.static_url_path.rstrip("/") or "/")
