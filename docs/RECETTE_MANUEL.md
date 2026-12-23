# Recette manuelle — à faire avant de lancer la Phase 1

**But :** vérifier par vous-même le socle NEMESIS Desktop livré (interface, règles, permissions, IA coupée, mode local, installateur) avant que nous poursuivions la feuille de route.

**Durée estimée :** 20 à 30 minutes.
**Sécurité :** ne testez que sur un dossier de test dédié. NEMESIS ne supprime jamais de fichiers utilisateur (la suppression de fichiers est désactivée en v1) et n'efface ses données que si vous le demandez explicitement.

---

## 0. Préparer un dossier de test

Ouvrez PowerShell et collez :

```powershell
$d = "$env:USERPROFILE\Desktop\NEMESIS-recette"
New-Item -ItemType Directory -Force "$d\A_Trier", "$d\Classé" | Out-Null
"Compte rendu de réunion`n`nLigne deux." | Set-Content "$d\A_Trier\Reunion équipe.txt"
"Liste de courses`n- pain`n- lait"        | Set-Content "$d\A_Trier\Courses 2026.txt"
"notes perso"                              | Set-Content "$d\A_Trier\notes (brouillon).txt"
"même contenu"                             | Set-Content "$d\A_Trier\doublon1.txt"
"même contenu"                             | Set-Content "$d\A_Trier\doublon2.txt"
# Copiez éventuellement 1 PDF et 1 image sans valeur dans $d\A_Trier pour tester l'analyse.
New-Item -ItemType Directory -Force $d | Out-Null
```

> Astuce : pour un vrai test PDF/Excel, copiez un fichier `.pdf` et un `.xlsx` **sans données sensibles** dans `$d\A_Trier`.

---

## 1. Lancer l'application (exécutable non installé)

Double-cliquez sur :

`C:\Users\DELL\Desktop\MON ROBOT\desktop\dist\NEMESIS\NEMESIS.exe`

- Windows peut afficher un avertissement SmartScreen : l'exécutable n'est pas signé (normal à ce stade ; cliquez sur *Informations complémentaires → Exécuter quand même*).
- Alternative depuis les sources : `cd desktop` puis `.\.venv\Scripts\python.exe -m nemesis`.

### À vérifier sur l'onboarding (premier lancement)
- [ ] L'assistant démarre (5 étapes) et l'option **Passer** existe.
- [ ] Étape dossiers : ajoutez `NEMESIS-recette\A_Trier` comme dossier surveillé.
- [ ] Étape IA : le fournisseur par défaut est **Aucun** (`none`), aucune clé demandée.
- [ ] Étape apparence : essayez le thème clair puis le sombre.
- [ ] Le récapitulatif permet de terminer ; l'application s'ouvre sur le tableau de bord.

---

## 2. Parcours de l'interface (11 sections)

- [ ] **Tableau de bord** : les 7 widgets s'affichent, statut en **mode local**, état réseau visible.
- [ ] **Barre latérale** : les 11 sections sont accessibles sans erreur :
  Tableau de bord · Assistant NEMESIS · Gestion des fichiers · Automatisations · Créateur de workflows · Gestion des règles · Permissions · Historique et activités · Intelligence artificielle · Paramètres · Services et extensions.
- [ ] Le bouton de thème clair/sombre fonctionne et le choix persiste après relance.
- [ ] **Assistant NEMESIS** : sans fournisseur IA configuré, l'envoi d'un message affiche un message clair (pas de plantage, aucune requête réseau).
- [ ] **Services et extensions** : mode connecté **désactivé**, vérification des mises à jour **désactivée**.

---

## 3. Gestion des fichiers (dossier de test uniquement)

- [ ] **Gestion des fichiers** → analyser `A_Trier`.
- [ ] Lancer un tri en **simulation** (dry-run) : aucun fichier ne doit bouger.
- [ ] Lancer le tri réel : les `.txt` sont classés dans la catégorie attendue ; les doublons (`doublon1`/`doublon2`) sont détectés/isolés.
- [ ] **Annuler le dernier lot** (undo) : les fichiers reviennent à leur place. Vérifiez dans l'Explorateur.
- [ ] Si une action demande confirmation, la **modale de confirmation** s'affiche ; testez **Refuser** (aucune modification) puis **Approuver**.
- [ ] Testez une analyse PDF/Excel si vous avez déposé un fichier : un rapport est créé dans `%LOCALAPPDATA%\NEMESIS\reports\`.

---

## 4. Règles, automatisations, workflows

- [ ] **Gestion des règles** → **Nouvelle règle** : créez une règle `manual` avec l'action `notify` (message libre), enregistrez, exécutez-la ; l'exécution apparaît dans l'historique.
- [ ] Dans **Permissions**, vérifiez que `files.delete` et `programs.execute` restent **Interdit** et ne peuvent pas être activés.
- [ ] Passez `files.move` en `confirm` si besoin, déclenchez un déplacement manuel et vérifiez la demande de confirmation.
- [ ] **Créateur de workflows** : les 8 modèles s'affichent ; ouvrez-en un sans l'activer.
- [ ] **Automatisations** : la surveillance du dossier et la file locale s'affichent ; désactivez la règle créée à la fin.
- [ ] **Historique et activités** : les onglets se remplissent (journal, exécutions, lots, confirmations).

---

## 5. Paramètres, sauvegardes, mode local

- [ ] **Paramètres** : modifiez le nom de l'assistant, changez un réglage de tri, activez/désactivez « Simulation par défaut ».
- [ ] **Exporter les données**, **Exporter la configuration**, **Sauvegarder la base** : les fichiers arrivent dans `%LOCALAPPDATA%\NEMESIS\exports\` ou `backups\`.
- [ ] Ouvrez l'export JSON : **aucune clé, aucun jeton** ne doit s'y trouver (`secrets.json` n'est jamais exporté).
- [ ] **Coupez votre Wi-Fi / débranchez le câble réseau** : l'application reste pleinement utilisable (tri, règles, historique) et l'état hors ligne s'affiche.
- [ ] Fermez puis relancez l'application : les données, règles et réglages sont conservés.
- [ ] Le journal `%LOCALAPPDATA%\NEMESIS\logs\nemesis.log` ne contient pas d'erreur fatale.

> Pour refaire l'onboarding plus tard : **Paramètres → Assistant de configuration → Recommencer** (ou supprimez `%LOCALAPPDATA%\NEMESIS` uniquement si vous acceptez de perdre les données de test).

---

## 6. Tester l'installateur Windows

Lancez `C:\Users\DELL\Desktop\MON ROBOT\desktop\dist\nemesis-setup-1.0.0.exe`.

- [ ] L'assistant d'installation s'affiche en français, la licence **AGPL-3.0** est présentée, aucune demande de droits administrateur.
- [ ] L'installation se termine ; vérifiez :
  - raccourci sur le Bureau (option) et dans le menu Démarrer ;
  - application installée dans `%LOCALAPPDATA%\Programs\NEMESIS` (ou le dossier choisi) ;
  - entrée « NEMESIS » et « Désinstaller NEMESIS » dans Paramètres → Applications.
- [ ] Lancez l'application installée : elle démarre sur la même base locale (`%LOCALAPPDATA%\NEMESIS`).
- [ ] Si vous avez coché le **démarrage automatique** : l'entrée `NEMESIS` existe dans `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` avec l'argument `--autostart-start`.
- [ ] **Désinstallation** : Paramètres → Applications → NEMESIS → Désinstaller. Vérifiez que le dossier d'installation, les raccourcis et l'entrée de démarrage automatique sont supprimés.
- [ ] Après désinstallation, `%LOCALAPPDATA%\NEMESIS` est **conservé** (choix actuel). *Point connu : le cahier des charges demande un choix explicite « conserver / supprimer les données » à la désinstallation ; ce n'est pas encore implémenté, ce sera ajouté à la feuille de route.*

---

## 7. Ce qu'il faut me signaler

Après votre test, dites-moi simplement, pour chaque point :
- ce qui fonctionne ;
- ce qui ne fonctionne pas ou vous paraît incohérent (message d'erreur exact, capture d'écran ou copie des dernières lignes de `%LOCALAPPDATA%\NEMESIS\logs\nemesis.log`) ;
- ce qui vous semble peu clair dans l'interface.

**Ne collez jamais de clé API, de jeton ou de secret dans le chat.** Ensuite, je corrige ce qui doit l'être, puis nous lançons la **Phase 1 (spécifications)**.
