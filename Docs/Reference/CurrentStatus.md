# 攀大工具箱当前项目状态

> 更新：2026-12-06（教务登录纯 HTTP 化，移除 Selenium 回退与 selenium 依赖；
> 348 tests OK）。
> 本文是维护入口：架构、目录职责、接口、数据文件与测试状态都在这里；
> 需求事实见 `SystemRequirements.md`，操作步骤见 `Docs/HowTo/运行与登录.md`，
> 插件契约见 `Docs/Reference/PluginAPI.md`，取舍原因见 `Docs/Explanation/迁移与回退取舍.md`。

## 1. 运行架构

```text
App/Main.py（唯一入口）
  ├─ （默认）启动看板
  │    ├─ AccountManager（accounts/vault）
  │    ├─ DataSources(accounts.vault)（xuexitong/academic/wecom 门面）
  │    └─ Plugin.base.create_app(accounts, data)
  │         ├─ PluginManager：发现 App/Plugin/* → 清单校验 → 依赖检查 →
  │         │                实例化 → 注册蓝图 → 全部完成后 start()
  │         ├─ dashboard 插件：页面、/static、时间、/api/sources、连接管理与登录入口
  │         ├─ feed 插件：FeedStore/EventLog/Registry/Poller + 学习通待办/消息适配
  │         ├─ schedule 插件：课表回退链、教务状态与同步
  │         ├─ news 插件：NewsStore/NewsRefresher（三频道公告）
  │         └─ framework：GET /api/plugins
```

启动：`cd App && python Main.py`，浏览器打开 `http://127.0.0.1:8768`。
`HOST`/`PORT` 可用 `PZHUTOOLS_HOST`/`PZHUTOOLS_PORT` 覆盖；`PZHUTOOLS_OPEN_BROWSER=1` 自动开浏览器。

调度线程不在 import 期启动：`PluginManager.start_all()` 在全部插件注册完成后、
`app.run` 之前显式调用；退出时逆序 `stop_all()`。Flask 以 `threaded=True` 运行；
Feed 写合并与 NewsStore 写各自持锁。

## 2. 目录职责

| 位置 | 放什么 | 不放什么 |
|---|---|---|
| `App/Main.py` | 唯一入口：`sys.path` 装配、看板启动 | 业务逻辑 |
| `App/Core/config/` | `ServerConfig`（进程常量）、`Paths`（路径与环境变量）、`Plugins`（禁用清单） | 运行期可变配置 |
| `App/Core/network/` | `Http` 共享会话工厂、`Origin` 本机来源校验 | 业务请求 |
| `App/Core/exceptions/` | `AppError` 及 `AuthRequired`/`UpstreamError`/`ConfigError`/`PluginError` | 底层库异常文本 |
| `App/Core/utils/` | `AtomicWrite`、`Json`、`WallClock` | 业务状态 |
| `App/Accounts/models/` | `Account`、`CredentialSlot`、`CredentialState`、槽位表 | IO |
| `App/Accounts/storage/` | `Vault`、`CookieStore`、`Dpapi`、`DpapiStore` | 登录流程 |
| `App/Accounts/session/` | `SessionRegistry`（扫码会话 TTL 与互斥） | 凭据持久化 |
| `App/Accounts/providers/` | 学习通（qr/password）、教务（纯 HTTP 账密登录）、智行（qr 看板扫码 + 免扫码刷新） | Flask/路由 |
| `App/Accounts/Manager.py` | 对外唯一入口：status/start/poll/logout/credential_state 等 | Data/Plugin 导入 |
| `App/Data/base/` | `SourceFacade` 协议、Library 异常到 Core 异常的映射 | 登录、写凭据 |
| `App/Data/{xuexitong,academic,wecom}/` | 三个只读门面 | 缓存落盘、Flask |
| `App/Plugin/base/` | 插件契约：版本、清单、上下文、加载器、Flask 工厂 | 任何具体业务 |
| `App/Plugin/<key>/` | 插件实现（dashboard/feed/schedule/news）与 `storage/` | 跨插件导入 |
| `Tests/` | unittest 套件 348 项（Core/Accounts/Data/Plugin/Web） | — |
| `Library/chaoxing|jwci|pzhunews|zx/` | 逆向解析与登录实现，不运行、不持路由 | App 路径常量 |
| `App/Plugin/dashboard/static/` | index.html + components/pages/scripts/styles | 构建产物 |
| `Docs/api/` | 全部外源接口逆向文档 | 真实凭据 |

跨模块：`Library` 各库只经 `Src/Boot/*Boot.py` 入站；App 侧经 `Accounts`（登录）、
`Data`（取数）、`Plugin`（消费）使用。库内细节见各库 `ModuleInfo.md`。

## 3. 插件框架（稳定扩展契约）

- **发现**：扫描 `App/Plugin/*/`，跳过 `base`、`__pycache__`、点目录；按目录名排序。
- **必需文件**：`__init__.py`、`manifest.py`（`MANIFEST`）、`plugin.py`（`create_plugin(ctx)`）。
- **模块名**：`pzhutools_plugin_<key>`，插件内部使用相对导入；失败时清除已加载模块。
- **清单校验**：key 匹配 `^[a-z][a-z0-9_]{0,39}$` 且与目录名一致；`api_version`
  必须等于 `PLUGIN_API_VERSION`（当前 1）；`requires` 用 `find_spec` 检查。
- **上下文**：`ctx.config/paths/accounts/data/storage_dir/logger/manifest`。
- **路由与静态**：`blueprint()` 返回唯一命名的 Flask Blueprint；`static/` 自动挂载
  到 `/plugin/<key>/static`，dashboard 在 manifest 声明 `/static`。
- **生命周期**：注册完成后按 key 顺序 `start()`，退出逆序 `stop()`。
- **故障隔离**：import/清单/依赖/实例化/注册/start 任一失败只标记该插件 `failed`，
  应用照常启动；`GET /api/plugins` 暴露 `state/error/routes`。
- **禁用**：`Core/config/Plugins.py` 的 `DISABLED_PLUGINS` 中的 key 直接跳过。
- **隔离规则**：插件只依赖 `Plugin.base` 公开面、`Core`、`Accounts`、`Data`；
  使用 `Library` 必须在 `requires` 声明；禁止 import 其它 `Plugin.<key>` 或 `App.Main`；
  运行数据只写 `ctx.storage_dir`。
- **信任边界**：插件与主程序同进程，无沙箱；`/api/plugins` 不是安全认证。

内置插件与路由归属见第 9 节；完整契约见 `Docs/Reference/PluginAPI.md`。

## 4. 账号模块（Accounts）

- **Vault 槽位**（文件名保持旧版，登录态无缝迁移）：

  | source | kind | 文件 |
  |---|---|---|
  | `xuexitong` | `cookies` | `chaoxing_cookies.json` |
  | `academic` | `cookies` | `jwci_cookies.json` |
  | `academic` | `password` | `jwci_credentials.bin`（DPAPI） |
  | `wecom` | `token` | `zx_token.json` |
  | `wecom` | `cookies` | `zx_cookies.json` |

- `Vault`：槽位 → 路径、原子读写、存在性/保存时间/方式；`CookieStore` 读写
  `{"cookies": {...}}`；`Dpapi`/`DpapiStore` 仅在 Windows 可用，密文格式与旧版一致。
- `SessionRegistry`：交互式登录会话（学习通扫码 uuid/enc、智行扫码 context）
  的 TTL（300 秒）、互斥与 `atexit` 关闭。
- Providers：学习通 `qr`/`password`；教务 `http`（纯 HTTP 账密登录）；智行 `qr`
  （纯 HTTP 二维码/状态/回调 + HTML 提取 token）。登录成功统一经
  `AccountManager._notify_login` 通知订阅者（feed 插件据此立即拉取，避免跨插件依赖）。
- `AccountManager` 对外：`status/source_status/start/poll/refresh/logout/credential_state/
  delete_credential/close`，以及登录监听器；不暴露 Vault 路径。

## 5. 数据门面（Data）

| 门面 | capabilities | 方法 |
|---|---|---|
| `xuexitong` | todo / inbox / courses | `check()`、`pending_works()`、`pending_exams()`、`messages()`、`course_links()` |
| `academic` | schedule | `fetch_schedule(semester)`（理论 + 实验） |
| `wecom` | schedule / semester | `verify_token()`、`term_overview()`、`current_semester()`、`teaching_weeks()`、`month_events()`、`clear_cache()` |

- 只读、不登录、不落凭据；会话从 Vault 读取。
- Library 异常在边界翻译为 `AuthRequired`/`UpstreamError`/`ConfigError`。
- `status()` 只报告能力与凭据是否就绪（`ready`），不发网络请求；
  `DataSources.statuses()` 供 `/api/sources`。
- 门面不依赖 Flask、Feed 或 Plugin 类型。

## 6. 课表链路（schedule 插件 `ScheduleService.query_schedule`）

回退顺序固定为 **智行实时 → 智行缓存 → 教务缓存**，输出形状
`items = {theory, experimental, daily, weekly}`：

- **智行实时**：经 `ctx.data.wecom.term_overview()` 取学期事件；成功即写
  `storage/zx_schedule_cache.json`（空 rows 不覆盖上次成功缓存）。事件按五段权威大节表
  （01-02/03-04/05-06/07-08/09-10）展开 weekly，daily 保留原始时间与合并大节。
- **智行缓存**：实时失败（token 过期、断网、接口异常）时回退，`cached=true`，
  `error` 带实时失败原因。
- **教务缓存**：仅当 `storage/jwci_schedule_cache.json` 有最近成功学期时回退；
  daily 需周锚点，缺 `week1_monday` 时 daily 为空、weekly 不受影响。
- **旁路**：`source=jwci` 完全不碰智行，只读教务缓存；无缓存返回 502。
- `refresh=1` 先清智行缓存再拉实时（仅影响智行链路）。

教务同步（连接管理页触发）：`POST /api/jwci/sync` → 经 `ctx.data.academic.fetch_schedule`
拉取理论+实验 → 写缓存。学期缺省时沿用最近缓存学期，两者皆无则 400。
`/api/jwci/status` 的登录态来自 `ctx.accounts.credential_state("academic", …)`。

## 7. 公告链路（news 插件 NewsStore + NewsRefresher）

- 三频道：`board`（board.pzhu.cn 公告栏）、`pdyw`（www.pzhu.cn 攀大要闻）、
  `tzgg`（通知公告）；每频道一个 JSON：`storage/<channel>.json`，原子写。
- 合并规则：去重键 `native_id`；按抓取完整度 rank 守卫（partial/list_only 0 <
  empty/attachment_only 1 < pdf_only 2 < ok 3），低完整度不回退已有正文；
  `first_seen` 保留首次时间；每频道最多 600 条按发布时间倒序截断。
- 刷新纪律：单 daemon 线程，启动后先等 15s 再做首轮，之后每 30 分钟一轮；
  手动 `POST /api/news/refresh` 异步触发，执行中返回 `started=false`；
  单频道失败只记该频道 `last_error`，不外溢；`known_ids(exclude_partial=True)` 让
  partial 条目下轮重试。首轮与手动触发共用同一互斥锁（同进程单飞）。
- 数据来源：`Library/pzhunews`（经 `PzhuNewsBoot`），插件 manifest 声明
  `requires=("pzhunews",)`。

## 8. 学习通链路（feed 插件）

- 登录：连接管理页扫码（`/api/qr/start` + `/api/qr/poll`）或账号密码
  （`POST /api/login/password`），Cookie 存 `vault/chaoxing_cookies.json`。
- 源注册表（`FeedSourceRegistry`）注册 `chaoxing:todo` 与 `chaoxing:message`，间隔
  3600s/1800s（可被 `storage/sources_config.json` 覆盖）；健康态持久化在
  `storage/sources_state.json`，失败指数退避封顶 30 分钟。
- FeedPoller 每 30s tick，claim 互斥防重入；适配器经 `ctx.data.xuexitong` 取数，
  结果入 `FeedStore`（`<channel>_<kind>_<YYYY-MM>.json` 分片，写入合并 0.5s），
  事件入 `FeedEventLog`（`events_<YYYY-MM>.json`）。
- 登录成功监听：`AccountManager` 通知 feed 插件立即安排拉取（不跨插件 import）。
- 读接口：`GET /api/feed/sources|items|events`，手动拉取
  `POST /api/feed/sources/{key}/pull`；前端待办/消息页读 `/api/pending`、`/api/messages`。

## 9. HTTP API（本机 127.0.0.1）

| 组 | 路由 |
|---|---|
| framework | `GET /api/plugins` |
| 页面 | `GET /`、`GET /static/<path:filename>`、`GET /api/time`、`GET /api/sources` |
| 学习通登录 | `POST /api/login/password`、`POST /api/qr/start`、`GET /api/qr/poll` |
| Feed | `GET /api/feed/sources`、`GET /api/feed/items`、`GET /api/feed/events`、`POST /api/feed/sources/<source_key>/pull`、`GET /api/pending`、`GET /api/messages` |
| 课表 | `GET /api/schedule?source=&refresh=` |
| 教务 | `GET /api/jwci/status`、`POST /api/jwci/login/http`、`DELETE /api/jwci/credentials`、`POST /api/jwci/sync` |
| 公告 | `GET /api/news/sources`、`GET /api/news?channel=&limit=`、`POST /api/news/refresh` |

- 约定：错误一律 JSON `{ok:false,error}`；`/api/schedule` 对非法 source 返回 400。
- `/api/*` 有本机 Origin 校验（跨站 403）；未知 API 返回带提示的 JSON 404。
- 路由快照测试钉死旧 19 条（含 `/` 与 `/static/<path:filename>`）与后续新增
  路由（sources/plugins/zx/jwci http 等）。

## 10. 配置与运行数据

| 位置 | 内容 |
|---|---|
| `App/Core/config/ServerConfig.py` | 端口、Cookie 文件名、轮询间隔、缓存文件名、公告刷新间隔 |
| `App/Core/config/Plugins.py` | `DISABLED_PLUGINS` 禁用清单 |
| `vault/`（默认 `App/Accounts/storage/vault/`） | 五类凭据（见第 4 节），敏感，gitignore |
| `feed/storage/` | Feed 分片、`events_<月>.json`、`sources_state.json`、可选 `sources_config.json` |
| `news/storage/` | `board.json`、`pdyw.json`、`tzgg.json` 归档与健康态 |
| `schedule/storage/` | `zx_schedule_cache.json`、`jwci_schedule_cache.json` |

`PZHUTOOLS_DATA_DIR` 是运行数据总覆盖：凭据 → `$DIR/vault/`，插件 →
`$DIR/plugins/<key>/`；未设置时使用上表默认位置。`PZHUTOOLS_STATIC_DIR` 覆盖前端静态目录
（开发模式）。代码与数据分离：仓库不跟踪任何运行数据。

## 11. 测试状态

```bat
cd /d F:\Project\chongyu\Project\PZHUtools
python -m unittest discover -s Tests -t . -p "*Test.py"
```

当前：**348 tests OK**（2026-12-06 实测，约 5 秒）。测试为每个用例创建独立临时
运行数据目录（`PZHUTOOLS_DATA_DIR`），不触碰真实 vault。

覆盖范围：

- Core：`Paths`（覆盖/校验/插件存储）、`Origin`、`AtomicWrite`/`WallClock`/`Json`。
- Accounts：Vault 槽位与原子读写、CookieStore 格式、DPAPI、SessionRegistry、
  三个 provider 的会话流程、Manager 登录监听与凭据状态。
- Data：三个门面成功/失败映射、`check()` 顺序、课程链接、数据形状。
- Plugin：清单校验与版本拒绝、发现/加载/注册/start-stop、故障隔离、存储隔离、
  禁用清单、跨插件 import 静态扫描、路由快照、Feed 存储/生命周期/轮询/适配器、
  课表回退链、公告存储/刷新。
- Web：登录、待办/消息、课表与公告、Feed 接口的响应形状与错误码。
- 前端静态接线（六页挂载点/脚本函数/导航触发/CSS）。

端到端（2026-12-05）：`python App/Main.py` 启动后实测 `/api/sources`
（学习通 logged_in、智行 ready）、`/api/feed/sources`（消息 20 条、待办 76 条）、
`/api/news`（历史归档）、`/api/plugins`（四插件 loaded）、`/` 与 `/static/app.js` 均 200；
迁移后的 Cookie/token 重启仍有效。

智行扫码（2026-12-06 实测，服务 `python Main.py`）：`POST /api/zx/qr/start`
返回 token 与 `data:image/png;base64,…`（解码为 585×585 PNG）；
`GET /api/zx/qr/poll?token=…` 返回 `done:false` 与「请用企业微信扫码…」；
缺 token/未知 token 均 400；`GET /api/jwci/status` 的 `zx_token_saved` /
`zx_token_saved_time` 与 vault 一致；看板弹窗打开后二维码正常渲染。
真实手机扫码确认后的完整落盘待人工验证。

智行免扫码刷新（2026-12-06 实测，真实 vault Cookie）：`POST /api/zx/refresh`
返回 `{ok:true, token_saved:true, cookie_refreshed:true}`；vault 两个文件
`source` 变 `wecom_sso_refresh`、`saved_time` 更新，新 token（320 字符）经
`GetTeachingWeeks` 验证有效，`/api/schedule?source=zx&refresh=1` 返回实时数据
（daily 138 / weekly 163，cached=false）；前端「免扫码刷新」按钮 toast 与
徽标/hint 联动正常。链路：`RedirectWithUserInfo`（旧 Cookie）→ 302 `SsoUrl`
（服务器填入 userInfo）→ 全新会话得新 Cookie 与 MyCalendar 隐藏域 token。

## 12. 明确未实现 / 已知缺口

- **无鉴权、无 HTTPS**：只监听 127.0.0.1；公网部署前必须先补认证与访问控制。
- **无代理支持**：公告抓取与各登录链路均直连；学校站点不可直连时只能失败并记录。
- **智行 token 续期**：Cookie 未过期时「免扫码刷新」（`/api/zx/refresh`）换 token
  并滚动 Cookie；Cookie 也失效后需「扫码更新」重新扫码。
- **教务登录纯 HTTP**（2026-12-06）：账号密码直接 POST 登录表单，不需要浏览器；
  站点若改为强制验证码，登录明确报错（提示稍后重试），不提供浏览器回退。
- **智行 token 取值依赖页面结构**：token 从 MyCalendar 隐藏域 `accessToken`
  解析（只此一处，内联脚本正则在 2026-12-06 清理中删除）；页面改版导致
  提取失败时只能重新扫码重试，等站方恢复页面结构。
- 前端待办/消息页仍读 `/api/pending`、`/api/messages`，未切到 `/api/feed/items`。
- 课表周锚点（第 1 周周一）需用户填写；错误锚点会让 daily 日期整体偏移。
- 公告抓取失败时保留旧归档，不自动降级到任何镜像或缓存站。
- 单账号模型；多账号与凭据隔离未实现。
- 插件无沙箱；第三方插件分享依赖使用者自行审阅源码。

## 13. 变更记录

- 2026-12-03 V1 落地：迁移三个 Library 库；App 侧建立 Feed 数据层与学习通 Import；
  课表回退链（智行实时 + 教务缓存）；公告 NewsStore + NewsRefresher；20 条 API；
  智行扫码 CLI；前端六页；174 tests。
- 2026-12-05 插件化重构：`App/` 成为应用根，新增 `Core/Accounts/Data/Plugin`；
  四个插件化功能；新增 `Library/zx` 与 `JwciBoot`；删除 `chaoxing/paths.py`，
  DPAPI 迁入 `Accounts/storage`；运行数据迁入 vault 与插件 storage 并更新
  `.gitignore`；删除旧 `App/pzhutools`；测试 174 → 323；
  新增 `Docs/api/` 全套与插件 HowTo/Reference。
- 2026-12-06 智行校园改为看板扫码：`Library/zx/qr_login.py` 纯 HTTP 获取二维码与
  扫码状态、回调写 Cookie；token 从回调链与课表页 HTML 提取；
  新增 `/api/zx/qr/start|poll` 与弹窗前端；`zx-login` CLI 保留兜底；测试 323 → 336。
- 2026-12-06 智行免扫码刷新：破解门户 SSO（`encryptString` XOR+base64url、
  `RedirectWithUserInfo` → `SsoUrl` → MyCalendar 隐藏域 `accessToken`），
  新增 `refresh_login`、`POST /api/zx/refresh` 与前端「免扫码刷新」按钮；
  修复 token 提取（改为解析隐藏域 JSON；旧正则只认 `uqe` 前缀且被 `&quot;`
  实体破坏，已随 2026-12-06 清理删除）；
  token 提取同时用于扫码链路；测试 336 → 341。
- 2026-12-06 移除终端兜底：删除 `zx-login` CLI 与 `Library/zx/login.py`（CDP
  可见浏览器扫码），常量、Cookie/token 写盘与验证并入 `qr_login.py`；
  测试 341 → 339。
- 2026-12-06 测试目录从 `App/Test/` 移至项目根 `Tests/`，与源码分离；
  `Tests/support.py` 继续提供临时运行数据隔离；339 tests OK。
- 2026-12-06 教务登录改为纯 HTTP 为主：新增 `Library/jwci/http_login.py`
  （GET 登录页 → POST `LoginToXk`，`encoded = base64(账号)%%%base64(密码)`，
  失败按 `showMsg` 文本判定）与 `POST /api/jwci/login/http`、连接管理页
  「直接登录（无需浏览器）」；无验证码时直接写入 vault，出现验证码则报错
  并保留 Selenium 可见窗口回退；实测 2026-12-06 登录页无验证码，
  登录成功后课表同步可用；测试 339 → 364。
- 2026-12-06 移除教务 Selenium 回退：删除 `Library/jwci/browser_login.py`、
  vault 的 `profile` 槽位与 `Vault` 目录槽位支持、`/api/jwci/login/start|poll`
  路由与连接管理页「打开登录窗口」入口（按钮改为「登录」）；provider 只保留
  `http`；`requirements.txt` 移除 selenium；测试 364 → 348。
