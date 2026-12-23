# Audit Phase 0 — État réel du dépôt face au cahier des charges

**Date :** 23 décembre 2026
**Référence :** `Cahier_des_charges_NEMESIS_Desktop_Roadmap.pdf` (version 1.0 du 23 décembre 2026)
**Objet :** inventaire du dépôt, résultats de tests, sauvegarde vérifiée, écarts par rapport au cahier des charges, risques et décisions à confirmer avant de poursuivre.
**Portée :** aucun code n'a été supprimé ni modifié fonctionnellement pendant cette phase. Seuls ce rapport, le suivi `docs/ROADMAP.md` et une sauvegarde hors dépôt ont été produits.

> Ce document applique la règle de conduite du cahier des charges : **auditer → concevoir → faire valider → développer → tester → documenter → passer à la phase suivante**. Les fonctionnalités décrites dans le cahier des charges comme cibles ne sont déclarées acquises que si le code et les tests les couvrent réellement.

---

## 1. Sauvegarde complète vérifiée

| Élément | Valeur |
|---|---|
| Archive | `C:\Users\DELL\Desktop\NEMESIS-sauvegardes\nemesis-phase0-2026-12-23.zip` |
| Taille | 12 387 312 octets |
| Contenu | 378 fichiers (code, documentation, `.git` avec les 2 commits, données et journaux locaux de l'agent) |
| Empreinte SHA-256 | `4728a61ade816ac931068d268b1d3dd93d2ba0072348b2b82f545f3dd30f4adc` |
| Fichier d'empreintes | `C:\Users\DELL\Desktop\NEMESIS-sauvegardes\SHA256SUMS.txt` |
| Vérification | Archive relue : 378 entrées, 0 écart de taille avec les fichiers sources |

**Exclusions de l'archive** (reproductibles ou non nécessaires) : `node_modules/`, `.venv/`, `dist/`, `build/`, `ui-dist/`, `.wrangler/`, `__pycache__/`, `.pytest_cache/`.

**Points d'attention :**
- L'archive contient les fichiers sensibles locaux (`cloud-hub/.dev.vars`, `agent-windows/config.json`, journaux). Elle reste **hors du dépôt Git**, sur le poste uniquement : ne pas la partager ni la joindre à un ticket.
- Pendant la sauvegarde, `agent-windows/data/nemesis_agent.db` et `agent-windows/logs/agent.log` étaient ouverts par un processus (probablement l'ancien agent en cours d'exécution) ; la copie a réussi en lecture partagée et les tailles sont conformes.

---

## 2. Inventaire du dépôt (état réel)

### 2.1 Volumétrie (source uniquement)

| Zone | Fichiers | Lignes | Rôle |
|---|---:|---:|---|
| `desktop/nemesis/` | 29 `.py` | 5 268 | Noyau Python de NEMESIS Desktop |
| `desktop/ui-src/src/` | 31 `.ts/.tsx` | 7 836 | Interface React/Vite/Tailwind |
| `desktop/tests/` | 1 | 474 | 29 tests unitaires du noyau |
| `agent-windows/` | 28 | 1 502 | Ancien agent Windows (conservé, non modifié) |
| `cloud-hub/` | 10 | 3 080 | Hub Cloud facultatif (Cloudflare Worker + D1) |
| `frontend/` | 26 | 5 164 | Ancienne interface web du Hub (archive) |
| `docs/` + `examples/` | 15 | ~1 200 | Documentation et exemples sans secrets |
| `.github/workflows/` | 2 | 150 | CI et release |

### 2.2 Noyau Desktop existant (`desktop/nemesis/`)

| Package | Fichiers | Contenu vérifié |
|---|---|---|
| `core/` | `paths`, `config`, `db`, `connectivity`, `autostart`, `backup`, `updates` | Chemins `%LOCALAPPDATA%\NEMESIS` / portable / `NEMESIS_DATA_DIR`, config, SQLite WAL v2, détection réseau locale, autostart HKCU, exports/restauration/effacement, mises à jour GitHub + SHA-256 |
| `security/` | `safety`, `permissions`, `dpapi` | Sécurité des chemins, 11 capacités à 3 états, scopes, confirmations, audit, secrets DPAPI |
| `engine/` | `sorter`, `doc_processor`, `executor`, `watcher` | Tri, noms propres, doublons SHA-256, PDF/Excel → rapports, exécuteur idempotent + undo, watchdog |
| `rules/` | `cron`, `engine` | Cron 5 champs avec fuseaux, règles (déclencheurs, conditions, actions, exécution, planification) |
| `ai/` | `providers` | `none` par défaut, Ollama local, Gemini, Groq, OpenAI-compatible ; consentement, clés DPAPI, mémoire de conversation optionnelle |
| `cloud/` | `connector` | Connecteur Hub facultatif (désactivé par défaut, HTTPS, HMAC, sync 15 s conditionnée) |
| `api/` | `service` | Façade `NemesisService` (~55 méthodes publiques) exposée à l'UI via pywebview |
| racine | `app`, `__main__`, `__init__` | Fenêtre pywebview/WebView2, instance unique, zone de notification, CLI `--check`, `--version`, `--debug`, `--autostart-start` |

### 2.3 Interface (`desktop/ui-src/`, compilée dans `desktop/ui-dist/`)

- 11 sections : Tableau de bord (7 widgets), Assistant NEMESIS, Gestion des fichiers, Automatisations, Créateur de workflows (8 modèles), Gestion des règles, Permissions, Historique et activités (5 onglets), Intelligence artificielle, Paramètres, Services et extensions.
- Onboarding 5 étapes, thèmes clair/sombre, responsive, modal de confirmations, toasts, écran d'erreur si le pont pywebview est absent.
- Le pont est `window.pywebview.api` (aucun port TCP local).

### 2.4 Artefacts déjà construits

| Artefact | Chemin | Taille | État |
|---|---|---:|---|
| Exécutable autonome | `desktop\dist\NEMESIS\NEMESIS.exe` (+ `_internal`, 712 fichiers) | 51,5 Mo | Construit, testé (`--check`, fenêtre réelle), **non signé** |
| Installateur Windows | `desktop\dist\nemesis-setup-1.0.0.exe` | 25 348 201 octets | Construit, installation/désinstallation silencieuses testées, **non signé** |
| Empreintes | `desktop\dist\SHA256SUMS.txt` | 178 octets | Vérifiées par recalcul |

### 2.5 Documentation, exemples, CI/CD

- Racine : `README.md`, `LICENSE` (AGPL-3.0), `CONTRIBUTING.md`, `SECURITY.md`, `.gitignore`, `DEPLOY_CLOUDFLARE.md`.
- `docs/` : `INSTALLATION.md`, `DEVELOPPEMENT.md`, `ARCHITECTURE.md`, `API.md`, `PACKAGING.md`, `CLOUD.md`, `SECURITE.md`, `RAPPORT_FINAL.md`, `ROADMAP.md`, ce rapport, `legacy/`.
- `examples/` : configuration type et 3 règles d'exemple, sans secret.
- Workflows : `.github/workflows/ci.yml` et `release.yml` (écrits, non encore exécutés sur GitHub).
- `robot.py` archivé dans `docs/legacy/robot.py`, retiré de la racine.

### 2.6 Dépôt Git

- Branche `main`, commits `6af5eb5` (livraison) et `ee24ccf` (rapport final).
- ~147 fichiers suivis, arbre propre (hors fichiers ajoutés par la présente phase avant commit).
- Fichiers sensibles présents localement mais **ignorés** (vérifié par `git check-ignore`) : `cloud-hub/.dev.vars`, `agent-windows/config.json`, `agent-windows/data/`, `agent-windows/logs/`, `**/secrets.json`, `**/.wrangler/`, `desktop/dist/`, `desktop/ui-dist/`, `.venv/`, `node_modules/`.
- Aucun fichier suivi ne correspond aux motifs sensibles (`.dev.vars`, `config.json`, `secrets.json`, `.db`, `.log`, builds).

---

## 3. Tests exécutés pendant l'audit

| Test | Commande | Résultat |
|---|---|---|
| Noyau Desktop | `desktop\.venv\Scripts\python.exe -m unittest discover -s tests` | **29 tests — OK** (5,6 s) |
| Ancien agent (inchangé) | `agent-windows\.venv\Scripts\python.exe -m unittest discover -s tests` | **9 tests — OK** (0,4 s) |
| Hub Cloud | `npm run typecheck` dans `cloud-hub/` | **OK** |
| Interface Desktop | `npm run typecheck` dans `desktop/ui-src/` (phase précédente, aucun changement UI depuis) | **OK** |
| Vérification Git | `git status --short`, `git check-ignore`, recherche de motifs sensibles dans l'index | **Arbre propre, aucun secret suivi** |

Rappel des tests réels déjà effectués lors du build précédent (non rejoués dans cette phase) : `build.ps1` code 0, `NEMESIS.exe --check` code 0, lancement de la fenêtre WebView2, installation silencieuse, `--check` installé, désinstallation silencieuse, cohérence des SHA-256.

---

## 4. Conformité au cahier des charges — les 22 phases

Légende : **Vérifié** = présent et testé ; **Partiel** = une partie seulement de l'exigence est couverte ; **Non commencé** = aucune implémentation réelle.

| Phase | Exigence du cahier des charges | État réel | Détail / écart |
|---|---|---|---|
| 0 | Audit, sauvegarde, inventaire des risques | **Réalisé (à valider)** | Ce rapport + sauvegarde vérifiée. Aucun code supprimé. |
| 1 | Spécifications, architecture, contrats entre modules | **Partiel** | `docs/ARCHITECTURE.md`, `API.md` existent pour le socle actuel. Manquent : contrats versionnés des **10 modules officiels**, spécification du CORE, décisions du §20 du cahier à confirmer. |
| 2 | Socle Desktop (application, navigation, config, logs, démarrage/fermeture) | **Partiel avancé** | Fenêtre pywebview, instance unique, logs rotatifs, config, 11 sections, onboarding, installateur. Manquent : page **Modules** et indicateurs d'état des modules (exigence §9 du cahier) ; choix explicite « conserver / supprimer les données » à la désinstallation (§13) — les données sont actuellement toujours conservées. |
| 3 | Stockage local et profils locaux | **Partiel** | SQLite WAL, schéma v2, préférences, tâches, historique, exports/restauration/effacement, mémoire IA. Manque : **profils locaux multiples**, politique de rétention des journaux/cache, dossier/stockage des extensions, tables des plans et des autorisations temporaires. |
| 4 | Sécurité et permissions | **Partiel avancé** | 3 états (`allowed`/`confirm`/`denied`), scopes, confirmations, journal d'audit, chemins sûrs, secrets DPAPI, `files.delete` et `programs.execute` bloqués. Manquent : **autorisations temporaires avec expiration et révocation immédiate**, mode **simulation généralisé** avant exécution, contrôle des extensions, vérification « aucun module ne contourne les refus » à étendre aux futurs modules. |
| 5 | NEMESIS CORE (compréhension, plan, sélection modules, orchestration, supervision, explication) | **Non commencé** | L'onglet « Assistant NEMESIS » actuel est une conversation IA + génération de règle, sans plan structuré, sélection de modules, contrôle préalable par étape ni superviseur. C'est le principal écart avec la cible. |
| 6 | Windows Control | **Partiel** | Gestion des fichiers : tri, renommage, déplacement, undo, doublons, nettoyage des noms, ouverture d'URL. Manquent : lancement/fermeture d'applications, gestion de fenêtres, paramètres autorisés, recherche/création de fichiers. |
| 7 | Document Manager | **Partiel** | Analyse PDF (`pypdf`) et Excel (`openpyxl`), rapports. Manquent : Word, extraction de texte/métadonnées, recherche, OCR facultatif, conversion, comparaison, résumés, extraction de tableaux. |
| 8 | Automation Engine | **Partiel avancé** | Règles, cron avec fuseaux, watchdog, conditions, 8 actions, idempotence, file locale, historique, 8 modèles UI. Manquent : **branches, boucles, séquences**, reprise/retry, annulation de workflow, workflows comme objets réutilisables distincts des règles. |
| 9 | PC Monitor | **Non commencé** | Aucune collecte CPU/RAM/stockage/processus/programmes au démarrage/températures, ni alertes ou rapports de diagnostic. |
| 10 | IA distante facultative | **Partiel avancé** | Fournisseurs distants opt-in (Gemini, Groq, OpenAI-compatible), consentement, clés DPAPI, choix du modèle, mémoire optionnelle, notices de transmission ; `none` par défaut. Manquent : fournisseur de secours, politique coûts/limites, gestion des limites de débit, filtrage fin des données. **À arbitrer :** Ollama local a été ajouté alors que le cahier indique « IA distante uniquement ». |
| 11 | Web Navigator | **Non commencé** | Seule l'ouverture d'URL `http(s)` dans le navigateur par défaut existe. Aucune recherche, lecture de page, extraction, formulaire ou téléchargement encadré. |
| 12 | Dev Assistant | **Non commencé** | Aucune inspection de projet, lecture/diagnostic de code, proposition de modifications ni tests contrôlés. |
| 13 | Memory Engine | **Partiel** | Mémoire de conversation IA facultative + effacement (`ai_clear_memory`). Manquent : interface de gestion, recherche, modification, suppression sélective, désactivation par catégorie, contexte de projet. |
| 14 | Media Manager | **Non commencé** | Aucun traitement images/audio/vidéo (métadonnées, conversion, miniatures, transcription). |
| 15 | Extension Manager | **Non commencé** | La page « Services et extensions » configure des services ; il n'existe ni manifeste, ni SDK/API d'extension, ni catalogue, ni signature, ni installation/désinstallation, ni niveaux de confiance. |
| 16 | Mise à jour et distribution | **Partiel** | Vérification GitHub Releases, comparaison de versions, téléchargement uniquement sur action, vérification SHA-256, refus sans empreinte publiée. Manquent : **manifeste signé et vérification de signature numérique** (un checksum seul ne suffit pas), canaux stable/préversion, sauvegarde intégrée avant mise à jour, rollback, anti-downgrade, vérification automatique au démarrage en arrière-plan, notes/taille/provenance dans l'UI, binaires signés. |
| 17 | UX, accessibilité, onboarding | **Partiel avancé** | Onboarding 5 étapes, thèmes clair/sombre, responsive, erreurs compréhensibles, confirmations. Manquent : audit d'accessibilité (clavier, ARIA, contrastes), aide intégrée, page Modules, notifications système. |
| 18 | Tests complets et durcissement | **Partiel** | 29 tests noyau + 9 tests agent + typechecks + smoke UI sur pont simulé + tests réels d'installation. Manquent : tests d'intégration de bout en bout, tests de performance/consommation, matrice de compatibilité Windows, tests de panne et de migration. |
| 19 | Bêta publique | **Non commencé** | Dépôt public créé (`github.com/follyfoliemmanuel-crypto/Nemesis`) et `main` poussé le 23/12/2026 ; CI verte (run `51318328727` : tests noyau, UI, packaging). Manquent : release/bêta publiée, guide utilisateur final et procédure de support. |
| 20 | Version 1.0 stable | **Non commencé au sens du cahier** | La version actuelle est numérotée `1.0.0` alors que la cible v1.0 du cahier inclut le **CORE initial** et **Windows Control** stabilisé. Le build actuel correspond plutôt au **socle local-first** (Phase 2 à 4 + briques 6/7/8/10/16/17 partielles). |
| 21 | Maintenance et évolutions | **Non commencé** | Normal à ce stade (politique de maintenance, gouvernance, versions régulières). |

### 4.1 Jalons de versions du cahier

| Version cible | Contenu attendu | État actuel |
|---|---|---|
| v1.0 | Socle Desktop, stockage local, sécurité, CORE initial, Windows Control, fonctions essentielles | Socle + stockage + sécurité présents ; **CORE et Windows Control incomplets** |
| v1.1 | Assistant et gestion de fichiers enrichis | À faire |
| v1.2 | Gestion documentaire et automatisations avancées | À faire |
| v1.3 | Surveillance et diagnostic PC | À faire |
| v1.4 | IA distante facultative et navigation web encadrée | IA distante partielle ; Web Navigator à faire |
| v1.5 | Dev Assistant | À faire |
| v1.6 | Media Manager | À faire |
| v2.0 | Écosystème d'extensions | À faire |

---

## 5. Inventaire des risques

| Risque | Constat réel | Mesure recommandée |
|---|---|---|
| Numérotation `1.0.0` en avance sur la conformité | Le binaire est étiqueté 1.0.0 sans CORE ni PC Monitor | Décider du schéma de version (ex. `0.x` / `1.0.0-alpha` jusqu'à la Phase 20) ou acter que v1.0 = socle, et mettre à jour le cahier/roadmap |
| Binaires non signés | Exécutable et installateur sans signature Authenticode | Certificat de signature ou Trusted Signing avant bêta publique (Phase 16/19) |
| Mise à jour fondée sur SHA-256 seul | `core/updates.py` vérifie une empreinte publiée dans `SHA256SUMS.txt`, pas une signature | Manifeste signé + vérification de signature, canal, rollback, anti-downgrade |
| Secrets locaux présents | `cloud-hub/.dev.vars`, `agent-windows/config.json` contiennent des secrets d'origine | **Rotation recommandée** ; backup Phase 0 à protéger (il les contient) |
| Processus agent still actif ? | Base SQLite de `agent-windows` verrouillée pendant la sauvegarde | Vérifier si l'ancien agent tourne encore ; ne pas le modifier sans nécessité |
| IA locale (Ollama) vs cahier « IA distante uniquement » | Fournisseur Ollama déjà implémenté | Arbitrer : le conserver comme module local facultatif (cohérent local-first) ou le retirer/limiter ; mettre le cahier à jour en conséquence |
| Licence | AGPL-3.0 déjà appliquée ; le cahier cite MIT/Apache-2.0/GPL-3.0 comme exemples à confirmer | Confirmer AGPL-3.0 ou changer avant toute distribution publique |
| Refonte qui casse l'existant | `agent-windows/` et `cloud-hub/` séparés, imports legacy non destructifs | Maintenir les tests de non-régression (29 + 9), ne rien supprimer sans validation |
| CORE non fiable si branché sur l'IA | Aucun CORE n'existe encore ; l'IA ne doit jamais accorder de permission | Concevoir le CORE avec plan structuré, validation locale par `PermissionManager` et sorties d'IA traitées comme données |
| Isolation des extensions | Non commencé | Choisir un niveau réaliste (processus séparé + manifeste de permissions + signature) et le documenter sans promesse d'isolation parfaite |
| Base locale non chiffrée au repos | SQLite et journaux en clair (secrets chiffrés DPAPI) | Documenté ; recommander BitLocker, chiffrement optionnel ultérieur |
| Absence de dépôt distant / CI non exécutée | Dépôt public créé et `main` poussé le 23/12/2026 ; **CI verte** (run `51318328727` : tests noyau 29/29, typecheck + build UI, packaging Windows exe + installateur + `--check`) | Conserver la CI verte à chaque commit ; publier une release sur tag `v*` après validation |
| Accessibilité non auditée | Interface responsive et thèmes testés, pas d'audit clavier/ARIA | Audit dédié en Phase 17 |

---

## 6. Liste « conserver / corriger / remplacer / supprimer »

Aucune suppression n'est proposée à ce stade.

### 6.1 Conserver (vérifié, utile au socle)
- `desktop/nemesis/core/` (paths, config, db, connectivity, autostart, backup, updates base), `security/` (safety, permissions, dpapi), `engine/` (sorter, doc_processor partiel, executor, watcher), `rules/` (cron, engine), `ai/providers.py`, `cloud/connector.py`, `api/service.py`, `app.py`.
- `desktop/ui-src/` (structure, composants, thèmes, onboarding, pages existantes), `desktop/packaging/` et `desktop/assets/`.
- `desktop/tests/test_desktop.py` (à étendre au fur et à mesure).
- `agent-windows/` (inchangé) et `cloud-hub/` (facultatif, inchangé).
- Documentation et exemples.

### 6.2 Corriger / adapter (sans casse)
- `security/permissions.py` : ajouter autorisations temporaires (expiration, révocation) et portée par module.
- `core/db.py` : nouvelles tables versionnées (plans CORE, registre modules, profils, mémoire structurée, autorisations temporaires, workflows, mesures PC, extensions, canaux/mises à jour).
- `rules/engine.py` + UI Automatisations : étapes/branches/boucles/séquences et reprise.
- `ai/providers.py` : secours, limites/coûts, filtrage des données ; trancher Ollama.
- `core/updates.py` : manifeste signé, canaux, anti-downgrade, sauvegarde préalable, rollback.
- `engine/doc_processor.py` : Word, texte, métadonnées, recherche, OCR facultatif, conversion, comparaison.
- `api/service.py` et `app.py` : exposer le CORE et les modules, état des modules, indicateurs.
- UI : ajouter la section **Modules**, transformer l'Assistant en interface CORE (plan + confirmations + compte rendu), séparer « Services » et « Extensions ».
- Packaging : signature des binaires et du manifeste.

### 6.3 Remplacer (après validation)
- L'onglet « Assistant » purement conversationnel → façade du **NEMESIS CORE** (l'IA distante restant un fournisseur de compréhension facultatif).
- La page « Services et extensions » → « Services » + futur **Extension Manager**.
- Le schéma de version `1.0.0` si la décision de versioning le prévoit.

### 6.4 Supprimer / archiver
- Rien en Phase 0. `frontend/` (ancienne interface web) est déjà hors du produit principal ; son archivage ou retrait définitif ne sera proposé qu'après validation explicite.

---

## 7. Décisions à confirmer (cahier §20)

| # | Décision | État actuel | Recommandation |
|---|---|---|---|
| 1 | Licence open source | **AGPL-3.0-or-later** déjà appliquée (fichier `LICENSE`, en-têtes docs) | Confirmer AGPL-3.0 ou choisir MIT/Apache-2.0/GPL-3.0 (le cahier cite ces trois exemples) ; un changement de licence a un impact sur les docs et l'API |
| 2 | Framework Desktop et packaging | Python 3.13 + pywebview/WebView2 + React/Vite/Tailwind ; PyInstaller + Inno Setup | Conserver (éprouvé et testé dans ce dépôt) |
| 3 | Versions de Windows supportées / config minimale | Installateur déclaré x64, Windows 10 build 17763+ | Confirmer Windows 10 1809+ et Windows 11, x64 uniquement, WebView2 Runtime requis (ou l'embarquer) |
| 4 | Fournisseurs IA du lancement et politique coûts/limites | Gemini, Groq, OpenAI-compatible, Ollama local ; `none` par défaut | Confirmer la liste ; préciser si Ollama local reste (recommandé : oui, facultatif) et définir plafonds/quotas |
| 5 | Isolation des extensions | Non commencé | Proposer : manifeste + permissions déclarées + processus séparé + signature de provenance ; documenter les limites |
| 6 | Source des mises à jour | GitHub Releases (`update_repo` configurable) | Confirmer GitHub Releases comme canal officiel + manifeste signé |
| 7 | Numérotation de version | `1.0.0` actuel | Décider : soit conserver 1.0.0 comme « socle » et réviser la roadmap, soit renuméroter (ex. `0.9.0` / `1.0.0-beta`) jusqu'aux critères v1.0 du cahier |

---

## 8. Proposition pour la Phase 1 (à valider avant exécution)

**Objectif :** produire les spécifications manquantes pour que les phases suivantes s'appuient sur des contrats stables.

**Livrables proposés :**
1. `docs/CORE_SPEC.md` : cycle obligatoire en 8 étapes, structure d'un plan (étapes, dépendances, module, action, permissions requises, risque, résultats attendus), format des propositions IA non fiables, règles de validation locale, mode dégradé sans IA, gestion des erreurs/annulation.
2. `docs/MODULES.md` : contrat commun des 10 modules officiels (identifiant, version, actions déclarées, permissions minimales, entrées/sorties, erreurs, journalisation) et tableau « module → phase → version cible ».
3. `docs/SPECIFICATIONS.md` : cas d'usage prioritaires v1.0 (dont CORE + Windows Control), modèle de données cible (ajouts SQLite), politique de rétention, profils locaux, autorisations temporaires, simulation.
4. Mise à jour de `docs/ARCHITECTURE.md` et `docs/API.md` avec la cible.

**Risques de la Phase 1 :** documentation seule, aucun impact sur l'existant — rollback trivial (suppression des nouveaux fichiers, commit Git dédié).

**Critère de validation :** relecture et accord explicite sur les décisions §7 et les contrats, avant toute refonte du code.

---

*Fin du rapport d'audit Phase 0. État suivant du suivi : voir [ROADMAP.md](ROADMAP.md).*
