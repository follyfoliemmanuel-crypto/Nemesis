from __future__ import annotations

import socket
import sys
import threading
import time
from typing import Callable, Optional


def _windows_connected_state() -> Optional[bool]:
    """Interroge WinINet localement : aucune requête réseau n'est émise."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        wininet = ctypes.windll.wininet
        flags = ctypes.c_uint32(0)
        wininet.InternetGetConnectedState(ctypes.byref(flags), 0)
        # INTERNET_CONNECTION_MODEM (0x01) | INTERNET_CONNECTION_LAN (0x02)
        return bool(flags.value & 0x03) and not bool(flags.value & 0x20)
    except Exception:
        return None


def check_internet(timeout: float = 2.0) -> bool:
    """Détecte la disponibilité d'Internet. Sur Windows, utilise l'état local WinINet.

    Aucune donnée utilisateur n'est transmise. En repli (hors Windows), un test TCP
    vers un résolveur public est utilisé uniquement pour connaître l'état du réseau.
    """
    state = _windows_connected_state()
    if state is not None:
        if state:
            return True
        # WinINet peut renvoyer False derrière certains pare-feu : test TCP court en repli.
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=timeout):
            return True
    except OSError:
        return False


class NetworkMonitor:
    """Surveille la disponibilité d'Internet sans jamais bloquer le mode local."""

    def __init__(
        self,
        interval_seconds: float = 20.0,
        checker: Callable[[], bool] = check_internet,
        on_change: Optional[Callable[[bool], None]] = None,
    ) -> None:
        self.interval_seconds = max(3.0, float(interval_seconds))
        self._checker = checker
        self._on_change = on_change
        self._lock = threading.Lock()
        self._online = False
        self._checked_at: Optional[float] = None
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def check_now(self) -> bool:
        try:
            online = bool(self._checker())
        except Exception:
            online = False
        with self._lock:
            previous = self._online if self._checked_at is not None else None
            self._online = online
            self._checked_at = time.time()
        if previous is not None and previous != online and self._on_change:
            try:
                self._on_change(online)
            except Exception:
                pass
        return online

    def status(self) -> dict:
        with self._lock:
            return {
                "online": self._online,
                "checked_at": self._checked_at,
                "mode": "connected" if self._online else "local",
            }

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self.check_now()
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="nemesis-network", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self.interval_seconds):
            self.check_now()

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
