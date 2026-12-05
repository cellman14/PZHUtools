"""dashboard 插件清单。静态资源挂到根路径 /static，前端 URL 不变。"""
from Plugin.base import PluginManifest

MANIFEST = PluginManifest(
    key="dashboard",
    name="看板",
    version="1.0.0",
    author="PZHUtools",
    description="本地 Web 看板页面、时间接口、连接管理与登录入口",
    requires=(),
    static_url_path="/static",
)
