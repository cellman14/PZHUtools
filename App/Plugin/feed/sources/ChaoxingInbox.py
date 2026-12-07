"""学习通收件箱拉取源（feed 适配器）。

策略：重拉窗口 + 存档去重——idCode 是稳定原生 id，无需游标；
unread 变化走 FeedStore 状态白名单自然更新（unread→read 只是状态刷新，
不产生新条目，也不发事件——收件箱的"检测"由待办源负责，这里只做归档）。

登录失效 / 上游失败由 Data 门面抛 Kernel 异常 → 源健康态记错 + 退避，
不影响其他源。
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Callable

from ..FeedItem import FeedItem
from ..FeedSourceRegistry import MODE_PULL, FetchResult, SourceSpec

CHANNEL = "chaoxing"
KIND = "message"
DEFAULT_LIMIT = 50          # 拉取窗口：收件箱足够覆盖两轮拉取之间的增量
DEFAULT_INTERVAL_SEC = 1800


def _ts_ms(sent_at: str) -> int:
    """收件箱 ISO 时间 → 毫秒；解析失败用当前时间（时间不是本源的判定维度）。"""
    try:
        return int(datetime.fromisoformat(str(sent_at)).timestamp() * 1000)
    except (TypeError, ValueError, OverflowError):
        return int(time.time() * 1000)


def _to_item(row: dict) -> FeedItem:
    title = str(row.get("title") or "")
    content = str(row.get("content") or "")
    text = (title + "\n" + content).strip() if content else title
    return FeedItem(
        channel=CHANNEL,
        kind=KIND,
        chat_key="inbox",
        native_id=str(row.get("message_id") or ""),
        ts=_ts_ms(str(row.get("sent_at") or "")),
        sender_id="",
        sender_name=str(row.get("sender") or "学习通"),
        text=text,
        link=str(row.get("url") or ""),
        state={"unread": bool(row.get("unread", False))},
    )


def make_source(
    xuexitong,
    *,
    rows_provider: Callable[[], list[dict]] | None = None,
    poll_interval_sec: int = DEFAULT_INTERVAL_SEC,
    label: str = "学习通收件箱",
) -> SourceSpec:
    """构造收件箱源。rows_provider 注入点供测试替换真实抓取（不碰会话与网络）。"""
    provider = rows_provider or (
        lambda: xuexitong.messages(limit=DEFAULT_LIMIT) or []
    )

    def fetch(store) -> FetchResult:
        rows = provider() or []
        return FetchResult(items=[_to_item(row) for row in rows])

    return SourceSpec(channel=CHANNEL, kind=KIND, mode=MODE_PULL, label=label,
                      fetch=fetch, poll_interval_sec=poll_interval_sec)
