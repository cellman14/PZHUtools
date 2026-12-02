"""Feed 生命周期：规则与判定分离的纯函数。

失效 ≠ 删除：
- classify 只在读取时派生 active / archived，永不写回条目（不破只增不改）；
- 物理清除是显式配置（retention_months，默认 0=永久）且走 备份→留痕→删除 三步。

各 kind 的失效语义：
- message：时间驱动。超出 hot_days 即归档（默认查询不返回，scope=all 可搜）；
  媒体 URL 超出 media_ttl_days 视为失效（外链图片/资源本来就会死），
  失效的只是展示价值，文本与可搜索性永久保留。
- todo：状态驱动。status 进入终态集合立即归档（"当前待办"即刻失效），
  未终态的待办不随时间过期——一个月前布置但未提交的作业仍是当前待办。
- event：时间驱动。事件是通知信号不是档案，retention_days 后默认不可见。
- 未知 kind：按 message 的时间窗处理（保守），新类型接入不需要改这里。
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from Domain.Value.FeedItem import FeedItem

KIND_MESSAGE = "message"
KIND_TODO = "todo"
KIND_EVENT = "event"

DAY_MS = 86_400_000

SCOPE_ACTIVE = "active"
SCOPE_ARCHIVED = "archived"
SCOPE_ALL = "all"
SCOPES = (SCOPE_ACTIVE, SCOPE_ARCHIVED, SCOPE_ALL)


@dataclass(frozen=True)
class LifecycleRules:
    hot_days: int = 14                    # message：进默认视图的时间窗
    media_ttl_days: int = 30              # message：媒体 URL 可用时限
    final_states: frozenset = frozenset({"已提交", "待批阅", "已完成", "已截止"})
    final_grace_days: int = 180           # todo：终态后仍算"近期完成"的宽限（UI 分组用）
    event_retention_days: int = 30        # event：默认可见期


DEFAULT_RULES = LifecycleRules()

# 配置允许覆盖的键及其非负上界（防"配置写 1e9 打爆判定"）。
_RULE_LIMITS = {
    "hot_days": 3650,
    "media_ttl_days": 3650,
    "final_grace_days": 3650,
    "event_retention_days": 3650,
}


def rules_for_kind(kind: str, overrides: dict | None = None) -> LifecycleRules:
    """按 kind 取规则基线并套用覆盖。未知 kind 用同一默认基线。坏覆盖值忽略。"""
    rules = DEFAULT_RULES
    if not isinstance(overrides, dict) or not overrides:
        return rules
    values: dict = {}
    for key, limit in _RULE_LIMITS.items():
        value = overrides.get(key)
        if isinstance(value, bool) or not isinstance(value, int):
            continue
        if 0 <= value <= limit:
            values[key] = value
    final_states = overrides.get("final_states")
    if isinstance(final_states, (list, tuple, set)) and final_states:
        cleaned = frozenset(str(s).strip() for s in final_states if str(s).strip())
        if cleaned:
            values["final_states"] = cleaned
    return replace(rules, **values) if values else rules


def classify(item: FeedItem, now_ms: int, rules: LifecycleRules | None = None) -> str:
    """条目当前属于 active 还是 archived。纯派生，不落任何状态。"""
    rules = rules or DEFAULT_RULES
    kind = str(item.kind or "")
    if kind == KIND_EVENT:
        age = now_ms - int(item.ts or 0)
        return SCOPE_ACTIVE if age <= rules.event_retention_days * DAY_MS else SCOPE_ARCHIVED
    if kind == KIND_TODO:
        # 待办的活性由状态决定，不由时间决定；终态立即归档。
        return SCOPE_ARCHIVED if is_final(item, rules) else SCOPE_ACTIVE
    age = now_ms - int(item.ts or 0)
    return SCOPE_ACTIVE if age <= rules.hot_days * DAY_MS else SCOPE_ARCHIVED


def is_final(item: FeedItem, rules: LifecycleRules | None = None) -> bool:
    rules = rules or DEFAULT_RULES
    return str((item.state or {}).get("status") or "") in rules.final_states


def media_alive(item: FeedItem, now_ms: int, rules: LifecycleRules | None = None) -> bool:
    """媒体引用是否仍可尝试加载。无媒体的条目恒为 True。"""
    rules = rules or DEFAULT_RULES
    if not item.media:
        return True
    return (now_ms - int(item.ts or 0)) <= rules.media_ttl_days * DAY_MS


def month_start_ms(month: str) -> int:
    """"YYYY-MM" → 当月第一天零点的本地毫秒。非法输入返回 0（视为最早，将被清除）。"""
    import calendar
    from datetime import datetime
    try:
        dt = datetime.strptime(str(month).strip(), "%Y-%m")
    except ValueError:
        return 0
    return int(calendar.timegm(dt.timetuple())) * 1000


def purge_due(months: list[str], now_ms: int, retention_months: int) -> list[str]:
    """纯函数：给定存档月份列表与保留月数，返回应物理清除的月份。

    retention_months <= 0 表示永久保留（默认）。月份按 31 天近似折算，宁少勿多：
    只有整月早于截止线的文件才入选。
    """
    if retention_months is None or retention_months <= 0 or not months:
        return []
    cutoff = now_ms - retention_months * 31 * DAY_MS
    return [m for m in months if month_start_ms(m) < cutoff]
