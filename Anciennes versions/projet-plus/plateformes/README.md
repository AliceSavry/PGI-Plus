# Projet Plus 1.9

Le code commun aux éditions Windows, Mac, Chromebook, Android et web se trouve dans [native-windows](../native-windows). Le fichier Windows inclut l’application et l’installation accessible dans **Paramètres → Installation**. Les éditions Mac et Chromebook sont fabriquées par le [lancement manuel du workflow](../../.github/workflows/projet-plus.yml).

## Construire la version web

Installez la cible Rust `wasm32-unknown-unknown` et la version de `wasm-bindgen` indiquée dans [Cargo.lock](../native-windows/Cargo.lock), puis exécutez depuis la racine du dépôt.

```sh
cargo build --manifest-path projet-plus/native-windows/Cargo.toml --locked --release --lib --target wasm32-unknown-unknown
python projet-plus/plateformes/build_web.py wasm-bindgen projet-plus/native-windows/target/wasm32-unknown-unknown/release/projet_plus_web.wasm projet-plus/web-1.4
```

Publiez `projet-plus/web-1.4/` sur GitHub Pages. Au premier lancement en ligne, le navigateur prépare l’accès hors connexion. Il conserve les dossiers sur l’appareil. La commande **Enregistrer une copie** crée un portefeuille `.ppplus` à ouvrir avec **Ouvrir une sauvegarde**. Ce bouton accepte aussi les anciens fichiers `.json` et `.projetplus.json`.

## Construire la version Android

Fabriquez d’abord la version web. Utilisez ensuite le lanceur Gradle du dépôt avec le module Android, un JDK 17 et le SDK Android 36.

```sh
risk-plus/android/gradlew -p projet-plus/plateformes/android :app:assembleRelease
```

Signez l’APK avec la clé dédiée à Projet Plus. Conservez cette clé pour les mises à jour et gardez-la en dehors des fichiers publiés.
