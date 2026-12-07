"""清单解析：旧插件 ``manifest.py`` 与工具 ``tool.toml``。

旧插件（P1.4 前保留）：每个插件在 ``manifest.py`` 里导出 ``MANIFEST``，
``api_version`` 必须等于 ``PLUGIN_API_VERSION``。

工具（P0.5 起）：``tool.toml`` 由 ``ToolManifest`` 解析，``api`` 必须等于
``TOOL_API_VERSION``。``api = 1`` 内只允许新增，未知字段只记 warning 不拒绝，
保证旧宿主能加载使用新字段的新工具。
"""
from __future__ import annotations

import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from Kernel.exceptions import PluginError
from Kernel.Log import get_logger
from Runtime.Errors import ManifestError
from Runtime.Permissions import Permissions

PLUGIN_API_VERSION = 1
TOOL_API_VERSION = 1

_log = get_logger("runtime.manifest")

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


# ── 工具清单（P0.5） ──────────────────────────────────────────────

_TOOL_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")
_VERSION_PATTERN = re.compile(
    r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$"
)
_HOMEPAGE_PATTERN = re.compile(r"^https?://\S+$")

_TOOL_FIELDS = frozenset({
    "id", "name", "version", "api", "summary", "author", "license", "homepage",
})


def _where(source: str) -> str:
    return f"（{source}）" if source else ""


def _required_str(table: Mapping[str, object], key: str, *, source: str) -> str:
    if key not in table:
        raise ManifestError(f"[tool] 缺少必填字段 {key}{_where(source)}")
    value = table[key]
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"[tool].{key} 必须是非空字符串{_where(source)}")
    return value.strip()


def _optional_str(table: Mapping[str, object], key: str, *, source: str) -> str | None:
    value = table.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ManifestError(f"[tool].{key} 必须是非空字符串{_where(source)}")
    return value.strip()


def _required_api(table: Mapping[str, object], *, source: str) -> int:
    if "api" not in table:
        raise ManifestError(f"[tool] 缺少必填字段 api{_where(source)}")
    value = table["api"]
    if not isinstance(value, int) or isinstance(value, bool):
        raise ManifestError(f"[tool].api 必须是整数{_where(source)}")
    return value


def _warn_unknown(
    keys: object, allowed: frozenset[str], *, table: str, source: str
) -> None:
    for key in sorted(set(keys) - allowed):  # type: ignore[arg-type]
        _log.warning(
            "manifest_unknown_field",
            table=table,
            field=str(key),
            source=source,
        )


@dataclass(frozen=True)
class ToolManifest:
    """``tool.toml`` 的解析结果；构造即校验，非法字段抛 ``ManifestError``。"""

    id: str
    name: str
    version: str
    api: int
    summary: str
    author: str
    license: str | None = None
    homepage: str | None = None
    requires: Permissions = field(default_factory=Permissions)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not _TOOL_ID_PATTERN.match(self.id):
            raise ManifestError(
                f"工具 id 非法：{self.id!r}（须为 作者/工具名，小写字母或数字开头，"
                "允许数字与连字符）"
            )
        for name, value in (
            ("name", self.name),
            ("summary", self.summary),
            ("author", self.author),
        ):
            if not isinstance(value, str) or not value.strip():
                raise ManifestError(f"工具 {self.id} 缺少 {name}")
        if not isinstance(self.version, str) or not _VERSION_PATTERN.match(self.version):
            raise ManifestError(f"工具 {self.id} 的 version 不是语义化版本：{self.version!r}")
        if not isinstance(self.api, int) or isinstance(self.api, bool):
            raise ManifestError(f"工具 {self.id} 的 api 必须是整数")
        if self.api != TOOL_API_VERSION:
            raise ManifestError(
                f"工具 {self.id} 需要 api={self.api}，当前宿主只支持 "
                f"api={TOOL_API_VERSION}，请升级宿主或工具"
            )
        if self.license is not None and (
            not isinstance(self.license, str) or not self.license.strip()
        ):
            raise ManifestError(f"工具 {self.id} 的 license 必须是非空字符串")
        if self.homepage is not None:
            if not isinstance(self.homepage, str) or not _HOMEPAGE_PATTERN.match(
                self.homepage.strip()
            ):
                raise ManifestError(f"工具 {self.id} 的 homepage 必须是 http(s) 地址")
        if not isinstance(self.requires, Permissions):
            raise ManifestError(f"工具 {self.id} 的 requires 必须是 Permissions")

    @property
    def key(self) -> str:
        """清单 ID 的工具名部分；工具目录名必须与它一致。"""
        return self.id.split("/", 1)[1]

    @classmethod
    def from_dict(
        cls, data: Mapping[str, object], *, source: str = ""
    ) -> "ToolManifest":
        """从已解析的 TOML 字典构建清单；未知字段只记 warning。"""
        if not isinstance(data, Mapping):
            raise ManifestError(f"清单根节点必须是表{_where(source)}")
        tool = data.get("tool")
        if not isinstance(tool, Mapping):
            raise ManifestError(f"缺少 [tool] 表{_where(source)}")
        requires_raw = data.get("requires")
        if requires_raw is None:
            requires_raw = {}
        if not isinstance(requires_raw, Mapping):
            raise ManifestError(f"[requires] 必须是表{_where(source)}")
        _warn_unknown(data.keys(), frozenset({"tool", "requires"}), table="root", source=source)
        _warn_unknown(tool.keys(), _TOOL_FIELDS, table="tool", source=source)
        return cls(
            id=_required_str(tool, "id", source=source),
            name=_required_str(tool, "name", source=source),
            version=_required_str(tool, "version", source=source),
            api=_required_api(tool, source=source),
            summary=_required_str(tool, "summary", source=source),
            author=_required_str(tool, "author", source=source),
            license=_optional_str(tool, "license", source=source),
            homepage=_optional_str(tool, "homepage", source=source),
            requires=Permissions.from_dict(requires_raw, source=source),
        )


def load_tool_manifest(path: str | Path) -> ToolManifest:
    """读取 ``tool.toml`` 并校验；``path`` 可以是工具目录或清单文件。"""
    file = Path(path)
    if file.is_dir():
        file = file / "tool.toml"
    try:
        text = file.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise ManifestError(f"找不到工具清单：{file}") from exc
    except UnicodeDecodeError as exc:
        raise ManifestError(f"工具清单不是 UTF-8：{file}") from exc
    except OSError as exc:
        raise ManifestError(f"读取工具清单失败：{file}：{exc}") from exc
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ManifestError(f"工具清单 TOML 语法错误：{file}：{exc}") from exc
    return ToolManifest.from_dict(data, source=str(file))


__all__ = [
    "PLUGIN_API_VERSION",
    "PluginManifest",
    "TOOL_API_VERSION",
    "ToolManifest",
    "load_tool_manifest",
]
