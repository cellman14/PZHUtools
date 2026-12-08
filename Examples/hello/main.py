"""hello：最小工具示例。

宿主加载后调用一次 ``setup(ctx)``；页面渲染时宿主再调用注册的 ``_render``。
全部数据来自 ``ctx``，工具本身不读库、不联网、不碰文件系统。
"""
from __future__ import annotations


def _render(ctx) -> dict:
    todos = ctx.data.todos()
    blocks = [
        ctx.ui.heading("你好，工具作者", 1),
        ctx.ui.text(f"当前有 {len(todos)} 条未完成待办。"),
    ]
    if todos:
        blocks.append(ctx.ui.list([
            {
                "title": todo.title,
                "subtitle": todo.course,
                "meta": todo.deadline or "无截止时间",
                "url": todo.url,
                "level": "L1",
            }
            for todo in todos
        ]))
    else:
        blocks.append(ctx.ui.text("没有未完成待办，先登录并同步一次数据。"))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    ctx.ui.register_page("index", title="Hello", render=_render)


__all__ = ["setup"]
