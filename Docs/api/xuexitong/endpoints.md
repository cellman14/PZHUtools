# 学习通端点表

> 逆向所得，无官方承诺；字段名以页面实测为准。所有示例值均为占位值。

## 1. 登录页取 uuid/enc

- **GET** `https://passport2.chaoxing.com/login`
- 鉴权：无
- 请求：无参数；需桌面浏览器 UA
- 返回：HTML，含 `<input id="uuid" value="…">` 与 `<input id="enc" value="…">`
- 失败：HTTP 非 200，或页面结构变化导致找不到 uuid/enc（`SessionError`）

## 2. 生成二维码

- **GET** `https://passport2.chaoxing.com/createqr`
- 参数：`uuid=<登录页 uuid>`、`fid=-1`
- 返回：PNG 图片字节
- 失败：HTTP 非 200，或内容不是 PNG（`SessionError`）

## 3. 轮询扫码状态

- **POST** `https://passport2.chaoxing.com/getauthstatus`
- 表单：`enc=<enc>`、`uuid=<uuid>`
- 返回：JSON
  | 字段 | 含义 |
  |---|---|
  | `status` | 成功标记（`true` / `1` / `"true"`） |
  | `type` | 状态码：`"2"` 过期、`"6"` 取消，其他为等待 |
  | `mes` | 提示文案（可能含「失效」「取消」） |

- 行为：成功即登录完成；过期/取消是终态，需要重新生成二维码。

## 4. 账号密码登录

- **POST** `https://passport2.chaoxing.com/fanyalogin`
- 表单（`application/x-www-form-urlencoded`）：
  | 字段 | 值 |
  |---|---|
  | `fid` | `-1` |
  | `uname` | AES-128-CBC(账号) 的 Base64 |
  | `password` | AES-128-CBC(密码) 的 Base64 |
  | `refer` | 空 |
  | `t` | `true` |
  | `forbidotherlogin` | `0` |
  | `validate` | 空（需验证码时上游会拒绝） |
  | `doubleFactorLogin` / `independentId` / `independentNameId` | `0` |
- 返回：JSON；`status` 为真表示成功；失败原因依次取
  `msg2`、`mes`、`message`、`msg`。
- 备注：加密密钥固定于前端脚本（见实现 `TRANSFER_KEY`），IV 为密钥前 16 字节。

## 5. 课程/班级列表（会话校验同用）

- **GET** `https://mooc1-api.chaoxing.com/mycourse/backclazzdata`
- 鉴权：Cookie
- 返回：JSON
  - `result`：`1` 为正常；其他值为会话失效
  - `channelList[]`：每个元素含 `cpi`、`key`、`content`
    - `content.id` → 班级 `class_id`
    - `content.course.data[0].id` → 课程 `course_id`
    - `content.course.data[0].name` → 课程名
    - `content.course.data[0].teacherfactor` → 教师
- 失败：非 200 / 非 JSON / `result != 1`（`SessionError`）

## 6. 作业列表（移动端「全部作业」）

- **GET** `https://mooc1-api.chaoxing.com/work/stu-work`
- 鉴权：Cookie
- 返回：HTML；解析 `ul.nav > li`
  - 每行 `li[data]` 为跳转地址，查询串含 `courseId`、`clazzId`、`taskrefId`
  - `div[role=option] > p` 为标题
  - `span[aria-hidden=true]`：`class` 含 `fr` 为剩余时间；
    以《》包裹为课程名；`class` 含 `status`（或文本命中状态词）为状态
  - 状态集合：`未提交`、`待重做` 视为待办；`已完成`、`待批阅`、`已提交` 视为完成
- 备注：默认只保留待办；`include_done=True` 时保留全部（Feed 历史用）。

## 7. 作业详情（补截止时间）

- **GET** 列表行 `data` 属性给出的 URL（`mooc1-api.chaoxing.com/work/detail?...`）
- 鉴权：Cookie
- 返回：HTML；纯文本中匹配**显式标签**「截止时间：MM-DD HH:MM」
  - 只有「开始时间」时不得当作截止时间
  - 交叉年份按下述规则：解析时间早于当前时间较多时视为下一年
- 失败：非 200 或页面无标签 → 截止时间留空（不影响其它字段）

## 8. 考试列表（移动端「全部考试」）

- **GET** `https://mooc1-api.chaoxing.com/exam-ans/exam/phone/examcode`
- 鉴权：Cookie
- 返回：HTML
  - 标题：`dl.ks_text > dt`；剩余时间：`dl.ks_text > dd`
  - 状态：优先 `span.ks_state`，否则从 `aria-label`/`title` 中提取
    「考试状态：xxx」
  - 过期：`div.ks_pic img[src]` 命中过期图标
  - 跳转：`li[data]`，缺失时回退 `<a href>`（必须含
    `courseId/classId/taskrefId/cpi` 之一）
  - 课程名：无障碍文案中的《课程名》
- 失败：HTTP 非 200（`SessionError`）

## 9. 考试说明（补起止时间）

- **GET** `https://mooc1.chaoxing.com/exam-ans/exam/test/examcode/examnotes`
- 参数：`courseId`、`classId`（接口也接受 `clazzId` 回退）、`examId`
  （与列表 `taskrefId` 相同）、`cpi`
- 返回：HTML；正则提取「开始时间：YYYY-MM-DD HH:MM(:SS)」与
  「结束时间：…」；课程名取《…》或「课程名称：…」
- 失败：非 200、或页面出现「用户登录/忘记密码」（会话失效）→ 留空
- 备注：逐条请求，默认 0.25s 间隔，避免触发风控。

## 10. 收件箱通知列表

- **POST** `https://notice.chaoxing.com/pc/notice/getNoticeList`
- 鉴权：Cookie
- 表单（`application/x-www-form-urlencoded`）：
  `type=2`、`notice_type=99`、`lastValue=`（分页游标，首页为空）、
  `sort=`、`folderUUID=`、`kw=`、`startTime=`、`endTime=`、`gKw=`、`gName=`、
  `year=`、`tag=`、`fidsCode=`、`queryFolderNoticePrevYear=0`、
  `filterSenderPuids=`、`filterTags=`
- 返回：JSON
  | 字段 | 含义 |
  |---|---|
  | `status` | 必须为 `true` |
  | `notices.list[]` | 通知行 |
  | `notices.list[].idCode` / `uuid` | 消息 ID（去重键） |
  | `title` | 标题 |
  | `content` | 正文 HTML（转纯文本） |
  | `createrName` | 发送者 |
  | `insertTime` | 秒或毫秒时间戳（>1e10 视为毫秒） |
  | `isread` / `redDot` | 均为 `"0"` 才算未读 |
  | `sourceUrl` | 原文链接；缺失时用 `sendTag` 拼详情页 |
  | `sendTag` | 详情页查询参数 |
- 失败：`status != true`、缺 `notices` 或非 JSON（`SessionError`）

## 11. 桌面课程入口（构造链接用）

- **GET** `https://mooc1.chaoxing.com/visit/stucoursemiddle`
- 参数：`courseid`、`clazzid`、`cpi`、`ismooc2=1`、`v=2`、
  `pageHeader=8`（作业）/ `9`（考试）
- 说明：上游会再下发 `enc`/`t`；缺任一身份参数时不生成链接，绝不猜测班级。

## 12. 学习统计令牌

- **GET** `https://stat2-ans.chaoxing.com/study-data/index`
- 参数：`courseid`、`clazzid`、`cpi`、`ut=s`
- 请求头：必须带课程页 Referer（`https://mooc1.chaoxing.com/mycourse/studentcourse?courseId=…&clazzid=…`）
- 返回：HTML，含 `<input id="pEnc" value="…">` 与 `jobEnc = '…'`
- 失败：
  - 403 + 「长时间没有操作 / 没有此页面访问权限」→ 会话或 Referer 问题（`SessionError`）
  - **202 / 404 / 200 的提示页** + 「【9010】操作异常，请输入图片中的验证码」
    或 `mooc-statistics` 调试页 → 风控要求验证码（`CaptchaRequired`）
- 备注：令牌是每次统计会话现取的；拿到后用于后续 job/sign/work 与任务点分页。

## 13. 学习统计摘要（任务点 / 签到 / 作业）

- **GET** `https://stat2-ans.chaoxing.com/study-data/job`
  - 返回 JSON `data.publishJobNum`（任务点总数）、`data.job`（完成数）、
    `data.jobPer`（完成率）、`data.jobRank`（班级排名）、`data.studentCount`
- **POST** `https://stat2-ans.chaoxing.com/study-data/sign`
  - 表单：`clazzid`、`courseid`、`cpi`、`ut=s`、`pEnc`
  - 返回 JSON：`allCount`、`attendanceCount`、`realAbsenceCount`、`signPer`
- **GET** `https://stat2-ans.chaoxing.com/study-data/work`
  - 返回 JSON `data.receivedNum`（应交）、`data.finishCount`（已交）、
    `data.workScore`（得分，字符串或数字）
- 失败：非 200、非 JSON、验证码提示页（`CaptchaRequired`）

## 14. 签到明细（含发起教师）

- **GET** `https://mobilelearn.chaoxing.com/v2/apis/signStat/getActiveList`
- 参数：`classId`、`courseId`、`puid`（Cookie 的 `_uid`/`UID`）、`pageSize=9999`
- 请求头：Referer `https://mobilelearn.chaoxing.com/page/sign/signStatisticsDetail`
- 返回：JSON `result=1` 时 `data.list[]`。实测响应字段仅下列 13 个（52 门课 469 条记录，
  2026-12-17）：
  | 字段 | 含义 | 出现条件 |
  |---|---|---|
  | `activeid` | 活动 ID | 总是 |
  | `attendid` | 我的签到记录 ID | 有签到记录时 |
  | `name` | 活动名称（可能为空） | 总是 |
  | `creatorName` | 发起教师 | 总是 |
  | `createUid` / `createxxuid` | 发起者标识（字符串，实名信息） | 总是 |
  | `starttime` | 签到开始时间，带毫秒（部分记录无毫秒） | 总是 |
  | `submittime` | 我的提交时间 | 有签到记录时 |
  | `updatetime` | 记录更新时间戳，毫秒 | 有签到记录时 |
  | `status` | 活动状态，实测恒为 `2`（已结束） | 总是 |
  | `userStatus` | 0/5 缺勤、1 已签、2 代签、4 请假、7 病假、8 事假 | 有签到记录时 |
  | `other_id` | 签到类型码，见下表 | 总是 |
  | `activeType` | 活动类型，实测恒为 `2` | 总是 |
- 签到类型 `other_id` 实测分布（同上样本）：
  | 码 | 含义 | 条数 |
  |---|---|---|
  | 0 | 普通签到 | 32 |
  | 2 | 二维码签到 | 401 |
  | 3 | 手势签到 | 7 |
  | 4 | 位置签到 | 21 |
  | 5 | 签到码签到 | 8 |
  未知码仍按「签到」处理，不猜测。
- `result=0` + `errorMsg="无此用户数据"`：课程没有签到活动，按空明细处理，不算失败。
- 其他 `result != 1`：`SessionError`。
- 实测结论：响应**不含**「人脸验证」「滑块验证」「签到窗口结束时间」字段，签到类型码也
  没有人脸 / 滑块。这三个字段并非「尚未确认」而是**上游不返回**，不得臆造。时间类字段只有
  `starttime`（开始）、`submittime`（提交）、`updatetime`（更新戳），没有签到窗口结束时间。
  要支持人脸 / 滑块 / 结束时间需另找上游接口，属于改设计范围。

## 15. 任务点明细（分页）

- **GET** `https://stat2-ans.chaoxing.com/stat2/task/s/progress/detail`
- 参数：`clazzid`、`courseid`、`cpi`、`ut=s`、`pEnc`（jobEnc）、
  `page`、`pageSize=16`、`status=0`
- 请求头：Referer 为 `/stat2/task/s/index?...`（带同一组身份参数）
- 返回：JSON `data.results[]`（章节）→ `list[]`（任务点），
  `data.pageInfo.totalPage` 控制分页；超过 16 条/页上游会返回 400。
- 失败：非 200、非 JSON、验证码提示页（`CaptchaRequired`）。

## 16. 课程结课状态

- 课程列表 `content.state == 1` 对应桌面「已开启结课模式」（学习不再统计成绩）；
  与桌面课程列表页上的「已开启结课模式」文案一致。
- `content.isstart` / `isretire` / `course.coursestate` 不能可靠区分是否结课，
  不要用它们做过滤；`state` 才是可靠信号。
- 已结课课程仍可能保留历史统计，页面默认收起，可切换「已结课」筛选查看。
