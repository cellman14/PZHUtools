"""news 插件清单。公告解析来自 pzhunews 库。"""
from Plugin.base import PluginManifest

MANIFEST = PluginManifest(
    key="news",
    name="校园公告",
    version="1.0.0",
    author="PZHUtools",
    description="board.pzhu.cn 与 www.pzhu.cn 公告要闻归档与后台刷新",
    requires=("pzhunews",),
)
