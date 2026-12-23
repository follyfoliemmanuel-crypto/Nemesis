# Sécurité, permissions et confidentialité

## 1. Principes

1. **Local d'abord** : par défaut, aucune donnée ne quitte l'ordinateur. Aucun compte, aucun serveur, aucune télémétrie.
2. **Consentement explicite** : chaque service distant (IA externe, Hub Cloud, mises à jour) est désactivé par défaut et nécessite une action volontaire (réglage + permission réseau).
3. **Moindre privilège** : l'application s'exécute avec les droits de l'utilisateur, sans administrateur. L'installateur s'installe par utilisateur.
4. **Actions sensibles confirmées** : rien n'est déplacé, renommé ou envoyé sans accord quand la permission est `confirm`.
5. **Traçabilité** : permissions, confirmations, activité, exécutions de règles et décisions sont journalisées localement.

## 2. Modèle de permissions

Trois niveaux par capacité :

| Mode | Effet |
|---|---|
| `allowed` | L'action est exécutée sans demander. |
| `confirm` | L'action crée une confirmation en attente ; rien n'est modifié avant « Approuver ». |
| `denied` | L'action est refusée et journalisée. |

### Capacités et valeurs par défaut

| Capacité | Libellé | Défaut | Implémenté en v1 |
|---|---|---|---|
| `files.read` | Lecture des dossiers | `allowed` | Oui |
| `files.watch` | Surveillance des fichiers | `allowed` | Oui |
| `files.organize` | Organisation des fichiers | `allowed` | Oui |
| `files.move` | Déplacement des fichiers | `confirm` | Oui |
| `files.rename` | Renommage des fichiers | `confirm` | Oui |
| `files.delete` | Suppression des fichiers | `denied` | **Non** — reste toujours refusé |
| `network.access` | Accès réseau | `denied` | Oui (garde d'accès pour IA externe, Cloud, mises à jour) |
| `ai.external` | Services IA externes | `denied` | Oui (garde d'accès) |
| `system.settings` | Modification des paramètres | `allowed` | Oui |
| `system.autostart` | Démarrage automatique Windows | `allowed` | Oui |
| `programs.execute` | Exécution de programmes | `denied` | **Non** — reste toujours refusé |

- `set_permission` refuse d'attribuer autre chose que `denied` à `files.delete` et `programs.execute`.
- Chaque capacité peut recevoir des **scopes** (dossiers autorisés). Sans scope, elle s'applique aux dossiers surveillés et aux périmètres autorisés par l'exécuteur.

### Règles et permissions

Une règle a une politique :

- `inherit` (défaut) : l'action de la règle passe par les permissions globales ; si la capacité requise est `confirm`, la règle crée une confirmation ; si `denied`, elle est rejetée.
- `auto` : la règle explicite peut exécuter directement une action **dans les dossiers surveillés uniquement**, sans demander confirmation pour `confirm`. Elle **ne peut jamais** contourner un `denied` global, ni sortir du périmètre autorisé.

Les règles par défaut créées au premier lancement sont **désactivées**.

## 3. Confirmations

- Stockées dans `pending_confirmations` (`kind="task"` pour les actions de l'exécuteur).
- L'interface les affiche dans la **cloche** de la barre supérieure, la barre latérale et le modal dédié, avec titre, capacité, description et détails techniques (payload JSON).
- **Approuver** : `resolve_confirmation(id, true)` réexécute la tâche avec la clé d'idempotence `original_key:confirmed` et `auto_approved=True`.
- **Refuser** : la confirmation est marquée refusée, aucune modification n'est effectuée.
- Une approbation ne vaut que pour cette action ponctuelle : elle ne change pas la permission globale.

## 4. Sécurité des chemins et des fichiers

- Toute opération est limitée aux racines autorisées : dossiers surveillés + scopes explicitement accordés.
- `security/safety.py` résout les chemins, refuse les traversées (`..`) et les sorties de périmètre ; les noms de fichiers sont nettoyés des caractères interdits Windows.
- Les fichiers temporaires et préfixes ignorés (`.tmp`, `.crdownload`, `.part`, `~$`, `.`) ne déclenchent aucune action.
- Pas de suppression définitive : les doublons sont **isolés** dans un sous-dossier dédié, les déplacements sont annulables (undo par lot via `file_moves`).
- Les opérations sont **idempotentes** (`processed_tasks`) pour éviter les doubles exécutions lors d'événements répétés.
- Aucune exécution de programme ni de commande shell n'est possible en v1.
- `open_url` n'accepte que les URL `http://` et `https://` (tout autre schéma est refusé).

## 5. Gestion des secrets

- **Clés API IA, jeton agent, secret HMAC Cloud** : stockés dans `secrets.json`, chiffrés par **Windows DPAPI** (portée utilisateur), via `security/dpapi.py`. En v1.1 (Lot 3), les clés des fournisseurs IA configurées par ADMIN sont dans le coffre global `core/secrets.json` (jamais dans un profil) ; le coffre de profil ne sert plus aux fournisseurs IA.
- Aucune clé n'est présente dans le code source, `config.json`, les journaux, les exports, les sauvegardes de configuration ou les réponses de l'API (`has_key` booléen uniquement).
- `export_data()` exclut les secrets ; `restore_config()` assainit les données importées et sauvegarde la configuration actuelle avant remplacement.
- Les secrets réels ne doivent jamais être committés (`.gitignore` couvre `.dev.vars`, `config.json`, `secrets.json`, bases, journaux). En cas de fuite : **rotation immédiate** du secret concerné (clé API, `AGENT_TOKEN`, `HMAC_SECRET`, `JWT_SECRET`).
- `wipe_local_data` exige la saisie exacte de `EFFACER` et crée une sauvegarde de sécurité préalable.

## 6. Réseau et services distants

| Service | Déclencheur | Données transmises | Garde-fous |
|---|---|---|---|
| Détection Internet | Automatique (local) | Aucune (WinINet local ; repli TCP vers `1.1.1.1:53` sans données utilisateur) | — |
| Ollama | Requête IA si fournisseur `ollama` | Requête vers `127.0.0.1:11434` uniquement | URL locale obligatoire |
| IA externe (Gemini/Groq/OpenAI) | Chat ou génération de règle | Message de l'utilisateur et historique de conversation | Consentement explicite par message (`explicit_consent`), permission `ai.external` + `network.access`, clé DPAPI, aucun fichier envoyé automatiquement |
| Hub Cloud | Toutes les 15 s **si** activé + en ligne + `network.access == allowed`, ou action manuelle | Heartbeat (version, nombre de dossiers), journaux non synchronisés, résultats de tâches | Consentement à l'activation, URL HTTPS obligatoire (sauf localhost), HMAC-SHA256, aucune requête si désactivé |
| Mises à jour GitHub | Vérification manuelle ou optionnelle si activée | Requête `GET` à l'API GitHub | Téléchargement refusé sans SHA-256 publié + vérification d'empreinte, lancement manuel |

Une coupure réseau n'affecte jamais le mode local : le `NetworkMonitor` passe simplement `online` à faux et le connecteur Cloud attend la reconnexion.

## 7. Sécurité de l'interface

- Pas de port TCP local : le pont `js_api` de pywebview est hors réseau.
- L'interface est servie depuis un fichier local (`file://.../ui-dist/index.html`) via WebView2, avec stockage isolé dans `%LOCALAPPDATA%\NEMESIS\webview`.
- `ErrorBoundary` et écran « pont absent » : si la page est ouverte hors de l'application, aucune API n'est disponible et aucun secret n'est exposé.
- Aucun contenu distant : scripts, styles, polices et logo sont embarqués dans `ui-dist` (aucun CDN).

## 8. Limites connues (v1)

- L'exécutable n'est pas signé numériquement : vérifiez toujours le SHA-256 publié avant d'installer.
- La protection DPAPI lie les secrets au compte Windows : un autre utilisateur du PC ne peut pas les déchiffrer, mais un processus malveillant s'exécutant sous votre session le pourrait (comme pour la plupart des logiciels de bureau).
- La base SQLite locale n'est pas chiffrée au repos (données de fichiers, journaux, historique) ; utilisez le chiffrement de disque Windows (BitLocker) si nécessaire.
- Le mode connecté n'implémente pas la synchronisation multi-utilisateurs ; il est dédié à un agent et un Hub auto-hébergé.
- `files.delete` et `programs.execute` sont volontairement indisponibles.

## 9. Signaler une vulnérabilité

N'ouvrez pas d'issue publique pour une faille de sécurité. Contactez les mainteneurs en privé (voir `SECURITY.md` ou la page du dépôt) avec les étapes de reproduction et l'impact estimé. Ne joignez jamais de secrets réels.

## 10. Identité administrateur, profils locaux et runtime (NEMESIS 1.1.0 — Lots 1-3)

> État : socle `nemesis.identity`, runtime `nemesis.runtime`, backend `nemesis.admin`, passerelle IA `AIGateway` et ponts `UserBridge`/`AdminBridge` livrés et testés (110 tests noyau verts). `app.py` n'expose plus qu'un pont à liste blanche par mode (`--admin` ou USER). Les deux interfaces dédiées arrivent au Lot 4 : l'UI embarquée reste celle de la v1.0.0 (`ui-src` 1.0.0), sans les écrans ADMIN/USER complets.

### 10.1 Modèle : USER sans compte, ADMIN propriétaire unique
- **NEMESIS USER n'a aucun compte, aucune inscription, aucun mot de passe** : il démarre directement dans un profil local. Aucune table `users`, aucun rôle `user`, aucune API `create_user`/`list_users`/`set_user_disabled`.
- **NEMESIS ADMIN** est la seule porte authentifiée : un propriétaire unique (`admin_owner`, `id = 'owner'`, identifiant unique sans sensibilité à la casse) dans `core/core.db` (schéma v1, `PRAGMA user_version`). Le propriétaire ne peut être désactivé, rétrogradé ni supprimé ; un second propriétaire est refusé.
- Capacités `admin.*` (13 : `admin.users`, `admin.roles`, `admin.database`, `admin.ai`, `admin.services`, `admin.secrets`, `admin.modules`, `admin.extensions`, `admin.logs`, `admin.metrics`, `admin.settings`, `admin.flags`, `admin.updates`) **réservées au propriétaire** : la politique vérifie le rôle `owner` de la session ; toute tentative hors rôle est refusée et tracée (`policy.denied`).
- 8 capacités sensibles (`admin.users`, `admin.roles`, `admin.database`, `admin.ai`, `admin.services`, `admin.secrets`, `admin.settings`, `admin.updates`) exigent une **ré-authentification récente** (fenêtre 120 s par défaut) : mot de passe + TOTP.
- Projections publiques (`public_user`) : aucun hachage, sel, secret TOTP, compteur d'échec ou date de verrouillage.

### 10.2 Mots de passe
- `hashlib.scrypt` (N=2^14, r=8, p=1, dklen=32, sel aléatoire de 16 octets) ; les paramètres sont stockés avec l'empreinte ; vérification en temps constant (`hmac.compare_digest`) ; bornes strictes refusant les empreintes forgées ou coûteuses.
- Politique propriétaire : ≥ 12 caractères et ≥ 3 classes ; refus des mots de passe trop répétitifs, des mots courants et de la présence de l'identifiant ; longueur maximale 256.
- Anti-force brute : 5 échecs déclenchent un verrouillage temporaire de 60 s, doublé à chaque échec supplémentaire (plafond 1 h), persistant en base après redémarrage. Pendant le verrouillage, même les bons identifiants sont refusés. Message d'erreur générique identique pour identifiant inconnu, mauvais mot de passe, TOTP invalide ou verrouillage.

### 10.3 TOTP et codes de récupération
- TOTP **RFC 6238 / RFC 4226** (SHA-1, 6 chiffres, période 30 s, fenêtre ±1 pas), secret aléatoire de 160 bits encodé base32, URI `otpauth://` compatible applications d'authentification.
- **TOTP obligatoire pour le propriétaire** : la connexion échoue tant que l'enrôlement n'est pas confirmé par un premier code valide. Le secret est stocké chiffré par **DPAPI** dans `core/secrets.json` (clé `identity.totp.owner`), jamais dans `core.db`, jamais dans l'audit ni les retours d'API.
- **Anti-rejeu** : le pas de temps accepté est mémorisé (`totp_last_step`) ; tout code déjà utilisé ou antérieur est refusé (y compris pour la ré-authentification).
- **Codes de récupération** : 10 codes `XXXX-XXXX-XXXX` (alphabet 32 caractères sans ambiguïté, ~60 bits), affichés **une seule fois**, stockés hachés (scrypt), à usage unique. `recover_owner()` exige un code valide, un nouveau mot de passe conforme à la politique, révoque toutes les sessions, remplace le mot de passe et le secret TOTP, régénère 10 nouveaux codes et impose de reconfirmer l'enrôlement. Les échecs de récupération comptent dans le verrouillage.

### 10.4 Sessions ADMIN
- Jeton aléatoire `secrets.token_urlsafe(32)` généré côté serveur, jamais dérivé d'un rôle ou d'un identifiant fourni par l'appelant ; contexte de session conservé en mémoire (le jeton brut n'est stocké nulle part dans les structures de session).
- Expiration d'**inactivité** (300 s par défaut) et **absolue** (8 h par défaut), déconnexion, révocation, changement de mot de passe, récupération : la session devient immédiatement inutilisable. Le rôle (`owner`) et l'existence du propriétaire sont revérifiés en base à chaque appel.
- Toute réponse d'API est construite à partir de la session côté Python ; aucun paramètre `role` ou `user_id` n'est accepté pour s'auto-attribuer un droit.
- **Pont ADMIN (`AdminBridge`, Lot 3)** : le jeton de session est conservé dans un attribut privé du pont, jamais renvoyé à l'interface (ni dans `login`, ni dans `reauthenticate`, ni ailleurs) ; aucune méthode publique n'accepte de jeton, de rôle ou d'identité. Chaque instance de pont possède sa propre session (pas de partage entre ponts). La fermeture de la fenêtre liée (`_bind_window`) verrouille la session ; `lock()` la révoque ; `change_password` et `recover` effacent le jeton local en cas de succès. `session_status()` ne lève jamais et n'expose que `authenticated`, `user`, `session`, `reauth_window_seconds`, `reauth_required`. Les refus sont des exceptions explicites (`AuthenticationRequired`, `ReauthRequired`, `PolicyError`, `AuthError`, `ValueError`) traitées côté UI.

### 10.5 Plafonds globaux et profils locaux
- La table `permission_ceilings` (dans `core/core.db`) fixe un plafond par capacité personnelle (`allowed`, `confirm`, `denied`). Permission effective dans chaque profil = **la plus restrictive** entre la permission locale de l'utilisateur et le plafond global, y compris lorsqu'une confirmation a déjà été accordée (`override="auto"`).
- `PermissionManager.set()` refuse toute valeur plus permissive que le plafond ; un fournisseur de plafonds en erreur ou une valeur invalide entraîne `denied` (fail-closed).
- `files.delete` et `programs.execute` restent **verrouillés en `denied`** : un plafond forgé ou une modification directe de la base ne peut pas les rouvrir.
- Les profils locaux (`profiles/<id>/`, `local` par défaut) sont de simples conteneurs de données **sans aucune donnée d'authentification** (`profile.json` = `version`, `id`, `kind="local"`, `display_name`). L'identifiant est validé strictement (`[a-z0-9][a-z0-9_-]{0,31}`) ; le profil `local` ne peut pas être supprimé.
- `CoreRuntime` ne crée `core/core.db` et `core/secrets.json` qu'à l'ouverture réelle de l'administration (`auth_service()`) : NEMESIS USER démarre sans propriétaire configuré ni base admin. La lecture des plafonds par USER n'ouvre pas `core.db` en écriture ; en cas de base corrompue, le fournisseur lève et toutes les permissions deviennent `denied`.
- Migration v1.0 (`migration.py`) : détection des données racine, sauvegarde zip préalable dans `backups/`, **copie** vers `profiles/local/` (racine intacte), refus d'écraser un profil non vide, marqueur idempotent `core/migration.json`, restauration de sauvegarde protégée contre les traversées de chemin.

### 10.6 Audit
- `admin_audit` est **append-only** : des déclencheurs SQLite interdisent `UPDATE` et `DELETE`.
- Enregistre connexions (succès/échec), verrouillages, déconnexions, ré-authentifications, changements de mot de passe, récupérations, refus de capacités et de ré-authentification, changements de plafonds.
- **Expurgation automatique** : toute clé évoquant mot de passe, secret, jeton, code de récupération, TOTP, sel, hachage, clé API, identifiant ou autorisation est remplacée par `[masqué]` ; valeurs tronquées, profondeur limitée.

### 10.7 Limites de l'isolation applicative
- L'isolation des profils locaux (`profiles/<id>/`) est **applicative** : sur un même compte Windows, un autre processus lancé par le même utilisateur pourrait lire les fichiers de tous les profils ; DPAPI protège les secrets contre un autre compte Windows, pas contre un processus malveillant de la même session. Les profils locaux n'offrent volontairement aucun contrôle d'accès.
- Recommandation : utiliser des **comptes Windows distincts** (et BitLocker) pour une isolation de niveau système. L'isolation OS complète n'est pas revendiquée.
- `core/core.db` n'est pas chiffrée au repos ; elle contient des hachages (scrypt) et non des mots de passe en clair, et aucun secret TOTP (chiffré DPAPI dans `core/secrets.json`).

### 10.8 Intelligence artificielle : configuration ADMIN, usage USER (Lot 3 — livré)
> Implémentation effective : `core/global_config.py`, `ai/gateway.py`, `ai/providers.py` (mode passerelle/autonome), `runtime/core_runtime.py`, `runtime/user_runtime.py`, `api/service.py`, `admin/service.py`, ponts USER/ADMIN. Le comportement v1.0.0 de `NemesisService` autonome (sans passerelle) reste inchangé.

- **Configuration globale réservée au propriétaire** (capacité `admin.ai`, ré-authentification obligatoire) : fournisseurs (Gemini, Groq, OpenAI-compatible, Ollama local), clés API en **écriture seule** (ajout/remplacement/suppression), modèles et modèle par défaut, paramètres globaux (URL OpenAI-compatible en HTTPS, URL Ollama limitée à `127.0.0.1`/`localhost`, délais bornés), activation/désactivation, quotas/limites, test de connexion (`probe`, hors ligne refusé sans appel), erreurs et statistiques techniques. Toute mutation `admin.ai*` est journalisée dans `admin_audit`.
- **Clés API** : chiffrées par **DPAPI** dans `core/secrets.json` (`ai.key.<provider>`), jamais dans `core/config.json`, `profiles/<id>/`, l'audit, les journaux ou les réponses des ponts ; l'interface ADMIN n'affiche que la présence d'une clé (`has_key`). `list_secrets()` ne renvoie que `name`/`category`/`has_value` et les préfixes réservés `identity.`/`ai.key.` ne sont pas modifiables par `set_secret`/`delete_secret`. Les événements d'audit et les logs techniques sont expurgés (`sanitize_text`).
- **Accès USER complet mais sans privilège admin** : NEMESIS USER utilise l'assistant IA et les fonctions IA des modules via une **passerelle IA partagée côté CORE** (`CoreRuntime.ai_gateway()` → `UserRuntime` → `NemesisService`/`AIManager`). Le statut USER est expurgé (aucune clé, URL, modèle, présence de clé, quota détaillé ni fournisseur désactivé) et `ai_set_preferences` n'accepte que `consent`/`memory_enabled`. Le pont USER n'expose ni `ai_configure`, ni `ai_probe`, ni gestion de fournisseurs ; l'accès à l'IA n'ouvre aucune capacité `admin.*`.
- **Consentement et confidentialité** : chaque envoi USER exige `explicit_consent=True` ; pour un **fournisseur externe**, le profil doit en plus avoir accepté la notice (`consent_acknowledged`) et les permissions effectives `ai.external` et `network.access` (plafonds globaux compris) sont vérifiées côté Python ; statut et réponse indiquent `external=true` et une notice (`external_notice`). **Ollama** reste strictement local (`127.0.0.1`/`localhost`) : aucune donnée ne quitte le PC, ni consentement de transmission externe ni permissions externes ne sont requis, et il reste utilisable hors ligne. NEMESIS n'envoie jamais les fichiers automatiquement.
- **Quotas** : plafonds de requêtes quotidiens (global et/ou par profil) contrôlés côté Python **avant** tout appel réseau ; dépassement refusé (`quota_global`/`quota_profile`) sans appel fournisseur, compté dans les métriques.
- **Indisponibilité** : aucun fournisseur configuré/activé, clé absente, désactivé, modèle absent, hors ligne ou quota atteint ⇒ `available=false` avec `reason` et message clair, `ai_chat`/`ai_generate_rule` renvoient `{ok:false, error}` sans exception non gérée ni plantage.
- **Statistiques/erreurs** : `core/ai_metrics.json` non secret, écriture atomique (fichier temporaire remplacé), consultable côté ADMIN uniquement (`admin.ai_metrics`/`admin.ai_reset_metrics`), sans contenu des messages ni secret ; aucune création de `core/config.json`, `core/secrets.json`, `core/core.db` ou `core/ai_metrics.json` au simple démarrage USER (lecture paresseuse).
- **Profils** : seuls mémoire de conversation, préférences, consentement et permissions personnelles restent dans le profil ; les éventuelles clés/`provider`/URL héritées d'un profil migré v1.0 sont ignorées côté USER (le fournisseur actif vient exclusivement de la configuration globale ADMIN) et aucune clé n'est écrite dans `profiles/<id>/`.

### 10.9 Ponts pywebview à liste blanche (Lot 3)
- **`UserBridge`** : liste blanche stricte de méthodes (vérifiée par test : aucune méthode admin, aucun attribut `token`/`role`/`user_id`/`service`/`core`). Les réponses sont assainies : `config.ai` limité à `consent_acknowledged`/`memory_enabled`, `app` sans chemins techniques, `services` sans URL, identifiants, dépôt de mise à jour ni chemins ; `get_about` limité à `app`/`autostart_enabled`/`license`. Méthodes retirées du pont USER : configuration IA/services, cloud, mises à jour, exports/sauvegardes/restauration, effacement local, `open_url`, `open_data_folder` ; `list_local_profiles` ne renvoie que des métadonnées. Les erreurs IA sont converties en `{ok:false, error}` expurgé.
- **`AdminBridge`** : méthode explicite par opération (pas de méthode générique `*args/**kwargs` exposée à l'UI), appels forgés (`token=`, `role=`, `user_id=`) rejetés (`TypeError`), session requise pour toute opération d'administration, capacités sensibles soumises à ré-authentification, secrets en écriture seule, audit expurgé.
- **`app.py`** : plus de `js_api=service` ; selon le mode, `js_api` est un `UserBridge` ou un `AdminBridge` ; `--profile` choisit le profil local USER (sans auth) ; `--admin` ouvre le portail propriétaire.
- **Limite connue (Lot 3)** : l'isolation USER/ADMIN est celle du processus et des ponts ; les deux interfaces ne sont pas encore séparées visuellement (Lot 4). L'UI v1.0.0 embarquée n'appelle pas encore les nouvelles méthodes des ponts.
