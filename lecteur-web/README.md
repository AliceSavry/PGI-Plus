# Lecteur web local · Solution Plus V2

Le navigateur n’héberge ni dossiers, ni écritures, ni pièces. Un serveur Python local écrit dans le dossier que vous choisissez. Il n’écoute que sur cet ordinateur. Les données y resteront si vous changez de navigateur.

1. Téléchargez et décompressez l’archive **Solution-Plus-V2-Lecteur-web.zip** de la publication officielle. Ce paquet contient les éditeurs et le lecteur PDF : aucun téléchargement de ressources n’est nécessaire au premier démarrage.
2. Préparez Python 3.10+ sur macOS/Linux (pour Chromebook, dans l’environnement Linux ; sous Windows, utilisez WSL2 déjà préparé). Ouvrez un terminal à la racine du dossier extrait.
3. Lancez `python3 lecteur-web/ouvrir.py "$HOME/Documents/Solution Plus - Données Web"`, ou choisissez un autre dossier local. Dans le navigateur, ouvrez **http://localhost:8795**. Sous Windows/WSL2, utilisez un dossier dans le système de fichiers Linux, pas un partage Windows.
4. Si vous avez téléchargé le ZIP **des sources** au lieu du paquet Lecteur web, préparez d’abord les ressources : `python3 scripts/installer-ressources.py` (Internet nécessaire pour cette préparation uniquement).

Pour une épreuve hors connexion, testez au préalable le lancement et l’ouverture des documents avec le profil de l’élève et le réseau coupé. Relevé mail, agendas distants et liens externes ne fonctionnent pas hors ligne.

Sauvegardez le répertoire lorsque Solution Plus est arrêté, ou par une sauvegarde cohérente de la base et des pièces. Ne pointez pas deux serveurs vers la même base. Si vous avez choisi un coffre GED séparé, sauvegardez-le aussi.
