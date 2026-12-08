"""收件箱工具：消息列表与未读数。"""
from __future__ import annotations


def _refresh(ctx) -> dict:
    return {"reload": True}


def _render(ctx) -> dict:
    messages = ctx.data.messages(limit=50)
    unread = sum(1 for message in messages if message.unread)
    blocks = [
        ctx.ui.heading("收件箱", 1),
        ctx.ui.stat("未读", str(unread)),
        ctx.ui.stat("消息总数", str(len(messages))),
    ]
    if messages:
        blocks.append(ctx.ui.list([
            {
                "title": ("● " if message.unread else "") + message.title,
                "subtitle": f"{message.sender} · {message.sent_at or '时间未知'}",
                "meta": message.summary or None,
                "url": message.url,
                "level": "L1",
            }
            for message in messages
        ]))
    else:
        blocks.append(ctx.ui.text("没有消息。"))
    blocks.append(ctx.ui.text("平台对上游只读：本页不标记已读，也不回复消息。"))
    blocks.append(ctx.ui.button("刷新", _refresh))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册收件箱页面。"""
    ctx.ui.register_page("index", title="收件箱", render=_render)


__all__ = ["setup"]
