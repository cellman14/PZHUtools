# PZHUtools（攀大工具箱）

![GitHub Release Date](https://img.shields.io/github/release-date/cellman14/PZHUtools)
![GitHub top language](https://img.shields.io/github/languages/top/cellman14/PZHUtools)
![GitHub License](https://img.shields.io/github/license/cellman14/PZHUtools)
![GitHub Stars](https://img.shields.io/github/stars/cellman14/PZHUtools)
![GitHub Issues](https://img.shields.io/github/issues/cellman14/PZHUtools)
[![GitHub Downloads](https://img.shields.io/github/downloads/cellman14/PZHUtools/total)](https://github.com/cellman14/PZHUtools/releases)

面向攀枝花学院的本地校园工具箱。V1 提供三类功能，全部以插件形式实现：

- **学习通待办与消息**：扫码/账密登录后聚合作业与考试倒计时、收件箱消息，统一进入 Feed 数据层。
- **课表聚合**：智行校园实时课表优先，教务系统（理论 + 实验）缓存回退，按周/按日展示。
- **校园公告与要闻**：抓取 `board.pzhu.cn` 公告栏与 `www.pzhu.cn` 攀大要闻 / 通知公告，本地归档、定时刷新。

项目目标是让每个学生都能自由开发并分享自己的工具：插件是可直接拷贝安装的
独立目录，应用启动时自动发现；单个插件出错不会拖垮应用。

> [!CAUTION]
> PZHUtools（攀大工具箱）是面向攀枝花学院的一个开源工具箱。开源代码本源为让源代码对所有人开发，保持代码的开放性并欢迎任何人参与到项目的开发中来

> [!IMPORTANT]
> PZHUtools（攀大工具箱）仅作为交流学习使用，通过本项目加深前端设计、接口调用、数据库使用、网络通信安全等方面知识的理解。请勿将此项目用作商业用途。任何人或组织使用项目或项目中的代码进行的任何不正当违规和违法行为与作者无关，作者不承担任何因使用本应用而导致的法律或其他任何责任。

## 使用

> [!NOTE]
> PZHUtools（攀大工具箱）
> 此应用**并不支持**iPhone、iPad以及鸿蒙（仅HarmonyOS NEXT）操作系统，也并没有准备适配的计划。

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

<a href="https://www.star-history.com/?repos=cellman14%2FPZHUtools&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&legend=top-left" />
 </picture>
</a>

![Alt](https://repobeats.axiom.co/api/embed/629e66a936ab63b8d91a7dceb42437d55857900e.svg "Repobeats analytics image")
