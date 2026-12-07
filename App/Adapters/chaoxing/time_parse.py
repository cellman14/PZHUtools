"""Parse Chaoxing「剩余…」labels into approximate deadlines for sorting."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Final

# Sort keys: real deadlines use unix seconds; these bucket unparsed / expired at the end.
_SORT_UNKNOWN: Final[float] = 325_036_80000.0  # ~ year 3000, last among normal tasks
_SORT_EXPIRED: Final[float] = 325_036_80001.0


def parse_remaining_to_deadline(
    text: str | None,
    *,
    now: datetime | None = None,
    expired: bool = False,
) -> tuple[datetime | None, float]:
    """
    Parse mobile list strings like ``剩余607小时24分钟``, ``剩余3天``, ``剩余45分钟``.

    Returns ``(deadline_approx, sort_key)`` where ``deadline_approx`` is local naive
    ``now + timedelta`` when parsing succeeds. ``sort_key`` is unix time for ordering
    (earlier deadline = smaller key). Unparseable text uses ``_SORT_UNKNOWN``; when
    ``expired`` is True, uses ``_SORT_EXPIRED`` so those rows sort last.
    """
    if expired:
        return None, _SORT_EXPIRED
    if not text or not str(text).strip():
        return None, _SORT_UNKNOWN

    raw = str(text).strip()
    td = _parse_timedelta_cn(raw)
    if td is None:
        return None, _SORT_UNKNOWN

    base = now or datetime.now()
    deadline = base + td
    return deadline, deadline.timestamp()


def _parse_timedelta_cn(s: str) -> timedelta | None:
    """Extract 天/小时/分钟 from a fragment (may include leading「剩余」)."""
    s = s.strip()
    if s.startswith("剩余"):
        s = s[2:].strip()

    days = hours = minutes = 0
    md = re.search(r"(\d+)\s*天", s)
    if md:
        days = int(md.group(1))
    mh = re.search(r"(\d+)\s*小时", s)
    if mh:
        hours = int(mh.group(1))
    mm = re.search(r"(\d+)\s*分钟", s)
    if mm:
        minutes = int(mm.group(1))

    if days == 0 and hours == 0 and minutes == 0:
        return None
    return timedelta(days=days, hours=hours, minutes=minutes)


_WORK_DATETIME_TOKEN = (
    r"(?:20\d{2}[-/]\d{1,2}[-/]\d{1,2}|"
    r"\d{1,2}[-/]\d{1,2}|\d{1,2}月\d{1,2}日)"
    r"\s+\d{1,2}:\d{2}(?::\d{2})?"
)


def _parse_work_datetime_token(
    value: str, *, now: datetime | None = None
) -> datetime | None:
    normalized = re.sub(r"\s+", " ", value.strip())
    formats = (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%m-%d %H:%M:%S",
        "%m-%d %H:%M",
        "%m/%d %H:%M:%S",
        "%m/%d %H:%M",
        "%m月%d日 %H:%M:%S",
        "%m月%d日 %H:%M",
    )
    for fmt in formats:
        try:
            parsed = datetime.strptime(normalized, fmt)
        except ValueError:
            continue
        if "%Y" not in fmt:
            base = now or datetime.now()
            parsed = parsed.replace(year=base.year)
        return parsed
    return None


def parse_work_deadline_text(
    text: str | None, *, now: datetime | None = None
) -> datetime | None:
    """Extract an explicitly labelled deadline from a Chaoxing work detail page.

    Only ``截止时间``/``截止日期``/``结束时间`` count. A bare timestamp such as
    ``开始时间：11-03 11:06`` is not a deadline; no label means no deadline.
    """
    if not text or not str(text).strip():
        return None
    normalized = re.sub(r"\s+", " ", str(text)).strip()
    candidates = re.findall(
        rf"(?:截止时间|截止日期|结束时间)\s*[:：]?\s*({_WORK_DATETIME_TOKEN})",
        normalized,
        flags=re.IGNORECASE,
    )
    parsed = [
        value
        for candidate in candidates
        if (value := _parse_work_datetime_token(candidate, now=now)) is not None
    ]
    return max(parsed) if parsed else None


def parse_examnotes_datetime(s: str | None) -> datetime | None:
    """Parse ``examnotes`` page strings like ``2026-04-08 23:59`` (local, naive)."""
    if not s or not str(s).strip():
        return None
    text = str(s).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None
