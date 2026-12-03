# Compta Plus

Compta Plus est une application de gestion commerciale pour les clients, les devis, les factures et les stocks. Les dossiers de travail sont conservés localement.

## Installation

Les fichiers d’installation sont disponibles dans l’onglet **Releases** du dépôt.

- **Windows 64 bits**. Ouvrir `ComptaPlus-Windows-Setup.exe`.
- **Mac Intel ou Apple Silicon**. Ouvrir `ComptaPlus-macOS.dmg`, puis `Installer Compta Plus.pkg` dans le disque monté.
- **Chromebook 64 bits**. Activer l’environnement de développement Linux dans les paramètres de ChromeOS, puis ouvrir `ComptaPlus-Chromebook-Autonome.deb` dans l’application Fichiers.

Les installateurs Windows et macOS sont non signés. Les dossiers de facturation sont à importer séparément.

## Recevoir les nouvelles versions

Sur [GitHub](https://github.com/AliceSavry/PGI-Plus), connectez-vous et choisissez **Watch → Custom → Releases**. Après une notification, téléchargez et ouvrez l’installateur de votre appareil depuis la [dernière version](https://github.com/AliceSavry/PGI-Plus/releases/latest).

## Publication

Un envoi sur `main` qui modifie l’application ou les scripts d’installation déclenche la construction de Windows, macOS et Chromebook. GitHub publie une nouvelle version quand les trois constructions réussissent. Vous pouvez aussi lancer **Publier les installateurs** dans l’onglet **Actions**.

Pour publier la page de téléchargement, ouvrez **Settings → Pages**, choisissez **Deploy from a branch**, puis `main` et `/docs`. Les boutons de [la page](docs/index.html) pointent vers la dernière version, donc leurs adresses ne changent pas après une mise à jour.

## Code source

L’application se trouve dans le dossier [application](application). Elle peut être lancée avec `python main.py` depuis ce dossier, avec Python 3.10 ou plus récent et Tkinter.

Consulter le [guide du projet](application/README.md) et les [crédits](application/CREDITS.md).
