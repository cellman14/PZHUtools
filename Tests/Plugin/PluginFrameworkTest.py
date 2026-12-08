"""插件发现、故障隔离、静态挂载、生命周期与 Web 层防护。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

APP = Path(__file__).resolve().parents[2] / "App"
for path in (APP,):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Capabilities.Accounts.Manager import AccountManager  # noqa: E402
from Capabilities.Accounts.storage.Vault import Vault  # noqa: E402
from Capabilities.Data import DataSources  # noqa: E402
from Runtime import PLUGIN_API_VERSION, plugin_module_name  # noqa: E402
from Shell.App import create_app, get_manager, stop_plugins  # noqa: E402

HEALTHY_PLUGIN = '''
from flask import Blueprint

from Runtime import Plugin, json_response
from .manifest import MANIFEST


class DemoPlugin(Plugin):
    def blueprint(self):
        bp = Blueprint("bp_" + self.ctx.manifest.key, __name__)

        @bp.get("/api/" + self.ctx.manifest.key + "/ping")
        def ping():
            return json_response(
                {"ok": True, "key": self.ctx.manifest.key, "name": MANIFEST.name}
            )

        return bp


def create_plugin(ctx):
    return DemoPlugin(ctx)
'''

START_STOP_PLUGIN = '''
from pathlib import Path

from flask import Blueprint

from Runtime import Plugin

LOG = Path(__file__).resolve().parents[1] / "order.log"


class OrderPlugin(Plugin):
    def blueprint(self):
        return Blueprint("bp_" + self.ctx.manifest.key, __name__)

    def start(self):
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write("start:" + self.ctx.manifest.key + "\\n")

    def stop(self):
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write("stop:" + self.ctx.manifest.key + "\\n")


def create_plugin(ctx):
    return OrderPlugin(ctx)
'''

FAIL_START_PLUGIN = '''
from pathlib import Path

from flask import Blueprint

from Runtime import Plugin

LOG = Path(__file__).resolve().parents[1] / "order.log"


class BrokenStartPlugin(Plugin):
    def blueprint(self):
        return Blueprint("bp_" + self.ctx.manifest.key, __name__)

    def start(self):
        raise RuntimeError("start boom")

    def stop(self):
        with LOG.open("a", encoding="utf-8") as fh:
            fh.write("stop:" + self.ctx.manifest.key + "\\n")


def create_plugin(ctx):
    return BrokenStartPlugin(ctx)
'''

CLASH_PLUGIN = '''
from flask import Blueprint

from Runtime import Plugin


class ClashPlugin(Plugin):
    def blueprint(self):
        return Blueprint("bp_clash", __name__)


def create_plugin(ctx):
    return ClashPlugin(ctx)
'''


class PluginFrameworkTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.plugins_root = self.tmp / "plugins"
        self.plugins_root.mkdir()
        self.data_dir = self.tmp / "data"
        patcher = mock.patch.dict(os.environ, {"PZHUTOOLS_DATA_DIR": str(self.data_dir)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.vault = Vault(self.data_dir / "vault")
        self.accounts = AccountManager(self.vault)
        self.data = DataSources(self.vault)
        self.addCleanup(self._purge_plugin_modules)

    @staticmethod
    def _purge_plugin_modules():
        for name in [n for n in sys.modules if n.startswith("pzhutools_plugin_")]:
            sys.modules.pop(name, None)

    # ── 夹具 ──────────────────────────────────────────────────────
    def _write_plugin(
        self,
        key: str,
        *,
        manifest_key: str | None = None,
        manifest_extra: str = "",
        init_src: str = "",
        plugin_src: str = HEALTHY_PLUGIN,
        static: dict[str, str] | None = None,
    ) -> Path:
        directory = self.plugins_root / key
        directory.mkdir()
        (directory / "__init__.py").write_text(init_src, encoding="utf-8")
        (directory / "manifest.py").write_text(
            "from Runtime import PluginManifest\n\n"
            "MANIFEST = PluginManifest(\n"
            f"    key={manifest_key or key!r},\n"
            f"    name=\"Test {key}\",\n"
            "    version=\"1.0.0\",\n"
            f"{manifest_extra}"
            ")\n",
            encoding="utf-8",
        )
        (directory / "plugin.py").write_text(plugin_src, encoding="utf-8")
        if static:
            static_dir = directory / "static"
            static_dir.mkdir()
            for name, content in static.items():
                (static_dir / name).write_text(content, encoding="utf-8")
        return directory

    def _make_app(self, disabled=None):
        return create_app(
            self.accounts, self.data, plugin_root=self.plugins_root, disabled=disabled
        )

    def _states(self, app) -> dict[str, dict]:
        return {item["key"]: item for item in get_manager(app).report()}

    # ── 正常加载 ──────────────────────────────────────────────────
    def test_valid_plugin_loads_routes_and_static(self):
        self._write_plugin("demo", static={"hello.txt": "hi"})
        app = self._make_app()
        client = app.test_client()

        report = self._states(app)["demo"]
        self.assertEqual(report["state"], "loaded")
        self.assertEqual(report["name"], "Test demo")
        self.assertEqual(report["version"], "1.0.0")
        self.assertEqual(report["error"], "")
        self.assertIn(
            {"rule": "/api/demo/ping", "methods": ["GET"]}, report["routes"]
        )
        self.assertIn(
            {"rule": "/plugin/demo/static/<path:filename>", "methods": ["GET"]},
            report["routes"],
        )

        response = client.get("/api/demo/ping")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(), {"ok": True, "key": "demo", "name": "Test demo"}
        )
        static_response = client.get("/plugin/demo/static/hello.txt")
        try:
            self.assertEqual(static_response.data, b"hi")
        finally:
            static_response.close()

    def test_relative_import_and_namespaced_module(self):
        self._write_plugin("demo")
        self._make_app()
        self.assertIn(plugin_module_name("demo"), sys.modules)
        self.assertIn(plugin_module_name("demo") + ".plugin", sys.modules)

    def test_custom_static_url_path(self):
        self._write_plugin(
            "demo",
            manifest_extra="    static_url_path=\"/assets\",\n",
            static={"app.css": "body{}"},
        )
        client = self._make_app().test_client()
        response = client.get("/assets/app.css")
        try:
            self.assertEqual(response.data, b"body{}")
        finally:
            response.close()

    def test_skips_base_hidden_and_pycache(self):
        self._write_plugin("demo")
        (self.plugins_root / "base").mkdir()
        (self.plugins_root / "__pycache__").mkdir()
        (self.plugins_root / ".hidden").mkdir()
        app = self._make_app()
        self.assertEqual(list(self._states(app)), ["demo"])

    def test_no_plugin_root_is_fine(self):
        app = create_app(
            self.accounts, self.data, plugin_root=self.tmp / "missing"
        )
        self.assertEqual(get_manager(app).report(), [])
        self.assertEqual(app.test_client().get("/api/plugins").status_code, 200)

    # ── 故障隔离 ──────────────────────────────────────────────────
    def test_import_failure_isolated_and_purged(self):
        self._write_plugin("broken", init_src="raise RuntimeError('boom at import')\n")
        self._write_plugin("healthy")
        app = self._make_app()

        states = self._states(app)
        self.assertEqual(states["broken"]["state"], "failed")
        self.assertIn("boom at import", states["broken"]["error"])
        self.assertEqual(states["healthy"]["state"], "loaded")
        self.assertNotIn(plugin_module_name("broken"), sys.modules)
        self.assertEqual(app.test_client().get("/api/healthy/ping").status_code, 200)

    def test_api_version_mismatch_rejected(self):
        self._write_plugin(
            "oldplug", manifest_extra=f"    api_version={PLUGIN_API_VERSION + 1},\n"
        )
        states = self._states(self._make_app())
        self.assertEqual(states["oldplug"]["state"], "failed")
        self.assertIn("api_version", states["oldplug"]["error"])

    def test_missing_requires_rejected(self):
        self._write_plugin(
            "needlib", manifest_extra="    requires=(\"nonexistent_pkg_xyz\",),\n"
        )
        states = self._states(self._make_app())
        self.assertEqual(states["needlib"]["state"], "failed")
        self.assertIn("nonexistent_pkg_xyz", states["needlib"]["error"])

    def test_key_directory_mismatch_rejected(self):
        self._write_plugin("odd", manifest_key="other")
        states = self._states(self._make_app())
        self.assertEqual(states["odd"]["state"], "failed")
        self.assertIn("不一致", states["odd"]["error"])

    def test_missing_manifest_and_create_plugin(self):
        no_manifest = self.plugins_root / "nomanifest"
        no_manifest.mkdir()
        (no_manifest / "__init__.py").write_text("", encoding="utf-8")
        (no_manifest / "plugin.py").write_text("", encoding="utf-8")

        self._write_plugin("nofactory", plugin_src="x = 1\n")
        self._write_plugin(
            "notplugin",
            plugin_src="def create_plugin(ctx):\n    return object()\n",
        )
        states = self._states(self._make_app())
        self.assertEqual(states["nomanifest"]["state"], "failed")
        self.assertEqual(states["nofactory"]["state"], "failed")
        self.assertEqual(states["notplugin"]["state"], "failed")

    def test_blueprint_clash_isolated_by_key_order(self):
        self._write_plugin("clash_a", plugin_src=CLASH_PLUGIN)
        self._write_plugin("clash_b", plugin_src=CLASH_PLUGIN)
        app = self._make_app()
        states = self._states(app)
        self.assertEqual(states["clash_a"]["state"], "loaded")
        self.assertEqual(states["clash_b"]["state"], "failed")
        self.assertIn("重复", states["clash_b"]["error"])

    def test_disabled_plugin_never_imported(self):
        self._write_plugin("off", init_src="raise RuntimeError('must not import')\n")
        states = self._states(self._make_app(disabled=frozenset({"off"})))
        self.assertEqual(states["off"]["state"], "disabled")
        self.assertEqual(states["off"]["error"], "")

    # ── 生命周期 ──────────────────────────────────────────────────
    def test_start_order_and_reverse_stop(self):
        for key in ("alpha", "beta", "gamma"):
            self._write_plugin(key, plugin_src=START_STOP_PLUGIN)
        app = self._make_app()
        manager = get_manager(app)
        manager.start_all()
        manager.stop_all()
        log = (self.plugins_root / "order.log").read_text(encoding="utf-8")
        self.assertEqual(
            log.splitlines(),
            ["start:alpha", "start:beta", "start:gamma",
             "stop:gamma", "stop:beta", "stop:alpha"],
        )

    def test_start_failure_marks_failed_and_skips_stop(self):
        self._write_plugin("boom", plugin_src=FAIL_START_PLUGIN)
        self._write_plugin("fine", plugin_src=START_STOP_PLUGIN)
        app = self._make_app()
        manager = get_manager(app)
        manager.start_all()
        manager.stop_all()
        states = self._states(app)
        self.assertEqual(states["boom"]["state"], "failed")
        self.assertIn("start boom", states["boom"]["error"])
        log = (self.plugins_root / "order.log").read_text(encoding="utf-8")
        self.assertNotIn("stop:boom", log)
        self.assertIn("stop:fine", log)

    def test_storage_dir_per_plugin(self):
        self._write_plugin("demo")
        self._write_plugin("other")
        app = self._make_app()
        manager = get_manager(app)
        demo_dir = manager._plugins["demo"].instance.ctx.storage_dir
        other_dir = manager._plugins["other"].instance.ctx.storage_dir
        self.assertEqual(demo_dir, self.data_dir / "plugins" / "demo")
        self.assertEqual(other_dir, self.data_dir / "plugins" / "other")
        self.assertTrue(demo_dir.is_dir())
        self.assertTrue(other_dir.is_dir())
        self.assertNotEqual(demo_dir, other_dir)

    # ── Web 层 ────────────────────────────────────────────────────
    def test_api_plugins_endpoint_shape(self):
        self._write_plugin("demo")
        response = self._make_app().test_client().get("/api/plugins")
        self.assertEqual(response.status_code, 200)
        self.assertIn("application/json", response.content_type)
        body = response.get_json()
        self.assertTrue(body["ok"])
        item = body["items"][0]
        self.assertEqual(
            set(item),
            {"key", "name", "version", "author", "description",
             "state", "error", "routes"},
        )

    def test_origin_guard_and_cors(self):
        client = self._make_app().test_client()
        blocked = client.get("/api/plugins", headers={"Origin": "http://evil.example"})
        self.assertEqual(blocked.status_code, 403)
        self.assertIn("跨站请求被拒绝", blocked.get_json()["error"]["message"])

        local = client.get("/api/plugins", headers={"Origin": "http://127.0.0.1:8768"})
        self.assertEqual(local.status_code, 200)
        self.assertEqual(
            local.headers["Access-Control-Allow-Origin"], "http://127.0.0.1:8768"
        )

        preflight = client.options(
            "/api/plugins", headers={"Origin": "http://localhost:8768"}
        )
        self.assertEqual(preflight.status_code, 204)
        self.assertEqual(
            preflight.headers["Access-Control-Allow-Methods"], "GET, POST, PUT, DELETE, OPTIONS"
        )

    def test_json_404_and_405(self):
        client = self._make_app().test_client()
        missing = client.get("/api/nope")
        self.assertEqual(missing.status_code, 404)
        self.assertFalse(missing.get_json()["ok"])
        self.assertIn("接口不存在", missing.get_json()["error"]["message"])

        wrong_method = client.delete("/api/plugins")
        self.assertEqual(wrong_method.status_code, 405)
        self.assertIn("请求方法不允许", wrong_method.get_json()["error"]["message"])

    def test_stop_plugins_safe_without_start(self):
        self._write_plugin("demo", plugin_src=START_STOP_PLUGIN)
        app = self._make_app()
        stop_plugins(app)  # 未 start 过也必须无异常
        self.assertFalse((self.plugins_root / "order.log").exists())


if __name__ == "__main__":
    unittest.main()
