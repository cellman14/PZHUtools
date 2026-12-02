"""攀大工具箱入口（PZHUtools）。

开发：在 App/pzhutools 下执行 python Main.py。
子命令：
  （默认）   启动本地看板：Feed 轮询 + 公告刷新 + Web 服务（127.0.0.1:8768）
  zx-login   企业微信扫码获取智行校园 Cookie 与 Bearer token（到期后重跑）
"""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

_MODULE_DIR = Path(__file__).resolve().parent  # App/pzhutools
_SRC = _MODULE_DIR / "Src"
_PROJECT = _MODULE_DIR.parent.parent  # 项目根
sys.path[:0] = [str(_SRC), str(_PROJECT / "Library"), str(_MODULE_DIR / "Data")]


def _run_server() -> int:
    from Boot.WebServer import app, start_feed_poller, start_news_refresher
    from Config.Boot.Program.ServerConfig import HOST, PORT

    start_feed_poller()     # Feed 拉取：与 Web 服务同进程，单实例运行
    start_news_refresher()  # 校园公告：后台定时抓取
    print(f"打开浏览器访问 http://{HOST}:{PORT}/ （仅本机）")
    # 默认不自动开浏览器；自动开设置 PZHUTOOLS_OPEN_BROWSER=1
    if os.environ.get("PZHUTOOLS_OPEN_BROWSER") == "1":
        webbrowser.open(f"http://{HOST}:{PORT}/")
    app.run(host=HOST, port=PORT, debug=False, threaded=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if args and args[0] == "zx-login":
        from Boot.ZxLoginBoot import main as zx_login_main

        return zx_login_main(args[1:])
    if args:
        print(f"未知子命令：{args[0]}（可用：zx-login；不带参数启动看板）", file=sys.stderr)
        return 2
    return _run_server()


if __name__ == "__main__":
    raise SystemExit(main())
