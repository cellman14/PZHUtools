# PZHUtools（攀大工具箱）

面向攀枝花学院的本地校园工具箱。V1 提供三类功能，全部以插件形式实现：

- **学习通待办与消息**：扫码/账密登录后聚合作业与考试倒计时、收件箱消息，统一进入 Feed 数据层。
- **课表聚合**：智行校园实时课表优先，教务系统（理论 + 实验）缓存回退，按周/按日展示。
- **校园公告与要闻**：抓取 `board.pzhu.cn` 公告栏与 `www.pzhu.cn` 攀大要闻 / 通知公告，本地归档、定时刷新。

项目目标是让每个学生都能自由开发并分享自己的工具：插件是可直接拷贝安装的
独立目录，应用启动时自动发现；单个插件出错不会拖垮应用。

## 快速开始

```bash
cd App
pip install -r requirements.txt
python Main.py
```

浏览器打开 `http://127.0.0.1:8768`，在「连接管理」页完成学习通扫码、教务登录与智行 token 获取。

## 目录

```text
App/                 应用根（唯一入口 Main.py）
├── Core/            配置、网络、异常、工具（不含业务）
├── Accounts/        账号：凭据存储（vault）、登录方式、交互会话
├── Data/            学习通 / 教务 / 智行只读数据门面
├── Plugin/          插件框架 + dashboard / feed / schedule / news
└── Test/            unittest 套件（323 项）
Library/             逆向实现（chaoxing / jwci / pzhunews / zx），不运行、不持路由
Docs/                api（外源接口逆向文档）、HowTo、Reference、Explanation
```

## 文档

- [`Docs/api/`](Docs/api/README.md)：全部外源接口的逆向文档（学习通、教务、智行、校园站点）。
- [`Docs/HowTo/编写与分享插件.md`](Docs/HowTo/编写与分享插件.md)：15 分钟写出第一个插件。
- [`Docs/Reference/PluginAPI.md`](Docs/Reference/PluginAPI.md)：插件契约的精确说明。
- [`Docs/HowTo/运行与登录.md`](Docs/HowTo/运行与登录.md)：运行、登录与排障。
- [`Docs/Reference/CurrentStatus.md`](Docs/Reference/CurrentStatus.md)：架构、接口与测试现状。

## 安全边界

- 服务只监听 `127.0.0.1`，V1 不含账号体系；部署到公网前必须补充认证与访问控制。
- 登录态与凭据只保存在本机 vault（`App/Accounts/storage/vault/`，可用
  `PZHUTOOLS_DATA_DIR` 重定向），已由 `.gitignore` 排除，不入库、不外传。
- 插件是与主程序同进程的 Python 代码，**没有沙箱**；安装第三方插件前请先阅读源码。

## 许可

MIT，见 `LICENSE`。
