# Guide utilisateur — GED&ON Plus

## Première ouverture

L’assistant propose trois modes :

1. **Monoposte** — l’interface et le service local tournent sur ce poste. Les fichiers et métadonnées restent dans le dossier de données privé.
2. **Client seul** — l’interface se connecterait à un serveur GED&ON ; le serveur reste l’autorité. Le transport réseau n’est pas packagé dans ce build, l’écran permet de saisir l’adresse et de tester la connexion TCP.
3. **Serveur seul** — service destiné à un réseau privé. Le service PostgreSQL/TLS n’est pas packagé dans ce build.

Le test d’écriture du volume est réel : GED&ON écrit un petit fichier de contrôle, le synchronise, puis le supprime. Le chemin est ensuite visible dans **Paramètres → Stockage**.

### Si Windows protège le dossier

Certains ordinateurs protègent le Bureau, Documents ou le dossier de données standard (compte restreint, ordinateur géré, session confinée, Accès contrôlé aux dossiers). GED&ON affiche alors **« Windows protège ce dossier »** et ne contourne pas cette protection.

1. **Continuer avec le dossier recommandé** termine l’installation en un clic dans un dossier que GED&ON a déjà prouvé inscriptible. Il est affiché sous le champ.
2. **Parcourir…** choisit un autre dossier ; **Tester l’écriture** vérifie les droits réels avant de valider.
3. **Sécurité Windows** ouvre le réglage qui permet d’autoriser `gedon-plus.exe` dans « Accès contrôlé aux dossiers ». Cette autorisation reste votre décision, ou celle de votre administrateur.

Un dossier protégé n’est jamais utilisé en silence et rien n’est déplacé : le motif reste affiché. Vous pouvez changer ce chemin plus tard dans **Paramètres → Stockage**.

### Windows affiche un avertissement au lancement

Ce build de test n’est pas signé par un certificat d’éditeur. Windows peut donc afficher SmartScreen. **Paramètres → Confiance système** montre le chemin réel, la version, l’empreinte SHA-256, l’état de signature et les démarches à suivre. Vérifiez l’empreinte avant de cliquer sur « Informations complémentaires → Exécuter quand même ». GED&ON ne retire pas la marque « téléchargé » et n’installe aucun certificat. Pour une diffusion large, faites signer l’exécutable (voir `docs/CONFIANCE_SYSTEME.md`).

## Déposer une pièce

1. Cliquez sur **Déposer** ou **Nouveau dépôt**.
2. Glissez un PDF, PNG, JPG, TXT, CSV, DOCX, XLSX ou PPTX, ou utilisez le navigateur de fichiers.
3. Vérifiez le titre, le type, le client, le dossier, l’année, le mois, la confidentialité et les liens.
4. Un champ incertain peut rester vide : la fiche ira dans **À classer**. Aucun numéro de dossier n’est inventé.
5. **Publier le dépôt**. Le fichier est copié dans un dossier temporaire, contrôlé par SHA-256 puis publié. Si le contrôle échoue, aucune version n’apparaît.

## Retrouver une pièce

- `⌘K` (ou `Ctrl K`) ouvre la recherche globale. Les références exactes sont classées avant les variantes et chaque résultat indique pourquoi il remonte.
- Le champ **Rechercher dans cette vue** limite la recherche au dossier ou filtre courant.
- Les filtres Type, Statut, Tiers, Mots-clés et dates se cumulent. Les pièces remplacées et archivées sont exclues par défaut ; leur filtre explicite est réservé aux lecteurs autorisés.
- La recherche ne montre jamais un titre, un extrait, un compteur ou une suggestion d’une pièce inaccessible.

## Valider et versionner

1. Ouvrez la fiche → **Versions** → **Soumettre la version courante à validation**.
2. Un valideur peut **Approuver la version courante** ou **Demander une correction** avec un motif.
3. Une nouvelle version n’hérite jamais de l’approbation : elle doit être validée à part.
4. Une version liée à une écriture reste figée. Une correction interne ne change pas les octets déjà liés.

## Relier à une écriture

Dans **Liens**, cliquez sur **Relier à une écriture comptable**, vérifiez l’identifiant, le libellé et les montants. Le calcul HT/TVA/TTC est fait en centimes. Le lien mémorise la version exacte. Une pièce seulement référencée doit d’abord être importée.

## Partager une version

1. Ouvrez la fiche → **Partager une version**.
2. Saisissez l’adresse de la destinataire. L’expiration par défaut est de 24 h ; la date, l’heure et le fuseau sont affichés avant création.
3. Choisissez téléchargement autorisé ou consultation seule, puis **Créer le lien nominatif**.
4. Transmettez le lien et le code séparément. Le lien seul ne suffit pas.
5. **Partages** permet de vérifier ou de révoquer. La révocation coupe les accès futurs, sans retirer une copie déjà téléchargée. Une capture d’écran ne peut pas être techniquement empêchée.

Le mode **Copie temporaire** est affiché comme non configuré : aucun service externe fictif n’est utilisé.

## Ateliers

- **WordCraft** : titres, paragraphes, listes, tableaux markdown, en-tête/pied, champs de fusion, export DOCX et PDF.
- **Gridcraft** : formules `SUM`, `AVERAGE`, `MIN`, `MAX`, `COUNT`, arithmétique et références inter-feuilles, export XLSX/CSV.
- **Deckcraft** : diapositives, thèmes, notes, réorganisation, diaporama, export PPTX/PDF.
- **PDFCraft** : pages, rotation, sélection, annotation, séparation et assemblage. L’original n’est jamais altéré ; une copie dérivée est signalée.

Le bouton **Enregistrer dans la GED** crée une version. Un brouillon autosauvegardé reste distinct d’une version.

## Sauvegarde

**Paramètres → Sauvegarde** permet de choisir la destination, la fréquence et l’heure. **Sauvegarder maintenant** écrit un état et ses fichiers, avec un manifeste SHA-256. **Vérifier la dernière sauvegarde** contrôle le manifeste ; **Restaurer dans un dossier de test** relit une copie isolée sans toucher à la GED active.

Les originaux seulement référencés ne sont pas inclus dans la sauvegarde. Une sauvegarde de la racine GED n’est pas une archive de ces sources externes.

## Changer de racine

**Paramètres → Stockage** affiche le chemin réel de la bibliothèque et le dossier des données de l’application. **Tester** vérifie les droits réels ; **Parcourir…** choisit un dossier ; **Appliquer** demande une confirmation. Les fichiers gérés sont copiés vers la nouvelle racine, contrôlés par empreinte, puis la bascule est appliquée. L’ancienne racine reste conservée. Une collision bloque la bascule sans écrasement. Un dossier protégé est signalé avec le motif exact et des boutons pour utiliser le dossier recommandé ou ouvrir **Confiance système**, avant toute copie.

Si le dossier mémorisé n’est plus accessible au démarrage, un bandeau l’indique et GED&ON continue avec le dossier de l’application, sans toucher aux identifiants, liens ou droits. **Voir Stockage** permet de corriger le chemin.

### Où sont mes fichiers ?

- La **bibliothèque** contient les fichiers gérés, rangés selon l’arborescence physique configurée.
- Les **données de l’application** contiennent l’index, les droits, les liens, le journal et les sauvegardes. Les deux chemins sont affichés dans **Paramètres → Stockage**.
- Le dossier standard est `%LOCALAPPDATA%\GED&ON Plus` (Windows) ou `Application Support` (macOS). Un repli **portable** (`donnees-gedon` à côté du programme) n’est utilisé que si ce dossier est protégé. Il est signalé, jamais silencieux ; un état existant y est conservé.
- **Paramètres → Confiance système** montre l’exécutable réellement lancé, son empreinte SHA-256 et sa signature. Aucune donnée n’est envoyée pour cette vérification.

## Raccourcis

- `⌘K` / `Ctrl K` : recherche globale
- `⌘N` / `Ctrl N` : nouveau dépôt
- `Échap` : fermer la fenêtre active
- `↑` `↓` puis `Entrée` : parcourir et ouvrir un résultat

## Bon réflexe

Les données de démonstration sont fictives. Remplacez-les par vos propres dépôts après avoir configuré le stockage et la sauvegarde. Aucun fichier n’est envoyé à un service distant.
