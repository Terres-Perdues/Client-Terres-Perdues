# Publier une mise à jour (administrateurs)

Le lanceur consulte seulement la dernière version **officielle** (Latest). Les préversions sont ignorées jusqu’à la fin de la compilation.

1. Ouvrez [Créer une release](https://github.com/Terres-Perdues/Client-Terres-Perdues/releases/new).
2. Créez un nouveau tag `vX.Y.Z`, supérieur à la dernière version officielle (par exemple `v1.25.38`). Choisissez la branche **main** comme cible.
3. Ajoutez les fichiers modifiés depuis votre client. Déposez les fichiers situés à la racine du jeu directement, sans les renommer (par exemple `map0.mul`). Pour des sous-dossiers, créez `modifications.zip` en conservant les chemins relatifs à la racine du jeu (ex. `Data/Client/fichier.mul`, sans dossier parent `Game`).
4. Sélectionnez impérativement **Pre-release** (préversion), puis cliquez sur **Publish release**. Ne cochez pas Latest vous-même.
5. Ouvrez [Actions](https://github.com/Terres-Perdues/Client-Terres-Perdues/actions) : le workflow « Publication automatique du client » télécharge la dernière version officielle, applique vos changements, compile et vérifie les quatre assets, nettoie les fichiers entrants et promeut la préversion en Latest. La compilation peut prendre plusieurs minutes.

**Important :** GitHub est public, même pour une préversion. N’y déposez jamais de mots de passe, de profils personnels, de données privées, de fichiers serveur ni de contenus sans droits de redistribution. Les fichiers de paramètres personnels, les fichiers de version et les noms des assets générés sont réservés. Cette procédure ajoute ou remplace des fichiers ; pour supprimer un fichier, utiliser la procédure administrative séparée.

Le workflow authentifie l’auteur comme administrateur du dépôt. Les permissions générales restent en lecture seule. Le job de publication reçoit un jeton temporaire d’écriture limité à ce dépôt. Il ne se déclenche pas sur une contribution externe ni sur une pull request. Créez une seule préversion à la fois.

## Si la compilation échoue

La dernière version officielle reste disponible tant que la vérification et la promotion n'ont pas réussi. Consultez les journaux dans Actions. Pour reprendre, ouvrez le workflow puis **Run workflow**, sur la branche main, choisissez `publication` et saisissez le tag existant. Si des fichiers entrants ont été supprimés juste avant un échec, ajoutez de nouveau vos fichiers de modification d'origine à la préversion avant de réessayer. N'éditez ni le manifeste ni les ZIP générés manuellement.

Le mode `test` de Run workflow construit un client synthétique et ne touche aucune release.

## Fichiers finaux

- `01-Installer-Terres-Perdues.exe` : le seul fichier qu'un joueur télécharge manuellement.
- `client-full.zip` : nécessaire aux joueurs qui ont manqué une ou plusieurs mises à jour.
- `client-patch.zip` : fichiers modifiés depuis la version précédente.
- `manifest.json` : numéro de version et empreintes SHA-256.

Le [lien de téléchargement permanent](https://github.com/Terres-Perdues/Client-Terres-Perdues/releases/latest/download/01-Installer-Terres-Perdues.exe) reste inchangé. Les anciennes releases officielles sont conservées comme sauvegardes : ne les supprimer qu'après avoir validé une copie de secours.
