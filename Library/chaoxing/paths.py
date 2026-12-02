"""Runtime paths: development checkout vs PyInstaller ``frozen`` bundle."""

from __future__ import annotations

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def app_data_dir() -> Path:
    """
    Writable/config directory: exe directory when frozen, else App/pzhutools/Data.

    ``paths.py`` lives at Library/chaoxing/paths.py; the project root is three parents up.
    Override with PZHUTOOLS_DATA_DIR (absolute path) for tests or multi-instance runs.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    override = os.environ.get("PZHUTOOLS_DATA_DIR")
    if override:
        return Path(override).resolve()
    return Path(__file__).resolve().parent.parent.parent / "App" / "pzhutools" / "Data"


def web_static_dir() -> Path:
    """Directory with ``index.html``, ``app.js``, ``style.css``."""
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass) / "web" / "static"
        return Path(sys.executable).resolve().parent / "web" / "static"
    override = os.environ.get("PZHUTOOLS_STATIC_DIR")
    if override:
        return Path(override).resolve()
    return Path(__file__).resolve().parent.parent.parent / "App" / "pzhutools" / "static"