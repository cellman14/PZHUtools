# PZHUtools 攀大工具箱

> 让每个学生都能开发并分享自己的校园工具。

![GitHub Release Date](https://img.shields.io/github/release-date/cellman14/PZHUtools)
![GitHub top language](https://img.shields.io/github/languages/top/cellman14/PZHUtools)
[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)
![GitHub Stars](https://img.shields.io/github/stars/cellman14/PZHUtools)
![GitHub Issues](https://img.shields.io/github/issues/cellman14/PZHUtools)
[![GitHub Downloads](https://img.shields.io/github/downloads/cellman14/PZHUtools/total)](https://github.com/cellman14/PZHUtools/releases)

**状态：P1 工具 SDK 已完成（清单、Context 与权限、七个能力、五个内置工具、开发模式、模板与文档），P2 未开始。** 当前仓库代码已按目标分层落位（`Kernel` / `Adapters` / `Capabilities` / `Runtime` / `Shell` / `BuiltinTools`），旧插件系统已删除，迁移计划见 [路线图](Docs/Design/路线图.md)。

---

## 为什么做这个

校园信息散落在学习通、教务系统、智行校园和学校官网。校方系统闭源，学生只能在既定界面里操作：不能组合，不能定制，不能自动化。

与此同时，AI 把开发门槛拉低了一个数量级。一个学生用 AI 辅助，一个下午就能写出有用的脚本。但这些脚本没有载体——没有统一的数据接入，没有界面，没有分发渠道，最后只能躺在自己的电脑里。

PZHUtools 提供这个载体：

- **宿主**负责登录、抓取、解析、存储、渲染和隔离。
- **工具**只写业务逻辑，几十行 Python 就能上线。
- **社区**通过 Git 协作，安装和更新像装浏览器扩展一样简单。

## 它是什么

```
┌──────────────────────────────────────────────┐
│  宿主（本机）                                  │
│  登录 · 数据 · 界面 · 调度 · 权限 · 隔离        │
│                                              │
│  ┌────────┐ ┌────────┐ ┌────────┐            │
│  │ 课表   │ │ 待办   │ │ 公告   │  ← 内置工具 │
│  └────────┘ └────────┘ └────────┘            │
│  ┌────────┐ ┌────────┐ ┌────────┐            │
│  │ 社区   │ │ 社区   │ │ 社区   │  ← 分享工具 │
│  └────────┘ └────────┘ └────────┘            │
└──────────────────────────────────────────────┘
```

三类人：

| 角色 | 做什么 | 需要会什么 |
|---|---|---|
| 用户 | 安装宿主，登录一次，使用工具 | 会用浏览器 |
| 工具作者 | 写工具，发布分享 | 基础 Python，不需要前端 |
| 宿主开发者 | 维护内核、能力、适配器 | Python + TypeScript |

## 核心特性

- **一次登录，处处可用。** 学习通、教务、智行登录一次，所有工具共享会话；凭据只存本机。
- **工具即目录。** 一个 `tool.toml` 加一个 `main.py` 就是一个工具，无需构建、无需打包。
- **界面不用写。** 工具返回 UI Schema，宿主统一渲染；桌面和手机一套适配。
- **隐私分级。** 公开数据可以出站，个人数据只在本机与配对设备间流转，凭据对工具完全不可见。
- **故障隔离。** 单个工具崩溃、超时、写坏数据，不影响宿主和其他工具。
- **只读上游。** 不发消息、不标已读、不提交作业、不选课。

## 快速开始

### 使用（目标形态）

1. 下载安装包，运行 `PZHUtools`。
2. 浏览器打开 `http://127.0.0.1:8768`。
3. 在「连接」页完成学习通、教务、智行登录。
4. 在「工具」页安装或启用工具。

当前迁移阶段请先按旧版方式运行。Windows 下可以直接双击仓库根目录的
`启动.cmd`，它会自动创建虚拟环境、安装依赖、启动服务并打开浏览器；也可以手动执行：

```powershell
python -m venv .venv
.venv\Scripts\pip install -r App\requirements.txt
.venv\Scripts\python App\Main.py
```

### 写一个工具

```
my-tool/
├── tool.toml
└── main.py
```

```toml
[tool]
id = "yourname/my-tool"
name = "我的工具"
version = "0.1.0"
api = 1
summary = "一句话说明这个工具做什么"
author = "yourname"

[requires]
data = ["todo"]
ui = ["page"]
```

```python
def setup(ctx):
    ctx.ui.register_page("main", title="我的工具", render=render)

def render(ctx):
    todos = ctx.data.todos()
    return ctx.ui.page([
        ctx.ui.heading("我的待办"),
        ctx.ui.list(items=[
            {"title": t.title, "subtitle": t.course}
            for t in todos
        ]),
    ])
```

调试（仓库根目录；安装包内为 `pzhutools dev .\my-tool`）：

```powershell
python App\Shell\Cli.py dev .\my-tool
```

完整教程见 [编写工具](Docs/Guides/编写工具.md)，发布流程见 [发布工具](Docs/Guides/发布工具.md)。

## 架构

```
Shell        Web PWA · HTTP API · CLI
  ↓
Tools        内置工具 · 社区工具
  ↓
Runtime      加载 · 权限 · 隔离 · 调度 · 生命周期
  ↓
Capabilities accounts · data · http · storage · jobs · notify · ui
  ↓
Kernel       config · log · sqlite · clock · atomic-write
  ↓
Adapters     chaoxing · jwci · zx · pzhunews · dormitory
```

依赖只能向下。工具只能看到 Runtime 递过来的受控 `Context`，看不到适配器、数据库和凭据。

七个能力，方法总数控制在 30 个以内：

| 能力 | 用途 |
|---|---|
| `ctx.accounts` | 查询登录状态，不接触凭据 |
| `ctx.data` | 读取课表、待办、消息、公告、课程 |
| `ctx.http` | 唯一网络出口，域名需声明，请求留审计 |
| `ctx.storage` | 工具自己的键值与文件空间 |
| `ctx.jobs` | 定时任务，由平台统一调度 |
| `ctx.notify` | 桌面与页面通知 |
| `ctx.ui` | 用 Schema 描述界面 |

## 数据与隐私

| 级别 | 内容 | 工具可见 | 可出站 |
|---|---|---|---|
| **L0 公开** | 公告、校历、公开课表模板 | 是 | 是 |
| **L1 个人** | 我的课表、待办、消息、成绩 | 只读 | 仅配对设备 |
| **L2 凭据** | Cookie、token、账密 | 否 | 否 |

- 默认只监听本机。手机访问需要在设置里配对，令牌可随时吊销。
- 中心服务只承载工具索引、公开数据镜像和匿名统计，永不接收 L1 / L2 数据。
- 工具的联网请求走 `ctx.http`，命中私有数据即拒绝并记录审计。

Python 进程内没有真正的沙箱。这套机制防的是误发和作恶门槛，不是有决心的攻击者——这一点不会在文档里含糊。

## 文档

| 文档 | 内容 |
|---|---|
| [总体设计](Docs/Design/总体设计.md) | 定位、原则、数据分级、能力层、UI、分发、风险 |
| [模块划分](Docs/Design/模块划分.md) | 目录、模块职责、接口、数据库、HTTP API |
| [路线图](Docs/Design/路线图.md) | P0–P3 任务与验收标准 |
| [编写工具](Docs/Guides/编写工具.md) | 从零写一个工具 |
| [发布工具](Docs/Guides/发布工具.md) | 打包、校验、提交 registry |
| [参与开发](Docs/Guides/参与开发.md) | 宿主开发环境、测试、提 PR |
| [贡献指南](CONTRIBUTING.md) | 贡献方式与评审标准 |
| [安全策略](SECURITY.md) | 威胁模型、漏洞报告、安全边界 |
| [AGENTS.md](AGENTS.md) | 给 AI 代理与开发者的仓库规则 |

旧架构文档（`Docs/Reference/`、`Docs/HowTo/`、`Docs/Explanation/`、`Docs/api/`）仅用于理解存量代码。

## 路线图

| 阶段 | 目标 | 状态 |
|---|---|---|
| P0 内核重排 | 分层落地，SQLite 替换 JSON 分片，功能等价 | 已完成 |
| P1 工具 SDK | 清单、Context、七个能力、五个内置工具迁移 | 已完成 |
| P2 分发 | 安装器、registry、模板仓库、示例 | 未开始 |
| P3 协作 | 文档站、AI 指南、十个示例、社区流程 | 未开始 |

**P1 结束平台即成立。** 之后的阶段是放大器，不是前提。

## 参与贡献

- 想写工具：从 [编写工具](Docs/Guides/编写工具.md) 开始，不需要懂宿主。
- 想修适配器：看 [参与开发](Docs/Guides/参与开发.md)，上游改版是最常见的贡献场景。
- 想改宿主：先读设计，再开 Issue 讨论，避免大改被拒。
- 发现安全问题：不要公开 Issue，先按 [安全策略](SECURITY.md) 私下联系维护者。

## 免责声明

本项目是非官方工具，与攀枝花学院及各 upstream 服务提供方无关。所有上游接口均为逆向所得，没有官方承诺，随时可能失效。请仅用于个人学习与信息聚合，遵守学校与平台的使用条款。使用风险自负。


- [`Docs/api/`](Docs/api/README.md)：全部外源接口的逆向文档（学习通、教务、智行、校园站点）。
- [`Docs/Guides/编写工具.md`](Docs/Guides/编写工具.md)：15 分钟写出第一个工具。
- [`Docs/Guides/发布工具.md`](Docs/Guides/发布工具.md)：工具打包、哈希与 registry 流程。
- [`Docs/HowTo/运行与登录.md`](Docs/HowTo/运行与登录.md)：运行、登录与排障。
- [`Docs/Design/总体设计.md`](Docs/Design/总体设计.md)：目标架构、数据分级与决策记录。

<a href="https://www.star-history.com/?repos=cellman14%2FPZHUtools&type=date&legend=top-left">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&theme=dark&legend=top-left" />
   <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&legend=top-left" />
   <img alt="Star History Chart" src="https://api.star-history.com/chart?repos=cellman14/PZHUtools&type=date&legend=top-left" />
 </picture>
</a>

![Alt](https://repobeats.axiom.co/api/embed/629e66a936ab63b8d91a7dceb42437d55857900e.svg "Repobeats analytics image")

## License

[MIT + No Capture License (MITNC-1.1)](LICENSE)（源码可用，非 OSI 开源协议）。
