# Packaging Windows (PyInstaller + Inno Setup)

NEMESIS Desktop est distribué sous deux formes complémentaires :

1. **`desktop/dist/NEMESIS/NEMESIS.exe`** — application autonome (PyInstaller `--onedir`, dossier `_internal` inclus). Utilisable sans installation, y compris en mode portable.
2. **`desktop/dist/nemesis-setup-<version>.exe`** — installateur Windows (Inno Setup 6), installation par utilisateur, raccourcis, démarrage automatique facultatif, désinstallation propre.

Un fichier **`desktop/dist/SHA256SUMS.txt`** contient les empreintes SHA-256 des deux artefacts.

## 1. Prérequis de build

| Outil | Version | Remarque |
|---|---|---|
| Python | 3.13 x64 | venv `desktop/.venv` avec `requirements.txt` + `requirements-dev.txt` |
| Node.js / npm | 20+ | pour compiler l'interface |
| Inno Setup | 6.7+ | `winget install JRSoftware.InnoSetup` (ou Chocolatey `choco install innosetup`) — facultatif pour l'exe seul |

```powershell
cd desktop
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-dev.txt
```

## 2. Construction en une commande

Depuis la racine du dépôt :

```powershell
powershell -ExecutionPolicy Bypass -File desktop\packaging\build.ps1
```

Le script (`desktop/packaging/build.ps1`) enchaîne :

1. **Interface** : `npm run build` dans `desktop/ui-src` → `desktop/ui-dist` (installe `node_modules` si absent).
2. **Tests** : `python -m unittest discover -s tests` dans `desktop/` (échec = build stoppé).
3. **Exécutable** : `python -m PyInstaller --noconfirm --clean packaging\nemesis.spec` → `desktop/dist/NEMESIS/`.
4. **Installateur** : `ISCC.exe /DMyAppVersion=<version> packaging\installer.iss` → `desktop/dist/nemesis-setup-<version>.exe` (ignoré avec un avertissement si Inno Setup est introuvable).
5. **Empreintes** : `desktop/dist/SHA256SUMS.txt`.

Options :

| Option | Effet |
|---|---|
| `-SkipUi` | Ne recompile pas l'interface (utilise `desktop/ui-dist` existant, qui doit exister). |
| `-SkipTests` | Ignore les tests unitaires. |
| `-SkipInstaller` | Construit seulement l'exécutable (pas d'installateur). |
| `-Python <chemin>` | Interpréteur Python à utiliser (par défaut `desktop/.venv/Scripts/python.exe`, sinon `python` du PATH — utile en CI). |

La version est lue automatiquement depuis `desktop/nemesis/__init__.py` (`__version__`).

## 3. Détail des fichiers de packaging

### `desktop/nemesis_desktop.py`

Point d'entrée PyInstaller : appelle `nemesis.app.main()`.

### `desktop/packaging/nemesis.spec`

- **Datas** : `desktop/ui-dist` → `ui-dist/`, `desktop/assets/nemesis.ico` et `logo.png` → `assets/`. `app.resource_path()` les retrouve via `sys._MEIPASS`.
- **Hidden imports** : sous-modules `pystray`, plateformes pywebview (`edgechromium`, `winforms`, `win32`, `mshtml`), observateurs `watchdog` Windows, `PIL._imaging`. Le hook PyInstaller livré par pywebview embarque `Microsoft.Web.WebView2.*.dll`, `WebBrowserInterop.*.dll` et `WebView2Loader.dll` (runtime x64/x86/arm64).
- **Exclusions** : tests (`pytest`, `PyInstaller`), `tkinter`, plateformes pywebview non-Windows (gtk, qt, cocoa, cef, android).
- **Sortie** : `EXE` fenêtré (`console=False`, sans console noire) + `COLLECT` nommé `NEMESIS` (mode `--onedir`), icône `assets/nemesis.ico`, ressource de version `packaging/version_info.txt`. UPX désactivé (faux positifs antivirus et gain marginal).
- L'interface `ui-dist/index.html` est chargée en `file://` sans serveur ni port local.

### `desktop/packaging/installer.iss`

| Réglage | Valeur |
|---|---|
| AppId | `{B6D4E3B5-2C6A-4A6F-9F0B-6E8D5A2F7C31}` (ne pas changer entre versions) |
| Installation | `PrivilegesRequired=lowest` → `%LOCALAPPDATA%\Programs\NEMESIS`, pas d'admin |
| Architecture | x64 (`x64compatible`), Windows 10 build 17763+ |
| Langues | Français (défaut) + anglais |
| Licence | `LICENSE` (AGPL-3.0) affichée et à accepter |
| Tâches | `desktopicon` (coché par défaut), `autostart` (décoché ; valeur `NEMESIS` dans `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` = `"<app>\NEMESIS.exe" --autostart-start`, retirée à la désinstallation même si elle a été activée depuis l'application ; une mise à jour silencieuse n'y touche pas) |
| Raccourcis | Menu Démarrer (`NEMESIS`, `Désinstaller NEMESIS`), Bureau (optionnel) |
| Fin | Lancement de NEMESIS (décochable / ignoré en silencieux) |
| Désinstallation | Supprime l'application, les raccourcis, l'autostart ; **conserve `%LOCALAPPDATA%\NEMESIS`** (données utilisateur) |
| Sortie | `desktop/dist/nemesis-setup-<version>.exe`, icône `assets/nemesis.ico` |

> **Essai réel** : `desktop/packaging/test_installer.ps1` installe, met à jour, désinstalle et réinstalle. Il refuse de démarrer si NEMESIS est déjà présent : à lancer sur une machine jetable (GitHub Actions le fait), ou avec un installateur d'essai construit avec un autre `MyAppId` et un autre `MyAppName`.

> L'installateur n'écrit que dans le dossier de l'application et `HKCU` (désinstalleur, raccourcis, autostart facultatif). Il ne touche ni aux bases locales ni aux données de l'ancien agent.

### `desktop/packaging/version_info.txt`

Ressource `VSVersionInfo` de `NEMESIS.exe` (version fichier/produit, description, licence AGPL-3.0, `OriginalFilename = NEMESIS.exe`).

## 4. Vérifier un build localement

```powershell
# 1. L'exécutable démarre le noyau sans erreur (répertoire de données isolé)
$env:NEMESIS_DATA_DIR = "$env:TEMP\nemesis-exe-check"
$p = Start-Process -FilePath .\desktop\dist\NEMESIS\NEMESIS.exe -ArgumentList '--check' -Wait -PassThru
$p.ExitCode            # doit valoir 0
Get-Content "$env:TEMP\nemesis-exe-check\logs\nemesis.log"

# 2. Lancer l'application réelle (fenêtre WebView2)
.\desktop\dist\NEMESIS\NEMESIS.exe

# 3. Installateur en silencieux dans un dossier de test
Start-Process .\desktop\dist\nemesis-setup-1.0.0.exe -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART','/DIR="C:\Temp\NEMESIS-Test"','/TASKS=""' -Wait
& 'C:\Temp\NEMESIS-Test\NEMESIS.exe' --check
& 'C:\Temp\NEMESIS-Test\unins000.exe' /VERYSILENT /SUPPRESSMSGBOXES /NORESTART

# 4. Empreintes
Get-FileHash -Algorithm SHA256 .\desktop\dist\nemesis-setup-1.0.0.exe
Get-Content .\desktop\dist\SHA256SUMS.txt
```

Remarques :

- `NEMESIS.exe` étant fenêtré, la sortie de `--check`/`--version` peut ne pas s'afficher dans certains terminaux ; le code de sortie et `logs\nemesis.log` restent fiables. Pour capturer la sortie : `& .\NEMESIS.exe --check | Out-String`.
- Après une installation, le raccourci Bureau et les entrées du menu Démarrer se trouvent respectivement dans `%USERPROFILE%\Desktop` et `%APPDATA%\Microsoft\Windows\Start Menu\Programs\NEMESIS`.

## 5. Release et mises à jour

### Format attendu d'une release GitHub

- Tag : `v<version>` (ex. `v1.0.0`), identique à `nemesis.__version__`.
- Assets :
  - `nemesis-setup-<version>.exe`
  - `SHA256SUMS.txt` au format `shasum` (`<hash  nom-du-fichier>`, une ligne par fichier) — **obligatoire** pour que la mise à jour intégrée propose le téléchargement.
- Notes de version : texte libre repris dans l'UI (*Services et extensions → Mises à jour*).

Le workflow `.github/workflows/release.yml` construit et publie automatiquement ces assets sur push d'un tag `v*` (voir ci-dessous).

### Mise à jour intégrée (côté utilisateur)

1. L'utilisateur renseigne `update_repo` (`proprietaire/depot` ou URL GitHub) et active « Vérifier les mises à jour » dans *Services et extensions*.
2. `check_updates()` interroge `GET https://api.github.com/repos/<owner>/<repo>/releases/latest` (nécessite `network.access`).
3. `download_update(sha256)` :
   - refuse si aucune empreinte SHA-256 n'est fournie ou publiée dans `SHA256SUMS.txt` ;
   - télécharge l'asset `nemesis-setup-*.exe` dans `%LOCALAPPDATA%\NEMESIS\updates\` ;
   - vérifie l'empreinte du fichier téléchargé, supprime le fichier en cas d'échec ;
   - **n'installe jamais silencieusement** : l'utilisateur lance l'installateur quand il le souhaite.

### Intégration continue (`.github/workflows/ci.yml`)

Sur chaque `push`/`pull_request` :

- job **tests** : Python 3.13, `pip install -r desktop/requirements.txt pytest`, `python -m unittest discover -s tests -v` ;
- job **ui** : Node 20, `npm ci`, `npm run typecheck`, `npm run build` ;
- job **package** (après tests et ui) : installe Inno Setup via Chocolatey, exécute `desktop/packaging/build.ps1 -SkipUi -SkipTests` (l'UI compilée du job ui est reconstruite dans le job, ou via `npm ci` + build), lance `NEMESIS.exe --check` avec `NEMESIS_DATA_DIR` temporaire, publie `nemesis-setup-*.exe` et `SHA256SUMS.txt` en artefacts.

### Release (`.github/workflows/release.yml`)

Sur push d'un tag `v*` : vérifie que le tag correspond à `__version__`, reconstruit l'interface, l'exécutable et l'installateur, teste `--check`, puis crée une GitHub Release (`softprops/action-gh-release`) avec l'installateur, `SHA256SUMS.txt` et les notes générées.

## 6. Signature de code (optionnel, recommandé pour la distribution publique)

Un certificat de signature de code (OV/EV) réduit les avertissements SmartScreen. Étapes indicatives :

```powershell
# Signer l'exécutable et l'installateur avec signtool (Windows SDK)
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p $env:CERT_PASSWORD desktop\dist\NEMESIS\NEMESIS.exe
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /f cert.pfx /p $env:CERT_PASSWORD desktop\dist\nemesis-setup-1.0.0.exe
```

Pour signer automatiquement dans GitHub Actions, stockez le certificat en secret (`CERT_PFX_BASE64`, `CERT_PASSWORD`) et signez **avant** Inno Setup (pour que l'installateur embarque un exe signé), puis signez l'installateur. `SignTool` d'Inno Setup peut aussi être configuré dans `[Setup]` (`SignTool=...`).

Ne committez **jamais** de certificat ni de mot de passe.

## 7. Dépannage packaging

| Symptôme | Piste |
|---|---|
| `Interface compilée introuvable` | Lancer `npm run build` dans `desktop/ui-src` ou retirer `-SkipUi`. |
| Fenêtre blanche au lancement de l'exe | Vérifier que WebView2 Runtime est installé ; consulter `%LOCALAPPDATA%\NEMESIS\logs\nemesis.log`. |
| `ISCC.exe introuvable` | Installer Inno Setup 6 (`winget install JRSoftware.InnoSetup`) puis relancer `build.ps1`. |
| PyInstaller ne trouve pas `webview` | Vérifier que `pywebview` est installé dans le venv utilisé (son hook `pyinstaller40` doit être listé par `importlib.metadata.entry_points`). |
| L'antivirus bloque l'exécutable | Build non signé + UPX désactivé ; soumettre l'exécutable en faux positif ou signer le binaire. |
| L'installateur ne met pas à jour les fichiers | Fermer NEMESIS (icône de notification → Quitter) avant de lancer l'installateur. |
| `--check` n'affiche rien | Exécutable fenêtré : lire le code de sortie (`Start-Process -Wait -PassThru`) ou `logs\nemesis.log`. |
