# Politique de sécurité

## Signaler une vulnérabilité

Merci de **ne pas ouvrir d'issue publique** pour une faille de sécurité.

Signalez la vulnérabilité en privé via les [GitHub Security Advisories du dépôt](https://github.com/follyfoliemmanuel-crypto/Nemesis/security/advisories/new) (*Security* → *Report a vulnerability*), avec :

- la version de NEMESIS concernée (`Paramètres` → À propos, ou `python -m nemesis --version`) ;
- les étapes de reproduction et l'impact estimé ;
- éventuellement une preuve de concept minimale, **sans secret réel ni donnée personnelle**.

Vous pouvez vous attendre à un accusé de réception sous quelques jours. Une fois la correction publiée, la divulgation coordonnée est encouragée.

## Versions prises en charge

La dernière version stable reçoit les correctifs de sécurité.

## Rappels importants

- Les secrets (`cloud-hub/.dev.vars`, `agent-windows/config.json`, `desktop/secrets.json`, `%LOCALAPPDATA%\NEMESIS\secrets.json`) ne doivent jamais être publiés ni joints à un rapport.
- Les exécutables ne sont pas signés par défaut : vérifiez toujours l'empreinte SHA-256 publiée avant d'installer.
- Les limites de sécurité connues (DPAPI lié à la session Windows, base locale non chiffrée au repos, absence de suppression/exécution de programmes) sont détaillées dans [docs/SECURITE.md](docs/SECURITE.md).
