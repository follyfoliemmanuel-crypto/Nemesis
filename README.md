# NEMESIS — assistant Windows local-first

NEMESIS est un logiciel de bureau Windows **open source (AGPL-3.0-or-later)** qui surveille, classe et documente tes fichiers **localement**. Il fonctionne sans Internet, sans compte et sans serveur central. Les services distants (IA en ligne, Hub Cloud) sont **strictement facultatifs** et ne s'activent qu'après une autorisation explicite. Seule la recherche de nouvelles versions sur GitHub est active par défaut ; elle se coupe dans les Réglages.

> **Principe directeur :** rien ne quitte ton ordinateur sans que tu l'aies décidé. En cas de coupure réseau, toutes les fonctions locales continuent de fonctionner.

**Dépôt officiel :** [github.com/follyfoliemmanuel-crypto/Nemesis](https://github.com/follyfoliemmanuel-crypto/Nemesis)

---

## Fonctionnalités principales

- **Mode local autonome** : base SQLite locale (WAL), configuration JSON, journaux, règles, file d'attente et historiques stockés dans `%LOCALAPPDATA%\NEMESIS`.
- **Surveillance de dossiers** (watchdog, repli par interrogation périodique) avec détection des nouveaux fichiers, événements configurables (`created`, `moved`, `modified`).
- **Tri automatique réversible** : classement par catégories, nettoyage des noms, détection de doublons **SHA-256**, isolement des doublons, renommage, déplacement sécurisé, **annulation (undo)** par lot.
- **Documents** : analyse de PDF (`pypdf`) et de classeurs Excel (`openpyxl`), rapports PDF/Excel.
- **Moteur de règles local** : déclencheurs manuel, surveillance de dossier ou planification cron (fuseaux horaires gérés), conditions (extensions, nom, taille, âge…), actions sûres (`organize`, `move`, `rename`, `process_pdf`, `process_excel`, `scan_folder`, `notify`, `undo_last`), historique d'exécution.
- **Permissions locales à 3 niveaux** (`allowed`, `confirm`, `denied`) et **confirmations explicites** pour les actions sensibles. La suppression définitive et l'exécution de programmes sont **toujours refusées**.
- **Assistant NEMESIS** : conversation et génération de règles assistées par IA, **désactivées par défaut** ; IA locale facultative via **Ollama** (`127.0.0.1:11434`) ; fournisseurs distants (Gemini, Groq, OpenAI-compatible) uniquement sur consentement, clés chiffrées par **Windows DPAPI**.
- **Mode connecté facultatif** : synchronisation avec le Hub Cloud NEMESIS (heartbeat, journaux, tâches signées HMAC). Le propriétaire le règle dans l'espace admin ; le client garde le dernier mot avec l'autorisation « Accès réseau ». Aucune requête si l'option est désactivée.
- **Mises à jour intégrées** : notification Windows quand une nouvelle version sort, puis téléchargement vérifié par **SHA-256**, installation et redémarrage depuis NEMESIS. Rien ne s'installe sans ton clic.
- **Demande en français** : écris « Range les PDF de mes téléchargements », NEMESIS prépare un plan et attend ton accord. Fonctionne sans IA ni Internet.
- **Interface client sans connexion**, thèmes clair et sombre, en 6 sections : Accueil (Demander, Discuter avec l'IA) · Fichiers · Automatisations (En cours, Mes règles, Modèles) · Autorisations · Historique (Journal, Vue d'ensemble) · Réglages (Général, IA, Services).
- **Espace admin protégé**, ouvert depuis les Réglages : mot de passe et code à 6 chiffres. Il règle l'IA, les connexions, les limites d'autorisation, les profils, les sauvegardes et les mises à jour. La page Modules est une page d'information : aucun module ne peut encore être activé ou coupé.
- **Packaging Windows** : exécutable PyInstaller (`--onedir`), installateur Inno Setup `nemesis-setup-<version>.exe`, raccourcis Bureau et menu Démarrer, démarrage automatique facultatif, désinstallation propre qui **préserve tes données**.

---

## Démarrage rapide (utilisateur)

1. Télécharge `nemesis-setup-<version>.exe` depuis la page des releases du dépôt.
2. Lance l'installateur et choisis pour qui l'installer :
   - **pour toi seul** (par défaut) : aucun droit administrateur, dans `%LOCALAPPDATA%\Programs\NEMESIS` ;
   - **pour tous les utilisateurs** : dans `C:\Program Files\NEMESIS`. Windows demande alors ton accord à l'installation et à chaque mise à jour.
3. Au premier démarrage, l'assistant te guide : dossiers à surveiller, organisation, IA facultative, apparence. Tu peux aussi **Passer** pour démarrer immédiatement en mode local par défaut.
4. Les données restent dans `%LOCALAPPDATA%\NEMESIS` (surcharge possible via `NEMESIS_DATA_DIR`, ou mode portable).

Détails, prérequis (WebView2, Windows 10 1809+) et options d'installation silencieuse : [docs/INSTALLATION.md](docs/INSTALLATION.md).

### Vérifier l'intégrité d'un téléchargement

Chaque release publie `SHA256SUMS.txt` :

```powershell
Get-FileHash -Algorithm SHA256 .\nemesis-setup-<version>.exe
# Compare l'empreinte avec SHA256SUMS.txt. Les mises à jour faites depuis NEMESIS sont vérifiées automatiquement.
```

---

## Modes de fonctionnement

| | **Mode local** (par défaut) | **Mode connecté** (facultatif) |
|---|---|---|
| Internet | Non requis | Requis pour les services autorisés |
| Compte / serveur | Aucun | Hub Cloud NEMESIS auto-hébergé |
| Tri, surveillance, règles, rapports | ✔ | ✔ |
| IA | Désactivée, ou Ollama local | Fournisseur distant sur consentement |
| Données | Uniquement sur ton PC | Synchronisation des journaux/tâches autorisées |
| Mises à jour | Aucune recherche hors ligne | Téléchargement, installation et redémarrage dans NEMESIS |

L'état **En ligne / Hors ligne** est affiché en permanence dans l'interface. Une coupure Internet ne bloque jamais le mode local ; le connecteur reprend automatiquement quand les conditions sont réunies (option activée, permission réseau accordée, connexion détectée).

---

## IA modulaire

| Fournisseur | Où tournent les données | Clé requise | Activation |
|---|---|---|---|
| `none` (défaut) | — | Non | Immédiate |
| `ollama` | Sur ton PC (`127.0.0.1:11434`) | Non | Après installation locale d'Ollama |
| `gemini`, `groq`, `openai` | Chez le fournisseur distant | Oui (DPAPI) | Consentement explicite + permissions « Services IA externes » et « Accès réseau » |

Aucune clé n'est jamais écrite dans le code, les journaux ou les exports. Aucun fichier n'est envoyé automatiquement à une IA ; pour un fournisseur distant, la notice indique précisément ce qui est transmis.

---

## Permissions par défaut

| Capacité | Défaut |
|---|---|
| `files.read`, `files.watch`, `files.organize`, `system.settings`, `system.autostart`, `updates.check` | `allowed` |
| `files.move`, `files.rename` | `confirm` |
| `files.delete`, `network.access`, `ai.external`, `programs.execute` | `denied` |

- `files.delete` et `programs.execute` restent **toujours refusés** (non implémentés).
- Toute action `confirm` crée une demande dans **Confirmations** ; rien n'est modifié avant ton accord.
- Une règle ne peut jamais élargir une permission globale (`denied` reste `denied`).
- Détails et modèle de menace : [docs/SECURITE.md](docs/SECURITE.md).

---

## Installation depuis les sources

Prérequis : Windows 10/11 x64, Python 3.13, Node.js 20+ (npm), WebView2 Runtime (généralement déjà présent).

```powershell
# 1. Environnement Python du moteur Desktop
cd desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt

# 2. Interface (React + Vite + Tailwind)
cd ui-src
npm install
npm run build          # produit desktop/ui-dist

# 3. Lancer NEMESIS
cd ..
.\.venv\Scripts\python.exe -m nemesis
```

Vérification rapide du noyau sans ouvrir de fenêtre :

```powershell
$env:NEMESIS_DATA_DIR = "$env:TEMP\nemesis-check"
.\.venv\Scripts\python.exe -m nemesis --check
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Guide complet (développement, UI en mode dev, tests) : [docs/DEVELOPPEMENT.md](docs/DEVELOPPEMENT.md).

---

## Construire l'installateur Windows

```powershell
powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1
```

Sorties dans `desktop/dist/` : `NEMESIS\NEMESIS.exe` (PyInstaller `--onedir`), `nemesis-setup-<version>.exe` (Inno Setup 6) et `SHA256SUMS.txt`. Voir [docs/PACKAGING.md](docs/PACKAGING.md).

---

## Structure du dépôt

```
.
├── desktop/                     Application Windows NEMESIS (produit principal)
│   ├── nemesis/                 Noyau Python
│   │   ├── core/                Chemins, config, DB SQLite, réseau, sauvegardes, mises à jour, autostart
│   │   ├── security/            DPAPI, permissions, confirmations, sécurité des chemins
│   │   ├── engine/              Tri, renommage, documents, exécuteur idempotent, surveillance
│   │   ├── rules/               Moteur de règles + cron (zoneinfo/tzdata)
│   │   ├── ai/                  Fournisseurs IA modulaires (none, Ollama, externes)
│   │   ├── cloud/               Connecteur Hub Cloud facultatif
│   │   ├── api/                 Ponts vers l'interface : client (sans compte) et admin (protégé)
│   │   ├── admin/, identity/    Espace admin, mot de passe, code à 6 chiffres, journal d'audit
│   │   ├── assistant/           Demandes en français : plan, accord, exécution
│   │   ├── runtime/             Profils locaux, réglages globaux
│   │   └── app.py               Fenêtre pywebview, instance unique, zone de notification, CLI
│   ├── ui-src/                  Interface React 19 + Vite 6 + Tailwind 4 (TypeScript)
│   ├── ui-dist/                 Interface compilée (générée par npm run build)
│   ├── assets/                  Logo et icône Windows (nemesis.ico)
│   ├── packaging/               nemesis.spec, installer.iss, build.ps1, version_info.txt
│   ├── tests/                   Tests unitaires du noyau (unittest)
│   ├── requirements.txt         Dépendances d'exécution
│   └── requirements-dev.txt     Dépendances de développement/packaging
├── cloud-hub/                   Module facultatif Cloudflare Worker + D1 (voir docs/CLOUD.md)
├── agent-windows/               Ancien agent Windows (conservé intact pour compatibilité Hub)
├── frontend/                    Ancienne interface web du Hub (archive de référence)
├── examples/                    Exemples de configuration et de règles (sans secrets)
├── docs/                        Documentation (installation, dev, architecture, API, packaging, cloud, sécurité)
├── .github/workflows/           Intégration continue (tests, build, release Windows + checksums)
├── LICENSE                      AGPL-3.0
├── CONTRIBUTING.md
└── README.md
```

> `agent-windows/` n'est plus le produit principal mais reste intact pour ne pas casser une installation Hub existante. Le Desktop détecte une éventuelle base legacy et l'importe (une seule fois, sans modifier l'original). L'ancien script `robot.py` (doublon obsolète de `file_sorter.py`) est archivé dans [docs/legacy/robot.py](docs/legacy/robot.py).

---

## Documentation

| Document | Contenu |
|---|---|
| [docs/INSTALLATION.md](docs/INSTALLATION.md) | Installateur, prérequis, données, mode portable, désinstallation |
| [docs/DEVELOPPEMENT.md](docs/DEVELOPPEMENT.md) | Environnement, commandes, tests, contribution au code |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Couches, modules, base de données, flux, décisions techniques |
| [docs/ROADMAP.md](docs/ROADMAP.md) | Feuille de route officielle : 22 phases, état d'avancement, décisions en attente |
| [docs/AUDIT_PHASE0.md](docs/AUDIT_PHASE0.md) | Audit Phase 0 : inventaire réel, conformité au cahier des charges, risques, sauvegarde |
| [docs/RECETTE_MANUEL.md](docs/RECETTE_MANUEL.md) | Recette manuelle guidée : interface, fichiers, règles, permissions, installateur |
| [docs/API.md](docs/API.md) | API du pont `window.pywebview.api` exposée à l'interface |
| [docs/PACKAGING.md](docs/PACKAGING.md) | PyInstaller, Inno Setup, checksums, releases, signature |
| [docs/CLOUD.md](docs/CLOUD.md) | Hub Cloud facultatif, endpoints, configuration, sécurité |
| [docs/SECURITE.md](docs/SECURITE.md) | Permissions, confirmations, sécurité des chemins, secrets, limites |

---

## Tests et intégration continue

- Tests unitaires : `python -m unittest discover -s tests -v` (depuis `desktop/`).
- Contrôle de types et build UI : `npm run typecheck` et `npm run build` (depuis `desktop/ui-src/`).
- CI GitHub Actions : tests du noyau et build de l'interface à chaque envoi, sur toutes les branches ; exécutable et installateur pour `main` et les demandes de fusion ; publication d'une release Windows avec `SHA256SUMS.txt` à chaque tag de version.

---

## Sécurité et données personnelles

- Aucune télémétrie. Aucune requête réseau sans option activée et permission `network.access` accordée, sauf la recherche de nouvelles versions (`updates.check`, autorisée par défaut, désactivable).
- Clés API, jeton et secret HMAC stockés chiffrés (Windows DPAPI, portée utilisateur) dans `secrets.json` ; jamais dans les journaux, exports ou sauvegardes de configuration.
- Les exports de données (`export_data`) excluent les secrets.
- Ne publie jamais `cloud-hub/.dev.vars`, `agent-windows/config.json`, `desktop/secrets.json` ni tes bases locales : ils sont ignorés par `.gitignore`. En cas de fuite, **remplace les secrets** concernés.
- L'exécutable et l'installateur ne sont pas signés par défaut (certificat de signature de code optionnel, voir [docs/PACKAGING.md](docs/PACKAGING.md)).

---

## Licence

Ce projet est distribué sous licence **GNU Affero General Public License v3.0 ou ultérieure (AGPL-3.0-or-later)**. Voir [LICENSE](LICENSE). Tu es libre d'utiliser, étudier, modifier et redistribuer NEMESIS ; toute version modifiée distribuée ou mise à disposition via un réseau doit également fournir son code source sous la même licence.

Le Hub Cloud facultatif (`cloud-hub/`) et ses dépendances conservent leurs propres licences respectives.
