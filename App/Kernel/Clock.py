"""服务器时钟：全项目唯一的「当前时间」取值与格式化来源。

无状态纯函数：显式输入 datetime（省略 = 本机当前时间），显式输出，
不做 IO、不缓存、不持有时区以外的状态。

- ``now()`` / ``now_ms()`` / ``now_iso()`` → 取值；
- ``now_stamp()``  → 结构化字段，供 ``/api/time`` 消费；
- ``format_now()`` → 一行中文文案，供日志消费。

星期索引与 ``datetime.weekday()`` 一致：0=周一 … 6=周日。
时间一律取服务器所在机器的本地时区；轮询调度也按同一时钟判定，
因此面板顶栏以 ``/api/time`` 为准显示，而不是浏览器本机时间。
"""
from __future__ import annotations

import time
from datetime import datetime

WEEKDAY_CN = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")


def now() -> datetime:
    """本机当前时间，带本地时区。"""
    return datetime.now().astimezone()


def now_ms() -> int:
    """毫秒级 Unix 时间戳（Feed/事件/缓存的时间键）。"""
    return int(time.time() * 1000)


def now_iso() -> str:
    """本地时区 ISO 8601（秒级），用于落盘与日志。"""
    return now().isoformat(timespec="seconds")


def weekday_cn(now: datetime | None = None) -> str:
    """中文星期。"""
    now = now if now is not None else datetime.now()
    return WEEKDAY_CN[now.weekday()]


def now_stamp(now: datetime | None = None) -> dict:
    """结构化当前时间；ts 为秒级 Unix 时间戳（前端据此校正时钟偏移）。

    注入的 now 若为 naive，按本机时区解释；ts/iso 均以本地时区计算。
    """
    now = now if now is not None else datetime.now()
    local = now.astimezone() if now.tzinfo is None else now
    return {
        "ts": int(local.timestamp()),
        "iso": local.isoformat(timespec="seconds"),
        "date": local.strftime("%Y-%m-%d"),
        "time": local.strftime("%H:%M:%S"),
        "weekday": WEEKDAY_CN[local.weekday()],
        "tz": local.tzname() or "",
    }


def format_now(now: datetime | None = None) -> str:
    """人读一行：``YYYY-MM-DD HH:MM:SS 星期X``。"""
    now = now if now is not None else datetime.now()
    return f"{now.strftime('%Y-%m-%d %H:%M:%S')} {WEEKDAY_CN[now.weekday()]}"
