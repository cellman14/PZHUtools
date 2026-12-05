# ModuleInfo — zx

学校智行校园（`zx.pzhu.cn`，企业微信入口）课表与登录库：

- `client`：Bearer token 读取月度事件与教学周，禁重定向，进程内 TTL 缓存；
  `ZxAuthError` 区分 token 缺失/被拒（401/403）与一般上游失败，`verify_token` 在线校验
- `schedule`：日期解析、五段大节归一化（复用 jwci 权威大节表）、按日/周/学期展开
- `login`：CDP 驱动本机 Chrome/Edge 完成企业微信扫码，导出 Cookie 与 accessToken

被 Accounts 的 wecom provider 与 Data 的 wecom 门面经 `Src/Boot/ZxBoot` 调用；
本模块不运行，不含任何 App 路径常量，Cookie/token 保存路径由调用方传入。

语言族：Python
