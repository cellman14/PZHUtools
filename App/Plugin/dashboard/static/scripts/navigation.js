/* 页面切换与页面进入行为 */
function switchScreen(name) {
  if (!screenNames[name]) return;
  state.activeScreen = name;
  document.querySelectorAll("[data-screen-view]").forEach(function (screen) {
    var active = screen.getAttribute("data-screen-view") === name;
    screen.classList.toggle("active", active);
    screen.hidden = !active;
  });
  document.querySelectorAll(".nav-item[data-screen]").forEach(function (item) {
    var active = item.getAttribute("data-screen") === name;
    item.classList.toggle("active", active);
    if (active) item.setAttribute("aria-current", "page"); else item.removeAttribute("aria-current");
  });
  $("screen-label").textContent = screenNames[name];
  setSidebar(false);
  if (name === "tasks") renderTasks("task-screen-list", "今天没有待办");
  if (name === "messages") renderMessages();
  if (name === "schedule") { renderSchedule(); if (!state.scheduleLoaded) loadSchedule(false); }
  if (name === "news") { renderNews(); if (!state.newsLoaded) loadNews(false); }
  if (name === "connections") { loadFeedSources(); loadJwciStatus(); }
}