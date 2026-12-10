# Solution Plus V2 · Épure Workspace

Cette suite réunit Planif, Gestion, Compta, Projet, Risk et GED&ON. Les dossiers de travail ne sont pas inclus.

### Démarrer en local

1. Installez Python 3.10 ou plus récent.
2. Depuis la racine : `python3 scripts/installer-ressources.py` pour télécharger et vérifier les ressources publiques des éditeurs Craft et de PDF.js.
3. Sur macOS, pour la reconnaissance de scans en local (outils en ligne de commande Xcode requis) : `swiftc -O epure/gedon-vision.swift -o epure/gedon-vision`.
4. Lancez `python3 solution_plus.py monoposte` ou ouvrez le lanceur macOS. Ouvrez ensuite l’adresse locale affichée et créez un dossier de test.

GED&ON enregistre les originaux localement après validation. Les pièces reçues rejetées sont récupérables pendant 30 jours ; la purge ne modifie pas les messages. Le rangement est prévisualisable depuis l’accueil et la bibliothèque avant confirmation.

Les sources des applications autonomes avant la V2 sont conservées sous [Anciennes versions](Anciennes%20versions/). Les modules nécessaires à la suite restent également disponibles à la racine.

### Installateurs

- Le paquet macOS ouvre sa propre fenêtre et ne requiert pas Safari ou Chrome. Les autres paquets de bureau utilisent leur navigateur local.
- [Fichiers macOS, Linux/Chromebook et Windows](https://github.com/AliceSavry/PGI-Plus/releases/tag/solution-plus-v2.0.0). Windows utilise WSL2 et Ubuntu ; ce n’est pas un EXE natif. Chromebook utilise l’environnement Linux.
- [Client Android](installateurs/Android/Solution-Plus-V2-Android.apk) : Android 8 ou plus et serveur Solution Plus joignable en HTTPS. Pas de mode hors ligne sur Android.
- [Lecteur web](lecteur-web/README.md) : le dossier de données est choisi au lancement et reste local.
