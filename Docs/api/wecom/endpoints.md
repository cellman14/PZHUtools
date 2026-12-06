# 智行校园端点表

> 逆向所得，无官方承诺。所有示例值均为占位值。

## 1. 企业微信 SSO 登录页

- **GET** `https://login.work.weixin.qq.com/wwlogin/sso/login`
- 查询参数：
  | 参数 | 示例 | 说明 |
  |---|---|---|
  | `login_type` | `CorpApp` | 企业应用登录 |
  | `appid` | `ww89f81303664ac006` | 学校企业微信应用 ID（公开参数） |
  | `agentid` | `1000079` | 应用 AgentID |
  | `redirect_uri` | `http://zx.pzhu.cn/Login/WeiXinLoginCallback` | 回调地址 |
  | `state` | `Schedule\|` | 原样回传，用于判断来源 |
- 返回：HTML 扫码页。HTML 内 `window.__NUXT__` 含：
  | 字段 | 说明 |
  |---|---|
  | `web_key` | 本次二维码会话 key |
  | `qrUrl` | 二维码图片地址（可能为协议相对 `//`） |
  | `sessionSignature` | 状态轮询接口的 `Authorization` 值 |
  | `redirect_uri` / `state` | 回调地址与来源标识 |

## 1.1 二维码图片

- **GET** `https://login.work.weixin.qq.com/wwlogin/sso/qrcode?key=<web_key>`
- 返回：`image/*`（实测 PNG 585×585）；无 Cookie 可直接下载
- 用途：看板弹窗展示，前端转 data URL

## 1.2 扫码状态轮询

- **POST** `https://login.work.weixin.qq.com/wwlogin/monoApi/sso/login/getWebQrCodeStatus`
- 查询：`lang=zh_CN&ajax=1&f=json&random=<毫秒时间戳>`
- 头：`Authorization: <sessionSignature>`、`Content-Type: application/json`
- 体：`{"webKey": "<web_key>", "lastStatus": <上次状态>}`
- 返回状态码：
  | 值 | 含义 |
  |---|---|
  | `0` | 未扫码 |
  | `1` | 已扫码待确认 |
  | `2` | 成功，响应含 `auth_code` |
  | `3` | 二维码失效 |
  | `4` | 已确认（进入回调中） |
  | `100` | 错误 |
- `auth_code` 字段名依次尝试 `auth_code` / `authCode` / `code`。

## 2. 登录回调与落地页

- 回调：`GET http://zx.pzhu.cn/Login/WeiXinLoginCallback?code=…&state=…`
  - 上游设置 `pzhu.cn` 域 Cookie 并跳转；可能先下发 Cookie 再返回 4xx/5xx
  - 本项目用同一 `requests.Session` 跟随（≤6 跳），逐跳保留响应 HTML
- 落地：`GET http://zx.pzhu.cn/Schedule/Schedule/MyCalendar`
  - 新登录（或 SSO 刷新）后的页面含隐藏域：
    `<input id="accessToken" name="accessToken" type="hidden" value="{&quot;access_token&quot;:&quot;…&quot;,&quot;expires_in&quot;:1209599,…}" />`
    ——HTML 实体转义后的 JSON，`access_token` 为 snake_case；随后内联脚本
    解析并写入 `localStorage.accessToken`
  - 旧会话（非本次登录）页面不再内嵌该隐藏域，需经 §2.1 免扫码刷新
    或重新扫码获取

## 2.1 门户 SSO 免扫码刷新（cookie → 新 token）

- **GET** `http://zx.pzhu.cn/DataCenter/Portal/RedirectWithUserInfo?url=<encryptString(明文)>`
  - 需携带有效 `pzhu.cn` Cookie（含 `.ASPXAUTH`）；无 Cookie 会 302 到登录页
  - 明文模板：
    `http://zx.pzhu.cn//Login/SsoUrl?url=http://zx.pzhu.cn//Schedule/Schedule/MyCalendar&userInfo=@userInfo`
  - `encryptString`（页面内联脚本，密钥 `this_is_a_32bytes_long_key_1234567890!`）：
    逐字节 XOR 循环密钥后 base64url，去掉 `=` 填充
  - 成功返回 302，`Location` 形如
    `http://zx.pzhu.cn:80//Login/SsoUrl?url=…&userInfo=<192 位 hex>`
    （服务器把 `@userInfo` 替换为当前身份）；失败 302 到 `/Login/Login`
- 用全新（无 Cookie）会话跟随 `SsoUrl`：
  302 下发 `ASP.NET_SessionId` + `.ASPXAUTH` → 302 到 MyCalendar →
  200 HTML，隐藏域内嵌新签发的 token
- 每次刷新都会滚动更新 Cookie；token `expires_in` 实测 1209599 秒（≈14 天），
  Cookie 有效期远长于 token，因此 Cookie 未失效期间可反复免扫码换发

## 3. 月度事件

- **GET** `http://zx.pzhu.cn/api/Sch/GetMyEvents`
- 查询参数：`year=<YYYY>`、`month=<1-12>`、`showRejectEvent=false`
- 鉴权：`Authorization: Bearer <access_token>`
- 返回：JSON 数组；每行字段：
  | 字段 | 说明 |
  |---|---|
  | `eventId` | 事件 ID |
  | `title` | 标题（课程名） |
  | `location` | 地点 |
  | `startDate` / `endDate` | `YYYY-MM-DD` |
  | `allDay` | 是否全天 |
  | `startTime` / `endTime` | 起止时间 |
  | `time` | 原始时间文案 |
- 错误：401/403 → token 失效；其他状态 → 上游失败；非 JSON → 上游失败
- 缓存：同进程按（token 路径, 年, 月）缓存 60 秒

## 4. 教学周

- **GET** `http://zx.pzhu.cn/api/Sch/GetTeachingWeeks`
- 查询参数：`year=<YYYY>`
- 鉴权：同上
- 返回：JSON 数组；每行字段：
  | 字段 | 说明 |
  |---|---|
  | `schoolYear` | 学年，如 `2025-2026` |
  | `term` | `第一学期` / `第二学期` |
  | `startDate` / `endDate` | 学期起止日期 |
- 用途：判断当前学期、计算第 1 周周一、展开周次
- 缓存：同进程按（token 路径, 年）缓存 1 小时
- 验证：token 校验也调用本接口（绕过 TTL 缓存直接请求）

## 5. 客户端行为约定

- **禁止重定向**：Bearer 头只发往 `zx.pzhu.cn`，3xx 一律视为失败。
- `access_token` 必须为可打印 ASCII，否则按格式异常处理。
- 所有时间按学校本地时区（北京时区）解释；接口不返回时区。
- 本项目只读：不调用任何创建/修改/删除事件的接口。
