# Dépendances et licences

## Compta Plus

MIT — voir `LICENSE`. Le code source de Compta Plus est original. Aucun code, logo,
asset graphique, schéma de base ou texte long d'EBP n'est incorporé. Le fichier fourni
comme référence est un installateur InstallAware ; il a seulement été observé pour établir
qu'il ne contenait pas la logique comptable.

## Bibliothèques Rust utilisées

| Crate | Version | Licence | Usage |
|---|---:|---|---|
| eframe | 0.31.1 | MIT OR Apache-2.0 | fenêtre et boucle native |
| egui | 0.31.1 | MIT OR Apache-2.0 | interface |
| egui_glow / glow / glutin / winit | versions verrouillées par eframe | MIT OR Apache-2.0 (winit : MIT) | rendu OpenGL et fenêtrage |
| image | 0.25.10 | MIT OR Apache-2.0 | décodage PNG/JPEG et écriture de la capture |
| flate2 | 1.1.11 | MIT OR Apache-2.0 | décompression des flux PDF pour l'aperçu |
| arboard / webbrowser | versions verrouillées | MIT OR Apache-2.0 | presse-papiers / ouverture locale |

Toutes les dépendances sont récupérées par Cargo ; `Cargo.lock` fixe les versions. Aucune
bibliothèque propriétaire, aucun SDK EBP, aucun service payant n'est requis.

## Ressources

- Polices : la police système (Segoe UI sous Windows, Helvetica/Arial sous macOS,
  DejaVuSans sous Linux) est chargée si disponible ; sinon les polices par défaut d'egui.
  Aucune police n'est redistribuée dans le dépôt.
- Images : aucune image externe. Les visuels sont dessinés par le code (formes, dégradés,
  icônes vectorielles simples). Les PDF de démonstration sont générés par le programme.
- Données : uniquement des jeux fictifs générés par `demo.rs` et des captures de test.

## Références documentaires

Les liens du cahier des charges (EBP, ANC, DGFiP, Légifrance, Net-entreprises, économie.gouv)
sont cités dans `MECHANICS.md` et `README.md`. Les règles fiscales restent soumises aux
textes officiels du millésime ; l'application ne revendique aucune certification.
