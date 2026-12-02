from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, urlencode, urljoin, urlsplit

import requests

from .session import SessionError

URL_NOTICE_LIST = "https://notice.chaoxing.com/pc/notice/getNoticeList"
NOTICE_PAGE_BASE = "https://notice.chaoxing.com/pc/notice"
NOTICE_ORIGIN = "https://notice.chaoxing.com"


class _PlainTextParser(HTMLParser):
    _SEPARATORS = {
        "br",
        "div",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "li",
        "p",
        "tr",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        if tag in {"script", "style"}:
            self.ignored_depth += 1
        elif not self.ignored_depth and tag in self._SEPARATORS:
            self.parts.append(" ")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self.ignored_depth:
            self.ignored_depth -= 1
        elif not self.ignored_depth and tag in self._SEPARATORS:
            self.parts.append(" ")

    def handle_data(self, data: str) -> None:
        if not self.ignored_depth:
            self.parts.append(data)


@dataclass(frozen=True)
class MessageItem:
    """One received item from the Chaoxing inbox."""

    message_id: str
    title: str
    content: str
    sender: str
    sent_at: str
    unread: bool
    url: str

    def to_json_dict(self) -> dict[str, Any]:
        return asdict(self)


def _text(value: Any) -> str:
    return unescape(str(value or "")).strip()


def _plain_text(value: Any) -> str:
    parser = _PlainTextParser()
    parser.feed(str(value or ""))
    parser.close()
    return " ".join("".join(parser.parts).split())


def _is_zero(value: Any) -> bool:
    return str(value).strip() == "0"


def _safe_source_url(value: Any) -> str:
    raw = _text(value)
    if not raw:
        return ""
    candidate = urljoin(NOTICE_ORIGIN, raw)
    parsed = urlsplit(candidate)
    if parsed.scheme in {"http", "https"} and parsed.netloc:
        return candidate
    return ""


def _message_url(row: dict[str, Any]) -> str:
    source_url = _safe_source_url(row.get("sourceUrl"))
    if source_url:
        return source_url
    message_id = _text(row.get("uuid")) or _text(row.get("idCode"))
    if not message_id:
        return NOTICE_PAGE_BASE
    query = urlencode({"sendTag": _text(row.get("sendTag")) or "0"})
    return f"{NOTICE_PAGE_BASE}/{quote(message_id, safe='')}/detail?{query}"


def _sent_at(value: Any) -> str:
    if value in (None, ""):
        return ""
    try:
        timestamp = float(value)
        if timestamp > 10_000_000_000:
            timestamp /= 1000
        return datetime.fromtimestamp(timestamp).isoformat(timespec="seconds")
    except (TypeError, ValueError, OverflowError, OSError):
        return _text(value)


def parse_message_rows(payload: dict[str, Any], *, limit: int = 50) -> list[MessageItem]:
    """Parse the inbox response without depending on the HTML page templates."""
    if limit < 1:
        return []
    if not isinstance(payload, dict):
        raise SessionError("消息接口返回的 JSON 不是对象")
    if payload.get("status") is not True:
        raise SessionError(f"消息接口返回 status={payload.get('status')!r}: {_text(payload.get('msg'))}")
    notices = payload.get("notices") or {}
    if not isinstance(notices, dict):
        raise SessionError("消息接口缺少 notices 对象")
    rows = notices.get("list") or []
    if not isinstance(rows, list):
        raise SessionError("消息接口的 notices.list 不是数组")

    out: list[MessageItem] = []
    seen: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        message_id = _text(row.get("idCode")) or _text(row.get("uuid"))
        if not message_id or message_id in seen:
            continue
        seen.add(message_id)
        out.append(
            MessageItem(
                message_id=message_id,
                title=_text(row.get("title")) or "无标题消息",
                content=_plain_text(row.get("content")),
                sender=_text(row.get("createrName")) or "学习通",
                sent_at=_sent_at(row.get("insertTime")),
                unread=_is_zero(row.get("isread")) and _is_zero(row.get("redDot")),
                url=_message_url(row),
            )
        )
        if len(out) >= limit:
            break
    return out


def fetch_messages(session: requests.Session, *, limit: int = 50) -> list[MessageItem]:
    """Fetch received messages from the Chaoxing inbox, newest page first."""
    if limit < 1:
        return []
    data = {
        "type": "2",
        "notice_type": "99",
        "lastValue": "",
        "sort": "",
        "folderUUID": "",
        "kw": "",
        "startTime": "",
        "endTime": "",
        "gKw": "",
        "gName": "",
        "year": "",
        "tag": "",
        "fidsCode": "",
        "queryFolderNoticePrevYear": "0",
        "filterSenderPuids": "",
        "filterTags": "",
    }
    try:
        response = session.post(
            URL_NOTICE_LIST,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            timeout=30,
        )
    except requests.RequestException as e:
        raise SessionError(f"Network error calling {URL_NOTICE_LIST}: {e}") from e
    if response.status_code != 200:
        raise SessionError(f"HTTP {response.status_code} from {URL_NOTICE_LIST}")
    try:
        payload = response.json()
    except ValueError as e:
        raise SessionError(f"Invalid JSON from {URL_NOTICE_LIST}: {e}") from e
    return parse_message_rows(payload, limit=limit)
