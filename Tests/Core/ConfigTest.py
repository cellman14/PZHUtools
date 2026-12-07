"""Kernel/Config：环境变量解析与常量类型。"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parents[2] / "App"
if str(APP) not in sys.path:
    sys.path.insert(0, str(APP))

from Kernel import Config  # noqa: E402


class EnvParseTest(unittest.TestCase):
    def test_int_reads_env(self):
        with patch.dict(os.environ, {"PZHUTOOLS_TEST_INT": "1234"}):
            self.assertEqual(Config._env_int("PZHUTOOLS_TEST_INT", 80), 1234)

    def test_int_falls_back_on_garbage(self):
        """打错的端口号不应该让宿主起不来。"""
        with patch.dict(os.environ, {"PZHUTOOLS_TEST_INT": "8o80"}):
            self.assertEqual(Config._env_int("PZHUTOOLS_TEST_INT", 80), 80)

    def test_int_falls_back_when_missing(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PZHUTOOLS_TEST_INT", None)
            self.assertEqual(Config._env_int("PZHUTOOLS_TEST_INT", 80), 80)

    def test_str_ignores_empty(self):
        with patch.dict(os.environ, {"PZHUTOOLS_TEST_STR": ""}):
            self.assertEqual(Config._env_str("PZHUTOOLS_TEST_STR", "fallback"), "fallback")


class ConstantTest(unittest.TestCase):
    def test_types_are_stable(self):
        self.assertIsInstance(Config.HOST, str)
        self.assertIsInstance(Config.PORT, int)
        self.assertIsInstance(Config.DISABLED_PLUGINS, frozenset)
        self.assertIn(Config.LOG_FORMAT, {"kv", "json"})

    def test_log_format_is_lowercase(self):
        self.assertEqual(Config.LOG_FORMAT, Config.LOG_FORMAT.lower())


if __name__ == "__main__":
    unittest.main()
