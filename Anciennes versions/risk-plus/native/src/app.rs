//! Application shell: pastel liquid-glass window, navigation, search, dialogs
//! and persistence. Page bodies live in `pages/`.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Layout, RichText, Sense, Stroke, StrokeKind,
    TextStyle, Ui, Vec2,
};
use std::path::PathBuf;
use web_time::Instant;

use crate::ai;
use crate::data;
use crate::data::*;
use crate::date;
use crate::ecosystem;
use crate::mcp;
use crate::mcp_server::ServerHandle;
use crate::model::{self, DocKind, Page, Tone};
use crate::theme;
use crate::theme::*;
use crate::widgets::*;

pub use crate::widgets::Btn;

pub struct Toast {
    pub message: String,
    pub at: Instant,
}

pub struct Confirm {
    pub title: String,
    pub message: String,
    pub action: ConfirmAction,
}

#[derive(Clone)]
pub enum ConfirmAction {
    DeleteRisk(i64),
    DeleteObjective(i64),
    DeleteDuerpRisk(i64),
    DeleteDossier(String),
    ResetDiagnostic,
    RestoreWorkspace,
}

pub struct ObjectiveForm {
    pub obj: Objective,
    pub is_new: bool,
}

pub struct DossierForm {
    pub name: String,
    pub kind: String,
    pub site: String,
    pub sector: String,
    pub effectif: i64,
    pub owner: String,
}

pub struct DiagnosticForm {
    pub source: usize,
    pub label: String,
    pub date_text: String,
    pub copy_risks: bool,
    pub copy_actions: bool,
}

#[derive(Clone)]
pub struct PgiSetupForm {
    pub key: String,
    pub path: String,
}

#[derive(Clone, Default)]
pub struct AuditFilter {
    pub theme: Option<usize>,
    pub status: String,
    pub query: String,
    pub todo_only: bool,
}

pub struct RiskApp {
    pub reference: Reference,
    pub ws: Workspace,
    pub page: Page,
    pub search: String,
    pub selected_question: usize,
    pub audit_filter: AuditFilter,
    pub selected_risk: Option<i64>,
    pub risk_filter: String,
    pub matrix_all: bool,
    pub duerp_tab: usize,
    pub selected_duerp: Option<i64>,
    pub duerp_filter: String,
    pub duerp_unit: Option<i64>,
    pub duerp_level: String,
    pub objective_form: Option<ObjectiveForm>,
    pub dossier_form: Option<DossierForm>,
    pub diagnostic_form: Option<DiagnosticForm>,
    /// Index of the Kanban column whose title is being renamed, and its draft.
    pub kanban_rename: Option<usize>,
    pub kanban_draft: String,
    pub kanban_focus: bool,
    pub confirm: Option<Confirm>,
    pub toast: Option<Toast>,
    pub dirty: bool,
    pub saved_at: Instant,
    pub save_path: String,
    pub workspace_bytes: u64,
    pub screenshot: Option<PathBuf>,
    pub frames: u64,
    pub screenshot_sent: bool,
    pub show_shortcuts: bool,
    pub quick_create: bool,
    pub doc_kind: DocKind,
    pub doc_preview_only: bool,
    pub close_after_save: bool,
    pub ai: ai::AiState,
    pub gateway: Option<ServerHandle>,
    pub gateway_calls: Vec<mcp::CallRecord>,
    pub gateway_test: Option<(bool, String)>,
    pub gateway_error: String,
    #[cfg(not(target_arch = "wasm32"))]
    updates: crate::updates::UpdateCheck,
    restore_path: Option<String>,
    pending_restore: Option<Workspace>,
    pub pgi: ecosystem::Config,
    pub pgi_imported: Vec<ecosystem::Incoming>,
    pub pgi_import_error: String,
    pub pgi_setup: Option<PgiSetupForm>,
    pub pgi_shared_form: Option<String>,
}

impl RiskApp {
    pub fn new(
        cc: &eframe::CreationContext<'_>,
        screenshot: Option<PathBuf>,
        start_page: Option<Page>,
        start_tab: Option<usize>,
        start_open: Option<String>,
        pgi_shared: Option<String>,
        pgi_dossier: Option<String>,
    ) -> Self {
        theme::install(&cc.egui_ctx);
        let reference = data::load_reference();
        #[cfg(not(target_arch = "wasm32"))]
        let (ws, path) = if screenshot.is_some() {
            (data::demo_workspace(&reference.questions, model::ACTION_SLOT_LIMIT), None)
        } else {
            data::load_workspace(&reference.questions, model::ACTION_SLOT_LIMIT)
        };
        #[cfg(target_arch = "wasm32")]
        let (ws, path) = crate::browser::load(&reference.questions);
        let save_path = path.unwrap_or_else(|| "risk_plus_workspace.json".into());
        let mut pgi = ecosystem::Config::load(&save_path);
        if let Some(shared) = pgi_shared {
            if !shared.trim().is_empty() {
                pgi.shared_dir = shared;
            }
        }
        let pgi_imported = ecosystem::incoming(&pgi);
        let workspace_bytes = std::fs::metadata(&save_path)
            .map(|m| m.len())
            .unwrap_or_else(|_| {
                // No file yet: report the size of the data that will be saved.
                crate::json::write(&data::workspace_to_json(&ws), true).len() as u64
            });
        let active = model::active_index(&ws);
        let selected_risk = ws.dossiers[active].state.risks.first().map(|r| r.id);
        let selected_duerp = ws.dossiers[active]
            .state
            .duerp
            .risks
            .first()
            .map(|r| r.id);
        let ai_state = ai::AiState::load(&save_path);
        let mut app = RiskApp {
            reference,
            ws,
            page: start_page.unwrap_or(Page::Dashboard),            search: String::new(),
            selected_question: 0,
            audit_filter: AuditFilter::default(),
            selected_risk,
            risk_filter: String::new(),
            matrix_all: false,
            duerp_tab: 0,
            selected_duerp,
            duerp_filter: String::new(),
            duerp_unit: None,
            duerp_level: String::new(),
            objective_form: None,
            dossier_form: None,
            diagnostic_form: None,
            kanban_rename: None,
            kanban_draft: String::new(),
            kanban_focus: false,
            confirm: None,
            toast: None,
            dirty: false,
            saved_at: Instant::now(),
            save_path,
            workspace_bytes,
            screenshot,
            frames: 0,
            screenshot_sent: false,
            show_shortcuts: false,
            quick_create: false,
            doc_kind: DocKind::Rapport,
            doc_preview_only: false,
            close_after_save: false,
            ai: ai_state,
            gateway: None,
            gateway_calls: Vec::new(),
            gateway_test: None,
            gateway_error: String::new(),
            restore_path: None,
            pending_restore: None,
            #[cfg(not(target_arch = "wasm32"))]
            updates: crate::updates::UpdateCheck::new(crate::updates::Channel {
                product: "Risk Plus", prefix: "risk-plus-v",
                asset: if cfg!(windows) { "RiskPlus-Windows-Setup.exe" } else if cfg!(target_os = "macos") {
                    "RiskPlus-macOS.dmg"
                } else if cfg!(target_arch = "aarch64") { "RiskPlus-Chromebook-arm64.deb" } else { "RiskPlus-Chromebook-amd64.deb" },
                download: "https://alicesavry.github.io/PGI-Plus/#risk-plus",
            }, data::workspace_fallback_path().with_file_name("derniere-version-signalee.txt")),
            pgi,
            pgi_imported,
            pgi_import_error: String::new(),
            pgi_setup: None,
            pgi_shared_form: None,
        };
        if let Some(id) = pgi_dossier {
            if let Some(i) = app.ws.dossiers.iter().position(|d| d.id == id) {
                app.ws.active = app.ws.dossiers[i].id.clone();
                app.selected_risk = app.ws.dossiers[i].state.risks.first().map(|r| r.id);
                app.selected_duerp = app.ws.dossiers[i].state.duerp.risks.first().map(|r| r.id);
            }
        }
        if let Some(tab) = start_tab {
            app.duerp_tab = tab.min(3);
        }
        if let Some(open) = start_open.as_deref() {
            match open {
                "objective" => {
                    if let Some(obj) = app.state().objectives.first().cloned() {
                        app.page = Page::Objectives;
                        app.objective_form = Some(ObjectiveForm { obj, is_new: false });
                    }
                }
                "dossier" => {
                    app.page = Page::Dossiers;
                    app.dossier_form = Some(DossierForm {
                        name: String::new(),
                        kind: "entreprise".into(),
                        site: String::new(),
                        sector: String::new(),
                        effectif: 0,
                        owner: String::new(),
                    });
                }
                "switch" => {
                    app.page = Page::Dossiers;
                    cc.egui_ctx
                        .memory_mut(|m| m.toggle_popup(egui::Id::new("dossier_switch_popup")));
                }
                "rename" => {
                    app.page = Page::Kanban;
                    app.kanban_rename = Some(0);
                    app.kanban_draft = app.ws.kanban.label(0).to_string();
                    app.kanban_focus = true;
                }
                "diagnostic" => {
                    app.page = Page::Dossiers;
                    app.open_diagnostic_form();
                }
                "note" => {
                    app.page = Page::Documents;
                    app.doc_kind = DocKind::Note;
                }
                "quick" => {
                    app.quick_create = true;
                }
                "pgi-switch" => {
                    app.page = Page::Ecosystem;
                    cc.egui_ctx
                        .memory_mut(|m| m.toggle_popup(egui::Id::new("pgi_switch_popup")));
                }
                "pgi-shared" => {
                    app.page = Page::Ecosystem;
                    app.pgi_shared_form = Some(app.pgi.shared_dir.clone());
                }
                other if other.starts_with("pgi-connect:") => {
                    app.page = Page::Ecosystem;
                    app.pgi_setup = Some(PgiSetupForm {
                        key: other["pgi-connect:".len()..].to_string(),
                        path: String::new(),
                    });
                }
                other if other.starts_with("search:") => {
                    app.search = other["search:".len()..].to_string();
                }
                _ => {}
            }
        }
        #[cfg(not(target_arch = "wasm32"))]
        if app.ai.config.auto_start && app.screenshot.is_none() {
            app.start_gateway();
        }
        app
    }

    // -------------------------------------------------------------- helpers

    pub fn state(&self) -> &State {
        model::active_state(&self.ws)
    }

    pub fn state_mut(&mut self) -> &mut State {
        model::active_state_mut(&mut self.ws)
    }

    pub fn dossier(&self) -> &Dossier {
        model::active_dossier(&self.ws)
    }

    pub fn now_save(&mut self) {
        if self.screenshot.is_some() {
            return;
        }
        let result = self.persist_workspace(&self.ws);
        match result {
            Ok((path, bytes)) => {
                self.save_path = path;
                self.workspace_bytes = bytes;
                self.saved_at = Instant::now();
                self.dirty = false;
                if self.pgi.auto_publish {
                    let _ = ecosystem::publish(&self.ws, &self.pgi, &self.reference);
                }
            }
            Err(error) => {
                self.saved_at = Instant::now();
                self.toast(format!("Sauvegarde impossible : {error}"));
            }
        }
    }

    fn persist_workspace(&self, workspace: &Workspace) -> Result<(String, u64), String> {
        #[cfg(target_arch = "wasm32")]
        return crate::browser::save(workspace).map(|size| ("Sur cet appareil".into(), size));
        #[cfg(not(target_arch = "wasm32"))]
        return data::save_workspace(workspace).map(|path| {
            let bytes = std::fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
            (path.display().to_string(), bytes)
        });
    }

    pub fn save_copy(&mut self) {
        let text = crate::json::write(&data::workspace_to_json(&self.ws), true);
        match self.write_export("risk-plus-sauvegarde.json", &text) {
            Ok(path) => self.toast(format!("Copie enregistrée : {path}")),
            Err(error) => self.toast(format!("Export impossible : {error}")),
        }
    }

    pub fn ask_restore(&mut self) {
        #[cfg(target_arch = "wasm32")]
        crate::browser::choose_file();
        #[cfg(not(target_arch = "wasm32"))]
        { self.restore_path = Some(String::new()); }
    }

    pub fn offer_restore(&mut self, text: &str) {
        match data::parse_backup(text, &self.reference.questions) {
            Ok(workspace) => {
                self.pending_restore = Some(workspace);
                self.confirm = Some(Confirm {
                    title: "Rouvrir cette sauvegarde ?".into(),
                    message: "La copie remplacera les dossiers actuellement ouverts sur cet appareil.".into(),
                    action: ConfirmAction::RestoreWorkspace,
                });
            }
            Err(error) => self.toast(error),
        }
    }

    fn restore_workspace(&mut self) {
        let Some(workspace) = self.pending_restore.take() else { return };
        match self.persist_workspace(&workspace) {
            Ok((path, size)) => {
                self.ws = workspace;
                self.save_path = path;
                self.workspace_bytes = size;
                self.saved_at = Instant::now();
                self.dirty = false;
                let id = self.ws.active.clone();
                self.select_dossier(&id);
                self.page = Page::Dashboard;
                self.toast("Sauvegarde rouverte.");
            }
            Err(error) => self.toast(format!("Impossible d’enregistrer la copie : {error}")),
        }
    }

    pub fn write_export(&self, name: &str, data: &str) -> Result<String, String> {
        #[cfg(target_arch = "wasm32")]
        return crate::browser::download(name, data).map(|_| name.into());
        #[cfg(not(target_arch = "wasm32"))]
        {
            let target = PathBuf::from(&self.save_path).with_file_name("documents");
            let path = target.join(name);
            std::fs::create_dir_all(&target).and_then(|_| std::fs::write(&path, data))
                .map(|_| path.display().to_string()).map_err(|error| error.to_string())
        }
    }

    fn restore_dialog(&mut self, ctx: &egui::Context) {
        let Some(path) = self.restore_path.as_mut() else { return };
        let mut open = true;
        let mut selected = None;
        egui::Window::new("Ouvrir une sauvegarde JSON").collapsible(false).open(&mut open).show(ctx, |ui| {
            ui.label("Indiquez le chemin du fichier JSON sur cet appareil.");
            ui.text_edit_singleline(path);
            if ui.button("Ouvrir").clicked() { selected = Some(path.trim().trim_matches('"').to_owned()); }
        });
        if let Some(path) = selected {
            self.restore_path = None;
            let file = std::fs::File::open(path);
            let mut text = String::new();
            use std::io::Read;
            match file.and_then(|f| f.take(data::MAX_BACKUP_SIZE + 1).read_to_string(&mut text)) {
                Ok(_) => self.offer_restore(&text),
                Err(error) => self.toast(format!("Sauvegarde illisible : {error}")),
            }
        } else if !open {
            self.restore_path = None;
        }
    }

    pub fn mark_dirty(&mut self) {
        self.dirty = true;
    }

    /// Pulls the gateway's log, pushes the window's workspace, and applies any
    /// write requested by an MCP client. Holding the lock once keeps the order
    /// deterministic: a pending workspace always wins over a UI push.
    pub fn sync_gateway(&mut self) {
        let shared = match &self.gateway {
            Some(server) => server.shared.clone(),
            None => {
                self.gateway_calls.clear();
                return;
            }
        };
        let Ok(mut state) = shared.lock() else {
            return;
        };
        if let Some(ws) = state.pending.take() {
            self.ws = ws;
            self.dirty = true;
            self.toast("Mise à jour reçue de ChatGPT (passerelle MCP)");
        } else if self.dirty || self.frames % 90 == 0 {
            state.ws = self.ws.clone();
        }
        self.gateway_calls = state.calls.clone();
    }

    /// Polls the ChatGPT request thread without blocking the frame.
    pub fn poll_ai(&mut self, ctx: &egui::Context) {
        let mut finished = None;
        if let Some(rx) = &self.ai.pending {
            match rx.try_recv() {
                Ok(value) => finished = Some(value),
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    finished = Some(Err("La requête s'est interrompue.".to_string()))
                }
                Err(std::sync::mpsc::TryRecvError::Empty) => {}
            }
        }
        if let Some(result) = finished {
            self.ai.pending = None;
            match result {
                Ok(text) => {
                    self.ai.answer = text;
                    self.ai.error.clear();
                }
                Err(message) => {
                    self.ai.error = message;
                    self.ai.answer.clear();
                }
            }
        }
        if self.ai.busy() {
            ctx.request_repaint_after(std::time::Duration::from_millis(120));
        }
    }

    pub fn toast(&mut self, message: impl Into<String>) {
        self.toast = Some(Toast {
            message: message.into(),
            at: Instant::now(),
        });
    }

    pub fn set_page(&mut self, page: Page) {
        self.page = page;
    }

    pub fn select_dossier(&mut self, id: &str) {
        if let Some(i) = self.ws.dossiers.iter().position(|d| d.id == id) {
            self.ws.active = id.to_string();
            self.selected_risk = self.ws.dossiers[i].state.risks.first().map(|r| r.id);
            self.selected_duerp = self.ws.dossiers[i].state.duerp.risks.first().map(|r| r.id);
            self.selected_question = 0;
            self.mark_dirty();
        }
    }

    pub fn save_pgi(&mut self) {
        if let Err(e) = self.pgi.save(&self.save_path) {
            self.toast(format!("Réglages PGI Plus non enregistrés : {e}"));
        }
    }

    /// Writes the Risk Plus section of the shared PGI Plus folder. The other
    /// modules keep their own files, so a publication never overwrites them.
    pub fn publish_pgi(&mut self) {
        match ecosystem::publish(&self.ws, &self.pgi, &self.reference) {
            Ok(path) => {
                let name = self.dossier().name.clone();
                self.pgi
                    .note("Publication", &format!("{name} · {}", path.display()));
                self.save_pgi();
                self.pgi_imported = ecosystem::incoming(&self.pgi);
                self.pgi_import_error.clear();
                self.toast(format!("Dossier publié pour PGI Plus · {}", path.display()));
            }
            Err(e) => {
                self.toast(format!("Publication PGI Plus impossible : {e}"));
            }
        }
    }

    pub fn reload_pgi(&mut self) {
        self.pgi_imported = ecosystem::incoming(&self.pgi);
        self.pgi_import_error.clear();
        self.toast(format!(
            "{} module(s) ont publié dans le dossier partagé",
            self.pgi_imported.len()
        ));
    }

    /// The instant dossier switcher shown under the top-bar chip. Every
    /// dossier lives in the same autosaved workspace, so picking one never
    /// exports or closes anything: the current dossier is saved and the next
    /// one becomes active in place.
    /// The suite switcher opened by the four-tile button in the top bar.
    /// Every module is listed once; a module that is not installed can still
    /// be connected from here (and the shared PGI Plus folder configured).
    fn pgi_switcher_menu(&mut self, ui: &mut Ui, _popup_id: egui::Id) {
        ui.set_width(430.0);
        ui.horizontal(|ui| {
            let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
            ui.painter().rect_filled(r, CornerRadius::same(8), primary_dark());
            for (i, c) in [primary(), rgb(0x5B8DEF), rgb(0x4CBFA4), rgb(0xC7A2F5)]
                .iter()
                .enumerate()
            {
                let x = r.left() + 8.0 + (i as f32 % 2.0) * 8.0;
                let y = r.top() + 8.0 + (i as f32 / 2.0) * 8.0;
                ui.painter().rect_filled(
                    egui::Rect::from_min_size(egui::pos2(x, y), Vec2::splat(6.0)),
                    CornerRadius::same(2),
                    *c,
                );
            }
            ui.vertical(|ui| {
                ui.label(RichText::new("PGI Plus").size(14.0).color(ink()));
                ui.label(
                    RichText::new("Le même dossier dans tous vos modules")
                        .size(9.6)
                        .color(muted()),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let connected = ecosystem::connected_count(&self.pgi);
                pill(ui, &format!("{connected} / 7"), if connected > 1 { Tone::Green } else { Tone::Amber });
            });
        });
        ui.add_space(6.0);
        hline(ui);
        ui.add_space(4.0);
        let mut changed = false;
        for def in ecosystem::MODULES.iter() {
            let (status, tone) = ecosystem::status(&self.pgi, def);
            let installed = ecosystem::module_path(&self.pgi, def).is_some();
            let active = def.own;
            let (rect, resp) = ui.allocate_exact_size(
                Vec2::new(ui.available_width(), 43.0),
                Sense::click(),
            );
            if active {
                ui.painter().rect_filled(rect, CornerRadius::same(8), primary_soft());
            } else if resp.hovered() {
                ui.painter().rect_filled(rect, CornerRadius::same(8), rgb(0xF4F7FA));
            }
            let tile = egui::Rect::from_min_size(
                rect.min + Vec2::new(7.0, 6.0),
                Vec2::splat(30.0),
            );
            let (fg, bg) = tone_colors(def.tone);
            ui.painter().rect_filled(tile, CornerRadius::same(8), bg);
            ui.painter().text(
                tile.center(),
                Align2::CENTER_CENTER,
                def.monogram,
                FontId::proportional(9.5),
                fg,
            );
            ui.painter().text(
                rect.left_top() + Vec2::new(46.0, 10.0),
                Align2::LEFT_TOP,
                def.name,
                FontId::proportional(12.0),
                ink(),
            );
            ui.painter().text(
                rect.left_top() + Vec2::new(46.0, 25.0),
                Align2::LEFT_TOP,
                def.role,
                FontId::proportional(9.2),
                muted(),
            );
            let (sfg, sbg) = tone_colors(tone);
            let sfont = FontId::proportional(9.2);
            let galley = ui
                .painter()
                .layout_no_wrap(status.clone(), sfont.clone(), sfg);
            let sw = galley.size().x + 14.0;
            let srect = egui::Rect::from_min_size(
                egui::pos2(rect.right() - sw - 7.0, rect.center().y - 9.0),
                Vec2::new(sw, 18.0),
            );
            ui.painter().rect_filled(srect, CornerRadius::same(9), sbg);
            ui.painter().text(srect.center(), Align2::CENTER_CENTER, status, sfont, sfg);
            if resp.clicked() {
                if active {
                    self.page = Page::Ecosystem;
                } else if installed {
                    match ecosystem::launch(&self.pgi, def, &self.dossier().id) {
                        Ok(()) => self.toast(format!("Ouverture de {}…", def.name)),
                        Err(e) => self.toast(e),
                    }
                } else {
                    self.page = Page::Ecosystem;
                    self.pgi_setup = Some(PgiSetupForm {
                        key: def.key.to_string(),
                        path: self.pgi.link(def.key).unwrap_or("").to_string(),
                    });
                }
                changed = true;
            }
        }
        ui.add_space(4.0);
        hline(ui);
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            if button(ui, "Ouvrir l'espace PGI Plus", Btn::Primary).clicked() {
                self.page = Page::Ecosystem;
                changed = true;
            }
            if button(ui, "Dossier partagé…", Btn::Glass).clicked() {
                self.pgi_shared_form = Some(self.pgi.shared_dir.clone());
                changed = true;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(
                    RichText::new(ecosystem::SCHEMA)
                        .size(9.0)
                        .color(faint()),
                );
            });
        });
        if changed {
            ui.memory_mut(|m| m.close_popup());
        }
    }

    fn dossier_switch_menu(&mut self, ui: &mut Ui, _popup_id: egui::Id) {
        ui.set_width(386.0);
        let dossiers: Vec<(String, String, String, String, bool, bool, String, bool)> = self
            .ws
            .dossiers
            .iter()
            .map(|d| {
                (
                    d.id.clone(),
                    d.name.clone(),
                    d.diagnostic_label.clone(),
                    d.diagnostic_date.clone(),
                    d.archived,
                    d.sample,
                    d.kind_label().to_string(),
                    d.id == self.ws.active,
                )
            })
            .collect();
        let mut choose: Option<String> = None;
        let mut manage = false;
        let mut create = false;

        ui.horizontal(|ui| {
            ui.label(RichText::new("Changer de dossier").size(13.5).color(ink()).strong());
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, &format!("{} dossier(s)", dossiers.len()), Tone::Neutral);
            });
        });
        ui.label(
            RichText::new(
                "La bascule enregistre automatiquement le dossier en cours : rien à exporter, rien à fermer.",
            )
            .size(9.3)
            .color(muted()),
        );
        ui.add_space(5.0);
        egui::ScrollArea::vertical()
            .id_salt("dossier_switch_scroll")
            .max_height(340.0)
            .auto_shrink([false, true])
            .show(ui, |ui| {
                for (id, name, label, date, archived, sample, kind, selected) in &dossiers {
                    let (rect, resp) = ui.allocate_exact_size(
                        Vec2::new(ui.available_width(), 46.0),
                        Sense::click(),
                    );
                    if *selected {
                        ui.painter().rect_filled(rect, CornerRadius::same(9), primary_soft());
                    } else if resp.hovered() {
                        ui.painter().rect_filled(rect, CornerRadius::same(9), rgb(0xF2F6FA));
                    }
                    ui.painter().circle_filled(
                        egui::pos2(rect.left() + 14.0, rect.center().y),
                        4.0,
                        if *selected { primary() } else { border() },
                    );
                    ui.painter().text(
                        egui::pos2(rect.left() + 26.0, rect.top() + 15.0),
                        Align2::LEFT_CENTER,
                        truncate(name, 42),
                        FontId::proportional(11.4),
                        ink(),
                    );
                    let mut meta = format!("{kind} · {label}");
                    if !date.trim().is_empty() {
                        meta.push_str(&format!(" · {date}"));
                    }
                    if *sample {
                        meta.push_str(" · démo");
                    }
                    if *archived {
                        meta.push_str(" · archivé");
                    }
                    ui.painter().text(
                        egui::pos2(rect.left() + 26.0, rect.top() + 31.0),
                        Align2::LEFT_CENTER,
                        truncate(&meta, 62),
                        FontId::proportional(9.0),
                        muted(),
                    );
                    if *selected {
                        ui.painter().text(
                            egui::pos2(rect.right() - 14.0, rect.center().y),
                            Align2::CENTER_CENTER,
                            "actif",
                            FontId::proportional(8.2),
                            primary_dark(),
                        );
                    }
                    if resp.clicked() {
                        choose = Some(id.clone());
                    }
                }
            });
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            if button(ui, "+ Nouveau dossier", Btn::Primary).clicked() {
                create = true;
            }
            if button(ui, "Gérer les dossiers", Btn::Glass).clicked() {
                manage = true;
            }
        });

        if let Some(id) = choose {
            self.select_dossier(&id);
            self.now_save();
            let name = self.dossier().name.clone();
            self.toast(format!("Dossier actif : {name}"));
            ui.memory_mut(|m| m.close_popup());
        } else if manage {
            self.page = Page::Dossiers;
            ui.memory_mut(|m| m.close_popup());
        } else if create {
            self.page = Page::Dossiers;
            self.dossier_form = Some(DossierForm {
                name: String::new(),
                kind: "entreprise".into(),
                site: String::new(),
                sector: String::new(),
                effectif: 0,
                owner: String::new(),
            });
            ui.memory_mut(|m| m.close_popup());
        }
    }

    pub fn new_risk(&mut self) -> i64 {
        let default_category = self
            .reference
            .scales
            .categories
            .first()
            .cloned()
            .unwrap_or_else(|| "Risques opérationnels".into());
        let st = self.state_mut();
        let id = st.next_risk_id.max(1);
        st.next_risk_id = id + 1;
        st.risks.push(Risk {
            id,
            category: default_category,
            title: "Nouveau risque".into(),
            frequency: 3,
            social: 2,
            economic: 2,
            environmental: 2,
            control: 2,
            ..Default::default()
        });
        self.selected_risk = Some(id);
        self.page = Page::Risks;
        id
    }

    pub fn new_objective(&mut self) {
        let next = self
            .state()
            .objectives
            .iter()
            .map(|o| o.id)
            .max()
            .unwrap_or(0)
            + 1;
        let obj = Objective {
            id: next,
            created: date::today_fr(),
            priority: "Moyenne".into(),
            status: "Brouillon".into(),
            owner: self.state().meta.etudiant.clone(),
            t: TBlock {
                start: date::today_fr(),
                deadline: date::format_fr(date::today().add_days(180)),
            },
            ..Default::default()
        };
        self.objective_form = Some(ObjectiveForm { obj, is_new: true });
    }

    pub fn new_duerp_risk(&mut self) {
        let st = self.state_mut();
        let id = st.duerp.next_risk_id.max(1);
        st.duerp.next_risk_id = id + 1;
        let unit = st.duerp.units.first().map(|u| u.id).unwrap_or(1);
        st.duerp.risks.push(DuerpRisk {
            id,
            unit_id: unit,
            family: "Risques opérationnels".into(),
            title: "Nouveau risque professionnel".into(),
            frequency: 2,
            gravity: 2,
            status: "À évaluer".into(),
            sex_impact: "Non différencié".into(),
            ..Default::default()
        });
        self.selected_duerp = Some(id);
        self.duerp_tab = 1;
        self.page = Page::Duerp;
    }

    pub fn open_diagnostic_form(&mut self) {
        let i = model::active_index(&self.ws);
        let label = format!("Diagnostic {}", date::today().y);
        self.diagnostic_form = Some(DiagnosticForm {
            source: i,
            label,
            date_text: date::format_iso(date::today()),
            copy_risks: true,
            copy_actions: true,
        });
    }

    // -------------------------------------------------------------- update

    pub fn export_quality_report(&mut self) {
        let st = self.state().clone();
        let html = model::export_quality_html(&st, &self.reference.questions, &self.reference.statuses);
        let name = format!(
            "synthese-qualite-{}-{}.html",
            model::doc_slug(if st.meta.entreprise.is_empty() { "diagnostic" } else { &st.meta.entreprise }),
            model::doc_slug(&crate::date::today_fr())
        );
        match self.write_export(&name, &html) {
            Ok(path) => self.toast(format!("Synthèse exportée : {path}")),
            Err(e) => self.toast(format!("Écriture impossible : {e}")),
        }
    }

    pub fn update_app(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        let _ = frame;
        self.frames += 1;
        if self.frames == 1 {
            // eframe applies its own theme after the app creator returns, so
            // the pastel style is installed again on the first real frame.
            theme::install(ctx);
        }
        if self.screenshot.is_some() {
            // A screenshot must not capture a tooltip left by the mouse
            // position: suppress hover tooltips for the capture window only.
            ctx.style_mut(|s| s.interaction.tooltip_delay = 1.0e9);
            ctx.request_repaint();
        }
        #[cfg(target_arch = "wasm32")]
        crate::browser::dispatch(self);
        self.poll_ai(ctx);
        self.sync_gateway();
        // Keyboard shortcuts.
        ctx.input_mut(|i| {
            if i.consume_key(egui::Modifiers::CTRL, egui::Key::S) {
                self.now_save();
                self.toast("Enregistré");
            }
            if i.consume_key(egui::Modifiers::CTRL, egui::Key::F) {
                self.show_shortcuts = false;
            }
            if i.consume_key(egui::Modifiers::NONE, egui::Key::F1) {
                self.page = Page::Guide;
            }
        });
        if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
            self.show_shortcuts = false;
            if !self.search.is_empty() {
                self.search.clear();
            }
        }

        // Background.
        let screen = ctx.screen_rect();
        theme::paint_background(&ctx.layer_painter(egui::LayerId::background()), screen);

        self.top_bar(ctx);
        self.sidebar(ctx);
        self.central(ctx);
        self.search_panel(ctx);
        self.dialogs(ctx);
        self.restore_dialog(ctx);
        self.toast_overlay(ctx);

        // Debounced autosave.
        if self.dirty && self.screenshot.is_none() {
            if self.saved_at.elapsed().as_millis() > 900 {
                self.now_save();
            } else {
                ctx.request_repaint_after(std::time::Duration::from_millis(250));
            }
        }

        // Screenshot mode: draw ~120 frames, capture, save and exit.
        if self.screenshot.is_some() {
            if self.frames >= 120 && !self.screenshot_sent {
                self.screenshot_sent = true;
                ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(egui::UserData::default()));
            }
            let mut captured: Option<std::sync::Arc<egui::ColorImage>> = None;
            ctx.input(|i| {
                for e in &i.events {
                    if let egui::Event::Screenshot { image, .. } = e {
                        captured = Some(image.clone());
                    }
                }
            });
            if let Some(image) = captured {
                if let Some(path) = &self.screenshot {
                    if let Some(dir) = path.parent() {
                        let _ = std::fs::create_dir_all(dir);
                    }
                    match save_png(path, &image) {
                        Ok(()) => {
                            println!("screenshot saved to {}", path.display());
                        }
                        Err(e) => eprintln!("screenshot failed: {e}"),
                    }
                }
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            ctx.request_repaint();
        }

        if self.close_after_save {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
    }

    // -------------------------------------------------------------- shell

    fn top_bar(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("topbar")
            .frame(egui::Frame::new().fill(Color32::TRANSPARENT))
            .exact_height(64.0)
            .show(ctx, |ui| {
                let full = ui.max_rect();
                theme::paint_topbar(ui.painter(), full);
                ui.horizontal(|ui| {
                    ui.add_space(16.0);
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
                    paint_logo(ui, r);
                    ui.add_space(9.0);
                    ui.vertical(|ui| {
                        ui.add_space(1.0);
                        ui.label(RichText::new("Risk Plus").size(16.5).color(ink()));
                        ui.label(
                            RichText::new("PGI PLUS · QUALITÉ · RISQUES · DUERP")
                                .size(7.4)
                                .color(topbar_muted()),
                        );
                    });
                    ui.add_space(12.0);
                    let (suite_rect, suite_resp) =
                        ui.allocate_exact_size(Vec2::new(34.0, 32.0), Sense::click());
                    ui.painter().rect_filled(
                        suite_rect,
                        CornerRadius::same(8),
                        if suite_resp.hovered() { topbar_chip() } else { Color32::TRANSPARENT },
                    );
                    // The suite mark: four module tiles, not a copied logo.
                    for (i, c) in [
                        rgb(0xF5821F),
                        rgb(0x5B8DEF),
                        rgb(0x4CBFA4),
                        rgb(0xC7A2F5),
                    ]
                    .iter()
                    .enumerate()
                    {
                        let x = suite_rect.left() + 10.0 + (i as f32 % 2.0) * 10.0;
                        let y = suite_rect.top() + 8.0 + (i as f32 / 2.0) * 10.0;
                        ui.painter().rect_filled(
                            egui::Rect::from_min_size(egui::pos2(x, y), Vec2::splat(7.0)),
                            CornerRadius::same(2),
                            *c,
                        );
                    }
                    let suite_resp =
                        suite_resp.on_hover_text("PGI Plus — changer de module ou partager le dossier");
                    let pgi_popup = egui::Id::new("pgi_switch_popup");
                    if suite_resp.clicked() {
                        ui.memory_mut(|m| m.toggle_popup(pgi_popup));
                    }
                    egui::popup::popup_above_or_below_widget(
                        ui,
                        pgi_popup,
                        &suite_resp,
                        egui::AboveOrBelow::Below,
                        egui::popup::PopupCloseBehavior::CloseOnClickOutside,
                        |ui| self.pgi_switcher_menu(ui, pgi_popup),
                    );
                    ui.add_space(10.0);
                    let sep = egui::Rect::from_min_size(
                        egui::pos2(ui.cursor().left(), ui.cursor().top() + 16.0),
                        Vec2::new(1.0, 30.0),
                    );
                    ui.painter().rect_filled(sep, 0, rgba(29, 43, 58, 22));
                    ui.add_space(16.0);
                    // Active dossier: click opens the instant switcher.
                    let d = self.dossier().clone();
                    let text = truncate(&format!("{}  ·  {}", d.name, d.diagnostic_label), 42);
                    let font = FontId::proportional(11.8);
                    let galley = ui.painter().layout_no_wrap(text.clone(), font.clone(), Color32::WHITE);
                    let size = Vec2::new(galley.size().x + 66.0, 34.0);
                    let (r, resp) = ui.allocate_exact_size(size, Sense::click());
                    ui.painter().rect_filled(
                        r,
                        CornerRadius::same(8),
                        if resp.hovered() { rgba(255, 255, 255, 172) } else { topbar_chip() },
                    );
                    ui.painter().circle_filled(
                        egui::pos2(r.left() + 15.0, r.center().y),
                        3.5,
                        primary(),
                    );
                    ui.painter().text(
                        egui::pos2(r.left() + 28.0, r.center().y),
                        Align2::LEFT_CENTER,
                        text,
                        font,
                        topbar_text(),
                    );
                    ui.painter().line_segment(
                        [
                            egui::pos2(r.right() - 17.0, r.center().y - 2.0),
                            egui::pos2(r.right() - 13.0, r.center().y + 2.0),
                        ],
                        Stroke::new(1.4_f32, topbar_muted()),
                    );
                    ui.painter().line_segment(
                        [
                            egui::pos2(r.right() - 13.0, r.center().y + 2.0),
                            egui::pos2(r.right() - 9.0, r.center().y - 2.0),
                        ],
                        Stroke::new(1.4_f32, topbar_muted()),
                    );
                    let resp = resp.on_hover_text(
                        "Changer de dossier · bascule instantanée, sans export",
                    );
                    let popup_id = egui::Id::new("dossier_switch_popup");
                    if resp.clicked() {
                        ui.memory_mut(|m| m.toggle_popup(popup_id));
                    }
                    egui::popup::popup_above_or_below_widget(
                        ui,
                        popup_id,
                        &resp,
                        egui::AboveOrBelow::Below,
                        egui::popup::PopupCloseBehavior::CloseOnClickOutside,
                        |ui| self.dossier_switch_menu(ui, popup_id),
                    );
                    ui.add_space(10.0);
                    // Search field, dark enough to read on the navy bar.
                    let search_w = (ui.available_width() - 330.0).clamp(190.0, 380.0);
                    egui::Frame::new()
                        .fill(topbar_chip())
                        .corner_radius(CornerRadius::same(8))
                        .inner_margin(egui::Margin::symmetric(10, 3))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                let (ic, _) = ui.allocate_exact_size(Vec2::splat(16.0), Sense::hover());
                                ui.painter().circle_stroke(
                                    ic.center() - Vec2::new(1.0, 1.0),
                                    5.0,
                                    Stroke::new(1.5_f32, topbar_muted()),
                                );
                                ui.painter().line_segment(
                                    [ic.center() + Vec2::new(3.0, 3.0), ic.center() + Vec2::new(6.5, 6.5)],
                                    Stroke::new(1.5_f32, topbar_muted()),
                                );
                                ui.add_sized(
                                    Vec2::new(search_w, 23.0),
                                    egui::TextEdit::singleline(&mut self.search)
                                        .hint_text(
                                            RichText::new("Rechercher un dossier, un risque, une question…")
                                                .color(topbar_muted()),
                                        )
                                        .frame(false)
                                        .text_color(ink())
                                        .font(TextStyle::Body),
                                );
                            });
                        });
                    // Right-hand actions.
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.add_space(14.0);
                        let initials = initials(&self.dossier().owner);
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
                        ui.painter().circle_filled(r.center(), 15.0, rgba(108, 92, 231, 38));
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            initials,
                            FontId::proportional(10.5),
                            violet(),
                        );
                        ui.add_space(6.0);
                        if top_icon_button(ui, "?", "Raccourcis et guide").clicked() {
                            self.page = Page::Guide;
                        }
                        if top_icon_button(ui, "↻", "Vérifier la mise à jour").clicked() {
                            #[cfg(target_arch = "wasm32")]
                            crate::browser::check_update();
                            #[cfg(not(target_arch = "wasm32"))]
                            self.updates.check_now(ctx);
                        }
                        ui.add_space(2.0);
                        if top_icon_button(ui, "IA", "Assistant ChatGPT et passerelle MCP").clicked() {
                            self.page = Page::Assistant;
                        }
                        ui.add_space(2.0);
                        if top_icon_button(ui, "↓", "Documents et export").clicked() {
                            self.page = Page::Documents;
                        }
                        ui.add_space(8.0);
                        let saved = !self.dirty;
                        let fg = if saved { mint() } else { amber() };
                        ui.horizontal(|ui| {
                            let (dot_rect, _) = ui.allocate_exact_size(Vec2::splat(12.0), Sense::hover());
                            ui.painter().circle_filled(dot_rect.center(), 3.5, fg);
                            ui.label(
                                RichText::new(if saved { "Enregistré" } else { "Modifié" })
                                    .size(10.2)
                                    .color(fg),
                            );
                        });
                        ui.add_space(10.0);
                        let (r, resp) = ui.allocate_exact_size(Vec2::new(34.0, 32.0), Sense::click());
                        ui.painter().rect_filled(
                            r,
                            CornerRadius::same(8),
                            if resp.hovered() { orange_dark() } else { primary() },
                        );
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            "+",
                            FontId::proportional(19.0),
                            Color32::WHITE,
                        );
                        if resp.clicked() {
                            self.quick_create = true;
                        }
                        resp.on_hover_text("Créer un risque, un objectif ou un diagnostic");
                        ui.add_space(2.0);
                    });
                });
            });
    }

    fn sidebar(&mut self, ctx: &egui::Context) {
        egui::SidePanel::left("sidebar")
            .frame(egui::Frame::new().fill(Color32::TRANSPARENT))
            .exact_width(246.0)
            .resizable(false)
            .show(ctx, |ui| {
                let full = ui.max_rect();
                theme::paint_sidebar(ui.painter(), full);
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    ui.horizontal_wrapped(|ui| {
                        if ui.small_button("Enregistrer une copie").clicked() { self.save_copy(); }
                        if ui.small_button("Ouvrir une copie").clicked() { self.ask_restore(); }
                    });
                    ui.add_space(14.0);
                    ui.label(
                        RichText::new("NAVIGATION")
                            .size(8.4)
                            .color(faint())
                            .strong(),
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.add_space(12.0);
                        ui.label(RichText::new(format!("{} écrans", Page::ALL.len())).size(8.4).color(faint()));
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.add_space(10.0);
                    ui.vertical(|ui| {
                        ui.set_width(226.0);
                        // Use the window height, not the current row's height, so the
                        // whole navigation (and the local-data card) stays reachable.
                        let h = (ctx.screen_rect().height() - 112.0).max(600.0);
                        ui.set_min_height(h);
                        egui::ScrollArea::vertical()
                            .auto_shrink([false, false])
                            .show(ui, |ui| {
                                let m = model::compute_metrics(
                                    &self.ws.dossiers[model::active_index(&self.ws)].state,
                                    &self.reference.questions,
                                    &self.reference.statuses,
                                );
                                let active_state = &self.ws.dossiers[model::active_index(&self.ws)].state;
                                let dsum = model::compute_duerp(active_state, &self.reference.legal);
                                let osum = model::compute_objectives(active_state);
                                let mut group_shown: Vec<&str> = Vec::new();
                                for (idx, page) in Page::ALL.iter().enumerate() {
                                    let group = page.group();
                                    if !group_shown.contains(&group) {
                                        group_shown.push(group);
                                        ui.add_space(if idx == 0 { 0.0 } else { 7.0 });
                                        ui.horizontal(|ui| {
                                            ui.add_space(10.0);
                                            ui.label(
                                                RichText::new(group)
                                                    .size(8.1)
                                                    .color(faint())
                                                    .strong(),
                                            );
                                        });
                                        ui.add_space(2.0);
                                    }
                                    let badge = sidebar_badge(*page, &m, &dsum, &osum);
                                    let nav_resp = nav_item(ui, *page, self.page == *page, badge);
                                    if nav_resp.clicked() {
                                        self.page = *page;
                                    }
                                }
                                ui.add_space(12.0);
                                hline(ui);
                                ui.add_space(8.0);
                                glass_frame_flat(10, 10, 250).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.horizontal(|ui| {
                                        let (r, _) = ui.allocate_exact_size(Vec2::splat(8.0), Sense::hover());
                                        ui.painter().circle_filled(r.center(), 3.0, mint());
                                        ui.label(
                                            RichText::new("Données locales")
                                                .size(9.2)
                                                .color(ink_soft()),
                                        );
                                    });
                                    ui.add_space(2.0);
                                    // KiB rule from the reference installer (0x411c6d):
                                    // bytes >> 10, omitted below 1 KiB, capped at 0xFFFFFFFF.
                                    let size = match data::kib_from_bytes(self.workspace_bytes) {
                                        Some(k) => format!("Sauvegarde auto · {k} Ko"),
                                        None => "Sauvegarde automatique".to_string(),
                                    };
                                    ui.label(RichText::new(size).size(8.6).color(muted()));
                                    ui.add_space(5.0);
                                    if button(ui, "Nouveau diagnostic daté", Btn::Primary).clicked() {
                                        self.open_diagnostic_form();
                                    }
                                });
                            });
                    });
                });
            });
    }

    fn central(&mut self, ctx: &egui::Context) {
        egui::CentralPanel::default()
            .frame(egui::Frame::new().fill(Color32::TRANSPARENT))
            .show(ctx, |ui| {
                ui.add_space(4.0);
                egui::ScrollArea::vertical()
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        let w = ui.available_width().min(1160.0);
                        ui.set_width(w);
                        ui.add_space(2.0);
                        match self.page {
                            Page::Dashboard => self.page_dashboard(ui),
                            Page::Audit => self.page_audit(ui),
                            Page::Risks => self.page_risks(ui),
                            Page::Priority => self.page_priority(ui),
                            Page::Matrix => self.page_matrix(ui),
                            Page::Actions => self.page_actions(ui),
                            Page::Kanban => self.page_kanban(ui),
                            Page::Duerp => self.page_duerp(ui),
                            Page::Objectives => self.page_objectives(ui),
                            Page::Bilan => self.page_bilan(ui),
                            Page::Guide => self.page_guide(ui),
                            Page::Dossiers => self.page_dossiers(ui),
                            Page::Documents => self.page_documents(ui),
                            Page::Ecosystem => self.page_ecosystem(ui),
                            Page::Assistant => self.page_assistant(ui),
                        }
                        ui.add_space(24.0);
                    });
            });
    }

    // -------------------------------------------------------------- search

    fn search_panel(&mut self, ctx: &egui::Context) {
        if self.search.trim().len() < 2 {
            return;
        }
        let hits = self.search_hits();
        let mut close = false;
        let mut chosen: Option<SearchTarget> = None;
        egui::Area::new("search_area".into())
            .fixed_pos(egui::pos2(ctx.screen_rect().left() + 500.0, 82.0))
            .order(egui::Order::Foreground)
            .show(ctx, |ui| {
                glass_frame(14, 16, 252).show(ui, |ui| {
                    ui.set_width(560.0);
                    ui.horizontal(|ui| {
                        ui.label(
                            RichText::new(format!("Résultats pour « {} »", self.search.trim()))
                                .size(12.5)
                                .color(ink()),
                        );
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            pill(ui, "Échap pour fermer", Tone::Neutral);
                        });
                    });
                    ui.add_space(2.0);
                    if hits.is_empty() {
                        ui.label(
                            RichText::new("Aucun résultat dans les dossiers, risques, DUERP ou questions.")
                                .size(11.0)
                                .color(muted()),
                        );
                        return;
                    }
                    egui::ScrollArea::vertical()
                        .id_salt("search_results_scroll")
                        .max_height(600.0)
                        .auto_shrink([false, false])
                        .show(ui, |ui| {
                            let mut group = "";
                            for hit in hits.iter().take(24) {
                                if hit.group != group {
                                    group = hit.group;
                                    ui.add_space(4.0);
                                    ui.label(RichText::new(group).size(8.8).color(faint()));
                                }
                                let (rect, resp) = ui.allocate_exact_size(
                                    Vec2::new(ui.available_width(), 40.0),
                                    Sense::click(),
                                );
                                if resp.hovered() {
                                    ui.painter().rect_filled(rect, CornerRadius::same(9), primary_soft());
                                }
                                ui.painter().text(
                                    egui::pos2(rect.left() + 8.0, rect.top() + 12.0),
                                    Align2::LEFT_CENTER,
                                    truncate(&hit.title, 74),
                                    FontId::proportional(11.8),
                                    ink(),
                                );
                                ui.painter().text(
                                    egui::pos2(rect.left() + 8.0, rect.top() + 28.0),
                                    Align2::LEFT_CENTER,
                                    truncate(&hit.context, 90),
                                    FontId::proportional(9.4),
                                    muted(),
                                );
                                if resp.clicked() {
                                    chosen = Some(hit.target.clone());
                                }
                            }
                        });
                    if let Some(target) = chosen.clone() {
                        self.apply_search_target(target);
                        close = true;
                    }
                });
            });
        if close {
            self.search.clear();
        }
    }

    fn search_hits(&self) -> Vec<SearchHit> {
        let q = self.search.trim().to_lowercase();
        let mut out = Vec::new();
        let st = self.state();
        for d in &self.ws.dossiers {
            if contains_ci(&d.name, &q) || contains_ci(&d.site, &q) {
                out.push(SearchHit {
                    group: "DOSSIERS & ENTITÉS",
                    title: d.name.clone(),
                    context: format!("{} · {}", d.kind_label(), d.diagnostic_label),
                    target: SearchTarget::Dossier(d.id.clone()),
                });
            }
        }
        for r in &st.risks {
            if contains_ci(&r.title, &q) || contains_ci(&r.category, &q) || contains_ci(&r.situation, &q) {
                out.push(SearchHit {
                    group: "RISQUES",
                    title: r.title.clone(),
                    context: r.category.clone(),
                    target: SearchTarget::Risk(r.id),
                });
            }
        }
        for r in &st.duerp.risks {
            if contains_ci(&r.title, &q) || contains_ci(&r.family, &q) {
                out.push(SearchHit {
                    group: "DUERP",
                    title: r.title.clone(),
                    context: r.family.clone(),
                    target: SearchTarget::DuerpRisk(r.id),
                });
            }
        }
        for (i, question) in self.reference.questions.iter().enumerate() {
            if contains_ci(&question.code, &q)
                || contains_ci(&question.question, &q)
                || contains_ci(&question.tip, &q)
            {
                out.push(SearchHit {
                    group: "DIAGNOSTIC QUALITÉ",
                    title: question.code.clone() + " · " + &model::question_body(&question.question),
                    context: question.theme.clone(),
                    target: SearchTarget::Question(i),
                });
            }
        }
        out
    }

    fn apply_search_target(&mut self, target: SearchTarget) {
        match target {
            SearchTarget::Dossier(id) => {
                self.select_dossier(&id);
                self.page = Page::Dossiers;
            }
            SearchTarget::Risk(id) => {
                self.selected_risk = Some(id);
                self.page = Page::Risks;
            }
            SearchTarget::DuerpRisk(id) => {
                self.selected_duerp = Some(id);
                self.duerp_tab = 1;
                self.page = Page::Duerp;
            }
            SearchTarget::Question(i) => {
                self.selected_question = i;
                self.page = Page::Audit;
            }
        }
    }

    // -------------------------------------------------------------- dialogs

    fn dialogs(&mut self, ctx: &egui::Context) {
        self.risk_delete_dialog(ctx);
        self.objective_dialog(ctx);
        self.dossier_dialog(ctx);
        self.diagnostic_dialog(ctx);
        self.shortcuts_dialog(ctx);
        self.quick_create_dialog(ctx);
        self.pgi_setup_dialog(ctx);
        self.pgi_shared_dialog(ctx);
    }

    fn quick_create_dialog(&mut self, ctx: &egui::Context) {
        if !self.quick_create {
            return;
        }
        let mut open = true;
        let mut choice: Option<&str> = None;
        egui::Window::new("Créer")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(18, 13, 252).into())
            .show(ctx, |ui| {
                ui.set_width(390.0);
                ui.label(
                    RichText::new("Que voulez-vous ajouter à ce diagnostic ?")
                        .size(11.8)
                        .color(muted()),
                );
                ui.add_space(10.0);
                let choices: [(&str, &str, &str); 4] = [
                    ("Nouveau risque", "Coter un risque dans le registre", "risk"),
                    ("Nouvelle action", "Proposer une action qualité", "action"),
                    ("Nouvel objectif SMART", "Définir un objectif mesurable", "objective"),
                    ("Nouveau diagnostic daté", "Ouvrir une nouvelle évaluation", "diagnostic"),
                ];
                for (label, detail, key) in choices {
                    let resp = egui::Frame::new()
                        .fill(rgb(0xF8FAFC))
                        .stroke(Stroke::new(1.0_f32, border()))
                        .corner_radius(CornerRadius::same(8))
                        .inner_margin(egui::Margin::symmetric(12, 8))
                        .show(ui, |ui| {
                            ui.set_width(360.0);
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    ui.label(RichText::new(label).size(12.4).color(ink()));
                                    ui.label(RichText::new(detail).size(10.0).color(muted()));
                                });
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(RichText::new("›").size(18.0).color(primary()));
                                });
                            });
                        })
                        .response
                        .interact(Sense::click());
                    if resp.hovered() {
                        ui.ctx().set_cursor_icon(egui::CursorIcon::PointingHand);
                    }
                    if resp.clicked() {
                        choice = Some(key);
                    }
                    ui.add_space(6.0);
                }
            });
        match choice {
            Some("risk") => {
                self.quick_create = false;
                self.new_risk();
            }
            Some("action") => {
                self.quick_create = false;
                self.page = Page::Actions;
            }
            Some("objective") => {
                self.quick_create = false;
                self.new_objective();
            }
            Some("diagnostic") => {
                self.quick_create = false;
                self.open_diagnostic_form();
            }
            _ => {}
        }
        if !open {
            self.quick_create = false;
        }
    }

    fn risk_delete_dialog(&mut self, ctx: &egui::Context) {
        let Some(confirm) = &self.confirm else { return };
        let title = confirm.title.clone();
        let message = confirm.message.clone();
        let action = confirm.action.clone();
        let mut open = true;
        let mut decided: Option<bool> = None;
        egui::Window::new(title)
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 250).into())
            .show(ctx, |ui| {
                ui.set_width(380.0);
                ui.label(RichText::new(message).size(12.0).color(ink_soft()));
                ui.add_space(14.0);
                ui.horizontal(|ui| {
                    if button(ui, "Confirmer", Btn::Danger).clicked() {
                        decided = Some(true);
                    }
                    if button(ui, "Annuler", Btn::Glass).clicked() {
                        decided = Some(false);
                    }
                });
            });
        if decided == Some(true) {
            match action {
                ConfirmAction::DeleteRisk(id) => {
                    self.state_mut().risks.retain(|r| r.id != id);
                    self.selected_risk = None;
                }
                ConfirmAction::DeleteObjective(id) => {
                    self.state_mut().objectives.retain(|o| o.id != id);
                }
                ConfirmAction::DeleteDuerpRisk(id) => {
                    self.state_mut().duerp.risks.retain(|r| r.id != id);
                    self.state_mut().duerp.actions.retain(|a| a.risk_id != id);
                    self.selected_duerp = None;
                }
                ConfirmAction::DeleteDossier(id) => {
                    if self.ws.dossiers.len() > 1 {
                        self.ws.dossiers.retain(|d| d.id != id);
                        if self.ws.active == id {
                            self.ws.active = self.ws.dossiers[0].id.clone();
                        }
                    }
                }
                ConfirmAction::RestoreWorkspace => self.restore_workspace(),
                ConfirmAction::ResetDiagnostic => {
                    let questions = self.reference.questions.clone();
                    let slots = model::ACTION_SLOT_LIMIT;
                    *self.state_mut() = data::empty_state(&questions, slots);
                }
            }
            self.mark_dirty();
            self.now_save();
            self.confirm = None;
        } else if decided == Some(false) || !open {
            self.confirm = None;
        }
    }

    fn objective_dialog(&mut self, ctx: &egui::Context) {
        if self.objective_form.is_none() {
            return;
        }
        let mut open = true;
        let mut save = false;
        let mut cancel = false;
        let questions = self.reference.questions.clone();
        let statuses = self.reference.statuses.clone();
        let form = self.objective_form.as_mut().unwrap();
        egui::Window::new(if form.is_new {
            "Nouvel objectif SMART"
        } else {
            "Modifier l'objectif SMART"
        })
        .open(&mut open)
        .collapsible(false)
        .resizable(true)
                .default_width(900.0)
        .default_height(720.0)
        .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
        .frame(glass_frame(18, 18, 252).into())
        .show(ctx, |ui| {
            egui::ScrollArea::vertical().max_height(590.0).show(ui, |ui| {
                ui.set_width(860.0);
                ui.horizontal(|ui| {
                    field_label(ui, "Nom court de l'objectif");
                    ui.add_sized(
                        [420.0, 26.0],
                        egui::TextEdit::singleline(&mut form.obj.title)
                            .hint_text("Réduire les non-conformités d'hygiène"),
                    );
                    field_label(ui, "Priorité");
                    combo_string(
                        ui,
                        &mut form.obj.priority,
                        &["Basse".into(), "Moyenne".into(), "Haute".into(), "Critique".into()],
                        100.0,
                    );
                });
                ui.add_space(8.0);
                let checks = crate::model::objective_checks(&form.obj);
                section_smart(ui, "S", "Spécifique", &checks.s, |ui| {
                    text_area(ui, "Résultat attendu *", &mut form.obj.s.result, 2);
                    ui.columns(2, |cols| {
                        text_field(&mut cols[0], "Périmètre *", &mut form.obj.s.scope, 380.0);
                        text_field(&mut cols[1], "Public concerné *", &mut form.obj.s.audience, 380.0);
                    });
                    ui.checkbox(&mut form.obj.s.single, "C'est un seul résultat, pas une liste de souhaits");
                });
                section_smart(ui, "M", "Mesurable", &checks.m, |ui| {
                    ui.horizontal(|ui| {
                        text_field(ui, "Indicateur *", &mut form.obj.m.indicator, 240.0);
                        text_field(ui, "Unité *", &mut form.obj.m.unit, 120.0);
                    });
                    ui.horizontal(|ui| {
                        text_field(ui, "Départ *", &mut form.obj.m.baseline, 100.0);
                        text_field(ui, "Cible *", &mut form.obj.m.target, 100.0);
                        text_field(ui, "Valeur actuelle", &mut form.obj.m.current, 100.0);
                    });
                    ui.horizontal(|ui| {
                        text_field(ui, "Source *", &mut form.obj.m.source, 250.0);
                        field_label(ui, "Fréquence");
                        combo_string(
                            ui,
                            &mut form.obj.m.frequency,
                            &["Hebdomadaire".into(), "Mensuelle".into(), "Trimestrielle".into(), "Semestrielle".into(), "Annuelle".into()],
                            140.0,
                        );
                    });
                });
                section_smart(ui, "A", "Atteignable", &checks.a, |ui| {
                    text_area(ui, "Obstacles et parades *", &mut form.obj.a.obstacles, 2);
                    ui.horizontal(|ui| {
                        field_label(ui, "Confiance");
                        ui.add(egui::Slider::new(&mut form.obj.a.confidence, 1..=5).suffix(" / 5"));
                        ui.checkbox(&mut form.obj.a.done_before, "Une expérience similaire a déjà réussi");
                    });
                    ui.label(RichText::new("Jalons datés").size(10.5).color(muted()));
                    let mut remove = None;
                    for (i, ms) in form.obj.a.milestones.iter_mut().enumerate() {
                        ui.horizontal(|ui| {
                            ui.add_sized([250.0, 24.0], egui::TextEdit::singleline(&mut ms.label).hint_text("Étape vérifiable"));
                            ui.add_sized([90.0, 24.0], egui::TextEdit::singleline(&mut ms.date).hint_text("JJ/MM/AAAA"));
                            if button(ui, "Retirer", Btn::Ghost).clicked() {
                                remove = Some(i);
                            }
                        });
                    }
                    if let Some(i) = remove {
                        form.obj.a.milestones.remove(i);
                    }
                    if button(ui, "+ Jalon", Btn::Soft(Tone::Blue)).clicked() {
                        form.obj.a.milestones.push(Milestone::default());
                    }
                });
                section_smart(ui, "R", "Réaliste", &checks.r, |ui| {
                    text_area(ui, "Moyens concrets *", &mut form.obj.r.resources, 2);
                    ui.horizontal(|ui| {
                        text_field(ui, "Personnes", &mut form.obj.r.people, 200.0);
                        text_field(ui, "Budget *", &mut form.obj.r.budget, 100.0);
                        text_field(ui, "Temps", &mut form.obj.r.time, 130.0);
                    });
                    ui.checkbox(&mut form.obj.r.confirmed, "Les moyens sont validés par le responsable");
                });
                section_smart(ui, "T", "Temporel", &checks.t, |ui| {
                    ui.horizontal(|ui| {
                        text_field(ui, "Début *", &mut form.obj.t.start, 110.0);
                        text_field(ui, "Échéance *", &mut form.obj.t.deadline, 110.0);
                        field_label(ui, "Statut");
                        combo_string(
                            ui,
                            &mut form.obj.status,
                            &["Brouillon".into(), "En cours".into(), "Atteint".into(), "Partiel".into(), "Abandonné".into()],
                            120.0,
                        );
                    });
                    ui.horizontal(|ui| {
                        field_label(ui, "Avancement déclaré");
                        ui.add(egui::Slider::new(&mut form.obj.manual_progress, 0..=100).suffix(" %"));
                    });
                    text_area(ui, "Notes", &mut form.obj.notes, 2);
                });
                let _ = (&questions, &statuses);
            });
            ui.add_space(6.0);
            hline(ui);
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                if button(ui, "Enregistrer", Btn::Primary).clicked() {
                    save = true;
                }
                if button(ui, "Annuler", Btn::Glass).clicked() {
                    cancel = true;
                }
                let valid = crate::model::objective_is_valid(&form.obj);
                pill(
                    ui,
                    if valid { "Objectif SMART complet" } else { "Brouillon : lettres incomplètes" },
                    if valid { Tone::Green } else { Tone::Amber },
                );
            });
        });
        if save {
            if let Some(form) = self.objective_form.take() {
                let st = self.state_mut();
                if let Some(existing) = st.objectives.iter_mut().find(|o| o.id == form.obj.id) {
                    *existing = form.obj;
                } else {
                    st.objectives.push(form.obj);
                }
                self.mark_dirty();
                self.now_save();
                self.toast("Objectif enregistré");
            }
        } else if cancel || !open {
            self.objective_form = None;
        }
    }

    fn dossier_dialog(&mut self, ctx: &egui::Context) {
        if self.dossier_form.is_none() {
            return;
        }
        let mut open = true;
        let mut create = false;
        let mut cancel = false;
        let form = self.dossier_form.as_mut().unwrap();
        egui::Window::new("Nouveau dossier")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 250).into())
            .show(ctx, |ui| {
                ui.set_width(430.0);
                ui.label(RichText::new("Une entreprise, un site, une mission client ou un cas de formation.").size(10.5).color(muted()));
                ui.add_space(8.0);
                text_field(ui, "Nom *", &mut form.name, 380.0);
                ui.horizontal(|ui| {
                    field_label(ui, "Type");
                    combo_string(ui, &mut form.kind, &["entreprise".into(), "entite".into(), "client".into(), "formation".into()], 140.0);
                    field_label(ui, "Effectif");
                    ui.add(egui::DragValue::new(&mut form.effectif).range(0..=10000));
                });
                ui.horizontal(|ui| {
                    text_field(ui, "Site", &mut form.site, 170.0);
                    text_field(ui, "Secteur", &mut form.sector, 170.0);
                });
                text_field(ui, "Responsable", &mut form.owner, 380.0);
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if button(ui, "Créer le dossier", Btn::Primary).clicked() {
                        create = true;
                    }
                    if button(ui, "Annuler", Btn::Glass).clicked() {
                        cancel = true;
                    }
                });
            });
        if create {
            if let Some(form) = self.dossier_form.take() {
                if form.name.trim().is_empty() {
                    self.toast("Le nom du dossier est nécessaire");
                    self.dossier_form = Some(form);
                } else {
                    let questions = self.reference.questions.clone();
                    let mut d = data::new_dossier(
                        form.name.trim(),
                        &form.kind,
                        &questions,
                        model::ACTION_SLOT_LIMIT,
                    );
                    d.site = form.site.clone();
                    d.sector = form.sector.clone();
                    d.effectif = form.effectif;
                    d.owner = form.owner.clone();
                    d.state.meta.site = form.site;
                    d.state.meta.activite = form.sector;
                    d.state.meta.etudiant = form.owner;
                    d.state.meta.effectif = form.effectif;
                    self.ws.active = d.id.clone();
                    self.ws.dossiers.push(d);
                    self.mark_dirty();
                    self.now_save();
                    self.toast("Dossier créé");
                }
            }
        } else if cancel || !open {
            self.dossier_form = None;
        }
    }

    fn diagnostic_dialog(&mut self, ctx: &egui::Context) {
        if self.diagnostic_form.is_none() {
            return;
        }
        let mut open = true;
        let mut create = false;
        let mut cancel = false;
        let form = self.diagnostic_form.as_mut().unwrap();
        egui::Window::new("Nouveau diagnostic daté")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 250).into())
            .show(ctx, |ui| {
                ui.set_width(430.0);
                ui.label(RichText::new("Le diagnostic actuel est conservé. Le nouveau repart des mêmes informations et porte sa propre date.").size(10.5).color(muted()));
                ui.add_space(8.0);
                text_field(ui, "Libellé *", &mut form.label, 380.0);
                text_field(ui, "Date (AAAA-MM-JJ) *", &mut form.date_text, 180.0);
                ui.checkbox(&mut form.copy_risks, "Reprendre le registre des risques");
                ui.checkbox(&mut form.copy_actions, "Reprendre le plan d'actions");
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if button(ui, "Créer le diagnostic", Btn::Primary).clicked() {
                        create = true;
                    }
                    if button(ui, "Annuler", Btn::Glass).clicked() {
                        cancel = true;
                    }
                });
            });
        if create {
            if let Some(form) = self.diagnostic_form.take() {
                if date::parse_iso(&form.date_text).is_none() {
                    self.toast("Date invalide : utilisez AAAA-MM-JJ");
                    self.diagnostic_form = Some(form);
                } else {
                    let questions = self.reference.questions.clone();
                    model::add_diagnostic(
                        &mut self.ws,
                        form.source,
                        form.label,
                        form.date_text,
                        form.copy_risks,
                        form.copy_actions,
                        &questions,
                        model::ACTION_SLOT_LIMIT,
                    );
                    self.mark_dirty();
                    self.now_save();
                    self.toast("Nouveau diagnostic créé");
                }
            }
        } else if cancel || !open {
            self.diagnostic_form = None;
        }
    }

    fn shortcuts_dialog(&mut self, ctx: &egui::Context) {
        let mut open = self.show_shortcuts;
        if !open {
            return;
        }
        egui::Window::new("Raccourcis")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 250).into())
            .show(ctx, |ui| {
                ui.set_width(360.0);
                for (key, label) in [
                    ("Ctrl + S", "Enregistrer"),
                    ("Ctrl + F", "Rechercher"),
                    ("F1", "Guide et échelles"),
                    ("Échap", "Fermer un panneau"),
                    ("Tab", "Champ suivant"),
                ] {
                    ui.horizontal(|ui| {
                        pill(ui, key, Tone::Violet);
                        ui.label(RichText::new(label).size(11.5).color(ink_soft()));
                    });
                }
            });
        if !open {
            self.show_shortcuts = false;
        }
    }

    fn toast_overlay(&mut self, ctx: &egui::Context) {
        let Some(t) = &self.toast else { return };
        if t.at.elapsed().as_secs_f32() > 3.2 {
            self.toast = None;
            return;
        }
        let msg = t.message.clone();
        egui::Area::new("toast".into())
            .fixed_pos(egui::pos2(ctx.screen_rect().right() - 360.0, 86.0))
            .order(egui::Order::Tooltip)
            .show(ctx, |ui| {
                glass_frame(12, 12, 246).show(ui, |ui| {
                    ui.set_width(280.0);
                    ui.horizontal(|ui| {
                        pill(ui, "OK", Tone::Green);
                        ui.label(RichText::new(&msg).size(11.0).color(ink()));
                    });
                });
            });
        ctx.request_repaint_after(std::time::Duration::from_millis(200));
    }

    // -------------------------------------------------------------- shared UI

    pub fn page_header(&mut self, ui: &mut Ui, title: &str, subtitle: &str, page: Page) {
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            monogram(ui, page, 42.0, true);
            ui.add_space(2.0);
            ui.vertical(|ui| {
                ui.label(RichText::new(title).size(25.0).color(ink()));
                ui.label(RichText::new(subtitle).size(11.8).color(muted()));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.add_space(4.0);
                let scope = model::scope_summary(self.state());
                glass_frame_flat(9, 10, 170).show(ui, |ui| {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(8.0), Sense::hover());
                        ui.painter().circle_filled(r.center(), 3.0, mint());
                        ui.label(RichText::new(format!("Périmètre · {scope}")).size(10.2).color(ink_soft()));
                    });
                });
            });
        });
        ui.add_space(10.0);
    }

    pub fn header_actions(&mut self, ui: &mut Ui, actions: impl FnOnce(&mut Self, &mut Ui)) {
        let _ = (ui, actions);
    }
}

// ------------------------------------------------------------------ helpers

pub struct SearchHit {
    pub group: &'static str,
    pub title: String,
    pub context: String,
    pub target: SearchTarget,
}

#[derive(Clone)]
pub enum SearchTarget {
    Dossier(String),
    Risk(i64),
    DuerpRisk(i64),
    Question(usize),
}

fn sidebar_badge(
    page: Page,
    m: &model::Metrics,
    d: &model::DuerpSummary,
    o: &model::ObjectivesSummary,
) -> Option<String> {
    match page {
        Page::Audit => Some(format!("{}/{}", m.evaluated, m.planned)),
        Page::Risks => Some(format!("{}", m.risks_total)),
        Page::Priority => Some(format!("{}", m.priority_indices.len())),
        Page::Matrix => Some(format!("{}", m.risks_total)),
        Page::Actions => Some(format!("{}", m.actions_proposed)),
        Page::Kanban => Some(format!("{}", m.actions_proposed)),
        Page::Duerp => Some(format!("{}", d.rows.len())),
        Page::Objectives => Some(format!("{}", o.active)),
        Page::Assistant => Some(format!("{}", crate::mcp::TOOLS.len())),
        _ => None,
    }
}

fn contains_ci(text: &str, needle: &str) -> bool {
    text.to_lowercase().contains(needle)
}

fn truncate(text: &str, n: usize) -> String {
    if text.chars().count() <= n {
        text.to_string()
    } else {
        let s: String = text.chars().take(n.saturating_sub(1)).collect();
        format!("{s}…")
    }
}

fn initials(name: &str) -> String {
    let mut out = String::new();
    for part in name.split_whitespace().take(2) {
        if let Some(c) = part.chars().next() {
            out.push(c.to_ascii_uppercase());
        }
    }
    if out.is_empty() {
        "R+".into()
    } else {
        out
    }
}

fn paint_logo(ui: &Ui, rect: egui::Rect) {
    ui.painter().rect_filled(rect, CornerRadius::same(9), rgb(0xFFAB95));
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, "R+",
        FontId::proportional(17.0), rgb(0x132036));
}

/// A compact icon button for the dark top bar.
fn top_icon_button(ui: &mut Ui, label: &str, tooltip: &str) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(7), rgba(29, 43, 58, 20));
    }
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        label,
        FontId::proportional(13.5),
        topbar_text(),
    );
    resp.on_hover_text(tooltip)
}

pub fn save_png(path: &std::path::Path, image: &egui::ColorImage) -> Result<(), String> {
    let (w, h) = (image.size[0] as u32, image.size[1] as u32);
    let mut bytes = Vec::with_capacity((w * h * 4) as usize);
    for px in &image.pixels {
        let a = px.a();
        if a == 255 {
            bytes.extend_from_slice(&[px.r(), px.g(), px.b(), 255]);
        } else {
            let arr = px.to_srgba_unmultiplied();
            bytes.extend_from_slice(&arr);
        }
    }
    let file = std::fs::File::create(path).map_err(|e| e.to_string())?;
    let writer = std::io::BufWriter::new(file);
    let mut encoder = png::Encoder::new(writer, w, h);
    encoder.set_color(png::ColorType::Rgba);
    encoder.set_depth(png::BitDepth::Eight);
    let mut writer = encoder.write_header().map_err(|e| e.to_string())?;
    writer.write_image_data(&bytes).map_err(|e| e.to_string())?;
    Ok(())
}

pub fn combo_string(ui: &mut Ui, value: &mut String, options: &[String], width: f32) {
    egui::ComboBox::from_id_salt(("combo", value.clone(), options.len()))
        .selected_text(value.clone())
        .width(width)
        .show_ui(ui, |ui| {
            for option in options {
                if ui.selectable_label(value == option, option).clicked() {
                    *value = option.clone();
                }
            }
        });
}

pub fn text_field(ui: &mut Ui, label: &str, value: &mut String, width: f32) {
    ui.vertical(|ui| {
        field_label(ui, label);
        let w = width.min(ui.available_width()).max(40.0);
        ui.add_sized(
            [w, 24.0],
            egui::TextEdit::singleline(value).desired_width(w),
        );
    });
}

pub fn text_area(ui: &mut Ui, label: &str, value: &mut String, rows: usize) {
    ui.vertical(|ui| {
        field_label(ui, label);
        let w = ui.available_width();
        ui.add_sized(
            [w, 18.0 + rows as f32 * 18.0],
            egui::TextEdit::multiline(value)
                .desired_rows(rows)
                .desired_width(w),
        );
    });
}

fn section_smart(
    ui: &mut Ui,
    letter: &str,
    name: &str,
    check: &model::SmartCheck,
    add: impl FnOnce(&mut Ui),
) {
    ui.add_space(6.0);
    glass_frame_flat(12, 12, 150).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.horizontal(|ui| {
            let tone = if check.valid { Tone::Green } else { Tone::Amber };
            let (fg, bg) = tone_colors(tone);
            let (r, _) = ui.allocate_exact_size(Vec2::splat(24.0), Sense::hover());
            ui.painter().rect_filled(r, CornerRadius::same(7), bg);
            ui.painter().text(
                r.center(),
                Align2::CENTER_CENTER,
                letter,
                FontId::proportional(12.0),
                fg,
            );
            ui.label(RichText::new(name).size(12.5).color(ink()));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(
                    RichText::new(format!("{}/{}", check.score, check.total))
                        .size(9.5)
                        .color(if check.valid { tone_colors(Tone::Green).0 } else { muted() }),
                );
                if let Some(note) = check.notes.first() {
                    ui.label(RichText::new(note).size(9.0).color(tone_colors(Tone::Amber).0));
                }
            });
        });
        add(ui);
        if !check.missing.is_empty() {
            ui.add_space(2.0);
            ui.label(
                RichText::new(format!("À compléter : {}", check.missing.join(" · ")))
                    .size(9.2)
                    .color(tone_colors(Tone::Amber).0),
            );
        }
    });
}

impl Dossier {
    pub fn kind_label(&self) -> &'static str {
        match self.kind.as_str() {
            "entite" => "Site / entité",
            "client" => "Mission client",
            "formation" => "Cas de formation",
            _ => "Entreprise",
        }
    }
}

impl eframe::App for RiskApp {
    fn update(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {
        self.update_app(ctx, frame);
        if self.screenshot.is_none() {
            #[cfg(not(target_arch = "wasm32"))]
            self.updates.render(ctx);
        }
    }
}
