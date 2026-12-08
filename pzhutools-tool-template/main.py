"""工具入口。

宿主加载工具后调用一次 ``setup(ctx)``。``ctx`` 只会暴露 tool.toml 的
[requires] 里声明的能力；没声明 ``http`` 就访问 ``ctx.http`` 会直接报错。

本文件只依赖标准库，数据一律经 ``ctx.data`` 获取，不直接读写数据库、文件或网络。
"""
from __future__ import annotations


def _refresh(ctx) -> dict:
    """按钮回调：返回 reload 让宿主重新渲染当前页面。"""
    return {"reload": True}


def _render(ctx) -> dict:
    todos = ctx.data.todos()
    blocks = [
        ctx.ui.heading("我的工具", 1),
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
        blocks.append(ctx.ui.text("没有未完成待办。"))
    blocks.append(ctx.ui.button("刷新", _refresh))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    ctx.ui.register_page("index", title="我的工具", render=_render)


__all__ = ["setup"]
