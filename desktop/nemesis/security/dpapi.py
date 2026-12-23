from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict

SECRETS_DEFAULT: Dict[str, str] = {}


def _windows_available() -> bool:
    return sys.platform == "win32"


def _protect(data: bytes) -> bytes:
    if not _windows_available():
        raise RuntimeError("DPAPI Windows indisponible sur cette plateforme.")
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = DATA_BLOB(len(data), ctypes.cast(ctypes.c_char_p(data), ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise OSError("Chiffrement DPAPI impossible.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


def _unprotect(data: bytes) -> bytes:
    if not _windows_available():
        raise RuntimeError("DPAPI Windows indisponible sur cette plateforme.")
    import ctypes
    from ctypes import wintypes

    class DATA_BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.windll.crypt32
    kernel32 = ctypes.windll.kernel32
    blob_in = DATA_BLOB(len(data), ctypes.cast(ctypes.c_char_p(data), ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0, ctypes.byref(blob_out)
    ):
        raise OSError("Déchiffrement DPAPI impossible.")
    try:
        return ctypes.string_at(blob_out.pbData, blob_out.cbData)
    finally:
        kernel32.LocalFree(blob_out.pbData)


class SecretStore:
    """Coffre local de secrets chiffrés via DPAPI (lié à l'utilisateur Windows)."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._cache: Dict[str, str] | None = None

    def _load(self) -> Dict[str, str]:
        if self._cache is not None:
            return self._cache
        if not self.path.exists():
            self._cache = {}
            return self._cache
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            items = raw.get("items", {}) if isinstance(raw, dict) else {}
            out: Dict[str, str] = {}
            for key, enc in items.items():
                if not isinstance(key, str) or not isinstance(enc, str):
                    continue
                try:
                    decoded = _unprotect(base64.b64decode(enc.encode("ascii")))
                    out[key] = decoded.decode("utf-8")
                except Exception:
                    continue
            self._cache = out
        except (OSError, ValueError):
            self._cache = {}
        return self._cache

    def _persist(self) -> None:
        data = self._load()
        if not _windows_available():
            raise RuntimeError("DPAPI Windows requis pour stocker des secrets.")
        encoded = {
            key: base64.b64encode(_protect(value.encode("utf-8"))).decode("ascii")
            for key, value in data.items()
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": 1, "items": encoded}, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, key: str) -> str | None:
        return self._load().get(key)

    def set(self, key: str, value: str) -> None:
        data = self._load()
        if value:
            data[key] = value
        else:
            data.pop(key, None)
        self._persist()

    def delete(self, key: str) -> None:
        data = self._load()
        data.pop(key, None)
        try:
            self._persist()
        except RuntimeError:
            pass

    def has(self, key: str) -> bool:
        return bool(self._load().get(key))

    def keys(self) -> list[str]:
        return list(self._load().keys())

    def clear(self) -> None:
        self._cache = {}
        try:
            if self.path.exists():
                self.path.unlink()
        except OSError:
            pass
