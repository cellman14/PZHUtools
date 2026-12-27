# 企业微信 → 智行校园（zx.pzhu.cn）接口逆向说明

实现：`App/Adapters/zx/`；App 侧通过 `Src/Boot/ZxBoot.py` 入站，Accounts 的
wecom provider 负责扫码与免扫码刷新，Data 的 wecom 门面负责读取。

## 链路概览

智行校园的日历接口只认 `Authorization: Bearer <accessToken>`。
token 有两个签发点：**企业微信扫码 SSO** 登录（回调页隐藏域）与
**门户 SSO 免扫码刷新**（有效 Cookie 换发新 token）。扫码链路为：

1. 用纯 HTTP 获取企业微信登录页里的 `web_key`，下载二维码 PNG，
   在设置页弹窗中展示（`POST /api/auth/zx/qr/start`）；
2. 前端每 2 秒轮询登录状态接口（`GET /api/auth/zx/qr/poll?token=…`），
   由用户手机企业微信扫码并确认；
3. 状态成功后，用同一个 HTTP 会话携带 `code` 跟随回调，进入
   `zx.pzhu.cn` 拿到 `pzhu.cn` 域 Cookie（含 `ASPXAUTH`）；
4. 逐跳扫描回调链的响应 HTML：新登录后的 MyCalendar 页面有隐藏域
   `<input id="accessToken" value="{...}">`，内嵌 token JSON（HTML 实体
   转义），解析后用 `GetTeachingWeeks` 验证；
5. 分别写入 `zx_cookies.json` 与 `zx_token.json`。

**免扫码刷新（Cookie 未过期时）**：门户 SSO 允许用有效 `.ASPXAUTH`
Cookie 重新签发 token——`GET /DataCenter/Portal/RedirectWithUserInfo?url=<加密串>`
返回 302 到 `//Login/SsoUrl?…&userInfo=<服务器填充>`，全新会话跟随即得到
带新隐藏域 token 的 MyCalendar 页面，并滚动下发新 Cookie。加密串为页面
`encryptString`：明文与固定密钥循环 XOR 后 base64url（去填充），明文模板与
密钥见 `endpoints.md`。设置页「刷新登录态」按钮对应 `POST /api/auth/zx/refresh`。

## SSO 参数（学校公开的企业应用参数，非用户隐私）

- 登录地址：`https://login.work.weixin.qq.com/wwlogin/sso/login`
- 查询参数：
  | 参数 | 值 |
  |---|---|
  | `login_type` | `CorpApp` |
  | `appid` | `ww89f81303664ac006` |
  | `agentid` | `1000079` |
  | `redirect_uri` | `http://zx.pzhu.cn/Login/WeiXinLoginCallback` |
  | `state` | `Schedule\|` |
- 回调成功后落地页：`http://zx.pzhu.cn/Schedule/Schedule/MyCalendar`

如果学校更换企业应用，以上参数会失效，表现为扫码后仍在登录页或回调 4xx。

## 会话与存储

- Cookie：域含 `pzhu.cn` 的 Cookie，存档为
  `{"cookies": {...}, "cookie_details": [...], "saved_time": "ISO", "source": …}`；
  `source` 为 `wecom_qr_login_web`（扫码）或 `wecom_sso_refresh`（免扫码刷新
  滚动写入）。
- Token：`{"access_token": "<placeholder>", "saved_time": "ISO",
  "source": …, "note": "Authorization: Bearer <access_token>; cookie not required"}`。
- token 有效期以隐藏域中的 `expires_in` 为准（实测 1209599 秒 ≈ 14 天）；
  到期前可免扫码刷新（每次刷新同时滚动 Cookie），Cookie 也失效后才需重新扫码。
- 两个文件都是敏感本地状态，只保存在本机 vault。

## 数据接口

| 能力 | 端点 |
|---|---|
| 月度事件 | `GET /api/Sch/GetMyEvents?year=YYYY&month=M&showRejectEvent=false` |
| 教学周 | `GET /api/Sch/GetTeachingWeeks?year=YYYY` |

- Base：`http://zx.pzhu.cn`
- 鉴权：`Authorization: Bearer <access_token>`；`Accept: application/json`
- **禁止跟随重定向**：Authorization 头不能随 30x 转到其他主机，客户端遇到
  重定向直接失败。
- 401/403 → token 缺失/过期/被拒（`ZxAuthError`）；其他状态或非 JSON →
  `ZxScheduleError`。
- 进程内 TTL 缓存：月度事件 60 秒，教学周 1 小时；`refresh` 时清空。

## 字段与语义

- 教学周行（`GetTeachingWeeks`）：
  | 字段 | 含义 |
  |---|---|
  | `schoolYear` | 学年，如 `2025-2026` |
  | `term` | 学期文案，如 `第一学期` / `第二学期` |
  | `startDate` / `endDate` | 学期起止日期（`YYYY-MM-DD`） |
- 学期名构造：`schoolYear` + `-` + 学期序号（第一学期=1，第二学期=2）。
- 第 1 周周一：学期开始日之后（含当天）的第一个周一。
- 事件行（`GetMyEvents`）：
  | 字段 | 含义 |
  |---|---|
  | `eventId` | 事件 ID（缺失时用 标题+地点+起止 指纹去重） |
  | `title` / `location` | 课程名 / 地点 |
  | `startDate` / `endDate` | 日期 |
  | `allDay` | 全天事件（不按节次展开） |
  | `startTime` / `endTime` | 时间（`HH:MM` 或 `HH:MM:SS`） |
  | `time` | 原始时间文案（详情展示用） |
- 时间归一化：事件时间落入五段大节（同教务表）时按大节展示；
  否则保留原始起止时间。跨大节的事件会被拆到多个节次展示。

## 失败与边界

- token 文件缺失/格式异常 → `ZxAuthError`（提示重新扫码）。
- 网络失败 → `ZxScheduleError`，课表能力回退到智行缓存/教务缓存。
- 免扫码刷新时保存的 Cookie 被门户拒绝（未返回 `SsoUrl` / `userInfo`）→
  `ZxSessionExpired`（可由 provider 翻译为需要重新扫码）；网络与写盘失败仍为
  `ZxLoginError`（上游故障）。收到 401/403 时 Accounts 会把状态回写为 `expired`。
- 已拒绝/已取消事件：`showRejectEvent=false` 不返回，符合「只读当前课表」。
- 本项目只读；不创建、修改或删除智行事件。

## 验证建议

- 扫码：观察回调链每一跳的响应 HTML 是否包含隐藏域 `accessToken`，
  再用 `GetTeachingWeeks` 验证。
- 免扫码刷新：调用 `POST /api/auth/zx/refresh`（或直接 `refresh_login`），
  返回 `cookie_refreshed: true` 且 vault 两个文件 `saved_time` 更新。
- token：`GET /api/Sch/GetTeachingWeeks?year=<当前年>` 返回 JSON 数组即有效。
- 过期：手动改坏 token 后请求，应得到 401/403 而不是 HTML 登录页；
  改坏 Cookie 后刷新应得到 401（提示扫码更新）。
