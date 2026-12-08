"""Paths：默认落点、环境覆盖与 frozen 分支。"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"  # Tests/Core/PathsTest.py → App
ROOT = APP.parent
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Kernel import Paths  # noqa: E402


def _no_env():
    patcher = patch.dict(os.environ, {}, clear=False)
    patcher.start()
    os.environ.pop("PZHUTOOLS_DATA_DIR", None)
    os.environ.pop("PZHUTOOLS_STATIC_DIR", None)
    return patcher


class DefaultLayoutTest(unittest.TestCase):
    def setUp(self):
        self._env = _no_env()
        self.addCleanup(self._env.stop)

    def test_roots(self):
        self.assertEqual(Paths.app_root(), APP)
        self.assertEqual(Paths.project_root(), ROOT)
        self.assertEqual(Paths.library_root(), APP / "Adapters")
        self.assertEqual(Paths.plugin_root(), APP / "Plugin")
        self.assertEqual(Paths.builtin_tools_dir(), APP / "BuiltinTools")
        self.assertEqual(Paths.community_tools_dir(), ROOT / "data" / "tools")
        self.assertEqual(Paths.tool_roots(), [APP / "BuiltinTools", ROOT / "data" / "tools"])

    def test_vault_and_plugin_storage_are_gitignored_locations(self):
        self.assertEqual(Paths.vault_dir(), APP / "Capabilities" / "Accounts" / "storage" / "vault")
        self.assertEqual(Paths.plugin_storage("feed"), APP / "Plugin" / "feed" / "storage")

    def test_bad_plugin_key_rejected(self):
        for key in ("", ".", "..", "a/b", "a\\b"):
            with self.assertRaises(ValueError, msg=key):
                Paths.plugin_storage(key)

    def test_static_served_from_dashboard_plugin(self):
        self.assertEqual(Paths.web_static_dir(), APP / "Plugin" / "dashboard" / "static")


class EnvOverrideTest(unittest.TestCase):
    def test_data_override_splits_vault_and_plugins(self):
        with patch.dict(os.environ, {"PZHUTOOLS_DATA_DIR": str(ROOT / "run")}):
            self.assertEqual(Paths.vault_dir(), ROOT / "run" / "vault")
            self.assertEqual(Paths.plugin_storage("news"), ROOT / "run" / "plugins" / "news")
            self.assertEqual(Paths.community_tools_dir(), ROOT / "run" / "tools")

    def test_static_override(self):
        with patch.dict(os.environ, {"PZHUTOOLS_STATIC_DIR": str(ROOT / "Docs")}):
            self.assertEqual(Paths.web_static_dir(), ROOT / "Docs")


class FrozenLayoutTest(unittest.TestCase):
    def setUp(self):
        fake_exe = str(ROOT / "fake" / "app.exe")
        self._frozen = patch.object(sys, "frozen", True, create=True)
        self._exe = patch.object(sys, "executable", fake_exe)
        self._frozen.start()
        self._exe.start()
        self.addCleanup(self._frozen.stop)
        self.addCleanup(self._exe.stop)
        self.base = Path(fake_exe).resolve().parent

    def test_data_follows_executable(self):
        self.assertEqual(Paths.app_root(), self.base)
        self.assertEqual(Paths.vault_dir(), self.base / "vault")
        self.assertEqual(Paths.plugin_storage("feed"), self.base / "plugins" / "feed")
        self.assertEqual(Paths.plugin_root(), self.base / "Plugin")
        self.assertEqual(Paths.builtin_tools_dir(), self.base / "BuiltinTools")
        self.assertEqual(Paths.community_tools_dir(), self.base / "data" / "tools")

    def test_builtin_tools_prefers_bundle(self):
        tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        bundle = tmp / "bundle"
        (bundle / "BuiltinTools").mkdir(parents=True)
        with patch.object(sys, "frozen", True, create=True), patch.object(
            sys, "executable", str(tmp / "app.exe")
        ), patch.object(sys, "_MEIPASS", str(bundle), create=True):
            self.assertEqual(Paths.builtin_tools_dir(), bundle / "BuiltinTools")

    def test_env_ignored_when_frozen(self):
        with patch.dict(os.environ, {"PZHUTOOLS_DATA_DIR": str(ROOT / "run")}):
            self.assertEqual(Paths.vault_dir(), self.base / "vault")

    def test_static_from_bundle_or_exe_dir(self):
        with patch.object(sys, "_MEIPASS", str(ROOT / "bundle"), create=True):
            self.assertEqual(Paths.web_static_dir(), ROOT / "bundle" / "web" / "static")
        with patch.object(sys, "_MEIPASS", None, create=True):
            self.assertEqual(Paths.web_static_dir(), self.base / "web" / "static")


class SafeJoinTest(unittest.TestCase):
    """``safe_join`` 是插件路径的唯一拼接入口，逃逸必须在这里被挡住。"""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def test_joins_under_root(self):
        self.assertEqual(
            Paths.safe_join(self.root, "a", "b.txt"), self.root / "a" / "b.txt"
        )

    def test_rejects_absolute_part(self):
        with self.assertRaises(ValueError):
            Paths.safe_join(self.root, "/etc/passwd")

    def test_rejects_parent_segment(self):
        for part in ("..", "../x", "a/../../x"):
            with self.assertRaises(ValueError, msg=part):
                Paths.safe_join(self.root, part)

    def test_rejects_drive_qualified_part(self):
        with self.assertRaises(ValueError):
            Paths.safe_join(self.root, "C:/Windows")

    def test_plugin_storage_uses_safe_join(self):
        self.assertEqual(
            Paths.plugin_storage("feed"), APP / "Plugin" / "feed" / "storage"
        )
        with self.assertRaises(ValueError):
            Paths.plugin_storage("../escape")


if __name__ == "__main__":
    unittest.main()
