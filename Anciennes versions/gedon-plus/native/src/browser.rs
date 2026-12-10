use crate::{app::{App, PickerPurpose, Screen}, model::AppData, platform_fs as fs};
use js_sys::{Array, Uint8Array};
use std::{cell::RefCell, io::{Cursor, Read, Write}, path::{Component, Path, PathBuf}};
use wasm_bindgen::prelude::*;

const ROOT: &str = "/gedon";
const STATE: &str = "etat-gedon.json";
const MAX_DOCUMENT: usize = crate::store::MAX_DOCUMENT_MIB as usize * 1024 * 1024;
const MAX_BACKUP: usize = 64 * 1024 * 1024;
const MAX_EXPANDED: u64 = 256 * 1024 * 1024;

thread_local! {
    static RUNNER: eframe::WebRunner = eframe::WebRunner::new();
    static CONTEXT: RefCell<Option<eframe::egui::Context>> = const { RefCell::new(None) };
    static PICKER: RefCell<Option<PickerPurpose>> = const { RefCell::new(None) };
}

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = GedonPlatform)]
    fn save_changes(entries: Array);
    #[wasm_bindgen(js_namespace = GedonPlatform)]
    fn save_download(name: &str, data: Uint8Array);
    #[wasm_bindgen(js_namespace = GedonPlatform)]
    fn open_picker();
}

#[wasm_bindgen]
pub async fn start(canvas: web_sys::HtmlCanvasElement, entries: Array) -> Result<(), JsValue> {
    fs::load_at(entries, Path::new(ROOT))?;
    RUNNER.with(Clone::clone).start(canvas, eframe::WebOptions::default(), Box::new(|cc| {
        CONTEXT.with_borrow_mut(|ctx| *ctx = Some(cc.egui_ctx.clone()));
        Ok(Box::new(App::new(cc, None, Screen::Home, None)))
    })).await
}

pub fn persist() {
    let records = fs::changes_under(Path::new(ROOT));
    if records.length() > 0 { save_changes(records); }
}

pub fn choose_document(purpose: PickerPurpose) {
    PICKER.with_borrow_mut(|choice| *choice = Some(purpose));
    open_picker();
}

#[wasm_bindgen]
pub fn cancel_picker() {
    PICKER.with_borrow_mut(Option::take);
}

pub fn stage_document(name: &str, bytes: &[u8]) -> Result<PathBuf, String> {
    if bytes.len() > MAX_DOCUMENT { return Err("Ce document dépasse la limite de 32 Mo.".into()); }
    let name = Path::new(name).file_name().and_then(|part| part.to_str())
        .filter(|part| !part.contains(['\\', ':']) && *part != "." && *part != "..")
        .ok_or_else(|| "Nom de document invalide.".to_string())?;
    if !crate::store::allowed_mime(&crate::store::mime_for_name(name)) {
        return Err("Ce format de document n’est pas pris en charge.".into());
    }
    let directory = fs::temp_dir().join("imports").join(uuid::Uuid::new_v4().to_string());
    fs::create_dir_all(&directory).map_err(|error| error.to_string())?;
    let path = directory.join(name);
    fs::write(&path, bytes).map_err(|error| error.to_string())?;
    Ok(path)
}

#[wasm_bindgen]
pub fn import_document(name: &str, data: Vec<u8>) -> Result<(), JsValue> {
    let purpose = PICKER.with_borrow_mut(Option::take).unwrap_or(PickerPurpose::Deposit);
    let path = stage_document(name, &data)?;
    RUNNER.with(|runner| {
        let mut app = runner.app_mut::<App>().ok_or("Le bureau GED&ON est encore en cours d’ouverture.")?;
        app.apply_picked_file(&purpose, path);
        Ok::<(), &str>(())
    })?;
    CONTEXT.with_borrow(|ctx| {
        if let Some(ctx) = ctx { ctx.request_repaint(); }
    });
    persist();
    Ok(())
}

pub fn download_bytes(name: &str, data: &[u8]) {
    save_download(name, Uint8Array::from(data));
}

fn backup_name(path: &Path) -> bool {
    path == Path::new(STATE) || path != Path::new("bibliotheque") && path.starts_with("bibliotheque")
        && path.components().all(|segment| matches!(segment, Component::Normal(name) if name != ".staging"))
}

#[wasm_bindgen]
pub fn build_backup() -> Result<Vec<u8>, JsValue> {
    let mut zip = zip::ZipWriter::new(Cursor::new(Vec::new()));
    let entries = fs::snapshot_where(|p| p.strip_prefix(ROOT).is_ok_and(backup_name));
    let mut size = 0;
    for row in entries.iter().map(|value| Array::from(&value)) {
        let path = row.get(0).as_string().ok_or("Nom manquant dans la sauvegarde")?;
        let path = path.strip_prefix("/gedon/").ok_or("Dossier incorrect")?;
        let bytes = Uint8Array::new(&row.get(1)).to_vec();
        size += bytes.len() as u64;
        if size > MAX_EXPANDED { return Err(JsValue::from_str("Cette bibliothèque dépasse la taille maximale d’une copie web.")); }
        zip.start_file(path, zip::write::SimpleFileOptions::default().compression_method(zip::CompressionMethod::Deflated))
            .map_err(|error| error.to_string())?;
        zip.write_all(&bytes).map_err(|error| error.to_string())?;
    }
    let bytes = zip.finish().map_err(|error| error.to_string())?.into_inner();
    if bytes.len() > MAX_BACKUP { return Err(JsValue::from_str("La copie dépasse la limite de 64 Mo.")); }
    Ok(bytes)
}

#[wasm_bindgen]
pub fn parse_backup(bytes: Vec<u8>) -> Result<Array, JsValue> {
    if bytes.len() > MAX_BACKUP { return Err("La copie dépasse la limite de 64 Mo.".into()); }
    let mut zip = zip::ZipArchive::new(Cursor::new(bytes)).map_err(|error| error.to_string())?;
    let mut files = std::collections::BTreeSet::new();
    let mut remaining = MAX_EXPANDED;
    let mut state = false;
    let output = Array::new();
    if zip.len() > 16000 { return Err("La copie contient trop de fichiers.".into()); }
    for index in 0..zip.len() {
        let entry = zip.by_index(index).map_err(|error| error.to_string())?;
        let name = entry.name().to_owned();
        let path = Path::new(&name);
        if name.contains(['\\', ':']) || name.split('/').any(|part| matches!(part, "" | "." | ".."))
            || !path.components().all(|c| matches!(c, Component::Normal(_)))
            || !backup_name(path) || !entry.is_file() || !files.insert(path.to_owned()) {
            return Err("La copie contient un fichier inattendu.".into());
        }
        if entry.size() > remaining { return Err("La copie est trop volumineuse après extraction.".into()); }
        let mut data = Vec::new();
        entry.take(remaining + 1).read_to_end(&mut data).map_err(|error| error.to_string())?;
        if data.len() as u64 > remaining { return Err("La copie est trop volumineuse après extraction.".into()); }
        remaining -= data.len() as u64;
        if name == STATE {
            let parsed: AppData = serde_json::from_slice(&data).map_err(|_| "Dossier GED&ON illisible.")?;
            if parsed.tenants.is_empty() || parsed.users.is_empty() || parsed.schema_version > crate::store::SCHEMA_VERSION {
                return Err("Le dossier GED&ON utilise un format différent de cette édition.".into());
            }
            state = true;
        }
        let row = Array::new();
        row.push(&JsValue::from_str(&format!("{ROOT}/{name}")));
        row.push(&Uint8Array::from(data.as_slice()));
        output.push(&row);
    }
    if !state { return Err("Aucun dossier GED&ON dans cette copie.".into()); }
    if files.iter().any(|path| path.ancestors().skip(1).any(|parent| files.contains(parent))) {
        return Err("La copie utilise le même nom pour un fichier et un dossier.".into());
    }
    Ok(output)
}
