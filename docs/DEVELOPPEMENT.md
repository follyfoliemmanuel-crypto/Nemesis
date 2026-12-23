# Développement

## 1. Prérequis

- Windows 10/11 x64
- **Python 3.13** (64 bits)
- **Node.js 20+** avec npm
- Git
- Facultatif pour le packaging : **Inno Setup 6** (`winget install JRSoftware.InnoSetup`)

## 2. Environnement Python

```powershell
cd desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

Dépendances d'exécution (`requirements.txt`) : `httpx`, `watchdog`, `pypdf`, `openpyxl`, `tzdata`, `pywebview`, `pystray`, `pillow`.
Dépendances de développement (`requirements-dev.txt`) : `pytest`, `pyinstaller`.

> Le paquet `tzdata` est important sous Windows : il fournit la base IANA utilisée par le planificateur cron (fuseaux horaires) en complément de `zoneinfo`.

## 3. Interface (React + Vite + Tailwind)

```powershell
cd desktop\ui-src
npm install
npm run typecheck     # tsc -b --pretty false
npm run build         # produit ..\ui-dist (index.html + assets)
```

### Développement de l'interface avec rechargement à chaud

Le pont `window.pywebview.api` n'est injecté que dans la fenêtre pywebview. Pour itérer rapidement :

```powershell
# Terminal 1 — serveur Vite
cd desktop\ui-src
npm run dev            # http://localhost:5173

# Terminal 2 — application pointant vers Vite
cd desktop
$env:NEMESIS_UI_DEV_URL = "http://localhost:5173"
.\.venv\Scripts\python.exe -m nemesis --debug
```

Sans variable `NEMESIS_UI_DEV_URL`, l'application charge `desktop/ui-dist/index.html` (chemin relatif, sans serveur local ni port TCP : l'interface communique par le pont `js_api` de pywebview).

### Organisation de l'interface

```
desktop/ui-src/src/
├── App.tsx                 Chargement du pont, bootstrap, navigation, polling 15 s, thème, toasts, ErrorBoundary
├── main.tsx                Point d'entrée React (sans StrictMode : évite les doubles appels au pont)
├── index.css               Variables CSS des thèmes clair/sombre et composants utilitaires
├── types.ts                Contrats TypeScript des réponses du service Python
├── lib/
│   ├── bridge.ts           call(method, ...args) + waitForBridge()
│   ├── app-context.tsx     Contexte global : boot, refresh, notify, navigate, openConfirmations, setTheme
│   ├── actions.ts          useTask (busy/toasts/confirmations), usePickFolder, usePickFile
│   ├── format.ts           Libellés (déclencheurs, actions, conditions, statuts), dates
│   └── cn.ts               Concaténation de classes
├── components/
│   ├── ui.tsx              Card, Badge, Button, IconButton, Toggle, SwitchRow, Field, EmptyState, Alert, Modal, Spinner, CodeBlock…
│   ├── Sidebar.tsx         Navigation groupée, badges de confirmations, état local/réseau/veille
│   ├── Topbar.tsx          Titre de page, badge mode local/connecté, en ligne, cloche, thème
│   ├── ConfirmationsModal.tsx  Approbation / refus des actions en attente
│   ├── Onboarding.tsx      Assistant de premier lancement (5 étapes)
│   ├── RuleEditor.tsx      Formulaire de règle + génération IA facultative
│   └── ResultViewer.tsx    Affichage structuré des résultats d'actions
├── navigation/
│   ├── registry.tsx        Registre PAGES (11 pages) + NAV_GROUPS + getPage()
│   └── widgets.tsx         Registre des widgets du tableau de bord
└── pages/
    ├── Dashboard.tsx, dashboard-widgets.tsx
    ├── Assistant.tsx, Files.tsx, Rules.tsx (règles + automatisations), Workflows.tsx
    ├── Permissions.tsx, Activity.tsx, AI.tsx, Settings.tsx, Services.tsx
```

**Ajouter une page** : créer le composant dans `pages/`, l'enregistrer dans `navigation/registry.tsx` (id, label, subtitle, icon, component, showConfirmationBadge) — la barre latérale, le titre et le routage se mettent à jour automatiquement.

**Conventions UI** :
- Toujours passer par `useApp()` pour `boot`, `refresh()`, `notify()`, `navigate()`, `openConfirmations()`, `setTheme()`.
- Après une action, appeler `refresh()` pour re-synchroniser `boot`.
- Les champs `boot` reflètent l'état réel du service : ne jamais simuler un succès côté interface.
- Utiliser les variables CSS (`var(--bg-app)`, `var(--accent)`…) pour rester compatible thèmes clair/sombre.

## 4. Lancer et tester le noyau

```powershell
cd desktop

# Lancer l'application complète
.\.venv\Scripts\python.exe -m nemesis

# Diagnostic sans fenêtre (répertoire de données isolé recommandé)
$env:NEMESIS_DATA_DIR = "$env:TEMP\nemesis-dev"
.\.venv\Scripts\python.exe -m nemesis --check
.\.venv\Scripts\python.exe -m nemesis --version

# Tests unitaires (29 tests : sécurité, permissions, tri, undo, règles, cron, IA, backup, migration…)
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Les tests utilisent des répertoires temporaires (`NEMESIS_DATA_DIR`/`NEMESIS_LEGACY_AGENT_DIR`) et ne touchent ni vos données réelles ni `agent-windows/`.

Avec pytest (facultatif) : `.\.venv\Scripts\python.exe -m pytest tests -q`.

## 5. Variables d'environnement utiles

| Variable | Rôle |
|---|---|
| `NEMESIS_DATA_DIR` | Répertoire de données local (prioritaire, y compris sur le mode portable). |
| `NEMESIS_UI_DEV_URL` | URL du serveur Vite pour le développement UI. |
| `NEMESIS_LEGACY_AGENT_DIR` | Force le dossier de l'ancien agent à importer (migration legacy). |

## 6. Comprendre le noyau Python

```
desktop/nemesis/
├── __init__.py          __version__, APP_NAME
├── __main__.py          python -m nemesis
├── app.py               CLI, logging, instance unique, zone de notification, fenêtre pywebview
├── core/
│   ├── paths.py         %LOCALAPPDATA%\NEMESIS, portable, migration legacy
│   ├── config.py        DEFAULT_CONFIG, chargement/validation/sauvegarde, catégories, chemins surveillés
│   ├── db.py            SQLite WAL, schéma v2, activité, règles, file, confirmations, import legacy, export/wipe
│   ├── connectivity.py  Détection Internet locale (WinINet) sans transfert de données
│   ├── autostart.py     Raccourci de démarrage (dossier Démarrage personnel)
│   ├── backup.py        Exports, sauvegarde DB, restauration config assainie, effacement
│   └── updates.py       Releases GitHub, parsing checksums, comparaison de versions, vérification SHA-256
├── security/
│   ├── safety.py        Sécurité des chemins (racines autorisées, refus traversées/liens), noms de fichiers
│   ├── permissions.py   Capacités, modes, scopes, confirmations en attente, historique
│   └── dpapi.py         Coffret de secrets chiffré Windows DPAPI (portée utilisateur)
├── engine/
│   ├── sorter.py        Catégorisation, nettoyage des noms, doublons SHA-256, plan de tri, renommage
│   ├── doc_processor.py Extraction PDF/Excel, rapports
│   ├── executor.py      Liste blanche d'actions, permissions, idempotence, confirmations, undo par lot
│   └── watcher.py       Surveillance watchdog + repli interrogation + scrutation périodique
├── rules/
│   ├── cron.py          Parseur cron 5 champs + fuseaux (UTC, local, ZoneInfo)
│   └── engine.py        CRUD/validation des règles, conditions, exécution, run_due, handle_file_event
├── ai/
│   └── providers.py     PROVIDERS, AIError, extract_json_object, AIManager (status, configure, chat, probe, generate_rule)
├── cloud/
│   └── connector.py     CloudConnector (status, configure, test_connection, sync_once)
└── api/
    └── service.py       NemesisService : façade unique exposée à l'interface
```

### Cycle de vie

1. `NemesisService.__init__` charge config/db/secrets, initialise les gestionnaires et importe une seule fois les données legacy si présentes (sans modifier l'original).
2. `service.start()` démarre la boucle locale (thread daemon, tick 1 s) : scrutation des règles cron dues, synchronisation Cloud si les conditions sont réunies, rafraîchissement réseau/watcher.
3. `pywebview` expose `service` via `js_api` ; l'interface appelle `get_bootstrap()` puis se resynchronise toutes les 15 s.
4. `service.stop()` arrête proprement watchers, boucle et connexions.

### Ajouter une action exécutable

1. Déclarer l'action dans l'exécuteur (`engine/executor.py`) avec sa capacité de permission et sa validation.
2. Autoriser l'action dans `rules/engine.py` (`ACTION_TYPES`, `_validate_action`, exécution).
3. Exposer le formulaire dans `components/RuleEditor.tsx` et le libellé dans `lib/format.ts`.
4. Ajouter un test dans `tests/test_desktop.py`.

Toute nouvelle action destructrice ou réseau doit rester **refusée par défaut** et suivre le modèle `allowed`/`confirm`/`denied`.

### Ajouter un fournisseur IA

1. Ajouter l'identifiant dans `PROVIDERS`, `DEFAULT_MODELS`, `PROVIDER_INFO` (`ai/providers.py`).
2. Implémenter l'appel dans `AIManager` (clé via coffret DPAPI, consentement explicite, notice `EXTERNAL_AI_DISCLOSURE` si distant).
3. Vérifier que `ai_configure`, `ai_probe`, `ai_chat` et l'interface (`pages/AI.tsx`) le prennent en charge.
4. Ajouter des tests avec un transport HTTP simulé (aucun appel réseau réel dans les tests).

## 7. Ancien agent, Hub Cloud et legacy

- **`agent-windows/`** : conservé intact pour la compatibilité avec un Hub existant. Ne pas modifier sans raison ; ses tests propres restent dans `agent-windows/tests/`.
- **`cloud-hub/`** : module facultatif séparé (Cloudflare Worker + D1). Voir [docs/CLOUD.md](docs/CLOUD.md).
- **`frontend/`** : ancienne interface web du Hub, conservée comme référence visuelle et source du logo.
- **`robot.py`** : doublon obsolète de `agent-windows/file_sorter.py`, archivé dans `docs/legacy/robot.py` (ne plus l'utiliser).

## 8. Avant de proposer une modification

```powershell
cd desktop
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ui-src
npm run typecheck
npm run build
```

Puis, si vous touchez au packaging : `powershell -ExecutionPolicy Bypass -File ..\packaging\build.ps1`.

Vérifiez qu'aucun secret ni fichier de données n'est ajouté à Git (`git status`, `.gitignore`). Voir [CONTRIBUTING.md](../CONTRIBUTING.md).
