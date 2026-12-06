/* 前端启动入口：业务实现位于 /static/scripts/*.js */
document.querySelectorAll(".nav-item[data-screen]").forEach(function (item) { item.addEventListener("click", function () { switchScreen(item.getAttribute("data-screen")); }); });
document.querySelectorAll("[data-screen-target]").forEach(function (item) { item.addEventListener("click", function () { switchScreen(item.getAttribute("data-screen-target")); }); });
$("view-all-tasks").addEventListener("click", function () { switchScreen("tasks"); });
$("refresh-all").addEventListener("click", function () { loadPending(true); loadMessages(false); loadSchedule(false); loadNews(false); });
$("refresh-tasks").addEventListener("click", function () { loadPending(true); });
$("refresh-messages").addEventListener("click", function () { loadMessages(true); });
if (mobileMenu) mobileMenu.addEventListener("click", function () { setSidebar(!sidebar.classList.contains("open")); });
if (sidebarToggle) sidebarToggle.addEventListener("click", function () { setSidebarCollapsed(!sidebarCollapsed()); });
if ($("sidebar-backdrop")) $("sidebar-backdrop").addEventListener("click", function () { setSidebar(false); });
document.addEventListener("keydown", function (event) {
  if (event.key !== "Escape") return;
  if (!zxModal.classList.contains("hidden")) { closeZxLoginModal(); return; }
  if (!modal.classList.contains("hidden")) { closeLoginModal(); return; }
  if (sidebar.classList.contains("open")) setSidebar(false);
});
$("manager-qr").addEventListener("click", function () { openLoginModal("qr"); });
$("manager-pwd").addEventListener("click", function () { openLoginModal("pwd"); });
tabQr.addEventListener("click", function () { switchLoginTab("qr"); startQr(); });
tabPwd.addEventListener("click", function () { switchLoginTab("pwd"); });
[tabQr, tabPwd].forEach(function (tab) {
  tab.addEventListener("keydown", function (event) {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    var next = tab === tabQr ? tabPwd : tabQr;
    if (next === tabQr) { switchLoginTab("qr"); startQr(); } else switchLoginTab("pwd");
    next.focus();
  });
});
$("qr-retry").addEventListener("click", startQr);
$("qr-close").addEventListener("click", closeLoginModal);
$("pwd-close").addEventListener("click", closeLoginModal);
$("modal-close").addEventListener("click", closeLoginModal);
modal.querySelector(".modal-backdrop").addEventListener("click", closeLoginModal);
pwdSubmit.addEventListener("click", submitPassword);
pwdPass.addEventListener("keydown", function (event) { if (event.key === "Enter") submitPassword(); });
startClock();
document.addEventListener("visibilitychange", function () {
  if (!document.hidden && typeof refreshTaskCountdown === "function") refreshTaskCountdown();
});
switchScreen("overview");
loadPending(false);
loadMessages(false);
loadFeedSources();
loadSchedule(false);
loadNews(false);