# Rapport final — NEMESIS Desktop v1.0.0

**Date :** 23 décembre 2026  
**Projet :** NEMESIS — assistant Windows local-first, open source (AGPL-3.0-or-later)  
**Périmètre :** refonte Desktop complète (noyau, interface, IA facultative, cloud facultatif, packaging Windows, documentation, CI/CD)  
**Version livrée :** `1.0.0`  
**Commit initial :** `6af5eb5` sur la branche `main`

---

## 1. Synthèse exécutive

L'application **NEMESIS Desktop** est livrée et fonctionnelle. Elle remplace l'ancien agent Windows et l'interface web multi-utilisateurs comme produit principal, tout en conservant `agent-windows/` et `cloud-hub/` intacts comme modules séparés.

| Indicateur | Valeur |
|---|---|
| Code Python (noyau Desktop) | 29 fichiers, ~5 270 lignes |
| Code TypeScript/React (interface) | 29 fichiers, ~7 840 lignes |
| Tests unitaires du noyau | 29 tests — **tous OK** |
| Vérification TypeScript + build UI | **OK** |
| Exécutable PyInstaller (`--onedir`) | `desktop\dist\NEMESIS\NEMESIS.exe` (712 fichiers, 51,5 Mo) |
| Installateur Windows | `desktop\dist\nemesis-setup-1.0.0.exe` (25 348 201 octets) |
| Empreintes SHA-256 | `desktop\dist\SHA256SUMS.txt` (vérifiées) |
| Documentation | 8 documents Markdown dans `docs/` + README, CONTRIBUTING, SECURITY, exemples |
| Dépôt Git | initialisé (`main`), 147 fichiers suivis, arbre propre, aucun secret suivi |

Le build complet (interface → tests → PyInstaller → Inno Setup → empreintes) s'exécute de bout en bout avec un code de sortie `0`. L'installateur a été testé en conditions réelles (installation silencieuse, lancement de l'exécutable installé, vérification `--check`, désinstallation propre).

---

## 2. Objectifs et exigences

Le cahier des charges validé portait sur :

- un logiciel Desktop Windows **local-first** avec **mode connecté facultatif** ;
- un fonctionnement complet **sans Internet, sans compte, sans serveur central** ;
- aucun transfert silencieux de données, consentement explicite avant tout service distant ;
- un moteur de **permissions locales à 3 niveaux** avec confirmations des actions sensibles ;
- un **moteur de règles local** (déclencheurs, conditions, actions, historique) ;
- une **IA modulaire** (désactivée par défaut, Ollama local, fournisseurs externes opt-in avec clés chiffrées) ;
- une interface moderne en **11 sections**, thèmes clair/sombre, onboarding ;
- un **packaging Windows** (PyInstaller + Inno Setup) avec installeur `.exe`, raccourcis, autostart facultatif, désinstallation propre, mises à jour vérifiées SHA-256 ;
- une **documentation open source** complète et une CI GitHub Actions ;
- la préservation des fonctionnalités existantes et de `agent-windows/`.

Toutes ces exigences sont couvertes. Les points non exécutables dans cet environnement (publication GitHub réelle, signature de code, déploiement Cloud) sont listés honnêtement en section 8.

---

## 3. Réalisations par domaine

### 3.1 Noyau applicatif (`desktop/nemesis/`)

| Module | Contenu livré |
|---|---|
| `core/paths.py` | `%LOCALAPPDATA%\NEMESIS` par défaut, surcharge `NEMESIS_DATA_DIR`, mode portable (`nemesis.portable` ou `data\nemesis.db`), détection de l'ancien agent. |
| `core/config.py` | Configuration par défaut (assistant, thème, dossiers surveillés, catégories, tri, IA `none`, services désactivés), validation, fusion, `public_config()`. |
| `core/db.py` | SQLite WAL, schéma v2 : tâches traitées (idempotence), file locale, déplacements/undo, journaux d'activité, règles/exécutions, permissions/événements, confirmations en attente, réglages, intégrations, messages IA. Import legacy unique sans modifier l'original. |
| `core/connectivity.py` | Détection Internet locale via WinINet (sans données utilisateur), repli TCP court, surveillance périodique en thread. |
| `core/autostart.py` | Démarrage automatique via `HKCU\...\Run` (sans droits admin), aligné avec l'installateur. |
| `core/backup.py` | Export de données JSON sans secrets, export de config, sauvegarde de base, restauration assainie avec sauvegarde préalable, effacement local sécurisé (sauvegarde + confirmation `EFFACER`). |
| `core/updates.py` | Releases GitHub, parsing des checksums, comparaison de versions, vérification SHA-256 obligatoire. |
| `security/` | Sécurité des chemins (`safety.py`), permissions/confirmations/journal (`permissions.py`), coffret DPAPI (`dpapi.py`). |
| `engine/` | Tri et doublons SHA-256, renommage, rapports PDF/Excel, exécuteur idempotent avec liste blanche et undo, surveillance watchdog + repli. |
| `rules/` | Cron 5 champs avec fuseaux (`zoneinfo`/`tzdata`), moteur de règles (CRUD, validation, conditions, exécution, planification, événements). |
| `ai/` | `AIManager` : `none`, Ollama local, Gemini, Groq, OpenAI-compatible ; consentement, clés DPAPI, notices de transmission, mémoire locale. |
| `cloud/` | `CloudConnector` facultatif : activation avec consentement, HTTPS obligatoire, heartbeat, journaux par lots, tâches signées HMAC, arrêt total si désactivé/refusé/hors ligne. |
| `api/service.py` | Façade `NemesisService` (~50 méthodes publiques) exposée par le pont pywebview, boucle locale 1 s, règles 2 s, Cloud 15 s. |
| `app.py` | Fenêtre pywebview (WebView2), instance unique, zone de notification pystray, logs rotatifs, CLI `--version`, `--check`, `--debug`, `--autostart-start`. |

### 3.2 Sécurité et permissions

- **11 capacités** : `files.read`, `files.watch`, `files.organize` (`allowed`) ; `files.move`, `files.rename` (`confirm`) ; `files.delete`, `network.access`, `ai.external`, `programs.execute` (`denied`) ; `system.settings`, `system.autostart` (`allowed`).
- `files.delete` et `programs.execute` restent **obligatoirement refusés** en v1 (non implémentés) : `set_permission` ne peut pas les élargir.
- Chaque action `confirm` crée une entrée `pending_confirmations` ; l'approbation réexécute la tâche avec la clé `original_key:confirmed` et `auto_approved=True` ; le refus n'applique aucune modification.
- Les règles `inherit` respectent les permissions globales ; les règles `auto` restent limitées aux dossiers surveillés et ne dépassent jamais un `denied`.
- Secrets chiffrés par Windows DPAPI, jamais exposés dans les réponses, journaux, exports ou sauvegardes de configuration.

### 3.3 Interface Desktop (`desktop/ui-src/`, compilée dans `desktop/ui-dist/`)

- **Stack :** React 19, Vite 6, Tailwind 4, TypeScript 5.7, icônes lucide-react.
- **11 sections** enregistrées dans un registre (`navigation/registry.tsx`) et réparties en 4 groupes :
  Tableau de bord · Assistant NEMESIS · Gestion des fichiers · Automatisations · Créateur de workflows · Gestion des règles · Permissions · Historique et activités · Intelligence artificielle · Paramètres · Services et extensions.
- **7 widgets** pour le tableau de bord (héros, statut système, statistiques, graphique d'activité, confirmations, activité récente, aperçu des règles).
- **Assistant de premier lancement** en 5 étapes : bienvenue/local-first, dossiers surveillés, organisation et événements, IA facultative (avec consentement et clé si fournisseur distant), apparence/résumé. Possibilité de « Passer ».
- **Modal de confirmations** (détails techniques, approuver/refuser, retour d'exécution), **toasts**, **thèmes clair/sombre** persistés, **responsive** (tiroir latéral mobile), écran d'erreur dédié si le pont pywebview est absent, `ErrorBoundary`.
- Pont `lib/bridge.ts` (`window.pywebview.api`, sans port TCP local), contexte global `AppContext`, rafraîchissement automatique toutes les 15 s.
- Identité visuelle NEMESIS : anthracite/bleu nuit, accents bleu/violet, logo robot intégré, maquette de référence respectée.

### 3.4 Packaging Windows

| Fichier | Rôle |
|---|---|
| `desktop/nemesis_desktop.py` | Point d'entrée PyInstaller. |
| `desktop/packaging/nemesis.spec` | Build `--onedir` : interface `ui-dist`, assets, icône, version Windows, hidden imports (pywebview/WebView2, pystray, watchdog, Pillow), exclusions. |
| `desktop/packaging/installer.iss` | Installateur Inno Setup 6 par utilisateur (pas d'admin), français/anglais, licence AGPL-3.0, raccourcis Bureau/menu Démarrer, autostart facultatif (HKCU Run), désinstallation propre préservant les données. |
| `desktop/packaging/version_info.txt` | Ressource de version de `NEMESIS.exe`. |
| `desktop/packaging/build.ps1` | Chaîne complète : npm build → tests → PyInstaller → ISCC → `SHA256SUMS.txt` ; options `-SkipUi`, `-SkipTests`, `-SkipInstaller`, `-Python`. |
| `desktop/assets/nemesis.ico` | Icône Windows générée depuis le logo (7 tailles, 256→16 px). |

**Artefacts produits :**

| Artefact | Chemin | Taille |
|---|---|---|
| Exécutable | `desktop\dist\NEMESIS\NEMESIS.exe` | 51,5 Mo pour le dossier (712 fichiers) |
| Installateur | `desktop\dist\nemesis-setup-1.0.0.exe` | 25 348 201 octets |
| Empreintes | `desktop\dist\SHA256SUMS.txt` | 178 octets |

**Empreintes SHA-256 (vérifiées par recalcul) :**

```
ed931b59ae2d2dc6f5aea426106641d0762de7e958c5eac05420a1b03767a545  nemesis-setup-1.0.0.exe
01a1377dc12b05cc82dfd6cdb227c57f3e7f854f1bf1f26a5a936073aba68075  NEMESIS/NEMESIS.exe
```

### 3.5 Documentation, exemples et CI/CD

- **Racine :** `README.md`, `LICENSE` (AGPL-3.0 complète), `CONTRIBUTING.md`, `SECURITY.md`, `.gitignore`.
- **`docs/` :** `INSTALLATION.md`, `DEVELOPPEMENT.md`, `ARCHITECTURE.md`, `API.md`, `PACKAGING.md`, `CLOUD.md`, `SECURITE.md`, `RAPPORT_FINAL.md`, plus `legacy/README.md`.
- **`examples/` :** `config.example.json`, 3 règles d'exemple (`regles/*.json`), `README.md` — aucun secret.
- **`.github/workflows/ci.yml` :** tests noyau, typecheck + build UI, packaging Windows, test `--check`, publication d'artefacts.
- **`.github/workflows/release.yml` :** sur tag `v*`, vérifie la cohérence tag/version, construit l'ensemble, teste `--check`, publie une GitHub Release avec l'installateur et `SHA256SUMS.txt`.
- **`desktop/requirements.txt`** et **`desktop/requirements-dev.txt`** : dépendances épinglées.
- Ancien `robot.py` archivé dans `docs/legacy/robot.py` et retiré de la racine.

---

## 4. Architecture et décisions techniques

- **Python 3.13 + pywebview (WebView2) + React/Vite/Tailwind** : réutilisation de l'interface React existante, aucun serveur local ni port TCP ; le pont `js_api` est hors réseau.
- **SQLite WAL local** : simplicité de sauvegarde, concurrence entre la boucle noyau et les appels de l'interface.
- **Données dans `%LOCALAPPDATA%\NEMESIS`** : isolation par utilisateur, aucun droit administrateur, surcharge par variable d'environnement ou mode portable.
- **Exécution idempotente** : toutes les actions passent par `TaskExecutor` (liste blanche, permissions, clés d'idempotence, journalisation).
- **Boucle locale** : file locale toutes les 1 s, règles cron toutes les 2 s, synchronisation Cloud toutes les 15 s uniquement si activée + permission réseau `allowed` + en ligne.
- **IA et Cloud désactivés par défaut**, avec consentement et notices explicites.
- **`agent-windows/` conservé intact** pour la compatibilité Hub ; le Desktop importe une éventuelle base legacy une seule fois sans modifier l'original.
- **Hub Cloud** : conservé comme module Cloudflare Worker + D1 facultatif ; la synchronisation multi-utilisateurs a été abandonnée au profit du Desktop local-first.

---

## 5. Vérifications et résultats de tests

| Vérification | Commande / méthode | Résultat |
|---|---|---|
| Tests unitaires du noyau | `desktop\.venv\Scripts\python.exe -m unittest discover -s tests` | **29 tests, OK** (dernière exécution après les modifications finales) |
| Diagnostic noyau depuis les sources | `python -m nemesis --check` (répertoire de données isolé) | **OK**, base et config créées, journal OK |
| TypeScript interface | `npm run typecheck` (dans `desktop/ui-src`) | **OK**, aucune erreur |
| Build interface | `npm run build` | **OK**, bundle produit dans `desktop/ui-dist` |
| Test de fumée UI (pont simulé) | Onboarding complet, navigation sur les 11 pages, création de règle (déclencheur/action/aperçu JSON/validation), modal confirmations, bascule thème | **OK**, aucune erreur console (test réalisé sur le build précédant le dernier ajustement de l'onboarding, recompilé et revalidé ensuite) |
| Build complet | `powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1` | **Code 0** : UI OK, 29 tests OK, PyInstaller OK, Inno Setup OK, checksums écrits |
| Exécutable `--check` | `NEMESIS.exe --check` avec `NEMESIS_DATA_DIR` isolé | **Code 0**, `nemesis.db` et `config.json` créés, ligne « noyau local OK » dans `nemesis.log` |
| Lancement réel de l'exécutable | `NEMESIS.exe` (build PyInstaller) | **OK** : fenêtre « NEMESIS » créée, processus WebView2 actifs, aucune erreur fatale dans le journal |
| Installation silencieuse | `nemesis-setup-1.0.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=... /TASKS="autostart"` | **Code 0** : application installée, raccourcis menu Démarrer créés, valeur HKCU Run `NEMESIS` créée avec `--autostart-start` |
| Exécutable installé | `NEMESIS.exe --check` depuis le dossier d'installation | **Code 0**, « noyau local OK » journalisé |
| Désinstallation silencieuse | `unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART` | **Code 0** : dossier applicatif supprimé, raccourcis supprimés, valeur HKCU Run supprimée |
| Cohérence des empreintes | Recalcul `Get-FileHash -Algorithm SHA256` comparé à `SHA256SUMS.txt` | **Identiques** pour l'installateur et l'exécutable |
| Vérification Git | `git status`, `git check-ignore`, recherche de motifs de secrets dans l'index | **Aucun secret suivi**, fichiers sensibles ignorés, arbre propre |
| Typecheck Cloud Hub | `npm run typecheck` dans `cloud-hub/` (phase antérieure) | **OK** |

**Ce qui n'a pas été testé :** voir section 8.

---

## 6. Sécurité et conformité aux exigences

| Exigence | État | Preuve / implémentation |
|---|---|---|
| Fonctionnement sans Internet, compte ou serveur | ✔ | Mode local par défaut, IA `none`, Cloud désactivé, détection réseau locale. |
| Aucun transfert silencieux | ✔ | Services distants opt-in + consentement ; Cloud coupé si non activé/refusé/hors ligne. |
| Consentement avant service distant | ✔ | Onboarding IA, `ai_chat`/`ai_generate_rule` (`explicit_consent`), `configure_services` (consentement), notices de divulgation. |
| Permissions à 3 niveaux + scopes | ✔ | 11 capacités, `permissions.py`, page Permissions, tests dédiés. |
| Confirmation des actions sensibles | ✔ | `pending_confirmations`, modal dédié, réexécution contrôlée. |
| `files.delete` et `programs.execute` refusés | ✔ | Non implémentés, `set_permission` les refuse, test dédié. |
| Règle ne peut élargir une permission globale | ✔ | Politique `auto` limitée aux dossiers surveillés, jamais au-delà de `denied` ; test dédié. |
| Aucune clé dans le code / journaux / exports | ✔ | DPAPI, `has_key` booléen, exports sans secrets, `.gitignore`. |
| Aucun fichier envoyé automatiquement à une IA | ✔ | Seuls les messages/histoires sont transmis, sur consentement. |
| Mise à jour vérifiée SHA-256, pas d'installation silencieuse | ✔ | `download_update` refuse sans empreinte publiée, vérifie, supprime en cas d'échec. |
| Sécurité des chemins | ✔ | Racines autorisées, refus hors périmètre, nettoyage des noms, fichiers temporaires ignorés. |
| Ne pas casser `agent-windows/` ni les données existantes | ✔ | `agent-windows/` inchangé ; import legacy unique et non destructif ; désinstallation préservant `%LOCALAPPDATA%\NEMESIS`. |
| Préserver les fonctionnalités existantes | ✔ | Tri, SHA-256, renommage, undo, PDF/Excel, rapports, file locale, idempotence, logs. |

---

## 7. État du dépôt Git

- Branche `main`, commit initial : `6af5eb5 feat: NEMESIS Desktop v1.0.0 local-first (noyau, UI 11 sections, IA facultative, packaging Windows, docs)` (le présent rapport fait l'objet d'un commit de documentation complémentaire).
- 147 fichiers suivis ; arbre de travail propre après commit.
- Chemins sensibles vérifiés comme ignorés : `cloud-hub/.dev.vars`, `agent-windows/config.json`, `secrets.json`, `desktop/.venv/`, `desktop/dist/`, `desktop/ui-dist/`, `desktop/ui-src/node_modules/`, `frontend/.wrangler/`.
- `desktop/dist/` (artefacts) et `desktop/ui-dist/` (build) ne sont pas versionnés : ils sont reproductibles par `build.ps1` / `npm run build`.

---

## 8. Limites connues et points non vérifiés

1. **Signature de code** : l'exécutable et l'installateur ne sont pas signés (certificat payant optionnel, procédure documentée dans `docs/PACKAGING.md`). SmartScreen peut afficher un avertissement.
2. **CI et release GitHub non exécutées à distance** : les workflows sont écrits et cohérents avec les commandes testées localement, mais aucun dépôt distant n'est configuré et aucune release n'a encore été publiée.
3. **Hub Cloud** : non redéployé pendant cette phase ; le déploiement Cloudflare (`DEPLOY_CLOUDFLARE.md`) et la configuration des secrets restent à faire par l'administrateur. Les tests d'intégration réels Desktop ↔ Hub n'ont pas été exécutés (seuls les tests unitaires du connecteur le sont).
4. **Fournisseurs IA distants et Ollama** : les appels réels n'ont pas été testés avec de vraies clés ni un serveur Ollama en fonctionnement (choix de sécurité : aucun secret réel manipulé, tests avec transports simulés).
5. **Zone de notification** : la création de l'icône pystray est vérifiée sans erreur au lancement, mais le comportement « fermer = masquer / Quitter » n'a pas été testé manuellement dans une session interactive complète.
6. **Secrets existants** : `cloud-hub/.dev.vars` et `agent-windows/config.json` contiennent leurs secrets d'origine (ignorés par Git). Une **rotation** est recommandée si ces fichiers ont circulé.
7. **Tests de l'ancien agent** : `agent-windows/tests/test_agent.py` n'a pas été rejoué pendant cette phase ; `agent-windows/` n'a pas été modifié.
8. **Base locale non chiffrée au repos** : comme la plupart des applications de bureau, la base SQLite et les journaux ne sont pas chiffrés (utiliser BitLocker si nécessaire) ; les secrets, eux, sont chiffrés par DPAPI.
9. **Documentation de test de fumée UI** : réalisé dans le navigateur intégré avec un pont `window.pywebview` simulé (fichier temporaire supprimé), ce qui valide le rendu et la logique front mais ne remplace pas un test manuel exhaustif dans la fenêtre WebView2 (le lancement réel de la fenêtre, lui, a été vérifié).

---

## 9. Recommandations pour la suite

1. **Créer le dépôt distant** (GitHub/GitLab), pousser `main`, vérifier que la CI passe sur `windows-latest` et publier un premier tag `v1.0.0` pour générer la release et ses checksums.
2. **Faire tourner les secrets** présents dans `cloud-hub/.dev.vars` et `agent-windows/config.json` (et tout secret ayant pu être partagé), puis mettre à jour le Hub (`wrangler secret put`) et la configuration de l'agent.
3. **Signer les binaires** si la distribution est publique (certificat OV/EV ou signature Azure Trusted Signing) et intégrer la signature au workflow de release.
4. **Tests d'intégration complémentaires** : Ollama local réel, un fournisseur IA distant avec une clé de test dédiée, synchronisation Desktop ↔ Hub Cloud sur un environnement de préproduction.
5. **Test manuel guidé dans la fenêtre** : parcourir les 11 sections avec de vrais fichiers, vérifier les dialogues natifs, l'icône de notification, le démarrage automatique Windows après redémarrage de session.
6. **Ajouter des tests UI automatisés** (Playwright ou équivalent) si souhaité, en complément du test de fumée actuel.
7. **Contribuer** : compléter la page de contact de `SECURITY.md` et l'URL du dépôt dans les documents le cas échéant (les badges et liens de release n'ont pas été renseignés faute d'URL de dépôt connue).

---

## 10. Annexes

### 10.1 Arborescence livrée (hors fichiers générés/ignorés)

```
MON ROBOT/
├── .github/workflows/          ci.yml, release.yml
├── agent-windows/              ancien agent, inchangé
├── cloud-hub/                  Hub Cloud facultatif (Cloudflare Worker + D1)
├── desktop/
│   ├── nemesis/                noyau Python (core, security, engine, rules, ai, cloud, api, app)
│   ├── nemesis_desktop.py      point d'entrée PyInstaller
│   ├── ui-src/                 interface React/TypeScript
│   ├── assets/                 logo.png, nemesis.ico, nemesis.png
│   ├── packaging/              nemesis.spec, installer.iss, build.ps1, version_info.txt
│   ├── tests/test_desktop.py   29 tests unitaires
│   ├── requirements.txt, requirements-dev.txt
│   ├── ui-dist/                (généré) interface compilée
│   └── dist/                   (généré) NEMESIS/, nemesis-setup-1.0.0.exe, SHA256SUMS.txt
├── docs/                       INSTALLATION, DEVELOPPEMENT, ARCHITECTURE, API, PACKAGING,
│                               CLOUD, SECURITE, RAPPORT_FINAL, legacy/
├── examples/                   config.example.json, regles/*.json, README.md
├── frontend/                   ancienne interface web du Hub (archive)
├── README.md, LICENSE, CONTRIBUTING.md, SECURITY.md, DEPLOY_CLOUDFLARE.md, .gitignore
```

### 10.2 Commandes utiles

```powershell
# Lancer depuis les sources
cd desktop
.\.venv\Scripts\python.exe -m nemesis

# Tests
.\.venv\Scripts\python.exe -m unittest discover -s tests -v

# Interface (dev)
cd ui-src
npm run dev        # puis NEMESIS_UI_DEV_URL=http://localhost:5173 et python -m nemesis

# Reconstruire l'installateur
powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1

# Vérifier l'exécutable
$env:NEMESIS_DATA_DIR = "$env:TEMP\nemesis-check"
Start-Process .\desktop\dist\NEMESIS\NEMESIS.exe -ArgumentList '--check' -Wait -PassThru
Get-Content "$env:TEMP\nemesis-check\logs\nemesis.log"

# Installer silencieusement (déploiement)
.\desktop\dist\nemesis-setup-1.0.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
```

### 10.3 Références

- `README.md` — vue d'ensemble et démarrage rapide
- `docs/ARCHITECTURE.md` — détail technique et flux
- `docs/API.md` — API du pont Desktop
- `docs/PACKAGING.md` — packaging, releases, signature
- `docs/CLOUD.md` — Hub Cloud facultatif
- `docs/SECURITE.md` — permissions, secrets, limites

---

*Rapport rédigé à l'issue de la livraison v1.0.0. Toutes les valeurs de tests et d'empreintes proviennent d'exécutions réelles effectuées le 23 décembre 2026 sur la machine de build.*
