use std::cell::RefCell;
use std::path::Path;
use wasm_bindgen::prelude::*;
use wasm_bindgen::JsCast;
use wasm_bindgen_futures::JsFuture;

use crate::{model::*, App, MenuAction, View};

const KEY: &str = "projet-plus-1-4-dossiers";
type Portfolio = (Vec<Workspace>, usize, Appearance, Install, Vec<Person>, GestionDb);

thread_local! {
    static RUNNER: eframe::WebRunner = eframe::WebRunner::new();
    static CONTEXT: RefCell<Option<egui::Context>> = const { RefCell::new(None) };
    static FILE: RefCell<Option<(String, Vec<u8>)>> = const { RefCell::new(None) };
    static COMMAND: RefCell<Option<String>> = const { RefCell::new(None) };
}

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = ProjetPlusPlatform, js_name = chooseFile)]
    pub(crate) fn choose_file(pdf: bool);
    #[wasm_bindgen(js_namespace = ProjetPlusPlatform, js_name = checkUpdate)]
    pub(crate) fn check_update();
    #[wasm_bindgen(catch, js_namespace = ProjetPlusPlatform, js_name = download)]
    fn download_file(name: &str, data: &str) -> Result<(), JsValue>;
}

pub(crate) fn download(name: &str, data: &str) -> Result<(), String> {
    download_file(name, data).map_err(|error| error.as_string().unwrap_or_else(|| "Téléchargement indisponible.".into()))
}

fn storage() -> Result<web_sys::Storage, String> {
    web_sys::window().ok_or("Fenêtre indisponible.")?
        .local_storage().map_err(|_| "Stockage local inaccessible.")?
        .ok_or_else(|| "Stockage local désactivé.".into())
}

fn read_projects() -> Result<Option<Portfolio>, String> {
    let Some(stored) = storage()?.get_item(KEY).map_err(|_| "Lecture du stockage impossible.")? else { return Ok(None) };
    let pair = js_sys::JSON::parse(&stored).map_err(|_| "La sauvegarde locale est illisible.")?;
    if !js_sys::Array::is_array(&pair) { return Err("La sauvegarde locale est illisible.".into()); }
    let pair = js_sys::Array::from(&pair);
    let data = pair.get(0).as_string().ok_or("Le portefeuille est illisible.")?;
    let settings = pair.get(1).as_string().ok_or("Les paramètres sont illisibles.")?;
    let (projects, active, gestion) = deserialize_projects(&data).ok_or("Le portefeuille est illisible.")?;
    let (appearance, install, people) = load_settings(&settings).ok_or("Les paramètres sont illisibles.")?;
    Ok(Some((projects, active, appearance, install, people, gestion)))
}

pub(crate) fn load_projects() -> Portfolio {
    read_projects().expect("storage checked before creating app").unwrap_or_else(|| (
        vec![seed_workspace()], 0, Appearance::default(), Install::default(), people(), GestionDb::seed()
    ))
}

pub(crate) fn save_projects(projects: &[Workspace], active: usize, a: &Appearance, i: &Install, p: &[Person], db: &GestionDb) -> Result<(), String> {
    let record = js_sys::Array::new();
    record.push(&serialize_projects(projects, active, db).into());
    record.push(&serialize_settings(a, i, p).into());
    let json: String = js_sys::JSON::stringify(&record).map_err(|_| "Préparation de la sauvegarde impossible.")?.into();
    storage()?.set_item(KEY, &json)
        .map_err(|_| "Stockage local plein ou inaccessible. Exportez une copie sur votre appareil.".into())
}

fn wake() {
    CONTEXT.with(|context| {
        if let Some(ctx) = context.borrow().as_ref() { ctx.request_repaint(); }
    });
}

#[wasm_bindgen]
pub fn send_command(action: String) {
    COMMAND.with(|slot| *slot.borrow_mut() = Some(action));
    wake();
}

#[wasm_bindgen]
pub fn open_file(name: String, data: Vec<u8>) -> Result<(), JsValue> {
    if data.len() as u64 > crate::pdf::MAX_PDF_BYTES {
        return Err(JsValue::from_str("Ce fichier dépasse 64 Mo."));
    }
    FILE.with(|slot| *slot.borrow_mut() = Some((name, data)));
    wake();
    Ok(())
}

pub(crate) fn dispatch(app: &mut App, ctx: &egui::Context) {
    if let Some(action) = COMMAND.with(|slot| slot.borrow_mut().take()) {
        match action.as_str() {
            "backup" => app.export_all_projects(),
            "save" if app.dirty => app.save_now(),
            "new" => app.apply_action(MenuAction::NewProject),
            action => if let Some(view) = View::ALL.iter().find(|view| view.id() == action) { app.go(*view); },
        }
    }
    if let Some((name, bytes)) = FILE.with(|slot| slot.borrow_mut().take()) {
        let path = Path::new(&name);
        if path.extension().is_some_and(|ext| ext.eq_ignore_ascii_case("pdf")) {
            match crate::pdf::extract_bytes(&bytes, path.file_stem().and_then(|s| s.to_str()).unwrap_or("PDF")) {
                Ok(doc) => app.add_pdf(path, doc),
                Err(message) => app.toast(message),
            }
        } else {
            match String::from_utf8(bytes) {
                Ok(text) => app.import_text(&name, &text),
                Err(_) => app.toast("Le fichier de projet ou de texte est illisible."),
            }
        }
        if app.dirty { app.save_now(); }
    }
    if let Some(due) = app.save_due {
        ctx.request_repaint_after(due.saturating_duration_since(web_time::Instant::now()));
    }
}

pub(crate) async fn read_feed(url: &str) -> Result<String, String> {
    if !url.starts_with("https://") {
        return Err("Utilisez une adresse RSS HTTPS.".into());
    }
    let window = web_sys::window().ok_or("Fenêtre indisponible.")?;
    let body = JsFuture::from(window.fetch_with_str(url)).await
        .map_err(|_| "Le site du flux ne permet pas la lecture depuis ce navigateur.")?;
    let response: web_sys::Response = body.dyn_into().map_err(|_| "Réponse illisible.")?;
    if !response.ok() { return Err(format!("Le serveur du flux a répondu {}", response.status())); }
    let text = response.text().map_err(|_| "Flux illisible.")?;
    let data = JsFuture::from(text).await.map_err(|_| "Flux illisible.")?
        .as_string().ok_or("Flux illisible.")?;
    if data.len() > 2_000_000 { return Err("Le flux est trop volumineux.".into()); }
    Ok(data)
}

#[wasm_bindgen]
pub async fn start(canvas: web_sys::HtmlCanvasElement) -> Result<(), JsValue> {
    read_projects().map_err(|message| JsValue::from_str(&message))?;
    let runner = RUNNER.with(Clone::clone);
    runner.start(canvas, eframe::WebOptions::default(), Box::new(|cc| {
        CONTEXT.with(|context| *context.borrow_mut() = Some(cc.egui_ctx.clone()));
        Ok(Box::new(App::new(cc, None, View::Dashboard, None, None)))
    })).await
}
