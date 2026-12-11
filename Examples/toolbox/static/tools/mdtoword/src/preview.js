/* Markdown 预览：marked + DOMPurify + MathML，全部在本地完成 */
(function (global) {
  "use strict";

  var PREVIEW_CSS = [
    "html,body{margin:0;padding:0;background:#eef4f2;}",
    "body{color:#233b3a;font:14px/1.75 'Microsoft YaHei','PingFang SC','Segoe UI',sans-serif;-webkit-font-smoothing:antialiased;}",
    ".mdw-page{max-width:760px;margin:18px auto;padding:38px 42px;background:#fff;box-shadow:0 8px 30px rgba(23,57,70,.09);border-radius:4px;}",
    ".mdw-page h1,.mdw-page h2,.mdw-page h3,.mdw-page h4,.mdw-page h5,.mdw-page h6{margin:1.2em 0 .55em;color:#17394f;line-height:1.35;font-family:'KaiTi','Microsoft YaHei',serif;}",
    ".mdw-page h1{font-size:1.7em;border-bottom:2px solid #d9ebe1;padding-bottom:.35em;}",
    ".mdw-page h2{font-size:1.4em;border-bottom:1px solid #e4efeb;padding-bottom:.25em;}",
    ".mdw-page h3{font-size:1.18em;}",
    ".mdw-page p{margin:.6em 0;}",
    ".mdw-page ul,.mdw-page ol{margin:.5em 0;padding-left:1.7em;}",
    ".mdw-page li{margin:.2em 0;}",
    ".mdw-page li.task-list-item{list-style:none;margin-left:-1.25em;}",
    ".mdw-page blockquote{margin:.8em 0;padding:.2em 1em;color:#526b6a;border-left:3px solid #9dc9bb;background:#f6fbf9;}",
    ".mdw-page code{padding:.12em .38em;background:#f1f6f4;border-radius:3px;font-family:Consolas,'Cascadia Code',monospace;font-size:.9em;}",
    ".mdw-page pre{padding:12px 14px;background:#f5f8f7;border:1px solid #e3ece9;border-radius:6px;overflow:auto;line-height:1.55;tab-size:4;}",
    ".mdw-page pre code{padding:0;background:transparent;}",
    ".mdw-page pre code .hljs-comment,.mdw-page pre code .hljs-quote{color:#7c8f8b;font-style:italic;}",
    ".mdw-page pre code .hljs-keyword,.mdw-page pre code .hljs-tag,.mdw-page pre code .hljs-name,.mdw-page pre code .hljs-selector-tag{color:#1f5c8b;}",
    ".mdw-page pre code .hljs-string,.mdw-page pre code .hljs-addition{color:#1e7a5a;}",
    ".mdw-page pre code .hljs-number,.mdw-page pre code .hljs-symbol,.mdw-page pre code .hljs-bullet,.mdw-page pre code .hljs-char-escape{color:#96601f;}",
    ".mdw-page pre code .hljs-literal{color:#a35a18;}",
    ".mdw-page pre code .hljs-title,.mdw-page pre code .hljs-section,.mdw-page pre code .hljs-selector-id,.mdw-page pre code .hljs-selector-class{color:#24506e;}",
    ".mdw-page pre code .hljs-attr,.mdw-page pre code .hljs-attribute,.mdw-page pre code .hljs-property,.mdw-page pre code .hljs-variable,.mdw-page pre code .hljs-template-variable{color:#6c4c93;}",
    ".mdw-page pre code .hljs-built_in,.mdw-page pre code .hljs-type,.mdw-page pre code .hljs-selector-pseudo{color:#0f6e6b;}",
    ".mdw-page pre code .hljs-meta,.mdw-page pre code .hljs-regexp{color:#8a5a2f;}",
    ".mdw-page pre code .hljs-punctuation{color:#5a6f6b;}",
    ".mdw-page pre code .hljs-deletion{color:#b4513c;}",
    ".mdw-page table{width:100%;border-collapse:collapse;margin:.9em 0;font-size:.94em;}",
    ".mdw-page th,.mdw-page td{padding:6px 9px;border:1px solid #dae6e2;text-align:left;vertical-align:top;}",
    ".mdw-page th{background:#f2f8f6;font-weight:700;}",
    ".mdw-page a{color:#2b7f68;text-decoration:underline;}",
    ".mdw-page img{max-width:100%;height:auto;}",
    ".mdw-page hr{margin:1.4em 0;border:0;border-top:1px solid #dae6e2;}",
    ".mdw-page math{font-size:1.05em;}",
    ".mdw-page .mdw-math-inline{white-space:nowrap;}",
    ".mdw-page .mdw-math-block{margin:.9em 0;text-align:center;overflow-x:auto;overflow-y:hidden;}",
    ".mdw-page .mdw-math-fallback{color:#b4513c;font-family:Consolas,'Cascadia Code',monospace;}",
    ".mdw-page .mdw-error{color:#b4513c;}",
    "@media(max-width:640px){.mdw-page{margin:0;padding:22px 18px;border-radius:0;}}"
  ].join("\n");

  function escapeHtml(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function sanitizeHtml(html) {
    if (!global.DOMPurify) throw new Error("预览组件加载失败，请刷新页面重试。");
    return global.DOMPurify.sanitize(String(html || ""), {
      FORBID_TAGS: ["style", "script", "noscript", "iframe", "object", "embed", "form", "input", "button", "textarea", "select", "option", "link", "meta", "base", "svg"],
      FORBID_ATTR: ["style"],
      ADD_ATTR: ["columnalign", "linebreak"],
      ALLOW_DATA_ATTR: false
    });
  }

  function documentHtml(bodyHtml, title) {
    return "<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">" +
      "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">" +
      "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; base-uri 'none'; form-action 'none'\">" +
      "<title>" + escapeHtml(title || "预览") + "</title><style>" + PREVIEW_CSS + "</style></head><body>" +
      "<div class=\"mdw-page\">" + String(bodyHtml || "") + "</div></body></html>";
  }

  function message(iframe, text, isError) {
    if (!iframe) return;
    iframe.srcdoc = documentHtml("<p class=\"" + (isError ? "mdw-error" : "") + "\">" + escapeHtml(text) + "</p>", "预览");
  }

  function stripAcademicSyntax(markdown) {
    var text = String(markdown == null ? "" : markdown);
    if (global.MDWThesisFrontMatter && typeof global.MDWThesisFrontMatter.stripForPreview === "function") {
      text = global.MDWThesisFrontMatter.stripForPreview(text);
    }
    text = text.replace(/!\[([^\]]*)\]\(([^)\s]+)(?:\s+(?:"[^"]*"|'[^']*'))?\)\s*\{[^}]*\}/g, "![$1]($2)");
    text = text.replace(/^(?:表|Table)\s*[:：]\s*(.+?)(?:\s*\{[^}]*\})?\s*$/gim, function (all, caption) {
      return "\n\n**" + caption + "**\n\n";
    });
    text = text.replace(/(\$\$[\s\S]*?\$\$)\s*\{[^}]*\}/g, "$1");
    text = text.replace(/^\\newpage\s*$/gim, "\n\n<hr>\n\n");
    text = text.replace(/\[@([^\]]+)\]/g, function (all, group) {
      var keys = String(group).split(/[,;，；\s]+/).map(function (item) {
        return item.replace(/^@+/, "").trim();
      }).filter(Boolean);
      return "[" + keys.join(",") + "]";
    });
    return text;
  }

  function resolveImageSources(html) {
    if (!global.MDWFiles || typeof global.MDWFiles.getImage !== "function") return html;
    return String(html).replace(/<img\b[^>]*>/g, function (tag) {
      var match = tag.match(/\bsrc="([^"]*)"/);
      if (!match) return tag;
      var src = match[1].replace(/&amp;/g, "&").replace(/&quot;/g, "\"").replace(/&#39;/g, "'");
      var record = global.MDWFiles.getImage(src);
      if (!record || !record.previewUrl) return tag;
      return tag.replace(match[0], "src=\"" + record.previewUrl + "\"");
    });
  }

  /* 围栏代码按语言着色；没有识别出语言时保持原样 */
  function highlightCodeBlocks(html) {
    var source = String(html == null ? "" : html);
    var hljs = global.hljs;
    if (!hljs || typeof hljs.highlight !== "function" || !global.DOMParser) return source;
    var doc;
    try {
      doc = new global.DOMParser().parseFromString(source, "text/html");
    } catch (error) {
      return source;
    }
    if (!doc || !doc.body) return source;
    var blocks = doc.body.querySelectorAll("pre > code");
    for (var i = 0; i < blocks.length; i += 1) {
      var node = blocks[i];
      var language = "";
      var classes = String(node.getAttribute("class") || "").split(/\s+/);
      for (var j = 0; j < classes.length; j += 1) {
        if (classes[j].indexOf("language-") === 0) { language = classes[j].slice(9); break; }
      }
      if (!language || typeof hljs.getLanguage !== "function" || !hljs.getLanguage(language)) continue;
      var text = node.textContent || "";
      if (!text.trim()) continue;
      try {
        node.innerHTML = hljs.highlight(text, { language: language, ignoreIllegals: true }).value;
      } catch (error) {
        /* 保留未着色的原文 */
      }
    }
    return doc.body.innerHTML;
  }

  function render(iframe, markdown, title, options) {
    if (!iframe) return Promise.resolve();
    var opts = options || {};
    return Promise.resolve().then(function () {
      if (!global.marked) throw new Error("Markdown 预览组件加载失败，请刷新页面重试。");
      if (!global.MDWMath || typeof global.MDWMath.extract !== "function") {
        throw new Error("公式组件加载失败，请刷新页面重试。");
      }
      var input = String(markdown || "");
      if (opts.academic) input = stripAcademicSyntax(input);
      var math = global.MDWMath.extract(input);
      var html = global.marked.parse(math.text, { gfm: true, breaks: false });
      html = global.MDWMath.replaceHtml(html, math.items);
      html = highlightCodeBlocks(html);
      /* 两种模板都能引用「添加图片」载入的本地图片，预览统一换成 blob URL */
      if (global.MDWFiles && typeof global.MDWFiles.getImage === "function") {
        html = resolveImageSources(html);
      }
      iframe.srcdoc = documentHtml(sanitizeHtml(html), title || "Markdown 预览");
    }).catch(function (error) {
      message(iframe, error && error.message || "预览失败", true);
    });
  }

  global.MDWPreview = {
    render: render,
    message: message,
    stripAcademicSyntax: stripAcademicSyntax
  };
})(typeof window !== "undefined" ? window : globalThis);
