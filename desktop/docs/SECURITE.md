# Sécurité NEMESIS 1.1.0

## Auteuthentification ADMIN
- **Mot de passe** : scrypt (n=2^14, r=8, p=1), 12 caractères minimum, mots de passe courants interdits
- **Politique** : validation longueur, caractères autorisés, mots de passe triviaux refusés (password, nemesis, qwerty, azerty, 123456, admin, bienvenue, motdepasse)
- **Anti-brute force** : verrouillage temporel après échecs répétés, délai 120 s re-authentification
- **TOTP obligatoire** : Google Authenticator, Aegis, Bitwarden, etc. (SHA1/SHA256, 6 chiffres, période 30s)
- **Codes de recovery** : à usage unique, un code révoque tous les autres, stockage hors ligne conseillé

## Interface ADMIN
- **Connexion** : mot de passe + code TOTP à chaque connexion
- **Réauthentification** : requise pour opérations sensibles toutes les 120 secondes
- **Déconnexion** : toutes les sessions ADMIN révoquées par changement de mot de passe
- **Changement de mot de passe** : nécessite mot de passe actuel + TOTP, toutes sessions révoquées

## Sécurité Données
- **Local-first** : aucune connexion Internet par défaut, aucun compte cloud/serveur central requis
- **Aucune requête distante** sans consentement explicite
- **DPAPI** : protège contre un autre compte Windows, pas contre processus malveillant même session
- **Recommandation** : comptes Windows distincts + BitLocker pour une sécurité maximale

## ISO/Users Isolation
- **Isolation des profils** : purement applicative sur un même compte Windows
- **Recommandation** : comptes Windows distincts + BitLocker pour isolation forte
- **Profils locaux** : sans contrôle d'accès assumés, données dans `profiles/<id>/`

## Points de Sécurité Importants
- **`files.delete`** et `programs.execute` : restants en `denied`
- **Permission ceiling** : une permission ne peut élargir un plafond global
- **Fail-closed** : si le fournisseur de plafonds est en erreur, comportement fermé par défaut
- **Aucun secret dans l'UI USER** : clés API et paramètres techniques cachés (DPAPI `ai.key.<provider>` dans `core/secrets.json`)
- **UI ADMIN** : seule interface avec accès aux opérations d'administration

## Mode d'urgence Recovery
- **Code recovery** : usage unique, consommation révoque tous les autres codes
- **Nouvel enrôlement** : après consommation, nouveau secret TOTP + nouveaux codes requis
- **Interface** : `RecoverScreen` dans NEMESIS ADMIN

## Mise à jour Sécurité
- Rotation des clés recommandée pour les clés réelles dans `cloud-hub/.dev.vars` et `agent-windows/config.json`
- Jamais afficher les secrets locaux
- Comptes Windows distincts + BitLocker recommandés