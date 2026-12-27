/* PDF → Markdown：PDF.js 提取文字层，按字号与坐标重建标题、段落与列表 */
(function () {
  var TBX_PDF_CJK_RE = /[\u2e80-\u9fff\uf900-\ufaff\u3000-\u303f\uff00-\uffef]/;
  var TBX_PDF_BULLET_RE = /^([\u2022\u00b7\u25aa\u25ab\u25cf\u25cb\u25a0\u25a1\u25c6\u25c7\u2023\u2043\u2219\u30fb\u25e6\u25ce\u25d8\u25d9\u25fe\u25fd\u25fc\u25fb\u25ba\u25bb\u27a2\u27a3\u27a4])\s*(.*)$/;
  var tbxPdfDecoded = {};
  var tbxPdfOcrWorkerPromise = null;
  var tbxPdfOcrProgress = null;

  function tbxPdfIsCjk(ch) {
    return !!ch && TBX_PDF_CJK_RE.test(ch);
  }

  function tbxPdfCharCount(text) {
    return String(text || "").replace(/\s+/g, "").length;
  }

  function tbxPdfDecodeBase64(base64) {
    var binary = window.atob(base64);
    var bytes = new Uint8Array(binary.length);
    for (var i = 0; i < binary.length; i += 1) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  function tbxPdfCachedData(store, key) {
    var cacheKey = (store === window.TBX_PDF_CMAPS ? "cmap:" : "font:") + key;
    if (!tbxPdfDecoded[cacheKey]) {
      tbxPdfDecoded[cacheKey] = tbxPdfDecodeBase64(store[key]);
    }
    return tbxPdfDecoded[cacheKey];
  }

  function tbxPdfCMapFactory() {}

  tbxPdfCMapFactory.prototype.fetch = function (data) {
    var name = data && data.name;
    var store = window.TBX_PDF_CMAPS;
    if (!store || !name || !store[name]) {
      return Promise.reject(new Error("缺少 PDF CMap 数据：" + (name || "未知")));
    }
    return Promise.resolve({
      cMapData: tbxPdfCachedData(store, name),
      compressionType: window.pdfjsLib.CMapCompressionType.BINARY
    });
  };

  function tbxPdfFontFactory() {}

  tbxPdfFontFactory.prototype.fetch = function (data) {
    var filename = data && data.filename;
    var store = window.TBX_PDF_STANDARD_FONTS;
    if (!store || !filename || !store[filename]) {
      return Promise.reject(new Error("缺少 PDF 标准字体数据：" + (filename || "未知")));
    }
    return Promise.resolve(tbxPdfCachedData(store, filename));
  };

  function tbxPdfTextWidth(text, fontSize) {
    var chars = tbxPdfCharCount(text);
    if (!chars) return 0;
    var wide = TBX_PDF_CJK_RE.test(text) ? 1 : 0.55;
    return chars * fontSize * wide;
  }

  function tbxPdfItemPart(item) {
    var text = String(item && item.str != null ? item.str : "").replace(/\u00a0/g, " ");
    if (!text || !text.replace(/\s+/g, "")) return null;
    var transform = item.transform && item.transform.length >= 6 ? item.transform : [1, 0, 0, 1, 0, 0];
    var fontSize = Number(item.height) || Math.hypot(transform[2], transform[3]) || Math.abs(transform[3]) || 10;
    if (!(fontSize > 0)) fontSize = 10;
    var width = Number(item.width) || 0;
    if (!(width > 0)) width = tbxPdfTextWidth(text, fontSize);
    var x = Number(transform[4]) || 0;
    var y = Number(transform[5]) || 0;
    return { text: text, x: x, y: y, endX: x + width, width: width, fontSize: fontSize };
  }

  function tbxPdfSegment(parts) {
    var text = "";
    var previous = null;
    var weight = 0;
    var sizeSum = 0;
    var minX = Infinity;
    var maxEnd = -Infinity;
    parts.forEach(function (part) {
      var partText = part.text.replace(/\s+/g, " ");
      if (!partText.trim()) return;
      if (previous) {
        var gap = part.x - previous.endX;
        var reference = Math.max(part.fontSize, previous.fontSize) || 10;
        if (gap > 0) {
          var last = text.slice(-1);
          var first = partText.charAt(0);
          var threshold = tbxPdfIsCjk(last) && tbxPdfIsCjk(first) ? 0.9 : 0.15;
          if (gap >= reference * threshold && last !== " " && first !== " ") text += " ";
        }
      }
      text += partText;
      var chars = tbxPdfCharCount(partText);
      weight += chars;
      sizeSum += chars * part.fontSize;
      minX = Math.min(minX, part.x);
      maxEnd = Math.max(maxEnd, part.endX);
      previous = part;
    });
    return {
      text: text.replace(/\u00a0/g, " ").replace(/[ \t]+/g, " ").replace(/^[ \t]+|[ \t]+$/g, ""),
      x: minX === Infinity ? 0 : minX,
      endX: maxEnd === -Infinity ? 0 : maxEnd,
      fontSize: weight ? Math.round((sizeSum / weight) * 100) / 100 : 10
    };
  }

  function tbxPdfLineText(line) {
    var parts = line.parts.slice().sort(function (a, b) { return a.x - b.x; });
    var groups = [];
    var current = [];
    parts.forEach(function (part) {
      if (current.length) {
        var previous = current[current.length - 1];
        var reference = Math.max(part.fontSize, previous.fontSize) || 10;
        if (part.x - previous.endX > reference * 1.2) {
          groups.push(current);
          current = [];
        }
      }
      current.push(part);
    });
    if (current.length) groups.push(current);
    var boxes = groups.map(tbxPdfSegment).filter(function (box) { return !!box.text; });
    var minX = Infinity;
    var maxEnd = -Infinity;
    var weight = 0;
    var sizeSum = 0;
    boxes.forEach(function (box) {
      minX = Math.min(minX, box.x);
      maxEnd = Math.max(maxEnd, box.endX);
      var chars = tbxPdfCharCount(box.text);
      weight += chars;
      sizeSum += chars * box.fontSize;
    });
    return {
      text: boxes.map(function (box) { return box.text; }).join("  "),
      segments: boxes.map(function (box) { return box.text; }),
      segmentBoxes: boxes,
      multiColumn: boxes.length > 1,
      x: minX === Infinity ? 0 : minX,
      endX: maxEnd === -Infinity ? 0 : maxEnd,
      fontSize: weight ? Math.round((sizeSum / weight) * 100) / 100 : 10
    };
  }

  function tbxPdfBuildLines(items) {
    var parts = [];
    (items || []).forEach(function (item) {
      var part = tbxPdfItemPart(item);
      if (part) parts.push(part);
    });
    parts.sort(function (a, b) {
      if (Math.abs(a.y - b.y) > 0.01) return b.y - a.y;
      return a.x - b.x;
    });
    var lines = [];
    parts.forEach(function (part) {
      var matched = null;
      for (var i = lines.length - 1; i >= 0; i -= 1) {
        var candidate = lines[i];
        if (candidate.y - part.y > 6) break;
        var tolerance = Math.max(1.2, Math.min(4, 0.3 * Math.max(part.fontSize, candidate.fontSize)));
        if (Math.abs(candidate.y - part.y) <= tolerance) {
          matched = candidate;
          break;
        }
      }
      if (!matched) {
        matched = { y: part.y, parts: [], fontSize: part.fontSize };
        lines.push(matched);
      }
      matched.parts.push(part);
    });
    var result = [];
    lines.forEach(function (line) {
      var built = tbxPdfLineText(line);
      if (!built.text) return;
      built.y = line.y;
      result.push(built);
    });
    result.sort(function (a, b) { return b.y - a.y; });
    return result;
  }

  function tbxPdfBodySize(lines) {
    var counts = {};
    lines.forEach(function (line) {
      var key = (Math.round(line.fontSize * 2) / 2).toFixed(1);
      counts[key] = (counts[key] || 0) + Math.max(1, tbxPdfCharCount(line.text));
    });
    var bestKey = null;
    var best = -1;
    Object.keys(counts).forEach(function (key) {
      if (counts[key] > best) {
        best = counts[key];
        bestKey = key;
      }
    });
    return bestKey ? parseFloat(bestKey) : 10;
  }

  function tbxPdfBodyLeft(lines, bodySize) {
    var values = [];
    lines.forEach(function (line) {
      if (line.fontSize >= bodySize * 0.85 && line.fontSize <= bodySize * 1.12) values.push(line.x);
    });
    if (!values.length) return 0;
    values.sort(function (a, b) { return a - b; });
    return values[Math.floor((values.length - 1) * 0.1)];
  }

  function tbxPdfLineStep(lines, bodySize) {
    var gaps = [];
    for (var i = 1; i < lines.length; i += 1) {
      var previous = lines[i - 1];
      var current = lines[i];
      if (previous.fontSize < bodySize * 0.85 || previous.fontSize > bodySize * 1.12) continue;
      if (current.fontSize < bodySize * 0.85 || current.fontSize > bodySize * 1.12) continue;
      var gap = previous.y - current.y;
      if (gap < bodySize * 0.8 || gap > bodySize * 3.5) continue;
      gaps.push(gap);
    }
    if (!gaps.length) return bodySize * 1.4;
    gaps.sort(function (a, b) { return a - b; });
    var observed = gaps[Math.floor((gaps.length - 1) * 0.25)];
    var typical = Math.min(observed, bodySize * 1.85);
    return Math.max(typical, bodySize * 1.05);
  }

  function tbxPdfHeadingLevel(line, bodySize) {
    if (!(bodySize > 0) || line.ocr) return 0;
    var chars = tbxPdfCharCount(line.text);
    if (!chars || chars > 90) return 0;
    if (chars > 30 && /[。！？.!?;；]$/.test(line.text)) return 0;
    var ratio = line.fontSize / bodySize;
    if (ratio >= 1.65) return 1;
    if (ratio >= 1.28) return 2;
    if (ratio >= 1.1) return 3;
    return 0;
  }

  function tbxPdfListPrefix(text) {
    var bullet = text.match(TBX_PDF_BULLET_RE);
    if (bullet && bullet[2]) return "- " + bullet[2].trim();
    var dash = text.match(/^[-*–—]\s+(.+)$/);
    if (dash) return "- " + dash[1].trim();
    var letter = text.match(/^([A-Ea-e])[.．,，]\s*(.+)$/);
    if (letter) return "- " + letter[1] + ". " + letter[2].trim();
    var numbered = text.match(/^(\d{1,3})[.．](?!\d)\s*(.+)$/) || text.match(/^(\d{1,3})[、)）]\s*(.+)$/);
    if (numbered) return numbered[1] + ". " + numbered[2].trim();
    var parenthesized = text.match(/^[（(](\d{1,3})[)）]\s*(.+)$/);
    if (parenthesized) return parenthesized[1] + ". " + parenthesized[2].trim();
    return "";
  }

  function tbxPdfIndentedListFlags(lines, bodySize, bodyLeft) {
    var flags = lines.map(function () { return false; });
    var index = 0;
    while (index < lines.length) {
      var line = lines[index];
      var base = typeof line.bodyLeft === "number" ? line.bodyLeft : bodyLeft;
      var bodySized = line.fontSize >= bodySize * 0.85 && line.fontSize <= bodySize * 1.12;
      if (!bodySized || line.ocr || line.x - base < bodySize * 2.6) {
        index += 1;
        continue;
      }
      var run = [index];
      var next = index + 1;
      while (next < lines.length) {
        var candidate = lines[next];
        var candidateBody = candidate.fontSize >= bodySize * 0.85 && candidate.fontSize <= bodySize * 1.12;
        if (!candidateBody || candidate.ocr) break;
        if (Math.abs(candidate.x - line.x) > Math.max(2, bodySize * 0.6)) break;
        if (lines[next - 1].y - candidate.y > bodySize * 4.5) break;
        run.push(next);
        next += 1;
      }
      if (run.length >= 2) {
        run.forEach(function (item) { flags[item] = true; });
      }
      index = next;
    }
    return flags;
  }

  function tbxPdfParagraphBreak(line, previousLine, bodySize, typicalStep) {
    if (!previousLine) return true;
    if (line.ocrParagraphStart) return true;
    var gap = previousLine.y - line.y;
    if (gap > 0) {
      var threshold = Math.max(typicalStep * 1.22, typicalStep + bodySize * 0.15);
      if (gap > threshold || gap > bodySize * 2.4) return true;
    }
    if (line.x > previousLine.x + bodySize * 1.2) return true;
    return false;
  }

  function tbxPdfJoinLines(left, right) {
    var a = String(left || "").replace(/[ \t]+$/, "");
    var b = String(right || "").replace(/^[ \t]+/, "");
    if (!a) return b;
    if (!b) return a;
    var last = a.slice(-1);
    var first = b.charAt(0);
    if (last === "-" && /[a-z]/.test(first)) return a.slice(0, -1) + b;
    if (tbxPdfIsCjk(last) || tbxPdfIsCjk(first)) return a + b;
    if (/[/\[({]/.test(last) || /[)\]},.;:!?]/.test(first)) return a + b;
    return a + " " + b;
  }

  function tbxPdfLineFromBox(line, box) {
    return {
      text: box.text,
      segments: [box.text],
      segmentBoxes: [box],
      multiColumn: false,
      x: box.x,
      endX: box.endX,
      fontSize: box.fontSize,
      y: line.y
    };
  }

  function tbxPdfSplitTwoColumns(lines, bodySize) {
    if (lines.length < 4) return lines;
    var pairs = lines.filter(function (line) {
      return line.multiColumn && line.segmentBoxes && line.segmentBoxes.length === 2;
    });
    if (pairs.length < 3 || pairs.length < lines.length * 0.3) return lines;
    var charSum = 0;
    var cellCount = 0;
    var gutterMin = Infinity;
    var rightMin = Infinity;
    var rightMax = -Infinity;
    var mids = [];
    pairs.forEach(function (line) {
      var left = line.segmentBoxes[0];
      var right = line.segmentBoxes[1];
      gutterMin = Math.min(gutterMin, right.x - left.endX);
      rightMin = Math.min(rightMin, right.x);
      rightMax = Math.max(rightMax, right.x);
      mids.push((left.endX + right.x) / 2);
      charSum += tbxPdfCharCount(left.text) + tbxPdfCharCount(right.text);
      cellCount += 2;
    });
    if (!cellCount || charSum / cellCount < 16) return lines;
    if (gutterMin < bodySize * 1.5) return lines;
    if (rightMax - rightMin > bodySize * 2) return lines;
    mids.sort(function (a, b) { return a - b; });
    var mid = mids[Math.floor(mids.length / 2)];
    var topY = Math.max.apply(null, pairs.map(function (line) { return line.y; }));
    var bottomY = Math.min.apply(null, pairs.map(function (line) { return line.y; }));
    var margin = bodySize * 2;
    var before = [];
    var after = [];
    var leftLines = [];
    var rightLines = [];
    lines.forEach(function (line) {
      if (line.y > topY + margin || line.y < bottomY - margin) {
        if (line.y > topY) before.push(line);
        else after.push(line);
        return;
      }
      if (!line.segmentBoxes || !line.segmentBoxes.length) return;
      if (line.segmentBoxes.length === 1) {
        var box = line.segmentBoxes[0];
        if (box.x < mid && box.endX > mid) {
          before.push(line);
        } else if (box.x < mid) {
          leftLines.push(line);
        } else {
          rightLines.push(line);
        }
        return;
      }
      line.segmentBoxes.forEach(function (item) {
        var target = item.x < mid ? leftLines : rightLines;
        target.push(tbxPdfLineFromBox(line, item));
      });
    });
    function byYDesc(a, b) { return b.y - a.y; }
    function assignColumnBase(list) {
      if (!list.length) return;
      var xs = list.map(function (line) { return line.x; }).sort(function (a, b) { return a - b; });
      var base = xs[Math.floor((xs.length - 1) * 0.1)];
      list.forEach(function (line) { line.bodyLeft = base; });
    }
    leftLines.sort(byYDesc);
    rightLines.sort(byYDesc);
    assignColumnBase(leftLines);
    assignColumnBase(rightLines);
    before.sort(byYDesc);
    after.sort(byYDesc);
    return before.concat(leftLines, rightLines, after);
  }

  function tbxPdfIsTableRun(run) {
    if (run.length < 2) return false;
    var columns = run[0].segments.length;
    if (columns < 2) return false;
    var cells = 0;
    var longCells = 0;
    for (var i = 0; i < run.length; i += 1) {
      if (run[i].segments.length !== columns) return false;
      for (var j = 0; j < columns; j += 1) {
        var text = run[i].segments[j].trim();
        if (!text) return false;
        if (/[。！？!?；;]$/.test(text)) return false;
        cells += 1;
        if (text.length > 30) longCells += 1;
      }
    }
    return cells > 0 && longCells / cells <= 0.25;
  }

  function tbxPdfTableMarkdown(rows) {
    function cell(value) {
      return String(value || "").replace(/\|/g, "\\|").replace(/\s+/g, " ").trim();
    }
    var columns = rows[0].length;
    var lines = ["| " + rows[0].map(cell).join(" | ") + " |"];
    var separators = [];
    for (var i = 0; i < columns; i += 1) separators.push("---");
    lines.push("| " + separators.join(" | ") + " |");
    for (var r = 1; r < rows.length; r += 1) {
      lines.push("| " + rows[r].map(cell).join(" | ") + " |");
    }
    return lines.join("\n");
  }

  function tbxPdfOcrCodeLike(text) {
    if (!text || text.length > 90) return false;
    if (!/[=+\-*/^@()\[\]]/.test(text)) return false;
    var latin = (text.match(/[A-Za-z0-9]/g) || []).length;
    if (latin < 4) return false;
    var cjk = 0;
    for (var i = 0; i < text.length; i += 1) {
      if (tbxPdfIsCjk(text.charAt(i))) cjk += 1;
    }
    return cjk <= 3;
  }

  function tbxPdfBuildPageBlocks(lines, options, bodySize, bodyLeft) {
    var opts = options || {};
    var mergeLines = opts.mergeLines !== false;
    var detectHeadings = opts.detectHeadings !== false;
    var typicalStep = tbxPdfLineStep(lines, bodySize);
    var indentedList = mergeLines ? tbxPdfIndentedListFlags(lines, bodySize, bodyLeft) : [];
    var blocks = [];

    function lastBlock() {
      return blocks.length ? blocks[blocks.length - 1] : null;
    }

    for (var index = 0; index < lines.length; index += 1) {
      var line = lines[index];
      var text = line.text;
      if (!text) continue;
      var level = detectHeadings ? tbxPdfHeadingLevel(line, bodySize) : 0;
      if (level > 0) {
        blocks.push({ type: "heading", level: level, text: text });
        continue;
      }
      if (line.ocrTableCandidate && line.ocrCells && line.ocrCells.length >= 2) {
        var tableRun = [line];
        var tableNext = index + 1;
        while (tableNext < lines.length) {
          var tableCandidate = lines[tableNext];
          if (!tableCandidate.ocrTableCandidate || !tableCandidate.ocrCells
            || tableCandidate.ocrCells.length !== line.ocrCells.length) break;
          tableRun.push(tableCandidate);
          tableNext += 1;
        }
        if (tableRun.length >= 2) {
          blocks.push({ type: "table", rows: tableRun.map(function (item) { return item.ocrCells.slice(); }) });
          index = tableNext - 1;
          continue;
        }
      }
      if (line.multiColumn && line.segments && line.segments.length > 1) {
        var run = [line];
        var next = index + 1;
        while (next < lines.length) {
          var candidate = lines[next];
          if (!candidate.multiColumn || !candidate.segments || candidate.segments.length !== line.segments.length) break;
          if (detectHeadings && tbxPdfHeadingLevel(candidate, bodySize) > 0) break;
          if (tbxPdfListPrefix(candidate.text)) break;
          run.push(candidate);
          next += 1;
        }
        if (tbxPdfIsTableRun(run)) {
          blocks.push({ type: "table", rows: run.map(function (item) { return item.segments.slice(); }) });
        } else {
          blocks.push({ type: "lines", lines: run.map(function (item) { return item.text; }) });
        }
        index = next - 1;
        continue;
      }
      if (line.ocr && tbxPdfOcrCodeLike(text)) {
        var codeBlock = lastBlock();
        if (codeBlock && codeBlock.type === "code") codeBlock.lines.push(text);
        else blocks.push({ type: "code", lines: [text] });
        continue;
      }
      var listText = tbxPdfListPrefix(text);
      if (!listText && indentedList[index]) listText = "- " + text;
      if (listText) {
        var ordered = /^\d+\.\s/.test(listText);
        var listBlock = lastBlock();
        if (listBlock && listBlock.type === "list" && listBlock.ordered === ordered) listBlock.items.push(listText);
        else blocks.push({ type: "list", ordered: ordered, items: [listText] });
        continue;
      }
      var block = lastBlock();
      if (block && block.type === "paragraph" && !tbxPdfParagraphBreak(line, block.lastLine, bodySize, typicalStep)) {
        if (mergeLines) {
          block.text = tbxPdfJoinLines(block.text, text);
        } else {
          block.lines.push(text);
          block.text = block.lines.join("\\\n");
        }
        block.lastLine = line;
        continue;
      }
      blocks.push({ type: "paragraph", text: text, lines: [text], lastLine: line });
    }
    return blocks;
  }

  function tbxPdfBlockMarkdown(block) {
    if (block.type === "heading") {
      var marks = "";
      for (var i = 0; i < block.level; i += 1) marks += "#";
      return marks + " " + block.text;
    }
    if (block.type === "list") return block.items.join("\n");
    if (block.type === "code") return "```text\n" + block.lines.join("\n") + "\n```";
    if (block.type === "table") return tbxPdfTableMarkdown(block.rows);
    if (block.type === "lines") return block.lines.join("\\\n");
    return block.text;
  }

  function tbxPdfFriendlyError(error) {
    if (!error) return new Error("PDF 解析失败。");
    var message = String(error.message || "");
    if (message.indexOf("工具箱组件加载失败") >= 0) return error;
    if (error.name === "PasswordException") {
      return new Error("此 PDF 已加密，请先解除密码保护后再转换。");
    }
    if (error.name === "InvalidPDFException" || error.name === "FormatError" || /Invalid PDF|Invalid header/i.test(message)) {
      return new Error("无法读取 PDF 文件，可能已损坏或不是有效的 PDF。");
    }
    if (/缺少 PDF (CMap|标准字体)数据/.test(message)) return error;
    return new Error(message || "PDF 解析失败。");
  }

  function tbxPdfCleanOcrText(text) {
    var value = String(text == null ? "" : text)
      .replace(/\r\n?/g, "\n")
      .replace(/\u00a0/g, " ")
      .replace(/\s*\n+\s*/g, " ")
      .replace(/[ \t]+/g, " ")
      .trim();
    if (!value) return "";
    var cjk = "[\\u2e80-\\u9fff\\uf900-\\ufaff\\u3000-\\u303f\\uff00-\\uffef]";
    var betweenCjk = new RegExp("(" + cjk + ")\\s+(?=" + cjk + ")", "g");
    var previous;
    do {
      previous = value;
      value = value.replace(betweenCjk, "$1");
    } while (value !== previous);
    value = value
      .replace(new RegExp("(" + cjk + ")\\s+(?=[A-Za-z0-9])", "g"), "$1")
      .replace(new RegExp("([A-Za-z0-9])\\s+(?=" + cjk + ")", "g"), "$1")
      .replace(new RegExp("\\s+(?=[，。！？；：、）】》」』])", "g"), "")
      .replace(new RegExp("([（【《「『])\\s+", "g"), "$1")
      .replace(/([(\[])\s+/g, "$1")
      .replace(/\s+([)\]])/g, "$1")
      .replace(/\s+([,.;:!?])/g, "$1");
    return value.trim();
  }

  function tbxPdfOcrLinesFromResult(result) {
    var data = result && result.data;
    var blocks = data && data.blocks ? data.blocks : [];
    var lines = [];
    blocks.forEach(function (block) {
      (block.paragraphs || []).forEach(function (paragraph) {
        var first = true;
        (paragraph.lines || []).forEach(function (line) {
          var bbox = line.bbox || {};
          var y0 = Number(bbox.y0) || 0;
          var y1 = Number(bbox.y1) || 0;
          var lineFontSize = Math.max(1, (y1 - y0) * 0.75);
          var segments = [];
          var current = null;
          (line.words || []).forEach(function (word) {
            var text = tbxPdfCleanOcrText(word.text);
            if (!text) return;
            var wordBox = word.bbox || {};
            var x0 = Number(wordBox.x0) || 0;
            var wx1 = Number(wordBox.x1) || 0;
            var wy1 = Number(wordBox.y1) || y1;
            var fontSize = Math.max(1, ((Number(wordBox.y1) || wy1) - (Number(wordBox.y0) || y0)) * 0.75);
            if (current && x0 - current.endX > Math.max(12, fontSize * 2.5)) {
              segments.push(current);
              current = null;
            }
            if (!current) current = { text: "", x: x0, endX: wx1, fontSize: fontSize };
            current.text += (current.text ? " " : "") + text;
            current.endX = wx1;
            current.fontSize = Math.max(current.fontSize, fontSize);
          });
          if (current && current.text.trim()) segments.push(current);
          if (!segments.length) return;
          var optionCount = segments.filter(function (segment) {
            return /^[A-Ea-e][.．]\s/.test(tbxPdfCleanOcrText(segment.text));
          }).length;
          var numericCells = segments.every(function (segment) {
            return /^[\d.,%+\-]+$/.test(tbxPdfCleanOcrText(segment.text));
          });
          var numericCount = segments.filter(function (segment) {
            return /^[\d.,%+\-]+$/.test(tbxPdfCleanOcrText(segment.text));
          }).length;
          var tableCandidate = segments.length >= 4
            && numericCount >= Math.ceil(segments.length * 0.5)
            && segments.every(function (segment) { return tbxPdfCleanOcrText(segment.text).length <= 12; });
          var merged = false;
          if (tableCandidate) {
            var cells = segments.map(function (segment) { return tbxPdfCleanOcrText(segment.text); });
            lines.push({
              text: cells.join("  "),
              segments: cells,
              segmentBoxes: segments,
              multiColumn: true,
              x: segments[0].x,
              endX: segments[segments.length - 1].endX,
              fontSize: lineFontSize,
              y: -y1,
              ocr: true,
              ocrParagraphStart: first,
              ocrTableCandidate: true,
              ocrCells: cells
            });
            merged = true;
          }
          if (!merged && segments.length > 1 && !optionCount && !(segments.length >= 3 && numericCells)) {
            var mergedText = segments.map(function (segment) { return tbxPdfCleanOcrText(segment.text); }).join("  ");
            segments = [{
              text: mergedText,
              x: segments[0].x,
              endX: segments[segments.length - 1].endX,
              fontSize: segments[0].fontSize
            }];
          }
          segments.forEach(function (segment) {
            var text = tbxPdfCleanOcrText(segment.text);
            if (!text) return;
            lines.push({
              text: text,
              segments: [text],
              segmentBoxes: [{ text: text, x: segment.x, endX: segment.endX, fontSize: segment.fontSize }],
              multiColumn: false,
              x: segment.x,
              endX: segment.endX,
              fontSize: segment.fontSize,
              y: -y1,
              ocr: true,
              ocrParagraphStart: first
            });
            first = false;
          });
        });
      });
    });
    return lines;
  }

  function tbxPdfRenderPageToCanvas(page) {
    var base = page.getViewport({ scale: 1 });
    var longest = Math.max(base.width, base.height) || 1;
    var scale = Math.max(1.5, Math.min(3, 2000 / longest));
    var viewport = page.getViewport({ scale: scale });
    var canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(viewport.width));
    canvas.height = Math.max(1, Math.round(viewport.height));
    var context = canvas.getContext("2d");
    if (!context) return Promise.reject(new Error("浏览器不支持 Canvas。"));
    context.fillStyle = "#ffffff";
    context.fillRect(0, 0, canvas.width, canvas.height);
    return page.render({ canvasContext: context, viewport: viewport }).promise.then(function () {
      return canvas;
    });
  }

  function tbxPdfNotifyOcr(info) {
    if (typeof tbxPdfOcrProgress === "function") tbxPdfOcrProgress(info);
  }

  function tbxPdfResetOcrWorker() {
    var pending = tbxPdfOcrWorkerPromise;
    tbxPdfOcrWorkerPromise = null;
    if (!pending) return;
    pending.then(function (worker) {
      try { worker.terminate(); } catch (error) {}
    }, function () {});
  }

  function tbxPdfGetOcrWorker() {
    if (tbxPdfOcrWorkerPromise) return tbxPdfOcrWorkerPromise;
    var promise = tbxLoadVendor(["tesseract", "tesseractWorker", "tesseractChiSim"]).then(function () {
      var source = window.TBX_OCR_WORKER_SOURCE;
      var langs = window.TBX_OCR_LANGS;
      if (!window.Tesseract || typeof source !== "string" || !source || !langs || !langs.chi_sim) {
        throw new Error("OCR 组件数据不完整。");
      }
      var workerUrl = URL.createObjectURL(new Blob([source], { type: "application/javascript" }));
      return window.Tesseract.createWorker(
        [{ code: "chi_sim", data: tbxPdfDecodeBase64(langs.chi_sim) }],
        1,
        {
          workerPath: workerUrl,
          workerBlobURL: false,
          cacheMethod: "none",
          logger: function (message) {
            if (!message) return;
            if (message.status === "recognizing text" && typeof message.progress === "number") {
              tbxPdfNotifyOcr({ stage: "recognize", progress: message.progress });
            } else if (message.status) {
              tbxPdfNotifyOcr({ stage: "prepare", status: message.status });
            }
          }
        }
      ).then(function (worker) {
        URL.revokeObjectURL(workerUrl);
        return worker;
      }, function (error) {
        URL.revokeObjectURL(workerUrl);
        throw error;
      });
    });
    tbxPdfOcrWorkerPromise = promise.catch(function (error) {
      tbxPdfOcrWorkerPromise = null;
      throw error;
    });
    return tbxPdfOcrWorkerPromise;
  }

  function tbxPdfCropCanvas(source, x0, x1) {
    var canvas = document.createElement("canvas");
    canvas.width = Math.max(1, x1 - x0);
    canvas.height = source.height;
    var context = canvas.getContext("2d");
    context.drawImage(source, x0, 0, x1 - x0, source.height, 0, 0, x1 - x0, source.height);
    return canvas;
  }

  function tbxPdfSplitSpreadCanvas(canvas) {
    if (canvas.width < canvas.height * 1.3) return [canvas];
    var middle = Math.floor(canvas.width / 2);
    var band = Math.max(4, Math.round(canvas.width * 0.015));
    var start = Math.max(0, middle - band);
    var end = Math.min(canvas.width, middle + band);
    var context = canvas.getContext("2d");
    var width = end - start;
    var image = context.getImageData(start, 0, width, canvas.height).data;
    var stepY = Math.max(1, Math.floor(canvas.height / 200));
    for (var x = 0; x < width; x += 2) {
      var dark = 0;
      var total = 0;
      for (var y = 0; y < canvas.height; y += stepY) {
        var index = (y * width + x) * 4;
        var luminance = image[index] * 0.3 + image[index + 1] * 0.59 + image[index + 2] * 0.11;
        total += 1;
        if (luminance < 200) dark += 1;
      }
      if (total && dark / total > 0.02) return [canvas];
    }
    return [tbxPdfCropCanvas(canvas, 0, middle), tbxPdfCropCanvas(canvas, middle, canvas.width)];
  }

  function tbxPdfOcrPage(page, onProgress) {
    return tbxPdfGetOcrWorker().then(function (worker) {
      return tbxPdfRenderPageToCanvas(page).then(function (fullCanvas) {
        var canvases = tbxPdfSplitSpreadCanvas(fullCanvas);
        var collected = [];
        var chain = Promise.resolve();
        canvases.forEach(function (canvas, index) {
          chain = chain.then(function () {
            tbxPdfOcrProgress = function (info) {
              if (info && info.stage === "recognize") {
                var overall = (index + Math.max(0, Math.min(1, info.progress || 0))) / canvases.length;
                onProgress({ stage: "recognize", progress: overall });
              } else {
                onProgress(info);
              }
            };
            return worker.recognize(canvas, {}, { blocks: true, text: true, hocr: false, tsv: false }).then(function (result) {
              tbxPdfOcrProgress = null;
              var lines = tbxPdfOcrLinesFromResult(result);
              if (collected.length && lines.length) lines[0].ocrParagraphStart = true;
              collected = collected.concat(lines);
              canvas.width = 1;
              canvas.height = 1;
            }, function (error) {
              tbxPdfOcrProgress = null;
              canvas.width = 1;
              canvas.height = 1;
              throw error;
            });
          });
        });
        return chain.then(function () {
          fullCanvas.width = 1;
          fullCanvas.height = 1;
          return collected;
        }, function (error) {
          fullCanvas.width = 1;
          fullCanvas.height = 1;
          tbxPdfResetOcrWorker();
          throw error;
        });
      });
    }).catch(function (error) {
      var message = error && error.message ? error.message : String(error || "未知错误");
      if (message.indexOf("工具箱组件加载失败") >= 0) throw error;
      throw new Error("OCR 识别失败：" + message);
    });
  }

  function tbxPdfExtractPages(doc, options) {
    var opts = options || {};
    var pageCount = doc.numPages;
    var pages = [];
    var chain = Promise.resolve();
    for (var pageNumber = 1; pageNumber <= pageCount; pageNumber += 1) {
      (function (number) {
        chain = chain.then(function () {
          return doc.getPage(number).then(function (page) {
            return page.getTextContent().then(function (content) {
              var lines = tbxPdfBuildLines(content && content.items);
              if (!lines.length && opts.ocr !== false) {
                if (typeof opts.onOcrStart === "function") opts.onOcrStart(number, pageCount);
                return tbxPdfOcrPage(page, function (info) {
                  if (typeof opts.onOcrProgress === "function") opts.onOcrProgress(number, pageCount, info);
                }).then(function (ocrLines) {
                  page.cleanup();
                  pages.push({ number: number, lines: ocrLines, ocr: true });
                  if (typeof opts.onProgress === "function") opts.onProgress(number, pageCount);
                }, function (error) {
                  page.cleanup();
                  throw error;
                });
              }
              page.cleanup();
              pages.push({ number: number, lines: lines });
              if (typeof opts.onProgress === "function") opts.onProgress(number, pageCount);
            }, function (error) {
              page.cleanup();
              throw error;
            });
          });
        });
      })(pageNumber);
    }
    return chain.then(function () {
      var allLines = [];
      pages.forEach(function (page) { allLines = allLines.concat(page.lines); });
      var bodySize = tbxPdfBodySize(allLines);
      var bodyLeft = tbxPdfBodyLeft(allLines, bodySize);
      var parts = [];
      var emptyPages = 0;
      var ocrPages = 0;
      var headingCount = 0;
      var lineCount = 0;
      pages.forEach(function (page) {
        page.lines = tbxPdfSplitTwoColumns(page.lines, bodySize);
        if (!page.lines.length) {
          emptyPages += 1;
          return;
        }
        var blocks = tbxPdfBuildPageBlocks(page.lines, opts, bodySize, bodyLeft);
        if (!blocks.length) {
          emptyPages += 1;
          return;
        }
        if (page.ocr) ocrPages += 1;
        if (opts.pageMarkers) parts.push("<!-- 第 " + page.number + " 页 -->");
        blocks.forEach(function (block) {
          if (block.type === "heading") headingCount += 1;
          parts.push(tbxPdfBlockMarkdown(block));
        });
        lineCount += page.lines.length;
      });
      return {
        markdown: tbxCleanMarkdown(parts.join("\n\n")),
        pages: pageCount,
        emptyPages: emptyPages,
        ocrPages: ocrPages,
        headings: headingCount,
        lines: lineCount
      };
    });
  }

  function tbxPdfToMarkdown(file, options) {
    var opts = options || {};
    if (tbxFileExtension(file && file.name) !== "pdf") {
      return Promise.reject(new Error("只支持 .pdf 文件。"));
    }
    return tbxLoadVendor(["pdfjsWorker", "pdfjs", "pdfjsCmaps", "pdfjsFonts"]).then(function () {
      return tbxReadArrayBuffer(file);
    }).then(function (buffer) {
      var bytes = new Uint8Array(buffer);
      var head = "";
      for (var i = 0; i < Math.min(bytes.length, 1024); i += 1) head += String.fromCharCode(bytes[i]);
      if (head.indexOf("%PDF-") < 0) throw new Error("不是有效的 PDF 文件。");
      var loadingTask = window.pdfjsLib.getDocument({
        data: bytes,
        isEvalSupported: false,
        disableFontFace: true,
        useSystemFonts: false,
        useWorkerFetch: false,
        CMapReaderFactory: tbxPdfCMapFactory,
        StandardFontDataFactory: tbxPdfFontFactory,
        verbosity: 0
      });
      function cleanup() {
        try {
          return loadingTask.destroy().catch(function () {});
        } catch (error) {
          return Promise.resolve();
        }
      }
      return loadingTask.promise.then(function (doc) {
        return tbxPdfExtractPages(doc, opts).then(function (result) {
          return cleanup().then(function () { return result; });
        }, function (error) {
          return cleanup().then(function () { throw tbxPdfFriendlyError(error); });
        });
      }, function (error) {
        return cleanup().then(function () { throw tbxPdfFriendlyError(error); });
      });
    }).catch(function (error) {
      throw tbxPdfFriendlyError(error);
    });
  }

  function tbxPdfNotes(output) {
    var notes = ["共 " + output.pages + " 页", output.lines + " 行"];
    if (output.ocrPages) notes.push("OCR 识别 " + output.ocrPages + " 页");
    if (output.headings) notes.push(output.headings + " 个标题");
    if (output.emptyPages) notes.push("跳过 " + output.emptyPages + " 个无文字页面");
    return notes.join("，");
  }

  function tbxRenderPdfTool(host) {
    host.innerHTML =
      '<label class="toolbox-dropzone" id="tbx-pdf-dropzone" for="tbx-pdf-file">' +
      '<img class="toolbox-dropzone-art" src="/tools/pzhutools/toolbox/theme/toolbox/toolbox-dropzone.webp" alt="" width="104" height="80" loading="lazy" decoding="async" />' +
      '<strong>拖入 PDF 或点击选择</strong>' +
      '<span>提取可复制文字；扫描版 PDF 需要先 OCR</span>' +
      '<input id="tbx-pdf-file" type="file" accept=".pdf,application/pdf" hidden />' +
      '</label>' +
      '<div class="toolbox-file-row" id="tbx-pdf-file-row" hidden></div>' +
      '<div class="toolbox-options">' +
      '<label class="toolbox-check"><input id="tbx-pdf-headings" type="checkbox" checked /><span><strong>识别标题</strong><br />按字号大小转为 # / ## / ### 标题。</span></label>' +
      '<label class="toolbox-check"><input id="tbx-pdf-merge" type="checkbox" checked /><span><strong>合并段落换行</strong><br />把 PDF 的硬换行合并为段落，并识别缩进列表。</span></label>' +
      '<label class="toolbox-check"><input id="tbx-pdf-pages" type="checkbox" /><span><strong>保留分页标记</strong><br />每页前插入 HTML 注释 &lt;!-- 第 N 页 --&gt;。</span></label>' +
      '<label class="toolbox-check"><input id="tbx-pdf-ocr" type="checkbox" checked /><span><strong>扫描版自动 OCR</strong><br />没有文字层的页面用本机 OCR 识别（较慢，首次加载组件）。</span></label>' +
      '</div>' +
      '<div class="toolbox-actions"><button class="primary-button" id="tbx-pdf-run" type="button">转换为 Markdown</button>' +
      '<button class="outline-button" id="tbx-pdf-clear" type="button">清空</button></div>' +
      '<p class="toolbox-status" id="tbx-pdf-status" role="status" hidden></p>';

    var status = $("tbx-pdf-status");
    var fileRow = $("tbx-pdf-file-row");
    var currentFile = null;
    var result = tbxCreateMarkdownResult(host);

    function readOptions() {
      return {
        detectHeadings: $("tbx-pdf-headings").checked,
        mergeLines: $("tbx-pdf-merge").checked,
        pageMarkers: $("tbx-pdf-pages").checked,
        ocr: $("tbx-pdf-ocr").checked
      };
    }

    function run() {
      if (!currentFile) {
        tbxSetStatus(status, "请先选择一个 .pdf 文件。", "error");
        return;
      }
      if (currentFile.size > TBX_LIMITS.file) {
        tbxSetStatus(status, "文件超过 25 MB 上限。", "error");
        return;
      }
      $("tbx-pdf-run").disabled = true;
      result.hide();
      tbxSetStatus(status, "正在解析 " + currentFile.name + "…");
      var options = readOptions();
      options.onProgress = function (done, total) {
        tbxSetStatus(status, "正在解析第 " + done + "/" + total + " 页…");
      };
      options.onOcrStart = function (number, total) {
        tbxSetStatus(status, "未检测到文字层，正在 OCR 第 " + number + "/" + total + " 页…");
      };
      options.onOcrProgress = function (number, total, info) {
        if (!info) return;
        if (info.stage === "recognize") {
          var percent = Math.max(0, Math.min(100, Math.round((info.progress || 0) * 100)));
          tbxSetStatus(status, "正在 OCR 第 " + number + "/" + total + " 页（" + percent + "%）…");
        } else if (info.stage === "prepare") {
          tbxSetStatus(status, "正在准备 OCR 组件…");
        }
      };
      tbxPdfToMarkdown(currentFile, options).then(function (output) {
        if (!output.markdown.trim()) {
          result.hide();
          tbxSetStatus(
            status,
            options.ocr
              ? "没有识别到文字。可能是空白页，或图片过于模糊无法识别。"
              : "没有提取到文字。可能是扫描版 PDF；请勾选「扫描版自动 OCR」或先做 OCR。",
            "warning"
          );
          return;
        }
        result.show(output.markdown, tbxBaseName(currentFile.name) + ".md");
        var message = "已转换为 Markdown（" + tbxPdfNotes(output) + "）。";
        if (output.ocrPages) message += "OCR 结果可能有错别字，请校对。";
        tbxSetStatus(status, message, output.ocrPages ? "warning" : "");
      }).catch(function (error) {
        tbxSetStatus(status, error.message || "转换失败。", "error");
      }).then(function () {
        $("tbx-pdf-run").disabled = false;
      });
    }

    tbxBindDropzone($("tbx-pdf-dropzone"), $("tbx-pdf-file"), function (files) {
      var file = files[0];
      var error = tbxValidateFile(file, ".pdf,application/pdf", TBX_LIMITS.file);
      if (error) {
        tbxSetStatus(status, error, "error");
        return;
      }
      currentFile = file;
      tbxSetFileRow(fileRow, file, function () {
        currentFile = null;
        tbxSetFileRow(fileRow, null);
        tbxSetStatus(status, "");
      });
      tbxSetStatus(status, "已选择 " + file.name + "（" + tbxFormatBytes(file.size) + "）。");
    });
    $("tbx-pdf-run").addEventListener("click", run);
    $("tbx-pdf-clear").addEventListener("click", function () {
      currentFile = null;
      tbxSetFileRow(fileRow, null);
      result.hide();
      tbxSetStatus(status, "");
    });
  }

  tbxRegisterTool({
    id: "pdf-to-markdown",
    name: "PDF 转 Markdown",
    summary: "提取文字层，识别标题、段落与列表。",
    category: "to-markdown",
    icon: "icon-pdf",
    inputLabel: "PDF",
    outputLabel: "Markdown (.md)",
    keywords: ["pdf", "markdown", "md", "文档", "转换"],
    note: "扫描版 PDF 会自动 OCR（较慢，结果需校对）；图片与复杂公式可能识别不准。",
    accept: ".pdf,application/pdf",
    maxBytes: TBX_LIMITS.file,
    renderSingle: tbxRenderPdfTool,
    batch: {
      accept: ".pdf,application/pdf",
      maxBytes: TBX_LIMITS.file,
      hint: "支持 .pdf，可多选；单个文件不超过 25 MB",
      options: function () {
        return '<label class="toolbox-check"><input id="tbx-pdf-batch-headings" type="checkbox" checked /><span><strong>识别标题</strong><br />按字号转为 # / ## / ### 标题。</span></label>' +
          '<label class="toolbox-check"><input id="tbx-pdf-batch-merge" type="checkbox" checked /><span><strong>合并段落换行</strong><br />把硬换行合并为段落。</span></label>' +
          '<label class="toolbox-check"><input id="tbx-pdf-batch-pages" type="checkbox" /><span><strong>保留分页标记</strong><br />每页前插入 HTML 注释。</span></label>' +
          '<label class="toolbox-check"><input id="tbx-pdf-batch-ocr" type="checkbox" checked /><span><strong>扫描版自动 OCR</strong><br />没有文字层的页面用本机 OCR 识别（较慢）。</span></label>';
      },
      readOptions: function (root) {
        return {
          detectHeadings: root.querySelector("#tbx-pdf-batch-headings").checked,
          mergeLines: root.querySelector("#tbx-pdf-batch-merge").checked,
          pageMarkers: root.querySelector("#tbx-pdf-batch-pages").checked,
          ocr: root.querySelector("#tbx-pdf-batch-ocr").checked
        };
      },
      convert: function (file, options) {
        return tbxPdfToMarkdown(file, options).then(function (output) {
          if (!output.markdown.trim()) {
            throw new Error(
              options.ocr
                ? file.name + " 中没有识别到文字（可能是空白页或图片过于模糊）。"
                : file.name + " 中没有提取到文字（扫描版 PDF 请勾选自动 OCR）。"
            );
          }
          return {
            files: [{ name: tbxBaseName(file.name) + ".md", blob: new Blob([output.markdown], { type: TBX_MD_MIME }) }],
            message: tbxPdfNotes(output)
          };
        });
      }
    }
  });
}());
