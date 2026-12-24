"""Système de vérification et de gestion des mises à jour NEMESIS.

Fournit une détection automatique des mises à jour, des notifications
et une gestion sécurisée des téléchargements, le tout en respectant
l'architecture local-first de NEMESIS.

Aucune donnée utilisateur n'est transmise sans consentement explicite.
Aucune mise à jour n'est installée sans autorisation utilisateur.
"""

from __future__ import annotations

import json
import os
import re
import sys
import hashlib
import subprocess
import tempfile
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

# ──────────────────────────────────────────────────────────────────────
# Configuration
# ──────────────────────────────────────────────────────────────────────

# URL de l'API de vérification des mises à jour (Cloudflare Workers)
# Au repos : point vers une configuration par défaut. Sur production,
# cette URL est remplacée par la valeur configurée par l'administrateur.
DEFAULT_UPDATE_API = "https://nemesis-api.ne.mes/api/updates/check"

# Intervalle de vérification (en secondes). Vérification uniquement au
# démarrage et toutes les 24h thereafter.
CHECK_INTERVAL_SECONDS = 24 * 60 * 60

# Téléchargement timeout (secondes)
DOWNLOAD_TIMEOUT = 300

# Répertoire temporaire pour les téléchargements
TEMP_DIR = Path(tempfile.gettempdir()) / "nemesis_updates"


# ──────────────────────────────────────────────────────────────────────
# Types
# ──────────────────────────────────────────────────────────────────────

class UpdateInfo(Dict[str, Any]):
    """Métadonnées d'une mise à jour disponible."""
    pass


class UpdateResult:
    """Résultat d'une opération de vérification/mise à jour."""

    class Status:
        NO_UPDATE = "no_update"
        UPDATE_AVAILABLE = "update_available"
        ERROR = "error"
        DEFERRED = "deferred"

    def __init__(
        self,
        status: Status,
        current_version: str,
        latest_version: Optional[str] = None,
        update_info: Optional[UpdateInfo] = None,
        error_message: Optional[str] = None,
    ):
        self.status = status
        self.current_version = current_version
        self.latest_version = latest_version
        self.update_info = update_info or {}
        self.error_message = error_message


# ──────────────────────────────────────────────────────────────────────
# Utilitaires
# ──────────────────────────────────────────────────────────────────────

def _safe_int(value: Any, default: int = 0) -> int:
    """Convertit safely en entier."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _compute_sha256(filepath: Path) -> Optional[str]:
    """Calcule l'empreinte SHA256 d'un fichier."""
    try:
        if not filepath.is_file():
            return None
        sha256 = hashlib.sha256()
        with filepath.open("rb") as f:
            for chunk in iter(lambda: f.read(8192), b""):
                sha256.update(chunk)
        return sha256.hexdigest()
    except OSError:
        return None


def _ensure_temp_dir() -> None:
    """S'assure que le répertoire de téléchargement existe."""
    try:
        TEMP_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass


# ──────────────────────────────────────────────────────────────────────
# API Check
# ──────────────────────────────────────────────────────────────────────

def check_for_update(
    api_url: str = DEFAULT_UPDATE_API,
    timeout: int = DOWNLOAD_TIMEOUT,
) -> UpdateResult:
    """Vérifie si une nouvelle version de NEMESIS est disponible.

    Interroge l'API centrale de mise à jour et compare la version
    installée avec la dernière version disponible.

    Returns:
        UpdateResult: Statut de la vérification avec les détails.
    """
    # Extrait la version actuelle de l'application
    current_version = _get_current_version()
    if not current_version:
        return UpdateResult(
            status=UpdateResult.Status.ERROR,
            current_version="0.0.0",
            error_message="Impossible de déterminer la version actuelle.",
        )

    # Prépare la requête API
    request_url = f"{api_url}?current_version={current_version}"

    try:
        req = urllib.request.Request(request_url)
        req.add_header("User-Agent", "Nemesis-Update-Checker/1.0")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            data = json.loads(raw)

        # Valide la structure de réponse
        if not isinstance(data, dict):
            return UpdateResult(
                status=UpdateResult.Status.ERROR,
                current_version=current_version,
                error_message="Réponse API invalide : expected object.",
            )

        # Extrait les champs requis
        latest = data.get("latest_version")
        severity = data.get("severity", "low")
        changelog = data.get("changelog", "")
        release_date = data.get("release_date", "")
        forced = data.get("forced", False)

        if not latest:
            return UpdateResult(
                status=UpdateResult.Status.NO_UPDATE,
                current_version=current_version,
                latest_version=current_version,
            )

        # Vérifie si la nouvelle version est supérieure
        try:
            current_parts = [int(p) for p in current_version.split(".")]
            latest_parts = [int(p) for p in latest.split(".")]
        except ValueError:
            # Fallback : comparaison string si pas des nombres
            latest_parts = [current_version]
            latest = current_version

        # Compare versionnement majeur mineur correctif
        is_newer = latest_parts > current_parts

        if not is_newer:
            return UpdateResult(
                status=UpdateResult.Status.NO_UPDATE,
                current_version=current_version,
                latest_version=latest,
            )

        # Construire les infos de mise à jour
        update_info: UpdateInfo = {
            "latest_version": latest,
            "severity": severity,
            "changelog": changelog or "Aucune description fournie.",
            "release_date": release_date,
            "forced": forced,
        }

        return UpdateResult(
            status=UpdateResult.Status.UPDATE_AVAILABLE,
            current_version=current_version,
            latest_version=latest,
            update_info=update_info,
        )

    except urllib.error.URLError as e:
        # Erreur réseau - ne pas bloquer l'application
        return UpdateResult(
            status=UpdateResult.Status.ERROR,
            current_version=current_version,
            error_message=f"Impossible de joindre le service de mise à jour : {str(e)}",
        )
    except json.JSONDecodeError as e:
        return UpdateResult(
            status=UpdateResult.Status.ERROR,
            current_version=current_version,
            error_message=f"Erreur de décodage JSON réponse : {str(e)}",
        )
    except Exception as e:
        return UpdateResult(
            status=UpdateResult.Status.ERROR,
            current_version=current_version,
            error_message=f"Erreur inattendue lors de la vérification : {str(e)}",
        )


def _get_current_version() -> Optional[str]:
    """Extrait la version actuelle de l'application Nemesis."""
    try:
        import nemesis
        return getattr(nemesis, "__version__", None)
    except Exception:
        pass

    # Fallback : lecture du fichier version_info.txt
    version_file = Path("C:\\Users\\DELL\\Desktop\\MON ROBOT\\desktop\\packaging\\version_info.txt")
    if version_file.is_file():
        try:
            content = version_file.read_text(encoding="utf-8")
            m = re.search(r"FileVersion,\s*['\"]([^'"]+)['\"]", content)
            if m:
                return m.group(1)
        except OSError:
            pass

    return None


# ──────────────────────────────────────────────────────────────────────
# Téléchargement et installation
# ──────────────────────────────────────────────────────────────────────

def download_update(
    url: str,
    target_path: Path,
    expected_sha256: Optional[str] = None,
) -> Tuple[bool, Optional[Path], Optional[str]]:
    """Télécharge un fichier de mise à jour avec vérification d'intégrité.

    Args:
        url: URL du fichier à télécharger
        target_path: Chemin où enregistrer le fichier
        expected_sha256: Empreinte SHA256 attendue (optionnelle)

    Returns:
        Tuple de (succès, chemin_fichier, message_erreur)
    """
    _ensure_temp_dir()

    try:
        target_path = target_path.resolve()
        target_path.parent.mkdir(parents=True, exist_ok=True)

        # Téléchargement
        urllib.request.urlretrieve(url, target_path, reporthook=None)

        # Vérification SHA256 si fournie
        if expected_sha256:
            actual_sha256 = _compute_sha256(target_path)
            if actual_sha256 and actual_sha256.lower() != expected_sha256.lower():
                # Supprime le fichier corrompu
                try:
                    target_path.unlink()
                except OSError:
                    pass
                return False, None, "Échec de la vérification d'intégrité SHA256."

        return True, target_path, None

    except urllib.error.URLError as e:
        # Nettoyage en cas d'échec
        try:
            if target_path.is_file():
                target_path.unlink()
        except OSError:
            pass
        return False, None, f"Erreur de réseau lors du téléchargement : {str(e)}"
    except OSError as e:
        return False, None, f"Erreur système lors du téléchargement : {str(e)}"


# ──────────────────────────────────────────────────────────────────────
# Planification (simplifiée)
# ──────────────────────────────────────────────────────────────────────

class UpdateScheduler:
    """Gestionnaire simple de planification de vérification."""

    def __init__(self, last_check_file: Path) -> None:
        self.last_check_file = last_check_file

    def _get_last_check(self) -> Optional[datetime]:
        try:
            content = self.last_check_file.read_text(encoding="utf-8")
            return datetime.fromisoformat(content.strip())
        except (OSError, ValueError):
            return None

    def _set_last_check(self, dt: datetime) -> None:
        try:
            self.last_check_file.write_text(dt.isoformat(), encoding="utf-8")
        except OSError:
            pass

    def should_check(self) -> bool:
        """Retourne True si suffisamment de temps s'est écoulé depuis la dernière vérification."""
        last = self._get_last_check()
        if last is None:
            return True  # Première vérification

        elapsed = datetime.now(timezone.utc) - last
        return elapsed.total_seconds() >= CHECK_INTERVAL_SECONDS

    def record_check(self) -> None:
        """Enregistre l'heure de la dernière vérification."""
        self._set_last_check(datetime.now(timezone.utc))


# ──────────────────────────────────────────────────────────────────────
# Intégration dans l'application
# ──────────────────────────────────────────────────────────────────────

def run_update_check(
    api_url: Optional[str] = None,
    persist_result: bool = True,
) -> UpdateResult:
    """Point d'entrée unique pour la vérification des mises à jour.

    Effectue la vérification et, si souhaité, enregistre le moment
    de la vérification pour le prochain intervalle.

    Args:
        api_url: URL de l'API de vérification (optionnel, utilise la par défaut)
        persist_result: Si True, enregistre l'heure de vérification

    Returns:
        UpdateResult: Résultat de la vérification
    """
    result = check_for_update(api_url=api_url or DEFAULT_UPDATE_API)

    if persist_result:
        try:
            last_check_file = Path("C:\\Users\\DELL\\Desktop\\MON ROBOT\\desktop\\.nemesis_update_lastcheck")
            scheduler = UpdateScheduler(last_check_file)
            scheduler.record_check()
        except Exception:
            # Échec non bloquant de l'enregistrement
            pass

    return result


# ──────────────────────────────────────────────────────────────────────
# Version actuelle extraction utilitaire
# ──────────────────────────────────────────────────────────────────────

def get_installed_version() -> str:
    """Retourne la version actuellement installée de NEMESIS."""
    return _get_current_version() or "0.0.0"