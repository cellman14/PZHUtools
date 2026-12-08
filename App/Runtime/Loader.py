"""运行时加载：旧插件 ``PluginManager`` 与工具 ``ToolRuntime``。

旧插件（P1.4 前保留）：扫描插件根目录，每个目录是一个包，至少包含
``__init__.py``、``manifest.py``（``MANIFEST``）与 ``plugin.py``（``create_plugin()``）。
插件模块以 ``pzhutools_plugin_<key>`` 唯一名字加载。

工具（P0.5 起）：``ToolRuntime`` 扫描 ``App/BuiltinTools/``（或显式传入的根），
每个目录是一个 ``tool.toml`` + ``main.py`` 的工具。工具模块以
``pzhutools_tool_<安全化 ID>_<哈希>`` 唯一名字加载，支持相对导入，不污染全局命名空间。

故障隔离：单个插件/工具在任一步失败，只把该条目标记为 failed/invalid 并记录错误，
不阻止应用启动，也不影响其它条目。
"""
from __future__ import annotations

import hashlib
import importlib
import importlib.util
import re
import sys
import types
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from flask import Blueprint, Flask

from Capabilities.Accounts.Manager import AccountManager
from Capabilities.Ui import UiRegistry
from Kernel import Config, Paths
from Kernel.exceptions import PluginError
from Kernel.Log import get_logger
from Capabilities.Data import DataSources
from Runtime.Context import PluginContext, PluginPaths, ToolContext
from Runtime.Errors import ActionNotFound, PageNotFound, ToolError, ToolLoadError
from Runtime.Isolation import DEFAULT_FAULT_THRESHOLD, FaultTracker
from Runtime.Manifest import PluginManifest, ToolManifest, load_tool_manifest
from Runtime.Permissions import CAPABILITY_NAMES, Permissions
from Runtime.Plugin import Plugin
from Runtime.Scheduler import Scheduler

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


# ── 工具运行时（P0.5） ────────────────────────────────────────────

_TOOL_MODULE_PREFIX = "pzhutools_tool_"

#: 工具状态机（模块划分 4.7）。
TOOL_STATES = (
    "discovered",
    "validated",
    "loaded",
    "enabled",
    "invalid",
    "failed",
    "disabled",
)


def tool_module_name(tool_id: str) -> str:
    """工具模块的唯一名字；ID 安全化后附短哈希，避免 ``a-b/c`` 与 ``a/b-c`` 撞名。"""
    digest = hashlib.sha1(tool_id.encode("utf-8")).hexdigest()[:8]
    safe = re.sub(r"[^A-Za-z0-9_]", "_", tool_id)[:40]
    return f"{_TOOL_MODULE_PREFIX}{safe}_{digest}"


@dataclass
class LoadedTool:
    """一次工具加载的记录；``state`` 取值见 ``TOOL_STATES``。"""

    directory: Path
    tool_id: str = ""
    state: str = "discovered"
    manifest: ToolManifest | None = None
    module: types.ModuleType | None = None
    setup: Callable[[ToolContext], None] | None = None
    teardown: Callable[[], None] | None = None
    error: str = ""
    faults: int = 0
    context: ToolContext | None = None
    capabilities: dict[str, object] = field(default_factory=dict)


class ToolRuntime:
    """内置工具运行时：发现、校验、加载、生命周期、页面/动作与故障停用。

    ``capabilities`` 是共享能力实例（``accounts`` 必须存在，``data`` 通常共享）；
    ``factories`` 是按工具创建的能力（``http`` / ``storage`` / ``jobs`` /
    ``notify`` / ``ui``），签名 ``factory(tool_id, permissions, runtime)``。
    某个能力名只要出现在两者之一即视为宿主已支持。
    """

    def __init__(
        self,
        capabilities: Mapping[str, object],
        *,
        factories: Mapping[str, Callable[[str, Permissions, "ToolRuntime"], object]]
        | None = None,
        scheduler: Scheduler | None = None,
        ui_registry: UiRegistry | None = None,
        roots: Sequence[str | Path] | str | Path | None = None,
        include: Collection[str] | None = None,
        disabled: Collection[str] = (),
        fault_threshold: int = DEFAULT_FAULT_THRESHOLD,
        debug: bool = False,
    ) -> None:
        """``capabilities`` 是共享能力映射，``accounts`` 必须存在。"""
        if not isinstance(capabilities, Mapping):
            raise TypeError("capabilities 必须是映射")
        factory_map = dict(factories or {})
        unknown = (set(capabilities) | set(factory_map)) - set(CAPABILITY_NAMES)
        if unknown:
            raise ValueError(f"未知能力：{'、'.join(sorted(unknown))}")
        if "accounts" not in capabilities:
            raise ValueError("ToolRuntime 至少需要 accounts 能力")
        self._capabilities = dict(capabilities)
        self._factories = factory_map
        self._available = set(capabilities) | set(factory_map)
        self._scheduler = scheduler
        self._ui = ui_registry
        if roots is None:
            root_list: Sequence[str | Path] = (Paths.builtin_tools_dir(),)
        elif isinstance(roots, (str, Path)):
            root_list = (roots,)
        else:
            root_list = roots
        self._roots = tuple(Path(root) for root in root_list)
        self._include = set(include) if include is not None else None
        self._disabled = set(disabled)
        self._faults = FaultTracker(fault_threshold)
        self._records: list[LoadedTool] = []
        self._by_id: dict[str, LoadedTool] = {}
        self._debug = debug
        self._log = get_logger("runtime.tools")

    # ── 发现 ──────────────────────────────────────────────────────
    def discover(self) -> list[LoadedTool]:
        """扫描并校验清单，返回记录；不改变运行时当前已加载的工具。"""
        return self._scan()

    def _scan(self) -> list[LoadedTool]:
        records: list[LoadedTool] = []
        seen: dict[str, Path] = {}
        for root in self._roots:
            if not root.is_dir():
                continue
            try:
                directories = sorted(
                    (
                        path
                        for path in root.iterdir()
                        if path.is_dir()
                        and path.name != "__pycache__"
                        and not path.name.startswith(".")
                    ),
                    key=lambda path: path.name,
                )
            except OSError as exc:
                self._log.warning(
                    "tool_root_unreadable",
                    root=str(root),
                    error_type=type(exc).__name__,
                )
                continue
            for directory in directories:
                if self._include is not None and directory.name not in self._include:
                    continue
                records.append(self._scan_one(directory, seen))
        return records

    def _scan_one(self, directory: Path, seen: dict[str, Path]) -> LoadedTool:
        record = LoadedTool(directory=directory, tool_id=directory.name)
        try:
            manifest = load_tool_manifest(directory)
        except Exception as exc:  # noqa: BLE001 - 单个工具清单失败不外溢
            record.state = "invalid"
            record.error = (
                str(exc)
                if isinstance(exc, ToolError)
                else f"{type(exc).__name__}: {exc}"
            )
            self._log.warning(
                "tool_manifest_invalid",
                directory=str(directory),
                error_type=type(exc).__name__,
            )
            return record
        record.manifest = manifest
        record.tool_id = manifest.id
        if manifest.key != directory.name:
            record.state = "invalid"
            record.error = (
                f"目录名 {directory.name} 与清单 ID 的工具名 {manifest.key} 不一致"
            )
        elif manifest.id in seen:
            record.state = "invalid"
            record.error = f"工具 ID {manifest.id} 与 {seen[manifest.id]} 冲突"
        else:
            record.state = "validated"
            seen[manifest.id] = directory
        return record

    # ── 加载与生命周期 ────────────────────────────────────────────
    def load_all(self) -> list[dict]:
        """发现并加载全部工具，返回报告；重复调用会先卸载已加载的工具。"""
        self.teardown_all()
        self._faults.clear()
        records = self._scan()
        self._records = records
        self._by_id = {
            record.manifest.id: record
            for record in records
            if record.manifest is not None and record.state != "invalid"
        }
        for record in records:
            if record.manifest is not None and record.manifest.id in self._disabled:
                record.state = "disabled"
                record.error = ""
                continue
            if record.state == "validated":
                self._activate(record)
        return self.report()

    def _activate(self, record: LoadedTool) -> None:
        manifest = record.manifest
        if manifest is None:
            record.state = "invalid"
            record.error = "缺少清单"
            return
        try:
            self._check_capabilities(manifest)
        except ToolError as exc:
            record.state = "invalid"
            record.error = str(exc)
            self._log.error("tool_invalid", tool_id=manifest.id, error=record.error)
            return
        record.state = "loaded"
        try:
            module = self._load_module(record)
            setup = getattr(module, "setup", None)
            if not callable(setup):
                raise ToolLoadError(f"工具 {manifest.id} 的 main.py 必须导出 setup(ctx)")
            teardown = getattr(module, "teardown", None)
            if teardown is not None and not callable(teardown):
                raise ToolLoadError(f"工具 {manifest.id} 的 teardown 必须是可调用对象")
            record.module = module
            record.setup = setup
            record.teardown = teardown
            setup(self._build_context(record))
        except Exception as exc:  # noqa: BLE001 - 单工具失败不外溢
            record.state = "failed"
            record.error = f"{type(exc).__name__}: {exc}"
            if self._debug:
                self._log.exception("tool_failed", tool_id=manifest.id)
            else:
                self._log.error(
                    "tool_failed",
                    tool_id=manifest.id,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
            self._cleanup_services(manifest.id)
            record.context = None
            record.capabilities = {}
            self._purge_record(record)
            record.module = None
            record.setup = None
            record.teardown = None
            return
        record.state = "enabled"
        record.error = ""
        record.faults = 0
        self._log.info("tool_enabled", tool_id=manifest.id, version=manifest.version)

    def _check_capabilities(self, manifest: ToolManifest) -> None:
        declared = set(manifest.requires.capabilities())
        missing = declared - self._available
        if missing:
            names = "、".join(sorted(missing))
            raise ToolError(
                f"工具 {manifest.id} 声明的能力在当前版本尚不可用：{names}"
            )

    def _build_context(self, record: LoadedTool) -> ToolContext:
        manifest = record.manifest
        if manifest is None:
            raise ToolError("缺少清单")
        declared = set(manifest.requires.capabilities()) | {"accounts"}
        provided: dict[str, object] = {}
        for name in sorted(declared):
            factory = self._factories.get(name)
            if factory is not None:
                provided[name] = factory(manifest.id, manifest.requires, self)
            elif name in self._capabilities:
                provided[name] = self._capabilities[name]
            else:
                names = "、".join(sorted(declared - self._available))
                raise ToolError(f"工具 {manifest.id} 缺少能力实现：{names}")
        record.capabilities = provided
        context = ToolContext(manifest.id, manifest.requires, provided)
        record.context = context
        return context

    def _load_module(self, record: LoadedTool) -> types.ModuleType:
        manifest = record.manifest
        if manifest is None:
            raise ToolLoadError("缺少清单")
        main_file = record.directory / "main.py"
        if not main_file.is_file():
            raise ToolLoadError(f"工具 {manifest.id} 缺少 main.py")
        base = tool_module_name(manifest.id)
        _purge_modules(base)
        package = types.ModuleType(base)
        package.__path__ = [str(record.directory)]  # type: ignore[attr-defined]
        package.__package__ = base
        package.__file__ = str(main_file)
        sys.modules[base] = package
        spec = importlib.util.spec_from_file_location(f"{base}.main", main_file)
        if spec is None or spec.loader is None:
            raise ToolLoadError(f"工具 {manifest.id} 的 main.py 无法加载")
        module = importlib.util.module_from_spec(spec)
        sys.modules[f"{base}.main"] = module
        try:
            spec.loader.exec_module(module)
        except Exception:
            _purge_modules(base)
            raise
        return module

    def teardown_all(self) -> None:
        """逆序调用已启用工具的 ``teardown()``，并清理模块命名空间。"""
        for record in reversed(self._records):
            if record.state == "enabled" or record.module is not None:
                self._teardown(record)

    def _teardown(self, record: LoadedTool) -> None:
        tool_id = record.manifest.id if record.manifest else record.tool_id
        if record.teardown is not None:
            try:
                record.teardown()
            except Exception as exc:  # noqa: BLE001 - 清理失败不影响其它工具
                self._log.exception(
                    "tool_teardown_failed",
                    tool_id=tool_id,
                    error_type=type(exc).__name__,
                )
                record.error = f"teardown 失败：{type(exc).__name__}: {exc}"
        self._cleanup_services(tool_id)
        record.context = None
        record.capabilities = {}
        self._purge_record(record)
        record.module = None
        record.setup = None
        record.teardown = None

    def _cleanup_services(self, tool_id: str) -> None:
        if self._scheduler is not None:
            self._scheduler.cancel_tool(tool_id)
        if self._ui is not None:
            self._ui.clear(tool_id)

    def _purge_record(self, record: LoadedTool) -> None:
        tool_id = record.tool_id or (
            record.manifest.id if record.manifest is not None else ""
        )
        if tool_id:
            _purge_modules(tool_module_name(tool_id))

    # ── 故障与停用 ────────────────────────────────────────────────
    def record_fault(self, tool_id: str, error: object = "") -> int:
        """记录一次任务失败；连续达到阈值时标记 failed、调用 teardown 并返回次数。"""
        record = self._by_id.get(tool_id)
        if record is None or record.state != "enabled":
            return record.faults if record is not None else 0
        count = self._faults.record_failure(tool_id)
        record.faults = count
        if count >= self._faults.threshold:
            record.state = "failed"
            record.error = f"连续失败 {count} 次：{error}" if error else f"连续失败 {count} 次"
            self._log.error(
                "tool_failed_after_faults",
                tool_id=tool_id,
                faults=count,
                error_type=type(error).__name__,
                error=str(error),
            )
            self._teardown(record)
        else:
            self._log.warning(
                "tool_fault",
                tool_id=tool_id,
                faults=count,
                error_type=type(error).__name__,
                error=str(error),
            )
        return count

    def record_success(self, tool_id: str) -> None:
        """记录一次任务成功，清零该工具的连续失败计数。"""
        record = self._by_id.get(tool_id)
        if record is None or record.state != "enabled":
            return
        self._faults.record_success(tool_id)
        record.faults = 0

    def disable(self, tool_id: str, reason: str = "user") -> None:
        """停用工具：调用 teardown、清理模块，并记入停用集合。"""
        record = self._by_id.get(tool_id)
        if record is None:
            raise ToolError(f"工具不存在：{tool_id}")
        if record.state == "disabled":
            return
        if record.state in ("loaded", "enabled") or record.module is not None:
            self._teardown(record)
        record.state = "disabled"
        record.error = ""
        record.faults = 0
        self._faults.reset(tool_id)
        self._disabled.add(tool_id)
        self._log.info("tool_disabled", tool_id=tool_id, reason=reason)

    def enable(self, tool_id: str) -> None:
        """重新加载一个 disabled/failed 的工具；清单无效时需先修复。"""
        record = self._by_id.get(tool_id)
        if record is None:
            raise ToolError(f"工具不存在：{tool_id}")
        if record.state not in ("disabled", "failed"):
            raise ToolError(f"工具 {tool_id} 当前状态 {record.state} 不允许启用")
        if record.manifest is None:
            raise ToolError(f"工具 {tool_id} 的清单无效，请先修复 tool.toml")
        self._disabled.discard(tool_id)
        record.state = "validated"
        record.error = ""
        record.faults = 0
        self._faults.reset(tool_id)
        self._activate(record)

    # ── 状态 ──────────────────────────────────────────────────────
    def get(self, tool_id: str) -> LoadedTool | None:
        """按工具 ID 取加载记录；未发现时返回 ``None``。"""
        return self._by_id.get(tool_id)

    def context_for(self, tool_id: str) -> ToolContext:
        """取已启用工具的上下文；未启用或未发现时抛 ``ToolError``。"""
        record = self._by_id.get(tool_id)
        if record is None or record.state != "enabled" or record.context is None:
            raise ToolError(f"工具 {tool_id} 未启用")
        return record.context

    # ── iframe 页面（高级模式） ───────────────────────────────────
    def iframe_root(self, tool_id: str) -> Path | None:
        """工具 iframe 页面的静态根目录；不满足条件时返回 ``None``。

        同时满足三条才返回路径：工具已启用、清单声明 ``ui = ["iframe"]``、
        工具目录下有 ``static/index.html``。调用方拿到 ``None`` 必须按 404
        处理，不要回退到工具目录或宿主目录——那会把 ``tool.toml`` 与源码
        暴露成静态文件。
        """
        record = self._by_id.get(tool_id)
        if record is None or record.state != "enabled" or record.manifest is None:
            return None
        if "iframe" not in record.manifest.requires.ui:
            return None
        root = record.directory / "static"
        return root if (root / "index.html").is_file() else None

    # ── 页面与动作 ────────────────────────────────────────────────
    def invoke_page(self, tool_id: str, name: str) -> dict:
        """渲染工具页面；工具未注册该页面时抛 ``PageNotFound``。"""
        context = self.context_for(tool_id)
        registry = self._ui
        if registry is None:
            raise PageNotFound(f"宿主没有启用 UI 能力")
        page = registry.page(tool_id, name)
        if page is None:
            raise PageNotFound(f"工具 {tool_id} 没有页面 {name}")
        registry.begin_page_render(tool_id)
        try:
            schema = page.render(context)
        except Exception as exc:  # noqa: BLE001 - 工具崩溃不伤宿主
            if self._debug:
                self._log.exception(
                    "tool_page_failed", tool_id=tool_id, page=name
                )
            self.record_fault(tool_id, exc)
            raise ToolError(
                f"工具 {tool_id} 的页面 {name} 渲染失败：{type(exc).__name__}: {exc}"
            ) from exc
        if not isinstance(schema, dict):
            error = ToolError(f"工具 {tool_id} 的页面 {name} 必须返回 dict")
            self.record_fault(tool_id, error)
            raise error
        self.record_success(tool_id)
        return schema

    def invoke_action(self, tool_id: str, name: str, payload: dict | None = None):
        """触发工具动作；未注册时抛 ``ActionNotFound``，异常只记故障不伤宿主。"""
        context = self.context_for(tool_id)
        registry = self._ui
        action = registry.action(tool_id, name) if registry is not None else None
        if action is None:
            raise ActionNotFound(f"工具 {tool_id} 没有动作 {name}")
        data = payload if isinstance(payload, dict) else {}
        try:
            result = action(context, data)
        except Exception as exc:  # noqa: BLE001 - 工具崩溃不伤宿主
            if self._debug:
                self._log.exception(
                    "tool_action_failed", tool_id=tool_id, action=name
                )
            self.record_fault(tool_id, exc)
            raise ToolError(
                f"工具 {tool_id} 的动作 {name} 执行失败：{type(exc).__name__}: {exc}"
            ) from exc
        self.record_success(tool_id)
        return result

    def report(self) -> list[dict]:
        """工具状态列表，供 Shell 的 ``/api/tools`` 消费。"""
        builtin_root = Paths.builtin_tools_dir()
        items: list[dict] = []
        for record in self._records:
            manifest = record.manifest
            tool_id = manifest.id if manifest else record.tool_id
            pages = self._ui.items(tool_id) if self._ui is not None else []
            items.append({
                "id": tool_id,
                "name": manifest.name if manifest else record.directory.name,
                "summary": manifest.summary if manifest else "",
                "version": manifest.version if manifest else "",
                "api": manifest.api if manifest else 0,
                "state": record.state,
                "error": record.error,
                "faults": record.faults,
                "source": (
                    "builtin"
                    if builtin_root in record.directory.parents
                    else "community"
                ),
                "capabilities": manifest.requires.as_dict() if manifest else {},
                "pages": pages,
            })
        return items


__all__ = [
    "LoadedPlugin",
    "LoadedTool",
    "PluginManager",
    "TOOL_STATES",
    "ToolRuntime",
    "plugin_module_name",
    "tool_module_name",
]
