# 公寓外网 / 社区外网端点表

> 逆向所得，无官方承诺，随时可能改版。示例中的 IP 与 ID 来自实际页面，非凭据。
> 文档与代码冲突时以 `App/Adapters/` 下的实现为准。

## 0. 通用协议

所有业务接口共用单一端点：

- **POST** `http://172.31.129.65/PzhuXGNew/DormitoryWeb/api/publicfun/APIFactory`
- `Content-Type: application/json`
- 请求体是 **JSON 数组**，一次调用可批量取多个资源（首页脚本一次取 7 个模块）：

```json
[
  {"APIName":"GetNewsList","ReqName":"notice","NodeNum":"00980901","PageIndex":"1","PageSize":"3"},
  {"APIName":"GetNewsInfo","ReqName":"newsInfo","NodeNum":"00980901","Id":"2989"}
]
```

请求对象字段（来自 `Scripts/js/dataarray.js` 的 `defaultSetting`）：

| 字段 | 示例 | 说明 |
|---|---|---|
| `APIName` | `GetNewsList` | 接口名，见下列各节 |
| `ReqName` | `notice` | 自定义返回键名，结果挂在 `items.<ReqName>` 下 |
| `NodeNum` | `00980901` | 频道编号（菜单类接口传菜单名） |
| `PageIndex` | `1` | 页码，从 1 开始；默认 `1` |
| `PageSize` | `10` | 每页条数；默认 `10` |
| `Id` | `2989` | 仅 `GetNewsInfo` 使用 |

响应统一信封：

```json
{"errorCode":1,"errorMsg":null,"items":{"notice":{...}}}
```

- `errorCode == 1` 成功；`== 0` 失败，`items` 为 `null`，`errorMsg` 给出原因。
- 批量请求中若某个子请求失败，实测会影响 `errorCode`（见第 5 节图片接口）；
  客户端应把「信封失败」与「单资源缺失」都当作该次抓取失败处理。

## 1. 频道列表（GetNewsList）

- `APIName=GetNewsList`，`NodeNum=<频道号>`，`PageIndex`，`PageSize`
- 返回 `items.<ReqName>`：

| 字段 | 含义 |
|---|---|
| `CurrentPage` / `TotalPages` | 当前页 / 总页数 |
| `TotalItems` / `ItemsPerPage` | 总条数 / 每页条数 |
| `NodeName` | 频道显示名（如「通知公告」） |
| `Items` | 公告数组 |

`Items[]` 字段：

| 字段 | 示例 | 映射到 `News` |
|---|---|---|
| `Id` | `2989` | `native_id`；归档 `id` 为 `<channel>:<Id>`，如 `dorm-notice:2989` |
| `NewsTitle` | 学生社区第11周情况通报 | `title` |
| `NewsFrom` | `陈红` | `department` |
| `InputUser` | `陈红` | 同上，可选 |
| `InputDate` | `2026-11-24T00:00:00` | `published_at`（ISO，可直接用） |
| `PNodeNum` | `00980901` | 对应频道键 `dorm-notice` |
| `Content` | `<p class="MsoNormal">...` | `summary`（须去 HTML 标签） |
| `NewsPic` | `""` | 图片 URL，常为空 |
| `ClickBate` | `2` | 阅读数（平台不消费） |
| `IsTop` | `"0"` | 置顶标记（平台不消费） |
| `SystemId` | `98cfaadd-...` | 系统内部 ID |

- **列表项已含完整正文 `Content`**，无需逐条抓详情。
- 实测各频道条数：通知公告 134、新闻动态 52、安全通报 118、社区文化 108、
  公示 217、社区生活 104。

## 2. 公告详情（GetNewsInfo）

- `APIName=GetNewsInfo`，`NodeNum=<频道号>`，`Id=<公告 ID>`
- 返回 `items.<ReqName>`：

| 字段 | 含义 |
|---|---|
| `Items` | 正文对象，字段与第 1 节 `Items[]` 一致（含 `Content`） |
| `NodeName` | 频道显示名 |
| `Pre_Id` / `Pre_Title` | 上一篇 |
| `Next_Id` / `Next_Title` | 下一篇；末篇时 `Pre_Id` 为 `null` |
| `FileInfos` | 附件数组 |

`FileInfos[]`：

| 字段 | 含义 |
|---|---|
| `AddressThing` | 附件显示名 |
| `Address` | 下载地址，形如 `api/PublicFun/DownloadFile?downUrl=News\...docx&fileName=...` |

本项目只记录 `Address` URL，不下载附件。

详情接口在下列场景才有必要调用：需要上下篇导航、需要附件元信息，或列表 `Content`
被截断时。常规归档可只用 `GetNewsList`。

## 3. 菜单（GetWebMenu）

- `APIName=GetWebMenu`，`NodeNum="公寓外网菜单"`
- `items.<ReqName>.Items[]`：

| 字段 | 示例 |
|---|---|
| `Id` | `121` |
| `LinkName` | `通知公告` |
| `LinkUrl` | `newslist.html?PNodeNum=00980901` |
| `NumNo` / `OtherNum` | 排序号 |
| `PNodeNum` | `公寓外网菜单` |

菜单列出的频道：首页、通知公告(00980901)、社区文化(00980902)、社区生活(00980905)、
公示区(00980904)、社区安全通报(00980903)、用户登录(`../Sys/UserLogin.aspx`)。

可作为频道清单的权威来源；「用户登录」项不属公开公告，抓取时忽略。

## 4. 图片接口

| APIName | NodeNum | 实测结果 |
|---|---|---|
| `GetNewsListPic` | `00980902` | 85 条（比 `GetNewsList` 少 23 条） |
| `GetNewsListPic` | `00980906` | 47 条（比 `GetNewsList` 少 5 条） |
| `GetPictureMList` | `00980907` | 当前无可用数据 |

`GetNewsListPic` 只返回带图条目，数量少于 `GetNewsList`；归档要完整列表时
用 `GetNewsList`。`GetPictureMList` 前端仍会调用，但当前不接入。

## 5. 前端页面与参数加密（仅供理解，抓取不需要）

| 页面 | 用途 | 脚本 |
|---|---|---|
| `index.html`（即目录根路径） | 首页，`home.js` 一次批量取 7 个模块 | `Scripts/js/home/home.js` |
| `newsDetail.html?PNodeNum=<加密>&Id=<加密>` | 公告详情 | `Scripts/js/detail/news-detail.js` |
| `NewsList.html?PNodeNum=<加密>` | 频道列表与分页 | `Scripts/js/detail/news-list.js` |

三个页面都返回 200；链接参数用 `urlParamEncry` 加密，但 API 端点不需要它。

前端把 URL 参数用 `urlParamEncry`（`base64.js`）加密后再跳转，但 **API 端点收明文
`NodeNum` 与 `Id`**，抓取时直接用明文即可，无需复现加密。

## 6. 客户端约定与错误判定

| 项 | 值 |
|---|---|
| 认证 | 无 Cookie / token；公开接口 |
| 网络 | 内网 IP，仅校园网可达；不可达时按连接失败处理 |
| 批量 | 建议一次提交多个请求对象，减少连接 |
| 分页 | `PageIndex` 从 1 开始；`TotalPages` 为 0 或 items 为空即结束 |
| 去重键 | `(频道, Id)`；`news.id = <dorm-channel>:<Id>`，如 `dorm-notice:2989` |
| 错误 | `errorCode != 1` → 本次抓取失败，记录 `errorMsg`，不写入归档 |
| 正文清洗 | 标准库 `HTMLParser` 抽纯文本；正文是 `MsoNormal` HTML |
| 限速 | 沿用 `pzhunews` 客户端的串行 + 限速 + 熔断，不并发压测校内系统 |

## 7. 未确认项

- `00980907` 二级 banner 的数据形态未确认，`GetPictureMList` 当前无可取数据。
- `GetWebMenu` 中「用户登录」指向 `../Sys/UserLogin.aspx`，本项目不接入。
- 适配器落地在 `App/Adapters/dormitory/`，六个栏目已并入 `ctx.data.news`；
  详情页与附件接口未接入，需要正文时打开 `newsDetail.html` 链接。
