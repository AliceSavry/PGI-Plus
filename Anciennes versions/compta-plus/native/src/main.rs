mod app;
mod platform_fs;
#[cfg(target_arch = "wasm32")]
mod browser;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/json.rs"]
mod json;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/updates.rs"]
mod updates;
mod demo;
mod file_picker;
mod gedon;
mod gp_dossier;
mod imports;
mod model;
mod ocr;
mod pdf;
mod plan_analytique;
mod screens;
mod store;
#[cfg(test)]
mod tests;
mod ui;
mod util;

#[cfg(not(target_arch = "wasm32"))]
use app::{App, Shot};
#[cfg(not(target_arch = "wasm32"))]
use std::path::PathBuf;

#[cfg(not(target_arch = "wasm32"))]
fn default_data_root() -> PathBuf {
    if let Some(path) = std::env::var_os("COMPTA_DATA_DIR") {
        return PathBuf::from(path);
    }
    let home = std::env::var_os("HOME").map(PathBuf::from);
    let dir = if cfg!(target_os = "windows") {
        std::env::var_os("LOCALAPPDATA").map(PathBuf::from)
    } else if cfg!(target_os = "macos") {
        home.map(|path| path.join("Library/Application Support"))
    } else {
        std::env::var_os("XDG_DATA_HOME").map(PathBuf::from)
            .or_else(|| home.map(|path| path.join(".local/share")))
    };
    dir.unwrap_or_else(|| PathBuf::from(".")).join("PGI Plus").join("Compta Plus").join("Données")
}

#[cfg(not(target_arch = "wasm32"))]
fn main() {
    let mut shot_path: Option<PathBuf> = None;
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        if a == "--screenshot" {
            if let Some(p) = args.next() {
                shot_path = Some(PathBuf::from(p));
            }
        } else if a == "--help" || a == "-h" {
            println!("Compta Plus 1.0 — comptabilité générale et analytique (PGI Plus)");
            println!("Usage : comptaplus [--screenshot <fichier.png>] [--data <dossier>]");
            println!("  --screenshot  enregistre une image de la fenêtre après ~120 images puis quitte");
            println!("  --data        dossier de données local (sinon le dossier d’application de votre compte)");
            return;
        } else if a == "--version" {
            println!("Compta Plus 1.0.0");
            return;
        } else if a == "--data" {
            if let Some(p) = args.next() {
                std::env::set_var("COMPTA_DATA_DIR", p);
            }
        }
    }
    let mut root = default_data_root();
    if shot_path.is_some() {
        root = std::env::temp_dir().join(format!("comptaplus-apercu-{}", std::process::id()));
    }
    if let Err(error) = std::fs::create_dir_all(&root) {
        eprintln!("Le dossier de données ne peut pas être ouvert : {error}");
        std::process::exit(1);
    }
    let store = store::Store::open(root);
    let shot = shot_path.map(|path| {
        let path = if path.is_absolute() {
            path
        } else {
            std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")).join(path)
        };
        Shot { path, requested: false, saved: false }
    });
    let mut viewport = eframe::egui::ViewportBuilder::default()
        .with_title("Compta Plus — PGI Plus")
        .with_inner_size([1480.0, 940.0])
        .with_min_inner_size([980.0, 680.0]);
    if let Ok(icon) = eframe::icon_data::from_png_bytes(include_bytes!("../assets/icon.png")) {
        viewport = viewport.with_icon(std::sync::Arc::new(icon));
    }
    if shot.is_some() {
        viewport = viewport.with_active(false);
        #[cfg(target_os = "windows")]
        {
            viewport = viewport.with_window_level(eframe::egui::WindowLevel::AlwaysOnBottom);
        }
    }
    let options = eframe::NativeOptions {
        viewport,
        ..Default::default()
    };
    let shot_for_app = shot;
    if let Err(e) = eframe::run_native(
        "Compta Plus — PGI Plus",
        options,
        Box::new(move |cc| {
            ui::setup(&cc.egui_ctx);
            Ok(Box::new(App::new(store, shot_for_app)))
        }),
    ) {
        eprintln!("Compta Plus n'a pas pu démarrer : {e}");
        std::process::exit(1);
    }
}
