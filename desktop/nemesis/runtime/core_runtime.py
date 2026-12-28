from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Callable, Dict, List, Optional

from nemesis.ai.gateway import AIGateway
from nemesis.core.global_config import GlobalConfigStore
from nemesis.core.paths import (
    DEFAULT_PROFILE_ID,
    app_data_dir,
    core_ai_metrics_path,
    core_config_path,
    core_db_path,
    core_dir,
    core_secrets_path,
)
from nemesis.identity.auth import AuthService
from nemesis.identity.store import IdentityStore
from nemesis.runtime.migration import migrate_legacy_data
from nemesis.runtime.profiles import ensure_profile, list_profiles
from nemesis.security.dpapi import SecretStore

# Délai maximum avant qu'une limite posée dans l'espace admin s'applique à une application déjà ouverte.
CEILINGS_MAX_AGE_SECONDS = 1.0


class CoreRuntime:
    """CORE local : possède les données système/administrateur (`core/`) et les plafonds globaux.

    Ne crée `core/core.db` que lorsque l'administration est réellement utilisée : NEMESIS USER
    démarre sans authentification et sans dépendre d'un propriétaire configuré.
    """

    def __init__(
        self,
        root: Optional[Path] = None,
        *,
        auto_migrate: bool = True,
        now: Optional[Callable[[], float]] = None,
        secrets_store: Optional[object] = None,
        network_checker: Optional[Callable[[], bool]] = None,
    ) -> None:
        self.root = Path(root) if root is not None else app_data_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self.now = now
        self._lock = threading.RLock()
        self._auth: Optional[AuthService] = None
        # Coffre injectable (tests hors DPAPI) ; par défaut coffre DPAPI de `core/secrets.json`.
        self._secrets: Optional[object] = secrets_store  # type: ignore[assignment]
        self._network_checker = network_checker
        self._global_config: Optional[GlobalConfigStore] = None
        self._ai_gateway: Optional[AIGateway] = None
        self._ceilings: Dict[str, str] = {}
        self._ceilings_error: Optional[BaseException] = None
        self._ceilings_read_at = 0.0
        self.migration: Dict[str, object] = (
            migrate_legacy_data(self.root)
            if auto_migrate
            else {"migrated": False, "status": "skipped"}
        )
        self.core_dir.mkdir(parents=True, exist_ok=True)
        self.refresh_ceilings()

    # ------------------------------------------------------------------ chemins
    @property
    def core_dir(self) -> Path:
        return core_dir(self.root)

    @property
    def core_db_path(self) -> Path:
        return core_db_path(self.root)

    @property
    def core_secrets_path(self) -> Path:
        return core_secrets_path(self.root)

    @property
    def core_config_path(self) -> Path:
        return core_config_path(self.root)

    @property
    def ai_metrics_path(self) -> Path:
        return core_ai_metrics_path(self.root)

    # ------------------------------------------------------------------ configuration globale / coffre / IA
    def global_config(self) -> GlobalConfigStore:
        """Configuration globale non secrète (`core/config.json`). Lecture sans création de fichier."""
        with self._lock:
            if self._global_config is None:
                self._global_config = GlobalConfigStore(self.core_config_path)
            return self._global_config

    def secrets_store(self) -> SecretStore:
        """Coffre DPAPI partagé de `core/` (créé sur disque uniquement à l'écriture d'un secret)."""
        with self._lock:
            if self._secrets is None:
                self._secrets = SecretStore(self.core_secrets_path)
            return self._secrets

    def ai_gateway(self) -> AIGateway:
        """Passerelle IA globale partagée par tous les profils USER et le backend ADMIN."""
        with self._lock:
            if self._ai_gateway is None:
                extra = {"network_checker": self._network_checker} if self._network_checker is not None else {}
                self._ai_gateway = AIGateway(
                    self.global_config(),
                    self.secrets_store(),
                    self.ai_metrics_path,
                    now=self.now,
                    **extra,
                )
            return self._ai_gateway

    # ------------------------------------------------------------------ plafonds (lecture seule pour USER)
    def refresh_ceilings(self) -> Dict[str, str]:
        """Recharge les plafonds globaux depuis `core.db` s'il existe (sans le créer)."""
        with self._lock:
            self._ceilings_error = None
            self._ceilings_read_at = time.monotonic()
            if not self.core_db_path.is_file():
                self._ceilings = {}
                return {}
            store: Optional[IdentityStore] = None
            try:
                store = IdentityStore(self.core_db_path)
                self._ceilings = store.get_ceilings()
            except Exception as exc:  # fail-closed via ceilings_provider()
                self._ceilings = {}
                self._ceilings_error = exc
            finally:
                if store is not None:
                    store.close()
            return dict(self._ceilings)

    def ceilings_provider(self) -> Dict[str, str]:
        """Fournisseur transmis à `PermissionManager`. En cas d'erreur, lève → refus par défaut."""
        with self._lock:
            # L'espace admin tourne dans un autre processus : relire évite d'appliquer une vieille limite.
            if time.monotonic() - self._ceilings_read_at >= CEILINGS_MAX_AGE_SECONDS:
                self.refresh_ceilings()
            if self._ceilings_error is not None:
                raise RuntimeError("Plafonds globaux indisponibles.") from self._ceilings_error
            return dict(self._ceilings)

    # ------------------------------------------------------------------ administration (propriétaire)
    def owner_configured(self) -> bool:
        """Vrai si le propriétaire existe et a confirmé son TOTP. N'ouvre jamais de session USER."""
        if not self.core_db_path.is_file():
            return False
        store: Optional[IdentityStore] = None
        try:
            store = IdentityStore(self.core_db_path)
            owner = store.get_owner()
            return bool(owner and owner.get("totp_confirmed_at"))
        except Exception:
            return False
        finally:
            if store is not None:
                store.close()

    def auth_service(self) -> AuthService:
        """Service d'authentification ADMIN (crée `core.db` et le coffre DPAPI à la demande)."""
        with self._lock:
            if self._auth is None:
                self._auth = AuthService(self.core_db_path, self.secrets_store(), now=self.now)
            return self._auth

    # ------------------------------------------------------------------ profils locaux (sans connexion)
    def profiles(self) -> List[object]:
        return list_profiles(self.root)

    def ensure_profile(self, profile_id: str = DEFAULT_PROFILE_ID):
        return ensure_profile(self.root, profile_id)

    def open_profile(self, profile_id: str = DEFAULT_PROFILE_ID, *, start: bool = True):
        """Ouvre un runtime USER pour un profil local, sans aucune authentification."""
        from nemesis.runtime.user_runtime import UserRuntime

        return UserRuntime(self, profile_id, start=start)

    def close(self) -> None:
        with self._lock:
            if self._auth is not None:
                try:
                    self._auth.close()
                finally:
                    self._auth = None
