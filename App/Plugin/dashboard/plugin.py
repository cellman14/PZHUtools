"""dashboard 插件装配：无后台线程，纯页面与连接管理路由。"""
from __future__ import annotations

from pathlib import Path

from Plugin.base import Plugin


class DashboardPlugin(Plugin):
    @property
    def static_dir(self) -> Path:
        return Path(__file__).resolve().parent / "static"

    def blueprint(self):
        from .routes import build_blueprint

        return build_blueprint(self)


def create_plugin(ctx) -> DashboardPlugin:
    return DashboardPlugin(ctx)
