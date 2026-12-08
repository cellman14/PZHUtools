# 第三方组件说明

本项目没有服务端，也不在运行时使用 CDN。以下库以固定版本随仓库分发，从本地 `vendor/` 目录加载。

| 组件 | 版本 | 本地文件 | 全局名 | 许可证 | 用途 |
|---|---|---|---|---|---|
| docx | 8.5.0 | `vendor/docx-8.5.0.umd.js` | `docx` | MIT | 生成 Word（.docx）与 OMML 公式 |
| marked | 12.0.2 | `vendor/marked-12.0.2.umd.js` | `marked` | MIT | Markdown 解析、预览与 lexer |
| DOMPurify | 3.2.4 | `vendor/dompurify-3.2.4.min.js` | `DOMPurify` | Apache-2.0（双许可中选用） | 预览 HTML 净化 |
| JSZip | 3.10.1 | `vendor/jszip-3.10.1.min.js` | `JSZip` | MIT（双许可中选用） | docx 打包依赖 |
| js-yaml | 4.1.1 | `vendor/js-yaml-4.1.1.min.js` | `jsyaml` | MIT | 论文模板 front matter 解析与回写 |
| highlight.js | 11.12.0 | `vendor/highlightjs-11.12.0.min.js` | `hljs` | BSD-3-Clause | 代码块语法高亮（预览与 Word 一致的着色） |

## 来源与校验

来源为 npm 包在 unpkg 的固定版本文件；许可证全文见 `vendor/licenses/`。

| 本地文件 | 来源 | SHA-256 |
|---|---|---|
| `docx-8.5.0.umd.js` | https://unpkg.com/docx@8.5.0/build/index.umd.js | `02d568d203c0180af37609bcf5ff6c0919d220f933a88ca896eba0556a08faad` |
| `marked-12.0.2.umd.js` | https://unpkg.com/marked@12.0.2/lib/marked.umd.js | `27ade2eccd4d58ab5edeb4f046eae71f204979547c4575fa11e294332d30a291` |
| `dompurify-3.2.4.min.js` | https://unpkg.com/dompurify@3.2.4/dist/purify.min.js | `8eb41b658831fab175fad9bcd00fcb2d84e0ed3a25a55053d4ecd4444b8b43a0` |
| `jszip-3.10.1.min.js` | https://unpkg.com/jszip@3.10.1/dist/jszip.min.js | `acc7e41455a80765b5fd9c7ee1b8078a6d160bbbca455aeae854de65c947d59e` |
| `js-yaml-4.1.1.min.js` | https://unpkg.com/js-yaml@4.1.1/dist/js-yaml.min.js | `0de3dec92d20eab9e0b46a5d928cd45ec025d73e348ddf458dbfb01da00cb473` |
| `highlightjs-11.12.0.min.js` | https://unpkg.com/@highlightjs/cdn-assets@11.12.0/highlight.min.js | `8ab71eb09c51f501e5e25157d9cff100e46cc29bcbfc744d0b746d451fca7f53` |

## 加载约束

- `jszip` 必须先于 `docx` 加载。
- `js-yaml` 必须先于 `src/thesis/frontmatter.js` 加载。
- `highlight.js` 必须先于 `src/highlight.js`、`src/preview.js` 与 `src/converter.js` 加载；缺失时按无高亮降级。

## 代码高亮的语言范围

随仓库分发的是 highlight.js 的 common 版，内含 36 种语言：bash、c、cpp、csharp、css、diff、go、graphql、ini、java、javascript、json、kotlin、less、lua、makefile、markdown、objectivec、perl、php、php-template、plaintext、python、python-repl、r、ruby、rust、scss、shell、sql、swift、typescript、vbnet、wasm、xml、yaml。

围栏写了列表之外的语言（例如 `powershell`、`dockerfile`、`latex`）时不会着色，也不会显示语言标签，代码正文按单色输出；需要更多语言时按升级规则替换为包含对应语言的构建，并重新登记版本与哈希。
- 所有库在 `index.html` 中按经典 `<script>` 顺序加载，不经过模块打包。
- 库文件保持上游内容，不在本地修改源码。

## 安全说明

DOMPurify 3.2.4 位于以下已公开净化绕过问题的受影响范围内（清单截至 2026-11，不保证穷尽）：

- CVE-2025-15599：影响 3.1.3 至 3.2.6，修复于 3.2.7。
- CVE-2026-0540：影响 3.1.3 至 3.3.1，修复于 3.3.2。
- CVE-2026-65914：影响 3.3.2 之前的版本，修复于 3.3.2。

2026 年后续还有影响 3.3.x 的条目，例如 CVE-2026-65911（修复于 3.4.0）与 CVE-2026-65902（修复于 3.4.7）；3.3.2 只是以上三条的修复线，不是当前的安全上限。

本项目将 DOMPurify 的输出只写入 `sandbox=""`（不含 `allow-scripts`）且带 `default-src 'none'` CSP 的预览 iframe；主页面不会把该输出注入自身 DOM，因此上述绕过即使被触发，注入脚本也无法执行。由于第三方默认冻结，未自行升级；建议的升级目标为当前最新稳定版（截至 2026-11 为 3.4.17）。升级前必须按维护规则重新校验版本、来源、哈希、许可证与全部测试，并确认预览隔离保持不变。

## 升级规则

当前版本处于冻结状态。除安全修复外不升级；确需升级时必须同时更新版本号、来源、SHA-256、许可证全文和本文件，并重新运行单元测试与端到端测试。
