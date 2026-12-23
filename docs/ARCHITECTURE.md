# Architecture de NEMESIS Desktop

## 1. Vue d'ensemble

NEMESIS Desktop est une application Windows **locale d'abord** composée de trois couches :

```
┌──────────────────────────────────────────────────────────────────────┐
│  Interface React (desktop/ui-src → desktop/ui-dist)                  │
│  React 19 · Vite 6 · Tailwind 4 · TypeScript · 11 sections           │
│  window.pywebview.api.<méthode>(...)                                  │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ pont js_api pywebview (WebView2, sans port TCP)
┌───────────────────────────────▼──────────────────────────────────────┐
│  Façade applicative — nemesis.api.service.NemesisService            │
│  Bootstrap, paramètres, permissions, fichiers, règles, IA, services, │
│  sauvegardes, mises à jour, dialogues natifs                         │
└───────┬───────────────┬───────────────┬───────────────┬──────────────┘
        │               │               │               │
┌───────▼──────┐ ┌──────▼───────┐ ┌─────▼───────┐ ┌─────▼─────────────┐
│ core/        │ │ security/    │ │ engine/     │ │ rules/ ai/ cloud/ │
│ chemins,     │ │ chemins sûrs,│ │ tri, docs,  │ │ règles+cron,      │
│ config, DB,  │ │ permissions, │ │ exécuteur   │ │ fournisseurs IA,  │
│ réseau,      │ │ DPAPI,       │ │ idempotent, │ │ connecteur Cloud  │
│ backup,      │ │ confirmations│ │ surveillance│ │ facultatif        │
│ updates,     │ │              │ │             │ │                   │
│ autostart    │ │              │ │             │ │                   │
└───────┬──────┘ └──────┬───────┘ └─────┬───────┘ └─────┬─────────────┘
        │               │               │               │
┌───────▼───────────────▼───────────────▼───────────────▼─────────────┐
│  Stockage local : %LOCALAPPDATA%\NEMESIS (ou NEMESIS_DATA_DIR)       │
│  SQLite WAL (data\nemesis.db) · config.json · secrets.json (DPAPI)   │
│  logs\ · reports\ · backups\ · updates\ · exports\ · webview\        │
└──────────────────────────────────────────────────────────────────────┘
        │ (uniquement si activé + autorisé + en ligne)
        ▼
   Services facultatifs : Ollama local · fournisseurs IA distants ·
   Hub Cloud NEMESIS (Cloudflare Worker) · GitHub Releases
```

**Décisions structurantes**

| Décision | Raison |
|---|---|
| Python 3.13 + pywebview (WebView2) + React/Vite/Tailwind | Réutilise l'interface React existante sans serveur local ni port TCP ; le pont `js_api` est plus sûr qu'une API HTTP locale. |
| SQLite WAL local | Requêtes concurrentes (boucle noyau, UI), fichiers uniques faciles à sauvegarder, aucun service externe. |
| Données dans `%LOCALAPPDATA%\NEMESIS` | Pas de droits admin, isolation par utilisateur, mode portable possible. |
| Secrets chiffrés DPAPI | Aucune clé en clair, aucune clé dans le code, liée au compte Windows. |
| Exécuteur idempotent avec liste blanche | Les événements de fichiers peuvent être répétés (surveillance + file locale) ; chaque tâche est dédupliquée. |
| Permissions à 3 niveaux + confirmation | Toute action sensible est explicite et traçable ; valeurs par défaut prudentes. |
| IA/Cloud désactivés par défaut | Aucun transfert silencieux de données. |
| `agent-windows/` conservé intact | Ne casse pas une installation Hub existante ; le Desktop importe les données legacy sans modifier l'original. |

## 2. Modules du noyau

### `nemesis.core`

- **`paths.py`** — `app_data_dir()` : `NEMESIS_DATA_DIR` > mode portable (`nemesis.portable` ou `data\nemesis.db` à côté de l'exécutable) > `%LOCALAPPDATA%\NEMESIS`. `ensure_dirs()` crée `logs/`, `reports/`, `backups/` puis `data/`, `updates/`, `exports/` (via `NemesisService`). `legacy_agent_dir()` localise l'ancien agent (`NEMESIS_LEGACY_AGENT_DIR`, `../agent-windows`, dossiers voisins de l'exécutable).
- **`config.py`** — `DEFAULT_CONFIG` (nom de l'assistant, thème, dossiers surveillés, catégories, options de tri, IA `none`, services désactivés), fusion profonde, normalisation/validation, catégories par extension, chemins surveillés résolus (`resolved_folders`), `public_config()` (sans secrets).
- **`db.py`** — `LocalDatabase` : SQLite en mode WAL, schéma v2. Tables : `processed_tasks` (idempotence), `local_queue`, `file_moves` (undo par lot), `activity_logs` (avec drapeau `synced`), `rules`, `rule_runs`, `permissions`, `permission_events`, `pending_confirmations`, `settings`, `integrations`, `ai_messages`. Fournit journaux, file locale, lots, règles, confirmations, export/effacement, et import legacy unique.
- **`connectivity.py`** — `check_internet()` : état de connexion local WinINet (`InternetGetConnectedState`), avec repli TCP court vers `1.1.1.1:53` si WinINet ne conclut pas ; aucune donnée utilisateur transmise. `NetworkMonitor` sonde périodiquement (20 s par défaut) dans un thread dédié et signale les changements en ligne/hors ligne.
- **`autostart.py`** — démarrage automatique via `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, valeur `NEMESIS` = `"<chemin exe>" --autostart-start` (ou `pythonw -m nemesis --autostart-start` en sources). Aucun droit admin.
- **`backup.py`** — export de données JSON **sans secrets**, export de config, sauvegarde de la base, restauration de configuration assainie (validation + sauvegarde préalable automatique), effacement local avec sauvegarde de sécurité.
- **`updates.py`** — lecture de la dernière release GitHub (`api.github.com/repos/<owner>/<repo>/releases/latest`), parsing du fichier de checksums, comparaison de versions, téléchargement avec vérification **SHA-256** obligatoire.

### `nemesis.security`

- **`safety.py`** — `is_safe_path()` / résolution des racines autorisées : refus des chemins hors périmètre et des traversées, nettoyage des noms de fichiers et filtrage des fichiers temporaires ignorés.
- **`permissions.py`** — `PermissionManager` : 11 capacités (`CAPABILITIES`), modes `allowed` / `confirm` / `denied`, scopes (dossiers) facultatifs, calcul de décision (`inherit`/`auto` + règle), création de confirmations en attente (`pending_confirmations`), résolution (approuver/refuser), journal `permission_events`.
- **`dpapi.py`** — coffret de secrets (`secrets.json`) chiffré par Windows DPAPI (portée utilisateur) ; jamais exposé dans les exports, journaux ou réponses `status()`.

### `nemesis.engine`

- **`sorter.py`** — catégorisation par extension, nettoyage des noms, détection de doublons par empreinte **SHA-256**, plan de tri (simulation ou réel), isolement des doublons, `rename_single_file`.
- **`doc_processor.py`** — extraction de texte PDF (`pypdf`) et aperçu Excel (`openpyxl`), génération de rapports PDF/Excel dans `reports/`.
- **`executor.py`** — `TaskExecutor` : liste blanche d'actions (`ping`, `organize_folder`, `organize_file`, `move_file`, `rename_file`, `process_pdf`, `process_excel`, `scan_folder`, `notify`, `undo_last`…), vérification des permissions, **idempotence** via `processed_tasks`, gestion de `pending_confirmation` (clé `original_key:confirmed` + `auto_approved=True` après approbation), journalisation d'activité, undo par lot (`file_moves`).
- **`watcher.py`** — `FolderWatcher` : `watchdog` si disponible, sinon repli par interrogation périodique ; scrutation périodique (règles cron et file locale dans la boucle de service) ; filtre des extensions/préfixes ignorés.

### `nemesis.rules`

- **`cron.py`** — parseur cron 5 champs (minute, heure, jour du mois, mois, jour de la semaine) avec `zoneinfo`/`tzdata` ; `UTC`, `ETC/UTC`, `GMT` → `timezone.utc` ; `local`/`system` → fuseau système ; sinon `ZoneInfo`.
- **`engine.py`** — `RuleEngine` : CRUD + validation (`TRIGGERS` : `manual`, `folder.watch`, `schedule.cron` ; `ACTIONS` : `organize`, `move`, `rename`, `process_pdf`, `process_excel`, `scan_folder`, `notify`, `undo_last` ; politiques `inherit` / `auto`), conditions (`extensions`, `name_contains`, `name_regex`, `min_size_bytes`, `max_size_bytes`, `older_than_minutes`, `source_folder`…), exécution, `run_due()`, `handle_file_event()`, `create_default_rules()` (2 règles modèles désactivées).

### `nemesis.ai`

- **`providers.py`** — `PROVIDERS = ("none", "ollama", "gemini", "groq", "openai")`, `PROVIDER_INFO`, `EXTERNAL_AI_DISCLOSURE`, `AIError`, `extract_json_object()`, `AIManager` : `status()`, `configure()` (mode autonome uniquement), `probe()`, `chat()`, `generate_rule()`, `set_preferences()` (consentement/mémoire), mémoire locale facultative (`ai_messages`). Ollama : `http://127.0.0.1:11434` uniquement. Fournisseurs externes : consentement obligatoire, clé lue depuis DPAPI, permissions `ai.external` + `network.access` requises, jamais d'envoi automatique de fichiers. **Mode passerelle (NEMESIS USER)** : `AIManager(..., gateway=AIGateway, profile_id=...)` ne lit plus aucune clé/URL/fournisseur du profil ; `has_key()` renvoie toujours `False`, le consentement de transmission externe n'est exigé que pour un fournisseur externe (Ollama local utilisable hors ligne), chaque envoi exige `explicit_consent=True`, et le statut/historique renvoyés sont expurgés.
- **`gateway.py`** — `AIGateway` (Lot 3) : configuration globale (`core/config.json`), clés API dans le coffre DPAPI (`ai.key.<provider>`), quotas quotidiens global/par profil contrôlés avant appel, métriques/erreurs expurgées écrites atomiquement dans `core/ai_metrics.json`, `admin_status()`, `active_provider()`, mutations fournisseurs/clés/quotas, `invoke()`, `probe()`. Aucune lecture ne crée de fichier (lecture paresseuse).

### `nemesis.cloud`

- **`connector.py`** — `CloudConnector` : `status()` (avec notice `disclosure`), `configure()` (consentement + HTTPS obligatoire hors localhost), `test_connection()` (`GET /api/health`), `sync_once()` (heartbeat, envoi des journaux non synchronisés par lots, récupération des tâches en attente puis envoi des résultats). **Ne fait rien** si `cloud_enabled` est faux ou si la permission `network.access` n'est pas `allowed`.

### `nemesis.api.service`

`NemesisService` orchestre les modules, expose ~50 méthodes publiques (voir [API.md](API.md)), convertit les erreurs en réponses `{ok: false, error: ...}` sans faire planter l'interface, et fait tourner la **boucle locale** (thread daemon `nemesis-core`). Depuis le Lot 3, elle n'est plus exposée directement à pywebview : l'interface passe par un pont à liste blanche (`UserBridge` ou `AdminBridge`, paquet `nemesis.api`), qui filtre les méthodes et les réponses.

| Période | Travail |
|---|---|
| 1 s | `process_local_queue()` (tâches locales en attente) |
| 2 s | `rules.run_due()` (règles `schedule.cron` échues) |
| 15 s | Synchronisation Cloud **uniquement si** `cloud_enabled` ∧ réseau `online` ∧ permission `network.access == allowed` |

Un verrou d'écriture protège config/DB contre les accès concurrents entre la boucle, les événements de surveillance et les appels UI (pywebview exécute les appels `js_api` dans des threads).

## 3. Flux principaux

### Tri d'un dossier

1. L'interface appelle `sort_folder(folder, dry_run)`.
2. `NemesisService` vérifie que le dossier est autorisé (dossiers surveillés + scopes `allowed`), puis construit un plan (catégories, noms nettoyés, doublons SHA-256).
3. Si `dry_run=True`, le plan est renvoyé sans aucune modification.
4. Sinon, chaque opération passe par `TaskExecutor` : permission `files.organize`/`files.move`/`files.rename` → si `confirm`, une confirmation est créée et la tâche s'arrête en `pending_confirmation` ; si `allowed`, l'opération est exécutée et enregistrée dans `file_moves` (lot annulable) et `activity_logs`.
5. L'approbation dans le modal **Confirmations** appelle `resolve_confirmation(id, true)` : l'exécuteur rejoue la tâche avec la clé `original_key:confirmed` et `auto_approved=True`.

### Événement de fichier

1. `FolderWatcher` détecte un événement (`created`, `moved`, `modified`) et appelle `_on_file_event`.
2. `rules.handle_file_event()` évalue les règles `folder.watch` activées (conditions + scope), exécute l'action via `TaskExecutor` et enregistre `rule_runs`.
3. Si `auto_organize` est activé, une tâche `organize_folder` est mise en file (`local_queue`) ; elle est traitée par la boucle (idempotence).

### Règle planifiée

`run_due()` est appelée toutes les 2 s ; pour chaque règle `schedule.cron` activée dont `next_run_at` est échu, elle s'exécute (via `TaskExecutor` pour les actions fichiers), met à jour `last_run_at`/`next_run_at` et journalise.

### Démarrage de l'application

1. `app.py` : `ensure_dirs()`, logging rotatif, `SingleInstance` (mutex `Local\NEMESIS_Desktop_SingleInstance`), `CoreRuntime()`. En mode USER (défaut, `--profile <id>`) : `UserRuntime(core, profile_id, start=True)` + `UserBridge(runtime.service, core)`. En mode ADMIN (`--admin`) : `AdminBridge(core)` (aucun runtime USER démarré).
2. `resolve_ui_url()` : `NEMESIS_UI_DEV_URL` ou `ui-dist/index.html` (ressource PyInstaller via `sys._MEIPASS`).
3. `webview.create_window(..., js_api=bridge)` puis `bridge._bind_window(window)` (ferme la session ADMIN à la fermeture) et `webview.start(storage_path=...)`.
4. L'interface attend `pywebviewready` puis appelle `get_bootstrap()` (USER) ou le cycle ADMIN (`session_status()`, `begin_enrollment()`/`login()`, etc.) ; si `!boot.onboarding_completed`, elle affiche l'onboarding ; sinon l'application. (Les interfaces dédiées sont livrées au Lot 4 ; l'UI embarquée reste celle de la v1.0.0.)
5. Icône de zone de notification (pystray, facultative) ; fermer la fenêtre la masque si la zone de notification est disponible, « Quitter » arrête le service. En sortie : `bridge.lock()` (ADMIN), `runtime.stop()`, `core.close()`.

## 4. Base de données locale (SQLite WAL)

| Table | Rôle |
|---|---|
| `processed_tasks` | Clés d'idempotence, statut, résultat, horodatage |
| `local_queue` | File locale des tâches à exécuter (statut, payload, tentatives) |
| `file_moves` | Journal des déplacements/renommages par `batch_id` pour l'undo |
| `activity_logs` | Journal d'activité (niveau, type, message, détails JSON, `synced` pour le Cloud) |
| `rules` / `rule_runs` | Règles normalisées et historique d'exécution |
| `permissions` / `permission_events` | Modes, scopes, dates ; historique des décisions |
| `pending_confirmations` | Actions en attente d'accord (`kind`, capacité, titre, description, payload, statut) |
| `settings` | Réglages internes (dont dernière migration legacy) |
| `integrations` | État des intégrations facultatives |
| `ai_messages` | Mémoire locale facultative des conversations IA |

La base est accessible uniquement par le processus NEMESIS. Les sauvegardes se font via `backup_database()` (copie cohérente dans `backups/`). Les exports n'incluent jamais `secrets.json`.

## 5. Interface React

- **Aucun routeur URL** : la page active est un état (`localStorage: nemesis:page`), le registre `navigation/registry.tsx` décrit les 11 pages et leurs groupes.
- **Contexte global** (`lib/app-context.tsx`) : `boot` (Bootstrap), `refresh()`, `notify()`, `navigate()`, `openConfirmations()`, `setTheme()`. `boot` contient déjà tout l'état affiché (dashboard, permissions, règles, confirmations, IA, services, activité).
- **Pont** (`lib/bridge.ts`) : `waitForBridge()` attend `pywebviewready`/`window.pywebview.api`, `call(method, ...args)` invoque l'API et nettoie les erreurs (dernière ligne utile).
- **Actions** (`lib/actions.ts`) : `useTask` centralise busy/toasts/erreurs et détecte les réponses `pending_confirmation` pour ouvrir le modal de confirmations ; `usePickFolder`/`usePickFile` appellent les dialogues natifs.
- **Rafraîchissement** : `App.tsx` recharge `get_bootstrap()` toutes les 15 s (suspendu si onglet caché ou modal ouvert) et au retour de focus ; chaque page appelle `refresh()` après action.
- **Thème** : classe `dark` sur `<html>` + variable `color-scheme` ; `setTheme` met à jour l'état local, appelle `update_settings({theme})` et revient en arrière en cas d'échec.
- **Widgets** : `navigation/widgets.tsx` enregistre les 7 widgets du tableau de bord, rendus par `Dashboard.tsx`.
- **Erreurs** : `ErrorBoundary` dans `App.tsx` ; écran dédié si le pont pywebview est absent (page ouverte hors application) ; écran d'erreur si `get_bootstrap` échoue.

## 6. Packaging et exécution

- `desktop/packaging/nemesis.spec` : PyInstaller `--onedir`, point d'entrée `desktop/nemesis_desktop.py`, données `ui-dist/` et `assets/`, icône `.ico`, informations de version Windows. Le hook PyInstaller fourni par pywebview embarque WebView2 (DLL .NET et `WebView2Loader.dll`).
- `desktop/packaging/installer.iss` : installateur Inno Setup par utilisateur (pas d'admin), français/anglais, licence AGPL-3.0, raccourcis menu Démarrer/Bureau, démarrage automatique facultatif (HKCU Run), désinstallation propre préservant `%LOCALAPPDATA%\NEMESIS`.
- `desktop/packaging/build.ps1` : enchaîne build UI → tests → PyInstaller → ISCC → `SHA256SUMS.txt`.

## 7. Ce qui n'est pas fait en v1 (par conception)

- Aucune suppression définitive de fichiers (`files.delete` toujours `denied`, non implémenté).
- Aucune exécution de programmes (`programs.execute` toujours `denied`, non implémenté).
- Aucune installation silencieuse de mise à jour (téléchargement vérifié SHA-256 + lancement manuel de l'installateur).
- Aucune synchronisation multi-utilisateurs du Hub Cloud (le Hub reste un module facultatif mono-agent ; le Desktop est le produit principal).

## 8. Identité administrateur, runtime, ponts et IA globale (NEMESIS 1.1.0 — Lots 1-3)

> **Architecture corrigée** : NEMESIS USER n'a ni compte ni mot de passe (démarrage direct dans un profil local) ; NEMESIS ADMIN est le seul portail authentifié (propriétaire unique). Les paquets `desktop/nemesis/identity/`, `desktop/nemesis/runtime/`, `desktop/nemesis/admin/`, la passerelle IA et les ponts `UserBridge`/`AdminBridge` sont livrés et testés (**110 tests noyau verts**). `app.py` expose désormais un pont à liste blanche par mode ; les deux interfaces dédiées restent à réaliser au Lot 4 (l'UI embarquée reste celle de la v1.0.0).

### Paquet `nemesis.identity` (propriétaire uniquement)

| Module | Rôle |
|---|---|
| `passwords.py` | Hachage/vérification scrypt (paramètres bornés, comparaison en temps constant), politique de mot de passe du propriétaire (≥ 12 caractères, ≥ 3 classes) |
| `totp.py` | HOTP/TOTP RFC 4226/6238 (SHA-1, 6 chiffres, 30 s, fenêtre ±1 pas, anti-rejeu), URI `otpauth://`, secret base32 |
| `recovery.py` | Génération de 10 codes de récupération à usage unique, normalisation, hachage/vérification |
| `sessions.py` | `SessionManager` / `SessionContext` : jetons aléatoires, expiration d'inactivité et absolue, révocation, suivi de ré-authentification (rôle `owner`) |
| `store.py` | `IdentityStore` : `core/core.db`, schéma v1 versionné par `PRAGMA user_version` (`admin_owner` unique, `permission_ceilings`, `recovery_codes`, `admin_audit` append-only) |
| `policy.py` | 13 capacités `admin.*`, 8 capacités sensibles (ré-authentification), règle propriétaire unique (`ROLES = ("owner",)`), calcul du mode le plus restrictif, exceptions `PolicyError`/`AuthenticationRequired`/`ReauthRequired` |
| `audit.py` | `AdminAudit` : journalisation expurgée (clés sensibles masquées, valeurs tronquées) |
| `auth.py` | `AuthService` : enrôlement/connexion du propriétaire (TOTP obligatoire), sessions, ré-authentification, changement de mot de passe, récupération, plafonds, audit — aucune API de compte standard |

### Paquet `nemesis.runtime` (Lot 2)

| Module | Rôle |
|---|---|
| `profiles.py` | `LocalProfile`, validation stricte de l'identifiant (`[a-z0-9][a-z0-9_-]{0,31}`), `ensure_profile`, `list_profiles`, `create_profile`, `rename_profile`, `delete_profile` (profil `local` protégé) ; `profile.json` sans aucune donnée d'authentification |
| `migration.py` | Détection v1.0, sauvegarde zip préalable dans `backups/`, copie vers `profiles/local/` (racine intacte), refus d'écraser un profil non vide, marqueur idempotent `core/migration.json`, `restore_backup()` protégé contre les traversées de chemin |
| `core_runtime.py` | `CoreRuntime` : possède `core/`, migration automatique optionnelle, plafonds lus/cachés sans créer `core.db`, `ceilings_provider()` fail-closed, `owner_configured()`, `auth_service()` paresseux, `global_config()`, `secrets_store()`, `ai_gateway()`, `open_profile()` ; coffre et vérificateur réseau injectables pour les tests |
| `user_runtime.py` | `UserRuntime` : un par profil local, enveloppe `NemesisService(data_dir=profil, auto_legacy=False, ceilings_provider=core.ceilings_provider, ai_gateway=core.ai_gateway(), profile_id=profil.id)`, `start()`/`stop()`, aucune session ni jeton ; ne reçoit jamais `core/core.db` |

### Paquet `nemesis.core.global_config`, `nemesis.ai.gateway` et `nemesis.admin` (Lot 3)

| Module | Rôle |
|---|---|
| `core/global_config.py` | `GlobalConfigStore` : lecture/écriture atomique de `core/config.json` (fournisseurs, modèle par défaut, quotas, services, `cloud_consent`, paramètres globaux, modules, drapeaux, extensions) ; aucune clé API ; valeurs par défaut sans écriture disque |
| `ai/gateway.py` | `AIGateway` : passerelle IA globale (statut admin, fournisseur actif, clés dans le coffre `ai.key.<provider>`, quotas quotidiens global/par profil, métriques expurgées, `probe`, `invoke`) |
| `admin/service.py` | `AdminService` : enrôlement/connexion/session/ré-auth via `AuthService`, plafonds, profils locaux CRUD, permissions par profil, `admin.ai*`, services globaux, secrets en écriture seule, base encadrée (listes blanches tables/secrets, export expurgé), modules/drapeaux/extensions, logs techniques expurgés, paramètres globaux, mises à jour (SHA-256 vérifié), audit, métriques, import legacy agent |
| `api/user_bridge.py` | `UserBridge` : liste blanche USER (39 méthodes), assainissement état/services/IA, wrappers IA structurés, onboarding restreint aux clés personnelles |
| `api/admin_bridge.py` | `AdminBridge` : pont ADMIN à méthodes explicites, jeton privé jamais retourné ni accepté en paramètre, session liée au pont et à la fenêtre, `lock()`, wrappers de toutes les opérations `AdminService` |

### Intégrations

- **`core/paths.py`** : `core_dir()`, `core_db_path()`, `core_secrets_path()`, `core_config_path()`, `core_ai_metrics_path()`, `profiles_dir()`, `profile_dir(profile_id)` (validation stricte), `default_profile_dir()` ; `ensure_dirs()` et l'arborescence v1.0 sont inchangés.
- **`security/permissions.py`** : `PermissionManager(..., ceilings_provider=None)` optionnel. Sans fournisseur, comportement v1.0 identique. Avec fournisseur, `check()` applique le plafond global (le plus restrictif gagne, y compris sur `override="auto"`) et `set()` refuse de dépasser le plafond ; erreur ou valeur invalide du fournisseur → `denied`. `files.delete` et `programs.execute` restent verrouillés.
- **`api/service.py`** : paramètres optionnels `ceilings_provider` et `ai_gateway`/`profile_id` ; `ai_set_preferences()` ; onboarding via la passerelle si présente ; comportement autonome v1.0 conservé sans passerelle.
- **`app.py`** : plus de `js_api=service` ; `run_desktop(debug, admin, profile_id)` choisit le pont (`AdminBridge` ou `UserRuntime`+`UserBridge`), `--admin`/`--profile`, `_bind_window`, verrouillage/arrêt propre en `finally`.
- **Stockage** : `core/core.db` (propriétaire, plafonds, audit), `core/secrets.json` (DPAPI : `identity.totp.owner`, `ai.key.<provider>`, secrets services), `core/config.json` (configuration globale non secrète), `core/ai_metrics.json` (métriques expurgées), `profiles/<id>/` (données du profil local).
- **Schéma `core.db` v1** : `admin_owner`, `permission_ceilings`, `recovery_codes`, `admin_audit` (+ index et déclencheurs). Une base plus récente que l'application est refusée ; l'initialisation est idempotente.

### Tests

- `desktop/tests/test_identity.py` (33 tests) : scrypt, politique propriétaire, vecteurs RFC 6238, anti-rejeu TOTP, codes de récupération, verrouillage progressif persistant, sessions (inactivité/absolue/révocation), ré-authentification, politique anti-escalade, audit append-only et expurgé, schéma propriétaire unique, DPAPI Windows.
- `desktop/tests/test_permission_ceilings.py` (8 tests) : plafonds `denied`/`confirm`/`allowed`, verrouillage `files.delete`/`programs.execute`, fail-closed, scopes, non-régression sans fournisseur.
- `desktop/tests/test_runtime.py` (8 tests) : démarrage USER sans compte ni `core.db`, absence de données d'auth dans les profils, isolation A/B, plafonds appliqués côté USER, fail-closed sur base corrompue, aucune surface admin exposée, propriétaire indépendant et optionnel.
- `desktop/tests/test_migration.py` (6 tests) : détection v1.0, sauvegarde zip, copie sans déplacement, racine intacte, idempotence, refus d'écrasement, retour arrière, rejet des chemins malveillants, ouverture du profil migré.
- `desktop/tests/test_ai_gateway.py` (6 tests) : lecture seule sans création de fichier, validation fournisseurs/URL/délais, clés uniquement dans le coffre, quotas bloquant avant appel, métriques expurgées/persistantes/atomiques, `probe` hors ligne.
- `desktop/tests/test_bridges.py` (20 tests) : liste blanche exacte du pont USER et absence de surface admin/identité, arguments forgés rejetés, session requise/expirée/verrouillée/liée au pont et à la fenêtre, ré-authentification sensible, secrets jamais retournés, audit expurgé, profils/plafonds, `admin.ai*`/services/modules/drapeaux/extensions, base encadrée/export expurgé, logs expurgés et mise à jour sans SHA-256 refusée, mot de passe/récupération, IA USER indisponible structurée, permissions + consentement + notice, mémoire, Ollama local hors ligne, quotas global/par profil, pannes expurgées, isolation IA/admin, profil migré ignoré, absence de fichiers `core/` au démarrage USER.

### Accès à l'intelligence artificielle (correction du 23/12/2026 — Lot 3 livré)

- **Configuration globale ADMIN** : fournisseurs (Gemini, Groq, OpenAI-compatible, Ollama local), activation/désactivation, modèles et modèle par défaut, paramètres globaux (URL locale/OpenAI-compatible, délais), quotas de requêtes, clés API en écriture seule. Non secret dans `core/config.json`, clés chiffrées DPAPI dans `core/secrets.json` (`ai.key.<provider>`), métriques/erreurs expurgées dans `core/ai_metrics.json`. Capacité `admin.ai` sensible : session propriétaire + ré-authentification, audit.
- **Passerelle IA partagée dans le CORE** : `CoreRuntime` fournit une passerelle (configuration globale + clés) injectée dans `UserRuntime` → `NemesisService`/`AIManager`. Pour chaque requête USER, la passerelle vérifie côté Python : fournisseur activé et configuré, clé présente, permissions effectives `ai.external`/`network.access` (plafonds globaux), consentement explicite (et consentement de transmission pour un fournisseur externe), quota, réseau. Elle retourne un statut public expurgé et des erreurs structurées si l'IA est indisponible (aucun plantage).
- **USER sans surface technique** : accès complet à l'assistant IA et aux fonctions IA des modules avec les modèles configurés par ADMIN ; aucune clé, aucun paramètre fournisseur, aucune méthode de configuration/`probe` dans le pont USER. Le profil ne conserve que mémoire IA, préférences, consentement et permissions personnelles.
- **Compatibilité** : `NemesisService` autonome (sans passerelle) garde le comportement IA v1.0.0 par profil (29 tests noyau inchangés) ; `UserRuntime` utilise exclusivement la configuration globale ADMIN et ignore les éventuelles clés/`provider` héritées d'un profil migré.
