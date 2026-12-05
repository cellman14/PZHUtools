/* 学习通登录弹窗（扫码 / 账密）；数据源（统一数据层）面板 */
var loginModalReturnFocus = null;

function switchLoginTab(tab) {
  var isQr = tab === "qr";
  tabQr.classList.toggle("active", isQr); tabPwd.classList.toggle("active", !isQr);
  tabQr.setAttribute("aria-selected", String(isQr)); tabPwd.setAttribute("aria-selected", String(!isQr));
  tabQr.tabIndex = isQr ? 0 : -1; tabPwd.tabIndex = isQr ? -1 : 0;
  panelQr.classList.toggle("hidden", !isQr); panelPwd.classList.toggle("hidden", isQr);
  if (!isQr) stopQrPoll();
}

function openLoginModal(tab) {
  loginModalReturnFocus = document.activeElement;
  modal.classList.remove("hidden");
  switchLoginTab(tab || "qr");
  qrStatus.textContent = ""; pwdStatus.textContent = "";
  openFocusLayer(modal, (tab || "qr") === "qr" ? tabQr : tabPwd);
  if ((tab || "qr") === "qr") startQr();
}

function closeLoginModal() {
  modal.classList.add("hidden"); stopQrPoll(); qrImg.removeAttribute("src"); pwdPass.value = "";
  if (focusLayer.element === modal) closeFocusLayer(false);
  if (loginModalReturnFocus && document.contains(loginModalReturnFocus) && !loginModalReturnFocus.disabled) loginModalReturnFocus.focus({ preventScroll: true });
  loginModalReturnFocus = null;
}

function stopQrPoll() { if (state.pollTimer !== null) { window.clearInterval(state.pollTimer); state.pollTimer = null; } state.currentToken = null; }

function pollOnce() {
  if (!state.currentToken) return;
  fetch(apiUrl("/api/qr/poll?token=" + encodeURIComponent(state.currentToken)), { headers: { Accept: "application/json" } }).then(parseJsonOrThrow).then(function (data) {
    if (data.done) { stopQrPoll(); qrStatus.textContent = "登录成功，正在刷新…"; closeLoginModal(); loadPending(true); loadMessages(false); return; }
    if (data.expired) { stopQrPoll(); qrStatus.textContent = "二维码已失效，请重新获取。"; return; }
    if (data.cancelled) { stopQrPoll(); qrStatus.textContent = "已取消登录。"; return; }
    if (data.message) qrStatus.textContent = data.message;
  }).catch(function (error) { qrStatus.textContent = "轮询失败：" + error.message; });
}

function startQr() {
  stopQrPoll(); qrStatus.textContent = "正在获取二维码…";
  fetch(apiUrl("/api/qr/start"), { method: "POST", headers: { Accept: "application/json" } }).then(parseJsonOrThrow).then(function (data) {
    if (!data.ok) { qrStatus.textContent = data.error || "获取二维码失败"; return; }
    state.currentToken = data.token; qrImg.src = data.qr_png; qrStatus.textContent = "请用学习通 App 扫码…"; state.pollTimer = window.setInterval(pollOnce, 2000); pollOnce();
  }).catch(function (error) { qrStatus.textContent = "请求失败：" + error.message; });
}

function submitPassword() {
  var username = pwdUser.value.trim(); var password = pwdPass.value;
  if (!username || !password) { pwdStatus.textContent = "请填写账号与密码"; return; }
  pwdStatus.textContent = "正在登录…"; pwdSubmit.disabled = true;
  fetch(apiUrl("/api/login/password"), { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify({ username: username, password: password }) }).then(parseJsonOrThrow).then(function (data) {
    if (!data.ok) { pwdStatus.textContent = data.error || "登录失败"; return; }
    pwdStatus.textContent = "登录成功，正在刷新…"; pwdPass.value = ""; closeLoginModal(); loadPending(true); loadMessages(false);
  }).catch(function (error) { pwdStatus.textContent = "请求失败：" + error.message; }).finally(function () { pwdSubmit.disabled = false; });
}

/* ── 智行校园：企业微信扫码登录弹窗 ───────────────────────────────── */
var zxLoginReturnFocus = null;
var zxQrToken = null;
var zxQrTimer = null;

function openZxLoginModal() {
  zxLoginReturnFocus = document.activeElement;
  zxModal.classList.remove("hidden");
  zxQrStatus.textContent = ""; zxQrImg.removeAttribute("src");
  openFocusLayer(zxModal, $("zx-qr-retry"));
  startZxQr();
}

function closeZxLoginModal() {
  zxModal.classList.add("hidden"); stopZxPoll(); zxQrImg.removeAttribute("src");
  if (focusLayer.element === zxModal) closeFocusLayer(false);
  if (zxLoginReturnFocus && document.contains(zxLoginReturnFocus) && !zxLoginReturnFocus.disabled) zxLoginReturnFocus.focus({ preventScroll: true });
  zxLoginReturnFocus = null;
}

function stopZxPoll() {
  if (zxQrTimer !== null) { window.clearInterval(zxQrTimer); zxQrTimer = null; }
  zxQrToken = null;
}

function pollZxOnce() {
  if (!zxQrToken) return;
  fetch(apiUrl("/api/zx/qr/poll?token=" + encodeURIComponent(zxQrToken)), { headers: { Accept: "application/json" } }).then(parseJsonOrThrow).then(function (data) {
    if (data.done) {
      stopZxPoll(); zxQrStatus.textContent = "登录成功，正在刷新…";
      closeZxLoginModal(); showToast("智行 Token 已更新");
      loadJwciStatus(); loadSchedule(false, true); return;
    }
    if (data.expired) { stopZxPoll(); zxQrStatus.textContent = data.message || "二维码已失效，请重新获取。"; return; }
    if (data.message) zxQrStatus.textContent = data.message;
  }).catch(function (error) { zxQrStatus.textContent = "轮询失败：" + error.message; });
}

function startZxQr() {
  stopZxPoll(); zxQrStatus.textContent = "正在获取二维码…";
  fetch(apiUrl("/api/zx/qr/start"), { method: "POST", headers: { Accept: "application/json" } }).then(parseJsonOrThrow).then(function (data) {
    if (!data.ok) { zxQrStatus.textContent = data.error || "获取二维码失败"; return; }
    zxQrToken = data.token; zxQrImg.src = data.qr_png; zxQrStatus.textContent = "请用企业微信扫码…";
    zxQrTimer = window.setInterval(pollZxOnce, 2000); pollZxOnce();
  }).catch(function (error) { zxQrStatus.textContent = "请求失败：" + error.message; });
}

function refreshZxToken() {
  var btn = $("zx-refresh");
  var hint = $("zx-hint");
  if (btn) btn.disabled = true;
  if (hint) hint.textContent = "正在用已保存 Cookie 换发 Token…";
  fetch(apiUrl("/api/zx/refresh"), { method: "POST", headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok) {
        var msg = data.error || "刷新失败";
        if (hint) hint.textContent = msg;
        showToast("免扫码刷新失败：" + msg);
        return;
      }
      showToast(data.cookie_refreshed ? "智行 Token 已刷新，Cookie 已滚动更新" : "智行 Token 已刷新");
      loadJwciStatus(); loadSchedule(false, true);
    })
    .catch(function (error) {
      var msg = error.message || "请求失败";
      if (hint) hint.textContent = msg;
      showToast("免扫码刷新失败：" + msg);
    })
    .finally(function () { if (btn) btn.disabled = false; });
}

(function bindZxActions() {
  var login = $("zx-login");
  if (login) login.addEventListener("click", openZxLoginModal);
  var refresh = $("zx-refresh");
  if (refresh) refresh.addEventListener("click", refreshZxToken);
  var retry = $("zx-qr-retry");
  if (retry) retry.addEventListener("click", startZxQr);
  var close = $("zx-qr-close");
  if (close) close.addEventListener("click", closeZxLoginModal);
  var headClose = $("zx-modal-close");
  if (headClose) headClose.addEventListener("click", closeZxLoginModal);
  if (zxModal) zxModal.querySelector(".modal-backdrop").addEventListener("click", closeZxLoginModal);
}());

/* ── 数据源（统一数据层）：列表渲染 + 手动拉取 ─────────────────────── */
function fmtFeedTime(sec) {
  if (!sec) return "—";
  var d = new Date(sec * 1000);
  var p = function (n) { return (n < 10 ? "0" : "") + n; };
  return d.getFullYear() + "-" + p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
}

function loadFeedSources() {
  var box = $("feed-sources-list");
  if (!box) return;
  fetch(apiUrl("/api/feed/sources")).then(parseJsonOrThrow).then(function (data) {
    if (!data.ok) throw new Error(data.error || "读取失败");
    if (!data.items.length) { box.innerHTML = '<p class="feed-empty">还没有注册的数据源</p>'; return; }
    box.innerHTML = data.items.map(function (s) {
      var mode = s.mode === "push" ? "实时推送" : "定时拉取";
      var status = s.last_error
        ? '<span class="connection-status waiting">异常</span>'
        : (s.last_pull ? '<span class="connection-status connected">正常</span>' : '<span class="connection-status waiting">待拉取</span>');
      var pullBtn = s.mode === "pull"
        ? '<button class="text-button" type="button" data-feed-pull="' + escapeAttr(s.key) + '">立即拉取</button>'
        : "";
      var err = s.last_error ? '<p class="feed-error">' + escapeHtml(s.last_error) + '</p>' : "";
      var interval = s.mode === "push"
        ? "随消息到达自动入库"
        : "间隔 " + (s.poll_interval_sec >= 3600 ? Math.round(s.poll_interval_sec / 3600 * 10) / 10 + " 小时" : Math.round(s.poll_interval_sec / 60) + " 分钟");
      return '<div class="feed-source-row">'
        + '<div class="feed-source-head"><strong>' + escapeHtml(s.label || s.key) + '</strong>'
        + '<span class="feed-source-key">' + escapeHtml(s.key) + ' · ' + mode + '</span>' + status + '</div>'
        + '<div class="feed-source-meta">' + interval + ' · 上次拉取 ' + fmtFeedTime(s.last_pull) + ' · 已归档 ' + s.items + ' 条</div>'
        + err + pullBtn + '</div>';
    }).join("");
  }).catch(function (e) {
    box.innerHTML = '<p class="feed-empty">' + escapeHtml(e.message || String(e)) + '</p>';
  });
}

(function bindFeedSourceActions() {
  var box = $("feed-sources-list");
  if (box) box.addEventListener("click", function (ev) {
    var btn = ev.target.closest ? ev.target.closest("button[data-feed-pull]") : null;
    if (!btn) return;
    btn.disabled = true;
    btn.textContent = "拉取中…";
    fetch(apiUrl("/api/feed/sources/" + encodeURIComponent(btn.dataset.feedPull) + "/pull"), { method: "POST" })
      .then(parseJsonOrThrow)
      .then(function (d) {
        showToast(d.ok ? "已拉取" : "拉取失败：" + (d.error || "未知"));
        loadFeedSources();
      })
      .catch(function (e) { btn.disabled = false; btn.textContent = "立即拉取"; showToast("拉取失败：" + e.message); });
  });
  var refresh = $("feed-sources-refresh");
  if (refresh) refresh.addEventListener("click", loadFeedSources);
}());

/* ── 教务系统：状态、登录窗口轮询与课表同步 ───────────────────────── */
var jwciLoginToken = null;
var jwciLoginTimer = null;

function stopJwciPoll() {
  if (jwciLoginTimer !== null) {
    window.clearInterval(jwciLoginTimer);
    jwciLoginTimer = null;
  }
  jwciLoginToken = null;
}

function loadJwciStatus() {
  fetch(apiUrl("/api/jwci/status"), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok) return;
      var badge = $("manager-jwci-status");
      if (badge) {
        badge.className = "connection-status " + (data.cookies_saved ? "connected" : "waiting");
        badge.textContent = data.cookies_saved ? "已登录" : "未登录";
      }
      var deleteBtn = $("jwci-credentials-delete");
      if (deleteBtn) deleteBtn.hidden = !data.credentials_configured;
      var semesterInput = $("jwci-semester");
      var cacheRows = (data.cache && data.cache.semesters) || [];
      var latest = cacheRows[0];
      if (semesterInput && !semesterInput.value.trim() && (latest ? latest.semester : data.suggested_semester)) {
        semesterInput.value = latest ? latest.semester : data.suggested_semester;
      }
      var week1Input = $("jwci-week1");
      if (week1Input && !week1Input.value && latest && latest.week1_monday) week1Input.value = latest.week1_monday;
      var cacheNote = $("jwci-cache-note");
      if (cacheNote) {
        cacheNote.textContent = latest
          ? "已缓存 " + latest.semester + " · 理论 " + latest.theory + " / 实验 " + latest.experimental + " · 更新于 " + (latest.updated_at ? fmtScheduleTimestamp(latest.updated_at) : "未知时间")
          : "尚无教务课表缓存。完成登录后填写学期并同步。";
      }
      var zxBadge = $("manager-zx-status");
      if (zxBadge) {
        zxBadge.className = "connection-status " + (data.zx_token_saved ? "connected" : "waiting");
        zxBadge.textContent = data.zx_token_saved ? "已登录" : "未登录";
      }
      var zxHint = $("zx-hint");
      if (zxHint) {
        var hint = data.suggested_semester ? "当前学期推断为 " + data.suggested_semester + "。" : "";
        hint += data.zx_token_saved
          ? "Token 更新于 " + (data.zx_token_saved_time ? fmtScheduleTimestamp(data.zx_token_saved_time) : "未知时间") + "；过期后先试「免扫码刷新」，Cookie 失效再「扫码更新」。"
          : "还没有 Token：点「扫码更新」用企业微信扫码；本地仍有有效 Cookie 时可先试「免扫码刷新」。";
        zxHint.textContent = hint;
      }
    })
    .catch(function () {
      var badge = $("manager-jwci-status");
      if (badge) { badge.className = "connection-status waiting"; badge.textContent = "读取失败"; }
    });
}

function pollJwciLogin() {
  if (!jwciLoginToken) return;
  var status = $("jwci-login-status");
  fetch(apiUrl("/api/jwci/login/poll?token=" + encodeURIComponent(jwciLoginToken)), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (data.done) {
        stopJwciPoll();
        if (status) status.textContent = data.message || "教务登录成功，Cookie 已保存。";
        showToast("教务登录成功");
        loadJwciStatus();
        loadSchedule(false);
        return;
      }
      if (data.expired || !data.ok) {
        stopJwciPoll();
        if (status) status.textContent = data.message || data.error || "教务登录窗口已结束";
        loadJwciStatus();
        return;
      }
      if (data.message && status) status.textContent = data.message;
    })
    .catch(function (error) {
      stopJwciPoll();
      if (status) status.textContent = "读取登录状态失败：" + error.message;
    });
}

function startJwciLogin() {
  var status = $("jwci-login-status");
  var btn = $("jwci-login");
  if (btn) btn.disabled = true;
  if (status) status.textContent = "正在打开教务登录窗口…";
  stopJwciPoll();
  fetch(apiUrl("/api/jwci/login/start"), { method: "POST", headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok) { if (status) status.textContent = data.error || "打开登录窗口失败"; return; }
      if (status) status.textContent = data.message || "请在教务登录窗口中完成登录。";
      jwciLoginToken = data.token;
      jwciLoginTimer = window.setInterval(pollJwciLogin, 2000);
      pollJwciLogin();
    })
    .catch(function (error) { if (status) status.textContent = "请求失败：" + error.message; })
    .finally(function () { if (btn) btn.disabled = false; });
}

function syncJwciSchedule() {
  var semesterInput = $("jwci-semester");
  var week1Input = $("jwci-week1");
  var status = $("jwci-login-status");
  var btn = $("jwci-sync");
  var semester = semesterInput ? semesterInput.value.trim() : "";
  if (!semester) { showToast("请先填写学期，如 2025-2026-1"); return; }
  if (btn) btn.disabled = true;
  if (status) status.textContent = "正在同步教务课表…";
  fetch(apiUrl("/api/jwci/sync"), { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: JSON.stringify({ semester: semester, week1_monday: week1Input ? week1Input.value : "" }) })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok) {
        if (status) status.textContent = data.error || "教务课表同步失败";
        showToast(data.error || "教务课表同步失败");
        return;
      }
      var counts = data.counts || {};
      if (status) status.textContent = "已同步 " + data.semester + "：理论 " + (counts.theory || 0) + " · 实验 " + (counts.experimental || 0) + " 门";
      showToast("教务课表已同步");
      loadJwciStatus();
      loadSchedule(false);
    })
    .catch(function (error) {
      if (status) status.textContent = "同步失败：" + error.message;
      showToast("同步失败：" + error.message);
    })
    .finally(function () { if (btn) btn.disabled = false; });
}

function deleteJwciCredentials() {
  fetch(apiUrl("/api/jwci/credentials"), { method: "DELETE", headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      showToast(data.ok ? "已删除本地教务账密" : (data.error || "删除失败"));
      loadJwciStatus();
    })
    .catch(function (error) { showToast("删除失败：" + error.message); });
}

(function bindJwciActions() {
  var login = $("jwci-login");
  if (login) login.addEventListener("click", startJwciLogin);
  var sync = $("jwci-sync");
  if (sync) sync.addEventListener("click", syncJwciSchedule);
  var del = $("jwci-credentials-delete");
  if (del) del.addEventListener("click", deleteJwciCredentials);
}());
