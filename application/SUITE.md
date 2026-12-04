# Suite Plus — contrat des dossiers liés

Ce document décrit le petit format JSON qui relie le même dossier d'entreprise
entre Gestion Plus, Compta Plus, Projet Plus, Risk Plus, Paie Plus, CRM Plus et
les logiciels qui arriveront. Aucun serveur, aucune base de données et aucune
dépendance à Gestion Plus ne sont nécessaires : trois fichiers JSON suffisent.

## 1. Le code commun

Un dossier de la suite porte un code court, en majuscules, formé de lettres,
de chiffres et de tirets (3 à 40 caractères). Exemple : `ATELIERDEMO-4F2A`.

Ce code est l'identité du dossier. Tous les logiciels de la suite doivent
écrire **le même code** pour le même dossier d'entreprise. Gestion Plus le
génère à partir du nom de la société, puis le conserve ; il peut être changé
dans **Suite Plus → Dossiers liés → Changer…**, et le changement est propagé
aux cartes des dossiers liés.

## 2. La carte du dossier

À côté de chaque dossier, le logiciel dépose une carte :

- pour un dossier-fichier `C:\...\dossier.json`, la carte est
  `C:\...\dossier.suite.json` ;
- pour un dossier-répertoire `C:\...\Projet Plus`, la carte est
  `C:\...\Projet Plus\dossier-suite.json`.

```json
{
  "format": "suite-plus-dossier",
  "version": 1,
  "code": "ATELIERDEMO-4F2A",
  "label": "Atelier Démonstration",
  "company": "Atelier Démonstration",
  "software": "Projet Plus",
  "software_key": "projet",
  "dossier_path": "C:\\...\\Projet Plus",
  "updated_at": "2026-12-04T10:30:00"
}
```

Seul le champ `code` est indispensable à la reconnaissance. Un logiciel qui
rejoint la suite peut :

1. lire la carte d'un dossier voisin ;
2. adopter son `code` (ou en créer un et l'écrire dans sa propre carte) ;
3. écrire sa propre carte avec le même `code`.

Gestion Plus refuse d'écraser un fichier de carte qui n'est pas du JSON. Il ne
modifie jamais les autres fichiers du dossier.

## 3. Le partage facultatif des tiers

Pour que les clients et fournisseurs soient reconnus dans plusieurs logiciels,
chacun écrit **son propre** fichier de partage, à côté de la carte :

- dossier-fichier : `dossier.partage-gestion.json`,
  `dossier.partage-projet.json`, etc. ;
- dossier-répertoire : `partage-gestion.json`, `partage-projet.json`, etc.

```json
{
  "format": "suite-plus-partage",
  "version": 1,
  "code": "ATELIERDEMO-4F2A",
  "company": "Atelier Démonstration",
  "software": "Gestion Plus",
  "generated_at": "2026-12-04T10:30:00",
  "partners": [
    {
      "id": "CLI001",
      "name": "Atelier Brique",
      "kind": "customer",
      "city": "Nantes",
      "zip": "44000",
      "country": "France",
      "address1": "12 rue des Olivettes",
      "address2": "",
      "email": "contact@atelier-brique.example",
      "phone": "02 40 00 00 00",
      "mobile": "",
      "website": "",
      "siret": "12345678900012",
      "vat_number": "FR12345678900",
      "source_software": "Gestion Plus"
    }
  ]
}
```

Règles de reprise, côté Gestion Plus :

- un partage n'est lu que si son `code` est vide ou égal au code commun ;
- une fiche est reconnue par son `id` puis par son `name` et son `kind` ;
- une fiche déjà présente n'est **jamais** remplacée ;
- seules les fiches absentes sont ajoutées ;
- un SIRET qui n'a pas 14 chiffres est ignoré, pour que la fiche puisse être
  enregistrée sans être refusée ;
- `kind` vaut `customer` ou `supplier`.

Un logiciel futur peut publier ses propres tiers dans son fichier
`partage-<logiciel>.json` ; Gestion Plus les reprendra à la synchronisation
suivante, sans écraser les siens.

## 4. Ce que fait Gestion Plus

- **Lier un dossier** : choisit le logiciel, le fichier ou le répertoire du
  dossier de l'autre logiciel, écrit la carte commune et synchronise.
- **Synchroniser** : réécrit la carte, publie le partage Gestion Plus, reprend
  les fiches absentes des autres partages. Un dossier introuvable est signalé
  « Introuvable » sans rien créer.
- **Changer le code** : met à jour la carte du dossier courant et celles des
  dossiers liés, sans toucher aux données métier.
- **Délier** : retire le lien de Gestion Plus. La carte et les fichiers de
  partage restent sur le disque pour les autres logiciels.

Les états affichés sont : **Lié** (carte au même code), **Carte à créer**
(le dossier existe mais n'a pas encore de carte), **Autre code** (la carte
porte un autre code ; il faut l'adopter ou choisir un autre dossier),
**Introuvable** (le chemin a disparu).
