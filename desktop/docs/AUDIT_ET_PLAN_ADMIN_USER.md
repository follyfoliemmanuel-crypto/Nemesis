# Audit et Plan Admin/User - NEMESIS 1.1.0

## Contexte
Phase Lot 4 : durcissement sécurité backend et adaptation UI USER. Audit complet du code Livré en Lot 3.

## Points de Sécurité Audités
1. **Isolation des fenêtres** : `AdminBridge._bind_window` refuse second pont/fenêtre, accroche `closing` (wrapper `lock()` restituant `None`) + `closed`
2. **Invalidation sessions ADMIN** : `app.py` `on_closing` verrouille ADMIN avant `hide()`, `session_status` non tactile (`touch=False`), UI ADMIN rafraîchit au focus/`visibilitychange`
3. **Consentement/quota IA** : Vérifié conforme (check-then-request et métriques corrompues = points mineurs documentés)

## Architecture Sécurité
- **UserBridge**: 39 méthodes whitelistée (test `test_bridges.py`)
- **AdminBridge**: Pont ADMIN durci, méthodes admin exposées uniquement
- **Separation USER/ADMIN**: Autorisations côté Python, fonctions admin inaccessibles depuis USER
- **Données**: `core/` (système/admin) et `profiles/<id>/` (profils locaux), lecture paresseuse (aucun fichier `core/*` créé au démarrage USER)

## Durcissement Sécurité Lot 4
- **Mutex distincts par mode**: `Local\NEMESIS_Desktop_USER_<profil>` / `Local\NEMESIS_Desktop_ADMIN`
- `AdminBridge._bind_window` refuse second pont/fenêtre et accroche `closing` (wrapper `lock()` restituant `None`) + `closed`
- `app.py` `on_closing` verrouille ADMIN avant `hide()`
- `session_status` non tactile (`touch=False`), UI ADMIN rafraîchit au focus/`visibilitychange`
- Quota IA vérifié conforme (points mineurs documentés sans blocage)

## Interface USER
- Démarrage direct hors ligne, aucun compte, aucun mot de passe
- Pas de serveur central, pas de compte cloud
- `files.delete` et `programs.execute` restants en `denied`
- `file:open` et `program:execute` restants en `denied`

## Interface ADMIN
- Portail privé avec authentification renforcée
- Mot de passe scrypt + politique + anti-force brute/verrouillage + re-authentification 120 s
- TOTP obligatoire, codes de recovery à usage unique
- "Multi-utilisateurs" = installations indépendantes sur plusieurs ordinateurs

## Travail Effectué Lot 4
- UI USER: Onboarding, Services, Settings, AI, Assistant, Files, Workflows adaptées
- Application ADMIN créée: admin.html, 24 écrans, authentification TOTP+mots de passe
- Durcissement backend: mutex, fenêtre unique, session non tactile
- 114 tests noyau OK
- Commit `180bb62` poussé vers `origin/main`

## Travail Restant
- `vite build` à vérifier (import paths admin/)
- Recette manuelle des deux interfaces
- Documentation `docs/` à finaliser
- CI GitHub verte sur 3 jobs

## Contact
Pour validation avant Lot 5, présenter bilan et attendre confirmation.