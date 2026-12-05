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
- 返回：HTML 扫码页；手机企业微信扫码后 302 到 `redirect_uri`
- 说明：本项目用 CDP 打开可见浏览器承载此页，不模拟扫码。

## 2. 登录回调与落地页

- 回调：`GET http://zx.pzhu.cn/Login/WeiXinLoginCallback?code=…&state=…`
  - 上游设置 `pzhu.cn` 域 Cookie 并跳转
- 落地：`GET http://zx.pzhu.cn/Schedule/Schedule/MyCalendar`
  - 页面 `localStorage.accessToken` 即后续 Bearer token
  - 本项目在此页用 CDP 读取 Cookie 与 token，并验证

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
