mod app;
#[path = "../../../compta-plus/native/src/platform_fs.rs"]
mod platform_fs;
#[cfg(target_arch = "wasm32")]
mod browser;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/json.rs"]
mod json;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/updates.rs"]
mod updates;
mod detail;
mod modals;
mod model;
mod office;
mod screens;
mod store;
mod theme;
mod trust;
mod workshops;

use app::App;
use std::path::PathBuf;

#[cfg(not(target_arch = "wasm32"))]
fn main() -> eframe::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    if args.iter().any(|a| a == "--version") {
        println!("GED&ON Plus {}", env!("CARGO_PKG_VERSION"));
        return Ok(());
    }
    if args.iter().any(|a| a == "--trust-info") {
        print!("{}", trust::report());
        return Ok(());
    }
    if args.iter().any(|a| a == "--storage-info") {
        let info = store::data_root_info();
        println!("Dossier de données : {}", info.path.display());
        println!(
            "Dossier standard : {}",
            store::preferred_data_root().display()
        );
        if info.fallback {
            println!("Stockage portable : oui");
            if let Some(reason) = &info.reason {
                println!("Motif : {reason}");
            }
        } else {
            println!("Stockage portable : non");
        }
        return Ok(());
    }
    let screenshot_path = args
        .iter()
        .position(|a| a == "--screenshot")
        .and_then(|i| args.get(i + 1))
        .map(PathBuf::from);
    let screenshot_mode = screenshot_path.is_some();
    let screen_arg = args
        .iter()
        .position(|a| a == "--screen")
        .and_then(|i| args.get(i + 1))
        .cloned()
        .unwrap_or_else(|| "home".to_string());
    let screen = match screen_arg.as_str() {
        "library" => app::Screen::Library,
        "deposit" => app::Screen::Deposit,
        "to-classify" => app::Screen::ToClassify,
        "to-validate" => app::Screen::ToValidate,
        "deadlines" => app::Screen::Deadlines,
        "ateliers" => app::Screen::Workshops,
        "shares" => app::Screen::Shares,
        "admin" => app::Screen::Admin,
        "settings" => app::Screen::Settings,
        _ => app::Screen::Home,
    };
    let open_doc = args
        .iter()
        .position(|a| a == "--doc")
        .and_then(|i| args.get(i + 1))
        .cloned();
    let mut viewport = eframe::egui::ViewportBuilder::default()
        .with_inner_size([1440.0, 900.0])
        .with_min_inner_size([1120.0, 720.0])
        .with_title("GED&ON Plus")
        .with_resizable(true)
        .with_active(!screenshot_mode);
    if let Ok(icon) = eframe::icon_data::from_png_bytes(include_bytes!("../assets/icon.png")) {
        viewport = viewport.with_icon(std::sync::Arc::new(icon));
    }
    #[cfg(target_os = "windows")]
    {
        if screenshot_mode {
            viewport = viewport.with_window_level(eframe::egui::WindowLevel::AlwaysOnBottom);
        }
    }
    let mut options = eframe::NativeOptions {
        viewport,
        centered: true,
        vsync: true,
        ..Default::default()
    };
    #[cfg(target_os = "macos")]
    {
        if screenshot_mode {
            options.event_loop_builder = Some(Box::new(|builder| {
                use winit::platform::macos::EventLoopBuilderExtMacOS;
                builder.with_activate_ignoring_other_apps(false);
            }));
        }
    }
    eframe::run_native(
        "GED&ON Plus",
        options,
        Box::new(move |cc| {
            Ok(Box::new(App::new(
                cc,
                screenshot_path.clone(),
                screen,
                open_doc.clone(),
            )))
        }),
    )
}
