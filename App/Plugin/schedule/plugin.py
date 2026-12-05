"""schedule 插件装配。缓存写入 ctx.storage_dir，无后台线程。"""
from __future__ import annotations

from Plugin.base import Plugin


class SchedulePlugin(Plugin):
    def blueprint(self):
        from .routes import build_blueprint

        return build_blueprint(self)


def create_plugin(ctx) -> SchedulePlugin:
    return SchedulePlugin(ctx)
