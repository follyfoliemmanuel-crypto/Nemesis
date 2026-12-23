from __future__ import annotations

from pathlib import Path
from typing import Iterable

SYSTEM_IGNORED_NAMES = {
    "desktop.ini",
    "thumbs.db",
    ".ds_store",
}

SENSITIVE_EXTENSIONS = {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".dll", ".sys"}

WINDOWS_RESERVED_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}

INVALID_FILENAME_CHARS = set('<>:"/\\|?*')


def is_safe_path(target_path: Path, allowed_roots: Iterable[Path]) -> bool:
    """Empêche toute traversée hors des dossiers autorisés."""
    try:
        resolved_target = Path(target_path).expanduser().resolve()
    except (OSError, RuntimeError):
        return False
    for root in allowed_roots:
        try:
            resolved_root = Path(root).expanduser().resolve()
        except (OSError, RuntimeError):
            continue
        if resolved_target == resolved_root or resolved_root in resolved_target.parents:
            return True
    return False


def is_temporary_file(
    file_path: Path,
    ignored_extensions: Iterable[str],
    ignored_prefixes: Iterable[str],
) -> bool:
    """Détecte les fichiers temporaires ou système à ignorer impérativement."""
    name = file_path.name
    lower_name = name.lower()
    if lower_name in SYSTEM_IGNORED_NAMES:
        return True
    for prefix in ignored_prefixes:
        if name.startswith(prefix):
            return True
    suffix = file_path.suffix.lower()
    if suffix and suffix in {ext.lower() for ext in ignored_extensions}:
        return True
    return False


def sanitize_filename(name: str, fallback: str = "fichier") -> str:
    """Nettoie un nom de fichier simple (jamais de chemin) pour Windows."""
    if not name:
        return fallback
    # Retire tout composant de chemin par sécurité.
    base = name.replace("\\", "/").split("/")[-1]
    cleaned = "".join(" " if ch in INVALID_FILENAME_CHARS else ch for ch in base)
    cleaned = cleaned.strip(" .")
    if not cleaned:
        return fallback
    stem = Path(cleaned).stem.upper()
    if stem in WINDOWS_RESERVED_NAMES:
        cleaned = f"_{cleaned}"
    return cleaned[:200]
