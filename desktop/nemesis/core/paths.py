from __future__ import annotations

import os
import re
import sys
from pathlib import Path

DEFAULT_PROFILE_ID = "local"
PROFILE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")


def _portable_root() -> Path | None:
    """Mode portable : dossier 'data' à côté de l'exécutable ou marqueur dédié."""
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).resolve().parent
    else:
        base = Path.cwd()
    if (base / "nemesis.portable").exists() or (base / "data" / "nemesis.db").exists():
        return base
    return None


def app_data_dir() -> Path:
    """Répertoire de données local (surchargeable par NEMESIS_DATA_DIR)."""
    override = os.environ.get("NEMESIS_DATA_DIR")
    if override:
        return Path(override).expanduser().resolve()
    portable = _portable_root()
    if portable is not None:
        return portable
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        return Path(local_app_data) / "NEMESIS"
    return Path.home() / ".nemesis"


def ensure_dirs(root: Path | None = None) -> dict[str, Path]:
    base = root or app_data_dir()
    paths = {
        "root": base,
        "config": base / "config.json",
        "db": base / "data" / "nemesis.db",
        "secrets": base / "secrets.json",
        "logs": base / "logs",
        "reports": base / "reports",
        "backups": base / "backups",
    }
    for key in ("root", "logs", "reports", "backups"):
        paths[key].mkdir(parents=True, exist_ok=True)
    paths["db"].parent.mkdir(parents=True, exist_ok=True)
    return paths


# ---------------------------------------------------------------- données séparées (v1.1)
def core_dir(root: Path | None = None) -> Path:
    """Dossier système et administrateur du CORE (propriétaire, plafonds, audit, config globale)."""
    base = root or app_data_dir()
    return base / "core"


def core_db_path(root: Path | None = None) -> Path:
    return core_dir(root) / "core.db"


def core_secrets_path(root: Path | None = None) -> Path:
    return core_dir(root) / "secrets.json"


def core_config_path(root: Path | None = None) -> Path:
    """Configuration globale non secrète (fournisseurs IA sans clés, services, paramètres)."""
    return core_dir(root) / "config.json"


def core_ai_metrics_path(root: Path | None = None) -> Path:
    """Statistiques et erreurs techniques IA expurgées (aucun contenu de message)."""
    return core_dir(root) / "ai_metrics.json"


def profiles_dir(root: Path | None = None) -> Path:
    """Racine des profils locaux (conteneurs de données, sans compte ni authentification)."""
    base = root or app_data_dir()
    return base / "profiles"


def profile_dir(profile_id: str = DEFAULT_PROFILE_ID, root: Path | None = None) -> Path:
    """Dossier d'un profil local. Refuse tout identifiant ambigu ou hors racine."""
    clean = str(profile_id or "").strip()
    if not PROFILE_ID_RE.match(clean):
        raise ValueError("Identifiant de profil invalide.")
    return profiles_dir(root) / clean


def default_profile_dir(root: Path | None = None) -> Path:
    """Dossier du profil local par défaut (« local »), sans connexion."""
    return profile_dir(DEFAULT_PROFILE_ID, root)


def legacy_agent_dir() -> Path | None:
    """Emplacement de l'ancien agent Windows (pour migration des données)."""
    override = os.environ.get("NEMESIS_LEGACY_AGENT_DIR")
    candidates: list[Path] = []
    if override:
        candidates.append(Path(override).expanduser().resolve())
    # desktop/nemesis/core/paths.py -> remonter à la racine du projet
    project_root = Path(__file__).resolve().parents[3]
    candidates.append(project_root / "agent-windows")
    if getattr(sys, "frozen", False):
        exe_dir = Path(sys.executable).resolve().parent
        candidates.append(exe_dir.parent / "agent-windows")
        candidates.append(exe_dir / "agent-windows")
    for cand in candidates:
        if (cand / "data" / "nemesis_agent.db").exists() or (cand / "config.json").exists():
            return cand
    return None
