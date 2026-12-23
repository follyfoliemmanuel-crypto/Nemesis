# Phase « NEMESIS ADMIN & NEMESIS USER » — audit de l'existant et plan de réalisation

> Statut : **audit et plan soumis à validation** — aucun code n'est modifié tant que l'utilisateur n'a pas validé.
> Date : 23/12/2026 — base : `main` commit `c76a0c6` (CI verte, run `51318328727`).
> Ce document complète le cahier des charges officiel ; il ne le remplace pas.

---

## 1. Audit de l'existant

### 1.1 Vue d'ensemble factuelle

| Élément | État | Preuve / emplacement |
|---|---|---|
| Noyau Python 3.13 | ✅ Opérationnel | `desktop/nemesis/` (29 fichiers `.py`, ~5 300 lignes) |
| Interface React 19 / Vite 6 / Tailwind 4 / TS | ✅ Opérationnelle | `desktop/ui-src/` (31 fichiers TS/TSX, ~7 800 lignes), `npm run typecheck` + `build` OK |
| Tests noyau | ✅ 29/29 en local et CI | `desktop/tests/test_desktop.py` |
| Tests ancien agent | ✅ 9/9 | `agent-windows/` (non modifié) |
| Packaging Windows | ✅ Fonctionnel | `desktop/packaging/build.ps1`, `nemesis.spec`, `installer.iss`, `desktop/dist/` |
| CI GitHub Actions | ✅ Verte | `.github/workflows/ci.yml` — jobs tests noyau, UI, packaging |
| Dépôt public | ✅ En ligne | `https://github.com/follyfoliemmanuel-crypto/Nemesis` |
| Documentation | ✅ À jour Phase 0 | `docs/` (11 fichiers), `README.md`, `SECURITY.md`, etc. |

### 1.2 Ce qui est réutilisable et déjà opérationnel

**Noyau (`desktop/nemesis/`)**
- `core/db.py` : SQLite WAL, `SCHEMA_VERSION = 2`, 12 tables (`processed_tasks`, `local_queue`, `file_moves`, `activity_logs`, `rules`, `rule_runs`, `permissions`, `permission_events`, `pending_confirmations`, `settings`, `integrations`, `ai_messages`), 4 index, une connexion unique `check_same_thread=False` protégée par `RLock`.
- `core/paths.py` : racine `%LOCALAPPDATA%\NEMESIS` (surcharge `NEMESIS_DATA_DIR`, mode portable), sous-dossiers `data/`, `logs/`, `reports/`, `backups/` ; `updates/` et `exports/` ajoutés par le service.
- `core/config.py` : `config.json` unique (assistant, thème, dossiers surveillés, catégories, IA, services), sauvegarde/restauration, import ancien agent, `public_config()` sans secret.
- `core/backup.py`, `core/autostart.py`, `core/connectivity.py`, `core/updates.py` : export/restauration/sauvegarde/effacement, démarrage auto HKCU, détection réseau, mises à jour GitHub Releases + SHA-256.
- `security/permissions.py` : 11 capacités en 3 états (`allowed` / `confirm` / `denied`) + scopes ; `files.delete` et `programs.execute` verrouillés en `denied` ; événements ; confirmations en attente.
- `security/dpapi.py` : `SecretStore` chiffré DPAPI (`secrets.json`), écriture atomique ; les secrets ne sont jamais dans `config.json`.
- `security/safety.py` : assainissement des noms, contrôle des chemins autorisés.
- `engine/executor.py` : 10 actions (`ping`, `notify`, `scan_folder`, `sort_downloads`, `undo_batch`, `organize_file`, `move_file`, `rename_file`, `process_pdf`, `process_excel`), pré-contrôle des chemins, permissions, confirmations, idempotence.
- `engine/sorter.py`, `engine/doc_processor.py`, `engine/watcher.py` : tri, PDF/Excel, surveillance `watchdog`.
- `rules/engine.py`, `rules/cron.py` : règles, cron, déclencheurs, historique d'exécution.
- `ai/providers.py` : `none` par défaut, Ollama local facultatif, Gemini/Groq/OpenAI opt-in avec consentement, permission `ai.external`, mémoire de conversation.
- `cloud/connector.py` : connecteur Hub Cloud facultatif (consentement, HMAC, jeton chiffré).
- `api/service.py` : façade `NemesisService` (~55 méthodes publiques) testable sans UI.

**Interface (`desktop/ui-src/src/`)**
- 11 sections : Tableau de bord, Assistant, Fichiers, Automatisations, Workflows, Règles, Autorisations, Activité, IA, Paramètres, Services.
- Design system (`components/ui.tsx`), identité visuelle sombre/clair, logo, sidebar/topbar, onboarding, modales de confirmation, toasts, `AppContext`, pont `window.pywebview.api`.
- Build Vite → `desktop/ui-dist/` (un seul point d'entrée HTML aujourd'hui).

**Packaging / CI**
- `--onedir` PyInstaller + Inno Setup 6, `--check` noyau, `SHA256SUMS.txt`, workflow CI 3 jobs.

### 1.3 Écarts par rapport à la nouvelle phase

| Exigence de la phase | Constat actuel |
|---|---|
| Deux expériences distinctes ADMIN / USER | ❌ Inexistant : une seule interface complète expose tout |
| Portail ADMIN privé (dashboard, DB, IA/API, secrets, modules, extensions, utilisateurs, rôles, logs, erreurs/perf, paramètres globaux, flags, mises à jour) | ❌ Inexistant |
| Interface USER simplifiée (assistant, fichiers, automatisations, règles, historique, autorisations perso, paramètres perso, extensions autorisées, état services, démarrage/préférences) | ⚠️ Existant via l'interface complète, mais mélangée aux réglages techniques (IA, services, sauvegardes, paramètres globaux) |
| CORE : identification du profil, rôle, permissions, contrôle des opérations sensibles | ❌ Inexistant : aucune notion de compte, rôle, session ou authentification dans le code |
| Multi-utilisateurs et isolation des données personnelles | ❌ Inexistant : une seule base, un seul `config.json`, un seul `secrets.json` |
| Secrets API invisibles pour l'utilisateur standard | ⚠️ Partiel : `ai.status()` n'expose que `has_key`, les clés sont dans DPAPI, mais **les méthodes `ai_configure` et `configure_services` sont appelables depuis l'unique pont** et la page IA/Services est visible de tous |
| Vérification des droits côté backend et côté CORE | ⚠️ Partiel : permissions fichiers/IA/réseau contrôlées dans le noyau, mais **aucun contrôle de rôle** ; masquer un bouton ne suffira pas |
| Gestion des modules, services, extensions | ❌ Inexistant (les 11 modules de la feuille de route ne sont pas développés au-delà de l'existant) |
| Journalisation des opérations administratives | ❌ Inexistant (journal d'activité local unique, non distingué) |
| Surveillance des erreurs et performances | ❌ Inexistant (seulement `logs/nemesis.log` et l'activité locale) |
| Choix explicite conserver/supprimer les données à la désinstallation | ❌ Toujours ouvert (déjà identifié en Phase 0) |
| Optimisation des performances | ⚠️ Non mesurée ; points d'attention identifiés (voir §7) |
| Cahier des charges initial (11 modules) | ⚠️ Partiel : ne pas confondre interface et module terminé (voir §10) |

### 1.4 Constats de sécurité précis

1. **Aucune authentification** : ni compte, ni mot de passe, ni session, ni rôle. Toute personne devant la fenêtre ouverte utilise toutes les fonctions.
2. **Pont pywebview exhaustif** : `desktop/nemesis/app.py` (l. 171-175) crée `webview.create_window(..., js_api=service)`. pywebview expose *toutes* les méthodes publiques de `NemesisService` à JavaScript. Avec l'arrivée de fonctions d'administration, il faut un pont par interface avec **liste blanche de méthodes** et un contrôle serveur (jamais un simple masquage UI).
3. **Méthodes sensibles aujourd'hui appelables par l'unique pont** : `update_settings`, `restore_config`, `export_data`, `export_config`, `backup_database`, `wipe_local_data`, `open_data_folder`, `open_url`, `ai_configure`, `configure_services`, `check_updates`, `download_update`, `set_permission`, etc.
4. **Surface SQLite** : le service ouvre directement `LocalDatabase` (pas de couche SQL exposée à l'UI aujourd'hui, ce qui est sain ; à conserver : l'admin ne doit pas exécuter de SQL arbitraire depuis l'interface sans décision explicite).
5. **Secrets** : DPAPI lié à l'utilisateur Windows ; `secrets.json` est dans la racine de données ; aucun secret dans Git, les exports sont testés sans secret (`test_export_contains_no_secret`).
6. **Limite du modèle local** : plusieurs comptes NEMESIS dans une même session Windows partagent le même utilisateur DPAPI et le même dossier `%LOCALAPPDATA%`. L'isolation par comptes NEMESIS est une isolation **applicative** (UI + CORE + fichiers séparés) ; une personne ayant accès au compte Windows et au système de fichiers peut lire les fichiers. Pour une isolation OS forte, il faut des comptes Windows distincts (ou un chiffrement au repos par profil, plus lourd). Point à arbitrer (§11).
7. **Ce qui est déjà bien protégé et sera conservé** : `none` par défaut pour l'IA, opt-in explicite pour IA externe et cloud, `files.delete`/`programs.execute` bloqués, contrôle de portée des chemins, confirmations, aucun port TCP local, journaux/export sans secrets.
8. **Migration de données** : `NemesisService` importe une seule fois `agent-windows/` dans la base locale via `_maybe_migrate`. En multi-utilisateur, cet import doit rester réservé au profil propriétaire, sinon chaque profil hériterait des données de l'ancien agent.

### 1.5 Points de performance identifiés (à mesurer avant optimisation)

- `App.tsx` interroge `get_bootstrap` toutes les 15 s (et au focus) ; `get_bootstrap` agrège état, dashboard, permissions, règles, confirmations, statut IA (avec jusqu'à 50 messages si mémoire active), statut cloud et 80 activités.
- Toutes les pages sont importées statiquement dans `navigation/registry.tsx` (un seul bundle JS).
- Chaque réponse du pont passe par `_safe()` (aller-retour JSON complet).
- SQLite : une connexion unique + `RLock`, 4 index, pas de réglages `cache_size`/`temp_store`/`mmap` explicites.
- Opérations longues (scan, tri, IA, mises à jour, cloud) : pas de mécanisme de tâche asynchrone avec progression/annulation au niveau du pont ; l'UI attend la promesse.
- Aucune mesure de référence (temps de démarrage, RAM au repos, latence du pont, durée de `get_bootstrap`, taille du bundle).
- Piste d'optimisation sans nouvelle dépendance lourde : métriques mémoire via API Windows (`GetProcessMemoryInfo` par `ctypes`) ou `psutil` seulement si justifié.

---

## 2. Architecture cible proposée

```
                        ┌─────────────────────────────────────────────┐
                        │              NEMESIS CORE (Python)          │
  NEMESIS USER  ──────► │  UserBridge (liste blanche de méthodes)     │
  (bundle user,         │    └─ Session utilisateur (côté serveur)    │
   fenêtre dédiée)      │         └─ Profil isolé / UserRuntime        │
                        │              (config, DB, règles, mémoire)  │
                        │                                             │
  NEMESIS ADMIN ──────► │  AdminBridge (liste blanche admin)          │
  (bundle admin,        │    └─ Session admin + ré-autification       │
   fenêtre dédiée,      │         └─ AdminService (contrôles CORE)     │
   accès propriétaire)  │              ├─ Identité / rôles / sessions  │
                        │              ├─ Utilisateurs & permissions  │
                        │              ├─ Base de données (curated)   │
                        │              ├─ IA / API / secrets          │
                        │              ├─ Modules & drapeaux          │
                        │              ├─ Extensions & autorisations  │
                        │              ├─ Journaux / erreurs / perf   │
                        │              ├─ Paramètres globaux          │
                        │              └─ Mises à jour & versions     │
                        └───────────────┬─────────────────────────────┘
                                        │
        core/      : comptes, rôles, sessions, audit admin, config globale,
                     secrets globaux DPAPI, drapeaux, registre modules/extensions,
                     métriques et erreurs
        users/<id>/: config.json, data/nemesis.db, secrets.json (DPAPI),
                     logs, reports, backups, exports — un dossier par profil
```

**Principes**
- Une seule source de vérité pour les décisions de sécurité : le CORE Python. L'UI n'est jamais une barrière.
- Le `user_id` / rôle ne vient **jamais** d'un argument envoyé par l'UI : il est déduit de la session côté Python, liée au pont et à la fenêtre.
- Deux ponts distincts : le pont USER ne possède aucune méthode d'administration (impossible à appeler même en modifiant le JavaScript) ; le pont ADMIN exige une session propriétaire déverrouillée.
- Deux bundles UI indépendants partageant le design system et l'identité visuelle.
- Local-first inchangé : aucun compte cloud, aucune connexion Internet requise ; l'IA distante, le Hub Cloud et les mises à jour restent opt-in.

---

## 3. Identité, rôles, sessions et permissions

### 3.1 Comptes et rôles
- Comptes locaux NEMESIS : `owner` (propriétaire, unique, créé au premier lancement/migration) et `user` (standard). Table `roles` extensible pour l'avenir.
- Un seul propriétaire actif ; il ne peut pas être supprimé ni rétrogradé ; il est le seul à pouvoir ouvrir le portail ADMIN.
- Le propriétaire peut créer, désactiver, réactiver, supprimer (avec effacement des données sur confirmation) et réinitialiser le mot de passe des utilisateurs standard.
- Suppression d'un compte : choix explicite de conserver ou supprimer le dossier de profil ; action tracée dans l'audit admin.

### 3.2 Authentification renforcée du propriétaire
- Mots de passe hachés avec `hashlib.scrypt` (stdlib, sel unique par compte, paramètres stockés) — aucune dépendance nouvelle.
- Politique : longueur minimale (12 caractères propriétaire, 8 utilisateur), confirmation, indicateur de robustesse.
- Limitation des tentatives (verrouillage temporaire progressif), délai d'attente entre essais.
- Verrouillage automatique de la session admin après inactivité (paramétrable, ex. 5 min) et à la fermeture de la fenêtre admin.
- Ré-authentification obligatoire pour les opérations très sensibles (gestion des secrets, suppression d'utilisateur, effacement de base, changement de mot de passe propriétaire).
- Option 2FA locale TOTP (stdlib `hmac`/`struct`, sans service externe) à décider (§11).
- Code de récupération propriétaire généré à la création (affiché une seule fois, stocké haché) pour réinitialiser le mot de passe admin sans perdre l'installation — à confirmer.

### 3.3 Capacités d'administration (contrôlées dans le CORE)
`admin.users`, `admin.roles`, `admin.database`, `admin.ai`, `admin.services`, `admin.secrets`, `admin.modules`, `admin.extensions`, `admin.logs`, `admin.metrics`, `admin.settings`, `admin.flags`, `admin.updates`.
- Réservées au rôle `owner` ; toute tentative hors rôle est refusée et journalisée (`denied`).
- Journal d'audit admin dédié : acteur, action, cible, résultat, horodatage, détails sans secret ; consultation réservée au propriétaire.

### 3.4 Permissions personnelles et plafonds
- Les 11 capacités existantes (`files.*`, `network.access`, `ai.external`, `system.*`) restent **par utilisateur** dans son profil.
- Le propriétaire peut fixer un **plafond global** par capacité (dans le CORE) : la permission effective d'un utilisateur est la plus restrictive entre sa permission personnelle et le plafond global. Une règle ou un utilisateur ne peut jamais élargir un plafond global. `files.delete` et `programs.execute` restent verrouillés en `denied`.
- IA : le fournisseur, le modèle, la clé et l'activation sont **globaux (admin)** ; chaque utilisateur garde son consentement `ai.external` / Ollama et sa propre mémoire de conversation. Sans consentement utilisateur, rien ne part vers un fournisseur externe.
- Services cloud / mises à jour / dépôt : configuration **globale (admin)**. L'utilisateur standard voit seulement l'état (service disponible ou non), sans URL technique, jeton ni secret.

---

## 4. Modèle de données et arborescence cible

```
%LOCALAPPDATA%\NEMESIS\
  core\
    core.db            (comptes, hachages, rôles, plafonds, audit admin, drapeaux,
                        registre modules/extensions, autorisations d'extensions,
                        métriques/erreurs agrégées)
    config.json        (paramètres globaux non secrets : IA sans clés, services, mises à jour)
    secrets.json       (DPAPI : clés IA, jeton/HMAC cloud, secrets globaux)
    logs\              (journaux techniques globaux)
  users\<uuid>\
    config.json        (préférences personnelles : thème, dossiers surveillés, catégories, IA : modèle/consentement/mémoire)
    data\nemesis.db    (règles, automatisations, historique, activité, permissions perso, mémoire IA, confirmations)
    secrets.json       (DPAPI : secrets personnels éventuels)
    logs\ reports\ backups\ exports\
  updates\             (téléchargements de mises à jour globaux)
  webview\             (stockage WebView2)
```

**Tables `core.db` (esquisse)**
- `users(id, username UNIQUE, display_name, role, password_hash, password_params, disabled, created_at, updated_at, last_login_at, failed_attempts, locked_until)`
- `role_capabilities(role, capability)` ; `permission_ceilings(capability, mode, scopes_json, updated_at)`
- `admin_audit(id, actor_id, action, target, result, details_json, created_at)`
- `feature_flags(key, enabled, updated_at, updated_by)` ; `module_state(module_id, enabled, updated_at, updated_by)`
- `extensions(id, name, version, manifest_json, enabled, installed_at)` ; `extension_grants(user_id, extension_id, granted, scopes_json)`
- `metric_events(id, kind, name, value, details_json, created_at)` ; `error_events(id, source, message, details_json, created_at)`

**Profils et cycle de vie**
- `UserRuntime` = une instance de service liée à un dossier `users\<uuid>` (réutilise `NemesisService(data_dir=...)` et ses sous-modules).
- `Supervisor` gère les runtimes : démarrage, arrêt, tâches de fond (règles, surveillance), arrêt propre à la fermeture.
- Le runtime propriétaire est créé à la migration ; les runtimes utilisateurs sont créés à la demande (première connexion) ou au démarrage si les automatisations d'arrière-plan sont autorisées.

**Migration depuis le socle v1.0.0**
1. Détection des données existantes à la racine (`config.json`, `data\nemesis.db`, `secrets.json`).
2. Sauvegarde automatique préalable (réutilisation de `core/backup.py` / copie zip horodatée).
3. Création du compte propriétaire (écran dédié : nom, mot de passe + confirmation, politique).
4. Copie (pas déplacement) des fichiers vers `users\<uuid-proprietaire>\`, marqueur de migration idempotent, conservation de la sauvegarde.
5. L'import `agent-windows/` reste réservé au propriétaire ; les autres profils ne l'exécutent pas.
6. Procédure de retour arrière documentée : restaurer la sauvegarde dans la racine et relancer l'ancienne version.
7. Compatibilité : `NemesisService(data_dir=...)` reste utilisable seule (tests existants inchangés) ; le nouveau `CoreRuntime` l'enveloppe.

---

## 5. Découpage ADMIN / USER

### 5.1 NEMESIS ADMIN (propriétaire uniquement — base : interface actuelle complète)
- **Tableau de bord administrateur** : vue globale, nombre d'utilisateurs, état des services, santé base, version, métriques.
- **Utilisateurs & comptes** : liste, création, désactivation, réinitialisation, suppression avec choix des données.
- **Rôles & permissions** : matrice rôles/capacités, plafonds globaux, permissions par utilisateur (lecture/modification encadrée).
- **Base de données** : état, taille, intégrité (`PRAGMA integrity_check`), sauvegarde, export, compactage (`VACUUM`), consultation paginée et expurgée (pas de secret, pas d'accès direct), pas de SQL libre par défaut.
- **IA & fournisseurs** : configuration globale, clés en écriture seule (jamais relues en clair), test de connexion, mémoire, activation.
- **API & services** : Hub Cloud, dépôt de mises à jour, consentements globaux, journalisation associée.
- **Secrets** : inventaire par présence/empreinte masquée, remplacement/suppression, jamais de valeur affichée.
- **Modules & services** : registre des 11 modules avec état honnête (opérationnel / partiel / non commencé), activation/désactivation, drapeaux de fonctionnalités.
- **Extensions** : registre (manifeste, version, activation, signature à venir), autorisations par utilisateur ; le runtime isolé complet reste la Phase 15 du cahier.
- **Journaux & erreurs/perf** : journaux techniques, erreurs capturées, métriques (démarrage, latences du pont, mémoire), filtres et export.
- **Paramètres globaux** : paramètres techniques globaux, valeurs par défaut des profils, rétention des journaux.
- **Mises à jour & versions** : vérification, téléchargement vérifié SHA-256, canaux, rollback (selon l'existant et les décisions Phase 0).

### 5.2 NEMESIS USER (interface simplifiée — nouveau bundle)
- **Assistant NEMESIS** (IA si activée par l'admin et consentie par l'utilisateur ; sinon mode sans IA).
- **Fichiers** : scan, tri, déplacement, renommage, doublons, annulation (uniquement les dossiers autorisés du profil).
- **Automatisations & règles** : règles, planifications, historique d'exécution du profil.
- **Activité** : historique personnel uniquement.
- **Autorisations personnelles** : les 11 capacités, dans la limite des plafonds globaux.
- **Paramètres personnels** : thème, nom de l'assistant, dossiers surveillés, préférences de tri, mémoire IA.
- **Extensions autorisées** : liste des extensions autorisées par l'admin, activation personnelle éventuelle.
- **État des services** : disponible / indisponible / hors ligne, sans paramètres techniques ni secrets.
- **Démarrage & préférences** : démarrage automatique Windows, démarrage de l'application.
- Masqués : clés API, configuration des fournisseurs IA, base de données, paramètres techniques globaux, comptes administrateurs, secrets, configuration avancée des services centraux.

### 5.3 Organisation UI (même identité visuelle)
- Vite multi-entrées : `index.html` (USER) et `admin.html` (ADMIN) ; code partagé `src/shared/` (design system, thème, logo, pont, composants) ; `src/user/` et `src/admin/`.
- Deux fenêtres pywebview distinctes, chacune avec son pont ; l'admin s'ouvre après authentification renforcée (raccourci « NEMESIS Admin » / entrée « Administration »), se verrouille automatiquement, et l'interface utilisateur standard ne contient aucun de ses écrans.
- Écran d'accueil : sélection du profil + mot de passe (ou premier lancement : création du propriétaire). L'onboarding v1 est adapté et conservé côté USER.
- L'interface ADMIN reprend les 11 sections actuelles (aucune dégradation) et ajoute les sections d'administration.

---

## 6. Plan de réalisation par lots

Chaque lot est testé, documenté et validé avant le suivant. Aucun lot ne supprime de fonctionnalité existante.

### Lot 0 — Audit et validation (ce document)
- Livrable : audit, plan, questions de décision.
- Critère : validation explicite de l'utilisateur.

### Lot 1 — Socle CORE : identité, rôles, sessions, audit
- Fichiers : nouveau paquet `desktop/nemesis/identity/` (modèles, stockage `core.db`, hachage scrypt, sessions, politique de capacités), `desktop/nemesis/core/global_store.py` (ou équivalent), adaptations `core/config.py`/`paths.py`.
- Contenu : création du propriétaire, comptes, rôles, politique de mot de passe, verrouillage après tentatives, sessions serveur, expiration/verrouillage d'inactivité, plafonds globaux, audit admin, codes de récupération (selon décision).
- Tests (`desktop/tests/test_identity.py` + non-régression des 29 tests) : hachage/validation, politique, verrouillage, session expirée, refus des capacités admin pour un rôle `user`, plafond global non élargissable, audit sans secret.
- Critère : tests verts, aucune régression.

### Lot 2 — Profils isolés et runtime multi-utilisateur
- Fichiers : `desktop/nemesis/runtime/` (profils, superviseur, migration), adaptations `api/service.py`, `core/backup.py` (effacement/export limités au profil), `core/paths.py`.
- Contenu : arborescence `core/` + `users/<id>/` ; création/migration du profil propriétaire (sauvegarde + idempotence + retour arrière) ; runtime par profil ; tâches de fond par profil ; import `agent-windows/` propriétaire uniquement ; plafonds appliqués dans `PermissionManager`.
- Tests : migration d'une arborescence v1 dans un dossier temporaire ; isolation A/B (règles, activité, mémoire IA, permissions, fichiers de profil) ; effacement local limité au profil ; ancien agent intact ; superviseur (démarrage/arrêt propre).
- Critère : tests verts + démonstration d'isolation, 29 tests existants verts.

### Lot 3 — Ponts séparés et backend d'administration
- Fichiers : `desktop/nemesis/api/user_bridge.py`, `desktop/nemesis/api/admin_bridge.py`, `desktop/nemesis/admin/` (utilisateurs, rôles, base de données, IA/API/secrets, modules/drapeaux, extensions, journaux/métriques, paramètres globaux, mises à jour), `app.py` (instanciation des ponts, ouverture de la fenêtre admin), adaptations `api/service.py`.
- Contenu : liste blanche de méthodes par pont ; session liée au pont (pas de `user_id`/rôle venant de l'UI) ; contrôles de capacités + ré-authentification pour les opérations sensibles ; réponses utilisateur expurgées (pas de config IA, pas de services techniques, pas de secrets) ; backend admin complet ; actions DB encadrées ; métriques/erreurs ; audit de chaque opération admin.
- Tests (`test_rbac_bridge.py`, `test_isolation.py`) : méthodes admin absentes du pont USER ; appel direct refusé même avec arguments forgés ; session admin requise/expirée/verrouillée ; ré-auth ; secrets jamais retournés (statut, audit, logs, vues DB) ; opérations DB tracées ; audit complet.
- Critère : tests d'escalade de privilèges tous refusés, tests verts.

### Lot 4 — Interface USER, interface ADMIN et authentification
- Fichiers : `desktop/ui-src/index.html`, `admin.html`, `vite.config.ts` (multi-entrées), `src/shared/*`, `src/user/*`, `src/admin/*`, `src/types.ts` ; `app.py` (deux fenêtres/ponts), `navigation/registry.tsx` découpé.
- Contenu : écran de connexion/profils ; création du propriétaire au premier lancement ; onboarding USER ; 9 sections USER simplifiées ; interface ADMIN complète (11 sections existantes + nouvelles sections) ; verrouillage auto ; changement de compte ; thème clair/sombre ; identité visuelle conservée ; corrections responsive/accessibilité.
- Vérifications : `npm run typecheck`, `npm run build`, tests noyau, capture/recette manuelle des deux interfaces, comparaison visuelle avec l'existant.
- Critère : les deux interfaces fonctionnent avec le même CORE ; aucune fonctionnalité admin accessible côté USER (test de tentative d'appel + inspection UI) ; recette utilisateur validée.

### Lot 5 — Modules, drapeaux et extensions (périmètre honnête)
- Fichiers : `desktop/nemesis/core/registry.py` (ou `admin/modules.py`), UI admin « Modules & services », « Extensions », UI user « Extensions autorisées ».
- Contenu : registre des 11 modules avec état vérifié ; drapeaux de fonctionnalités appliqués dans le CORE ; registre d'extensions (manifeste JSON, activation, autorisations par utilisateur) ; le runtime isolé d'extensions (processus séparé, signature) reste explicitement **non commencé** (Phase 15 du cahier).
- Tests : un drapeau désactivé bloque l'opération dans le CORE ; une extension non autorisée n'est pas exécutable/listée pour l'utilisateur.

### Lot 6 — Performances et stabilité
- Étape préalable : script de mesure (`desktop/scripts/benchmark_core.py`) et relevé de référence (démarrage, `get_bootstrap`, latences du pont, RAM au repos, taille des bundles, requêtes SQLite), avant toute optimisation.
- Actions : découper `get_bootstrap` (état léger + chargements par page) ; remplacer le polling complet toutes les 15 s par un rafraîchissement léger/événementiel ; chargement différé des pages React (lazy) ; réglages SQLite (`cache_size`, `temp_store`, index manquants, transactions groupées) ; limiter/servir à la demande historique et journaux ; tâches longues (IA, cloud, mises à jour, scan) hors du fil UI avec état d'avancement/annulation ; gestion d'erreurs uniforme et arrêt propre ; mesurer avant/après sur le même poste.
- Contraintes : aucune nouvelle dépendance lourde, aucune fonctionnalité supprimée, 29 tests + nouveaux tests verts, gain démontré par chiffres (sinon optimisation non retenue).
- Critère : rapport avant/après, tests verts, pas de régression fonctionnelle.

### Lot 7 — Packaging, documentation, CI et recette finale
- Packaging : un exécutable embarquant les deux bundles ; raccourcis « NEMESIS » (USER) et « NEMESIS Admin » ; mise à niveau de l'installateur sans perte de profils ; choix explicite conserver/supprimer les données à la désinstallation (point cahier ouvert) ; `--check` adapté.
- Documentation : `ARCHITECTURE.md`, `API.md`, `SECURITE.md`, `INSTALLATION.md`, `ROADMAP.md`, `AUDIT_ET_PLAN_ADMIN_USER.md` (statuts), `RECETTE_MANUEL.md` (parcours USER et ADMIN), `AUDIT_PHASE0.md` mis à jour.
- Vérifications : build complet, tests locaux, CI verte (3 jobs), installation/désinstallation silencieuse, recette manuelle utilisateur.
- Livrable final : NEMESIS ADMIN + NEMESIS USER fonctionnels, CORE sécurisé, isolation multi-utilisateurs, performances mesurées, docs et tests, avec tableau de statut (terminé / partiel / non commencé).

---

## 7. Risques, dépendances et parades

| Risque | Impact | Parade |
|---|---|---|
| Perte de données lors de la migration v1 → profils | Élevé | Sauvegarde automatique avant migration, copie et non déplacement, marqueur idempotent, test de migration, retour arrière documenté |
| Escalade de privilèges (UI → CORE) | Critique | Ponts à liste blanche, session serveur liée à la fenêtre, aucun rôle/user_id accepté de l'UI, contrôles CORE, ré-auth, tests d'attaque automatisés |
| Fuite de données entre profils | Élevé | Bases/config/secrets physiquement séparés par dossier ; l'admin ne voit que métadonnées/agrégats ; vues DB expurgées ; logs sans contenu intime ; tests croisés |
| Fuite de secrets | Critique | DPAPI, UI admin en écriture seule, présence/empreinte uniquement, audit sans secret, tests logs/audit/export/vues |
| Régression fonctionnelle (29 tests, 11 sections) | Élevé | `NemesisService` conservé compatible ; 11 sections conservées dans ADMIN ; tests + CI à chaque lot ; aucune suppression |
| Limite de l'isolation applicative (même compte Windows) | Moyen | Documenter clairement ; recommander des comptes Windows distincts pour une isolation OS ; option chiffrement au repos évaluée si exigée |
| Mot de passe propriétaire perdu | Moyen | Code de récupération à définir, procédure de secours documentée (accès disque + audit) |
| Fenêtres pywebview multiples et `js_api` par fenêtre | Moyen | Vérifier tôt (spike technique au Lot 3/4) la version `pywebview==6.2.1` ; repli sans port TCP si besoin (IPC local nommé) |
| Coût des contrôles d'accès sur les performances | Faible/Moyen | Vérification session/capacités en mémoire, pas de requête lourde par appel ; mesures avant/après |
| Sur-ingénierie / scope trop large | Moyen | Lots courts, livrables explicites, registre des modules honnête, ce qui relève des phases ultérieures reste signalé |
| Packaging double interface | Moyen | Chemins relatifs PyInstaller, test `--check`, installation/désinstallation silencieuse, CI |
| Non-régression des composants historiques | Élevé | `agent-windows/`, `cloud-hub/`, `frontend/` non modifiés ; tests agent 9/9 conservés |

**Dépendances** : aucune dépendance externe obligatoire nouvelle (scrypt et TOTP via stdlib ; métriques via `ctypes` ou `psutil` seulement si nécessaire) ; WebView2 et Inno Setup inchangés ; pas de service cloud requis. Les décisions du §11 conditionnent les lots 1, 2 et 4.

---

## 8. Compatibilité avec le cahier des charges initial — statut des 11 modules

| Module | État après cette phase (prévu) | Précision |
|---|---|---|
| 1. NEMESIS CORE | 🟡 Partiel | Identité, rôles, sessions, permissions, ponts, audit ajoutés ; planificateur/orchestrateur/explicateur complets restent Phase 5 |
| 2. Windows Control | 🟡 Partiel | Fichiers uniquement (tri, renommage, déplacement, undo, doublons) ; applications/fenêtres/paramètres non commencés |
| 3. Document Manager | 🟡 Partiel | PDF + Excel ; Word, texte, métadonnées, recherche, OCR, conversions non commencés |
| 4. PC Monitor | ⚪ Non commencé | Les métriques admin (démarrage, latence, mémoire du CORE) ne constituent pas PC Monitor |
| 5. Automation Engine | 🟡 Partiel | Règles, cron, watchdog, idempotence ; branches, séquences, reprise/annulation non commencées |
| 6. Web Navigator | ⚪ Non commencé | — |
| 7. Dev Assistant | ⚪ Non commencé | — |
| 8. Memory Engine | 🟡 Partiel | Mémoire de conversation IA par profil, effacement ; recherche/édition/suppression sélective non commencées |
| 9. Media Manager | ⚪ Non commencé | — |
| 10. Extension Manager | 🟡 Registre seulement | Registre, activation et autorisations par utilisateur ; Sandbox, SDK, catalogue, signature = Phase 15 |
| 11. Permission & Security Manager | 🟡 Partiel → renforcé | 3 états, scopes, plafonds globaux, rôles, sessions, audit ; autorisations temporaires et révocation à compléter (Phase 4 du cahier) |

---

## 9. Ce qui ne sera pas fait dans cette phase (honnêteté de périmètre)

- Le runtime isolé d'extensions (processus séparé, signature, catalogue) : Phase 15.
- Les modules PC Monitor, Web Navigator, Dev Assistant, Media Manager et les compléments des modules partiels : phases officielles suivantes.
- La signature numérique des binaires et des mises à jour (certificat absent) : décision Phase 0, hors périmètre.
- La réécriture de `agent-windows/`, `cloud-hub/` ou `frontend/` : non nécessaire, non modifiés.
- Le chiffrement au repos de l'ensemble des bases de profils : non prévu par défaut (à décider §11).

---

## 10. Décisions validées par l'utilisateur (23/12/2026)

1. **Comptes** : comptes locaux NEMESIS, indépendants des comptes Windows ; rôles `owner` (propriétaire unique, seul accès ADMIN) et `user` (standard).
2. **Authentification admin** : mot de passe `hashlib.scrypt` + politique de robustesse + anti-force brute et verrouillage automatique d'inactivité + ré-authentification ; **TOTP obligatoire** ; **codes de récupération** à usage unique.
3. **Interfaces** : deux interfaces distinctes, deux bundles, deux ponts Python à liste blanche dans le même processus ; démarrage par défaut sur NEMESIS USER ; raccourci séparé « NEMESIS ADMIN » ; l'interface ADMIN reprend les 11 sections actuelles sans dégradation.
4. **Stockage** : `core/` + `users/<uuid>/`, sauvegarde automatique, migration non destructive et procédure de retour arrière.
5. **Automatisations** : les automatisations autorisées peuvent continuer hors session utilisateur, avec contrôle et désactivation possible par l'administrateur.
6. **Base de données admin** : opérations encadrées uniquement, sans SQL libre.
7. **Protection au repos** : DPAPI pour les secrets + isolation applicative par profils, avec documentation claire des limites (compte Windows partagé).
8. **Version cible** : NEMESIS **1.1.0**.

---

## 11. Statut d'avancement des lots

| Lot | Statut | Preuve / remarque |
|---|---|---|
| 1 — Socle CORE : identité, rôles, sessions, audit | ✅ Terminé | Bibliothèque `nemesis.identity` + plafonds dans `PermissionManager` ; **71 tests noyau verts** (29 existants + 42 nouveaux : 34 identité, 8 plafonds) ; non encore branchée à l'application (Lots 2-3) |
| 2 — Profils isolés et runtime multi-utilisateur | ⚪ Non commencé | — |
| 3 — Ponts séparés et backend d'administration | ⚪ Non commencé | — |
| 4 — Interface USER, interface ADMIN et authentification | ⚪ Non commencé | — |
| 5 — Modules, drapeaux et extensions | ⚪ Non commencé | — |
| 6 — Performances et stabilité | ⚪ Non commencé | — |
| 7 — Packaging, documentation, CI et recette finale | ⚪ Non commencé | — |

### Détail du Lot 1 livré

- **Paquet `desktop/nemesis/identity/`** : `passwords.py` (scrypt N=2^14, r=8, p=1, sel 16 octets, comparaison à temps constant, bornes anti-hachages forgés, politique 12 caractères / 3 classes pour le propriétaire, 8 caractères / 2 classes pour un utilisateur), `totp.py` (RFC 6238/4226, SHA-1, 6 chiffres, 30 s, fenêtre ±1 pas, anti-rejeu par pas de temps mémorisé), `recovery.py` (10 codes `XXXX-XXXX-XXXX` à usage unique sur alphabet sans ambiguïté, hachés scrypt), `sessions.py` (jetons `secrets.token_urlsafe(32)`, inactivité 5 min, absolue 8 h, révocation par jeton/utilisateur/globale, suivi de ré-authentification), `store.py` (`core/core.db`, schéma v1 via `PRAGMA user_version`, sauvegarde/refus d'une base plus récente, journal `admin_audit` protégé par déclencheurs `NO UPDATE`/`NO DELETE`), `policy.py` (13 capacités `admin.*` réservées au propriétaire, 8 capacités sensibles soumises à ré-authentification, mode effectif = le plus restrictif, refus par défaut), `audit.py` (expurgation récursive des clés sensibles et troncature), `auth.py` (orchestration propriétaire/utilisateurs/sessions/TOTP/récupération/plafonds).
- **`desktop/nemesis/core/paths.py`** : ajout de `core_dir()`, `core_db_path()`, `core_secrets_path()`, `users_dir()`, `user_profile_dir()` (refuse tout identifiant ambigu ou hors racine) ; `ensure_dirs()` et l'arborescence v1.0 sont inchangés.
- **`desktop/nemesis/security/permissions.py`** : `ceilings_provider` optionnel ; sans fournisseur, comportement v1.0 identique ; `check()` applique le plafond (le plus restrictif gagne, y compris sur `override="auto"`) ; `set()` refuse d'élever au-dessus du plafond ; fournisseur en erreur ou valeur invalide → `denied` ; `files.delete` et `programs.execute` restent verrouillés.
- **Version** : `__version__ = "1.1.0"`, `packaging/version_info.txt`, `packaging/installer.iss` (valeur par défaut ; `ui-src/package.json` reste à aligner au Lot 7).
- **Tests** : `desktop/tests/test_identity.py` (34 tests) et `desktop/tests/test_permission_ceilings.py` (8 tests) ; exécution locale `desktop\.venv\Scripts\python.exe -m unittest discover -s tests` → **71 tests OK**.

---

## 12. Prochaine étape

1. Lot 1 livré et vérifié localement ; en attente de commit/push et de la CI.
2. Proposer le périmètre exact du **Lot 2** (profils isolés, runtime multi-utilisateur, migration sauvegardée) et attendre confirmation avant modification.
3. Annoncer avant chaque modification importante : objectif, fichiers, risques, retour arrière.
