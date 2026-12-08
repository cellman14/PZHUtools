/* 封面、任务书、成绩评定表与毕业论文声明页 */
(function (global) {
  "use strict";

  var P = global.MDWThesisProfiles;

  function paragraph(children, options) {
    var opts = options || {};
    var config = {
      children: children && children.length ? children : [new global.docx.TextRun({ text: " " })],
      alignment: opts.align || global.docx.AlignmentType.LEFT,
      spacing: opts.spacing || { before: 0, after: 0, line: P.LINE.exact20, lineRule: global.docx.LineRuleType.EXACT },
      indent: opts.indent,
      keepNext: opts.keepNext,
      pageBreakBefore: opts.pageBreakBefore
    };
    if (opts.style) config.style = opts.style;
    if (opts.border) config.border = opts.border;
    return new global.docx.Paragraph(config);
  }

  function textParagraph(text, font, size, options) {
    var opts = options || {};
    return paragraph([new global.docx.TextRun({
      text: text == null ? " " : String(text || " "),
      font: font,
      size: size,
      bold: !!opts.bold,
      color: opts.color
    })], opts);
  }

  function emptyParagraph(size, line) {
    return paragraph([new global.docx.TextRun({ text: " ", size: size || P.SIZE.xiaosi, font: P.FONT.body })], {
      spacing: { before: 0, after: 0, line: line || P.LINE.exact20, lineRule: global.docx.LineRuleType.EXACT }
    });
  }

  function pageBreak() {
    return new global.docx.Paragraph({ children: [new global.docx.PageBreak()] });
  }

  function cell(children, options) {
    var opts = options || {};
    var config = {
      children: children && children.length ? children : [paragraph([])],
      columnSpan: opts.columnSpan,
      rowSpan: opts.rowSpan,
      verticalAlign: opts.verticalAlign || global.docx.VerticalAlign.CENTER,
      width: opts.width ? { size: opts.width, type: global.docx.WidthType.DXA } : undefined,
      borders: opts.borders,
      shading: opts.shading,
      margins: opts.margins || { top: 60, bottom: 60, left: 100, right: 100 }
    };
    return new global.docx.TableCell(config);
  }

  function cellParagraph(text, options) {
    var opts = options || {};
    return paragraph([new global.docx.TextRun({
      text: text == null || text === "" ? " " : String(text),
      font: opts.font || P.FONT.body,
      size: opts.size || P.SIZE.wuhao,
      bold: !!opts.bold
    })], {
      align: opts.align || global.docx.AlignmentType.LEFT,
      spacing: { before: opts.before || 0, after: opts.after || 0, line: opts.line || P.LINE.exact18, lineRule: global.docx.LineRuleType.EXACT }
    });
  }

  function linesCell(text, options) {
    var opts = options || {};
    var lines = String(text == null ? "" : text).replace(/\r\n?/g, "\n").split("\n");
    if (!lines.length) lines = [""];
    return lines.map(function (line) {
      return cellParagraph(line || " ", opts);
    });
  }

  function tableBorders(size, color) {
    var D = global.docx;
    var border = { style: D.BorderStyle.SINGLE, size: size || 4, color: color || "000000", space: 0 };
    return { top: border, bottom: border, left: border, right: border, insideHorizontal: border, insideVertical: border };
  }

  function noBorders() {
    var D = global.docx;
    var border = { style: D.BorderStyle.NONE, size: 0, color: "FFFFFF", space: 0 };
    return { top: border, bottom: border, left: border, right: border, insideHorizontal: border, insideVertical: border };
  }

  function bottomBorder() {
    var D = global.docx;
    return { bottom: { style: D.BorderStyle.SINGLE, size: 6, color: "000000", space: 0 } };
  }

  function makeTable(rows, widths, borders) {
    var D = global.docx;
    return new D.Table({
      rows: rows,
      width: { size: P.CONTENT_WIDTH, type: D.WidthType.DXA },
      columnWidths: widths,
      layout: D.TableLayoutType.FIXED,
      borders: borders || tableBorders(4)
    });
  }

  function row(cells, options) {
    var opts = options || {};
    var config = {
      children: cells,
      tableHeader: !!opts.tableHeader,
      cantSplit: !!opts.cantSplit,
      height: opts.height ? { value: opts.height, rule: global.docx.HeightRule.ATLEAST } : undefined
    };
    return new global.docx.TableRow(config);
  }

  function courseCover(meta) {
    var D = global.docx;
    var children = [];
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(textParagraph("攀枝花学院", P.FONT.hei, 48, {
      bold: true,
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 120, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    children.push(textParagraph("学生课程设计（论文）", P.FONT.hei, 52, {
      bold: true,
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 480, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    var widths = [1600, 2500, 1400, 3004];
    var rows = [];
    function labelCell(text, width) {
      return cell([cellParagraph(text, {
        font: P.FONT.hei,
        size: P.SIZE.xiaosan,
        line: P.LINE.exact36
      })], { width: width });
    }
    function valueCell(text, width, span) {
      return cell([cellParagraph(text || " ", {
        font: P.FONT.hei,
        size: P.SIZE.sanhao,
        line: P.LINE.exact36
      })], { width: span ? width + 2500 + 1400 + 3004 : width, columnSpan: span ? 3 : undefined, borders: bottomBorder() });
    }
    rows.push(row([labelCell("题    目", widths[0]), valueCell(meta.title, 0, true)], { height: P.LINE.exact36 }));
    rows.push(row([labelCell("学生姓名", widths[0]), valueCell(meta.student, widths[1]), labelCell("学    号", widths[2]), valueCell(meta.student_id, widths[3])], { height: P.LINE.exact36 }));
    rows.push(row([labelCell("所在院(系)", widths[0]), valueCell(meta.college, 0, true)], { height: P.LINE.exact36 }));
    rows.push(row([labelCell("专    业", widths[0]), valueCell(meta.major, widths[1]), labelCell("班    级", widths[2]), valueCell(meta.class, widths[3])], { height: P.LINE.exact36 }));
    rows.push(row([labelCell("指导教师", widths[0]), valueCell(meta.advisor, widths[1]), labelCell("职    称", widths[2]), valueCell(meta.advisor_title, widths[3])], { height: P.LINE.exact36 }));
    children.push(makeTable(rows, widths, noBorders()));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(textParagraph(P.displayDate(meta.date) || "年    月    日", P.FONT.hei, P.SIZE.sanhao, {
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 240, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(textParagraph("攀枝花学院教务处制", P.FONT.hei, P.SIZE.xiaosan, {
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 0, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    return children;
  }

  function taskbook(meta) {
    var D = global.docx;
    var widths = [2400, P.CONTENT_WIDTH - 2400];
    var rows = [];
    function twoCol(label, value, height, options) {
      var opts = options || {};
      return row([
        cell([cellParagraph(label, { bold: true, font: opts.labelFont || P.FONT.hei, size: P.SIZE.wuhao, align: D.AlignmentType.LEFT, line: P.LINE.exact18 })], {
          width: widths[0],
          verticalAlign: D.VerticalAlign.CENTER
        }),
        cell(linesCell(value, { size: P.SIZE.wuhao, line: P.LINE.exact18 }), {
          width: widths[1],
          verticalAlign: opts.verticalAlign || D.VerticalAlign.TOP
        })
      ], { height: height });
    }
    rows.push(twoCol("题　　目", meta.title, 500));
    rows.push(twoCol("1、课程设计的目的", meta.task_purpose, 1500));
    rows.push(twoCol("2、课程设计的内容和要求（包括原始数据、技术要求、工作要求等）", meta.task_content, 2600));
    rows.push(twoCol("3、主要参考文献", meta.task_references, 1500));
    rows.push(twoCol("4、课程设计工作进度计划", meta.task_schedule, 1500));
    rows.push(row([
      cell([cellParagraph("指导教师（签字）", { size: P.SIZE.wuhao })], { width: widths[0] }),
      cell([cellParagraph("日期：      年    月    日", { size: P.SIZE.wuhao, align: D.AlignmentType.LEFT })], { width: widths[1] })
    ], { height: 700 }));
    rows.push(row([
      cell([
        cellParagraph("教研室意见：", { size: P.SIZE.wuhao, bold: true }),
        emptyParagraph(P.SIZE.wuhao, P.LINE.exact18),
        emptyParagraph(P.SIZE.wuhao, P.LINE.exact18),
        cellParagraph("年    月    日", { size: P.SIZE.wuhao, align: D.AlignmentType.RIGHT })
      ], { columnSpan: 2, width: P.CONTENT_WIDTH })
    ], { height: 1400 }));
    rows.push(row([
      cell([cellParagraph("学生（签字）：                    接受任务时间：      年    月    日", { size: P.SIZE.wuhao })], {
        columnSpan: 2,
        width: P.CONTENT_WIDTH
      })
    ], { height: 700 }));
    return [
      pageBreak(),
      textParagraph("攀枝花学院本科学生课程设计任务书", P.FONT.hei, P.SIZE.sanhao, {
        bold: true,
        align: D.AlignmentType.CENTER,
        spacing: { before: 0, after: 240, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT }
      }),
      makeTable(rows, widths, tableBorders(4))
    ];
  }

  function gradeTable(meta) {
    var D = global.docx;
    var widths = [1200, 600, 2400, 700, 700, P.CONTENT_WIDTH - 1200 - 600 - 2400 - 700 - 700];
    var rows = [];
    rows.push(row([
      cell([cellParagraph("题目名称", { bold: true, size: P.SIZE.wuhao, align: D.AlignmentType.CENTER })], { width: widths[0] }),
      cell([cellParagraph(meta.title, { size: P.SIZE.wuhao })], { columnSpan: 5, width: P.CONTENT_WIDTH - widths[0] })
    ], { height: 500 }));
    rows.push(row([
      cellParagraphCell("类别", widths[0], true),
      cellParagraphCell("序号", widths[1], true),
      cellParagraphCell("评分项目", widths[2], true),
      cellParagraphCell("分值", widths[3], true),
      cellParagraphCell("得分", widths[4], true),
      cellParagraphCell("评价内涵", widths[5], true)
    ], { tableHeader: true, height: 600 }));
    var groups = [
      {
        name: "工作表现 20%",
        items: [
          ["01", "学习态度", "6", "遵守各项纪律，工作刻苦努力，具有良好的科学工作态度。"],
          ["02", "科学实践、调研", "7", "通过实验、试验、查阅文献、深入生产实践等渠道获取与课程设计有关的材料。"],
          ["03", "课题工作量", "7", "按期圆满完成规定的任务，工作量饱满。"]
        ]
      },
      {
        name: "能力水平 35%",
        items: [
          ["04", "综合运用知识的能力", "10", "能运用所学知识和技能去发现与解决实际问题，能正确处理实验数据，能对课题进行理论分析，得出有价值的结论。"],
          ["05", "应用文献的能力", "5", "能独立查阅相关文献和从事其他调研；能提出并较好地论述课题的实施方案；有收集、加工各种信息及获取新知识的能力。"],
          ["06", "设计（实验）能力，方案的设计能力", "5", "能正确设计实验方案，独立进行装置安装、调试、操作等实验工作，数据正确、可靠；研究思路清晰、完整。"],
          ["07", "计算及计算机应用能力", "5", "具有较强的数据运算与处理能力；能运用计算机进行资料搜集、加工、处理和辅助设计等。"],
          ["08", "对计算或实验结果的分析能力（综合分析能力、技术经济分析能力）", "10", "具有较强的数据收集、分析、处理、综合的能力。"]
        ]
      },
      {
        name: "成果质量 45%",
        items: [
          ["09", "插图（或图纸）质量、篇幅、设计（论文）规范化程度", "5", "符合本专业相关规范或规定要求；规范化符合本文件第五条要求。"],
          ["10", "设计说明书（论文）质量", "30", "综述简练完整，有见解；立论正确，论述充分，结论严谨合理；实验正确，分析处理科学。"],
          ["11", "创新", "10", "对前人工作有改进或突破，或有独特见解。"]
        ]
      }
    ];
    groups.forEach(function (group) {
      group.items.forEach(function (item, index) {
        var cells = [];
        if (index === 0) {
          cells.push(cell([cellParagraph(group.name, { size: P.SIZE.wuhao, bold: true, align: D.AlignmentType.CENTER, line: P.LINE.exact18 })], {
            width: widths[0],
            rowSpan: group.items.length
          }));
        }
        cells.push(cellParagraphCell(item[0], widths[1], false, D.AlignmentType.CENTER));
        cells.push(cellParagraphCell(item[1], widths[2], false, D.AlignmentType.LEFT));
        cells.push(cellParagraphCell(item[2], widths[3], false, D.AlignmentType.CENTER));
        cells.push(cellParagraphCell("", widths[4], false, D.AlignmentType.CENTER));
        cells.push(cellParagraphCell(item[3], widths[5], false, D.AlignmentType.LEFT));
        rows.push(row(cells));
      });
    });
    rows.push(row([
      cell([cellParagraph("成绩", { size: P.SIZE.wuhao, bold: true, align: D.AlignmentType.CENTER })], { columnSpan: 2, width: widths[0] + widths[1] }),
      cell([cellParagraph(" ", { size: P.SIZE.wuhao })], { columnSpan: 4, width: P.CONTENT_WIDTH - widths[0] - widths[1] })
    ], { height: 600 }));
    rows.push(row([
      cell([cellParagraph("指导教师评语", { size: P.SIZE.wuhao, bold: true })], { width: widths[0] + widths[1], columnSpan: 2 }),
      cell([cellParagraph(" ", { size: P.SIZE.wuhao })], { width: P.CONTENT_WIDTH - widths[0] - widths[1], columnSpan: 4 })
    ], { height: 1800 }));
    rows.push(row([
      cell([cellParagraph("指导教师签名：                                年    月    日", { size: P.SIZE.wuhao, align: D.AlignmentType.RIGHT })], {
        columnSpan: 6,
        width: P.CONTENT_WIDTH
      })
    ], { height: 700 }));
    return makeTable(rows, widths, tableBorders(4));
  }

  function cellParagraphCell(text, width, bold, align) {
    return cell([cellParagraph(text, { size: P.SIZE.wuhao, bold: !!bold, align: align || global.docx.AlignmentType.CENTER, line: P.LINE.exact18 })], { width: width });
  }

  function gradeForm(meta) {
    var D = global.docx;
    return [
      pageBreak(),
      textParagraph("课程设计（论文）指导教师成绩评定表", P.FONT.hei, P.SIZE.sanhao, {
        bold: true,
        align: D.AlignmentType.CENTER,
        spacing: { before: 0, after: 240, line: P.LINE.exact20, lineRule: D.LineRuleType.EXACT }
      }),
      gradeTable(meta)
    ];
  }

  function base64Bytes(base64) {
    if (typeof atob === "function") {
      var binary = atob(base64);
      var bytes = new Uint8Array(binary.length);
      for (var i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
      return bytes;
    }
    if (typeof Buffer !== "undefined") return new Uint8Array(Buffer.from(base64, "base64"));
    throw new Error("无法解码校徽图片。");
  }

  function logoRun() {
    var source = global.MDWThesisLogo && global.MDWThesisLogo.base64;
    if (!source) return null;
    try {
      return new global.docx.ImageRun({
        data: base64Bytes(source),
        transformation: { width: 181, height: 181 },
        altText: { title: "攀枝花学院校徽", description: "攀枝花学院校徽", name: "pzhu-logo" }
      });
    } catch (error) {
      return null;
    }
  }

  function thesisCover(meta) {
    var D = global.docx;
    var children = [];
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    var logo = logoRun();
    if (logo) {
      children.push(paragraph([logo], {
        align: D.AlignmentType.CENTER,
        spacing: { before: 0, after: 240, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
      }));
    }
    children.push(textParagraph("本科毕业论文（设计）", P.FONT.hei, 48, {
      bold: true,
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 240, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    children.push(textParagraph(meta.title || "论文题目", P.FONT.hei, 36, {
      bold: true,
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 600, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    var widths = [2200, P.CONTENT_WIDTH - 2200];
    var fields = [
      ["姓    名", meta.student],
      ["学    号", meta.student_id],
      ["学    院", meta.college],
      ["班    级", meta.class],
      ["指导教师", meta.advisor],
      ["助理指导教师", meta.assistant_advisor]
    ];
    var rows = fields.map(function (field) {
      return row([
        cell([cellParagraph(field[0], { font: P.FONT.hei, size: P.SIZE.xiaosan, line: P.LINE.exact36 })], { width: widths[0] }),
        cell([cellParagraph(field[1] || " ", { font: P.FONT.hei, size: P.SIZE.sanhao, line: P.LINE.exact36 })], {
          width: widths[1],
          borders: bottomBorder()
        })
      ], { height: P.LINE.exact36 });
    });
    children.push(makeTable(rows, widths, noBorders()));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(emptyParagraph(P.SIZE.xiaosi, P.LINE.exact36));
    children.push(textParagraph("攀枝花学院", P.FONT.hei, P.SIZE.xiaosan, {
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 120, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    children.push(textParagraph(P.chineseYearMonth(meta.date) || "二〇二六年六月", P.FONT.hei, 32, {
      align: D.AlignmentType.CENTER,
      spacing: { before: 0, after: 0, line: P.LINE.exact36, lineRule: D.LineRuleType.EXACT }
    }));
    return children;
  }

  function declarationTitle(text) {
    return textParagraph(text, P.FONT.xiaobiaosong, 36, {
      align: global.docx.AlignmentType.CENTER,
      spacing: { before: 0, after: 360, line: 700, lineRule: global.docx.LineRuleType.EXACT }
    });
  }

  function declarationBody(text) {
    return paragraph([new global.docx.TextRun({
      text: text,
      font: P.FONT.fangsong,
      size: 32
    })], {
      align: global.docx.AlignmentType.BOTH,
      indent: { firstLine: 640 },
      spacing: { before: 0, after: 0, line: P.LINE.exact28, lineRule: global.docx.LineRuleType.EXACT }
    });
  }

  function signatureLine(text) {
    return paragraph([new global.docx.TextRun({
      text: text,
      font: P.FONT.fangsong,
      size: 32
    })], {
      spacing: { before: 480, after: 0, line: P.LINE.exact28, lineRule: global.docx.LineRuleType.EXACT }
    });
  }

  function thesisDeclarations(meta) {
    var title = meta.title || "论文题目";
    return [
      pageBreak(),
      declarationTitle("攀枝花学院毕业论文（设计）学位论文原创性声明"),
      emptyParagraph(P.SIZE.sanhao, P.LINE.exact28),
      declarationBody("本人声明所呈交的学位论文《" + title + "》，是本人在导师的指导下，独立进行研究取得的成果。除文中已经注明引用的内容外，本论文不含任何其他个人或集体已经发表或撰写过的作品成果。对本文的研究做出贡献的个人和集体，均已在文中以明确方式标明。本人完全意识到本声明的法律后果，并承诺因本声明而产生的法律结果由本人承担。"),
      signatureLine("论文作者签名：             日期：     年    月    日"),
      pageBreak(),
      declarationTitle("攀枝花学院毕业论文（设计）学位论文使用授权声明"),
      emptyParagraph(P.SIZE.sanhao, P.LINE.exact28),
      declarationBody("攀枝花学院有权保留本人所送交的学位论文复印件和电子文档，可以采用影印、缩印或其他复制手段保存论文。本人电子文档的内容和纸质论文的内容相一致。除在保密期内的保密论文外，允许论文被查阅和借阅，可以公布（包括刊登）论文的全部或部分内容。论文的公布（包括刊登）授权攀枝花学院办理。"),
      signatureLine("论文作者签名：             导师签名："),
      signatureLine("日期：     年    月    日   日期：     年    月    日")
    ];
  }

  function build(meta, profile) {
    if (profile.coverKind === "thesis") {
      return thesisCover(meta).concat(thesisDeclarations(meta));
    }
    return courseCover(meta).concat(taskbook(meta)).concat(gradeForm(meta));
  }

  global.MDWThesisCovers = {
    build: build,
    courseCover: courseCover,
    taskbook: taskbook,
    gradeForm: gradeForm,
    thesisCover: thesisCover,
    thesisDeclarations: thesisDeclarations
  };
})(typeof window !== "undefined" ? window : globalThis);
