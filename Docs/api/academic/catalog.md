# 教务系统功能入口目录（68 项）

> 2026-12-06 用已登录会话从 `/jsxsd/framework/xsMain.jsp` 全量解析。
> 状态为当日实测：「可用」= 按菜单入口 GET 返回 200 且非登录页/错误页；
> 各数据接口的实际方法（含 POST）与参数见 [endpoints.md](endpoints.md)，登录与 Cookie 见 [README.md](README.md)。

## 解析方式

菜单不是 `<a href>` 导航，而是 `li.item-file`，入口 URL 在 `data-url`：

```html
<li class="item-file" onclick="showMenuErji(this,'名称','3')"
    data-sjcode="NEW_XSD_PYGL_WDKB_XQLLKB" data-url="/jsxsd/相对路径">
```

- `data-url` 统一以 `/jsxsd` 开头；`data-sjcode` 前缀决定分组。
- 页面中同名 `NEW_XSD_*` 锚点均为 `href="#"`，不直接导航。
- 实测 68 项：67 项可用，1 项 404。

| 分组 | `data-sjcode` 前缀 | 项数 |
|---|---|---|
| 个人桌面 | `NEW_XSD_WDZM` | 7 |
| 学籍与成绩 | `NEW_XSD_XJCJ` | 16 |
| 培养管理 | `NEW_XSD_PYGL` | 18 |
| 考试与报名 | `NEW_XSD_KSBM` | 17 |
| 实践环节 | `NEW_XSD_SJHJ` | 6 |
| 教学评价 | `NEW_XSD_JXPJ` | 1 |
| 指导导师 | `NEW_XSD_ZDDS` | 2 |
| 其他 | — | 1 |
| 合计 | | 68 |

> 备注中的「写，未调用」表示页面含提交/上传/申请表单，扫描时只打开入口页，
> 未触发表单提交；端点清单见 endpoints.md §12。

## 个人桌面（7）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 消息通知 | `/jsxsd/ggly/xxtz_query` | 可用 | 列表页，同页表单筛选/分页 |
| 已收公告 | `/jsxsd/ggly/ysgg_query` | 可用 | 详情 `ggly_show?ggid=` |
| 已收留言 | `/jsxsd/ggly/ysly_query` | 可用 | 详情 `ggly_show?dpt=ly&ggid=`；回复 `ggly_lyhf`（写，未调用） |
| 修改个人信息 | `/jsxsd/grsz/grsz_xggrxx.do` | 可用 | 表单页（写，未调用） |
| 修改密码 | `/jsxsd/grsz/grsz_xgmm` | 可用 | 密码校验 `grsz_pwdjy`（写，未调用） |
| 教学周历查看 | `/jsxsd/jxzl/jxzl_query` | 可用 | 表格页；打印 `jxzl_print.do` |
| 文档内容管理 | `/jsxsd/wdgl/wdnr_list` | 可用 | 列表页；详情 `wdnr_detail?id=` |

## 学籍与成绩（16）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 学籍卡片 | `/jsxsd/grxx/xsxx` | 可用 | 个人学籍表格；打印/导出 `xsxx_*print*.do` |
| 课程成绩查询 | `/jsxsd/kscj/cjcx_frm` | 可用 | frameset：`cjcx_query` + `cjcx_list`（endpoints §8） |
| 成绩查卷申请 | `/jsxsd/kscj/cjfh_list` | 可用 | 申请页（写，未调用） |
| 成绩认定 | `/jsxsd/kscj/cjrd_list` | 可用 | 申请入口 `cjrd_add_framset`（写，未调用） |
| 等级考试成绩 | `/jsxsd/kscj/djkscj_list` | 可用 | 表格页 |
| 提前毕业申请 | `/jsxsd/tsbygl/tqby_sq` | 可用 | 申请 `tqby_sqbm`、撤销 `tqby_qxbm`（写，未调用） |
| 延后毕业申请 | `/jsxsd/tsbygl/yhby_sq` | 可用 | 申请 `yhby_sqbm`、撤销 `yhby_qxbm`（写，未调用） |
| 专业分流 | `/jsxsd/xsxj/toQueryZyfl.do` | 可用 | 查询表单；提交 `submitZy.do`（写，未调用） |
| 方向分流 | `/jsxsd/xsxj/toQueryfxfl.do` | 可用 | 查询表单；提交 `submitFx.do`（写，未调用） |
| 学籍信息管理 | `/jsxsd/xsxj/xjxxgl.do` | 可用 | 列表；编辑 `toEditxsxx.do`（写，未调用） |
| 学籍异动信息 | `/jsxsd/xsxj/xsydxx.do` | 可用 | 列表；新增 `xsydxxAdd.do`、审核记录 `showYDshjl.do` |
| 学籍预警查询 | `/jsxsd/xsxj/xsyjxx.do` | 可用 | 查询表单 POST 同页 |
| 毕业情况查询 | `/jsxsd/xxwcqk/byqkcx.do` | 可用 | 查询表单 POST 同页 |
| 学习完成情况(性质) | `/jsxsd/xxwcqk/xxwcqk_idxOnlb.do` | 可用 | 数据子接口 `xxwcqkOnkclb.do` |
| 学习完成情况(体系) | `/jsxsd/xxwcqk/xxwcqk_idxOntx.do` | 可用 | 数据子接口 `xxwcqkOnkctx.do`；下拉 `xxwcqk_loadNdzy.do` |
| 学习完成情况(属性) | `/jsxsd/xxwcqk/xxwcqk_idxOnxz.do` | 可用 | 数据子接口 `xxwcqkOnkcxz.do` |

## 培养管理（18）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 辅修报名 | `/jsxsd/fxgl/fxbmxx_query` | 可用 | 报名信息（写，未调用） |
| 教室课表查询 | `/jsxsd/kbcx/kbxx_classroom` | 可用 | 表单 POST 到 `kbxx_classroom_ifr`；辅助 `getJxlByAjax`、`skjsSelect.do` |
| 课程课表查询 | `/jsxsd/kbcx/kbxx_kc` | 可用 | 表单 POST 到 `kbxx_kc_ifr`；辅助 `queryKc` |
| 教师课表查询 | `/jsxsd/kbcx/kbxx_teacher` | 可用 | 表单 POST 到 `kbxx_teacher_ifr`；辅助 `queryJs` |
| 班级课表查询 | `/jsxsd/kbcx/kbxx_xzb` | 可用 | 表单 POST 到 `kbxx_xzb_ifr`；辅助 `getZyByAjax`、`querySkbj` |
| 学生教材确认 | `/jsxsd/nxsjc/jccx` | 可用 | 确认 `xsjcqr`（写，未调用） |
| 教材账目信息 | `/jsxsd/nxsjc/jczmxx` | 可用 | 列表 `xsjczm` |
| 辅修执行计划 | `/jsxsd/pyfa/fxpyfa_query` | 可用 | 表格页 |
| 执行计划 | `/jsxsd/pyfa/pyfa_query` | 可用 | 表格页；课表关联 `pyfa_kbxx.do?jx02id=` |
| 教学进程查询 | `/jsxsd/pyfa/pyfajc_query` | 可用 | 表格页 |
| 辅修培养方案明细 | `/jsxsd/pyfa/tofxpyfamx` | 可用 | 表格页 |
| 培养方案及完成情况 | `/jsxsd/pyfa/topyfamx` | 可用 | 多表页；明细 `?jx0301id=` |
| 实验课表查询 | `/jsxsd/syjx/toXskb.do` | 可用 | 既有实验课表端点（endpoints §4） |
| 各类课表查询 | `/jsxsd/view/kbxx/kbcx/llsykb_frm.jsp` | 可用 | 汇总框架页 |
| 选课结果查询 | `/jsxsd/xkgl/xsxkjgcx` | 可用 | 表单 POST `loadXsxkjgList`（endpoints §10） |
| 学期理论课表 | `/jsxsd/xskb/xskb_list.do` | 可用 | 既有理论课表端点（endpoints §3）；打印 `xskb_print.do` |
| 学生选课中心 | `/jsxsd/xsxk/xklc_list` | 可用 | 轮次列表；选课入口 `xsxk_index?jx0502zbid=`（写，未调用） |
| 学生实践课表 | `/jsxsd/xskb/xskb_sj_list.do` | 异常 | 实测 404，入口可能未开放 |

## 考试与报名（17）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 明评论文上传 | `/jsxsd/bysj/bybg.do` | 可用 | 上传表单（写，未调用） |
| 盲评论文上传 | `/jsxsd/bysj/bybgmp.do` | 可用 | 上传表单（写，未调用） |
| 设计译文上传 | `/jsxsd/bysj/bybgyw.do` | 可用 | 上传表单（写，未调用） |
| 论文答辩安排 | `/jsxsd/bysj/bydbap.do` | 可用 | 查询/列表 |
| 论文成绩查询 | `/jsxsd/bysj/bydbcj.do` | 可用 | 查询/列表 |
| 开题报告上传 | `/jsxsd/bysj/byktbg.do` | 可用 | 上传表单（写，未调用） |
| 定稿论文上传 | `/jsxsd/bysj/bysjlw.do` | 可用 | 上传 `bybglw.do`；发送证明 `toSendBysjlwzm.do`（写，未调用） |
| 中期报告查看 | `/jsxsd/bysj/byzqbg.do` | 可用 | 查看/上传 |
| 过程指导情况 | `/jsxsd/bysj/gcfk.do` | 可用 | 列表；打印 `PrintGczd?sj1104id=` |
| 学生选题 | `/jsxsd/bysj/xsxt.do` | 可用 | 选题表单（写，未调用） |
| 已选课题情况 | `/jsxsd/bysj/xsyxxt.do` | 可用 | 列表 |
| 重修报名选课 | `/jsxsd/kscj/cxbmxk_query` | 可用 | 报名/缴费 `cxbm_jf` 等（写，未调用） |
| 缓考申请 | `/jsxsd/kscj/hksq_query` | 可用 | 申请表单（写，未调用）；列表 `hksq_list` |
| 免听申请 | `/jsxsd/kscj/xsmtsq_query` | 可用 | 申请表单（写，未调用）；列表 `xsmtsq_list` |
| 社会考试报名 | `/jsxsd/xsdjks/xsdjks_list` | 可用 | 报名表单（写，未调用） |
| 考试安排查询 | `/jsxsd/xsks/xsksap_query` | 可用 | 查询页 + `xsksap_list`（endpoints §9） |
| 随堂考试查询 | `/jsxsd/xsks/xsstk_query` | 可用 | 查询页 + `xsstk_list` |

## 实践环节（6）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 社考成绩替换申请 | `/jsxsd/kscj/skrd_add_framset` | 可用 | 申请表 `skrd_add_left/right/botton`（写，未调用） |
| 创新学分查询 | `/jsxsd/pyfa/cxxf_query` | 可用 | 表格页 |
| 创新学分申报 | `/jsxsd/pyfa/cxxfsb_query` | 可用 | 申报 `cxxfsb_add`（写，未调用） |
| 开放实验预约 | `/jsxsd/view/syjx/kfsy_find.jsp` | 可用 | 表单 POST `findSyKfYyKc.do`；预约属写 |
| 实验室信息查询 | `/jsxsd/view/syjx/sysxx_find.jsp` | 可用 | 表单 POST `findSysxx.do` |
| 实验预约管理 | `/jsxsd/view/syjx/syyy_find.jsp` | 可用 | 表单 POST `findSyYyKc.do` |

## 教学评价（1）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 学生评价 | `/jsxsd/xspj/xspj_find.do` | 可用 | 评价表单（写，未调用） |

## 指导导师（2）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 指导过程 | `/jsxsd/dsgl/xsd_zdgc_list` | 可用 | 列表；查询 `toFindzdrw`；打印 `do_Print_zdrw` |
| 选择导师 | `/jsxsd/xsks/zdds_query` | 可用 | 列表 `zdds_list`；选择属写（未调用） |

## 其他（1）

| 名称 | 入口 | 状态 | 备注 |
|---|---|---|---|
| 指导任务 | `/jsxsd/view/dszdgl/zdrw_query.jsp` | 可用 | 列表 `dsgl/zdrw_list` |
