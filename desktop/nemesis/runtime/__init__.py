"""Runtime local NEMESIS 1.1 : données séparées, profils locaux sans connexion, migration v1.0.

- NEMESIS USER démarre directement, sans compte ni mot de passe, dans un profil local.
- NEMESIS ADMIN (propriétaire) utilise les données système de `core/` via le paquet `identity`.
- « Multi-utilisateurs » = plusieurs installations indépendantes ; chaque installation a son
  propre environnement local.
"""
from __future__ import annotations

from nemesis.runtime.core_runtime import CoreRuntime
from nemesis.runtime.migration import MigrationError, migrate_legacy_data, migration_status, restore_backup
from nemesis.runtime.profiles import (
    LocalProfile,
    ProfileError,
    create_profile,
    delete_profile,
    ensure_profile,
    list_profiles,
    rename_profile,
    validate_profile_id,
)
from nemesis.runtime.user_runtime import UserRuntime

__all__ = [
    "CoreRuntime",
    "LocalProfile",
    "MigrationError",
    "ProfileError",
    "UserRuntime",
    "create_profile",
    "delete_profile",
    "ensure_profile",
    "list_profiles",
    "migrate_legacy_data",
    "migration_status",
    "rename_profile",
    "restore_backup",
    "validate_profile_id",
]
