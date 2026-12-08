/* Markdown 模型：前置部分、标题编号、图表公式编号、交叉引用与文献顺序 */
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

  function mathPlaceholderPrefix() {
    return "@@MDW-MATH-" + (global.MDWMath && global.MDWMath.nonce || "") + "-";
  }

  function plainTextTokens(tokens, mathItems) {
    return (tokens || []).map(function (token) {
      if (token.type === "html") return "";
      if (token.type === "codespan") return decodeEntities(token.text || "");
      if (token.type === "br") return " ";
      if (token.type === "image") return decodeEntities(token.text || token.alt || "");
      if (token.type === "text" || token.type === "escape") {
        var value = decodeEntities(token.text || "");
        return String(value).replace(new RegExp(mathPlaceholderPrefix() + "[DI]-(\\d+)@@", "g"), function (all, index) {
          var item = mathItems && mathItems[Number(index)];
          try { return item ? global.MDWMath.plainText(item.tex) : all; } catch (error) { return all; }
        });
      }
      if (token.tokens && token.tokens.length) return plainTextTokens(token.tokens, mathItems);
      return decodeEntities(token.text || "");
    }).join("").replace(/\s+/g, " ").trim();
  }

  function paragraphRaw(token) {
    if (!token) return "";
    return String(token.text != null ? token.text : "").trim();
  }

  function markerMatch(text, prefix) {
    var match = String(text || "").trim().match(new RegExp("^" + prefix + "(\\d+)@@$"));
    return match ? Number(match[1]) : -1;
  }

  function displayMatch(text) {
    var match = String(text || "").trim().match(new RegExp("^" + mathPlaceholderPrefix() + "D-(\\d+)@@\\s*(?:@@MDW-EQID-([A-Za-z0-9_.:-]+)@@)?$"));
    return match ? { index: Number(match[1]), id: match[2] || "" } : null;
  }

  function parseAttributes(source) {
    var attrs = {};
    var text = String(source || "");
    var idMatch = text.match(/#((?:fig|tab|eq):[A-Za-z0-9_.:-]+)/);
    if (idMatch) attrs.id = idMatch[1].replace(/^(?:fig|tab|eq):/, "");
    text.replace(/([A-Za-z_-]+)\s*=\s*("[^"]*"|'[^']*'|[^\s}]+)/g, function (all, key, value) {
      attrs[key.toLowerCase()] = String(value).replace(/^["']|["']$/g, "");
      return all;
    });
    return attrs;
  }

  function findClose(value, start) {
    var index = value.indexOf("$$", start);
    return index;
  }

  function preprocess(markdown) {
    var lines = String(markdown == null ? "" : markdown).replace(/\r\n?/g, "\n").split("\n");
    var figures = [];
    var tableCaptions = [];
    var warnings = [];
    var output = [];
    var fence = null;
    var i = 0;
    while (i < lines.length) {
      var line = lines[i];
      var trimmed = line.trim();
      if (fence) {
        output.push(line);
        if (trimmed.indexOf(fence) === 0 && trimmed.replace(new RegExp("^" + fence + "+"), "").trim() === "") fence = null;
        i += 1;
        continue;
      }
      var fenceMatch = trimmed.match(/^(`{3,}|~{3,})/);
      if (fenceMatch) {
        fence = fenceMatch[1];
        output.push(line);
        i += 1;
        continue;
      }
      if (/^(?: {4}|\t)/.test(line)) {
        output.push(line);
        i += 1;
        continue;
      }
      if (/^\$\$/.test(trimmed)) {
        var block = [line];
        var occurrences = (trimmed.match(/\$\$/g) || []).length;
        var j = i;
        while (occurrences < 2 && j + 1 < lines.length) {
          j += 1;
          block.push(lines[j]);
          occurrences += ((lines[j].match(/\$\$/g) || []).length);
        }
        var joined = block.join("\n");
        joined = joined.replace(/\s*\{#eq:([A-Za-z0-9_.:-]+)[^}]*\}\s*$/, "@@MDW-EQID-$1@@");
        output.push(joined);
        i = j + 1;
        continue;
      }
      var figure = trimmed.match(/^!\[([^\]]*)\]\(([^)\s]+)(?:\s+(?:"[^"]*"|'[^']*'))?\)\s*(\{[^}]*\})?\s*$/);
      if (figure) {
        figures.push({ caption: figure[1] || "", src: figure[2] || "", attrs: parseAttributes(figure[3] || "") });
        output.push("@@MDW-FIG-" + (figures.length - 1) + "@@");
        i += 1;
        continue;
      }
      var tableCaption = trimmed.match(/^(?:表|Table)\s*[:：]\s*(.+)$/i);
      if (tableCaption) {
        var captionText = tableCaption[1].trim();
        var captionAttrs = "";
        var attrMatch = captionText.match(/\s*(\{[^}]*\})\s*$/);
        if (attrMatch && /[#=]/.test(attrMatch[1])) {
          captionAttrs = attrMatch[1];
          captionText = captionText.slice(0, attrMatch.index).trim();
        }
        tableCaptions.push({ caption: captionText, attrs: parseAttributes(captionAttrs) });
        output.push("@@MDW-TABCAP-" + (tableCaptions.length - 1) + "@@");
        i += 1;
        continue;
      }
      if (/^\\newpage\s*$/i.test(trimmed)) {
        output.push("@@MDW-PAGEBREAK@@");
        i += 1;
        continue;
      }
      output.push(line);
      i += 1;
    }
    return { text: output.join("\n"), figures: figures, tableCaptions: tableCaptions, warnings: warnings };
  }

  function isFrontHeading(token, mathItems) {
    if (!token || token.type !== "heading" || token.depth !== 1) return false;
    var text = plainTextTokens(token.tokens, mathItems).replace(/\s+/g, "").toUpperCase();
    return text === "摘要" || text === "ABSTRACT" || text === "目录" || text === "目次";
  }

  function sectionKind(token, mathItems) {
    var text = plainTextTokens(token.tokens, mathItems).replace(/\s+/g, "").toUpperCase();
    if (text === "摘要") return "abstract";
    if (text === "ABSTRACT") return "abstractEn";
    return "toc";
  }

  function splitKeywordLine(text) {
    var value = String(text || "").trim();
    var match = value.match(/^(关键词|关键字|Key\s*words?|Keywords?)\s*[:：]?\s*([\s\S]*)$/i);
    if (!match) return null;
    return match[2].split(/[,，;；、]/).map(function (item) { return item.trim(); }).filter(Boolean);
  }

  function extractFrontSections(tokens, mathItems) {
    var rest = tokens.slice();
    var sections = { abstract: null, abstractEn: null, toc: false };
    var consumed = 0;
    while (consumed < rest.length && rest[consumed].type === "space") consumed += 1;
    while (consumed < rest.length && isFrontHeading(rest[consumed], mathItems)) {
      var heading = rest[consumed];
      var kind = sectionKind(heading, mathItems);
      consumed += 1;
      var start = consumed;
      while (consumed < rest.length && !(rest[consumed].type === "heading" && rest[consumed].depth === 1)) consumed += 1;
      var body = rest.slice(start, consumed);
      if (kind === "toc") sections.toc = true;
      else {
        var paragraphs = [];
        var keywords = [];
        body.forEach(function (token) {
          if (token.type === "space" || token.type === "html") return;
          if (token.type === "paragraph" || token.type === "text") {
            var text = plainTextTokens(token.tokens || [token], mathItems);
            var found = splitKeywordLine(text);
            if (found) keywords = found;
            else if (text) paragraphs.push(text);
          } else if (token.type === "list") {
            (token.items || []).forEach(function (item) {
              var text = plainTextTokens(item.tokens || [], mathItems);
              if (text) paragraphs.push(text);
            });
          }
        });
        sections[kind] = { text: paragraphs.join("\n\n"), keywords: keywords };
      }
    }
    var remaining = rest.slice(consumed);
    while (remaining.length && remaining[0].type === "space") remaining.shift();
    return { sections: sections, tokens: remaining };
  }

  function explicitHeading(text) {
    var match = String(text || "").match(/^(\d+(?:\.\d+)*)[\s、．.]+([^\s].*)$/);
    if (!match) return null;
    return { parts: match[1].split(".").map(Number), rest: match[2].trim() };
  }

  function assignHeadings(tokens, meta, mathItems, warnings) {
    var counters = [0, 0, 0, 0];
    var mode = meta.numbering || "auto";
    var started = false;
    tokens.forEach(function (token) {
      if (token.type !== "heading") return;
      var plain = plainTextTokens(token.tokens, mathItems).replace(/\s+/g, " ").trim();
      if (!plain && token.text) plain = String(token.text).trim();
      var depth = Math.max(1, Math.min(4, token.depth || 1));
      var special = P.isSpecialHeading(plain);
      var explicit = explicitHeading(plain);
      var displayText = plain;
      var numberPrefix = "";
      var chapter = counters[0];
      if (special) {
        displayText = plain;
        chapter = counters[0];
      } else if (explicit) {
        counters[0] = explicit.parts[0] || 0;
        counters[1] = explicit.parts[1] || 0;
        counters[2] = explicit.parts[2] || 0;
        counters[3] = explicit.parts[3] || 0;
        displayText = explicit.parts.join(".") + " " + explicit.rest;
        chapter = counters[0];
        started = true;
      } else if (mode !== "none") {
        if (depth === 1) {
          counters[0] += 1;
          counters[1] = 0;
          counters[2] = 0;
          counters[3] = 0;
        } else {
          if (!started && counters[0] === 0) {
            warnings.push("正文未以一级标题开始，标题编号可能不符合规范。");
            counters[0] = 1;
          }
          counters[depth - 1] += 1;
          for (var level = depth; level < 4; level += 1) counters[level] = 0;
        }
        numberPrefix = counters.slice(0, depth).join(".") + " ";
        displayText = numberPrefix + plain;
        chapter = counters[0];
        started = true;
      } else {
        chapter = counters[0];
      }
      token.mdwHeading = {
        depth: depth,
        text: plain,
        displayText: displayText,
        numberPrefix: numberPrefix,
        special: special,
        chapter: chapter,
        outline: depth - 1
      };
    });
    return counters;
  }

  function formatNumber(chapter, seq) {
    return (chapter || 0) + "." + seq;
  }

  function nextMeaningful(tokens, index) {
    for (var i = index + 1; i < tokens.length; i += 1) {
      if (tokens[i].type !== "space") return tokens[i];
    }
    return null;
  }

  function assignNumbers(tokens, prep, mathItems, meta, warnings) {
    var figures = [];
    var tables = [];
    var equations = [];
    var currentChapter = 0;
    var seq = { fig: 0, tab: 0, eq: 0 };
    var eqIdByItem = {};
    tokens.forEach(function (token, tokenIndex) {
      if (token.type === "heading" && token.mdwHeading) {
        currentChapter = token.mdwHeading.chapter || 0;
        seq.fig = 0;
        seq.tab = 0;
        seq.eq = 0;
      }
      if (token.type === "paragraph" || token.type === "text") {
        var raw = paragraphRaw(token);
        var figIndex = markerMatch(raw, "@@MDW-FIG-");
        if (figIndex >= 0 && prep.figures[figIndex]) {
          var definition = prep.figures[figIndex];
          seq.fig += 1;
          var number = currentChapter ? formatNumber(currentChapter, seq.fig) : "1." + seq.fig;
          var figure = {
            caption: decodeEntities(definition.caption || ""),
            src: definition.src || "",
            id: definition.attrs.id || "",
            width: definition.attrs.width || "12cm",
            height: definition.attrs.height || "",
            chapter: currentChapter,
            number: number,
            label: "图" + number
          };
          token.mdwFigure = figure;
          figures.push(figure);
          if (!definition.src) warnings.push("图 " + number + " 缺少图片路径。");
          else if (/^https?:/i.test(definition.src)) warnings.push("图 " + number + " 使用远程图片；本工具只支持本地图片。");
          if (figure.id && figures.filter(function (item) { return item.id === figure.id; }).length > 1) {
            warnings.push("重复的图 id：" + figure.id + "。");
          }
        }
        var capIndex = markerMatch(raw, "@@MDW-TABCAP-");
        if (capIndex >= 0 && prep.tableCaptions[capIndex]) {
          var cap = prep.tableCaptions[capIndex];
          var target = nextMeaningful(tokens, tokenIndex);
          if (target && target.type === "table") {
            seq.tab += 1;
            var tabNumber = currentChapter ? formatNumber(currentChapter, seq.tab) : "1." + seq.tab;
            var table = {
              caption: decodeEntities(cap.caption || ""),
              id: cap.attrs.id || "",
              chapter: currentChapter,
              number: tabNumber,
              label: "表" + tabNumber
            };
            target.mdwTable = table;
            token.mdwTableCaptionOnly = true;
            tables.push(table);
            if (table.id && tables.filter(function (item) { return item.id === table.id; }).length > 1) {
              warnings.push("重复的表 id：" + table.id + "。");
            }
          } else {
            warnings.push("表题“" + cap.caption + "”后面没有表格，已忽略。");
            token.mdwTableCaptionOnly = true;
          }
        }
        var displayInfo = displayMatch(raw);
        if (displayInfo) {
          var item = mathItems[displayInfo.index];
          if (item) {
            var eqNumber = currentChapter ? formatNumber(currentChapter, seq.eq + 1) : "1." + (seq.eq + 1);
            seq.eq += 1;
            var equation = {
              id: displayInfo.id || "",
              chapter: currentChapter,
              number: eqNumber,
              label: "（" + eqNumber + "）",
              tex: item.tex
            };
            token.mdwEquation = equation;
            eqIdByItem[displayInfo.index] = equation;
            equations.push(equation);
            if (equation.id && equations.filter(function (entry) { return entry.id === equation.id; }).length > 1) {
              warnings.push("重复的公式 id：" + equation.id + "。");
            }
          }
        }
      }
    });
    return { figures: figures, tables: tables, equations: equations, eqIdByItem: eqIdByItem };
  }

  function stripEquationMarkers(tokens) {
    (tokens || []).forEach(function (token) {
      if (typeof token.text === "string" && token.text.indexOf("@@MDW-EQID-") >= 0) {
        token.text = token.text.replace(/@@MDW-EQID-[A-Za-z0-9_.:-]+@@/g, "").trim();
      }
      if (Array.isArray(token.tokens)) stripEquationMarkers(token.tokens);
      if (Array.isArray(token.items)) {
        token.items.forEach(function (item) { stripEquationMarkers(item.tokens || []); });
      }
      if (token.type === "table") {
        (token.header || []).forEach(function (cell) { stripEquationMarkers(cell.tokens || []); });
        (token.rows || []).forEach(function (row) { row.forEach(function (cell) { stripEquationMarkers(cell.tokens || []); }); });
      }
    });
  }

  function citationKeysFromText(text) {
    var keys = [];
    String(text || "").replace(/\[@([^\]]+)\]/g, function (all, group) {
      String(group).split(/[,;，；\s]+/).forEach(function (item) {
        var key = item.replace(/^@+/, "").trim();
        if (key) keys.push(key);
      });
      return all;
    });
    return keys;
  }

  function walkInlineText(tokens, callback) {
    (tokens || []).forEach(function (token) {
      if (!token) return;
      if (token.type === "code") return;
      if (token.type === "codespan") return;
      if (token.type === "text" || token.type === "escape") {
        callback(decodeEntities(token.text || ""));
        return;
      }
      if (token.type === "image") {
        callback(decodeEntities(token.text || ""));
        return;
      }
      if (token.tokens && token.tokens.length) walkInlineText(token.tokens, callback);
      if (token.type === "list") {
        (token.items || []).forEach(function (item) { walkInlineText(item.tokens || [], callback); });
      }
      if (token.type === "table") {
        (token.header || []).forEach(function (cell) { walkInlineText(cell.tokens || [], callback); });
        (token.rows || []).forEach(function (row) {
          row.forEach(function (cell) { walkInlineText(cell.tokens || [], callback); });
        });
      }
    });
  }

  function resolveCitations(tokens, meta, warnings) {
    var refs = meta.references || [];
    var byId = {};
    refs.forEach(function (ref) {
      if (byId[ref.id]) warnings.push("参考文献 id 重复：" + ref.id + "。");
      else byId[ref.id] = ref;
    });
    var order = [];
    var seen = {};
    var undefinedKeys = {};
    walkInlineText(tokens, function (text) {
      citationKeysFromText(text).forEach(function (key) {
        if (!byId[key]) {
          if (!undefinedKeys[key]) warnings.push("正文引用了未定义的文献：" + key + "。");
          undefinedKeys[key] = true;
          return;
        }
        if (!seen[key]) {
          seen[key] = true;
          order.push(key);
        }
      });
    });
    var ordered = order.slice();
    refs.forEach(function (ref) {
      if (!seen[ref.id]) ordered.push(ref.id);
    });
    var numbers = {};
    var list = [];
    ordered.forEach(function (key, index) {
      numbers[key] = index + 1;
      list.push({ key: key, index: index + 1, ref: byId[key] });
    });
    refs.forEach(function (ref) {
      if (!seen[ref.id]) warnings.push("参考文献未在正文引用：" + ref.id + "。");
    });
    return { numbers: numbers, list: list, byId: byId, undefinedKeys: Object.keys(undefinedKeys) };
  }

  function validateCrossRefs(tokens, numbered, warnings) {
    var ids = {};
    numbered.figures.forEach(function (item) { if (item.id) ids["fig:" + item.id] = item; });
    numbered.tables.forEach(function (item) { if (item.id) ids["tab:" + item.id] = item; });
    numbered.equations.forEach(function (item) { if (item.id) ids["eq:" + item.id] = item; });
    var unknown = {};
    walkInlineText(tokens, function (text) {
      String(text || "").replace(/@((?:fig|tab|eq):[A-Za-z0-9_.:-]+)/g, function (all, key) {
        if (!ids[key] && !unknown[key]) {
          warnings.push("交叉引用目标不存在：" + key + "。");
          unknown[key] = true;
        }
        return all;
      });
    });
    return ids;
  }

  function countWords(tokens) {
    var text = [];
    (tokens || []).forEach(function (token) {
      if (!token || token.type === "code") return;
      if (token.type === "heading" || token.type === "paragraph" || token.type === "text") {
        text.push(plainTextTokens(token.tokens || [token]));
      } else if (token.type === "list") {
        (token.items || []).forEach(function (item) { text.push(plainTextTokens(item.tokens || [])); });
      } else if (token.type === "table") {
        (token.header || []).forEach(function (cell) { text.push(plainTextTokens(cell.tokens || [])); });
        (token.rows || []).forEach(function (row) {
          row.forEach(function (cell) { text.push(plainTextTokens(cell.tokens || [])); });
        });
      }
    });
    var body = text.join(" ");
    var cjk = (body.match(/[\u3400-\u9fff]/g) || []).length;
    var latin = (body.match(/[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*/g) || []).length;
    return cjk + latin;
  }

  function hasManualReferences(tokens) {
    return (tokens || []).some(function (token) {
      return token.type === "heading" && token.mdwHeading && token.mdwHeading.special && token.mdwHeading.text.replace(/\s+/g, "") === "参考文献";
    });
  }

  function referenceInsertIndex(tokens) {
    for (var i = 0; i < tokens.length; i += 1) {
      var token = tokens[i];
      if (token.type === "heading" && token.mdwHeading && token.mdwHeading.special) {
        var text = token.mdwHeading.text.replace(/\s+/g, "");
        if (text === "致谢" || text.indexOf("附录") === 0) return i;
      }
    }
    return tokens.length;
  }

  function build(bodyMarkdown, meta, profile, options) {
    var warnings = (options && options.warnings ? options.warnings.slice() : []);
    var prepared = preprocess(bodyMarkdown);
    warnings = warnings.concat(prepared.warnings);
    var math = global.MDWMath.extract(prepared.text);
    var tokens = global.marked.lexer(math.text, { gfm: true });
    var front = extractFrontSections(tokens, math.items);
    tokens = front.tokens;
    assignHeadings(tokens, meta, math.items, warnings);
    var numbered = assignNumbers(tokens, prepared, math.items, meta, warnings);
    var citations = resolveCitations(tokens, meta, warnings);
    var crossRefs = validateCrossRefs(tokens, numbered, warnings);
    stripEquationMarkers(tokens);
    var manualReferences = hasManualReferences(tokens);
    var autoReferences = !!(meta.references && meta.references.length) && !manualReferences;
    if (manualReferences && meta.references && meta.references.length) {
      warnings.push("正文已有参考文献章节；front matter 中的 references 不会自动生成，请确认编号一致。");
    }
    var abstract = meta.abstract || (front.sections.abstract && front.sections.abstract.text) || "";
    var abstractEn = meta.abstract_en || (front.sections.abstractEn && front.sections.abstractEn.text) || "";
    var keywords = meta.keywords.length ? meta.keywords : (front.sections.abstract && front.sections.abstract.keywords || []);
    var keywordsEn = meta.keywords_en.length ? meta.keywords_en : (front.sections.abstractEn && front.sections.abstractEn.keywords || []);
    var references = citations.list.map(function (item) {
      return { key: item.key, index: item.index, ref: item.ref };
    });
    if (autoReferences && references.length) {
      var insertAt = referenceInsertIndex(tokens);
      tokens.splice(insertAt, 0, {
        type: "mdw-references",
        references: references,
        heading: { depth: 1, text: "参考文献", displayText: "参考文献", numberPrefix: "", special: true, chapter: 0, outline: 0 }
      });
    }
    var stats = {
      words: countWords(tokens),
      figures: numbered.figures.length,
      tables: numbered.tables.length,
      equations: numbered.equations.length,
      citations: citations.list.length,
      references: references.length,
      html: tokens.filter(function (token) { return token.type === "html"; }).length,
      sections: 3
    };
    return {
      meta: meta,
      profile: profile,
      tokens: tokens,
      mathItems: math.items,
      front: {
        abstract: abstract,
        abstractEn: abstractEn,
        keywords: keywords,
        keywordsEn: keywordsEn,
        hasTocHeading: front.sections.toc
      },
      figures: numbered.figures,
      tables: numbered.tables,
      equations: numbered.equations,
      crossRefs: crossRefs,
      citations: citations.numbers,
      references: references,
      autoReferences: autoReferences,
      warnings: warnings,
      stats: stats,
      wordCount: stats.words
    };
  }

  global.MDWThesisParser = {
    build: build,
    preprocess: preprocess,
    plainText: plainTextTokens,
    decodeEntities: decodeEntities,
    countWords: countWords,
    parseAttributes: parseAttributes
  };
})(typeof window !== "undefined" ? window : globalThis);
