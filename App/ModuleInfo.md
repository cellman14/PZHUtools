# ModuleInfo — App

PZHUtools 应用根：本地 Flask 看板、账号与数据门面、插件框架及四个内置插件。
语言族：Python。

## 实际建立的实例

- `Main.py`（MainEntryFile）：唯一入口。把 `App/`、项目根、`Library/` 放入
  `sys.path`；默认装配 `AccountManager` + `DataSources` 并启动看板，
  智行 token 由看板「扫码更新」获取、「免扫码刷新」滚动续期，`zx-login`
  子命令为兜底。
- Module `Core`：`config/`（`ServerConfig` 进程常量、`Paths` 路径解析、
  `Plugins.DISABLED_PLUGINS`）、`network/`（`Http` 会话工厂、`Origin` 本机校验）、
  `exceptions/`（`AppError` → `AuthRequired`/`UpstreamError`/`ConfigError`/`PluginError`）、
  `utils/`（`AtomicWrite`、`Json`、`WallClock`）。
- Module `Accounts`：`models/`（`Account`、`CredentialSlot`/`CredentialState`）、
  `storage/`（`Vault`、`CookieStore`、`Dpapi`、`DpapiStore`）、
  `session/`（`SessionRegistry`）、`providers/`（学习通扫码/账密、教务浏览器、
  智行）、`Manager.py`（对外的 `AccountManager`）。
- Module `Data`：`base/`（`SourceFacade`、错误映射）、三个只读门面
  `XuexitongSource`/`AcademicSource`/`WecomSource`、装配容器 `DataSources`。
- Module `Plugin`：`base/` 稳定契约（`PLUGIN_API_VERSION`、`PluginManifest`、
  `PluginContext`、`Plugin`、`PluginManager`、`create_app`）；内置插件
  `dashboard`（页面/时间/连接管理/登录入口）、`feed`（学习通待办与消息）、
  `schedule`（智行 + 教务课表回退链）、`news`（校园公告归档与刷新）。
- Module `Test`：unittest 套件 341 项（Core/Accounts/Data/Plugin/Web），
  `support.AppTestBase` 提供每用例独立的临时运行数据目录。

## 运行数据

- 凭据只在 `Accounts/storage/vault/`（或 `PZHUTOOLS_DATA_DIR/vault/`）。
- 插件数据只在各自 `storage_dir`（或 `PZHUTOOLS_DATA_DIR/plugins/<key>/`）。
- 两处均已 gitignore；仓库内不保存任何登录态。

## 依赖方向

`Plugin/Data → Accounts → Core`、`Plugin/Data → Library`；插件之间不互相导入，
`App` 不作为跨模块导入目标。插件契约细节见 `Docs/Reference/PluginAPI.md`。
