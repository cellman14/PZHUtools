"""插件清单校验：key 命名、版本兼容、依赖声明与静态路径归一化。"""
from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
LIBRARY = APP.parent / "Library"
for path in (APP, LIBRARY):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from Core.exceptions import PluginError  # noqa: E402
from Plugin.base import PLUGIN_API_VERSION, PluginManifest  # noqa: E402


def _manifest(**overrides) -> PluginManifest:
    values = {"key": "demo", "name": "Demo", "version": "1.0.0"}
    values.update(overrides)
    return PluginManifest(**values)


class ManifestTest(unittest.TestCase):
    def test_defaults(self):
        manifest = _manifest()
        self.assertEqual(manifest.api_version, PLUGIN_API_VERSION)
        self.assertEqual(
            ("", "", (), None),
            (manifest.author, manifest.description, manifest.requires, manifest.static_url_path),
        )

    def test_key_pattern(self):
        self.assertEqual(_manifest(key="a").key, "a")
        self.assertEqual(_manifest(key="abc_123").key, "abc_123")
        self.assertEqual(_manifest(key="a" * 40).key, "a" * 40)
        for bad in ("", "A", "1abc", "a" * 41, "a-b", "a.b", " a"):
            with self.assertRaises(PluginError, msg=bad):
                _manifest(key=bad)

    def test_name_and_version_required(self):
        for field, value in (("name", ""), ("name", "  "), ("version", "")):
            with self.assertRaises(PluginError):
                _manifest(**{field: value})

    def test_api_version_must_match(self):
        with self.assertRaises(PluginError) as ctx:
            _manifest(api_version=PLUGIN_API_VERSION + 1)
        self.assertIn("api_version", str(ctx.exception))

    def test_requires_list_is_coerced(self):
        manifest = _manifest(requires=["chaoxing"])
        self.assertEqual(manifest.requires, ("chaoxing",))
        with self.assertRaises(PluginError):
            _manifest(requires=("",))
        with self.assertRaises(PluginError):
            _manifest(requires=(1,))
        with self.assertRaises(PluginError):
            _manifest(requires="chaoxing")

    def test_static_url_path(self):
        self.assertEqual(_manifest(static_url_path="/static").static_url_path, "/static")
        self.assertEqual(_manifest(static_url_path="/static/").static_url_path, "/static")
        self.assertEqual(_manifest(static_url_path="/").static_url_path, "/")
        self.assertIsNone(_manifest().static_url_path)
        for bad in ("static", "", 123):
            with self.assertRaises(PluginError):
                _manifest(static_url_path=bad)

    def test_frozen(self):
        manifest = _manifest()
        with self.assertRaises(dataclasses.FrozenInstanceError):
            manifest.key = "other"


if __name__ == "__main__":
    unittest.main()
