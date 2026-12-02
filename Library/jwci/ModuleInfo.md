# ModuleInfo — jwci

学校教务一体化系统（`jwci.pzhu.cn`）课表读取与解析库：

- `client`：已登录会话的只读课表读取（理论课 / 实验课）
- `parser`：纯函数 HTML 解析器，归一化五节固定时间、展开周次为逐日记录
- `browser_login`：Selenium 可见浏览器登录（独立 Profile，验证码留给用户）
- `credentials`：Windows DPAPI 加密保存教务账密，不写明文 JSON

被 App 主模块经 Import 层（`JwciImport`）调用；本模块不运行，不含任何路径常量，
所有文件路径由调用方传入。

语言族：Python
