# Installer Solution Plus V2

Les paquets précompilés n’embarquent aucun dossier de travail. Le lancement écoute uniquement sur l’adresse locale et conserve les données indépendamment du programme.

- **macOS** : ouvrez le DMG et glissez l’application vers Applications. La suite s’affiche dans sa propre fenêtre, sans ouvrir de navigateur pour les écrans internes. Python 3.10+ est requis pour son moteur local. L’application a une signature locale (pas de notarisation éditeur). Les données se trouvent dans `~/Library/Application Support/Solution Plus V2`. Reconnaissance optique locale Vision incluse dans le DMG.
- **Linux / Chromebook** : sous Chromebook, activez l’environnement de développement Linux. Avec Python 3.10+, décompressez l’archive et exécutez `sh Installer.sh`. Le lanceur est ajouté au menu. Les données se trouvent dans `$XDG_DATA_HOME/solution-plus-v2` ou `~/.local/share/solution-plus-v2`.
- **Windows** : cette édition utilise WSL2 avec Ubuntu et Python 3.10+. Décompressez le ZIP, puis ouvrez les scripts `Installer-Solution-Plus-V2.cmd` et `Ouvrir-Solution-Plus-V2.cmd`. Ce n’est pas un EXE Windows natif. Sauvegardez le dossier de données Linux avant de détruire la distribution WSL2.
- **Depuis le ZIP des sources** : exécutez `sh packaging/solution-plus-v2/Demarrer-depuis-les-sources.sh` sur macOS ou Linux, ou dans WSL2 sur Windows. Au premier lancement, le script télécharge les ressources officielles et vérifie leurs empreintes. Les données sont enregistrées hors du répertoire source.

Pour utiliser un autre emplacement, lancez avec la variable d’environnement `SOLUTION_PLUS_DATA_DIR` pointant sur un répertoire local. Ne démarrez pas deux versions avec le même dossier de données.
