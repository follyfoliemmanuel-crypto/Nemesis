# NEMESIS : rapport d'analyse et approches de refonte

27 décembre 2026, version 1.1.0, commit `a3fef5e`. Aucun code de l'application n'a été modifié.

## 1. L'essentiel

- **Le moteur Python est solide** : 114 tests sur 114 passent (71 s), et la séparation client / admin que tu décris y est déjà codée.
- **L'interface 1.1.0 est cassée**, et l'installateur `nemesis-setup-1.1.0.exe` a été construit avec elle. Il ne faut pas le distribuer.
- **NEMESIS ne contrôle pas encore le PC.** Il range, renomme et analyse des fichiers. Il n'envoie pas de messages, n'accède pas à Gmail et n'ouvre pas d'applications.

Ordre conseillé : réparer, refaire l'interface, puis ajouter Gmail et le contrôle du PC.

## 2. Structure du projet

| Dossier | Rôle | État |
|---|---|---|
| `desktop/nemesis/` | Moteur Python : fichiers, règles, permissions, IA, admin | Fonctionne, testé |
| `desktop/ui-src/` | Interface React, deux pages : `index.html` (client) et `admin.html` | Cassée en partie |
| `desktop/packaging/` | Création de l'exe et de l'installateur | Fonctionne |
| `cloud-hub/` | API Cloudflare Workers + base D1 | Code présent, non testé ici |
| `frontend/` | Ancienne interface web, avec connexion par e-mail | En ligne sur Cloudflare Pages, doublon |
| `agent-windows/` | Ancien agent, remplacé par `desktop/` | À archiver |

Il y a donc **trois interfaces** (client, admin, ancienne page web). L'ancienne demande une connexion, ce qui contredit ton objectif.

## 3. Fonctionnalités

| Ce que tu veux | Aujourd'hui |
|---|---|
| Classer les fichiers | Oui : tri, renommage, doublons, aperçu, annulation |
| Automatiser | Oui : surveillance de dossiers, planification, règles |
| Analyser des documents | En partie : PDF et Excel |
| Utilisation sans connexion | Oui, côté moteur |
| Admin protégé | Moteur prêt (mot de passe + code à 6 chiffres), page cassée |
| L'utilisateur choisit ses règles et dossiers | Oui, dans les pages Permissions et Paramètres |
| En ligne et hors ligne | Oui : tout est local, IA locale possible avec Ollama, IA en ligne en option |
| L'IA exécute des actions | Non : elle répond et rédige des brouillons de règles, sans agir |
| Gmail, messages | Non |
| Ouvrir et contrôler des applications | Non : `programs.execute` est verrouillé dans le code |
| Suppression de fichiers | Non : `files.delete` est verrouillé dans le code |

## 4. Problèmes trouvés

L'interface compilée a été lancée avec le vrai moteur, sur une base temporaire.

### Bloquants

1. **La page admin est vide.** Erreur au démarrage : `useAdmin doit être utilisé dans AdminContext.Provider`. Ni ce contexte ni le routeur ne sont fournis (`main-admin.tsx`, `AdminApp.tsx`).
2. **13 écrans admin ne sont reliés à rien** (IA, permissions, secrets, journal, etc.). Six appellent en plus des méthodes inexistantes : `db_status`, `list_logs`, `list_permissions`, `list_services`, `list_settings`, `updates_check`.
3. **Un nouvel utilisateur reste bloqué à l'accueil.** `Onboarding.tsx` est passé de 653 à 15 lignes dans le commit `a3fef5e`, et son bouton ne fait rien. La version complète est récupérable dans Git (`180bb62`).
4. **3 pages client sur 13 plantent** : Intelligence artificielle, Mises à jour, Mises à jour (Admin). Elles utilisent un routeur absent.
5. **L'installateur ne crée aucun raccourci admin.** Il faut taper `NEMESIS.exe --admin`.

### Importants

6. **Un appel réseau part sans permission.** `UpdateBadge.tsx` contacte `nemesis-api.ne.mes` à chaque démarrage, même quand l'accès réseau est refusé. Ce domaine ne répond pas. S'il ne t'appartient pas, quelqu'un pourrait le contrôler et annoncer de fausses mises à jour. Même remarque pour `nemesis.io`.
7. **Deux systèmes de mise à jour se superposent.** `core/updates.py` (GitHub + vérification SHA-256) est le bon ; `update_checker.py` n'est utilisé nulle part.
8. **Une page « Mises à jour (Admin) » est visible côté client.**
9. **Aucune release sur GitHub.** Personne ne peut donc encore télécharger NEMESIS, et la mise à jour automatique n'a rien à trouver.
10. **La CI est verte malgré la page vide**, car aucun test n'ouvre l'interface.
11. **La limite fixée par l'admin n'est pas montrée au client** : il voit « Autorisé » alors que l'admin impose « Confirmer ».

### Mineurs

12. Fichiers de débogage à retirer : `ui-src/1.txt`, `errors*.txt`, `log.txt`, `tsc_output.txt`, etc. `test_count.txt` pèse 22 Mo et n'est pas suivi par Git.
13. Le logo pèse 1,9 Mo, à compresser.
14. L'exe n'est pas signé : Windows SmartScreen affichera probablement un avertissement.

## 5. Client et admin : organisation proposée

**Client, sans connexion.** Il s'ouvre directement. L'utilisateur choisit ses dossiers, ses règles et son niveau d'autorisation. Il ne voit aucune clé API.

**Admin, avec connexion.** Fenêtre et raccourci séparés, mot de passe + code à 6 chiffres, verrouillage automatique. Il contient les clés API, les fournisseurs d'IA, les connexions, les limites, le journal et les mises à jour.

**Qui décide des permissions ?** Les deux, avec une règle simple déjà codée : l'admin fixe la limite, l'utilisateur choisit à l'intérieur, et le plus strict gagne.

### Un point à trancher avant l'open source

Chaque personne qui installe NEMESIS devient **l'admin de son propre PC**. Ta page admin ne contrôlera pas les autres installations. Pour l'IA en ligne :

- **Chacun met sa propre clé** : simple, gratuit pour toi, conforme au code actuel. **Recommandé.**
- **Tu fournis l'IA** par ton hub Cloudflare : plus simple pour les gens, mais tu paies leur usage et il faut limiter les abus.

Ne mets jamais ta clé API dans l'installateur : elle pourrait être extraite.

## 6. Trois approches visuelles

Maquette cliquable : [refonte-approches.html](maquettes/refonte-approches.html)

| | A. La demande au centre | B. Poste de pilotage | C. Compagnon |
|---|---|---|---|
| Client | Une barre « Que veux-tu que je fasse ? », le plan, puis l'accord | Tableau de bord actuel, allégé | Petit panneau près de l'horloge |
| Admin | Espace technique ambre, tableaux clairs | Santé et statistiques | Une page de réglages repliables |
| Point fort | Correspond à un robot qui agit | Peu de changement | Toujours disponible |
| Limite | L'assistant doit apprendre à agir | Reste chargé | Trop étroit pour gérer des règles |

**Recommandation : A**, puis le panneau C en complément plus tard. Le client passe de 13 rubriques à 5 : Accueil, Fichiers, Automatisations, Autorisations, Historique, avec les réglages derrière une icône.

## 7. Contrôle total du PC, sans danger

Donner un accès total à une IA comporte un vrai risque : un e-mail ou un PDF piégé peut contenir des instructions qu'elle suivrait. Le contrôle doit donc passer par le moteur de permissions existant :

- **Trois profils** : Prudent (demande tout), Équilibré (demande pour ce qui modifie), Autonome (agit seul dans les dossiers choisis).
- **Toujours demander** avant un envoi de message ou une suppression ; la suppression passe par la corbeille.
- **Dossiers interdits** par défaut : Windows, Program Files, mots de passe des navigateurs.
- **Bouton d'arrêt d'urgence** et historique avec annulation.
- **Pas de droits administrateur Windows** par défaut.

Pour Gmail, il faut passer par la connexion officielle Google (OAuth). Pour tes essais, le mode test suffit ; pour le public, Google exige une vérification, plus lourde si l'application lit les e-mails.

## 8. Plan

| Étape | Contenu | Terminé quand |
|---|---|---|
| 1. Réparer | Problèmes 1 à 8, plus un test qui ouvre chaque page | Aucune page ne plante, premier démarrage réussi |
| 2. Refonte | Approche choisie, client puis admin, limites visibles | Les deux pages sont utilisables de bout en bout |
| 3. Assistant qui agit | Demande, plan, accord, exécution, pour les fichiers | « Range mes téléchargements » fonctionne, aussi hors ligne |
| 4. Contrôle du PC | Ouvrir des applications, corbeille, profils, arrêt d'urgence | Testé sur ton PC |
| 5. Gmail | Lire, classer, préparer, envoyer après accord | Testé avec ton compte |
| 6. Publication | Nettoyage, première release GitHub, guide | Un autre PC peut l'installer |

## 9. Non vérifié

- L'installateur n'a pas été lancé ; seule l'interface compilée depuis le même code l'a été, dans un navigateur.
- Le hub Cloudflare n'a pas été testé ; seule la page web répond (HTTP 200).
- Aucun fournisseur d'IA n'a été appelé.
