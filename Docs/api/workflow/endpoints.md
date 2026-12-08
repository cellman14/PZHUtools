# 学工系统 / 办公平台端点表

> 逆向所得，无官方承诺。仅覆盖**公开可达**页面；登录后的业务端点未探查。
> 示例中的 RSA 公钥、VIEWSTATE 均为页面公开值，非凭据。

## 1. 站点结构

| 路径 | 说明 | 认证 |
|---|---|---|
| `/PzhuXGNew/Sys/UserLogin.aspx` | 登录页（GB2312） | 无 |
| `/PzhuXGNew/Sys/RetrievePwd.aspx` | 找回密码页 | 无 |
| `/PzhuXGNew/Sys/SystemForm/main.htm` | 登录后主页（frameset） | 需会话 |
| `/PzhuXGNew/Sys/SystemForm/Quit.aspx` | 退出/未登录跳转 | 无 |
| `/PzhuXGNew/Sys/SystemForm/top.aspx` | 顶栏 | 需会话 |
| `/PzhuXGNew/Sys/SystemForm/Left.aspx` | 左栏菜单 | 需会话 |
| `/PzhuXGNew/Sys/SystemForm/MainFrame.aspx` | 主内容区 | 需会话 |
| `/PzhuXGNew/Sys/SystemForm/Bottom.aspx` | 底栏 | 需会话 |
| `/PzhuXGNew/Sys/SystemForm/left.htm` | 折叠搜索条（静态） | 无 |

`main.htm` 的 frameset 布局：

```
rows: 70 / * / 37
  顶: top.aspx
  中: Left.aspx | left.htm | (MainTop.aspx / MainFrame.aspx / MainTop.aspx)
  底: Bottom.aspx
```

未登录访问任一受保护 `.aspx` → `302 Location: .../Quit.aspx?ReturnUrl=<原路径>`。

## 2. 登录页（UserLogin.aspx）

- **GET** `/PzhuXGNew/Sys/UserLogin.aspx` → HTML 表单，编码 GB2312。
- 关键隐藏字段（每次响应重新生成）：

| 字段 | 说明 |
|---|---|
| `__VIEWSTATE` | WebForms 状态 |
| `__VIEWSTATEGENERATOR` | 固定值 `BD20C86D` |
| `__EVENTVALIDATION` | WebForms 事件校验 |
| `posx` | 提交时由 JS 填入 RSA 密文 |

- 可见字段：`UserName`（账号）、`Password`（密码）、`codeInput`（验证码）、
  `code-box`（显示验证码的 `<div>`）、提交按钮 `queryBtn`。

- **POST** 同一个 `UserLogin.aspx`，`Content-Type: application/x-www-form-urlencoded`，
  表单字段同上，`queryBtn=登 录`。提交时 `onclick="return cmdEncrypt()"`，
  核心逻辑在页面内联脚本：

```javascript
function cmdEncrypt() {
    if (!check()) return false;
    setMaxDigits(131);
    var key = new RSAKeyPair("010001", "", "<1024-bit 模数>");  // 公钥在页面里
    document.getElementById("posx").value =
        encryptedString(key,
            base64encode(strUnicode2Ansi(UserName)) + "\\" +
            base64encode(strUnicode2Ansi(Password)));
    document.getElementById("Password").value = "********";
}
```

  明文密码在提交前被替换为 `********`，真正传给服务端的是 `posx` 密文。
  依赖脚本：`jscript/rsa/{Barrett,BigInt,CodeManage,RSA}.js`、
  `jscript/base64.js`（`base64.js` 在 `DormitoryWeb` 也用到）、`jscript/login.js`。

- 登录成功：服务端下发 ASP.NET 表单认证 Cookie，浏览器跳转（目标由服务端决定，
  登录脚本里读到 `redirect_uri` / `hidGetInfo` 两个隐藏字段，但本页 HTML 未包含它们，
  可能由母版页或服务端条件渲染）。

### 2.1 另一套 AJAX 登录分支（未在登录按钮上使用）

`jscript/login.js` 的 `#queryBtn1` 处理器走 AJAX：

- **POST** `<hidCheckUser 的值>`，`data: {UserId, StrPW}`，`dataType: JSON`
- 返回值语义：

| 返回值 | 含义 |
|---|---|
| `-1` | 账户不存在 |
| `0` | 密码或账户不正确 |
| `-2` | 组织机构代码过期（跳 `hidUnitEidt`） |
| `-3` | 待审核 |
| `1` | 未激活 |
| 其它 | 成功，跳 `redirect_uri` 或 `hidGetInfo` |

`#hidCheckUser` / `#hidGetInfo` / `#hidUnitEidt` / `#redirect_uri` 在抓取的登录页
HTML 中未出现赋值，来源待确认。本页面实际提交路径是 `cmdEncrypt()` 表单 POST，
不是这个 AJAX 分支。

### 2.2 验证码（前端生成）

`jscript/login.js` 的 `code()`：

- 随机取 4 位字符（字符集：2–9、部分小写字母去掉易混字符、部分大写字母），
  写入 `#code-box` 的 `text()`。
- `check()` 只比较 `#codeInput` 与 `#code-box` 的文本（均转小写）。
- 未发现服务端图片验证码端点（`Code.aspx` / `ValidateCode.aspx` / `CheckCode.aspx`
  为 404；`SystemForm/Code.aspx` 为 302 到登录）。

结论：验证码是纯前端交互校验，不构成服务端安全边界。本目录记录该事实用于说明
「自动化登录的技术门槛不在验证码」，**本项目不实现任何登录自动化或绕过**。

## 3. 找回密码（RetrievePwd.aspx）

- **GET** `/PzhuXGNew/Sys/RetrievePwd.aspx` → HTML 表单。
- 字段：`UserId`（账号）、`IdCard`（身份证）、`MoveTel`（手机号）、
  `PwdCheckCode`（验证码），提交 `BtnYes`（下一步，WebForms PostBack）。
- 后续步骤需完成前一步才会展开，未深入探查。

## 4. 公开门户（Website/）

与 `Sys/` 同 IP 的另一子系统，无需登录，内容接近 `campus/` 的公告类：

- **GET** `/PzhuXGNew/Website/` → 学生管理系统门户首页，标题「攀枝花学院学生管理系统首页」，
  厂商元信息「学工管理系统，www.centersoft.cn」。
- 可见栏目及入口（链接参数为加密串，如 `Home/NewsList?DDVGNCAUcUtUAzDWDt5RLw==.shtml`）：

| 栏目 | 入口 |
|---|---|
| 首页 | `/PzhuXGNew/Website/Home/Index` |
| 部门概况 | `/PzhuXGNew/Website/Home/InfoShow?...shtml` |
| 思想教育 / 网络思政 / 学生管理 / 规章制度 | `/PzhuXGNew/Website/Home/NewsList?...shtml` |
| 学生资助 | `/PzhuXGNew/Website/../StuHelp` |
| 资料下载 | `/PzhuXGNew/Website/File/DownloadList?...shtml` |
| 「一站式」学生社区建设 | `/PzhuXGNew/Website/../DormitoryWeb`（即 `dormitory/` 源） |
| 站内搜索 | `/PzhuXGNew/Website/Home/SearchNews?page=1&title=<关键词>` |

这些页面是 L0 公开数据，技术上可并入 `campus/` 的公告体系；本次只记录入口，
未解析列表/详情字段。若将来接入，需另起一份端点文档补齐字段映射。

## 5. 客户端约定与错误判定

| 项 | 值 |
|---|---|
| 编码 | 登录/办公平台 GB2312；Website 门户 UTF-8 |
| 认证 | ASP.NET 表单认证 Cookie；RSA 密文在 `posx` 字段 |
| 受保护端点判定 | HTTP 302 且 `Location` 含 `Quit.aspx` → 未登录/会话过期 |
| 页面依赖 | WebForms 的 `__VIEWSTATE` / `__EVENTVALIDATION` 每次响应需重新提取 |
| 数据分级 | 登录后内容为 L1，凭据为 L2；工具不可见、不可出站 |
| 本项目边界 | 不实现登录自动化、不绕过验证码、不写入上游系统 |

## 6. 未覆盖 / 待确认

- 登录后的业务端点（档案、成绩、资助、奖惩等具体 `.aspx` 与参数）——未登录，未探查。
- `#hidCheckUser` 等隐藏字段的实际赋值来源。
- `Website/` 各栏目的列表/详情字段结构与分页规则。
- 是否存在独立的 JSON/WebService 接口（`.asmx` / `.ashx` / Web API）——未发现，未穷举。
- 是否已有其它系统在使用同一套账号（与 `zx` 智行是否互通）——未知。

上述内容在获得授权账号或明确需求前不应继续探查；接入前需先改 `Docs/Design/`。
