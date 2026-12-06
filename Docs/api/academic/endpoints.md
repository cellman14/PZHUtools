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
  "cookie_details": [{"name": "JSESSIONID", "value": "<placeholder>",
                      "domain": "jwci.pzhu.cn", "path": "/"}],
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

## 7. 主页与菜单结构（2026-12-06 实测）

- **GET** `http://jwci.pzhu.cn/jsxsd/framework/xsMain.jsp`
- 已登录返回主框架页；内容区 iframe 为
  `/jsxsd/framework/xsMain_new.jsp?t1=1`（个人中心首页，AJAX 小组件 `main_index_*`）。
- 菜单不是 `<a href>` 导航，而是 `li.item-file` 元素，入口 URL 在 `data-url`：

  ```html
  <li class="item-file" onclick="showMenuErji(this,'名称','3')"
      data-sjcode="NEW_XSD_PYGL_WDKB_XQLLKB" data-url="/jsxsd/相对路径">
  ```

  页面中同名 `NEW_XSD_*` 锚点均为 `href="#"`，不直接导航。
- 实测共 68 个菜单入口（`li.item-file[data-url]`），`data-url` 统一以 `/jsxsd` 开头；
  `data-sjcode` 前缀区分分组：`NEW_XSD_WDZM`（个人桌面）、`NEW_XSD_XJCJ`（学籍与成绩）、
  `NEW_XSD_PYGL`（培养管理）、`NEW_XSD_KSBM`（考试与报名）、`NEW_XSD_SJHJ`（实践环节）、
  `NEW_XSD_JXPJ`（教学评价）、`NEW_XSD_ZDDS`（指导导师）。
- 全量入口清单（68 项，含写操作入口）见 [catalog.md](catalog.md)。
- 会话空闲约 30 分钟后过期；过期后任意页面返回登录页（标题「登录」，
  含 `userAccount`+`btn-login`，`showMsg` 提示「请先登录系统」）。
  复用存量 Cookie 前先做一次页面校验，失效则重新登录。

## 8. 成绩查询（2026-12-06 实测）

- 入口框架页 **GET** `/jsxsd/kscj/cjcx_frm`：frameset，含查询页 `cjcx_query`
  与默认列表 `cjcx_list?kksj=<当前学期>`。
- 查询页 **GET** `/jsxsd/kscj/cjcx_query`，表单 `kscjQueryForm`：

  | 字段 | 说明 |
  |---|---|
  | `kksj` | 学期下拉，`<学年>-<学期>`；空串=全部学期 |
  | `kcxz` | 课程性质下拉：空串 / `01`–`07` |
  | `kcmc` | 课程名关键字 |
  | `xsfs` | 显示方式：`all`（全部）/ `max`（最高成绩） |
  | `fxkcmc` | 辅修课程名 |
  | `kcsxshid`、`xkjs01idshid`、`sfxsbcxq` | 隐藏字段 |

  表单提交到 `cjcx_list`。
- 成绩列表 **GET** `/jsxsd/kscj/cjcx_list`：
  - 参数：`kksj`（空=全部学期）、`kcxz`、`kcmc`、`xsfs=max`。
  - `kksj` 已实测（空串与按学期均返回对应列表）；其余字段取自查询页表单，未逐一验证。
  - 返回个人成绩 HTML 表格，属敏感数据，不导出、不落盘。
- 等级考试成绩 **GET** `/jsxsd/kscj/djkscj_list`：返回 HTML 表格。

## 9. 考试安排（2026-12-06 实测）

- 查询页 **GET** `/jsxsd/xsks/xsksap_query`，表单 `ksapQueryForm`：

  | 字段 | 说明 |
  |---|---|
  | `xnxqid` | 学期下拉，默认选中当前学期 |
  | `xqlb` | 考试类别：空串=全部，`1` / `2` / `3` |
  | `xqlbmc` | 类别名称，随 `xqlb` 联动 |

  页面 JS：当 `xqlb != ""` 时把表单 action 改为 `/jsxsd/xsks/xsksap_list` 并提交。
- 列表 **POST** `/jsxsd/xsks/xsksap_list`：
  - 请求体：`xnxqid`、`xqlb`、`xqlbmc`。
  - 实测当学期 `xqlb` 空串与 `3` 返回相同完整列表；`1`、`2` 为各分类（当学期为空表）。
  - 返回 HTML 表格。
- 随堂考试：查询页 **GET** `/jsxsd/xsks/xsstk_query`；列表 **POST**
  `/jsxsd/xsks/xsstk_list`（参数按同页表单，未单独验证）。

## 10. 选课结果（2026-12-06 实测）

- 查询页 **GET** `/jsxsd/xkgl/xsxkjgcx`：表单 `sxkyxQueryForm`，字段仅 `xnxqid`
  （学期下拉）。页面初始化 JS 直接把 action 设为 `/jsxsd/xkgl/loadXsxkjgList` 并 submit。
- 列表 **POST** `/jsxsd/xkgl/loadXsxkjgList`：
  - 请求体：`xnxqid`（学期；空串=全部）。
  - 返回 HTML 表格（标题「选课管理 -选课结果查询」），换学期返回对应结果。
- 选课中心 **GET** `/jsxsd/xsxk/xklc_list`：列出选课轮次，轮次内链接形如
  `xsxk_index?jx0502zbid=…`、`xklc_view?jx0502zbid=…`；可用性取决于当前是否处于选课季。
  轮次内的选课/退课属写操作，未调用（见 §12）。

## 11. 其他只读页面（2026-12-06 实测）

以下页面均以 GET 验证返回 HTTP 200 与数据表格；打印/导出接口未调用。

| 功能 | 端点 | 说明 |
|---|---|---|
| 学籍卡片 | `/jsxsd/grxx/xsxx` | 个人学籍表格；照片 `grxx/xszpLoad`；打印/导出 `xsxx_print.do`、`xsxx_printpdf.do` 等 |
| 教学周历 | `/jsxsd/jxzl/jxzl_query` | 表格页；打印 `jxzl_print.do` |
| 培养方案及完成情况 | `/jsxsd/pyfa/topyfamx` | 多表页（方案+完成情况）；明细 `?jx0301id=` |
| 执行计划 | `/jsxsd/pyfa/pyfa_query` | 表格页；课表关联 `pyfa_kbxx.do?jx02id=` |
| 教学进程 | `/jsxsd/pyfa/pyfajc_query` | 表格页 |
| 辅修培养方案明细 | `/jsxsd/pyfa/tofxpyfamx` | 表格页 |
| 辅修执行计划 | `/jsxsd/pyfa/fxpyfa_query` | 表格页 |
| 已收公告 | `/jsxsd/ggly/ysgg_query` | 同页表单筛选/分页；详情 `ggly_show?ggid=` |
| 消息通知 | `/jsxsd/ggly/xxtz_query` | 同页表单筛选/分页 |
| 已收留言 | `/jsxsd/ggly/ysly_query` | 详情 `ggly_show?dpt=ly&ggid=`；回复属写（§12） |
| 文档内容管理 | `/jsxsd/wdgl/wdnr_list` | 列表页；详情 `wdnr_detail?id=` |
| 创新学分查询 | `/jsxsd/pyfa/cxxf_query` | 表格页 |
| 学籍预警查询 | `/jsxsd/xsxj/xsyjxx.do` | 查询表单 POST 同页 |
| 学籍异动信息 | `/jsxsd/xsxj/xsydxx.do` | 列表页；新增/编辑属写（§12） |
| 毕业情况查询 | `/jsxsd/xxwcqk/byqkcx.do` | 查询表单 POST 同页 |
| 学习完成情况(性质) | `/jsxsd/xxwcqk/xxwcqk_idxOnlb.do` | 数据子接口 `xxwcqkOnkclb.do` |
| 学习完成情况(体系) | `/jsxsd/xxwcqk/xxwcqk_idxOntx.do` | 数据子接口 `xxwcqkOnkctx.do`；下拉 `xxwcqk_loadNdzy.do` |
| 学习完成情况(属性) | `/jsxsd/xxwcqk/xxwcqk_idxOnxz.do` | 数据子接口 `xxwcqkOnkcxz.do` |
| 指导过程 | `/jsxsd/dsgl/xsd_zdgc_list` | 列表；查询 `toFindzdrw`；打印 `do_Print_zdrw` |
| 选择导师 | `/jsxsd/xsks/zdds_query` | 列表 `zdds_list`；选择属写 |
| 指导任务 | `/jsxsd/view/dszdgl/zdrw_query.jsp` | 列表 `dsgl/zdrw_list` |
| 班级课表 | `/jsxsd/kbcx/kbxx_xzb` | 表单 POST 到 `kbxx_xzb_ifr`；辅助 `getZyByAjax`、`querySkbj` |
| 教师课表 | `/jsxsd/kbcx/kbxx_teacher` | 表单 POST 到 `kbxx_teacher_ifr`；辅助 `queryJs` |
| 教室课表 | `/jsxsd/kbcx/kbxx_classroom` | 表单 POST 到 `kbxx_classroom_ifr`；辅助 `getJxlByAjax`、`skjsSelect.do` |
| 课程课表 | `/jsxsd/kbcx/kbxx_kc` | 表单 POST 到 `kbxx_kc_ifr`；辅助 `queryKc` |
| 各类课表查询 | `/jsxsd/view/kbxx/kbcx/llsykb_frm.jsp` | 汇总框架页 |
| 缓考申请 | `/jsxsd/kscj/hksq_query` | 查询页；列表 `hksq_list`、`hksq_query_ajax`；提交属写（§12） |
| 免听申请 | `/jsxsd/kscj/xsmtsq_query` | 查询页；列表 `xsmtsq_list`；提交属写（§12） |
| 重修报名选课 | `/jsxsd/kscj/cxbmxk_query` | 查询页；报名/缴费属写（§12） |
| 社会考试报名 | `/jsxsd/xsdjks/xsdjks_list` | 报名页；提交属写（§12） |
| 创新学分申报 | `/jsxsd/pyfa/cxxfsb_query` | 查询页；申报 `cxxfsb_add` 属写（§12） |
| 开放实验预约 | `/jsxsd/view/syjx/kfsy_find.jsp` | 表单 POST `syjx/findSyKfYyKc.do`；预约属写 |
| 实验室信息查询 | `/jsxsd/view/syjx/sysxx_find.jsp` | 表单 POST `syjx/findSysxx.do` |
| 实验预约管理 | `/jsxsd/view/syjx/syyy_find.jsp` | 表单 POST `syjx/findSyYyKc.do` |

## 12. 写操作入口（已识别，未调用）

下表仅记录扫描时从页面表单/链接中提取的端点名，参数与副作用均未验证。
开发相关功能前必须在测试环境中逐一确认，禁止直接对真实账号盲调。

| 功能 | 页面入口 | 写端点 | 说明 |
|---|---|---|---|
| 修改个人信息 | `/jsxsd/grsz/grsz_xggrxx.do` | 同页表单 | 未调用 |
| 修改密码 | `/jsxsd/grsz/grsz_xgmm` | `grsz_pwdjy`（校验） | 未调用 |
| 留言回复 | `/jsxsd/ggly/ysly_query` | `ggly_lyhf?ggid=` | 未调用 |
| 成绩查卷申请 | `/jsxsd/kscj/cjfh_list` | 同页表单 | 未调用 |
| 成绩认定 | `/jsxsd/kscj/cjrd_list` | `cjrd_add_framset` | 未调用 |
| 专业分流提交 | `/jsxsd/xsxj/toQueryZyfl.do` | POST `xsxj/submitZy.do` | 未调用 |
| 方向分流提交 | `/jsxsd/xsxj/toQueryfxfl.do` | POST `xsxj/submitFx.do` | 未调用 |
| 学籍异动新增 | `/jsxsd/xsxj/xsydxx.do` | `xsxj/xsydxxAdd.do` | 未调用 |
| 学籍信息编辑 | `/jsxsd/xsxj/xjxxgl.do` | `xsxj/toEditxsxx.do` | 未调用 |
| 提前毕业申请 | `/jsxsd/tsbygl/tqby_sq` | `tqby_sqbm` / 撤销 `tqby_qxbm` | 未调用 |
| 延后毕业申请 | `/jsxsd/tsbygl/yhby_sq` | `yhby_sqbm` / 撤销 `yhby_qxbm` | 未调用 |
| 教材确认 | `/jsxsd/nxsjc/jccx` | POST `nxsjc/xsjcqr` | 未调用 |
| 辅修报名 | `/jsxsd/fxgl/fxbmxx_query` | `fxgl/fxbmxx` | 未调用 |
| 毕业设计上传/提交 | `/jsxsd/bysj/*` | `bybg.do`、`bybgmp.do`、`byktbg.do`、`bybglw.do`、`bybgyw.do` 等 | 未调用 |
| 学生选题 | `/jsxsd/bysj/xsxt.do` | 选题表单 | 未调用 |
| 缓考申请 | `/jsxsd/kscj/hksq_query` | 同页申请表单 | 未调用 |
| 免听申请 | `/jsxsd/kscj/xsmtsq_query` | 同页申请表单 | 未调用 |
| 重修报名 | `/jsxsd/kscj/cxbmxk_query` | `cxbm_jf`、`cxjfpzSongshen.do`、`cheshen.do` | 未调用 |
| 社会考试报名 | `/jsxsd/xsdjks/xsdjks_list` | 报名表单 | 未调用 |
| 创新学分申报 | `/jsxsd/pyfa/cxxfsb_query` | `cxxfsb_add` | 未调用 |
| 社考成绩替换申请 | `/jsxsd/kscj/skrd_add_framset` | `skrd_add_left/right/botton` | 未调用 |
| 学生评价 | `/jsxsd/xspj/xspj_find.do` | 评价表单 | 未调用 |
| 选课中心操作 | `/jsxsd/xsxk/xklc_list` | `xsxk_index?jx0502zbid=`（选课/退课） | 未调用 |
