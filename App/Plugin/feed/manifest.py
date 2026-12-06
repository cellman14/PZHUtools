"""Feed 插件清单。"""
from __future__ import annotations

from Plugin.base import PluginManifest

MANIFEST = PluginManifest(
    key="feed",
    name="待办与消息聚合",
    version="1.0.0",
    author="PZHUtools",
    description="学习通待办、收件箱与检测事件的统一归档与拉取调度",
    requires=("chaoxing",),
)
