use std::path::Path;
use js_sys::{Array, Uint8Array};
use wasm_bindgen::prelude::*;
use web_sys::HtmlCanvasElement;
use crate::{app::App, platform_fs, store::Store, ui};

thread_local! {
    static RUNNER: eframe::WebRunner = eframe::WebRunner::new();
}

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = ComptaPlusPlatform)]
    fn save(entries: Array);
    #[wasm_bindgen(js_namespace = ComptaPlusPlatform)]
    fn download(name: &str, data: Uint8Array);
    #[wasm_bindgen(js_namespace = ComptaPlusPlatform)]
    fn external(url: &str);
}

#[wasm_bindgen]
pub async fn start(canvas: HtmlCanvasElement, entries: Array) -> Result<(), JsValue> {
    platform_fs::load(entries)?;
    let store = Store::open("/compta".into());
    let runner = RUNNER.with(Clone::clone);
    runner.start(canvas, eframe::WebOptions::default(), Box::new(move |cc| {
        ui::setup(&cc.egui_ctx);
        Ok(Box::new(App::new(store, None)))
    })).await
}

#[wasm_bindgen]
pub fn import_file(name: &str, data: Vec<u8>) -> Result<String, JsValue> {
    let file = Path::new(name).file_name().and_then(|part| part.to_str())
        .filter(|part| !part.contains(['\\', ':']) && *part != "." && *part != "..")
        .ok_or_else(|| JsValue::from_str("Nom de fichier invalide"))?;
    let path = Path::new("/compta/imports").join(file);
    platform_fs::write(&path, data).map_err(|error| error.to_string())?;
    persist();
    Ok(path.to_string_lossy().into_owned())
}

#[wasm_bindgen]
pub fn snapshot() -> Array { platform_fs::snapshot() }

#[wasm_bindgen]
pub fn request_save() {
    RUNNER.with(|runner| {
        if let Some(mut app) = runner.app_mut::<App>() {
            if app.dirty { app.save(); }
        }
    });
    persist();
}

pub fn persist() {
    if platform_fs::changed() { save(platform_fs::snapshot()); }
}

pub fn open_external(url: &str) -> Result<(), String> {
    if url.starts_with("https://") {
        external(url);
        return Ok(());
    }
    let path = Path::new(url);
    let bytes = platform_fs::read(path).map_err(|error| error.to_string())?;
    let name = path.file_name().and_then(|segment| segment.to_str()).unwrap_or("document");
    download(name, Uint8Array::from(bytes.as_slice()));
    Ok(())
}
