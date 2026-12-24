# Système de Mises à jour NEMESIS - Stratégie d'implémentation

## Aperçu
Système centralisé de détection, notification et gestion des mises à jour pour NEMESIS 1.1.0+, respectant l'architecture local-first, avec options cloud facultatives.

## Architecture

### 1. API Centralisée (Cloudflare Workers)
- Endpoint GET `/api/updates/check` retourne les infos de mise à jour
- Endpoint GET `/api/updates/manifest` retourne le manifeste complet
- Pas de secrets exposés dans l'API
- Cache HTTP 24h minimum
- Rate limiting par IP

### 2. Client Desktop (Python + React)
- Vérification périodique (toutes les 24h, ou au démarrage)
- Comparaison de version locale vs distante
- Notification si nouvelle version détectée
- Téléchargement manuel avec confirmation utilisateur
- Intégrité SHA256 vérifiée

### 3. Interface Utilisateur
- Badge de notification dans la barre supérieure
- Section "Mises à jour" dans les Paramètres
- Boîte de dialogue pour détails de la mise à jour
- Boutons : "Voir les nouveautés", "Mettre à jour maintenant", "Reporter"

### 4. Interface Administrateur
- Section "Gestion des mises à jour"
- Publier nouvelle version
- Ajouter notes de version
- Définir importance (critique/optionnel)
- Historique des publications
- Désactiver temporairement

## Flux de travail

### Déploiement (Admin)
1. Admin publie nouvelle version via l'interface Admin
2. Les infos sont pushées vers Cloudflare Pages / Workers
3. Le manifeste se met à jour automatiquement
4. Les clients vérifient périodiquement

### VérificationClient (Utilisateur)
1. Au démarrage ou toutes les 24h, le client vérifie `https://nemesis.io/api/updates/check`
2. Réponse JSON : `{current: "1.1.0", latest: "1.1.1", released: "2026-12-24", severity: "security", changelog: "..."}`
3. Si `latest > current`, afficher notification non intrusive
4. Utilisateur clique "Voir les nouveautés" ou "Mettre à jour maintenant"
5. Téléchargement de l'installateur depuis une source officielle
6. Vérification SHA256 et signature
7. Installation avec préservation des profils

### Sécurité
- ✅ Aucune mise à jour silencieuse
- ✅ Consentement utilisateur requis pour l'installation
- ✅ Vérification cryptographique (SHA256) des fichiers
- ✅ Sources de téléchargement officielles uniquement
- ✅ Journalisation des opérations de mise à jour
- ✅ Protection contre versions malveillantes/falsifiées
- ✅ Aucune donnée utilisateur incluse dans les requêtes de vérification

## Composants à créer

### Côté Serveur (Cloudflare Workers + Pages)
- `vercel.json` / config Cloudflare pour servir les fichiers statiques
- `api/updates/check.js` - Endpoint de vérification
- `api/updates/manifest.js` - Endpoint de manifeste complet
- `static/updates/` - Fichiers de version statiques
- Historique des publications dans un fichier JSON ou Git

### Côté Desktop (Python)
- `nemesis/update_checker.py` - Logique de vérification
- Intégration dans `app.py` via `NemesisService`
- Gestion des notifications via la système de notifications existant
- Téléchargement avec vérification SHA256

### Côté Interface (React + TypeScript)
- `components/UpdateBadge.tsx` - Icône de badge dans la barre
- `pages/Updates.tsx` - Section paramètres mises à jour
- `components/UpdateDialog.tsx` - Boîte de dialogue détails
- Intégration dans `App.tsx` et `Navbar.tsx`

### Sécurité
- Validation SHA256 téléchargements
- Pas de mise à jour forcée
- Journalisation toutes les opérations
- Pas de secrets dans l'API publique
- Détection de versions falsifiées

## Priorités d'implémentation

### Phase 1 - Base (Lot 6)
- API de vérification basique
- Notification au démarrage
- Section paramètres mises à jour
- Interface Admin basique

### Phase 2 - Améliorations (Lot 6+/7)
- Notifications périodiques
- Snooze/différer mise à jour
- Importance (critique/optionnel)
- Historique complet
- Téléchargement progressif

### Phase 3 - Avancé
- Mises à jour incrémentielles
- Annonces ciblées par version/profil
- Intégration CI/CD automatisée
- Rollback en cas d'échec

## Contraintes et Limitations

### Néant à ne pas faire
- ❌ Mise à jour silencieuse sans consentement
- ❌ Exposition de secrets ou clés internes
- ❌ Écrasement des données utilisateur
- ❌ Mise à jour forcée
- ❌ Dépendance à un serveur central (optionnel)
- ❌ Contournement des permissions locales

### Exigences impératives
- ✅ Local-first par défaut
- ✅ Mises à jour facultatives
- ✅ Consentement utilisateur
- ✅ Vérification d'intégrité
- ✅ Journalisation
- ✅ Architecture ADMIN/USER préservée

## Plan de déploiement

### Version 1.1.0 (Lot 6)
- API de vérification de base
- Notification au démarrage
- Section paramètres mises à jour
- Interface Admin basique

### Version 1.2.0 (Lot 6+/7)
- Notifications périodiques
- Snooze/fonction reporter
- Importance (critique/optionnel)
- Historique complet

### Version 2.0.0 (Lot 7+)
- Mises à jour incrémentielles
- Rollback en cas d'échec
- Annonces ciblées
- Intégration CI/CD automatisée

---

*Stratégie documentée le 24 décembre 2026 - NEMESIS 1.1.0 development*