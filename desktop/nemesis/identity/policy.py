from __future__ import annotations

from typing import Any, Dict, Optional

from nemesis.security.permissions import CAPABILITIES, LOCKED_CAPABILITIES, MODES, ON_OFF_CAPABILITIES

# NEMESIS ADMIN est réservé au propriétaire unique de l'installation.
ROLES = ("owner",)
OWNER_ROLE = "owner"

ADMIN_CAPABILITIES: Dict[str, Dict[str, str]] = {
    "admin.users": {"label": "Profils locaux", "description": "Gérer les profils locaux sans connexion."},
    "admin.roles": {"label": "Permissions et plafonds", "description": "Gérer les plafonds globaux de permissions."},
    "admin.database": {"label": "Base de données", "description": "Sauvegarde, intégrité, export, compactage encadrés."},
    "admin.ai": {"label": "Fournisseurs IA", "description": "Configurer les fournisseurs et modèles d'intelligence artificielle."},
    "admin.services": {"label": "Services et API", "description": "Configurer le Hub Cloud, le dépôt de mises à jour et les services."},
    "admin.secrets": {"label": "Secrets", "description": "Gérer les clés et secrets stockés (écriture seule)."},
    "admin.modules": {"label": "Modules", "description": "Activer ou désactiver les modules de NEMESIS."},
    "admin.extensions": {"label": "Extensions", "description": "Gérer le registre et les autorisations d'extensions."},
    "admin.logs": {"label": "Journaux et audit", "description": "Consulter les journaux techniques et le journal d'audit."},
    "admin.metrics": {"label": "Erreurs et performances", "description": "Consulter les erreurs et métriques de performance."},
    "admin.settings": {"label": "Paramètres globaux", "description": "Modifier les paramètres techniques globaux."},
    "admin.flags": {"label": "Fonctionnalités", "description": "Activer ou désactiver des fonctionnalités."},
    "admin.updates": {"label": "Mises à jour", "description": "Gérer les mises à jour et versions de NEMESIS."},
}

# Capacités exigeant une ré-authentification récente (mot de passe + TOTP).
SENSITIVE_CAPABILITIES = frozenset(
    {
        "admin.users",
        "admin.roles",
        "admin.database",
        "admin.ai",
        "admin.services",
        "admin.secrets",
        "admin.settings",
        "admin.updates",
    }
)

_MODE_RANK = {"allowed": 0, "confirm": 1, "denied": 2}


class PolicyError(PermissionError):
    """Refus d'accès ou de droit insuffisant (côté CORE)."""


class AuthenticationRequired(PolicyError):
    """Session absente, expirée ou invalide."""


class ReauthRequired(PolicyError):
    """Ré-authentification récente exigée pour une opération sensible."""


def validate_ceiling(capability: str, mode: str) -> None:
    if capability not in CAPABILITIES:
        raise ValueError(f"Permission inconnue : {capability}")
    if mode not in MODES:
        raise ValueError(f"Limite invalide : {mode}")
    if capability in LOCKED_CAPABILITIES and mode != "denied":
        raise ValueError(f"« {CAPABILITIES[capability]['label']} » reste toujours refusé.")
    if capability in ON_OFF_CAPABILITIES and mode == "confirm":
        raise ValueError("Cette permission est autorisée ou refusée : « Toujours demander » n'existe pas ici.")


def most_restrictive(first: Optional[str], second: Optional[str]) -> str:
    """Retourne le mode le plus restrictif. Une valeur absente ou invalide retombe sur denied."""
    modes = []
    for value in (first, second):
        if value is None:
            continue
        modes.append(value if value in _MODE_RANK else "denied")
    if not modes:
        return "denied"
    return max(modes, key=lambda item: _MODE_RANK[item])


def effective_mode(local_mode: str, ceiling_mode: Optional[str]) -> str:
    """Permission effective = la plus restrictive entre la permission locale et le plafond global."""
    if local_mode not in _MODE_RANK:
        return "denied"
    if ceiling_mode is None:
        return local_mode
    if ceiling_mode not in _MODE_RANK:
        return "denied"
    return most_restrictive(local_mode, ceiling_mode)


class PolicyEngine:
    """Contrôle d'accès du CORE : capacités d'administration réservées au propriétaire, ré-authentification."""

    def __init__(self, audit: Any = None, *, reauth_window_seconds: int | float = 120) -> None:
        self.audit = audit
        self.reauth_window_seconds = float(reauth_window_seconds)

    def _log_denied(self, ctx: Any, action: str, capability: str, details: Optional[Dict[str, Any]] = None) -> None:
        if self.audit is None:
            return
        self.audit.log(
            getattr(ctx, "user_id", None),
            getattr(ctx, "username", None),
            action,
            target=str(capability),
            result="denied",
            details=details or {},
        )

    def require(self, ctx: Any, capability: str, *, now: float) -> bool:
        if capability not in ADMIN_CAPABILITIES:
            raise PolicyError("Capacité d'administration inconnue.")
        if ctx is None or not getattr(ctx, "user_id", None):
            raise AuthenticationRequired("Authentification requise.")
        if getattr(ctx, "role", None) != OWNER_ROLE:
            self._log_denied(ctx, "policy.denied", capability, {"role": getattr(ctx, "role", None)})
            raise PolicyError("Accès administrateur refusé.")
        if capability in SENSITIVE_CAPABILITIES:
            try:
                elapsed = float(now) - float(ctx.reauthenticated_at)
            except (TypeError, ValueError):
                elapsed = float("inf")
            if elapsed > self.reauth_window_seconds:
                self._log_denied(ctx, "policy.reauth_required", capability)
                raise ReauthRequired("Réauthentification requise pour cette opération.")
        return True
