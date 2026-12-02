# ModuleInfo — chaoxing

学习通（超星）只读能力库：会话管理、课程列表、收件箱消息、未完成作业与考试、
扫码登录与账号密码登录、剩余时间/截止时间解析。

语言族：Python

## 实际建立的实例

- 库实现文件（模块直接持有，冻结）：`__init__.py`、`session.py`、`courses.py`、
  `works.py`、`exams.py`、`messages.py`、`time_parse.py`、`qr_login.py`、
  `password_login.py`、`paths.py`
- `Src/Boot/ChaoxingBoot.py`：唯一跨模块入站表面（BootFile），re-export 公开 API；
  App 侧 Import 层只经由本文件使用本库
- `paths.py` 运行路径指向 `App/pzhutools/Data` 与 `App/pzhutools/static`，
  支持 `PZHUTOOLS_DATA_DIR` / `PZHUTOOLS_STATIC_DIR` 环境变量覆盖

本模块不运行、不持有 Web 路由，仅提供无副作用解析与受控 IO 的可复用函数。
