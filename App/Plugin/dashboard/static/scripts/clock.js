/* 顶栏时钟：以服务器时间为准（/api/time 校一次偏移），每秒刷新。
 *
 * 为什么不用浏览器本机时间：待办剩余时间按服务器时钟计算，面板显示的
 * 时间必须与它同源，避免「显示还剩 5 分钟但实际已截止」的错觉。
 * /api/time 不可用时降级为浏览器本机时间，时钟照常走。
 */
var clockOffsetMs = 0;        // 服务器时间 - 浏览器时间；同步成功后用于校正显示
var clockTimer = null;
var CLOCK_SYNC_MS = 10 * 60 * 1000;   // 每 10 分钟重新校时（含休眠唤醒）
var CLOCK_WEEK = ["周日", "周一", "周二", "周三", "周四", "周五", "周六"];

function clockPad(n) { return (n < 10 ? "0" : "") + n; }

function clockRender() {
  var timeEl = $("clock-time");
  if (!timeEl) return;
  var d = new Date(Date.now() + clockOffsetMs);
  var dateEl = $("clock-date");
  if (dateEl) dateEl.textContent = d.getFullYear() + "-" + clockPad(d.getMonth() + 1) + "-" + clockPad(d.getDate()) + " " + CLOCK_WEEK[d.getDay()];
  timeEl.textContent = clockPad(d.getHours()) + ":" + clockPad(d.getMinutes()) + ":" + clockPad(d.getSeconds());
}

function clockSync() {
  fetch(apiUrl("/api/time")).then(function (r) { return r.json(); }).then(function (data) {
    if (!data || !data.ok || !data.ts) return;
    clockOffsetMs = data.ts * 1000 - Date.now();
    clockRender();
    var el = $("topbar-clock");
    if (!el) return;
    var driftMin = Math.round(Math.abs(clockOffsetMs) / 60000);
    // 偏移 ≥1 分钟才提示：几百毫秒的网络延迟不值得报警
    el.classList.toggle("is-drift", driftMin >= 1);
    el.title = driftMin >= 1
      ? "服务器时间（与本机相差约 " + driftMin + " 分钟）"
      : "服务器时间 · " + (data.tz || "本地时区");
  }).catch(function () { /* 接口不可用：继续用本机时间，不打断页面 */ });
}

function startClock() {
  if (!$("topbar-clock") || clockTimer) return;
  clockSync();
  clockRender();
  clockTimer = window.setInterval(clockRender, 1000);
  window.setInterval(clockSync, CLOCK_SYNC_MS);
}