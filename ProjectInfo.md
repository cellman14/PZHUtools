# ProjectInfo — PZHUtools（攀大工具箱）

面向攀枝花学院的校园工具箱：学习通待办与消息、课表聚合（智行 + 教务）、校园公告与要闻。
本地优先（127.0.0.1），准备开源协作；建站部署留待后续迭代。

## ProjectSpace: ProductProjectSpace
- ProjectDirectory: `PZHUtools/`（本目录）

## 子实例
- `App/` → AppModuleSpace / ModuleDirectory `pzhutools`（应用主模块：Flask 看板 + Feed 数据层 + 原生前端）
- `Library/chaoxing/` → LibraryModuleSpace / ModuleDirectory `chaoxing`（学习通库；迁移自 chaoxingtodo）
- `Library/jwci/` → LibraryModuleSpace / ModuleDirectory `jwci`（教务库；迁移自原项目）
- `Library/pzhunews/` → LibraryModuleSpace / ModuleDirectory `pzhunews`（校园公告/要闻库；抽取自原项目 Tool/PzhuScraper）
- `Docs/` → ProjectDocDirectory（Tutorial/HowTo/Reference/Explanation）
- `ProjectInfoFile`：本文件；发布元文件：`README.md`、`LICENSE`（MIT）、`.gitignore`

## 当前实现状态
- 2026-12-03 V1 落地：学习通待办与消息（Feed 数据层 + 登录）、课表聚合（智行实时 + 教务缓存回退）、
  校园公告与要闻（board/www 两站）已可用；六页前端（总览/课表/待办/消息/公告/连接）完成；
  174 tests OK。成绩、浏览器转换工具箱、QQ/Agent 不在范围内。
- 运行入口：`App/pzhutools/Main.py` → `Boot.WebServer`（唯一装配根）→ 本地看板 `127.0.0.1:8768`。
- 维护文档：`Docs/Reference/CurrentStatus.md`（架构与接口）、`Docs/Reference/SystemRequirements.md`
  （需求积累）、`Docs/HowTo/运行与登录.md`（操作）、`Docs/Explanation/迁移与回退取舍.md`（取舍）。

## 外部依赖（系统外事实）
- `chaoxing.com`：学习通（登录态、待办、消息数据来源；不隶属本项目）
- `jwci.pzhu.cn`：学校教务系统（理论/实验课表；验证码登录）
- `zx.pzhu.cn`：智行校园（课表事件；Bearer token 经企业微信扫码换发）
- `board.pzhu.cn` / `www.pzhu.cn`：校园公告与要闻公开站点（无需登录，结构与访问策略由站方决定）
