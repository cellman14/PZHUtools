/* 独立页面的最小运行环境：面板的 core.js 不随工具加载，这里只补工具箱用到的四个全局 */
function $(id) { return document.getElementById(id); }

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

function showToast(message) {
  var el = $("toast");
  if (!el) return;
  el.textContent = message;
  el.classList.add("visible");
  window.clearTimeout(showToast.timer);
  showToast.timer = window.setTimeout(function () { el.classList.remove("visible"); }, 2600);
}

document.addEventListener("DOMContentLoaded", function () {
  initToolbox();
});
