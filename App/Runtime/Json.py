"""旧插件共用的 JSON 序列化出口。

这段代码原本在 ``Runtime/Factory.py``。P0.6 把应用工厂迁到 ``Shell/App.py``，
插件仍从 ``Runtime`` 取 ``json_response``：插件属于工具层，只能向下依赖
Runtime，不能反向依赖 Shell。

这里只做序列化，不认识任何路由、信封或业务对象。
"""
from __future__ import annotations

import json

from flask import Response


def json_response(data: object) -> Response:
    """把对象序列化为 UTF-8 JSON 响应（旧面板的非信封格式）。"""
    return Response(
        json.dumps(data, ensure_ascii=False, indent=2),
        mimetype="application/json; charset=utf-8",
    )


__all__ = ["json_response"]
