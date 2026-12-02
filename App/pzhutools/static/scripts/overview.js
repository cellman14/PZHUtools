/* 首页指标与连接状态摘要 */
function updateMetrics() {
  var pendingCount = state.pending.length;
  var chaoxingOk = state.apiOk || state.messagesOk;
  var now = Date.now();
  var soonCount = state.pending.filter(function (row) {
    if (!row.deadline_approx) return false;
    var time = new Date(row.deadline_approx).getTime();
    return time > now && time <= now + 48 * 60 * 60 * 1000;
  }).length;
  var connectedSources = (chaoxingOk ? 1 : 0) + (state.scheduleOk ? 1 : 0) + (state.newsOk ? 1 : 0);
  $("metric-tasks").textContent = String(pendingCount);
  $("metric-soon").textContent = String(soonCount);
  $("metric-sources").innerHTML = connectedSources + '<span class="metric-denom"> / 3</span>';
  statusEl.textContent = chaoxingOk ? "已同步" : "等待";
  statusCaption.textContent = chaoxingOk ? "学习通数据已更新" : "准备连接数据源";
  lastSync.textContent = chaoxingOk ? "刚刚同步" : "尚未同步";
  updateConnectionRow("chaoxing", chaoxingOk, chaoxingOk ? "已连接" : "需登录",
    state.apiOk && state.messagesOk ? "待办与消息同步正常" : (state.apiOk ? "待办正常，消息同步异常" : (state.messagesOk ? "消息正常，待办同步异常" : "会话需要更新")));
  var scheduleDetail;
  if (!state.scheduleLoaded) scheduleDetail = "正在读取课表";
  else if (!state.scheduleOk) scheduleDetail = state.scheduleError || "请到连接管理检查智行或教务";
  else scheduleDetail = (state.scheduleSource === "jwci" ? "教务缓存" : (state.scheduleCached ? "智行缓存" : "智行实时")) + (state.schedule.semester ? " · " + state.schedule.semester : "");
  updateConnectionRow("schedule", state.scheduleOk, state.scheduleOk ? (state.scheduleCached ? "缓存" : "已连接") : (state.scheduleLoaded ? "未连接" : "检查中"), scheduleDetail);
  var newsDetail;
  if (!state.newsLoaded) newsDetail = "正在读取公告";
  else if (!state.newsOk) newsDetail = state.newsError || "公告暂不可用";
  else newsDetail = "已归档 " + state.news.length + " 条公告";
  updateConnectionRow("news", state.newsOk, state.newsOk ? "已连接" : (state.newsLoaded ? "等待" : "检查中"), newsDetail);
  var managerStatus = $("manager-chaoxing-status");
  if (managerStatus) { managerStatus.className = "connection-status " + (chaoxingOk ? "connected" : "waiting"); managerStatus.textContent = chaoxingOk ? "已连接" : "需登录"; }
}

function updateConnectionRow(source, ok, statusText, detailText) {
  var sourceRow = document.querySelector('[data-source="' + source + '"]');
  if (!sourceRow) return;
  var connectionStatus = sourceRow.querySelector(".connection-status");
  var detail = sourceRow.querySelector(".connection-detail");
  if (connectionStatus) {
    connectionStatus.className = "connection-status " + (ok ? "connected" : "waiting");
    connectionStatus.textContent = statusText;
  }
  if (detail) detail.textContent = detailText;
}
