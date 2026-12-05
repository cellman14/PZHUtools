# 企业微信 → 智行校园（zx.pzhu.cn）接口逆向说明

实现：`Library/zx/`；App 侧通过 `Src/Boot/ZxBoot.py` 入站，Accounts 的
wecom provider 负责扫码，Data 的 wecom 门面负责读取。

## 链路概览

智行校园的日历接口只认 `Authorization: Bearer <accessToken>`。
token 不是账号密码换来的，而是**企业微信扫码 SSO** 登录学校站点后，
页面 `localStorage.accessToken` 里的值。因此本项目：

1. 用 CDP（Chrome DevTools Protocol）启动本机 Chrome/Edge 的可见窗口；
2. 打开企业微信 SSO 地址，由用户手机企业微信扫码；
3. 回调进入 `zx.pzhu.cn` 后，读取浏览器 Cookie（`pzhu.cn` 域）与
   `localStorage.accessToken`；
4. 分别写入 `zx_cookies.json` 与 `zx_token.json`，并用接口验证。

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

- Cookie：域含 `pzhu.cn` 的浏览器 Cookie，存档为
  `{"cookies": {...}, "cookie_details": [...], "saved_time": "ISO",
  "source": "wecom_qr_login_browser"}`。
- Token：`{"access_token": "<placeholder>", "saved_time": "ISO",
  "source": "wecom_qr_login_browser", "note": "Authorization: Bearer <access_token>; cookie not required"}`。
- 两个文件都是敏感本地状态；token 过期需重新扫码，当前没有免扫码续期。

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
- 网络失败 → `ZxScheduleError`，课表插件回退到智行缓存/教务缓存。
- 已拒绝/已取消事件：`showRejectEvent=false` 不返回，符合「只读当前课表」。
- 本项目只读；不创建、修改或删除智行事件。

## 验证建议

- 扫码：观察回调后的 URL 是否为 `/Schedule/Schedule/MyCalendar`，
  以及 `localStorage` 中是否存在 `accessToken`。
- token：`GET /api/Sch/GetTeachingWeeks?year=<当前年>` 返回 JSON 数组即有效。
- 过期：手动改坏 token 后请求，应得到 401/403 而不是 HTML 登录页。
