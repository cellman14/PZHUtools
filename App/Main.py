"""PZHUtools 宿主入口：装配账号与数据能力，启动本地看板。

用法：
    python App/Main.py            启动看板并打开浏览器
    python App/Main.py --help     显示本说明
"""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

_APP = Path(__file__).resolve().parent  # App（应用根，全部导入的根）
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))


def _run_server() -> int:
    from Capabilities.Accounts.Manager import AccountManager
    from Capabilities.Accounts.storage.Vault import Vault
    from Capabilities.Data import DataSources
    from Kernel import Config, Paths
    from Kernel.Log import configure, get_logger
    from Runtime import create_app, get_manager

    configure(level=Config.LOG_LEVEL, fmt=Config.LOG_FORMAT)
    log = get_logger("main")

    vault = Vault()
    accounts = AccountManager(vault)
    data = DataSources(vault)
    app = create_app(accounts, data)
    manager = get_manager(app)
    manager.start_all()  # 后台线程在 app.run 前显式启动
    log.info("server_started", host=Config.HOST, port=Config.PORT, frozen=Paths.is_frozen())
    print(f"打开浏览器访问 http://{Config.HOST}:{Config.PORT}")
    if Paths.is_frozen() or os.environ.get("PZHUTOOLS_OPEN_BROWSER") == "1":
        webbrowser.open(f"http://{Config.HOST}:{Config.PORT}/")
    try:
        app.run(host=Config.HOST, port=Config.PORT, debug=False, threaded=True)
    finally:
        manager.stop_all()
        accounts.close()
        log.info("server_stopped")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if args:
        print(f"未知参数：{args[0]}（不带参数启动看板）", file=sys.stderr)
        return 2
    return _run_server()


if __name__ == "__main__":
    raise SystemExit(main())
