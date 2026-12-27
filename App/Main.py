"""PZHUtools 宿主入口：装配账号与数据能力，启动本地看板。

用法：
    python App/Main.py                 启动看板并打开浏览器
    python App/Main.py migrate         建库/升级库并把旧 JSON 分片搬进 SQLite
    python App/Main.py migrate --dry-run  只预演，不写库
    python App/Main.py migrate --force    忽略已迁移标记，重跑一次（不产生重复行）
    python App/Main.py dev <dir>       只加载指定工具并热重载（见 Shell/Cli.py）
    python App/Main.py --help          显示本说明
"""
from __future__ import annotations

import os
import sys
import webbrowser
from pathlib import Path

_APP = Path(__file__).resolve().parent  # App（应用根，全部导入的根）
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))


def _init_database(log) -> None:
    """启动时把库升到最新结构；失败向上抛，由 ``_run_server`` 转成退出码。

    P0.6 的 ``/api/data/*``、设置、审计与设备配对都依赖这个库，带着坏库启动
    只会给出一堆看似成功实则空数据的响应。
    """
    from Kernel import Paths, Sqlite

    result = Sqlite.migrate(Paths.db_path())
    if result.applied:
        log.info(
            "db_migrated",
            from_version=result.from_version,
            to_version=result.to_version,
            applied=list(result.applied),
            backup=str(result.backup_path) if result.backup_path else "",
        )
    else:
        log.debug("db_ready", version=result.to_version)


def _run_migrate(argv: list[str]) -> int:
    """``migrate`` 子命令：建库 + 旧数据搬运。

    这是 ``pzhutools migrate``（模块划分第 7 节）在 Shell/CLI 落地前的入口。
    P0.6 建 ``App/Shell/Cli.py`` 时整体搬过去，逻辑不变。
    """
    unknown = [arg for arg in argv if arg not in ("--dry-run", "--force")]
    if unknown:
        print(f"未知参数：{' '.join(unknown)}（仅支持 --dry-run / --force）", file=sys.stderr)
        return 2
    dry_run = "--dry-run" in argv
    force = "--force" in argv

    from Capabilities.Data.LegacyImport import migrate_legacy_json
    from Kernel import Config, Paths, Sqlite
    from Kernel.Log import configure, get_logger

    configure(level=Config.LOG_LEVEL, fmt=Config.LOG_FORMAT)
    log = get_logger("main.migrate")

    db = Paths.db_path()
    try:
        schema = Sqlite.migrate(db)
    except Exception as exc:  # noqa: BLE001 - 迁移失败要给出人读结论，不吐堆栈
        print(f"建库/升级失败：{exc}", file=sys.stderr)
        log.error("db_migrate_failed", path=str(db), error=str(exc))
        return 1

    print(f"数据库：{db}")
    if schema.applied:
        print(f"  结构升级 {schema.from_version} → {schema.to_version}（v{', v'.join(map(str, schema.applied))}）")
    else:
        print(f"  结构已是最新（v{schema.to_version}）")
    if schema.backup_path:
        print(f"  迁移前备份：{schema.backup_path}")

    conn = Sqlite.connect(db)
    try:
        result = migrate_legacy_json(conn, dry_run=dry_run, force=force)
    except Exception as exc:  # noqa: BLE001 - 同上
        print(f"旧数据迁移失败：{exc}", file=sys.stderr)
        log.error("legacy_import_failed", error=str(exc))
        return 1
    finally:
        conn.close()

    if not result.ran:
        print("旧数据：此前已迁移过，本次跳过（要重跑加 --force）")
        return 0

    prefix = "预演（未写库）" if dry_run else "旧数据"
    print(f"{prefix}：")
    for name, counts in (
        ("feed 条目", result.feed),
        ("feed 事件", result.events),
        ("公告", result.news),
        ("课表缓存", result.schedule),
    ):
        print(f"  {name}：新增 {counts.added}，已存在 {counts.skipped}，坏条目 {counts.failed}")
    if result.backup_path:
        print(f"  迁移前备份：{result.backup_path}")
    for problem in result.problems:
        print(f"  ! {problem}")
    if dry_run:
        print("预演已回滚，数据库未改变。")
    return 0


def _run_server() -> int:
    from Capabilities.Accounts.Manager import AccountManager
    from Capabilities.Accounts.storage.Vault import Vault
    from Capabilities.Assembly import build_capabilities
    from Capabilities.Data import DataSources
    from Capabilities.Data.AuthProbe import AuthProbe
    from Capabilities.Data.RefreshWorker import RefreshWorker
    from Capabilities.Data.StudyWorker import StudyWorker
    from Kernel import Config, Paths
    from Kernel.Log import configure, get_logger
    from Runtime.Toolbox import build_toolbox
    from Shell.App import create_app

    configure(level=Config.LOG_LEVEL, fmt=Config.LOG_FORMAT)
    log = get_logger("main")

    try:
        _init_database(log)
    except Exception as exc:  # noqa: BLE001 - 启动失败给出人读结论而不是堆栈
        print(f"数据库初始化失败，已停止启动：{exc}", file=sys.stderr)
        log.error("db_init_failed", error_type=type(exc).__name__)
        return 1

    vault = Vault()
    accounts = AccountManager(vault)
    data = DataSources(vault, accounts=accounts)
    # 能力层给 Shell 路由与工具共用；登录状态只有一份。
    capabilities = build_capabilities(accounts, data, vault=vault)
    # P0.5 工具运行时：扫描 App/BuiltinTools/ 与 data/tools/（已安装的社区工具）；
    # P1.3 起 http/storage/jobs/notify/ui 按工具创建，调度器在 app.run 前显式启动。
    toolbox = build_toolbox(
        {"accounts": capabilities.accounts, "data": capabilities.data},
        roots=Paths.tool_roots(),
    )
    toolbox.runtime.load_all()
    toolbox.scheduler.start()
    tools = toolbox.runtime
    study_worker = StudyWorker(capabilities.study_service)
    refresh_worker = RefreshWorker(
        data,
        store=capabilities.refresh_store,
        snapshot=capabilities.snapshot,
    )
    auth_probe = AuthProbe(data, accounts=accounts)
    app = create_app(
        accounts, data, capabilities=capabilities, tools=tools, vault=vault,
        study_worker=study_worker, refresh_worker=refresh_worker,
        auth_probe=auth_probe,
    )
    study_worker.start()
    refresh_worker.start()
    auth_probe.start()
    log.info("server_started", host=Config.HOST, port=Config.PORT, frozen=Paths.is_frozen())
    print(f"打开浏览器访问 http://{Config.HOST}:{Config.PORT}")
    if Paths.is_frozen() or os.environ.get("PZHUTOOLS_OPEN_BROWSER") == "1":
        webbrowser.open(f"http://{Config.HOST}:{Config.PORT}/")
    try:
        app.run(host=Config.HOST, port=Config.PORT, debug=False, threaded=True)
    finally:
        study_worker.stop(wait=False)
        refresh_worker.stop(wait=False)
        auth_probe.stop(wait=False)
        toolbox.scheduler.stop(wait=False)
        tools.teardown_all()
        accounts.close()
        log.info("server_stopped")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    if args and args[0] == "migrate":
        return _run_migrate(args[1:])
    if args and args[0] in ("serve", "dev", "list"):
        from Shell.Cli import main as cli_main

        return cli_main(args)
    if args:
        print(f"未知参数：{args[0]}（不带参数启动看板）", file=sys.stderr)
        return 2
    return _run_server()


if __name__ == "__main__":
    raise SystemExit(main())
