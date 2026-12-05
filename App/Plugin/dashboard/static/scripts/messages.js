/* 学习通收件箱消息列表（只读） */
function fmtMessageTime(value) {
  if (!value) return "时间未提供";
  var date = new Date(value);
  if (isNaN(date.getTime())) return String(value);
  return date.toLocaleString("zh-CN", { year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}

function messagePreview(value) {
  var text = String(value || "").replace(/\s+/g, " ").trim();
  return text.length > 180 ? text.slice(0, 180) + "…" : text;
}

function renderMessages() {
  var target = $("message-list");
  var count = $("message-count");
  if (!target || !count) return;
  if (!state.messagesLoaded) {
    count.textContent = "正在同步";
    target.innerHTML = '<div class="loading-state"><span class="spinner" aria-hidden="true"></span><span>正在读取学习通消息</span></div>';
    return;
  }
  if (!state.messagesOk && state.messages.length === 0) {
    count.textContent = "同步失败";
    target.innerHTML = '<div class="empty-state message-empty"><span class="empty-symbol" aria-hidden="true">!</span><div><strong>暂时无法读取学习通消息</strong><span>' + escapeHtml(state.messageError || "请检查学习通登录状态后重试。") + '</span></div></div>';
    return;
  }
  var unread = state.messages.filter(function (row) { return row.unread; }).length;
  count.textContent = state.messages.length + " 条 · " + unread + " 条未读";
  if (state.messages.length === 0) {
    target.innerHTML = '<div class="empty-state message-empty"><span class="empty-symbol" aria-hidden="true">✓</span><div><strong>暂无消息</strong><span>学习通当前没有可展示的消息。</span></div></div>';
    return;
  }
  target.innerHTML = state.messages.map(function (row) {
    var unreadClass = row.unread ? " message-row-unread" : "";
    var title = escapeHtml(row.title || "无标题消息");
    var sender = escapeHtml(row.sender || "学习通");
    var preview = escapeHtml(messagePreview(row.content) || "打开原站查看完整内容");
    var time = escapeHtml(fmtMessageTime(row.sent_at));
    var openUrl = escapeAttr(safeUrl(row.url, "https://notice.chaoxing.com/pc/notice/myNotice"));
    var openLabel = escapeAttr("打开消息：" + (row.title || "无标题消息"));
    return '<article class="message-row' + unreadClass + '"><span class="message-state" aria-label="' + (row.unread ? "未读" : "已读") + '"></span><div class="message-main"><div class="message-meta"><strong>' + sender + '</strong><time>' + time + '</time></div><h3>' + title + '</h3><p>' + preview + '</p></div><a class="message-open" href="' + openUrl + '" target="_blank" rel="noopener" aria-label="' + openLabel + '" title="在学习通查看">↗</a></article>';
  }).join("");
}

function loadMessages(showMessage) {
  return fetch(apiUrl("/api/messages?limit=50"), { headers: { Accept: "application/json" } })
    .then(parseJsonOrThrow)
    .then(function (data) {
      state.messagesLoaded = true;
      state.messagesOk = !!data.ok;
      state.messageError = data.ok ? "" : (data.need_qr_refresh ? "学习通会话已失效，请更新登录状态。" : (data.error || "消息同步失败"));
      state.messages = (data.ok && Array.isArray(data.items)) ? data.items.slice() : [];
      state.messages.sort(function (a, b) {
        var ta = a.sent_at ? Date.parse(a.sent_at) : 0;
        var tb = b.sent_at ? Date.parse(b.sent_at) : 0;
        return (tb || 0) - (ta || 0);
      });
      updateMetrics();
      renderMessages();
      if (showMessage) showToast(state.messagesOk ? "消息已刷新" : state.messageError);
      return data;
    })
    .catch(function (error) {
      state.messagesLoaded = true;
      state.messagesOk = false;
      state.messages = [];
      state.messageError = "同步失败：" + error.message;
      updateMetrics();
      renderMessages();
      if (showMessage) showToast(state.messageError);
      return null;
    });
}