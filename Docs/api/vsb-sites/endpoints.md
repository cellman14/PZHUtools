# VSB 站点群端点与解析规则

> 本文件不重复 `campus/endpoints.md` 的正文清洗、日期解析与客户端约定，
> 那些规则对所有 VSB 站点同样适用。这里只说明如何把规则套用到成组站点。

## 1. 共性指纹

满足以下特征的站点可判定为 VSB：

- HTML 引用 `index.vsb.css` 或 `/system/resource/vue/...`；
- 栏目链接是 `.htm` 相对路径（如 `index/tzgg.htm`、`xwgg/tzgg.htm`）；
- 详情链接形如 `/info/<栏目ID>/<文章ID>.htm`；
- 列表页有 `_simple_list_gotopage_fun(<N>)` 或 `id="u14_goto"` 的分页脚本；
- 首页 `<title>` 短小，无框架痕迹。

2026-12-08 实测：主站、图书馆、人事处、就业网、招生网、素质教育中心、工会、
网计中心、继续教育学院、科研处、统战部、资产公司、15 个二级学院、3 个科研平台
都符合。

## 2. 入口发现（抓取起点）

VSB 站点没有官方 sitemap；用首页导航作为频道入口集合：

- **GET** `https://<域名>/`（HTTP 会 301 到 HTTPS，直接用 HTTPS）。
- 从首页 HTML 提取站内 `.htm` 链接（排除 `index.htm`、`*.vsb.css`、
  `/system/`、`javascript:`）。
- 典型栏目命名：`tzgg.htm`（通知公告）、`xydt.htm`（学院动态）、
  `xyjj.htm`（学院简介）、`szdw/*`（师资队伍）、`zcfg/*`（政策法规）。
- 每个栏目是一个独立频道，详情链接里的 `<栏目ID>` 与栏目一一对应。

## 3. 列表与分页

规则与 `campus/endpoints.md` 第 3 节一致：

- **GET** `https://<域名>/<栏目路径>`（第 1 页就是栏目入口）
- 第 n 页：`https://<域名>/<栏目目录>/<total+1-n>.htm`（倒序编号）
- 最后一页：`.../1.htm`
- 列表项：`ul.xw-list li` 或等价容器中的 `a[href*="/info/"]`
- `native_id = "<栏目ID>/<文章ID>"`，从 `/info/(\d+)/(\d+)\.htm` 提取
- 分页识别：`_simple_list_gotopage_fun\((\d+)` 取总页数；无则「共 N 条」
  按 35 条/页估算；都没有视为 1 页。

实测样例（2026-12-08）：

| 域名 | 栏目 | 详情链接样例 | 分页 |
|---|---|---|---|
| `jsj.pzhu.cn` | `index/tzgg.htm` | `../info/1131/18735.htm` | 共 18 条，末页 `1.htm` |
| `www.pzhu.cn` | `index/pdyw.htm` | `/info/<目录>/<id>.htm` | 倒序编号（见 campus 文档） |

## 4. 详情

规则与 `campus/endpoints.md` 第 4 节一致：

- **GET** `urljoin(列表页URL, a[href])`，`Referer: 列表页URL`
- 标题：`h1.article-tt` → `h2.article-tt2` → `<title>`（去站点后缀）
- 日期：元信息 `.article-sm` 中取 `YYYY-MM-DD` / `YYYY年M月D日`
- 来源/作者：元信息中「来源：… 作者：…」
- 正文/附件/图片/PDF：走 `campus/endpoints.md` 第 6 节「公共正文抽取」
  （`App/Adapters/pzhunews/html_content.py`）

## 5. 批量处理建议

站点数量多（40+），但规则完全同构。接入时：

- 用**站点清单驱动**（域名 + 信任级别），不要为每个域名写一份解析器。
- 去重键建议 `(站点域名, 栏目ID, 文章ID)`，即 `vsb:<域名>:<栏目ID>/<文章ID>`。
- 每个站点视为一个独立 `channel`，或按归属聚合（如 `学院新闻`），
  由 `NewsSource.py` 多源改造决定。
- 抓取顺序：站点串行 → 站点内频道串行 → 频道内分页串行，沿用 `pzhunews`
  的 0.5s 间隔 + 抖动 + 12 次失败熔断。
- 一旦某站点连续解析失败，熔断该站点，不影响其它站点。

## 6. 已知差异与陷阱

| 站点 | 差异 |
|---|---|
| `www.pzhu.edu.cn` 与 `www.pzhu.cn` | 实测返回相同页面（同一站，两个域名） |
| `lib.pzhu.cn` 与 `lib.pzhu.edu.cn` | 同一站的两个域名，选一个即可 |
| `rsc.pzhu.cn` 与 `rsc.pzhu.edu.cn` | 同上 |
| `szjy.pzhu.cn`（素质教育中心）与 `szjy.pzhu.edu.cn`（心理中心） | 清单标注不同归属，但域名同构；发布部门字段可能不同 |
| `wgyxy.pzhu.cn` / `.edu.cn` | 同站双域名 |
| `zcjy.pzhu.cn` | 不可达；只用 `.edu.cn` 变体 |
| `hr.pzhu.cn` / `kys.pzhu.cn` | 非 VSB，HTTP 可达但 HTTPS 失败；系统是登录型，不在本组 |

## 7. 未覆盖

- 未逐站验证每个栏目列表的条数与更新频率。
- 未验证 VSB 的 `/info/` 详情在移动端的特殊结构（如 iframe PDF）。
- 站点数量大，未对所有站点跑一遍全量分页抓取（只抽样验证了 3 个站）。
- 部门/归属来自公开新闻数据，未逐站核对当前归属；站点改名或迁移时需更新上表。
