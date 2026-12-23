"""Socle d'identité administrateur du CORE NEMESIS (v1.1).

NEMESIS USER n'utilise aucune authentification : ce paquet protège uniquement le portail privé
NEMESIS ADMIN, réservé au propriétaire unique de l'installation.
"""
from __future__ import annotations

from nemesis.identity.auth import AuthError, AuthService, INVALID_CREDENTIALS, RECOVERY_ERROR
from nemesis.identity.policy import (
    ADMIN_CAPABILITIES,
    OWNER_ROLE,
    ROLES,
    SENSITIVE_CAPABILITIES,
    AuthenticationRequired,
    PolicyEngine,
    PolicyError,
    ReauthRequired,
    effective_mode,
    most_restrictive,
    validate_ceiling,
)
from nemesis.identity.sessions import SessionContext, SessionManager
from nemesis.identity.store import CORE_SCHEMA_VERSION, IdentityStore

__all__ = [
    "ADMIN_CAPABILITIES",
    "AuthError",
    "AuthService",
    "AuthenticationRequired",
    "CORE_SCHEMA_VERSION",
    "IdentityStore",
    "INVALID_CREDENTIALS",
    "OWNER_ROLE",
    "PolicyEngine",
    "PolicyError",
    "RECOVERY_ERROR",
    "ROLES",
    "ReauthRequired",
    "SENSITIVE_CAPABILITIES",
    "SessionContext",
    "SessionManager",
    "effective_mode",
    "most_restrictive",
    "validate_ceiling",
]
