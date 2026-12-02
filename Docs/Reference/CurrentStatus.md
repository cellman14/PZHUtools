# 攀大工具箱当前项目状态

> 更新：2026-12-03（V1 落地：学习通待办与消息、课表聚合、校园公告；六页前端；174 tests OK）。
> 本文是维护入口：架构、目录职责、接口、数据文件与测试状态都在这里；
> 需求事实见 `SystemRequirements.md`，操作步骤见 `Docs/HowTo/运行与登录.md`，
> 取舍原因见 `Docs/Explanation/迁移与回退取舍.md`。

## 1. 运行架构

```text
Main.py（App/pzhutools）
  ├─ （默认）启动看板
  │    └─ Boot.WebServer（唯一装配根：Flask app + 各对象构造与注入）
  │         ├─ Flask 看板 + HTTP API（127.0.0.1:8768，20 条 /api 路由 + / + /static/*）
  │         ├─ Application/Usecase/FeedPoller     ← Feed 源拉取调度（学习通待办/消息）
  │         ├─ Application/Usecase/NewsRefresher  ← 校园公告定时抓取（30 分钟/轮）
  │         ├─ Domain/Service/FeedStore           ← 统一条目存档（写入合并 0.5s）
  │         ├─ Domain/Service/FeedEventLog        ← Feed 事件日志
  │         ├─ Domain/Service/FeedSourceRegistry  ← 源注册与健康态（退避封顶）
  │         ├─ Domain/Service/NewsStore           ← 公告按频道 JSON 归档
  │         └─ Boot/ScheduleService               ← 课表回退链与缓存读写（不依赖 Flask）
  └─ zx-login：企业微信扫码换取智行校园 Bearer token（Boot/ZxLoginBoot.py）
```

启动：`cd App/pzhutools && python Main.py`，浏览器打开 `http://127.0.0.1:8768`。
`HOST`/`PORT` 可用 `PZHUTOOLS_HOST`/`PZHUTOOLS_PORT` 覆盖；`PZHUTOOLS_OPEN_BROWSER=1` 自动开浏览器。

调度线程不在 import 期启动：`Main._run_server()` 显式调 `start_feed_poller()` 与
`start_news_refresher()`。Flask 以 `threaded=True` 运行；Feed 写合并与 NewsStore 写各自持锁。

## 2. 目录职责

| 位置 | 放什么 | 不放什么 |
|---|---|---|
| `Src/Application/Usecase/` | FeedPoller（拉取调度）、NewsRefresher（公告刷新编排） | Flask/HTTP 细节 |
| `Src/Domain/Value/` | FeedItem、FeedLifecycle、WallClock 等值对象与纯函数 | 文件 IO |
| `Src/Domain/Service/` | FeedStore、FeedEventLog、FeedSourceRegistry、NewsStore、AtomicWrite | 路由与文案 |
| `Src/Import/` | 第三方世界的封装：Chaoxing（登录/课程/待办/消息）、Jwci（Selenium 登录/课表）、ZxSchedule（智行 token/课表）、PzhuNews（频道抓取）、Feed 适配器 | 自己的业务编排 |
| `Src/Boot/` | WebServer（装配 + 路由）、ScheduleService（课表回退链）、ZxLoginBoot（扫码 CLI） | 领域规则 |
| `Src/Test/` | unittest 全量套件（174 项） | — |
| `static/` | index.html + components/pages/scripts/styles；bootstrap.js 片段加载后单闭包合并 | 构建产物 |
| `Data/Config/Boot/Program/` | ServerConfig.py（进程生命周期常量） | 运行期数据 |

跨模块：`Library/chaoxing`、`Library/jwci`、`Library/pzhunews` 为冻结库（不运行、不持路由），
App 侧 Import 层经各库 `Src/Boot/*Boot.py` 使用；库内细节见各库 `ModuleInfo.md`。

## 3. 课表链路（`Boot/ScheduleService.query_schedule`）

回退顺序固定为 **智行实时 → 智行缓存 → 教务缓存**，输出形状
`items = {theory, experimental, daily, weekly}`（与原项目面板一致）：

- **智行实时**：读 `Data/zx_token.json` 调 `zx.pzhu.cn` 学期事件接口；成功即写
  `zx_schedule_cache.json`（空 rows 不覆盖上次成功缓存）。事件按五段权威大节表
  （01-02/03-04/05-06/07-08/09-10）展开 weekly，daily 保留原始时间与合并大节。
- **智行缓存**：实时失败（token 过期、断网、接口异常）时回退，`cached=true`，`error` 带实时失败原因。
- **教务缓存**：仅当 `jwci_schedule_cache.json` 有最近成功学期时回退；daily 需周锚点，
  缺 `week1_monday` 时 daily 为空、weekly 不受影响。
- **旁路**：`source=jwci` 完全不碰智行，只读教务缓存；无缓存返回 502。
- `refresh=1` 先清智行缓存再拉实时（仅影响智行链路）。

教务同步（连接管理页触发）：`POST /api/jwci/sync` → Selenium 已保存 Cookie 拉取理论+实验课表 →
写缓存。学期缺省时沿用最近缓存学期，两者皆无则 400。

## 4. 公告链路（NewsStore + NewsRefresher）

- 三频道：`board`（board.pzhu.cn 公告栏）、`pdyw`（www.pzhu.cn 攀大要闻）、
  `tzgg`（通知公告）；每频道一个 JSON：`Data/news/<channel>.json`，原子写。
- 合并规则：去重键 `native_id`；按抓取完整度 rank 守卫（partial/list_only 0 <
  empty/attachment_only 1 < pdf_only 2 < ok 3），低完整度不回退已有正文；
  `first_seen` 保留首次时间；每频道最多 600 条按发布时间倒序截断。
- 刷新纪律：单 daemon 线程，启动后先等 15s 再做首轮，之后每 30 分钟一轮；
  手动 `POST /api/news/refresh` 异步触发，执行中返回 `started=false`；
  单频道失败只记该频道 `last_error`，不外溢；`known_ids(exclude_partial=True)` 让
  partial 条目下轮重试。首轮与手动触发共用同一互斥锁（同进程单飞）。

## 5. 学习通链路（Feed 数据层）

- 登录：连接管理页扫码（`/api/qr/start` + `/api/qr/poll`）或账号密码
  （`POST /api/login/password`），Cookie 存 `Data/chaoxing_cookies.json`。
- 源注册表（`FeedSourceRegistry`）注册 `chaoxing:todo` 与 `chaoxing:message` 两个拉取源，
  间隔 3600s/1800s；健康态持久化在 `Data/feed/sources_state.json`，失败指数退避封顶。
- FeedPoller 每 30s tick，claim 互斥防重入；拉取结果入 `FeedStore`
  （`<channel>_<kind>_<月>.json` 分片，写入合并 0.5s），事件入 `FeedEventLog`。
- 读接口：`GET /api/feed/sources|items|events`，手动拉取
  `POST /api/feed/sources/{key}/pull`；前端待办/消息页读 `/api/pending`、`/api/messages`。

## 6. HTTP API（本机 127.0.0.1，无登录态）

| 组 | 路由 |
|---|---|
| 页面 | `GET /`、`/static/*`、`GET /api/time` |
| Feed | `GET /api/feed/sources` `GET /api/feed/items` `GET /api/feed/events` `POST /api/feed/sources/{key}/pull` |
| 学习通 | `GET /api/pending` `GET /api/messages` `POST /api/login/password` `POST /api/qr/start` `GET /api/qr/poll` |
| 课表 | `GET /api/schedule?source=&refresh=` |
| 教务 | `GET /api/jwci/status` `POST /api/jwci/login/start` `GET /api/jwci/login/poll` `DELETE /api/jwci/credentials` `POST /api/jwci/sync` |
| 公告 | `GET /api/news/sources` `GET /api/news?channel=&limit=` `POST /api/news/refresh` |

约定：错误一律 JSON `{ok:false,error}`；`/api/schedule` 对非法 source 返回 400。

## 7. 配置与数据文件

| 文件 | 内容 |
|---|---|
| `Data/Config/Boot/Program/ServerConfig.py` | 端口、Cookie 文件名、轮询间隔、缓存文件名等常量 |
| `Data/chaoxing_cookies.json` | 学习通登录态（敏感，gitignore） |
| `Data/jwci_cookies.json`、`jwci_credentials.bin`、`jwci_browser_profile/` | 教务登录态与 DPAPI 凭据（敏感，gitignore） |
| `Data/zx_token.json`、`zx_cookies.json` | 智行校园 token 与扫码 Cookie（敏感，gitignore） |
| `Data/zx_schedule_cache.json` | 智行上次成功课表（回退用） |
| `Data/jwci_schedule_cache.json` | 教务按学期课表缓存（`semesters.<学期>.{updated_at,week1_monday,theory,experimental,weekly}`） |
| `Data/feed/` | Feed 分片、`events_<月>.json`、`sources_state.json` |
| `Data/news/<channel>.json` | 公告归档 + `last_attempt`/`last_error` 健康态 |

## 8. 测试状态

```bat
cd /d F:\Project\chongyu\Project\PZHUtools\App\pzhutools
python -m unittest discover -s Src/Test -t Src -p "*Test.py"
```

当前：**174 tests OK**（2026-12-03 实测，<2 s）。必须带 `-t Src`：只写 `-s Src/Test`
会把 `Src/Test` 插入 `sys.path` 遮蔽 `Src/Import`。

覆盖范围：Feed 数据层（store/lifecycle/registry/poller/API/退避/物理清除）、
学习通 Import 映射、课表（智行事件映射、缓存校验、三级回退链、教务同步）、
公告（NewsStore 合并守卫/截断、NewsRefresher 单飞与频道隔离、公告 API）、
教务登录 API 参数整形、前端静态接线（六页挂载点/脚本函数/导航触发/CSS）。

本地端到端（2026-12-03）：六屏渲染与频道筛选、教务状态面板、数据源面板实测通过；
控制台仅有预期网络错误（无登录态时 `/api/pending` 401、`/api/messages` 401、
`/api/schedule` 502）。公告三频道当日 `WinError 10061` 直连失败，各频道正确记录
`last_attempt`/`last_error`，刷新编排本身正常（环境网络问题，非代码缺陷）。

## 9. 明确未实现 / 已知缺口

- **无鉴权、无 HTTPS**：只监听 127.0.0.1；公网部署前必须先补认证与访问控制。
- **无代理支持**：公告抓取与各登录链路均直连；学校站点不可直连时只能失败并记录。
- **智行 token 手动续期**：`python Main.py zx-login` 扫码换 token，无免扫码刷新。
- **教务登录需人工验证码**：Selenium 可见窗口；凭据自动填表，验证码留给用户。
- 前端待办/消息页仍读 `/api/pending`、`/api/messages`，未切到 `/api/feed/items`。
- 课表周锚点（第 1 周周一）需用户填写；错误锚点会让 daily 日期整体偏移。
- 公告抓取失败时保留旧归档，不自动降级到任何镜像或缓存站。

## 10. 变更记录

- 2026-12-03 V1 落地：项目从原项目/chaoxingtodo 复制改造（原项目保留）。
  迁移三个 Library 库；App 侧建立 Feed 数据层与学习通 Import；移植课表回退链
  （智行实时 + 教务缓存）；实现公告 NewsStore + NewsRefresher；WebServer 20 条 API；
  智行扫码 CLI；前端六页（总览/课表/待办/消息/公告/连接）；新增 43 项测试至 174 项。
