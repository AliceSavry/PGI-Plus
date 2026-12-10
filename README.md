**[Solution Plus V2 : démarrage, dépendances et archives](SOLUTION-PLUS.md)**

# PGI Plus

- [Gestion Plus](https://alicesavry.github.io/PGI-Plus/#telecharger) pour les clients, les devis, les factures et les stocks.
- [Projet Plus](https://alicesavry.github.io/PGI-Plus/#projet-plus) pour planifier les projets et suivre les tâches.
- [Risk Plus](https://alicesavry.github.io/PGI-Plus/#risk-plus) pour diagnostiquer la qualité, suivre les risques et préparer le DUERP.
- [Compta Plus](https://alicesavry.github.io/PGI-Plus/#compta-plus) pour la comptabilité générale et analytique.
- [GED&ON Plus](https://alicesavry.github.io/PGI-Plus/#gedon-plus) pour classer les documents et gérer leurs versions.

## Installation

Les fichiers d’installation sont disponibles sur la [page de téléchargement](https://alicesavry.github.io/PGI-Plus/).

La page présente les installateurs Windows, Mac, Chromebook et Android, ainsi que l’accès web pour iPad. Sur iPad, ouvrez le logiciel dans Safari, puis choisissez **Partager → Sur l’écran d’accueil**. Le [guide d’installation](https://alicesavry.github.io/PGI-Plus/#aide) explique les messages que Windows et macOS peuvent afficher pour les installateurs sans signature éditeur reconnue.

## Recevoir les nouvelles versions

Projet Plus, Risk Plus, Compta Plus et GED&ON Plus affichent une alerte automatique une seule fois par nouvelle version et proposent **Vérifier la mise à jour**. La page de téléchargement indique la version, la date et l’heure de publication de chaque logiciel.

## Publication

Les workflows Projet Plus, Risk Plus, Compta Plus et GED&ON Plus construisent leurs installateurs Mac et Chromebook. Les installateurs sont distribués avec les sommes SHA-256 dans les [publications GitHub](https://github.com/AliceSavry/PGI-Plus/releases). GitHub Pages publie [la page d’accueil](index.html) depuis la racine de `main`.

## Code source

Gestion Plus se trouve dans le dossier [application](application). Elle peut être lancée avec `python main.py` depuis ce dossier, avec Python 3.10 ou plus récent et Tkinter.

Consulter le [guide du projet](application/README.md) et les [crédits](application/CREDITS.md).
