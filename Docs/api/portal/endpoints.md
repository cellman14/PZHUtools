# 学工门户群端点表

> 逆向所得，无官方承诺。三个站点共用一套程序，端点结构相同，仅域名/路径前缀不同。

## 0. 通用约定

| 项 | 值 |
|---|---|
| 主前缀 | `http://172.31.129.65/PzhuXGNew/Website`、`.../PzhuXGNew/StuHelp`、`http://172.31.129.65/PzhuTW/Website` |
| 编码 | UTF-8 |
| 认证 | 无 Cookie / token，公开 |
| 参数形态 | 加密串 `xxxx==.shtml`；列表同时接受明文 `page=N&PNodeNum=<6位频道号>` |
| 详情 | 链接加密且无法从明文构造，只能从列表页 `a[href]` 原样取 |
| 分页 | `div.page` 含「总共有 N 条记录」；末页链接为明文 `?page=N&PNodeNum=...` |
| 抓取策略 | 从首页导航拿频道链接 → 取列表页 → 提取详情链接 → 逐条取详情；串行限速 |

## 1. 列表页（Home/NewsList）

- **GET** `<前缀>/Home/NewsList?page=<n>&PNodeNum=<频道号>`
- 等价加密形式：`/Home/NewsList?<加密串>.shtml`（首页导航给的形式）
- 返回 HTML，关键节点：

| 节点 | 内容 |
|---|---|
| `div.page` | 「总共有 N 条记录」+ 页码链接 |
| `li > a[href*="/Home/Detail"]` | 标题 + 详情链接 |

- 解析规则：
  - 标题：`a` 的文字
  - 详情 URL：`urljoin(列表页, a[href])`，形如 `/Home/Detail?<加密串>.shtml`
  - 总条数：`div.page` 中「总共有 N 条记录」的 N
  - 分页：跟随 `a.pege_box[href]`，或构造明文 `?page=N&PNodeNum=<频道号>`
  - 同页按详情 URL 去重

实测：`Website` 的 `PNodeNum=009806`（学生管理）总 139 条。

## 2. 详情页（Home/Detail）

- **GET** `<列表页提取的 /Home/Detail?<加密串>.shtml>`
- 返回 HTML：

| 字段 | 选择器 / 规则 |
|---|---|
| `title` | `h1` |
| 元信息 | `div.content-head span`，形如「来源/作者：学工部 浏览次数：(8) 发布时间：2026-12-04」 |
| `published_at` | 元信息中提取 `YYYY-MM-DD` |
| `source` / `department` | 元信息中「来源/作者：」后到「浏览次数」前的文本 |
| 正文 | `div.content-detail` 的 HTML，含 `<span style="font-family:...">` |
| 阅读数 | 元信息「浏览次数：(N)」，平台不消费 |

- 错误：加密串无效时返回「消息提示页面」，应视为抓取失败并跳过该条。
- 加密串无法从明文 ID 构造，必须依赖列表页给出的链接。

## 3. 搜索（Home/SearchNews）

- **GET** `<前缀>/Home/SearchNews?page=<n>&title=<关键词>`
- 页面表单 `form[name^="a"]` 的 `action` 指向该端点，`title` 为搜索词。
- 返回同结构列表页，解析规则同第 1 节。
- 关键词需 URL 编码（UTF-8）。

## 4. 图文页（Home/InfoShow）

- **GET** `<前缀>/Home/InfoShow?<加密串>.shtml`
- 用于「部门概况」「组织机构」等固定介绍页；结构与详情页类似
  （`h1` + 元信息 + `div.content-detail`），但通常无需分页。
- 加密串从首页导航提取。

## 5. 资料下载（File/DownloadList）

- **GET** `<前缀>/File/DownloadList?<加密串>.shtml`
- 资料下载列表页，本项目只记录条目 URL，不下载文件。
- 未深入解析分页与字段，待接入时补。

## 6. 频道清单

### 6.1 新学工门户（Website）

| 频道 | PNodeNum / 入口 |
|---|---|
| 部门概况 | `Home/InfoShow?mFVFwRJyKNt6KK63lsE9Gg==.shtml` |
| 思想教育 | `Home/NewsList?DDVGNCAUcUtUAzDWDt5RLw==.shtml` |
| 网络思政 | `Home/NewsList?lBfGgXJb/vKIe3Gl484K7A==.shtml` |
| 学生管理 | `PNodeNum=009806`（首页加密链 `Zy9FkhDDyYia6/Voh4qYcQQ1wRe+CXNeabjipaxmvSc=.shtml`） |
| 规章制度 | `Home/NewsList?SsvgTCG6C7oIE42U2nVYuA==.shtml` |
| 资料下载 | `File/DownloadList?WYxtqaS6DSjHqcnzbiEfYA==.shtml` |

首页还有「学生资助」→ StuHelp、「一站式学生社区」→ DormitoryWeb、
「老学工系统」→ 旧学工网，以及「用户登录」→ workflow 的链接。

### 6.2 学生资助管理中心（StuHelp）

首页导航列出 10 个 `Home/NewsList` 频道：资助动态、信息资讯、国家奖助、
学校奖助、社会奖助、贷款服务、军人服务、保险服务、基层奖补、资助育人。
加密串完整值见该站首页 HTML 的 `<a href>`；抓取时原样提取，勿自行构造。

### 6.3 共青团网站（PzhuTW/Website）

`Home/NewsList` 频道：智慧团建、青年大学习、团代学代、班团一体化、团学组织、
志愿四川、Panda志愿者、综合素质A级证书、筑梦青马、「学四史」专区、团代会、
学代会；`Home/InfoShow` 频道：部门简介、攀大团委、组织机构、基层团委；
另有一个 `File/DownloadList` 下载专区。加密串从首页导航提取。

## 7. 客户端约定与错误判定

| 项 | 值 |
|---|---|
| 去重键 | 建议 `(站点, 频道, 详情URL)` |
| 列表加密串 | 会随请求变化（含分页状态），不要把首页抓到的串长期缓存 |
| 明文分页 | `?page=N&PNodeNum=<频道号>` 实测可用，优先使用 |
| 详情 | 必须原样使用列表页给出的加密链接 |
| 错误页 | 返回「消息提示页面」→ 抓取失败，跳过并记录 |
| 限速 | 沿用 `pzhunews` 串行 + 限速 + 熔断策略 |
| 降级 | 详情失败仅影响该条，不中断频道 |

## 8. 未覆盖

- `File/DownloadList` 的字段与分页。
- 三个站点的详情 ID 明文形式（加密不可逆，未尝试破解）。
- 旧学工网（`PzhuXG/WebSite/Web/Default.html`）是另一套西华升腾静态站，
  不在本目录覆盖范围。
