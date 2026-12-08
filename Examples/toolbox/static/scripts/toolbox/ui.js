/* 工具箱界面：landing、工作区、搜索分类与批量队列 */
var tbxState = {
  initialized: false,
  activeTool: null,
  category: "all",
  query: "",
  mode: "single",
  batchFiles: [],
  batchRunning: false,
  lastZip: null,
  lastCardId: null
};
var tbxBatchSeq = 0;

function tbxToolArtMarkup(tool, size) {
  if (tool.art) {
    return '<img src="' + tbxEscapeHtml(tool.art) + '" alt="" width="' + size + '" height="' + size + '" loading="lazy" decoding="async" />';
  }
  return '<svg><use href="#' + tbxEscapeHtml(tool.icon || "icon-toolbox") + '"></use></svg>';
}

function tbxRenderCategories() {
  var host = $("toolbox-categories");
  if (!host) return;
  var groups = [{ id: "all", label: "全部" }].concat(TBX_CATEGORIES.filter(function (category) {
    return TBX_TOOLBOX_TOOLS.some(function (tool) { return tool.category === category.id; });
  }));
  host.innerHTML = "";
  groups.forEach(function (group) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "toolbox-chip" + (tbxState.category === group.id ? " active" : "");
    button.textContent = group.label;
    button.setAttribute("aria-pressed", tbxState.category === group.id ? "true" : "false");
    button.addEventListener("click", function () {
      tbxState.category = group.id;
      tbxRenderLanding();
    });
    host.appendChild(button);
  });
}

function tbxFilteredTools() {
  var query = tbxState.query.trim().toLowerCase();
  return TBX_TOOLBOX_TOOLS.filter(function (tool) {
    if (tbxState.category !== "all" && tool.category !== tbxState.category) return false;
    if (!query) return true;
    return tbxToolSearchText(tool).indexOf(query) >= 0;
  });
}

function tbxRenderLanding() {
  if (!$("toolbox-grid")) return;
  tbxRenderCategories();
  var grid = $("toolbox-grid");
  grid.innerHTML = "";
  var tools = tbxFilteredTools();
  tools.forEach(function (tool) {
    var card = document.createElement("button");
    card.type = "button";
    card.className = "toolbox-card";
    card.setAttribute("data-tool-id", tool.id);
    card.innerHTML =
      '<span class="toolbox-card-icon" aria-hidden="true">' + tbxToolArtMarkup(tool, 54) + '</span>' +
      '<span class="toolbox-card-copy"><strong>' + tbxEscapeHtml(tool.name) + '</strong><p>' + tbxEscapeHtml(tool.summary) + '</p></span>' +
      '<span class="toolbox-card-badges"><span class="toolbox-badge">' + tbxEscapeHtml(tool.inputLabel || "输入") + '</span>' +
      '<span class="toolbox-badge toolbox-badge-output">' + tbxEscapeHtml(tool.outputLabel || "输出") + '</span>' +
      (tool.note ? '<span class="toolbox-card-note" role="img" aria-label="' + escapeAttr(tool.note) + '" title="' + escapeAttr(tool.note) + '">!</span>' : "") +
      '</span>';
    grid.appendChild(card);
  });
  $("toolbox-empty").hidden = tools.length > 0;
}

function tbxShowLanding() {
  if (!$("toolbox-landing")) return;
  var wasWorkspace = !$("toolbox-workspace").hidden;
  $("toolbox-landing").hidden = false;
  $("toolbox-workspace").hidden = true;
  if ($("toolbox-mascot")) $("toolbox-mascot").hidden = false;
  tbxState.activeTool = null;
  tbxState.mode = "single";
  tbxState.batchFiles = [];
  tbxState.batchRunning = false;
  tbxState.lastZip = null;
  tbxRenderLanding();
  if (wasWorkspace && tbxState.lastCardId) {
    var card = null;
    Array.prototype.some.call($("toolbox-grid").querySelectorAll("[data-tool-id]"), function (item) {
      if (item.getAttribute("data-tool-id") !== tbxState.lastCardId) return false;
      card = item;
      return true;
    });
    if (card) card.focus();
  }
}

function tbxOpenTool(id) {
  var tool = tbxGetTool(id);
  if (!tool || !$("toolbox-workspace")) return;
  tbxState.activeTool = tool;
  tbxState.lastCardId = tool.id;
  tbxState.mode = "single";
  tbxState.batchFiles = [];
  tbxState.batchRunning = false;
  tbxState.lastZip = null;
  $("toolbox-landing").hidden = true;
  $("toolbox-workspace").hidden = false;
  $("toolbox-tool-title").textContent = tool.name;
  $("toolbox-tool-icon").innerHTML = tbxToolArtMarkup(tool, 46);
  if ($("toolbox-mascot")) $("toolbox-mascot").hidden = true;
  $("toolbox-mode-batch").disabled = !tool.batch;
  tbxResetBatch(tool);
  tbxSwitchMode("single");
  var body = $("toolbox-single-body");
  body.innerHTML = "";
  tool.renderSingle(body);
  window.scrollTo(0, 0);
  $("toolbox-back").focus();
}

function tbxSwitchMode(mode) {
  var tool = tbxState.activeTool;
  if (!tool) return;
  if (mode === "batch" && !tool.batch) mode = "single";
  tbxState.mode = mode;
  var single = mode === "single";
  $("toolbox-single").hidden = !single;
  $("toolbox-batch").hidden = single;
  [["toolbox-mode-single", single], ["toolbox-mode-batch", !single]].forEach(function (pair) {
    var button = $(pair[0]);
    if (!button) return;
    button.classList.toggle("active", pair[1]);
    button.setAttribute("aria-selected", pair[1] ? "true" : "false");
  });
}

function tbxResetBatch(tool) {
  if (!$("toolbox-batch-input")) return;
  var batch = tool.batch || {};
  $("toolbox-batch-hint").textContent = batch.hint || "支持多选";
  $("toolbox-batch-input").setAttribute("accept", batch.accept || tool.accept || "");
  $("toolbox-batch-options").innerHTML = typeof batch.options === "function" ? batch.options() : "";
  tbxState.batchFiles = [];
  tbxState.lastZip = null;
  tbxSetStatus($("toolbox-batch-status"), "");
  var progress = $("toolbox-batch-progress");
  if (progress) {
    progress.hidden = true;
    var bar = progress.querySelector("span");
    if (bar) bar.style.width = "0%";
  }
  tbxRenderBatchQueue();
  tbxUpdateBatchButtons();
}

function tbxAddBatchFiles(files) {
  var tool = tbxState.activeTool;
  if (!tool || !tool.batch) return;
  if (tbxState.batchRunning) {
    showToast("转换中。");
    return;
  }
  var accept = tool.batch.accept || tool.accept || "";
  var errors = [];
  var added = 0;
  files.forEach(function (file) {
    if (tbxState.batchFiles.length >= TBX_LIMITS.batchCount) {
      errors.push("最多 " + TBX_LIMITS.batchCount + " 个文件。");
      return;
    }
    var error = tbxValidateFile(file, accept, tool.batch.maxBytes || tool.maxBytes || TBX_LIMITS.file);
    if (error) {
      errors.push(error);
      return;
    }
    var duplicate = tbxState.batchFiles.some(function (item) {
      return item.file.name === file.name && item.file.size === file.size && item.file.lastModified === file.lastModified;
    });
    if (duplicate) {
      errors.push("队列中已有：" + file.name + "。");
      return;
    }
    tbxBatchSeq += 1;
    tbxState.batchFiles.push({ id: "tbx-batch-" + tbxBatchSeq, file: file, status: "queued", message: "", outputs: [] });
    added += 1;
  });
  if (added) {
    tbxState.lastZip = null;
    tbxSetStatus($("toolbox-batch-status"), "已加入 " + added + " 个文件。", "");
  }
  if (errors.length) tbxSetStatus($("toolbox-batch-status"), errors.slice(0, 3).join(" "), added ? "warning" : "error");
  tbxRenderBatchQueue();
  tbxUpdateBatchButtons();
}

function tbxBatchStatusLabel(status) {
  if (status === "running") return "处理中";
  if (status === "done") return "完成";
  if (status === "error") return "失败";
  return "排队";
}

function tbxRenderBatchQueue() {
  var host = $("toolbox-batch-queue");
  if (!host) return;
  host.innerHTML = "";
  if (!tbxState.batchFiles.length) {
    var empty = document.createElement("div");
    empty.className = "toolbox-empty-queue";
    var emptyArt = document.createElement("img");
    emptyArt.src = "/tools/pzhutools/toolbox/theme/toolbox/toolbox-empty-queue.webp";
    emptyArt.alt = "";
    emptyArt.width = 84;
    emptyArt.height = 66;
    emptyArt.loading = "lazy";
    emptyArt.decoding = "async";
    var emptyText = document.createElement("span");
    emptyText.textContent = "队列为空。";
    empty.appendChild(emptyArt);
    empty.appendChild(emptyText);
    host.appendChild(empty);
    return;
  }
  tbxState.batchFiles.forEach(function (item) {
    var row = document.createElement("div");
    row.className = "toolbox-queue-row";
    row.setAttribute("data-file-id", item.id);
    var name = document.createElement("span");
    name.className = "toolbox-queue-name";
    name.textContent = item.file.name;
    name.title = item.file.name + (item.message ? "\n" + item.message : "");
    var meta = document.createElement("span");
    meta.className = "toolbox-queue-meta";
    meta.textContent = tbxFormatBytes(item.file.size);
    var status = document.createElement("span");
    var statusLabel = tbxBatchStatusLabel(item.status);
    status.className = "toolbox-queue-status " + item.status;
    status.setAttribute("role", "img");
    status.setAttribute("aria-label", statusLabel);
    status.title = item.message ? statusLabel + "：" + item.message : statusLabel;
    var remove = document.createElement("button");
    remove.type = "button";
    remove.className = "toolbox-queue-remove";
    remove.setAttribute("aria-label", "移除 " + item.file.name);
    remove.textContent = "×";
    remove.disabled = tbxState.batchRunning;
    remove.addEventListener("click", function () { tbxRemoveBatchFile(item.id); });
    row.appendChild(name);
    row.appendChild(meta);
    row.appendChild(status);
    row.appendChild(remove);
    host.appendChild(row);
  });
}

function tbxRemoveBatchFile(id) {
  if (tbxState.batchRunning) return;
  tbxState.batchFiles = tbxState.batchFiles.filter(function (item) { return item.id !== id; });
  tbxState.lastZip = null;
  tbxSetStatus($("toolbox-batch-status"), "");
  tbxRenderBatchQueue();
  tbxUpdateBatchButtons();
}

function tbxUpdateBatchButtons() {
  var tool = tbxState.activeTool;
  var hasFiles = tbxState.batchFiles.length > 0;
  var pending = tbxState.batchFiles.some(function (item) { return item.status === "queued" || item.status === "error"; });
  if ($("toolbox-batch-run")) $("toolbox-batch-run").disabled = tbxState.batchRunning || !hasFiles || !pending || !tool || !tool.batch;
  if ($("toolbox-batch-clear")) $("toolbox-batch-clear").disabled = tbxState.batchRunning || !hasFiles;
  if ($("toolbox-batch-download")) $("toolbox-batch-download").disabled = tbxState.batchRunning || !tbxState.lastZip;
  if ($("toolbox-batch-seal")) $("toolbox-batch-seal").hidden = !tbxState.lastZip;
  if ($("toolbox-batch-input")) $("toolbox-batch-input").disabled = tbxState.batchRunning;
}

function tbxUpdateBatchProgress(processed, total) {
  var progress = $("toolbox-batch-progress");
  if (!progress) return;
  progress.hidden = false;
  var bar = progress.querySelector("span");
  if (bar) bar.style.width = (total ? Math.round(processed / total * 100) : 0) + "%";
}

function tbxRunBatch() {
  var tool = tbxState.activeTool;
  if (!tool || !tool.batch || tbxState.batchRunning) return;
  var targets = tbxState.batchFiles.filter(function (item) { return item.status === "queued" || item.status === "error"; });
  if (!targets.length) {
    showToast("队列为空。");
    return;
  }
  var totalBytes = tbxState.batchFiles.reduce(function (sum, item) { return sum + item.file.size; }, 0);
  if (totalBytes > TBX_LIMITS.batchTotal) {
    tbxSetStatus($("toolbox-batch-status"), "整批超过 " + tbxFormatBytes(TBX_LIMITS.batchTotal) + "，请分批处理。", "error");
    return;
  }
  var options = {};
  if (typeof tool.batch.readOptions === "function") {
    try {
      options = tool.batch.readOptions($("toolbox-batch-options")) || {};
    } catch (error) {
      tbxSetStatus($("toolbox-batch-status"), error.message, "error");
      return;
    }
  }
  tbxState.batchRunning = true;
  tbxState.lastZip = null;
  var processed = 0;
  tbxUpdateBatchButtons();
  tbxUpdateBatchProgress(0, targets.length);
  var chain = Promise.resolve();
  targets.forEach(function (item) {
    chain = chain.then(function () {
      item.status = "running";
      item.message = "";
      item.outputs = [];
      tbxRenderBatchQueue();
      tbxSetStatus($("toolbox-batch-status"), "转换 " + (processed + 1) + "/" + targets.length + "：" + item.file.name, "");
      return Promise.resolve().then(function () {
        return tool.batch.convert(item.file, options, item);
      }).then(function (result) {
        var outputs = result && result.files ? result.files : [];
        if (!outputs.length) throw new Error("没有生成输出文件。");
        item.outputs = outputs;
        item.status = "done";
        item.message = result.message || "";
      }).catch(function (error) {
        item.status = "error";
        item.outputs = [];
        item.message = error && error.message || "转换失败";
      }).then(function () {
        processed += 1;
        tbxRenderBatchQueue();
        tbxUpdateBatchProgress(processed, targets.length);
      });
    });
  });
  chain.then(function () {
    var done = tbxState.batchFiles.filter(function (item) { return item.status === "done"; });
    var failed = tbxState.batchFiles.filter(function (item) { return item.status === "error"; });
    var entries = [];
    done.forEach(function (item) {
      item.outputs.forEach(function (output) { entries.push(output); });
    });
    var reportRows = tbxState.batchFiles.map(function (item) {
      return { name: item.file.name, status: tbxBatchStatusLabel(item.status), message: item.message };
    });
    if (!entries.length) {
      tbxState.batchRunning = false;
      tbxUpdateBatchButtons();
      tbxSetStatus($("toolbox-batch-status"), "失败：" + (failed[0] ? failed[0].message : "没有生成输出文件。"), "error");
      return;
    }
    tbxSetStatus($("toolbox-batch-status"), "打包 " + entries.length + " 个文件…", "");
    return tbxBuildZip(entries, "toolbox-" + tool.id + "-" + tbxStamp() + ".zip", tbxReportText(tool.name + " 批量转换报告", reportRows)).then(function (zip) {
      tbxState.lastZip = zip;
      tbxState.batchRunning = false;
      tbxUpdateBatchButtons();
      tbxSetStatus($("toolbox-batch-status"), "完成 " + done.length + (failed.length ? "，失败 " + failed.length : "") + "。ZIP 已生成。", failed.length ? "warning" : "");
    }).catch(function (error) {
      tbxState.batchRunning = false;
      tbxUpdateBatchButtons();
      tbxSetStatus($("toolbox-batch-status"), "打包失败：" + (error.message || "未知错误"), "error");
    });
  }).catch(function (error) {
    tbxState.batchRunning = false;
    tbxUpdateBatchButtons();
    tbxSetStatus($("toolbox-batch-status"), "转换中断：" + (error.message || "未知错误"), "error");
  });
}

function tbxClearBatch() {
  if (tbxState.batchRunning) return;
  tbxState.batchFiles = [];
  tbxState.lastZip = null;
  tbxSetStatus($("toolbox-batch-status"), "");
  var progress = $("toolbox-batch-progress");
  if (progress) {
    progress.hidden = true;
    var bar = progress.querySelector("span");
    if (bar) bar.style.width = "0%";
  }
  tbxRenderBatchQueue();
  tbxUpdateBatchButtons();
}

function initToolbox() {
  if (tbxState.initialized || !$("toolbox-landing")) return;
  tbxState.initialized = true;
  var search = $("toolbox-search");
  var searchTimer = null;
  search.addEventListener("input", function () {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(function () {
      tbxState.query = search.value || "";
      tbxRenderLanding();
    }, 120);
  });
  $("toolbox-back").addEventListener("click", tbxShowLanding);
  $("toolbox-mode-single").addEventListener("click", function () { tbxSwitchMode("single"); });
  $("toolbox-mode-batch").addEventListener("click", function () { tbxSwitchMode("batch"); });
  $("toolbox-batch-run").addEventListener("click", tbxRunBatch);
  $("toolbox-batch-clear").addEventListener("click", tbxClearBatch);
  $("toolbox-batch-download").addEventListener("click", function () {
    if (!tbxState.lastZip) return;
    tbxDownload(tbxState.lastZip.blob, tbxState.lastZip.name);
  });
  tbxBindDropzone($("toolbox-batch-dropzone"), $("toolbox-batch-input"), tbxAddBatchFiles);
  $("toolbox-grid").addEventListener("click", function (event) {
    var card = event.target.closest ? event.target.closest("[data-tool-id]") : null;
    if (card) tbxOpenTool(card.getAttribute("data-tool-id"));
  });
  $("toolbox-workspace").addEventListener("keydown", function (event) {
    if (event.key !== "Escape" || event.isComposing) return;
    var tag = event.target && event.target.tagName;
    if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
    event.preventDefault();
    tbxShowLanding();
  });
  tbxRenderLanding();
}

function enterToolboxScreen() {
  if (!$("toolbox-landing")) return;
  if (!tbxState.initialized) initToolbox();
  tbxShowLanding();
}
