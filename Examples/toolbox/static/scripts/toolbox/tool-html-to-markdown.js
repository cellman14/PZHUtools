/* HTML → Markdown：上传 .html 或粘贴源码 */
(function () {
  function tbxRenderHtmlTool(host) {
    host.innerHTML =
      '<label class="toolbox-dropzone" id="tbx-html-dropzone" for="tbx-html-file">' +
      '<img class="toolbox-dropzone-art" src="/tools/pzhutools/toolbox/theme/toolbox/toolbox-dropzone.webp" alt="" width="104" height="80" loading="lazy" decoding="async" />' +
      '<strong>拖入 .html 或点击选择</strong>' +
      '<span>也可以在下方粘贴 HTML 源码</span>' +
      '<input id="tbx-html-file" type="file" accept=".html,.htm,text/html" hidden />' +
      '</label>' +
      '<div class="toolbox-file-row" id="tbx-html-file-row" hidden></div>' +
      '<div class="toolbox-field" style="margin-top:10px"><span>或粘贴 HTML 源码（片段或整页均可）</span>' +
      '<textarea id="tbx-html-source" rows="8" placeholder="&lt;h1&gt;标题&lt;/h1&gt;&lt;p&gt;正文…&lt;/p&gt;" spellcheck="false"></textarea></div>' +
      '<div class="toolbox-options">' +
      '<label class="toolbox-field"><span>文本编码</span><select id="tbx-html-encoding">' +
      '<option value="auto">自动检测（BOM / meta charset）</option><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option>' +
      '</select></label>' +
      '<p class="toolbox-note">会移除脚本、样式和隐藏内容；保留标题、列表、表格、代码块、链接与图片地址。</p>' +
      '</div>' +
      '<div class="toolbox-actions"><button class="primary-button" id="tbx-html-run" type="button">转换为 Markdown</button>' +
      '<button class="outline-button" id="tbx-html-clear" type="button">清空</button></div>' +
      '<p class="toolbox-status" id="tbx-html-status" role="status" hidden></p>';

    var source = $("tbx-html-source");
    var status = $("tbx-html-status");
    var fileRow = $("tbx-html-file-row");
    var encoding = $("tbx-html-encoding");
    var currentFile = null;
    var fileText = "";
    var result = tbxCreateMarkdownResult(host);

    function convert() {
      var pasted = source.value.trim();
      var html = pasted || fileText;
      if (!html.trim()) {
        tbxSetStatus(status, "请先选择 .html 文件或粘贴 HTML 源码。", "error");
        result.hide();
        return;
      }
      tbxSetStatus(status, "正在转换…");
      $("tbx-html-run").disabled = true;
      tbxHtmlToMarkdown(html).then(function (markdown) {
        if (!markdown.trim()) {
          result.hide();
          tbxSetStatus(status, "没有找到可转换的正文内容。", "warning");
          return;
        }
        var filename = (currentFile ? tbxBaseName(currentFile.name) : "粘贴网页-" + tbxStamp()) + ".md";
        result.show(markdown, filename);
        tbxSetStatus(status, "已转换为 Markdown（" + markdown.split("\n").length + " 行）。");
      }).catch(function (error) {
        tbxSetStatus(status, error.message || "转换失败。", "error");
      }).then(function () {
        $("tbx-html-run").disabled = false;
      });
    }

    function readFile(files) {
      var file = files[0];
      var error = tbxValidateFile(file, ".html,.htm", TBX_LIMITS.text);
      if (error) {
        tbxSetStatus(status, error, "error");
        return;
      }
      currentFile = file;
      fileText = "";
      source.value = "";
      tbxSetFileRow(fileRow, file, function () {
        currentFile = null;
        fileText = "";
        tbxSetFileRow(fileRow, null);
        tbxSetStatus(status, "");
      });
      tbxSetStatus(status, "正在读取 " + file.name + "…");
      tbxReadHtmlText(file, encoding.value).then(function (text) {
        fileText = text;
        tbxSetStatus(status, "已读取 " + file.name + "，共 " + text.length + " 个字符。");
      }).catch(function (error) {
        tbxSetStatus(status, error.message, "error");
      });
    }

    source.addEventListener("input", function () {
      if (!source.value.trim()) return;
      fileText = "";
      currentFile = null;
      tbxSetFileRow(fileRow, null);
    });

    tbxBindDropzone($("tbx-html-dropzone"), $("tbx-html-file"), readFile);
    $("tbx-html-run").addEventListener("click", convert);
    $("tbx-html-clear").addEventListener("click", function () {
      source.value = "";
      fileText = "";
      currentFile = null;
      tbxSetFileRow(fileRow, null);
      result.hide();
      tbxSetStatus(status, "");
    });
  }

  tbxRegisterTool({
    id: "html-to-markdown",
    name: "HTML 转 Markdown",
    summary: "清理脚本与样式，保留结构。",
    category: "to-markdown",
    icon: "icon-code",
    art: "/tools/pzhutools/toolbox/theme/toolbox/tool-html-to-md.webp",
    inputLabel: "HTML",
    outputLabel: "Markdown (.md)",
    keywords: ["html", "htm", "网页", "源码", "markdown"],
    note: "移除脚本、样式和隐藏内容。",
    accept: ".html,.htm",
    maxBytes: TBX_LIMITS.text,
    renderSingle: tbxRenderHtmlTool,
    batch: {
      accept: ".html,.htm",
      maxBytes: TBX_LIMITS.text,
      hint: "支持 .html / .htm，可多选；单个文件不超过 5 MB",
      options: function () {
        return '<label class="toolbox-field"><span>文本编码</span><select id="tbx-html-batch-encoding">' +
          '<option value="auto">自动检测</option><option value="utf-8">UTF-8</option><option value="gb18030">GB18030 / GBK</option></select></label>';
      },
      readOptions: function (root) {
        return { encoding: root.querySelector("#tbx-html-batch-encoding").value };
      },
      convert: function (file, options) {
        if (file.size > TBX_LIMITS.text) throw new Error(file.name + " 超过 5 MB 文本上限。");
        return tbxReadHtmlText(file, options.encoding).then(function (html) {
          if (!html.trim()) throw new Error(file.name + " 是空文件。");
          return tbxHtmlToMarkdown(html).then(function (markdown) {
            if (!markdown.trim()) throw new Error(file.name + " 中没有可转换的正文。");
            return {
              files: [{ name: tbxBaseName(file.name) + ".md", blob: new Blob([markdown], { type: TBX_MD_MIME }) }]
            };
          });
        });
      }
    }
  });
}());
