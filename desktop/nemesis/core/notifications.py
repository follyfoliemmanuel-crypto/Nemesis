"""Réglage des notifications côté Windows."""
from __future__ import annotations

import os
import sys


def windows_allows() -> bool:
    """Faux si l'utilisateur a coupé toutes les notifications dans les paramètres de Windows."""
    if sys.platform != "win32":
        return True
    import winreg

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\PushNotifications"
        ) as key:
            return winreg.QueryValueEx(key, "ToastEnabled")[0] != 0
    except OSError:
        return True


def open_windows_settings() -> None:
    if sys.platform == "win32":
        os.startfile("ms-settings:notifications")
