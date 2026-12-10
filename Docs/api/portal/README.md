# 学工门户群（Website / StuHelp / 共青团）

校内 `172.31.129.65` 上三个**共用同一套 .NET MVC 程序**的公开门户，
与 `dormitory/`（JSON RPC）和 `workflow/`（WebForms 登录）是不同系统。

| 站点 | 入口 | 内容 |
|---|---|---|
| 新学工门户 | `http://172.31.129.65/PzhuXGNew/Website/` | 思想教育、网络思政、学生管理、规章制度、部门概况、资料下载 |
| 学生资助管理中心 | `http://172.31.129.65/PzhuXGNew/StuHelp` | 资助动态、国家奖助、贷款服务、保险服务等 10 个频道 |
| 共青团网站 | `http://172.31.129.65/PzhuTW/Website/` | 智慧团建、青年大学习、志愿四川、团代会等 |

三者均为 **L0 公开数据，无需登录**。登录入口指向 `workflow/` 的办公平台，
本项目不接入。

## 技术形态（与 campus/ 的区别）

- URL 路由：`/Home/NewsList?...`、`/Home/Detail?...`、`/Home/InfoShow?...`、
  `/Home/SearchNews?page=&title=`、`/File/DownloadList?...`。
- 查询参数是**加密串**（`xxxx==.shtml`），但站点同时接受明文：
  `/Home/NewsList?page=2&PNodeNum=009806` 实测可用，便于抓取；
  详情链接的加密串无法从明文构造，只能从列表页原样提取。
- 列表页是 HTML，`li > a` 给出标题与详情链接；分页 `div.page` 含「总共有 N 条记录」
  与各页链接。
- 详情页结构：`h1` 标题、`div.content-head span` 含「来源/作者：… 浏览次数：(N)
  发布时间：YYYY-MM-DD」、`div.content-detail` 正文 HTML。
- 正文是带 `<span style="font-family:...">` 的富文本，与 `campus/` 的 Word HTML
  类似，可复用 `App/Adapters/pzhunews/html_content.py` 的清洗逻辑。

## 数据分级与边界

- 三个站点都是公开门户，L0；可并入 `ctx.data.news(channel=...)`。
- 页面中的「用户登录」链接指向 `Sys/SystemForm/main.htm`，属 `workflow/` L1/L2，
  不因同域而获得任何权限。
- 附件/资料下载只记录 URL，不下载（与 `campus/` 一致）。
- 尚未实现适配器；`NewsSource.py` 已支持多源，接入时按 `dorm-` 前缀约定新增
  频道键即可。

## 端点与字段

见 [`endpoints.md`](endpoints.md)。频道清单来自各站首页导航，是抓取时的入口依据。
