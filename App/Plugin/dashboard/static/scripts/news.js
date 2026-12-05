/* 校园公告与要闻：列表、频道筛选、手动抓取与总览摘要 */
var NEWS_CHANNEL_LABELS = { board: "公告栏", pdyw: "攀大要闻", tzgg: "通知公告" };
var NEWS_STATUS_NOTES = { partial: "详情未取全", list_only: "详情未取全", empty: "正文为空", attachment_only: "仅附件", pdf_only: "PDF 原文" };
var newsWaitTimer = null;

function newsChannelLabel(key) {
  return NEWS_CHANNEL_LABELS[key] || key || "公告";
}

function fmtNewsDate(value) {
  var text = String(value || "");
  return text ? text.replace(/-/g, "/") : "日期未标注";
}

function newsStatusNote(row) {
  return NEWS_STATUS_NOTES[row.status] || "";
}

function newsMetaText(row) {
  return [newsChannelLabel(row.channel), row.department || row.source, fmtNewsDate(row.published_at), newsStatusNote(row)].filter(Boolean).join(" · ");
}

function newsRowHtml(row) {
  var url = safeUrl(row.url, "");
  var title = url
    ? '<a href="' + escapeAttr(url) + '" target="_blank" rel="noopener">' + escapeHtml(row.title || "未命名公告") + '</a>'
    : escapeHtml(row.title || "未命名公告");
  var snippetText = String(row.snippet || row.summary || "").trim();
  var snippet = snippetText ? '<p class="news-snippet">' + escapeHtml(snippetText) + '</p>' : "";
  var attachment = (row.attachments && row.attachments.length)
    ? '<span class="news-attachment">附件 ' + row.attachments.length + '</span>'
    : "";
  return '<article class="news-row"><div class="news-main"><h3>' + title + '</h3>' + snippet + '</div><div class="news-meta"><span>' + escapeHtml(newsMetaText(row)) + '</span>' + attachment + '</div></article>';
}

function newsMiniRowHtml(row) {
  var url = safeUrl(row.url, "");
  var title = url
    ? '<a href="' + escapeAttr(url) + '" target="_blank" rel="noopener">' + escapeHtml(row.title || "未命名公告") + '</a>'
    : escapeHtml(row.title || "未命名公告");
  return '<article class="news-mini-row"><span class="news-mini-channel">' + escapeHtml(newsChannelLabel(row.channel)) + '</span><div class="news-main"><strong>' + title + '</strong><small>' + escapeHtml(fmtNewsDate(row.published_at) + (row.department ? " · " + row.department : "")) + '</small></div></article>';
}

function filteredNews() {
  if (!state.newsChannel) return state.news;
  return state.news.filter(function (row) { return row.channel === state.newsChannel; });
}

function renderNews() {
  var target = $("news-list");
  if (!target) return;
  syncNewsTabs();
  var count = $("news-count");
  var rows = filteredNews();
  if (count) {
    count.textContent = state.newsChannel
      ? newsChannelLabel(state.newsChannel) + "（" + rows.length + " 条）"
      : "公告列表（" + state.news.length + " 条）";
  }
  if (!state.newsLoaded) {
    target.innerHTML = '<div class="loading-state"><span class="spinner" aria-hidden="true"></span><span>正在读取公告</span></div>';
    return;
  }
  if (!state.newsOk) {
    target.innerHTML = '<div class="empty-state message-empty"><span class="empty-symbol" aria-hidden="true">!</span><div><strong>暂时无法读取公告</strong><span>' + escapeHtml(state.newsError || "请稍后重试。") + '</span></div></div>';
    return;
  }
  if (!rows.length) {
    target.innerHTML = '<div class="empty-state message-empty"><span class="empty-symbol" aria-hidden="true">✓</span><div><strong>暂无' + escapeHtml(state.newsChannel ? newsChannelLabel(state.newsChannel) : "") + '公告</strong><span>点击“立即抓取”从校园站点同步。</span></div></div>';
    return;
  }
  target.innerHTML = rows.map(newsRowHtml).join("");
}

function syncNewsTabs() {
  document.querySelectorAll(".news-tab").forEach(function (tab) {
    var active = (tab.getAttribute("data-news-channel") || "") === state.newsChannel;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", active ? "true" : "false");
  });
}

function renderOverviewNews() {
  var target = $("overview-news");
  if (!target) return;
  if (!state.newsLoaded) return;
  if (!state.newsOk) {
    target.innerHTML = '<p class="feed-empty">公告暂不可用：' + escapeHtml(state.newsError || "请稍后重试") + '</p>';
    return;
  }
  var rows = state.news.slice(0, 5);
  if (!rows.length) {
    target.innerHTML = '<p class="feed-empty">还没有归档公告，点击公告页的“立即抓取”。</p>';
    return;
  }
  target.innerHTML = rows.map(newsMiniRowHtml).join("");
}

function loadNews(showMessage) {
  return fetch(apiUrl("/api/news?limit=80"), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      state.newsLoaded = true;
      state.newsOk = !!data.ok;
      state.news = (data.ok && Array.isArray(data.items)) ? data.items : [];
      state.newsError = data.ok ? "" : (data.error || "公告读取失败");
      renderNews();
      renderOverviewNews();
      updateMetrics();
      if (showMessage) showToast(state.newsOk ? "公告已刷新" : state.newsError);
      return data;
    })
    .catch(function (error) {
      state.newsLoaded = true;
      state.newsOk = false;
      state.news = [];
      state.newsError = "同步失败：" + error.message;
      renderNews();
      renderOverviewNews();
      updateMetrics();
      if (showMessage) showToast(state.newsError);
      return null;
    });
}

function stopNewsWait() {
  if (newsWaitTimer !== null) {
    clearInterval(newsWaitTimer);
    newsWaitTimer = null;
  }
}

function waitNewsRefresh() {
  var attempts = 0;
  stopNewsWait();
  newsWaitTimer = setInterval(function () {
    attempts += 1;
    fetch(apiUrl("/api/news/sources"), { headers: { Accept: "application/json" } })
      .then(parseJsonOrThrow)
      .then(function (data) {
        var running = data.ok && data.refresher && data.refresher.running;
        if (running && attempts < 30) return;
        stopNewsWait();
        loadNews(false).then(function () {
          var failed = data.ok && data.refresher && data.refresher.last_error;
          showToast(failed ? "部分频道抓取失败，稍后会自动重试" : "公告已更新");
        });
      })
      .catch(function () {
        if (attempts < 30) return;
        stopNewsWait();
        loadNews(false);
      });
  }, 2000);
}

function refreshNews() {
  var btn = $("refresh-news");
  if (btn) btn.disabled = true;
  return fetch(apiUrl("/api/news/refresh"), { method: "POST", headers: { Accept: "application/json", "Content-Type": "application/json" }, body: "{}" })
    .then(parseJsonOrThrow)
    .then(function (data) {
      if (!data.ok || data.started === false) {
        showToast(data.reason || data.error || "刷新未启动");
        return;
      }
      showToast("已开始抓取校园公告");
      waitNewsRefresh();
    })
    .catch(function (error) { showToast("刷新失败：" + error.message); })
    .finally(function () { if (btn) btn.disabled = false; });
}

(function bindNewsActions() {
  var tabs = $("news-tabs");
  if (tabs) tabs.addEventListener("click", function (ev) {
    var tab = ev.target.closest ? ev.target.closest("[data-news-channel]") : null;
    if (!tab) return;
    state.newsChannel = tab.getAttribute("data-news-channel") || "";
    renderNews();
  });
  var refresh = $("refresh-news");
  if (refresh) refresh.addEventListener("click", refreshNews);
}());
