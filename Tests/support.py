"""测试共享工具：按插件加载器的命名规则导入插件内部模块、运行期建 app。

插件内部模块只能通过 ``pzhutools_plugin_<key>`` 包导入（与运行时加载器一致），
否则相对导入失效；路由类测试统一用 ``AppTestBase`` 得到临时 vault/存储的 app。
"""
from __future__ import annotations

import importlib
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[1] / "App"
LIBRARY = APP.parent / "Library"
for _path in (APP, LIBRARY):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

PLUGIN_ROOT = APP / "Plugin"
MODULE_PREFIX = "pzhutools_plugin_"


def load_plugin_package(key: str):
    """以加载器同款包名载入内置插件包；已载入则复用。"""
    base = MODULE_PREFIX + key
    package = sys.modules.get(base)
    if package is not None:
        return package
    directory = PLUGIN_ROOT / key
    spec = importlib.util.spec_from_file_location(
        base, directory / "__init__.py", submodule_search_locations=[str(directory)]
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"插件 {key} 无法作为包加载")
    module = importlib.util.module_from_spec(spec)
    sys.modules[base] = module
    spec.loader.exec_module(module)
    return module


def plugin_module(key: str, name: str):
    """导入插件内部模块，如 plugin_module("feed", "FeedStore")。"""
    load_plugin_package(key)
    return importlib.import_module(f"{MODULE_PREFIX}{key}.{name}")


def purge_plugin_modules() -> None:
    for name in [n for n in sys.modules if n.startswith(MODULE_PREFIX)]:
        sys.modules.pop(name, None)


class AppTestBase(unittest.TestCase):
    """每个测试一套临时运行数据：独立 vault/accounts/data/app。

    ``PZHUTOOLS_DATA_DIR`` 指向临时目录，插件存储不会写进仓库；
    app 建好后可用 ``self.plugin(key)`` 取插件实例，用 ``self.plugin_module``
    取与其同源的内部模块（避免模块身份不一致）。
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        patcher = mock.patch.dict(
            os.environ, {"PZHUTOOLS_DATA_DIR": str(self.tmp / "data")}
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        from Accounts.Manager import AccountManager
        from Accounts.storage.Vault import Vault
        from Data import DataSources
        from Plugin.base import create_app, get_manager

        self.vault = Vault(self.tmp / "data" / "vault")
        self.accounts = AccountManager(self.vault)
        self.addCleanup(self.accounts.close)
        self.data = DataSources(self.vault)
        self.app = create_app(self.accounts, self.data)
        self.client = self.app.test_client()
        self.manager = get_manager(self.app)
        self.addCleanup(purge_plugin_modules)

    def plugin(self, key: str):
        return self.manager._plugins[key].instance

    def plugin_module(self, key: str, name: str):
        base = type(self.plugin(key)).__module__.rsplit(".", 1)[0]
        return importlib.import_module(f"{base}.{name}")
