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
| pdf.js (pdfjs-dist) | 3.11.174 | `pdfjs-3.11.174.min.js` | `pdfjsLib` | Apache-2.0 | 读取 PDF 并提取文字层 |
| pdf.js worker (pdfjs-dist) | 3.11.174 | `pdf.worker-3.11.174.min.js` | `pdfjsWorker` | Apache-2.0 | PDF.js 主线程 worker（沙箱内不创建 Web Worker） |
| pdf.js CMaps (pdfjs-dist) | 3.11.174 | `pdfjs-cmaps-3.11.174.js` | `TBX_PDF_CMAPS` | Apache-2.0 / Adobe BSD | 预定义 CMap 内嵌数据，用于中日韩 PDF 文字映射 |
| pdf.js standard fonts (pdfjs-dist) | 3.11.174 | `pdfjs-standard-fonts-3.11.174.js` | `TBX_PDF_STANDARD_FONTS` | Apache-2.0 / Foxit BSD / OFL | 标准字体数据内嵌，用于未嵌入字体的 PDF |
| tesseract.js | 5.1.1 | `tesseract-5.1.1.min.js` | `Tesseract` | Apache-2.0 | 扫描版 PDF 的本地 OCR |
| tesseract.js worker + core | 5.1.1 | `tesseract-worker-5.1.1.js` | `TBX_OCR_WORKER_SOURCE` | Apache-2.0 | 合并 worker 与 SIMD LSTM core 源码，沙箱内用 Blob 启动 |
| tesseract.js 中文模型 | 4.0.0_best_int | `tesseract-chi_sim-4.0.0.js` | `TBX_OCR_LANGS` | MIT | `chi_sim.traineddata.gz` 内嵌 base64 |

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
| `pdfjs-3.11.174.min.js` | https://unpkg.com/pdfjs-dist@3.11.174/legacy/build/pdf.min.js | `978fd1b2d134a98e98966186a97777bebf87d8e770dadab1ece3687e21a5aa6c` |
| `pdf.worker-3.11.174.min.js` | https://unpkg.com/pdfjs-dist@3.11.174/legacy/build/pdf.worker.min.js | `38cde5311957b86bc3669f93e7d2566de333a90055ed6635bef60d9bf00e96f2` |
| `pdfjs-cmaps-3.11.174.js` | 由 `pdfjs-dist@3.11.174` 的 `cmaps/*.bcmap` 生成 | `d2b6ec2a0c87b4e691013f23786c165382ca8e74e73c0941946308d0cc1a7b94` |
| `pdfjs-standard-fonts-3.11.174.js` | 由 `pdfjs-dist@3.11.174` 的 `standard_fonts/*` 生成 | `4a66bc4d8d2adf91fb3390a4c63cf4b4cc87619564295acc1238a6a43bc3c669` |
| `tesseract-5.1.1.min.js` | https://unpkg.com/tesseract.js@5.1.1/dist/tesseract.min.js | `a8e29918d098b2b06e1012bdaeffb4aec0445c5d5654709023e0bd1f442a80e8` |
| `tesseract-worker-5.1.1.js` | 由 `tesseract.js-core@5.1.1` 的 `tesseract-core-simd-lstm.wasm.js` 与 `tesseract.js@5.1.1` 的 `worker.min.js` 合并生成 | `dd6ec9a01cb23543d2862d2fabca35d602f72c5ae174fdf5de8c7e7cad0a89de` |
| `tesseract-chi_sim-4.0.0.js` | 由 `@tesseract.js-data/chi_sim@1.0.0` 的 `4.0.0_best_int/chi_sim.traineddata.gz` 生成 | `360959ebfd969c2c09f17732c3fbe6e738c14f170356bf47b61974d352f921b2` |

PDF.js 的 npm 包归档 SHA-256 为 `11402926f38e7d5c71e63f4c3fdcfcb9172afd5bd202900994cecfa8ee7a98c4`（`https://registry.npmjs.org/pdfjs-dist/-/pdfjs-dist-3.11.174.tgz`）。`pdfjs-cmaps` 与 `pdfjs-standard-fonts` 把二进制数据转为 base64 字符串挂在 `window` 全局上：沙箱 iframe 是不透明源，不能 `fetch` 本地二进制资源，内嵌数据让 PDF 解析仍能离线完成，并且只在执行 PDF 转换时懒加载。许可证见 `licenses/pdfjs*.txt`。

OCR 依赖归档 SHA-256：`tesseract.js@5.1.1` 为 `0d08b3722256aacfc652d03b68183a9ed3c997b54778842e7db73ff08a6ae81a`，`tesseract.js-core@5.1.1` 为 `8c1c83c01ecbfcaeb62a5a2d1023ea98162cad082aa47b9c2c39c129847dba8a`，`@tesseract.js-data/chi_sim@1.0.0` 为 `850d4a217c87808ef765385cbe5825f4ae99047a49b17e024069ceb663f01c33`。`tesseract-worker-5.1.1.js` 把 core 源码放在 worker 源码之前，沙箱里用 Blob 直接启动 Worker，避免跨源 `importScripts`；并对 `worker.min.js` 的 `initialize` 做了一处修复：对象形式语言数据的 `l.data` 改为 `l.code`（Tesseract.js 5.1.1 的已知笔误，否则传入内存中的语言数据时 `api.Init` 会拿到二进制而不是语言名）。`tesseract-chi_sim-4.0.0.js` 把 gzip 压缩的 `chi_sim` 模型转为 base64，创建 Worker 时以 `{code, data}` 传入并禁用 IndexedDB 缓存（沙箱没有同源存储）。OCR 组件只在遇到无文字层页面且勾选「扫描版自动 OCR」时懒加载。许可证见 `licenses/tesseract*.txt`。

## 加载约束

- `jszip` 必须先于 `docx` 加载（docx UMD 的打包/压缩路径可能查找全局 `JSZip`）。
- `turndown` 必须先于 `turndown-plugin-gfm` 加载。
- `pdf.worker-3.11.174.min.js` 必须先于 `pdfjs-3.11.174.min.js` 或至少在同一页面提前加载：沙箱里不能创建跨源 Web Worker，PDF.js 检测到全局 `pdfjsWorker` 后走主线程解析。
- `tesseract-5.1.1.min.js`、`tesseract-worker-5.1.1.js`、`tesseract-chi_sim-4.0.0.js` 由 PDF 工具在遇到扫描页时一起懒加载；worker 源码里的 core 已内置，不能再去掉 `tesseract-worker` 的前半段。
- 其余库相互独立。
- 加载后必须检查对应的 `window` 全局名；缺失时提示“工具箱组件加载失败”，不要静默降级。
- 本目录默认冻结：除安全修复外不升级；升级必须重新记录版本、来源、哈希和许可证，并重新做端到端验证。
