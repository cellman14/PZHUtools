# ModuleInfo — jwci

学校教务一体化系统（`jwci.pzhu.cn`）课表读取与解析库：

- `client`：已登录会话的只读课表读取（理论课 / 实验课）
- `parser`：纯函数 HTML 解析器，归一化五节固定时间、展开周次为逐日记录
- `browser_login`：Selenium 可见浏览器登录（独立 Profile，验证码留给用户）
- `Src/Boot/JwciBoot`：唯一跨模块入站表面，App 侧只经由此文件使用本库

被 App 的 Data 门面与 Accounts provider 经 `JwciBoot` 调用；本模块不运行，
不含任何路径常量，所有文件路径由调用方传入。DPAPI 账密存储已迁往
`App/Accounts/storage/Dpapi.py`（密文格式与描述串不变，旧文件可直接读取）。

语言族：Python
