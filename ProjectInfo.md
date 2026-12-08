# ProjectInfo — PZHUtools（攀大工具箱）

> 状态：P1 工具 SDK 已完成，P2 未开始。目标设计见 [`Docs/Design/总体设计.md`](Docs/Design/总体设计.md)，当前计划见 [`Docs/Design/路线图.md`](Docs/Design/路线图.md)。

面向攀枝花学院的校园工具箱：学习通待办与消息、课表聚合（智行 + 教务）、校园公告与要闻。
本地优先（127.0.0.1），准备开源协作；建站部署留待后续迭代。
2026-12-05 完成插件化重构：App 成为应用根，全部功能以插件实现，学生可拷贝目录安装与分享。

## ProjectSpace: ProductProjectSpace
- ProjectDirectory: `PZHUtools/`（本目录）

## 子实例
- `App/` → AppModuleSpaceDirectory `App`（应用根，不是 Module）
  - Module `Kernel`：配置（ServerConfig/Paths/Plugins）、网络（Http/Origin）、异常、工具
  - Module `Adapters`：四个上游库 chaoxing/jwci/zx/pzhunews，各只经 `Src/Boot/*Boot.py` 入站
  - Module `Capabilities`：`Accounts`（账号模型、Vault/CookieStore/DPAPI、会话、provider、Manager）、
    `Data`（学习通/教务/智行只读门面与统一错误映射）
  - Module `Runtime`：工具运行时（Manifest/Permissions/Context/Loader/Isolation/Scheduler/Toolbox）
  - Module `BuiltinTools`：四个内置工具 timetable/tasks/inbox/news（运行在 Runtime 上）
  - Module `Plugin`：旧插件 dashboard/feed/schedule/news（存量保留，不再新增）
  - Module `Shell`：Flask 应用工厂、HTTP 路由、CLI（serve/dev/list/migrate）
  - `Main.py`：唯一入口（启动看板；智行 token 走看板扫码/免扫码刷新）
  - `App/ModuleInfo.md`：App 实际建立的实例摘要
- `App/Adapters/chaoxing/` → ModuleDirectory `chaoxing`（学习通库；迁移自 chaoxingtodo）
- `App/Adapters/jwci/` → ModuleDirectory `jwci`（教务库）
- `App/Adapters/pzhunews/` → ModuleDirectory `pzhunews`（校园公告/要闻库）
- `App/Adapters/zx/` → ModuleDirectory `zx`（智行校园课表与登录库）
- `Examples/` → 示例工具目录；`hello` 读取待办并渲染列表
- `pzhutools-tool-template/` → 工具模板仓库根（清单、入口、smoke test、CI）
- `Docs/` → PZHUtoolsDocsDirectory（Tutorial/HowTo/Reference/Explanation/api）
- `Tests/` → 项目测试目录（unittest；Core/Accounts/Data/Plugin/Web/Runtime/Shell）
- `ProjectInfoFile`：本文件；发布元文件：`README.md`、`LICENSE`（MIT）、`.gitignore`

## 当前实现状态
- 2026-12-08 P1 工具 SDK 收尾：七个能力与 20/13 方法面冻结
  （`Tests/Runtime/ContractTest.py`）；四个内置工具迁入 `App/BuiltinTools/`，
  导入审计保证只依赖 `Context`；`pzhutools dev <dir>` 提供热重载、临时数据库与
  终端堆栈；`Examples/hello` 与 `pzhutools-tool-template/` 可用；全量 621 tests OK。
- 2026-12-07 P0.3 SQLite 落地：`Kernel/Sqlite.py`（WAL、显式事务、顺序迁移、
  在线备份与恢复）、`Kernel/Schema.py`（v1 = 模块划分第 5.1 节全部表与索引）；
  `Paths` 新增 `data_dir` / `db_path` / `backups_dir`；`Capabilities/Data/LegacyImport.py`
  一次性搬运旧 JSON（feed 96 / 公告 119 / 课表缓存 1，坏条目 0），整批单事务、
  失败回滚、`meta.legacy_import_at` 记标记；入口 `python App/Main.py migrate
  [--dry-run|--force]`；410 tests OK。
- 2026-12-07 修复 `.gitignore`：`data/` 改为 `/data/`。Windows 上
  `core.ignorecase=true`，裸写 `data/` 会把 `App/Capabilities/Data/` 与
  `Tests/Data/` 一起忽略——上一个提交因此漏掉整个 `Capabilities/Data` 目录。
- 2026-12-07 P0.2 Kernel 收口：`Config` / `Paths` / `Log` / `Clock` / `AtomicWrite`
  平铺到 `App/Kernel/` 根下（`config/`、`utils/` 子包并入）；新增结构化日志
  （`component` / `tool_id` / `request_id`，敏感字段脱敏）；`Paths.safe_join`
  拒绝绝对路径、盘符与 `..` 逃逸，`plugin_storage` 已改走它；366 tests OK。
- 2026-12-07 P0.1 目录重排完成：`Core`→`Kernel`、`Library/*`→`Adapters/*`、
  `Accounts`/`Data`→`Capabilities/`、`Plugin/base`→`Runtime/`；导入路径、
  `PZHUtools.spec` 的 `pathex`/`hiddenimports`、依赖边界测试同步；351 tests OK。
- 2026-12-05 插件化重构落地：`App/Core`、`App/Accounts`、`App/Data`、`App/Plugin/base`
  与四个插件可用；旧 `App/pzhutools` 已删除；新增 `Library/zx` 与
  `Library/jwci/Src/Boot/JwciBoot.py`；`Library/chaoxing/paths.py` 与
  `Library/jwci/credentials.py` 已上收/迁出；323 tests OK。
- 2026-12-06 智行校园改为看板扫码（`App/Adapters/zx/qr_login.py` 纯 HTTP 二维码与
  扫码状态、回调写 Cookie；token 从回调链 HTML 提取）；336 tests OK。
- 2026-12-06 智行免扫码刷新：门户 SSO（`RedirectWithUserInfo` → `SsoUrl`，
  `encryptString` XOR+base64url）用有效 Cookie 换发 token 并滚动 Cookie；
  新增 `refresh_login`、`POST /api/zx/refresh` 与前端「免扫码刷新」；341 tests OK。
- 2026-12-06 测试目录从 `App/Test/` 移至项目根 `Tests/`，与源码分离；339 tests OK。
- 2026-12-06 教务登录纯 HTTP 化并移除 Selenium 回退：删除 `App/Adapters/jwci/browser_login.py`、
  `jwci_browser_profile` 槽位与 `/api/jwci/login/start|poll` 路由，provider 只保留
  `http`，`requirements.txt` 移除 selenium；348 tests OK。
- 运行入口：`App/Main.py` → `Capabilities.Accounts.Manager` + `Capabilities.Data.DataSources`
  → `Runtime.Toolbox` 装配四个内置工具 → `Shell.App.create_app` → 本地看板 `127.0.0.1:8768`；
  旧插件管理器与之并行启动。
- 维护文档：`Docs/Reference/CurrentStatus.md`（架构与接口）、
  `Docs/Reference/SystemRequirements.md`（需求积累）、
  `Docs/Reference/PluginAPI.md`（插件契约）、`Docs/HowTo/运行与登录.md`（操作）、
  `Docs/HowTo/编写与分享插件.md`（插件开发）、`Docs/Explanation/迁移与回退取舍.md`（取舍）。

## 运行数据
- 凭据：`App/Capabilities/Accounts/storage/vault/`（Cookie、token、DPAPI 密文）。
- 插件数据：`App/Plugin/<key>/storage/`（Feed 分片/事件、公告归档、课表缓存，可重建）。
- 二者均 gitignore；设置 `PZHUTOOLS_DATA_DIR` 后统一落到 `$DIR/vault/` 与
  `$DIR/plugins/<key>/`。

## 外部依赖（系统外事实）
- `chaoxing.com`：学习通（登录态、待办、消息数据来源；不隶属本项目）
- `jwci.pzhu.cn`：学校教务系统（理论/实验课表；账号密码纯 HTTP 登录，不依赖浏览器）
- `zx.pzhu.cn`：智行校园（课表事件；Bearer token 经企业微信扫码或门户 SSO 免扫码换发）
- `board.pzhu.cn` / `www.pzhu.cn`：校园公告与要闻公开站点（无需登录，结构与访问策略由站方决定）
