from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any, Dict, Optional

from nemesis.api.service import NemesisService
from nemesis.core.paths import DEFAULT_PROFILE_ID
from nemesis.runtime.profiles import LocalProfile, ensure_profile

if TYPE_CHECKING:
    from nemesis.runtime.core_runtime import CoreRuntime


class UserRuntime:
    """Runtime NEMESIS USER d'un profil local.

    - Démarrage direct : aucun compte, aucun mot de passe, aucune session.
    - Chaque profil possède ses propres `config.json`, `data/nemesis.db`, `secrets.json`, logs.
    - Les plafonds globaux gérés par l'administration sont appliqués côté Python (lecture seule).
    """

    def __init__(
        self,
        core: "CoreRuntime",
        profile_id: str = DEFAULT_PROFILE_ID,
        *,
        start: bool = True,
    ) -> None:
        self.core = core
        self.profile: LocalProfile = ensure_profile(core.root, profile_id)
        self._lock = threading.RLock()
        self._started = False
        self._closed = False
        self.service = NemesisService(
            self.profile.path,
            auto_legacy=False,
            ceilings_provider=core.ceilings_provider,
            ai_gateway=core.ai_gateway(),
            profile_id=self.profile.id,
            update_settings_provider=lambda: core.global_config().load().get("services") or {},
            cloud_secrets=core.secrets_store(),
        )
        if start:
            self.start()

    @property
    def profile_id(self) -> str:
        return self.profile.id

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self._closed:
                raise RuntimeError("Runtime USER déjà arrêté.")
            if not self._started:
                self.service.start()
                self._started = True
        return {"profile_id": self.profile.id, "started": True}

    def refresh_ceilings(self) -> Dict[str, str]:
        """Recharge les plafonds globaux (après une modification côté ADMIN)."""
        return self.core.refresh_ceilings()

    def stop(self) -> None:
        with self._lock:
            if self._closed:
                return
            self._closed = True
            try:
                self.service.stop()
            finally:
                self._started = False

    def close(self) -> None:
        self.stop()
