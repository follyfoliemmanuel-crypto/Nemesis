from __future__ import annotations

import json
import shutil
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional

from nemesis import __version__
from nemesis.core.config import DEFAULT_CONFIG, load_config, public_config, save_config
from nemesis.core.db import LocalDatabase


def _stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def export_data(
    db: LocalDatabase,
    config: Dict[str, Any],
    output_dir: Path,
    include_config: bool = True,
) -> Path:
    """Exporte les données locales dans un fichier JSON lisible (aucun secret)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"nemesis_export_{_stamp()}.json"
    payload: Dict[str, Any] = {
        "format": "nemesis-export",
        "version": 1,
        "app_version": __version__,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "tables": db.dump_tables(),
    }
    if include_config:
        payload["config"] = public_config(config)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(target)
    db.add_log("INFO", "data_exported", "Données exportées localement", {"file": target.name})
    return target


def export_config(config: Dict[str, Any], output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    target = output_dir / f"nemesis_config_{_stamp()}.json"
    target.write_text(json.dumps(public_config(config), ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    return target


def backup_database(db: LocalDatabase, backup_dir: Path) -> Path:
    return db.backup_to(backup_dir)


def _sanitize_imported_config(raw: Dict[str, Any]) -> Dict[str, Any]:
    """N'accepte que des clés connues et des types compatibles."""
    result = deepcopy(DEFAULT_CONFIG)
    for key, value in raw.items():
        if key not in DEFAULT_CONFIG:
            continue
        default = DEFAULT_CONFIG[key]
        if isinstance(default, dict):
            if isinstance(value, dict):
                result[key].update({k: v for k, v in value.items() if k in default})
        elif isinstance(default, list):
            if isinstance(value, list):
                result[key] = [str(v) for v in value]
        elif isinstance(default, bool):
            if isinstance(value, bool):
                result[key] = value
        elif isinstance(default, str):
            if isinstance(value, str):
                result[key] = value
    # Normalisation des champs critiques
    result["watched_folders"] = [str(p) for p in result.get("watched_folders", []) if str(p).strip()]
    ext = result.get("ai", {})
    if ext.get("provider") not in ("none", "ollama", "gemini", "groq", "openai"):
        ext["provider"] = "none"
    result["onboarding_completed"] = bool(result.get("onboarding_completed", False))
    return result


def import_config(source: Path, config_path: Path, backup_dir: Path) -> Dict[str, Any]:
    """Restaure une configuration depuis un export JSON après sauvegarde de l'actuelle."""
    path = Path(source)
    if not path.exists() or not path.is_file():
        raise ValueError("Fichier de configuration introuvable.")
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"Fichier de configuration illisible : {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("Format de configuration invalide.")
    if "config" in raw and isinstance(raw["config"], dict):
        raw = raw["config"]
    clean = _sanitize_imported_config(raw)
    backup_dir.mkdir(parents=True, exist_ok=True)
    if config_path.exists():
        shutil.copy2(config_path, backup_dir / f"config_before_restore_{_stamp()}.json")
    save_config(clean, config_path)
    return load_config(config_path)


def wipe_local_data(
    db: LocalDatabase,
    config_path: Path,
    paths: Dict[str, Path],
    keep_config: bool,
    keep_reports: bool = False,
) -> Dict[str, Any]:
    """Efface les données locales. La configuration peut être conservée ou réinitialisée."""
    removed_files = 0
    db.backup_to(paths["backups"])  # sauvegarde de sécurité avant effacement
    db.wipe_user_data()
    for key in ("logs", "reports", "backups"):
        if key == "reports" and keep_reports:
            continue
        # On conserve la sauvegarde créée juste au-dessus dans backups.
        keep_names = {p.name for p in paths["backups"].glob("nemesis_backup_*.db")}
        keep_names = set(sorted(keep_names)[-1:])
        folder = paths[key]
        if not folder.exists():
            continue
        for item in folder.iterdir():
            if not item.is_file():
                continue
            if key == "backups" and item.name in keep_names:
                continue
            try:
                item.unlink()
                removed_files += 1
            except OSError:
                pass
    if not keep_config:
        save_config(deepcopy(DEFAULT_CONFIG), config_path)
        secrets_path = paths.get("secrets")
        if secrets_path and secrets_path.exists():
            try:
                secrets_path.unlink()
                removed_files += 1
            except OSError:
                pass
    db.add_log("WARNING", "data_wiped", "Données locales effacées par l'utilisateur",
               {"keep_config": keep_config, "removed_files": removed_files})
    return {"wiped": True, "keep_config": keep_config, "removed_files": removed_files}
