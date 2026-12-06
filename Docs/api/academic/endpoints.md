# 教务系统端点表

> 逆向所得，无官方承诺。站点为 HTTP 内网系统，改版频率未知。
> 所有示例值均为占位值。

## 1. 登录页

- **GET** `http://jwci.pzhu.cn/jsxsd/framework/xsMain.jsp`
- 鉴权：无
- 返回：HTML
  - 未登录：含 `<input id="userAccount">`、`<input id="userPassword">`、
    `#btn-login`，标题为「登录」
  - 已登录：含课表导航标记（`NEW_XSD_PYGL_WDKB_XQLLKB` 等）
- 说明：由 App 直接 POST 登录表单（见 §2），不打开浏览器。

## 2. 登录表单（纯 HTTP，2026-12-06 实测）

- **POST** `http://jwci.pzhu.cn/jsxsd/xk/LoginToXk`
- 请求体（`application/x-www-form-urlencoded`）：
  | 字段 | 说明 |
  |---|---|
  | `userAccount` | 学号 |
  | `userPassword` | 密码原文（与页面表单提交一致） |
  | `loginMethod` | 固定 `LoginToXk` |
  | `encoded` | `encodeInp(学号) + "%%%" + encodeInp(密码)`；`encodeInp` 为标准 Base64（ASCII 输入） |
- 成功：进入教务主页面，含课表导航标记
- 失败：HTTP 200 返回登录页，`id="showMsg"` 文本为原因（如「用户名或密码错误」）
- 验证码：当前页面不含 `RANDOMCODE` / `SafeCodeImg` 控件；若出现即站点改为强制验证码，
  纯 HTTP 方式抛 `JwciCaptchaRequired`，登录无法继续（不提供浏览器回退）
- 页面另留有旧登录脚本（`Logon.do?flag=sess` 返回 `scode#sxh` 混淆），表单实际不调用

## 3. 理论课表

- **POST** `http://jwci.pzhu.cn/jsxsd/xskb/xskb_list.do`
- 请求体（`application/x-www-form-urlencoded`）：
  | 字段 | 说明 |
  |---|---|
  | `xnxq01id` | 学期，如 `2025-2026-2`；空串=当前学期 |
  | `zc` | 周次；空串=全部 |
  | `kbjcmsid` | 课表模式；通常为空 |
  | `cj0701id` | 空 |
  | `demo` | 空 |
  | `wkbkc` | `1` |
- 鉴权：Cookie
- 返回：HTML 课表表格（每格多行：课程名、教师、周次、教室）
- 登录失效标记：响应 HTML 同时出现 `userAccount` 与 `btn-login`，
  或 HTTP 401/403
- 解析输出 `TheoryCourse`：`semester/day_index/day/period/time/course/teacher/weeks/room/raw_lines`

## 4. 实验课表

- **POST** `http://jwci.pzhu.cn/jsxsd/syjx/toXskb.do`
- 请求体：
  | 字段 | 说明 |
  |---|---|
  | `xnxq01id` | 学期 |
  | `zc` | 周次；空串=全部 |
  | `xs0101id` | 空（学生维度由会话决定） |
- 鉴权：Cookie
- 返回：HTML 实验安排表
- 解析输出 `ExperimentalSession`：
  `semester/week/day_index/day/period/course/experiment/class_name/course_code/room/sections/time/raw_lines`

## 5. Cookie 存档形状

```json
{
  "cookies": {"JSESSIONID": "<placeholder>"},
  "cookie_details": [{"name": "JSESSIONID", "domain": "jwci.pzhu.cn", "path": "/"}],
  "saved_time": "2026-01-01T00:00:00+08:00",
  "source": "http_login"
}
```

- `source`：固定 `http_login`。

- 读回时只使用 `cookies` 对象；`cookie_details` 仅用于排查。
- 该文件属于敏感本地状态，不入库、不外传。

## 6. 错误语义

| 现象 | 判定 |
|---|---|
| 连接失败/超时 | `JwciRequestError` |
| 登录被服务端拒绝 | `JwciLoginRejected`（App → `AuthRequired`） |
| 登录页/提示要求验证码 | `JwciCaptchaRequired`（App → `ConfigError`，登录无法继续） |
| 登录请求 HTTP ≥400 | `JwciRequestError` |
| 课表请求 HTTP 401/403 | `JwciAuthError` |
| 课表页含登录表单标记 | `JwciAuthError`（会话过期） |
| 表格无法解析 | `JwciParseError` |
| 学期错误 | 通常返回空课表，不报错 |
