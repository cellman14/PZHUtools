/* 代码高亮：highlight.js 的着色结果拆成逐行片段，Word 与预览共用同一套颜色 */
(function (global) {
  "use strict";

  /* token 类 → 文字颜色；取值与文档的青绿主色系协调，浅底打印可辨 */
  var CODE_COLORS = {
    comment: "7C8F8B",
    quote: "7C8F8B",
    doctag: "7C8F8B",
    keyword: "1F5C8B",
    "selector-tag": "1F5C8B",
    tag: "1F5C8B",
    name: "1F5C8B",
    "built_in": "0F6E6B",
    type: "0F6E6B",
    "selector-pseudo": "0F6E6B",
    string: "1E7A5A",
    "meta-string": "1E7A5A",
    addition: "1E7A5A",
    "char.escape": "96601F",
    number: "96601F",
    literal: "A35A18",
    symbol: "96601F",
    bullet: "7C8F8B",
    regexp: "8A5A2F",
    meta: "8A5A2F",
    "meta-keyword": "8A5A2F",
    title: "24506E",
    "class": "24506E",
    function: "24506E",
    section: "24506E",
    "selector-id": "24506E",
    "selector-class": "24506E",
    attr: "6C4C93",
    attribute: "6C4C93",
    property: "6C4C93",
    variable: "6C4C93",
    "template-variable": "6C4C93",
    "selector-attr": "6C4C93",
    deletion: "B4513C",
    punctuation: "5A6F6B"
  };

  var CODE_ITALIC = { comment: 1, quote: 1, doctag: 1 };

  var MDW_CODE_TEXT_COLOR = "233B3A";

  function mdwCodeLibrary() {
    var hljs = global.hljs;
    return hljs && typeof hljs.highlight === "function" ? hljs : null;
  }

  /* 围栏信息串 → 可用的 highlight.js 语言与显示名；无法识别时返回 null */
  function normalizeLanguage(info) {
    var raw = String(info == null ? "" : info).trim();
    if (!raw) return null;
    var name = raw.split(/[\s,{]/)[0].toLowerCase().replace(/^language-/, "").replace(/^[.#]/, "");
    if (!name) return null;
    var hljs = mdwCodeLibrary();
    if (!hljs || typeof hljs.getLanguage !== "function") return null;
    var definition = hljs.getLanguage(name);
    if (!definition) return null;
    /* 纯文本没有可着色的内容，也不该在代码块上方留一个语言标签 */
    if (String(definition.name || "").toLowerCase() === "plain text") return null;
    return { id: name, label: definition.name || name };
  }

  function mdwCodeDecodeEntities(text) {
    return String(text == null ? "" : text).replace(/&(#x?[0-9a-fA-F]+|[a-zA-Z]+);/g, function (all, entity) {
      if (entity.charAt(0) === "#") {
        var code = entity.charAt(1) === "x" || entity.charAt(1) === "X"
          ? parseInt(entity.slice(2), 16)
          : parseInt(entity.slice(1), 10);
        return isFinite(code) && code > 0 && code <= 0x10ffff ? String.fromCodePoint(code) : all;
      }
      var named = { amp: "&", lt: "<", gt: ">", quot: "\"", apos: "'", nbsp: "\u00a0" };
      return Object.prototype.hasOwnProperty.call(named, entity) ? named[entity] : all;
    });
  }

  /* highlight.js 的输出只含 <span class="hljs-…"> 与转义文本，按顺序还原成片段 */
  function parseHighlightedHtml(html) {
    var segments = [];
    var stack = [];
    var source = String(html == null ? "" : html);
    var pattern = /<span\b([^>]*)>|<\/span\s*>|<[^>]+>|([^<]+)/g;
    var match;
    while ((match = pattern.exec(source))) {
      if (match[2] !== undefined) {
        var classes = [];
        stack.forEach(function (entry) { classes = classes.concat(entry); });
        segments.push({ text: mdwCodeDecodeEntities(match[2]), classes: classes });
        continue;
      }
      if (match[1] !== undefined) {
        var attr = match[1].match(/class\s*=\s*"([^"]*)"/);
        stack.push(attr ? String(attr[1]).split(/\s+/).filter(Boolean) : []);
        continue;
      }
      if (match[0].charAt(1) === "/") stack.pop();
    }
    return segments;
  }

  /* 片段 → 逐行片段：换行只出现在文本节点里，切分后每行独立着色 */
  function splitSegmentsToLines(segments) {
    var lines = [[]];
    segments.forEach(function (segment) {
      var pieces = String(segment.text || "").split("\n");
      pieces.forEach(function (piece, index) {
        if (index > 0) lines.push([]);
        if (!piece) return;
        lines[lines.length - 1].push({ text: piece, classes: segment.classes });
      });
    });
    return lines;
  }

  /* 多类叠加时取最内层语义，与预览端 CSS 的层叠结果保持一致 */
  function tokenOf(classes) {
    for (var i = classes.length - 1; i >= 0; i -= 1) {
      var name = String(classes[i] || "").replace(/^hljs-/, "");
      if (Object.prototype.hasOwnProperty.call(CODE_COLORS, name) || Object.prototype.hasOwnProperty.call(CODE_ITALIC, name)) return name;
    }
    return "";
  }

  function styleOf(segment) {
    var token = tokenOf(segment.classes || []);
    if (!token) return { text: segment.text, color: MDW_CODE_TEXT_COLOR, italics: false };
    return {
      text: segment.text,
      color: CODE_COLORS[token] || MDW_CODE_TEXT_COLOR,
      italics: !!CODE_ITALIC[token]
    };
  }

  function plainLines(code) {
    return String(code == null ? "" : code).split("\n").map(function (line) {
      return line ? [{ text: line, color: MDW_CODE_TEXT_COLOR, italics: false }] : [];
    });
  }

  /* 返回 { label, lines }：label 为空表示没有识别出语言，按单色输出 */
  function highlightLines(code, info) {
    var text = String(code == null ? "" : code).replace(/\r\n?/g, "\n");
    var language = normalizeLanguage(info);
    var hljs = mdwCodeLibrary();
    if (!language || !hljs) return { label: "", lines: plainLines(text) };
    var value;
    try {
      value = hljs.highlight(text, { language: language.id, ignoreIllegals: true }).value;
    } catch (error) {
      return { label: "", lines: plainLines(text) };
    }
    var segments = parseHighlightedHtml(value);
    if (!segments.length) return { label: "", lines: plainLines(text) };
    var lines = splitSegmentsToLines(segments).map(function (line) {
      return line.map(styleOf);
    });
    return { label: language.label, lines: lines };
  }

  global.MDWCode = {
    normalizeLanguage: normalizeLanguage,
    highlightLines: highlightLines,
    plainLines: plainLines,
    parseHighlightedHtml: parseHighlightedHtml,
    tokenOf: tokenOf,
    decodeEntities: mdwCodeDecodeEntities,
    colors: CODE_COLORS,
    textColor: MDW_CODE_TEXT_COLOR
  };
})(typeof window !== "undefined" ? window : globalThis);
