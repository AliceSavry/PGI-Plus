# Lecteur web local · Solution Plus V2

Le navigateur n’héberge ni dossiers, ni écritures, ni pièces. Un serveur Python local écrit dans le dossier que vous choisissez. Il n’écoute que sur cet ordinateur. Les données y resteront si vous changez de navigateur.

1. Téléchargez les **sources V2** et décompressez l’archive.
2. Installez Python 3.10+ sur macOS/Linux (pour Chromebook, dans l’environnement Linux ; sous Windows, utilisez WSL2).
3. Dans les sources, lancez `python3 scripts/installer-ressources.py`.
4. Sur macOS/Linux, lancez par exemple `python3 lecteur-web/ouvrir.py "$HOME/Documents/Solution Plus - Données Web"`. Sur Windows/WSL2, utilisez un dossier Linux dédié et ouvrez **http://localhost:8795** dans votre navigateur Windows si nécessaire.

Sauvegardez ce répertoire lorsque Solution Plus est arrêté, ou par une sauvegarde cohérente de la base et des pièces. Ne pointez pas deux serveurs vers la même base. Si vous avez choisi un coffre GED séparé, sauvegardez-le aussi.
