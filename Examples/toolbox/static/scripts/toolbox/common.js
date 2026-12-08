/* 工具箱共享工具：大小限制、文件读取与编码、下载、ZIP、剪贴板、Markdown 清理、安全预览 */
var TBX_LIMITS = { file: 25 * 1024 * 1024, batchTotal: 150 * 1024 * 1024, batchCount: 100, text: 5 * 1024 * 1024 };
var TBX_MD_MIME = "text/markdown;charset=utf-8";

function tbxEscapeHtml(value) {
  return escapeHtml(value);
}

function tbxFormatBytes(bytes) {
  var value = Number(bytes) || 0;
  if (value < 1024) return value + " B";
  if (value < 1024 * 1024) return (value / 1024).toFixed(value < 10240 ? 1 : 0) + " KB";
  return (value / (1024 * 1024)).toFixed(value < 10 * 1024 * 1024 ? 1 : 0) + " MB";
}

function tbxStamp(date) {
  var d = date || new Date();
  function pad(n) { return n < 10 ? "0" + n : String(n); }
  return d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + "-" + pad(d.getHours()) + pad(d.getMinutes());
}

function tbxBaseName(fileName) {
  var name = String(fileName || "").replace(/^.*[\\/]/, "");
  name = name.replace(/\.[^.]+$/, "");
  name = name.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-").replace(/\s+/g, " ").trim().replace(/^\.+/, "");
  return name || "未命名";
}

function tbxFileExtension(name) {
  var match = String(name || "").match(/\.([^.\\/]+)$/);
  return match ? match[1].toLowerCase() : "";
}

function tbxMatchesAccept(file, accept) {
  var list = String(accept || "").split(",").map(function (item) { return item.trim().toLowerCase(); }).filter(Boolean);
  if (!list.length) return true;
  var ext = "." + tbxFileExtension(file && file.name);
  var type = String(file && file.type || "").toLowerCase();
  return list.some(function (item) {
    if (item.charAt(0) === ".") return item === ext;
    if (item.indexOf("/*") > 0) return type.indexOf(item.slice(0, item.indexOf("/*")) + "/") === 0;
    return item === type;
  });
}

function tbxValidateFile(file, accept, maxBytes) {
  if (!file) return "请选择文件。";
  if (!tbxMatchesAccept(file, accept)) return "不支持的文件类型：" + (file.name || "未知文件") + "。";
  if (!file.size) return "文件为空：" + file.name + "。";
  if (maxBytes && file.size > maxBytes) return "文件超过 " + tbxFormatBytes(maxBytes) + " 上限：" + file.name + "（" + tbxFormatBytes(file.size) + "）。";
  return "";
}

function tbxReadArrayBuffer(file) {
  return new Promise(function (resolve, reject) {
    var reader = new FileReader();
    reader.onload = function () { resolve(reader.result); };
    reader.onerror = function () { reject(new Error("读取文件失败：" + (file && file.name || "未知文件"))); };
    reader.readAsArrayBuffer(file);
  });
}

function tbxDecodeBytes(buffer, encoding) {
  var bytes = new Uint8Array(buffer);
  var label = String(encoding || "auto").toLowerCase();
  if (label === "auto") {
    if (bytes.length >= 3 && bytes[0] === 0xEF && bytes[1] === 0xBB && bytes[2] === 0xBF) {
      label = "utf-8";
      bytes = bytes.subarray(3);
    } else if (bytes.length >= 2 && bytes[0] === 0xFF && bytes[1] === 0xFE) {
      label = "utf-16le";
      bytes = bytes.subarray(2);
    } else if (bytes.length >= 2 && bytes[0] === 0xFE && bytes[1] === 0xFF) {
      label = "utf-16be";
      bytes = bytes.subarray(2);
    } else {
      label = "utf-8";
    }
  }
  var decoder;
  try {
    decoder = new TextDecoder(label, { fatal: false });
  } catch (error) {
    decoder = new TextDecoder("utf-8", { fatal: false });
  }
  return decoder.decode(bytes).replace(/^\uFEFF/, "");
}

function tbxSniffHtmlCharset(buffer) {
  var bytes = new Uint8Array(buffer).subarray(0, 4096);
  var head = "";
  for (var i = 0; i < bytes.length; i += 1) head += String.fromCharCode(bytes[i]);
  var match = head.match(/<meta[^>]+charset\s*=\s*['"]?\s*([a-z0-9_-]+)/i) || head.match(/charset\s*=\s*['"]?\s*([a-z0-9_-]+)/i);
  var label = match ? match[1].toLowerCase() : "";
  if (label === "gb2312" || label === "gbk") return "gb18030";
  if (label === "utf8") return "utf-8";
  return label || "";
}

function tbxDecodeHtmlBuffer(buffer, encoding) {
  var choice = String(encoding || "auto").toLowerCase();
  if (choice && choice !== "auto") return tbxDecodeBytes(buffer, choice);
  var bytes = new Uint8Array(buffer);
  if (bytes.length >= 3 && bytes[0] === 0xEF && bytes[1] === 0xBB && bytes[2] === 0xBF) return tbxDecodeBytes(buffer, "auto");
  if (bytes.length >= 2 && ((bytes[0] === 0xFF && bytes[1] === 0xFE) || (bytes[0] === 0xFE && bytes[1] === 0xFF))) return tbxDecodeBytes(buffer, "auto");
  return tbxDecodeBytes(buffer, tbxSniffHtmlCharset(buffer) || "utf-8");
}

function tbxReadText(file, encoding) {
  return tbxReadArrayBuffer(file).then(function (buffer) { return tbxDecodeBytes(buffer, encoding); });
}

function tbxReadHtmlText(file, encoding) {
  return tbxReadArrayBuffer(file).then(function (buffer) { return tbxDecodeHtmlBuffer(buffer, encoding); });
}

function tbxDownload(blob, filename) {
  var url = URL.createObjectURL(blob);
  var link = document.createElement("a");
  link.href = url;
  link.download = filename || "download";
  link.rel = "noopener";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
}

function tbxCopyText(text) {
  var value = String(text == null ? "" : text);
  if (navigator.clipboard && navigator.clipboard.writeText) {
    return navigator.clipboard.writeText(value).catch(function () { return tbxCopyFallback(value); });
  }
  return tbxCopyFallback(value);
}

function tbxCopyFallback(text) {
  return new Promise(function (resolve, reject) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (error) { ok = false; }
    area.remove();
    if (ok) resolve(); else reject(new Error("当前浏览器不允许自动复制，请手动选择文本。"));
  });
}

function tbxCleanMarkdown(markdown) {
  var text = String(markdown == null ? "" : markdown)
    .replace(/\r\n?/g, "\n")
    .replace(/[ \t]+$/gm, "")
    .replace(/\n{3,}/g, "\n\n")
    .replace(/^\n+/, "")
    .replace(/\n+$/, "");
  return text ? text + "\n" : "";
}

function tbxStripEmptyMarkdownBits(markdown) {
  return String(markdown || "")
    .replace(/!\[[^\]\n]*\]\(\s*\)/g, "")
    .replace(/\[[^\]\n]*\]\(\s*\)/g, "");
}

function tbxFinalizeMarkdown(markdown) {
  return tbxCleanMarkdown(tbxStripEmptyMarkdownBits(markdown));
}

function tbxSanitizeHtml(html, options) {
  if (!window.DOMPurify) throw new Error("预览组件尚未加载，请稍后重试。");
  return window.DOMPurify.sanitize(String(html || ""), options || {
    FORBID_TAGS: ["style", "script", "noscript", "iframe", "object", "embed", "form", "input", "button", "textarea", "select", "option", "link", "meta", "base", "svg"],
    FORBID_ATTR: ["style"],
    ADD_ATTR: ["columnalign", "linebreak"],
    ALLOW_DATA_ATTR: false
  });
}

var TBX_PREVIEW_CSS = [
  "html,body{margin:0;padding:0;background:#eef4f2;}",
  "body{color:#233b3a;font:14px/1.75 'Microsoft YaHei','PingFang SC','Segoe UI',sans-serif;-webkit-font-smoothing:antialiased;}",
  ".tbx-page{max-width:760px;margin:18px auto;padding:38px 42px;background:#fff;box-shadow:0 8px 30px rgba(23,57,70,.09);border-radius:4px;}",
  ".tbx-page h1,.tbx-page h2,.tbx-page h3,.tbx-page h4,.tbx-page h5,.tbx-page h6{margin:1.2em 0 .55em;color:#17394f;line-height:1.35;font-family:'KaiTi','Microsoft YaHei',serif;}",
  ".tbx-page h1{font-size:1.7em;border-bottom:2px solid #d9ebe1;padding-bottom:.35em;}",
  ".tbx-page h2{font-size:1.4em;border-bottom:1px solid #e4efeb;padding-bottom:.25em;}",
  ".tbx-page h3{font-size:1.18em;}",
  ".tbx-page p{margin:.6em 0;}",
  ".tbx-page ul,.tbx-page ol{margin:.5em 0;padding-left:1.7em;}",
  ".tbx-page li{margin:.2em 0;}",
  ".tbx-page li.task-list-item{list-style:none;margin-left:-1.25em;}",
  ".tbx-page blockquote{margin:.8em 0;padding:.2em 1em;color:#526b6a;border-left:3px solid #9dc9bb;background:#f6fbf9;}",
  ".tbx-page code{padding:.12em .38em;background:#f1f6f4;border-radius:3px;font-family:Consolas,'Cascadia Code',monospace;font-size:.9em;}",
  ".tbx-page pre{padding:12px 14px;background:#f5f8f7;border:1px solid #e3ece9;border-radius:6px;overflow:auto;line-height:1.55;}",
  ".tbx-page pre code{padding:0;background:transparent;}",
  ".tbx-page table{width:100%;border-collapse:collapse;margin:.9em 0;font-size:.94em;}",
  ".tbx-page th,.tbx-page td{padding:6px 9px;border:1px solid #dae6e2;text-align:left;vertical-align:top;}",
  ".tbx-page th{background:#f2f8f6;font-weight:700;}",
  ".tbx-page a{color:#2b7f68;text-decoration:underline;}",
  ".tbx-page img{max-width:100%;height:auto;}",
  ".tbx-page hr{margin:1.4em 0;border:0;border-top:1px solid #dae6e2;}",
  ".tbx-page math{font-size:1.05em;}",
  ".tbx-page .tbx-math-inline{white-space:nowrap;}",
  ".tbx-page .tbx-math-block{margin:.9em 0;text-align:center;overflow-x:auto;overflow-y:hidden;}",
  ".tbx-page .tbx-math-fallback{color:#b4513c;font-family:Consolas,'Cascadia Code',monospace;}",
  ".tbx-page .tbx-error{color:#b4513c;}",
  "@media(max-width:640px){.tbx-page{margin:0;padding:22px 18px;border-radius:0;}}"
].join("\n");

function tbxPreviewDocument(bodyHtml, title) {
  return "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\"><title>" +
    tbxEscapeHtml(title || "预览") + "</title><style>" + TBX_PREVIEW_CSS + "</style></head><body><div class=\"tbx-page\">" +
    String(bodyHtml || "") + "</div></body></html>";
}

function tbxPreviewMessage(iframe, message, isError) {
  if (!iframe) return;
  iframe.srcdoc = tbxPreviewDocument("<p class=\"" + (isError ? "tbx-error" : "") + "\">" + tbxEscapeHtml(message) + "</p>", "预览");
}

function tbxRenderMarkdownPreview(iframe, markdown, title) {
  if (!iframe) return Promise.resolve();
  return tbxLoadVendor(["dompurify", "marked"]).then(function () {
    if (!window.marked) throw new Error("Markdown 预览组件加载失败。");
    if (typeof tbxMathExtract !== "function") throw new Error("公式组件加载失败。");
    var math = tbxMathExtract(markdown);
    var html = window.marked.parse(math.text, { gfm: true, breaks: false });
    html = tbxMathReplaceHtml(html, math.items);
    html = tbxSanitizeHtml(html);
    iframe.srcdoc = tbxPreviewDocument(html, title || "Markdown 预览");
  }).catch(function (error) {
    tbxPreviewMessage(iframe, error && error.message || "预览失败", true);
  });
}

function tbxSetStatus(element, message, kind) {
  if (!element) return;
  element.textContent = message || "";
  element.hidden = !message;
  element.classList.toggle("is-error", kind === "error");
  element.classList.toggle("is-warning", kind === "warning");
}

function tbxBindDropzone(zone, input, onFiles) {
  if (!zone || !input) return;
  function acceptFiles(files) {
    if (files && files.length) onFiles(Array.prototype.slice.call(files));
  }
  ["dragenter", "dragover"].forEach(function (name) {
    zone.addEventListener(name, function (event) {
      event.preventDefault();
      event.stopPropagation();
      zone.classList.add("is-dragover");
    });
  });
  ["dragleave", "dragend", "drop"].forEach(function (name) {
    zone.addEventListener(name, function (event) {
      event.preventDefault();
      event.stopPropagation();
      zone.classList.remove("is-dragover");
    });
  });
  zone.addEventListener("drop", function (event) {
    if (event.dataTransfer) acceptFiles(event.dataTransfer.files);
  });
  input.addEventListener("change", function () {
    acceptFiles(input.files);
    input.value = "";
  });
}

function tbxSetFileRow(row, file, onClear) {
  if (!row) return;
  row.innerHTML = "";
  if (!file) {
    row.hidden = true;
    return;
  }
  row.hidden = false;
  var strong = document.createElement("strong");
  strong.textContent = file.name || "文件";
  var meta = document.createElement("span");
  meta.textContent = tbxFormatBytes(file.size);
  var button = document.createElement("button");
  button.type = "button";
  button.className = "text-button";
  button.textContent = "移除";
  button.addEventListener("click", function () { onClear(); });
  row.appendChild(strong);
  row.appendChild(meta);
  row.appendChild(button);
}

function tbxUniqueName(name, used) {
  var candidate = String(name || "file");
  if (!used[candidate]) {
    used[candidate] = true;
    return candidate;
  }
  var dot = candidate.lastIndexOf(".");
  var base = dot > 0 ? candidate.slice(0, dot) : candidate;
  var ext = dot > 0 ? candidate.slice(dot) : "";
  var index = 2;
  while (used[base + " (" + index + ")" + ext]) index += 1;
  var result = base + " (" + index + ")" + ext;
  used[result] = true;
  return result;
}

function tbxSafeZipPath(path) {
  var segments = String(path || "").replace(/\\/g, "/").split("/").map(function (segment) {
    return segment.replace(/[<>:"|?*\u0000-\u001f]/g, "-").replace(/^\s+|\s+$/g, "").replace(/^\.+$/, "");
  }).filter(function (segment) { return !!segment; });
  return segments.length ? segments.join("/") : "file";
}

function tbxReportText(title, rows) {
  var lines = [title, "生成时间：" + new Date().toLocaleString("zh-CN"), ""];
  (rows || []).forEach(function (row) {
    lines.push("[" + (row.status || "信息") + "] " + (row.name || "未命名") + (row.message ? " — " + row.message : ""));
  });
  return lines.join("\r\n") + "\r\n";
}

function tbxBuildZip(entries, zipName, reportText) {
  return tbxLoadVendor(["jszip"]).then(function () {
    if (!window.JSZip) throw new Error("ZIP 组件加载失败。");
    var zip = new window.JSZip();
    var used = {};
    (entries || []).forEach(function (entry) {
      zip.file(tbxUniqueName(tbxSafeZipPath(entry.name), used), entry.blob);
    });
    if (reportText) zip.file(tbxUniqueName("conversion-report.txt", used), reportText);
    return zip.generateAsync({ type: "blob", compression: "DEFLATE", compressionOptions: { level: 6 } }).then(function (blob) {
      return { blob: blob, name: zipName || "toolbox.zip" };
    });
  });
}

function tbxCreateMarkdownResult(host, options) {
  var opts = options || {};
  var section = document.createElement("div");
  section.className = "toolbox-result";
  section.hidden = true;
  section.innerHTML = '<div class="toolbox-result-head"><strong>' + tbxEscapeHtml(opts.title || "转换结果") +
    '</strong><div class="toolbox-result-actions">' +
    '<button class="outline-button" type="button" data-tbx-action="copy">复制 Markdown</button>' +
    (opts.preview === false ? "" : '<button class="outline-button" type="button" data-tbx-action="preview">刷新预览</button>') +
    '<button class="primary-button" type="button" data-tbx-action="download">下载 .md</button>' +
    '</div></div><textarea class="toolbox-result-text" readonly spellcheck="false" aria-label="Markdown 转换结果"></textarea>' +
    (opts.preview === false ? "" : '<div class="toolbox-preview-shell toolbox-result-preview"><iframe class="toolbox-preview" sandbox="" title="Markdown 预览"></iframe></div>');
  host.appendChild(section);
  var textarea = section.querySelector("textarea");
  var iframe = section.querySelector("iframe");
  var current = { markdown: "", filename: opts.filename || "toolbox.md" };
  function renderPreview() {
    if (!iframe) return;
    if (!current.markdown) { tbxPreviewMessage(iframe, "（空文档）", false); return; }
    tbxRenderMarkdownPreview(iframe, current.markdown, "Markdown 预览");
  }
  section.querySelector('[data-tbx-action="copy"]').addEventListener("click", function () {
    tbxCopyText(current.markdown).then(function () { showToast("Markdown 已复制"); }).catch(function (error) { showToast(error.message); });
  });
  if (iframe) section.querySelector('[data-tbx-action="preview"]').addEventListener("click", renderPreview);
  section.querySelector('[data-tbx-action="download"]').addEventListener("click", function () {
    if (!current.markdown) return;
    tbxDownload(new Blob([current.markdown], { type: TBX_MD_MIME }), current.filename || "toolbox.md");
  });
  return {
    section: section,
    show: function (markdown, filename) {
      current.markdown = markdown || "";
      if (filename) current.filename = filename;
      textarea.value = current.markdown;
      section.hidden = false;
      if (iframe) renderPreview();
    },
    hide: function () {
      section.hidden = true;
      current.markdown = "";
      textarea.value = "";
    }
  };
}

function tbxStripHtmlForMarkdown(doc) {
  var removeTags = "script,style,noscript,template,iframe,object,embed,form,textarea,select,button,link,meta,base,svg,canvas,video,audio,map";
  Array.prototype.forEach.call(doc.querySelectorAll(removeTags), function (node) { node.remove(); });
  Array.prototype.forEach.call(doc.querySelectorAll("input"), function (node) {
    if (String(node.getAttribute("type") || "").toLowerCase() !== "checkbox") node.remove();
  });
  Array.prototype.forEach.call(doc.querySelectorAll("[hidden]"), function (node) { node.remove(); });
  Array.prototype.forEach.call(doc.querySelectorAll("[style]"), function (node) {
    if (/display\s*:\s*none|visibility\s*:\s*hidden/i.test(node.getAttribute("style") || "")) node.remove();
  });
  Array.prototype.forEach.call(doc.querySelectorAll("*"), function (node) {
    if (/^(O|W|M|V):/i.test(node.tagName)) node.remove();
  });
  var walker = doc.createTreeWalker(doc.body || doc, NodeFilter.SHOW_COMMENT, null, false);
  var comments = [];
  while (walker.nextNode()) comments.push(walker.currentNode);
  comments.forEach(function (node) { node.remove(); });
}

function tbxPromoteTableHeaders(doc) {
  Array.prototype.forEach.call(doc.querySelectorAll("table"), function (table) {
    if (table.querySelector("thead")) return;
    var rows = table.rows;
    if (rows.length < 2) return;
    var firstRow = rows[0];
    var thead = doc.createElement("thead");
    if (table.tBodies[0]) table.insertBefore(thead, table.tBodies[0]);
    else table.insertBefore(thead, firstRow);
    thead.appendChild(firstRow);
    Array.prototype.forEach.call(firstRow.cells, function (cell) {
      var th = doc.createElement("th");
      while (cell.firstChild) th.appendChild(cell.firstChild);
      if (cell.getAttribute("colspan")) th.setAttribute("colspan", cell.getAttribute("colspan"));
      cell.parentNode.replaceChild(th, cell);
    });
  });
}

function tbxFlattenTableCells(doc) {
  Array.prototype.forEach.call(doc.querySelectorAll("th, td"), function (cell) {
    Array.prototype.forEach.call(cell.querySelectorAll("p, div, h1, h2, h3, h4, h5, h6"), function (block) {
      while (block.firstChild) block.parentNode.insertBefore(block.firstChild, block);
      block.remove();
    });
    Array.prototype.forEach.call(cell.querySelectorAll("br"), function (br) {
      br.parentNode.replaceChild(doc.createTextNode(" "), br);
    });
    var walker = doc.createTreeWalker(cell, NodeFilter.SHOW_TEXT, null, false);
    var node;
    while ((node = walker.nextNode())) {
      node.nodeValue = node.nodeValue.replace(/\s+/g, " ").replace(/\|/g, "\\|");
    }
    cell.normalize();
    if (cell.firstChild && cell.firstChild.nodeType === 3) cell.firstChild.nodeValue = cell.firstChild.nodeValue.replace(/^\s+/, "");
    if (cell.lastChild && cell.lastChild.nodeType === 3) cell.lastChild.nodeValue = cell.lastChild.nodeValue.replace(/\s+$/, "");
  });
}

function tbxHtmlToMarkdown(html) {
  return tbxLoadVendor(["dompurify", "turndown", "turndownGfm"]).then(function () {
    if (!window.TurndownService || !window.turndownPluginGfm) throw new Error("HTML 转换组件加载失败。");
    var doc = new DOMParser().parseFromString(String(html || ""), "text/html");
    tbxStripHtmlForMarkdown(doc);
    tbxPromoteTableHeaders(doc);
    tbxFlattenTableCells(doc);
    var cleaned = tbxSanitizeHtml(doc.body ? doc.body.innerHTML : "", {
      FORBID_TAGS: ["style", "script", "noscript", "iframe", "object", "embed", "form", "textarea", "select", "button", "link", "meta", "base", "svg"],
      FORBID_ATTR: ["style"],
      ALLOW_DATA_ATTR: false
    });
    var service = new window.TurndownService({
      headingStyle: "atx",
      hr: "---",
      bulletListMarker: "-",
      codeBlockStyle: "fenced",
      fence: "```",
      emDelimiter: "*",
      strongDelimiter: "**"
    });
    window.turndownPluginGfm.gfm(service);
    service.addRule("tbxLineBreak", { filter: "br", replacement: function () { return "  \n"; } });
    return tbxFinalizeMarkdown(service.turndown(cleaned));
  });
}
