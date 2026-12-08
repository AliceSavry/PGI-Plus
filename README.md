# Gestion Plus

Gestion Plus est une application de gestion commerciale pour les clients, les devis, les factures et les stocks. Les dossiers de travail sont conservés localement.

## Installation

Les fichiers d’installation sont disponibles sur la [page de téléchargement](https://alicesavry.github.io/PGI-Plus/).

- **Windows 64 bits**. Ouvrir `GestionPlus-Windows-Setup.exe`.
- **Mac Intel ou Apple Silicon**. Ouvrir `GestionPlus-macOS.dmg`, puis `Installer Gestion Plus.pkg` dans le disque monté.
- **Chromebook 64 bits**. Activer l’environnement de développement Linux dans les paramètres de ChromeOS, puis ouvrir `GestionPlus-Chromebook-Autonome.deb` dans l’application Fichiers.

Les installateurs Windows et macOS sont non signés. Les dossiers de facturation sont à importer séparément.

## Recevoir les nouvelles versions

Gestion Plus et Risk Plus signalent les nouvelles versions et proposent le bouton **Vérifier la mise à jour**. Pour Projet Plus 1.4 sous Windows, le fichier original et les nouvelles publications sont accessibles depuis la [page de téléchargement](https://alicesavry.github.io/PGI-Plus/#projet-plus).

Sur [GitHub](https://github.com/AliceSavry/PGI-Plus), connectez-vous et choisissez **Watch → Custom → Releases**. Après une notification, téléchargez et ouvrez l’installateur de votre appareil depuis la [dernière version](https://github.com/AliceSavry/PGI-Plus/releases/latest).

## Publication

Un envoi sur `main` qui modifie l’application ou les scripts d’installation déclenche la construction de Windows, macOS et Chromebook. GitHub publie une nouvelle version quand les trois constructions réussissent. Vous pouvez aussi lancer **Publier les installateurs** dans l’onglet **Actions**.

GitHub Pages publie [la page d’accueil](index.html) depuis la racine de `main`. Ses boutons pointent vers la dernière version et gardent la même adresse après une mise à jour.

## Code source

L’application se trouve dans le dossier [application](application). Elle peut être lancée avec `python main.py` depuis ce dossier, avec Python 3.10 ou plus récent et Tkinter.

Consulter le [guide du projet](application/README.md) et les [crédits](application/CREDITS.md).
