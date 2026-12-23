from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from nemesis.core.paths import (
    DEFAULT_PROFILE_ID,
    PROFILE_ID_RE,
    profile_dir,
    profiles_dir,
)


class ProfileError(ValueError):
    """Erreur de gestion d'un profil local (sans lien avec une authentification)."""


@dataclass(frozen=True)
class LocalProfile:
    """Profil local : simple conteneur de données, sans compte, sans mot de passe, sans secret d'auth."""

    id: str
    display_name: str
    path: Path


def validate_profile_id(profile_id: str) -> str:
    clean = str(profile_id or "").strip()
    if not PROFILE_ID_RE.match(clean):
        raise ProfileError(
            "Identifiant de profil invalide (lettres minuscules non accentuées, chiffres, "
            "tiret ou underscore, 1 à 32 caractères)."
        )
    return clean


def _fallback_name(profile_id: str) -> str:
    return "Profil local" if profile_id == DEFAULT_PROFILE_ID else profile_id


def _clean_display_name(display_name: Optional[str], profile_id: str) -> str:
    clean = " ".join(str(display_name or "").split())[:64]
    return clean or _fallback_name(profile_id)


def _metadata_path(path: Path) -> Path:
    return path / "profile.json"


def _write_metadata(path: Path, profile_id: str, display_name: str) -> None:
    meta = _metadata_path(path)
    tmp = path / "profile.json.tmp"
    payload = {"version": 1, "id": profile_id, "kind": "local", "display_name": display_name}
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, meta)


def _read_profile(path: Path, profile_id: str) -> LocalProfile:
    display_name = _fallback_name(profile_id)
    meta = _metadata_path(path)
    if meta.is_file():
        try:
            raw = json.loads(meta.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("display_name"), str):
                display_name = _clean_display_name(raw["display_name"], profile_id)
        except (OSError, ValueError):
            display_name = _fallback_name(profile_id)
    return LocalProfile(id=profile_id, display_name=display_name, path=path)


def ensure_profile(
    root: Optional[Path],
    profile_id: str = DEFAULT_PROFILE_ID,
    display_name: Optional[str] = None,
) -> LocalProfile:
    """Crée le profil local s'il n'existe pas (aucune donnée d'authentification n'est écrite)."""
    clean = validate_profile_id(profile_id)
    path = profile_dir(clean, root)
    path.mkdir(parents=True, exist_ok=True)
    meta = _metadata_path(path)
    if not meta.is_file():
        _write_metadata(path, clean, _clean_display_name(display_name, clean))
    return _read_profile(path, clean)


def list_profiles(root: Optional[Path] = None) -> List[LocalProfile]:
    base = profiles_dir(root)
    if not base.is_dir():
        return []
    found: List[LocalProfile] = []
    for entry in sorted(base.iterdir(), key=lambda item: item.name):
        if entry.is_dir() and PROFILE_ID_RE.match(entry.name):
            found.append(_read_profile(entry, entry.name))
    found.sort(key=lambda item: (0 if item.id == DEFAULT_PROFILE_ID else 1, item.id))
    return found


def create_profile(
    root: Optional[Path],
    profile_id: str,
    display_name: Optional[str] = None,
) -> LocalProfile:
    """Crée un profil local supplémentaire, sélectionnable sans aucune connexion."""
    clean = validate_profile_id(profile_id)
    path = profile_dir(clean, root)
    if path.exists():
        raise ProfileError("Ce profil local existe déjà.")
    return ensure_profile(root, clean, display_name)


def rename_profile(root: Optional[Path], profile_id: str, display_name: str) -> LocalProfile:
    clean = validate_profile_id(profile_id)
    path = profile_dir(clean, root)
    if not path.is_dir():
        raise ProfileError("Profil local introuvable.")
    label = " ".join(str(display_name or "").split())[:64]
    if not label:
        raise ProfileError("Nom d'affichage requis.")
    _write_metadata(path, clean, label)
    return _read_profile(path, clean)


def delete_profile(root: Optional[Path], profile_id: str, *, allow_default: bool = False) -> None:
    """Supprime un profil local secondaire. Le profil « local » par défaut est protégé."""
    clean = validate_profile_id(profile_id)
    if clean == DEFAULT_PROFILE_ID and not allow_default:
        raise ProfileError("Le profil local par défaut ne peut pas être supprimé.")
    path = profile_dir(clean, root)
    if not path.is_dir():
        raise ProfileError("Profil local introuvable.")
    base = profiles_dir(root).resolve()
    resolved = path.resolve()
    if resolved.parent != base:
        raise ProfileError("Chemin de profil hors de la racine des profils.")
    shutil.rmtree(path)
