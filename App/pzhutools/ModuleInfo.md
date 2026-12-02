# ModuleInfo — pzhutools

攀大工具箱应用主模块：Flask 本地看板（127.0.0.1:8768）、Feed 数据层、课表聚合、
校园公告归档与原生 JS 前端。经 `Library/{chaoxing,jwci,pzhunews}` 访问学校侧能力。

语言族：Python（前端为原生 JavaScript，无构建步骤）

## 实际建立的实例

- `Main.py`：唯一入口（MainEntryFile）；默认启动看板，`zx-login` 子命令扫码获取智行 token
- `Src/Boot/`：`WebServer.py`（唯一装配根与全部路由）、`ScheduleService.py`（课表回退链）、
  `ZxLoginBoot.py`（智行扫码 CLI）
- `Src/Application/Usecase/`：`FeedPoller.py`、`NewsRefresher.py`
- `Src/Domain/Service/`：`FeedStore.py`、`FeedEventLog.py`、`FeedSourceRegistry.py`、
  `NewsStore.py`、`AtomicWrite.py`
- `Src/Domain/Value/`：`FeedItem.py`、`FeedLifecycle.py`、`WallClock.py`
- `Src/Import/`：`ChaoxingImport.py`、`ChaoxingSessionImport.py`、`FeedChaoxingInbox.py`、
  `FeedChaoxingTodo.py`、`JwciImport.py`、`PzhuNewsImport.py`、`ZxSchedule.py`
- `Src/Test/`：unittest 套件（174 项），覆盖 Domain/Application/Import/Boot 各层
- `Data/Config/Boot/Program/ServerConfig.py`：进程生命周期常量
- `static/`：`index.html`、`app.js`、`components/`（sidebar/topbar/modals）、
  `pages/`（overview/schedule/tasks/messages/news/connections）、
  `scripts/`（bootstrap/core/clock/overview/schedule/tasks/messages/news/connections/navigation）、
  `styles/`（01–13 分片，`style.css` 汇总导入）

## 运行边界

- 调度线程不在 import 期启动；`Main._run_server()` 显式调用 `start_feed_poller()`
  与 `start_news_refresher()`。
- `Data/` 下登录态、凭据、token 与浏览器 profile 为敏感本地状态，不入库；
  `Data/` 同时保存 Feed 分片、公告归档与课表缓存（可重建）。
- 服务只监听 127.0.0.1，V1 无鉴权；公网部署前必须补认证与访问控制。
