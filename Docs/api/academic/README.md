# 教务系统（jwci.pzhu.cn）接口逆向说明

实现：`Library/jwci/`；App 侧通过 `Src/Boot/JwciBoot.py` 入站。
教务系统是内网 HTTP 站点（`http://jwci.pzhu.cn`），没有公开 API 文档。

## 登录方式

默认走纯 HTTP 表单登录（不打开浏览器），2026-12-06 实测：

1. GET `http://jwci.pzhu.cn/jsxsd/framework/xsMain.jsp` 建立会话
   （响应可能下发 `JSESSIONID`、`SERVERID`）。
2. POST `/jsxsd/xk/LoginToXk`（`application/x-www-form-urlencoded`）：
   `userAccount`、`userPassword`、`loginMethod=LoginToXk`、`encoded`。
3. `encoded = encodeInp(账号) + "%%%" + encodeInp(密码)`；`encodeInp` 定义在
   `/jsxsd/js/conwork.js`，ASCII 输入即标准 Base64。
4. 判定「已登录」：页面不含 `userAccount`+`btn-login` 组合，且包含以下任一标记：
   `NEW_XSD_PYGL_WDKB_XQLLKB`、`学期理论课表`、`实验课表查询`。
5. 失败：HTTP 200 返回登录页，`id="showMsg"` 的文本即原因
   （如「用户名或密码错误」）。

当前登录页没有验证码控件（无 `RANDOMCODE` / `SafeCodeImg` 元素）。若站点改为
强制验证码（页面出现上述元素或 `showMsg` 提示验证码），纯 HTTP 方式抛
`JwciCaptchaRequired`，App 提示稍后重试；本项目不提供浏览器回退，也不模拟验证码，
验证码持续开启时自动登录不可用。

## Cookie 语义

- 导出形状：`{"cookies": {name: value}, "cookie_details": [...],
  "saved_time": "ISO", "source": "http_login"}`。
- 请求时按 `{"cookies": {...}}` 读回；键值原样使用，不设域。
- 失效判定：课表页面出现 `userAccount` 与 `btn-login`，或 HTTP 401/403。

## 数据能力

| 能力 | 端点 | 表单 |
|---|---|---|
| 理论课表 | `POST /jsxsd/xskb/xskb_list.do` | `xnxq01id`、`zc`、`kbjcmsid`、`cj0701id`、`demo`、`wkbkc=1` |
| 实验课表 | `POST /jsxsd/syjx/toXskb.do` | `xnxq01id`、`zc`、`xs0101id` |

- `xnxq01id`：学期，形如 `2025-2026-2`；空串表示当前学期（由站点决定）。
- `zc`：周次过滤；空串表示全部周。
- 两个端点都是 HTML 表格，解析器按表格行列提取课程块。

## 输出字段

理论课 `TheoryCourse`：`semester`、`day_index`、`day`、`period`、`time`、
`course`、`teacher`、`weeks`、`room`、`raw_lines`。

实验课 `ExperimentalSession`：`semester`、`week`、`day_index`、`day`、
`period`、`course`、`experiment`、`class_name`、`course_code`、`room`、
`sections`、`time`、`raw_lines`。

五段大节（全库权威定义，智行复用）：

| period | 名称 | 时间 |
|---|---|---|
| `01-02` | 第一节 | 08:00-09:40 |
| `03-04` | 第二节 | 10:10-11:50 |
| `05-06` | 第三节 | 15:00-16:40 |
| `07-08` | 第四节 | 17:00-18:40 |
| `09-10` | 第五节 | 19:40-21:20 |

## 失败与边界

- 网络/HTTP 失败 → `JwciRequestError`；登录态问题 → `JwciAuthError`；
  解析失败 → `JwciParseError`。App 的 Data 门面把它们翻译成
  `UpstreamError`/`AuthRequired`。
- 登录被拒 → `JwciLoginRejected`（App → `AuthRequired`）；
  要求验证码 → `JwciCaptchaRequired`（App → `ConfigError`，登录无法继续）。
- 学期写错通常得到空课表，而不是报错；界面应提示核对学期。
- 周锚点（第 1 周周一）不在本库计算，由课表插件按用户输入保存。

## 验证建议

- 登录：GET 登录页后直接 POST 表单，核对 `encoded` 是否为
  `base64(账号)%%%base64(密码)`；换错误密码确认 `showMsg` 文本。
- 课表：登录后手动 POST 两个端点，核对表格结构；换学期验证 `xnxq01id`。
- 失效：删除 `JSESSIONID` 后请求课表，确认出现登录表单标记。
