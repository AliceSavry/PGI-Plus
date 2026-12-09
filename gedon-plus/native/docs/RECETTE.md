# Recette locale — état du build

## Automatique

Commande :

```text
cargo test
```

Résultat du 9 décembre 2026 :

```text
18 passed; 0 failed
```

Cas couverts :

- un profil non-RH ne voit ni la pièce RH, ni ses mots-clés, ni son résultat de recherche ;
- la recherche `AX-104` classe le contrat exact avant le bon de livraison `AX-1040` ;
- la combinaison `CL-042 Contrat` retrouve le contrat attendu ;
- les pièces remplacées disparaissent des résultats ordinaires et réapparaissent avec le filtre explicite ;
- les compteurs de mots-clés n’exposent pas le vocabulaire RH ;
- les dates civiles restent au format `AAAA-MM-JJ` en données et `jj/mm/aaaa` à l’écran ;
- SHA-256 vérifié sur vecteurs de référence ;
- les segments de chemin sont nettoyés et les noms réservés évités ;
- un import refuse le second écrasement ;
- les formules et références inter-feuilles sont calculées localement ;
- les erreurs de calcul sont explicites ;
- les exports DOCX et PDF sont de vrais fichiers ;
- le contrôle d’écriture crée puis supprime réellement son fichier de test ;
- un fichier ordinaire ne peut pas être pris pour un dossier de stockage ;
- l’exécutable réellement lancé fournit un SHA-256 et un état de signature cohérent ;
- les principes de confiance affichés ne promettent ni élévation ni contournement.

## Contrôles manuels réalisables dans l’application

### Stockage et dossier protégé

1. Premier lancement : le champ propose le dossier recommandé. **Tester l’écriture** affiche « Droits vérifiés » et aucun fichier de contrôle ne reste dans le dossier.
2. Saisir un chemin protégé (par exemple un dossier du Bureau sur un compte restreint), puis **Tester l’écriture** : le message « Windows protège ce dossier » donne le motif, rappelle que GED&ON ne contourne pas la protection et propose **Continuer avec le dossier recommandé** et **Sécurité Windows**. Aucun fichier n’est publié dans le dossier refusé.
3. Cliquer sur **Continuer avec le dossier recommandé** : l’installation se termine en un clic, le bandeau indique le dossier réellement utilisé, et **Paramètres → Stockage** montre les deux chemins (bibliothèque et données de l’application).
4. Redémarrer l’application : le dossier choisi est repris. Le retirer ou le protéger, puis redémarrer : le bandeau « dossier de secours utilisé » apparaît et les identifiants, liens et droits sont conservés.
5. Lancer `--storage-info` : le dossier effectif, le dossier standard et le motif de repli sont affichés sans ouvrir de fenêtre.
6. Lancer `--trust-info` : version, système, chemin de l’exécutable, taille, SHA-256, état de signature, marque « téléchargé » et dossiers sont affichés sans ouvrir de fenêtre.
7. Ouvrir **Paramètres → Confiance système** : la mention « Non signé » est visible, l’empreinte complète est affichée, les boutons **Copier l’empreinte SHA-256**, **Ouvrir l’emplacement**, **Sécurité Windows** et **Tester le dossier de données** répondent sans modifier de fichier. Vérifier que le manifeste annoncé (asInvoker, Windows 10/11, DPI par moniteur, chemins longs, UTF-8) correspond à `mt.exe -inputresource:gedon-plus.exe`, et que Propriétés → Détails montre le nom, la version et la description.

### Structures et droits

1. Basculer de **Atelier Nova** à **Maison Lumen** : les compteurs et la bibliothèque changent, sans réutiliser les identifiants de l’autre structure.
2. Passer du profil **Camille Martin** au profil **Sofia Benali** : l’avenant RH apparaît seulement pour le profil RH.
3. Rechercher `avenant RH` avec Camille : aucun titre, extrait ou suggestion.

### Parcours principal

1. Déposer un PDF fictif. Vérifier le SHA-256 affiché dans l’aperçu et la présence dans **À classer**.
2. Ouvrir la fiche, renseigner ou confirmer le client, le dossier et le type, puis soumettre à validation.
3. Approuver la version courante ; vérifier que la version validée et la version courante sont distinguées.
4. Relier la pièce à une écriture avec des montants HT/TVA ; vérifier le TTC calculé.
5. Créer une nouvelle version : l’écriture doit continuer d’ouvrir la version figée précédente.
6. Déclarer un remplacement : l’ancienne pièce disparaît des résultats ordinaires, ses liens et partages restent attachés à l’ancienne version.

### Partage

1. Créer un lien de 24 h pour une adresse fictive, téléchargement autorisé.
2. Vérifier qu’un code incorrect est refusé, qu’un code correct ouvre uniquement la version choisie et que le dossier parent n’est pas visible.
3. Révoquer le lien : une nouvelle vérification est refusée.
4. Créer un second lien en **consultation seule** : le téléchargement est désactivé.

### Sauvegarde et restauration

1. Lancer une sauvegarde manuelle et vérifier le manifeste.
2. Ajouter un document après la sauvegarde.
3. Restaurer dans un dossier de test : le document ajouté ne doit pas être écrasé et la GED active ne doit pas changer.
4. Supprimer un fichier de démonstration géré, vérifier que le contrôle d’intégrité le signale.

### Ateliers

1. WordCraft : créer un paragraphe et un tableau, enregistrer, exporter DOCX et PDF.
2. Gridcraft : vérifier `=SUM(B2:B4)` et `='Budget 2027'!D5`, exporter XLSX puis CSV.
3. Deckcraft : ajouter une diapositive, des notes, lancer le diaporama et exporter PDF.
4. PDFCraft : sélectionner des pages, assembler, vérifier que l’original reste inchangé et qu’une copie dérivée est créée.

## Non couvert par cette recette locale

- transport réel client/serveur, TLS et PostgreSQL ;
- OCR d’image sans couche texte ;
- service HTTPS de copie temporaire ;
- rendu pixel natif d’un PDF ;
- import Notion réel ;
- signature électronique et ingestion par e-mail (P2).

Ces points sont affichés comme limites dans **Paramètres → Données & accès** et ne sont pas présentés comme connectés.
