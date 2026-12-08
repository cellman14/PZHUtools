/* 三分节 docx 渲染：封面/前置/正文，页眉页脚、目录域与学术正文块 */
(function (global) {
  "use strict";

  var P = global.MDWThesisProfiles;
  var D = global.docx;

  function exact(line) {
    return { before: 0, after: 0, line: line || P.LINE.exact20, lineRule: D.LineRuleType.EXACT };
  }

  function textRun(text, font, size, bold) {
    return new D.TextRun({ text: text == null ? " " : String(text), font: font || P.FONT.body, size: size || P.SIZE.xiaosi, bold: !!bold });
  }

  function emptyParagraph(size, line) {
    return new D.Paragraph({ children: [textRun(" ", P.FONT.body, size || P.SIZE.xiaosi)], spacing: exact(line) });
  }

  function pageBreakParagraph() {
    return new D.Paragraph({ children: [new D.PageBreak()] });
  }

  function paragraph(children, options) {
    var opts = options || {};
    var config = {
      children: children && children.length ? children : [textRun(" ")],
      alignment: opts.align,
      spacing: opts.spacing || exact(),
      indent: opts.indent,
      keepNext: opts.keepNext,
      keepLines: opts.keepLines,
      pageBreakBefore: opts.pageBreakBefore,
      tabStops: opts.tabStops,
      border: opts.border
    };
    if (opts.style) config.style = opts.style;
    return new D.Paragraph(config);
  }

  function headerParagraph(children, options) {
    var opts = options || {};
    return new D.Paragraph({
      children: children,
      style: "MDWHeader",
      tabStops: [{ type: D.TabStopType.RIGHT, position: P.HEADER_WIDTH }],
      spacing: { before: 0, after: 0, line: 240, lineRule: D.LineRuleType.EXACT },
      alignment: opts.align,
      border: opts.border
    });
  }

  function header(children) {
    return new D.Header({ children: children });
  }

  function footer(children) {
    return new D.Footer({ children: children });
  }

  function field(instruction) {
    return new D.SimpleField(instruction);
  }

  function headerText(ctx) {
    return new D.TextRun({ text: ctx.profile.header, font: P.FONT.song, size: P.SIZE.wuhao });
  }

  function headerBorder() {
    return { bottom: { style: D.BorderStyle.SINGLE, size: 6, color: "000000", space: 1 } };
  }

  function buildHeaders(profile) {
    var emptyHeader = header([new D.Paragraph({ style: "MDWHeader", children: [textRun(" ", P.FONT.song, P.SIZE.wuhao)], spacing: exact(240) })]);
    var emptyFooter = footer([new D.Paragraph({ style: "MDWFooter", children: [textRun(" ", P.FONT.song, P.SIZE.wuhao)], spacing: exact(240) })]);
    var frontHeader = header([
      headerParagraph([headerText({ profile: profile })], { border: headerBorder() })
    ]);
    var bodyHeader = header([
      headerParagraph([
        headerText({ profile: profile }),
        new D.TextRun({ text: "\t", font: P.FONT.song, size: P.SIZE.wuhao }),
        field("STYLEREF \"Heading 1\" \\* MERGEFORMAT")
      ], { border: headerBorder() })
    ]);
    var frontFooter = footer([
      new D.Paragraph({
        style: "MDWFooter",
        children: [field("PAGE")],
        alignment: D.AlignmentType.CENTER,
        spacing: exact(240)
      })
    ]);
    var bodyFooter = footer([
      new D.Paragraph({
        style: "MDWFooter",
        children: [field("PAGE")],
        alignment: D.AlignmentType.CENTER,
        spacing: exact(240)
      })
    ]);
    return {
      emptyHeader: emptyHeader,
      emptyFooter: emptyFooter,
      frontHeader: frontHeader,
      frontFooter: frontFooter,
      bodyHeader: bodyHeader,
      bodyFooter: bodyFooter
    };
  }

  function styles() {
    function heading(level) {
      var config = P.HEADINGS[level];
      return {
        run: { font: config.font, size: config.size, bold: false, italics: false, color: "000000" },
        paragraph: {
          spacing: { before: config.before, after: config.after, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
          alignment: config.align === "center" ? D.AlignmentType.CENTER : D.AlignmentType.LEFT,
          outlineLevel: config.outline,
          keepNext: true
        }
      };
    }
    return {
      default: {
        document: {
          run: { font: P.FONT.body, size: P.SIZE.xiaosi, color: "000000" },
          paragraph: { spacing: { before: 0, after: 0, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT } }
        },
        heading1: heading(1),
        heading2: heading(2),
        heading3: heading(3),
        heading4: heading(4)
      },
      paragraphStyles: [
        {
          id: "MDWHeader",
          name: "MDW Header",
          basedOn: "Normal",
          next: "Normal",
          run: { font: P.FONT.song, size: P.SIZE.wuhao, color: "000000" },
          paragraph: {
            spacing: { before: 0, after: 0, line: 240, lineRule: D.LineRuleType.EXACT }
          }
        },
        {
          id: "MDWFooter",
          name: "MDW Footer",
          basedOn: "Normal",
          next: "Normal",
          run: { font: P.FONT.song, size: P.SIZE.wuhao, color: "000000" },
          paragraph: {
            spacing: { before: 0, after: 0, line: 240, lineRule: D.LineRuleType.EXACT }
          }
        },
        {
          id: "TOC1",
          name: "toc 1",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: { font: P.FONT.body, size: P.SIZE.xiaosi },
          paragraph: {
            spacing: { before: 0, after: 0, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
            tabStops: [{ type: D.TabStopType.RIGHT, position: P.CONTENT_WIDTH, leader: D.LeaderType.DOT }]
          }
        },
        {
          id: "TOC2",
          name: "toc 2",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: { font: P.FONT.body, size: P.SIZE.xiaosi },
          paragraph: {
            indent: { left: 240 },
            spacing: { before: 0, after: 0, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
            tabStops: [{ type: D.TabStopType.RIGHT, position: P.CONTENT_WIDTH, leader: D.LeaderType.DOT }]
          }
        },
        {
          id: "TOC3",
          name: "toc 3",
          basedOn: "Normal",
          next: "Normal",
          quickFormat: true,
          run: { font: P.FONT.body, size: P.SIZE.xiaosi },
          paragraph: {
            indent: { left: 480 },
            spacing: { before: 0, after: 0, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
            tabStops: [{ type: D.TabStopType.RIGHT, position: P.CONTENT_WIDTH, leader: D.LeaderType.DOT }]
          }
        }
      ]
    };
  }

  function inlineContext(model) {
    return {
      docx: D,
      font: P.FONT.body,
      size: P.SIZE.xiaosi,
      codeSize: P.SIZE.wuhao,
      mathItems: model.mathItems,
      citations: model.citations,
      crossRefs: model.crossRefs,
      images: model.images
    };
  }

  function frontSection(model, options) {
    var profile = model.profile;
    var children = [];
    var hasAbstract = !!model.front.abstract;
    var hasAbstractEn = profile.id === "thesis" && !!model.front.abstractEn;
    var hasToc = model.meta.toc !== false;
    var emitted = false;

    function title(text) {
      var p = paragraph([textRun(text, P.FONT.hei, P.SIZE.sanhao, true)], {
        align: D.AlignmentType.CENTER,
        spacing: { before: 0, after: 360, line: P.LINE.exact18, lineRule: D.LineRuleType.EXACT },
        pageBreakBefore: emitted,
        keepNext: true
      });
      emitted = true;
      return p;
    }

    function bodyParagraphs(text, font) {
      var chunks = String(text == null ? "" : text).split(/\n+/).map(function (line) { return line.trim(); }).filter(Boolean);
      if (!chunks.length) chunks = [""];
      return chunks.map(function (chunk) {
        return paragraph([new D.TextRun({ text: chunk, font: font, size: P.SIZE.xiaosi })], {
          align: D.AlignmentType.BOTH,
          indent: { firstLine: P.FIRST_LINE_2CHARS.xiaosi },
          spacing: exact(P.LINE.exact20)
        });
      });
    }

    function keywordsParagraph(label, values, font, separator) {
      if (!values.length) return null;
      return paragraph([
        new D.TextRun({ text: label, font: font, size: P.SIZE.xiaosi, bold: true }),
        new D.TextRun({ text: values.join(separator || "，"), font: font, size: P.SIZE.xiaosi })
      ], {
        align: D.AlignmentType.BOTH,
        spacing: { before: 240, after: 0, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT }
      });
    }

    if (profile.id === "thesis" || hasAbstract || !hasAbstractEn) {
      children.push(title(profile.abstractTitle));
      if (hasAbstract) {
        Array.prototype.push.apply(children, bodyParagraphs(model.front.abstract, P.FONT.body));
        var kw = keywordsParagraph(profile.keywordsLabel, model.front.keywords, P.FONT.body);
        if (kw) children.push(kw);
      } else {
        Array.prototype.push.apply(children, bodyParagraphs("（摘要未填写，请在“论文信息”中补充。）", P.FONT.body));
        model.warnings.push("中文摘要为空。");
      }
    }
    if (profile.id === "thesis" || hasAbstractEn) {
      children.push(title(profile.abstractTitleEn));
      if (hasAbstractEn) {
        Array.prototype.push.apply(children, bodyParagraphs(model.front.abstractEn, P.FONT.english));
        var kwEn = keywordsParagraph(profile.keywordsLabelEn, model.front.keywordsEn, P.FONT.english, ", ");
        if (kwEn) children.push(kwEn);
      } else {
        Array.prototype.push.apply(children, bodyParagraphs("（英文摘要未填写，请在“论文信息”中补充。）", P.FONT.english));
        model.warnings.push("英文摘要为空。");
      }
    }
    if (hasToc) {
      children.push(title(profile.tocTitle));
      children.push(new D.TableOfContents("", { hyperlink: true, headingStyleRange: "1-3" }));
    }
    if (!children.length) {
      children.push(paragraph([textRun("（前置部分为空）", P.FONT.body, P.SIZE.xiaosi)], { align: D.AlignmentType.CENTER }));
    }
    return children;
  }

  function headingParagraph(token, state, ctx) {
    var info = token.mdwHeading;
    var config = P.HEADINGS[info.depth];
    var runs = [];
    if (info.numberPrefix) runs.push(textRun(info.numberPrefix, config.font, config.size));
    var inline = global.MDWThesisInline.runs(token.tokens, {
      font: config.font,
      size: config.size
    }, ctx);
    runs = runs.concat(inline);
    var p = paragraph(runs, {
      style: "Heading" + info.depth,
      spacing: { before: config.before, after: config.after, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
      pageBreakBefore: info.depth === 1 && state.bodyEmitted,
      keepNext: true
    });
    state.bodyEmitted = true;
    return p;
  }

  function referenceHeadingParagraph(state) {
    var config = P.HEADINGS[1];
    var result = paragraph([textRun("参考文献", config.font, config.size)], {
      style: "Heading1",
      spacing: { before: config.before, after: config.after, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
      pageBreakBefore: state.bodyEmitted,
      keepNext: true
    });
    state.bodyEmitted = true;
    return result;
  }

  function referencesParagraphs(model, state) {
    var warnings = model.warnings;
    var formatted = global.MDWThesisReferences.formatAll(model.references, warnings);
    var children = [referenceHeadingParagraph(state)];
    if (!formatted.length) {
      children.push(paragraph([textRun("（未提供参考文献。）", P.FONT.body, P.SIZE.wuhao)], { spacing: exact() }));
    }
    formatted.forEach(function (entry) {
      children.push(paragraph([
        new D.TextRun({ text: "[" + entry.index + "] ", font: P.FONT.body, size: P.SIZE.wuhao }),
        new D.TextRun({ text: entry.text || "（条目缺少信息）", font: P.FONT.body, size: P.SIZE.wuhao })
      ], {
        indent: { left: 420, hanging: 420 },
        alignment: D.AlignmentType.LEFT,
        spacing: exact(P.LINE.exact20)
      }));
    });
    return children;
  }

  function normalParagraph(token, ctx) {
    var runs = global.MDWThesisInline.runs(token.tokens || [token], { font: P.FONT.body, size: P.SIZE.xiaosi }, ctx);
    if (!runs.length) return null;
    return paragraph(runs, {
      align: D.AlignmentType.BOTH,
      indent: { firstLine: P.FIRST_LINE_2CHARS.xiaosi },
      spacing: exact(P.LINE.exact20)
    });
  }

  function listParagraph(inlineTokens, ordered, level, reference, checked, ctx) {
    var runs = global.MDWThesisInline.runs(inlineTokens, { font: P.FONT.body, size: P.SIZE.xiaosi }, ctx);
    if (checked !== undefined) {
      runs.unshift(new D.TextRun({ text: checked ? "☑ " : "☐ ", font: P.FONT.body, size: P.SIZE.xiaosi }));
    }
    var options = {
      children: runs.length ? runs : [textRun(" ")],
      indent: { left: 720 + level * 360, hanging: 360 },
      spacing: exact(P.LINE.exact20),
      alignment: D.AlignmentType.BOTH
    };
    if (ordered) options.numbering = { reference: reference, level: level };
    else options.bullet = { level: level };
    return new D.Paragraph(options);
  }

  function numberingConfig(reference, start, listLevel) {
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

  function listBlocks(token, level, state, ctx) {
    var children = [];
    var reference = null;
    if (token.ordered) {
      state.orderCount += 1;
      reference = "mdw-thesis-list-" + state.orderCount;
      state.numberingConfigs.push(numberingConfig(reference, token.start, level));
    }
    (token.items || []).forEach(function (item) {
      var lead = null;
      var rest = [];
      (item.tokens || []).forEach(function (child) {
        if (!lead && (child.type === "text" || child.type === "paragraph")) lead = child;
        else rest.push(child);
      });
      var inlineTokens = lead ? (lead.type === "paragraph" ? lead.tokens : (lead.tokens || [lead])) : [];
      children.push(listParagraph(inlineTokens, token.ordered, level, reference, item.task ? !!item.checked : undefined, ctx));
      rest.forEach(function (child) {
        if (child.type === "list") children = children.concat(listBlocks(child, level + 1, state, ctx));
        else if (child.type === "paragraph") {
          children.push(paragraph(global.MDWThesisInline.runs(child.tokens, { font: P.FONT.body, size: P.SIZE.xiaosi }, ctx), {
            indent: { left: 720 + level * 360 },
            spacing: exact(P.LINE.exact20),
            align: D.AlignmentType.BOTH
          }));
        } else if (child.type === "blockquote") children = children.concat(blockquoteBlocks(child, ctx));
        else if (child.type === "code") children = children.concat(codeBlocks(child));
      });
    });
    return children;
  }

  function blockquoteBlocks(token, ctx) {
    var children = [];
    (token.tokens || []).forEach(function (child) {
      if (child.type === "paragraph") {
        children.push(paragraph(global.MDWThesisInline.runs(child.tokens, { font: P.FONT.body, size: P.SIZE.xiaosi }, ctx), {
          indent: { left: 480, right: 480, firstLine: 480 },
          spacing: exact(P.LINE.exact20),
          align: D.AlignmentType.BOTH,
          border: { left: { style: D.BorderStyle.SINGLE, size: 6, color: "999999", space: 8 } }
        }));
      }
    });
    return children;
  }

  function codeBlocks(token) {
    var lines = String(token.text || "").replace(/\r\n?/g, "\n").split("\n");
    if (lines.length && lines[lines.length - 1] === "") lines.pop();
    if (!lines.length) lines = [""];
    return lines.map(function (line) {
      return new D.Paragraph({
        children: [new D.TextRun({
          text: line || " ",
          font: P.FONT.code,
          size: P.SIZE.xiaowo,
          color: "000000",
          shading: { type: D.ShadingType.CLEAR, fill: "F2F2F2" }
        })],
        shading: { type: D.ShadingType.CLEAR, fill: "F2F2F2" },
        spacing: { before: 0, after: 0, line: P.LINE.exact12, lineRule: D.LineRuleType.EXACT },
        indent: { left: 240, right: 240 }
      });
    });
  }

  function tableBlocks(token, ctx) {
    var rows = [token.header || []].concat(token.rows || []);
    if (!rows.length) return [];
    var columns = Math.max.apply(null, rows.map(function (row) { return row.length; }).concat([1]));
    var width = Math.floor(P.CONTENT_WIDTH / columns);
    var widths = [];
    for (var i = 0; i < columns; i += 1) widths.push(width);
    var borderNone = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF", space: 0 };
    var heavy = { style: D.BorderStyle.SINGLE, size: 12, color: "000000", space: 0 };
    var tableBorders = {
      top: heavy,
      bottom: heavy,
      left: borderNone,
      right: borderNone,
      insideHorizontal: borderNone,
      insideVertical: borderNone
    };
    var tableRows = rows.map(function (row, rowIndex) {
      var cells = [];
      for (var column = 0; column < columns; column += 1) {
        var cellData = row[column] || { tokens: [] };
        var runs = global.MDWThesisInline.runs(cellData.tokens || [], { font: P.FONT.body, size: P.SIZE.wuhao }, ctx);
        if (!runs.length) runs = [new D.TextRun({ text: " ", font: P.FONT.body, size: P.SIZE.wuhao })];
        var borders = rowIndex === 0
          ? { bottom: { style: D.BorderStyle.SINGLE, size: 6, color: "000000", space: 0 } }
          : undefined;
        cells.push(new D.TableCell({
          children: [new D.Paragraph({
            children: runs,
            alignment: rowIndex === 0 ? D.AlignmentType.CENTER : D.AlignmentType.LEFT,
            spacing: { before: 40, after: 40, line: P.LINE.exact18, lineRule: D.LineRuleType.EXACT }
          })],
          width: { size: widths[column], type: D.WidthType.DXA },
          verticalAlign: D.VerticalAlign.CENTER,
          borders: borders,
          margins: { top: 40, bottom: 40, left: 60, right: 60 }
        }));
      }
      return new D.TableRow({ children: cells, tableHeader: rowIndex === 0, cantSplit: false });
    });
    var children = [];
    if (token.mdwTable) {
      children.push(paragraph([textRun(token.mdwTable.label + " " + token.mdwTable.caption, P.FONT.song, P.SIZE.wuhao)], {
        align: D.AlignmentType.CENTER,
        spacing: { before: 120, after: 60, line: P.LINE.exact18, lineRule: D.LineRuleType.EXACT },
        keepNext: true
      }));
    }
    children.push(new D.Table({
      rows: tableRows,
      width: { size: P.CONTENT_WIDTH, type: D.WidthType.DXA },
      columnWidths: widths,
      layout: D.TableLayoutType.FIXED,
      alignment: D.AlignmentType.CENTER,
      borders: tableBorders
    }));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact12));
    return children;
  }

  function parseLength(value, referencePx) {
    var text = String(value == null ? "" : value).trim().toLowerCase();
    var match = text.match(/^(-?\d+(?:\.\d+)?)\s*(cm|mm|in|pt|px|%)?$/);
    if (!match) return null;
    var number = Number(match[1]);
    if (!isFinite(number) || number <= 0) return null;
    var unit = match[2] || "px";
    if (unit === "cm") return number * 96 / 2.54;
    if (unit === "mm") return number * 96 / 25.4;
    if (unit === "in") return number * 96;
    if (unit === "pt") return number * 96 / 72;
    if (unit === "%") return referencePx * number / 100;
    return number;
  }

  function imageBytes(image) {
    if (!image) return null;
    var bytes = image.bytes;
    if (!bytes) return null;
    if (bytes instanceof Uint8Array) return bytes;
    if (bytes instanceof ArrayBuffer) return new Uint8Array(bytes);
    if (Array.isArray(bytes)) return new Uint8Array(bytes);
    return null;
  }

  function figureBlocks(token, state, ctx) {
    var figure = token.mdwFigure;
    var children = [];
    var registry = ctx.images || global.MDWImages;
    var image = registry && typeof registry.get === "function" ? registry.get(figure.src) : null;
    var bytes = imageBytes(image);
    if (!bytes) {
      state.warnings.push("找不到图片：" + figure.src + "，已用占位文字代替。");
      children.push(paragraph([textRun("［图片缺失：" + figure.src + "］", P.FONT.body, P.SIZE.wuhao)], {
        align: D.AlignmentType.CENTER,
        spacing: { before: 120, after: 60, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT },
        keepNext: true
      }));
    } else {
      var maxWidth = P.CONTENT_WIDTH / 15;
      var width = parseLength(figure.width, maxWidth) || 12 * 96 / 2.54;
      width = Math.max(40, Math.min(width, maxWidth));
      var ratio = image && image.width && image.height ? image.height / image.width : 0.75;
      var height = parseLength(figure.height, maxWidth) || width * ratio;
      children.push(new D.Paragraph({
        children: [new D.ImageRun({
          data: bytes,
          transformation: { width: Math.round(width), height: Math.round(height) },
          altText: { title: figure.caption || figure.label, description: figure.caption || figure.label, name: figure.label }
        })],
        alignment: D.AlignmentType.CENTER,
        spacing: { before: 120, after: 60, line: 240, lineRule: D.LineRuleType.AUTO },
        keepNext: true
      }));
    }
    children.push(paragraph([textRun(figure.label + " " + figure.caption, P.FONT.song, P.SIZE.wuhao)], {
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 240, line: P.LINE.exact18, lineRule: D.LineRuleType.EXACT }
    }));
    state.bodyEmitted = true;
    return children;
  }

  function equationParagraph(token, ctx) {
    var equation = token.mdwEquation;
    var math = global.MDWThesisInline.mathRun(equation.tex, ctx);
    if (!equation.id && !equation.number) {
      return paragraph([math], { align: D.AlignmentType.CENTER, spacing: { before: 120, after: 120, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT } });
    }
    return new D.Paragraph({
      children: [
        new D.TextRun({ text: "\t" }),
        math,
        new D.TextRun({ text: "\t" + equation.label, font: P.FONT.body, size: P.SIZE.xiaosi })
      ],
      tabStops: [
        { type: D.TabStopType.CENTER, position: P.CONTENT_WIDTH / 2 },
        { type: D.TabStopType.RIGHT, position: P.CONTENT_WIDTH }
      ],
      spacing: { before: 120, after: 120, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT }
    });
  }

  function buildBody(model, options) {
    var ctx = inlineContext(model);
    var state = { bodyEmitted: false, warnings: model.warnings, numberingConfigs: [], orderCount: 0 };
    var children = [];
    (model.tokens || []).forEach(function (token) {
      if (token.type === "heading") {
        children.push(headingParagraph(token, state, ctx));
        return;
      }
      if (token.type === "mdw-references") {
        children = children.concat(referencesParagraphs(model, state));
        return;
      }
      if (token.type === "paragraph" || token.type === "text") {
        var raw = String(token.text || "").trim();
        if (token.mdwTableCaptionOnly) return;
        if (token.mdwFigure) {
          children = children.concat(figureBlocks(token, state, ctx));
          return;
        }
        if (raw === "@@MDW-PAGEBREAK@@") {
          children.push(pageBreakParagraph());
          state.bodyEmitted = true;
          return;
        }
        if (token.mdwEquation) {
          children.push(equationParagraph(token, ctx));
          state.bodyEmitted = true;
          return;
        }
        var p = normalParagraph(token, ctx);
        if (p) {
          children.push(p);
          state.bodyEmitted = true;
        }
        return;
      }
      if (token.type === "list") {
        children = children.concat(listBlocks(token, 0, state, ctx));
        state.bodyEmitted = true;
        return;
      }
      if (token.type === "blockquote") {
        children = children.concat(blockquoteBlocks(token, ctx));
        state.bodyEmitted = true;
        return;
      }
      if (token.type === "code") {
        children = children.concat(codeBlocks(token));
        state.bodyEmitted = true;
        return;
      }
      if (token.type === "table") {
        children = children.concat(tableBlocks(token, ctx));
        state.bodyEmitted = true;
        return;
      }
      if (token.type === "hr") {
        children.push(new D.Paragraph({
          children: [],
          border: { bottom: { style: D.BorderStyle.SINGLE, size: 6, color: "999999", space: 1 } },
          spacing: { before: 120, after: 120 }
        }));
        state.bodyEmitted = true;
        return;
      }
      if (token.type === "html") return;
      if (token.type === "space") return;
      if (token.tokens) {
        var fallback = normalParagraph(token, ctx);
        if (fallback) {
          children.push(fallback);
          state.bodyEmitted = true;
        }
      }
    });
    if (!children.length) {
      children.push(paragraph([textRun("（正文为空）", P.FONT.body, P.SIZE.xiaosi)], { align: D.AlignmentType.CENTER }));
    }
    if (state.numberingConfigs.length) model.numberingConfigs = state.numberingConfigs;
    return children;
  }

  function sectionProperties(pageNumbers) {
    var page = {
      size: { width: P.PAGE.width, height: P.PAGE.height },
      margin: {
        top: P.PAGE.margin.top,
        right: P.PAGE.margin.right,
        bottom: P.PAGE.margin.bottom,
        left: P.PAGE.margin.left,
        header: P.PAGE.margin.header,
        footer: P.PAGE.margin.footer
      }
    };
    if (pageNumbers) page.pageNumbers = pageNumbers;
    return { page: page };
  }

  function buildDocument(model, options) {
    var profile = model.profile;
    var heads = buildHeaders(profile);
    var cover = global.MDWThesisCovers.build(model.meta, profile);
    var front = frontSection(model, options);
    var body = buildBody(model, options);
    var opts = {
      creator: "mdtoword",
      title: model.meta.title || "未命名文档",
      description: "由 mdtoword 在浏览器本地生成",
      subject: profile.label,
      features: { updateFields: true },
      styles: styles(),
      sections: [
        {
          properties: sectionProperties(null),
          headers: { default: heads.emptyHeader },
          footers: { default: heads.emptyFooter },
          children: cover
        },
        {
          properties: sectionProperties({ start: 1, formatType: D.NumberFormat.UPPER_ROMAN }),
          headers: { default: heads.frontHeader },
          footers: { default: heads.frontFooter },
          children: front
        },
        {
          properties: sectionProperties({ start: 1, formatType: D.NumberFormat.DECIMAL }),
          headers: { default: heads.bodyHeader },
          footers: { default: heads.bodyFooter },
          children: body
        }
      ]
    };
    if (model.numberingConfigs && model.numberingConfigs.length) opts.numbering = { config: model.numberingConfigs };
    return new D.Document(opts);
  }

  global.MDWThesisRenderer = {
    buildDocument: buildDocument,
    buildBody: buildBody,
    frontSection: frontSection,
    parseLength: parseLength
  };
})(typeof window !== "undefined" ? window : globalThis);
