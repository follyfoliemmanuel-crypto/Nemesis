# Phase « NEMESIS ADMIN & NEMESIS USER » — audit de l'existant et plan de réalisation

> Statut : **architecture corrigée validée le 23/12/2026** — Lots 1, 2 et 3 livrés et testés ; Lot 4 (interfaces) à venir.
> Base : `main` (CI verte), NEMESIS **1.1.0**.
> Ce document complète le cahier des charges officiel ; il ne le remplace pas.

---

## 1. Audit de l'existant (socle v1.0.0)

### 1.1 Vue d'ensemble factuelle

| Élément | État | Preuve / emplacement |
|---|---|---|
| Noyau Python 3.13 | ✅ Opérationnel | `desktop/nemesis/` |
| Interface React 19 / Vite 6 / Tailwind 4 / TS | ✅ Opérationnelle | `desktop/ui-src/`, 11 sections |
| Tests noyau | ✅ 29/29 en local et CI | `desktop/tests/test_desktop.py` (préservés) |
| Tests ancien agent | ✅ 9/9 | `agent-windows/` (non modifié) |
| Packaging Windows | ✅ Fonctionnel | `desktop/packaging/build.ps1`, `nemesis.spec`, `installer.iss` |
| CI GitHub Actions | ✅ Verte | `.github/workflows/ci.yml` — 3 jobs |
| Dépôt public | ✅ En ligne | `https://github.com/follyfoliemmanuel-crypto/Nemesis` |
| Documentation | ✅ À jour | `docs/` |

### 1.2 Ce qui est réutilisable et déjà opérationnel

**Noyau (`desktop/nemesis/`)**
- `core/db.py` : SQLite WAL, `SCHEMA_VERSION = 2`, 12 tables, 4 index, une connexion unique `check_same_thread=False` protégée par `RLock`.
- `core/paths.py` : racine `%LOCALAPPDATA%\NEMESIS` (surcharge `NEMESIS_DATA_DIR`, mode portable), sous-dossiers `data/`, `logs/`, `reports/`, `backups/` ; `updates/` et `exports/` ajoutés par le service. Ajouts v1.1 : `core/` et `profiles/`.
- `core/config.py` : `config.json` (assistant, thème, dossiers surveillés, catégories, IA, services), sauvegarde/restauration, import ancien agent, `public_config()` sans secret.
- `core/backup.py`, `core/autostart.py`, `core/connectivity.py`, `core/updates.py` : export/restauration/sauvegarde/effacement, démarrage auto HKCU, détection réseau, mises à jour GitHub Releases + SHA-256.
- `security/permissions.py` : 11 capacités en 3 états (`allowed` / `confirm` / `denied`) + scopes ; `files.delete` et `programs.execute` verrouillés en `denied` ; plafonds globaux optionnels (v1.1).
- `security/dpapi.py` : `SecretStore` chiffré DPAPI (`secrets.json`), écriture atomique ; les secrets ne sont jamais dans `config.json`.
- `security/safety.py` : assainissement des noms, contrôle des chemins autorisés.
- `engine/executor.py`, `engine/sorter.py`, `engine/doc_processor.py`, `engine/watcher.py` : actions fichiers, tri, PDF/Excel, surveillance.
- `rules/engine.py`, `rules/cron.py` : règles, cron, déclencheurs, historique d'exécution.
- `ai/providers.py` : `none` par défaut, Ollama local facultatif, Gemini/Groq/OpenAI opt-in avec consentement, permission `ai.external`, mémoire de conversation.
- `cloud/connector.py` : connecteur Hub Cloud facultatif (consentement, HMAC, jeton chiffré).
- `api/service.py` : façade `NemesisService` (~55 méthodes publiques) testable sans UI.

**Interface (`desktop/ui-src/src/`)**
- 11 sections : Tableau de bord, Assistant, Fichiers, Automatisations, Workflows, Règles, Autorisations, Activité, IA, Paramètres, Services.
- Design system, identité visuelle sombre/clair, logo, sidebar/topbar, onboarding, modales de confirmation, toasts, `AppContext`, pont `window.pywebview.api`.
- Build Vite → `desktop/ui-dist/` (un seul point d'entrée HTML aujourd'hui).

**Packaging / CI**
- `--onedir` PyInstaller + Inno Setup 6, `--check` noyau, `SHA256SUMS.txt`, workflow CI 3 jobs.

### 1.3 Écarts par rapport à la phase

| Exigence | Constat v1.0.0 |
|---|---|
| Deux expériences distinctes ADMIN / USER | ❌ Inexistant : une seule interface complète expose tout |
| Portail ADMIN privé (DB, IA/API, secrets, modules, extensions, logs, erreurs/perf, paramètres globaux, flags, mises à jour) | ❌ Inexistant |
| Interface USER immédiatement utilisable, sans compte | ✅ Proche de l'existant (démarrage direct) mais mélangée aux réglages techniques (IA, services, sauvegardes) |
| CORE : séparation stricte des opérations USER et ADMIN | ❌ Inexistant : aucune notion de session, rôle ou pont distinct |
| Protection des secrets côté USER | ⚠️ Partiel : clés chiffrées DPAPI, mais `ai_configure`/`configure_services` appelables depuis l'unique pont |
| Journalisation des opérations administratives | ❌ Inexistant |
| Surveillance des erreurs et performances | ❌ Inexistant |
| Choix explicite conserver/supprimer les données à la désinstallation | ❌ Toujours ouvert (Phase 0) |
| Optimisation des performances | ⚠️ Non mesurée (voir §7) |

### 1.4 Constats de sécurité précis

1. **Aucune authentification** : toute personne devant la fenêtre ouverte utilise toutes les fonctions.
2. **Pont pywebview exhaustif** : `app.py` crée `webview.create_window(..., js_api=service)` ; pywebview expose toutes les méthodes publiques. Il faut deux ponts à liste blanche avec contrôles serveur.
3. **Méthodes sensibles aujourd'hui appelables** : `update_settings`, `restore_config`, `export_data`, `export_config`, `backup_database`, `wipe_local_data`, `open_data_folder`, `open_url`, `ai_configure`, `configure_services`, `check_updates`, `download_update`, `set_permission`, etc.
4. **Surface SQLite** : aucune couche SQL exposée à l'UI aujourd'hui ; à conserver (backend admin encadré, sans SQL libre).
5. **Secrets** : DPAPI lié au compte Windows ; `secrets.json` dans la racine de données ; aucun secret dans les exports (testé).
6. **Limite du modèle local** : sur un même compte Windows, DPAPI et `%LOCALAPPDATA%` sont partagés ; l'isolation par profils locaux est applicative. Recommandation : comptes Windows distincts (et BitLocker) pour une isolation OS forte.
7. **Bien protégé et conservé** : `none` par défaut pour l'IA, opt-in explicite IA externe/cloud, `files.delete`/`programs.execute` bloqués, contrôle de portée des chemins, confirmations, aucun port TCP local, journaux/exports sans secrets.
8. **Migration** : `NemesisService` importe une seule fois `agent-windows/` via `_maybe_migrate`. En v1.1, l'import `agent-windows/` reste réservé au propriétaire (Lot 3/4) ; les profils USER ne l'exécutent pas (`auto_legacy=False`).

### 1.5 Points de performance identifiés (à mesurer avant optimisation)

- `App.tsx` interroge `get_bootstrap` toutes les 15 s (et au focus) ; `get_bootstrap` agrège tout l'état.
- Toutes les pages sont importées statiquement dans `navigation/registry.tsx`.
- Chaque réponse du pont passe par `_safe()`.
- SQLite : connexion unique + `RLock`, peu de réglages `cache_size`/`temp_store`/`mmap`.
- Opérations longues sans tâche asynchrone avec progression/annulation.
- Aucune mesure de référence (démarrage, RAM, latence du pont, durée `get_bootstrap`, taille des bundles).

---

## 2. Architecture cible (corrigée le 23/12/2026)

```
                        ┌──────────────────────────────────────────────┐
                        │              NEMESIS CORE (Python)           │
  NEMESIS USER ───────► │  UserBridge (liste blanche utilisateur)      │
  (bundle user,         │    └─ Profil local, AUCUNE authentification  │
   démarrage direct,    │         └─ UserRuntime (NemesisService)      │
   sans compte)         │              ├─ config.json / data/nemesis.db│
                        │              ├─ règles, fichiers, activité   │
                        │              ├─ plafonds globaux (lecture)   │
                        │              └─ Passerelle IA partagée ──────┐│
                        │                 (fournisseurs configurés     ││
                        │                  par ADMIN, sans clé côté    ││
                        │                  USER : consentement+quotas) ││
                        │                                              ││
  NEMESIS ADMIN ──────► │  AdminBridge (liste blanche admin)           ││
  (bundle admin,        │    └─ Session propriétaire côté Python       ││
   portail privé,       │         + ré-authentification (mot de passe  ││
   propriétaire seul)   │           + TOTP)                            ││
                        │         └─ AdminService / CoreRuntime        ││
                        │              ├─ Propriétaire (scrypt + TOTP) ││
                        │              ├─ Plafonds globaux             ││
                        │              ├─ Base centrale (encadrée)     ││
                        │              ├─ Fournisseurs IA, modèles,    │◄┘
                        │              │  quotas, clés API (DPAPI)     │
                        │              ├─ API / secrets (DPAPI)        │
                        │              ├─ Modules, drapeaux, extensions│
                        │              ├─ Journaux, audit, métriques   │
                        │              └─ Paramètres globaux, mises à jour
                        └───────────────┬──────────────────────────────┘
                                        │
        core/      : données système + administrateur (core.db, config.json,
                     secrets.json DPAPI, ai_metrics.json, logs, migration.json, audit)
        profiles/  : profils locaux SANS connexion (local par défaut, autres optionnels) :
                     config.json (préférences + mémoire IA), data/nemesis.db, logs, reports,
                     backups, exports — AUCUNE clé API, AUCUN paramètre fournisseur
```

**Principes**
- **NEMESIS USER ne demande jamais de compte, d'inscription ni de mot de passe** : il démarre directement et fonctionne hors ligne.
- **NEMESIS ADMIN est la seule porte authentifiée** : portail privé réservé au propriétaire de l'installation (mot de passe + TOTP obligatoires, verrouillage, ré-authentification, codes de récupération).
- **Une seule source de vérité pour la sécurité : le CORE Python.** Aucune identité, aucun rôle, aucun `is_admin` n'est accepté depuis l'interface ; la session ADMIN est tenue côté Python, liée au pont et à la fenêtre.
- **Séparation stricte des opérations** : le pont USER ne possède aucune méthode d'administration ; il ne reçoit jamais l'accès à `core/core.db`, `core/secrets.json` ni aux fonctions `admin.*`.
- **Multi-utilisateurs = plusieurs installations indépendantes** : chaque installation possède son propre environnement local ; aucun serveur partagé, aucun compte à créer. Les profils locaux optionnels sont de simples conteneurs de données sans authentification.
- **Intelligence artificielle (correction du 23/12/2026)** : les fournisseurs IA sont configurés **une seule fois par le propriétaire dans NEMESIS ADMIN** (fournisseurs, modèles, clés API, paramètres globaux, quotas, activation/désactivation). **NEMESIS USER utilise pleinement l'IA** (assistant, analyses, explications, résumés, fonctions IA des modules) via le CORE, sans jamais saisir ni voir de clé API ni de paramètre technique de fournisseur. La différence ADMIN/USER ne porte que sur la configuration et la gestion technique des fournisseurs.
- **Local-first inchangé** : IA distante, Hub Cloud et mises à jour restent opt-in ; toute requête externe exige un consentement explicite et l'utilisateur est informé lorsque ses données partent vers un fournisseur externe. Sans fournisseur disponible, NEMESIS affiche clairement l'indisponibilité sans planter.

---

## 3. Identité administrateur, profils locaux et permissions

### 3.1 Propriétaire unique (NEMESIS ADMIN)
- Un seul propriétaire par installation (`admin_owner`, `id = 'owner'`), créé au premier accès ADMIN (nom, mot de passe + confirmation, enrôlement TOTP obligatoire, codes de récupération affichés une seule fois).
- Aucun compte utilisateur standard n'existe dans NEMESIS : pas de table `users`, pas de rôle `user`, aucune API de création/désactivation de compte.
- Le propriétaire ne peut pas être désactivé, rétrogradé ou supprimé ; l'identifiant est unique sans sensibilité à la casse.

### 3.2 Authentification renforcée du propriétaire
- Mot de passe haché avec `hashlib.scrypt` (N=2^14, r=8, p=1, sel 16 octets, paramètres bornés, comparaison en temps constant).
- Politique : ≥ 12 caractères, ≥ 3 classes, refus des motifs courants, du nom du compte et des mots de passe répétitifs ; longueur maximale 256.
- Anti-force brute : 5 échecs → verrouillage 60 s doublé à chaque échec supplémentaire (plafond 1 h), persistant en base ; message générique identique (utilisateur inconnu, mauvais mot de passe, verrouillage).
- **TOTP obligatoire** (RFC 6238, SHA-1, 6 chiffres, 30 s, fenêtre ±1 pas, anti-rejeu par pas mémorisé) ; secret chiffré DPAPI dans `core/secrets.json` (`identity.totp.owner`), jamais dans `core.db`.
- **10 codes de récupération** à usage unique (`XXXX-XXXX-XXXX`, stockés hachés) : réinitialisent mot de passe + TOTP + nouveaux codes et révoquent toutes les sessions.
- Sessions ADMIN côté serveur : jeton aléatoire (`secrets.token_urlsafe(32)`), expiration d'inactivité 5 min, expiration absolue 8 h, déconnexion, révocation, verrouillage à la fermeture.
- Ré-authentification récente (fenêtre 120 s, mot de passe + TOTP) obligatoire pour 8 capacités sensibles : `admin.users`, `admin.roles`, `admin.database`, `admin.ai`, `admin.services`, `admin.secrets`, `admin.settings`, `admin.updates`.
- Journal d'audit `admin_audit` append-only (déclencheurs SQLite interdisant `UPDATE`/`DELETE`), détails expurgés des clés sensibles.

### 3.3 Profils locaux (NEMESIS USER, sans connexion)
- Profil `local` créé automatiquement au premier démarrage USER ou lors de la migration v1.0 ; profils supplémentaires optionnels (identifiant `[a-z0-9][a-z0-9_-]{0,31}`), sélectionnables sans mot de passe.
- Chaque profil possède ses propres `config.json`, `data/nemesis.db`, logs, rapports, sauvegardes, exports. **Aucune clé API ni configuration technique de fournisseur IA n'est stockée dans un profil** (correction IA du 23/12/2026, voir §3.6) ; le profil ne garde que les préférences personnelles, le consentement et la mémoire IA.
- `profile.json` ne contient que `version`, `id`, `kind = "local"`, `display_name` : aucune donnée d'authentification.
- Le profil `local` par défaut ne peut pas être supprimé ; la suppression d'un profil secondaire est tracée (Lot 3).

### 3.4 Capacités d'administration (contrôlées dans le CORE)
`admin.users` (profils locaux), `admin.roles` (plafonds), `admin.database`, `admin.ai`, `admin.services`, `admin.secrets`, `admin.modules`, `admin.extensions`, `admin.logs`, `admin.metrics`, `admin.settings`, `admin.flags`, `admin.updates`.
- Réservées au propriétaire : la politique vérifie le rôle de la session (`owner`), toute tentative hors rôle est refusée et journalisée (`policy.denied`).
- Aucune capacité `admin.*` n'est accessible depuis NEMESIS USER.

### 3.5 Permissions personnelles et plafonds globaux
- Les 11 capacités existantes (`files.*`, `network.access`, `ai.external`, `system.*`) restent dans chaque profil local.
- Le propriétaire fixe un **plafond global** par capacité dans `core/core.db` (`permission_ceilings`) : la permission effective est la plus restrictive entre la permission locale et le plafond global, y compris après confirmation (`override="auto"`).
- Une règle ou un profil ne peut jamais élargir un plafond : `PermissionManager.set()` refuse au-delà, le fournisseur en erreur ou une valeur invalide donne `denied` (fail-closed).
- `files.delete` et `programs.execute` restent verrouillés en `denied`, même avec un plafond forgé ou une base altérée.
- Services cloud/mises à jour : configuration globale (ADMIN) ; USER ne voit que l'état (disponible/indisponible), sans URL technique, jeton ni secret.

### 3.6 Intelligence artificielle : configuration globale (ADMIN), usage complet (USER)

**Principe (correction du 23/12/2026)** : la configuration technique des fournisseurs IA est **globale** et appartient au propriétaire (NEMESIS ADMIN). L'usage de l'IA est une **fonctionnalité standard** de NEMESIS USER, sans clé API, sans paramètre technique et sans compte.

**NEMESIS ADMIN (capacité `admin.ai`, ré-authentification obligatoire)**
- Registre des fournisseurs : Gemini, Groq, OpenAI-compatible (URL de base configurable), Ollama local (`127.0.0.1`/`localhost` uniquement).
- **Clés API en écriture seule** : ajout, remplacement, suppression ; stockées chiffrées par **DPAPI** dans `core/secrets.json` (clé `ai.key.<provider>`), jamais dans `core/config.json`, les profils, l'audit, les journaux ou les réponses du pont. L'interface n'affiche que « clé enregistrée » / « aucune clé ».
- Modèle par défaut et liste de modèles disponibles ; paramètres globaux par fournisseur (URL de base OpenAI-compatible, URL Ollama locale, délais) ; activation/désactivation par fournisseur ; fournisseur par défaut.
- **Limites et quotas** : plafond optionnel de requêtes (global et/ou par profil et par jour), appliqué **côté Python** avant tout appel ; dépassement → refus clair sans appel réseau.
- Test de connexion (`probe`), consultation des **erreurs techniques expurgées** et des **statistiques d'usage** (nombre de requêtes par fournisseur/profil/période, erreurs, latence) sans contenu des messages ni secret.
- Toute modification est journalisée dans `admin_audit` (expurgée) et révoque/rafraîchit le cache de configuration IA.

**NEMESIS USER (aucune authentification, aucune surface admin)**
- Utilise directement l'assistant IA (chat, analyses, explications, résumés) et les fonctions IA des modules via une **passerelle IA partagée** fournie par le CORE (`CoreRuntime` → `UserRuntime`), avec les fournisseurs/modèles activés par le propriétaire.
- **Ne saisit et ne voit jamais** de clé API, d'URL de fournisseur, de présence de clé, de quota global détaillé, ni de paramètre technique ; le pont USER n'expose aucune méthode `ai_configure`/`ai_probe`/gestion de fournisseurs.
- Chaque profil conserve uniquement ses données personnelles d'usage : mémoire de conversation, préférences, permissions personnelles (`ai.external`, `network.access`) et consentement ; aucun secret fournisseur n'est écrit dans `profiles/<id>/`.
- **Confidentialité et consentement** : fournisseur externe ⇒ notice affichée et `explicit_consent` requis pour chaque envoi ; permissions `ai.external` et `network.access` effectives (plafonds globaux appliqués) ; réponse et statut indiquent clairement `external=true` lorsque les données quittent la machine. Ollama local ⇒ aucune donnée ne quitte le PC.
- **Indisponibilité maîtrisée** : si aucun fournisseur n'est configuré/activé/clé/hors ligne/quota atteint, `ai_status` renvoie `available=false` avec un message clair et `ai_chat` renvoie une erreur structurée `{ok:false, error}` sans exception non gérée ni plantage.
- **Défense en profondeur côté Python** : l'utilisation de l'IA vérifie configuration globale, activation, clé présente, permissions effectives, consentement, quota et réseau dans le CORE ; un appel direct du pont USER ne peut ni configurer un fournisseur, ni lire un secret, ni ouvrir une capacité `admin.*`.

**Stockage global IA**
- `core/config.json` : configuration non secrète des fournisseurs (activation, modèle(s), URL locale/OpenAI-compatible, quotas, fournisseur par défaut) — **aucune clé**.
- `core/secrets.json` : clés API chiffrées DPAPI (`ai.key.<provider>`), coffre déjà utilisé pour le secret TOTP propriétaire.
- `core/ai_metrics.json` (non secret, écriture atomique) : compteurs d'usage et dernières erreurs techniques expurgées, consultables uniquement côté ADMIN ; ne contient jamais le contenu des messages ni de secret. Ne nécessite pas la création de `core/core.db` côté USER.

**Compatibilité** : en mode autonome (`NemesisService(data_dir=...)` sans passerelle, cas des 29 tests noyau et de la v1.0.0), le comportement IA existant par profil reste inchangé. Dans `UserRuntime`, la passerelle globale est injectée et remplace la configuration IA du profil ; les éventuelles clés/`provider` héritées d'un profil migré sont ignorées côté USER (les fournisseurs viennent exclusivement d'ADMIN).

---

## 4. Modèle de données et arborescence

```
%LOCALAPPDATA%\NEMESIS\
  core\
    core.db            (admin_owner, permission_ceilings, recovery_codes, admin_audit)
    config.json        (paramètres globaux non secrets : fournisseurs IA activés/modèles/quotas SANS clés,
                        services, mises à jour)
    secrets.json       (DPAPI : clés API IA ai.key.<provider>, jeton/HMAC cloud, secret TOTP propriétaire)
    ai_metrics.json    (statistiques d'usage et erreurs techniques IA expurgées, sans contenu de message)
    logs\              (journaux techniques globaux)
    migration.json     (marqueur de migration v1.0 → v1.1, idempotent)
  profiles\
    local\             (profil par défaut, sans compte)
      profile.json     (id, kind=local, display_name — aucune donnée d'auth)
      config.json      (préférences personnelles : thème, dossiers, catégories, mémoire IA,
                        consentement — AUCUNE clé API ni paramètre fournisseur)
      data\nemesis.db  (règles, automatisations, activité, permissions perso, mémoire IA)
      logs\ reports\ backups\ exports\
    <autre-profil>\    (optionnel, sans connexion)
  backups\             (sauvegardes de migration, sauvegardes globales)
  updates\             (téléchargements de mises à jour globaux)
  webview\             (stockage WebView2)
```

**Schéma `core.db` v1 (actuel)**
- `admin_owner(id='owner', username UNIQUE NOCASE, display_name, password_hash, failed_attempts, locked_until, last_login_at, totp_confirmed_at, totp_last_step, created_at, updated_at)`
- `permission_ceilings(capability PK, mode, scopes_json, updated_at, updated_by)`
- `recovery_codes(id, code_hash, used_at, created_at)`
- `admin_audit(id, actor_id, actor_username, action, target, result, details_json, created_at)` + déclencheurs `admin_audit_no_update` / `admin_audit_no_delete`
- Tables prévues aux Lots 3/5 : `feature_flags`, `module_state`, `extensions`, `extension_grants`, `metric_events`, `error_events`.

**Runtime et cycle de vie**
- `CoreRuntime` : possède `core/`, exécute la migration si nécessaire, expose `ceilings_provider()` (lecture seule, fail-closed), ne crée `core.db` qu'à l'ouverture réelle de l'administration (`auth_service()`), fournit `open_profile()`.
- `UserRuntime` : un par profil local actif ; enveloppe `NemesisService(data_dir=profil, auto_legacy=False, ceilings_provider=...)` ; démarre/arrête le service et ses tâches de fond ; aucune session ni jeton.
- Les plafonds sont mis en cache dans `CoreRuntime` et rechargés après modification côté ADMIN (`refresh_ceilings()`).

**Migration depuis le socle v1.0.0 (livrée au Lot 2)**
1. Détection des données existantes à la racine (`config.json`, `secrets.json`, `data\nemesis.db`).
2. Sauvegarde zip horodatée complète dans `backups/migration-v1-*.zip`.
3. Refus si `profiles/local` contient déjà des données (aucun écrasement).
4. **Copie** (jamais déplacement) des fichiers vers `profiles/local/` ; les originaux restent strictement intacts.
5. Marqueur `core/migration.json` idempotent (deuxième exécution = aucun changement, aucune nouvelle sauvegarde).
6. Retour arrière : relancer la v1.0.0 sur la racine (données intactes) ou restaurer la sauvegarde zip via `restore_backup()` (protégée contre les chemins malveillants).
7. Compatibilité : `NemesisService(data_dir=...)` reste utilisable seule (29 tests inchangés) ; `CoreRuntime`/`UserRuntime` l'enveloppent.
8. L'import `agent-windows/` reste réservé au propriétaire (à exposer au Lot 3/4) ; `UserRuntime` force `auto_legacy=False`.

---

## 5. Découpage ADMIN / USER

### 5.1 NEMESIS ADMIN (propriétaire uniquement — base : interface actuelle complète)
- **Tableau de bord administrateur** : vue globale, profils locaux, état des services, santé base, version, métriques.
- **Profils locaux** : liste, création, renommage, suppression (profil `local` protégé) — **sans compte ni mot de passe**.
- **Permissions & plafonds** : plafonds globaux par capacité ; permissions de chaque profil (lecture/modification encadrée).
- **Base de données** : état, taille, intégrité (`PRAGMA integrity_check`), sauvegarde, export, compactage (`VACUUM`), consultation paginée expurgée, sans SQL libre.
- **IA & fournisseurs** (§3.6) : fournisseurs Gemini/Groq/OpenAI-compatible/Ollama, clés API en écriture seule (ajout/remplacement/suppression), modèles et modèle par défaut, paramètres globaux, activation/désactivation, quotas/limites d'utilisation, test de connexion, erreurs et statistiques techniques.
- **API & services** : Hub Cloud, dépôt de mises à jour, consentements globaux, journalisation.
- **Secrets** : inventaire par présence/empreinte masquée, remplacement/suppression, jamais de valeur affichée.
- **Modules & services** : registre des 11 modules avec état honnête, activation/désactivation, drapeaux.
- **Extensions** : registre (manifeste, version, activation, signature à venir), autorisations par profil ; runtime isolé = Phase 15 du cahier.
- **Journaux & erreurs/perf** : journaux techniques, erreurs capturées, métriques (démarrage, latences, mémoire), filtres et export.
- **Paramètres globaux** : paramètres techniques, valeurs par défaut des profils, rétention des journaux.
- **Mises à jour & versions** : vérification, téléchargement vérifié SHA-256, canaux, rollback.

### 5.2 NEMESIS USER (interface simplifiée — nouveau bundle, démarrage direct)
- **Assistant NEMESIS** : accès complet à l'IA (analyses, explications, résumés, génération de règles, fonctions IA des modules) avec les fournisseurs/modèles configurés par le propriétaire ; jamais de clé API ni de paramètre fournisseur ; notice et consentement explicite pour tout fournisseur externe ; état d'indisponibilité clair si aucun fournisseur n'est disponible.
- **Sélecteur de profil local** (optionnel) : sans mot de passe ni compte ; chaque profil a sa propre mémoire IA, ses permissions et son consentement.
- **Fichiers** : scan, tri, déplacement, renommage, doublons, annulation (dossiers autorisés du profil).
- **Automatisations & règles** : règles, planifications, historique d'exécution du profil.
- **Activité** : historique du profil uniquement.
- **Autorisations personnelles** : les 11 capacités, dans la limite des plafonds globaux.
- **Paramètres personnels** : thème, nom de l'assistant, dossiers surveillés, préférences de tri, mémoire IA.
- **Extensions autorisées** : liste des extensions autorisées par l'admin, activation personnelle éventuelle.
- **État des services** : disponible / indisponible / hors ligne, sans paramètres techniques ni secrets.
- **Démarrage & préférences** : démarrage automatique Windows, préférences.
- **Sélecteur de profil local** (optionnel) : sans mot de passe ni compte.
- Masqués et inaccessibles : clés API, configuration des fournisseurs IA, base de données, paramètres techniques globaux, secrets, configuration des services centraux, journaux/admin.

### 5.3 Organisation UI (même identité visuelle)
- Vite multi-entrées : `index.html` (USER) et `admin.html` (ADMIN) ; code partagé `src/shared/`, `src/user/`, `src/admin/`.
- Deux fenêtres pywebview distinctes, chacune avec son pont ; l'ADMIN s'ouvre par le raccourci « NEMESIS ADMIN », se verrouille automatiquement.
- **Aucun écran de connexion ni d'inscription côté USER** ; onboarding v1 conservé et adapté.
- L'écran ADMIN unique gère la connexion propriétaire et le premier enrôlement (mot de passe + TOTP + codes de récupération).
- L'interface ADMIN reprend les 11 sections actuelles (aucune dégradation) et ajoute les sections d'administration.

---

## 6. Plan de réalisation par lots — statut

| Lot | Statut | Preuve / remarque |
|---|---|---|
| 0 — Audit et validation | ✅ Terminé | Audit + plan validés, architecture corrigée le 23/12/2026 |
| 1 — Socle CORE identité administrateur, sessions, audit | ✅ Terminé (recentré) | `nemesis.identity` réservé au propriétaire ; 33 tests identité + 8 tests plafonds |
| 2 — Données séparées, profils sans connexion, runtime, migration | ✅ Terminé | `nemesis.runtime` ; 8 tests runtime + 6 tests migration ; **84 tests noyau verts** |
| 3 — Ponts séparés, backend d'administration et passerelle IA partagée | ✅ Terminé | `nemesis.admin`, `UserBridge`/`AdminBridge`, `AIGateway` ; 6 tests passerelle + 20 tests ponts ; **110 tests noyau verts** |
| 4 — Interface USER, interface ADMIN et authentification propriétaire | ⚪ Non commencé | — |
| 5 — Modules, drapeaux et extensions | ⚪ Non commencé | — |
| 6 — Performances et stabilité | ⚪ Non commencé | — |
| 7 — Packaging, documentation, CI et recette finale | ⚪ Non commencé | — |

### Lot 1 — Socle CORE (livré, recentré propriétaire)
- Paquet `desktop/nemesis/identity/` : `passwords.py` (scrypt, politique propriétaire), `totp.py` (RFC 6238, anti-rejeu), `recovery.py` (10 codes à usage unique), `sessions.py` (jetons aléatoires, inactivité/absolue, réauthentification), `store.py` (`core.db` v1 : `admin_owner`, `permission_ceilings`, `recovery_codes`, `admin_audit` append-only), `policy.py` (13 capacités `admin.*`, 8 capacités sensibles, propriétaire unique), `audit.py` (expurgation), `auth.py` (propriétaire uniquement, aucune API de compte standard).
- `security/permissions.py` : `ceilings_provider` optionnel, mode le plus restrictif, fail-closed, capacités verrouillées préservées.
- `core/paths.py` : `core_dir`, `core_db_path`, `core_secrets_path`, `profiles_dir`, `profile_dir`, `default_profile_dir` ; `ensure_dirs()` inchangé.
- Version `1.1.0` : `nemesis/__init__.py`, `packaging/version_info.txt`, `packaging/installer.iss`.

### Lot 2 — Runtime local, profils sans connexion et migration (livré)
- Paquet `desktop/nemesis/runtime/` : `profiles.py` (profils locaux sans aucune donnée d'auth, création/renommage/suppression, profil `local` protégé), `migration.py` (détection, sauvegarde zip, copie vers `profiles/local`, marqueur idempotent, refus d'écrasement, `restore_backup` sécurisé), `core_runtime.py` (`CoreRuntime` : `core/`, plafonds en lecture seule, `owner_configured`, `auth_service` paresseux, `open_profile`), `user_runtime.py` (`UserRuntime` : `NemesisService(data_dir=profil, auto_legacy=False, ceilings_provider=...)`, start/stop, aucune session).
- `api/service.py` : paramètre optionnel `ceilings_provider` transmis à `PermissionManager` (défaut `None` → comportement v1.0 identique).
- Tests : `test_runtime.py` (8) et `test_migration.py` (6) ; `test_identity.py` réécrit propriétaire (33).
- **Correction IA du 23/12/2026 intégrée au plan du Lot 2** : la configuration fournisseurs/clés n'est plus une donnée de profil ; `profiles/<id>/` ne conserve que mémoire/préférences/consentement IA. Le câblage effectif de la passerelle IA partagée dans `UserRuntime` et le retrait des méthodes de configuration IA du pont USER sont réalisés au Lot 3 ; d'ici là, le comportement autonome de `NemesisService` reste inchangé pour la compatibilité v1.0.0.

### Lot 3 — Ponts séparés, backend admin et passerelle IA partagée (livré)
- `api/user_bridge.py` (`UserBridge`) : **liste blanche stricte de 39 méthodes** (vérifiée par test), aucune méthode admin ni identité ; expose l'usage IA (`ai_status`, `ai_set_preferences`, `ai_chat`, `ai_generate_rule`, `ai_clear_memory`) sans `ai_configure`/`ai_probe`/gestion de clés. Les réponses sont assainies : `config.ai` limité à `consent_acknowledged`/`memory_enabled`, `app` sans chemins techniques, `services` sans URL/identifiants/dépôt de mise à jour ; méthodes retirées : `configure_services`, `test_cloud`, `sync_cloud_now`, `check_updates`, `download_update`, `export_data`, `export_config`, `backup_database`, `restore_config`, `wipe_local_data`, `open_url`, `open_data_folder`, `ai_configure`, `ai_probe`. `ai_set_preferences` n'accepte que des booléens `consent`/`memory_enabled` ; `update_settings` et `complete_onboarding` n'acceptent que les clés personnelles (les champs IA techniques forgés sont ignorés).
- `api/admin_bridge.py` (`AdminBridge`) + `nemesis/admin/service.py` (`AdminService`, `sanitize_text`, listes blanches SQL/secrets) : enrôlement/connexion propriétaire, session tenue côté Python et liée au pont (`_bind_window` révoque à la fermeture de la fenêtre), jeton dans un attribut privé jamais retourné à l'UI, aucune méthode publique n'accepte `token`/`role`/`user_id`, `lock()`, `session_status()` sans exception si absent/expiré, ré-authentification (120 s) pour les 8 capacités sensibles, plafonds, profils locaux CRUD et permissions encadrées par les plafonds, `admin.ai*` (fournisseurs, clés en écriture seule, modèles, paramètres globaux, quotas, activation, `probe`, métriques/erreurs expurgées, reset), secrets en écriture seule (préfixes réservés `identity.`/`ai.key.` interdits, valeurs jamais retournées), base encadrée (intégrité, sauvegarde, `VACUUM`, export expurgé, tables/lignes en liste blanche), modules/drapeaux/extensions (socle, `applied=False`), logs techniques expurgés, paramètres globaux, mises à jour (vérification, téléchargement conditionné à une empreinte SHA-256 publiée).
- `core/global_config.py` + `core/paths.py` : `GlobalConfigStore` pour `core/config.json` (non secret) et chemins `core/config.json` et `core/ai_metrics.json` ; lecture paresseuse (aucun fichier créé au simple démarrage USER).
- `ai/gateway.py` + `ai/providers.py` : `AIGateway` (statut admin, fournisseur actif, mutations, clés DPAPI `ai.key.<provider>`, quotas quotidiens global et par profil contrôlés avant tout appel réseau, métriques atomiques expurgées dans `core/ai_metrics.json`, `invoke`, `probe`). `AIManager` fonctionne en mode passerelle (USER) ou autonome (compatibilité v1.0) ; en mode passerelle, `has_key` retourne toujours `False`, le profil ne fournit ni `provider` ni clé ni URL, `consent_acknowledged` n'est exigé que pour un fournisseur externe (Ollama local reste utilisable hors ligne), `explicit_consent` reste requis pour chaque envoi, et l'historique exposé est limité à `role/content/created_at`.
- `runtime/core_runtime.py`, `runtime/user_runtime.py`, `api/service.py` : `CoreRuntime` expose `global_config()`, `secrets_store()`, `ai_gateway()` (avec coffre et vérificateur réseau injectables pour les tests) ; `UserRuntime` injecte la passerelle globale + `profile_id` dans `NemesisService`/`AIManager` ; `NemesisService(ai_gateway=..., profile_id=...)` et `ai_set_preferences()` ; sans passerelle, le comportement v1.0 est conservé (29 tests `test_desktop` inchangés).
- `app.py` : `run_desktop(debug=False, admin=False, profile_id="local")` instancie `CoreRuntime()` puis `AdminBridge` si `--admin`, sinon `UserRuntime` + `UserBridge` ; CLI `--admin` et `--profile` ; `js_api=bridge` (plus de pont unique `service`) ; `--check` passe par `CoreRuntime` + `UserRuntime` ; verrouillage de la session ADMIN et arrêt propre en fin d'exécution.
- **Tests (26 nouveaux)** : `test_ai_gateway.py` (6) — lecture seule sans création de fichiers, validation des fournisseurs/URL/délais, clés uniquement dans le coffre, quotas bloquant avant tout appel, métriques expurgées/persistantes/atomiques, `probe` hors ligne. `test_bridges.py` (20) — liste blanche exacte du pont USER et absence d'attributs/méthodes admin ou d'identité, refus des arguments forgés (`token`/`role`/`user_id`), session requise/expirée/verrouillée/fermée avec la fenêtre, session non partagée entre ponts, ré-authentification sensible, secrets jamais retournés (clés, TOTP, inventaire), audit expurgé, profils/plafonds, services/modules/drapeaux/extensions, base encadrée et export expurgé, logs expurgés et mise à jour sans SHA-256 refusée, changement de mot de passe et récupération, indisponibilité IA structurée sans fournisseur, permissions `ai.external`/`network.access`, consentement + notice, mémoire de conversation, Ollama local sans consentement externe, quotas global/par profil, pannes expurgées, isolation admin/IA, profil migré ignoré, absence de `core.db`/`core/config.json`/`core/secrets.json`/`core/ai_metrics.json` après démarrage et usage USER.

### Lots 4 à 7 (non commencés)
- **Lot 4 — Interfaces** : `index.html` USER (démarrage direct, aucun écran de connexion, onboarding conservé, sections simplifiées dont assistant IA complet avec notice de consentement et état d'indisponibilité, sélecteur de profil optionnel) et `admin.html` ADMIN (connexion propriétaire / premier enrôlement TOTP + codes, sections d'administration complètes dont gestion des fournisseurs IA/modèles/clés/quotas/stats, verrouillage auto) ; deux fenêtres ; typecheck/build + recette manuelle.
- **Lot 5 — Modules, drapeaux, extensions** : registre honnête des 11 modules, drapeaux appliqués dans le CORE, registre d'extensions et autorisations par profil ; runtime isolé laissé à la Phase 15.
- **Lot 6 — Performances et stabilité** : benchmark préalable, découpage `get_bootstrap`, polling allégé, lazy loading, réglages SQLite, tâches longues hors fil UI, mesures avant/après.
- **Lot 7 — Packaging, docs, CI, recette** : un exécutable deux bundles, raccourcis « NEMESIS » (USER) et « NEMESIS ADMIN », mise à niveau sans perte de profils, choix conserver/supprimer à la désinstallation, docs et recette finale.

---

## 7. Risques, dépendances et parades

| Risque | Impact | Parade |
|---|---|---|
| Perte de données lors de la migration v1 → profils | Élevé | Sauvegarde zip préalable, copie (pas déplacement), refus d'écraser un profil non vide, marqueur idempotent, tests de migration et de retour arrière |
| Escalade de privilèges (USER → ADMIN) | Critique | Deux ponts à liste blanche, session ADMIN côté Python liée au pont/fenêtre, aucun rôle/user_id accepté de l'UI, contrôles CORE, ré-auth, tests d'attaque |
| Fuite de secrets vers USER | Critique | `core/` inaccessible au pont USER ; écriture seule côté ADMIN ; DPAPI ; audit/expurgation ; tests des réponses USER |
| Accès IA : clé exposée, quota contourné ou fournisseur indisponible | Élevé | Passerelle IA côté CORE : clés uniquement dans `core/secrets.json`, statut USER expurgé, contrôles permissions/consentement/quotas en Python, erreurs structurées sans plantage, tests dédiés |
| Confusion « accès IA = accès admin » | Élevé | Capacités `admin.*` distinctes et vérifiées par session propriétaire ; le pont USER ne contient aucune méthode admin ; tests d'étanchéité |
| Régression fonctionnelle (29 tests, 11 sections) | Élevé | `NemesisService` conservé compatible ; 11 sections conservées dans ADMIN ; CI à chaque lot |
| Limite d'isolation applicative (compte Windows partagé) | Moyen | Documentation claire ; profils locaux sans contrôle d'accès assumés ; recommander comptes Windows distincts + BitLocker |
| Mot de passe propriétaire perdu | Moyen | 10 codes de récupération à usage unique ; sinon procédure de secours disque + audit |
| Fenêtres pywebview multiples / `js_api` par fenêtre | Moyen | Vérifier tôt (Lot 3/4) avec `pywebview==6.2.1` ; repli IPC local sans port TCP |
| Coût des contrôles d'accès | Faible/Moyen | Vérifications en mémoire (plafonds mis en cache) ; mesures avant/après |
| Packaging double interface | Moyen | Chemins relatifs PyInstaller, `--check`, installation/désinstallation silencieuse, CI |
| Non-régression composants historiques | Élevé | `agent-windows/`, `cloud-hub/`, `frontend/` non modifiés ; tests agent 9/9 |

**Dépendances** : aucune nouvelle dépendance obligatoire (scrypt, TOTP, zip via stdlib) ; WebView2 et Inno Setup inchangés ; aucun service cloud requis.

---

## 8. Compatibilité avec le cahier des charges initial — statut des 11 modules

| Module | État après cette phase | Précision |
|---|---|---|
| 1. NEMESIS CORE | 🟡 Partiel | Identité admin, plafonds, profils locaux, runtime, migration, ponts USER/ADMIN et backend admin livrés (Lots 1-3) ; UI dédiée (Lot 4) et planificateur/orchestrateur complets restent Phase 5 |
| 2. Windows Control | 🟡 Partiel | Fichiers uniquement (tri, renommage, déplacement, undo, doublons) |
| 3. Document Manager | 🟡 Partiel | PDF + Excel ; Word, texte, métadonnées, recherche, OCR, conversions non commencés |
| 4. PC Monitor | ⚪ Non commencé | Les métriques admin ne constituent pas PC Monitor |
| 5. Automation Engine | 🟡 Partiel | Règles, cron, watchdog, idempotence ; branches, séquences, reprise/annulation non commencées |
| 6. Web Navigator | ⚪ Non commencé | — |
| 7. Dev Assistant | ⚪ Non commencé | — |
| 8. Memory Engine | 🟡 Partiel | Mémoire de conversation IA par profil, effacement ; recherche/édition non commencées |
| 9. Media Manager | ⚪ Non commencé | — |
| 10. Extension Manager | 🟡 Registre seulement (à venir Lot 5) | Sandbox, SDK, catalogue, signature = Phase 15 |
| 11. Permission & Security Manager | 🟡 Partiel → renforcé | 3 états, scopes, plafonds globaux, identité admin, sessions, audit ; autorisations temporaires et révocation à compléter (Phase 4 du cahier) |

---

## 9. Ce qui ne sera pas fait dans cette phase (honnêteté de périmètre)

- Le runtime isolé d'extensions (processus séparé, signature, catalogue) : Phase 15.
- Les modules PC Monitor, Web Navigator, Dev Assistant, Media Manager et les compléments des modules partiels : phases ultérieures.
- La signature numérique des binaires et des mises à jour (certificat absent).
- La réécriture de `agent-windows/`, `cloud-hub/` ou `frontend/` : non nécessaire, non modifiés.
- Le chiffrement au repos de l'ensemble des bases de profils : non prévu par défaut.

---

## 10. Décisions validées (23/12/2026, architecture corrigée)

1. **NEMESIS USER** : démarrage direct sans authentification, aucune inscription, aucun compte, aucun mot de passe utilisateur, fonctionnement hors ligne, paramètres simples et personnels.
2. **NEMESIS ADMIN** : portail privé réservé au propriétaire, authentification renforcée obligatoire (scrypt + TOTP obligatoire + anti-force brute/verrouillage + ré-authentification + codes de récupération à usage unique), gestion des API/fournisseurs IA/secrets/paramètres globaux/modules/base centrale/journaux/diagnostic.
3. **NEMESIS CORE** : distinction stricte des opérations USER et ADMIN, autorisations côté Python, aucune confiance à une identité ou un rôle fourni par l'interface, fonctions administratives inaccessibles depuis USER, secrets protégés (DPAPI, écriture seule).
4. **Données** : chaque installation possède son propre environnement local (`core/` système/admin, `profiles/<id>/` utilisateur local) ; aucun système de comptes pour les utilisateurs standards ; profils locaux optionnels sans connexion.
5. **Multi-utilisateurs** : distribution et usage indépendants par plusieurs personnes sur leurs propres ordinateurs ; pas de serveur partagé ni de comptes.
6. **Interfaces** : deux interfaces, deux bundles, deux ponts à liste blanche dans le même processus ; démarrage sur NEMESIS USER ; raccourci « NEMESIS ADMIN » ; les 11 sections actuelles conservées côté ADMIN.
7. **Stockage** : migration non destructive avec sauvegarde automatique, marqueur idempotent et retour arrière documenté.
8. **Base admin** : opérations encadrées uniquement, sans SQL libre.
9. **Version cible** : NEMESIS **1.1.0**.
10. **Correction IA (23/12/2026)** : NEMESIS USER a pleinement accès à l'IA (assistant, analyses, explications, résumés, fonctions IA des modules). Seule la configuration/gestion technique des fournisseurs est réservée à ADMIN (fournisseurs, clés API en écriture seule, modèles, paramètres globaux, quotas, activation/désactivation, erreurs/stats). Fournisseurs configurés une seule fois dans `core/`, utilisés par le CORE via une passerelle partagée ; aucun secret ni paramètre technique dans le pont ou les profils USER ; consentement explicite et notice pour toute requête externe ; indisponibilité claire sans plantage ; l'accès à l'IA ne donne aucun droit `admin.*`.

---

## 11. Preuves de fonctionnement

- Exécution locale (Lot 3) : `desktop\.venv\Scripts\python.exe -m unittest discover -s tests` → **110 tests OK** (29 `test_desktop` + 33 `test_identity` + 8 `test_permission_ceilings` + 8 `test_runtime` + 6 `test_migration` + 6 `test_ai_gateway` + 20 `test_bridges`).
- Vérifications associées : `nemesis_desktop.py --check` et `--version` OK (NEMESIS 1.1.0, aucun fichier admin créé au simple lancement USER).
- Agent Windows : 9/9 OK (inchangé). UI : `npm run typecheck` OK (inchangée, `ui-src` toujours en 1.0.0 ; la refonte est au Lot 4).
- CI GitHub : verte sur les 3 jobs (tests noyau Python 3.13, interface typecheck+build, packaging Windows exe+installateur) après le commit du Lot 3.
- Limites assumées : l'isolation entre profils locaux est applicative (compte Windows partagé) ; NEMESIS USER n'offre volontairement aucun contrôle d'accès entre profils locaux. Les interfaces dédiées USER/ADMIN ne sont pas encore livrées (Lot 4) : l'UI embarquée reste celle de la v1.0.0.

---

## 12. Prochaine étape

1. Lots 1, 2 et 3 livrés, testés (110 tests noyau verts) et poussés ; le pont USER remplace le pont unique dans `app.py`, avec IA globale ADMIN et usage complet USER via la passerelle CORE.
2. **Lot 4 (proposé)** : créer les deux interfaces dédiées — `index.html` USER (démarrage direct sans connexion, assistant IA complet avec consentement/indisponibilité, sélecteur de profil optionnel, sections simplifiées) et `admin.html` ADMIN (enrôlement TOTP/codes, connexion, verrouillage auto, profils/plafonds/secrets, fournisseurs IA/modèles/clés/quotas/stats, base encadrée, logs/audit/modules/mises à jour) — puis typecheck/build, tests UI et recette manuelle.
3. Avant chaque modification importante : objectif, fichiers, risques, retour arrière.
