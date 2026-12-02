"""FeedItem 值对象：统一数据条目（渠道无关）。

Feed 数据层的最小单元。channel / kind 都是开放字符串——核心不枚举渠道，
渠道知识只存在于适配器（见 FeedSourceRegistry 的注册契约）。

去重键 = (channel, kind, native_id)。同键再次到达时正文字段一律忽略，
只有 MUTABLE_STATE_FIELDS 里的状态字段允许 diff 更新（由 FeedStore 保证），
这是"消息只增不改 + 状态白名单"纪律的值对象侧表达。

rating 为 1~10 关注度评级预留（下一阶段筛选器使用），本阶段只透传不计算。
"""
from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = 1

# 状态白名单：唯一允许后续更新的字段（记 state_updated_at）。
# deadline_warned / expired_notified 是待办状态机的防重标记，语义见 FeedChaoxingTodo。
MUTABLE_STATE_FIELDS: tuple[str, ...] = (
    "unread", "status", "deadline", "deadline_warned", "expired_notified",
)

# state 取值统一存 JSON 兼容类型：bool / int(ms) / str。
_STATE_TYPES: dict[str, tuple] = {
    "unread": (bool,),
    "status": (str,),
    "deadline": (int, type(None)),
    "deadline_warned": (bool,),
    "expired_notified": (bool,),
}

RATING_MIN = 1
RATING_MAX = 10


@dataclass(frozen=True)
class FeedItem:
    """统一数据条目。media/tags 用 tuple 保持不可变；落盘转 list。"""

    channel: str
    kind: str
    chat_key: str
    native_id: str
    ts: int                                   # 毫秒本地时间
    sender_id: str = ""
    sender_name: str = ""
    text: str = ""
    media: tuple[dict, ...] = ()
    link: str = ""
    state: dict = field(default_factory=dict)
    state_updated_at: int | None = None       # 最近一次状态变更（毫秒）
    category: str = ""                        # 渠道规则产物快照（渠道自定义分类）；不可变
    tags: tuple[str, ...] = ()                # 渠道规则产物快照；不可变
    rating: int | None = None                 # 1~10 预留
    rating_ts: int | None = None
    created_at: int = 0                       # 首次入库（毫秒）
    schema_version: int = SCHEMA_VERSION

    @property
    def key(self) -> tuple[str, str, str]:
        return (self.channel, self.kind, self.native_id)

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "channel": self.channel,
            "kind": self.kind,
            "chat_key": self.chat_key,
            "native_id": self.native_id,
            "ts": int(self.ts),
            "sender_id": str(self.sender_id or ""),
            "sender_name": str(self.sender_name or ""),
            "text": str(self.text or ""),
            "media": [dict(m) for m in self.media if isinstance(m, dict)],
            "link": str(self.link or ""),
            "state": {k: v for k, v in dict(self.state or {}).items()},
            "state_updated_at": self.state_updated_at,
            "category": str(self.category or ""),
            "tags": [str(t) for t in self.tags],
            "rating": self.rating,
            "rating_ts": self.rating_ts,
            "created_at": int(self.created_at or 0),
        }

    @classmethod
    def from_dict(cls, d: dict) -> "FeedItem":
        """宽容读取：坏档缺字段按默认值，不抛异常（存档兼容原则）。"""
        media = tuple(dict(m) for m in (d.get("media") or []) if isinstance(m, dict))
        tags = tuple(str(t) for t in (d.get("tags") or []))
        state = {k: v for k, v in dict(d.get("state") or {}).items() if k in MUTABLE_STATE_FIELDS}
        return cls(
            channel=str(d.get("channel") or ""),
            kind=str(d.get("kind") or ""),
            chat_key=str(d.get("chat_key") or ""),
            native_id=str(d.get("native_id") or ""),
            ts=int(d.get("ts") or 0),
            sender_id=str(d.get("sender_id") or ""),
            sender_name=str(d.get("sender_name") or ""),
            text=str(d.get("text") or ""),
            media=media,
            link=str(d.get("link") or ""),
            state=state,
            state_updated_at=_opt_int(d.get("state_updated_at")),
            category=str(d.get("category") or ""),
            tags=tags,
            rating=_opt_int(d.get("rating")),
            rating_ts=_opt_int(d.get("rating_ts")),
            created_at=int(d.get("created_at") or 0),
            schema_version=int(d.get("schema_version") or SCHEMA_VERSION),
        )


def _opt_int(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return None


def validate(d: dict) -> list[str]:
    """纯校验：返回错误文案列表，空列表即合法。适配器产出与存档读取共用。"""
    errors: list[str] = []
    if not isinstance(d, dict):
        return ["条目必须是对象"]
    for name in ("channel", "kind", "native_id"):
        if not str(d.get(name) or "").strip():
            errors.append(f"{name} 不能为空")
    ts = d.get("ts")
    if isinstance(ts, bool) or not isinstance(ts, int) or ts <= 0:
        errors.append("ts 必须是正整数毫秒时间戳")
    state = d.get("state")
    if state is not None:
        if not isinstance(state, dict):
            errors.append("state 必须是对象")
        else:
            for key, value in state.items():
                if key not in MUTABLE_STATE_FIELDS:
                    errors.append(f"state 含白名单外字段: {key}")
                elif not isinstance(value, _STATE_TYPES.get(key, (object,))):
                    errors.append(f"state.{key} 类型不符")
    rating = d.get("rating")
    if rating is not None and (isinstance(rating, bool) or not isinstance(rating, int)
                               or not RATING_MIN <= rating <= RATING_MAX):
        errors.append(f"rating 必须是 {RATING_MIN}~{RATING_MAX} 的整数或空")
    return errors
