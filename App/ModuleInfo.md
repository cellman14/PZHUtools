# ModuleInfo — App

PZHUtools 应用根：本地 Flask 看板、上游适配、账号与数据能力、工具运行时及四个内置插件。
语言族：Python。

## 实际建立的实例

- `Main.py`（MainEntryFile）：唯一入口。只把 `App/` 放入 `sys.path`；装配
  `AccountManager` + `DataSources` 并启动看板；智行 token 由看板「扫码更新」
  获取、「免扫码刷新」滚动续期。
- `Kernel/`：`Config`（进程常量）、`Paths`（路径解析、`safe_join`、
  `data_dir`/`db_path`/`backups_dir`）、`Log`（结构化日志）、`Clock`、
  `AtomicWrite`/`Json`、`Sqlite`（WAL、显式事务、顺序迁移、在线备份与恢复）、
  `Schema`（迁移链登记，v1 = 全部表与索引）、`exceptions/`（`AppError` →
  `AuthRequired`/`UpstreamError`/`ConfigError`/`PluginError`/`MigrationError`）、
  `network/`（`Http` 会话工厂、`Origin` 本机校验，待 P0.6 迁出）。
  不认识任何渠道与业务。
- `Adapters/`：五个上游库 `chaoxing`、`jwci`、`zx`、`pzhunews`、`dormitory`，
  每个只经 `Src/Boot/*Boot.py` 对外暴露；库内部模块对外冻结。
- `Capabilities/Accounts/`：`models/`（`Account`、`CredentialSlot`/`CredentialState`）、
  `storage/`（`Vault`、`CookieStore`、`Dpapi`、`DpapiStore`）、
  `session/`（`SessionRegistry`）、`providers/`（学习通扫码/账密、教务账密、
  智行）、`Manager.py`（对外的 `AccountManager`）。
- `Capabilities/Data/`：`base/`（`SourceFacade`、错误映射）、三个只读门面
  `XuexitongSource`/`AcademicSource`/`WecomSource`、装配容器 `DataSources`；
  `LegacyImport.py` 把旧 JSON 分片一次性搬进 SQLite（feed 条目与事件、公告、
  课表缓存）。
- `Runtime/`：旧插件契约 `PLUGIN_API_VERSION`、`PluginManifest`、`PluginContext`、
  `Plugin`、`PluginManager`（`Loader.py`）、`create_app`（`Factory.py`），保留到
  P1.4。P0.5 起新增工具运行时：`ToolManifest` 与 `load_tool_manifest`
  （`Manifest.py`）、`Permissions`（`Permissions.py`）、`ToolContext`（`Context.py`）、
  `ToolRuntime`（`Loader.py`）、`FaultTracker`（`Isolation.py`）、工具异常
  （`Errors.py`）。P0.5 只提供 `accounts` 与 `data` 能力。
- `Plugin/`：四个内置插件 `dashboard`（页面/时间/连接管理/登录入口）、
  `feed`（学习通待办与消息）、`schedule`（智行 + 教务课表回退链）、
  `news`（校园公告归档与刷新）。
- 测试不在 App 内：unittest 套件位于项目根 `Tests/`（Core/Accounts/Data/Plugin/Runtime/Web），
  `Tests/support.py` 的 `AppTestBase` 提供每用例独立的临时运行数据目录。

## 运行数据

- 凭据只在 `Capabilities/Accounts/storage/vault/`（或 `PZHUTOOLS_DATA_DIR/vault/`）。
- 插件数据只在各自 `storage_dir`（或 `PZHUTOOLS_DATA_DIR/plugins/<key>/`）。
- 两处均已 gitignore；仓库内不保存任何登录态。

## 依赖方向

`Plugin / BuiltinTools → Runtime → Capabilities → Adapters → Kernel`，横向禁止越级：
`Kernel` 不导入任何上层，`Adapters` 不导入 App 层模块，`Capabilities` 不导入
`Runtime`/`Plugin`，内置工具只经 `Context` 使用能力，插件之间不互相导入。依赖方向由
`Tests/Plugin/PluginBoundaryTest.py` 静态守护；插件契约细节见
`Docs/Reference/PluginAPI.md`。
