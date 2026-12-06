"""schedule 插件清单。解析辅助（大节表、周次展开）来自 jwci/zx 库。"""
from Plugin.base import PluginManifest

MANIFEST = PluginManifest(
    key="schedule",
    name="课表聚合",
    version="1.0.0",
    author="PZHUtools",
    description="智行实时课表与教务缓存聚合，含回退链与学期同步",
    requires=("zx", "jwci"),
)
