/* 行内 Markdown → docx runs：支持公式、引用上标与图表公式交叉引用 */
(function (global) {
  "use strict";

  var P = global.MDWThesisProfiles;

  function decodeEntities(value) {
    var text = String(value == null ? "" : value);
    if (typeof DOMParser !== "undefined") {
      try {
        var doc = new DOMParser().parseFromString("<body>" + text + "</body>", "text/html");
        return doc.body ? doc.body.textContent : text;
      } catch (error) { /* 回退到字符替换 */ }
    }
    return text.replace(/&(#x[0-9a-f]+|#\d+|amp|lt|gt|quot|apos|nbsp);/gi, function (all, name) {
      var key = name.toLowerCase();
      if (key === "amp") return "&";
      if (key === "lt") return "<";
      if (key === "gt") return ">";
      if (key === "quot") return "\"";
      if (key === "apos") return "'";
      if (key === "nbsp") return " ";
      if (key.charAt(0) === "#") {
        var code = key.charAt(1) === "x" ? parseInt(key.slice(2), 16) : parseInt(key.slice(1), 10);
        return isFinite(code) ? String.fromCodePoint(code) : all;
      }
      return all;
    });
  }

  function mergeStyle(base, extra) {
    var result = {};
    Object.keys(base || {}).forEach(function (key) { result[key] = base[key]; });
    Object.keys(extra || {}).forEach(function (key) { result[key] = extra[key]; });
    return result;
  }

  function run(text, style, ctx) {
    var D = ctx.docx;
    var font = style.font || ctx.font || P.FONT.body;
    var options = {
      text: text == null ? "" : String(text),
      font: font,
      size: style.size || ctx.size || P.SIZE.xiaosi
    };
    if (style.bold) options.bold = true;
    if (style.italics) options.italics = true;
    if (style.strike) options.strike = true;
    if (style.underline) options.underline = {};
    if (style.color) options.color = style.color;
    if (style.superScript) options.superScript = true;
    if (style.subScript) options.subScript = true;
    if (style.code) {
      options.font = P.FONT.code;
      options.size = style.size || ctx.codeSize || P.SIZE.wuhao;
      options.shading = { type: D.ShadingType.CLEAR, fill: "F2F2F2" };
    }
    return new D.TextRun(options);
  }

  function mathRun(tex, ctx) {
    var D = ctx.docx;
    try {
      return new D.Math({ children: global.MDWMath.toDocxNodes(tex, D) });
    } catch (error) {
      var fallback = String(tex || "");
      try { fallback = global.MDWMath.plainText(fallback); } catch (ignored) { /* 保持原文 */ }
      return run(fallback, { italics: true }, ctx);
    }
  }

  function citationLabel(keys, ctx) {
    var numbers = [];
    for (var i = 0; i < keys.length; i += 1) {
      var number = ctx.citations && ctx.citations[keys[i]];
      if (!number) return null;
      numbers.push(number);
    }
    if (!numbers.length) return null;
    return "[" + numbers.join(",") + "]";
  }

  function crossRefLabel(key, ctx) {
    var item = ctx.crossRefs && ctx.crossRefs[key];
    return item ? item.label : null;
  }

  function pushText(runs, text, style, ctx) {
    var source = String(text == null ? "" : text);
    var prefix = "@@MDW-MATH-" + (global.MDWMath && global.MDWMath.nonce || "") + "-";
    var re = new RegExp(prefix + "[DI]-(\\d+)@@|\\[@([^\\]]+)\\]|@((?:fig|tab|eq):[A-Za-z0-9_.:-]+)", "g");
    var last = 0;
    var match;
    while ((match = re.exec(source))) {
      if (match.index > last) runs.push(run(source.slice(last, match.index), style, ctx));
      if (match[1] != null) {
        var item = ctx.mathItems && ctx.mathItems[Number(match[1])];
        if (item) runs.push(mathRun(item.tex, ctx));
        else runs.push(run(match[0], style, ctx));
      } else if (match[2] != null) {
        var keys = String(match[2]).split(/[,;，；\s]+/).map(function (item) { return item.replace(/^@+/, "").trim(); }).filter(Boolean);
        var label = citationLabel(keys, ctx);
        if (label) runs.push(run(label, mergeStyle(style, { superScript: true, size: P.SIZE.xiaowu }), ctx));
        else runs.push(run(match[0], style, ctx));
      } else {
        var refLabel = crossRefLabel(match[3], ctx);
        runs.push(run(refLabel || match[0], style, ctx));
      }
      last = match.index + match[0].length;
    }
    if (last < source.length) runs.push(run(source.slice(last), style, ctx));
    return runs;
  }

  function inlineRuns(tokens, style, ctx) {
    var D = ctx.docx;
    var runs = [];
    (tokens || []).forEach(function (token) {
      var current = style || {};
      if (!token) return;
      if (token.type === "text") {
        if (token.tokens && token.tokens.length) runs = runs.concat(inlineRuns(token.tokens, current, ctx));
        else runs = pushText(runs, decodeEntities(token.text), current, ctx);
        return;
      }
      if (token.type === "escape") {
        runs = pushText(runs, decodeEntities(token.text), current, ctx);
        return;
      }
      if (token.type === "strong") {
        runs = runs.concat(inlineRuns(token.tokens, mergeStyle(current, { bold: true }), ctx));
        return;
      }
      if (token.type === "em") {
        runs = runs.concat(inlineRuns(token.tokens, mergeStyle(current, { italics: true }), ctx));
        return;
      }
      if (token.type === "del") {
        runs = runs.concat(inlineRuns(token.tokens, mergeStyle(current, { strike: true }), ctx));
        return;
      }
      if (token.type === "codespan") {
        runs.push(run(decodeEntities(token.text), mergeStyle(current, { code: true }), ctx));
        return;
      }
      if (token.type === "br") {
        runs.push(new D.TextRun({ text: "", break: 1 }));
        return;
      }
      if (token.type === "link") {
        var href = String(token.href || "").trim();
        var linkRuns = inlineRuns(token.tokens, mergeStyle(current, { color: "1F4E79", underline: true }), ctx);
        if (/^(https?:\/\/|mailto:)/i.test(href)) {
          runs.push(new D.ExternalHyperlink({ link: href, children: linkRuns }));
        } else {
          runs = runs.concat(linkRuns);
        }
        return;
      }
      if (token.type === "image") {
        runs.push(run("[图片：" + decodeEntities(token.text || token.alt || "") + "]", mergeStyle(current, { italics: true }), ctx));
        return;
      }
      if (token.type === "html") return;
      if (token.type === "footnoteRef" || token.type === "footnote") return;
      if (token.tokens && token.tokens.length) {
        runs = runs.concat(inlineRuns(token.tokens, current, ctx));
        return;
      }
      if (token.text) runs = pushText(runs, decodeEntities(token.text), current, ctx);
    });
    return runs;
  }

  function plainText(tokens, ctx) {
    return (tokens || []).map(function (token) {
      if (!token) return "";
      if (token.type === "html" || token.type === "code") return "";
      if (token.type === "codespan") return decodeEntities(token.text || "");
      if (token.type === "br") return " ";
      if (token.type === "image") return decodeEntities(token.text || token.alt || "");
      if (token.type === "text" || token.type === "escape") {
        var value = decodeEntities(token.text || "");
        return String(value).replace(/@@MDW-MATH-[A-Z0-9]+-[DI]-(\d+)@@/g, function (all, index) {
          var item = ctx && ctx.mathItems && ctx.mathItems[Number(index)];
          try { return item ? global.MDWMath.plainText(item.tex) : all; } catch (error) { return all; }
        });
      }
      if (token.tokens && token.tokens.length) return plainText(token.tokens, ctx);
      return decodeEntities(token.text || "");
    }).join("").replace(/\s+/g, " ").trim();
  }

  global.MDWThesisInline = {
    runs: inlineRuns,
    run: run,
    mathRun: mathRun,
    pushText: pushText,
    plainText: plainText,
    decodeEntities: decodeEntities
  };
})(typeof window !== "undefined" ? window : globalThis);
