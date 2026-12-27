# Mode connecté et Hub Cloud (facultatif)

Le **Hub Cloud** est un module **strictement facultatif**, séparé de l'application Desktop. NEMESIS Desktop fonctionne complètement sans lui. Aucune requête n'est émise vers le Hub tant que le mode connecté n'est pas activé, que la permission `network.access` n'est pas `allowed`, et que l'appareil n'est pas en ligne.

> **Périmètre** : le Hub est conçu pour **un agent NEMESIS Desktop** (heartbeat, journaux, tâches distantes, sauvegarde). La synchronisation multi-utilisateurs du Hub a été abandonnée au profit du Desktop local-first ; `cloud-hub/` reste le Worker Cloudflare + D1 existant.

## 1. Architecture du Hub (`cloud-hub/`)

- **Cloudflare Worker** (Hono + TypeScript) avec base **D1** (SQLite) et migrations dans `cloud-hub/migrations/`.
- Authentification :
  - tableau de bord web : JWT (`JWT_SECRET`), compte administrateur (`ADMIN_EMAIL` / `ADMIN_PASSWORD`) ;
  - agent : jeton `Authorization: Bearer <AGENT_TOKEN>` + signature **HMAC-SHA256** du corps (`X-Nemesis-Signature`, secret `HMAC_SECRET`), en-tête `X-Agent-Id`.
- Stockage des secrets de développement : `cloud-hub/.dev.vars` (ignoré par Git ; modèle dans `cloud-hub/.dev.vars.example`). En production, utilisez `npx wrangler secret put <NOM>`.

### Endpoints agent utilisés par le Desktop

| Méthode | Chemin | En-têtes | Corps / Réponse |
|---|---|---|---|
| `GET` | `/api/health` | — | `{ "ok": true, ... }` (test de connexion) |
| `POST` | `/api/agent/heartbeat` | Bearer + `X-Agent-Id` + `X-Nemesis-Signature` | `{ agent_id, status: "online", watched_folders, version, mode: "desktop-local-first" }` |
| `POST` | `/api/agent/logs/batch` | idem | `{ agent_id, logs: [{ level, event_type, message, details, created_at }] }` (30 journaux non synchronisés max par cycle) |
| `GET` | `/api/agent/tasks/pending?agent_id=<id>` | Bearer | `{ tasks: [{ task_id, action, payload, idempotency_key? }] }` |
| `POST` | `/api/agent/tasks/:taskId/result` | idem | Résultat d'exécution local `{ task_id, status, result }` signé |

Le Hub expose aussi une API d'administration (JWT) : `/api/auth/login`, `/api/dashboard/summary`, `/api/activity`, `/api/tasks/*`, `/api/automations*`, `/api/ai/*`, `/api/backup/export`, `/api/webhooks/activepieces/:automationId`. Voir `cloud-hub/src/index.ts`.

### Ce que fait le connecteur Desktop (`nemesis/cloud/connector.py`)

Toutes les 15 s, la boucle locale appelle `sync_once()` **uniquement si** :

1. le Hub est activé, avec consentement, dans l'espace admin ;
2. permission `network.access == allowed` ;
3. `NetworkMonitor` indique `online == True` ;
4. URL, jeton et secret HMAC sont configurés.

Sinon, il ne fait rien (aucune requête, aucune erreur). Chaque cycle :

1. heartbeat ;
2. envoi des journaux non synchronisés (marqués `synced` après succès) ;
3. récupération des tâches en attente ; seules les actions de la liste blanche (`ALLOWED_ACTIONS`) sont exécutées, via le même `TaskExecutor` que les actions locales (donc **soumises aux permissions et confirmations locales** et à l'idempotence) ;
4. envoi des résultats signés.

En cas d'erreur d'authentification (401/403), `last_auth_error` est mémorisé. En cas de coupure réseau, `last_error` est renseigné et le cycle suivant réessaie sans bloquer le mode local.

## 2. Configurer le Desktop

1. Déployez le Hub (voir `DEPLOY_CLOUDFLARE.md` à la racine et la section 3 ci-dessous).
2. Dans l'**espace admin** (Réglages → Espace admin → Connexions) :
   - adresse du Hub (`https://...` obligatoire ; `http://localhost:...` ou `http://127.0.0.1:...` toléré en développement) ;
   - nom de ce PC sur le Hub (ex. `poste-bureau`) ;
   - jeton et secret de signature (HMAC) fournis par le Hub ;
   - coche ton accord, puis active la connexion. Le Hub reçoit l'état du PC, l'historique d'activité et les résultats des tâches distantes, et peut envoyer des tâches.
3. Côté **client** : Autorisations → « Accès réseau » → *Autorisé*. Sans cela, rien n'est envoyé : le client garde le dernier mot.
4. Le jeton et le secret sont chiffrés dans `core/secrets.json` (DPAPI). Ils ne figurent jamais dans `config.json`, les exports ou les journaux, et ne sont jamais transmis à l'interface client.
5. Couper la connexion dans l'espace admin suffit à arrêter toute requête, sans redémarrer.

Dès qu'une adresse est renseignée dans l'espace admin, elle remplace tout ancien réglage du profil. Un Hub réglé dans une très ancienne version, au niveau du profil, continue de fonctionner tant que l'admin n'a rien renseigné.

## 3. Déployer le Hub (résumé)

Le guide pas à pas existant reste [`DEPLOY_CLOUDFLARE.md`](../DEPLOY_CLOUDFLARE.md). En résumé :

```powershell
cd cloud-hub
npm install
npx wrangler login
npx wrangler d1 create nemesis-hub            # renseigner database_id dans wrangler.toml
npx wrangler d1 migrations apply nemesis-hub --remote
npx wrangler secret put JWT_SECRET
npx wrangler secret put AGENT_TOKEN
npx wrangler secret put HMAC_SECRET
npx wrangler secret put ADMIN_EMAIL
npx wrangler secret put ADMIN_PASSWORD
npx wrangler deploy
```

Développement local :

```powershell
Copy-Item .dev.vars.example .dev.vars   # puis remplacez les valeurs
npm run dev
```

`npm run typecheck` vérifie le TypeScript du Worker.

## 4. Sécurité et bonnes pratiques

- **Ne committez jamais** `cloud-hub/.dev.vars`, `cloud-hub/.wrangler/`, ni de secret en clair. `.gitignore` les exclut ; vérifiez avec `git status` avant chaque commit.
- Les valeurs de `.dev.vars.example` sont des exemples à changer impérativement (`CHANGE_ME_AT_PAIRING`, etc.).
- **Rotation** : si un secret a été exposé (capture, dépôt public, sauvegarde partagée), régénérez `AGENT_TOKEN` et `HMAC_SECRET` côté Worker (`wrangler secret put`) et mettez à jour le Desktop. En cas de fuite de `JWT_SECRET`, tous les jetons du tableau de bord sont à renouveler.
- Utilisez des secrets longs et aléatoires (`openssl rand -hex 32` ou `[Convert]::ToHexString((1..32 | % { Get-Random -Max 256 }))`).
- Le Hub ne reçoit **jamais** le contenu de vos fichiers : uniquement des métadonnées d'activité (messages, types, détails des journaux), l'état de l'agent et les résultats d'actions autorisées.
- Les tâches distantes restent soumises à la liste blanche locale et aux permissions : une action `denied` ou `confirm` non approuvée n'est pas exécutée.
- HTTPS est obligatoire pour tout Hub distant.
- Limitez l'accès au tableau de bord du Hub (mot de passe administrateur fort, pas d'exposition inutile).

## 5. Sauvegarde distante et restauration

- `GET /api/backup/export` (API admin du Hub) exporte les données du Hub.
- Côté Desktop, `export_data()`, `export_config()` et `backup_database()` créent des sauvegardes **locales** dans `exports/` et `backups/` ; elles n'incluent jamais les secrets.
- `restore_config(path)` valide et assainit la configuration importée et sauvegarde la configuration actuelle avant remplacement.
- Pour migrer un poste : copiez le dossier `%LOCALAPPDATA%\NEMESIS` (application fermée) ou utilisez les exports ; les secrets DPAPI ne sont pas transférables tels quels, ressaisissez les clés API / jetons Cloud sur le nouveau poste.

## 6. Sans Hub

Le mode local reste complet : tri, surveillance, règles, rapports, IA locale Ollama, permissions, historique, sauvegardes locales. Le Hub n'est requis pour aucune fonction essentielle.
