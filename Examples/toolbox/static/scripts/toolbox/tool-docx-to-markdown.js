/* Word (.docx) → Markdown：mammoth 转 HTML，再经 Turndown 转 Markdown */
(function () {
  function tbxDocxConvertImage(skipped) {
    if (!skipped) {
      return window.mammoth.images.imgElement(function (image) {
        return image.read("base64").then(function (data) {
          return { src: "data:" + image.contentType + ";base64," + data };
        });
      });
    }
    return window.mammoth.images.imgElement(function () {
      skipped.count += 1;
      return Promise.resolve({ src: "" });
    });
  }

  function tbxDocxToMarkdown(file, options) {
    var opts = options || {};
    if (tbxFileExtension(file.name) === "doc") {
      return Promise.reject(new Error("不支持旧版 .doc，请先用 Word 另存为 .docx。"));
    }
    return tbxLoadVendor(["mammoth", "dompurify", "turndown", "turndownGfm"]).then(function () {
      return tbxReadArrayBuffer(file);
    }).then(function (buffer) {
      var skipped = { count: 0 };
      var conversion = { convertImage: tbxDocxConvertImage(opts.preserveImages ? null : skipped) };
      return window.mammoth.convertToHtml({ arrayBuffer: buffer }, conversion).then(function (result) {
        var html = String(result.value || "");
        if (!opts.preserveImages) html = html.replace(/<img\b[^>]*>/gi, "");
        return tbxHtmlToMarkdown(html).then(function (markdown) {
          var warnings = (result.messages || []).filter(function (message) { return message.type === "warning"; });
          return { markdown: markdown, skipped: skipped.count, warnings: warnings };
        });
      });
    }).catch(function (error) {
      if (error && /工具箱组件加载失败/.test(error.message || "")) throw error;
      throw new Error("无法读取 Word 文件，可能已损坏或不是 .docx。");
    });
  }

  function tbxDocxResultMessage(result) {
    var notes = [];
    if (result.skipped) notes.push("已跳过 " + result.skipped + " 张图片");
    if (result.warnings.length) notes.push(result.warnings.length + " 条 Word 结构提示");
    return notes.length ? "；" + notes.join("，") : "";
  }

  function tbxRenderDocxTool(host) {
    host.innerHTML =
      '<label class="toolbox-dropzone" id="tbx-docx-dropzone" for="tbx-docx-file">' +
      '<img class="toolbox-dropzone-art" src="/tools/pzhutools/toolbox/theme/toolbox/toolbox-dropzone.webp" alt="" width="104" height="80" loading="lazy" decoding="async" />' +
      '<strong>拖入 .docx 或点击选择</strong>' +
      '<span>旧版 .doc 请先用 Word 另存为 .docx</span>' +
      '<input id="tbx-docx-file" type="file" accept=".docx" hidden />' +
      '</label>' +
      '<div class="toolbox-file-row" id="tbx-docx-file-row" hidden></div>' +
      '<div class="toolbox-options">' +
      '<label class="toolbox-check"><input id="tbx-docx-images" type="checkbox" /><span><strong>保留图片为 base64</strong><br />图片会内嵌进 Markdown，文件可能显著变大。</span></label>' +
      '</div>' +
      '<div class="toolbox-actions"><button class="primary-button" id="tbx-docx-run" type="button">转换为 Markdown</button>' +
      '<button class="outline-button" id="tbx-docx-clear" type="button">清空</button></div>' +
      '<p class="toolbox-status" id="tbx-docx-status" role="status" hidden></p>';

    var status = $("tbx-docx-status");
    var fileRow = $("tbx-docx-file-row");
    var images = $("tbx-docx-images");
    var currentFile = null;
    var result = tbxCreateMarkdownResult(host);

    function run() {
      if (!currentFile) {
        tbxSetStatus(status, "请先选择一个 .docx 文件。", "error");
        return;
      }
      if (currentFile.size > TBX_LIMITS.file) {
        tbxSetStatus(status, "文件超过 25 MB 上限。", "error");
        return;
      }
      $("tbx-docx-run").disabled = true;
      tbxSetStatus(status, "正在转换 " + currentFile.name + "…");
      tbxDocxToMarkdown(currentFile, { preserveImages: images.checked }).then(function (output) {
        if (!output.markdown.trim()) {
          result.hide();
          tbxSetStatus(status, "没有提取到正文内容。", "warning");
          return;
        }
        result.show(output.markdown, tbxBaseName(currentFile.name) + ".md");
        tbxSetStatus(status, "已转换为 Markdown（" + output.markdown.split("\n").length + " 行）" + tbxDocxResultMessage(output) + "。");
      }).catch(function (error) {
        tbxSetStatus(status, error.message || "转换失败。", "error");
      }).then(function () {
        $("tbx-docx-run").disabled = false;
      });
    }

    tbxBindDropzone($("tbx-docx-dropzone"), $("tbx-docx-file"), function (files) {
      var file = files[0];
      var error = tbxValidateFile(file, ".docx", TBX_LIMITS.file);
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
    $("tbx-docx-run").addEventListener("click", run);
    $("tbx-docx-clear").addEventListener("click", function () {
      currentFile = null;
      tbxSetFileRow(fileRow, null);
      result.hide();
      tbxSetStatus(status, "");
    });
  }

  tbxRegisterTool({
    id: "docx-to-markdown",
    name: "Word 转 Markdown",
    summary: "保留标题、列表、表格与链接。",
    category: "to-markdown",
    icon: "icon-doc",
    art: "/tools/pzhutools/toolbox/theme/toolbox/tool-word-to-md.webp",
    inputLabel: "Word (.docx)",
    outputLabel: "Markdown (.md)",
    keywords: ["word", "docx", "doc", "文档", "markdown"],
    note: "图片默认跳过；旧版 .doc 请另存为 .docx。",
    accept: ".docx",
    maxBytes: TBX_LIMITS.file,
    renderSingle: tbxRenderDocxTool,
    batch: {
      accept: ".docx",
      maxBytes: TBX_LIMITS.file,
      hint: "支持 .docx，可多选；单个文件不超过 25 MB",
      options: function () {
        return '<label class="toolbox-check"><input id="tbx-docx-batch-images" type="checkbox" /><span><strong>保留图片为 base64</strong><br />输出文件可能显著变大。</span></label>';
      },
      readOptions: function (root) {
        return { preserveImages: root.querySelector("#tbx-docx-batch-images").checked };
      },
      convert: function (file, options) {
        if (tbxFileExtension(file.name) === "doc") throw new Error(file.name + " 是旧版 .doc，请先另存为 .docx。");
        return tbxDocxToMarkdown(file, options).then(function (output) {
          if (!output.markdown.trim()) throw new Error(file.name + " 中没有提取到正文。");
          return {
            files: [{ name: tbxBaseName(file.name) + ".md", blob: new Blob([output.markdown], { type: TBX_MD_MIME }) }],
            message: tbxDocxResultMessage(output).replace(/^；/, "")
          };
        });
      }
    }
  });
}());
