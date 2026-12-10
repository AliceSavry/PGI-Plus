# Crédits et provenance

## Reconstruction

Gestion Plus est une réimplémentation indépendante réalisée dans ce projet. Le code
Python, les textes de l'interface, la palette, les icônes vectorielles et le
graphisme sont créés pour cette application.

## Wordcraft (inspiration, aucun code copié)

- **Wordcraft**, traitement de texte libre de l'équipe ArtCraft :
  <https://github.com/storytold/wordcraft>, licence MIT OR Apache-2.0.
- Le README public, la description du ruban, des styles, du publipostage, du
  `.docx` et de l'export PDF ont servi à définir les fonctions attendues du
  studio intégré. Gestion Plus n'inclut ni code, ni binaire, ni police, ni icône,
  ni modèle de Wordcraft : `wordcraft.py` et `wordcraft_ui.py` sont une
  réimplémentation indépendante en Python/Tkinter. Le nom « Wordcraft » est
  utilisé pour désigner ce module et sa provenance ; aucun logo de la marque
  n'est repris.
- Le bouton facultatif « Ouvrir dans WordCraft » ne fait qu'exporter un `.docx`
  et lancer un WordCraft déjà installé par la personne, s'il existe.

## Évidence de compatibilité (aucun fichier copié)

- `C:\Program Files\EBP\Invoicing24.1FRFR40\Data\fr\EBP Demo Gestion Commerciale FR ELITE 24.0.ebp`
  (raccourci XML) : structure du raccourci, version et chaîne de connexion.
- `C:\Program Files\EBP\Invoicing24.1FRFR40\Data\fr\d166094f-7b90-4882-b4aa-714bae1267ef24.1FR.zip`
  (données de démonstration EBP) : noms de colonnes et jeu d'essai de l'import
  texte, utilisé uniquement pour tester la lecture. Aucune ligne n'est livrée
  dans Gestion Plus.
- `C:\Program Files\EBP\Invoicing24.1FRFR40\EBP.Framework.Data.dll` :
  `DumpHelper` (jetons `0x060028DE`, `0x060028DF`, `0x060028E2`, `0x060028E5`)
  pour le format CSV/Base64 et les dates de la sauvegarde texte.

## Évidence de restauration (aucun fichier copié)

- Une archive ZIP de sauvegarde EBP fournie par la personne dans son dossier
  `Téléchargements` a été lue pour tester la restauration complète : structure
  `$Config`/`$Data`, deux applications, deux `.bak` SQL Server 2022. Aucun
  fichier ni aucune ligne de cette archive n'est inclus dans le projet ; seuls
  des compteurs et des noms de tables sont consignés dans `MECHANICS.md`.

## Évidence utilisée

- Étude fournie par la personne : « Étude Reverse-Engineering Totale — EBP Gestion
  Commerciale OpenLine™ / Plus », modules 01 à 10 (écrans, champs, règles, matrice
  des clics et schéma relationnel).
- Inspection statique de `C:\Program Files\EBP\Invoicing24.1FRFR40\EBP.Invoicing.Application.exe`
  (assembly .NET, version 24.1.9790.0, cible .NET Framework 4.8, aucune exécution).
- Lecture statique de `EBP.Invoicing.Module.dll` (même version) : réglages et
  règles de dates lus dans l'IL de `SaleDocumentOptionComplexEntityMember`
  (`0x060062A4`), `SaleDocumentValidationComplexEntityMember` (`0x06005DEA`),
  `SaleDocumentHelper.CheckPostDateLimit` (`0x06006DC4`) et
  `DocumentHelper.GetValidatedDocumentDateAfter` (`0x0600703A`). Aucun corps de
  méthode n'est recopié ; seuls les offsets, valeurs et formules sont consignés
  dans `app/MECHANICS.md` §0 ter bis.
- Exports de démonstration EBP lus pour la planification (aucune ligne copiée) :
  `ScheduleEvent.csv`, `ScheduleEventCustomerProduct.csv`, `ScheduleEventType.csv`
  et `ScheduleEventTemplate.csv`, dans les données de démonstration installées.
  Ils fournissent les noms et le sens des champs (client, article, intervenant,
  début, fin, quantité, prix, `ToInvoice`, `InvoiceId`, `EventState`,
  `ConflictIndicator`) ; les créneaux de démonstration de Gestion Plus sont des
  données inventées, propres à cette reconstruction.
- Documentation publique EBP consultée pour le vocabulaire des vues et du tableau
  de bord :
  - https://aide-en-ligne.ebp.com/hc/fr/articles/13516636960669-Les-vues
  - https://aide-en-ligne.ebp.com/hc/fr/articles/22757611394589-Tableau-de-bord
- Les mentions légales françaises reprennent des règles publiques (Code de
  commerce, art. L441-9 et règles de facturation du CGI) ; aucun texte long
  protégé n'est recopié. Les quatre modèles de documents sont des créations
  graphiques de cette reconstruction.
- La police d'interface est celle du système (Segoe UI avec repli DejaVu Sans).

## Marques

EBP et Gestion Commerciale OpenLine sont des marques de leurs propriétaires.
Gestion Plus n'est pas affilié à EBP et ne revendique aucun de ces droits.


## Gridcraft (inspiration, aucun code copié)

- **Gridcraft**, tableur libre de l'équipe ArtCraft :
  <https://github.com/storytold/gridcraft>, licence MIT OR Apache-2.0.
- Le README public et la description des fonctions (classeurs XLSX, formules,
  tableaux structurés, tri, totaux, formats de nombres) ont servi à définir les
  fonctions attendues du studio intégré. Gestion Plus n'inclut ni code, ni
  binaire, ni police, ni icône de Gridcraft : `gridcraft.py`,
  `gridcraft_ui.py` et `xlsx.py` sont une réimplémentation indépendante en
  Python/Tkinter. Le nom « Gridcraft » désigne ce module et sa provenance ;
  aucun logo de la marque n'est repris.

## Deckcraft (inspiration, aucun code copié)

- **Deckcraft**, présentations et diaporamas libres de l'équipe ArtCraft :
  <https://github.com/storytold/deckcraft>, licence MIT OR Apache-2.0.
- Le README public et la description des fonctions (dispositions, thèmes,
  diaporama plein écran, export PDF et `.pptx`) ont servi à définir les
  fonctions attendues du studio intégré. Gestion Plus n'inclut ni code, ni
  binaire, ni police, ni icône, ni thème de Deckcraft : `deckcraft.py` et
  `deckcraft_ui.py` sont une réimplémentation indépendante en Python/Tkinter.
  Le format `.pptx` est écrit directement en OOXML par le module, sans
  bibliothèque externe. Le nom « Deckcraft » désigne ce module et sa
  provenance ; aucun logo de la marque n'est repris.
