# VSB 站点群（职能部门 / 二级学院 / 科研平台）

清单里绝大多数校方站点是 **Visual SiteBuilder（VSB / VSB 建站系统）** 生成的
静态站，包括主站、图书馆、各职能部门、二级学院、科研平台。它们结构同构，
列表/详情解析规则与已文档化的 `campus/` 完全相同，因此合并为一份文档，
避免为每个域名重复写一遍。

## 覆盖范围（2026-12-08 实测可达）

所有域名 HTTP 访问会 301 跳到 HTTPS；带 `-L` 后均返回 200。

### 综合 / 主站

| 归属 | 域名 | 标题 |
|---|---|---|
| 学校官网 | `www.pzhu.edu.cn`、`www.pzhu.cn` | 攀枝花学院官网 |
| 公告栏 | `board.pzhu.cn` | 攀枝花学院公告栏（已在 `campus/` 文档化） |
| 图书馆 | `lib.pzhu.edu.cn`、`lib.pzhu.cn` | 攀枝花学院图书馆（档案馆、图情信息中心） |

### 职能部门与服务

| 归属 | 域名 | 标题 |
|---|---|---|
| 人事处 | `rsc.pzhu.cn`、`rsc.pzhu.edu.cn` | 人事处 |
| 就业网 | `job.pzhu.cn` | 攀枝花学院就业网 |
| 招生网 | `zsw.pzhu.cn` | 攀枝花学院招生网 |
| 素质教育中心 | `szjy.pzhu.cn`、`szjy.pzhu.edu.cn` | 素质教育中心（学工部/心理中心共用域） |
| 工会 | `gh.pzhu.cn` | 攀枝花学院-工会 |
| 网络与计算中心 | `metc.pzhu.edu.cn` | 攀枝花学院网络与计算中心 |
| 继续教育学院 | `jjy.pzhu.cn` | — |
| 科研处 | `kjc.pzhu.edu.cn` | — |
| 统战部 | `tzb.pzhu.edu.cn` | — |
| 资产经营公司 | `zcjy.pzhu.edu.cn` | — |

### 二级学院（域名与标题）

| 归属 | 域名 | 标题 |
|---|---|---|
| 钒钛学院 | `ftxy.pzhu.cn` | 钒钛学院 |
| 电气信息工程学院 | `dxxy.pzhu.cn` | 电气工程学院 |
| 基础医学院 | `yxx.pzhu.cn` | — |
| 数学与计算机学院（大数据学院） | `jsj.pzhu.cn` | 数学与计算机学院 |
| 生物与化学工程学院（农学院） | `shx.pzhu.cn` | — |
| 土木与建筑工程学院 | `tmxy.pzhu.cn` | — |
| 康养学院 | `kyxy.pzhu.cn` | — |
| 法学院 | `law.pzhu.cn` | 法学院 |
| 外国语学院 | `wgyxy.pzhu.cn`、`wgyxy.pzhu.edu.cn` | — |
| 艺术学院 | `ysxy.pzhu.cn` | — |
| 文学院 | `wxy.pzhu.cn` | — |
| 智能制造学院 | `znzz.pzhu.cn` | 智能制造学院 |
| 马克思主义学院 | `ztxy.pzhu.cn` | — |
| 纪检监察学院 | `jiw.pzhu.cn` | — |
| 体育部 | `tyb.pzhu.cn` | — |

### 科研平台

| 归属 | 域名 | 标题 |
|---|---|---|
| 工程中心 | `bim.pzhu.cn` | — |
| 攀西康养产业研究中心 | `pxky.pzhu.cn` | 中国攀西康养产业研究中心 |
| 钒钛战略资源重点实验室 | `scpzh.pzhu.cn` | — |
| 未核实名称 | `sxjs.pzhu.cn`、`ztw.pzhu.cn` | —（ztw 实测不可达） |

## 实测不可达 / 异常站点

| 站点 | 现象 | 备注 |
|---|---|---|
| `hr.pzhu.cn`（考勤系统） | HTTP 200，HTTPS 000 | 只能 HTTP 访问；内容疑似需登录 |
| `kys.pzhu.cn`（科研管理） | HTTP 200，HTTPS 000 | 清单标注校外需 VPN |
| `portal.pzhu.edu.cn` | 000：Empty reply | 认证门户，公网别名解析异常 |
| `dns.pzhu.edu.cn` | 000：Empty reply | DNS 服务，非 HTTP 站点 |
| `mail.pzhu.edu.cn` | HTTPS 证书域名不匹配 | 校园邮箱，非公开抓取目标 |
| `zcjy.pzhu.cn` | 000：Empty reply | `.edu.cn` 变体可达 |
| `ztw.pzhu.cn` | 000：Empty reply | 归属未核实 |

这些站点**不写接口文档**：要么不是 HTTP 服务，要么需登录/VPN/特殊证书，
无法从公开页面逆向出可用接口。

## 数据分级与边界

- VSB 站点内容都是 L0 公开数据，技术上可并入 `ctx.data.news(channel=...)`。
- 人事招聘、招生就业等信息虽公开，但**不抓取个人简历、手机号等个人信息**；
  只取公告类正文。
- 所有站点对上游只读，遵守 `pzhunews` 客户端的限速与熔断约定。
- 尚未为这些站点单独实现适配器；接入前需先改 `Docs/Design/`。

## 端点与解析

见 [`endpoints.md`](endpoints.md)——规则与 `campus/endpoints.md` 第 3–6 节一致，
本文件只补充 VSB 站点群特有的入口发现方式与批量处理建议。
