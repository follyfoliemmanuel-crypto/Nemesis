# API du pont Desktop (`window.pywebview.api`)

L'interface React n'utilise **ni HTTP ni port local** : elle appelle les méthodes publiques de `NemesisService` exposées par pywebview via `window.pywebview.api`. Toutes les méthodes sont asynchrones côté JavaScript (retour de promesse, sérialisation JSON).

```ts
import { call } from './lib/bridge'
const boot = await call<Bootstrap>('get_bootstrap')
```

**Conventions générales**

- Les erreurs métier sont converties en `{ ok: false, error: "message lisible" }` (ou incluses dans un objet de résultat) ; les exceptions de programmation remontent comme rejet de promesse nettoyé par `bridge.ts`.
- Aucune méthode ne renvoie de secret (clé API, jeton, secret HMAC) : seuls des booléens `has_key` / `configured` sont exposés.
- Les chemins sont des chaînes absolues Windows. Les opérations sur fichiers sont refusées hors des dossiers autorisés (dossiers surveillés + scopes accordés).
- Les mutations sont journalisées dans `activity_logs` (page Historique et activités).

## 1. État et démarrage

| Méthode | Paramètres | Retour |
|---|---|---|
| `get_bootstrap()` | — | Objet `Bootstrap` : `app`, `onboarding_completed`, `config`, `network`, `autostart_enabled`, `watcher`, `dashboard`, `permissions`, `rules`, `confirmations` (en attente), `ai`, `services`, `activity`. |
| `get_state()` | — | État résumé (config publique, réseau, permissions, watcher, IA, services, dashboard allégé). |
| `get_dashboard()` | — | Statistiques : fichiers, lots, règles, activité, série sur 7 jours, réseau, watcher, IA, cloud. |
| `get_about()` | — | `{ app, autostart_enabled, license: "AGPL-3.0-or-later", paths }`. |
| `complete_onboarding(data)` | `assistant_name`, `theme`, `watched_folders`, `watched_events`, `auto_organize`, `autostart`, `ai_provider`, `ai_model`, `ai_memory`, `ai_consent`, `ai_api_key` (si externe) | `Bootstrap` mis à jour. Configure aussi l'IA si un fournisseur ≠ `none` est choisi. |
| `skip_onboarding()` | — | `Bootstrap` avec réglages par défaut et `onboarding_completed = true`. |
| `reset_onboarding()` | — | `Bootstrap` avec `onboarding_completed = false`. |
| `update_settings(data)` | Champs modifiables : `assistant_name`, `theme` (`dark`/`light`), `watched_folders`, `auto_organize`, `clean_names`, `detect_duplicates`, `dry_run_default`, `watched_events` (`created`/`moved`/`modified`), `autostart` | `{ ok, config, state }` (ou erreur). |

## 2. Permissions et confirmations

| Méthode | Paramètres | Retour |
|---|---|---|
| `set_permission(capability, mode, scopes?)` | `capability` parmi les 11 capacités, `mode` ∈ `allowed`/`confirm`/`denied`, `scopes` : liste de dossiers (facultatif) | `{ ok, ... }`. Refuse d'accorder `files.delete` ou `programs.execute` (toujours `denied`). |
| `list_confirmations(include_resolved=False)` | booléen | Liste des confirmations en attente (ou toutes si `True`). |
| `resolve_confirmation(conf_id, approve)` | identifiant, booléen | `{ ok, approved, confirmation_id, execution?: { task_id, status, result } }`. Si `approve` : réexécution de la tâche (`original_key:confirmed`, `auto_approved=True`). |

Capacités : `files.read`, `files.watch`, `files.organize`, `files.move`, `files.rename`, `files.delete`, `network.access`, `ai.external`, `system.settings`, `system.autostart`, `programs.execute`.

## 3. Fichiers

| Méthode | Paramètres | Retour |
|---|---|---|
| `scan_folder(folder?)` | dossier (défaut : premier dossier surveillé) | Inventaire (fichiers, catégories, tailles, doublons éventuels). |
| `sort_folder(folder?, dry_run=True, clean_names?, detect_duplicates?)` | options de tri | Plan ou résultat réel (lot, tâches, confirmations en attente, erreurs). |
| `organize_file(file_path, destination_folder?, clean_names=True, dry_run=False)` | fichier | Résultat de la tâche. |
| `move_file(file_path, destination_folder, dry_run=False)` | fichier + destination | Résultat (peut être `pending_confirmation`). |
| `rename_file(file_path, new_name?, pattern?, clean_names=True, dry_run=False)` | fichier | Résultat (peut être `pending_confirmation`). |
| `process_document(kind, file_path)` | `kind` = `pdf` ou `excel` | Analyse et rapport généré. |
| `undo_last_batch(batch_id?)` | lot facultatif (défaut : dernier lot) | Restauration des déplacements/renommages. |
| `list_batches()` | — | Lots récents (pour l'historique et l'undo). |
| `list_reports()` | — | 30 derniers rapports dans `reports/` (nom, chemin, taille, date). |
| `process_local_queue()` | — | Traite la file locale (appelée aussi par la boucle). |
| `pick_folder()` / `pick_file()` | — | Chemin choisi via boîte de dialogue native, ou `null`. |

## 4. Règles

| Méthode | Paramètres | Retour |
|---|---|---|
| `list_rules()` | — | Liste des règles avec dernière exécution. |
| `get_rule(rule_id)` | id | Règle + historique (`runs`) ou `null`. |
| `validate_rule(data)` | brouillon de règle | `{ ok, errors[] }` / règle normalisée. |
| `create_rule(data)` / `update_rule(rule_id, data)` | brouillon | Règle créée/mise à jour (ou erreur de validation). |
| `toggle_rule(rule_id, enabled)` | booléen | Règle mise à jour. |
| `delete_rule(rule_id)` | id | `{ ok }`. |
| `run_rule(rule_id)` | id | Résultat d'exécution + entrée `rule_runs`. |
| `list_rule_runs(rule_id?, limit=50)` | — | Historique d'exécutions. |

Structure d'une règle (`data`) :

```json
{
  "name": "Trier les PDF des Téléchargements",
  "description": "Déplace les nouveaux PDF vers Documents/PDF",
  "trigger_type": "folder.watch",
  "trigger": { "events": ["created", "moved"] },
  "conditions": { "extensions": [".pdf"] },
  "action_type": "organize",
  "action": { "clean_names": true, "detect_duplicates": true, "isolate_duplicates": true },
  "scope": { "folders": ["C:\\Users\\Utilisateur\\Downloads"] },
  "policy": "inherit",
  "enabled": false
}
```

- `trigger_type` : `manual`, `folder.watch`, `schedule.cron` (`trigger = { "cron": "0 9 * * 1-5", "timezone": "Europe/Paris" }`).
- `conditions` : `extensions`, `name_contains`, `name_regex`, `min_size_bytes`, `max_size_bytes`, `older_than_minutes`, `source_folder`.
- `action_type` : `organize`, `move` (`destination_folder` requis), `rename` (`clean_names`, `new_name` ou `pattern`), `process_pdf` (`max_pages`), `process_excel` (`sample_rows`), `scan_folder`, `notify` (`message` requis), `undo_last`.
- `policy` : `inherit` (applique les permissions globales) ou `auto` (exécute directement les actions autorisées dans les dossiers surveillés, **jamais** au-delà d'un `denied`).

## 5. Activité

| Méthode | Paramètres | Retour |
|---|---|---|
| `list_activity(limit=100, level?)` | `level` ∈ `INFO`/`WARNING`/`ERROR` (facultatif) | `{ logs, batches, confirmations, runs, reports? }` selon la structure `ActivityPayload` — utilisé par les 5 onglets de la page Historique. |

## 6. Intelligence artificielle

| Méthode | Paramètres | Retour |
|---|---|---|
| `ai_status()` | — | `AiStatus` : fournisseur, modèle, `ollama_url`, `has_key`, `consent_acknowledged`, `memory_enabled`, `available`, `external`, `needs_key`, `disclosure`, `providers`, `permission_mode`, `network`, `history`. |
| `ai_configure(data)` | `provider`, `model?`, `ollama_url?`, `api_key?`, `consent?`, `memory_enabled?` | Statut mis à jour. Fournisseur externe : `consent=True` (ou déjà enregistré) et clé requis. Un `model` non vide remplace le modèle ; vide conserve la valeur par défaut/actuelle. |
| `ai_probe(provider?)` | fournisseur facultatif | `{ ok, message }` — teste la disponibilité (Ollama local ou API distante avec la clé enregistrée). |
| `ai_chat(message, history?, explicit_consent=False)` | message, historique, consentement | Réponse de l'IA + message enregistré. Pour un fournisseur distant : `explicit_consent=True` requis à chaque envoi ; permissions `ai.external` et `network.access` requises. |
| `ai_generate_rule(prompt, explicit_consent=False)` | description en langage naturel | Proposition de règle validée (`extract_json_object` + `validate_rule`), à confirmer avant création. |
| `ai_clear_memory()` | — | Efface la mémoire locale (`ai_messages`). |

Notice de transmission : `status().disclosure` (et `EXTERNAL_AI_DISCLOSURE`) décrit les données envoyées à un fournisseur distant. Aucun fichier n'est jamais joint automatiquement.

## 7. Services facultatifs, Cloud, mises à jour

| Méthode | Paramètres | Retour |
|---|---|---|
| `services_status()` | — | État détaillé : réseau + permission, IA, Cloud (configuration, consentement, notice `disclosure`), mises à jour, chemins. |
| `configure_services(data)` | `enabled`, `hub_url`, `agent_id`, `token?`, `hmac_secret?`, `consent`, `check_updates`, `update_repo` | État mis à jour. Refuse l'activation sans consentement, sans URL/identifiants, ou si `network.access == denied`. Méthode interne, refusée dès que le Hub est réglé dans l'espace admin. |
| `test_cloud()` | — | Test `GET /api/health` (si activé et autorisé). |
| `sync_cloud_now()` | — | Synchronisation immédiate (heartbeat, journaux, tâches). Désactivée si `cloud_enabled` faux ou permission réseau non accordée. |
| `check_updates()` | — | `{ enabled: false, message }` ou résultat d'évaluation : `current_version`, `latest_version`, `update_available`, `release`, `installer`, `checksums`. |
| `download_update(sha256)` | empreinte SHA-256 attendue (64 caractères hex) | Télécharge l'installateur de la release dans `updates/` et vérifie l'empreinte ; refuse sans empreinte publiée. |

## 8. Données, sauvegardes, système

| Méthode | Paramètres | Retour |
|---|---|---|
| `export_data()` | — | Export JSON dans `exports/` (sans secrets). |
| `export_config()` | — | Export de configuration dans `exports/`. |
| `backup_database()` | — | Sauvegarde cohérente de `nemesis.db` dans `backups/`. |
| `restore_config(path)` | chemin d'un export de configuration | Restauration assainie (validation + sauvegarde préalable), met à jour config/état. |
| `wipe_local_data(confirmation, keep_config=True, keep_reports=False)` | `confirmation` doit valoir exactement `EFFACER` | Efface les données locales après sauvegarde de sécurité. |
| `open_data_folder(kind="root")` | `root`, `logs`, `reports`, `backups`, `exports`, `updates`… | Ouvre l'explorateur Windows à l'emplacement demandé. |
| `open_url(url)` | URL `http://` ou `https://` uniquement | Ouvre dans le navigateur par défaut ; tout autre schéma est refusé. |

## 9. Format des principaux objets

- **Statut d'exécution (`TaskEnvelope.status`)** : `completed`, `failed`, `rejected` (permission refusée ou action inconnue), `pending_confirmation` (en attente d'accord), `ignored`.
- **Statut d'exécution de règle (`rule_runs.status`)** : `success`, `failed`, `skipped` (conditions non remplies), `pending_confirmation`, `rejected`.
- **Confirmation** : `{ id, kind ("task"…), capability, title, description, payload, status, created_at, … }` — `payload.details` et `payload.payload` décrivent l'action.
- **Erreur** : `{ ok: false, error: "message" }` ou `{ "error": "message" }` selon la méthode.

Les contrats TypeScript exacts sont dans [`desktop/ui-src/src/types.ts`](../desktop/ui-src/src/types.ts). Pour l'API HTTP du Hub Cloud facultatif, voir [CLOUD.md](CLOUD.md).
