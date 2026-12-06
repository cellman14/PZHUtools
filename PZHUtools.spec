# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

ROOT = Path(SPECPATH).resolve()

a = Analysis(
    [str(ROOT / "App" / "Main.py")],
    pathex=[str(ROOT / "App"), str(ROOT / "Library")],
    binaries=[],
    datas=[],
    hiddenimports=[
        "Core.utils.WallClock",
        "chaoxing.Src.Boot.ChaoxingBoot",
        "jwci.Src.Boot.JwciBoot",
        "pzhunews.Src.Boot.PzhuNewsBoot",
        "zx.Src.Boot.ZxBoot",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PZHUtools",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    icon=str(ROOT / "PZHUtools.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PZHUtools",
)