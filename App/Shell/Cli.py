"""``pzhutools`` 命令行入口：serve / dev / list / migrate。

``dev <dir>`` 只加载指定工具，使用项目内临时数据目录与临时数据库，监视
``*.py`` 与 ``tool.toml`` 变化并热重载；错误与堆栈直接打到终端。默认不启动
定时任务，显式 ``--jobs`` 才启动。退出时删除临时目录，``--keep`` 保留。

``serve`` 与 ``migrate`` 复用 ``App/Main.py`` 的实现，避免两套启动逻辑。
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
from pathlib import Path

_APP = Path(__file__).resolve().parents[1]
if str(_APP) not in sys.path:
    sys.path.insert(0, str(_APP))

USAGE = """用法：
  pzhutools serve                  启动宿主
  pzhutools dev <dir> [选项]       只加载指定工具并热重载
      --host HOST                  监听地址（默认 127.0.0.1）
      --port PORT                  监听端口（默认 8769）
      --jobs                       启动定时任务（默认关闭）
      --keep                       退出后保留临时数据目录
  pzhutools list                   列出内置工具
  pzhutools migrate [选项]         建库/升级库与旧数据迁移
"""


class _HotReload(threading.Thread):
    """轮询工具目录的源码与清单修改时间，变化后整工具重载。"""

    def __init__(self, runtime, directory: Path, log, interval: float = 1.0) -> None:
        super().__init__(name="pzhutools-dev-watch", daemon=True)
        self._runtime = runtime
        self._directory = directory
        self._log = log
        self._interval = interval
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def _snapshot(self) -> dict[str, int]:
        snapshot: dict[str, int] = {}
        try:
            for path in self._directory.rglob("*"):
                if not path.is_file() or "__pycache__" in path.parts:
                    continue
                if path.suffix not in (".py", ".toml"):
                    continue
                snapshot[str(path)] = path.stat().st_mtime_ns
        except OSError:
            return snapshot
        return snapshot

    def run(self) -> None:
        last = self._snapshot()
        while not self._stop.wait(self._interval):
            current = self._snapshot()
            if current == last:
                continue
            last = current
            self._log.info("dev_reload", directory=str(self._directory))
            try:
                report = self._runtime.load_all()
            except Exception:  # noqa: BLE001 - 重载失败要看到堆栈并继续等待
                self._log.exception("dev_reload_failed")
                continue
            summary = "、".join(
                f"{item['id']}={item['state']}" for item in report
            ) or "无工具"
            self._log.info("dev_reloaded", tools=summary)


def _run_serve(argv: list[str]) -> int:
    from Main import _run_server

    if argv:
        print(f"serve 不接受参数：{' '.join(argv)}", file=sys.stderr)
        return 2
    return _run_server()


def _run_migrate(argv: list[str]) -> int:
    from Main import _run_migrate

    return _run_migrate(argv)


def _run_list(argv: list[str]) -> int:
    from Kernel import Paths
    from Runtime.Errors import ToolError
    from Runtime.Manifest import load_tool_manifest

    if argv:
        print(f"list 不接受参数：{' '.join(argv)}", file=sys.stderr)
        return 2
    root = Paths.builtin_tools_dir()
    if not root.is_dir():
        print(f"没有内置工具目录：{root}")
        return 0
    print(f"{'工具 ID':<28} {'版本':<10} {'名称'}")
    for directory in sorted(path for path in root.iterdir() if path.is_dir()):
        if directory.name.startswith(".") or directory.name == "__pycache__":
            continue
        try:
            manifest = load_tool_manifest(directory)
        except ToolError as exc:
            print(f"{directory.name:<28} {'-':<10} 清单无效：{exc}")
            continue
        print(f"{manifest.id:<28} {manifest.version:<10} {manifest.name}")
    return 0


def _parse_dev_args(argv: list[str]):
    import argparse

    parser = argparse.ArgumentParser(prog="pzhutools dev", add_help=True)
    parser.add_argument("directory")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8769)
    parser.add_argument("--jobs", action="store_true")
    parser.add_argument("--keep", action="store_true")
    return parser.parse_args(argv)


def _run_dev(argv: list[str]) -> int:
    options = _parse_dev_args(argv)
    tool_dir = Path(options.directory).expanduser().resolve()
    if not (tool_dir / "tool.toml").is_file():
        print(f"不是工具目录（缺少 tool.toml）：{tool_dir}", file=sys.stderr)
        return 2

    data_dir = _APP.parent / "data" / f"dev-{os.getpid()}"
    if data_dir.exists():
        shutil.rmtree(data_dir, ignore_errors=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    os.environ["PZHUTOOLS_DATA_DIR"] = str(data_dir)
    os.environ["PZHUTOOLS_HOST"] = options.host
    os.environ["PZHUTOOLS_PORT"] = str(options.port)
    os.environ["PZHUTOOLS_DEV"] = "1"

    from Capabilities.Accounts.Manager import AccountManager
    from Capabilities.Accounts.storage.Vault import Vault
    from Capabilities.Assembly import build_capabilities
    from Capabilities.Data import DataSources
    from Capabilities.Data.AuthProbe import AuthProbe
    from Capabilities.Data.RefreshWorker import RefreshWorker
    from Capabilities.Data.StudyWorker import StudyWorker
    from Kernel import Paths, Sqlite
    from Kernel.Log import configure, get_logger
    from Runtime.Toolbox import build_toolbox
    from Shell.App import create_app

    configure(level="debug", fmt="kv")
    log = get_logger("main.dev")
    try:
        Sqlite.migrate(Paths.db_path())
    except Exception as exc:  # noqa: BLE001 - 临时库失败要给出结论
        print(f"临时数据库初始化失败：{exc}", file=sys.stderr)
        log.exception("dev_db_failed")
        shutil.rmtree(data_dir, ignore_errors=True)
        return 1

    vault = Vault()
    accounts = AccountManager(vault)
    data = DataSources(vault, accounts=accounts)
    capabilities = build_capabilities(accounts, data, vault=vault)
    toolbox = build_toolbox(
        {"accounts": capabilities.accounts, "data": capabilities.data},
        roots=tool_dir.parent,
        include=(tool_dir.name,),
        db_path=Paths.db_path(),
        debug=True,
    )
    report = toolbox.runtime.load_all()
    for item in report:
        if item["state"] == "enabled":
            log.info("dev_tool_enabled", tool_id=item["id"], version=item["version"])
        else:
            log.error(
                "dev_tool_not_enabled",
                tool_id=item["id"],
                state=item["state"],
                error=item["error"],
            )
    if options.jobs:
        toolbox.scheduler.start()
        log.info("dev_jobs_started")

    study_worker = StudyWorker(capabilities.study_service)
    refresh_worker = RefreshWorker(
        data,
        store=capabilities.refresh_store,
        snapshot=capabilities.snapshot,
    )
    auth_probe = AuthProbe(data, accounts=accounts)
    app = create_app(
        accounts,
        data,
        capabilities=capabilities,
        tools=toolbox.runtime,
        vault=vault,
        db_path=Paths.db_path(),
        study_worker=study_worker,
        refresh_worker=refresh_worker,
        auth_probe=auth_probe,
    )
    study_worker.start()
    refresh_worker.start()
    auth_probe.start()
    watcher = _HotReload(toolbox.runtime, tool_dir, log)
    watcher.start()

    enabled = [item for item in report if item["state"] == "enabled"]
    print(f"开发模式：{tool_dir}")
    print(f"数据目录：{data_dir}")
    print(f"接口：http://{options.host}:{options.port}/api/tools")
    for item in enabled:
        pages = toolbox.ui.items(item["id"])
        for page in pages:
            print(
                f"页面：http://{options.host}:{options.port}"
                f"/api/tools/{item['id']}/page/{page['name']}"
            )
        if toolbox.runtime.iframe_root(item["id"]) is not None:
            print(
                f"独立页面：http://{options.host}:{options.port}"
                f"/tools/{item['id']}/"
            )
    print("修改 .py / tool.toml 会自动重载；Ctrl+C 退出。")
    try:
        app.run(
            host=options.host,
            port=options.port,
            debug=False,
            threaded=True,
            use_reloader=False,
        )
    except KeyboardInterrupt:
        pass
    finally:
        watcher.stop()
        study_worker.stop(wait=False)
        refresh_worker.stop(wait=False)
        auth_probe.stop(wait=False)
        toolbox.scheduler.stop(wait=False)
        toolbox.runtime.teardown_all()
        accounts.close()
        if options.keep:
            print(f"临时数据已保留：{data_dir}")
        else:
            shutil.rmtree(data_dir, ignore_errors=True)
        log.info("dev_stopped")
    return 0


def _use_utf8_output() -> None:
    """管道/重定向下也用 UTF-8 输出，避免 Windows 代码页把中文打成乱码。"""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except (OSError, ValueError):
                pass


def main(argv: list[str] | None = None) -> int:
    _use_utf8_output()
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0
    if not args or args[0] == "serve":
        return _run_serve(args[1:] if args else [])
    if args[0] == "dev":
        return _run_dev(args[1:])
    if args[0] == "migrate":
        return _run_migrate(args[1:])
    if args[0] == "list":
        return _run_list(args[1:])
    print(f"未知命令：{args[0]}\n\n{USAGE}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
