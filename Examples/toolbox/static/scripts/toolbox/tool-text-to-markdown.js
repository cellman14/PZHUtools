/* TXT → Markdown：无第三方转换依赖，可选标题识别与行首转义 */
(function () {
  function tbxTextCanBeHeading(line, first) {
    var text = String(line || "").trim();
    if (!text || text.length > (first ? 40 : 30)) return false;
    if (/[。！？.!?；;：:，,、]$/.test(text)) return false;
    if (/^(?:[-*+>#]|\d+[.)]|!\[|\[|`|~|\|)/.test(text)) return false;
    return true;
  }

  function tbxTextEscapeLine(line) {
    return line
      .replace(/^(\s*)([#>*+\-]|!\[|\[|`{1,3}|~{1,3}|\|)/, function (match, space, symbol) {
        return space + "\\" + symbol;
      })
      .replace(/^(\s*\d+)([.)])(?=\s)/, function (match, prefix, symbol) {
        return prefix + "\\" + symbol;
      });
  }

  function tbxTextToMarkdown(text, options) {
    var opts = options || {};
    var source = String(text == null ? "" : text)
      .replace(/^\uFEFF/, "")
      .replace(/\r\n?/g, "\n")
      .replace(/\u0000/g, "");
    var blocks = source.split(/\n{2,}/).map(function (block) {
      return block.replace(/[ \t]+$/gm, "").replace(/^\n+|\n+$/g, "");
    }).filter(function (block) { return !!block.trim(); });
    var output = [];
    blocks.forEach(function (block, index) {
      var lines = block.split("\n");
      if (opts.autoHeading && lines.length === 1 && tbxTextCanBeHeading(lines[0], index === 0)) {
        output.push((index === 0 ? "# " : "## ") + lines[0].trim());
        return;
      }
      output.push(lines.map(function (line) {
        return opts.escapeMarkdown ? tbxTextEscapeLine(line) : line;
      }).join("  \n"));
    });
    return tbxCleanMarkdown(output.join("\n\n"));
  }

  function tbxRenderTxtTool(host) {
    host.innerHTML =
      '<label class="toolbox-dropzone" id="tbx-txt-dropzone" for="tbx-txt-file">' +
      '<img class="toolbox-dropzone-art" src="/tools/pzhutools/toolbox/theme/toolbox/toolbox-dropzone.webp" alt="" width="104" height="80" loading="lazy" decoding="async" />' +
      '<strong>拖入 .txt 或点击选择</strong>' +
      '<span>也可以在下方直接粘贴文本</span>' +
      '<input id="tbx-txt-file" type="file" accept=".txt,.text,text/plain" hidden />' +
      '</label>' +
      '<div class="toolbox-file-row" id="tbx-txt-file-row" hidden></div>' +
      '<div class="toolbox-field" style="margin-top:10px"><span>文本内容</span>' +
      '<textarea id="tbx-txt-source" rows="8" placeholder="在这里粘贴纯文本…" spellcheck="false"></textarea></div>' +
      '<div class="toolbox-options">' +
      '<label class="toolbox-check"><input id="tbx-txt-auto-heading" type="checkbox" /><span><strong>自动识别标题</strong><br />首个短行转为 H1，空行分隔的短行转为 H2。</span></label>' +
      '<label class="toolbox-check"><input id="tbx-txt-escape" type="checkbox" /><span><strong>转义 Markdown 行首符号</strong><br />避免正文里的 #、-、* 被当成 Markdown 语法。</span></label>' +
      '<label class="toolbox-field"><span>文本编码</span><select id="tbx-txt-encoding">' +
      '<option value="auto">自动检测（BOM / UTF-8）</option><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option>' +
      '</select></label>' +
      '</div>' +
      '<div class="toolbox-actions"><button class="primary-button" id="tbx-txt-run" type="button">转换为 Markdown</button>' +
      '<button class="outline-button" id="tbx-txt-clear" type="button">清空</button></div>' +
      '<p class="toolbox-status" id="tbx-txt-status" role="status" hidden></p>';

    var source = $("tbx-txt-source");
    var status = $("tbx-txt-status");
    var fileRow = $("tbx-txt-file-row");
    var encoding = $("tbx-txt-encoding");
    var autoHeading = $("tbx-txt-auto-heading");
    var escapeMarkdown = $("tbx-txt-escape");
    var currentFile = null;
    var result = tbxCreateMarkdownResult(host);

    function convert() {
      var text = source.value;
      if (!text.trim()) {
        tbxSetStatus(status, "请先选择 .txt 文件或粘贴文本。", "error");
        result.hide();
        return;
      }
      var markdown = tbxTextToMarkdown(text, {
        autoHeading: autoHeading.checked,
        escapeMarkdown: escapeMarkdown.checked
      });
      var filename = (currentFile ? tbxBaseName(currentFile.name) : "粘贴文本-" + tbxStamp()) + ".md";
      result.show(markdown, filename);
      tbxSetStatus(status, "已转换为 Markdown（" + markdown.split("\n").length + " 行）。");
    }

    function readFile(files) {
      var file = files[0];
      var error = tbxValidateFile(file, ".txt,.text", TBX_LIMITS.text);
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
      tbxSetStatus(status, "正在读取 " + file.name + "…");
      tbxReadText(file, encoding.value).then(function (text) {
        source.value = text;
        tbxSetStatus(status, "已读取 " + file.name + "，共 " + text.length + " 个字符。");
        convert();
      }).catch(function (error) {
        tbxSetStatus(status, error.message, "error");
      });
    }

    tbxBindDropzone($("tbx-txt-dropzone"), $("tbx-txt-file"), readFile);
    $("tbx-txt-run").addEventListener("click", convert);
    $("tbx-txt-clear").addEventListener("click", function () {
      source.value = "";
      currentFile = null;
      tbxSetFileRow(fileRow, null);
      result.hide();
      tbxSetStatus(status, "");
    });
  }

  tbxRegisterTool({
    id: "text-to-markdown",
    name: "TXT 转 Markdown",
    summary: "自动识别标题与编码。",
    category: "to-markdown",
    icon: "icon-code",
    art: "/tools/pzhutools/toolbox/theme/toolbox/tool-txt-to-md.webp",
    inputLabel: "TXT",
    outputLabel: "Markdown (.md)",
    keywords: ["txt", "text", "纯文本", "文本", "markdown"],
    note: "支持 UTF-8 与 GB18030。",
    accept: ".txt,.text",
    maxBytes: TBX_LIMITS.text,
    renderSingle: tbxRenderTxtTool,
    batch: {
      accept: ".txt,.text",
      maxBytes: TBX_LIMITS.text,
      hint: "支持 .txt，可多选；单个文件不超过 5 MB",
      options: function () {
        return '<label class="toolbox-field"><span>文本编码</span><select id="tbx-txt-batch-encoding">' +
          '<option value="auto">自动检测</option><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option></select></label>' +
          '<label class="toolbox-check"><input id="tbx-txt-batch-auto" type="checkbox" /><span><strong>自动识别标题</strong><br />短行转 H1 / H2。</span></label>' +
          '<label class="toolbox-check"><input id="tbx-txt-batch-escape" type="checkbox" /><span><strong>转义行首符号</strong><br />保护 #、-、* 等。</span></label>';
      },
      readOptions: function (root) {
        return {
          encoding: root.querySelector("#tbx-txt-batch-encoding").value,
          autoHeading: root.querySelector("#tbx-txt-batch-auto").checked,
          escapeMarkdown: root.querySelector("#tbx-txt-batch-escape").checked
        };
      },
      convert: function (file, options) {
        if (file.size > TBX_LIMITS.text) throw new Error(file.name + " 超过 5 MB 文本上限。");
        return tbxReadText(file, options.encoding).then(function (text) {
          if (!text.trim()) throw new Error(file.name + " 是空文件。");
          var markdown = tbxTextToMarkdown(text, options);
          return {
            files: [{ name: tbxBaseName(file.name) + ".md", blob: new Blob([markdown], { type: TBX_MD_MIME }) }]
          };
        });
      }
    }
  });
}());
