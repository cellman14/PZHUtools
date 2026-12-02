"""日期解析与毫秒时间戳（固定 Asia/Shanghai，避免主机时区漂移）。"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone

TZ = timezone(timedelta(hours=8))


def parse_detail_date(text: str) -> str:
    match = re.search(
        r"(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})",
        str(text or ""),
    )
    if not match:
        return ""
    try:
        return date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
    except ValueError:
        return ""


def parse_board_list_date(text: str, today: date | None = None) -> tuple[str, bool]:
    """公告栏列表只有 MM/DD；按“未来日期归上一年”推断年份。"""
    match = re.search(r"(\d{1,2})\s*/\s*(\d{1,2})", str(text or ""))
    if not match:
        return "", True
    month, day = int(match.group(1)), int(match.group(2))
    current = today or datetime.now(TZ).date()
    try:
        candidate = date(current.year, month, day)
    except ValueError:
        return "", True
    if candidate > current + timedelta(days=1):
        try:
            candidate = date(current.year - 1, month, day)
        except ValueError:
            return "", True
    return candidate.isoformat(), True


def parse_news_list_date(text: str) -> str:
    """官网列表日期形如 '22 2026.10'（日在前）。"""
    raw = str(text or "")
    match = re.search(r"(\d{1,2})\s+(\d{4})\s*\.\s*(\d{1,2})", raw)
    if match:
        day, year, month = int(match.group(1)), int(match.group(2)), int(match.group(3))
    else:
        match = re.search(r"(\d{4})\s*\.\s*(\d{1,2})\s+(\d{1,2})", raw)
        if not match:
            return ""
        year, month, day = int(match.group(1)), int(match.group(2)), int(match.group(3))
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def date_to_ts(value: str) -> int:
    try:
        moment = datetime.strptime(str(value), "%Y-%m-%d").replace(tzinfo=TZ)
    except (TypeError, ValueError):
        return 0
    return int(moment.timestamp() * 1000)


def now_ms() -> int:
    return int(datetime.now(TZ).timestamp() * 1000)


def now_iso() -> str:
    return datetime.now(TZ).isoformat(timespec="seconds")
