/* Markdown → Word：marked lexer 直接映射为 docx 段落，不经过 HTML */
(function (global) {
  "use strict";

  var MDW_DOC_FONT = { ascii: "Microsoft YaHei", hAnsi: "Microsoft YaHei", eastAsia: "Microsoft YaHei", cs: "Microsoft YaHei" };
  var MDW_DOC_CODE_FONT = { ascii: "Consolas", hAnsi: "Consolas", eastAsia: "Microsoft YaHei", cs: "Consolas" };
  var MDW_DOC_HEADING_SIZES = { 1: 32, 2: 28, 3: 24, 4: 22, 5: 21, 6: 20 };
  /* 图片在 A4 正文（约 600px 宽）内的最大占位，超出按比例缩小 */
  var MDW_IMAGE_MAX_WIDTH = 600;
  var MDW_IMAGE_MAX_HEIGHT = 720;

  /* 代码块卡片：底色、边框、内边距与行距；尺寸单位为 twip，边框宽度为 1/8 pt */
  var MDW_CODE_BOX = {
    fill: "F6F8F7",
    frame: "DCE7E2",
    accent: "9DC9BB",
    pad: 7,
    frameSize: 4,
    accentSize: 24,
    line: 264,
    before: 180,
    after: 200,
    labelBefore: 200,
    labelAfter: 60,
    labelSize: 16,
    labelColor: "7C8F8B",
    keepTogether: 18,
    fontSize: 19,
    textColor: "233B3A"
  };

  var SAMPLE_MARKDOWN = [
    "# Markdown 转 Word",
    "",
    "在浏览器本地把 Markdown 转换为 Word，文件不会上传。",
    "",
    "## 公式保持可编辑",
    "",
    "行内公式 $E = mc^2$，二次方程求根公式：",
    "",
    "$$x = \\frac{-b \\pm \\sqrt{b^2 - 4ac}}{2a}$$",
    "",
    "求和、积分与极限：",
    "",
    "$$\\sum_{i=1}^{n} i = \\frac{n(n+1)}{2}, \\quad \\int_0^1 x^2\\,dx = \\frac{1}{3}$$",
    "",
    "矩阵与分段函数：",
    "",
    "$$A = \\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix}, \\quad f(x) = \\begin{cases} x^2, & x \\ge 0 \\\\ -x, & x < 0 \\end{cases}$$",
    "",
    "## 常规排版",
    "",
    "- **粗体**、*斜体*、~~删除线~~",
    "- 有序与无序列表",
    "- [链接](https://example.com) 与 `行内代码`",
    "",
    "> 预览使用 MathML，导出的 Word 使用 OMML 原生公式。",
    "",
    "```js",
    "console.log(\"hello\");",
    "```",
    ""
  ].join("\n");

  function mdwMdDecodeEntities(text) {
    var doc = new DOMParser().parseFromString("<body>" + String(text == null ? "" : text) + "</body>", "text/html");
    return doc.body ? doc.body.textContent : String(text == null ? "" : text);
  }

  function mdwMdStyle(base, extra) {
    var result = {};
    Object.keys(base || {}).forEach(function (key) { result[key] = base[key]; });
    Object.keys(extra || {}).forEach(function (key) { result[key] = extra[key]; });
    return result;
  }

  function mdwMdRun(text, style) {
    var options = {
      text: text == null ? "" : String(text),
      font: style && style.code ? MDW_DOC_CODE_FONT : MDW_DOC_FONT,
      size: style && style.size ? style.size : 21
    };
    if (style && style.bold) options.bold = true;
    if (style && style.italics) options.italics = true;
    if (style && style.strike) options.strike = true;
    if (style && style.color) options.color = style.color;
    if (style && style.code) options.shading = { type: global.docx.ShadingType.CLEAR, fill: "EEF3F1" };
    return new global.docx.TextRun(options);
  }

  function mdwMdMathRun(tex) {
    var D = global.docx;
    try {
      return new D.Math({ children: MDWMath.toDocxNodes(tex, D) });
    } catch (error) {
      var fallback = String(tex || "");
      try { fallback = MDWMath.plainText(fallback); } catch (ignored) {}
      return mdwMdRun(fallback, {});
    }
  }

  function mdwMdPlaceholderPrefix() {
    var nonce = global.MDWMath && global.MDWMath.nonce;
    if (!nonce) throw new Error("公式组件加载失败，请刷新页面重试。");
    return "@@MDW-MATH-" + nonce + "-";
  }

  function mdwMdPushTextRuns(runs, text, style, stats) {
    var source = String(text == null ? "" : text);
    var re = new RegExp(mdwMdPlaceholderPrefix() + "([DI])-(\\d+)@@", "g");
    var last = 0;
    var match;
    while ((match = re.exec(source))) {
      if (match.index > last) runs.push(mdwMdRun(source.slice(last, match.index), style));
      var item = stats && stats.mathItems && stats.mathItems[Number(match[2])];
      if (item) {
        runs.push(mdwMdMathRun(item.tex));
        stats.math += 1;
      } else {
        runs.push(mdwMdRun(match[0], style));
      }
      last = match.index + match[0].length;
    }
    if (last < source.length) runs.push(mdwMdRun(source.slice(last), style));
    return runs;
  }

  function mdwMdInlineRuns(tokens, style, stats) {
    var D = global.docx;
    var runs = [];
    (tokens || []).forEach(function (token) {
      var current = style || {};
      if (token.type === "text") {
        if (token.tokens && token.tokens.length) runs = runs.concat(mdwMdInlineRuns(token.tokens, current, stats));
        else mdwMdPushTextRuns(runs, mdwMdDecodeEntities(token.text), current, stats);
        return;
      }
      if (token.type === "escape") {
        runs.push(mdwMdRun(mdwMdDecodeEntities(token.text), current));
        return;
      }
      if (token.type === "strong") {
        runs = runs.concat(mdwMdInlineRuns(token.tokens, mdwMdStyle(current, { bold: true }), stats));
        return;
      }
      if (token.type === "em") {
        runs = runs.concat(mdwMdInlineRuns(token.tokens, mdwMdStyle(current, { italics: true }), stats));
        return;
      }
      if (token.type === "del") {
        runs = runs.concat(mdwMdInlineRuns(token.tokens, mdwMdStyle(current, { strike: true }), stats));
        return;
      }
      if (token.type === "codespan") {
        runs.push(mdwMdRun(mdwMdDecodeEntities(token.text), mdwMdStyle(current, { code: true, size: 19, color: "1F4A42" })));
        return;
      }
      if (token.type === "br") {
        runs.push(new D.TextRun({ text: "", break: 1 }));
        return;
      }
      if (token.type === "link") {
        var href = String(token.href || "").trim();
        var linkRuns = mdwMdInlineRuns(token.tokens, mdwMdStyle(current, { color: "2B7F68" }), stats);
        var hasMath = linkRuns.some(function (run) { return run instanceof D.Math; });
        if (/^(https?:\/\/|mailto:)/i.test(href) && !hasMath) {
          runs.push(new D.ExternalHyperlink({ link: href, children: linkRuns }));
        } else {
          runs = runs.concat(linkRuns);
        }
        return;
      }
      if (token.type === "image") {
        stats.images += 1;
        var embedded = mdwMdEmbedFileImage(token, stats);
        if (embedded) {
          stats.imagesEmbedded += 1;
          runs.push(embedded);
          return;
        }
        var alt = mdwMdPlaceholdersToText(mdwMdDecodeEntities(token.text || ""), stats.mathItems);
        runs.push(mdwMdRun("[图片" + (alt ? "：" + alt : "") + "]", { italics: true, color: "647D83" }));
        return;
      }
      if (token.type === "html") {
        stats.html += 1;
        return;
      }
      if (token.tokens && token.tokens.length) {
        runs = runs.concat(mdwMdInlineRuns(token.tokens, current, stats));
        return;
      }
      if (token.text) mdwMdPushTextRuns(runs, mdwMdDecodeEntities(token.text), current, stats);
    });
    return runs;
  }

  /* 把 `![](本地图片名)` 换成真正嵌入的 Word 图片；找不到本地文件时返回 null，
     调用方退回 [图片] 占位。图片来自「添加图片」按钮选中的本地文件，
     已在 files.js 里统一转成 PNG 字节。 */
  function mdwMdImageBytes(image) {
    if (!image || !image.bytes) return null;
    var bytes = image.bytes;
    if (bytes instanceof Uint8Array) return bytes;
    if (typeof ArrayBuffer !== "undefined" && bytes instanceof ArrayBuffer) return new Uint8Array(bytes);
    if (Array.isArray(bytes)) return new Uint8Array(bytes);
    return null;
  }

  function mdwMdEmbedFileImage(token, stats) {
    var registry = stats.imageRegistry || global.MDWImages;
    if (!registry || typeof registry.get !== "function") return null;
    var image = registry.get(String(token.href || "").trim());
    var bytes = mdwMdImageBytes(image);
    if (!bytes) return null;
    var D = global.docx;
    if (!D || !D.ImageRun) return null;
    var width = Number(image.width) || 0;
    var height = Number(image.height) || 0;
    if (!width || !height) {
      width = 480;
      height = 360;
    }
    var scale = Math.min(1, MDW_IMAGE_MAX_WIDTH / width, MDW_IMAGE_MAX_HEIGHT / height);
    var label = String(image.name || "");
    try {
      return new D.ImageRun({
        data: bytes,
        transformation: {
          width: Math.max(24, Math.round(width * scale)),
          height: Math.max(24, Math.round(height * scale))
        },
        altText: { title: label, description: label, name: label }
      });
    } catch (error) {
      return null;
    }
  }

  function mdwMdPlaceholdersToText(value, mathItems) {
    return String(value == null ? "" : value).replace(new RegExp(mdwMdPlaceholderPrefix() + "[DI]-(\\d+)@@", "g"), function (all, index) {
      var item = mathItems && mathItems[Number(index)];
      return item ? MDWMath.plainText(item.tex) : all;
    });
  }

  function mdwMdPlainText(tokens, mathItems) {
    return (tokens || []).map(function (token) {
      if (token.type === "html") return "";
      if (token.type === "codespan") return mdwMdDecodeEntities(token.text || "");
      if (token.type === "text" || token.type === "escape") {
        return mdwMdPlaceholdersToText(mdwMdDecodeEntities(token.text || ""), mathItems);
      }
      if (token.type === "br") return " ";
      if (token.tokens) return mdwMdPlainText(token.tokens, mathItems);
      return mdwMdPlaceholdersToText(mdwMdDecodeEntities(token.text || ""), mathItems);
    }).join("").replace(/\s+/g, " ").trim();
  }

  function mdwMdDisplayMathIndex(tokens) {
    if (!tokens || tokens.length !== 1 || tokens[0].type !== "text" || tokens[0].tokens) return -1;
    var match = String(tokens[0].text || "").trim().match(new RegExp("^" + mdwMdPlaceholderPrefix() + "D-(\\d+)@@$"));
    return match ? Number(match[1]) : -1;
  }

  function mdwMdParagraph(tokens, style, stats) {
    var D = global.docx;
    var runs = mdwMdInlineRuns(tokens, style || {}, stats);
    return new D.Paragraph({
      children: runs.length ? runs : [new D.TextRun({ text: "" })],
      spacing: { line: 360, after: 120 }
    });
  }

  function mdwMdHeading(token, stats) {
    var D = global.docx;
    var levels = [D.HeadingLevel.HEADING_1, D.HeadingLevel.HEADING_2, D.HeadingLevel.HEADING_3, D.HeadingLevel.HEADING_4, D.HeadingLevel.HEADING_5, D.HeadingLevel.HEADING_6];
    var depth = Math.max(1, Math.min(6, token.depth || 1));
    var style = { bold: true, color: "17394F", size: MDW_DOC_HEADING_SIZES[depth] || 21 };
    var runs = mdwMdInlineRuns(token.tokens, style, stats);
    return new D.Paragraph({
      heading: levels[depth - 1],
      children: runs.length ? runs : [new D.TextRun({ text: "", bold: true })],
      spacing: { line: 360, before: depth <= 2 ? 280 : 200, after: 140 }
    });
  }

  function mdwMdNumberingConfig(reference, start, listLevel) {
    var D = global.docx;
    var levels = [];
    for (var level = 0; level < 6; level += 1) {
      levels.push({
        level: level,
        format: D.LevelFormat.DECIMAL,
        text: "%" + (level + 1) + ".",
        alignment: D.AlignmentType.START,
        start: level === listLevel && typeof start === "number" && start >= 0 ? start : 1,
        style: { paragraph: { indent: { left: 720 + level * 360, hanging: 360 } } }
      });
    }
    return { reference: reference, levels: levels };
  }

  function mdwMdListParagraph(inlineTokens, ordered, level, reference, checked, stats) {
    var D = global.docx;
    var runs = mdwMdInlineRuns(inlineTokens, {}, stats);
    if (checked !== undefined) {
      runs.unshift(new D.TextRun({ text: checked ? "☑ " : "☐ ", font: MDW_DOC_FONT, size: 21 }));
    }
    var options = {
      children: runs.length ? runs : [new D.TextRun({ text: "" })],
      spacing: { line: 360, after: 60 },
      indent: { left: 720 + level * 360, hanging: 360 }
    };
    if (ordered) options.numbering = { reference: reference, level: level };
    else options.bullet = { level: level };
    return new D.Paragraph(options);
  }

  function mdwMdList(token, level, state) {
    var D = global.docx;
    var output = [];
    var reference = null;
    if (token.ordered) {
      state.orderCount += 1;
      reference = "mdw-md-list-" + state.orderCount;
      state.numberingConfigs.push(mdwMdNumberingConfig(reference, token.start, level));
    }
    (token.items || []).forEach(function (item) {
      var lead = null;
      var rest = [];
      (item.tokens || []).forEach(function (child) {
        if (!lead && (child.type === "text" || child.type === "paragraph")) lead = child;
        else rest.push(child);
      });
      var inlineTokens = lead ? (lead.type === "paragraph" ? lead.tokens : (lead.tokens || [lead])) : [];
      output.push(mdwMdListParagraph(inlineTokens, token.ordered, level, reference, item.task ? !!item.checked : undefined, state));
      rest.forEach(function (child) {
        if (child.type === "list") {
          output = output.concat(mdwMdList(child, level + 1, state));
        } else if (child.type === "paragraph") {
          output.push(new D.Paragraph({
            children: mdwMdInlineRuns(child.tokens, {}, state),
            indent: { left: 720 + level * 360 },
            spacing: { line: 360, after: 80 }
          }));
        } else if (child.type === "blockquote") {
          output = output.concat(mdwMdBlockquote(child, state));
        } else if (child.type === "code") {
          output = output.concat(mdwMdCodeBlock(child, { indent: 720 + level * 360 }));
        } else if (child.type !== "space" && child.type !== "html") {
          output = output.concat(mdwMdBlocks([child], state));
        }
      });
    });
    return output;
  }

  function mdwMdBlockquote(token, state) {
    var D = global.docx;
    var output = [];
    (token.tokens || []).forEach(function (child) {
      if (child.type === "paragraph") {
        output.push(new D.Paragraph({
          children: mdwMdInlineRuns(child.tokens, { italics: true, color: "526B6A" }, state),
          indent: { left: 720 },
          border: { left: { style: D.BorderStyle.SINGLE, size: 12, color: "9DC9BB", space: 10 } },
          spacing: { line: 360, after: 120 }
        }));
      } else if (child.type === "code") {
        output = output.concat(mdwMdCodeBlock(child, { indent: 720 }));
      } else if (child.type !== "space") {
        output = output.concat(mdwMdBlocks([child], state));
      }
    });
    return output;
  }

  /* 代码块：整块是一个带底色与左侧强调条的卡片，行间共用一组边框成一整块；
     文字按语言语法着色，语言名以小字标签压在卡片上方 */
  function mdwMdCodeBorder() {
    var D = global.docx;
    var side = { style: D.BorderStyle.SINGLE, size: MDW_CODE_BOX.frameSize, color: MDW_CODE_BOX.frame, space: MDW_CODE_BOX.pad };
    return {
      top: side,
      bottom: side,
      right: side,
      left: { style: D.BorderStyle.SINGLE, size: MDW_CODE_BOX.accentSize, color: MDW_CODE_BOX.accent, space: MDW_CODE_BOX.pad }
    };
  }

  /* 边框画在文字区域之外，缩进要让出「内边距 + 边框宽度」，卡片才与正文栏对齐 */
  function mdwMdCodeIndent(offset) {
    /* 深层嵌套时钳制偏移，避免左缩进吃掉整行宽度 */
    var shift = Math.max(0, Math.min(Number(offset) || 0, 2880));
    return {
      left: Math.round((MDW_CODE_BOX.pad + MDW_CODE_BOX.accentSize / 8) * 20) + shift,
      right: Math.round((MDW_CODE_BOX.pad + MDW_CODE_BOX.frameSize / 8) * 20)
    };
  }

  function mdwMdCodeLabel(label) {
    var D = global.docx;
    return new D.Paragraph({
      children: [new D.TextRun({
        text: String(label || "").toUpperCase(),
        font: MDW_DOC_CODE_FONT,
        size: MDW_CODE_BOX.labelSize,
        color: MDW_CODE_BOX.labelColor,
        characterSpacing: 20
      })],
      spacing: { line: 240, before: MDW_CODE_BOX.labelBefore, after: MDW_CODE_BOX.labelAfter },
      /* 标签不能与卡片分开落在两页 */
      keepNext: true
    });
  }

  function mdwMdCodeRuns(segments) {
    var D = global.docx;
    if (!segments || !segments.length) {
      return [new D.TextRun({ text: " ", font: MDW_DOC_CODE_FONT, size: MDW_CODE_BOX.fontSize, color: MDW_CODE_BOX.textColor })];
    }
    return segments.map(function (segment) {
      var options = {
        text: segment.text || " ",
        font: MDW_DOC_CODE_FONT,
        size: MDW_CODE_BOX.fontSize,
        color: segment.color || MDW_CODE_BOX.textColor
      };
      if (segment.italics) options.italics = true;
      return new D.TextRun(options);
    });
  }

  function mdwMdCodeBlock(token, layout) {
    var D = global.docx;
    var offset = (layout && layout.indent) || 0;
    var code = String(token.text || "").replace(/\r\n?/g, "\n").replace(/\t/g, "    ");
    if (code.charAt(code.length - 1) === "\n") code = code.slice(0, -1);
    var highlighted = global.MDWCode
      ? global.MDWCode.highlightLines(code, token.lang)
      : {
          label: "",
          /* 高亮组件缺失时按无高亮降级：代码正文照常输出，不能只剩空卡片 */
          lines: code.split("\n").map(function (line) { return line ? [{ text: line }] : []; })
        };
    var lines = highlighted.lines && highlighted.lines.length ? highlighted.lines : [[]];
    var keepTogether = lines.length <= MDW_CODE_BOX.keepTogether;
    var border = mdwMdCodeBorder();
    var indent = mdwMdCodeIndent(offset);
    var children = [];
    if (highlighted.label) children.push(mdwMdCodeLabel(highlighted.label));
    lines.forEach(function (segments, index) {
      children.push(new D.Paragraph({
        children: mdwMdCodeRuns(segments),
        border: border,
        shading: { type: D.ShadingType.CLEAR, fill: MDW_CODE_BOX.fill },
        spacing: {
          line: MDW_CODE_BOX.line,
          before: index === 0 ? (highlighted.label ? 0 : MDW_CODE_BOX.before) : 0,
          after: index === lines.length - 1 ? MDW_CODE_BOX.after : 0
        },
        indent: indent,
        keepNext: keepTogether && index < lines.length - 1,
        keepLines: true
      }));
    });
    return children;
  }

  function mdwMdTableFallback(token, state) {
    var D = global.docx;
    state.tables += 1;
    var rows = [token.header || []];
    (token.rows || []).forEach(function (row) { rows.push(row); });
    return rows.map(function (row, index) {
      var line = row.map(function (cell) { return mdwMdPlainText(cell.tokens, state.mathItems); }).join(" | ");
      return new D.Paragraph({
        children: [new D.TextRun({ text: line || " ", bold: index === 0, font: MDW_DOC_FONT, size: 19 })],
        spacing: { line: 300, after: 0 },
        indent: { left: 200 }
      });
    });
  }

  function mdwMdHr() {
    var D = global.docx;
    return new D.Paragraph({
      children: [],
      border: { bottom: { style: D.BorderStyle.SINGLE, size: 6, color: "C9DAD4", space: 1 } },
      spacing: { before: 140, after: 140 }
    });
  }

  function mdwMdDisplayMathParagraph(index, state) {
    var D = global.docx;
    var item = state.mathItems && state.mathItems[index];
    if (!item || !item.display) return null;
    state.math += 1;
    return new D.Paragraph({
      children: [mdwMdMathRun(item.tex)],
      alignment: D.AlignmentType.CENTER,
      spacing: { line: 360, before: 80, after: 160 }
    });
  }

  function mdwMdBlocks(tokens, state) {
    var children = [];
    (tokens || []).forEach(function (token) {
      if (token.type === "heading") children.push(mdwMdHeading(token, state));
      else if (token.type === "paragraph") {
        var mathIndex = mdwMdDisplayMathIndex(token.tokens);
        var mathParagraph = mathIndex >= 0 ? mdwMdDisplayMathParagraph(mathIndex, state) : null;
        children.push(mathParagraph || mdwMdParagraph(token.tokens, {}, state));
      }
      else if (token.type === "text") {
        var textMathIndex = mdwMdDisplayMathIndex(token.tokens || [token]);
        var textMathParagraph = textMathIndex >= 0 ? mdwMdDisplayMathParagraph(textMathIndex, state) : null;
        children.push(textMathParagraph || mdwMdParagraph(token.tokens || [token], {}, state));
      }
      else if (token.type === "blockquote") children = children.concat(mdwMdBlockquote(token, state));
      else if (token.type === "list") children = children.concat(mdwMdList(token, 0, state));
      else if (token.type === "code") children = children.concat(mdwMdCodeBlock(token));
      else if (token.type === "table") children = children.concat(mdwMdTableFallback(token, state));
      else if (token.type === "hr") children.push(mdwMdHr());
      else if (token.type === "html") state.html += 1;
      else if (token.type !== "space") {
        if (token.tokens) children.push(mdwMdParagraph(token.tokens, {}, state));
        else if (token.text) children.push(mdwMdParagraph([token], {}, state));
      }
    });
    return children;
  }

  function mdwMdTitleFromTokens(tokens, mathItems) {
    for (var i = 0; i < tokens.length; i += 1) {
      if (tokens[i].type === "heading" && tokens[i].depth === 1) {
        var text = mdwMdPlainText(tokens[i].tokens, mathItems);
        if (text) return text.slice(0, 80);
      }
    }
    return "";
  }

  function markdownToDocx(markdown, meta) {
    return Promise.resolve().then(function () {
      var D = global.docx;
      if (!global.marked || !D || !D.Document || !D.Packer) throw new Error("Word 组件加载失败，请刷新页面重试。");
      if (!MDWMath || typeof MDWMath.extract !== "function") throw new Error("公式组件加载失败，请刷新页面重试。");
      var math = MDWMath.extract(String(markdown || ""));
      var tokens = global.marked.lexer(math.text, { gfm: true });
      var state = {
        images: 0,
        imagesEmbedded: 0,
        tables: 0,
        html: 0,
        math: 0,
        mathItems: math.items,
        imageRegistry: (meta && meta.images) || global.MDWImages,
        numberingConfigs: [],
        orderCount: 0
      };
      var children = mdwMdBlocks(tokens, state);
      var title = (meta && meta.title) || mdwMdTitleFromTokens(tokens, state.mathItems) || "未命名文档";
      var options = {
        creator: "mdtoword",
        title: title,
        description: "由 mdtoword 在浏览器本地生成",
        styles: {
          default: {
            document: {
              run: { font: MDW_DOC_FONT, size: 21, color: "233B3A" },
              paragraph: { spacing: { line: 360, after: 120 } }
            }
          }
        },
        sections: [{
          properties: {
            page: {
              size: { width: 11906, height: 16838 },
              margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 }
            }
          },
          children: children.length ? children : [new D.Paragraph({ children: [new D.TextRun({ text: "（空文档）" })] })]
        }]
      };
      if (state.numberingConfigs.length) options.numbering = { config: state.numberingConfigs };
      return D.Packer.toBlob(new D.Document(options)).then(function (blob) {
        return { blob: blob, title: title, stats: state };
      });
    });
  }

  function mdwMdResultMessage(stats) {
    var notes = [];
    if (stats.math) notes.push(stats.math + " 处公式已转为 Word 公式");
    if (stats.imagesEmbedded) notes.push(stats.imagesEmbedded + " 张图片已嵌入正文");
    var missing = (stats.images || 0) - (stats.imagesEmbedded || 0);
    if (missing > 0) notes.push(missing + " 张图片没找到本地文件，用 [图片] 占位");
    if (stats.tables) notes.push(stats.tables + " 个表格转为纯文本行");
    if (stats.html) notes.push("忽略 " + stats.html + " 处原始 HTML");
    return notes.length ? notes.join("；") + "。" : "";
  }

  function mdwBaseName(fileName) {
    var name = String(fileName || "").replace(/^.*[\\/]/, "").replace(/\.[^.]+$/, "");
    name = name.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-").replace(/\s+/g, " ").trim().replace(/^\.+/, "");
    return name || "markdown";
  }

  function mdwStamp(date) {
    var d = date || new Date();
    function pad(n) { return n < 10 ? "0" + n : String(n); }
    return d.getFullYear() + pad(d.getMonth() + 1) + pad(d.getDate()) + "-" + pad(d.getHours()) + pad(d.getMinutes());
  }

  function fileName(sourceName) {
    if (sourceName) return mdwBaseName(sourceName) + ".docx";
    return "markdown-" + mdwStamp() + ".docx";
  }

  global.MDWConverter = {
    markdownToDocx: markdownToDocx,
    resultMessage: mdwMdResultMessage,
    fileName: fileName,
    sample: SAMPLE_MARKDOWN
  };
})(typeof window !== "undefined" ? window : globalThis);
