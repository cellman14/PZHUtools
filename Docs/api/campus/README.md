# 校园公告与要闻（公开站点）

覆盖两个无需登录的攀枝花学院站点：

| 站点 | 内容 | 入口 |
|---|---|---|
| `board.pzhu.cn` | 公告栏（全校通知） | 首页列表 + `content.jsp` 详情 |
| `www.pzhu.cn` | 官网「攀大要闻」（pdyw）与「通知公告」（tzgg） | 频道列表 + `/info/` 详情 |

两个站点都是公开页面：**无凭据、无 Cookie、无 token**。本项目对它们只读，
请求频率受客户端限速约束，不构成登录数据源。实现位于 `App/Adapters/pzhunews/`，
唯一入站面是 `Src/Boot/PzhuNewsBoot.py`；`Capabilities/Data` 消费它并写入
SQLite 快照，内置工具 `news` 只经 `ctx.data.news()` 读取。

## 站点角色与数据形态

- `board.pzhu.cn` 列表每页 35 条，按页号 `?PAGENUM=N` 正序翻页；列表日期只有
  `MM/DD`，**没有年份**。详情页才有完整日期，因此列表阶段按「未来日期归上一年」
  推断年份并标记 `date_estimated = true`。
- `www.pzhu.cn` 是 Visual SiteBuilder 建站，列表分页是**倒序编号**：第 1 页是最新，
  第 2 页的 URL 是 `/{dir}/{name}/{total-1}.htm`，最后一页是 `/1.htm`。
- 两个站点详情正文都可落在 `#vsb_content`（备选 `v_news_content` / `article-p` /
  `div[class*=contentstyle]`）。正文可能是 HTML 文本、嵌入 PDF 或仅附件。

## 抓取策略（客户端约定）

`App/Adapters/pzhunews/http_client.py` 的 `HttpClient` 是唯一出口：

- **串行、限速**：默认请求间隔 `0.5s`（按上一次响应结束时间计算）+ `0–0.2s` 抖动；
  不并发。校园站不是压测目标。
- **重试**：429 / 5xx 最多重试 3 次，退避系数 0.8，尊重 `Retry-After`（封顶 60s），
  只对 GET 生效。
- **熔断**：连续 12 次连接失败或 429/5xx 后本次运行不再发请求，抛
  `PzhuConnectionError`；继续逐条重试只会延长封禁。
- **超时**：连接 10s、读取 25s。
- **编码**：UTF-8（含 BOM）优先，`gb18030` 兜底；错误页按
  `404|错误提示|页面未找到|not found` 识别。
- **增量**：`RefreshWorker` 每轮每频道最多抓 2 页；整页都已存在即停止。
  详情失败不中断频道抓取，该条目降级为 `partial` 并在下一轮重试。

## 抓取完整度（status）

`status` 表示正文抓取的完整度，不是站点的业务状态。合并归档时按等级只升不降：

| status | 等级 | 含义 |
|---|---|---|
| `partial` | 0 | 详情抓取失败，仅保留列表元数据（下轮重试） |
| `list_only` | 0 | 显式 `--no-details`，未访问详情 |
| `empty` | 1 | 详情页无正文、无附件、无 PDF |
| `attachment_only` | 1 | 正文为空，但存在附件 |
| `pdf_only` | 2 | 正文以嵌入 PDF 形式存在 |
| `ok` | 3 | 正常文本正文 |

去重键为 `(site, channel, native_id)`；`partial` 不会覆盖已有正文。数据落在
SQLite 的 `news` 表（`data/pzhutools.db`，可重建），详情正文、附件、图片与 PDF
链接写在同一行的 `content_text` / `attachments` / `images` / `pdf_url` 列；
宿主刷新时按列表条目补抓详情，学生社区列表已有摘要，不逐条抓详情。

## 能力与边界

- 能取到：标题、详情 URL、发布日期、部门/来源/作者、正文文本、图片 URL、
  附件列表（名称/URL/扩展名）、嵌入 PDF URL。
- 取不到：阅读数、评论、置顶标记、编辑历史；列表摘要只有官网新闻频道有。
- 附件与图片**只记录 URL，不下载**；外链可能失效或被站方迁移。
- 站方改版会导致解析失败（`PzhuParseError`）。改版时先修解析器，再回来更新
  [`endpoints.md`](endpoints.md)。

## 与其它数据源的区别

- 属于 `Capabilities/Data` 门面的 L0 数据：公告公开、无凭据，由适配器抓取后
  写入 SQLite，工具只读 `ctx.data.news()`。
- 不涉及 Accounts/vault；失败只影响公告数据，不影响登录态。
- 与学习通/教务/智行一样，全部端点已在 [`endpoints.md`](endpoints.md) 中给出
  方法、URL、参数、字段与错误语义；示例均为占位值。
