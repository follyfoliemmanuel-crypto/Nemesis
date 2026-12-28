from __future__ import annotations

import hashlib
import re
import shutil
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from nemesis.core.db import LocalDatabase
from nemesis.security.safety import is_temporary_file

DUPLICATES_FOLDER = "Doublons"


def compute_sha256(file_path: Path, chunk_size: int = 65536) -> str:
    """Calcule le hash SHA-256 par blocs pour limiter la consommation RAM."""
    hasher = hashlib.sha256()
    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def clean_filename(stem: str, suffix: str) -> str:
    """Propose un nom de fichier propre et lisible sans altérer l'extension."""
    cleaned = stem.strip()
    cleaned = re.sub(r"^(?:Copy of|Copie de)\s+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*[-–]\s*Copie(?:\s*\(\d+\))?$", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*\(\d+\)$", "", cleaned)
    cleaned = re.sub(r"[_\s]+", " ", cleaned).strip(" .-_")
    if not cleaned:
        cleaned = stem.strip() or "fichier"
    return f"{cleaned}{suffix.lower()}"


def classify_extension(suffix: str, categories: Dict[str, List[str]]) -> str:
    ext = suffix.lower()
    for category, extensions in categories.items():
        if ext in [e.lower() for e in extensions]:
            return category
    return "Autres fichiers"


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


def collect_existing_hashes(target_dir: Path) -> Dict[str, Path]:
    """Indexe les hashes SHA-256 des fichiers déjà classés dans les sous-dossiers."""
    hashes: Dict[str, Path] = {}
    if not target_dir.exists():
        return hashes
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
    reports_dir: Path,
    batch_id: str,
    target_dir: Path,
    dry_run: bool,
    operations: List[Dict[str, Any]],
    errors: List[str],
) -> Path:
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
        dup_text = "Oui (isolé)" if op.get("is_duplicate") else "Non"
        lines.append(
            f"| `{op['original_name']}` | {op['category']} | `{op['dest_name']}` | {dup_text} |"
        )
    if errors:
        lines.extend(["", "## Erreurs rencontrées", ""])
        for err in errors:
            lines.append(f"- {err}")
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path


_OWN_MOVE_SECONDS = 15.0
_own_moves: Dict[str, float] = {}
_own_moves_lock = threading.Lock()


def _mark_own_move(path: Path) -> None:
    now = time.monotonic()
    with _own_moves_lock:
        for key in [k for k, at in _own_moves.items() if now - at > _OWN_MOVE_SECONDS]:
            _own_moves.pop(key, None)
        _own_moves[str(path).lower()] = now


def is_own_move(path: Path) -> bool:
    """Vrai si NEMESIS vient de renommer ou de remettre en place ce fichier : rien ne doit repartir."""
    with _own_moves_lock:
        at = _own_moves.get(str(path).lower())
    return at is not None and time.monotonic() - at <= _OWN_MOVE_SECONDS


def _move_and_record(db: LocalDatabase, batch_id: str, source: Path, dest: Path, file_hash: str) -> None:
    """Déplace un fichier et l'inscrit dans l'historique. Sans inscription possible, il est remis en place."""
    if dest.parent == source.parent:  # Un renommage ne doit pas relancer la règle qui vient de le faire.
        _mark_own_move(dest)
    shutil.move(str(source), str(dest))
    try:
        db.record_file_move(batch_id, str(source), str(dest), file_hash)
    except sqlite3.Error as exc:
        _mark_own_move(source)
        shutil.move(str(dest), str(source))
        raise OSError("historique indisponible, fichier remis en place") from exc


def sort_folder(
    target_dir: Path,
    categories: Dict[str, List[str]],
    db: LocalDatabase,
    reports_dir: Path,
    ignored_extensions: List[str],
    ignored_prefixes: List[str],
    dry_run: bool = True,
    clean_names: bool = True,
    detect_duplicates: bool = True,
    only_files: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Classe les fichiers d'un dossier de manière sûre, réversible et sans écrasement.

    `only_files` limite le classement à ces noms ; tout autre fichier du dossier est laissé intact.
    """
    selection = None if only_files is None else set(only_files)
    batch_id = f"sort-{uuid.uuid4().hex[:10]}"
    existing_hashes = collect_existing_hashes(target_dir) if detect_duplicates else {}
    seen_in_batch: Set[str] = set()

    operations: List[Dict[str, Any]] = []
    errors: List[str] = []
    ignored_temp = 0
    duplicates_count = 0
    moved_count = 0

    for item in sorted(target_dir.iterdir(), key=lambda p: p.name.lower()):
        if not item.is_file():
            continue
        if selection is not None and item.name not in selection:
            continue
        if is_temporary_file(item, ignored_extensions, ignored_prefixes):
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

        category = DUPLICATES_FOLDER if is_duplicate else classify_extension(item.suffix, categories)
        proposed_name = clean_filename(item.stem, item.suffix) if clean_names else item.name
        dest_dir = target_dir / category

        if dry_run:
            dest_path = (
                resolve_unique_destination(dest_dir, proposed_name)
                if dest_dir.exists()
                else (dest_dir / proposed_name)
            )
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

        try:
            dest_dir.mkdir(exist_ok=True)
            dest_path = resolve_unique_destination(dest_dir, proposed_name)
            _move_and_record(db, batch_id, item, dest_path, file_hash)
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

    report_path = _write_markdown_report(reports_dir, batch_id, target_dir, dry_run, operations, errors)
    result: Dict[str, Any] = {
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
    if errors and not operations:
        result["error"] = f"Aucun fichier classé. {errors[0]}"
    return result


def organize_single_file(
    file_path: Path,
    action_cfg: Dict[str, Any],
    categories: Dict[str, List[str]],
    db: LocalDatabase,
    reports_dir: Path,
    ignored_extensions: List[str],
    ignored_prefixes: List[str],
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Organise un fichier unique selon une configuration de règle."""
    if not file_path.exists() or not file_path.is_file():
        return {"error": f"Fichier introuvable : {file_path}"}
    if is_temporary_file(file_path, ignored_extensions, ignored_prefixes):
        return {"skipped": True, "reason": "fichier temporaire ou système"}
    base_folder = action_cfg.get("base_folder")
    base_dir = Path(base_folder).expanduser().resolve() if base_folder else file_path.parent
    clean_names = bool(action_cfg.get("clean_names", True))
    detect_duplicates = bool(action_cfg.get("detect_duplicates", True))
    isolate_duplicates = bool(action_cfg.get("isolate_duplicates", True))

    try:
        file_hash = compute_sha256(file_path)
    except OSError as exc:
        return {"error": f"Lecture impossible : {exc}"}

    destination_folder = action_cfg.get("destination_folder")
    category = "Dossier cible"
    is_duplicate = False
    if destination_folder:
        dest_dir = Path(str(destination_folder)).expanduser().resolve()
    else:
        existing_hashes = collect_existing_hashes(base_dir) if detect_duplicates else {}
        is_duplicate = bool(detect_duplicates and file_hash in existing_hashes)
        category = DUPLICATES_FOLDER if (is_duplicate and isolate_duplicates) else classify_extension(
            file_path.suffix, categories
        )
        dest_dir = base_dir / category

    proposed_name = clean_filename(file_path.stem, file_path.suffix) if clean_names else file_path.name
    if dest_dir.resolve() == file_path.parent.resolve() and proposed_name == file_path.name:
        return {"skipped": True, "reason": "fichier déjà à sa destination"}

    if dry_run:
        dest_path = resolve_unique_destination(dest_dir, proposed_name) if dest_dir.exists() else dest_dir / proposed_name
        return {
            "dry_run": True,
            "source_path": str(file_path),
            "dest_path": str(dest_path),
            "category": category,
            "is_duplicate": is_duplicate,
            "moved": False,
        }

    batch_id = f"rule-{uuid.uuid4().hex[:10]}"
    try:
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = resolve_unique_destination(dest_dir, proposed_name)
        _move_and_record(db, batch_id, file_path, dest_path, file_hash)
    except OSError as exc:
        return {"error": f"Échec du déplacement : {exc}"}

    report = {
        "batch_id": batch_id,
        "source_path": str(file_path),
        "dest_path": str(dest_path),
        "dest_name": dest_path.name,
        "category": category,
        "is_duplicate": is_duplicate,
        "moved": True,
        "report_path": str(reports_dir / f"move_report_{batch_id}.md"),
    }
    try:
        reports_dir.mkdir(parents=True, exist_ok=True)
        Path(report["report_path"]).write_text(
            f"# Déplacement NEMESIS — `{batch_id}`\n\n"
            f"- Date : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
            f"- Source : `{file_path}`\n"
            f"- Destination : `{dest_path}`\n"
            f"- Catégorie : {category}\n"
            f"- Doublon : {'oui' if is_duplicate else 'non'}\n",
            encoding="utf-8",
        )
    except OSError:
        pass
    return report


def rename_single_file(
    file_path: Path,
    db: LocalDatabase,
    *,
    new_name: Optional[str] = None,
    clean_names: bool = True,
    pattern: Optional[str] = None,
    dry_run: bool = False,
) -> Dict[str, Any]:
    """Renomme un fichier dans son dossier, sans écrasement, avec possibilité d'annulation."""
    from nemesis.security.safety import sanitize_filename

    if not file_path.exists() or not file_path.is_file():
        return {"error": f"Fichier introuvable : {file_path}"}
    if pattern:
        proposed = pattern.replace("{name}", file_path.stem).replace("{ext}", file_path.suffix.lstrip("."))
        proposed = proposed.replace("{date}", datetime.now().strftime("%Y-%m-%d"))
        if not proposed.lower().endswith(file_path.suffix.lower()):
            proposed = f"{proposed}{file_path.suffix}"
    elif new_name:
        proposed = new_name if Path(new_name).suffix else f"{new_name}{file_path.suffix}"
    elif clean_names:
        proposed = clean_filename(file_path.stem, file_path.suffix)
    else:
        return {"skipped": True, "reason": "aucune transformation demandée"}

    proposed = sanitize_filename(proposed)
    if not proposed:
        return {"error": "Nom de fichier invalide."}
    if proposed == file_path.name:
        return {"skipped": True, "reason": "nom déjà propre"}

    dest_path = resolve_unique_destination(file_path.parent, proposed)
    if dry_run:
        return {
            "dry_run": True,
            "source_path": str(file_path),
            "dest_path": str(dest_path),
            "old_name": file_path.name,
            "new_name": dest_path.name,
            "renamed": False,
        }
    batch_id = f"rename-{uuid.uuid4().hex[:10]}"
    try:
        file_hash = compute_sha256(file_path)
        _move_and_record(db, batch_id, file_path, dest_path, file_hash)
    except OSError as exc:
        return {"error": f"Échec du renommage : {exc}"}
    return {
        "batch_id": batch_id,
        "source_path": str(file_path),
        "dest_path": str(dest_path),
        "old_name": file_path.name,
        "new_name": dest_path.name,
        "renamed": True,
    }


def undo_sort_batch(batch_id: Optional[str], db: LocalDatabase) -> Dict[str, Any]:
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
            if move.get("file_hash") and compute_sha256(dest) != move["file_hash"]:
                skipped += 1
                errors.append(f"Fichier modifié ou remplacé depuis, laissé en place : {dest.name}")
                continue
            src.parent.mkdir(parents=True, exist_ok=True)
            _mark_own_move(src)
            shutil.move(str(dest), str(src))
            db.mark_move_undone(move["id"])
            restored += 1
        except OSError as exc:
            errors.append(f"Erreur restauration {dest.name}: {exc}")

    result: Dict[str, Any] = {
        "batch_id": target_batch,
        "restored_count": restored,
        "skipped_count": skipped,
        "errors": errors,
    }
    if errors and not restored:
        result["error"] = f"Aucun fichier remis en place. {errors[0]}"
    return result
