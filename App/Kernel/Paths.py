"""运行期路径解析：开发树、PyInstaller frozen 与 PZHUTOOLS_* 覆盖的唯一来源。

代码与数据分离：仓库内只放源码；登录态、缓存与归档由 vault_dir() 与
plugin_storage(key) 给出，均默认落在各自模块目录下并已被 .gitignore 排除。

环境变量：
- ``PZHUTOOLS_DATA_DIR``：运行数据总覆盖。凭据落 ``$DIR/vault/``，
  插件落 ``$DIR/plugins/<key>/``；设置后不再使用仓库内默认位置。
- ``PZHUTOOLS_STATIC_DIR``：前端静态目录覆盖（开发模式）。
frozen（PyInstaller）下环境变量不参与，数据与插件目录跟随可执行文件。

拼接纪律：凡是把外部来的片段（插件 key、用户输入、上游字段）接进路径的地方，
一律走 ``safe_join()``，不用 ``/`` 运算符裸拼。
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[1]  # App/Kernel/Paths.py → App

_TOOL_ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*/[a-z0-9][a-z0-9-]*$")


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_root() -> Path:
    """应用根：开发时为 ``App/``，frozen 时为可执行文件所在目录。"""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return _APP_DIR


def project_root() -> Path:
    """仓库根（``App/`` 的上一级）；frozen 时与 app_root() 相同。"""
    if is_frozen():
        return app_root()
    return _APP_DIR.parent


def library_root() -> Path:
    """上游适配库所在目录（``App/Adapters/``）。"""
    if is_frozen():
        return app_root()
    return _APP_DIR / "Adapters"


def builtin_tools_dir() -> Path:
    """内置工具目录（``App/BuiltinTools/``）；frozen 时优先随包分发的目录。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and (Path(meipass) / "BuiltinTools").is_dir():
            return Path(meipass) / "BuiltinTools"
        return app_root() / "BuiltinTools"
    return _APP_DIR / "BuiltinTools"


def plugin_root() -> Path:
    """插件包扫描根目录；frozen 时优先使用随包分发的数据目录。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and (Path(meipass) / "Plugin").is_dir():
            return Path(meipass) / "Plugin"
        return app_root() / "Plugin"
    return _APP_DIR / "Plugin"


def safe_join(root: str | Path, *parts: str | Path) -> Path:
    """把 ``parts`` 依次拼到 ``root`` 之下，并保证结果不逃出 ``root``。

    拒绝三类片段：绝对路径（含盘符与 UNC）、包含 ``..`` 段的相对路径、
    拼接后规范化结果落在 ``root`` 之外。违规抛 ``ValueError``，不返回兜底值——
    调用方必须知道自己的输入是坏的，而不是拿到一个被悄悄改写的路径。
    """
    base = Path(root).resolve()
    for part in parts:
        candidate = Path(part)
        if candidate.is_absolute() or candidate.drive or candidate.root:
            raise ValueError(f"路径片段必须是相对路径：{part!r}")
        if ".." in candidate.parts:
            raise ValueError(f"路径片段不允许包含 '..'：{part!r}")
    target = base.joinpath(*parts).resolve()
    if target != base and base not in target.parents:
        raise ValueError(f"路径逃逸出根目录：{target} 不在 {base} 之下")
    return target


def _data_override() -> Path | None:
    override = os.environ.get("PZHUTOOLS_DATA_DIR")
    return Path(override).resolve() if override else None


def data_dir() -> Path:
    """运行数据根：``PZHUTOOLS_DATA_DIR`` → 仓库 ``data/`` → frozen 时 exe 同级 ``data/``。"""
    if is_frozen():
        return app_root() / "data"
    override = _data_override()
    if override is not None:
        return override
    return project_root() / "data"


def db_path() -> Path:
    """SQLite 单文件库位置（``data/pzhutools.db``）。"""
    return data_dir() / "pzhutools.db"


def community_tools_dir() -> Path:
    """已安装的社区工具根目录（``data/tools/``）；不进仓库，随运行数据走。"""
    return data_dir() / "tools"


def tool_roots() -> list[Path]:
    """工具扫描根目录：内置工具在前，已安装的社区工具在后。"""
    return [builtin_tools_dir(), community_tools_dir()]


def backups_dir() -> Path:
    """迁移前自动备份的落点（``data/backups/``）。"""
    return data_dir() / "backups"


def vault_dir() -> Path:
    """凭据目录：Cookie、token 与 DPAPI 密文。"""
    if is_frozen():
        return app_root() / "vault"
    override = _data_override()
    if override is not None:
        return override / "vault"
    return safe_join(app_root(), "Capabilities", "Accounts", "storage", "vault")


def plugin_storage(key: str) -> Path:
    """插件独占可写目录；``key`` 来自插件清单，必须与目录名一致。"""
    if not key or key in (".", "..") or "/" in key or "\\" in key:
        raise ValueError(f"非法插件 key：{key!r}")
    if is_frozen():
        return safe_join(app_root(), "plugins", key)
    override = _data_override()
    if override is not None:
        return safe_join(override, "plugins", key)
    return safe_join(app_root(), "Plugin", key, "storage")


def tool_storage(tool_id: str) -> Path:
    """工具独占可写目录 ``data/storage/<作者>/<工具名>/``。

    ``tool_id`` 必须是清单里的 ``作者/工具名``；其它写法直接拒绝，不返回兜底目录。
    目录只创建到工具根，``kv.json`` 与 ``files/`` 由 Storage 能力按需创建。
    """
    if not isinstance(tool_id, str) or not _TOOL_ID_PATTERN.match(tool_id):
        raise ValueError(f"非法工具 ID：{tool_id!r}")
    return safe_join(data_dir(), "storage", *tool_id.split("/"))


def web_static_dir() -> Path:
    """前端静态根（含 index.html、app.js、style.css）。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        base = Path(meipass) if meipass else app_root()
        return base / "web" / "static"
    override = os.environ.get("PZHUTOOLS_STATIC_DIR")
    if override:
        return Path(override).resolve()
    return _APP_DIR / "Plugin" / "dashboard" / "static"
