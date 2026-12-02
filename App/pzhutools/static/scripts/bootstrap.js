/*
 * 前端引导：
 * 1. 按顺序加载 HTML 片段（组件 + 页面）并挂载；
 * 2. 按固定顺序读取 scripts/*.js 与 app.js 的源码，合并进一个共享作用域执行。
 *
 * 为什么合并执行而不是各自 <script>：业务模块之间共享大量函数与状态
 * （state、$、showToast、loadPending …）。合并后每个文件只关心自己的职责，
 * 但运行时仍是同一个闭包，且不污染 window。
 *
 * 维护约定：
 * - 新增模块时把文件名加进 SCRIPTS，顺序 = 依赖顺序（被依赖者在前）。
 * - 模块内只写函数与顶层 var；启动时序统一放在 app.js。
 */
(function () {
  "use strict";
  var root = new URL("../", document.currentScript && document.currentScript.src ? document.currentScript.src : location.href).href;
  var COMPONENTS = [
    ["sidebar-mount", "components/sidebar.html"],
    ["topbar-mount", "components/topbar.html"],
    ["modal-mount", "components/modals.html"]
  ];
  var PAGES = ["overview", "schedule", "tasks", "messages", "news", "connections"];
  var SCRIPTS = [
    "scripts/core.js",
    "scripts/clock.js",
    "scripts/overview.js",
    "scripts/schedule.js",
    "scripts/tasks.js",
    "scripts/messages.js",
    "scripts/news.js",
    "scripts/connections.js",
    "scripts/navigation.js",
    "app.js"
  ];

  function load(url) {
    return fetch(root + url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(url + " HTTP " + r.status);
      return r.text();
    });
  }
  function insert(id, html) {
    var mount = document.getElementById(id);
    if (!mount) throw new Error("找不到挂载点：" + id);
    mount.outerHTML = html;
  }
  function fail(error) {
    if (window.console) console.error(error);
    // 片段已挂载后再出错（业务脚本初始化异常）：保留页面，只在顶部提示。
    if (document.documentElement.dataset.fragmentsReady === "true") {
      var bar = document.createElement("div");
      bar.className = "toast visible";
      bar.setAttribute("role", "alert");
      bar.textContent = "前端脚本初始化失败：" + String(error && error.message || error);
      document.body.appendChild(bar);
      return;
    }
    var mount = document.getElementById("page-mount");
    if (!mount) return;
    mount.innerHTML = "";
    var box = document.createElement("div");
    box.className = "empty-screen";
    var h = document.createElement("h2"); h.textContent = "页面加载失败";
    var p = document.createElement("p"); p.textContent = String(error && error.message || error);
    box.appendChild(h); box.appendChild(p); mount.appendChild(box);
  }

  Promise.all(COMPONENTS.map(function (item) { return load(item[1]).then(function (html) { insert(item[0], html); }); }))
    .then(function () { return Promise.all(PAGES.map(function (name) { return load("pages/" + name + ".html"); })); })
    .then(function (htmls) {
      var mount = document.getElementById("page-mount");
      if (!mount) throw new Error("找不到页面挂载点");
      mount.innerHTML = htmls.join("\n");
      document.documentElement.dataset.fragmentsReady = "true";
    })
    .then(function () { return Promise.all(SCRIPTS.map(load)); })
    .then(function (sources) {
      var banner = sources.map(function (src, i) { return "// ==== " + SCRIPTS[i] + " ====\n" + src; }).join("\n");
      var body = '"use strict";\n' + banner + "\n//# sourceURL=pzhutools-app-bundle.js";
      new Function(body)();
      document.documentElement.dataset.appReady = "true";
    })
    .catch(fail);
}());