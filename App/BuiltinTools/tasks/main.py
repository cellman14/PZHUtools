"""待办工具：未完成列表、状态与截止倒计时。"""
from __future__ import annotations

from datetime import date, datetime


def _today() -> date:
    return datetime.now().astimezone().date()


def _countdown(deadline: str | None) -> str:
    if not deadline:
        return "无截止时间"
    try:
        due = datetime.fromisoformat(str(deadline).replace("Z", "+00:00")).date()
    except ValueError:
        return str(deadline)
    days = (due - _today()).days
    if days < 0:
        return f"已逾期 {-days} 天"
    if days == 0:
        return "今天截止"
    return f"剩余 {days} 天"


def _refresh(ctx) -> dict:
    return {"reload": True}


def _render(ctx) -> dict:
    todos = ctx.data.todos(include_done=False)
    overdue = sum(1 for todo in todos if _countdown(todo.deadline).startswith("已逾期"))
    blocks = [
        ctx.ui.heading("待办", 1),
        ctx.ui.stat("未完成", str(len(todos))),
        ctx.ui.stat("已逾期", str(overdue)),
    ]
    if todos:
        blocks.append(ctx.ui.list([
            {
                "title": todo.title,
                "subtitle": f"{todo.course} · {todo.status or '未开始'}",
                "meta": _countdown(todo.deadline),
                "url": todo.url,
                "level": "L1",
            }
            for todo in todos
        ]))
    else:
        blocks.append(ctx.ui.text("没有未完成的待办。"))
    blocks.append(ctx.ui.button("刷新", _refresh))
    return ctx.ui.page(blocks)


def setup(ctx) -> None:
    """注册待办页面。"""
    ctx.ui.register_page("index", title="待办", render=_render)


__all__ = ["setup"]
