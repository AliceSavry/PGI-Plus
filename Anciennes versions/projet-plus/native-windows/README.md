# Projet Plus — aperçu natif pour Windows

L’exécutable autonome s’ouvre sur Windows 64 bits. Dans **Réglages → Installation**, vous pouvez créer un raccourci « Projet Plus - Aperçu natif » pour l’utilisateur courant. Le raccourci ouvre l’exécutable à son emplacement actuel.

L’aperçu enregistre ses données dans `%APPDATA%\ProjetPlusLiquid`. Utilisez **Fichier → Exporter une copie** pour conserver un projet ou **Exporter tous les projets** pour sauvegarder le portefeuille. Les fichiers `.ppplus` s’importent dans l’aperçu. Les fichiers `.projetplus.json` de l’édition de bureau et des versions web s’ouvrent dans ces éditions.

L’aperçu public fonctionne en monoposte. Le partage réseau est désactivé.

Pour compiler sous Windows avec la chaîne MSVC, mettez `rc.exe` du SDK Windows dans le `PATH` ou indiquez son chemin dans `RC`, puis exécutez `cargo test --locked` et `cargo build --release --locked` depuis ce dossier.
