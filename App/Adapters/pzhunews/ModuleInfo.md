# ModuleInfo — pzhunews

攀枝花学院公开站点抓取库（无需登录），抽取自原项目的 Tool/PzhuScraper：

- `http_client`：限速、重试、熔断的串行 HTTP 客户端（`HttpClient`）
- `html_content`：正文/附件/图片/PDF 抽取（Visual SiteBuilder `#vsb_content`）
- `board`：公告栏 `board.pzhu.cn` 列表（35 条/页）与详情解析
- `news`：官网 `www.pzhu.cn` 攀大要闻（pdyw）/ 通知公告（tzgg）列表与详情解析
- `pzhu_time`：固定 Asia/Shanghai 的日期解析与毫秒时间戳
- `pzhu_item`：条目值对象 `PzhuItem`/`Attachment`、抓取完整度状态与校验
- `Src/Boot/PzhuNewsBoot.py`：唯一跨模块入站表面（BootFile），提供频道枚举、
  `fetch_list_page` / `fetch_detail` 分发与公开 API re-export

语言族：Python

本模块不运行、不落盘、不持有 Web 路由；归档存储与抓取调度由 App 侧负责。
