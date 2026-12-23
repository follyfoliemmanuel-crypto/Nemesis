from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional


def _autostart_target() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}" --autostart-start'
    python_exe = Path(sys.executable).resolve()
    pythonw = python_exe.with_name("pythonw.exe")
    exe = pythonw if pythonw.exists() else python_exe
    package_parent = Path(__file__).resolve().parents[2]  # dossier desktop
    return f'"{exe}" -m nemesis --autostart-start'


def is_enabled() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run"
        ) as key:
            value, _ = winreg.QueryValueEx(key, "NEMESIS")
            return bool(value)
    except OSError:
        return False


def set_enabled(enabled: bool) -> bool:
    """Active/désactive le démarrage automatique (HKCU, sans droits admin)."""
    if sys.platform != "win32":
        return False
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if enabled:
                winreg.SetValueEx(key, "NEMESIS", 0, winreg.REG_SZ, _autostart_target())
            else:
                try:
                    winreg.DeleteValue(key, "NEMESIS")
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
