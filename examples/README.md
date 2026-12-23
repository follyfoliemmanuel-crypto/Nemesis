# Exemples (sans secrets)

Ce dossier contient des exemples **fictifs** et **sans aucun secret** :

- `config.example.json` : configuration publique type de NEMESIS Desktop (les chemins utilisent `Utilisateur` comme exemple à remplacer).
- `regles/*.json` : brouillons de règles importables dans l'éditeur de règles (les règles sont créées **désactivées**, à vous de les relire et de les activer).
- `secrets.example.json` : simple illustration de la **structure** attendue ; en réalité `secrets.json` est chiffré par Windows DPAPI et n'est jamais édité à la main. Ne recopiez jamais ce fichier dans `%LOCALAPPDATA%\NEMESIS`.

## Utiliser un exemple de règle

1. Ouvrez NEMESIS → **Gestion des règles** → **Nouvelle règle**.
2. Recopiez les champs du JSON dans le formulaire (ou utilisez l'aperçu JSON de l'éditeur).
3. Adaptez `scope.folders` à vos dossiers réels (ils doivent être surveillés ou autorisés dans **Permissions**).
4. Enregistrez, testez la règle, puis activez-la en connaissance de cause.

## Rappels de sécurité

- Aucune clé API, aucun jeton, aucun secret HMAC ne doit être placé dans ces exemples ni committé.
- Les vrais secrets sont saisis uniquement dans l'interface et stockés chiffrés (DPAPI) dans `%LOCALAPPDATA%\NEMESIS\secrets.json`.
- Les fichiers `.env`, `.dev.vars`, `config.json` et `secrets.json` réels sont ignorés par `.gitignore`.
