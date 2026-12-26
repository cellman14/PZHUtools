"""公告工具：频道筛选与手动刷新。"""
from __future__ import annotations

ALL_CHANNELS = "全部"

_state: dict = {"channel": None}


def _snippet(item) -> str | None:
    text = " ".join(str(item.summary or item.content_text or "").split())
    if not text:
        return None
    return text[:120] + ("…" if len(text) > 120 else "")


def _select_channel(ctx, data: dict) -> dict:
    value = str(data.get("channel") or ALL_CHANNELS)
    _state["channel"] = None if value == ALL_CHANNELS else value
    return {"reload": True}


def _refresh(ctx) -> dict:
    return {"reload": True, "message": "已重新读取公告（后台每 2 小时增量刷新）"}


def _render(ctx) -> dict:
    everything = ctx.data.news(limit=50)
    channels = sorted({item.channel for item in everything if item.channel})
    items = (
        ctx.data.news(channel=_state["channel"], limit=50)
        if _state["channel"]
        else everything
    )
    selected = _state["channel"] or ALL_CHANNELS
    blocks = [
        ctx.ui.heading("校园公告", 1),
        ctx.ui.stat("当前频道", selected),
        ctx.ui.stat("条目", str(len(items))),
    ]
    if channels:
        blocks.append(ctx.ui.form(
            [{
                "name": "channel",
                "label": "频道",
                "type": "select",
                "options": [ALL_CHANNELS] + channels,
                "required": True,
                "default": selected,
            }],
            "筛选",
            _select_channel,
        ))
    if items:
        blocks.append(ctx.ui.list([
            {
                "title": item.title,
                "subtitle": " · ".join(
                    part for part in (item.department, item.published_at) if part
                ) or item.channel,
                "meta": _snippet(item),
                "url": item.url,
                "level": "L0",
            }
            for item in items
        ]))
    else:
        blocks.append(ctx.ui.text("该频道还没有公告。"))
    blocks.append(ctx.ui.button("手动刷新", _refresh))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册公告页面。"""
    ctx.ui.register_page("index", title="校园公告", render=_render)


__all__ = ["setup"]
