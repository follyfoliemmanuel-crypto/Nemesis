from __future__ import annotations

import json
import os
import subprocess
import sys
from typing import Any, Dict, List, Optional

from nemesis.ai.providers import AIError
from nemesis.core import notifications as notifications_module
from nemesis.core.paths import DEFAULT_PROFILE_ID

# Clés de configuration personnelle exposées à NEMESIS USER (jamais de fournisseur/clé/URL).
_USER_CONFIG_KEYS = (
    "version",
    "assistant_name",
    "onboarding_completed",
    "theme",
    "watched_folders",
    "categories",
    "clean_names",
    "detect_duplicates",
    "dry_run_default",
    "auto_organize",
    "ignored_extensions",
    "ignored_prefixes",
    "autostart",
    "watcher_events",
)
_USER_SETTINGS_KEYS = frozenset(
    {
        "assistant_name",
        "theme",
        "watched_folders",
        "auto_organize",
        "clean_names",
        "detect_duplicates",
        "dry_run_default",
        "watched_events",
        "autostart",
    }
)
_ONBOARDING_KEYS = (
    "watched_folders",
    "assistant_name",
    "theme",
    "auto_organize",
    "autostart",
    "watched_events",
    "ai_consent",
    "ai_memory",
)
_AI_PREF_KEYS = frozenset({"consent", "memory_enabled"})
_AI_STATUS_KEYS = (
    "provider",
    "provider_label",
    "available",
    "reason",
    "message",
    "external",
    "consent_acknowledged",
    "needs_consent",
    "memory_enabled",
    "disclosure",
    "permission_mode",
)
_GENERIC_AI_ERROR = "Le service d'intelligence artificielle est temporairement indisponible."


def _json_clone(value: Any) -> Any:
    return json.loads(json.dumps(value, ensure_ascii=False, default=str))


class UserBridge:
    """Pont NEMESIS USER à liste blanche explicite (aucune méthode d'administration).

    - Aucune authentification, aucun compte, aucun jeton.
    - N'expose ni `core/core.db`, ni secrets, ni configuration des fournisseurs IA/services.
    - L'IA passe exclusivement par la passerelle globale du CORE ; les erreurs sont structurées
      (`{ok: false, error}`) sans exception non gérée.
    """

    def __init__(self, service: Any, core: Any = None) -> None:
        self._service = service
        self._core = core
        self._window: Any = None

    # ------------------------------------------------------------------ interne
    def _bind_window(self, window: Any) -> None:
        self._window = window
        self._service.set_window(window)

    @staticmethod
    def _sanitize_config(config: Any) -> Dict[str, Any]:
        raw = config if isinstance(config, dict) else {}
        out: Dict[str, Any] = {}
        for key in _USER_CONFIG_KEYS:
            if key in raw:
                out[key] = _json_clone(raw[key])
        ai = raw.get("ai") if isinstance(raw.get("ai"), dict) else {}
        out["ai"] = {
            "consent_acknowledged": bool(ai.get("consent_acknowledged", False)),
            "memory_enabled": bool(ai.get("memory_enabled", False)),
        }
        return out

    def _sanitize_state(self, state: Any) -> Dict[str, Any]:
        out = _json_clone(state) if isinstance(state, dict) else {}
        out["config"] = self._sanitize_config(out.get("config"))
        if isinstance(out.get("app"), dict):
            app = out["app"]
            out["app"] = {
                "name": app.get("name"),
                "version": app.get("version"),
                "data_dir": app.get("data_dir"),
                "platform": app.get("platform"),
            }
        return out

    def _sanitize_ai_status(self, status: Any) -> Dict[str, Any]:
        raw = status if isinstance(status, dict) else {}
        out = {key: raw.get(key) for key in _AI_STATUS_KEYS}
        out["available"] = bool(raw.get("available", False))
        out["external"] = bool(raw.get("external", False))
        out["consent_acknowledged"] = bool(raw.get("consent_acknowledged", False))
        out["needs_consent"] = bool(raw.get("needs_consent", False))
        out["memory_enabled"] = bool(raw.get("memory_enabled", False))
        net = raw.get("network") if isinstance(raw.get("network"), dict) else {}
        out["network"] = {"online": bool(net.get("online", False)), "mode": "connected" if net.get("online") else "local"}
        history: List[Dict[str, Any]] = []
        for item in raw.get("history") or []:
            if isinstance(item, dict) and item.get("role") in ("user", "assistant"):
                history.append(
                    {
                        "role": item.get("role"),
                        "content": item.get("content"),
                        "created_at": item.get("created_at"),
                    }
                )
        out["history"] = history
        return out

    def _sanitize_services(self, status: Any) -> Dict[str, Any]:
        raw = status if isinstance(status, dict) else {}
        cloud = raw.get("cloud") if isinstance(raw.get("cloud"), dict) else {}
        network = raw.get("network") if isinstance(raw.get("network"), dict) else {}
        online = bool((cloud.get("network") or {}).get("online", network.get("online", False)))
        cloud_available = bool(
            cloud.get("cloud_enabled")
            and cloud.get("configured")
            and cloud.get("network_permission") == "allowed"
            and online
        )
        ai = raw.get("ai") if isinstance(raw.get("ai"), dict) else {}
        update = raw.get("update") if isinstance(raw.get("update"), dict) else {}
        latest = update.get("latest") if isinstance(update.get("latest"), dict) else {}
        app = raw.get("app") if isinstance(raw.get("app"), dict) else {}
        return {
            "cloud": {"available": cloud_available, "online": online},
            "ai": {
                "available": bool(ai.get("available", False)),
                "external": bool(ai.get("external", False)),
                "provider_label": ai.get("provider_label"),
                "reason": ai.get("reason"),
                "message": ai.get("message"),
            },
            "network": {"online": bool(network.get("online", False)), "mode": "connected" if network.get("online") else "local"},
            "update": {
                "enabled": bool(update.get("enabled", False)) and update.get("permission") != "denied",
                "update_available": bool(latest.get("update_available", False)),
                "latest_version": str(latest.get("latest_version") or "").lstrip("vV") or None,
                "installable": bool(latest.get("installer")),
                "updated_from": update.get("updated_from"),
            },
            "app": {"name": app.get("name"), "version": app.get("version")},
        }

    def _sanitize_dashboard(self, dashboard: Any) -> Dict[str, Any]:
        out = _json_clone(dashboard) if isinstance(dashboard, dict) else {}
        ai = out.get("ai") if isinstance(out.get("ai"), dict) else {}
        out["ai"] = {
            "provider": ai.get("provider"),
            "provider_label": ai.get("provider_label"),
            "available": bool(ai.get("available", False)),
        }
        cloud = out.get("cloud") if isinstance(out.get("cloud"), dict) else {}
        out["cloud"] = {
            "available": bool(cloud.get("enabled") and cloud.get("configured") and cloud.get("online")),
            "online": bool(cloud.get("online", False)),
        }
        net = out.get("network") if isinstance(out.get("network"), dict) else {}
        out["network"] = {"online": bool(net.get("online", False)), "mode": "connected" if net.get("online") else "local"}
        return out

    def _sanitize_bootstrap(self, bootstrap: Any) -> Dict[str, Any]:
        out = _json_clone(bootstrap) if isinstance(bootstrap, dict) else {}
        if "dashboard" in out:
            out["dashboard"] = self._sanitize_dashboard(out.get("dashboard"))
        if "ai" in out:
            out["ai"] = self._sanitize_ai_status(out.get("ai"))
        out["config"] = self._sanitize_config(out.get("config"))
        out["services"] = self._sanitize_services(out.get("services")) if "services" in out else self._sanitize_services({})
        if isinstance(out.get("app"), dict):
            app = out["app"]
            out["app"] = {
                "name": app.get("name"),
                "version": app.get("version"),
                "data_dir": app.get("data_dir"),
                "platform": app.get("platform"),
            }
        return out

    # ------------------------------------------------------------------ état / tableau de bord
    def get_bootstrap(self) -> Dict[str, Any]:
        return self._sanitize_bootstrap(self._service.get_bootstrap())

    def get_state(self) -> Dict[str, Any]:
        return self._sanitize_state(self._service.get_state())

    def get_dashboard(self) -> Dict[str, Any]:
        return self._sanitize_dashboard(self._service.get_dashboard())

    def get_about(self) -> Dict[str, Any]:
        about = self._service.get_about()
        app = about.get("app") if isinstance(about.get("app"), dict) else {}
        return {
            "app": {
                "name": app.get("name"),
                "version": app.get("version"),
                "platform": app.get("platform"),
                "data_dir": app.get("data_dir"),
            },
            "autostart_enabled": bool(about.get("autostart_enabled", False)),
            "license": about.get("license"),
        }

    def services_status(self) -> Dict[str, Any]:
        return self._sanitize_services(self._service.services_status())

    def list_local_profiles(self) -> List[Dict[str, Any]]:
        """Profils locaux disponibles (métadonnées seulement, sans chemin ni donnée d'auth)."""
        if self._core is None:
            return []
        return [
            {"id": prof.id, "display_name": prof.display_name, "default": prof.id == DEFAULT_PROFILE_ID}
            for prof in self._core.profiles()
        ]

    # ------------------------------------------------------------------ IA (usage complet, sans configuration)
    def ai_status(self) -> Dict[str, Any]:
        return self._sanitize_ai_status(self._service.ai_status())

    def ai_set_preferences(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Préférences IA invalides.")
        unknown = sorted(set(data.keys()) - _AI_PREF_KEYS)
        if unknown:
            raise ValueError(
                "Les préférences IA personnelles se limitent au consentement et à la mémoire ; "
                "la configuration des fournisseurs est réservée à l’espace admin."
            )
        clean: Dict[str, Any] = {}
        for key in _AI_PREF_KEYS:
            if key in data:
                if not isinstance(data[key], bool):
                    raise ValueError("Les préférences IA doivent être des booléens.")
                clean[key] = data[key]
        result = self._service.ai_set_preferences(clean)
        return {"ok": True, "ai": self._sanitize_ai_status(result.get("ai"))}

    @staticmethod
    def _clean_history(history: Any) -> List[Dict[str, str]]:
        if history is None:
            return []
        if not isinstance(history, list):
            raise ValueError("Historique de conversation invalide.")
        clean: List[Dict[str, str]] = []
        for item in history[-20:]:
            if not isinstance(item, dict):
                continue
            role = item.get("role")
            content = item.get("content")
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                clean.append({"role": role, "content": content[:8000]})
        return clean

    def ai_chat(
        self,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
        explicit_consent: bool = False,
    ) -> Dict[str, Any]:
        if not isinstance(message, str) or not message.strip():
            return {"ok": False, "error": "Message vide."}
        if len(message) > 8000:
            return {"ok": False, "error": "Message trop long (8000 caractères maximum)."}
        try:
            clean_history = self._clean_history(history)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        consent = explicit_consent is True
        try:
            result = self._service.ai_chat(message, history=clean_history, explicit_consent=consent)
        except (AIError, ValueError) as exc:
            return {"ok": False, "error": str(exc) or _GENERIC_AI_ERROR}
        except Exception:
            return {"ok": False, "error": _GENERIC_AI_ERROR}
        if not isinstance(result, dict):
            return {"ok": False, "error": _GENERIC_AI_ERROR}
        return {
            "ok": True,
            "provider": result.get("provider"),
            "enabled": bool(result.get("enabled", True)),
            "content": result.get("content", ""),
            "external": bool(result.get("external", False)),
            "external_notice": result.get("external_notice", ""),
        }

    def ai_generate_rule(self, prompt: str, explicit_consent: bool = False) -> Dict[str, Any]:
        if not isinstance(prompt, str) or not prompt.strip():
            return {"ok": False, "error": "Décris la règle souhaitée."}
        if len(prompt) > 4000:
            return {"ok": False, "error": "Description trop longue (4000 caractères maximum)."}
        consent = explicit_consent is True
        try:
            result = self._service.ai_generate_rule(prompt, explicit_consent=consent)
        except (AIError, ValueError) as exc:
            return {"ok": False, "error": str(exc) or _GENERIC_AI_ERROR}
        except Exception:
            return {"ok": False, "error": _GENERIC_AI_ERROR}
        if not isinstance(result, dict):
            return {"ok": False, "error": _GENERIC_AI_ERROR}
        return {
            "ok": True,
            "provider": result.get("provider"),
            "draft": result.get("draft"),
            "raw": result.get("raw"),
            "valid": bool(result.get("valid", False)),
            "error": result.get("error"),
        }

    def ai_clear_memory(self) -> Dict[str, Any]:
        self._service.ai_clear_memory()
        return {"ok": True}

    # ------------------------------------------------------------------ paramètres personnels
    def update_settings(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Paramètres invalides.")
        unknown = sorted(set(data.keys()) - _USER_SETTINGS_KEYS)
        if unknown:
            raise ValueError(
                "Paramètre réservé ou inconnu : seuls les paramètres personnels du profil sont modifiables."
            )
        result = self._service.update_settings(dict(data))
        state = self._sanitize_state(result.get("state")) if "state" in result else None
        return {
            "ok": True,
            "config": self._sanitize_config(result.get("config")),
            "state": state,
        }

    def complete_onboarding(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Données d'assistant de configuration invalides.")
        # Les champs techniques IA (provider, modèle, clé, URL) sont ignorés côté USER.
        clean = {key: data[key] for key in _ONBOARDING_KEYS if key in data}
        return self._sanitize_bootstrap(self._service.complete_onboarding(clean))

    def reset_onboarding(self) -> Dict[str, Any]:
        return self._sanitize_bootstrap(self._service.reset_onboarding())

    def skip_onboarding(self) -> Dict[str, Any]:
        return self._sanitize_bootstrap(self._service.skip_onboarding())

    # ------------------------------------------------------------------ permissions personnelles
    def set_permission(self, capability: str, mode: str, scopes: Optional[List[str]] = None) -> Dict[str, Any]:
        if not isinstance(capability, str) or not isinstance(mode, str):
            raise ValueError("Permission invalide.")
        if scopes is not None and (
            not isinstance(scopes, list) or any(not isinstance(item, str) for item in scopes)
        ):
            raise ValueError("Portées invalides.")
        return self._service.set_permission(capability, mode, list(scopes) if scopes is not None else None)

    def list_confirmations(self, include_resolved: bool = False) -> List[Dict[str, Any]]:
        return self._service.list_confirmations(include_resolved is True)

    def resolve_confirmation(self, conf_id: str, approve: bool) -> Dict[str, Any]:
        if not isinstance(conf_id, str) or not conf_id:
            raise ValueError("Confirmation invalide.")
        return self._service.resolve_confirmation(conf_id, approve is True)

    # ------------------------------------------------------------------ assistant (demande → plan → accord)
    def assistant_prepare(
        self, text: str, folder: Optional[str] = None, timezone_name: Optional[str] = None
    ) -> Dict[str, Any]:
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Écris ta demande.")
        if len(text) > 500:
            raise ValueError("Demande trop longue (500 caractères maximum).")
        return self._service.assistant_prepare(
            text.strip(),
            folder if isinstance(folder, str) and folder else None,
            timezone_name if isinstance(timezone_name, str) and timezone_name else None,
        )

    def set_notifications(self, enabled: bool) -> Dict[str, Any]:
        return self._service.set_notifications(enabled is True)

    def test_notification(self) -> Dict[str, Any]:
        return self._service.test_notification()

    def open_windows_notifications(self) -> Dict[str, Any]:
        notifications_module.open_windows_settings()
        return {"ok": True}

    def open_admin(self) -> Dict[str, Any]:
        """Ouvre l'espace admin dans sa propre fenêtre et son propre processus.

        La commande est fixe et n'accorde aucun droit : l'espace admin exige sa propre connexion.
        """
        command = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "nemesis"]
        # PyInstaller : le nouveau processus doit être une instance indépendante.
        env = {**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"}
        try:
            subprocess.Popen([*command, "--admin"], env=env, close_fds=True)
        except OSError as exc:
            raise RuntimeError("Impossible d'ouvrir l'espace admin.") from exc
        return {"ok": True}

    def check_app_update(self) -> Dict[str, Any]:
        """Cherche une nouvelle version de NEMESIS (dépôt fixé par l'administrateur)."""
        info = self._service.check_updates()
        return {
            "ok": True,
            "update_available": bool(info.get("update_available", False)),
            "latest_version": str(info.get("latest_version") or "").lstrip("vV") or None,
        }

    def update_progress(self) -> Dict[str, Any]:
        return self._service.update_progress()

    def install_app_update(self) -> Dict[str, Any]:
        return self._service.install_update()

    def assistant_run(self, plan_id: str) -> Dict[str, Any]:
        if not isinstance(plan_id, str) or not plan_id:
            raise ValueError("Plan invalide.")
        return self._service.assistant_run(plan_id)

    # ------------------------------------------------------------------ fichiers
    def scan_folder(self, folder: Optional[str] = None) -> Dict[str, Any]:
        return self._service.scan_folder(folder if isinstance(folder, str) else None)

    def sort_folder(
        self,
        folder: Optional[str] = None,
        dry_run: bool = True,
        clean_names: Optional[bool] = None,
        detect_duplicates: Optional[bool] = None,
    ) -> Dict[str, Any]:
        return self._service.sort_folder(
            folder if isinstance(folder, str) else None,
            dry_run=dry_run is not False,
            clean_names=clean_names if isinstance(clean_names, bool) else None,
            detect_duplicates=detect_duplicates if isinstance(detect_duplicates, bool) else None,
        )

    def undo_last_batch(self, batch_id: Optional[str] = None) -> Dict[str, Any]:
        return self._service.undo_last_batch(batch_id if isinstance(batch_id, str) else None)

    def organize_file(
        self,
        file_path: str,
        destination_folder: Optional[str] = None,
        clean_names: Optional[bool] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        if not isinstance(file_path, str) or not file_path:
            raise ValueError("Chemin de fichier invalide.")
        return self._service.organize_file(
            file_path,
            destination_folder=destination_folder if isinstance(destination_folder, str) else None,
            clean_names=clean_names if isinstance(clean_names, bool) else None,
            dry_run=dry_run is True,
        )

    def move_file(self, file_path: str, destination_folder: str, dry_run: bool = False) -> Dict[str, Any]:
        if not isinstance(file_path, str) or not file_path or not isinstance(destination_folder, str) or not destination_folder:
            raise ValueError("Paramètres de déplacement invalides.")
        return self._service.move_file(file_path, destination_folder, dry_run=dry_run is True)

    def rename_file(
        self,
        file_path: str,
        new_name: Optional[str] = None,
        pattern: Optional[str] = None,
        clean_names: bool = True,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        if not isinstance(file_path, str) or not file_path:
            raise ValueError("Chemin de fichier invalide.")
        return self._service.rename_file(
            file_path,
            new_name=new_name if isinstance(new_name, str) else None,
            pattern=pattern if isinstance(pattern, str) else None,
            clean_names=clean_names is not False,
            dry_run=dry_run is True,
        )

    def process_document(self, kind: str, file_path: str) -> Dict[str, Any]:
        if not isinstance(kind, str) or not isinstance(file_path, str) or not file_path:
            raise ValueError("Paramètres de document invalides.")
        return self._service.process_document(kind, file_path)

    def list_batches(self) -> List[Dict[str, Any]]:
        return self._service.list_batches()

    def list_reports(self) -> List[Dict[str, Any]]:
        return self._service.list_reports()

    # ------------------------------------------------------------------ règles
    def list_rules(self) -> List[Dict[str, Any]]:
        return self._service.list_rules()

    def get_rule(self, rule_id: str) -> Optional[Dict[str, Any]]:
        return self._service.get_rule(rule_id)

    def create_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Règle invalide.")
        return self._service.create_rule(data)

    def update_rule(self, rule_id: str, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Règle invalide.")
        return self._service.update_rule(rule_id, data)

    def delete_rule(self, rule_id: str) -> Dict[str, Any]:
        return self._service.delete_rule(rule_id)

    def toggle_rule(self, rule_id: str, enabled: bool) -> Dict[str, Any]:
        return self._service.toggle_rule(rule_id, enabled is True)

    def run_rule(self, rule_id: str) -> Dict[str, Any]:
        return self._service.run_rule(rule_id)

    def validate_rule(self, data: Dict[str, Any]) -> Dict[str, Any]:
        if not isinstance(data, dict):
            raise ValueError("Règle invalide.")
        return self._service.validate_rule(data)

    def list_rule_runs(self, rule_id: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
        try:
            bounded = max(1, min(int(limit), 200))
        except (TypeError, ValueError):
            bounded = 50
        return self._service.list_rule_runs(rule_id if isinstance(rule_id, str) else None, bounded)

    # ------------------------------------------------------------------ activité
    def list_activity(self, limit: int = 100, level: Optional[str] = None) -> Dict[str, Any]:
        try:
            bounded = max(1, min(int(limit), 500))
        except (TypeError, ValueError):
            bounded = 100
        return self._service.list_activity(bounded, level if isinstance(level, str) else None)

    # ------------------------------------------------------------------ dialogues / dossiers locaux
    def pick_folder(self) -> Optional[str]:
        return self._service.pick_folder()

    def pick_file(self) -> Optional[str]:
        return self._service.pick_file()
