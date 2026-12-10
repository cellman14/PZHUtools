# 公寓外网 / 社区外网（公开站点）

攀枝花学院「社区外网 / 公寓外网」学工系统（成都西华升腾科技，「学工管理系统」产品），
部署在校内内网：

| 项 | 值 |
|---|---|
| 入口 | `http://172.31.129.65/PzhuXGNew/DormitoryWeb/` |
| 服务端 | Microsoft-IIS/7.5 |
| 认证 | 无（公开页面），**L0 公开数据** |
| 接口形态 | 单一 RPC 端点 `POST /api/publicfun/APIFactory`，一次可批量取多个资源 |
| 数据 | 学生社区通知、安全通报、公示、公寓文化/生活等公告 |

站点同时提供 `../Sys/UserLogin.aspx` 登录入口，但公告接口无需登录；
本项目只读公开公告，**不碰登录、不做写入**。

## 数据形态

与 `campus/`（公告栏 / 官网新闻）同为公告类数据，但接口形态不同：

- `campus/` 是 HTML 页面 + CSS 选择器解析；本源是 JSON RPC，直接取结构化字段，
  无需解析 HTML 列表。
- 所有 APIName 走同一个端点，用请求数组里的 `ReqName` 区分返回对象。
- `GetNewsList` 的列表项**已包含完整正文 `Content`**（HTML），无需逐条抓详情；
  `GetNewsInfo` 只在需要上下篇、附件元信息时才调用。
- 正文是 Word 粘贴的 HTML（`MsoNormal` 段落 + `<span>`）；适配器用标准库
  `HTMLParser` 抽纯文本摘要，不依赖 `pzhunews` 的内部模块。
- `InputDate` 是完整 ISO 字符串（`2026-11-24T00:00:00`），不像 `campus/` 列表只有
  `MM/DD`，无需推断年份。

## 频道（NodeNum）

| NodeNum | 频道 | 备注 |
|---|---|---|
| 00980901 | 通知公告 | 学生社区周情况通报等 |
| 00980902 | 公寓文化 | 菜单显示名「社区文化」 |
| 00980903 | 安全通报 | 菜单显示名「社区安全通报」 |
| 00980904 | 公示 | 菜单显示名「公示区」 |
| 00980905 | 公寓生活 | 菜单显示名「社区生活」 |
| 00980906 | 新闻动态 | 首页脚本称「新闻图片轮播」；`GetNewsList` 可取 52 条 |
| 00980907 | 二级 banner | `GetPictureMList` 当前无可用数据，不接入 |

菜单（`GetWebMenu`，`NodeNum="公寓外网菜单"`）给出了 00980901/02/03/04/05
五个频道的展示名与入口 `newslist.html?PNodeNum=<NodeNum>`，可作为频道清单的
权威来源。

## 抓取策略与客户端约定

- 端点单次可批量提交多个请求对象；首页脚本一次取 7 个模块。抓取时同样可批量，
  减少连接数。
- 分页：`PageIndex` 从 1 开始，`PageSize` 自定；返回 `TotalPages` / `TotalItems`。
- 正文已在列表里，`GetNewsInfo` 非必需。批量取整页即可拿到标题 + 正文。
- 无登录、无 Cookie、无 token；但**地址是内网 IP**，仅校园网内可达，与
  `campus/` 的公网站点不同，抓取失败时应视为「不可达」而非账号问题。
- 上游是 IIS 静态 + RPC，没有公开的限速约定；沿用 `pzhunews` 客户端的串行、
  限速、熔断策略即可，不要并发压测校内系统。

## 能力与边界

- 能取到：标题、来源/录入人、完整正文 HTML、发布时间、浏览量、置顶标记、
  附件元信息（名称 + 下载地址）、上下篇 ID。
- 取不到：评论、编辑历史、用户个人数据。
- 附件下载地址是 `api/PublicFun/DownloadFile?downUrl=...&fileName=...`，
  本项目**只记录 URL，不下载**（与 `campus/` 一致）。
- 两个图片接口当前实测返回 `errorCode:0`、`errorMsg:"可为空的对象必须具有一个值。"`，
  疑似上游无数据或接口变动；不要依赖它们，需要图片时从正文 `NewsPic` 字段取。

## 与其它数据源的区别

- 与 `campus/` 一样属于公开 L0 公告，已并入 `ctx.data.news(channel=...)`；
  区别是 JSON RPC 而非 HTML 解析，且在内网。
- 适配器在 `App/Adapters/dormitory/`，频道键带 `dorm-` 前缀：
  `dorm-notice`、`dorm-news`、`dorm-safety`、`dorm-culture`、
  `dorm-publicity`、`dorm-life`。`NewsSource` 汇总两个来源的频道，
  `NewsRefresh` 每 2 小时增量抓取并写入 `news` 表。
- 端点细节见 [`endpoints.md`](endpoints.md)。
