# -*- mode: python ; coding: utf-8 -*-
"""Spécification PyInstaller (mode --onedir) de NEMESIS Desktop.

Usage (depuis desktop/) :
    .venv\\Scripts\\python.exe -m PyInstaller --noconfirm --clean packaging\\nemesis.spec

Prérequis : l'interface compilée doit exister dans desktop/ui-dist
(``npm run build`` dans desktop/ui-src).
"""
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).resolve().parent  # .../desktop
UI_DIST = ROOT / "ui-dist"
ICON = ROOT / "assets" / "nemesis.ico"
VERSION_FILE = ROOT / "packaging" / "version_info.txt"

if not (UI_DIST / "index.html").exists():
    raise SystemExit(
        "Interface compilée introuvable : desktop/ui-dist/index.html. "
        "Exécutez 'npm run build' dans desktop/ui-src avant PyInstaller."
    )

datas = [
    (str(UI_DIST), "ui-dist"),
    (str(ICON), "assets"),
    (str(ROOT / "assets" / "logo.png"), "assets"),
]

hiddenimports = collect_submodules("pystray") + [
    "webview.platforms.edgechromium",
    "webview.platforms.winforms",
    "webview.platforms.win32",
    "webview.platforms.mshtml",
    "watchdog.observers.winapi",
    "watchdog.observers.read_directory_changes",
    "PIL._imaging",
]

a = Analysis(
    [str(ROOT / "nemesis_desktop.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "pytest",
        "PyInstaller",
        "tkinter",
        "_tkinter",
        "pydoc_data",
        "webview.platforms.gtk",
        "webview.platforms.qt",
        "webview.platforms.cocoa",
        "webview.platforms.cef",
        "webview.platforms.android",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="NEMESIS",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON) if ICON.exists() else None,
    version=str(VERSION_FILE) if VERSION_FILE.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="NEMESIS",
)
