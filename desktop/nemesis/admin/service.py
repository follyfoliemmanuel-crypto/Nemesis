from __future__ import annotations

import json
import os
import re
import sqlite3
import sys
import threading
import time
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

import httpx

from nemesis import APP_NAME, __version__
from nemesis.core import updates as updates_module
from nemesis.core.db import LocalDatabase, utc_now_iso
from nemesis.core.paths import (
    DEFAULT_PROFILE_ID,
    PROFILE_ID_RE,
    core_db_path,
    core_dir,
    legacy_agent_dir,
    profile_dir,
)
from nemesis.identity.policy import (
    ADMIN_CAPABILITIES,
    SENSITIVE_CAPABILITIES,
    AuthenticationRequired,
    PolicyError,
    effective_mode,
)
from nemesis.runtime import profiles as profiles_mod
from nemesis.security.permissions import (
    CAPABILITIES,
    LOCKED_CAPABILITIES,
    MODES,
    PermissionManager,
)

# Registre honnête des 11 modules du cahier des charges (socle Lot 3 ; application CORE au Lot 5).
MODULES_REGISTRY: List[Dict[str, str]] = [
    {"id": "core", "name": "NEMESIS CORE", "status": "partiel", "description": "Identité admin, plafonds, profils locaux, runtime, migration, ponts."},
    {"id": "windows_control", "name": "Windows Control", "status": "partiel", "description": "Fichiers uniquement (tri, renommage, déplacement, undo, doublons)."},
    {"id": "document_manager", "name": "Document Manager", "status": "partiel", "description": "PDF + Excel ; Word, texte, métadonnées, recherche, OCR, conversions non commencés."},
    {"id": "pc_monitor", "name": "PC Monitor", "status": "non_commence", "description": "CPU, RAM, stockage, processus, démarrage, alertes, rapports non commencés."},
    {"id": "automation_engine", "name": "Automation Engine", "status": "partiel", "description": "Règles, cron, watchdog, idempotence ; branches, séquences, reprise non commencées."},
    {"id": "web_navigator", "name": "Web Navigator", "status": "non_commence", "description": "Recherche, lecture de pages, formulaires encadrés non commencés."},
    {"id": "dev_assistant", "name": "Dev Assistant", "status": "non_commence", "description": "Inspection de projet et diagnostic de code non commencés."},
    {"id": "memory_engine", "name": "Memory Engine", "status": "partiel", "description": "Mémoire de conversation IA par profil, effacement ; recherche/édition non commencées."},
    {"id": "media_manager", "name": "Media Manager", "status": "non_commence", "description": "Images, audio, vidéo non commencés."},
    {"id": "extension_manager", "name": "Extension Manager", "status": "socle", "description": "Registre d'extensions seulement (runtime isolé et signature = Phase 15)."},
    {"id": "security_manager", "name": "Permission & Security Manager", "status": "partiel", "description": "3 états, scopes, plafonds globaux, identité admin, sessions, audit ; révocation temporaire à compléter."},
]

_CORE_TABLE_WHITELIST: Dict[str, List[str]] = {
    "admin_owner": [
        "id", "username", "display_name", "totp_confirmed_at", "last_login_at", "created_at", "updated_at",
    ],
    "permission_ceilings": ["capability", "mode", "scopes_json", "updated_at", "updated_by"],
    "recovery_codes": ["id", "used_at", "created_at"],
    "admin_audit": ["id", "actor_id", "actor_username", "action", "target", "result", "details_json", "created_at"],
}

_SECRET_NAME_RE = re.compile(r"^[a-z][a-z0-9._-]{1,63}$")
_RESERVED_SECRET_PREFIXES = ("identity.", "ai.key.")
_FLAG_RE = re.compile(r"^[a-z][a-z0-9_.-]{1,63}$")
_EXT_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,63}$")
_VERSION_RE = re.compile(r"^\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?$")
_AGENT_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX_ERRORS = 40

_SANITIZE_PATTERNS = (
    (re.compile(r"(?i)(bearer\s+)[A-Za-z0-9._\-]+"), r"\1[masqué]"),
    (
        re.compile(
            r"(?i)((?:api[_-]?key|authorization|x-goog-api-key|token|password|passwd|secret)\s*[=:]\s*)[^\s,;]+"
        ),
        r"\1[masqué]",
    ),
    (re.compile(r"\b(?:sk|AIza|gsk_)[A-Za-z0-9_\-]{8,}\b"), "[masqué]"),
)


def sanitize_text(value: Any, limit: int = 300) -> str:
    text = str(value or "")
    for pattern, replacement in _SANITIZE_PATTERNS:
        text = pattern.sub(replacement, text)
    return text[:limit]


def _sanitize_row(row: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for key, value in row.items():
        if isinstance(value, str):
            out[key] = sanitize_text(value, 2000)
        elif value is None or isinstance(value, (bool, int, float)):
            out[key] = value
        else:
            out[key] = sanitize_text(value, 500)
    return out


def _safe_int(value: Any, default: int = 0, minimum: int = 0, maximum: int = 10**9) -> int:
    if isinstance(value, bool):
        return default
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, number))


def _validate_hub_url(raw: Any) -> str:
    clean = str(raw or "").strip().rstrip("/")
    if not clean:
        return ""
    if len(clean) > 300:
        raise ValueError("URL du hub trop longue.")
    parsed = urlparse(clean)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("URL du hub invalide (http(s) attendu).")
    if parsed.username or parsed.password:
        raise ValueError("L'URL du hub ne doit pas contenir d'identifiants.")
    return clean


class AdminService:
    """Opérations d'administration encadrées (capacités `admin.*`, sans SQL libre).

    Chaque méthode reçoit le jeton de session (détenu exclusivement par `AdminBridge` côté Python)
    et appelle `AuthService.require()` qui vérifie la session, le rôle propriétaire et, pour les
    capacités sensibles, la ré-authentification récente.
    """

    def __init__(self, core: Any, *, legacy_dir: Optional[Path] = None) -> None:
        self.core = core
        self._legacy_dir = Path(legacy_dir) if legacy_dir is not None else None
        self._lock = threading.RLock()
        self._latest_update: Optional[Dict[str, Any]] = None

    # ------------------------------------------------------------------ helpers
    @property
    def auth(self):
        return self.core.auth_service()

    @property
    def gateway(self):
        return self.core.ai_gateway()

    @property
    def global_config(self):
        return self.core.global_config()

    @property
    def secrets(self):
        return self.core.secrets_store()

    def require(self, token: Optional[str], capability: str):
        if not isinstance(token, str) or not token:
            raise AuthenticationRequired("Authentification administrateur requise.")
        return self.auth.require(token, capability)

    def _audit(
        self,
        ctx: Any,
        action: str,
        *,
        target: str = "",
        result: str = "ok",
        details: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.auth.audit.log(
            ctx.user_id,
            ctx.username,
            action,
            target=target,
            result=result,
            details=details or {},
        )

    def runtime_info(self) -> Dict[str, Any]:
        """Informations non sensibles pour l'écran d'accueil ADMIN (aucune création de base)."""
        return {
            "app": APP_NAME,
            "version": __version__,
            "capabilities": dict(ADMIN_CAPABILITIES),
            "sensitive_capabilities": sorted(SENSITIVE_CAPABILITIES),
            "owner_configured": self.core.owner_configured(),
        }

    # ------------------------------------------------------------------ profils locaux (admin.users)
    def list_profiles(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.users")
        items: List[Dict[str, Any]] = []
        for prof in self.core.profiles():
            db_path = prof.path / "data" / "nemesis.db"
            items.append(
                {
                    "id": prof.id,
                    "display_name": prof.display_name,
                    "default": prof.id == DEFAULT_PROFILE_ID,
                    "db_exists": db_path.is_file(),
                    "db_size_bytes": db_path.stat().st_size if db_path.is_file() else 0,
                }
            )
        return {"ok": True, "profiles": items}

    def create_profile(self, token: str, profile_id: str, display_name: Optional[str] = None) -> Dict[str, Any]:
        ctx = self.require(token, "admin.users")
        prof = profiles_mod.create_profile(self.core.root, str(profile_id or ""), display_name)
        self._audit(ctx, "admin.profile_created", target=prof.id, details={"profile_id": prof.id})
        return {
            "ok": True,
            "profile": {"id": prof.id, "display_name": prof.display_name, "default": prof.id == DEFAULT_PROFILE_ID},
        }

    def rename_profile(self, token: str, profile_id: str, display_name: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.users")
        prof = profiles_mod.rename_profile(self.core.root, str(profile_id or ""), str(display_name or ""))
        self._audit(ctx, "admin.profile_renamed", target=prof.id, details={"profile_id": prof.id})
        return {"ok": True, "profile": {"id": prof.id, "display_name": prof.display_name}}

    def delete_profile(self, token: str, profile_id: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.users")
        clean = profiles_mod.validate_profile_id(str(profile_id or ""))
        try:
            profiles_mod.delete_profile(self.core.root, clean)
        except OSError as exc:
            # Fichier de base encore ouvert (fenêtre USER active) : erreur claire, aucun secret exposé.
            raise profiles_mod.ProfileError(
                "Impossible de supprimer le profil : des fichiers sont encore ouverts. Fermez la fenêtre USER associée."
            ) from exc
        self._audit(ctx, "admin.profile_deleted", target=clean, details={"profile_id": clean})
        return {"ok": True, "deleted": clean}

    def _profile_permissions_payload(self, profile_id: str, ceilings: Dict[str, str]) -> Dict[str, Any]:
        clean = profiles_mod.validate_profile_id(profile_id)
        base = profile_dir(clean, self.core.root)
        if not base.is_dir():
            raise profiles_mod.ProfileError("Profil local introuvable.")
        db_path = base / "data" / "nemesis.db"
        local_rows: Dict[str, Dict[str, Any]] = {}
        if db_path.is_file():
            try:
                conn = sqlite3.connect(str(db_path), timeout=5)
                try:
                    for cap, mode, scopes_json, updated_at in conn.execute(
                        "SELECT capability, mode, scopes_json, updated_at FROM permissions"
                    ):
                        try:
                            scopes = json.loads(scopes_json or "[]")
                        except ValueError:
                            scopes = []
                        local_rows[str(cap)] = {
                            "mode": str(mode),
                            "scopes": scopes if isinstance(scopes, list) else [],
                            "updated_at": updated_at,
                        }
                finally:
                    conn.close()
            except sqlite3.Error:
                local_rows = {}
        out: List[Dict[str, Any]] = []
        for cap, meta in CAPABILITIES.items():
            local = local_rows.get(cap, {"mode": meta["default"], "scopes": [], "updated_at": None})
            ceiling = ceilings.get(cap)
            out.append(
                {
                    "capability": cap,
                    "label": meta["label"],
                    "description": meta["description"],
                    "default": meta["default"],
                    "local_mode": local["mode"],
                    "scopes": local["scopes"],
                    "updated_at": local.get("updated_at"),
                    "ceiling": ceiling,
                    "effective_mode": effective_mode(local["mode"], ceiling),
                    "locked": cap in LOCKED_CAPABILITIES,
                }
            )
        folders: List[str] = []
        try:
            raw = json.loads((base / "config.json").read_text(encoding="utf-8")).get("watched_folders")
            folders = [str(item) for item in raw] if isinstance(raw, list) else []
        except (OSError, ValueError, AttributeError):
            folders = []
        return {
            "profile_id": clean,
            "permissions": out,
            "ceilings": dict(ceilings),
            "watched_folders": folders,
        }

    def list_profile_permissions(self, token: str, profile_id: str) -> Dict[str, Any]:
        self.require(token, "admin.roles")
        ceilings = self.auth.ceilings_map()
        payload = self._profile_permissions_payload(str(profile_id or ""), ceilings)
        return {"ok": True, **payload}

    def set_profile_permission(
        self,
        token: str,
        profile_id: str,
        capability: str,
        mode: str,
        scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        ctx = self.require(token, "admin.roles")
        clean = profiles_mod.validate_profile_id(str(profile_id or ""))
        base = profile_dir(clean, self.core.root)
        if not base.is_dir():
            raise profiles_mod.ProfileError("Profil local introuvable.")
        if capability not in CAPABILITIES:
            raise ValueError(f"Permission inconnue : {capability}")
        if mode not in MODES:
            raise ValueError(f"Niveau de permission invalide : {mode}")
        if capability in LOCKED_CAPABILITIES and mode != "denied":
            raise ValueError(f"La permission '{capability}' reste verrouillée en denied.")
        ceilings = self.auth.ceilings_map()
        ceiling = ceilings.get(capability)
        rank = {"allowed": 0, "confirm": 1, "denied": 2}
        if ceiling is not None:
            if ceiling not in rank or mode not in rank or rank[mode] < rank[ceiling]:
                raise ValueError(f"La permission '{capability}' ne peut pas dépasser le plafond global ({ceiling}).")
        if scopes is not None and not isinstance(scopes, (list, tuple)):
            raise ValueError("Portées invalides.")
        db_path = base / "data" / "nemesis.db"
        db_path.parent.mkdir(parents=True, exist_ok=True)
        db = LocalDatabase(db_path)
        try:
            manager = PermissionManager(db, {}, ceilings_provider=self.core.ceilings_provider)
            manager.set(capability, mode, [str(s) for s in (scopes or [])])
        finally:
            db.close()
        self._audit(
            ctx,
            "admin.profile_permission_changed",
            target=f"{clean}:{capability}",
            details={"profile_id": clean, "capability": capability, "mode": mode},
        )
        payload = self._profile_permissions_payload(clean, ceilings)
        return {"ok": True, **payload}

    # ------------------------------------------------------------------ plafonds (admin.roles)
    def get_ceilings(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.roles")
        capabilities = [
            {
                "id": cap,
                "label": meta["label"],
                "description": meta["description"],
                "default": meta["default"],
                "locked": cap in LOCKED_CAPABILITIES,
            }
            for cap, meta in CAPABILITIES.items()
        ]
        return {
            "ok": True,
            "ceilings": self.auth.ceilings_map(),
            "capabilities": capabilities,
            "modes": list(MODES),
            "locked": list(LOCKED_CAPABILITIES),
        }

    def set_permission_ceiling(
        self,
        token: str,
        capability: str,
        mode: str,
        scopes: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        if scopes is not None and not isinstance(scopes, (list, tuple)):
            raise ValueError("Portées invalides.")
        result = self.auth.set_permission_ceiling(token, str(capability or ""), str(mode or ""), list(scopes or []))
        self.core.refresh_ceilings()
        return {"ok": True, "ceilings": result["ceilings"]}

    def clear_permission_ceiling(self, token: str, capability: str) -> Dict[str, Any]:
        result = self.auth.clear_permission_ceiling(token, str(capability or ""))
        self.core.refresh_ceilings()
        return {"ok": True, "ceilings": result["ceilings"]}

    # ------------------------------------------------------------------ IA (admin.ai)
    def ai_status(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.ai")
        return {"ok": True, "ai": self.gateway.admin_status()}

    def ai_update_provider(self, token: str, provider: str, data: Dict[str, Any]) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        if not isinstance(data, dict):
            raise ValueError("Paramètres fournisseur invalides.")
        allowed = {"enabled", "model", "models", "base_url", "ollama_url", "timeout_seconds"}
        unknown = sorted(set(data.keys()) - allowed)
        if unknown:
            raise ValueError(f"Paramètre inconnu : {', '.join(str(k) for k in unknown[:5])}")
        kwargs: Dict[str, Any] = {}
        if "enabled" in data:
            if not isinstance(data["enabled"], bool):
                raise ValueError("Le champ enabled doit être un booléen.")
            kwargs["enabled"] = data["enabled"]
        if "model" in data:
            if not isinstance(data["model"], str):
                raise ValueError("Nom de modèle invalide.")
            kwargs["model"] = data["model"]
        if "models" in data:
            models = data["models"]
            if not isinstance(models, (list, tuple)) or any(not isinstance(m, str) for m in models):
                raise ValueError("Liste de modèles invalide.")
            kwargs["models"] = list(models)
        for key in ("base_url", "ollama_url"):
            if key in data:
                if not isinstance(data[key], str):
                    raise ValueError("URL invalide.")
                if key == "ollama_url" and str(provider or "").strip().lower() != "ollama":
                    raise ValueError("ollama_url ne s'applique qu'au fournisseur Ollama.")
                kwargs[key] = data[key]
        if "timeout_seconds" in data:
            value = data["timeout_seconds"]
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError("Délai invalide (entier entre 5 et 300 secondes).")
            kwargs["timeout_seconds"] = value
        status = self.gateway.update_provider(str(provider or ""), **kwargs)
        self._audit(
            ctx,
            "admin.ai_provider_updated",
            target=str(provider or ""),
            details={"provider": str(provider or ""), "fields": sorted(kwargs.keys())},
        )
        return {"ok": True, "ai": status}

    def ai_set_default_provider(self, token: str, provider: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        status = self.gateway.set_default_provider(str(provider or "none"))
        self._audit(
            ctx,
            "admin.ai_default_provider_changed",
            target=str(provider or "none"),
            details={"provider": str(provider or "none")},
        )
        return {"ok": True, "ai": status}

    def ai_set_key(self, token: str, provider: str, api_key: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        if not isinstance(api_key, str):
            raise ValueError("Clé API invalide.")
        status = self.gateway.set_key(str(provider or ""), api_key)
        # La clé n'est jamais journalisée : seul le nom du fournisseur est tracé.
        self._audit(ctx, "admin.ai_key_updated", target=str(provider or ""), details={"provider": str(provider or "")})
        return {"ok": True, "ai": status}

    def ai_delete_key(self, token: str, provider: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        status = self.gateway.delete_key(str(provider or ""))
        self._audit(ctx, "admin.ai_key_deleted", target=str(provider or ""), details={"provider": str(provider or "")})
        return {"ok": True, "ai": status}

    def ai_set_quotas(self, token: str, data: Dict[str, Any]) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        if not isinstance(data, dict):
            raise ValueError("Quotas invalides.")
        allowed = {"global_daily", "per_profile_daily"}
        unknown = sorted(set(data.keys()) - allowed)
        if unknown:
            raise ValueError(f"Paramètre inconnu : {', '.join(str(k) for k in unknown[:5])}")
        if not data:
            raise ValueError("Aucun quota fourni.")
        status = self.gateway.set_quotas(
            global_daily=data.get("global_daily") if "global_daily" in data else None,
            per_profile_daily=data.get("per_profile_daily") if "per_profile_daily" in data else None,
        )
        self._audit(ctx, "admin.ai_quotas_updated", target="ai.quotas", details={"fields": sorted(data.keys())})
        return {"ok": True, "ai": status}

    def ai_probe(self, token: str, provider: Optional[str] = None) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        if provider is not None and not isinstance(provider, str):
            raise ValueError("Fournisseur invalide.")
        result = self.gateway.probe(provider)
        self._audit(
            ctx,
            "admin.ai_probe",
            target=str(provider or "default"),
            result="ok" if result.get("ok") else "failed",
            details={"provider": str(provider or "default"), "probe_ok": bool(result.get("ok"))},
        )
        return result

    def ai_metrics(self, token: str, errors_limit: int = 30) -> Dict[str, Any]:
        self.require(token, "admin.ai")
        limit = _safe_int(errors_limit, 30, 1, _MAX_ERRORS)
        return self.gateway.metrics_summary(errors_limit=limit)

    def ai_reset_metrics(self, token: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.ai")
        summary = self.gateway.reset_metrics()
        self._audit(ctx, "admin.ai_metrics_reset", target="ai.metrics")
        return summary

    # ------------------------------------------------------------------ services (admin.services)
    def _services_payload(self) -> Dict[str, Any]:
        cfg = self.global_config.load()
        services = deepcopy(cfg.get("services") or {})
        services.pop("cloud_consent", None)
        services["cloud_consent"] = bool((cfg.get("services") or {}).get("cloud_consent", False))
        return {
            "services": services,
            "secrets": {
                "cloud_token_saved": bool(self.secrets.get("cloud.token")),
                "cloud_hmac_saved": bool(self.secrets.get("cloud.hmac_secret")),
            },
        }

    def services_status(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.services")
        return {"ok": True, **self._services_payload()}

    def update_services(self, token: str, data: Dict[str, Any]) -> Dict[str, Any]:
        ctx = self.require(token, "admin.services")
        if not isinstance(data, dict):
            raise ValueError("Configuration des services invalide.")
        allowed = {"cloud_enabled", "hub_url", "agent_id", "check_updates", "update_repo", "consent"}
        unknown = sorted(set(data.keys()) - allowed)
        if unknown:
            raise ValueError(f"Paramètre inconnu : {', '.join(str(k) for k in unknown[:5])}")

        def _mutate(cfg: Dict[str, Any]) -> None:
            svc = cfg.setdefault("services", {})
            if "hub_url" in data:
                svc["hub_url"] = _validate_hub_url(data["hub_url"])
            if "agent_id" in data:
                clean_id = str(data["agent_id"] or "").strip()
                if not _AGENT_ID_RE.match(clean_id):
                    raise ValueError("Identifiant d'agent invalide (1 à 64 caractères : lettres, chiffres, . _ -).")
                svc["agent_id"] = clean_id
            if "update_repo" in data:
                repo = str(data["update_repo"] or "").strip()
                if repo and updates_module._repo_slug(repo) is None:
                    raise ValueError("Dépôt GitHub invalide (format proprietaire/depot).")
                svc["update_repo"] = repo
            for key in ("cloud_enabled", "check_updates"):
                if key in data:
                    if not isinstance(data[key], bool):
                        raise ValueError(f"Le champ {key} doit être un booléen.")
                    svc[key] = data[key]
            if "consent" in data:
                if not isinstance(data["consent"], bool):
                    raise ValueError("Le champ consent doit être un booléen.")
                svc["cloud_consent"] = data["consent"]
            if svc.get("cloud_enabled") and not svc.get("cloud_consent"):
                raise ValueError("Consentement explicite requis pour activer le hub cloud.")
            if svc.get("cloud_enabled"):
                if not str(svc.get("hub_url") or "").strip():
                    raise ValueError("Renseignez l'URL du hub cloud avant de l'activer.")
                if not self.secrets.get("cloud.token") or not self.secrets.get("cloud.hmac_secret"):
                    raise ValueError("Renseignez le jeton et le secret HMAC du hub (section Secrets) avant activation.")

        self.global_config.mutate(_mutate)
        self._audit(
            ctx,
            "admin.services_updated",
            target="services",
            details={"fields": sorted(data.keys())},
        )
        return {"ok": True, **self._services_payload()}

    # ------------------------------------------------------------------ secrets (admin.secrets, écriture seule)
    def list_secrets(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.secrets")
        keys = sorted(k for k in self.secrets.keys() if isinstance(k, str))
        items: List[Dict[str, Any]] = []
        for name in keys:
            if name.startswith("ai.key."):
                category = "ai"
            elif name.startswith("identity."):
                category = "identity"
            elif name.startswith("cloud."):
                category = "services"
            else:
                category = "custom"
            items.append({"name": name, "category": category, "has_value": True})
        return {
            "ok": True,
            "secrets": items,
            "reserved_prefixes": list(_RESERVED_SECRET_PREFIXES),
            "note": "Les valeurs ne sont jamais affichées.",
        }

    @staticmethod
    def _validate_secret_name(name: Any) -> str:
        clean = str(name or "").strip()
        if not _SECRET_NAME_RE.match(clean):
            raise ValueError("Nom de secret invalide (minuscules, chiffres, . _ -, 2 à 64 caractères).")
        for prefix in _RESERVED_SECRET_PREFIXES:
            if clean.startswith(prefix):
                raise ValueError("Ce secret est géré par un module dédié (IA ou identité).")
        return clean

    def set_secret(self, token: str, name: str, value: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.secrets")
        clean = self._validate_secret_name(name)
        if not isinstance(value, str) or not value:
            raise ValueError("Valeur de secret vide ou invalide.")
        if len(value) > 8192:
            raise ValueError("Valeur de secret trop longue (8192 caractères maximum).")
        if any(ch in value for ch in ("\r", "\n", "\x00")):
            raise ValueError("Valeur de secret invalide (retours ligne interdits).")
        self.secrets.set(clean, value)
        self._audit(ctx, "admin.secret_set", target=clean, details={"name": clean})
        return {"ok": True, "name": clean, "has_value": True}

    def delete_secret(self, token: str, name: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.secrets")
        clean = self._validate_secret_name(name)
        self.secrets.delete(clean)
        self._audit(ctx, "admin.secret_deleted", target=clean, details={"name": clean})
        return {"ok": True, "name": clean, "has_value": False}

    # ------------------------------------------------------------------ modules / drapeaux / extensions
    def list_modules(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.modules")
        stored = self.global_config.load().get("modules") or {}
        modules: List[Dict[str, Any]] = []
        for meta in MODULES_REGISTRY:
            entry = stored.get(meta["id"]) if isinstance(stored, dict) else None
            enabled = bool(entry.get("enabled", True)) if isinstance(entry, dict) else True
            modules.append({**meta, "enabled": enabled, "applied": False})
        return {"ok": True, "modules": modules, "note": "L'application effective des modules au CORE est prévue au Lot 5."}

    def set_module_enabled(self, token: str, module_id: str, enabled: bool) -> Dict[str, Any]:
        ctx = self.require(token, "admin.modules")
        clean = str(module_id or "").strip()
        if clean not in {m["id"] for m in MODULES_REGISTRY}:
            raise ValueError("Module inconnu.")
        if not isinstance(enabled, bool):
            raise ValueError("Le champ enabled doit être un booléen.")

        def _mutate(cfg: Dict[str, Any]) -> None:
            modules = cfg.setdefault("modules", {})
            if not isinstance(modules, dict):
                modules = {}
                cfg["modules"] = modules
            entry = modules.get(clean) if isinstance(modules.get(clean), dict) else {}
            entry["enabled"] = enabled
            modules[clean] = entry

        self.global_config.mutate(_mutate)
        self._audit(ctx, "admin.module_state_changed", target=clean, details={"module": clean, "enabled": enabled})
        return self.list_modules(token)

    def list_flags(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.flags")
        raw = self.global_config.load().get("feature_flags") or {}
        flags = {str(k): bool(v) for k, v in raw.items()} if isinstance(raw, dict) else {}
        return {"ok": True, "flags": flags}

    def set_flag(self, token: str, name: str, enabled: bool) -> Dict[str, Any]:
        ctx = self.require(token, "admin.flags")
        clean = str(name or "").strip()
        if not _FLAG_RE.match(clean):
            raise ValueError("Nom de drapeau invalide (minuscules, chiffres, . _ -, 2 à 64 caractères).")
        if clean.startswith("admin."):
            raise ValueError("Préfixe réservé.")
        if not isinstance(enabled, bool):
            raise ValueError("Le champ enabled doit être un booléen.")

        def _mutate(cfg: Dict[str, Any]) -> None:
            flags = cfg.setdefault("feature_flags", {})
            if not isinstance(flags, dict):
                flags = {}
                cfg["feature_flags"] = flags
            flags[clean] = enabled

        self.global_config.mutate(_mutate)
        self._audit(ctx, "admin.flag_changed", target=clean, details={"flag": clean, "enabled": enabled})
        return self.list_flags(token)

    def list_extensions(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.extensions")
        raw = self.global_config.load().get("extensions") or {}
        extensions = [deepcopy(v) for _, v in sorted(raw.items())] if isinstance(raw, dict) else []
        return {"ok": True, "extensions": extensions}

    def save_extension(self, token: str, data: Dict[str, Any]) -> Dict[str, Any]:
        ctx = self.require(token, "admin.extensions")
        if not isinstance(data, dict):
            raise ValueError("Manifeste d'extension invalide.")
        allowed = {"id", "name", "version", "description", "enabled", "permissions"}
        unknown = sorted(set(data.keys()) - allowed)
        if unknown:
            raise ValueError(f"Champ inconnu : {', '.join(str(k) for k in unknown[:5])}")
        ext_id = str(data.get("id") or "").strip()
        if not _EXT_ID_RE.match(ext_id):
            raise ValueError("Identifiant d'extension invalide.")
        name = str(data.get("name") or "").strip()[:80]
        if not name:
            raise ValueError("Nom d'extension requis.")
        version = str(data.get("version") or "0.1.0").strip()
        if not _VERSION_RE.match(version):
            raise ValueError("Version invalide (format x.y.z).")
        description = str(data.get("description") or "").strip()[:300]
        enabled = data.get("enabled", False)
        if not isinstance(enabled, bool):
            raise ValueError("Le champ enabled doit être un booléen.")
        raw_perms = data.get("permissions") or []
        if not isinstance(raw_perms, list) or any(not isinstance(p, str) or p not in CAPABILITIES for p in raw_perms):
            raise ValueError("Permissions d'extension invalides.")
        permissions = [p for p in dict.fromkeys(raw_perms) if p not in LOCKED_CAPABILITIES][:20]
        record = {
            "id": ext_id,
            "name": name,
            "version": version,
            "description": description,
            "enabled": enabled,
            "permissions": permissions,
            "signed": False,
        }

        def _mutate(cfg: Dict[str, Any]) -> None:
            extensions = cfg.setdefault("extensions", {})
            if not isinstance(extensions, dict):
                extensions = {}
                cfg["extensions"] = extensions
            extensions[ext_id] = record

        self.global_config.mutate(_mutate)
        self._audit(ctx, "admin.extension_saved", target=ext_id, details={"extension": ext_id, "enabled": enabled})
        return self.list_extensions(token)

    def delete_extension(self, token: str, ext_id: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.extensions")
        clean = str(ext_id or "").strip()
        if not _EXT_ID_RE.match(clean):
            raise ValueError("Identifiant d'extension invalide.")

        def _mutate(cfg: Dict[str, Any]) -> None:
            extensions = cfg.get("extensions")
            if isinstance(extensions, dict):
                extensions.pop(clean, None)

        self.global_config.mutate(_mutate)
        self._audit(ctx, "admin.extension_deleted", target=clean, details={"extension": clean})
        return self.list_extensions(token)

    # ------------------------------------------------------------------ journal d'audit / journaux techniques
    def list_audit(self, token: str, limit: int = 100) -> Dict[str, Any]:
        bounded = _safe_int(limit, 100, 1, 500)
        entries = self.auth.list_audit(token, bounded)
        return {"ok": True, "entries": entries}

    def list_technical_logs(self, token: str, limit: int = 200, source: str = "core") -> Dict[str, Any]:
        self.require(token, "admin.logs")
        bounded = _safe_int(limit, 200, 1, 1000)
        clean_source = str(source or "core").strip().lower()
        if clean_source not in ("core", "profiles"):
            raise ValueError("Source de journaux inconnue.")
        files: List[Path] = []
        if clean_source == "core":
            base = core_dir(self.core.root) / "logs"
            if base.is_dir():
                files = sorted(p for p in base.glob("*.log") if p.is_file())
        else:
            root = self.core.root / "profiles"
            if root.is_dir():
                for prof in sorted(root.iterdir()):
                    logs = prof / "logs"
                    if prof.is_dir() and logs.is_dir():
                        files.extend(sorted(p for p in logs.glob("*.log") if p.is_file()))
        lines: List[str] = []
        names: List[str] = []
        remaining = bounded
        for path in files[-8:]:
            names.append(path.name if clean_source == "core" else f"{path.parent.parent.name}/{path.name}")
            try:
                raw_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                continue
            chunk = raw_lines[-remaining:]
            lines.extend(sanitize_text(line, 500) for line in chunk)
            remaining = bounded - len(lines)
            if remaining <= 0:
                lines = lines[-bounded:]
                break
        return {"ok": True, "source": clean_source, "files": names, "lines": lines[-bounded:]}

    # ------------------------------------------------------------------ métriques (admin.metrics)
    def metrics_overview(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.metrics")
        profiles = self.core.profiles()
        cdb = core_db_path(self.core.root)
        db_count = sum(1 for p in profiles if (p.path / "data" / "nemesis.db").is_file())
        return {
            "ok": True,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "app": {"name": APP_NAME, "version": __version__, "python": sys.version.split()[0]},
            "runtime": {
                "profiles": len(profiles),
                "profiles_with_db": db_count,
                "core_db_exists": cdb.is_file(),
                "core_db_size_bytes": cdb.stat().st_size if cdb.is_file() else 0,
                "owner_configured": self.core.owner_configured(),
                "active_admin_sessions": self.auth.sessions.active_tokens(),
            },
            "ai": self.gateway.metrics_summary(errors_limit=20),
        }

    # ------------------------------------------------------------------ base de données encadrée (admin.database)
    @staticmethod
    def _sqlite_ro_select(db_path: Path, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        if not db_path.is_file():
            return []
        conn = sqlite3.connect(str(db_path), timeout=5)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def _profile_dbs(self) -> List[tuple]:
        out: List[tuple] = []
        for prof in self.core.profiles():
            db_path = prof.path / "data" / "nemesis.db"
            out.append((prof.id, db_path))
        return out

    def _integrity_check(self, db_path: Path) -> Dict[str, Any]:
        if not db_path.is_file():
            return {"ok": True, "result": "absente"}
        try:
            conn = sqlite3.connect(str(db_path), timeout=5)
            try:
                rows = conn.execute("PRAGMA integrity_check").fetchall()
            finally:
                conn.close()
            messages = [str(r[0]) for r in rows[:10]]
            ok = messages == ["ok"]
            return {"ok": ok, "result": "; ".join(messages)[:300] if messages else "vide"}
        except sqlite3.Error as exc:
            return {"ok": False, "result": f"Erreur SQLite ({type(exc).__name__})."}

    def database_status(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.database")
        cdb = core_db_path(self.core.root)
        core_info = {
            "exists": cdb.is_file(),
            "size_bytes": cdb.stat().st_size if cdb.is_file() else 0,
            "integrity": self._integrity_check(cdb) if cdb.is_file() else {"ok": True, "result": "absente"},
        }
        profiles = []
        for pid, db_path in self._profile_dbs():
            profiles.append(
                {
                    "profile_id": pid,
                    "exists": db_path.is_file(),
                    "size_bytes": db_path.stat().st_size if db_path.is_file() else 0,
                    "integrity": self._integrity_check(db_path) if db_path.is_file() else {"ok": True, "result": "absente"},
                }
            )
        return {"ok": True, "core": core_info, "profiles": profiles}

    def database_integrity(self, token: str) -> Dict[str, Any]:
        return self.database_status(token)

    def database_backup(self, token: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.database")
        backups_dir = self.core.root / "backups"
        backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        targets: List[tuple] = []
        cdb = core_db_path(self.core.root)
        if cdb.is_file():
            targets.append(("core", cdb))
        for pid, db_path in self._profile_dbs():
            if db_path.is_file():
                targets.append((f"profile-{pid}", db_path))
        files: List[Dict[str, Any]] = []
        for label, source in targets:
            target = backups_dir / f"admin-{label}-{stamp}.db"
            try:
                src = sqlite3.connect(str(source), timeout=5)
                dest = sqlite3.connect(str(target))
                try:
                    src.backup(dest)
                finally:
                    dest.close()
                    src.close()
                files.append({"label": label, "name": target.name, "ok": True})
            except sqlite3.Error as exc:
                files.append({"label": label, "name": target.name, "ok": False, "error": type(exc).__name__})
        self._audit(
            ctx,
            "admin.database_backup",
            target="database",
            details={"files": [f["name"] for f in files if f.get("ok")]},
        )
        return {"ok": True, "files": files, "stored": sum(1 for f in files if f.get("ok"))}

    def database_vacuum(self, token: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.database")
        targets: List[tuple] = []
        cdb = core_db_path(self.core.root)
        if cdb.is_file():
            targets.append(("core", cdb))
        for pid, db_path in self._profile_dbs():
            if db_path.is_file():
                targets.append((pid, db_path))
        results: List[Dict[str, Any]] = []
        freed = 0
        for label, db_path in targets:
            before = db_path.stat().st_size if db_path.is_file() else 0
            try:
                conn = sqlite3.connect(str(db_path), timeout=5)
                try:
                    conn.execute("VACUUM")
                finally:
                    conn.close()
                after = db_path.stat().st_size if db_path.is_file() else 0
                results.append({"label": label, "ok": True, "freed_bytes": max(0, before - after)})
            except sqlite3.Error as exc:
                results.append({"label": label, "ok": False, "error": type(exc).__name__})
        self._audit(ctx, "admin.database_vacuum", target="database", details={"targets": [r["label"] for r in results]})
        return {"ok": True, "results": results}

    def database_export(self, token: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.database")
        exports_dir = self.core.root / "exports"
        exports_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        cdb = core_db_path(self.core.root)
        core_tables: Dict[str, Any] = {}
        for table, columns in _CORE_TABLE_WHITELIST.items():
            try:
                rows = self._sqlite_ro_select(
                    cdb,
                    f"SELECT {', '.join(columns)} FROM {table} ORDER BY rowid DESC LIMIT 1000",
                )
                core_tables[table] = [_sanitize_row(r) for r in rows]
            except sqlite3.Error:
                core_tables[table] = []
        profile_items: List[Dict[str, Any]] = []
        for pid, db_path in self._profile_dbs():
            item: Dict[str, Any] = {"profile_id": pid, "db_exists": db_path.is_file()}
            if db_path.is_file():
                try:
                    item["permissions"] = [
                        _sanitize_row(r)
                        for r in self._sqlite_ro_select(
                            db_path, "SELECT capability, mode, scopes_json, updated_at FROM permissions"
                        )
                    ]
                    rules = self._sqlite_ro_select(
                        db_path, "SELECT id, name, trigger_type, action_type, enabled, updated_at FROM rules LIMIT 500"
                    )
                    item["rules"] = [_sanitize_row(r) for r in rules]
                except sqlite3.Error:
                    item["permissions"] = []
                    item["rules"] = []
            profile_items.append(item)
        payload = {
            "version": __version__,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "global_config": self.global_config.load(),
            "core_tables": core_tables,
            "profiles": profile_items,
            "note": "Export expurgé : aucun secret (secrets.json, clés API, secrets TOTP) n'est inclus.",
        }
        target = exports_dir / f"admin-export-{stamp}.json"
        target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        self._audit(ctx, "admin.database_export", target="database", details={"file": target.name})
        return {"ok": True, "name": target.name, "size_bytes": target.stat().st_size}

    def database_tables(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.database")
        cdb = core_db_path(self.core.root)
        counts: Dict[str, int] = {}
        for table in _CORE_TABLE_WHITELIST:
            try:
                rows = self._sqlite_ro_select(cdb, f"SELECT COUNT(*) AS c FROM {table}")
                counts[table] = int(rows[0]["c"]) if rows else 0
            except sqlite3.Error:
                counts[table] = 0
        return {
            "ok": True,
            "tables": [{"table": t, "rows": counts[t], "columns": _CORE_TABLE_WHITELIST[t]} for t in _CORE_TABLE_WHITELIST],
        }

    def database_rows(self, token: str, table: str, limit: int = 50, offset: int = 0) -> Dict[str, Any]:
        self.require(token, "admin.database")
        clean = str(table or "").strip()
        if clean not in _CORE_TABLE_WHITELIST:
            raise ValueError("Table non autorisée (opérations encadrées uniquement).")
        bounded = _safe_int(limit, 50, 1, 200)
        start = _safe_int(offset, 0, 0, 100000)
        columns = _CORE_TABLE_WHITELIST[clean]
        cdb = core_db_path(self.core.root)
        rows = self._sqlite_ro_select(
            cdb, f"SELECT {', '.join(columns)} FROM {clean} ORDER BY rowid DESC LIMIT ? OFFSET ?", (bounded, start)
        )
        return {"ok": True, "table": clean, "columns": columns, "rows": [_sanitize_row(r) for r in rows]}

    def import_legacy_agent(
        self, token: str, profile_id: str = DEFAULT_PROFILE_ID, legacy_dir: Optional[str] = None
    ) -> Dict[str, Any]:
        ctx = self.require(token, "admin.database")
        clean_profile = profiles_mod.validate_profile_id(str(profile_id or DEFAULT_PROFILE_ID))
        source = Path(legacy_dir) if legacy_dir else self._legacy_dir
        if source is None:
            source = legacy_agent_dir()
        if source is None or not source.is_dir():
            raise ValueError("Données de l'ancien agent Windows introuvables.")
        prof = profiles_mod.ensure_profile(self.core.root, clean_profile)
        from nemesis.api.service import NemesisService

        service = NemesisService(prof.path, auto_legacy=False, legacy_dir=source)
        try:
            service.start()
            imported = service.db.get_setting("legacy_config_imported") == "1"
        finally:
            service.stop()
        self._audit(
            ctx,
            "admin.legacy_agent_import",
            target=clean_profile,
            details={"profile_id": clean_profile, "imported": bool(imported)},
        )
        return {
            "ok": True,
            "profile_id": clean_profile,
            "imported": bool(imported),
            "message": "Import de l'ancien agent terminé (copie, original intact).",
        }

    # ------------------------------------------------------------------ paramètres globaux (admin.settings)
    def get_global_settings(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.settings")
        cfg = self.global_config.load()
        return {"ok": True, "settings": deepcopy(cfg.get("settings") or {}), "config_version": cfg.get("version")}

    def update_global_settings(self, token: str, data: Dict[str, Any]) -> Dict[str, Any]:
        ctx = self.require(token, "admin.settings")
        if not isinstance(data, dict):
            raise ValueError("Paramètres globaux invalides.")
        allowed = {"default_profile", "log_retention_days", "auto_update_check"}
        unknown = sorted(set(data.keys()) - allowed)
        if unknown:
            raise ValueError(f"Paramètre inconnu : {', '.join(str(k) for k in unknown[:5])}")

        def _mutate(cfg: Dict[str, Any]) -> None:
            settings = cfg.setdefault("settings", {})
            if "default_profile" in data:
                pid = profiles_mod.validate_profile_id(str(data["default_profile"] or ""))
                if not profile_dir(pid, self.core.root).is_dir():
                    raise ValueError("Profil local introuvable.")
                settings["default_profile"] = pid
            if "log_retention_days" in data:
                value = data["log_retention_days"]
                if isinstance(value, bool) or not isinstance(value, int) or value < 1 or value > 3650:
                    raise ValueError("Rétention des journaux invalide (entier entre 1 et 3650 jours).")
                settings["log_retention_days"] = value
            if "auto_update_check" in data:
                if not isinstance(data["auto_update_check"], bool):
                    raise ValueError("Le champ auto_update_check doit être un booléen.")
                settings["auto_update_check"] = data["auto_update_check"]

        self.global_config.mutate(_mutate)
        self._audit(ctx, "admin.settings_updated", target="settings", details={"fields": sorted(data.keys())})
        return self.get_global_settings(token)

    # ------------------------------------------------------------------ mises à jour (admin.updates)
    def updates_status(self, token: str) -> Dict[str, Any]:
        self.require(token, "admin.updates")
        svc = self.global_config.load().get("services") or {}
        return {
            "ok": True,
            "current_version": __version__,
            "check_updates": bool(svc.get("check_updates")),
            "update_repo": str(svc.get("update_repo") or ""),
            "latest": deepcopy(self._latest_update),
        }

    def check_updates(self, token: str) -> Dict[str, Any]:
        ctx = self.require(token, "admin.updates")
        svc = self.global_config.load().get("services") or {}
        if not svc.get("check_updates"):
            raise ValueError("La vérification des mises à jour est désactivée.")
        repo = str(svc.get("update_repo") or "")
        if not repo:
            raise ValueError("Renseignez le dépôt GitHub des releases.")
        try:
            release = updates_module.fetch_latest_release(repo)
        except (ValueError, RuntimeError):
            raise
        except Exception as exc:
            raise ValueError(f"Vérification des mises à jour impossible ({type(exc).__name__}).") from exc
        info = updates_module.evaluate_update(release, __version__)
        checksums_text = ""
        checksums_asset = next(
            (a for a in release.get("assets", []) if a.get("name") == info.get("checksums_asset_name")), None
        )
        if checksums_asset:
            try:
                with httpx.Client(timeout=10.0, follow_redirects=True) as client:
                    res = client.get(checksums_asset["url"])
                if res.status_code == 200:
                    checksums_text = res.text
            except httpx.RequestError:
                checksums_text = ""
        info["checksums"] = updates_module.parse_checksums(checksums_text) if checksums_text else {}
        with self._lock:
            self._latest_update = info
        self._audit(
            ctx,
            "admin.updates_checked",
            target=repo,
            details={"latest": info.get("latest_version"), "update_available": bool(info.get("update_available"))},
        )
        return {"ok": True, "info": info}

    def download_update(self, token: str, sha256: str = "") -> Dict[str, Any]:
        ctx = self.require(token, "admin.updates")
        with self._lock:
            info = deepcopy(self._latest_update)
        if not info or not info.get("update_available"):
            raise ValueError("Aucune mise à jour vérifiée n'est disponible.")
        installer = info.get("installer")
        if not installer:
            raise ValueError("Aucun installateur .exe n'est publié dans cette release.")
        expected = str((info.get("checksums") or {}).get(installer.get("name")) or sha256 or "").lower()
        if len(expected) != 64 or not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise ValueError("Aucune empreinte SHA-256 publiée pour l'installateur : téléchargement refusé par sécurité.")
        updates_dir = self.core.root / "updates"
        updates_dir.mkdir(parents=True, exist_ok=True)
        target = updates_dir / Path(str(installer.get("name") or "nemesis-setup.exe")).name
        tmp = target.with_suffix(".part")
        try:
            with httpx.Client(timeout=httpx.Timeout(180.0, connect=10.0), follow_redirects=True) as client:
                with client.stream("GET", installer["url"]) as res:
                    if res.status_code >= 400:
                        raise RuntimeError(f"Téléchargement refusé (HTTP {res.status_code}).")
                    with tmp.open("wb") as fh:
                        for chunk in res.iter_bytes():
                            fh.write(chunk)
        except httpx.RequestError as exc:
            tmp.unlink(missing_ok=True)
            raise RuntimeError(f"Téléchargement impossible ({type(exc).__name__}).") from exc
        if not updates_module.verify_sha256(tmp, expected):
            tmp.unlink(missing_ok=True)
            raise RuntimeError("Empreinte SHA-256 invalide : le fichier téléchargé a été supprimé.")
        tmp.replace(target)
        self._audit(
            ctx,
            "admin.update_downloaded",
            target=target.name,
            details={"version": info.get("latest_version"), "sha256": expected},
        )
        return {
            "ok": True,
            "path": str(target),
            "name": target.name,
            "sha256": expected,
            "version": info.get("latest_version"),
        }
