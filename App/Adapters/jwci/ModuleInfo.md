# ModuleInfo — jwci

学校教务一体化系统（`jwci.pzhu.cn`）课表读取与解析库：

- `client`：已登录会话的只读课表读取（理论课 / 实验课）与学生考试安排查询
- `parser`：纯函数 HTML 解析器，归一化五节固定时间、展开周次为逐日记录
- `exams`：纯函数考试安排解析器，按表头或固定列取课程、日期、起止时间、地点与座位号
- `http_login`：纯 HTTP 表单登录（base64 `encoded`、失败 `showMsg` 解析、验证码检测）
- `Src/Boot/JwciBoot`：唯一跨模块入站表面，App 侧只经由此文件使用本库

被 App 的 Data 门面与 Accounts provider 经 `JwciBoot` 调用；本模块不运行，
不含任何路径常量，所有文件路径由调用方传入。DPAPI 账密存储已迁往
`App/Accounts/storage/Dpapi.py`（密文格式与描述串不变，旧文件可直接读取）。

语言族：Python
