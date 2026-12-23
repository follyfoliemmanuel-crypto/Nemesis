from __future__ import annotations

from typing import Any, Dict, List, Optional

from nemesis.admin.service import AdminService
from nemesis.identity.auth import AuthError, AuthService
from nemesis.identity.policy import AuthenticationRequired, PolicyError


class AdminBridge:
    """Pont NEMESIS ADMIN : authentification forte et opérations d'administration.

    - Le jeton de session est conservé exclusivement côté Python (`__token`) et lié à ce pont
      (une seule fenêtre ADMIN à la fois). Il n'est jamais renvoyé à l'interface.
    - Aucun paramètre `role`, `user_id` ou `token` n'est accepté depuis JavaScript : les signatures
      sont explicites et la capacité est vérifiée côté Python par `AuthService.require()`.
    - Toute capacité sensible exige une ré-authentification récente (mot de passe + TOTP).
    """

    def __init__(self, core: Any, *, admin: Optional[AdminService] = None) -> None:
        self._core = core
        self._service = admin if admin is not None else AdminService(core)
        self.__token: Optional[str] = None
        self._bound_window: Any = None

    # ------------------------------------------------------------------ interne
    @property
    def _auth(self) -> AuthService:
        return self._core.auth_service()

    def _bind_window(self, window: Any) -> None:
        """Lie la session à la fenêtre : fermeture ET masquage (tray) verrouillent la session ADMIN.

        Un pont ADMIN ne peut être lié qu'à une seule fenêtre : toute tentative de liaison à une
        autre fenêtre est refusée (aucun partage de session entre fenêtres).
        """
        if window is None:
            raise ValueError("Fenêtre invalide.")
        if self._bound_window is not None:
            if self._bound_window is window:
                return
            raise RuntimeError("Ce pont ADMIN est déjà lié à une autre fenêtre.")
        self._bound_window = window
        try:
            events = getattr(window, "events", None)
            closing = getattr(events, "closing", None)
            if closing is not None:
                def _on_closing(*_args: Any, **_kwargs: Any) -> None:
                    # Retourne None : le verrouillage ne doit pas annuler la fermeture/masquage.
                    try:
                        self.lock()
                    except Exception:
                        pass
                    return None

                closing += _on_closing
            closed = getattr(events, "closed", None)
            if closed is not None:
                closed += self.lock
        except Exception:
            self._bound_window = None
            raise

    def _require_token(self) -> str:
        if not self.__token:
            raise AuthenticationRequired("Authentification administrateur requise.")
        return self.__token

    def _clear_session(self) -> None:
        token = self.__token
        self.__token = None
        if token:
            try:
                self._auth.logout(token)
            except Exception:
                pass

    def _call(self, method: str, *args: Any, **kwargs: Any) -> Dict[str, Any]:
        token = self._require_token()
        try:
            return getattr(self._service, method)(token, *args, **kwargs)
        except AuthenticationRequired:
            # Session expirée/invalide : on oublie le jeton local.
            self.__token = None
            raise

    # ------------------------------------------------------------------ fenêtre / session
    def lock(self) -> Dict[str, Any]:
        """Verrouille la session ADMIN (révocation côté CORE + oubli du jeton local)."""
        token = self.__token
        if token:
            ctx = None
            try:
                ctx = self._auth.sessions.get(token, touch=False)
            except Exception:
                ctx = None
            try:
                self._auth.logout(token)
            except Exception:
                pass
            if ctx is not None:
                try:
                    self._auth.audit.log(
                        ctx.user_id,
                        ctx.username,
                        "admin.locked",
                        target=ctx.username,
                        result="ok",
                    )
                except Exception:
                    pass
            self.__token = None
        return {"ok": True, "authenticated": False}

    def runtime_info(self) -> Dict[str, Any]:
        return {"ok": True, **self._service.runtime_info()}

    def enrollment_status(self) -> Dict[str, Any]:
        configured = self._core.owner_configured()
        return {
            "ok": True,
            "owner_configured": configured,
            "requires_enrollment": not configured,
            "authenticated": bool(self.__token),
        }

    def begin_enrollment(self, username: str, password: str, display_name: str = "") -> Dict[str, Any]:
        result = self._auth.begin_owner_enrollment(
            str(username or ""), str(password or ""), str(display_name or "")
        )
        # Un nouvel enrôlement invalide toute session existante côté CORE.
        self.__token = None
        # Secret TOTP et codes de récupération affichés une seule fois, jamais journalisés.
        out = dict(result)
        out["ok"] = True
        return out

    def confirm_enrollment(self, totp_code: str) -> Dict[str, Any]:
        result = self._auth.confirm_owner_enrollment(str(totp_code or ""))
        return {"ok": True, **result}

    def login(self, username: str, password: str, totp_code: Optional[str] = None) -> Dict[str, Any]:
        if self.__token:
            self.lock()
        result = self._auth.login(str(username or ""), str(password or ""), totp_code)
        token = result["token"]
        self.__token = token
        session = result.get("session") or {}
        # Le jeton n'est jamais renvoyé à l'interface.
        return {
            "ok": True,
            "user": session.get("user"),
            "session": session.get("session"),
        }

    def logout(self) -> Dict[str, Any]:
        if self.__token:
            self._clear_session()
        return {"ok": True, "authenticated": False}

    def session_status(self) -> Dict[str, Any]:
        if not self.__token:
            return {"ok": True, "authenticated": False, "owner_configured": self._core.owner_configured()}
        try:
            # Lecture non tactile : le polling d'interface ne doit pas prolonger le délai d'inactivité.
            info = self._auth.session_info(self.__token, touch=False)
        except (AuthenticationRequired, PolicyError, AuthError):
            self.__token = None
            return {"ok": True, "authenticated": False, "owner_configured": self._core.owner_configured()}
        session = info.get("session") or {}
        now = self._auth.now()
        reauth_at = float(session.get("reauthenticated_at") or 0)
        return {
            "ok": True,
            "authenticated": True,
            "owner_configured": True,
            "user": info.get("user"),
            "session": session,
            "reauth_window_seconds": int(self._auth.reauth_window),
            "reauth_required": (now - reauth_at) > self._auth.reauth_window,
        }

    def reauthenticate(self, password: str, totp_code: Optional[str] = None) -> Dict[str, Any]:
        token = self._require_token()
        result = self._auth.reauthenticate(token, str(password or ""), totp_code)
        return {
            "ok": True,
            "user": result.get("user"),
            "session": result.get("session"),
        }

    def change_password(
        self,
        current_password: str,
        new_password: str,
        totp_code: Optional[str] = None,
    ) -> Dict[str, Any]:
        token = self._require_token()
        result = self._auth.change_password(
            token, str(current_password or ""), str(new_password or ""), totp_code
        )
        # Toutes les sessions sont révoquées par le CORE.
        self.__token = None
        return {"ok": True, "sessions_revoked": result.get("sessions_revoked", 0), "authenticated": False}

    def recover(self, recovery_code: str, new_password: str) -> Dict[str, Any]:
        # Réinitialisation hors session : en cas de succès, toutes les sessions sont révoquées.
        result = self._auth.recover_owner(str(recovery_code or ""), str(new_password or ""))
        self.__token = None
        out = dict(result)
        out["ok"] = True
        out["authenticated"] = False
        return out

    # ------------------------------------------------------------------ profils locaux (admin.users)
    def list_profiles(self) -> Dict[str, Any]:
        return self._call("list_profiles")

    def create_profile(self, profile_id: str, display_name: Optional[str] = None) -> Dict[str, Any]:
        return self._call("create_profile", profile_id, display_name)

    def rename_profile(self, profile_id: str, display_name: str) -> Dict[str, Any]:
        return self._call("rename_profile", profile_id, display_name)

    def delete_profile(self, profile_id: str) -> Dict[str, Any]:
        return self._call("delete_profile", profile_id)

    # ------------------------------------------------------------------ permissions / plafonds (admin.roles)
    def list_profile_permissions(self, profile_id: str) -> Dict[str, Any]:
        return self._call("list_profile_permissions", profile_id)

    def set_profile_permission(
        self,
        profile_id: str,
        capability: str,
        mode: str,
        scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        return self._call("set_profile_permission", profile_id, capability, mode, scopes)

    def get_ceilings(self) -> Dict[str, Any]:
        return self._call("get_ceilings")

    def set_permission_ceiling(
        self,
        capability: str,
        mode: str,
        scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        return self._call("set_permission_ceiling", capability, mode, scopes)

    def clear_permission_ceiling(self, capability: str) -> Dict[str, Any]:
        return self._call("clear_permission_ceiling", capability)

    # ------------------------------------------------------------------ IA (admin.ai)
    def ai_status(self) -> Dict[str, Any]:
        return self._call("ai_status")

    def ai_update_provider(self, provider: str, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("ai_update_provider", provider, data)

    def ai_set_default_provider(self, provider: str) -> Dict[str, Any]:
        return self._call("ai_set_default_provider", provider)

    def ai_set_key(self, provider: str, api_key: str) -> Dict[str, Any]:
        return self._call("ai_set_key", provider, api_key)

    def ai_delete_key(self, provider: str) -> Dict[str, Any]:
        return self._call("ai_delete_key", provider)

    def ai_set_quotas(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("ai_set_quotas", data)

    def ai_probe(self, provider: Optional[str] = None) -> Dict[str, Any]:
        return self._call("ai_probe", provider)

    def ai_metrics(self, errors_limit: int = 30) -> Dict[str, Any]:
        return self._call("ai_metrics", errors_limit)

    def ai_reset_metrics(self) -> Dict[str, Any]:
        return self._call("ai_reset_metrics")

    # ------------------------------------------------------------------ services (admin.services)
    def services_status(self) -> Dict[str, Any]:
        return self._call("services_status")

    def update_services(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("update_services", data)

    # ------------------------------------------------------------------ secrets (admin.secrets, écriture seule)
    def list_secrets(self) -> Dict[str, Any]:
        return self._call("list_secrets")

    def set_secret(self, name: str, value: str) -> Dict[str, Any]:
        return self._call("set_secret", name, value)

    def delete_secret(self, name: str) -> Dict[str, Any]:
        return self._call("delete_secret", name)

    # ------------------------------------------------------------------ modules / drapeaux / extensions
    def list_modules(self) -> Dict[str, Any]:
        return self._call("list_modules")

    def set_module_enabled(self, module_id: str, enabled: bool) -> Dict[str, Any]:
        return self._call("set_module_enabled", module_id, enabled)

    def list_flags(self) -> Dict[str, Any]:
        return self._call("list_flags")

    def set_flag(self, name: str, enabled: bool) -> Dict[str, Any]:
        return self._call("set_flag", name, enabled)

    def list_extensions(self) -> Dict[str, Any]:
        return self._call("list_extensions")

    def save_extension(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("save_extension", data)

    def delete_extension(self, ext_id: str) -> Dict[str, Any]:
        return self._call("delete_extension", ext_id)

    # ------------------------------------------------------------------ journaux / audit
    def list_audit(self, limit: int = 100) -> Dict[str, Any]:
        return self._call("list_audit", limit)

    def list_technical_logs(self, limit: int = 200, source: str = "core") -> Dict[str, Any]:
        return self._call("list_technical_logs", limit, source)

    # ------------------------------------------------------------------ métriques
    def metrics_overview(self) -> Dict[str, Any]:
        return self._call("metrics_overview")

    # ------------------------------------------------------------------ base de données (admin.database)
    def database_status(self) -> Dict[str, Any]:
        return self._call("database_status")

    def database_integrity(self) -> Dict[str, Any]:
        return self._call("database_integrity")

    def database_backup(self) -> Dict[str, Any]:
        return self._call("database_backup")

    def database_vacuum(self) -> Dict[str, Any]:
        return self._call("database_vacuum")

    def database_export(self) -> Dict[str, Any]:
        return self._call("database_export")

    def database_tables(self) -> Dict[str, Any]:
        return self._call("database_tables")

    def database_rows(self, table: str, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
        return self._call("database_rows", table, limit, offset)

    def import_legacy_agent(self, profile_id: Optional[str] = None, legacy_dir: Optional[str] = None) -> Dict[str, Any]:
        return self._call("import_legacy_agent", profile_id, legacy_dir) if profile_id is not None else self._call(
            "import_legacy_agent", legacy_dir=legacy_dir
        )

    # ------------------------------------------------------------------ paramètres globaux (admin.settings)
    def get_global_settings(self) -> Dict[str, Any]:
        return self._call("get_global_settings")

    def update_global_settings(self, data: Dict[str, Any]) -> Dict[str, Any]:
        return self._call("update_global_settings", data)

    # ------------------------------------------------------------------ mises à jour (admin.updates)
    def updates_status(self) -> Dict[str, Any]:
        return self._call("updates_status")

    def check_updates(self) -> Dict[str, Any]:
        return self._call("check_updates")

    def download_update(self, sha256: str = "") -> Dict[str, Any]:
        return self._call("download_update", sha256)
