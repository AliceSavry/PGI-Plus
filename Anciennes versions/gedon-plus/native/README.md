# GED&ON Plus — V1.10

Référentiel documentaire local pour Atelier Nova et ses structures fictives. L’application est un bureau Rust (eframe/egui) qui fonctionne hors ligne, sans compte cloud. La vérification facultative des nouvelles versions consulte les publications GitHub pendant que le logiciel est ouvert. Aucun document n’est transmis.

## Lancer

```text
cargo build
cargo run
```

Capture de contrôle, sans prendre le focus :

```text
cargo run -- --screenshot shots/controle.png
```

Options de contrôle : `--screen library|deposit|to-classify|to-validate|deadlines|ateliers|shares|admin|settings` et `--doc <identifiant>`.

Identité, signature et empreinte de l’exécutable (sans ouvrir de fenêtre) :

```text
cargo run -- --trust-info
cargo run -- --version
```

Diagnostic du stockage (sans ouvrir de fenêtre) :

```text
cargo run -- --storage-info
```

Il indique le dossier réellement utilisé, le dossier standard et, le cas échéant, le motif du repli.

## Dossier de données et test d’écriture

GED&ON ne suppose jamais qu’un dossier est inscriptible : il crée un fichier de contrôle temporaire, le synchronise sur le disque, puis le supprime. L’assistant de premier lancement et **Paramètres → Stockage** utilisent exactement ce contrôle et affichent le motif réel en cas de refus.

Le dossier standard (`%LOCALAPPDATA%\GED&ON Plus` sur Windows, `Application Support` sur macOS) est utilisé s’il est réellement inscriptible. Sur un ordinateur géré, un compte restreint ou une session confinée, ce dossier peut être protégé : GED&ON bascule alors sur un **dossier portable** `donnees-gedon` à côté du programme, affiché dans les paramètres et signalé par un bandeau. Un état GED&ON déjà présent dans ce dossier portable est conservé au lieu d’être abandonné. Aucun identifiant, lien, version ou droit n’est modifié par ce repli.

Dans l’assistant, **Parcourir…** ouvre le sélecteur intégré (aucun dialogue système externe), **Tester l’écriture** prouve les droits réels, et **Utiliser le dossier recommandé** remet un chemin déjà vérifié. Si le dossier choisi est protégé par Windows, l’assistant affiche **« Windows protège ce dossier »**, explique que GED&ON ne contourne pas cette protection, et propose **Continuer avec le dossier recommandé** en un clic. Rien n’est déplacé ni supprimé avant validation.

Les captures utilisent un dossier temporaire isolé. Aucun document de démonstration n’est réel : les pièces, structures et personnes sont fictives.

## Confiance du système (Windows / macOS)

- L’exécutable Windows embarque un **manifeste** (`asInvoker`, Windows 10/11, DPI par moniteur, chemins longs, UTF-8) et des **informations de version** lisibles dans Propriétés. Il ne demande jamais l’élévation administrateur.
- **Paramètres → Confiance système** affiche le chemin de l’exécutable, sa version, sa taille, son **SHA-256**, l’état de signature, la marque « téléchargé », le manifeste attendu, le dossier de données et des démarches honnêtes pour SmartScreen ou l’**Accès contrôlé aux dossiers**.
- Ce build de test est **non signé**. Windows ou macOS peuvent donc afficher un avertissement ; GED&ON ne le masque pas, ne retire pas la marque de sécurité, n’installe aucun certificat et n’envoie rien à un service de réputation.
- Pour une diffusion sans avertissement, signez l’exécutable avec un certificat de signature de code reconnu, puis vérifiez la signature. La procédure et les commandes sont dans [`docs/CONFIANCE_SYSTEME.md`](docs/CONFIANCE_SYSTEME.md). Aucun certificat ni secret n’est présent dans le dépôt.
- `resources/app.manifest` et `resources/version.rc` sont compilés par `build.rs` quand le SDK Windows est présent ; sinon le build reste possible et le panneau indique toujours l’absence de signature.

## Ce qui fonctionne

- **Structures isolées** : entreprise, indépendant, association, éducation. Chaque structure a ses comptes, ses dossiers et ses droits.
- **Droits** : lecteur/contributeur/valideur/administrateur d’espace ; espace RH cloisonné, restrictions nominatives par pièce, contrôle sur les listes, compteurs, recherches, aperçus et téléchargements. L’administrateur technique n’a pas d’accès implicite aux pièces RH.
- **Dépôt** : glisser-déposer ou navigateur de fichiers intégré, contrôle taille/type/SHA-256, copie atomique, refus des collisions, fiche incomplète conservée dans « À classer ».
- **Recherche** : globale (`⌘K`/`Ctrl K`), dans la vue, avancée par métadonnées et texte extrait. Les références exactes passent avant les variantes (`AX-104` avant `AX-1040`). Une recherche ne révèle jamais un titre, un compteur ou une suggestion hors droits.
- **Cycle documentaire** : soumission, approbation d’une version précise, demande de correction, nouvelle version distincte, validation non héritée, remplacement explicite d’une pièce.
- **Liens métier** : CRM, Gestion, Compta, Projet, RH ; un lien comptable mémorise `document_id / version_id`. Une pièce seulement référencée est refusée avant import explicite.
- **Partage externe** : lien nominatif limité à une version, 24 h par défaut, date/heure/fuseau affichés, code à usage unique, consultation seule optionnelle, révocation, journal des ouvertures et téléchargements sans stocker le code.
- **Quatre ateliers** : WordCraft (DOCX/PDF), Gridcraft (XLSX/CSV, formules inter-feuilles), Deckcraft (PPTX/PDF, notes, diaporama), PDFCraft (lecture, annotation, séparation, assemblage). Les imports ne sont jamais modifiés ; l’enregistrement crée une nouvelle version GED.
- **Sauvegarde et restauration** : manifeste, SHA-256, copie des fichiers gérés, contrôle d’intégrité, restauration de test isolée. Les originaux seulement référencés sont signalés comme non inclus.
- **Administration** : matrice des droits, procédure de récupération tracée, imports simulés, corbeille réversible, journal.
- **Accessibilité** : navigation clavier, `⌘K`, focus visible, libellés accompagnant chaque état, mode opaque, contraste renforcé, réduction des animations, affichage sombre non inversé mécaniquement.

## Architecture et stockage

Le code est un seul module métier (`src/model.rs` pour les entités, permissions et recherche ; `src/store.rs` pour le stockage, les empreintes, la sauvegarde et l’import de fichiers) partagé par tous les écrans. Les écrans ne parlent jamais directement au disque pour les pièces : ils passent par le service GED.

Le stockage local V1 utilise un état versionné `etat-gedon.json` écrit atomiquement, un répertoire `bibliotheque/` pour les fichiers gérés, un répertoire `sauvegardes/` et un répertoire `brouillons/`. Les chemins physiques sont construits sous la racine autorisée, avec segments nettoyés et refus des collisions. Chaque version conserve son nom d’origine, son MIME, sa taille, son SHA-256 et son chemin relatif.

### Entités

- `Document` : identifiant immuable, structure, titre, type, statut, confidentialité, espace, client, dossier, contrat, produit, exercice, dates, responsable, mots-clés, résumé, texte extrait, versions, liens, partages, remplacement, version validée.
- `Version` : numéro immuable, nom d’origine, nom stocké, MIME, taille, SHA-256, auteur, horodatage ISO, validité, pages, chemin relatif.
- `BusinessLink` : module, type et identifiant d’objet, libellé, rôle, version figée facultative.
- `Share` : jeton, version, destinataire, création/expiration ISO, téléchargement, mode, révocation, code de vérification, compteurs d’ouverture.
- `SavedView`, `AuditEvent`, `Settings`.

### Échange JSONL

Le bouton « Exporter le manifeste JSONL » écrit un fichier d’événements et un manifeste contenant `schema_version`, émetteur, périmètre, horodatage, nombre d’enregistrements et SHA-256. La clé logique est `tenant_id + source_module + entity_type + entity_id` ; la version d’objet est transportée séparément. Aucun export ne contient les octets d’une pièce sans autorisation spécifique.

## Recette exécutée

```text
cargo test
```

Dix-huit tests couvrent : isolation RH, ranking des références, filtres combinés, exclusion des pièces remplacées, compteurs de mots-clés sans fuite, format des dates, SHA-256, chemins sûrs, import sans écrasement, formules inter-feuilles, erreurs de calcul, production de véritables paquets DOCX/PDF, contrôle d’écriture, et l’identité/confiance de l’exécutable (Authenticode et Mach-O).

Contrôles manuels prévus dans le guide : dépôt PDF, recherche par quatre accès, approbation, lien comptable, remplacement, partage / expiration / révocation, sauvegarde et restauration isolée, changement de racine avec contrôle d’empreinte.

## Écarts assumés de ce build

1. **Base relationnelle** : l’état est un document JSON versionné atomiquement, pas SQLite/PostgreSQL. Les interfaces et l’API métier sont isolées pour permettre un remplacement par une base transactionnelle sans refaire les écrans.
2. **Serveur partagé** : l’assistant et les règles des trois modes sont présents, le mode monoposte est réellement opérationnel. Le transport client/serveur, TLS et PostgreSQL ne sont pas packagés dans ce build. Aucun faux connecteur n’est affiché.
3. **OCR** : la couche texte des PDF est extraite localement ; un scan sans couche texte est marqué « illisible » et reste trouvable par ses métadonnées. Aucun moteur OCR d’images n’est embarqué.
4. **Copie temporaire de partage** : non configurée. Le lien local nominatif, l’expiration, le code et la révocation fonctionnent. Aucun service d’hébergement externe fictif n’est simulé.
5. **Office** : les exports DOCX, XLSX et PPTX sont des paquets Office Open XML réels mais volontairement simples. Les fonctions avancées non reprises (objets incorporés, animations complexes, macro) sont signalées ; aucune macro n’est exécutée.
6. **Aperçu PDF** : l’aperçu est une représentation de lecture, pas un rendu pixel natif d’un moteur PDF. PDFCraft produit et manipule de vrais fichiers PDF.
7. **Reprise Notion / Solution Plus** : les écrans de simulation, manifeste et rapprochement sont présents ; aucun import réel n’est déclaré connecté.
8. **Dossiers protégés par l’environnement** : dans une session confinée (bac à sable), l’écriture hors du dossier autorisé est refusée par l’ordinateur (par exemple sur le Bureau ou dans `%LOCALAPPDATA%`). GED&ON l’explique, propose le dossier recommandé et termine l’installation dans un dossier portable vérifié. Hors confinement, le dossier choisi par la personne est utilisé. Le choix reste modifiable dans **Paramètres → Stockage**. Un état déjà présent dans l’ancien dossier portable est conservé après le changement de dossier standard.
9. **Signature de code** : l’identité Windows (manifeste, version) est embarquée, mais aucun certificat d’éditeur n’est fourni. Les avertissements SmartScreen/Gatekeeper ne peuvent pas être supprimés sans signature reconnue ; ils ne sont pas contournés.

## Sécurité

- Les documents restent sur l’appareil. La vérification des versions consulte GitHub sans envoyer le contenu de la bibliothèque.
- Le service local est pensé pour la boucle locale ; l’accès externe exige une configuration HTTPS dédiée, absente par défaut.
- Aucun secret n’est stocké dans le code ou les exports.
- Les sauvegardes ne contiennent pas les originaux seulement référencés.
- Les administrateurs techniques n’ont pas d’accès implicite aux dossiers confidentiels ; la procédure de récupération est séparée et journalisée.
- Aucune conformité de principe n’est annoncée : les obligations réglementaires doivent être évaluées avec un conseil compétent.
