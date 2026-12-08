# Compta Plus

Comptabilité générale et analytique, saisie des écritures, rapprochement bancaire, TVA et clôture. Les dossiers de démonstration sont fictifs.

Les installateurs et la version web sont disponibles sur la [page de téléchargement](https://alicesavry.github.io/PGI-Plus/#compta-plus). L’application de bureau enregistre les dossiers dans l’espace de données du compte. Dans la version web, les dossiers sont enregistrés dans le navigateur. Les boutons **Enregistrer une copie** et **Ouvrir une sauvegarde** permettent de sauvegarder et de restaurer les dossiers web au format JSON.

Lancez les contrôles du moteur avec `cargo test --locked --manifest-path compta-plus/native/Cargo.toml --bin comptaplus`. Les installateurs Mac et Chromebook sont construits par le workflow Compta Plus. L’édition web utilise le même moteur compilé en WebAssembly.
