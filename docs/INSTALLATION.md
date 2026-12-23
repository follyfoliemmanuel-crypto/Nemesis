# Installation de NEMESIS Desktop

## 1. Prérequis

| Élément | Requis |
|---|---|
| Système | Windows 10 (build 17763 / 1809 minimum) ou Windows 11, **x64** |
| Affichage | WebView2 Runtime (Microsoft Edge WebView2) — déjà présent sur Windows 11 et la plupart des Windows 10 récents ; sinon installez le *Evergreen Bootstrapper* depuis le site officiel Microsoft |
| Espace disque | Environ 300 Mo pour l'application, plus vos données |
| Droits | **Aucun droit administrateur** (installation par utilisateur) |
| Compte en ligne / Internet | Non requis pour le mode local |

L'installateur installe une application par utilisateur dans `%LOCALAPPDATA%\Programs\NEMESIS` et ne modifie pas le système en dehors de vos raccourcis et de la clé de désinstallation.

## 2. Installer depuis l'installateur Windows

1. Récupérez `nemesis-setup-<version>.exe` (page des releases du dépôt) et, idéalement, vérifiez son empreinte SHA-256 avec le fichier `SHA256SUMS.txt` fourni.
2. Double-cliquez sur l'installateur.
3. Lisez et acceptez la licence AGPL-3.0, choisissez éventuellement :
   - **Créer un raccourci sur le Bureau** (coché par défaut) ;
   - **Démarrer NEMESIS automatiquement à l'ouverture de session** (décoché par défaut ; ajoute la valeur `NEMESIS` dans `HKCU\Software\Microsoft\Windows\CurrentVersion\Run`, sans droits administrateur, et la retire à la désinstallation).
4. À la fin, laissez **Lancer NEMESIS** coché ou ouvrez NEMESIS depuis le menu Démarrer.

> **Remarque SmartScreen** : l'exécutable n'est pas signé numériquement par défaut (certificat payant optionnel). Windows peut afficher un avertissement « Éditeur inconnu » ; vérifiez l'empreinte SHA-256 avant de poursuivre.

### Installation silencieuse (déploiement interne)

```powershell
.\nemesis-setup-1.0.0.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /TASKS="desktopicon"
```

Options utiles : `/TASKS=""` (aucune tâche), `/TASKS="autostart"` (démarrage automatique), `/DIR="D:\Apps\NEMESIS"` (dossier personnalisé), `/LOG="%TEMP%\nemesis-setup.log"`.

## 3. Premier démarrage

NEMESIS ouvre l'**assistant de configuration** (plein écran, 5 étapes courtes) :

1. **Bienvenue** — rappel du fonctionnement local-first.
2. **Dossiers** — choisissez au moins un dossier à surveiller (Téléchargements, Documents, Bureau…).
3. **Organisation** — activez ou non l'organisation automatique des nouveaux fichiers et choisissez les événements surveillés (`created`, `moved`, `modified`).
4. **IA facultative** — `Aucune IA` (par défaut), `Ollama` (100 % local), ou un fournisseur distant (Gemini, Groq, OpenAI-compatible) avec clé API et consentement explicite.
5. **Apparence & résumé** — nom de l'assistant, thème clair/sombre, démarrage automatique, résumé.

Vous pouvez cliquer sur **Passer (mode local par défaut)** à tout moment : NEMESIS démarre avec les réglages par défaut (dossier `Téléchargements`, tri manuel, aucune IA). Tous les choix restent modifiables dans **Paramètres**, **Permissions**, **IA** et **Services et extensions**. L'assistant peut être relancé depuis **Paramètres → Assistant de configuration**.

### Fermer NEMESIS

- Le bouton de fermeture de la fenêtre la masque dans la **zone de notification** (icône NEMESIS) : cliquez sur l'icône pour rouvrir, ou « Quitter » pour arrêter complètement le moteur.
- Si l'icône de notification n'est pas disponible sur votre système, la fermeture arrête l'application.
- Une seule instance de NEMESIS peut tourner à la fois (mutex Windows local).

## 4. Où sont stockées mes données ?

Par défaut : **`%LOCALAPPDATA%\NEMESIS`** (ex. `C:\Users\<vous>\AppData\Local\NEMESIS`).

```
%LOCALAPPDATA%\NEMESIS\
├── config.json          Réglages (aucun secret)
├── secrets.json         Clés API / jeton / secret HMAC chiffrés par Windows DPAPI (compte utilisateur)
├── data\nemesis.db      Base SQLite locale (mode WAL)
├── logs\                Journaux rotatifs (nemesis.log)
├── reports\             Rapports PDF/Excel générés
├── backups\             Sauvegardes de base et de configuration
├── updates\             Installateurs téléchargés et vérifiés (SHA-256)
├── exports\             Exports de données / configuration
└── webview\             Stockage du composant WebView2 (cache de la fenêtre)
```

### Surcharger l'emplacement

- Variable d'environnement `NEMESIS_DATA_DIR` : chemin absolu ou commençant par `~`. Prioritaire sur tout le reste.
- **Mode portable** : créez un fichier vide nommé `nemesis.portable` dans le dossier qui contient `NEMESIS.exe` (ou placez-y un dossier `data\nemesis.db`). Les données sont alors stockées dans ce dossier. Pratique pour une clé USB ou un test isolé.

### Sauvegarde, restauration, réinitialisation

Dans l'application :

- **Paramètres → Données et sauvegardes** : exporter les données (JSON, sans secrets), exporter la configuration, sauvegarder la base, restaurer une configuration (assainie, avec sauvegarde préalable automatique), effacer les données locales (saisie du mot `EFFACER` obligatoire, sauvegarde de sécurité créée avant).
- Les sauvegardes sont dans `backups\` et `exports\`.

## 5. Désinstallation

- **Paramètres Windows → Applications → NEMESIS → Désinstaller**, ou le raccourci « Désinstaller NEMESIS » dans le menu Démarrer.
- La désinstallation supprime l'application, les raccourcis et le démarrage automatique éventuel.
- **Vos données `%LOCALAPPDATA%\NEMESIS` sont conservées** (elles ne sont jamais supprimées par l'installateur). Pour les effacer manuellement, supprimez ce dossier après avoir fermé NEMESIS, ou utilisez « Effacer les données locales » avant de désinstaller.
- En mode portable, supprimez simplement le dossier de l'application après avoir retiré vos données.

## 6. Mise à jour

Trois possibilités :

1. **Manuelle** : téléchargez le nouvel installateur (vérifiez le SHA-256), lancez-le ; il met à jour l'installation existante sans toucher aux données. Fermez NEMESIS avant de lancer l'installateur (l'installateur propose de fermer l'application).
2. **Depuis NEMESIS** : *Services et extensions → Mises à jour*. Après activation de la vérification (dépôt GitHub `proprietaire/depot`) et autorisation réseau, NEMESIS interroge la dernière release GitHub, affiche les notes, télécharge l'installateur **uniquement si une empreinte SHA-256 publiée est présente**, la vérifie, puis vous laisse lancer l'installation (jamais d'installation silencieuse).
3. **Mode connecté** : rien d'automatique non plus ; les mises à jour restent déclenchées par vous.

Voir [docs/PACKAGING.md](docs/PACKAGING.md) pour le format des releases.

## 7. Dépannage

| Symptôme | Piste |
|---|---|
| Fenêtre blanche / non connectée | Lancez NEMESIS via l'application installée ou `python -m nemesis` (pas en ouvrant `ui-dist/index.html` dans un navigateur : le pont pywebview est requis). |
| « Interface compilée introuvable » (sources) | Exécutez `npm run build` dans `desktop/ui-src`. |
| Aucune fenêtre ne s'ouvre alors que le processus tourne | Vérifiez la zone de notification (icône NEMESIS). Consultez `%LOCALAPPDATA%\NEMESIS\logs\nemesis.log`. |
| WebView2 manquant | Installez le WebView2 Evergreen Runtime (Microsoft). |
| L'IA distante ne répond pas | Vérifiez le consentement, la clé API, et les permissions `network.access` et `ai.external` (page Permissions). |
| Rien ne se passe après une action | Consultez la cloche **Confirmations** : l'action attend peut-être votre accord. |

Commande de diagnostic sans fenêtre :

```powershell
& "$env:LOCALAPPDATA\Programs\NEMESIS\NEMESIS.exe" --check
```

(astuce : dans PowerShell, ajoutez `| Out-Null` ou exécutez depuis `cmd` avec `start /wait` si vous voulez attendre la fin ; l'application étant fenêtrée, la sortie console peut ne pas s'afficher selon le terminal — le journal `logs\nemesis.log` reste la référence.)
