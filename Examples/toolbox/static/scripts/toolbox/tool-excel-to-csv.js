/* Excel → CSV：SheetJS 读取工作簿，逐个工作表导出 CSV 或打包 ZIP */
(function () {
  function tbxXlsxSafePart(value) {
    return String(value == null ? "" : value)
      .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
      .replace(/^\s+|\s+$/g, "") || "sheet";
  }

  function tbxXlsxSheetHidden(workbook, name) {
    var meta = workbook.Workbook && workbook.Workbook.Sheets;
    if (!meta) return false;
    for (var i = 0; i < meta.length; i += 1) {
      if (meta[i] && meta[i].name === name) return !!meta[i].Hidden;
    }
    var index = workbook.SheetNames.indexOf(name);
    return index >= 0 && meta[index] ? !!meta[index].Hidden : false;
  }

  function tbxXlsxVisibleSheets(workbook, includeHidden) {
    return workbook.SheetNames.filter(function (name) {
      return includeHidden || !tbxXlsxSheetHidden(workbook, name);
    });
  }

  function tbxXlsxDelimiter(value) {
    return value === "tab" ? "\t" : (value === ";" ? ";" : ",");
  }

  function tbxXlsxCsvCell(value, delimiter, preventFormula) {
    var text = value == null ? "" : String(value);
    if (preventFormula && /^[=+\-@]/.test(text)) text = "'" + text;
    if (text === "") return "";
    var quote = text.indexOf(delimiter) >= 0 || /[\r\n"]/.test(text) || /^\s|\s$/.test(text);
    return quote ? '"' + text.replace(/"/g, '""') + '"' : text;
  }

  function tbxXlsxSheetToCsv(sheet, options) {
    var opts = options || {};
    var delimiter = tbxXlsxDelimiter(opts.delimiter);
    var rows = window.XLSX.utils.sheet_to_json(sheet, { header: 1, raw: false, defval: "", blankrows: false });
    return rows.map(function (row) {
      return row.map(function (cell) {
        return tbxXlsxCsvCell(cell, delimiter, opts.preventFormula);
      }).join(delimiter);
    }).join("\r\n");
  }

  function tbxXlsxCsvBlob(text, encoding) {
    var prefix = encoding === "utf-8" ? "" : "\uFEFF";
    return new Blob([prefix + text], { type: "text/csv;charset=utf-8" });
  }

  function tbxXlsxReadWorkbook(file) {
    return tbxLoadVendor(["xlsx"]).then(function () {
      return tbxReadArrayBuffer(file);
    }).then(function (buffer) {
      var bytes = new Uint8Array(buffer);
      var isZip = bytes[0] === 0x50 && bytes[1] === 0x4B && bytes[2] === 0x03 && bytes[3] === 0x04;
      var isOle = bytes[0] === 0xD0 && bytes[1] === 0xCF && bytes[2] === 0x11 && bytes[3] === 0xE0;
      if (!isZip && !isOle) throw new Error("无法读取 Excel 文件，可能已损坏或不是 .xlsx / .xls。");
      var workbook;
      try {
        workbook = window.XLSX.read(bytes, { type: "array", cellDates: true });
      } catch (error) {
        throw new Error("无法读取 Excel 文件，可能已损坏或受密码保护。");
      }
      if (!workbook || !workbook.SheetNames || !workbook.SheetNames.length) {
        throw new Error("没有找到工作表。");
      }
      return workbook;
    });
  }

  function tbxXlsxSheetStats(sheet) {
    var stats = { formulas: 0, uncached: 0, merges: 0 };
    if (!sheet) return stats;
    stats.merges = sheet["!merges"] ? sheet["!merges"].length : 0;
    if (!sheet["!ref"]) return stats;
    var range = window.XLSX.utils.decode_range(sheet["!ref"]);
    var cells = (range.e.r - range.s.r + 1) * (range.e.c - range.s.c + 1);
    if (cells > 200000) return stats;
    for (var row = range.s.r; row <= range.e.r; row += 1) {
      for (var col = range.s.c; col <= range.e.c; col += 1) {
        var cell = sheet[window.XLSX.utils.encode_cell({ r: row, c: col })];
        if (!cell || !cell.f) continue;
        stats.formulas += 1;
        if (cell.v == null || cell.v === "") stats.uncached += 1;
      }
    }
    return stats;
  }

  function tbxXlsxWorkbookFiles(workbook, baseName, options) {
    var opts = options || {};
    var names = tbxXlsxVisibleSheets(workbook, opts.includeHidden);
    var hiddenTotal = workbook.SheetNames.length - tbxXlsxVisibleSheets(workbook, false).length;
    if (!names.length) throw new Error("工作簿中没有可导出的工作表。");
    var multi = names.length > 1;
    var files = names.map(function (name) {
      var csv = tbxXlsxSheetToCsv(workbook.Sheets[name], opts);
      return {
        name: multi ? baseName + "/" + name + ".csv" : baseName + ".csv",
        blob: tbxXlsxCsvBlob(csv, opts.encoding)
      };
    });
    var formula = 0;
    var uncached = 0;
    var merges = 0;
    names.forEach(function (name) {
      var stats = tbxXlsxSheetStats(workbook.Sheets[name]);
      formula += stats.formulas;
      uncached += stats.uncached;
      merges += stats.merges;
    });
    var notes = ["导出 " + names.length + " 个工作表"];
    if (!opts.includeHidden && hiddenTotal) notes.push("跳过 " + hiddenTotal + " 个隐藏工作表");
    if (formula) notes.push(formula + " 个公式按计算值导出");
    if (uncached) notes.push(uncached + " 个公式没有缓存值（导出为空）");
    if (merges) notes.push(merges + " 处合并单元格只保留左上角值");
    return { files: files, message: notes.join("；") + "。", sheetCount: names.length };
  }

  function tbxXlsxBuildResult(host) {
    var section = document.createElement("div");
    section.className = "toolbox-result";
    section.hidden = true;
    section.innerHTML =
      '<div class="toolbox-result-head"><strong>CSV 预览（前 200 行）</strong><div class="toolbox-result-actions">' +
      '<button class="outline-button" type="button" data-tbx-xlsx="copy">复制 CSV</button>' +
      '<button class="primary-button" type="button" data-tbx-xlsx="download">下载 CSV</button>' +
      '</div></div><pre class="toolbox-code-preview"></pre><p class="toolbox-inline-note"></p>';
    host.appendChild(section);
    var pre = section.querySelector("pre");
    var note = section.querySelector(".toolbox-inline-note");
    var current = { text: "", filename: "sheet.csv", encoding: "bom" };
    section.querySelector('[data-tbx-xlsx="copy"]').addEventListener("click", function () {
      tbxCopyText(current.text).then(function () { showToast("CSV 已复制"); }).catch(function (error) { showToast(error.message); });
    });
    section.querySelector('[data-tbx-xlsx="download"]').addEventListener("click", function () {
      if (!current.text) return;
      tbxDownload(tbxXlsxCsvBlob(current.text, current.encoding), current.filename);
    });
    return {
      section: section,
      show: function (text, filename, encoding, noteText) {
        current.text = text;
        current.filename = filename;
        current.encoding = encoding;
        var lines = text ? text.split("\r\n") : [];
        pre.textContent = lines.slice(0, 200).join("\n") + (lines.length > 200 ? "\n…（共 " + lines.length + " 行，完整内容请下载）" : "");
        note.textContent = noteText || "";
        section.hidden = false;
      },
      hide: function () {
        section.hidden = true;
        current.text = "";
        pre.textContent = "";
        note.textContent = "";
      }
    };
  }

  function tbxRenderXlsxTool(host) {
    host.innerHTML =
      '<label class="toolbox-dropzone" id="tbx-xlsx-dropzone" for="tbx-xlsx-file">' +
      '<img class="toolbox-dropzone-art" src="/tools/pzhutools/toolbox/theme/toolbox/toolbox-dropzone.webp" alt="" width="104" height="80" loading="lazy" decoding="async" />' +
      '<strong>拖入 Excel 或点击选择</strong>' +
      '<span>读取后可以选择工作表并导出 CSV</span>' +
      '<input id="tbx-xlsx-file" type="file" accept=".xlsx,.xls" hidden />' +
      '</label>' +
      '<div class="toolbox-file-row" id="tbx-xlsx-file-row" hidden></div>' +
      '<div class="toolbox-options">' +
      '<label class="toolbox-field" id="tbx-xlsx-sheet-field" hidden><span>工作表</span><select id="tbx-xlsx-sheet"></select></label>' +
      '<label class="toolbox-field"><span>分隔符</span><select id="tbx-xlsx-delimiter">' +
      '<option value=",">逗号（,）</option><option value="tab">制表符（Tab）</option><option value=";">分号（;）</option></select></label>' +
      '<label class="toolbox-field"><span>CSV 编码</span><select id="tbx-xlsx-encoding">' +
      '<option value="bom">UTF-8（带 BOM，Excel 直接打开）</option><option value="utf-8">UTF-8（无 BOM）</option></select></label>' +
      '<label class="toolbox-check"><input id="tbx-xlsx-hidden" type="checkbox" /><span><strong>包含隐藏工作表</strong><br />默认只导出可见工作表。</span></label>' +
      '<label class="toolbox-check"><input id="tbx-xlsx-formula-guard" type="checkbox" /><span><strong>防公式注入</strong><br />给以 = + - @ 开头的单元格加前缀 ' + "'" + '。</span></label>' +
      '</div>' +
      '<div class="toolbox-actions"><button class="primary-button" id="tbx-xlsx-run" type="button" disabled>转换当前工作表</button>' +
      '<button class="outline-button" id="tbx-xlsx-all" type="button" disabled>全部工作表 → ZIP</button>' +
      '<button class="outline-button" id="tbx-xlsx-clear" type="button">清空</button></div>' +
      '<p class="toolbox-status" id="tbx-xlsx-status" role="status" hidden></p>';
    var result = tbxXlsxBuildResult(host);

    var status = $("tbx-xlsx-status");
    var fileRow = $("tbx-xlsx-file-row");
    var sheetField = $("tbx-xlsx-sheet-field");
    var sheetSelect = $("tbx-xlsx-sheet");
    var currentFile = null;
    var workbook = null;

    function readOptions() {
      return {
        delimiter: $("tbx-xlsx-delimiter").value,
        encoding: $("tbx-xlsx-encoding").value,
        includeHidden: $("tbx-xlsx-hidden").checked,
        preventFormula: $("tbx-xlsx-formula-guard").checked
      };
    }

    function resetWorkbook() {
      workbook = null;
      currentFile = null;
      sheetSelect.innerHTML = "";
      sheetField.hidden = true;
      $("tbx-xlsx-run").disabled = true;
      $("tbx-xlsx-all").disabled = true;
      tbxSetFileRow(fileRow, null);
      result.hide();
    }

    function loadFile(files) {
      var file = files[0];
      var error = tbxValidateFile(file, ".xlsx,.xls", TBX_LIMITS.file);
      if (error) {
        tbxSetStatus(status, error, "error");
        return;
      }
      currentFile = file;
      workbook = null;
      sheetField.hidden = true;
      $("tbx-xlsx-run").disabled = true;
      $("tbx-xlsx-all").disabled = true;
      result.hide();
      tbxSetFileRow(fileRow, file, function () {
        resetWorkbook();
        tbxSetStatus(status, "");
      });
      tbxSetStatus(status, "正在读取 " + file.name + "…");
      tbxXlsxReadWorkbook(file).then(function (loaded) {
        workbook = loaded;
        sheetSelect.innerHTML = "";
        loaded.SheetNames.forEach(function (name) {
          var option = document.createElement("option");
          option.value = name;
          option.textContent = name + (tbxXlsxSheetHidden(loaded, name) ? "（隐藏）" : "");
          sheetSelect.appendChild(option);
        });
        var firstVisible = tbxXlsxVisibleSheets(loaded, false)[0];
        if (firstVisible) sheetSelect.value = firstVisible;
        sheetField.hidden = false;
        $("tbx-xlsx-run").disabled = false;
        $("tbx-xlsx-all").disabled = false;
        tbxSetStatus(status, "已读取 " + file.name + "，共 " + loaded.SheetNames.length + " 个工作表。");
      }).catch(function (error) {
        resetWorkbook();
        tbxSetStatus(status, error.message, "error");
      });
    }

    function convertCurrent() {
      if (!workbook || !currentFile) return;
      var name = sheetSelect.value;
      var sheet = workbook.Sheets[name];
      if (!sheet) {
        tbxSetStatus(status, "没有找到工作表：" + name + "。", "error");
        return;
      }
      var options = readOptions();
      var csv = tbxXlsxSheetToCsv(sheet, options);
      var stats = tbxXlsxSheetStats(sheet);
      var notes = ["工作表：" + name, "共 " + (csv ? csv.split("\r\n").length : 0) + " 行"];
      if (stats.formulas) notes.push(stats.formulas + " 个公式按计算值导出");
      if (stats.uncached) notes.push(stats.uncached + " 个公式没有缓存值（导出为空）");
      if (stats.merges) notes.push(stats.merges + " 处合并单元格只保留左上角值");
      var filename = tbxBaseName(currentFile.name) + "-" + tbxXlsxSafePart(name) + ".csv";
      result.show(csv, filename, options.encoding, notes.join("；") + "。");
      tbxSetStatus(status, "已转换工作表：" + name + "。");
    }

    function exportAll() {
      if (!workbook || !currentFile) return;
      var options = readOptions();
      var base = tbxBaseName(currentFile.name);
      var bundle;
      try {
        bundle = tbxXlsxWorkbookFiles(workbook, base, options);
      } catch (error) {
        tbxSetStatus(status, error.message, "error");
        return;
      }
      $("tbx-xlsx-all").disabled = true;
      tbxSetStatus(status, "正在打包 " + bundle.sheetCount + " 个工作表…");
      var rows = bundle.files.map(function (file) { return { name: file.name, status: "完成" }; });
      tbxBuildZip(bundle.files, "toolbox-excel-csv-" + tbxStamp() + ".zip", tbxReportText("Excel → CSV 导出报告", rows)).then(function (zip) {
        tbxDownload(zip.blob, zip.name);
        tbxSetStatus(status, bundle.message + " ZIP 已开始下载。");
      }).catch(function (error) {
        tbxSetStatus(status, error.message || "打包失败。", "error");
      }).then(function () {
        $("tbx-xlsx-all").disabled = false;
      });
    }

    tbxBindDropzone($("tbx-xlsx-dropzone"), $("tbx-xlsx-file"), loadFile);
    $("tbx-xlsx-run").addEventListener("click", convertCurrent);
    $("tbx-xlsx-all").addEventListener("click", exportAll);
    $("tbx-xlsx-clear").addEventListener("click", function () {
      resetWorkbook();
      tbxSetStatus(status, "");
    });
  }

  tbxRegisterTool({
    id: "excel-to-csv",
    name: "Excel 转 CSV",
    summary: "按工作表导出，可打包 ZIP。",
    category: "data",
    icon: "icon-table",
    art: "/tools/pzhutools/toolbox/theme/toolbox/tool-excel-to-csv.webp",
    inputLabel: "Excel (.xlsx)",
    outputLabel: "CSV",
    keywords: ["excel", "xlsx", "xls", "csv", "表格", "工作表"],
    note: "公式按计算值导出；合并单元格只保留左上角值。",
    accept: ".xlsx,.xls",
    maxBytes: TBX_LIMITS.file,
    renderSingle: tbxRenderXlsxTool,
    batch: {
      accept: ".xlsx,.xls",
      maxBytes: TBX_LIMITS.file,
      hint: "支持 .xlsx / .xls，可多选；每个工作簿导出全部可见工作表",
      options: function () {
        return '<label class="toolbox-field"><span>分隔符</span><select id="tbx-xlsx-batch-delimiter">' +
          '<option value=",">逗号（,）</option><option value="tab">制表符（Tab）</option><option value=";">分号（;）</option></select></label>' +
          '<label class="toolbox-field"><span>CSV 编码</span><select id="tbx-xlsx-batch-encoding">' +
          '<option value="bom">UTF-8（带 BOM）</option><option value="utf-8">UTF-8（无 BOM）</option></select></label>' +
          '<label class="toolbox-check"><input id="tbx-xlsx-batch-hidden" type="checkbox" /><span><strong>包含隐藏工作表</strong></span></label>' +
          '<label class="toolbox-check"><input id="tbx-xlsx-batch-guard" type="checkbox" /><span><strong>防公式注入</strong></span></label>';
      },
      readOptions: function (root) {
        return {
          delimiter: root.querySelector("#tbx-xlsx-batch-delimiter").value,
          encoding: root.querySelector("#tbx-xlsx-batch-encoding").value,
          includeHidden: root.querySelector("#tbx-xlsx-batch-hidden").checked,
          preventFormula: root.querySelector("#tbx-xlsx-batch-guard").checked
        };
      },
      convert: function (file, options) {
        return tbxXlsxReadWorkbook(file).then(function (workbook) {
          var bundle = tbxXlsxWorkbookFiles(workbook, tbxBaseName(file.name), options);
          return { files: bundle.files, message: bundle.message };
        });
      }
    }
  });
}());
