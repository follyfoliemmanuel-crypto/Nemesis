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
| 19 | Bêta publique | ⬜ | bêta | Dépôt distant, release publiée, guides utilisateur/support |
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

## Décisions en attente (bloquantes pour la Phase 1)

1. Licence : confirmer AGPL-3.0 ou choisir MIT / Apache-2.0 / GPL-3.0.
2. Numérotation : conserver `1.0.0` comme « socle » ou renuméroter en attendant les critères v1.0 du cahier.
3. Windows supportés et configuration minimale (x64, Windows 10 1809+ / 11, WebView2).
4. Fournisseurs IA du lancement ; Ollama local conservé ou non ; politique coûts/limites.
5. Niveau d'isolation des extensions.
6. Canal officiel des mises à jour (GitHub Releases + manifeste signé).

## Journal des validations

| Date | Phase | Décision | Remarque |
|---|---|---|---|
| 23/12/2026 | 0 | Audit et sauvegarde produits | Validation utilisateur attendue |
