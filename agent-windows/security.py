from __future__ import annotations

import hashlib
import hmac
from pathlib import Path
from typing import Iterable, Set


# Liste blanche stricte des actions autorisées sur le PC Windows.
# Aucune exécution de commande shell arbitraire n'est permise.
ALLOWED_ACTIONS: Set[str] = {
    "ping",
    "scan_folder",
    "sort_downloads",
    "undo_batch",
    "process_pdf",
    "process_excel",
}

SYSTEM_IGNORED_NAMES: Set[str] = {
    "desktop.ini",
    "thumbs.db",
    ".ds_store",
}


def sign_payload(payload_bytes: bytes, secret: str) -> str:
    """Calcule la signature HMAC-SHA256 hexadécimale d'un payload."""
    return hmac.new(secret.encode("utf-8"), payload_bytes, hashlib.sha256).hexdigest()


def verify_hmac_signature(payload_bytes: bytes, signature_hex: str, secret: str) -> bool:
    """Vérifie une signature HMAC-SHA256 en temps constant."""
    if not signature_hex or not secret:
        return False
    expected = sign_payload(payload_bytes, secret)
    return hmac.compare_digest(expected, signature_hex.lower())


def is_action_allowed(action: str) -> bool:
    """Vérifie que l'action fait partie de la liste blanche stricte."""
    return action in ALLOWED_ACTIONS


def is_safe_path(target_path: Path, allowed_roots: Iterable[Path]) -> bool:
    """Empêche toute traversée de répertoire hors des dossiers autorisés."""
    try:
        resolved_target = target_path.expanduser().resolve()
    except OSError:
        return False

    for root in allowed_roots:
        try:
            resolved_root = root.expanduser().resolve()
        except OSError:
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
    if suffix in {ext.lower() for ext in ignored_extensions}:
        return True

    return False
