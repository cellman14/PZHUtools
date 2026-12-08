"""Shell 的 Web 入口：服务 ``Web/dist`` 里的 PWA 外壳。

旧看板的 ``/`` 与 ``/static`` 由插件蓝图继续提供，供存量调用方使用；宿主首页
改由本蓝图接管。前端构建产物不存在时返回一页说明，不让用户看到空白页。
"""
from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, send_from_directory

#: 前端构建产物目录；源码在 ``Web/``，构建后落在 ``Web/dist``。
WEB_DIST = Path(__file__).resolve().parents[2] / "Web" / "dist"

_FALLBACK_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>攀大工具箱</title></head>
<body style="font:14px/1.7 system-ui,sans-serif;max-width:40rem;margin:12vh auto;padding:0 24px;color:#111b36">
<h1 style="font-size:22px">前端尚未构建</h1>
<p>请在仓库根目录执行：</p>
<pre style="background:#eef2fb;padding:12px;border-radius:10px">cd Web &amp;&amp; npm install &amp;&amp; npm run build</pre>
<p>构建完成后刷新本页即可看到新版界面。接口仍可通过 <code>/api/health</code> 访问。</p>
</body>
</html>
"""


def build_blueprint(dist: Path | None = None) -> Blueprint:
    """构造 Web 蓝图；``dist`` 可注入以便测试。"""
    root = Path(dist) if dist is not None else WEB_DIST
    bp = Blueprint("shell_web", __name__)

    @bp.get("/")
    def index() -> Response:
        """宿主首页：优先返回构建产物，否则返回构建提示。"""
        if (root / "index.html").is_file():
            response = send_from_directory(root, "index.html")
            response.headers["Cache-Control"] = "no-cache"
            return response
        return Response(_FALLBACK_HTML, mimetype="text/html; charset=utf-8")

    @bp.get("/web-assets/<path:filename>")
    def asset(filename: str) -> Response:
        """服务 Vite 产物。

        使用独立前缀，既不通配 ``/api``（否则未知接口拿不到 JSON 信封），
        也不占用旧插件可配置的 ``/assets``。
        """
        if not (root / filename).is_file():
            return Response("Not Found", status=404, mimetype="text/plain; charset=utf-8")
        return send_from_directory(root, filename)

    return bp


__all__ = ["WEB_DIST", "build_blueprint"]
