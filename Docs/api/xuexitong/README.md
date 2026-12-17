# 学习通（超星）接口逆向说明

实现：`App/Adapters/chaoxing/`；App 侧通过 `Src/Boot/ChaoxingBoot.py` 入站。
本文只描述读取类接口与登录；不涉及发消息、交作业、考试作答等写操作。

## 站点与职责

| 站点 | 用途 |
|---|---|
| `passport2.chaoxing.com` | 登录页、二维码、扫码状态、账密登录 |
| `mooc1-api.chaoxing.com` | 移动端课程/作业/考试列表（JSON 或 HTML） |
| `mooc1.chaoxing.com` | 桌面端课程入口、考试说明页 |
| `notice.chaoxing.com` | 收件箱通知列表 |
| `stat2-ans.chaoxing.com` | 官方「学习记录」统计（任务点/签到/作业/任务点明细） |
| `mobilelearn.chaoxing.com` | 签到明细（含发起教师与我的状态） |

## 认证

### 扫码登录（主路径）

1. `GET https://passport2.chaoxing.com/login`：页面内有两个隐藏 input，
   `#uuid` 与 `#enc`；必须使用桌面浏览器 UA（移动 UA 可能拿不到）。
2. `GET https://passport2.chaoxing.com/createqr?uuid=<uuid>&fid=-1`：
   返回 PNG 字节（`\x89PNG` 开头），即二维码图片。
3. 手机学习通 App 扫码确认；期间轮询
   `POST https://passport2.chaoxing.com/getauthstatus`（表单 `enc`、`uuid`）。
4. 轮询响应 JSON：
   - `status` 为 `true`/`1`/`"true"` → 成功，Session 已带登录 Cookie；
   - `type == "2"` 或 `mes` 含「失效」→ 二维码过期，需重新生成；
   - `type == "6"` 或 `mes` 含「取消」→ 用户取消；
   - 其他 → 继续等待（建议 2 秒间隔，180 秒超时）。
5. 成功后用 `GET backclazzdata` 校验 Cookie 可用，再落盘。

### 账号密码登录

1. `GET https://passport2.chaoxing.com/login` 建立会话（同时取 Cookie）。
2. `POST https://passport2.chaoxing.com/fanyalogin`（表单）：
   `fid=-1`、`uname`、`password` 均为 AES-128-CBC 加密后的 Base64；
   传输密钥固定在前端脚本中（实现见 `App/Adapters/chaoxing/password_login.py`
   的 `TRANSFER_KEY`），加密后 `t=true`、`forbidotherlogin=0`、`validate=""` 等。
3. 响应 JSON `status` 为真表示通过；`msg2`/`mes`/`message` 为失败原因。
   部分账号会要求验证码/二次验证，此时 `status` 报错或后续课程接口校验失败，
   本项目把后者也当作登录失败（提示重新扫码）。

### Cookie 语义与失效

- 登录后 Cookie 域为 `.chaoxing.com`；关键身份 Cookie 是 `UID`（或 `_uid`）。
- 本地存档形状：`{"cookies": {name: value}, "uid": "...", "saved_time": "ISO"}`。
- 失效判定：`GET https://mooc1-api.chaoxing.com/mycourse/backclazzdata`
  - HTTP 非 200、非 JSON、或 `result != 1` → `SessionError`（Cookie 失效）。

## 数据能力

| 能力 | 端点（详见 `endpoints.md`） | 说明 |
|---|---|---|
| 课程/班级 | `GET /mycourse/backclazzdata` | `channelList` 提供课程与班级身份 |
| 作业列表 | `GET /work/stu-work` | HTML 列表；默认过滤已完成/待批阅 |
| 作业详情 | 列表行 `data` 属性的 URL | 只用于读取显式标注的截止时间 |
| 考试列表 | `GET /exam-ans/exam/phone/examcode` | HTML 列表；可判过期 |
| 考试说明 | `GET /exam-ans/exam/test/examcode/examnotes` | 补齐开始/结束时间 |
| 收件箱 | `POST /pc/notice/getNoticeList` | JSON 列表（分页游标 `lastValue`） |
| 学习统计 | `GET /study-data/index` → `job` / `sign` / `work` | 课程摘要；`pEnc`/`jobEnc` 每次现取 |
| 签到明细 | `GET /v2/apis/signStat/getActiveList` | 含 `creatorName`、`other_id`（普通 / 二维码 / 手势 / 位置 / 签到码）；实测无人脸验证 / 滑块验证 / 结束时间字段，详见 `endpoints.md` 第 14 节 |
| 任务点明细 | `GET /stat2/task/s/progress/detail` | 每页最多 16 条，按 `totalPage` 翻页 |

## 失败与边界

- 页面结构变化时解析器返回空列表或抛 `SessionError`；上层（Data 门面）
  统一翻译成 `AuthRequired`（401）或 `UpstreamError`（502）。
- 作业截止时间只认显式「截止时间」标签；「开始时间」不能当截止时间。
- 考试列表里「未开始」条目可能没有完整跳转参数，此时 `exam_start/end` 为空，
  绝不猜测时间。
- 学习统计接口连续请求后会触发风控：返回 `202`/`404` 提示页或
  「【9010】操作异常，请输入图片中的验证码」。适配器抛 `CaptchaRequired`，
  能力层翻译成 `captcha_required`（400）；后台扫描立即停止并保留旧快照，
  页面提示用户刷新学习通登录态后重试。本项目不实现验证码绕过。
- 签到明细接口对没有签到活动的课程返回 `result=0` +
  `errorMsg="无此用户数据"`，按空明细处理，不视为失败。
- `stat2-ans` 触发验证码时，`mobilelearn` 的签到明细通常仍可用；宿主用它做
  部分详情回退，保证「任课老师签到习惯」不受统计接口风控影响。
- 本项目不保存账号密码；只保存登录后的 Cookie。

## 验证建议

- 扫码流程：DevTools 观察 `createqr` 返回的 PNG 与 `getauthstatus` 轮询体。
- 账密流程：对照 `fanyalogin` 表单值（均为密文），确认 `status` 分支。
- Cookie 校验：清掉 `UID` 后调用 `backclazzdata`，应得到 `result != 1`。
