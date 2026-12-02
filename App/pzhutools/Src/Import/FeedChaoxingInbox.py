"""学习通收件箱拉取源（feed 适配器）。

策略：重拉窗口 + 存档去重——idCode 是稳定原生 id，无需游标；
unread 变化走 FeedStore 状态白名单自然更新（unread→read 只是状态刷新，
不产生新条目，也不发事件——收件箱的"检测"由待办源负责，这里只做归档）。

登录失效 → ChaoxingImportError → 源健康态记错 + 退避，不影响其他源。
"""
from __future__ import annotations

import time
from datetime import datetime
from typing import Callable

from Domain.Service.FeedSourceRegistry import MODE_PULL, FetchResult, SourceSpec
from Domain.Value.FeedItem import FeedItem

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


def _to_item(m) -> FeedItem:
    title = str(getattr(m, "title", "") or "")
    content = str(getattr(m, "content", "") or "")
    text = (title + "\n" + content).strip() if content else title
    return FeedItem(
        channel=CHANNEL,
        kind=KIND,
        chat_key="inbox",
        native_id=str(getattr(m, "message_id", "") or ""),
        ts=_ts_ms(getattr(m, "sent_at", "")),
        sender_id="",
        sender_name=str(getattr(m, "sender", "") or "学习通"),
        text=text,
        link=str(getattr(m, "url", "") or ""),
        state={"unread": bool(getattr(m, "unread", False))},
    )


def make_source(
    cookies_path: str,
    *,
    rows_provider: Callable[[], list] | None = None,
    poll_interval_sec: int = DEFAULT_INTERVAL_SEC,
    label: str = "学习通收件箱",
) -> SourceSpec:
    """构造收件箱源。rows_provider 注入点供测试替换真实抓取（不碰会话与网络）。"""
    if rows_provider is None:
        def rows_provider():  # noqa: F811 - 默认实现：真实会话 + 抓取
            from Import.ChaoxingImport import open_session
            from chaoxing.Src.Boot.ChaoxingBoot import fetch_messages

            session = open_session(cookies_path)
            return fetch_messages(session, limit=DEFAULT_LIMIT) or []

    def fetch(store) -> FetchResult:
        from Import.ChaoxingImport import ChaoxingImportError

        try:
            rows = rows_provider() or []
        except ChaoxingImportError:
            raise
        except Exception as exc:  # noqa: BLE001 - 适配器兜底：任何失败都归为源失败
            raise ChaoxingImportError(f"学习通收件箱拉取失败：{exc}") from exc
        return FetchResult(items=[_to_item(m) for m in rows])

    return SourceSpec(channel=CHANNEL, kind=KIND, mode=MODE_PULL, label=label,
                      fetch=fetch, poll_interval_sec=poll_interval_sec)
