use std::cell::RefCell;
use wasm_bindgen::prelude::*;
use eframe::egui;
use crate::{data::{self, Question, Workspace}, model, RiskApp};

const KEY: &str = "riskplus.web.v3";
const LEGACY_KEY: &str = "riskplus.web.v2";

thread_local! {
    static RUNNER: eframe::WebRunner = eframe::WebRunner::new();
    static CONTEXT: RefCell<Option<egui::Context>> = const { RefCell::new(None) };
    static FILE: RefCell<Option<String>> = const { RefCell::new(None) };
    static COMMAND: RefCell<Option<String>> = const { RefCell::new(None) };
}

#[wasm_bindgen]
extern "C" {
    #[wasm_bindgen(js_namespace = RiskPlusPlatform, js_name = chooseFile)]
    pub(crate) fn choose_file();
    #[wasm_bindgen(js_namespace = RiskPlusPlatform, js_name = checkUpdate)]
    pub(crate) fn check_update();
    #[wasm_bindgen(catch, js_namespace = RiskPlusPlatform, js_name = download)]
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

fn read(questions: &[Question]) -> Result<Option<Workspace>, String> {
    let store = storage()?;
    for key in [KEY, LEGACY_KEY] {
        let saved = store.get_item(key).map_err(|_| "Lecture du stockage impossible.")?;
        if let Some(text) = saved {
            return data::parse_backup(&text, questions).map(Some);
        }
    }
    Ok(None)
}

pub(crate) fn load(questions: &[Question]) -> (Workspace, Option<String>) {
    let ws = read(questions).expect("storage checked before creating app")
        .unwrap_or_else(|| data::demo_workspace(questions, model::ACTION_SLOT_LIMIT));
    (ws, Some("Sur cet appareil".into()))
}

pub(crate) fn save(workspace: &Workspace) -> Result<u64, String> {
    let text = crate::json::write(&data::workspace_to_json(workspace), false);
    storage()?.set_item(KEY, &text)
        .map_err(|_| "Stockage local plein ou inaccessible. Exportez une copie sur votre appareil.")?;
    Ok(text.len() as u64)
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
pub fn open_file(text: String) -> Result<(), JsValue> {
    if text.len() as u64 > data::MAX_BACKUP_SIZE {
        return Err(JsValue::from_str("Ce fichier dépasse 16 Mo."));
    }
    FILE.with(|slot| *slot.borrow_mut() = Some(text));
    wake();
    Ok(())
}

pub(crate) fn dispatch(app: &mut RiskApp) {
    if let Some(action) = COMMAND.with(|slot| slot.borrow_mut().take()) {
        match action.as_str() {
            "backup" => app.save_copy(),
            "save" if app.dirty => app.now_save(),
            action => if let Some(page) = model::page_from_key(action) { app.page = page; },
        }
    }
    if let Some(text) = FILE.with(|slot| slot.borrow_mut().take()) {
        app.offer_restore(&text);
    }
}

#[wasm_bindgen]
pub async fn start(canvas: web_sys::HtmlCanvasElement) -> Result<(), JsValue> {
    read(&data::load_reference().questions).map_err(|message| JsValue::from_str(&message))?;
    let runner = RUNNER.with(Clone::clone);
    runner.start(canvas, eframe::WebOptions::default(), Box::new(|cc| {
        CONTEXT.with(|context| *context.borrow_mut() = Some(cc.egui_ctx.clone()));
        Ok(Box::new(RiskApp::new(cc, None, None, None, None, None, None)))
    })).await
}
