mod ai;
mod app;
mod data;
mod date;
mod ecosystem;
mod json;
mod mcp;
mod mcp_server;
mod model;
mod pages;
mod selftest;
mod theme;
#[cfg(not(target_arch = "wasm32"))]
mod updates;
#[cfg(target_arch = "wasm32")]
mod browser;
mod widgets;

use app::RiskApp;
use std::path::PathBuf;

/// The R+ app mark, embedded so the window shows it even before install.
fn load_icon() -> Option<eframe::egui::IconData> {
    let bytes = include_bytes!("../assets/icon.png");
    let decoder = png::Decoder::new(std::io::Cursor::new(bytes.as_slice()));
    let mut reader = decoder.read_info().ok()?;
    let mut buf = vec![0; reader.output_buffer_size()?];
    let info = reader.next_frame(&mut buf).ok()?;
    let rgba = match info.color_type {
        png::ColorType::Rgba => buf[..info.buffer_size()].to_vec(),
        png::ColorType::Rgb => {
            let mut out = Vec::with_capacity((info.width * info.height * 4) as usize);
            for px in buf[..info.buffer_size()].chunks_exact(3) {
                out.extend_from_slice(&[px[0], px[1], px[2], 255]);
            }
            out
        }
        _ => return None,
    };
    Some(eframe::egui::IconData {
        rgba,
        width: info.width,
        height: info.height,
    })
}

#[cfg(not(target_arch = "wasm32"))]
fn main() -> eframe::Result<()> {
    let mut screenshot: Option<PathBuf> = None;
    let mut start_page = None;
    let mut start_tab: Option<usize> = None;
    let mut start_open: Option<String> = None;
    let mut selftest = false;
    let mut mcp_stdio = false;
    let mut pgi_shared: Option<String> = None;
    let mut pgi_dossier: Option<String> = None;
    let mut pgi_publish = false;
    let mut args = std::env::args().skip(1);
    while let Some(arg) = args.next() {
        if arg == "--screenshot" {
            if let Some(path) = args.next() {
                screenshot = Some(PathBuf::from(path));
            }
        } else if let Some(rest) = arg.strip_prefix("--screenshot=") {
            screenshot = Some(PathBuf::from(rest));
        } else if arg == "--page" {
            if let Some(key) = args.next() {
                start_page = model::page_from_key(&key);
            }
        } else if let Some(rest) = arg.strip_prefix("--page=") {
            start_page = model::page_from_key(rest);
        } else if arg == "--tab" {
            start_tab = args.next().and_then(|v| v.parse().ok());
        } else if arg == "--open" {
            start_open = args.next();
        } else if arg == "--pgi-shared" {
            pgi_shared = args.next();
        } else if let Some(rest) = arg.strip_prefix("--pgi-shared=") {
            pgi_shared = Some(rest.to_string());
        } else if arg == "--pgi-dossier" {
            pgi_dossier = args.next();
        } else if let Some(rest) = arg.strip_prefix("--pgi-dossier=") {
            pgi_dossier = Some(rest.to_string());
        } else if arg == "--pgi-publish" {
            pgi_publish = true;
        } else if arg == "--selftest" {
            selftest = true;
        } else if arg == "--mcp-stdio" {
            mcp_stdio = true;
        }
    }
    if selftest {
        let passed = selftest::run();
        std::process::exit(if passed { 0 } else { 1 });
    }
    if mcp_stdio {
        if let Err(e) = mcp_server::run_stdio() {
            eprintln!("Passerelle MCP (stdio) : {e}");
            std::process::exit(1);
        }
        return Ok(());
    }
    if pgi_publish {
        let reference = data::load_reference();
        let (ws, path) = data::load_workspace(&reference.questions, model::ACTION_SLOT_LIMIT);
        let save_path = path.unwrap_or_else(|| "risk_plus_workspace.json".into());
        let mut cfg = ecosystem::Config::load(&save_path);
        if let Some(shared) = pgi_shared {
            if !shared.trim().is_empty() {
                cfg.shared_dir = shared;
            }
        }
        match ecosystem::publish(&ws, &cfg, &reference) {
            Ok(path) => {
                println!("Dossier PGI Plus publié : {}", path.display());
                return Ok(());
            }
            Err(e) => {
                eprintln!("Publication PGI Plus impossible : {e}");
                std::process::exit(1);
            }
        }
    }

    let mut viewport = eframe::egui::ViewportBuilder::default()
        .with_inner_size([1440.0, 900.0])
        .with_min_inner_size([860.0, 600.0])
        .with_title("Risk Plus 3.2 — Diagnostic qualité, risques, DUERP et ChatGPT");
    if let Some(icon) = load_icon() {
        viewport = viewport.with_icon(std::sync::Arc::new(icon));
    }
    if screenshot.is_some() {
        // Open without stealing focus; keep drawing so the picture is complete.
        viewport = viewport.with_active(false);
        #[cfg(target_os = "windows")]
        {
            viewport = viewport.with_window_level(eframe::egui::viewport::WindowLevel::AlwaysOnBottom);
        }
    }

    let options = eframe::NativeOptions {
        viewport,
        vsync: false,
        ..Default::default()
    };
    let shot = screenshot;
    eframe::run_native(
        "Risk Plus",
        options,
        Box::new(move |cc| {
            Ok(Box::new(RiskApp::new(
                cc,
                shot.clone(),
                start_page,
                start_tab,
                start_open.clone(),
                pgi_shared.clone(),
                pgi_dossier.clone(),
            )))
        }),
    )
}
