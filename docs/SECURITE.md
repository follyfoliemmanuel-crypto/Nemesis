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

- **Clés API IA, jeton agent, secret HMAC Cloud** : stockés dans `secrets.json`, chiffrés par **Windows DPAPI** (portée utilisateur), via `security/dpapi.py`.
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
