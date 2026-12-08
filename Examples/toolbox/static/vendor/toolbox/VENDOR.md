# 工具箱第三方库清单

本目录中的文件为丛雨工具箱的浏览器端依赖，全部固定版本、本地加载，不依赖 CDN。
升级任何库时必须同步更新本文件中的版本、来源、SHA-256 与许可证。

| 库 | 版本 | 本地文件 | 全局名 | 许可证 | 用途 |
|---|---|---|---|---|---|
| mammoth | 1.8.0 | `mammoth-1.8.0.browser.min.js` | `mammoth` | BSD-2-Clause | Word (.docx) → HTML |
| turndown | 7.1.2 | `turndown-7.1.2.js` | `TurndownService` | MIT | HTML → Markdown |
| turndown-plugin-gfm | 1.0.2 | `turndown-plugin-gfm-1.0.2.js` | `turndownPluginGfm` | MIT | GFM 表格/删除线/任务列表 |
| marked | 12.0.2 | `marked-12.0.2.umd.js` | `marked` | MIT | Markdown 预览与 lexer |
| docx | 8.5.0 | `docx-8.5.0.umd.js` | `docx` | MIT | 生成 Word (.docx) |
| xlsx (SheetJS CE) | 0.18.5 | `xlsx-0.18.5.full.min.js` | `XLSX` | Apache-2.0 | 读取 Excel |
| jszip | 3.10.1 | `jszip-3.10.1.min.js` | `JSZip` | MIT（双许可选 MIT） | 批量 ZIP |
| dompurify | 3.2.4 | `dompurify-3.2.4.min.js` | `DOMPurify` | Apache-2.0（双许可选 Apache-2.0） | 预览 HTML 净化 |

## 来源与校验

来源均为 npm 包在 unpkg 的固定版本文件；许可证全文位于 `licenses/`。

| 本地文件 | 来源 URL | SHA-256 |
|---|---|---|
| `mammoth-1.8.0.browser.min.js` | https://unpkg.com/mammoth@1.8.0/mammoth.browser.min.js | `deb07bf230d1cb3e190bc5adc6743f35c6531b6571d1e5469b24f452a7f0f4ab` |
| `turndown-7.1.2.js` | https://unpkg.com/turndown@7.1.2/dist/turndown.js | `b038467ecb9165570d445ad493b3797913d0e40c8af3069809836ccc01b7a7fc` |
| `turndown-plugin-gfm-1.0.2.js` | https://unpkg.com/turndown-plugin-gfm@1.0.2/dist/turndown-plugin-gfm.js | `cf744cc1b7580f06d64ce236a4ff2630a53d389eccf2133a09d71ca443511912` |
| `marked-12.0.2.umd.js` | https://unpkg.com/marked@12.0.2/lib/marked.umd.js | `27ade2eccd4d58ab5edeb4f046eae71f204979547c4575fa11e294332d30a291` |
| `docx-8.5.0.umd.js` | https://unpkg.com/docx@8.5.0/build/index.umd.js | `02d568d203c0180af37609bcf5ff6c0919d220f933a88ca896eba0556a08faad` |
| `xlsx-0.18.5.full.min.js` | https://unpkg.com/xlsx@0.18.5/dist/xlsx.full.min.js | `c9506197caf809a075b6dee1da0d36fb19da7158ffe8a88e7b0c96c5d8623c99` |
| `jszip-3.10.1.min.js` | https://unpkg.com/jszip@3.10.1/dist/jszip.min.js | `acc7e41455a80765b5fd9c7ee1b8078a6d160bbbca455aeae854de65c947d59e` |
| `dompurify-3.2.4.min.js` | https://unpkg.com/dompurify@3.2.4/dist/purify.min.js | `8eb41b658831fab175fad9bcd00fcb2d84e0ed3a25a55053d4ecd4444b8b43a0` |

## 加载约束

- `jszip` 必须先于 `docx` 加载（docx UMD 的打包/压缩路径可能查找全局 `JSZip`）。
- `turndown` 必须先于 `turndown-plugin-gfm` 加载。
- 其余库相互独立。
- 加载后必须检查对应的 `window` 全局名；缺失时提示“工具箱组件加载失败”，不要静默降级。
- 本目录默认冻结：除安全修复外不升级；升级必须重新记录版本、来源、哈希和许可证，并重新做端到端验证。
