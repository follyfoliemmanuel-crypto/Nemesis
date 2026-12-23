from __future__ import annotations

import json
import os
import shutil
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from nemesis.core.db import utc_now_iso
from nemesis.core.paths import DEFAULT_PROFILE_ID, core_dir, default_profile_dir
from nemesis.runtime.profiles import ensure_profile

MIGRATION_MARKER = "migration.json"
_LEGACY_ROOT_FILES = ("config.json", "secrets.json", "data/nemesis.db")
_COPY_FILES = ("config.json", "secrets.json")
_COPY_DIRS = ("data", "logs", "reports")


class MigrationError(RuntimeError):
    """Migration v1.0 refusée ou impossible sans risque de perte de données."""


def detect_legacy_data(root: Optional[Path] = None) -> List[str]:
    """Retourne les chemins relatifs des données v1.0 présentes à la racine (sans rien modifier)."""
    base = Path(root) if root is not None else Path.cwd()
    found: List[str] = []
    for rel in _LEGACY_ROOT_FILES:
        if (base / rel).is_file():
            found.append(rel)
    return found


def _marker_path(root: Path) -> Path:
    return core_dir(root) / MIGRATION_MARKER


def migration_status(root: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    """Lit le marqueur de migration s'il existe."""
    if root is None:
        return None
    marker = _marker_path(Path(root))
    if not marker.is_file():
        return None
    try:
        data = json.loads(marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"version": 1, "status": "corrompu"}
    return data if isinstance(data, dict) else {"version": 1, "status": "corrompu"}


def _collect_backup_files(root: Path) -> List[Path]:
    files: List[Path] = []
    for rel in _COPY_FILES:
        candidate = root / rel
        if candidate.is_file():
            files.append(Path(rel))
    for folder in _COPY_DIRS:
        directory = root / folder
        if directory.is_dir():
            for item in sorted(directory.rglob("*")):
                if item.is_file() and not item.is_symlink():
                    files.append(item.relative_to(root))
    return files


def _atomic_write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def migrate_legacy_data(
    root: Optional[Path] = None,
    *,
    now_iso: Optional[str] = None,
) -> Dict[str, Any]:
    """Migration non destructive v1.0 → profils locaux (idempotente).

    1. Détecte les données existantes à la racine (`config.json`, `secrets.json`, `data/nemesis.db`).
    2. Crée une sauvegarde zip horodatée dans `backups/`.
    3. Copie (jamais déplacement) les fichiers vers `profiles/local/`.
    4. Écrit `core/migration.json`. Les fichiers d'origine restent strictement intacts.
    """
    if root is None:
        raise MigrationError("Racine de données requise pour la migration.")
    base = Path(root)
    marker = _marker_path(base)
    if marker.is_file():
        return {
            "migrated": False,
            "status": "already_migrated",
            "marker": migration_status(base),
        }
    legacy = detect_legacy_data(base)
    if not legacy:
        return {"migrated": False, "status": "no_legacy_data"}
    target = default_profile_dir(base)
    if target.exists() and any(target.iterdir()):
        raise MigrationError(
            "Le profil local contient déjà des données : migration refusée pour éviter tout écrasement."
        )
    files = _collect_backup_files(base)
    backups = base / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup = backups / f"migration-v1-{stamp}.zip"
    with zipfile.ZipFile(backup, "w", zipfile.ZIP_DEFLATED) as archive:
        for rel in files:
            archive.write(base / rel, rel.as_posix())

    # Copie vers le profil local par défaut (les originaux ne sont ni déplacés ni supprimés).
    target.mkdir(parents=True, exist_ok=True)
    for rel in files:
        destination = target / rel
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(base / rel, destination)
    ensure_profile(base, DEFAULT_PROFILE_ID, "Profil local")

    payload: Dict[str, Any] = {
        "version": 1,
        "status": "migrated",
        "migrated_at": now_iso or utc_now_iso(),
        "source": "v1.0-root",
        "target": f"profiles/{DEFAULT_PROFILE_ID}",
        "backup": backup.relative_to(base).as_posix(),
        "files": [rel.as_posix() for rel in files],
    }
    _atomic_write_json(marker, payload)
    return {
        "migrated": True,
        "status": "migrated",
        "backup": str(backup),
        "target": str(target),
        "marker": payload,
        "files": payload["files"],
    }


def restore_backup(backup_path: Path, target_root: Path) -> Path:
    """Restaure une sauvegarde zip de migration dans un dossier cible (procédure de retour arrière).

    Refuse toute entrée hors du dossier cible (protection contre les chemins relatifs malveillants).
    """
    archive_path = Path(backup_path)
    target = Path(target_root)
    if not archive_path.is_file():
        raise MigrationError("Sauvegarde introuvable.")
    target.mkdir(parents=True, exist_ok=True)
    target_resolved = target.resolve()
    with zipfile.ZipFile(archive_path, "r") as archive:
        for info in archive.infolist():
            name = info.filename
            if not name or name.startswith("/") or name.startswith("\\") or ":" in name:
                raise MigrationError("Entrée de sauvegarde invalide.")
            parts = Path(name).parts
            if any(part in ("..", "") for part in parts):
                raise MigrationError("Entrée de sauvegarde dangereuse.")
            destination = (target_resolved / name).resolve()
            if target_resolved not in destination.parents and destination != target_resolved:
                raise MigrationError("Entrée de sauvegarde hors du dossier cible.")
        archive.extractall(target_resolved)
    return target
