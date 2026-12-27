from __future__ import annotations

import json
import os
import shutil
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

DEFAULT_CATEGORIES: Dict[str, list[str]] = {
    "Documents PDF": [".pdf"],
    "Images": [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".svg"],
    "Vidéos": [".mp4", ".avi", ".mkv", ".mov", ".webm"],
    "Musique": [".mp3", ".wav", ".flac", ".aac", ".ogg"],
    "Bureautique": [".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt"],
    "Archives": [".zip", ".rar", ".7z", ".tar", ".gz"],
}

DEFAULT_CONFIG: Dict[str, Any] = {
    "version": 1,
    "assistant_name": "NEMESIS",
    "onboarding_completed": False,
    "theme": "light",
    "watched_folders": ["~/Downloads"],
    "categories": deepcopy(DEFAULT_CATEGORIES),
    "clean_names": True,
    "detect_duplicates": True,
    "dry_run_default": True,
    "auto_organize": False,
    "ignored_extensions": [".tmp", ".crdownload", ".part", ".opdownload", ".download"],
    "ignored_prefixes": ["~$", "."],
    "autostart": False,
    # "ask" : la question n'a pas encore été posée ; ensuite "on" ou "off".
    "notifications": "ask",
    "ai": {
        "provider": "none",
        "model": "",
        "ollama_url": "http://127.0.0.1:11434",
    },
    "services": {
        "network_access": False,
        "cloud_enabled": False,
        "hub_url": "",
        "check_updates": False,
        "update_repo": "",
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: Path) -> Dict[str, Any]:
    if not path.exists():
        cfg = deepcopy(DEFAULT_CONFIG)
        save_config(cfg, path)
        return cfg
    try:
        with path.open("r", encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError("config invalide")
        cfg = _deep_merge(DEFAULT_CONFIG, raw)
    except (OSError, ValueError):
        # Configuration illisible : sauvegarde de secours puis valeurs par défaut
        try:
            backup = path.with_suffix(f".corrupt-{datetime.now().strftime('%Y%m%d_%H%M%S')}.json")
            shutil.copy2(path, backup)
        except OSError:
            pass
        cfg = deepcopy(DEFAULT_CONFIG)
        save_config(cfg, path)
    return cfg


def save_config(config: Dict[str, Any], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
    os.replace(tmp, path)


def public_config(config: Dict[str, Any]) -> Dict[str, Any]:
    """Copie sans aucun secret (les secrets ne vivent jamais dans config.json)."""
    return deepcopy(config)


def resolved_folders(config: Dict[str, Any]) -> list[Path]:
    folders: list[Path] = []
    for raw in config.get("watched_folders", []):
        try:
            folders.append(Path(str(raw)).expanduser().resolve())
        except OSError:
            continue
    return folders


def import_legacy_config(config: Dict[str, Any], legacy_dir: Path | None) -> bool:
    """Importe les préférences utiles de l'ancien agent, sans écraser l'existant."""
    if legacy_dir is None:
        return False
    legacy_path = legacy_dir / "config.json"
    if not legacy_path.exists():
        return False
    try:
        with legacy_path.open("r", encoding="utf-8") as fh:
            legacy = json.load(fh)
    except (OSError, ValueError):
        return False
    if not isinstance(legacy, dict):
        return False
    changed = False
    for key in ("watched_folders", "ignored_extensions", "ignored_prefixes"):
        if isinstance(legacy.get(key), list) and legacy[key]:
            config[key] = list(legacy[key])
            changed = True
    if isinstance(legacy.get("dry_run_default"), bool):
        config["dry_run_default"] = legacy["dry_run_default"]
        changed = True
    return changed
