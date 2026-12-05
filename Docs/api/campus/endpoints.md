# 校园公告与要闻端点表

> 逆向所得，无官方承诺。所有示例值均为占位值。

## 1. 公告栏列表（board.pzhu.cn）

- **GET** `https://board.pzhu.cn/?PAGENUM=<page>`
- 另一种形式：`https://board.pzhu.cn/?totalpage=<total>&PAGENUM=<page>`
  （带总页数时站点渲染完整分页条；抓取时两种等价）
- 参数：
  | 参数 | 示例 | 说明 |
  |---|---|---|
  | `PAGENUM` | `1` | 页码，从 1 开始 |
  | `totalpage` | `57` | 可选，总页数；首轮未知可省略 |
- 返回：HTML 表格；每行一条公告
- 解析规则：
  - 遍历 `tr`，取第一个 `a[href*=wbnewsid]`；`wbnewsid=(\d+)` 即 `native_id`
  - 标题：优先 `a[title]`，否则链接文字
  - 部门：`span[class*=columnstyle]`，去掉外层 `[ ]`
  - 列表日期：`span[class*=timestyle]`，仅 `MM/DD`
  - 详情 URL：`urljoin(列表页 URL, href)`，形如 `content.jsp?...&wbnewsid=...`
  - 同页按 `native_id` 去重
- 分页识别：
  - 优先匹配 `totalpage=(\d+)` 取最大值；
  - 否则匹配 `共 N 条` 并按 35 条/页向上取整；
  - 都没有则视为 1 页。
- 错误：响应含 `404|错误提示|页面未找到|not found` 且无 `wbnewsid=` →
  `PzhuParseError("公告栏列表返回错误页")`；解析出 0 条同样视为解析失败。

## 2. 公告栏详情（board.pzhu.cn）

- **GET** `<列表行给出的 content.jsp URL>`，请求头带 `Referer: <列表页 URL>`
- 参数：`wbnewsid=<id>` 等，原样沿用列表页链接，不自行拼装
- 返回：HTML 详情页
- 解析规则：
  | 字段 | 选择器 / 规则 |
  |---|---|
  | `title` | `td[class*=titlestyle]`；缺失时用 `<title>` 并去掉 `- 攀枝花学院公告栏` |
  | `published_at` | `span[class*=timestyle]`，解析 `YYYY-MM-DD` |
  | `author`（写入 `source`） | `span[class*=authorstyle]` |
  | 正文/附件/图片/PDF | 见第 6 节「公共正文抽取」 |
- 错误：错误页且找不到正文节点 → `PzhuParseError`；详情失败在归档层降级为
  `partial`，不阻断同频道其它条目。

## 3. 官网新闻列表（www.pzhu.cn）

- **GET** `https://www.pzhu.cn/index/pdyw.htm`（攀大要闻）
- **GET** `https://www.pzhu.cn/xngg/tzgg.htm`（通知公告）
- 翻页（倒序编号）：
  | 页码 | URL |
  |---|---|
  | 第 1 页 | 频道入口本身（如 `/index/pdyw.htm`） |
  | 第 2 页 | `/{dir}/{name}/{total-1}.htm` |
  | 第 n 页 | `/{dir}/{name}/{total+1-n}.htm` |
  | 最后一页 | `/{dir}/{name}/1.htm` |

  其中 pdyw 的 `dir=index,name=pdyw`，tzgg 的 `dir=xngg,name=tzgg`。
- 返回：HTML；列表在 `ul.xw-list li`
- 解析规则：
  - 链接必须含 `/info/`；`/info/([^/]+)/(\d+)\.htm` → `native_id = "<目录>/<数字>"`
  - 标题：`a[title]`，缺失时 `.xw-list-tt`
  - 日期：`.tz-date`，格式「日 年.月」，如 `22 2026.10`（日在前）
  - 摘要：`.xw-list-p`
  - 同页按 `native_id` 去重
- 分页识别：
  - `_simple_list_gotopage_fun\((\d+)` 或 `id="u14_goto"` 附近数字；
  - 都没有则视为 1 页。
- 错误：错误页且无 `/info/` → `PzhuParseError`；0 条视为解析失败。

## 4. 官网新闻详情（www.pzhu.cn）

- **GET** `<列表行给出的 /info/...htm URL>`，`Referer: <列表页 URL>`
- 解析规则：
  | 字段 | 选择器 / 规则 |
  |---|---|
  | `title` | `h1.article-tt`，其次 `h2.article-tt2`，最后 `<title>`（去掉 `- 攀枝花学院官网`） |
  | 元信息 | `.article-sm` 整段文本 |
  | `published_at` | 从元信息中解析 `YYYY-MM-DD` / `YYYY年M月D日` |
  | `source` / `author` | 元信息中的 `来源：… 作者：…`（作者可缺失） |
  | 正文/附件/图片/PDF | 见第 6 节「公共正文抽取」 |
- 错误：错误页且找不到正文节点 → `PzhuParseError`。

## 5. 日期解析约定

| 场景 | 输入示例 | 规则 |
|---|---|---|
| board 列表 | `12/05` | `MM/DD`；候选日期比「今天+1 天」还晚则归上一年；`date_estimated=true` |
| 两站详情 | `2026-12-05` / `2026年12月5日` | 取第一个完整年月日 |
| www 列表 | `22 2026.10` | 日在前：`day year.month`；也兼容 `2026.10 22` |

统一输出 `YYYY-MM-DD`；需要排序时再转北京时间毫秒时间戳（`date_to_ts`，固定
UTC+8，不依赖主机时区）。

## 6. 公共正文抽取（html_content.py）

所有详情共用同一套抽取逻辑：

- 正文容器（按序尝试）：`#vsb_content` → `.v_news_content` → `.article-p` →
  `div[class*=contentstyle]`。
- 附件：
  - 来源：正文容器、`.article-p`、`span[class*=attachfont]` 内的 `<a>`；
  - 判定：URL 含 `download.jsp`，或扩展名属于
    `pdf/doc/docx/xls/xlsx/ppt/pptx/zip/rar/7z/txt/csv`；
  - `download.jsp` 的真实类型看链接文字；
  - 图片扩展名（`jpg/jpeg/png/gif/bmp/webp/svg`）会归入 `images` 而不是附件。
- 图片：`img` 的 `data-src` / `orisrc` / `src`；跳过 `data:`；过滤
  `/filetypeimages/` 与 `/images/icon_` 图标。
- 嵌入 PDF：
  - `showVsbpdfIframe("....pdf")` 或 `<iframe src="...pdf">` → `pdf_url`；
  - 与 PDF 重复的附件链接会被移除；
  - CMS 注入的「下载 PDF 阅读器」提示文字会被剥离。
- `status` 判定顺序：
  1. 正文清洗后非空 → `ok`
  2. 否则有 `pdf_url` → `pdf_only`
  3. 否则有附件 → `attachment_only`
  4. 否则 → `empty`

## 7. 客户端行为约定

| 项 | 值 |
|---|---|
| User-Agent | Chrome 126 桌面 UA + `PzhuScraper/1.0` 后缀 |
| 默认请求头 | `Accept: text/html,...`、`Accept-Language: zh-CN,...`、`Connection: keep-alive` |
| 请求间隔 | 0.5s（按上次响应结束时间）+ 0–0.2s 抖动，串行 |
| 超时 | 连接 10s / 读取 25s |
| 重试 | GET 的 429/5xx 最多 3 次，`Retry-After` 封顶 60s |
| 熔断 | 连续 12 次连接失败或 429/5xx，本次进程内不再请求 |
| 编码 | UTF-8（BOM 兼容）→ gb18030 兜底 → UTF-8 替换 |
| 归档 | 每频道 `<storage>/<channel>.json`，去重键 `native_id`，最多 600 条 |
