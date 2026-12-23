# Feuille de route officielle — suivi des phases

Source de référence : `Cahier_des_charges_NEMESIS_Desktop_Roadmap.pdf` (v1.0, 23 décembre 2026).

**Règle de conduite :** une phase à la fois ; aucune phase suivante n'est lancée sans validation explicite de l'utilisateur. Avant chaque modification importante : objectif, fichiers concernés, risques, moyen de retour arrière (commit Git). Toujours distinguer **existant vérifié**, **partiellement fonctionnel**, **prévu et non commencé**.

Légende : `⬜ non commencé` · `🟡 partiel` · `✅ réalisé / validé` · `⏳ en cours`

| Phase | Intitulé | État | Version cible | Livrable actuel / écart principal |
|---|---|---|---|---|
| 0 | Audit et sauvegarde | 🟡 | — | [AUDIT_PHASE0.md](AUDIT_PHASE0.md) + sauvegarde vérifiée du 23/12/2026 ; **en attente de validation** |
| 1 | Spécifications et architecture | 🟡 | v1.0 | Docs socle existantes ; manquent contrats CORE/modules et décisions §20 du cahier |
| 2 | Socle Desktop | 🟡 | v1.0 | Application, packaging, 11 sections, onboarding ; manquent page Modules, états des modules et choix explicite des données à la désinstallation |
| 3 | Stockage local et profils | 🟡 | v1.0 | SQLite WAL, backup/export/wipe ; manquent profils locaux, rétention, stockage extensions |
| 4 | Sécurité et permissions | 🟡 | v1.0 | 3 états, scopes, confirmations, audit, DPAPI ; manquent autorisations temporaires/révocation, simulation généralisée |
| 5 | NEMESIS CORE | ⬜ | v1.0 | Planificateur, sélecteur de modules, orchestrateur, superviseur, explicateur, mode sans IA |
| 6 | Windows Control | 🟡 | v1.0 | Fichiers (tri, renommage, déplacement, undo, doublons) ; manquent applications, fenêtres, paramètres |
| 7 | Document Manager | 🟡 | v1.2 | PDF + Excel partiels ; manquent Word, texte, métadonnées, recherche, OCR facultatif, conversions |
| 8 | Automation Engine | 🟡 | v1.2 | Règles, cron, watchdog, 8 actions, idempotence ; manquent branches, boucles, séquences, reprise, annulation |
| 9 | PC Monitor | ⬜ | v1.3 | CPU, RAM, stockage, processus, démarrage, alertes, rapports |
| 10 | IA distante facultative | 🟡 | v1.4 | Fournisseurs opt-in + DPAPI + consentement ; manquent secours, coûts/limites ; arbitrage Ollama local |
| 11 | Web Navigator | ⬜ | v1.4 | Recherche, lecture/extraction de pages, formulaires et téléchargements encadrés |
| 12 | Dev Assistant | ⬜ | v1.5 | Inspection de projet, lecture/diagnostic de code, propositions, tests contrôlés |
| 13 | Memory Engine | 🟡 | v1.6 | Mémoire de conversation IA + effacement ; manquent interface, recherche, édition, suppression sélective |
| 14 | Media Manager | ⬜ | v1.6 | Images, audio, vidéo selon bibliothèques/codecs disponibles |
| 15 | Extension Manager | ⬜ | v2.0 | Manifeste, SDK, catalogue, signature, permissions, activation/désinstallation |
| 16 | Mise à jour et distribution | 🟡 | v1.0 | Releases GitHub + SHA-256 ; manquent manifeste signé, signature numérique, canaux, rollback, anti-downgrade |
| 17 | UX, accessibilité, onboarding | 🟡 | v1.1 | Onboarding, thèmes, responsive ; manquent audit accessibilité, aide intégrée, page Modules |
| 18 | Tests complets et durcissement | 🟡 | continu | 29 tests noyau + 9 tests agent + smoke UI ; manquent E2E, performance, compatibilité Windows |
| 19 | Bêta publique | 🟡 | bêta | Dépôt public créé et `main` poussé (23/12/2026) ; **CI verte** (run `51318328727` : tests noyau, UI, packaging) ; manquent release/bêta publiée, guide utilisateur final et support |
| 20 | Version 1.0 stable | ⬜ | v1.0 | Critères du cahier non encore atteints (CORE, Windows Control, binaires signés) |
| 21 | Maintenance et évolutions | ⬜ | continu | Politique de maintenance, gouvernance, rythme de versions |

## Jalons de versions (cahier §16)

- **v1.0** : socle Desktop, stockage local, sécurité, CORE initial, Windows Control, fonctions essentielles.
- **v1.1** : assistant et gestion de fichiers enrichis.
- **v1.2** : gestion documentaire et automatisations avancées.
- **v1.3** : surveillance et diagnostic PC.
- **v1.4** : IA distante facultative et navigation web encadrée.
- **v1.5** : Dev Assistant.
- **v1.6** : Media Manager.
- **v2.0** : écosystème d'extensions plus complet.

## Décisions validées le 23/12/2026

1. **Licence** : AGPL-3.0-or-later conservée.
2. **Numérotation** : le socle historique reste `1.0.0` ; la phase multi-utilisateurs (NEMESIS ADMIN + NEMESIS USER) cible **1.1.0** (décision du 23/12/2026).
3. **Windows** : x64, Windows 10 1809+ et Windows 11, WebView2 requis.
4. **IA** : Gemini, Groq, OpenAI-compatible + Ollama local conservé comme option locale facultative ; `none` par défaut ; politique coûts/limites à définir en Phase 1.
5. **Extensions** : manifeste + permissions déclarées + processus séparé + signature de provenance, limites documentées.
6. **Mises à jour** : GitHub Releases + manifeste signé + canaux stable/préversion + rollback.

## Décisions validées le 23/12/2026 — phase NEMESIS 1.1.0 (ADMIN + USER)

> **Architecture corrigée le 23/12/2026** : NEMESIS USER n'a **aucun compte, aucune inscription, aucun mot de passe** ; seul le portail privé NEMESIS ADMIN est authentifié (propriétaire unique). Le « multi-utilisateurs » signifie plusieurs installations indépendantes, pas un serveur partagé avec comptes.

1. **NEMESIS USER** : démarrage direct sans authentification, aucune inscription, aucun compte, aucun mot de passe utilisateur, accès aux fonctionnalités standards, paramètres simples et personnels, fonctionnement hors ligne.
2. **NEMESIS ADMIN** : portail privé réservé au propriétaire, authentification renforcée obligatoire (scrypt + anti-force brute/verrouillage + ré-authentification, **TOTP obligatoire**, **codes de récupération** à usage unique), gestion des API, fournisseurs IA, secrets, paramètres globaux, modules, base centrale, journaux et diagnostic.
3. **NEMESIS CORE** : distinction stricte des opérations USER et ADMIN, autorisations appliquées côté Python, aucune confiance à une identité ou un rôle fourni par l'interface, fonctions administratives inaccessibles depuis USER, secrets protégés.
4. **Deux interfaces, deux bundles, deux ponts à liste blanche** dans le même processus ; démarrage sur NEMESIS USER ; raccourci « NEMESIS ADMIN » ; les 11 sections actuelles sont conservées côté ADMIN.
5. **Données** : chaque installation possède son propre environnement local ; séparation `core/` (système + administrateur) et `profiles/<id>/` (profils locaux sans connexion, `local` par défaut) ; migration non destructive avec sauvegarde automatique, marqueur idempotent et retour arrière documenté.
6. **Profils locaux optionnels** : conteneurs de données sélectionnables sans aucune connexion ; le profil `local` par défaut est protégé.
7. **Automatisations hors session** autorisées pour les profils locaux, contrôlables/désactivables par l'administrateur.
8. **Base admin** : opérations encadrées uniquement, sans SQL libre.
9. **Protection au repos** : DPAPI pour les secrets + isolation applicative, limites documentées.
10. **Accès à l'IA (correction du 23/12/2026)** : les fournisseurs IA (fournisseurs, modèles, clés API, paramètres globaux, quotas, activation) sont configurés **une seule fois par le propriétaire dans NEMESIS ADMIN** ; **NEMESIS USER a pleinement accès à l'IA** (assistant, analyses, explications, résumés, fonctions IA des modules) via une passerelle IA partagée du CORE, sans jamais saisir ni voir de clé API ou de paramètre technique. Consentement explicite et notice pour toute requête externe ; indisponibilité claire sans plantage ; l'accès à l'IA ne confère aucun droit `admin.*`.
11. **Version cible 1.1.0** ; plan en 7 lots détaillé dans `docs/AUDIT_ET_PLAN_ADMIN_USER.md`.

## Journal des validations

| Date | Phase | Décision | Remarque |
|---|---|---|---|
| 23/12/2026 | 0 | Audit et sauvegarde produits | Validation utilisateur attendue |
| 23/12/2026 | 0 | Audit et décisions validés par l'utilisateur | Recette manuelle en cours avant lancement de la Phase 1 |
| 23/12/2026 | 19 | Dépôt GitHub public `follyfoliemmanuel-crypto/Nemesis` créé, `main` poussé ; CI verte (`51318328727` : tests noyau, UI, packaging) | Correction préalable : comparaison des chemins normalisés (noms courts 8.3 Windows) dans un test |
| 23/12/2026 | 1.1 / Lot 1 | Socle CORE identité/rôles/sessions/TOTP/récupération/plafonds/audit livré | 71 tests noyau verts (29 existants + 42 nouveaux) ; bibliothèque non encore branchée à l'application (Lots 2-3) ; `__version__` 1.1.0 |
| 23/12/2026 | 1.1 / correction | Architecture corrigée validée : USER sans compte ni connexion ; ADMIN seul portail authentifié (propriétaire) ; `profiles/` sans auth à la place de `users/<uuid>` | Lot 1 recentré propriétaire uniquement ; engagement : aucun système de connexion pour les utilisateurs standards |
| 23/12/2026 | 1.1 / Lot 2 | Données séparées, profils locaux sans connexion, runtime USER/ADMIN, migration v1.0 sauvegardée et réversible | 84 tests noyau verts (29 + 33 identité + 8 plafonds + 8 runtime + 6 migration) ; USER démarre sans `core.db` ni propriétaire configuré |
| 23/12/2026 | 1.1 / correction IA | Fournisseurs IA configurés globalement par ADMIN (`core/config.json` sans clés + `core/secrets.json` DPAPI + `core/ai_metrics.json`) ; USER utilise pleinement l'IA via passerelle CORE sans clé ni paramètre technique ; consentement externe, quotas, indisponibilité claire | Plan du Lot 2 précisé (profils sans config fournisseur ni clé IA) ; passerelle et ponts ajoutés au périmètre du Lot 3 (confirmé) |
| 23/12/2026 | 1.1 / Lot 3 | Ponts pywebview séparés à liste blanche (`UserBridge` 39 méthodes / `AdminBridge` à jeton privé), backend `nemesis.admin`, passerelle IA globale `AIGateway`, `app.py` sans pont `service` | **110 tests noyau verts** (84 + 6 `test_ai_gateway` + 20 `test_bridges`) ; agent 9/9 ; `--check`/`--version` OK ; UI `typecheck` OK (`ui-src` 1.0.0 inchangée, interfaces dédiées au Lot 4) ; CI GitHub **verte** (run `51348533039` : tests noyau 110, interface, packaging exe+installateur avec `--check` sur `profiles/local`) |
