"""插件基类：``create_plugin(ctx)`` 返回它的实例。

- ``blueprint()``：返回本插件的 Flask Blueprint（必须实现）；
- ``start()``：所有插件注册完成、app.run 之前按 key 顺序调用，用于启动后台线程；
- ``stop()``：退出时逆序调用，用于停止线程与释放资源。

插件在 ``start()`` 之前就能创建服务对象（此时 blueprint 已被调用），
但不要在 ``__init__`` 里启动线程——未注册成功的插件不应有运行期副作用。
"""
from __future__ import annotations

from flask import Blueprint

from Plugin.base.Context import PluginContext


class Plugin:
    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx

    def blueprint(self) -> Blueprint:
        raise NotImplementedError(f"插件 {self.ctx.manifest.key} 未实现 blueprint()")

    def start(self) -> None:
        """默认无后台任务。"""

    def stop(self) -> None:
        """默认无需清理。"""
