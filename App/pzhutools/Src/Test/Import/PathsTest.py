"""paths：默认路径落在本项目、环境变量覆盖、frozen 分支不回归。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[5]
for path in (
    ROOT / "App" / "pzhutools" / "Src",
    ROOT / "App" / "pzhutools" / "Data",
    ROOT / "Library",
):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from chaoxing import paths  # noqa: E402


class PathsTest(unittest.TestCase):
    def test_default_data_dir_points_to_this_project(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PZHUTOOLS_DATA_DIR", None)
            self.assertEqual(paths.app_data_dir(),
                             ROOT / "App" / "pzhutools" / "Data")

    def test_default_static_dir_points_to_this_project(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PZHUTOOLS_STATIC_DIR", None)
            self.assertEqual(paths.web_static_dir(),
                             ROOT / "App" / "pzhutools" / "static")

    def test_env_override(self):
        with patch.dict(os.environ, {"PZHUTOOLS_DATA_DIR": str(ROOT / "Library"),
                                     "PZHUTOOLS_STATIC_DIR": str(ROOT / "Docs")}):
            self.assertEqual(paths.app_data_dir(), ROOT / "Library")
            self.assertEqual(paths.web_static_dir(), ROOT / "Docs")

    def test_frozen_uses_executable_dir(self):
        fake_exe = str(ROOT / "fake" / "app.exe")
        with patch.object(sys, "frozen", True, create=True), \
             patch.object(sys, "executable", fake_exe):
            self.assertEqual(paths.app_data_dir(), Path(fake_exe).resolve().parent)
            self.assertEqual(paths.web_static_dir(),
                             Path(fake_exe).resolve().parent / "web" / "static")


if __name__ == "__main__":
    unittest.main()