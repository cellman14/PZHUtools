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
- 说明：本项目的「登录」是打开可见浏览器由用户完成，不模拟验证码。

## 2. 登录表单（浏览器官网行为，供理解）

- 元素：`#userAccount`（账号）、`#userPassword`（密码）、`#btn-login`（登录按钮）
- 页面脚本提供 `submitForm1()`；登录时还可能弹出 alert 提示
- 自动填表：脚本写入两个 input 并派发 `input` 事件，然后调用 `submitForm1()`；
  失败时回退为 `clear()/send_keys()` + 点击按钮
- 验证码：页面自带控件，本工具**不处理**，留给用户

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
  "source": "dedicated_browser_login"
}
```

- 读回时只使用 `cookies` 对象；`cookie_details` 仅用于排查。
- 该文件属于敏感本地状态，不入库、不外传。

## 6. 错误语义

| 现象 | 判定 |
|---|---|
| 连接失败/超时 | `JwciRequestError` |
| HTTP 401/403 | `JwciAuthError` |
| 页面含登录表单标记 | `JwciAuthError`（会话过期） |
| 表格无法解析 | `JwciParseError` |
| 学期错误 | 通常返回空课表，不报错 |
