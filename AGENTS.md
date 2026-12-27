# AGENTS.md

本文件面向在本仓库工作的 AI 代理和人类开发者。开始任何改动前，先读完本文件，再读 `Docs/Design/总体设计.md`。

本文件取代仓库旧版的两条约定（「不生成注释」「单元测试为空、请勿测试」）。新的规则见「编码规范」与「测试」。

---

## 1. 项目状态

PZHUtools 正在从「个人校园工具箱」重构为「校园工具平台」。

- 设计已定稿：2026-12-07，见 `Docs/Design/`。
- 目录重排（P0.1）已完成：`App/Kernel`、`App/Adapters`、`App/Capabilities`、
  `App/Runtime` 已就位，导入路径与 `PZHUtools.spec` 已同步。
- SQLite（P0.3）已完成：`Kernel/Sqlite.py` + `Kernel/Schema.py` 提供建库、WAL、
  顺序迁移与备份回滚；`Capabilities/Data/LegacyImport.py` 已把旧 JSON 分片搬进
  `data/pzhutools.db`。
- 能力骨架（P0.4）已完成：`App/Models.py` 落地带 `level` 的统一模型；
  `Capabilities/Accounts/Capability.py` 对外只给 `status` / `providers`；
  `Capabilities/Data/Capability.py` 提供 10 个只读方法，请求路径只读 SQLite
  快照；`Capabilities/Assembly.py` 负责装配。
- 工具运行时（P0.5）已完成：`Runtime/Manifest.py` 的 `ToolManifest` 解析
  `tool.toml`，`Runtime/Context.py` 的 `ToolContext` 按 `[requires]` 构建，
  `Runtime/Loader.py` 的 `ToolRuntime` 负责发现、加载与生命周期，
  `Runtime/Isolation.py` 的 `FaultTracker` 连续失败 5 次停用。
- 工具 SDK（P1.1–P1.6）已完成，业务能力 24 个方法与 UI 14 个方法由
  `Tests/Runtime/ContractTest.py` 冻结。六个内置工具在 `App/BuiltinTools/`
  （grades / timetable / tasks / inbox / news / links），只依赖公开 `Context`，由
  `Tests/Runtime/BuiltinToolsTest.py` 的导入审计守护。
  `Examples/toolbox` 是社区工具示例：声明 `ui = ["iframe"]`，Python 侧空实现，
  页面由 `static/` 承载，宿主在 `/tools/pzhutools/toolbox/` 提供并加 CSP 沙箱
  （见 6.3）。`Examples/hello` 是最小示例，`pzhutools-tool-template/` 可直接复制
  为工具起点；`pzhutools dev <dir>` 提供热重载、临时数据库与终端堆栈（P1.5）。
  已安装的社区工具放 `data/tools/<工具名>/`，`serve` 与内置目录一起扫描；
  考试倒计时是社区工具 `cellman14/exam-countdown`（`data/tools/exam-countdown/`），
  提供首页卡片、手动考试与考前提醒，不再作为内置工具分发。
- 工具入口（P1.11）已完成：清单顶层 `[presentation]`（`label` / `group` /
  `icon` / `order`）只对 `ui = ["iframe"]` 的工具生效，`GET /api/tools` 每项
  新增 `presentation`；前端按状态与清单生成侧边栏入口（每分组最多显示 3 条，
  其余进「更多工具」），新增通用嵌入页 `#tool/<作者>/<工具>` 取代写死 ID 的
  「格式转换」页，旧 `#convert` 兼容重定向。Schema 通用入口与设置分区不在本期
  范围（总体设计 D21）。
- 旧插件系统（P1.4）已删除：`App/Plugin/`、`Runtime/Plugin.py`、旧清单/上下文/
  加载器与 `/api/plugins` 全部移除，仓库只保留工具这一种扩展单元。旧 JSON 分片
  仍可由 `Capabilities/Data/LegacyImport.py` 一次性读入 SQLite。
- Shell（P0.6）已完成：`App/Shell/App.py` 是唯一的 Flask 应用工厂，
  `App/Shell/Routes/` 提供模块划分第 6 节的全部 API，`App/Shell/Origin.py`
  负责本机与配对设备来源校验。`Runtime/Factory.py`、`Kernel/network/Origin.py`
  与旧插件运行时的路由装配均已删除。
- 测试（P0.7）已完成：`Tests/Runtime/LayerBoundaryTest.py` 守护分层依赖、
  Kernel 渠道名与工具隔离；`Tests/Shell/DataLevelTest.py` 守护六个数据端点与
  模型的 `level`，并验证 L2 凭据不出站；`Tests/Core/SqliteTest.py` 守护表、
  索引、唯一约束与迁移回滚；`Tests/Data/` 的适配器夹具测试保留，
  `AdapterParserFixtureTest.py` 覆盖课表与官网公告解析。P1 工具 SDK 已收尾，
  P1.10 刷新收口已完成：`RefreshWorker` 后台写快照，`POST /api/data/refresh`
  供手动触发，测试见 `Tests/Data/RefreshWorkerTest.py` 与
  `Tests/Data/NewsRefreshTest.py`。P2（安装器、registry、商店）未开始。
- **设计文档描述目标状态，是改动的唯一依据。** `Docs/api/` 记录上游接口与逆向事实，
  `Docs/Guides/` 是工具作者契约；两者与实现不一致按 bug 处理。
- 不要在缺少设计文档的情况下扩展架构。先改设计，再改代码。

## 2. 项目一句话

宿主负责连接上游、管理数据、渲染界面、隔离工具；学生用一份清单和几十行 Python 开发工具，通过 Git 分发和协作。

平台对上游严格只读：不发消息、不标已读、不提交作业、不选课。

## 3. 必读顺序

1. `Docs/Design/总体设计.md` — 目标、原则、数据分级、能力层、UI、分发
2. `Docs/Design/模块划分.md` — 目录、模块、接口、数据库、HTTP API
3. `Docs/Design/路线图.md` — 当前阶段与任务
4. 本文件
5. 与任务相关的指南：`Docs/Guides/编写工具.md`、`发布工具.md`、`参与开发.md`

## 4. 目标架构

```
Shell        Web PWA · HTTP API · CLI
  ↓
Tools        内置工具 · 社区工具
  ↓
Runtime      加载 · 权限 · 隔离 · 调度 · 生命周期 · 存储
  ↓
Capabilities accounts · data · http · storage · jobs · notify · ui
  ↓
Kernel       config · log · sqlite · clock · atomic-write
  ↓
Adapters     chaoxing · jwci · zx · pzhunews · dormitory
```

依赖只能向下。工具只能看到 Runtime 递过来的 `Context`。

### 依赖硬规则

以下规则违反即为 bug，必须由测试守护：

- `Kernel` 不导入 `Adapters`、`Capabilities`、`Runtime`、`Tools`、`Shell`。
- `Adapters` 不导入 App 层任何模块，只通过 `Src/Boot/*Boot.py` 暴露能力。
- `Capabilities` 不导入 `Runtime`、`Tools`、`Shell`。
- `Runtime` 不导入 `Tools`、`Shell`。
- `Tools` 只通过 `Context` 使用平台能力，不导入 `Capabilities` 内部实现，不导入 `Adapters`。
- `Shell` 可以调用 `Runtime` 与 `Capabilities`，但不直接调用 `Adapters`。
- 工具之间禁止互相导入。
- 渠道名（`chaoxing`、`jwci`、`zx`、`pzhunews`、`dormitory`）不得出现在 `Kernel` 中。

### 目录约定

- `App/Kernel/` — 配置、日志、SQLite、时钟、原子写
- `App/Adapters/` — 五个上游适配库（chaoxing / jwci / zx / pzhunews / dormitory）
- `App/Capabilities/` — 七个能力
- `App/Runtime/` — 加载、权限、隔离、调度
- `App/Shell/` — Flask 入口、HTTP 路由、CLI
- `App/BuiltinTools/` — 随宿主分发的六个内置工具（grades / timetable / tasks / inbox / news / links）
- `Examples/` — 示例工具，受测试保护；`hello` 是最小可运行示例，`toolbox` 是 iframe 社区工具示例
- `pzhutools-tool-template/` — 工具模板仓库根，含 smoke test 与 CI
- `Tests/` — 测试
- `Docs/` — 文档

`App/Shell/` 已随 P0.6 建立，HTTP 入口在 `App/Shell/App.py`；
内置工具自 P1.4 起运行在 `Runtime` 上，`dev` 模式由 `App/Shell/Cli.py` 提供。
工具是唯一的扩展单元，不存在第二套插件运行时。

社区工具安装到运行数据目录，不进仓库。仓库内只有内置工具与示例。

## 5. 数据规则

| 级别 | 内容 | 工具可见 | 可出站 |
|---|---|---|---|
| L0 公开 | 公告、校历、公开课表模板 | 是 | 是 |
| L1 个人 | 我的课表、待办、消息、成绩 | 只读 | 仅配对设备 |
| L2 凭据 | Cookie、token、账密 | **否** | 否 |

强制要求：

- L2 永不进入 `Context`。工具只能通过 `ctx.accounts.status()` 得到登录状态。
- 新增任何返回数据的接口，必须标注数据级别。
- 工具联网必须走 `ctx.http`；不得在工具内直接使用 `socket`、`requests`、`urllib`。
- 任何日志、异常、审计记录都不得包含 Cookie、token、密码、完整 L1 正文。
- 测试夹具必须是合成数据，不得使用真实账号或真实抓包内容。

## 6. 工具 SDK 规则

### 6.1 起步

```powershell
# 从模板开始（目录名必须等于 id 的工具名部分）
Copy-Item -Recurse .\pzhutools-tool-template .\my-tool
# 改 tool.toml 后启动开发模式；只加载该工具，热重载 .py / tool.toml
python App\Shell\Cli.py dev .\my-tool
# 看最小示例
python App\Shell\Cli.py dev .\Examples\hello
# 列出内置工具
python App\Shell\Cli.py list
```

工具由 `tool.toml` + `main.py` 组成，入口是 `setup(ctx)`。清单 `id` 为
`作者/工具名`（两段均 `[a-z0-9][a-z0-9-]*`），`api` 只能是 `1`，
`version` 必须是语义化版本；目录名必须等于工具名部分，ID 冲突时后扫描者
标记 `invalid`。未知清单字段只记 warning，不拒绝。

### 6.2 能力与预算

```toml
[requires]
data = ["todo"]            # todo/message/schedule/course/exam/grade/news/calendar/...
http = ["example.com"]     # 只写主机名，校外只允许 HTTPS
storage = ["kv"]           # kv / files
jobs = true
notify = true
ui = ["page"]              # page / card / settings / iframe
```

- 能力按清单声明注入。未声明的能力不得出现：访问抛 `CapabilityNotDeclared`。
- `accounts` 隐式提供，只能查登录状态，不能触发登录。
- 业务能力共 24 个公开方法（accounts 2、data 10、http 2、storage 6、jobs 3、
  notify 1）；UI 共 14 个（12 个构造器 + `register_page` / `on_action`）。
  两套预算由 `Tests/Runtime/ContractTest.py` 冻结，新增方法需设计评审。
- `api = 1` 内只允许新增，不允许破坏性修改。破坏性变更必须发布 `api = 2`。

### 6.3 权限与隔离

- 工具不得依赖第三方 Python 包；SDK 只暴露标准库能表达的类型。
- 工具不得写宿主目录、不得读写其他工具目录、不得读 `vault/`；
  持久化只能用 `ctx.storage`，每个工具独占目录。
  kv 单值 64 KB / 总量 1 MB；单文件 10 MB / 总量 100 MB。
- 工具联网必须走 `ctx.http`：域名白名单、HTTPS（本机 HTTP 例外）、
  不跟随重定向、不带宿主 Cookie、响应上限 2 MB；请求与响应都做敏感数据
  扫描，命中即抛 `SensitivePayload`；每次请求写审计日志。
- 定时任务用 `ctx.jobs.daily/every/cron`；`every` 最小 60 秒，单次超时
  60–300 秒，同工具串行，失败按 60×2^(n-1) 秒退避（上限 1800），
  连续 5 次故障工具停用，可用 `POST /api/tools/<id>/enable` 重启。
- UI 使用 Schema，不返回 HTML。页面渲染与动作异常只让本次请求失败
  （422 `tool_error`），宿主继续运行；页面/动作不存在返回 404 `not_found`。
- `ui = ["page"]` 才能 `register_page`；按钮、表单与列表项 `action` 回调自动
  注册为动作，路由为 `POST /api/tools/<id>/action/<name>`，返回
  `{"reload": True}` 表示让前端重新取页面。
- `ui = ["card"]` 允许额外注册名为 `card` 的页面，宿主在首页「今日」为每个
  已启用工具渲染一张卡片；工具箱的开关就是卡片开关，停用后注册被清理、
  卡片消失。卡片与常规页面共用构造器与 `GET /api/tools/<id>/page/card`，
  卡片里的动作由宿主调用并重取卡片。
- 工具箱只提供开关与状态，不提供工具页面入口。工具内容由宿主在对应接入点
  呈现：首页卡片、`links` 的「校内导航」Schema 接入点，以及清单 `[presentation]`
  声明的通用 iframe 工具入口（`#tool/<作者>/<工具>`）；页面路由保留给宿主调用，
  不要在工具箱里另加入口。
- `ui = ["iframe"]` 的工具用自带页面：`static/index.html` 是入口，宿主挂到
  `GET /tools/<作者>/<工具>/<路径>`，响应带 CSP `sandbox`（没有
  `allow-same-origin`），页面读不到宿主 API、Cookie 与存储。只服务 `static/`
  内的文件；未启用、未声明或没有入口一律 404。能用 Schema 表达就不要开 iframe。
  需要进入宿主导航时，在清单顶层加 `[presentation]`（`label` 必填 1–32 字符，
  `group` 取 `campus` / `community` / `platform`，`icon` 只能是宿主内置图标名，
  `order` 0–999）；字段是纯数据，不接受 URL、HTML 或 SVG。非 iframe 工具写了
  只记 warning 并忽略；字段类型或取值非法则清单 `invalid`。

### 6.4 契约与文档

- `api = 1` 的清单字段、能力方法、UI 块以 `Docs/Guides/编写工具.md` 为准；
  发布流程见 `Docs/Guides/发布工具.md`。文档与实现不一致按 bug 处理。
- 工具目录内不放真实凭据、真实抓包与运行数据；测试用合成数据与假 Context。

## 7. 编码规范

- Python 3.11+，公开函数必须带类型标注。
- **公共契约必须有 docstring**：能力方法、Runtime 接口、Adapter Boot、数据模型。docstring 写「做什么、参数、返回、异常」，不写实现细节。
- 内部代码的注释从简，只解释「为什么」，禁止把代码翻译成注释。
- 模块命名沿用存量风格：`App/` 内使用 PascalCase 文件名（如 `FeedStore.py`）；工具目录使用 kebab-case（如 `todo-digest/`），工具内模块使用 snake_case。
- 导入一律使用绝对路径，从 `App` 根开始。
- 禁止裸 `except`；异常必须有类型，并在 Shell 层映射为 HTTP 状态。
- 日志使用结构化字段，必须带 `tool_id` 或 `component`；统一走
  `Kernel.Log.get_logger(component, tool_id=...)`，不要用 `print` 或裸 `logging.getLogger`。
  字段名命中 cookie / token / password / secret / credential / authorization 时自动脱敏。
- 不引入新的运行时依赖，除非在设计中说明理由并获得确认。
- 不提交生成物：`build/`、`dist/`、`__pycache__`、`node_modules/`、`vault/`、工具运行数据。

## 8. 测试

- 改动 `Kernel`、`Capabilities`、`Runtime`、`Adapters` 必须补对应测试。
- 依赖方向、数据分级、权限边界必须有静态或单元测试守护。
- 改动 `Shell` 或前端至少完成一次手动验证，并在 PR 中写明验证步骤。
- 工具模板自带 smoke test；示例工具必须能在 CI 中加载。
- 全量测试（Windows，仓库根目录）：

```powershell
python -m unittest discover -s Tests -t . -p "*Test.py"
```

  文件名统一为 `*Test.py`，默认 `test*.py` 模式发现不到。
- 契约由测试冻结，改 SDK 前先看这些用例：`Tests/Runtime/ContractTest.py`
  （24 业务方法 / 14 UI 方法 / 内置工具清单）、`Tests/Runtime/BuiltinToolsTest.py`
  （禁止导入宿主模块与网络库）、`Tests/Shell/ToolsRouteTest.py`（页面与动作路由状态码）。
- 模板自身的测试：`cd pzhutools-tool-template; python -m unittest discover -s tests -v`。

## 9. 文档

- 契约变更必须同步更新 `Docs/Design/` 与相关 Guide。
- 新增架构决策写入 `Docs/Design/总体设计.md` 的决策记录表。
- 面向工具作者的文档必须包含可运行示例；示例代码必须与 SDK 实际签名一致。
- 文档中的路径、命令必须可复制执行。

## 10. Git 与 PR

- 提交信息使用 `type(scope): summary`，type 取 `feat` / `fix` / `docs` / `refactor` / `test` / `chore`。
- 一个 PR 只做一件事。重构与功能分开。
- PR 描述必须包含：改了什么、为什么、怎么验证、影响哪些能力或数据级别。
- 不提交未完成的占位实现（`TODO`、空函数）到主分支。
- 不 force push 共享分支。

## 11. 安全

- 不读取、不打印、不提交 `vault/` 内容。
- 不实现「绕过登录」「伪造会话」「批量刷接口」类功能。
- 不新增对校方系统的写操作。
- 发现凭据泄露风险时，优先修复并在 PR 中说明，不要静默处理。

## 12. 完成定义

一个改动算完成，需要同时满足：

- [ ] 符合分层与数据规则
- [ ] 公共接口有类型与 docstring
- [ ] 相关测试通过
- [ ] 文档已更新
- [ ] 无凭据、无 L1 正文进入日志或提交
- [ ] PR 描述包含验证步骤

## 13. AI 代理行为准则

- 先读设计，再动手。设计与代码冲突时，以设计为准并指出冲突。
- 不发明能力、字段、路由。需要新接口时，先提出设计变更。
- 不扩大 API 面积。能用现有能力组合实现的，不加新方法。
- 不确定产品意图时先问，不要用「看起来合理」的默认值填空。
- 生成的代码必须能直接运行，不留 `pass`、`NotImplementedError` 或伪代码。
- 修改旧代码时保持行为等价，除非任务明确要求改变行为。
- 不删除看起来「无用」的文件或代码，先确认是否是用户未完成的工作。
