/* 生成后自检：解包 docx，核对分节、页码、页眉页脚、样式、表格与图片 XML */
(function (global) {
  "use strict";

  var P = global.MDWThesisProfiles;

  function decodeXml(value) {
    return String(value == null ? "" : value)
      .replace(/&lt;/g, "<")
      .replace(/&gt;/g, ">")
      .replace(/&quot;/g, "\"")
      .replace(/&apos;/g, "'")
      .replace(/&#x([0-9a-f]+);/gi, function (all, hex) {
        var code = parseInt(hex, 16);
        return isFinite(code) ? String.fromCodePoint(code) : all;
      })
      .replace(/&#(\d+);/g, function (all, dec) {
        var code = parseInt(dec, 10);
        return isFinite(code) ? String.fromCodePoint(code) : all;
      })
      .replace(/&amp;/g, "&");
  }

  function textOf(xml) {
    return decodeXml(String(xml || "")
      .replace(/<w:instrText\b[^>]*>[\s\S]*?<\/w:instrText>/g, "")
      .replace(/<w:delText\b[^>]*>[\s\S]*?<\/w:delText>/g, "")
      .replace(/<[^>]+>/g, ""));
  }

  function instructionsOf(xml) {
    var list = [];
    String(xml || "").replace(/<w:instrText\b[^>]*>([\s\S]*?)<\/w:instrText>/g, function (all, body) {
      list.push(decodeXml(body));
      return all;
    });
    String(xml || "").replace(/<w:fldSimple\b[^>]*\bw:instr="([^"]*)"[^>]*>/g, function (all, body) {
      list.push(decodeXml(body));
      return all;
    });
    return list;
  }

  function hasInstruction(xml, needle) {
    return instructionsOf(xml).some(function (instruction) {
      return instruction.indexOf(needle) >= 0;
    });
  }

  function tags(xml, name) {
    return String(xml || "").match(new RegExp("<" + name + "\\b[^>]*>", "g")) || [];
  }

  function tagValue(tag, attribute) {
    var match = String(tag || "").match(new RegExp(attribute + "=\"([^\"]*)\""));
    return match ? match[1] : "";
  }

  function styleBlock(stylesXml, id) {
    var match = String(stylesXml || "").match(new RegExp("<w:style\\b[^>]*w:styleId=\"" + id + "\"[\\s\\S]*?</w:style>"));
    return match ? match[0] : "";
  }

  function listParts(zip, pattern) {
    var names = Object.keys(zip.files || {}).filter(function (name) {
      return pattern.test(name) && !zip.files[name].dir;
    });
    return Promise.all(names.map(function (name) {
      return zip.file(name).async("string").then(function (content) {
        return { name: name, xml: content };
      });
    }));
  }

  function check(result, name, ok, detail) {
    result.checks.push({ name: name, ok: !!ok, detail: detail == null ? "" : String(detail) });
    if (!ok) result.errors.push(name + (detail ? "：" + detail : ""));
  }

  function warn(result, name, condition, detail) {
    result.checks.push({ name: name, ok: !!condition, detail: detail == null ? "" : String(detail) });
    if (!condition) result.warnings.push(name + (detail ? "：" + detail : ""));
  }

  function audit(blob, model) {
    var result = { errors: [], warnings: [], checks: [], stats: model && model.stats ? model.stats : {} };
    var zip;
    var source = blob && typeof blob.arrayBuffer === "function" ? blob.arrayBuffer() : Promise.resolve(blob);
    return source.then(function (data) {
      return global.JSZip.loadAsync(data);
    }).then(function (loaded) {
      zip = loaded;
      return Promise.all([
        zip.file("word/document.xml") ? zip.file("word/document.xml").async("string") : "",
        zip.file("word/styles.xml") ? zip.file("word/styles.xml").async("string") : "",
        zip.file("word/settings.xml") ? zip.file("word/settings.xml").async("string") : "",
        zip.file("word/_rels/document.xml.rels") ? zip.file("word/_rels/document.xml.rels").async("string") : "",
        zip.file("word/numbering.xml") ? zip.file("word/numbering.xml").async("string") : "",
        listParts(zip, /^word\/header\d*\.xml$/),
        listParts(zip, /^word\/footer\d*\.xml$/)
      ]);
    }).then(function (values) {
      var documentXml = values[0];
      var stylesXml = values[1];
      var settingsXml = values[2];
      var relsXml = values[3];
      var numberingXml = values[4];
      var headers = values[5];
      var footers = values[6];

      check(result, "document.xml 存在", !!documentXml);
      if (!documentXml) return result;

      var sections = documentXml.match(/<w:sectPr\b[\s\S]*?<\/w:sectPr>/g) || [];
      check(result, "使用 3 个 Word 分节", sections.length === 3, "实际 " + sections.length);

      var sizes = sections.map(function (section) { return tags(section, "w:pgSz")[0] || ""; });
      check(result, "A4 纸张 11906×16838", sizes.length === 3 && sizes.every(function (tag) {
        return tagValue(tag, "w:w") === String(P.PAGE.width) && tagValue(tag, "w:h") === String(P.PAGE.height);
      }), sizes.join(" | "));

      var margins = sections.map(function (section) { return tags(section, "w:pgMar")[0] || ""; });
      check(result, "页边距 3/2.5/3/3 cm 与页眉页脚距", margins.length === 3 && margins.every(function (tag) {
        return tagValue(tag, "w:top") === String(P.PAGE.margin.top) &&
          tagValue(tag, "w:bottom") === String(P.PAGE.margin.bottom) &&
          tagValue(tag, "w:left") === String(P.PAGE.margin.left) &&
          tagValue(tag, "w:right") === String(P.PAGE.margin.right) &&
          tagValue(tag, "w:header") === String(P.PAGE.margin.header) &&
          tagValue(tag, "w:footer") === String(P.PAGE.margin.footer);
      }), margins.join(" | "));

      var pageNumberTags = sections.map(function (section) { return tags(section, "w:pgNumType")[0] || ""; });
      check(result, "封面节不显示页码", sections.length === 3 && (!pageNumberTags[0] || (!tagValue(pageNumberTags[0], "w:fmt") && !tagValue(pageNumberTags[0], "w:start"))), pageNumberTags[0]);
      check(result, "前置节大写罗马数字从 I", pageNumberTags[1] && tagValue(pageNumberTags[1], "w:fmt") === "upperRoman" && tagValue(pageNumberTags[1], "w:start") === "1", pageNumberTags[1]);
      check(result, "正文节阿拉伯数字从 1", pageNumberTags[2] && tagValue(pageNumberTags[2], "w:fmt") === "decimal" && tagValue(pageNumberTags[2], "w:start") === "1", pageNumberTags[2]);

      check(result, "每节都有独立页眉与页脚", sections.length === 3 && sections.every(function (section) {
        return tags(section, "w:headerReference").length > 0 && tags(section, "w:footerReference").length > 0;
      }));

      var headerWithStyleRef = headers.filter(function (item) { return hasInstruction(item.xml, "STYLEREF"); });
      var headerWithBorder = headers.filter(function (item) { return /<w:pBdr>[\s\S]*?<w:bottom\b/.test(item.xml); });
      var emptyHeaders = headers.filter(function (item) { return !/<w:pBdr>/.test(item.xml); });
      check(result, "正文页眉包含 STYLEREF 章名", headerWithStyleRef.length === 1, headerWithStyleRef.length);
      check(result, "前置与正文页眉有下边框", headerWithBorder.length === 2, headerWithBorder.length);
      check(result, "封面页眉为空", emptyHeaders.length >= 1 && emptyHeaders.every(function (item) {
        return !hasInstruction(item.xml, "PAGE") && !hasInstruction(item.xml, "STYLEREF");
      }), emptyHeaders.length);
      check(result, "页眉套用五号宋体样式", headers.length > 0 && headers.every(function (item) {
        return item.xml.indexOf("MDWHeader") >= 0 && tags(item.xml, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "21"; });
      }));

      var pageFooters = footers.filter(function (item) { return hasInstruction(item.xml, "PAGE"); });
      var emptyFooters = footers.filter(function (item) { return !hasInstruction(item.xml, "PAGE"); });
      check(result, "前置与正文页脚有 PAGE 域", pageFooters.length === 2, pageFooters.length);
      check(result, "封面页脚为空", emptyFooters.length >= 1, emptyFooters.length);
      check(result, "页脚套用五号宋体样式", footers.length > 0 && footers.every(function (item) {
        return item.xml.indexOf("MDWFooter") >= 0;
      }) && tags(styleBlock(stylesXml, "MDWFooter"), "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "21"; }));

      var instructions = instructionsOf(documentXml);
      var toc = instructions.filter(function (instruction) { return /^TOC\b/.test(instruction.trim()); });
      check(result, "目录使用 TOC 域", toc.length === 1 && toc[0].indexOf("\\o \"1-3\"") >= 0 && toc[0].indexOf("\\h") >= 0, toc.join(" | "));
      check(result, "打开时更新域", /<w:updateFields\s*\/>/.test(settingsXml) || /<w:updateFields\b/.test(settingsXml));
      [["TOC1", "1"], ["TOC2", "2"], ["TOC3", "3"]].forEach(function (entry) {
        var block = styleBlock(stylesXml, entry[0]);
        check(result, "目录样式 " + entry[0], !!block && block.indexOf("w:leader=\"dot\"") >= 0 && block.indexOf("w:sz w:val=\"24\"") >= 0, block ? "存在" : "缺失");
      });

      var docDefaults = (stylesXml.match(/<w:docDefaults>[\s\S]*?<\/w:docDefaults>/g) || []).join("");
      check(result, "正文默认宋体小四", docDefaults.indexOf("w:eastAsia=\"宋体\"") >= 0 && tags(docDefaults, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "24"; }));
      check(result, "正文默认固定 20 磅行距", tags(docDefaults, "w:spacing").some(function (tag) {
        return tagValue(tag, "w:line") === "400" && tagValue(tag, "w:lineRule") === "exact";
      }));
      check(result, "正文段落含首行缩进 2 字符与两端对齐", tags(documentXml, "w:ind").some(function (tag) { return tagValue(tag, "w:firstLine") === "480"; }) &&
        tags(documentXml, "w:jc").some(function (tag) { return tagValue(tag, "w:val") === "both"; }));
      check(result, "正文使用固定 20 磅行距", tags(documentXml, "w:spacing").some(function (tag) {
        return tagValue(tag, "w:line") === "400" && tagValue(tag, "w:lineRule") === "exact";
      }));

      [["Heading1", "32"], ["Heading2", "30"], ["Heading3", "28"]].forEach(function (entry) {
        var block = styleBlock(stylesXml, entry[0]);
        check(result, entry[0] + " 为 " + (Number(entry[1]) / 2) + " 磅黑体", !!block &&
          tags(block, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === entry[1]; }) &&
          block.indexOf("w:eastAsia=\"黑体\"") >= 0, block ? "存在" : "缺失");
      });

      var text = textOf(documentXml);
      var meta = model.meta || {};
      var coverFields = model.profile && model.profile.coverKind === "thesis"
        ? ["title", "student", "student_id", "college", "class", "advisor", "assistant_advisor"]
        : ["title", "student", "student_id", "college", "major", "class", "advisor", "advisor_title"];
      coverFields.forEach(function (field) {
        if (!meta[field]) return;
        warn(result, "封面字段已填充：" + field, text.indexOf(meta[field]) >= 0, meta[field]);
      });

      (model.figures || []).forEach(function (figure) {
        warn(result, "图题存在：" + figure.label, text.indexOf(figure.label + " " + figure.caption) >= 0, figure.caption);
      });
      (model.tables || []).forEach(function (table) {
        warn(result, "表题存在：" + table.label, text.indexOf(table.label + " " + table.caption) >= 0, table.caption);
      });
      (model.equations || []).forEach(function (equation) {
        warn(result, "公式编号存在：" + equation.label, text.indexOf(equation.label) >= 0, equation.label);
      });

      var tableBlocks = documentXml.match(/<w:tbl>[\s\S]*?<\/w:tbl>/g) || [];
      var contentTableBlocks = tableBlocks.filter(function (block) {
        return block.indexOf("<w:tblBorders>") >= 0 && /<w:top[^>]*w:val="single"/.test(block) && /<w:insideH[^>]*w:val="none"/.test(block);
      });
      if (model.tables && model.tables.length) {
        check(result, "正文表格为三线表", contentTableBlocks.length >= model.tables.length, "三线表 " + contentTableBlocks.length + " / 表 " + model.tables.length);
        check(result, "表头跨页重复", tableBlocks.some(function (block) { return block.indexOf("<w:tblHeader/>") >= 0; }));
      } else {
        warn(result, "未包含正文表格", tableBlocks.length > 0, "表格 " + tableBlocks.length);
      }

      var media = Object.keys(zip.files).filter(function (name) { return /^word\/media\//.test(name) && !zip.files[name].dir; });
      var embeddedFigures = (model.figures || []).filter(function (figure) {
        var registry = model.images;
        return registry && typeof registry.get === "function" && !!registry.get(figure.src);
      }).length;
      if (embeddedFigures) {
        check(result, "图片已写入 docx", media.length >= embeddedFigures && media.every(function (name) { return /\.png$/i.test(name); }), media.join(","));
        check(result, "图片尺寸有效", tags(documentXml, "wp:extent").some(function (tag) {
          return Number(tagValue(tag, "cx")) > 0 && Number(tagValue(tag, "cy")) > 0;
        }));
        check(result, "图片关系已登记", relsXml.indexOf("relationships/image") >= 0);
      }

      if (model.citations && Object.keys(model.citations).length) {
        check(result, "引用上标使用小五字号", tags(documentXml, "w:vertAlign").some(function (tag) { return tagValue(tag, "w:val") === "superscript"; }) &&
          tags(documentXml, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "18"; }));
      }
      if (model.references && model.references.length) {
        var formatted = global.MDWThesisReferences.formatAll(model.references, []);
        warn(result, "参考文献编号存在", text.indexOf("[1]") >= 0 && formatted.every(function (entry) {
          return !entry.text || text.indexOf(entry.text.replace(/\s+/g, "")) >= 0 || text.replace(/\s+/g, "").indexOf(entry.text.replace(/\s+/g, "")) >= 0;
        }), "条目 " + formatted.length);
      }

      if (model.profile && model.profile.id === "thesis") {
        check(result, "毕业论文封面含校徽", media.some(function (name) { return /\.png$/i.test(name); }) && documentXml.indexOf("pzhu-logo") >= 0);
        check(result, "声明页标题 18 磅", tags(documentXml, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "36"; }));
        check(result, "声明页正文 16 磅仿宋", documentXml.indexOf("仿宋_GB2312") >= 0 &&
          tags(documentXml, "w:sz").some(function (tag) { return tagValue(tag, "w:val") === "32"; }));
        check(result, "声明页 28 磅固定行距", tags(documentXml, "w:spacing").some(function (tag) {
          return tagValue(tag, "w:line") === "560" && tagValue(tag, "w:lineRule") === "exact";
        }));
      } else {
        check(result, "课程设计封面/任务书/成绩表合并单元格", documentXml.indexOf("<w:gridSpan") >= 0 && documentXml.indexOf("<w:vMerge") >= 0);
        check(result, "成绩评定表允许跨页并重复表头", tableBlocks.some(function (block) { return block.indexOf("<w:tblHeader/>") >= 0 && block.indexOf("<w:cantSplit w:val=\"false\"/>") >= 0; }));
      }

      if (model.numberingConfigs && model.numberingConfigs.length) {
        check(result, "列表编号定义存在", numberingXml.indexOf("<w:abstractNum") >= 0 && tags(documentXml, "w:numPr").length > 0);
      }

      if (model.warnings && model.warnings.length) {
        Array.prototype.push.apply(result.warnings, model.warnings);
      }
      if (model.profile && model.wordCount < model.profile.minWords) {
        result.warnings.push("正文约 " + model.wordCount + " 字，低于规范建议的 " + model.profile.minWords + " 字。");
      }
      return result;
    });
  }

  global.MDWThesisAudit = {
    audit: audit,
    instructions: instructionsOf,
    text: textOf
  };
})(typeof window !== "undefined" ? window : globalThis);
