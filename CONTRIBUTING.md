# Contribuer à NEMESIS

Merci de votre intérêt ! NEMESIS est un projet **open source local-first** sous licence AGPL-3.0-or-later. Les contributions (code, documentation, traductions, tests, rapports de bogues) sont bienvenues.

Dépôt public : [github.com/follyfoliemmanuel-crypto/Nemesis](https://github.com/follyfoliemmanuel-crypto/Nemesis). Issues et pull requests bienvenues ; pour une faille de sécurité, utilisez [SECURITY.md](SECURITY.md).

## Règles essentielles

1. **Respect du local-first** : aucune fonctionnalité ne doit contacter un service externe par défaut, ni envoyer de données sans consentement explicite et permission `network.access`.
2. **Pas de régression de sécurité** : toute action sensible passe par les permissions (`allowed`/`confirm`/`denied`) et l'exécuteur idempotent. `files.delete` et `programs.execute` restent refusés en v1.
3. **Pas de secrets dans le dépôt** : jamais de clé API, jeton, `.dev.vars`, `config.json`, `secrets.json`, base de données ou journal. Utilisez les fichiers `*.example`.
4. **Ne cassez pas l'existant** : `agent-windows/` reste intact (compatibilité Hub). Le produit principal est `desktop/`.
5. **Honnêteté** : ne prétendez pas qu'un test ou un build passe sans l'avoir exécuté.

## Mettre en place l'environnement

Voir [docs/DEVELOPPEMENT.md](docs/DEVELOPPEMENT.md). En bref :

```powershell
cd desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
cd ui-src
npm install
npm run build
```

## Avant de proposer une Pull Request

```powershell
cd desktop
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
cd ui-src
npm run typecheck
npm run build
```

- Ajoutez des tests pour toute correction de bogue ou nouvelle fonctionnalité du noyau (`desktop/tests/`).
- Tenez la documentation à jour (`README.md`, `docs/`).
- Vérifiez `git status` et `git diff` : aucun secret, aucun artefact de build (`dist/`, `ui-dist/`, `.venv/`, `node_modules/`).
- Décrivez clairement le changement, la motivation et les tests effectués dans la description de la PR.

## Style de code

- **Python** : type hints, `from __future__ import annotations`, chaînes d'interface en français, docstrings courtes en français, pas de dépendance nouvelle sans justification (privilégier la bibliothèque standard).
- **TypeScript/React** : composants fonctionnels, hooks, types stricts, pas de `any` non justifié ; utiliser les composants de `src/components/ui.tsx` et les variables CSS des thèmes.
- **Messages d'erreur** : clairs et actionnables pour l'utilisateur ; ne jamais exposer de secret ou de trace technique brute dans l'UI.
- **Commits** : préfixes lisibles (`feat:`, `fix:`, `docs:`, `test:`, `chore:`) et message à l'impératif.

## Signaler un bogue ou une faille

- Bogue fonctionnel : ouvrez une issue avec la version de NEMESIS, Windows, les étapes de reproduction et le comportement attendu/observé. Joignez uniquement des extraits de `logs\nemesis.log` **expurgés** de toute donnée personnelle ou secret.
- Faille de sécurité : voir [SECURITY.md](SECURITY.md) (divulgation privée, pas d'issue publique).

## Licence des contributions

En soumettant une contribution, vous acceptez qu'elle soit distribuée sous **AGPL-3.0-or-later**, conformément à [LICENSE](LICENSE).
