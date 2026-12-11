/* 页面交互：通用 Markdown 与两种论文模板共用编辑器、预览、图片库与审计面板 */
(function (global) {
  "use strict";

  var $ = function (id) { return document.getElementById(id); };
  var source = $("source");
  var preview = $("preview");
  var previewEmpty = $("preview-empty");
  var editorWrap = $("editor-wrap");
  var charCount = $("char-count");
  var fileChip = $("file-chip");
  var encodingSelect = $("encoding-select");
  var templateSelect = $("template-select");
  var actionHint = $("action-hint");
  var metaButton = $("meta-button");
  var imageButton = $("image-button");
  var imageInput = $("image-input");
  var imageStrip = $("image-strip");
  var imageChips = $("image-chips");
  var auditPanel = $("audit-panel");
  var auditSummary = $("audit-summary");
  var auditCount = $("audit-count");
  var auditList = $("audit-list");
  var status = $("status");
  var result = $("result");
  var resultMark = document.querySelector(".result-mark");
  var resultName = $("result-name");
  var resultNote = $("result-note");
  var resultHint = $("result-hint");
  var saveHint = $("save-hint");
  var saveAsButton = $("save-as-button");
  var outputName = $("output-name");
  var generateButton = $("generate-button");
  var metaDialog = $("meta-dialog");
  var metaForm = $("meta-form");

  var GENERIC_HINT = "支持标题、列表、代码、链接、LaTeX 公式与本地图片；表格导出为纯文本行。";
  var ACADEMIC_HINTS = {
    "course-design": "课程设计报告：自动生成封面、任务书与成绩评定表；正文图表公式按章编号。",
    thesis: "毕业论文（设计）：自动生成封面、声明页、中英文摘要、目录与 GB/T 7714 参考文献。"
  };
  var META_FIELDS = ["title", "title_en", "student", "student_id", "college", "major", "class", "date", "advisor", "advisor_title", "assistant_advisor"];

  var currentFile = null;
  var selectedFile = null;
  var currentDoc = null;
  var previewTimer = 0;
  var busy = false;
  var loading = false;
  var loadToken = 0;

  function isAcademic() {
    return templateSelect.value !== "generic";
  }

  function setStatus(text, kind) {
    status.textContent = text || "";
    status.hidden = !text;
    status.setAttribute("aria-live", kind === "error" ? "assertive" : "polite");
    status.classList.toggle("is-error", kind === "error");
    status.classList.toggle("is-warning", kind === "warning");
  }

  function setFileChip(file) {
    if (!file) {
      fileChip.hidden = true;
      fileChip.textContent = "";
      return;
    }
    fileChip.hidden = false;
    fileChip.textContent = file.name + " · " + global.MDWFiles.formatBytes(file.size);
    fileChip.title = file.name;
  }

  function updateCount() {
    charCount.textContent = source.value.length.toLocaleString("zh-CN") + " 字符";
  }

  /* ── 输出名称 ────────────────────────────────────────────────
     浏览器只给文件名、不给目录，所以「路径」在这里落成可编辑的 .docx 文件名；
     默认值取输入文件的基名，等价于「输出与输入同名」。 */

  var DOCX_NAME_LIMIT = 120;

  function sanitizeDocxName(value) {
    var name = String(value == null ? "" : value).trim();
    name = name.replace(/^.*[\\/]/, "");
    name = name.replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
    name = name.replace(/\s+/g, " ").trim().replace(/^\.+/, "");
    if (!name) return "";
    if (!/\.docx$/i.test(name)) name += ".docx";
    if (name.length > DOCX_NAME_LIMIT) {
      name = name.slice(0, DOCX_NAME_LIMIT - 5).trim() + ".docx";
    }
    return name;
  }

  function defaultOutputName() {
    var file = currentFile || selectedFile;
    if (!file) return "";
    var base = String(file.name || "").replace(/^.*[\\/]/, "").replace(/\.[^.]+$/, "").trim();
    return base ? sanitizeDocxName(base) : "";
  }

  function syncOutputName(force) {
    var fallback = defaultOutputName();
    if (force || !outputName.value.trim()) outputName.value = fallback;
    outputName.placeholder = fallback ? "与输入文件同名" : "留空则按模板自动命名";
  }

  function resolvedOutputName() {
    return sanitizeDocxName(outputName.value) || defaultOutputName();
  }

  /* 「保存到…」用 File System Access API 选目录；宿主把工具页放在不透明源的
     沙箱 iframe 里，跨源帧不允许弹文件选择器，此时隐藏按钮退回下载。 */
  function canPickSaveTarget() {
    if (typeof global.showSaveFilePicker !== "function") return false;
    var origin = global.origin || (global.location && global.location.origin);
    return origin !== "null";
  }

  function setupSaveTarget() {
    var supported = typeof global.showSaveFilePicker === "function";
    var usable = canPickSaveTarget();
    saveAsButton.hidden = !usable;
    saveHint.hidden = !(supported && !usable);
  }

  function saveTargetStatus(handle) {
    if (!handle) return;
    setStatus("已保存到 " + handle.name + "。");
  }

  function saveToDirectory() {
    if (!currentDoc) return;
    var name = resolvedOutputName() || currentDoc.name;
    global.showSaveFilePicker({
      suggestedName: name,
      types: [{
        description: "Word 文档",
        accept: { "application/vnd.openxmlformats-officedocument.wordprocessingml.document": [".docx"] }
      }]
    }).then(function (handle) {
      return handle.createWritable().then(function (writable) {
        return writable.write(currentDoc.blob)
          .then(function () { return writable.close(); })
          .then(function () { return handle; });
      });
    }).then(saveTargetStatus).catch(function (error) {
      var code = error && error.name;
      if (code === "AbortError" || code === "NotAllowedError" || code === "SecurityError") {
        setStatus("已取消保存。");
        return;
      }
      setStatus((error && error.message) || "保存失败，请改用「下载 .docx」。", "error");
    });
  }

  function invalidateResult() {
    currentDoc = null;
    result.hidden = true;
    resultHint.hidden = true;
    auditPanel.hidden = true;
  }

  function showEmptyPreview() {
    previewEmpty.hidden = false;
    preview.srcdoc = "";
  }

  function updatePreview() {
    if (!source.value.trim()) {
      showEmptyPreview();
      return;
    }
    previewEmpty.hidden = true;
    global.MDWPreview.render(preview, source.value, "Markdown 预览", { academic: isAcademic() });
  }

  function schedulePreview() {
    updateCount();
    global.clearTimeout(previewTimer);
    previewTimer = global.setTimeout(updatePreview, 220);
  }

  function academicSample(profile) {
    var fields = [
      "profile: " + profile,
      "title: 校园导航系统的设计与实现",
      "student: 张三",
      "student_id: 20230001",
      "college: 数学与计算机学院",
      "major: 计算机科学与技术",
      "class: 2023级1班",
      "advisor: 李老师",
      "advisor_title: 副教授",
      "date: 2026-06",
      "keywords: [图, 最短路径, Dijkstra]",
      "abstract: 本文设计并实现了一个校园导航系统，使用图结构存储校园道路，使用 Dijkstra 算法计算最短路径，并给出系统测试结果。",
      "references:",
      "  - id: yan2005",
      "    type: M",
      "    author: 严蔚敏, 吴伟民",
      "    title: 数据结构",
      "    place: 北京",
      "    publisher: 清华大学出版社",
      "    year: 2005"
    ];
    if (profile === "thesis") {
      fields.push(
        "title_en: Design and Implementation of a Campus Navigation System",
        "abstract_en: This paper designs and implements a campus navigation system based on graph theory.",
        "keywords_en: [Graph, Shortest Path, Dijkstra]",
        "assistant_advisor: 王老师"
      );
    }
    var body = [
      "# 绪论",
      "",
      "本设计使用图结构存储校园道路，并用 Dijkstra 算法计算最短路径 [@yan2005]。",
      "",
      "## 需求分析",
      "",
      "系统需要支持地点查询与最短路径计算。",
      "",
      "# 系统设计",
      "",
      "表: 功能模块表 {#tab:module}",
      "| 模块 | 功能 |",
      "| --- | --- |",
      "| 地图管理 | 维护地点与道路 |",
      "| 路径查询 | 计算最短路径 |",
      "",
      "结合 @tab:module 可知系统分为两个模块，算法复杂度为：",
      "",
      "$$ T(n) = O((n+e)\\log n) $$ {#eq:complexity}",
      "",
      "根据 @eq:complexity 可知，算法可以满足校园道路规模。",
      "",
      "# 总结",
      "",
      "完成了校园导航系统的设计与实现。"
    ];
    return "---\n" + fields.join("\n") + "\n---\n\n" + body.join("\n");
  }

  function loadFile(file, extraNote) {
    if (busy) {
      setStatus("正在生成 Word，请稍候再载入文件。", "warning");
      return;
    }
    var problem = global.MDWFiles.validate(file);
    if (problem) {
      cancelLoad();
      setStatus(problem, "error");
      return;
    }
    selectedFile = file;
    var token = ++loadToken;
    setLoading(true);
    setStatus("正在读取 " + file.name + "…");
    global.MDWFiles.readText(file, encodingSelect.value).then(function (text) {
      if (token !== loadToken || busy) return;
      if (!text.trim()) throw new Error("文件没有可转换的内容。");
      currentFile = file;
      setFileChip(file);
      source.value = text;
      syncOutputName(true);
      invalidateResult();
      schedulePreview();
      var note = extraNote ? " " + extraNote : "";
      if (isAcademic() && !/^---\s*$/m.test(text.split(/\r?\n/)[0] || "")) {
        note += " 未发现 YAML front matter，请用“论文信息”补充封面字段。";
      }
      setStatus("已载入 " + file.name + "。" + note, note ? "warning" : "");
    }).catch(function (error) {
      if (token !== loadToken || busy) return;
      setStatus(error && error.message || "读取文件失败。", "error");
    }).finally(function () {
      if (token === loadToken) setLoading(false);
    });
  }

  function clearAll() {
    cancelLoad();
    currentFile = null;
    selectedFile = null;
    setFileChip(null);
    source.value = "";
    updateCount();
    invalidateResult();
    syncOutputName(true);
    showEmptyPreview();
    if (global.MDWFiles) {
      global.MDWFiles.clearImages();
      renderImageChips();
    }
    setStatus("");
    source.focus();
  }

  function updateControls() {
    var locked = busy || loading;
    generateButton.disabled = locked;
    generateButton.setAttribute("aria-busy", locked ? "true" : "false");
    generateButton.textContent = busy ? "正在生成…" : "生成 Word";
    source.readOnly = locked;
    $("open-button").disabled = busy;
    $("sample-button").disabled = busy;
    $("clear-button").disabled = busy;
    $("file-input").disabled = busy;
    encodingSelect.disabled = locked;
    templateSelect.disabled = locked;
    metaButton.disabled = locked || !isAcademic();
    imageButton.disabled = locked;
    imageInput.disabled = locked;
    outputName.disabled = locked;
  }

  function setBusy(value) {
    busy = value;
    updateControls();
  }

  function setLoading(value) {
    loading = value;
    updateControls();
  }

  function cancelLoad() {
    loadToken += 1;
    setLoading(false);
  }

  function updateTemplateUi() {
    var academic = isAcademic();
    metaButton.hidden = !academic;
    imageButton.hidden = false;
    imageStrip.hidden = !(global.MDWFiles && global.MDWFiles.listImages().length);
    actionHint.textContent = academic ? ACADEMIC_HINTS[templateSelect.value] : GENERIC_HINT;
    updateControls();
    schedulePreview();
  }

  function setMetaField(name, value) {
    var field = metaForm.elements.namedItem(name);
    if (field) field.value = value == null ? "" : String(value);
  }

  function metaField(name) {
    var field = metaForm.elements.namedItem(name);
    return field ? String(field.value || "").trim() : "";
  }

  function splitKeywords(value) {
    return String(value || "").split(/[,，;；、]/).map(function (item) {
      return item.trim();
    }).filter(Boolean);
  }

  function openMetaDialog() {
    if (!isAcademic()) return;
    if (!global.MDWThesisFrontMatter) {
      setStatus("论文模板组件未加载，请刷新页面重试。", "error");
      return;
    }
    var meta = {};
    try {
      meta = global.MDWThesisFrontMatter.split(source.value).meta;
    } catch (error) { /* 空表单可继续填写 */ }
    META_FIELDS.forEach(function (name) { setMetaField(name, meta[name] || ""); });
    setMetaField("keywords", (meta.keywords || []).join("，"));
    setMetaField("keywords_en", (meta.keywords_en || []).join(", "));
    setMetaField("abstract", meta.abstract || "");
    setMetaField("abstract_en", meta.abstract_en || "");
    if (typeof metaDialog.showModal === "function") metaDialog.showModal();
    else metaDialog.setAttribute("open", "");
    var title = metaForm.elements.namedItem("title");
    if (title) title.focus();
  }

  function closeMetaDialog() {
    if (typeof metaDialog.close === "function") metaDialog.close();
    else metaDialog.removeAttribute("open");
  }

  function saveMeta(event) {
    event.preventDefault();
    if (!global.MDWThesisFrontMatter) {
      setStatus("论文模板组件未加载，请刷新页面重试。", "error");
      return;
    }
    var fields = {};
    META_FIELDS.forEach(function (name) { fields[name] = metaField(name); });
    fields.keywords = splitKeywords(metaField("keywords"));
    fields.keywords_en = splitKeywords(metaField("keywords_en"));
    fields.abstract = metaField("abstract");
    fields.abstract_en = metaField("abstract_en");
    try {
      source.value = global.MDWThesisFrontMatter.upsert(source.value, fields, templateSelect.value);
    } catch (error) {
      setStatus(error && error.message || "写入论文信息失败。", "error");
      return;
    }
    closeMetaDialog();
    invalidateResult();
    schedulePreview();
    setStatus("论文信息已写入 Markdown 开头的 YAML。");
  }

  function insertAtCursor(text) {
    var start = source.selectionStart || 0;
    var end = source.selectionEnd || 0;
    var before = source.value.slice(0, start);
    var after = source.value.slice(end);
    var padBefore = before && !/\n\n$/.test(before) ? "\n\n" : "";
    var padAfter = after && !/^\n\n/.test(after) ? "\n\n" : "";
    source.value = before + padBefore + text + padAfter + after;
    var position = (before + padBefore + text).length;
    source.setSelectionRange(position, position);
    invalidateResult();
    schedulePreview();
  }

  function insertImage(name) {
    var caption = String(name || "").replace(/\.[^.]+$/, "") || "图片说明";
    insertAtCursor("![" + caption + "](" + name + ")");
    setStatus("已插入图片引用：" + name + "。");
  }

  function renderImageChips() {
    if (!global.MDWFiles) return;
    var items = global.MDWFiles.listImages();
    imageChips.textContent = "";
    items.forEach(function (item) {
      var chip = document.createElement("div");
      chip.className = "image-chip";
      var main = document.createElement("button");
      main.type = "button";
      main.className = "image-chip-main";
      main.title = "点击插入图片引用";
      main.setAttribute("data-name", item.name);
      var thumb = document.createElement("img");
      thumb.src = item.previewUrl;
      thumb.alt = "";
      var label = document.createElement("span");
      label.textContent = item.name;
      main.appendChild(thumb);
      main.appendChild(label);
      var remove = document.createElement("button");
      remove.type = "button";
      remove.className = "image-chip-remove";
      remove.setAttribute("data-remove", item.name);
      remove.setAttribute("aria-label", "移除图片 " + item.name);
      remove.textContent = "×";
      chip.appendChild(main);
      chip.appendChild(remove);
      imageChips.appendChild(chip);
    });
    imageStrip.hidden = !items.length;
  }

  function loadImageFiles(files, insert) {
    if (!global.MDWFiles || !files || !files.length) return Promise.resolve();
    var list = Array.prototype.slice.call(files);
    var errors = [];
    var added = [];
    return list.reduce(function (chain, file) {
      return chain.then(function () {
        var problem = global.MDWFiles.validateImage(file);
        if (problem) {
          errors.push(problem);
          return null;
        }
        return global.MDWFiles.addImage(file).then(function (record) {
          added.push(record);
        }).catch(function (error) {
          errors.push(error && error.message || ("图片处理失败：" + file.name));
        });
      });
    }, Promise.resolve()).then(function () {
      renderImageChips();
      if (insert) added.forEach(function (record) { insertImage(record.name); });
      if (errors.length) setStatus(errors.slice(0, 2).join(" "), "warning");
      else if (added.length) {
        setStatus("已载入 " + added.length + " 张本地图片（不会上传），会在 Word 里直接嵌入。");
      }
    });
  }

  function renderAudit(audit) {
    if (!audit) {
      auditPanel.hidden = true;
      return;
    }
    var errors = [];
    var warnings = [];
    var seen = {};
    (audit.errors || []).forEach(function (item) { errors.push(String(item)); });
    (audit.warnings || []).forEach(function (item) {
      var text = String(item);
      if (!seen[text]) {
        seen[text] = true;
        warnings.push(text);
      }
    });
    var checks = audit.checks || [];
    var passed = checks.filter(function (item) { return item.ok; }).length;
    auditPanel.hidden = false;
    auditPanel.classList.toggle("has-errors", errors.length > 0);
    auditSummary.textContent = errors.length ? "格式自检发现 " + errors.length + " 个错误" : "格式自检通过";
    auditCount.textContent = checks.length ? passed + " / " + checks.length + " 项检查" : "";
    auditList.textContent = "";
    var shown = 0;
    errors.slice(0, 8).forEach(function (text) {
      var item = document.createElement("li");
      item.className = "audit-error";
      item.textContent = text;
      auditList.appendChild(item);
      shown += 1;
    });
    warnings.slice(0, 8).forEach(function (text) {
      var item = document.createElement("li");
      item.className = "audit-warning";
      item.textContent = text;
      auditList.appendChild(item);
      shown += 1;
    });
    var total = errors.length + warnings.length;
    if (total > shown) {
      var rest = document.createElement("li");
      rest.className = "audit-more";
      rest.textContent = "另有 " + (total - shown) + " 条提示未显示。";
      auditList.appendChild(rest);
    }
    if (!total) {
      var ok = document.createElement("li");
      ok.className = "audit-ok";
      ok.textContent = "未发现需要处理的问题。";
      auditList.appendChild(ok);
    }
  }

  function academicNote(output) {
    var stats = output.stats || {};
    var parts = [];
    if (output.wordCount) parts.push("约 " + output.wordCount + " 字");
    if (stats.figures) parts.push(stats.figures + " 幅图");
    if (stats.tables) parts.push(stats.tables + " 张表");
    if (stats.equations) parts.push(stats.equations + " 个公式");
    if (stats.citations) parts.push(stats.citations + " 篇参考文献");
    var note = parts.length ? parts.join(" · ") + "。" : "Word 文档已生成。";
    var minimum = output.profile && output.profile.minWords;
    if (minimum && output.wordCount < minimum) note += "正文低于规范建议的 " + minimum + " 字。";
    if (output.audit && output.audit.errors.length) note += "格式自检有 " + output.audit.errors.length + " 个错误。";
    return note;
  }

  function generate() {
    if (busy) {
      setStatus("正在生成 Word，请稍候。", "warning");
      return;
    }
    if (loading) {
      setStatus("正在读取文件，请稍候。", "warning");
      return;
    }
    var markdown = source.value;
    if (!markdown.trim()) {
      setStatus("请先输入或打开 Markdown 文件。", "error");
      source.focus();
      return;
    }
    loadToken += 1;
    var sourceFile = currentFile;
    var academic = isAcademic();
    setBusy(true);
    invalidateResult();
    setStatus(academic ? "正在生成论文 Word 文档…" : "正在生成 Word 文档…");
    Promise.resolve().then(function () {
      if (!academic) {
        return global.MDWConverter.markdownToDocx(markdown, {
          title: sourceFile ? sourceFile.name.replace(/\.[^.]+$/, "") : "",
          images: global.MDWImages
        });
      }
      if (!global.MDWThesis) throw new Error("论文模板组件未加载，请刷新页面重试。");
      return global.MDWThesis.buildThesisDocx(markdown, {
        profile: templateSelect.value,
        images: global.MDWImages
      });
    }).then(function (output) {
      /* 输出名优先用「输出名称」，留空时按输入文件同名；再不行才退回标题/时间戳。 */
      var name = resolvedOutputName();
      if (!name) {
        name = academic
          ? global.MDWConverter.fileName(output.title && output.title !== "未命名文档" ? output.title : "")
          : global.MDWConverter.fileName("");
      }
      outputName.value = name;
      if (academic) {
        resultNote.textContent = academicNote(output);
        resultHint.hidden = false;
        renderAudit(output.audit);
        resultMark.textContent = output.audit && output.audit.errors.length ? "!" : "✓";
        resultMark.classList.toggle("is-error", !!(output.audit && output.audit.errors.length));
      } else {
        resultNote.textContent = global.MDWConverter.resultMessage(output.stats) || "Word 文档已生成。";
        resultHint.hidden = true;
        renderAudit(null);
        resultMark.textContent = "✓";
        resultMark.classList.remove("is-error");
      }
      currentDoc = { blob: output.blob, name: name };
      resultName.textContent = currentDoc.name;
      result.hidden = false;
      setStatus("");
    }).catch(function (error) {
      setStatus(error && error.message || "生成失败，请重试。", "error");
    }).finally(function () {
      setBusy(false);
    });
  }

  $("open-button").addEventListener("click", function () {
    $("file-input").click();
  });

  $("file-input").addEventListener("change", function (event) {
    var files = Array.prototype.slice.call(event.target.files || []);
    event.target.value = "";
    if (files.length) loadFile(files[0]);
  });

  $("sample-button").addEventListener("click", function () {
    cancelLoad();
    currentFile = null;
    selectedFile = null;
    setFileChip(null);
    source.value = isAcademic() ? academicSample(templateSelect.value) : global.MDWConverter.sample;
    syncOutputName(true);
    invalidateResult();
    schedulePreview();
    setStatus(isAcademic() ? "论文示例已载入，可以直接生成 Word。" : "示例已载入，可以直接生成 Word。");
  });

  $("clear-button").addEventListener("click", clearAll);
  generateButton.addEventListener("click", generate);
  templateSelect.addEventListener("change", function () {
    if (busy || loading) return;
    invalidateResult();
    updateTemplateUi();
    renderImageChips();
    if (isAcademic()) {
      setStatus("已切换到" + (templateSelect.value === "thesis" ? "毕业论文" : "课程设计") + "模板。可在“论文信息”中填写封面字段，或载入论文示例。");
    } else {
      setStatus("已切换到通用 Markdown 模板。");
    }
  });
  metaButton.addEventListener("click", openMetaDialog);
  imageButton.addEventListener("click", function () {
    imageInput.click();
  });
  imageInput.addEventListener("change", function (event) {
    var files = Array.prototype.slice.call(event.target.files || []);
    event.target.value = "";
    if (files.length) loadImageFiles(files, true);
  });
  imageChips.addEventListener("click", function (event) {
    var remove = event.target.closest("[data-remove]");
    if (remove) {
      global.MDWFiles.removeImage(remove.getAttribute("data-remove"));
      renderImageChips();
      setStatus("已移除本地图片。");
      return;
    }
    var main = event.target.closest(".image-chip-main");
    if (main) insertImage(main.getAttribute("data-name"));
  });
  $("meta-close").addEventListener("click", closeMetaDialog);
  $("meta-cancel").addEventListener("click", closeMetaDialog);
  metaForm.addEventListener("submit", saveMeta);
  metaDialog.addEventListener("click", function (event) {
    if (event.target === metaDialog) closeMetaDialog();
  });
  encodingSelect.addEventListener("change", function () {
    if (busy || loading) return;
    var file = currentFile || selectedFile;
    if (!file) return;
    loadFile(file);
  });
  $("download-button").addEventListener("click", function () {
    if (!currentDoc) return;
    var name = resolvedOutputName() || currentDoc.name;
    global.MDWFiles.download(currentDoc.blob, name);
    setStatus("已开始下载 " + name + "。");
  });
  saveAsButton.addEventListener("click", saveToDirectory);
  outputName.addEventListener("input", function () {
    if (!currentDoc) return;
    var name = sanitizeDocxName(outputName.value);
    if (!name) return;
    currentDoc.name = name;
    resultName.textContent = name;
  });

  source.addEventListener("input", function () {
    if (loading) cancelLoad();
    loadToken += 1;
    invalidateResult();
    schedulePreview();
    setStatus("");
  });

  source.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      event.preventDefault();
      generate();
    }
  });

  ["dragenter", "dragover"].forEach(function (name) {
    editorWrap.addEventListener(name, function (event) {
      event.preventDefault();
      event.stopPropagation();
      editorWrap.classList.add("is-dragover");
    });
  });

  ["dragleave", "dragend", "drop"].forEach(function (name) {
    editorWrap.addEventListener(name, function (event) {
      event.preventDefault();
      event.stopPropagation();
      editorWrap.classList.remove("is-dragover");
    });
  });

  editorWrap.addEventListener("drop", function (event) {
    if (busy) {
      setStatus("正在生成 Word，请稍候再拖入文件。", "warning");
      return;
    }
    var files = Array.prototype.slice.call((event.dataTransfer && event.dataTransfer.files) || []);
    if (!files.length) return;
    var images = files.filter(function (file) { return global.MDWFiles.isImageFile(file); });
    var documents = files.filter(function (file) { return !global.MDWFiles.isImageFile(file); });
    if (images.length) loadImageFiles(images, true);
    if (documents.length) loadFile(documents[0], documents.length > 1 ? "一次只能转换一个文件，已载入第一个。" : "");
  });

  updateControls();
  updateCount();
  showEmptyPreview();
  updateTemplateUi();
  syncOutputName(true);
  setupSaveTarget();
})(typeof window !== "undefined" ? window : globalThis);
