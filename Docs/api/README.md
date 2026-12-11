# 外源 API 逆向文档（索引）

本目录记录 PZHUtools 依赖的全部校外/校内站点接口。内容来自对页面与
请求的逆向分析，**没有官方承诺、随时可能改版**；文档与代码冲突时以
`App/Adapters/` 下的实现为准，并回来更新本文。

## 覆盖范围

| 数据源 | 站点 | 认证方式 | 目录 |
|---|---|---|---|
| 学习通（超星） | `passport2.chaoxing.com`、`mooc1*.chaoxing.com`、`notice.chaoxing.com` | Cookie（扫码 / 账密） | [`xuexitong/`](xuexitong/README.md) |
| 教务系统 | `jwci.pzhu.cn` | Cookie（账密） | [`academic/`](academic/README.md) |
| 企业微信 / 智行校园 | `login.work.weixin.qq.com`、`zx.pzhu.cn` | 企业微信扫码 → pzhu Cookie + Bearer token | [`wecom/`](wecom/README.md) |
| 校园公告与要闻 | `board.pzhu.cn`、`www.pzhu.cn` | 无需登录（公开页面） | [`campus/`](campus/README.md) |
| 公寓外网 / 社区外网 | `172.31.129.65`（校内内网） | 无需登录（公开 JSON RPC） | [`dormitory/`](dormitory/README.md) |
| 学工系统 / 办公平台 | `172.31.129.65`（校内内网） | 账号密码登录（RSA + 会话 Cookie） | [`workflow/`](workflow/README.md) |
| 学工门户群 | `172.31.129.65`（Website / StuHelp / 共青团） | 无需登录（公开 .NET MVC 页面） | [`portal/`](portal/README.md) |
| VSB 站点群 | 主站、图书馆、院系、职能部门等 40+ 域名 | 无需登录（公开静态站，同构） | [`vsb-sites/`](vsb-sites/README.md) |

## 通用约定

- 全部请求为普通 HTTP/HTTPS；没有官方 SDK、没有版本号、没有 CORS 承诺。
- 时间：上游多为本地时间字符串（北京时区，无时区后缀）；本项目统一转成
  ISO 字符串或毫秒时间戳，转换点在各 `App/Adapters/` 解析器。
- 编码：页面多为 UTF-8；教务站点按响应 `apparent_encoding` 解码。
- 鉴权失败判定：
  - 学习通：`backclazzdata` 返回非 200、非 JSON 或 `result != 1`；
  - 教务：页面出现 `userAccount` + `btn-login`，或 HTTP 401/403；
  - 智行：HTTP 401/403（Bearer token 被拒）。
- 本项目对上游**只读**：不发消息、不标已读、不提交作业、不选课。

## 使用与验证方式

1. 浏览器打开目标页面 → DevTools「网络」面板复现请求（保留请求头与表单）。
2. 在 `App/Adapters/` 对应模块里找到同一端点，确认参数、字段与失败分支一致。
3. 用占位值或测试账号验证；**不得**把真实 Cookie/token/学号写进文档、提交或截图。
4. 上游改版时，先修解析器与失败判定，再更新本目录的端点表。

## 敏感数据边界

- 所有真实凭据只存本机 vault（`App/Capabilities/Accounts/storage/vault/`）或工具 storage，
  已 gitignore；本文全部示例均为占位值。
- 工具/文档分享时同样适用：不要附带自己的 Cookie、token。

## 相关实现位置

- 学习通：`App/Adapters/chaoxing/`（唯一入站面 `Src/Boot/ChaoxingBoot.py`）
- 教务：`App/Adapters/jwci/`（`Src/Boot/JwciBoot.py`）
- 智行：`App/Adapters/zx/`（`Src/Boot/ZxBoot.py`）
- 公告：`App/Adapters/pzhunews/`（`Src/Boot/PzhuNewsBoot.py`）
- 公寓外网：`App/Adapters/dormitory/`（`Src/Boot/DormitoryBoot.py`），文档见 [`dormitory/`](dormitory/README.md)
- 学工办公平台：尚无适配器，文档见 [`workflow/`](workflow/README.md)；登录后数据属 L1，接入需设计评审
- 学工门户群 / VSB 站点群：尚无独立适配器，文档见 [`portal/`](portal/README.md)、[`vsb-sites/`](vsb-sites/README.md)；站点全景与连通性校验见 [`../Reference/校方站点清单.md`](../Reference/校方站点清单.md)
