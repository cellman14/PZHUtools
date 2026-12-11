"""工具清单：tool.toml 字段、API 兼容、requires 取值与未知字段兼容。"""
from __future__ import annotations

import dataclasses
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Runtime.Errors import ManifestError  # noqa: E402
from Runtime.Manifest import (  # noqa: E402
    TOOL_API_VERSION,
    Presentation,
    ToolManifest,
    load_tool_manifest,
)
from Runtime.Permissions import Permissions  # noqa: E402


def _toml(
    *,
    tool_id: str = "tester/demo",
    name: str = "Demo",
    version: str = "0.1.0",
    api: int | str | bool = 1,
    summary: str = "demo",
    author: str = "tester",
    extra: str = "",
    requires: str = "",
) -> str:
    if isinstance(api, bool):
        api_literal = "true" if api else "false"
    elif isinstance(api, str):
        api_literal = repr(api)
    else:
        api_literal = str(api)
    return (
        "[tool]\n"
        f'id = "{tool_id}"\n'
        f'name = "{name}"\n'
        f'version = "{version}"\n'
        f"api = {api_literal}\n"
        f'summary = "{summary}"\n'
        f'author = "{author}"\n'
        f"{extra}\n"
        f"{requires}"
    )


class ToolManifestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _write(self, text: str, name: str = "tool.toml") -> Path:
        path = self.tmp / name
        path.write_text(text, encoding="utf-8")
        return path

    def test_valid_full_manifest(self):
        path = self._write(_toml(
            extra='license = "MIT"\nhomepage = "https://example.com/demo"',
            requires=(
                "[requires]\n"
                'data = ["todo", "course", "todo"]\n'
                'http = ["API.Example.com.", "api.example.com"]\n'
                'storage = ["kv", "files"]\n'
                "jobs = true\n"
                "notify = true\n"
                'ui = ["page", "settings"]\n'
            ),
        ))
        manifest = load_tool_manifest(path)
        self.assertEqual(manifest.id, "tester/demo")
        self.assertEqual(manifest.key, "demo")
        self.assertEqual(manifest.name, "Demo")
        self.assertEqual(manifest.version, "0.1.0")
        self.assertEqual(manifest.api, TOOL_API_VERSION)
        self.assertEqual(manifest.license, "MIT")
        self.assertEqual(manifest.homepage, "https://example.com/demo")
        self.assertEqual(manifest.requires.data, ("todo", "course"))
        self.assertEqual(manifest.requires.http, ("api.example.com",))
        self.assertEqual(manifest.requires.storage, ("kv", "files"))
        self.assertTrue(manifest.requires.jobs)
        self.assertTrue(manifest.requires.notify)
        self.assertEqual(manifest.requires.ui, ("page", "settings"))
        self.assertEqual(
            manifest.requires.capabilities(),
            frozenset({"data", "http", "storage", "jobs", "notify", "ui"}),
        )

    def test_minimal_manifest_and_directory_path(self):
        directory = self.tmp / "demo"
        directory.mkdir()
        (directory / "tool.toml").write_text(_toml(), encoding="utf-8")
        manifest = load_tool_manifest(directory)
        self.assertEqual(manifest.requires, Permissions())
        self.assertEqual(manifest.requires.as_dict(), {
            "data": [],
            "http": [],
            "storage": [],
            "jobs": False,
            "notify": False,
            "ui": [],
        })

    def test_required_fields(self):
        for field in ("id", "name", "version", "summary", "author"):
            text = _toml().replace(
                {
                    "id": 'id = "tester/demo"\n',
                    "name": 'name = "Demo"\n',
                    "version": 'version = "0.1.0"\n',
                    "summary": 'summary = "demo"\n',
                    "author": 'author = "tester"\n',
                }[field],
                "",
            )
            with self.assertRaises(ManifestError, msg=field):
                ToolManifest.from_dict(_parse(text))
        with self.assertRaises(ManifestError):
            ToolManifest.from_dict({"tool": {"name": "x"}})

    def test_missing_tool_table(self):
        with self.assertRaises(ManifestError):
            ToolManifest.from_dict({"requires": {}})

    def test_bad_id(self):
        for bad in (
            "demo",
            "Tester/demo",
            "tester/Demo",
            "tester/",
            "/demo",
            "tester/demo/tool",
            "tester/demo tool",
            "-tester/demo",
            "tester/-demo",
        ):
            with self.assertRaises(ManifestError, msg=bad):
                ToolManifest.from_dict(_parse(_toml(tool_id=bad)))

    def test_bad_version(self):
        for bad in ("1.0", "v1.0.0", "1.0.0.0", "1.0.x", ""):
            with self.assertRaises(ManifestError, msg=bad):
                ToolManifest.from_dict(_parse(_toml(version=bad)))

    def test_version_prerelease_and_build_are_allowed(self):
        for good in ("1.0.0-alpha.1", "1.0.0+build.5", "1.0.0-rc.1+build"):
            manifest = ToolManifest.from_dict(_parse(_toml(version=good)))
            self.assertEqual(manifest.version, good)

    def test_api_must_be_supported_integer(self):
        for bad in (0, 2, True, "1"):
            with self.assertRaises(ManifestError, msg=repr(bad)):
                ToolManifest.from_dict(_parse(_toml(api=bad)))

    def test_requires_types_and_values(self):
        cases = {
            'data = "todo"': "data",
            'data = ["todo", 1]': "data",
            'data = ["unknown"]': "data",
            'storage = ["db"]': "storage",
            'ui = ["popup"]': "ui",
            'jobs = "true"': "jobs",
            'notify = 1': "notify",
            'http = "api.example.com"': "http",
            'http = ["https://api.example.com"]': "http",
            'http = ["api.example.com/path"]': "http",
            'http = ["*.example.com"]': "http",
        }
        for body, field in cases.items():
            with self.assertRaises(ManifestError, msg=body):
                ToolManifest.from_dict(_parse(_toml(requires=f"[requires]\n{body}\n")))
            self.assertIn(field, str(self._last_error(body)))

    def _last_error(self, body: str) -> Exception:
        try:
            ToolManifest.from_dict(_parse(_toml(requires=f"[requires]\n{body}\n")))
        except ManifestError as exc:
            return exc
        raise AssertionError(f"未抛 ManifestError：{body}")

    def test_unknown_fields_are_tolerated(self):
        text = _toml(
            extra='future = "ignored"',
            requires='[requires]\nfuture = true\n',
        )
        manifest = ToolManifest.from_dict(_parse(text))
        self.assertEqual(manifest.id, "tester/demo")

    def test_bad_homepage(self):
        for bad in ("example.com", "ftp://example.com", "https://"):
            with self.assertRaises(ManifestError, msg=bad):
                ToolManifest.from_dict(
                    _parse(_toml(extra=f'homepage = "{bad}"'))
                )

    def test_missing_and_bad_toml(self):
        with self.assertRaises(ManifestError):
            load_tool_manifest(self.tmp / "missing")
        bad = self._write("[tool\n")
        with self.assertRaises(ManifestError):
            load_tool_manifest(bad)
        not_utf8 = self.tmp / "bad-utf8.toml"
        not_utf8.write_bytes(b"\xff\xfe")
        with self.assertRaises(ManifestError):
            load_tool_manifest(not_utf8)

    def test_frozen(self):
        manifest = ToolManifest.from_dict(_parse(_toml()))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            manifest.name = "other"  # type: ignore[misc]

    # ── presentation：宿主入口元数据 ─────────────────────────────
    _PRESENTATION = (
        '[requires]\nui = ["iframe"]\n\n'
        '[presentation]\nlabel = "格式转换"\ngroup = "platform"\n'
        'icon = "convert"\norder = 40\n'
    )

    def test_presentation_is_parsed(self):
        manifest = ToolManifest.from_dict(_parse(_toml(requires=self._PRESENTATION)))
        self.assertEqual(
            manifest.presentation.as_dict(),
            {"label": "格式转换", "group": "platform", "icon": "convert", "order": 40},
        )

    def test_presentation_defaults(self):
        manifest = ToolManifest.from_dict(_parse(_toml(
            requires='[requires]\nui = ["iframe"]\n\n[presentation]\nlabel = " 示例 "\n',
        )))
        self.assertEqual(
            manifest.presentation.as_dict(),
            {"label": "示例", "group": "platform", "icon": "tools", "order": 100},
        )

    def test_presentation_absent(self):
        self.assertIsNone(ToolManifest.from_dict(_parse(_toml())).presentation)

    def test_presentation_bad_values(self):
        cases = {
            'label = ""': "label",
            f'label = "{"x" * 33}"': "label",
            "label = 1": "label",
            'label = "x"\ngroup = "study"': "group",
            'label = "x"\nicon = "https://example.com/a.png"': "icon",
            'label = "x"\nicon = "<svg onload=1>"': "icon",
            'label = "x"\norder = 1000': "order",
            'label = "x"\norder = -1': "order",
            'label = "x"\norder = true': "order",
            'label = "x"\norder = "1"': "order",
        }
        for body, field in cases.items():
            text = _toml(requires=f'[requires]\nui = ["iframe"]\n\n[presentation]\n{body}\n')
            with self.assertRaises(ManifestError, msg=body):
                ToolManifest.from_dict(_parse(text))
            self.assertIn(field, str(self._last_error_text(text)), body)

    def _last_error_text(self, text: str) -> Exception:
        try:
            ToolManifest.from_dict(_parse(text))
        except ManifestError as exc:
            return exc
        raise AssertionError(f"未抛 ManifestError：{text}")

    def test_presentation_must_be_a_table(self):
        with self.assertRaises(ManifestError):
            Presentation.from_dict("x")
        self.assertIsNone(Presentation.from_dict(None))

    def test_presentation_on_non_iframe_tool_is_ignored(self):
        text = _toml(requires=(
            '[requires]\nui = ["page"]\n\n'
            '[presentation]\nlabel = "格式转换"\n'
        ))
        manifest = ToolManifest.from_dict(_parse(text))
        self.assertIsNone(manifest.presentation)
        self.assertEqual(manifest.requires.ui, ("page",))


def _parse(text: str) -> dict:
    import tomllib

    return tomllib.loads(text)


if __name__ == "__main__":
    unittest.main()
