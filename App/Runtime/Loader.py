"""插件发现、加载、注册与生命周期管理（加载器属于 framework，不是插件）。

发现规则：扫描插件根目录下的子目录（跳过 ``base``、``__pycache__`` 与点目录），
每个目录是一个包，至少包含 ``__init__.py``、``manifest.py``（``MANIFEST``）
与 ``plugin.py``（``create_plugin()``）。插件模块以 ``pzhutools_plugin_<key>``
唯一名字加载，插件内部用相对导入，避免不同学生的插件包名冲突。

故障隔离：单个插件在 import / 清单校验 / 依赖检查 / 实例化 / 注册 / start
任一步失败，只把该插件标记为 failed 并记录错误，不阻止应用启动，也不影响其它插件。
"""
from __future__ import annotations

import importlib
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path

from flask import Blueprint, Flask

from Capabilities.Accounts.Manager import AccountManager
from Kernel import Config, Paths
from Kernel.exceptions import PluginError
from Kernel.Log import get_logger
from Capabilities.Data import DataSources
from Runtime.Context import PluginContext, PluginPaths
from Runtime.Manifest import PluginManifest
from Runtime.Plugin import Plugin

_MODULE_PREFIX = "pzhutools_plugin_"
_ADAPTER_PACKAGE = "Adapters"
_SKIP_DIRS = {"base", "__pycache__"}


def plugin_module_name(key: str) -> str:
    return _MODULE_PREFIX + key


@dataclass
class LoadedPlugin:
    key: str
    directory: Path
    state: str = "unknown"  # loaded | failed | disabled
    manifest: PluginManifest | None = None
    instance: Plugin | None = None
    blueprint_names: tuple[str, ...] = ()
    routes: list[dict] = field(default_factory=list)
    error: str = ""
    started: bool = False


class PluginManager:
    def __init__(
        self,
        accounts: AccountManager,
        data: DataSources,
        *,
        plugin_root: str | Path | None = None,
        disabled: frozenset[str] | None = None,
    ) -> None:
        self._accounts = accounts
        self._data = data
        self._root = Path(plugin_root) if plugin_root is not None else Paths.plugin_root()
        self._disabled = disabled if disabled is not None else Config.DISABLED_PLUGINS
        self._plugins: dict[str, LoadedPlugin] = {}

    # ── 发现与加载 ────────────────────────────────────────────────
    def plugin_directories(self) -> list[Path]:
        if not self._root.is_dir():
            return []
        return sorted(
            (
                path
                for path in self._root.iterdir()
                if path.is_dir()
                and path.name not in _SKIP_DIRS
                and not path.name.startswith(".")
            ),
            key=lambda path: path.name,
        )

    def load_all(self) -> None:
        self._plugins = {}
        for directory in self.plugin_directories():
            self._plugins[directory.name] = self._load_one(directory)

    def _load_one(self, directory: Path) -> LoadedPlugin:
        record = LoadedPlugin(key=directory.name, directory=directory)
        log = get_logger("runtime.loader", tool_id=record.key)
        if record.key in self._disabled:
            record.state = "disabled"
            log.info("plugin_disabled")
            return record
        try:
            manifest = self._read_manifest(record.key, directory)
            record.manifest = manifest
            self._check_requires(manifest)
            ctx = self._build_context(manifest)
            record.instance = self._instantiate(record.key, ctx)
            record.state = "loaded"
            log.info("plugin_loaded", version=manifest.version)
        except Exception as exc:  # noqa: BLE001 - 单插件失败不外溢
            record.state = "failed"
            record.error = f"{type(exc).__name__}: {exc}"
            log.error("plugin_failed", error=record.error)
            _purge_modules(plugin_module_name(record.key))
        return record

    def _read_manifest(self, key: str, directory: Path) -> PluginManifest:
        init_file = directory / "__init__.py"
        if not init_file.is_file():
            raise PluginError(f"插件目录 {key} 缺少 __init__.py")
        base = plugin_module_name(key)
        _purge_modules(base)
        spec = importlib.util.spec_from_file_location(
            base, init_file, submodule_search_locations=[str(directory)]
        )
        if spec is None or spec.loader is None:
            raise PluginError(f"插件 {key} 无法作为包加载")
        module = importlib.util.module_from_spec(spec)
        sys.modules[base] = module
        try:
            spec.loader.exec_module(module)
            manifest_module = importlib.import_module(f"{base}.manifest")
        except Exception as exc:  # noqa: BLE001 - import 失败按插件失败处理
            _purge_modules(base)
            raise PluginError(f"插件 {key} 导入失败：{type(exc).__name__}: {exc}") from exc
        manifest = getattr(manifest_module, "MANIFEST", None)
        if not isinstance(manifest, PluginManifest):
            raise PluginError(f"插件 {key} 的 manifest.py 必须导出 PluginManifest 类型的 MANIFEST")
        if manifest.key != key:
            raise PluginError(f"插件目录名 {key} 与 manifest.key {manifest.key} 不一致")
        return manifest

    @staticmethod
    def _check_requires(manifest: PluginManifest) -> None:
        """``requires`` 里的名字先按适配器名解析（``Adapters.<name>``），再退回顶层模块。"""
        for package in manifest.requires:
            found = False
            for module in (f"{_ADAPTER_PACKAGE}.{package}", package):
                try:
                    if importlib.util.find_spec(module) is not None:
                        found = True
                        break
                except (ImportError, ValueError):
                    continue
            if not found:
                raise PluginError(f"插件 {manifest.key} 缺少依赖库：{package}")

    def _build_context(self, manifest: PluginManifest) -> PluginContext:
        storage = Paths.plugin_storage(manifest.key)
        try:
            storage.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise PluginError(f"插件 {manifest.key} 的存储目录不可用：{exc}") from exc
        return PluginContext(
            manifest=manifest,
            config=Config,
            paths=PluginPaths(
                app_root=Paths.app_root(),
                project_root=Paths.project_root(),
                library_root=Paths.library_root(),
            ),
            accounts=self._accounts,
            data=self._data,
            storage_dir=storage,
            logger=get_logger(f"plugin.{manifest.key}", tool_id=manifest.key),
        )

    @staticmethod
    def _instantiate(key: str, ctx: PluginContext) -> Plugin:
        module = importlib.import_module(f"{plugin_module_name(key)}.plugin")
        factory = getattr(module, "create_plugin", None)
        if not callable(factory):
            raise PluginError(f"插件 {key} 的 plugin.py 必须导出 create_plugin(ctx)")
        instance = factory(ctx)
        if not isinstance(instance, Plugin):
            raise PluginError(f"插件 {key} 的 create_plugin(ctx) 必须返回 Plugin 实例")
        return instance

    # ── 路由注册 ──────────────────────────────────────────────────
    def register(self, app: Flask) -> None:
        for record in self._plugins.values():
            if record.state != "loaded" or record.instance is None:
                continue
            try:
                names = self._register_one(app, record)
                record.blueprint_names = names
                record.routes = _routes_of(app, names)
            except Exception as exc:  # noqa: BLE001 - 注册失败只标记该插件
                record.state = "failed"
                record.error = f"{type(exc).__name__}: {exc}"
                record.blueprint_names = ()
                record.routes = []
                get_logger("runtime.loader", tool_id=record.key).error(
                    "plugin_register_failed", error=record.error
                )

    def _register_one(self, app: Flask, record: LoadedPlugin) -> tuple[str, ...]:
        static_bp = _static_blueprint(record)
        blueprint = record.instance.blueprint()
        if not isinstance(blueprint, Blueprint):
            raise PluginError(f"插件 {record.key} 的 blueprint() 必须返回 Blueprint")
        planned = [blueprint.name] + ([static_bp.name] if static_bp else [])
        clashes = [name for name in planned if name in app.blueprints]
        if clashes:
            raise PluginError(f"插件 {record.key} 的 Blueprint 名称重复：{', '.join(clashes)}")
        if static_bp is not None:
            app.register_blueprint(static_bp)
        app.register_blueprint(blueprint)
        return tuple(planned)

    # ── 生命周期 ──────────────────────────────────────────────────
    def start_all(self) -> None:
        for record in self._plugins.values():
            if record.state != "loaded" or record.instance is None:
                continue
            try:
                record.instance.start()
                record.started = True
            except Exception as exc:  # noqa: BLE001 - 启动失败只标记该插件
                record.state = "failed"
                record.error = f"start 失败：{type(exc).__name__}: {exc}"
                get_logger("runtime.loader", tool_id=record.key).exception(
                    "plugin_start_failed"
                )

    def stop_all(self) -> None:
        for record in reversed(list(self._plugins.values())):
            if not record.started or record.instance is None:
                continue
            try:
                record.instance.stop()
            except Exception:  # noqa: BLE001 - 停止失败不影响其它插件
                get_logger(f"plugin.{record.key}", tool_id=record.key).exception(
                    "plugin_stop_failed"
                )
            record.started = False

    # ── 状态 ──────────────────────────────────────────────────────
    def report(self) -> list[dict]:
        items: list[dict] = []
        for record in self._plugins.values():
            manifest = record.manifest
            items.append({
                "key": record.key,
                "name": manifest.name if manifest else record.key,
                "version": manifest.version if manifest else "",
                "author": manifest.author if manifest else "",
                "description": manifest.description if manifest else "",
                "state": record.state,
                "error": record.error,
                "routes": list(record.routes),
            })
        return items


def _static_blueprint(record: LoadedPlugin) -> Blueprint | None:
    static_dir = record.directory / "static"
    if not static_dir.is_dir():
        return None
    url_path = record.manifest.static_url_path or f"/plugin/{record.key}/static"
    return Blueprint(
        f"plugin_{record.key}_static",
        plugin_module_name(record.key),
        static_folder=str(static_dir),
        static_url_path=url_path,
    )


def _routes_of(app: Flask, blueprint_names: tuple[str, ...]) -> list[dict]:
    names = set(blueprint_names)
    routes: list[dict] = []
    for rule in app.url_map.iter_rules():
        owner = rule.endpoint.split(".", 1)[0] if "." in rule.endpoint else ""
        if owner not in names:
            continue
        methods = sorted(method for method in rule.methods or () if method not in {"HEAD", "OPTIONS"})
        routes.append({"rule": str(rule), "methods": methods})
    routes.sort(key=lambda item: (item["rule"], item["methods"]))
    return routes


def _purge_modules(module_base: str) -> None:
    for name in [
        name for name in sys.modules
        if name == module_base or name.startswith(module_base + ".")
    ]:
        sys.modules.pop(name, None)
