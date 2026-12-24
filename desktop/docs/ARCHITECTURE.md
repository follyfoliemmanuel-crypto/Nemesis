# Architecture NEMESIS 1.1.0

## Vue d'ensemble
NEMESIS est une application desktop local-first open source en version 1.1.0, avec architecture deux ponts User/Admin.

## Architecture Globale
```
+----------------------+          +----------------------+
|     Interface USER   |          |    Interface ADMIN   |
|  (sans compte/mot)  |          |  (privé, auth TOTP) |
+----------+----------+          +----------+----------+
           |                               |
           v                               v
+----------------------+          +----------------------+
|   NEMESIS CORE Python  |          |   NEMESIS CORE Python|
|   - UserBridge (39)  |          |   - AdminBridge (whitelist)|
|   - AdminBridge      |          |   - services_status      |
|   - AIGateway        |          |   - ai_status, ai_update |
|   - AdminService     |          |   - modules, flags, ext. |
+----------------------+          +----------------------+
           |                               |
           |   Ponts pywebview (un seul)   |
           +-------------------------------+
                       |
               +----------------------+
               |   NEMESIS Desktop    |
               |   - Fichiers, règles   |
               | - IA locale (Ollama)   |
               | - Services facultatifs |
               +----------------------+
```

## Ponts UserBridge / AdminBridge

### UserBridge (39 méthodes whitelist)
Méthodes autorisées : get_bootstrap, get_state, get_dashboard, get_about, services_status, list_local_profiles, ai_status, ai_set_preferences, ai_chat, ai_generate_rule, ai_clear_memory, update_settings, complete_onboarding, reset_onboarding, skip_onboarding, set_permission, list_confirmations, resolve_confirmation, scan_folder, sort_folder, undo_last_batch, organize_file, move_file, rename_file, process_document, list_batches, list_reports, list_rules, get_rule, create_rule, update_rule, delete_rule, toggle_rule, run_rule, validate_rule, list_rule_runs, list_activity, pick_folder, pick_file.

### AdminBridge (méthodes admin)
Méthodes exposées : lock, runtime_info, enrollment_status, begin_enrollment, confirm_enrollment, login, logout, session_status, reauthenticate, change_password, recover, list_profiles, create_profile, rename_profile, delete_profile, list_profile_permissions, set_profile_permission, get_ceilings, set_permission_ceiling, clear_permission_ceiling, ai_status, ai_update_provider, ai_set_default_provider, ai_set_key, ai_delete_key, ai_set_quotas, ai_probe, ai_metrics, ai_reset_metrics, services_status, update_services, list_secrets, set_secret, delete_secret, list_modules, set_module_enabled, list_flags, set_flag, list_extensions, save_extension, delete_extension, list_audit, list_technical_logs, metrics_overview, database_status, database_integrity, database_backup, database_vacuum, database_export, database_tables, database_rows, import_legacy_agent, get_global_settings, update_global_settings, updates_status, check_updates, download_update.

## Ségrégation USER/ADMIN
- **Côté Python** : autorisations stricte, fonctions admin inaccessibles depuis USER
- **Côté Interface** : `UserBridge` whitelistée, aucune méthode admin n'est exposée dans USER
- **Confiance** : zéro confiance à une identité/rôle fourni par l'interface
- **Secrets** : protégés DPAPI, écriture seule dans UI admin

## Structure des Données
```
NEMESIS Desktop/
├── core/                  # Système/admin (créé à la demande)
│   ├── nemesis.db         # Base données principale
│   ├── config.json        # Configuration non secrète
│   ├── ai_metrics.json    # Métriques/erreurs (expurgées clés)
│   └── secrets.json       # Clés DPAPI ai.key.<provider> (non secrets)
├── profiles/              # Profils locaux (créés par admin)
│   └── <id>/              # Profil local
│       ├── nemesis.db     # Base de données profil
│       ├── data/           # Données utilisateur
│       ├── rules/          # Règles de classification
│       ├── logs/           # Journaux techniques
│       └── permissions/    # Permissions & plafonds
├── ui-src/               # Interface (USER + ADMIN)
│   ├── src/components/   # Composants réutilisables (ui.tsx)
│   ├── src/pages/        # Pages USER (index.html)
│   └── src/admin/        # Pages ADMIN (admin.html)
├── docs/                 # Documentation
└── packaging/            # Packaging Windows
```

## Flux Données
1. **Démarrage USER** : pas de `core/` créé, utilisation de préférences locales
2. **Opérations USER** : via `UserBridge` (39 méthodes whitelist)
3. **Opérations ADMIN** : via `AdminBridge` (methods whitelist + auth TOTP+mot de passe)
4. **IA** : `AIGateway` construit par `CoreRuntime`, configuré par ADMIN via `admin.ai`
5. **Données** : `core/` créé à la demande, `profiles/<id>/` isolés par utilisateur

## Sécurité Architecture
- **Zéro confiance** : aucune confiance à l'identité/rôle fourni par l'interface
- **Secrets protégés** : DPAPI Windows, clés dans `core/secrets.json` seulement
- **Whitelist stricte** : méthodes autorisées côté bridge, aucune échappatoire
- **Audit** : toutes les opérations admin traçables via `admin.audit.log()`
- **Fail-closed** : comportements par défaut sécurisés si erreur fournisseur de plafond

## Évolution Future (Lot 5+)
- **Reporting/Analytics** : ActivityPage, StatsDashboard, ExportFunctions
- **Optimisations** : performance, démarrage, mémoire
- **Nouvelles intégrations** : IA avancée, nouveaux fournisseurs
- **Multi-utilisateurs** : profils isolés par utilisateur (optionnel)