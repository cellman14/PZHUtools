/* Markdown 公式：本地 LaTeX 子集 → 预览 MathML / Word OMML */
var TBX_MATH_GREEK = {
  alpha: "α", beta: "β", gamma: "γ", delta: "δ", epsilon: "ε", varepsilon: "ϵ",
  zeta: "ζ", eta: "η", theta: "θ", vartheta: "ϑ", iota: "ι", kappa: "κ",
  lambda: "λ", mu: "μ", nu: "ν", xi: "ξ", omicron: "ο", pi: "π", varpi: "ϖ",
  rho: "ρ", varrho: "ϱ", sigma: "σ", varsigma: "ς", tau: "τ", upsilon: "υ",
  phi: "φ", varphi: "ϕ", chi: "χ", psi: "ψ", omega: "ω",
  Gamma: "Γ", Delta: "Δ", Theta: "Θ", Lambda: "Λ", Xi: "Ξ", Pi: "Π",
  Sigma: "Σ", Upsilon: "Υ", Phi: "Φ", Psi: "Ψ", Omega: "Ω"
};

var TBX_MATH_OPERATORS = {
  le: "≤", leq: "≤", ge: "≥", geq: "≥", ne: "≠", neq: "≠", equiv: "≡",
  approx: "≈", sim: "∼", simeq: "≃", cong: "≅", propto: "∝", ll: "≪", gg: "≫",
  in: "∈", notin: "∉", ni: "∋", subset: "⊂", subseteq: "⊆", supset: "⊃",
  supseteq: "⊇", cup: "∪", cap: "∩", setminus: "∖", emptyset: "∅", varnothing: "∅",
  forall: "∀", exists: "∃", nexists: "∄", neg: "¬", land: "∧", lor: "∨",
  implies: "⇒", iff: "⇔", to: "→", rightarrow: "→", leftarrow: "←",
  Rightarrow: "⇒", Leftarrow: "⇐", leftrightarrow: "↔", Leftrightarrow: "⇔",
  mapsto: "↦", uparrow: "↑", downarrow: "↓", times: "×", cdot: "⋅", div: "÷",
  pm: "±", mp: "∓", ast: "∗", star: "⋆", circ: "∘", bullet: "∙", oplus: "⊕",
  otimes: "⊗", nabla: "∇", partial: "∂", infty: "∞", ell: "ℓ", hbar: "ℏ",
  Re: "ℜ", Im: "ℑ", aleph: "ℵ", angle: "∠", perp: "⊥", parallel: "∥",
  mid: "∣", nmid: "∤", top: "⊤", bot: "⊥", ldots: "…", cdots: "⋯", vdots: "⋮",
  ddots: "⋱", dots: "…", prime: "′", degree: "°", therefore: "∴", because: "∵",
  qed: "∎", square: "□", checkmark: "✓", dagger: "†", ddagger: "‡", S: "§", P: "¶"
};

var TBX_MATH_FUNCTIONS = {
  log: 1, ln: 1, lg: 1, exp: 1, sin: 1, cos: 1, tan: 1, cot: 1, sec: 1, csc: 1,
  arcsin: 1, arccos: 1, arctan: 1, sinh: 1, cosh: 1, tanh: 1, max: 1, min: 1,
  sup: 1, inf: 1, lim: 1, limsup: 1, liminf: 1, det: 1, dim: 1, ker: 1, hom: 1,
  arg: 1, gcd: 1, deg: 1, mod: 1, bmod: 1, Pr: 1
};

var TBX_MATH_SUM_SYMBOLS = { sum: "∑", prod: "∏", coprod: "∐", int: "∫", iint: "∬", iiint: "∭", oint: "∮" };

var TBX_MATH_SPACES = {
  ",": "\u2009", ":": "\u2005", ";": "\u2005", "!": "", " ": "\u00A0",
  thinspace: "\u2009", medspace: "\u2005", thickspace: "\u2005",
  negthinspace: "", negmedspace: "", negthickspace: "", enspace: "\u2002",
  quad: "\u2003", qquad: "\u2003\u2003", space: "\u00A0", nobreakspace: "\u00A0"
};

var TBX_MATH_ACCENTS = {
  hat: ["\u0302", "^"], widehat: ["\u0302", "^"], bar: ["\u0304", "¯"],
  overline: ["\u0305", "‾"], vec: ["\u20D7", "→"], tilde: ["\u0303", "~"],
  widetilde: ["\u0303", "~"], dot: ["\u0307", "˙"], ddot: ["\u0308", "¨"],
  check: ["\u030C", "ˇ"], breve: ["\u0306", "˘"], acute: ["\u0301", "´"], grave: ["\u0300", "`"]
};

var TBX_MATH_STYLES = {
  mathrm: "normal", mathbf: "bold", mathit: "italic", mathsf: "sans-serif",
  mathtt: "monospace", mathcal: "script", mathbb: "double-struck",
  mathfrak: "fraktur", boldsymbol: "bold", bm: "bold"
};

var TBX_MATH_ENVIRONMENTS = {
  matrix: { left: "", right: "" },
  smallmatrix: { left: "", right: "" },
  pmatrix: { left: "(", right: ")" },
  bmatrix: { left: "[", right: "]" },
  Bmatrix: { left: "{", right: "}" },
  vmatrix: { left: "|", right: "|" },
  Vmatrix: { left: "‖", right: "‖" },
  cases: { left: "{", right: "", align: "left" },
  dcases: { left: "{", right: "", align: "left" },
  rcases: { left: "", right: "}", align: "left" },
  array: { left: "", right: "" },
  aligned: { left: "", right: "" },
  align: { left: "", right: "" },
  alignat: { left: "", right: "" },
  split: { left: "", right: "" },
  gathered: { left: "", right: "" },
  eqnarray: { left: "", right: "" }
};

var TBX_MATH_DROP_ARG = {
  label: 1, tag: 1, nonumber: 1, notag: 1, color: 1, textcolor: 1, colorbox: 1,
  phantom: 1, hphantom: 1, vphantom: 1, smash: 1, vspace: 1, hspace: 1,
  kern: 1, mkern: 1, hskip: 1, vskip: 1, setlength: 1, renewcommand: 1, cline: 1
};

var TBX_MATH_DROP = {
  displaystyle: 1, textstyle: 1, scriptstyle: 1, scriptscriptstyle: 1,
  hline: 1, hdashline: 1, limits: 1, nolimits: 1, mathstrut: 1, middle: 1, big: 1, Big: 1,
  bigg: 1, Bigg: 1, bigl: 1, bigr: 1, Bigl: 1, Bigr: 1,
  biggl: 1, biggr: 1, Biggl: 1, Biggr: 1
};

var TBX_MATH_NEGATED = {
  "=": "≠", "∈": "∉", "<": "≮", ">": "≯", "≤": "≰", "≥": "≱",
  "⊂": "⊄", "⊆": "⊈", "≈": "≉", "≡": "≢", "∣": "∤"
};

var TBX_MATH_NONCE = (function () {
  var value = "";
  while (value.length < 6) value += Math.random().toString(36).slice(2).toUpperCase();
  return value.slice(0, 6);
})();

function tbxMathPlaceholder(display, index) {
  return "@@TBX-MATH-" + TBX_MATH_NONCE + "-" + (display ? "D" : "I") + "-" + index + "@@";
}

function tbxMathIsEscaped(text, index) {
  var count = 0;
  for (var i = index - 1; i >= 0 && text.charAt(i) === "\\"; i -= 1) count += 1;
  return count % 2 === 1;
}

function tbxMathLineInfo(text) {
  var lines = String(text || "").split("\n");
  var output = [];
  var offset = 0;
  lines.forEach(function (line) {
    var quote = line.match(/^ {0,3}(?:> ?)+/);
    output.push({
      content: quote ? line.slice(quote[0].length) : line,
      start: offset,
      end: offset + line.length
    });
    offset += line.length + 1;
  });
  return output;
}

function tbxMathIndentColumns(line) {
  var columns = 0;
  for (var index = 0; index < line.length; index += 1) {
    var ch = line.charAt(index);
    if (ch === " ") columns += 1;
    else if (ch === "\t") columns += 4 - (columns % 4);
    else break;
  }
  return columns;
}

function tbxMathBlockRanges(text) {
  var ranges = [];
  var fence = "";
  var fenceChar = "";
  var listIndent = 0;
  var prevBlank = true;
  var prevCode = false;
  tbxMathLineInfo(text).forEach(function (info) {
    var content = info.content;
    var trimmed = content.trim();
    var indent = tbxMathIndentColumns(content);
    var fenceMatch = content.match(/^( *)(`{3,}|~{3,})/);
    if (fenceMatch && fenceMatch[1].length > (listIndent > 0 ? listIndent + 3 : 3)) fenceMatch = null;
    if (fence) {
      ranges.push({ start: info.start, end: info.end });
      var fenceTail = fenceMatch ? content.slice(fenceMatch[1].length + fenceMatch[2].length).trim() : "";
      if (fenceMatch && !fenceTail && fenceMatch[2].charAt(0) === fenceChar && fenceMatch[2].length >= fence.length) fence = "";
      prevBlank = false;
      prevCode = false;
      return;
    }
    if (fenceMatch) {
      fence = fenceMatch[2];
      fenceChar = fence.charAt(0);
      ranges.push({ start: info.start, end: info.end });
      prevBlank = false;
      prevCode = false;
      return;
    }
    if (!trimmed) {
      prevBlank = true;
      prevCode = false;
      return;
    }
    if (/^ {0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$/.test(content)) {
      listIndent = 0;
      prevBlank = true;
      prevCode = false;
      return;
    }
    var listMatch = content.match(/^( *)([-*+]|\d+[.)])( +)/);
    if (listMatch) {
      listIndent = listMatch[1].length + listMatch[2].length + listMatch[3].length;
      prevBlank = false;
      prevCode = false;
      return;
    }
    if (indent >= 4) {
      if (listIndent > 0 && indent >= listIndent) {
        prevBlank = false;
        prevCode = false;
        return;
      }
      if (prevBlank || prevCode) {
        ranges.push({ start: info.start, end: info.end });
        prevBlank = false;
        prevCode = true;
        return;
      }
    } else if (!indent) {
      listIndent = 0;
    }
    prevBlank = false;
    prevCode = false;
  });
  return ranges;
}

function tbxMathMergeRanges(ranges) {
  var sorted = ranges.slice().sort(function (a, b) { return a.start - b.start || a.end - b.end; });
  var merged = [];
  sorted.forEach(function (range) {
    if (range.end <= range.start) return;
    var last = merged[merged.length - 1];
    if (last && range.start <= last.end) {
      if (range.end > last.end) last.end = range.end;
    } else {
      merged.push({ start: range.start, end: range.end });
    }
  });
  return merged;
}

function tbxMathInlineRanges(text, blocks) {
  var ranges = [];
  var segments = [];
  var cursor = 0;
  blocks.forEach(function (block) {
    if (block.start > cursor) segments.push({ start: cursor, end: block.start });
    cursor = Math.max(cursor, block.end);
  });
  if (cursor < text.length) segments.push({ start: cursor, end: text.length });

  function scan(segment) {
    var index = segment.start;
    while (index < segment.end) {
      var ch = text.charAt(index);
      if (ch === "`") {
        var run = 1;
        while (index + run < segment.end && text.charAt(index + run) === "`") run += 1;
        var search = index + run;
        var close = -1;
        while (search < segment.end) {
          var at = text.indexOf("`", search);
          if (at === -1 || at >= segment.end) break;
          var closeRun = 1;
          while (at + closeRun < segment.end && text.charAt(at + closeRun) === "`") closeRun += 1;
          if (closeRun === run) { close = at + run; break; }
          search = at + closeRun;
        }
        if (close !== -1) {
          ranges.push({ start: index, end: close });
          index = close;
          continue;
        }
        index += run;
        continue;
      }
      if (ch === "]" && text.charAt(index + 1) === "(") {
        var depth = 1;
        var stop = index + 2;
        while (stop < segment.end) {
          var next = text.charAt(stop);
          if (next === "\\") { stop += 2; continue; }
          if (next === "(") depth += 1;
          else if (next === ")") {
            depth -= 1;
            if (!depth) { stop += 1; break; }
          }
          stop += 1;
        }
        if (!depth) {
          ranges.push({ start: index, end: stop });
          index = stop;
          continue;
        }
      }
      index += 1;
    }
    var raw = text.slice(segment.start, segment.end);
    var urlRe = /\bhttps?:\/\/[^\s<>"'\u3000，。；：！？、）》】]+/g;
    var urlMatch;
    while ((urlMatch = urlRe.exec(raw))) {
      ranges.push({ start: segment.start + urlMatch.index, end: segment.start + urlMatch.index + urlMatch[0].length });
    }
    var refRe = /(^|\n) {0,3}\[[^\]\n]+\]:[^\n]*/g;
    var refMatch;
    while ((refMatch = refRe.exec(raw))) {
      var start = segment.start + refMatch.index + refMatch[1].length;
      ranges.push({ start: start, end: segment.start + refMatch.index + refMatch[0].length });
    }
  }

  segments.forEach(scan);
  return ranges;
}

function tbxMathProtectedRanges(text) {
  var blocks = tbxMathMergeRanges(tbxMathBlockRanges(text));
  return tbxMathMergeRanges(blocks.concat(tbxMathInlineRanges(text, blocks)));
}

function tbxMathFindUnprotected(text, needle, from, limit, ranges) {
  var at = from;
  var rangeIndex = 0;
  while (rangeIndex < ranges.length && ranges[rangeIndex].end <= at) rangeIndex += 1;
  while (at < limit) {
    while (rangeIndex < ranges.length && ranges[rangeIndex].end <= at) rangeIndex += 1;
    if (rangeIndex < ranges.length && ranges[rangeIndex].start <= at) {
      at = ranges[rangeIndex].end;
      continue;
    }
    var found = text.indexOf(needle, at);
    if (found === -1 || found + needle.length > limit) return -1;
    while (rangeIndex < ranges.length && ranges[rangeIndex].end <= found) rangeIndex += 1;
    if (rangeIndex < ranges.length && ranges[rangeIndex].start <= found) {
      at = ranges[rangeIndex].end;
      continue;
    }
    return found;
  }
  return -1;
}

function tbxMathInlineLimit(text, lineStart) {
  var currentEnd = text.indexOf("\n", lineStart);
  if (currentEnd === -1) return text.length;
  var head = text.slice(lineStart, Math.min(currentEnd, lineStart + 80));
  if (/^(?: {4}|\t)/.test(head) || /^\s*(?:#{1,6}\s|`{3,}|~{3,}|[-*+]\s|\d+[.)]\s|>|\||<)/.test(head)) return currentEnd;
  var at = currentEnd + 1;
  while (at < text.length) {
    var end = text.indexOf("\n", at);
    if (end === -1) end = text.length;
    var raw = text.slice(at, end);
    var line = raw.trim();
    if (!line) return at - 1;
    if (/^(?: {4}|\t)/.test(raw) ||
        /^(?:#{1,6}\s|`{3,}|~{3,}|>|\||<\/?[A-Za-z!\/]|(?:-{3,}|\*{3,}|_{3,})\s*$|={2,}\s*$|-{2,}\s*$|[-*+]\s|\d+[.)]\s)/.test(line)) {
      return at - 1;
    }
    if (end === text.length) return text.length;
    at = end + 1;
  }
  return text.length;
}

function tbxMathAddItem(items, tex, display, block) {
  var index = items.length;
  items.push({ tex: tex, display: !!display });
  var placeholder = tbxMathPlaceholder(display, index);
  return block ? "\n\n" + placeholder + "\n\n" : placeholder;
}

function tbxMathExtract(markdown) {
  var input = String(markdown == null ? "" : markdown);
  var ranges = tbxMathProtectedRanges(input);
  var items = [];
  var output = [];
  var index = 0;
  var rangeIndex = 0;
  var lineStart = 0;
  var inlineLineStart = -1;
  var inlineLimit = -1;
  var currencyRe = /\$[0-9][0-9.,]*[-\u2013\u2014\u2212]\$[0-9][0-9.,]*/y;
  while (index < input.length) {
    while (rangeIndex < ranges.length && ranges[rangeIndex].end <= index) rangeIndex += 1;
    if (rangeIndex < ranges.length && ranges[rangeIndex].start <= index) {
      output.push(input.slice(ranges[rangeIndex].start, ranges[rangeIndex].end));
      index = ranges[rangeIndex].end;
      lineStart = input.lastIndexOf("\n", index - 1) + 1;
      continue;
    }
    var ch = input.charAt(index);
    var next = input.charAt(index + 1);
    if (ch === "\\" && (next === "(" || next === "[") && !tbxMathIsEscaped(input, index)) {
      var closeMark = next === "(" ? "\\)" : "\\]";
      var closeAt = tbxMathFindUnprotected(input, closeMark, index + 2, input.length, ranges);
      if (closeAt > index + 2) {
        var display = next === "[";
        var before = index === 0 || input.charAt(index - 1) === "\n";
        var after = closeAt + 2 >= input.length || input.charAt(closeAt + 2) === "\n" || input.charAt(closeAt + 2) === "\r";
        output.push(tbxMathAddItem(items, input.slice(index + 2, closeAt), display, display && before && after));
        index = closeAt + 2;
        lineStart = input.lastIndexOf("\n", index - 1) + 1;
        continue;
      }
    }
    if (ch === "$" && !tbxMathIsEscaped(input, index)) {
      if (next === "$") {
        var blockEnd = tbxMathFindUnprotected(input, "$$", index + 2, input.length, ranges);
        while (blockEnd !== -1 && tbxMathIsEscaped(input, blockEnd)) {
          blockEnd = tbxMathFindUnprotected(input, "$$", blockEnd + 2, input.length, ranges);
        }
        if (blockEnd > index + 2) {
          var blockBefore = index === 0 || input.charAt(index - 1) === "\n";
          var blockAfter = blockEnd + 2 >= input.length || input.charAt(blockEnd + 2) === "\n" || input.charAt(blockEnd + 2) === "\r";
          output.push(tbxMathAddItem(items, input.slice(index + 2, blockEnd), true, blockBefore && blockAfter));
          index = blockEnd + 2;
          lineStart = input.lastIndexOf("\n", index - 1) + 1;
          continue;
        }
      } else {
        currencyRe.lastIndex = index;
        var currency = currencyRe.exec(input);
        if (currency) {
          output.push(currency[0]);
          index += currency[0].length;
          lineStart = input.lastIndexOf("\n", index - 1) + 1;
          continue;
        }
        if (lineStart !== inlineLineStart) {
          inlineLineStart = lineStart;
          inlineLimit = tbxMathInlineLimit(input, lineStart);
        }
        var inlineEnd = tbxMathFindUnprotected(input, "$", index + 1, inlineLimit, ranges);
        if (inlineEnd > index + 1 && !tbxMathIsEscaped(input, inlineEnd)) {
          var tex = input.slice(index + 1, inlineEnd);
          var valid = tex.trim() && !/^\s/.test(tex) && !/\s$/.test(tex) &&
            tex.length <= 4000 && !/[+\-*\/=<>]$/.test(tex) &&
            !/[,.;:，。；：、]$/.test(tex) && tex.indexOf("$") === -1;
          if (valid && /^[0-9]/.test(tex) && /[\u3400-\u9FFF]/.test(tex) && tex.indexOf("\\") === -1) valid = false;
          if (valid) {
            output.push(tbxMathAddItem(items, tex, false, false));
            index = inlineEnd + 1;
            lineStart = input.lastIndexOf("\n", index - 1) + 1;
            continue;
          }
        }
      }
    }
    output.push(ch);
    if (ch === "\n") lineStart = index + 1;
    index += 1;
  }
  return { text: output.join(""), items: items };
}

function tbxMathTokenize(source) {
  var input = String(source || "");
  var tokens = [];
  var index = 0;
  while (index < input.length) {
    var ch = input.charAt(index);
    if (/\s/.test(ch)) {
      var spaceStart = index;
      while (index < input.length && /\s/.test(input.charAt(index))) index += 1;
      tokens.push({ type: "space", value: input.slice(spaceStart, index) });
      continue;
    }
    if (ch === "\\") {
      var next = input.charAt(index + 1);
      if (!next) { index += 1; continue; }
      if (/[a-zA-Z]/.test(next)) {
        var end = index + 1;
        while (end < input.length && /[a-zA-Z]/.test(input.charAt(end))) end += 1;
        tokens.push({ type: "command", name: input.slice(index + 1, end) });
        index = end;
        continue;
      }
      if (next === "\\") { tokens.push({ type: "linebreak" }); index += 2; continue; }
      if (next === " ") { tokens.push({ type: "char", value: "\u00A0" }); index += 2; continue; }
      if (next === "," || next === ";" || next === ":" || next === "!") {
        tokens.push({ type: "command", name: next });
        index += 2;
        continue;
      }
      tokens.push({ type: "char", value: next, escaped: true });
      index += 2;
      continue;
    }
    if (ch === "{") { tokens.push({ type: "open" }); index += 1; continue; }
    if (ch === "}") { tokens.push({ type: "close" }); index += 1; continue; }
    if (ch === "^") { tokens.push({ type: "sup" }); index += 1; continue; }
    if (ch === "_") { tokens.push({ type: "sub" }); index += 1; continue; }
    if (ch === "&") { tokens.push({ type: "align" }); index += 1; continue; }
    if (ch === "~") { tokens.push({ type: "char", value: "\u00A0" }); index += 1; continue; }
    if (/[0-9]/.test(ch)) {
      var numberMatch = input.slice(index).match(/^[0-9]+(?:\.[0-9]+)?/);
      tokens.push({ type: "char", value: numberMatch[0], number: true });
      index += numberMatch[0].length;
      continue;
    }
    tokens.push({ type: "char", value: ch });
    index += 1;
  }
  return tokens;
}

function tbxMathTextNode(value, variant) {
  return { type: "text", value: value == null ? "" : String(value), variant: variant || "op", style: "" };
}

function tbxMathSymbolNode(value, kind) {
  return tbxMathTextNode(value, kind || "op");
}

function tbxMathRow(children) {
  return { type: "row", children: children || [] };
}

var TBX_MATH_NARY_BODY_STOP = "=<>+-\u2212,;:";

function tbxMathCanStartNaryBody(token) {
  if (!token) return false;
  if (token.type === "close" || token.type === "linebreak" || token.type === "align") return false;
  if (token.type === "space" || token.type === "sup" || token.type === "sub") return false;
  if (token.type === "command" && (token.name === "right" || token.name === "end")) return false;
  if (token.type === "char") return TBX_MATH_NARY_BODY_STOP.indexOf(token.value) === -1;
  if (token.type === "command") {
    var op = TBX_MATH_OPERATORS[token.name];
    if (op && "=<>\u2264\u2265\u2260\u2248\u2261\u21d2\u21d0\u21d4\u2192\u2190\u2194\u2208\u2209\u2282\u2286\u2283\u2287\u221d\u226a\u226b\u2223\u2224".indexOf(op) !== -1) return false;
  }
  return true;
}

function tbxMathParse(source) {
  var tokens = tbxMathTokenize(source);
  var pos = 0;

  function peek() { return tokens[pos] || null; }

  function parseGroup() {
    if (peek() && peek().type === "open") pos += 1;
    var children = parseSequence();
    if (peek() && peek().type === "close") pos += 1;
    return tbxMathRow(children);
  }

  function skipMathSpaces() {
    while (peek() && peek().type === "space") pos += 1;
  }

  function attachNaryBody(atom) {
    skipMathSpaces();
    if (!atom.children.length && tbxMathCanStartNaryBody(peek())) {
      var body = [];
      while (pos < tokens.length) {
        skipMathSpaces();
        if (!tbxMathCanStartNaryBody(peek())) break;
        var before = pos;
        var child = parseScripts(parseAtom());
        if (pos === before) break;
        if (child && child.type === "nary") child = attachNaryBody(child);
        body.push(child);
      }
      atom.children = body;
    }
    if (!atom.children.length) {
      var symbol = tbxMathTextNode(atom.symbol, "op");
      if (atom.sub && atom.sup) return { type: "subsup", base: symbol, sub: atom.sub, sup: atom.sup };
      if (atom.sub) return { type: "sub", base: symbol, script: atom.sub };
      if (atom.sup) return { type: "sup", base: symbol, script: atom.sup };
      return symbol;
    }
    return atom;
  }

  function parseAtomWithNary() {
    var atom = parseScripts(parseAtom());
    if (atom && atom.type === "nary") atom = attachNaryBody(atom);
    return atom;
  }

  function parseSequence() {
    var children = [];
    while (pos < tokens.length) {
      var token = tokens[pos];
      if (token.type === "close") break;
      if (token.type === "command" && (token.name === "right" || token.name === "end")) break;
      if (token.type === "space" || token.type === "align") { pos += 1; continue; }
      if (token.type === "linebreak") { pos += 1; children.push({ type: "linebreak" }); continue; }
      if (token.type === "sup" || token.type === "sub") { pos += 1; continue; }
      children.push(parseAtomWithNary());
    }
    return children;
  }

  function parseScripts(base) {
    var sub = null;
    var sup = null;
    while (true) {
      skipMathSpaces();
      if (peek() && peek().type === "command" && (peek().name === "limits" || peek().name === "nolimits" || peek().name === "displaylimits")) {
        pos += 1;
        continue;
      }
      break;
    }
    while (peek() && (peek().type === "sup" || peek().type === "sub")) {
      var which = tokens[pos].type;
      pos += 1;
      var arg = parseArgument();
      if (which === "sup") sup = arg; else sub = arg;
      skipMathSpaces();
    }
    if (base && base.type === "narysymbol") {
      if (sub || sup) return { type: "nary", symbol: base.symbol, name: base.name, sub: sub, sup: sup, children: [] };
      return tbxMathTextNode(base.symbol, "op");
    }
    if (sub && sup) return { type: "subsup", base: base, sub: sub, sup: sup };
    if (sup) return { type: "sup", base: base, script: sup };
    if (sub) return { type: "sub", base: base, script: sub };
    return base;
  }

  function parseArgument() {
    skipMathSpaces();
    if (!peek()) return tbxMathRow([]);
    if (peek().type === "open") return parseGroup();
    return parseAtom();
  }

  function readRawGroup() {
    if (!peek() || peek().type !== "open") return "";
    pos += 1;
    var depth = 1;
    var text = "";
    while (pos < tokens.length) {
      var token = tokens[pos];
      pos += 1;
      if (token.type === "open") { depth += 1; continue; }
      if (token.type === "close") {
        depth -= 1;
        if (!depth) break;
        continue;
      }
      if (token.type === "space") { text += token.value || " "; continue; }
      if (token.type === "align") { text += "&"; continue; }
      if (token.type === "char") { text += token.value; continue; }
      if (token.type === "linebreak") { text += "\n"; continue; }
      if (token.type === "sup") { text += "^"; continue; }
      if (token.type === "sub") { text += "_"; continue; }
      if (token.type === "command") {
        if (TBX_MATH_GREEK[token.name]) text += TBX_MATH_GREEK[token.name];
        else if (TBX_MATH_OPERATORS[token.name]) text += TBX_MATH_OPERATORS[token.name];
        else if (TBX_MATH_SPACES[token.name] !== undefined) text += /^\s+$/.test(TBX_MATH_SPACES[token.name]) ? " " : TBX_MATH_SPACES[token.name];
        else text += token.name;
      }
    }
    return text;
  }

  function readDelimiter() {
    var token = peek();
    if (!token) return "";
    pos += 1;
    if (token.type === "char") return token.value;
    if (token.type === "open") return "{";
    if (token.type === "close") return "}";
    if (token.type === "command") {
      var map = {
        lbrace: "{", rbrace: "}", langle: "⟨", rangle: "⟩", lfloor: "⌊",
        rfloor: "⌋", lceil: "⌈", rceil: "⌉", vert: "|", Vert: "‖",
        lvert: "|", rvert: "|", lVert: "‖", rVert: "‖", backslash: "\\"
      };
      return map[token.name] || "";
    }
    return "";
  }

  function accentNode(name) {
    var children = parseArgument();
    return { type: "accent", accent: TBX_MATH_ACCENTS[name][1], combine: TBX_MATH_ACCENTS[name][0], children: children };
  }

  function styleRow(node, style) {
    if (!node) return node;
    if (Array.isArray(node)) {
      node.forEach(function (child) { styleRow(child, style); });
    } else if (node.type === "row") {
      node.children.forEach(function (child) { styleRow(child, style); });
    } else if (node.type === "text") {
      node.style = style;
    } else {
      ["base", "script", "sub", "sup", "children"].forEach(function (key) {
        if (node[key] && typeof node[key] === "object") styleRow(node[key], style);
      });
      if (node.numerator) styleRow(node.numerator, style);
      if (node.denominator) styleRow(node.denominator, style);
      if (node.degree) styleRow(node.degree, style);
      if (node.rows) styleRow(node.rows, style);
    }
    return node;
  }

  function parseFenced() {
    var left = readDelimiter();
    var children = [];
    while (pos < tokens.length) {
      var token = tokens[pos];
      if (token.type === "command" && token.name === "right") break;
      if (token.type === "close") break;
      if (token.type === "space" || token.type === "align") { pos += 1; continue; }
      if (token.type === "linebreak") { pos += 1; children.push({ type: "linebreak" }); continue; }
      if (token.type === "sup" || token.type === "sub") { pos += 1; continue; }
      children.push(parseAtomWithNary());
    }
    var right = "";
    if (peek() && peek().type === "command" && peek().name === "right") {
      pos += 1;
      right = readDelimiter();
    }
    return { type: "fenced", left: left === "." ? "" : left, right: right === "." ? "" : right, children: tbxMathRow(children) };
  }

  function parseEnvironmentBody() {
    var children = [];
    while (pos < tokens.length) {
      if (peek().type === "command" && peek().name === "end") {
        pos += 1;
        skipMathSpaces();
        readRawGroup();
        break;
      }
      if (peek().type === "linebreak") { pos += 1; children.push({ type: "linebreak" }); continue; }
      if (peek().type === "space" || peek().type === "align" || peek().type === "close") { pos += 1; continue; }
      children.push(parseAtomWithNary());
    }
    return tbxMathRow(children);
  }

  function parseStructuredEnvironment(info) {
    var rows = [];
    var cells = [];
    var current = [];
    function finishCell() { cells.push(tbxMathRow(current)); current = []; }
    function finishRow() { finishCell(); rows.push(cells); cells = []; }
    while (pos < tokens.length) {
      var token = peek();
      if (token.type === "command" && token.name === "end") {
        pos += 1;
        skipMathSpaces();
        readRawGroup();
        break;
      }
      if (token.type === "linebreak") { pos += 1; finishRow(); continue; }
      if (token.type === "align") { pos += 1; finishCell(); continue; }
      if (token.type === "space" || token.type === "close") { pos += 1; continue; }
      if (token.type === "sup" || token.type === "sub") { pos += 1; continue; }
      current.push(parseAtomWithNary());
    }
    if (current.length || cells.length) finishRow();
    rows = rows.filter(function (row) {
      return row.some(function (cell) { return cell.children.length; });
    });
    return { type: "environment", name: info.name, left: info.left, right: info.right, align: info.align || "", rows: rows };
  }

  function parseCommand(token) {
    var name = token.name;
    pos += 1;
    if (name === "frac" || name === "dfrac" || name === "tfrac") {
      return { type: "frac", numerator: parseArgument(), denominator: parseArgument() };
    }
    if (name === "binom") {
      var top = parseArgument();
      var bottom = parseArgument();
      return { type: "fenced", left: "(", right: ")", children: tbxMathRow([{ type: "frac", numerator: top, denominator: bottom }]) };
    }
    if (name === "sqrt") {
      var degree = null;
      if (peek() && peek().type === "char" && peek().value === "[") {
        pos += 1;
        var degreeChildren = [];
        while (peek() && !(peek().type === "char" && peek().value === "]")) {
          if (peek().type === "space") { pos += 1; continue; }
          var degreeBefore = pos;
          degreeChildren.push(parseScripts(parseAtom()));
          if (pos === degreeBefore) break;
        }
        if (peek() && peek().type === "char" && peek().value === "]") pos += 1;
        degree = tbxMathRow(degreeChildren);
      }
      return { type: "sqrt", degree: degree, children: parseArgument() };
    }
    if (name === "left") return parseFenced();
    if (name === "right") return tbxMathRow([]);
    if (name === "begin") {
      skipMathSpaces();
      var envName = readRawGroup().trim();
      var envInfo = TBX_MATH_ENVIRONMENTS[envName];
      if (envInfo) {
        if (envName === "array" || envName === "alignat") {
          skipMathSpaces();
          if (peek() && peek().type === "open") readRawGroup();
        }
        return parseStructuredEnvironment({
          name: envName, left: envInfo.left, right: envInfo.right, align: envInfo.align
        });
      }
      return parseEnvironmentBody();
    }
    if (name === "end") { skipMathSpaces(); readRawGroup(); return tbxMathRow([]); }
    if (name === "text" || name === "textrm" || name === "textnormal" || name === "textsf" || name === "texttt" || name === "textbf" || name === "textit") {
      skipMathSpaces();
      return tbxMathTextNode(readRawGroup(), "text");
    }
    if (name === "operatorname") { skipMathSpaces(); return tbxMathTextNode(readRawGroup().trim(), "func"); }
    if (name === "pmod") {
      var modArg = parseArgument();
      return tbxMathRow([
        tbxMathTextNode("\u00A0", "space"),
        { type: "fenced", left: "(", right: ")", children: tbxMathRow([tbxMathTextNode("mod", "func"), tbxMathTextNode("\u00A0", "space"), modArg]) }
      ]);
    }
    if (name === "bmod" || name === "mod") {
      return tbxMathRow([
        tbxMathTextNode("\u00A0", "space"),
        tbxMathTextNode("mod", "func"),
        tbxMathTextNode("\u00A0", "space")
      ]);
    }
    if (name === "not") {
      var negated = parseAtom();
      if (negated.type === "text" && TBX_MATH_NEGATED[negated.value]) negated.value = TBX_MATH_NEGATED[negated.value];
      return negated;
    }
    if (TBX_MATH_ACCENTS[name]) return accentNode(name);
    if (name === "underline") return { type: "accent", accent: "_", combine: "\u0332", under: true, children: parseArgument() };
    if (TBX_MATH_STYLES[name]) return styleRow(parseArgument(), TBX_MATH_STYLES[name]);
    if (TBX_MATH_DROP_ARG[name]) {
      if (peek() && peek().type === "open") parseGroup();
      return tbxMathRow([]);
    }
    if (TBX_MATH_DROP[name]) return tbxMathRow([]);
    if (TBX_MATH_SPACES[name] !== undefined) return tbxMathTextNode(TBX_MATH_SPACES[name], "space");
    if (TBX_MATH_SUM_SYMBOLS[name]) return { type: "narysymbol", name: name, symbol: TBX_MATH_SUM_SYMBOLS[name] };
    if (TBX_MATH_GREEK[name]) return tbxMathTextNode(TBX_MATH_GREEK[name], "ident");
    if (TBX_MATH_OPERATORS[name]) return tbxMathSymbolNode(TBX_MATH_OPERATORS[name], "op");
    if (TBX_MATH_FUNCTIONS[name]) return tbxMathTextNode(name, "func");
    if (name === "mathop" || name === "mathbin" || name === "mathrel" || name === "mathord") return parseArgument();
    if (peek() && peek().type === "open") return parseGroup();
    return tbxMathTextNode(name, "func");
  }

  function parseAtom() {
    var token = peek();
    if (!token) return tbxMathRow([]);
    if (token.type === "open") return parseGroup();
    if (token.type === "char") {
      pos += 1;
      var variant = token.number ? "number" : (/^[A-Za-z\u0370-\u03FF]$/.test(token.value) ? "ident" : "op");
      return tbxMathTextNode(token.value, variant);
    }
    if (token.type === "space") { pos += 1; return tbxMathRow([]); }
    if (token.type === "linebreak") { pos += 1; return { type: "linebreak" }; }
    if (token.type === "command") return parseCommand(token);
    return tbxMathRow([]);
  }

  return parseSequence();
}

function tbxMathMlText(node) {
  var raw = node.value == null ? "" : String(node.value);
  if (node.variant === "text") {
    var leading = /^\s/.test(raw);
    var trailing = /\s$/.test(raw);
    var body = raw.replace(/^\s+|\s+$/g, "").replace(/ /g, "\u00A0");
    return (leading ? "<mtext>\u200B\u00A0</mtext>" : "") +
      "<mtext>" + tbxEscapeHtml(body) + "</mtext>" +
      (trailing ? "<mtext>\u00A0\u200B</mtext>" : "");
  }
  var value = tbxEscapeHtml(raw);
  if (node.variant === "number") return "<mn>" + value + "</mn>";
  if (node.variant === "space") return "<mtext>" + value + "</mtext>";
  if (node.variant === "func") {
    return '<mi' + (node.style && node.style !== "normal" ? ' mathvariant="' + node.style + '"' : ' mathvariant="normal"') + ">" + value + "</mi>";
  }
  if (node.variant === "ident") {
    return "<mi" + (node.style ? ' mathvariant="' + node.style + '"' : "") + ">" + value + "</mi>";
  }
  return "<mo>" + value + "</mo>";
}

function tbxMathMlNode(node, display) {
  if (!node) return "";
  if (node.type === "text") return tbxMathMlText(node);
  if (node.type === "space") return "<mtext>" + tbxEscapeHtml(node.value || " ") + "</mtext>";
  if (node.type === "linebreak") return '<mspace linebreak="newline"></mspace>';
  if (node.type === "row") return "<mrow>" + node.children.map(function (child) { return tbxMathMlNode(child, display); }).join("") + "</mrow>";
  if (node.type === "frac") {
    return "<mfrac>" + tbxMathMlNode(node.numerator, display) + tbxMathMlNode(node.denominator, display) + "</mfrac>";
  }
  if (node.type === "sqrt") {
    if (node.degree) return "<mroot>" + tbxMathMlNode(node.children, display) + tbxMathMlNode(node.degree, display) + "</mroot>";
    return "<msqrt>" + tbxMathMlNode(node.children, display) + "</msqrt>";
  }
  if (node.type === "sup") return "<msup>" + tbxMathMlNode(node.base, display) + tbxMathMlNode(node.script, display) + "</msup>";
  if (node.type === "sub") return "<msub>" + tbxMathMlNode(node.base, display) + tbxMathMlNode(node.script, display) + "</msub>";
  if (node.type === "subsup") {
    return "<msubsup>" + tbxMathMlNode(node.base, display) + tbxMathMlNode(node.sub, display) + tbxMathMlNode(node.sup, display) + "</msubsup>";
  }
  if (node.type === "nary") {
    var op = '<mo largeop="true">' + tbxEscapeHtml(node.symbol) + "</mo>";
    var sub = node.sub ? tbxMathMlNode(node.sub, display) : "";
    var sup = node.sup ? tbxMathMlNode(node.sup, display) : "";
    var limits = display && (node.name === "sum" || node.name === "prod" || node.name === "coprod");
    var tag = limits ? "munderover" : "msubsup";
    if (sub && sup) op = "<" + tag + ">" + op + sub + sup + "</" + tag + ">";
    else if (sub) op = "<" + (limits ? "munder" : "msub") + ">" + op + sub + "</" + (limits ? "munder" : "msub") + ">";
    else if (sup) op = "<" + (limits ? "mover" : "msup") + ">" + op + sup + "</" + (limits ? "mover" : "msup") + ">";
    return "<mrow>" + op + node.children.map(function (child) { return tbxMathMlNode(child, display); }).join("") + "</mrow>";
  }
  if (node.type === "environment") {
    var table = "<mtable" + (node.align ? ' columnalign="' + tbxEscapeHtml(node.align) + '"' : "") + ">" +
      node.rows.map(function (row) {
        return "<mtr>" + row.map(function (cell) { return "<mtd>" + tbxMathMlNode(cell, display) + "</mtd>"; }).join("") + "</mtr>";
      }).join("") + "</mtable>";
    var openFence = node.left ? '<mo fence="true" stretchy="true">' + tbxEscapeHtml(node.left) + "</mo>" : "";
    var closeFence = node.right ? '<mo fence="true" stretchy="true">' + tbxEscapeHtml(node.right) + "</mo>" : "";
    return "<mrow>" + openFence + table + closeFence + "</mrow>";
  }
  if (node.type === "fenced") {
    var open = node.left ? '<mo fence="true" stretchy="true">' + tbxEscapeHtml(node.left) + "</mo>" : "";
    var close = node.right ? '<mo fence="true" stretchy="true">' + tbxEscapeHtml(node.right) + "</mo>" : "";
    return "<mrow>" + open + tbxMathMlNode(node.children, display) + close + "</mrow>";
  }
  if (node.type === "accent") {
    var accentTag = node.under ? "munder" : "mover";
    var accentAttr = node.under ? "accentunder" : "accent";
    return "<" + accentTag + " " + accentAttr + '="true">' + tbxMathMlNode(node.children, display) +
      "<mo>" + tbxEscapeHtml(node.accent) + "</mo></" + accentTag + ">";
  }
  return "";
}

function tbxMathToMathML(tex, display) {
  try {
    var ast = tbxMathParse(tex);
    return '<math xmlns="http://www.w3.org/1998/Math/MathML" display="' + (display ? "block" : "inline") + '">' +
      tbxMathMlNode(tbxMathRow(ast), !!display) + "</math>";
  } catch (error) {
    return '<span class="tbx-math-fallback">' + tbxEscapeHtml(tex) + "</span>";
  }
}

function tbxMathEscapeAttribute(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function tbxMathReplaceHtml(html, items) {
  var output = String(html || "");
  (items || []).forEach(function (item, index) {
    var placeholder = tbxMathPlaceholder(item.display, index);
    var math = tbxMathToMathML(item.tex, item.display);
    if (item.display) {
      var blockRe = new RegExp("<p>\\s*" + placeholder + "\\s*</p>", "g");
      output = output.replace(blockRe, '<div class="tbx-math-block">' + math + "</div>");
    }
  });
  output = output.replace(/<[^>]+>/g, function (tag) {
    return tag.replace(/@@TBX-MATH-[A-Z0-9]+-([DI])-(\d+)@@/g, function (all, kind, index) {
      var item = items && items[Number(index)];
      return item ? tbxMathEscapeAttribute(tbxMathPlainText(item.tex)) : all;
    });
  });
  (items || []).forEach(function (item, index) {
    var placeholder = tbxMathPlaceholder(item.display, index);
    var math = tbxMathToMathML(item.tex, item.display);
    output = output.split(placeholder).join('<span class="tbx-math-inline">' + math + "</span>");
  });
  return output;
}

function tbxMathDocxRunNode(node, D) {
  var text = node.value == null ? " " : String(node.value);
  var textLike = node.variant === "text" || node.variant === "func" || node.variant === "space";
  var style = node.style || "";
  if (!textLike && !style) return [new D.MathRun(text)];
  var run = new D.ImportedXmlComponent("m:r");
  var props = new D.ImportedXmlComponent("m:rPr");
  if (textLike) props.push(new D.ImportedXmlComponent("m:nor", { "m:val": "1" }));
  if (style === "normal" || style === "italic" || style === "bold") {
    props.push(new D.ImportedXmlComponent("m:sty", { "m:val": style === "normal" ? "p" : (style === "bold" ? "b" : "i") }));
  } else if (style) {
    props.push(new D.ImportedXmlComponent("m:scr", { "m:val": style }));
  }
  run.push(props);
  var textNode = new D.ImportedXmlComponent("m:t", { "xml:space": "preserve" });
  textNode.push(textLike ? text.replace(/ /g, "\u00A0") : text);
  run.push(textNode);
  return [run];
}

function tbxMathDocxEnvironment(node, D) {
  if (!node.rows.length) return [new D.MathRun("\u200B")];
  var matrix = new D.ImportedXmlComponent("m:m");
  var max = 1;
  node.rows.forEach(function (row) { if (row.length > max) max = row.length; });
  var matrixProps = new D.ImportedXmlComponent("m:mPr");
  var columns = new D.ImportedXmlComponent("m:mcs");
  var column = new D.ImportedXmlComponent("m:mc");
  var columnProps = new D.ImportedXmlComponent("m:mcPr");
  columnProps.push(new D.ImportedXmlComponent("m:count", { "m:val": String(max) }));
  columnProps.push(new D.ImportedXmlComponent("m:mcJc", { "m:val": node.align === "left" ? "left" : "center" }));
  column.push(columnProps);
  columns.push(column);
  matrixProps.push(columns);
  matrix.push(matrixProps);
  node.rows.forEach(function (row) {
    var rowNode = new D.ImportedXmlComponent("m:mr");
    for (var column = 0; column < max; column += 1) {
      var cell = row[column] || tbxMathRow([]);
      var entry = new D.ImportedXmlComponent("m:e");
      var content = tbxMathDocxNode(cell, D);
      if (!content.length) content = [new D.MathRun("\u200B")];
      content.forEach(function (item) { entry.push(item); });
      rowNode.push(entry);
    }
    matrix.push(rowNode);
  });
  if (!node.left && !node.right) return [matrix];
  var delimiter = new D.ImportedXmlComponent("m:d");
  var props = new D.ImportedXmlComponent("m:dPr");
  props.push(new D.ImportedXmlComponent("m:begChr", { "m:val": node.left || "" }));
  props.push(new D.ImportedXmlComponent("m:endChr", { "m:val": node.right || "" }));
  props.push(new D.ImportedXmlComponent("m:grow", { "m:val": "1" }));
  delimiter.push(props);
  var base = new D.ImportedXmlComponent("m:e");
  base.push(matrix);
  delimiter.push(base);
  return [delimiter];
}

function tbxMathDocxNode(node, D) {
  if (!node) return [];
  if (node.type === "row") {
    var output = [];
    node.children.forEach(function (child) { output = output.concat(tbxMathDocxNode(child, D)); });
    return output;
  }
  if (node.type === "text" || node.type === "space") return tbxMathDocxRunNode(node, D);
  if (node.type === "linebreak") return [new D.MathRun("\u00A0")];
  if (node.type === "frac") {
    return [new D.MathFraction({ numerator: tbxMathDocxNode(node.numerator, D), denominator: tbxMathDocxNode(node.denominator, D) })];
  }
  if (node.type === "sqrt") {
    return [new D.MathRadical({
      children: tbxMathDocxNode(node.children, D),
      degree: node.degree ? tbxMathDocxNode(node.degree, D) : undefined
    })];
  }
  if (node.type === "sup") {
    return [new D.MathSuperScript({ children: tbxMathDocxNode(node.base, D), superScript: tbxMathDocxNode(node.script, D) })];
  }
  if (node.type === "sub") {
    return [new D.MathSubScript({ children: tbxMathDocxNode(node.base, D), subScript: tbxMathDocxNode(node.script, D) })];
  }
  if (node.type === "subsup") {
    return [new D.MathSubSuperScript({
      children: tbxMathDocxNode(node.base, D),
      subScript: tbxMathDocxNode(node.sub, D),
      superScript: tbxMathDocxNode(node.sup, D)
    })];
  }
  if (node.type === "nary") {
    var nary = new D.ImportedXmlComponent("m:nary");
    var naryProps = new D.ImportedXmlComponent("m:naryPr");
    naryProps.push(new D.ImportedXmlComponent("m:chr", { "m:val": node.symbol }));
    var overUnder = node.name === "sum" || node.name === "prod" || node.name === "coprod";
    naryProps.push(new D.ImportedXmlComponent("m:limLoc", { "m:val": overUnder ? "undOvr" : "subSup" }));
    if (!node.sub) naryProps.push(new D.ImportedXmlComponent("m:subHide", { "m:val": "1" }));
    if (!node.sup) naryProps.push(new D.ImportedXmlComponent("m:supHide", { "m:val": "1" }));
    nary.push(naryProps);
    if (node.sub) {
      var narySub = new D.ImportedXmlComponent("m:sub");
      tbxMathDocxNode(node.sub, D).forEach(function (item) { narySub.push(item); });
      nary.push(narySub);
    }
    if (node.sup) {
      var narySup = new D.ImportedXmlComponent("m:sup");
      tbxMathDocxNode(node.sup, D).forEach(function (item) { narySup.push(item); });
      nary.push(narySup);
    }
    var naryBody = new D.ImportedXmlComponent("m:e");
    var naryContent = tbxMathDocxNode(tbxMathRow(node.children), D);
    if (!naryContent.length) naryContent = [new D.MathRun("\u200B")];
    naryContent.forEach(function (item) { naryBody.push(item); });
    nary.push(naryBody);
    return [nary];
  }
  if (node.type === "environment") return tbxMathDocxEnvironment(node, D);
  if (node.type === "fenced") {
    var content = tbxMathDocxNode(node.children, D);
    if (!node.left && !node.right) return content;
    var delimiter = new D.ImportedXmlComponent("m:d");
    var delimiterProps = new D.ImportedXmlComponent("m:dPr");
    delimiterProps.push(new D.ImportedXmlComponent("m:begChr", { "m:val": node.left || "" }));
    delimiterProps.push(new D.ImportedXmlComponent("m:endChr", { "m:val": node.right || "" }));
    delimiterProps.push(new D.ImportedXmlComponent("m:grow", { "m:val": "1" }));
    delimiter.push(delimiterProps);
    var delimiterBody = new D.ImportedXmlComponent("m:e");
    if (!content.length) content = [new D.MathRun("\u200B")];
    content.forEach(function (item) { delimiterBody.push(item); });
    delimiter.push(delimiterBody);
    return [delimiter];
  }
  if (node.type === "accent") {
    var accContent = tbxMathDocxNode(node.children, D);
    if (!accContent.length) accContent = [new D.MathRun("\u200B")];
    if (node.combine === "\u0332" || node.accent === "\u203E") {
      var bar = new D.ImportedXmlComponent("m:bar");
      var barProps = new D.ImportedXmlComponent("m:barPr");
      barProps.push(new D.ImportedXmlComponent("m:pos", { "m:val": node.combine === "\u0332" ? "bot" : "top" }));
      bar.push(barProps);
      var barBody = new D.ImportedXmlComponent("m:e");
      accContent.forEach(function (item) { barBody.push(item); });
      bar.push(barBody);
      return [bar];
    }
    var accent = new D.ImportedXmlComponent("m:acc");
    var accentProps = new D.ImportedXmlComponent("m:accPr");
    accentProps.push(new D.ImportedXmlComponent("m:chr", { "m:val": node.combine || node.accent }));
    accent.push(accentProps);
    var accentBody = new D.ImportedXmlComponent("m:e");
    accContent.forEach(function (item) { accentBody.push(item); });
    accent.push(accentBody);
    return [accent];
  }
  return [];
}

function tbxMathDocxNodes(tex, D) {
  return tbxMathDocxNode(tbxMathRow(tbxMathParse(tex)), D || window.docx);
}

function tbxMathPlainText(tex) {
  var ast;
  try { ast = tbxMathParse(tex); } catch (error) { return String(tex || ""); }
  function walk(node) {
    if (!node) return "";
    if (node.type === "text" || node.type === "space") return node.value || "";
    if (node.type === "linebreak") return " ";
    if (node.type === "row") return node.children.map(walk).join("");
    if (node.type === "frac") return "(" + walk(node.numerator) + ")/(" + walk(node.denominator) + ")";
    if (node.type === "sqrt") return "√(" + walk(node.children) + ")";
    if (node.type === "sup") return walk(node.base) + "^(" + walk(node.script) + ")";
    if (node.type === "sub") return walk(node.base) + "_(" + walk(node.script) + ")";
    if (node.type === "subsup") return walk(node.base) + "_(" + walk(node.sub) + ")^(" + walk(node.sup) + ")";
    if (node.type === "nary") {
      return node.symbol + (node.sub ? "_(" + walk(node.sub) + ")" : "") + (node.sup ? "^(" + walk(node.sup) + ")" : "") + " " + walk(tbxMathRow(node.children));
    }
    if (node.type === "environment") {
      return node.left + node.rows.map(function (row) { return row.map(walk).join(" "); }).join("; ") + node.right;
    }
    if (node.type === "fenced") return node.left + walk(node.children) + node.right;
    if (node.type === "accent") return walk(node.children);
    return "";
  }
  return walk(tbxMathRow(ast));
}
