from __future__ import annotations

import hashlib
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from agent_config import AgentConfig, BASE_DIR
from local_db import LocalDatabase
from security import is_temporary_file

CATEGORIES: Dict[str, List[str]] = {
    "Documents PDF": [".pdf"],
    "Images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"],
    "Vidéos": [".mp4", ".avi", ".mkv", ".mov", ".webm"],
    "Musique": [".mp3", ".wav", ".flac", ".aac", ".ogg"],
    "Bureautique": [".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
}

DUPLICATES_FOLDER = "Doublons"


def classify_extension(suffix: str) -> str:
    ext = suffix.lower()
    for category, extensions in CATEGORIES.items():
        if ext in extensions:
            return category
    return "Autres fichiers"


def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Calcule le hash SHA-256 par blocs pour limiter la consommation RAM."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def clean_filename(stem: str, suffix: str) -> str:
    """Propose un nom de fichier propre et lisible sans altérer l'extension."""
    cleaned = stem.strip()
    # Retire les suffixes de copie courants type " (1)", " - Copie", "Copy of "
    cleaned = re.sub(r"^(?:Copy of|Copie de)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*[-–]\s*Copie(?:\s*\(\d+\))?$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\(\d+\)$", "", cleaned)
    # Remplace les underscores multiples ou espaces multiples par un seul espace
    cleaned = re.sub(r"[_\s]+", " ", cleaned).strip(" .-_")

    if not cleaned:
        cleaned = stem.strip() or "fichier"

    return f"{cleaned}{suffix.lower()}"


def resolve_unique_destination(dest_dir: Path, filename: str) -> Path:
    """Garantit qu'aucun fichier existant ne sera jamais écrasé."""
    candidate = dest_dir / filename
    if not candidate.exists():
        return candidate

    stem = Path(filename).stem
    suffix = Path(filename).suffix
    index = 1
    while True:
        numbered = dest_dir / f"{stem}_{index}{suffix}"
        if not numbered.exists():
            return numbered
        index += 1


def _collect_existing_hashes(target_dir: Path) -> Dict[str, Path]:
    """Indexe les hashes SHA-256 des fichiers déjà classés dans les sous-dossiers."""
    hashes: Dict[str, Path] = {}
    for sub in target_dir.iterdir():
        if not sub.is_dir() or sub.name == DUPLICATES_FOLDER:
            continue
        for item in sub.iterdir():
            if item.is_file():
                try:
                    hashes[compute_sha256(item)] = item
                except OSError:
                    continue
    return hashes


def _write_markdown_report(
    batch_id: str,
    target_dir: Path,
    dry_run: bool,
    operations: List[Dict[str, Any]],
    errors: List[str],
) -> Path:
    reports_dir = BASE_DIR / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)
    report_path = reports_dir / f"sort_report_{batch_id}.md"

    mode_label = "SIMULATION (aucun fichier déplacé)" if dry_run else "EXÉCUTION RÉELLE"
    lines = [
        f"# Rapport de classement NEMESIS — `{batch_id}`",
        "",
        f"- **Date :** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Dossier cible :** `{target_dir}`",
        f"- **Mode :** {mode_label}",
        f"- **Fichiers traités :** {len(operations)}",
        f"- **Erreurs :** {len(errors)}",
        "",
        "## Détail des opérations",
        "",
        "| Fichier d'origine | Catégorie | Destination | Doublon |",
        "| :--- | :--- | :--- | :--- |",
    ]

    for op in operations:
        dup_text = "Oui (isolé)" if op["is_duplicate"] else "Non"
        lines.append(
            f"| `{op['original_name']}` | {op['category']} | `{op['dest_name']}` | {dup_text} |"
        )

    if errors:
        lines.extend(["", "## Erreurs rencontrées", ""])
        for err in errors:
            lines.append(f"- {err}")

    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


def sort_folder(
    target_dir: Path,
    config: AgentConfig,
    db: LocalDatabase,
    dry_run: bool = True,
    clean_names: bool = True,
    detect_duplicates: bool = True,
) -> Dict[str, Any]:
    """Classe les fichiers d'un dossier de manière sûre, réversible et sans écrasement."""
    batch_id = f"sort-{uuid.uuid4().hex[:10]}"
    existing_hashes = _collect_existing_hashes(target_dir) if detect_duplicates else {}
    seen_in_batch: Set[str] = set()

    operations: List[Dict[str, Any]] = []
    errors: List[str] = []
    ignored_temp = 0
    duplicates_count = 0
    moved_count = 0

    for item in sorted(target_dir.iterdir(), key=lambda p: p.name.lower()):
        if not item.is_file():
            continue

        if is_temporary_file(item, config.ignored_extensions, config.ignored_prefixes):
            ignored_temp += 1
            continue

        try:
            file_hash = compute_sha256(item)
        except OSError as exc:
            errors.append(f"{item.name}: impossible de lire le fichier ({exc})")
            continue

        is_duplicate = False
        if detect_duplicates and (file_hash in existing_hashes or file_hash in seen_in_batch):
            is_duplicate = True
            duplicates_count += 1

        category = DUPLICATES_FOLDER if is_duplicate else classify_extension(item.suffix)
        proposed_name = clean_filename(item.stem, item.suffix) if clean_names else item.name
        dest_dir = target_dir / category

        if dry_run:
            # En simulation, on calcule la cible théorique sans créer de dossier ni déplacer
            dest_path = resolve_unique_destination(dest_dir, proposed_name) if dest_dir.exists() else (dest_dir / proposed_name)
            operations.append(
                {
                    "original_name": item.name,
                    "source_path": str(item),
                    "category": category,
                    "dest_name": dest_path.name,
                    "dest_path": str(dest_path),
                    "is_duplicate": is_duplicate,
                    "sha256": file_hash,
                    "moved": False,
                }
            )
            seen_in_batch.add(file_hash)
            continue

        # Exécution réelle : création du dossier cible et déplacement atomique/sûr
        try:
            dest_dir.mkdir(exist_ok=True)
            dest_path = resolve_unique_destination(dest_dir, proposed_name)
            shutil.move(str(item), str(dest_path))
            db.record_file_move(batch_id, str(item), str(dest_path), file_hash)
            moved_count += 1
            seen_in_batch.add(file_hash)
            operations.append(
                {
                    "original_name": item.name,
                    "source_path": str(item),
                    "category": category,
                    "dest_name": dest_path.name,
                    "dest_path": str(dest_path),
                    "is_duplicate": is_duplicate,
                    "sha256": file_hash,
                    "moved": True,
                }
            )
        except OSError as exc:
            errors.append(f"{item.name}: échec du déplacement ({exc})")

    report_path = _write_markdown_report(batch_id, target_dir, dry_run, operations, errors)

    return {
        "batch_id": batch_id,
        "folder": str(target_dir),
        "dry_run": dry_run,
        "total_processed": len(operations),
        "moved_count": moved_count,
        "duplicates_detected": duplicates_count,
        "ignored_temporary": ignored_temp,
        "errors_count": len(errors),
        "errors": errors,
        "report_path": str(report_path),
        "operations": operations,
    }


def undo_sort_batch(
    batch_id: Optional[str],
    db: LocalDatabase,
) -> Dict[str, Any]:
    """Annule un lot de classement en restaurant les fichiers sans jamais écraser."""
    target_batch = batch_id or db.get_latest_active_batch_id()
    if not target_batch:
        return {"error": "Aucun lot de classement récent à annuler."}

    moves = db.get_batch_moves(target_batch)
    if not moves:
        return {"error": f"Aucun déplacement actif trouvé pour le lot '{target_batch}'."}

    restored = 0
    skipped = 0
    errors: List[str] = []

    for move in moves:
        src = Path(move["source_path"])
        dest = Path(move["dest_path"])

        if not dest.exists():
            skipped += 1
            errors.append(f"Fichier introuvable à restaurer : {dest.name}")
            continue

        if src.exists():
            skipped += 1
            errors.append(f"Conflit à la restauration (fichier déjà présent) : {src.name}")
            continue

        try:
            src.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(src))
            db.mark_move_undone(move["id"])
            restored += 1
        except OSError as exc:
            errors.append(f"Erreur restauration {dest.name}: {exc}")

    return {
        "batch_id": target_batch,
        "restored_count": restored,
        "skipped_count": skipped,
        "errors": errors,
    }
