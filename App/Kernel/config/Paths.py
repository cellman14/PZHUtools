"""运行期路径解析：开发树、PyInstaller frozen 与 PZHUTOOLS_* 覆盖的唯一来源。

代码与数据分离：仓库内只放源码；登录态、缓存与归档由 vault_dir() 与
plugin_storage(key) 给出，均默认落在各自模块目录下并已被 .gitignore 排除。

环境变量：
- ``PZHUTOOLS_DATA_DIR``：运行数据总覆盖。凭据落 ``$DIR/vault/``，
  插件落 ``$DIR/plugins/<key>/``；设置后不再使用仓库内默认位置。
- ``PZHUTOOLS_STATIC_DIR``：前端静态目录覆盖（开发模式）。
frozen（PyInstaller）下环境变量不参与，数据与插件目录跟随可执行文件。
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_APP_DIR = Path(__file__).resolve().parents[2]  # App/Kernel/config/Paths.py → App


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


def plugin_root() -> Path:
    """插件包扫描根目录；frozen 时优先使用随包分发的数据目录。"""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass and (Path(meipass) / "Plugin").is_dir():
            return Path(meipass) / "Plugin"
        return app_root() / "Plugin"
    return _APP_DIR / "Plugin"


def _data_override() -> Path | None:
    override = os.environ.get("PZHUTOOLS_DATA_DIR")
    return Path(override).resolve() if override else None


def vault_dir() -> Path:
    """凭据目录：Cookie、token 与 DPAPI 密文。"""
    if is_frozen():
        return app_root() / "vault"
    override = _data_override()
    if override is not None:
        return override / "vault"
    return app_root() / "Capabilities" / "Accounts" / "storage" / "vault"


def plugin_storage(key: str) -> Path:
    """插件独占可写目录；``key`` 来自插件清单，必须与目录名一致。"""
    if not key or key in (".", "..") or "/" in key or "\\" in key:
        raise ValueError(f"非法插件 key：{key!r}")
    if is_frozen():
        return app_root() / "plugins" / key
    override = _data_override()
    if override is not None:
        return override / "plugins" / key
    return app_root() / "Plugin" / key / "storage"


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
