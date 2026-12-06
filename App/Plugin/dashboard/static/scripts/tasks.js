/* 待办格式化、渲染与学习通待办加载 */
var taskCountdownTimer = null;

function deadlineDate(row) {
  var value = row.deadline_approx || row.exam_end;
  if (!value) return null;
  var date = new Date(value);
  return isNaN(date.getTime()) ? null : date;
}

function fmtDeadline(row) {
  if (row.exam_start || row.exam_end) {
    var times = [];
    if (row.exam_start) times.push("开始 " + row.exam_start);
    if (row.exam_end) times.push("截止 " + row.exam_end);
    return times.join(" / ");
  }
  var date = deadlineDate(row);
  if (date) return date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  return row.left_raw || "未提供截止时间";
}

function fmtRemaining(row, now) {
  var date = deadlineDate(row);
  if (!date) return row.left_raw || "未提供截止时间";
  var seconds = Math.max(0, Math.floor((date.getTime() - now) / 1000));
  if (date.getTime() <= now) return "已截止";
  var days = Math.floor(seconds / 86400);
  var hours = Math.floor((seconds % 86400) / 3600);
  var minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return "还剩 " + days + " 天" + (hours ? " " + hours + " 小时" : "");
  if (hours > 0) return "还剩 " + hours + " 小时" + (minutes ? " " + minutes + " 分钟" : "");
  return "还剩 " + Math.max(1, minutes) + " 分钟";
}

function typeLabel(row) { return row.type === "exam" ? "考试" : "作业"; }

function renderTasks(targetId, emptyText) {
  var target = $(targetId);
  if (!target) return;
  if (!state.apiOk && state.pending.length === 0) {
    target.innerHTML = '<div class="empty-state"><span class="empty-symbol" aria-hidden="true">!</span><div><strong>学习通尚未连接</strong><span>请更新登录状态后再读取待办。</span></div></div>';
    stopTaskCountdown();
    return;
  }
  if (state.pending.length === 0) {
    target.innerHTML = '<div class="empty-state"><span class="empty-symbol" aria-hidden="true">✓</span><div><strong>' + escapeHtml(emptyText || "暂无待办事项") + '</strong><span>当前没有需要处理的学习通作业或考试。</span></div></div>';
    stopTaskCountdown();
    return;
  }
  target.innerHTML = state.pending.map(function (row) {
    var deadline = deadlineDate(row);
    var expired = row.expired || (deadline && deadline.getTime() <= Date.now());
    var expiredClass = expired ? " task-row-expired" : "";
    var soonClass = !expired && deadline && deadline.getTime() - Date.now() <= 24 * 60 * 60 * 1000 ? " task-row-soon" : "";
    var title = escapeHtml(row.title || "未命名事项");
    var course = escapeHtml(row.course || "未标注课程");
    var remaining = escapeHtml(fmtRemaining(row, Date.now()));
    var deadlineText = escapeHtml(fmtDeadline(row));
    var openUrl = row.url ? safeUrl(row.url, "") : "";
    var openLabel = "打开课程" + typeLabel(row) + "模块";
    var openControl = openUrl
      ? '<a class="task-open" href="' + escapeAttr(openUrl) + '" target="_blank" rel="noopener" aria-label="' + escapeAttr(openLabel + '：' + (row.title || "未命名事项")) + '" title="' + openLabel + '（电脑端）">↗</a>'
      : '<span class="task-open" aria-disabled="true" aria-label="课程链接暂不可用" title="课程链接暂不可用，请刷新学习通数据后重试">—</span>';
    return '<article class="task-row' + expiredClass + soonClass + '" data-expired="' + (row.expired ? "true" : "false") + '"><div class="task-type task-type-' + escapeHtml(row.type || "work") + '">' + typeLabel(row) + '</div><div class="task-main"><strong>' + title + '</strong><span>' + course + '</span></div><div class="task-deadline"><span class="task-remaining" data-deadline="' + escapeHtml(row.deadline_approx || row.exam_end || "") + '">' + remaining + '</span><small title="截止时间：' + deadlineText + '">' + escapeHtml(row.status || "待处理") + '</small></div>' + openControl + '</article>';
  }).join("");
  startTaskCountdown();
}

function refreshTaskCountdown() {
  var now = Date.now();
  document.querySelectorAll(".task-remaining[data-deadline]").forEach(function (element) {
    var row = { deadline_approx: element.getAttribute("data-deadline") };
    element.textContent = fmtRemaining(row, now);
    var taskRow = element.closest(".task-row");
    var deadline = deadlineDate(row);
    if (taskRow) taskRow.classList.toggle("task-row-expired", (taskRow.getAttribute("data-expired") === "true") || (deadline && deadline.getTime() <= now));
    if (taskRow) taskRow.classList.toggle("task-row-soon", deadline && deadline.getTime() > now && deadline.getTime() - now <= 24 * 60 * 60 * 1000);
  });
}

function stopTaskCountdown() {
  if (taskCountdownTimer === null) return;
  clearInterval(taskCountdownTimer);
  taskCountdownTimer = null;
}

function startTaskCountdown() {
  stopTaskCountdown();
  refreshTaskCountdown();
  taskCountdownTimer = setInterval(refreshTaskCountdown, 60 * 1000);
}


function setLoading(isLoading) {
  var refresh = $("refresh-all");
  if (refresh) refresh.classList.toggle("is-loading", isLoading);
}

function loadPending(showMessage) {
  setLoading(true);
  return fetch(apiUrl("/api/pending"), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok) {
        state.apiOk = false;
        state.pending = [];
        updateMetrics();
        renderTasks("task-list", "暂无待办事项");
        renderTasks("task-screen-list", "暂无待办事项");
        if (data.need_qr_refresh) showToast("学习通会话已失效，请更新登录状态");
        else showToast(data.error || "学习通同步失败");
        return data;
      }
      state.apiOk = true;
      state.pending = Array.isArray(data.items) ? data.items : [];
      updateMetrics();
      renderTasks("task-list", "今天没有待办");
      renderTasks("task-screen-list", "今天没有待办");
      if (showMessage) showToast("学习通数据已刷新");
      return data;
    })
    .catch(function (error) {
      state.apiOk = false;
      state.pending = [];
      updateMetrics();
      renderTasks("task-list", "暂无待办事项");
      renderTasks("task-screen-list", "暂无待办事项");
      showToast("同步失败：" + error.message);
      return null;
    })
    .finally(function () { setLoading(false); });
}