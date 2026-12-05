"""攀大工具箱入口（PZHUtools）。

开发：在 App 下执行 python Main.py。
子命令：
  （默认）   启动本地看板：插件自动发现装载 + Web 服务（127.0.0.1:8768）
  zx-login   企业微信扫码获取智行校园 Cookie 与 Bearer token（到期后重跑）

插件（App/Plugin/<key>/）由框架自动发现：复制目录即安装，
单个插件失败只标记 failed（见 GET /api/plugins），不影响应用启动。
"""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

_APP = Path(__file__).resolve().parent  # App（应用根）
_PROJECT = _APP.parent                  # 项目根
for _p in (_APP, _PROJECT, _PROJECT / "Library"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def _run_server() -> int:
    from Accounts.Manager import AccountManager
    from Accounts.storage.Vault import Vault
    from Core.config.ServerConfig import HOST, PORT
    from Data import DataSources
    from Plugin.base import create_app, get_manager

    vault = Vault()
    accounts = AccountManager(vault)
    data = DataSources(vault)
    app = create_app(accounts, data)
    manager = get_manager(app)
    manager.start_all()  # 后台线程在 app.run 前显式启动
    print(f"打开浏览器访问 http://{HOST}:{PORT}/ （仅本机）")
    # 默认不自动开浏览器；自动开设置 PZHUTOOLS_OPEN_BROWSER=1
    if os.environ.get("PZHUTOOLS_OPEN_BROWSER") == "1":
        webbrowser.open(f"http://{HOST}:{PORT}/")
    try:
        app.run(host=HOST, port=PORT, debug=False, threaded=True)
    finally:
        manager.stop_all()
        accounts.close()
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if args and args[0] == "zx-login":
        from Accounts.Manager import AccountManager

        accounts = AccountManager()
        try:
            return accounts.zx_login(args[1:])
        finally:
            accounts.close()
    if args:
        print(f"未知子命令：{args[0]}（可用：zx-login；不带参数启动看板）", file=sys.stderr)
        return 2
    return _run_server()


if __name__ == "__main__":
    raise SystemExit(main())
