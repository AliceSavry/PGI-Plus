# Gestion Plus

Gestion Plus est une application de gestion commerciale de bureau. Elle utilise
une identité visuelle propre et propose des fonctions d’import et d’export pour
les dossiers compatibles avec EBP Gestion Commerciale OpenLine 24.1.

**Gestion Plus** désigne ici le module de gestion commerciale (clients, articles,
devis, factures, achats, stocks et règlements). La base de données est portable
(JSON local) et ne dépend ni de Microsoft SQL Server ni de Windows : le même
dossier s'ouvre sur Windows, macOS, Linux ou dans un conteneur.

## Lancer

```powershell
python main.py
```

Prérequis : Python 3.10 ou plus récent avec Tkinter (inclus dans l'installateur
Windows standard ; sur Linux, installer `python3-tk`). Aucun paquet Python
supplémentaire n'est nécessaire. La restauration d'une archive ZIP complète
utilise, sur Windows, PowerShell et le service SQL Server installé par EBP ; les
autres fonctions et la base portable n'en dépendent pas.

Options de vérification :

```powershell
python main.py --screenshot shots/preview.png
python main.py --self-test selftest.json
```

## Accès navigateur, Chrome et Docker

Le même dossier peut s'ouvrir dans un navigateur, sans SQL Server et sans
installer Python sur le poste où l'on consulte les données.

```powershell
# sur le poste, écoute uniquement en local
python main.py --web

# ou directement
python webapp.py --host 127.0.0.1 --port 8765
```

L'adresse est ensuite **http://127.0.0.1:8765/** dans Chrome, Edge, Firefox ou
Safari. L'interface reprend la navigation de Gestion Plus : tableau de bord,
clients/prospects, fournisseurs, articles, devis, commandes, livraisons,
factures, avoirs, achats, stocks, inventaires, échéancier et règlements. Le
menu du navigateur se replie, s'élargit à la souris et propose « développer le
menu » ; il défile indépendamment et garde son réglage dans le navigateur. Elle
permet de créer et modifier les fiches, de composer une pièce avec ses lignes,
de la valider, de la transformer, de la livrer, d'imprimer le PDF, de saisir un
règlement, de faire un inventaire et d'exporter le FEC, les CSV, le dossier JSON,
les articles, les pièces, l'échéancier et toutes les bases en **Excel (.xlsx)**, ou une sauvegarde
locale. Les **intervenants** y ont leur écran (liste et fiche), et l'écran
**Paramètres → Options & listes** règle les mêmes valeurs que le bureau. Les
listes de tiers, d'articles et de pièces y ont aussi le bouton **Filtres par
champ** (un champ par colonne). L'écran **CGV** (Clients | Ventes) permet de
rédiger, enregistrer et exporter les conditions générales en Word ; les écrans
avancés (planification, Wordcraft, Gridcraft, GEDéon, modèles d'impression,
restaurations EBP) restent dans l'application de bureau, qui partage exactement
le même fichier de dossier.

Pour un poste protégé :

```powershell
python webapp.py --host 0.0.0.0 --port 8765 --password "votre-mot-de-passe"
```

Le mot de passe est demandé par le navigateur (HTTP Basic). Sans mot de passe,
ne faites pas écouter l'interface sur une adresse réseau.

### Docker

Le dossier `app/` contient une image autonome ; elle ne dépend que de Python et
de la bibliothèque standard. Le volume `comptaplus_data` conserve le dossier.

```powershell
docker compose up --build
```

Puis ouvrir **http://127.0.0.1:8765/**. Le port n'est publié que sur
`127.0.0.1` par le fichier `docker-compose.yml`. Les données restent dans le
volume Docker et peuvent être sauvegardées depuis l'écran **Paramètres →
Données & exports**. Sur Windows, macOS et Linux, la même image fonctionne ;
pour utiliser un dossier existant, montez son fichier JSON sur
`/data/dossier.json`.

Test de l'interface sans navigateur :

```powershell
python webapp.py --self-test web_selftest.json
```

## Ce qui fonctionne

- Coque OpenLine : barre supérieure, actions rapides « Damier », navigation
  accordéon, onglets de travail, bandeau d'actions, barre d'état, recherche
  globale et assistant en langage naturel local.
- **Thème pastel « liquid glass »** : fonds lilas, pêche et menthe, en-tête
  lavande avec filet dégradé, cartes en verre dépoli (reflet blanc, ombre
  lavande et coins arrondis) et indicateurs colorés pastel. La version
  navigateur reprend le même thème (flou d'arrière-plan compris).
- **Fiches de saisie non bloquantes** : une fiche client, article, créneau ou
  pièce s'ouvre sans bloquer l'application. Elle reste ouverte pendant que l'on
  change d'onglet ou que l'on consulte une autre fiche ; une pastille
  « ✎ N fiches ouvertes » dans la barre d'onglets permet de la ramener au
  premier plan (ou de les fermer toutes). Enregistrer une fiche ouverte depuis
  un autre onglet ne force plus le retour à la liste.
- **Dates et heures sans séparateurs à chercher** : dans tous les champs de
  date, les `/` s'ajoutent pendant la frappe (`01022026` devient `01/02/2026`)
  et dans les champs d'heure le `:` s'ajoute seul (`900` ou `0900` devient
  `09:00`). Les valeurs déjà saisies sont remises au format JJ/MM/AAAA et
  HH:MM à la sortie du champ, et une heure impossible est signalée en rouge.
- **Menu latéral ajustable (Mac et petits écrans)** : bouton de repli en rail
  d'icônes (62 px), poignée à glisser pour l'élargir de 190 à 380 px,
  double-clic pour revenir à 220 px, et **menu développé** avec recherche qui
  affiche toutes les rubriques. Le menu défile à la molette et au trackpad Mac
  (le pas de défilement macOS est maintenant reconnu), avec une barre de
  défilement toujours visible. Largeur et repli sont mémorisés par dossier ;
  la version navigateur mémorise les mêmes réglages dans le navigateur.
- **Suite Plus — dossiers liés** : le même dossier d'entreprise peut être
  reconnu par Projet Plus, Risk Plus, Compta Plus et les logiciels suivants,
  avec un code commun, une carte JSON déposée à côté de chaque dossier et un
  partage facultatif des fiches clients/fournisseurs. Voir la section dédiée.
- Tableau de bord : CA net HT, marge, encours, devis, graphique annuel, meilleurs
  clients, documents à traiter et alertes de stock.
- **Planification** : agenda hebdomadaire et liste des créneaux réservés par
  client et par produit, filtres, contrôle des conflits, répétition hebdomadaire,
  sélection multiple des créneaux, **modification en masse** (statut, formateur,
  produit / service, client) et facturation en un geste, **facturation au
  mois ou sur une période à deux dates**, et échange avec les agendas externes
  (iCalendar, Google Agenda, Outlook, Apple Calendrier, dossier partagé). Sur
  Mac, un **abonnement Calendrier local** est proposé en un clic ; la fenêtre
  Agenda accepte le trackpad et les sélecteurs de fichiers de macOS. Le
  champ Produit de la fiche créneau porte un **+** pour créer un article et un
  crayon pour modifier celui qui est sélectionné, sans quitter la
  planification. Le transfert en **contrat de sous-traitance** demande qui est
  le **donneur d'ordres** et qui est le **sous-traitant** : par défaut le client
  est le donneur d'ordres et Gestion Plus est la sous-traitante, le choix inverse
  est possible et peut être mémorisé sur la fiche du client. Chaque créneau
  calcule aussi son **montant HT** (quantité × prix), son **coût de quantité**
  et son **coût prévu** (durée × coût horaire saisi, vide = coût non connu),
  avec les formules relues dans l'IL de l'original ; la modification en masse
  reprend le prix du nouveau produit et recalcule ce montant. Voir la section
  dédiée.
- Gestes d'enregistrement uniformes sur les cartes : **Enregistrer** garde la
  fiche ouverte, **Enregistrer et fermer** la sauvegarde et revient à la liste,
  **Enregistrer et nouveau** la sauvegarde puis rouvre immédiatement une fiche
  vierge du même type. Les raccourcis Ctrl+S et Ctrl+Entrée font les deux
  premiers gestes. Le pied de fiche est toujours réservé en bas de la fenêtre,
  même quand le formulaire est long ; il se resserre (libellés courts) et le
  corps défile, donc les quatre boutons **Enregistrer**, **Enregistrer et
  nouveau**, **Enregistrer et fermer** et **Annuler** restent accessibles
  quelle que soit la taille de la fenêtre. La barre d'onglets des fiches défile
  aussi au lieu d'être coupée.
- Tiers : clients, prospects, fournisseurs, statuts Actif / En sommeil / Bloqué,
  SIRET avec contrôle de Luhn, TVA, contacts, adresses, conditions de règlement,
  encours autorisé, **encours initial reporté** et historiques. L'encours courant
  vaut l'encours initial plus les échéances ouvertes ; le dépassement vaut
  `max(0, encours courant − plafond)` et bloque la validation d'une nouvelle
  facture (règle lue dans l'IL d'EBP, voir `MECHANICS.md` §14).
- **Forme juridique libre** : dans les paramètres société comme dans la fiche
  d'un tiers, la liste des formes juridiques reste proposée mais n'est plus
  fermée. Une forme non pré-enregistrée (SCIC, SCOP, statut étranger, forme
  propre au dossier) se saisit directement et se conserve telle quelle. Au
  navigateur, le champ accepte aussi une valeur libre.
- **Client particulier** : la fiche client porte une case dédiée. Cochée, elle
  enregistre la typologie « personne physique » d'EBP (`CustomerTypology = 2`)
  et lève les contrôles de longueur et de clé du SIRET sur la fiche, dans la
  vérification des pièces commerciales et dans Factur-X. Le SIRET de la société
  émettrice et le Dossier Éducation gardent leurs règles propres.
- **Retard de paiement** : chaque client porte « Contrôler le retard de
  paiement » (décoché par défaut) et un délai (5 jours par défaut). Quand il est
  actif, une pièce de vente est retenue dès qu'une échéance ouverte dépasse ce
  délai ; les paramètres des ventes choisissent l'action (Ne rien faire,
  Avertir, Bloquer) et si l'utilisateur peut confirmer malgré le retard. Le
  bureau demande alors une justification et la trace dans l'historique. Règle
  lue dans l'IL d'EBP, voir `MECHANICS.md` §45.
- Prospects → clients : bouton **Convertir en client** dans la fiche, la liste
  Clients | Prospects et son menu contextuel. Un devis ou une commande validé
  convertit automatiquement le prospect en client, sans changer son code ni son
  historique ; la conversion reste tracée dans le journal.
- **Documents associés au client** : chaque fiche client, prospect ou fournisseur
  porte un onglet dédié qui réunit toutes ses pièces commerciales (devis,
  commandes, livraisons, factures, avoirs) et les fichiers joints (contrats,
  justificatifs, courriers, PDF de facture). Le bouton **+ Joindre un fichier…**
  copie le document dans un sous-dossier du dossier comptable, sous un nom
  unique, et l'indexe dans la fiche ; le fichier reste donc consultable même si
  l'original est déplacé. Les fichiers peuvent être ouverts, renommés ou
  retirés un par un. Depuis une pièce, le menu **Joindre au client** joint le
  PDF de la facture ou tout autre fichier à la fiche du tiers. Chaque fichier
  porte une **portée** (règle EBP lue dans l'IL) : « Toutes les pièces » ou un
  type précis (devis, facture, avoir, BL, commande…). Le bouton **Portée ▾** la
  change ; sur une pièce, « Pièces jointes pour cette pièce » ne montre que les
  fichiers de son type et ceux de portée « Toutes les pièces ». Une fiche qui
  porte des pièces jointes ne se supprime pas : elle s'archive, comme une fiche
  mouvementée, afin qu'aucun document ne devienne orphelin. Les sauvegardes
  complètes (.zip) et les sauvegardes locales emportent les fichiers joints avec
  les données du dossier.
- Articles : biens, services et nomenclatures, prix de revient, marge, TVA,
  stock, seuil, PUMP, fournisseurs, composants, image. La fiche porte
  **Sélection dans** : *Achats et ventes*, *Ventes uniquement*, *Achats
  uniquement* ou *Aucun des deux*. Un article réservé aux ventes disparaît des
  sélecteurs et des pièces d'achat (et inversement) ; « Aucun des deux » le
  retire des deux sélecteurs, par exemple pour un composant réservé aux
  ouvrages. Une ligne déjà saisie est signalée à la validation si l'article a
  été restreint après coup. La liste Articles affiche la colonne « Sélection ».
  La fiche porte **Prix de vente HT** et **Prix de vente TTC** : saisir l'un
  remplit l'autre au taux de TVA choisi (120 € TTC à 20 % donnent 100 € HT) et
  le mode « Fixer » passe sur PV TTC. Les codes tiers, articles, familles,
  intervenants, comptes et comptes auxiliaires sont enregistrés en majuscules
  (A-Z, 0-9), sans espace ni tiret pour les comptes.
- **Articles liés à un client (facultatif)** : l'onglet « Articles liés » de la
  fiche client permet de proposer certains articles en priorité, avec la
  référence du client, un prix négocié et une remise. Un prix vide conserve le
  tarif général ; le catalogue complet reste disponible et aucun article n'est
  imposé. Sur un devis, une commande, un BL ou une facture de ce client, les
  articles liés apparaissent en tête et leur prix négocié s'applique ; la fiche
  article montre en retour les clients liés. La liaison est reprise par le
  bureau et par le navigateur, et les brouillons déjà saisis suivent une
  modification du prix négocié.
- **Intervenants** : le référentiel des formateurs, commerciaux et techniciens
  est rangé dans **Paramètres → Intervenants** : code, nom,
  fonction, e-mail, téléphone, mobile, activation et notes. Les noms déjà saisis
  dans un ancien dossier (tiers, pièces, créneaux) y sont repris
  automatiquement ; renommer un intervenant met à jour ces fiches, et un
  intervenant utilisé ne se supprime pas sans être désactivé. Le bouton
  « Intervenants » de l'agenda ouvre le même écran, et le petit « + » du champ
  Intervenant d'un créneau en crée un sans quitter la fiche.
- Familles d'articles : un véritable référentiel de familles et sous-familles,
  créé, renommé et supprimé depuis l'écran « Familles & tarifs ». La fiche
  article propose ces familles dans deux listes reliées (famille puis
  sous-famille), avec un bouton « + » pour en créer une sans quitter la fiche.
  Les cartes affichent le nombre d'articles, le CA et la valeur de stock ; une
  famille contenant des articles ne peut pas être supprimée avant déplacement.
  Une famille porte aussi des réglages transmis à ses articles : frais
  généraux, taux de marge, TVA, comptes vente/achat (bien et service),
  emplacement, gestion du stock, stock négatif, fournisseur principal,
  **sélection achat / vente** et **section analytique par défaut** (avec sa
  grille EBP). Le choix « Hériter (aucun changement) » laisse
  chaque article libre ; un choix explicite est transmis à tous les articles de
  la famille. Ils s'appliquent à la création ou au changement de famille ; la
  case « Appliquer ces réglages aux articles déjà rattachés » les réapplique en
  masse. Modifier
  le taux de marge ou les frais généraux d'une famille recalcule de lui-même le
  PV HT des articles rattachés, même sans cocher cette case. Le bouton
  **Sections analytiques** de l'écran Familles ouvre la gestion des axes et
  sections ; le petit « + » du champ Analytique en crée une sans quitter la
  fiche famille.
- Familles de clients et de fournisseurs : le même écran « Familles & tarifs »
  a trois vues (Articles, Clients, Fournisseurs). Une famille de tiers porte le
  tarif, la remise, l'escompte, le mode et le délai de règlement et le
  commercial ; choisir cette famille sur une fiche client ou fournisseur (ou
  par le bouton +) reprend ces conditions, que les documents reportent ensuite.
  Une famille de clients ne peut pas être assignée à un fournisseur, et
  inversement.
- Taux de marge sur l'article : la fiche article a un champ « % Taux de marge ».
  Le modifier recalcule aussitôt le prix de vente HT à partir du prix d'achat,
  du coefficient et des frais généraux ; le sélecteur « Fixer » passe sur
  « Taux de marge ». Saisir ensuite le prix de vente à la main repasse sur
  « PV HT » pour ne pas écraser la saisie. La liste Articles affiche le taux.
- Créations rapides : dans une pièce de vente ou d'achat, le champ Tiers et le
  champ Article des lignes portent un bouton « + » qui ouvre la fiche de
  création du client, du fournisseur ou de l'article, puis le rattache
  immédiatement au document. Même bouton dans les fournisseurs d'un article et
  dans le sélecteur de nouveau document.
- **Crayon d'édition** : à côté du « + », un petit crayon ouvre la fiche déjà
  sélectionnée dans la liste déroulante (Tiers du document, Article d'une ligne,
  filtre Tiers). Il ne crée rien : il modifie la fiche existante, comme dans
  OpenLine.
- **Remise client appliquée** : la remise et l'escompte de l'onglet
  « Facturation & tarifs » de la fiche client sont repris en pied de document
  dès sa création, au changement de client et dans toute la chaîne de
  transformation. Le récapitulatif affiche la remise calculée.
- **Archivage et suppression** : une fiche client, fournisseur ou article jamais
  utilisée peut être supprimée ; une fiche utilisée est conservée et peut être
  archivée (elle sort des listes et des sélecteurs, reste consultable avec
  « Afficher les archives » et se réactive). Les boutons sont dans la barre
  d'actions et le menu contextuel.
- **Purger les articles** : le bouton « Purger… » de la liste des articles (et
  `POST /api/items/purge` dans le navigateur) applique les règles d'EBP 24.1 :
  **mise en sommeil par défaut**, seules les fiches actives étant retenues ;
  **suppression définitive** seulement pour une fiche sans pièce, sans stock et
  dont aucun ouvrage parent ne reste en place. La fenêtre montre un **aperçu**
  avant d'écrire, et chaque refus est expliqué (pièce, stock ou nomenclature).
- **Validation par l'utilisateur uniquement** : aucune pièce n'est validée
  automatiquement. Les factures générées depuis la planification, les acomptes
  et les factures d'avancement restent des brouillons tant que l'utilisateur ne
  les valide pas. La validation manuelle et les transformations (y compris la
  livraison et la facture d'avancement) affichent un avertissement avec deux
  boutons explicites, **Valider le document** et **Annuler** ; annuler laisse la
  pièce en brouillon. Une transformation peut valider et sceller la pièce
  d'origine, jamais la pièce créée.
- **Transformation et scellement** : « Transformer en » et « Livrer la commande »
  valident et scellent d'abord la pièce d'origine. La nouvelle pièce est créée
  en brouillon, avec un numéro temporaire, et reste modifiable ; elle n'est ni
  validée ni scellée. La question « Document transféré en … Voulez-vous l'ouvrir
  pour l'éditer ? » propose **Oui / Non**. Sa validation se fait ensuite depuis
  sa fiche, après le bouton **Vérifier**.
- **Valider une pièce scellée** : même transférée, validée et scellée, une pièce
  reste validable. Le bouton **Valider à nouveau** est proposé dans la barre
  d'actions, l'onglet Parcours et la fenêtre de vérification. La validation est
  alors un acte daté et tracé : elle n'attribue pas de nouveau numéro et ne
  touche ni aux lignes, ni aux montants, ni aux adresses, ni au stock, ni aux
  échéances. La date de première validation légale reste intacte ; chaque
  confirmation s'ajoute à l'historique de la pièce (`validation_history`).
  Chaque confirmation rappelle que l'original EBP **ignorerait** la demande
  (`DocumentHelper.ValidateDocument` renvoie vrai sans rien modifier dès qu'une
  pièce est déjà validée) : l'écart avec EBP reste ainsi lisible dans la trace.
- **Dévalidation exceptionnelle (code développeur)** : une pièce validée n'est
  jamais supprimable, mais le bouton **Supprimer** ouvre un avertissement
  anti-fraude. C'est seulement dans cette fenêtre que le code développeur
  `rosebud` est accepté ; avec un motif obligatoire, il rouvre la pièce, retire
  son échéance, annule ses mouvements de stock éventuels et conserve le motif
  dans l'historique. La pièce reste liée à sa chaîne documentaire : une pièce
  déjà transformée ou réglée est refusée, et une seconde dévalidation n'a plus
  d'objet. Le même geste existe dans le navigateur (bouton **Supprimer /
  dévalider**).
- **Mention de TVA unique** : la mention « TVA non applicable — article 293 B du
  CGI » n'est plus répétée dans l'en-tête, le pied de page, l'identité du vendeur
  et les conditions. Elle est imprimée une seule fois, en gras et en clair,
  juste sous le tableau de TVA du document.
- **Avoir imputé** : un avoir validé sur une facture diminue immédiatement son
  restant dû et l'encours du client ; le lettrage est enregistré et le montant
  crédité ne dépasse pas celui de la facture.
- **Pointage partiel d'un avoir** : dans l'échéancier client, l'action
  **Pointer un avoir** (ou le clic droit sur une ligne) choisit le client, la
  facture et l'avoir, puis le montant exact à imputer. Un avoir de 1 000 € peut
  n'être pointé que pour 400 € : la facture affiche « Réglée partiellement » et
  son restant dû baisse de 400 €, tandis que les 600 € restent disponibles pour
  une autre facture du même client. Un montant supérieur au plus petit des deux
  soldes est refusé, et un avoir ne peut jamais pointer la facture d'un autre
  tiers. Les règlements acceptent eux aussi un montant partiel, la facture
  restant ouverte pour le solde.
- **Filtres par champ** : en plus de la recherche libre, chaque liste (articles,
  clients, fournisseurs, documents de vente et d'achat, échéancier, règlements,
  stocks) propose le bouton **Filtres par champ**. Il ouvre un champ de saisie
  par colonne visible ; les filtres se combinent (ET logique) et le bouton
  affiche leur nombre. **Tout effacer** ou **Réinitialiser les filtres** les
  retire.
- Listes à jour : après « Enregistrer et fermer », la fiche créée (client,
  fournisseur, article ou document) est immédiatement visible dans sa liste ;
  les filtres de recherche, de segment Clients/Prospects et de type de
  document sont remis à zéro et la ligne est sélectionnée. Un client créé par
  « Client » n'est plus marqué prospect par défaut.
- Ouvrages et assemblages : un article de type **Ouvrage / assemblage** réunit
  plusieurs matières premières (quantité et coût unitaire) et de la main d'œuvre
  (heures × taux horaire ou forfait). Le prix de revient suit la règle lue dans
  l'IL d'EBP : matières + frais généraux (matières × taux/100) + main d'œuvre ;
  une matière peut être marquée « quantité fixe exclue du prix ». Le prix de
  vente reste libre. À la
  facturation, l'ouvrage tient sur une seule ligne et le récapitulatif affiche
  **« dont main d'œuvre = … € »** (HT, remises déduites) sur l'écran, l'aperçu,
  le PDF et l'export texte. À la validation d'un bon de livraison, les matières
  premières sont sorties du stock (et remises par un bon de retour) ; une
  facture ou un avoir ne mouvemente pas le stock. La main d'œuvre n'est pas un
  article stocké.
- Gammes de produits : jusqu'à 5 axes d'options (taille, couleur, parfum…),
  chaque combinaison devenant un article réel avec son code, son libellé, son
  prix, sa TVA et son stock propres. L'écran « Gammes & options » crée, modifie,
  régénère et supprime une gamme ; la fiche article montre ses déclinaisons.
- Documents : création guidée par un sélecteur de type et de tiers, devis,
  commandes, BL, factures, acomptes et avoirs, lignes, remises, port,
  éco-contribution, ventilation TVA, échéances, validation scellée,
  transformation, livraison partielle, pointage et règlements.
- **Éco-contribution automatique** : sur une pièce créée par cette version,
  la ligne reprend l'éco-contribution unitaire de la fiche article et la
  multiplie par la quantité ; le montant est versé dans le taux de TVA de la
  ligne, jamais remisé, puis totalisé dans l'en-tête. Elle n'est pas facturée
  sur un acompte, ni pour un client Export, Union européenne ou Monaco, et
  l'option « Inclure l'éco-contribution au total TTC » décide si elle
  s'ajoute aux totaux (règles lues dans l'IL : `SetAllEcotaxesFromItem`
  0x0601230B, `CanInvoiceEcotax` 0x0601230F, `SetEcotaxAmountsByVatRate`
  0x06012089 ; détail au §47 de `MECHANICS.md`).
- **Détail du net à payer** : le récapitulatif de la fiche montre la chaîne
  réelle — base HT avant remises, remises de ligne, net commercial, escompte
  financier, net financier, frais accessoires (port et éco-contribution), total
  HT, TVA, total TTC, acomptes et net à payer. Les lignes absentes ne sont pas
  affichées : une pièce sans remise, escompte, port ni acompte ne montre que
  l'essentiel. L'onglet **Réductions & TVA** ajoute le détail par ligne (base
  brute, remise, net commercial, escompte, net financier) et le tableau de TVA
  à sept colonnes. Le lien « Détail du net à payer & TVA » ouvre une fenêtre
  lisible avec la chaîne entière et la ventilation de la TVA. Le même calcul
  est imprimé dans l'aperçu, le PDF, l'export texte et le navigateur.
  L'escompte est déduit du net à payer. L'auto-test vérifie les deux cas
  (`footer-discount-vat` et
  `net-breakdown`).
- Chaîne documentaire directe : un devis se transforme en commande, en bon de
  livraison ou en facture ; une commande en BL ou en facture ; un BL en facture.
  Une facture se transforme en avoir total ou partiel, avec quantités ligne à
  ligne et référence d'origine.
- **Verrou de livraison** : une commande déjà livrée et facturée ne propose plus
  ni « Transformer en bon de livraison » ni « Livrer ». Le contrôle relit les
  quantités livrées et les BL/factures rattachés, pas seulement le drapeau de
  scellement : un dossier ancien ou importé d'EBP qui a perdu ce drapeau reste
  bloqué. Les liens d'origine sont reconstitués par identifiant puis par
  `OriginDocumentType` / `OriginDocumentNumber`, et les quantités déjà livrées
  sont recalculées au chargement. Une livraison réellement partielle reste
  ouverte pour son seul reliquat. Une pièce déjà liée à un BL ou à une facture
  ne peut plus être supprimée, même partiellement livrée ; un brouillon sans
  pièce liée reste supprimable.
- **Parcours commercial guidé** : un bandeau sous l'en-tête et un onglet
  « Parcours » suivent les six étapes — saisie, validation, transformation,
  réapprovisionnement, facture, règlement ou avoir — avec l'action suivante et
  son état. Le bouton **Vérifier** ouvre un contrôle complet (tiers, lignes,
  numérotation, date, mentions légales, stock, acomptes, échéance, avoir
  référencé) et propose directement la validation lorsque tout est vert.
- **Conditions et acomptes suivis jusqu'à la facture** : la remise de pied,
  l'escompte, le port et l'éco-contribution saisis sur le devis ou la commande
  passent sur le BL et la facture. Sur une livraison partielle, le port et
  l'éco-contribution sont proratisés au prorata des quantités livrées. Un
  acompte validé sur le devis ou la commande traverse le BL (qui ne le déduit
  pas, n'étant pas une pièce financière) et se déduit une seule fois du net à
  payer de la première facture de la chaîne ; les livraisons facturées ensuite
  ne le déduisent plus.
- **Conditions saisies dès la commande ou la facture** : en plus du mode de
  règlement, la fiche propose une liste de conditions (comptant, 30 jours fin de
  mois, 45 jours, etc.) et recalcule l'échéance depuis la date du document. La
  condition reste modifiable tant que la pièce n'est pas scellée.
- **Échéance calculée depuis la fiche client** : le délai saisi dans la fiche
  client (30, 45, 25, 40 jours…) devient la condition de règlement des pièces,
  même hors des valeurs courantes. Changer ce délai met à jour les brouillons
  du client et leurs dates d'échéance ; un brouillon qui passe de 30 à 45 jours
  échoit désormais au bon jour, fin de mois comprise.
- **Livraison partielle lisible** : la fenêtre de livraison affiche, pour chaque
  ligne, la quantité commandée, déjà livrée, le stock disponible et la quantité
  à livrer. Un manque de stock est signalé en rouge et un bouton
  « Réapprovisionner d'abord » crée la commande fournisseur liée. Une quantité
  supérieure au reliquat est refusée. Deux lignes du même article gardent leurs
  reliquats séparés : le chaînage se fait par ligne d'origine, pas par code
  article.
- **Résumé des conditions dans le parcours** : l'étape « Saisie » rappelle la
  condition de règlement, la validité, le mode, les remises, le port,
  l'éco-contribution et l'acompte ; les totaux de la fiche sont présentés en
  deux colonnes pour laisser visible le parcours en six étapes sur un écran
  1440 × 900.
- **Réapprovisionnement lié** : depuis une commande client dont le stock est
  insuffisant, le parcours propose de générer les commandes fournisseur des
  articles manquants. Chaque commande porte le lien vers la commande client
  (`replenishment_for_id` / `replenishment_for_number`), la fiche fournisseur
  rappelle la commande d'origine, et l'étape reste « à compléter » jusqu'à la
  validation du bon de réception.
- Antériorité de la chaîne : chaque pièce transformée affiche, **avant le
  détail des lignes**, un bloc « Transféré de » qui reprend **toute**
  l'antériorité — devis, commande, bon de livraison, facture, avoir — avec,
  pour chaque pièce antérieure, son type, son numéro, sa date et son montant
  TTC. Les pièces antérieures sont cliquables dans la fiche, et le bloc figure
  à l'identique dans l'aperçu, le PDF et l'export texte. Aucune mention
  générique « document commercial » ni aucun nom de modèle n'y est ajouté.
- Dossier Éducation : un bouton dans les paramètres active un mode
  d'apprentissage où les contrôles SIRET, TVA intracommunautaire et mentions
  obligatoires restent affichés mais ne bloquent plus la validation. Tant qu'il
  est actif, une fiche client ou fournisseur et les paramètres société
  s'enregistrent aussi avec un SIRET incomplet ou une clé Luhn incorrecte, et
  ces mêmes alertes SIRET ne bloquent plus l'export Factur-X
  (encours, postdate et chronologie sont également tolérés). En mode Éducation,
  **aucune pièce n'est déposée sur une plateforme PDP** : l'envoi PDP est
  remplacé par l'envoi au formateur ou au professeur, à l'adresse enregistrée
  dans le dossier. La pièce part par e-mail avec son PDF joint lorsque le SMTP
  est configuré, sinon un brouillon est ouvert dans la messagerie avec le PDF
  prêt à joindre. Chaque pièce porte alors le filigrane « ÉDUCATION » dans
  l'aperçu et le PDF, avec un rappel en pied de page.
- Factures d'avancement : pour facturer un pourcentage ou une tranche d'un
  devis ou d'une commande (10, 20, 25, 30, 40, 50 % ou solde restant), en
  **tranche supplémentaire** ou en **avancement cumulé** (le pourcentage saisi
  est le total réalisé, seule la différence avec le déjà facturé est facturée,
  comme dans l'original). Chaque situation porte la série SIT avec un numéro
  définitif chronologique, suit la TVA exacte des lignes et ne mouvemente pas le
  stock. Le bouton « Répartir par ligne (%)… » permet de donner à chaque article
  son propre cumul, comme les champs d'EBP ; le pourcentage du document est
  alors la moyenne pondérée par les montants HT, et une ligne ne peut pas
  reculer. L'historique affiche la part facturée et le cumul. La facture finale
  ne facture que le solde non encore facturé.
- Conformité légale obligatoire sur toutes les pièces de vente et d'achat :
  identité complète du vendeur (raison sociale, adresse, SIRET, TVA, RCS,
  capital), identité du client ou fournisseur, numéro et date, désignation et
  unités des lignes, ventilation de TVA, échéance et mode de règlement,
  pénalités de retard, indemnité forfaitaire de 40 €, escompte, motif
  d'exonération et référence de la facture d'origine sur les avoirs. Un contrôle
  bloquant interdit la validation et l'export Factur-X si une mention manque ;
  un écran « Conformité » liste les pièces à compléter.
- Quatre présentations de documents (Classique, Moderne, Épuré, Compact),
  choisissables comme style d'impression par défaut pour les ventes et les
  achats dans les paramètres. Le nom du modèle n'est ni affiché sur la pièce,
  ni imprimé, et l'aperçu ne propose plus de sélecteur de modèle. Tous les
  styles portent le même bloc légal.
- **Éditeur de documents commerciaux** : un studio visuel accessible depuis les
  paramètres et la navigation (plus depuis la fiche d'un document, qui n'affiche
  plus de modèle). Il règle le nom, les deux couleurs d'accent (avec nuanciers),
  l'en-tête (bandeau, épuré ou refendu), le tableau, le pied de page (colonnes,
  encadré, ligne simple), la densité des lignes, le surtitre, la note de pied, le
  logo, l'IBAN/BIC, le bloc règlement et un cadre de signature. Un aperçu A4 en
  direct, paginé, montre exactement le PDF ; on peut enregistrer, enregistrer
  sous, appliquer par défaut aux ventes ou aux achats, supprimer une copie
  personnalisée. Les styles intégrés ne sont jamais écrasés : les enregistrer
  crée une copie `custom-…` dans le dossier.
- **Wordcraft — studio de documents** : l'espace se trouve dans l'univers
  **GEDéon**, avec Gridcraft, par « GEDéon → Wordcraft · Documents », et sert
  à écrire les documents qui ne sont pas des pièces commerciales :
  lettres, courriers, contrats de prestation ou de vente, avenants,
  attestations, relances et modèles personnalisés. Plus de trente modèles sont
  fournis, dont les envois de pièces et les neuf pièces d'un dossier d'appel
  d'offres, avec trente-sept champs de fusion (société, client, pièce, date,
  relance) qui reprennent les données du dossier. L'éditeur présente un ruban
  complet (Fichier, Accueil, Insertion, Dessin, Mise en page, Références,
  Publipostage, Révision, Affichage, Développeur) avec presse-papiers, police,
  styles, paragraphe, recherche/remplacement, sommaire et champs de fusion, des
  styles de paragraphe, le gras/italique/souligné, les couleurs, les
  alignements, les listes, l'aperçu A4 paginé avec en-tête et pied de page, le
  zoom, le plan et les statistiques. Le bouton **Ouvrir** lit un `.docx`,
  `.txt`, `.md` ou `.rtf` de l'ordinateur et l'enregistre dans la base ; une
  fenêtre permet de le rattacher à un **client ou à un fournisseur**. Les
  documents sont enregistrés dans le dossier (Ctrl+S, changement de document,
  fermeture), exportés en `.docx`, PDF, HTML, texte ou Markdown, et un `.docx`
  peut être réimporté. Si WordCraft est installé, « Ouvrir dans WordCraft » lui
  confie le `.docx` exporté ; sinon le studio intégré suffit. La mention de
  provenance et les limites sont dans `MECHANICS.md` § 27 et `CREDITS.md`.
- **GEDéon — coffre des documents** : un univers à part dans la navigation
  rassemble Wordcraft, Gridcraft et **Tous les documents** (courriers, contrats,
  classeurs et pièces validées, avec leur tiers et leur date). La recherche
  porte sur l'univers, le titre, le tiers ou le détail ; un double-clic ouvre le
  document, le classeur ou la pièce.
- **Conditions générales de vente (CGV)** : un menu dédié dans **Clients |
  Ventes** permet de rédiger les CGV (texte type de 13 articles fourni), de les
  enregistrer dans le dossier, de les rouvrir, de les **copier vers Wordcraft**
  ou de les exporter en **Word (.docx)**, et de les imprimer seules. Les jetons
  `{{societe.nom}}`, `{{societe.siret}}`, `{{societe.rcs}}`… sont remplacés par
  les paramètres société. Dans l'aperçu d'une facture ou d'un devis, la case
  **« Joindre les CGV »** ajoute les CGV en annexe, avec la même pagination et
  le même pied de page ; le réglage « joindre par défaut » est mémorisé.
- **Courriers aux clients et aux fournisseurs** : le clic droit d'une fiche
  client propose « Écrire un courrier… » (lettre simple) et celui d'un
  fournisseur propose « Demande de tarif… » et « Réclamation… ». Le courrier
  part au **premier contact** de la fiche ; l'assistant Wordcraft permet de
  choisir un autre contact. Le bouton **« Mettre à jour depuis les fiches »**
  relit le nom, l'adresse, le contact et la société, sans effacer le texte
  écrit à la main.
- Quand un devis, une commande, un bon de livraison ou une facture est créé,
  son PDF est **référencé automatiquement dans les documents joints de la
  fiche client** (onglet « Documents associés »), puis rafraîchi à la
  validation : une seule pièce jointe par document, jamais de doublon.
- Depuis l'écran **Relances**, « Ouvrir dans Wordcraft » transforme le courrier
  affiché (niveau, facture, montant, retard) en document modifiable, sans
  l'envoyer ni l'imprimer.
- Documents commerciaux redessinés : bandeau société et logo, cartes vendeur et
  client, tableau aéré, bloc récapitulatif et coordonnées de règlement, mentions
  légales en pied. Le pied de document est **fixé à la même hauteur en bas de
  chaque page**, quel que soit le nombre de lignes ; les pièces longues sont
  paginées automatiquement dans l'aperçu (navigation page précédente/suivante)
  comme dans le PDF.
- Écran d'ouverture pour choisir son dossier : liste des dossiers connus, création
  d'un dossier vierge ou de démonstration, import d'une sauvegarde EBP, retrait
  d'une entrée. Le menu du dossier et le menu de l'utilisateur permettent de se
  déconnecter et de revenir à cet écran.
- Devis : **échéance de règlement choisie sans date** (comptant, comptant à
  réception, 10/15/30/45/60 jours à réception, 30/45/60/90 jours fin de mois,
  30 jours date de facture, prélèvement SEPA à 30 jours, chèque à 30 jours),
  avec la durée et la date de validité commerciale (30 jours par défaut, bornes
  0..900 comme dans l'original). La condition figure sur le devis ; elle est
  reprise sur la facture lors de la transformation, où elle devient une date
  d'échéance calculée. Filtres des listes par type de document et par client.
- Dates de vente contrôlées : une facture, une situation, un avoir ou un
  acompte ne peut pas être postdaté de plus de 10 jours (réglage 0..365) ; une
  pièce antérieure à la dernière pièce validée de sa série exige une
  justification, sans bloquer les autres séries.
- **Calendrier de saisie** : chaque champ de date — date de la pièce,
  échéance, fin de validité d'un devis, date de règlement, date d'inventaire,
  bornes d'export FEC — porte un petit bouton calendrier. Il ouvre un mois
  navigable (flèches mois et année), avec la semaine commençant le lundi, le
  jour courant entouré en orange et le jour choisi en marine. « Aujourd'hui »
  remplit la date du jour, « Effacer » vide un champ facultatif. Au clavier,
  les flèches déplacent le curseur, Entrée choisit, Échap ferme, PageUp et
  PageDown changent de mois. Une date tapée au mauvais format est signalée en
  rouge et une date valide est normalisée en JJ/MM/AAAA à la sortie du champ :
  le calendrier évite les erreurs de frappe sans empêcher la saisie directe.
  Sur une facture, un avoir, un acompte ou un avoir d'acompte, une date
  postérieure à la postdate autorisée (10 jours après aujourd'hui par défaut)
  est refusée dès le clic ou la sortie du champ et la date précédente est
  conservée, comme le fait EBP ; un devis, une commande ou un BL restent
  libres à la saisie. À la **validation**, en revanche, la limite s'applique à
  toute pièce de vente (devis et commande compris), car `ValidateDocument`
  appelle `CheckPostDateLimit` sans filtre de sous-type.
- Facture d'acompte paramétrable depuis un devis, une commande ou une facture :
  pourcentage et/ou montant, base HT ou TTC, TVA, date, échéance et libellé.
  L'acompte validé est déduit automatiquement du net à payer et suit le devis
  lors de ses transformations.
- Exports : en-tête aux coordonnées de l'entreprise (nom, adresse, téléphone,
  e-mail, SIRET, TVA) et logo imprimé en en-tête des documents commerciaux,
  dans l'aperçu, le PDF et l'impression.
- Achats : documents fournisseurs, portail des dépenses avec import par bouton
  ou glisser-déposer et contrôle des données extraites.
- Stocks : suivi des entrées et sorties avec le bon d'origine, la quantité, le
  solde après chaque mouvement, le dépôt, le coût et la valeur ; filtres par
  article, période et sens (entrées / sorties), export CSV et contrôle du
  journal. **Seuls les bons de livraison, de retour et de réception créent un
  mouvement** : une facture, une commande ou un avoir ne modifie jamais le
  stock. Un bon de réception de 50 suivi de sa facture d'achat ne donne donc
  plus 100. Les ajustements manuels et les inventaires restent tracés à part.
  Assistant d'inventaire en trois étapes, réapprovisionnement et familles
  tarifaires.
- Contrôle de stock à la validation : la case `CheckItemStock` (active par
  défaut) refuse une facture ou un BL dont la quantité cumulée dépasse le stock
  opposable. Le stock opposable est choisi dans les paramètres de vente : réel,
  virtuel (défaut), disponible ou seuil de réapprovisionnement ; un article
  autorisant le stock négatif passe.
- **Stock virtuel et réservations** (règle lue dans l'IL d'EBP 24.1, §33 de
  `MECHANICS.md`) : chaque commande de vente, même à l'état de brouillon,
  réserve son reliquat (quantité − déjà livrée) ; chaque commande d'achat
  annonce le sien. Le stock virtuel vaut donc stock réel + réservations, et le
  contrôle en stock virtuel en tient compte : une livraison est refusée si les
  autres commandes ouvertes ont déjà réservé la marchandise. La réservation est
  rendue quand la commande est livrée en totalité, scellée, close ou supprimée ;
  supprimer un bon de livraison rend les quantités au bon de commande. Les
  colonnes « Réservé » et « Stock virtuel » sont visibles au bureau, dans les
  vues Gridcraft et dans l'interface navigateur, et la fiche article affiche le
  détail « Réservé par les commandes ouvertes ».
- Inventaires initial et périodique : saisie du stock de départ ou comptage de
  tous les articles suivis (avec recherche et comptage aveugle), calcul des
  écarts et du PUMP, validation en un écran, numéro INV conservé, historique des
  feuilles consultable avec le détail avant/après et la variation de valeur.
- Règlements : échéancier, encaissements, lettrage, remises en banque, exports
  SEPA `pain.008` / `pain.001` et relances.
- **Régler la facture** : sur toute facture ou facture d'acompte, cliente ou
  fournisseur, un bouton ouvre le règlement avec le montant, la date, le mode de
  règlement, le mode de remise (LCR, chèques, SEPA…) et l'échéance de l'effet.
  L'échéance et la remise sont conservées sur le règlement, visibles dans le
  détail et reprises sur l'échéance ouverte de la facture.
- Sections analytiques : axes (activité, site, projet…) et sections
  hiérarchisées, affectation à une pièce ou à chaque ligne, synthèse HT / TVA /
  TTC et export CSV séparé. Le FEC conserve ses 18 colonnes légales ; le projet
  analytique peut consommer le CSV ou le dossier JSON/SQLite.
- Facturation électronique : choix de la plateforme PDP de l'entreprise,
  environnement Test/Production, URL API, jeton, identifiant d'entreprise,
  profil Factur-X BASIC ou EN 16931, test de liaison et dépôt du Factur-X.
  L'export est contrôlé (SIRET, adresses, unités UNECE, ventilation de TVA,
  échéance, avoir référencé) et produit une facture `380` ou un avoir `381`.
- **Format des nombres choisi par le dossier** : **Paramètres → Format des
  nombres** propose trois listes — montants et totaux (0 à 3 décimales),
  prix unitaires (0 à 5) et quantités (0 à 5) — avec un aperçu en direct et un
  bouton « Rétablir 3 / 5 / 5 (réglage d'origine) ». Le choix est enregistré
  dans le dossier, s'applique aux listes, aux fiches, aux totaux, aux aperçus
  et aux PDF, et survit aux sauvegardes et aux exports.
- **Options & listes** : un écran central rassemble **les 16 listes de valeurs
  proposées dans les fiches** — fonctions et équipes d'intervenant, civilités et
  fonctions de contact, catégories tarifaires, formes juridiques, types et modes
  de séance, dépôts, destinations de stock, motifs de mouvement, modes de
  règlement et de remise, types d'axe analytique, modes de main d'œuvre et
  unités UNECE. On y ajoute, renomme, réordonne, retire ou rétablit une option.
  Un renommage met à jour les fiches déjà saisies (intervenant, contact, tiers,
  article, pièce…) ; une option encore utilisée ne peut pas être supprimée. La
  fiche d'un intervenant a un crayon à côté de « Fonction » et « Équipe » pour
  modifier ces deux listes sans quitter la fiche. Le même écran existe dans le
  navigateur, sous **Paramètres → Options & listes**.
- Paramètres : société, validation et numérotation, TVA, mentions légales,
  conformité RFE, **Dossier Éducation**, e-mail, Market Place, Facturation
  électronique (PDP), sauvegarde et dossiers multiples.
- Compatibilité EBP : restauration d'une **sauvegarde complète ZIP** (elle
  contient un `.bak` SQL Server), import d'une sauvegarde texte (dossier ou ZIP
  de CSV), lecture d'un raccourci `.ebp`, import d'exports CSV, base portable
  SQLite et paquet d'échange EBP.
- Restitution : aperçu facture, export PDF, export Factur-X XML, export FEC,
  exports CSV, catalogue d'impressions.
- Vues : colonnes visibles, ordre, mode de recherche par colonne, « Ne pas
  découper sur l'espace », requêtes de détail et **Ajuster les colonnes au
  contenu**. Les largeurs suivent automatiquement le titre et les valeurs ;
  une barre horizontale prend le relais pour les tableaux très larges. Faire
  glisser une séparation enregistre la mise en page de la liste dans le
  dossier (clic droit → **Enregistrer la mise en page** pour la forcer, ou
  **Ajuster les colonnes au contenu** pour revenir à l'ajustement automatique).
- Fermeture du dossier : bouton visible dans la barre latérale, icône dans
  l'en-tête, menu du dossier, menu de l'utilisateur et actions rapides. Le
  dossier est enregistré puis l'écran de connexion réapparaît.

### Corrections demandées par le propriétaire

- **Sélection multiple** : les listes Clients, Fournisseurs, Articles, Documents
  de vente, Documents d'achat, Portail des dépenses et Échéancier acceptent
  **Ctrl+clic / Maj+clic** (ou **Tout sélectionner**). Une barre indique le
  nombre de lignes et le total des montants ; elle permet de **totaliser
  plusieurs factures**, de **relancer plusieurs factures** en une lettre
  récapitulative, de changer le **statut de plusieurs tiers** (Actif / En
  sommeil / Bloqué), de mettre plusieurs articles en sommeil ou de les
  réactiver, et d'exporter la sélection en CSV. Le pied de liste affiche aussi
  le total de la sélection. Le navigateur propose les mêmes cases à cocher,
  totaux et actions groupées sur les clients, les articles et les pièces.
- **NDA et textes libres** : la fiche société porte un champ **N° NDA
  (déclaration d'activité)**, distinct du N° NOVA. Deux zones de **texte libre**
  (en-tête et pied de page des documents) accueillent par exemple une assurance
  décennale, une mention particulière ou des coordonnées d'assureur ; elles sont
  imprimées dans l'aperçu et le PDF. Le NDA figure aussi dans l'identité du
  vendeur.
- **Paramètres immédiats** : cliquer sur une autre section des paramètres
  **remplace** la page affichée ; il n'est plus nécessaire d'enregistrer pour la
  voir apparaître. Enregistrer reste nécessaire pour conserver les valeurs
  saisies.
- **Micro-entreprise sans RCS** : une fiche dont la forme juridique est
  Auto-entrepreneur, Micro-entreprise, Entreprise individuelle, Profession
  libérale (BNC) ou Association **n'affiche ni ne réclame de RCS**. L'import
  EBP ne fabrique plus « RCS ville + SIREN » à partir de l'adresse ; un ancien
  dossier de ce type est nettoyé à l'ouverture. Le contrôle des mentions ne
  demande alors ni RCS ni capital social.
- **Échéance à 10 jours à réception** : la fiche tiers propose désormais une
  **condition de règlement** explicite (en plus du délai en jours). Choisir
  « 10 jours à réception » calcule **date de la pièce + 10 jours**, et non
  « 30 jours fin de mois ». Changer la condition sur une pièce existante
  recalcule immédiatement l'échéance ; les conditions « … fin de mois » restent
  calculées selon leur propre règle.

### Enregistrer, fermer ou enchaîner

Chaque carte de référence et chaque pièce utilise le même pied de formulaire :

- **Enregistrer** sauvegarde et laisse la fiche ouverte pour continuer à la
  compléter.
- **Enregistrer et fermer** sauvegarde puis ferme la fiche.
- **Enregistrer et nouveau** sauvegarde puis ouvre aussitôt une nouvelle fiche
  vierge du même genre : un autre client, un autre fournisseur, un autre article,
  une autre gamme, une autre ligne, ou un document du même type et du même tiers.

Pour un client, un article, une gamme, un contact, une adresse, un fournisseur
d'article, une matière d'ouvrage, une ligne de document, un axe ou une section
analytique, les trois gestes sont dans le pied de la fenêtre. Sur une pièce de
vente ou d'achat, ils sont en bas de la fiche document. Le bouton « Annuler »
ferme sans enregistrer ; Ctrl+S enregistre et Ctrl+Entrée enregistre et ferme.

## Pièces à jour et correction des blocages

Quand une fiche client ou une fiche article change, les pièces **encore
modifiables** suivent automatiquement :

- le nom du client est actualisé sur toutes ses pièces ; ses conditions
  commerciales (règlement, commercial, tarif, remise, escompte) sont reprises
  sur les brouillons si elles ont changé ;
- les lignes de brouillon reprennent la désignation, l'unité, la TVA et le coût
  de l'article ; le prix suit le nouveau prix de l'article, sauf s'il avait été
  négocié à la main ;
- une facture **validée ou scellée** reste figée : son contenu est celui de son
  émission. Seul le nom du tiers, étiquette de liste, est actualisé.

La fiche d'une pièce propose **Mettre à jour depuis les fiches** : ce bouton
relit la fiche client et toutes les fiches article, prix négociés compris, et
inscrit l'opération dans l'historique. Le navigateur propose la même action.
Sur une pièce scellée, elle est refusée avec un message explicite.

Dans **Vérifier la pièce**, chaque erreur bloquante affiche un bouton
**Corriger…** qui ouvre directement le point de réglage : mentions légales,
fiche du client, paramètres société, stock, onglet Règlement. La fenêtre
**Mentions obligatoires** reprend ce bouton sur chaque contrôle en échec, avec
un accès direct à `Paramètres → Mentions légales & RFE`. En **Dossier
Éducation**, ces contrôles ne bloquent pas et les boutons de correction
bloquante sont masqués.

## Planification des sessions

La **Planification** se trouve désormais dans l'univers **Clients | Ventes**,
juste sous « Clients | Prospects » : chaque créneau appartient à un client, et
le clic droit de la fiche client propose **« Planification du client… »** qui
ouvre l'agenda déjà filtré. Elle propose un agenda hebdomadaire
(8:00–20:00) et une vue **Liste**. Chaque réservation associe :

- une date, une heure de début et une heure de fin ;
- un **client** (choisi parmi les clients actifs, en sommeil ou de nouveau
  prospect, les clients bloqués étant refusés) ;
- un **produit ou service** du catalogue, avec son prix de vente HT et sa TVA ;
- un **intervenant / formateur**, un type d'événement et un mode (présentiel,
  visio, téléphone, chez le client) ;
- un statut **Réservé / Confirmé / Réalisé / Annulé**, des notes et une quantité
  facturée, calculée par défaut sur la **durée prévue** ou sur la **durée
  réalisée** saisie (le prix restant modifiable).

Le bouton **Nouveau créneau** ouvre la fiche. Le client et le produit peuvent
être filtrés dans la barre supérieure ; la vue Liste affiche alors toutes les
réservations correspondantes, avec le montant et l'état de facturation. Un
double-clic ouvre le créneau ; le clic droit propose **Changer le statut**
(sous-menu avec Réservé, Confirmé, Réalisé, Annulé), **Marquer réalisé**,
**Facturer ce créneau** et **Supprimer**. Le statut se change donc directement
depuis l'agenda ou la liste, sans ouvrir la fiche ; un créneau déjà facturé ne
peut pas être annulé par ce menu (il faut un avoir).

Le bouton **Réserver plusieurs créneaux** (barre d'actions, en-tête de la
planification) ouvre un écran de saisie en série : le **client**, l'**article**
et l'**intervenant** sont choisis une seule fois en haut, puis un tableau permet
d'ajouter autant de lignes que nécessaire. Chaque ligne porte sa **date**, son
**heure de début**, son **heure de fin**, son **statut** (Réservé, Confirmé,
Réalisé, Annulé) et une note. Une ligne vide est ignorée ; les dates et heures
sont contrôlées, les conflits de client ou d'intervenant sont signalés avant
l'enregistrement, et toutes les lignes valides deviennent des créneaux réels en
un seul geste.

Dans la fiche du créneau, le champ **Produit / service réservé** porte un
bouton **+** (créer un article ou un service) et un crayon (modifier l'article
sélectionné). La fiche article s'ouvre par-dessus la planification ; après
l'enregistrement, le produit revient dans la liste du créneau avec son prix de
vente HT et sa TVA, sans perdre la date, le client, l'intervenant ni les notes
déjà saisis.

Les créneaux peuvent être **sélectionnés pour la facturation**. Dans l'agenda,
un clic sur un créneau le coche (coche et bordure renforcée) et un second clic
le décoche ; plusieurs créneaux de jours, de clients ou de produits différents
peuvent ainsi être réunis. La barre **Sélection pour facturation** indique le
nombre de créneaux, les heures, le montant HT et les clients concernés, puis
**Facturer la sélection** crée les factures. La vue Liste propose la même
sélection multiple : **Tout sélectionner**, ou **Ctrl+clic / Maj+clic** pour
ajouter ou retirer des lignes ; la sélection est partagée avec l'agenda. Les
créneaux déjà facturés, annulés ou rattachés à un client bloqué sont ignorés
avec leur motif, et un créneau non marqué **Réalisé** est facturé après
avertissement. La confirmation annonce le nombre de factures (une par client)
avant de continuer.

Les mêmes coches servent à **modifier plusieurs créneaux d'un coup**. Le bouton
**Modifier la sélection…** de la barre de sélection (vue Semaine, Liste ou
Période), ou l'entrée correspondante du clic droit, ouvre une fiche qui rappelle
les créneaux retenus. On y coche les champs à appliquer : **statut**,
**formateur**, **produit / service** et/ou **client**. Seuls les champs cochés
changent ; les dates, horaires, notes et quantités restent intacts, et le produit
choisi apporte son prix de vente HT. Les conflits de client ou de formateur sont
annoncés une seule fois avant l'application. Un créneau déjà facturé refuse
seulement le changement de client ou de produit (il faut d'abord un avoir) ; son
statut et son formateur restent modifiables.

### Facturer au mois ou sur une période

La vue **Période** (à côté de **Semaine** et **Liste**) sert à facturer un mois
entier ou des dates choisies :

- deux champs **Du** et **Au** acceptent une date au format **JJ/MM/AAAA** ;
  **Appliquer** valide la saisie et **Cette semaine** remet les bornes de la
  semaine affichée ;
- les boutons **Mois précédent**, **Ce mois** et **Mois suivant** règlent le
  mois civil complet en un clic ;
- la case **Uniquement les sessions réalisées**, cochée par défaut, limite la
  facturation aux sessions terminées ; décochée, elle inclut les sessions
  confirmées et réservées, avec un avertissement ;
- la table liste toutes les sessions de la période avec une case à cocher par
  ligne ; **Sélectionner la période** les coche et **Facturer la période** crée
  les factures après confirmation. Le pied indique le nombre de sessions, les
  heures, le total HT et les clients.

L'icône **Facturer les sessions** de la barre du haut ouvre l'assistant du même
nom : **Au mois** (mois et année), **Période choisie** (date de début et date de
fin), **Semaine affichée**, ou **Toutes les sessions à facturer**. L'aperçu
annonce les sessions facturables, les heures, le total HT, les clients et la
liste exacte des sessions reprises. **Sélectionner dans la vue Période** referme
l'assistant en réglant les deux dates et en cochant les sessions, pour contrôle
avant facturation. Une **facture par client** est créée : les sessions d'un
même produit (et d'un même prix) sont regroupées sur une seule ligne, avec les
dates des sessions imprimées en dessous de l'intitulé. La première facture est
ouverte ; dans la fiche document, chaque date apparaît aussi sous la ligne du
produit.

Le bouton **Facturer la sélection** facture les créneaux cochés dans l'agenda,
la liste ou la période. Les créneaux facturés reçoivent le numéro de facture,
restent consultables et ne peuvent plus être supprimés ni voir leurs date,
client, produit ou montants modifiés. Une facture encore en brouillon reste
modifiable dans la fiche document ; la supprimer libère ses créneaux. Le bouton
**Exporter** produit un CSV compatible tableur (séparateur `;`, UTF-8 avec BOM).

Deux créneaux **Réservé ou Confirmé** qui se chevauchent pour le **même client**
ou le **même intervenant** sont signalés avant l'enregistrement. L'utilisateur
peut forcer la réservation après confirmation : le conflit reste alors visible
dans l'agenda (bordure rouge pour une erreur, orange pour un avertissement). Un
créneau **réalisé** ou **annulé** ne bloque rien, comme dans l'original. Le
formulaire permet de répéter la réservation chaque semaine sur 2 à 12 semaines ;
les semaines en conflit sont ignorées et le nombre de semaines créées est
confirmé.

L'onglet **Facturation & suivi** laisse choisir ce qui alimente la quantité :
**durée prévue** (déduite des heures) ou **durée réalisée** (saisie à part). La
case « Calculer la quantité à partir de la durée choisie » la met à jour
automatiquement ; décochée, la quantité reste libre pour un forfait ou une
unité.

### Agendas externes : iCalendar, Google, Outlook, Apple

Le bouton **Synchroniser** de la planification ouvre la fenêtre **Agenda &
synchronisation**, qui couvre les formats de calendrier usuels.

**Sur Mac, le premier bloc « Calendrier sur ce Mac » règle le cas le plus
simple** : « S'abonner… » publie le planning sur une adresse locale
(`webcal://127.0.0.1:…`) et l'ouvre dans Calendrier. Après avoir confirmé
l'abonnement une fois, Calendrier relit les créneaux tout seul et suit les
changements d'horaires, les nouveaux créneaux et les annulations. « Envoyer… »
ouvre directement un fichier `.ics` dans Calendrier pour un import immédiat.

La fenêtre a été corrigée pour macOS : plus de fenêtre modale qui bloque les
sélecteurs de fichiers, sélecteurs attachés à la fenêtre Agenda elle-même, et
défilement au trackpad même quand la fenêtre est réduite (le contenu de la
fenêtre défile désormais réellement). Les erreurs d'un sélecteur ou d'un
téléchargement s'affichent au lieu de rester silencieuses.

- **iCalendar `.ics`** (RFC 5545, UTF-8) : le format commun à Google Agenda,
  Microsoft Outlook / 365, Apple Calendrier, Thunderbird et aux serveurs
  CalDAV. Chaque créneau porte un identifiant stable (UID), ce qui permet de
  réimporter un agenda sans créer de doublon.
- **CSV Google Agenda / Outlook** : colonnes `Subject`, `Start Date`,
  `Start Time`, `End Date`, `End Time`, `All Day Event`, `Description`,
  `Location`, `Private`, directement acceptées par l'assistant d'import de
  Google Agenda et par Outlook.
- **Page de liens Google Agenda `.html`** : pour chaque session, un bouton
  « Ajouter à Google Agenda » ouvre l'agenda avec l'événement déjà rempli. La
  page ne se connecte à aucun compte et ne transmet aucune donnée.
- **Adresse iCalendar publiée** : l'adresse secrète au format iCal d'un agenda
  Google, un flux Outlook ou une URL CalDAV accessible en lecture peut être
  importée directement ; le fichier est téléchargé puis fusionné par UID.
  L'adresse se saisit dans la fenêtre elle-même, sans boîte de dialogue
  supplémentaire. Si macOS ne fournit pas ses certificats à Python, la lecture
  se rabat sur les racines système puis, en dernier recours, sur une connexion
  non vérifiée **en lecture seule**, et le rapport le signale.
- **CSV de planification** : le tableau complet pour Excel ou LibreOffice.

L'import `.ics` relit les événements par leur UID : un créneau connu est mis à
jour (date, heures, statut, lieu), un créneau inconnu n'est créé que si son
client et son article sont identifiables — par les champs `X-COMPTA-PLUS-*`
d'un export Gestion Plus, ou par les noms présents dans le titre. Les récurrences
`DAILY`, `WEEKLY` et `MONTHLY` (avec `COUNT`, `UNTIL`, `INTERVAL` et `BYDAY`)
sont reprises jusqu'à 52 occurrences, les horaires UTC (`...Z`) sont convertis
dans le fuseau de Paris, et les événements hors de la plage 08:00–20:00 sont
ramenés dans l'agenda avec un avertissement. Un créneau **déjà facturé n'est
jamais modifié** : il est compté comme protégé dans le rapport.

Chaque créneau peut porter un **rappel avant le début** (minutes, heures, jours,
semaines ou mois), comme le `Reminder` d'EBP : la fiche calcule l'heure exacte
et l'export `.ics` écrit un `VALARM` que Google, Outlook et Apple affichent.
Le type « mois » est converti en minutes réelles dans le fichier, la RFC 5545
n'ayant pas d'unité de durée mensuelle. Un `VALARM` modifié dans l'agenda est
relu à l'import et met à jour le rappel sans toucher aux créneaux facturés.

Pour une synchronisation régulière sans connexion directe, le bouton
**Synchroniser un dossier partagé** écrit `gestion-plus-planning.ics` dans un
dossier Google Drive, OneDrive, Dropbox ou réseau, puis le relit et le réécrit.
L'agenda externe s'abonne à ce fichier, et les modifications faites des deux
côtés sont fusionnées à chaque synchronisation. Un dossier qui contient encore
l'ancien `compta-plus-planning.ics` est repris sans erreur, puis réécrit sous le
nom Gestion Plus. Sur Mac, l'abonnement local
décrit plus haut évite même ce détour : Calendrier actualise l'adresse servie
par Gestion Plus tant que l'application reste ouverte. Les exports et imports
ne quittent pas l'ordinateur : aucune donnée n'est envoyée à un service en
ligne.

**Limite déclarée** : Gestion Plus n'ouvre pas directement une session OAuth
Google ni un compte CalDAV avec mot de passe. Il lit en revanche une adresse
`.ics` publiée (l'adresse secrète Google, un flux Outlook ou une URL CalDAV
accessible), et la synchronisation passe aussi par le fichier `.ics` ou le
dossier partagé. Cela fonctionne avec tous les agendas cités sans identifiants
ni autorisation supplémentaire. Un connecteur CalDAV authentifié pourra être
ajouté sans changer le format des créneaux.

Les données vivent dans le dossier portable, sans SQL Server : la planification
s'ouvre donc sur Windows, macOS et Linux, et le dossier peut être copié ou
sauvegardé avec le reste de l'application.

## Suite Plus : dossiers liés entre logiciels

Un même dossier d'entreprise peut être reconnu par **Gestion Plus**, **Compta
Plus**, **Projet Plus**, **Risk Plus**, **Paie Plus**, **CRM Plus** et les
logiciels qui arriveront ensuite. L'écran **Suite Plus → Dossiers liés**
(bureau et navigateur) porte :

- un **code commun** lisible (par exemple `ATELIERDEMO-4F2A`), créé une fois et
  modifiable avec propagation aux dossiers déjà liés ;
- la liste des dossiers des autres logiciels, avec la société, le contenu
  reconnu (projets, risques, tiers, pièces), l'état et la dernière synchro ;
- les actions **Lier un dossier**, **Synchroniser**, **Synchroniser tout**,
  **Ouvrir l'emplacement** et **Délier**. Un dossier peut être un fichier JSON
  ou un répertoire ; un chemin introuvable est signalé « Introuvable » sans
  toucher aux données.

Chaque dossier dépose à côté de lui une carte JSON qui ne dépend d'aucun
serveur : `<dossier>.suite.json` pour un dossier-fichier, ou
`dossier-suite.json` dans un dossier-répertoire. Elle contient le code commun,
le nom de la société et le logiciel qui l'a écrite. Le partage facultatif des
tiers écrit un fichier par logiciel (`<dossier>.partage-gestion.json` ou
`partage-gestion.json`) ; Gestion Plus ne remplace jamais une fiche existante,
il ajoute seulement les fiches absentes. Un logiciel futur n'a donc qu'à lire
et écrire ces fichiers JSON pour rejoindre la suite, sans dépendre du code de
Gestion Plus. Le format exact, avec des exemples prêts à lire, est décrit dans
**`SUITE.md`**.

## Données et compatibilité EBP

Le dossier de travail est un fichier JSON portable, créé au premier lancement
dans `%APPDATA%\GestionPlus\dossier.json`. Aucun serveur n'est nécessaire au
quotidien. Au premier démarrage, un ancien dossier `%APPDATA%\ComptaPlus` est
repris automatiquement sans être supprimé. Si ce dossier n'est pas accessible en
écriture, l'application utilise `app/data/dossier.json` à côté du programme. Au
lancement, l'écran de choix des dossiers propose les dossiers déjà connus, la
création d'un dossier vierge ou de démonstration et l'import d'une sauvegarde
EBP ; le menu du dossier et le menu de l'utilisateur permettent de se
déconnecter pour revenir à cet écran.

Chaque carte de dossier propose **Ouvrir**, **Renommer**, **Retirer** et
**Supprimer…**. *Retirer* enlève l'entrée de la liste sans toucher au fichier
(elle ne revient plus au redémarrage). *Supprimer…* pose la question
explicitement : **« Voulez-vous aussi supprimer ce dossier de l'ordinateur ? »**
Le choix *Non, retirer seulement de la liste* ne touche pas au fichier ; le
choix *Oui, supprimer aussi de l'ordinateur* demande de taper `SUPPRIMER` et
déplace le dossier dans la **Corbeille** intégrée, d'où il peut être restauré.
La case **Effacer aussi de la Corbeille** permet l'effacement définitif en une
seule opération. Seul un dossier déjà dans la corbeille peut être effacé
définitivement, après un avertissement ; un fichier qui n'est pas un dossier
Gestion Plus valide est refusé.

### Reprendre une sauvegarde EBP

Le bouton **Chercher dans Téléchargements** retrouve directement la sauvegarde
EBP la plus récente de l'utilisateur, sans la déplacer. L'écran
**Paramètres → Compatibilité EBP** reconnaît et importe :

- la **sauvegarde complète ZIP** produite par EBP (elle contient un `.bak` SQL
  Server et des fichiers de configuration XML) : elle est restaurée dans une
  base temporaire du moteur SQL Server déjà installé par EBP, exportée, puis la
  base et ses fichiers sont supprimés ;
- la **sauvegarde en fichier texte** d'EBP (dossier ou ZIP contenant un CSV par
  table, séparateur `;`), avec clients, fournisseurs, articles, stocks, documents
  de vente et d'achat, lignes, échéances, mouvements et paramètres de société ;
- les **exports CSV de listes** (clients, fournisseurs, articles), avec détection
  automatique des colonnes usuelles ;
- un **raccourci `.ebp`**, pour lire le nom du dossier et sa version (le raccourci
  ne contient pas les données) ;
- une **base portable `.sqlite`** ou une **sauvegarde complète `.zip`** produite
  par Gestion Plus.

L'écran **Sauvegarde → Restaurer une sauvegarde (Gestion Plus ou EBP)** applique
la même reconnaissance. Une archive EBP complète, par exemple
`Sauvegarde_Oria Natura ANGERS 2027_….zip`, est routée vers la restauration EBP
et crée un nouveau dossier ; elle n'est plus refusée par le message « ce n'est
pas une sauvegarde Gestion Plus ». Une sauvegarde texte EBP est importée dans le
dossier courant après confirmation.

Le format texte EBP est celui de `DumpHelper` : en-tête de colonnes, chaînes en
Base64 UTF-8, marqueur `¤EMPTY¤`, dates `MM/dd/yyyy HH:mm:ss.fff`. Les montants
d'origine des pièces sont conservés pour l'affichage et les états.

Le byte `DocumentType` d'EBP 24.1 est traduit vers le type interne : `1` devis,
`2` facture, `3` avoir, `4` facture d'acompte, `5` avoir d'acompte, `6` bon de
livraison, `7` bon de retour, `8` commande, `9` facture rectificative (mêmes
valeurs côté achat). Sans cette traduction, un avoir importé était affiché comme
un devis d'étude et une commande comme un bon de retour. Les sous-types sans
équivalent local (rectificative, retour fournisseur) sont ramenés au type le plus
proche avec un avertissement dans le rapport d'import.

#### Sauvegarde complète ZIP avec `.bak`

Une archive EBP réelle (`Sauvegarde_…zip`) contient un ou plusieurs dossiers
identifiés par un GUID, chacun avec `$Data/*.bak` et `$Config/*.xml`. Gestion Plus
lit d'abord `$Config/backup.xml` pour identifier les applications, les bases et
la date, puis choisit le dossier **Gestion Commerciale**. La restauration :

1. vérifie que le service SQL Server de l'installation EBP répond ;
2. copie le `.bak` dans la base temporaire par une boucle locale HTTP, sans
   exposer le dossier de l'utilisateur au service ;
3. restaure une base `GP_EBP_…` avec des fichiers temporaires ;
4. exporte les tables utiles en JSON (tiers, articles, stocks, documents,
   échéances, TVA, options de société) ;
5. importe ces données dans un **nouveau dossier Gestion Plus** ;
6. supprime la base temporaire, les fichiers `.mdf`/`.ldf` et le `.bak` copié,
   puis remet l'option `xp_cmdshell` dans son état d'origine.

Le service SQL Server est utilisé uniquement comme moteur de lecture temporaire.
La base de travail de Gestion Plus reste le fichier JSON/SQLite portable, sans
SQL Server. Sur une machine sans moteur EBP, la restauration s'arrête avec un
message explicite et propose la sauvegarde texte ou Docker.

Test de cette version sur une archive réelle de 102,5 Mo (deux applications,
`.bak` Gestion Commerciale de 336,9 Mo) : ouverture de l'archive, restauration de
la base temporaire, export de 25 tables, création du dossier, puis suppression de
la base et des fichiers temporaires. Le dossier importé contenait 1 fournisseur,
1 article, la société et ses réglages, sans document de vente.

Un fichier **`.bak` seul** reste une image physique SQL Server : hors d'une
archive ZIP complète, Gestion Plus l'identifie mais ne le restaure pas
directement. Dans EBP, utilisez **Dossier → Sauvegarde / Restauration** pour
produire l'archive ZIP complète.

La **base portable SQLite** et le **paquet de compatibilité EBP** (ZIP de CSV aux
noms de colonnes EBP) sont disponibles dans le même écran. SQLite ne demande ni
serveur ni Docker et s'ouvre sur Windows, macOS et Linux ; il peut aussi être lu
par un service web ou un conteneur.

## Limites de cette version

- Deux interfaces partagent le même dossier : l'application de bureau complète
  (Windows, macOS, Linux) et une interface navigateur servie localement
  (`main.py --web` ou `webapp.py`), également empaquetée dans une image Docker.
  L'interface web couvre le tableau de bord, les tiers, les articles, les
  documents de vente et d'achat, les stocks, les règlements et les exports ;
  la planification, Wordcraft, Gridcraft, les modèles d'impression avancés et
  les restaurations EBP restent dans l'application de bureau. L'interface web
  est une adaptation fonctionnelle : elle n'est pas un rendu pixel-identique
  de la fenêtre Tkinter, qui reste la référence visuelle.
- Docker n'étant pas installé sur ce poste, le `Dockerfile` et le
  `docker-compose.yml` ont été écrits et relus mais l'image n'a pas été
  construite ici. L'auto-test web (`python webapp.py --self-test`) passe
  **19 étapes sur 19** sans conteneur, dont la liaison article ↔ client. La construction Docker reste donc à
  vérifier sur un poste équipé de Docker.
- La conformité applique les mentions obligatoires françaises générales
  (factures, avoirs, acomptes, devis, commandes, bons de livraison et pièces
  d'achat). Elle ne remplace pas un avis d'expert-comptable pour un cas
  particulier. Les mentions propres à une activité réglementée (assurance
  professionnelle, médiation de la consommation, agrément) ne sont pas saisies
  automatiquement.
- Le devis porte une condition de règlement sans date (comptant, 30 jours fin
  de mois, 30 jours à réception, etc.). La transformation en facture calcule la
  date d'échéance à partir de cette condition. La règle française « fin de
  mois » (date + N jours, puis dernier jour du mois obtenu) est une convention
  locale : elle n'a pas été lue dans l'IL d'EBP et reste marquée comme
  estimation dans `mechanics.json`.
- L'aperçu et le PDF paginent les documents longs ; le pied de page reste fixé
  en bas de chaque page. Les mentions légales qui dépassent une page sont
  reportées sur une page d'annexe, également avec le pied fixe.
- La mention de franchise en base (« TVA non applicable — article 293 B du
  CGI ») n'est imprimée qu'une fois, en gras, directement sous le tableau de
  TVA. L'en-tête, le pied de page, l'identité du vendeur et les conditions ne la
  répètent plus ; les autres motifs d'exonération (262, 283-2) restent dans les
  conditions.
- Le style d'impression reste réglable globalement dans les paramètres (quatre
  présentations et l'éditeur), mais il n'est plus nommé sur la pièce et il n'y a
  plus de choix de modèle par document ni dans l'aperçu. Le bloc « Transféré
  de » est identique sur tous les styles.
- L'éditeur de documents est un studio de modèles, pas un logiciel de PAO : il
  règle les couleurs, l'en-tête, le tableau, le pied, la densité, les textes de
  surtitre et de pied, le logo, l'IBAN/BIC, le bloc règlement et la signature.
  Les blocs obligatoires (identités, TVA, mentions légales) restent verrouillés
  pour la conformité. Les modèles personnalisés sont enregistrés dans le dossier
  et suivent sa sauvegarde ; les couleurs exactes de l'original n'ont pas pu être
  comparées puisque l'application EBP n'a jamais été lancée sur ce poste.
- Les connecteurs Yousign, Payplug, Urssaf et Chorus Pro sont représentés par
  leurs écrans et contrôles, sans échange réseau réel. L'envoi au formateur, lui,
  peut réellement expédier le PDF par SMTP lorsque le serveur, l'expéditeur et
  le mot de passe sont configurés. Le connecteur de
  facturation électronique, lui, appelle réellement l'URL API de la PDP choisie
  lorsqu'elle est configurée ; sans URL ou sans jeton, il s'arrête avec un
  message explicite et conserve le XML Factur-X pour un dépôt manuel.
- La restauration ZIP complète s'appuie sur le moteur SQL Server local de
  l'installation EBP. Le chemin Docker est prévu pour une machine sans moteur
  local, mais n'est pas encore automatisé dans cette version.
- L'OCR du portail des dépenses simule localement l'extraction à partir du fichier
  importé ou déposé.
- La planification couvre la journée de 8:00 à 20:00 et s'échange avec les
  agendas externes par iCalendar, CSV Google / Outlook, dossier partagé et, sur
  Mac, abonnement local à Calendrier. La synchronisation directe par OAuth
  Google ou CalDAV authentifié n'est pas ouverte dans cette version ; le
  fichier `.ics`, le dossier partagé et l'abonnement local couvrent Google
  Agenda, Outlook, Apple Calendrier et Thunderbird sans identifiants. Les
  créneaux restent locaux au dossier, avec une répétition hebdomadaire simple.
- Les familles d'articles gèrent deux niveaux (famille principale et
  sous-famille), comme le référentiel local. Les réglages de marge, de comptes,
  de TVA, de stock, de fournisseur et de **section analytique** sont transmis
  aux articles et peuvent être réappliqués en masse. Les taxes, territorialités
  de TVA, programmes et garanties restent réglés sur chaque fiche article ; une
  sous-famille ne transmet rien, comme dans l'IL de l'original.
- L'original n'a pas pu être exécuté pour comparer les pixels ; la feuille
  `MECHANICS.md` distingue les valeurs issues de l'étude et les estimations.
  Les méthodes citées ont été relues dans l'IL managé (jeton et RVA) ; le
  programme étant IL seul, la pseudocode native ne s'applique qu'au thunk CLR.
- Les montants de document sont calculés en 8 décimales puis arrondis au
  nombre de décimales choisi dans le dossier (3 par défaut, comme
  `AmountDecimalNumber` de l'original) ; les quantités et les prix sont
  affichés avec leur propre réglage (5 par défaut). Le choix porte sur la
  publication : les calculs internes gardent 8 décimales.
- Le PUMP suit la formule de `StockManager.UpdateNextStockMovement` : coût
  d'entrée arrondi à 5 décimales, frais d'approche ajoutés à la valeur du stock,
  puis valeur / stock réel arrondi à 5 décimales (8 si le réglage
  `UseMaxPrecisionForPump` est actif, faux par défaut), avec
  `MidpointRounding.AwayFromZero`. Un stock précédent négatif prend le coût
  unitaire de l'entrée plus les frais par unité. Voir `MECHANICS.md` §6 ter.
- Le stock virtuel ne réserve pas encore automatiquement les quantités d'une
  commande client. Les stocks réels, le PUMP et les inventaires initial /
  périodique sont, eux, tenus à jour.
- Les mouvements ne viennent que des bons de livraison, de retour et de
  réception ; les factures, commandes et avoirs ne les modifient pas. Le retour
  fournisseur n'a pas de bon dédié local : il se régularise par un ajustement
  de sortie ou un inventaire, tous deux tracés dans le journal.
- Une transformation depuis un brouillon reste possible : après l'avertissement
  **Valider le document / Annuler**, la pièce d'origine est validée avant d'être
  scellée. Si cette validation échoue (mention obligatoire, stock, postdate,
  encours), la transformation est refusée et la pièce cible n'est pas créée. La
  pièce cible, elle, reste un brouillon et n'est jamais validée par la
  transformation.
- Une pièce **déjà scellée** peut encore être validée à nouveau, y compris
  lorsqu'elle a été transférée. Cette confirmation ne rouvre pas la pièce : le
  contenu, le numéro et les montants restent figés, les contrôles de brouillon
  (stock, mentions, postdate, encours) ne la bloquent pas, et la date de
  première validation n'est pas réécrite. C'est une demande explicite du
  propriétaire, distincte des règles de scellement.
- Sur une livraison partielle, le port et l'éco-contribution sont proratisés au
  prorata des **quantités** livrées, pas au prorata des montants HT. C'est une
  convention locale, faute de règle lue dans l'IL de l'original.
- Dans la fenêtre de livraison, la colonne « Disponible ? » montre le stock de
  l'article ligne par ligne ; elle ne cumule pas deux lignes du même article.
  Le contrôle de stock exécuté à la validation du BL, lui, cumule bien les
  quantités par article et par dépôt.
- Le réapprovisionnement compare la commande au stock réel, choisit le
  fournisseur principal de l'article (à défaut le premier du dossier) et ne
  recherche pas le meilleur prix. Il ne réserve pas le stock et ne gère pas les
  reliquats d'une réception partielle.
- Créditer une facture d'avancement corrige le montant mais ne rouvre pas son
  pourcentage dans le document d'origine ; une nouvelle situation reste
  possible tant que le cumul est inférieur à 100 %.
- Les suppléments de prix par valeur d'option (par exemple « +10 € pour le
  grand format ») ne sont pas saisis sur l'axe : le prix se règle sur chaque
  déclinaison, qui est un article à part entière.
- Le connecteur PDP est générique : il envoie le XML Factur-X et ses
  métadonnées en JSON à l'URL API du contrat, avec le jeton fourni. Certaines
  PDP imposent un format ou une authentification propriétaire ; il faudra alors
  ajouter leur adaptateur dédié, sans changer la pièce Factur-X.
- L'export produit le XML Factur-X (profils BASIC ou EN 16931), pas un PDF/A-3
  avec XML embarqué. La PDP peut générer ce PDF à partir du XML transmis.
- Un `.bak` SQL Server n'est pas décodé directement (voir ci-dessus) ; les
  sauvegardes texte et les exports CSV sont le chemin d'import pris en charge.

Gestion Plus n'est pas affilié à EBP. Les marques citées appartiennent à leurs
propriétaires.


## Gridcraft, tableurs et export Excel

Gestion Plus intègre un studio de tableur inspiré de **Gridcraft**
(<https://github.com/storytold/gridcraft>, ArtCraft, licence MIT ou
Apache-2.0). C'est une réimplémentation indépendante en Python/Tkinter :
aucun code, aucune police et aucune ressource de Gridcraft n'est repris.

- Entrée **GEDéon → Gridcraft · Tableurs** : classeurs multi-feuilles,
  modèles (budget, suivi des factures, valorisation du stock, calcul de
  facture), saisie au clavier, barre de formule, ruban complet (Fichier,
  Accueil, Insertion, Dessin, Mise en page, Formules, Données, Révision,
  Affichage, Automatiser), formats monétaire, pourcentage, date, nombre et
  texte, tailles de police, gras/italique/souligné, renvoi à la ligne,
  bordures, couleurs, alignements, tri, recherche/remplacement, tableaux
  structurés, ligne de totaux, figeage de la première ligne à l'export,
  vérification des erreurs et import CSV.
- **Ouvrir un fichier de l'ordinateur** : le bouton **Ouvrir** (ou *Fichier →
  Ouvrir un fichier*) relit un classeur `.xlsx`/`.xlsm`, un `.csv` ou un `.tsv`
  et l'enregistre dans la base avec ses feuilles, ses valeurs et ses formules.
  Une fenêtre permet de nommer le classeur et de le rattacher à un **client ou
  à un fournisseur**. Les couleurs et images d'Excel ne sont pas reprises.
- **Client ou fournisseur lié** : chaque classeur peut être rattaché à un tiers
  précis, dès sa création, à l'ouverture d'un fichier ou par clic droit
  (**Lier à un client ou un fournisseur…**). Le nom du tiers apparaît dans la
  bibliothèque, dans l'en-tête du classeur et dans la recherche ; le lien suit
  les copies et la sauvegarde du dossier, et peut être retiré.
- **Base de données** : dix-huit tables sont générées depuis le dossier
  (clients, fournisseurs, articles, familles, documents clients et achats,
  lignes de documents, échéancier, règlements, remises, stocks, mouvements de
  stock, inventaires, planification, intervenants, sections et axes
  analytiques). Elles peuvent devenir un classeur Gridcraft éditable ou être
  exportées en une seule fois.
- **Données & exports** (entrée du même nom dans le menu, et bouton
  **Exporter** de chaque liste) : une fenêtre coche les bases à emporter, puis
  propose **Exporter en Excel** (un classeur `.xlsx`, une feuille par table) ou
  **Ouvrir dans Gridcraft** (un classeur éditable relié au dossier,
  actualisable depuis l'écran Gridcraft). L'export reprend **toutes les
  colonnes des fiches**, pas seulement la vue ou le filtre affiché.
- **Export Excel .xlsx** : le fichier s'ouvre dans Excel, LibreOffice Calc et
  les suites compatibles, avec les montants, quantités, dates et pourcentages
  en vraies valeurs numériques (totaux et filtres utilisables). L'interface
  navigateur propose les mêmes exports Excel pour les tiers, les articles, les
  documents, l'échéancier et **toutes les bases en une fois**. L'ancien format
  binaire `.xls` 97-2003 n'est pas produit : le `.xlsx` est le format Excel
  natif recommandé ; les exports CSV (sélection, planification, états, analytique) restent disponibles.
- Aucune dépendance Python supplémentaire : l'écriture XLSX utilise seulement
  `zipfile` et le module XML de la bibliothèque standard (`app/xlsx.py`).

## Wordcraft, Gridcraft et les appels d'offres

- **Charte graphique Wordcraft** : le bouton **Charte** du studio règle la
  police, la taille de base, la couleur d'accent, les marges, le style d'en-tête
  (bandeau comme les factures, sobre ou deux colonnes), le logo, l'en-tête, le
  sous-titre et le pied de page. La charte s'applique à l'éditeur, au PDF et au
  `.docx` (logo compris dans l'en-tête Word) ; « Appliquer à tous les documents »
  aligne l'existant. Les nouveaux documents la reprennent automatiquement.
- **Envois et transmissions** : dix modèles de courriers d'accompagnement
  couvrent chaque pièce — devis, commande, bon de livraison, facture et avoir
  côté ventes ; demande de prix, commande, réception, facture et avoir côté
  achats. La catégorie **Envois & transmissions** les regroupe.
- **Dossier d'appel d'offres (Wordcraft)** : le bouton **Dossier d'appel
  d'offres** crée en une fois neuf pièces liées au même dossier : lettre de
  soumission, acte d'engagement, mémoire technique, présentation de la société,
  références, CV des intervenants, attestations, bordereau des prix et planning.
  L'onglet **Appels d'offres** de la bibliothèque les regroupe ; un clic ouvre
  la liste des pièces du dossier, et **Exporter le dossier (PDF)** écrit toutes
  les pièces et une checklist dans un dossier du disque. Les boutons **Classeur
  Gridcraft** et **Présentation Deckcraft** créent, depuis le même dossier, le
  classeur de suivi et la présentation de soutenance.
- **Dossier d'appel d'offres (Gridcraft)** : le modèle de classeur du même nom
  réunit la checklist des pièces, le mémoire technique, les références, le
  bordereau des prix avec formules et le planning prévisionnel. Il est
  accessible par **Accueil → Modèles → Dossier AO** ou par la galerie de
  modèles.

## Deckcraft, présentations et diaporamas

Gestion Plus intègre un studio de présentations inspiré de **Deckcraft**
(<https://github.com/storytold/deckcraft>, ArtCraft, licence MIT ou
Apache-2.0). C'est une réimplémentation indépendante en Python/Tkinter : aucun
code, aucune police et aucune ressource de Deckcraft n'est repris.

- Entrée **GEDéon → Deckcraft · Présentations** : bibliothèque de
  présentations, six modèles (commercial, pitch investisseurs, réunion,
  formation, réponse à appel d'offres, bilan annuel) et six dispositions
  (titre, titre et puces, deux colonnes, chiffres clés, citation, section).
- Six thèmes de couleurs et de polices, aperçu 16:9 en direct, notes du
  présentateur, ajout, duplication et suppression de diapositives.
- **Diaporama plein écran** : flèches, espace et clic avancent, Échap quitte.
- **Export PDF** au format 16:9 et **export PowerPoint `.pptx`** avec les
  textes, couleurs et thèmes ; le fichier s'ouvre dans PowerPoint,
  LibreOffice Impress et les suites compatibles.

