/* 共享状态、DOM 工具、API 工具与侧栏基础能力 */
var API_PORT = 8768;
var state = {
  pending: [], messages: [], apiOk: false, messagesLoaded: false, messagesOk: false, messageError: "", pollTimer: null, currentToken: null, activeScreen: "overview",
  schedule: { theory: [], experimental: [], daily: [], weekly: [], semester: "" },
  scheduleOk: false, scheduleLoaded: false, scheduleCached: false, scheduleSource: "", scheduleUpdatedAt: "", scheduleError: "", week1Monday: "", selectedWeek: null,
  news: [], newsOk: false, newsLoaded: false, newsError: "", newsChannel: ""
};
var screenNames = { overview: "总览", schedule: "课表", tasks: "待办清单", messages: "收件箱", news: "公告与要闻", connections: "连接管理" };

function apiUrl(path) {
  return location.protocol === "file:" ? "http://127.0.0.1:" + API_PORT + path : path;
}

function $(id) { return document.getElementById(id); }

var statusEl = $("metric-status");
var statusCaption = $("metric-status-caption");
var lastSync = $("last-sync");
var modal = $("login-modal");
var panelQr = $("panel-qr");
var panelPwd = $("panel-pwd");
var tabQr = $("tab-qr");
var tabPwd = $("tab-pwd");
var qrImg = $("qr-img");
var qrStatus = $("qr-status");
var pwdUser = $("pwd-user");
var pwdPass = $("pwd-pass");
var pwdStatus = $("pwd-status");
var pwdSubmit = $("pwd-submit");
var zxModal = $("zx-login-modal");
var zxQrImg = $("zx-qr-img");
var zxQrStatus = $("zx-qr-status");
var toastEl = $("toast");
var sidebar = $("sidebar");
var sidebarToggle = $("sidebar-toggle");
var mobileMenu = $("mobile-menu");
var focusLayer = { element: null, restore: null, keydown: null };
function focusableElements(root) {
  return Array.from(root.querySelectorAll('a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), summary, [tabindex]:not([tabindex="-1"])')).filter(function (el) { return !el.hidden && el.getClientRects().length > 0; });
}
function openFocusLayer(element, initial) {
  closeFocusLayer(false);
  focusLayer.element = element;
  focusLayer.restore = document.activeElement;
  focusLayer.keydown = function (event) {
    if (event.key !== "Tab" || focusLayer.element !== element) return;
    var items = focusableElements(element);
    if (!items.length) { event.preventDefault(); return; }
    var first = items[0]; var last = items[items.length - 1];
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  };
  document.addEventListener("keydown", focusLayer.keydown);
  var target = initial || focusableElements(element)[0];
  if (target) window.setTimeout(function () { target.focus(); }, 0);
}
function closeFocusLayer(restore) {
  if (focusLayer.keydown) document.removeEventListener("keydown", focusLayer.keydown);
  var target = focusLayer.restore;
  focusLayer = { element: null, restore: null, keydown: null };
  if (restore !== false && target && document.contains(target) && !target.disabled) target.focus({ preventScroll: true });
}
function setSidebar(open) {
  sidebar.classList.toggle("open", open);
  document.body.classList.toggle("sidebar-open", open);
  if (mobileMenu) {
    mobileMenu.setAttribute("aria-expanded", open ? "true" : "false");
    mobileMenu.setAttribute("aria-label", open ? "关闭导航" : "打开导航");
  }
  if (open) {
    var first = sidebar.querySelector(".nav-item.active") || sidebar.querySelector(".nav-item");
    openFocusLayer(sidebar, first);
  } else if (focusLayer.element === sidebar) closeFocusLayer(true);
}
var SIDEBAR_STATE_KEY = "pzhutools.sidebarCollapsed";
function sidebarCollapsed() {
  return document.documentElement.classList.contains("sidebar-collapsed");
}
function setSidebarCollapsed(collapsed) {
  document.documentElement.classList.toggle("sidebar-collapsed", collapsed);
  if (sidebarToggle) {
    var label = collapsed ? "展开侧边栏" : "收起侧边栏";
    sidebarToggle.setAttribute("aria-expanded", collapsed ? "false" : "true");
    sidebarToggle.setAttribute("aria-label", label);
    sidebarToggle.setAttribute("title", label);
    var labelEl = sidebarToggle.querySelector(".nav-toggle-label");
    if (labelEl) labelEl.textContent = label;
  }
  try { window.localStorage.setItem(SIDEBAR_STATE_KEY, collapsed ? "1" : "0"); } catch (error) {}
}
setSidebarCollapsed(sidebarCollapsed());
if (window.matchMedia) {
  var wideQuery = window.matchMedia("(min-width: 761px)");
  var onWide = function (e) { if (e.matches && sidebar.classList.contains("open")) setSidebar(false); };
  if (wideQuery.addEventListener) wideQuery.addEventListener("change", onWide); else if (wideQuery.addListener) wideQuery.addListener(onWide);
}
(function renderOverviewEyebrow() {
  var el = $("overview-eyebrow");
  if (!el) return;
  var now = new Date();
  var days = ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY"];
  var mm = String(now.getMonth() + 1).padStart(2, "0");
  var dd = String(now.getDate()).padStart(2, "0");
  el.textContent = days[now.getDay()] + " · " + mm + "/" + dd + " · PZHUTOOLS";
})();

function escapeHtml(value) {
  var div = document.createElement("div");
  div.textContent = value == null ? "" : String(value);
  return div.innerHTML;
}

function escapeAttr(value) {
  return String(value == null ? "" : value)
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function safeUrl(value, fallback) {
  try {
    var url = new URL(String(value || ""), location.href);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : fallback;
  } catch (error) {
    return fallback;
  }
}

function showToast(message) {
  toastEl.textContent = message;
  toastEl.classList.add("visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(function () { toastEl.classList.remove("visible"); }, 2600);
}

function parseJsonOrThrow(response) {
  return response.text().then(function (text) {
    try { return JSON.parse(text); } catch (error) { throw new Error("服务器返回了无法识别的响应（HTTP " + response.status + "）。"); }
  });
}