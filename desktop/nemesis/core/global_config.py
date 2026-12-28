from __future__ import annotations

import json
import os
import secrets
import threading
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict

# Configuration globale non secrète de NEMESIS (`core/config.json`).
# Aucune clé API ni aucun secret ne doit jamais être écrit ici.
# Dépôt public où sont publiées les versions officielles de NEMESIS.
OFFICIAL_UPDATE_REPO = "follyfoliemmanuel-crypto/Nemesis"
# Identifiant commun des premières versions : gardé tel quel pour les PC déjà reliés à un hub.
DEFAULT_AGENT_ID = "nemesis-desktop"


def new_agent_id() -> str:
    """Identifiant unique de ce PC. Aléatoire : il ne révèle ni le nom du PC ni celui de la personne."""
    return f"pc-{secrets.token_hex(6)}"


DEFAULT_PROVIDERS_GLOBAL: Dict[str, Dict[str, Any]] = {
    "gemini": {
        "enabled": False,
        "model": "gemini-3.5-flash-lite",
        "models": ["gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"],
        "base_url": "https://generativelanguage.googleapis.com/v1beta",
        "timeout_seconds": 90,
    },
    "groq": {
        "enabled": False,
        "model": "openai/gpt-oss-120b",
        "models": ["openai/gpt-oss-120b", "openai/gpt-oss-20b"],
        "base_url": "https://api.groq.com/openai/v1",
        "timeout_seconds": 90,
    },
    "openai": {
        "enabled": False,
        "model": "gpt-6-luna",
        "models": ["gpt-6-luna"],
        "base_url": "https://api.openai.com/v1",
        "timeout_seconds": 90,
    },
    "ollama": {
        "enabled": False,
        "model": "llama3.2",
        "models": ["llama3.2", "qwen2.5", "mistral"],
        "base_url": "http://127.0.0.1:11434",
        "timeout_seconds": 120,
    },
}


def default_core_config() -> Dict[str, Any]:
    return {
        "version": 1,
        "ai": {
            "default_provider": "none",
            "providers": deepcopy(DEFAULT_PROVIDERS_GLOBAL),
            "quotas": {"global_daily": 0, "per_profile_daily": 0},
        },
        "services": {
            "cloud_enabled": False,
            "hub_url": "",
            "agent_id": DEFAULT_AGENT_ID,
            "check_updates": True,
            "update_repo": OFFICIAL_UPDATE_REPO,
            "cloud_consent": False,
        },
        "settings": {
            "default_profile": "local",
            "log_retention_days": 30,
            "auto_update_check": False,
        },
        "modules": {},
        "feature_flags": {},
        "extensions": {},
    }


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    out = deepcopy(base)
    if not isinstance(override, dict):
        return out
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = deep_merge(out[key], value)
        else:
            out[key] = deepcopy(value)
    return out


class GlobalConfigStore:
    """Accès atomique et thread-safe à `core/config.json` (non secret).

    La lecture ne crée jamais le fichier : NEMESIS USER peut démarrer et lire la configuration
    globale sans écrire dans `core/`. Seules les mutations ADMIN créent le fichier.
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()

    def load(self) -> Dict[str, Any]:
        defaults = default_core_config()
        with self._lock:
            if not self.path.is_file():
                return defaults
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict):
                    return defaults
                return deep_merge(defaults, raw)
            except (OSError, ValueError):
                return defaults

    def save(self, config: Dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)

    def mutate(self, mutator: Callable[[Dict[str, Any]], None]) -> Dict[str, Any]:
        """Charge, applique la mutation puis sauvegarde atomiquement. Retourne la config à jour."""
        with self._lock:
            if self.path.is_file():
                try:
                    if not isinstance(json.loads(self.path.read_text(encoding="utf-8")), dict):
                        self.backup_corrupt()
                except ValueError:
                    self.backup_corrupt()
                except OSError as exc:  # Fichier occupé : ne surtout pas l'écraser avec des valeurs d'usine.
                    raise ValueError("Configuration inaccessible pour l'instant. Réessaie dans un moment.") from exc
            cfg = self.load()
            mutator(cfg)
            self.save(cfg)
            return deepcopy(cfg)

    def backup_corrupt(self) -> None:
        """Conserve une copie d'un fichier illisible avant réécriture (diagnostic ADMIN)."""
        try:
            if self.path.is_file():
                stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                target = self.path.with_name(f"config.corrupt-{stamp}.json")
                self.path.replace(target)
        except OSError:
            pass
