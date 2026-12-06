/* 周课表、周次切换、日期日程与今日课程 */
function scheduleEmpty(title, detail) {
  return '<div class="panel empty-screen schedule-empty"><span class="empty-symbol large" aria-hidden="true">◷</span><h2>' + escapeHtml(title) + '</h2><p>' + escapeHtml(detail) + '</p></div>';
}

function fmtScheduleTimestamp(value) {
  var date = new Date(value);
  return isNaN(date.getTime()) ? String(value || "") : date.toLocaleString("zh-CN", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function scheduleSourceLabel() {
  return state.scheduleSource === "jwci" ? "教务" : "智行";
}

function scheduleStatusText() {
  if (!state.scheduleOk) return state.scheduleError || "课表同步失败";
  var text;
  if (state.scheduleSource === "jwci") {
    text = "显示教务缓存课表" + (state.scheduleUpdatedAt ? "（" + fmtScheduleTimestamp(state.scheduleUpdatedAt) + "）" : "");
  } else if (state.scheduleCached) {
    text = "智行实时课表不可用，显示上次成功缓存" + (state.scheduleUpdatedAt ? "（" + fmtScheduleTimestamp(state.scheduleUpdatedAt) + "）" : "");
  } else {
    text = "智行实时课表已更新";
  }
  if (state.schedule.semester) text += " · 学期 " + state.schedule.semester;
  if (state.scheduleError && state.scheduleSource !== "jwci") text += "；" + state.scheduleError;
  return text;
}

function updateScheduleViews() {
  renderSchedule();
  renderTodaySchedule();
  updateMetrics();
}

function renderSchedule() {
  var target = $("schedule-results");
  if (!target) return;
  var cacheNote = $("schedule-cache-note");
  if (cacheNote) {
    cacheNote.textContent = state.scheduleCached && state.scheduleOk
      ? "当前展示" + scheduleSourceLabel() + "缓存 · 更新于 " + (state.scheduleUpdatedAt ? fmtScheduleTimestamp(state.scheduleUpdatedAt) : "未知时间")
      : "";
    cacheNote.hidden = !cacheNote.textContent;
  }
  var dailyBox = $("schedule-daily");
  if (dailyBox) renderScheduleDaily(dailyBox);
  if (!state.scheduleLoaded) return;
  if (!state.scheduleOk) {
    target.innerHTML = scheduleEmpty("课表暂不可用", state.scheduleError || "请检查智行 token 或教务登录状态。");
    return;
  }
  var weekly = state.schedule.weekly || [];
  if (!weekly.length) {
    target.innerHTML = scheduleEmpty("暂无课程数据", "请点击刷新课表，或在连接管理同步教务课表。");
    return;
  }
  target.innerHTML = renderWeeklySchedule(weekly);
}

function scheduleWeeks() {
  return (state.schedule.weekly || []).map(function (row) { return Number(row.week); }).filter(function (week, index, all) { return week > 0 && all.indexOf(week) === index; }).sort(function (a, b) { return a - b; });
}

function periodOrder(value) {
  var match = String(value || "").match(/[一二三四五六七八九十]+/);
  if (!match) return 999;
  var digits = { "一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10 };
  return digits[match[0]] || 999;
}

function renderWeeklySchedule(rows) {
  var weeks = scheduleWeeks();
  if (!weeks.length) return "";
  if (weeks.indexOf(Number(state.selectedWeek)) < 0) state.selectedWeek = weeks[0];
  var selected = Number(state.selectedWeek);
  var weekPos = weeks.indexOf(selected);
  var todayWeek = todayWeekNumber(state.schedule.daily, state.week1Monday);
  var isThisWeek = todayWeek === selected;
  var weekNav = '<div class="week-nav">'
    + (todayWeek !== null && !isThisWeek && weeks.indexOf(todayWeek) >= 0 ? '<button type="button" class="week-nav-today" data-week-today>回到本周</button>' : '')
    + '<button type="button" class="week-nav-btn" data-week-step="-1" aria-label="上一周"' + (weekPos <= 0 ? ' disabled' : '') + '>‹</button>'
    + '<div class="week-nav-label"><strong>第 ' + selected + ' 周</strong>' + (isThisWeek ? '<em>本周</em>' : '') + '</div>'
    + '<button type="button" class="week-nav-btn" data-week-step="1" aria-label="下一周"' + (weekPos >= weeks.length - 1 ? ' disabled' : '') + '>›</button>'
    + '</div>';
  var selectedRows = rows.filter(function (row) { return Number(row.week) === selected; });
  var periods = selectedRows.map(function (row) { return String(row.period || "未标注节次"); }).filter(function (period, index, all) { return all.indexOf(period) === index; }).sort(function (a, b) { return periodOrder(a) - periodOrder(b) || a.localeCompare(b); });
  var days = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
  var todayIndex = (new Date().getDay() + 6) % 7;
  var header = '<div class="weekly-corner"></div>' + days.map(function (day, index) { return '<div class="weekly-header' + (index === todayIndex ? ' is-today' : '') + '">' + day + '</div>'; }).join("");
  var body = periods.map(function (period) {
    var periodRows = selectedRows.filter(function (row) { return String(row.period || "未标注节次") === period; });
    var periodTime = periodRows.map(function (row) { return String(row.time || ""); }).find(function (time) { return time; }) || "";
    var cells = days.map(function (day, index) {
      var cellRows = periodRows.filter(function (row) { return Number(row.day_index) === index + 1; });
      var cards = cellRows.map(function (row) {
        var isLab = row.source === "experimental";
        var room = shortRoom(row.room);
        var title = [row.course, isLab ? row.experiment : row.teacher, row.room].filter(Boolean).join("\n");
        return '<article class="week-course ' + (isLab ? "week-course-lab" : "week-course-theory") + '" title="' + escapeAttr(title) + '"><strong>' + escapeHtml(row.course || "未命名课程") + '</strong><span>' + (isLab ? '<em>实验</em>' : '') + escapeHtml(room) + '</span></article>';
      }).join("");
      return '<div class="weekly-cell' + (index === todayIndex ? ' is-today' : '') + '">' + cards + '</div>';
    }).join("");
    var periodLabel = period.replace(/^第(.+)节$/, "$1");
    var sectionRow = periodRows.find(function (row) { return row.source === "zx" && row.sections; });
    var sectionLabel = sectionRow ? '<em>' + escapeHtml(sectionRow.sections) + '</em>' : '';
    return '<div class="weekly-period"><strong>' + escapeHtml(periodLabel) + '</strong>' + sectionLabel + (periodTime ? '<small>' + escapeHtml(periodTime).replace("-", "<br>") + '</small>' : '') + '</div>' + cells;
  }).join("");
  return '<section class="panel schedule-section weekly-section"><div class="panel-header"><div><p class="eyebrow">WEEKLY BOARD</p><h2>周课表</h2></div>' + weekNav + '</div><div class="weekly-grid" style="--weekly-columns:7">' + header + body + '</div></section>';
}

function renderScheduleDaily(box) {
  if (!state.scheduleLoaded) return;
  var daily = state.schedule.daily || [];
  if (!state.scheduleOk || !daily.length) {
    box.innerHTML = '<p class="feed-empty">' + (state.scheduleOk
      ? "按天日程需要课表包含日期：智行实时课表自带日期；教务缓存需在连接管理设置开学第一周周一。"
      : "课表不可用，暂无日期日程。") + '</p>';
    return;
  }
  box.innerHTML = '<p class="daily-schedule-note">共 ' + daily.length + ' 个安排，按日期排列。</p>' + daily.map(function (row) {
    var detail = row.source === "experimental" ? (row.experiment || "实验项目未提供") : (row.teacher || (row.source === "zx" ? "智行校园" : "教师未提供"));
    var periodNote = row.source === "zx" && (row.period || row.sections) ? '<small>' + escapeHtml([row.period, row.sections].filter(Boolean).join(" · ")) + '</small>' : '';
    return '<article class="schedule-row"><div class="schedule-day">' + escapeHtml(row.date || "") + '<small>' + escapeHtml(row.day || "") + ' · 第' + escapeHtml(row.week) + '周</small></div><div class="schedule-main"><strong>' + escapeHtml(row.course || "未命名课程") + '</strong><span>' + escapeHtml(detail) + ' · ' + escapeHtml(row.room || "教室未提供") + '</span></div><div class="schedule-weeks">' + escapeHtml(row.time || row.period || row.sections || "时间未提供") + periodNote + '</div></article>';
  }).join("");
}

function shortRoom(room) {
  var text = String(room || "").trim();
  if (!text) return "";
  var code = text.match(/[A-Za-z]{1,3}\d{3,4}|\d{1,2}-\d{3}/);
  if (code) return code[0];
  return text.replace(/[【】\[\]]/g, "").replace(/\(.*?\)|（.*?）/g, "").trim() || text;
}

function localDateKey(date) {
  var year = date.getFullYear();
  var month = String(date.getMonth() + 1).padStart(2, "0");
  var day = String(date.getDate()).padStart(2, "0");
  return year + "-" + month + "-" + day;
}

function localDateFromKey(value) {
  var match = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})$/);
  return match ? new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3])) : null;
}

function todayWeekNumber(daily, week1Monday) {
  var today = localDateKey(new Date());
  var dailyMatch = (daily || []).find(function (row) { return row.date === today && Number(row.week) > 0; });
  if (dailyMatch) return Number(dailyMatch.week);
  var firstMonday = localDateFromKey(week1Monday);
  if (!firstMonday) return null;
  var current = localDateFromKey(today);
  var dayOffset = Math.floor((current.getTime() - firstMonday.getTime()) / 86400000);
  return dayOffset >= 0 ? Math.floor(dayOffset / 7) + 1 : null;
}

function selectTodayWeek(weekly, daily, week1Monday) {
  var weeks = (weekly || []).map(function (row) { return Number(row.week); }).filter(function (week, index, all) { return week > 0 && all.indexOf(week) === index; });
  var todayWeek = todayWeekNumber(daily, week1Monday);
  if (todayWeek !== null && weeks.indexOf(todayWeek) >= 0) state.selectedWeek = todayWeek;
  else if (weeks.indexOf(Number(state.selectedWeek)) < 0) state.selectedWeek = weeks[0] || null;
}

/* ── 今日课程（总览） ─────────────────────────────────────────────── */
function parseScheduleTime(value) {
  var match = String(value || "").match(/^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$/);
  if (!match) return null;
  return {
    start: Number(match[1]) * 60 + Number(match[2]),
    end: Number(match[3]) * 60 + Number(match[4])
  };
}

function currentMinutes() {
  var now = new Date();
  return now.getHours() * 60 + now.getMinutes();
}

function remainingTodayCourses(rows) {
  var now = currentMinutes();
  return rows.filter(function (row) {
    var range = parseScheduleTime(row.time);
    return !range || range.end > now;
  }).sort(function (a, b) {
    var left = parseScheduleTime(a.time);
    var right = parseScheduleTime(b.time);
    return (left ? left.start : 9999) - (right ? right.start : 9999) || String(a.course || "").localeCompare(String(b.course || ""));
  });
}

function renderTodaySchedule() {
  var target = $("today-schedule");
  if (!target) return;
  if (!state.scheduleLoaded) return;
  var today = localDateKey(new Date());
  var todayRows = (state.schedule.daily || []).filter(function (row) { return row.date === today; });
  if (!state.scheduleOk) {
    target.innerHTML = '<div class="empty-state compact-empty"><span class="empty-symbol" aria-hidden="true">◷</span><div><strong>课表暂不可用</strong><span>' + escapeHtml(state.scheduleError || "智行与教务课表都不可用，请到连接管理检查。") + '</span></div></div>';
    return;
  }
  if (!todayRows.length) {
    target.innerHTML = '<div class="today-schedule-summary"><strong>今天没有课程</strong><span>打开课表页可以查看本周完整安排。</span></div>';
    return;
  }
  var rows = remainingTodayCourses(todayRows);
  if (!rows.length) {
    target.innerHTML = '<div class="today-schedule-summary"><strong>今天的课程已结束</strong><span>打开课表页可以查看本周完整安排。</span></div>';
    return;
  }
  var now = currentMinutes();
  var cards = rows.map(function (row) {
    var range = parseScheduleTime(row.time);
    var ongoing = range && range.start <= now && range.end > now;
    var detail = row.source === "experimental" ? (row.experiment || "实验项目未提供") : (row.teacher || (row.source === "zx" ? "智行校园" : "教师未提供"));
    var timing = row.time || row.period || "时间未提供";
    var periodNote = row.source === "zx" && (row.period || row.sections) ? escapeHtml([row.period, row.sections].filter(Boolean).join(" · ")) : escapeHtml(row.period || "");
    return '<article class="today-course-row ' + (ongoing ? "is-ongoing" : "") + '"><div class="today-course-time"><strong>' + escapeHtml(timing) + '</strong><small>' + periodNote + '</small></div><div class="today-course-main"><strong>' + escapeHtml(row.course || "未命名课程") + '</strong><span>' + escapeHtml(detail) + '</span></div><div class="today-course-room"><span>' + escapeHtml(row.room || "教室未提供") + '</span><small>' + (ongoing ? "正在上课" : "待上课") + '</small></div></article>';
  }).join("");
  target.innerHTML = '<div class="today-schedule-summary"><strong>今天还有 ' + rows.length + ' 项安排</strong><span>已隐藏今天结束的课程；正在进行和稍后开始的课程会保留。</span></div><div class="today-course-list">' + cards + '</div>';
}

/* ── 加载与刷新 ──────────────────────────────────────────────────── */
function resetScheduleState() {
  state.schedule = { theory: [], experimental: [], daily: [], weekly: [], semester: "" };
  state.scheduleOk = false;
  state.scheduleCached = false;
  state.scheduleSource = "";
  state.scheduleUpdatedAt = "";
  state.week1Monday = "";
}

function loadSchedule(showMessage, forceRefresh) {
  var status = $("schedule-status");
  if (status) { status.hidden = false; status.textContent = "正在读取课表…"; }
  var query = "/api/schedule" + (forceRefresh ? "?refresh=1" : "");
  return fetch(apiUrl(query), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      state.scheduleLoaded = true;
      if (!data.ok) {
        resetScheduleState();
        state.scheduleError = data.error || "课表同步失败";
        updateScheduleViews();
        if (status) status.textContent = state.scheduleError;
        if (showMessage) showToast(state.scheduleError);
        return data;
      }
      state.scheduleOk = true;
      state.scheduleCached = Boolean(data.cached);
      state.scheduleSource = String(data.source || "zx");
      state.scheduleUpdatedAt = data.updated_at || "";
      state.scheduleError = data.error || "";
      state.week1Monday = data.week1_monday || "";
      state.schedule = Object.assign({ theory: [], experimental: [], daily: [], weekly: [], semester: "" }, data.items || {});
      state.schedule.semester = data.semester || state.schedule.semester || "";
      selectTodayWeek(state.schedule.weekly, state.schedule.daily, state.week1Monday);
      updateScheduleViews();
      if (status) status.textContent = scheduleStatusText();
      if (showMessage) showToast(state.scheduleCached ? "已显示缓存课表" : "课表已刷新");
      return data;
    })
    .catch(function (error) {
      state.scheduleLoaded = true;
      resetScheduleState();
      state.scheduleError = "同步失败：" + error.message;
      updateScheduleViews();
      if (status) status.textContent = state.scheduleError;
      if (showMessage) showToast(state.scheduleError);
      return null;
    });
}

function refreshSchedule() {
  var btn = $("refresh-schedule");
  if (btn) btn.disabled = true;
  return loadSchedule(true, true).finally(function () { if (btn) btn.disabled = false; });
}

(function bindScheduleActions() {
  var results = $("schedule-results");
  if (results) results.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("[data-week-step],[data-week-today]") : null;
    if (!btn) return;
    var weeks = scheduleWeeks();
    if (!weeks.length) return;
    if (btn.hasAttribute("data-week-today")) {
      var todayWeek = todayWeekNumber(state.schedule.daily, state.week1Monday);
      if (todayWeek !== null) state.selectedWeek = todayWeek;
    } else {
      var step = Number(btn.getAttribute("data-week-step")) || 0;
      var pos = weeks.indexOf(Number(state.selectedWeek));
      var next = pos + step;
      if (next < 0 || next >= weeks.length) return;
      state.selectedWeek = weeks[next];
    }
    renderSchedule();
  });
  var refresh = $("refresh-schedule");
  if (refresh) refresh.addEventListener("click", refreshSchedule);
}());
