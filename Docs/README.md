# 文档索引

## 新设计文档（当前有效）

| 文档 | 读者 | 内容 |
|---|---|---|
| [总体设计](Design/总体设计.md) | 所有人 | 定位、原则、架构、数据分级、能力层、UI、分发、风险、决策记录 |
| [模块划分](Design/模块划分.md) | 宿主开发者、AI 代理 | 目录结构、模块职责、接口、数据库、HTTP API、配置 |
| [路线图](Design/路线图.md) | 贡献者 | P0–P3 任务拆解与验收标准 |

## 指南

| 文档 | 读者 | 内容 |
|---|---|---|
| [编写工具](Guides/编写工具.md) | 工具作者 | 从零写一个工具：清单、能力、UI Schema、调试、常见错误 |
| [发布工具](Guides/发布工具.md) | 工具作者 | 打包、哈希、registry PR、版本与兼容 |
| [参与开发](Guides/参与开发.md) | 宿主开发者 | 环境、目录、测试、加能力、加适配器、提 PR |

## 仓库级文档

| 文档 | 内容 |
|---|---|
| [README](../README.md) | 项目介绍、快速开始、特性、路线图 |
| [AGENTS.md](../AGENTS.md) | 仓库规则，AI 代理与开发者必读 |
| [CONTRIBUTING.md](../CONTRIBUTING.md) | 贡献方式与评审标准 |
| [SECURITY.md](../SECURITY.md) | 威胁模型、漏洞报告、已知限制 |
| [CODE_OF_CONDUCT.md](../CODE_OF_CONDUCT.md) | 行为准则 |
| [校方站点清单](Reference/校方站点清单.md) | 校方/内网站点盘点、连通性校验、与接口文档的对应 |

## 阅读路径

**我想用这个工具站**
README → 总体设计第 1、2 节 → 安装

**我想写一个工具**
编写工具 → 总体设计第 5–8 节 → 发布工具

**我想改宿主**
总体设计 → 模块划分 → 参与开发 → AGENTS.md

**我是 AI 代理**
AGENTS.md → 总体设计 → 模块划分 → 路线图 → 对应指南

## 旧架构文档（仅供理解存量代码）

以下文档描述迁移前的实现，不代表目标设计。迁移完成后归档或重写。

- `Reference/CurrentStatus.md` — 旧架构与接口现状
- `Reference/PluginAPI.md` — 旧插件契约
- `Reference/SystemRequirements.md` — 旧运行要求
- `HowTo/运行与登录.md` — 旧版使用说明
- `HowTo/编写与分享插件.md` — 旧插件教程
- `Explanation/迁移与回退取舍.md` — 旧迁移决策
- `api/` — 上游接口逆向记录（含 `dormitory/`、`workflow/`、`portal/`、`vsb-sites/` 等新增分组），站点全景见[校方站点清单](Reference/校方站点清单.md)
