# 学工系统 / 办公平台（需登录）

攀枝花学院「学工管理系统 / 办公平台」（成都西华升腾科技，ASP.NET WebForms），
部署在校内内网，与 `dormitory/` 是同一套系统不同子系统。

| 项 | 值 |
|---|---|
| 登录入口 | `http://172.31.129.65/PzhuXGNew/Sys/UserLogin.aspx` |
| 登录后主页 | `http://172.31.129.65/PzhuXGNew/Sys/SystemForm/main.htm`（frameset） |
| 服务端 | Microsoft-IIS / 7.5，ASP.NET 4.0.30319（`X-AspNet-Version`） |
| 认证 | ASP.NET 表单认证 + RSA 加密的账号密码 + 前端验证码 |
| 数据分级 | 登录后可见的存储、成绩、资助等为 **L1 个人数据**；凭据属 **L2** |
| 接口形态 | WebForms PostBack（`.aspx` + `__VIEWSTATE`），未见独立 JSON API |

**本项目对该系统的边界**：平台对上游严格只读、不代替校方系统操作。
学工办公平台承载大量 L1/L2 数据，接入需先过设计评审；本目录只记录从
**公开可达页面**逆向到的信息，登录后的业务端点尚未探明，见
[`endpoints.md`](endpoints.md) 的「未覆盖」一节。

## 与 DormitoryWeb 的关系

同一 IP、同一厂商，`/PzhuXGNew/` 下有三个子系统：

| 路径 | 性质 | 认证 |
|---|---|---|
| `DormitoryWeb/` | 社区/公寓外网，公告展示 | 无，公开 |
| `Website/` | 学生管理系统门户首页（新闻、部门概况、规章制度、资料下载） | 无，公开 |
| `Sys/` | 学工办公平台（本目录） | 需登录 |

三个子系统共享站点根，但 `Sys/` 受表单认证保护：未登录访问 `SystemForm/`
下任意 `.aspx`（`top.aspx`、`Left.aspx`、`MainFrame.aspx`、`Code.aspx` 等）
会被 302 到 `Quit.aspx?ReturnUrl=...`。

## 登录机制（已逆向）

登录页 `Sys/UserLogin.aspx`（GB2312 编码）凭据字段：

- 账号 `#UserName`、密码 `#Password`、验证码 `#codeInput`。
- 提交按钮 `#queryBtn` 的 `onclick="return cmdEncrypt()"`。
- `cmdEncrypt()` 做三件事：
  1. `check()` 校验三项非空、验证码与页面显示一致；
  2. 用页面内联的 RSA 公钥（`RSAKeyPair("010001","",<1024-bit 模数>)`）
     把 `base64(账号) + "\\" + base64(密码)` 加密；
  3. 密文写入隐藏字段 `#posx`，表单 POST 回 `UserLogin.aspx`。
- 服务端用 ASP.NET 表单认证建立会话；后续请求需带会话 Cookie。
- 登录脚本 `Sys/jscript/login.js` 另含一套 AJAX 分支
  （`POST` 到 `#hidCheckUser` 指向的端点，参数 `{UserId, StrPW}`，返回数字码：
  `-1` 账号不存在、`0` 密码错误、`-2` 组织机构代码过期、`-3` 待审核、`1` 未激活、其它成功），
  但本页按钮走的是 `cmdEncrypt()` 表单提交路径，该 AJAX 分支是否仍在用未知。

### 安全观察（如实记录，不作为攻击依据）

- **验证码是纯前端生成的**：`login.js` 的 `code()` 用 JS 随机拼 4 位字符写入
  `#code-box`，`check()` 只比对输入框与该 DOM 文本；未发现服务端图片验证码端点
  （`Code.aspx` / `ValidateCode.aspx` 等均为 404 或 302 到登录）。这意味着验证码
  不构成服务端防护。本文记录这一点仅为说明「自动化登录的技术门槛不在验证码」，
  本项目**不实现、不提供任何绕过登录或批量试密的手段**。
- RSA 公钥硬编码在登录页 HTML 中，客户端加密只防明文传输，不防重放。
- WebForms 的 `__VIEWSTATE` / `__EVENTVALIDATION` 随每次响应变化，自动化须先取页面。

## 数据分级判断

| 数据 | 级别 | 说明 |
|---|---|---|
| `DormitoryWeb/` 公告 | L0 | 已单独文档化 |
| `Website/` 新闻/概况/制度 | L0 | 公开门户 |
| 学工平台登录后页面 | **L1** | 个人档案、成绩、资助、奖惩等 |
| 登录凭据（账号密码 RSA 密文、会话 Cookie） | **L2** | 永不进 `Context`，只存本机 vault |

结论：本系统**不是公开数据源**。若将来要接入，必须与 `zx`（智行）同级对待——
账号密码由用户在设置页输入、存 vault，能力层只暴露结构化 L1 数据，且遵守
「工具看不到凭据、L1 不出本机」的约束。

## 当前状态

- 只逆向了公开可达的登录页、找回密码页和框架页；**未登录，未探查业务接口**。
- 未实现适配器，未接入 `App/Capabilities/`。
- 端点细节与字段见 [`endpoints.md`](endpoints.md)。
