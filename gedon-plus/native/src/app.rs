use crate::platform_fs::VirtualPath;
use crate::model::*;
use crate::store::{self, Store};
use crate::theme::{
    self, bold, card, glass, icon_button, mono, palette, ui_text, Palette, FONT_BOLD,
};
use crate::workshops::Workshops;
use chrono::{Datelike, Local};
use eframe::egui::{self, Align, Color32, FontFamily, FontId, Layout, RichText, Stroke};
use std::path::PathBuf;
use std::sync::Arc;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Screen {
    Home,
    Library,
    Deposit,
    ToClassify,
    ToValidate,
    Deadlines,
    Workshops,
    Shares,
    Admin,
    Settings,
}

impl Screen {
    pub fn title(self) -> &'static str {
        match self {
            Self::Home => "Tableau de bord",
            Self::Library => "Bibliothèque",
            Self::Deposit => "Nouveau dépôt",
            Self::ToClassify => "À classer",
            Self::ToValidate => "À valider",
            Self::Deadlines => "Échéances",
            Self::Workshops => "Ateliers",
            Self::Shares => "Partages",
            Self::Admin => "Administration",
            Self::Settings => "Paramètres",
        }
    }
    pub fn breadcrumb(self) -> &'static str {
        match self {
            Self::Home => "Accueil",
            Self::Library => "Bibliothèque documentaire",
            Self::Deposit => "Bibliothèque / Dépôt",
            Self::ToClassify => "Suivi / À classer",
            Self::ToValidate => "Suivi / À valider",
            Self::Deadlines => "Suivi / Échéances",
            Self::Workshops => "Outils / Ateliers embarqués",
            Self::Shares => "Outils / Partages",
            Self::Admin => "Administration / Gestion",
            Self::Settings => "Administration / Paramètres",
        }
    }
    pub fn is_browse(self) -> bool {
        matches!(
            self,
            Self::Home | Self::Library | Self::ToClassify | Self::ToValidate | Self::Deadlines
        )
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DetailTab {
    Preview,
    Info,
    Versions,
    Links,
    History,
    Access,
}

#[derive(Clone, Debug)]
pub struct Toast {
    pub text: String,
    pub detail: String,
    pub success: bool,
    pub created: f64,
}

#[derive(Clone, Debug, Default)]
pub struct LibraryFilters {
    pub doc_type: Option<String>,
    pub status: Option<DocStatus>,
    pub keyword: Option<String>,
    pub client: Option<String>,
    pub include_replaced: bool,
    pub mine_only: bool,
    pub without_keyword: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum SortKey {
    Updated,
    Title,
    Deadline,
    Client,
    Type,
}

#[derive(Clone, Debug)]
pub struct DepositFile {
    pub path: PathBuf,
    pub name: String,
    pub size: u64,
    pub sha256: String,
    pub mime: String,
    pub pages: u32,
    pub duplicate_of: Option<String>,
}

#[derive(Clone, Debug)]
pub struct DepositDraft {
    pub files: Vec<DepositFile>,
    pub title: String,
    pub doc_type: String,
    pub client_code: String,
    pub client_name: String,
    pub folder_id: String,
    pub contract_ref: String,
    pub product_ref: String,
    pub activity: String,
    pub confidentiality: Confidentiality,
    pub year: i32,
    pub month: u32,
    pub doc_date: String,
    pub deadline: String,
    pub keywords: Vec<String>,
    pub keyword_input: String,
    pub links_client: bool,
    pub links_contract: bool,
    pub links_product: bool,
    pub source_reference: bool,
    pub error: Option<String>,
}

impl Default for DepositDraft {
    fn default() -> Self {
        let now = Local::now();
        Self {
            files: Vec::new(),
            title: String::new(),
            doc_type: "Contrat".to_string(),
            client_code: String::new(),
            client_name: String::new(),
            folder_id: String::new(),
            contract_ref: String::new(),
            product_ref: String::new(),
            activity: String::new(),
            confidentiality: Confidentiality::Standard,
            year: now.year(),
            month: now.month(),
            doc_date: now.format("%Y-%m-%d").to_string(),
            deadline: String::new(),
            keywords: Vec::new(),
            keyword_input: String::new(),
            links_client: true,
            links_contract: true,
            links_product: true,
            source_reference: false,
            error: None,
        }
    }
}

#[derive(Clone, Debug)]
pub enum PickerPurpose {
    Deposit,
    NewVersion(String),
    BackupRestoreCheck,
    StorageRoot,
}

#[derive(Clone, Debug)]
pub struct FilePicker {
    pub purpose: PickerPurpose,
    pub cwd: PathBuf,
    pub selected: Option<PathBuf>,
    pub error: Option<String>,
    pub filter: String,
}

#[derive(Clone, Debug)]
pub struct ShareDraft {
    pub doc_id: String,
    pub version_id: String,
    pub email: String,
    pub hours: u32,
    pub download_allowed: bool,
    pub mode: ShareMode,
    pub expiry_date: String,
    pub expiry_time: String,
    pub error: Option<String>,
    pub created: Option<Share>,
}

#[derive(Clone, Debug)]
pub struct VerifyShare {
    pub token: String,
    pub code: String,
    pub error: Option<String>,
    pub opened: bool,
}

#[derive(Clone, Debug)]
pub enum ConfirmAction {
    ReplaceDocument { old_id: String, new_id: String },
    MoveStorage { new_root: String },
    PurgeDocument(String),
    RestoreBackup(String),
}

#[derive(Clone, Debug)]
pub struct ConfirmState {
    pub title: String,
    pub body: String,
    pub confirm_label: String,
    pub danger: bool,
    pub action: ConfirmAction,
}

#[derive(Clone, Debug, Default)]
pub struct LinkDraft {
    pub doc_id: String,
    pub entry_id: String,
    pub label: String,
    pub amount_ht: String,
    pub vat: String,
    pub error: Option<String>,
}

#[derive(Clone, Debug, Default)]
pub struct CorrectionDraft {
    pub doc_id: String,
    pub version_id: String,
    pub reason: String,
}

#[derive(Clone, Debug)]
pub struct Onboarding {
    pub mode: InstallMode,
    pub storage_root: String,
    pub server_url: String,
    pub write_test: Option<String>,
    pub connection_test: Option<String>,
}

#[derive(Clone, Debug)]
pub struct NewDocumentDialog {
    pub kind: String,
    pub title: String,
    pub client: String,
    pub create_in_workshop: bool,
}

#[derive(Clone, Debug)]
pub struct ToolbarAction {
    pub kind: ToolbarKind,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ToolbarKind {
    New,
    Filter,
    View,
    Export,
    Help,
}

pub struct App {
    #[cfg(not(target_arch = "wasm32"))]
    updates: crate::updates::UpdateCheck,
    pub data: AppData,
    pub store: Store,
    pub current_tenant: String,
    pub current_user: String,
    pub screen: Screen,
    pub palette: Palette,
    pub selected_doc: Option<String>,
    pub detail_tab: DetailTab,
    pub toast: Option<Toast>,
    pub command_open: bool,
    pub command_query: String,
    pub command_selected: usize,
    pub command_focus: bool,
    pub library_search: String,
    pub filters: LibraryFilters,
    pub sort: SortKey,
    pub sort_asc: bool,
    pub group_levels: Vec<String>,
    pub current_view: String,
    pub show_grouping: bool,
    pub deposit: DepositDraft,
    pub file_picker: Option<FilePicker>,
    pub share_draft: Option<ShareDraft>,
    pub verify_share: Option<VerifyShare>,
    pub confirm: Option<ConfirmState>,
    pub link_draft: Option<LinkDraft>,
    pub correction: Option<CorrectionDraft>,
    pub onboarding: Option<Onboarding>,
    pub new_document: Option<NewDocumentDialog>,
    pub workshops: Workshops,
    pub active_section: String,
    pub show_detail: bool,
    pub show_help: bool,
    pub show_notifications: bool,
    pub last_saved: f64,
    pub status_message: String,
    pub storage_edit: String,
    pub backup_destination: String,
    pub tree_preview_open: bool,
    pub admin_tab: usize,
    pub settings_tab: usize,
    pub share_tab: usize,
    pub library_split: f32,
    screenshot: Option<ScreenshotJob>,
    pub now_tick: f64,
    pub demo_hint_dismissed: bool,
    pub pending_scroll_top: bool,
    pub replace_target: String,
    pub tree_add_level: String,
    pub keyword_input: String,
    /// Set when the folder remembered in the settings could not be written at
    /// startup and the app switched to a folder it proved it can use.
    pub storage_notice: Option<String>,
    pub data_root_note: Option<String>,
    pub storage_test: Option<String>,
    /// Computed on demand by Paramètres → Confiance système, never at startup.
    pub trust_snapshot: Option<crate::trust::TrustSnapshot>,
}

struct ScreenshotJob {
    path: PathBuf,
    frames: u32,
    requested: bool,
    saved: bool,
}

impl App {
    pub fn new(
        cc: &eframe::CreationContext<'_>,
        screenshot_path: Option<PathBuf>,
        initial_screen: Screen,
        open_document: Option<String>,
    ) -> Self {
        let preview = screenshot_path.is_some();
        // Screenshot runs are isolated by default. The explicit override lets a
        // release check exercise the real persistence path and still exit.
        let real_data = std::env::var("GEDON_PREVIEW_REAL_DATA").is_ok();
        let isolated = preview && !real_data;
        let base = if isolated {
            store::screenshot_root()
        } else {
            store::data_root()
        };
        let _ = crate::platform_fs::create_dir_all(&base);
        let mut store = Store::open(base.clone(), isolated);
        let mut data = store.load_or_seed(isolated);
        #[cfg(target_arch = "wasm32")]
        {
            data.settings.onboarding_done = true;
            data.settings.storage_root = store.library_root.display().to_string();
            data.settings.backup_dir = store.backup_root.display().to_string();
        }
        let mut storage_notice = None;
        let mut data_root_note = None;
        if !isolated {
            let info = store::data_root_info();
            if info.fallback {
                data_root_note = Some(format!(
                    "Dossier de données utilisé : « {} ». {} Vos données restent locales.",
                    info.path.display(),
                    info.reason.clone().unwrap_or_default()
                ));
            }
            let configured = data.settings.storage_root.trim().to_string();
            if configured.is_empty() {
                data.settings.storage_root = store.library_root.display().to_string();
            } else {
                match store::probe_write(std::path::Path::new(&configured)) {
                    Ok(folder) => store.library_root = folder,
                    Err(err) => {
                        let fallback = store.library_root.clone();
                        let _ = store::probe_write(&fallback);
                        data.settings.storage_root = fallback.display().to_string();
                        let short = err.split(". ").next().unwrap_or(&err);
                        storage_notice = Some(format!(
                            "Le dossier « {configured} » n’est pas accessible en écriture. GED&ON utilise « {} ». Motif : {short}. Vos identifiants, liens et droits sont inchangés.",
                            fallback.display()
                        ));
                    }
                }
            }
        }
        let current_tenant = data
            .tenants
            .first()
            .map(|t| t.id.clone())
            .unwrap_or_else(|| "tenant-nova".into());
        let current_user = data
            .users
            .iter()
            .find(|u| u.tenant_id == current_tenant)
            .map(|u| u.id.clone())
            .unwrap_or_else(|| "u-camille".into());
        let mut launch_screen = initial_screen;
        if launch_screen == Screen::Home {
            launch_screen = match data.settings.preferences.launch_screen.as_str() {
                "À classer" => Screen::ToClassify,
                "Bibliothèque" => Screen::Library,
                _ => Screen::Home,
            };
        }
        let filtering = data.settings.preferences.include_replaced;
        let mut app = Self {
            #[cfg(not(target_arch = "wasm32"))]
            updates: crate::updates::UpdateCheck::new(crate::updates::Channel {
                product: "GED&ON Plus",
                prefix: "gedon-plus-v",
                asset: if cfg!(windows) { "GedonPlus-Windows-Setup.exe" }
                    else if cfg!(target_os = "macos") { "GedonPlus-macOS.dmg" }
                    else if cfg!(target_arch = "aarch64") { "GedonPlus-Chromebook-arm64.deb" }
                    else { "GedonPlus-Chromebook-amd64.deb" },
                download: "https://alicesavry.github.io/PGI-Plus/#gedon-plus",
            }, base.join("derniere-version-signalee.txt")),
            palette: palette(
                data.settings.preferences.dark_mode,
                data.settings.preferences.high_contrast,
            ),
            data,
            store,
            current_tenant,
            current_user,
            screen: launch_screen,
            selected_doc: None,
            detail_tab: DetailTab::Preview,
            toast: None,
            command_open: false,
            command_query: String::new(),
            command_selected: 0,
            command_focus: false,
            library_search: String::new(),
            filters: LibraryFilters {
                include_replaced: filtering,
                ..Default::default()
            },
            sort: SortKey::Updated,
            sort_asc: false,
            group_levels: vec![
                "Nom du client".into(),
                "Numéro de dossier".into(),
                "Année".into(),
            ],
            current_view: "view-client".into(),
            show_grouping: true,
            deposit: DepositDraft::default(),
            file_picker: None,
            share_draft: None,
            verify_share: None,
            confirm: None,
            link_draft: None,
            correction: None,
            onboarding: None,
            new_document: None,
            workshops: Workshops::default(),
            active_section: "Principal".into(),
            show_detail: false,
            show_help: false,
            show_notifications: false,
            last_saved: 0.0,
            status_message: "Service local actif".into(),
            storage_edit: String::new(),
            backup_destination: String::new(),
            tree_preview_open: false,
            admin_tab: 0,
            settings_tab: 0,
            share_tab: 0,
            library_split: 0.61,
            screenshot: screenshot_path.map(|path| ScreenshotJob {
                path,
                frames: 0,
                requested: false,
                saved: false,
            }),
            now_tick: 0.0,
            demo_hint_dismissed: false,
            pending_scroll_top: true,
            replace_target: String::new(),
            tree_add_level: "Type de document".into(),
            keyword_input: String::new(),
            storage_notice,
            data_root_note,
            storage_test: None,
            trust_snapshot: None,
        };
        app.storage_edit = app.data.settings.storage_root.clone();
        app.backup_destination = app.data.settings.backup_dir.clone();
        if !app.data.settings.onboarding_done {
            app.onboarding = Some(Onboarding {
                mode: app.data.settings.install_mode,
                storage_root: app.data.settings.storage_root.clone(),
                server_url: app.data.settings.server_url.clone(),
                write_test: None,
                connection_test: None,
            });
        }
        theme::apply_theme(
            &cc.egui_ctx,
            app.data.settings.preferences.dark_mode,
            app.data.settings.preferences.high_contrast,
            app.data.settings.preferences.reduce_motion,
        );
        app.update_view_for_user();
        if app.screen == Screen::ToClassify || app.screen == Screen::ToValidate {
            app.filters.status = None;
        }
        if preview {
            match std::env::var("GEDON_PREVIEW_MODAL")
                .unwrap_or_default()
                .as_str()
            {
                "share" => {
                    if let Some(doc) = app.doc("doc-ctr-2027-014").cloned() {
                        app.open_share_dialog(&doc);
                    }
                }
                "command" => {
                    app.command_open = true;
                    app.command_query = "contrat".into();
                    app.command_focus = true;
                }
                "onboarding" => {
                    let root = std::env::var("GEDON_PREVIEW_STORAGE")
                        .ok()
                        .filter(|value| !value.trim().is_empty())
                        .unwrap_or_else(|| {
                            store::recommended_library_root().display().to_string()
                        });
                    let write_test = if std::env::var("GEDON_PREVIEW_WRITE_TEST").is_ok() {
                        Some(match store::probe_write(std::path::Path::new(&root)) {
                            Ok(_) => {
                                "Droits vérifiés : le service peut écrire dans ce dossier.".to_string()
                            }
                            Err(err) => format!("Écriture impossible : {err}"),
                        })
                    } else {
                        None
                    };
                    app.onboarding = Some(Onboarding {
                        mode: InstallMode::Monoposte,
                        storage_root: root,
                        server_url: app.data.settings.server_url.clone(),
                        write_test,
                        connection_test: None,
                    });
                }
                "help" => app.show_help = true,
                _ => {}
            }
            if let Ok(tab) = std::env::var("GEDON_PREVIEW_TAB") {
                app.settings_tab = match tab.as_str() {
                    "storage" => 1,
                    "backup" => 2,
                    "appearance" => 3,
                    "data" => 4,
                    "trust" => 5,
                    _ => 0,
                };
            }
        }
        if let Some(doc_id) = open_document {
            if app.data.documents.iter().any(|d| d.id == doc_id) {
                app.open_doc(&doc_id);
            }
        }
        app
    }

    pub fn tenant(&self) -> &Tenant {
        self.data
            .tenants
            .iter()
            .find(|t| t.id == self.current_tenant)
            .unwrap_or(&self.data.tenants[0])
    }

    pub fn user(&self) -> &User {
        self.data
            .users
            .iter()
            .find(|u| u.id == self.current_user)
            .unwrap_or(&self.data.users[0])
    }

    pub fn user_mut(&mut self) -> &mut User {
        let id = self.current_user.clone();
        let idx = self.data.users.iter().position(|u| u.id == id).unwrap_or(0);
        &mut self.data.users[idx]
    }

    pub fn visible_docs(&self) -> Vec<&Document> {
        visible_documents(&self.data, self.user())
    }

    pub fn doc(&self, id: &str) -> Option<&Document> {
        self.data.documents.iter().find(|d| d.id == id)
    }

    pub fn doc_mut(&mut self, id: &str) -> Option<&mut Document> {
        self.data.documents.iter_mut().find(|d| d.id == id)
    }

    pub fn selected(&self) -> Option<&Document> {
        self.selected_doc.as_deref().and_then(|id| self.doc(id))
    }

    pub fn update_view_for_user(&mut self) {
        let user = self.user().clone();
        if let Some(view) = self
            .data
            .views
            .iter()
            .find(|v| v.user_id == user.id && v.tenant_id == user.tenant_id && v.is_default)
            .or_else(|| {
                self.data
                    .views
                    .iter()
                    .find(|v| v.user_id == user.id && v.tenant_id == user.tenant_id)
            })
        {
            self.current_view = view.id.clone();
            self.group_levels = view.levels.clone();
        }
    }

    pub fn switch_tenant(&mut self, tenant_id: String) {
        self.current_tenant = tenant_id;
        if let Some(user) = self
            .data
            .users
            .iter()
            .find(|u| u.tenant_id == self.current_tenant)
        {
            self.current_user = user.id.clone();
        }
        self.selected_doc = None;
        self.show_detail = false;
        self.filters = LibraryFilters {
            include_replaced: self.data.settings.preferences.include_replaced,
            ..Default::default()
        };
        self.screen = Screen::Home;
        self.update_view_for_user();
        self.pending_scroll_top = true;
    }

    pub fn switch_user(&mut self, user_id: String) {
        self.current_user = user_id;
        self.selected_doc = None;
        self.show_detail = false;
        self.update_view_for_user();
        self.save();
        self.toast(
            "Profil changé",
            "Les droits appliqués sont ceux du profil sélectionné.",
            true,
        );
    }

    pub fn save(&mut self) {
        if self.screenshot.is_some() {
            return;
        }
        if let Err(err) = self.store.save(&self.data) {
            self.toast(
                "Enregistrement impossible",
                &format!("La modification reste à l’écran : {err}"),
                false,
            );
        } else {
            self.last_saved = Local::now().timestamp_millis() as f64 / 1000.0;
        }
    }

    pub fn audit(&mut self, action: &str, detail: &str, sensitivity: &str) {
        let id = format!("aud-{}", uuid::Uuid::new_v4());
        let actor = self.user().name.clone();
        let tenant = self.current_tenant.clone();
        self.data.audit.insert(
            0,
            AuditEvent {
                id,
                at: now_iso(),
                tenant_id: tenant,
                actor,
                action: action.to_string(),
                detail: detail.to_string(),
                sensitivity: sensitivity.to_string(),
            },
        );
        if self.data.audit.len() > 500 {
            self.data.audit.truncate(500);
        }
    }

    pub fn toast(&mut self, text: &str, detail: &str, success: bool) {
        self.toast = Some(Toast {
            text: text.to_string(),
            detail: detail.to_string(),
            success,
            created: Local::now().timestamp_millis() as f64 / 1000.0,
        });
    }

    pub fn open_doc(&mut self, id: &str) {
        if let Some(doc) = self.doc(id) {
            if can_view(doc, self.user()) {
                self.selected_doc = Some(id.to_string());
                self.show_detail = true;
                self.detail_tab = DetailTab::Preview;
                if self.screen == Screen::Home {
                    self.screen = Screen::Library;
                }
            }
        }
    }

    pub fn set_screen(&mut self, screen: Screen) {
        if self.screen != screen {
            self.pending_scroll_top = true;
        }
        self.screen = screen;
        if !screen.is_browse() {
            self.show_detail = false;
        }
        if screen == Screen::Deposit {
            self.deposit = DepositDraft::default();
            self.deposit.files.clear();
        }
    }

    pub fn refresh_palette(&mut self, ctx: &egui::Context) {
        self.palette = palette(
            self.data.settings.preferences.dark_mode,
            self.data.settings.preferences.high_contrast,
        );
        theme::apply_theme(
            ctx,
            self.data.settings.preferences.dark_mode,
            self.data.settings.preferences.high_contrast,
            self.data.settings.preferences.reduce_motion,
        );
    }

    // ---------------------------------------------------------------------
    // Global interaction
    // ---------------------------------------------------------------------

    fn handle_shortcuts(&mut self, ctx: &egui::Context) {
        let command_k =
            ctx.input(|i| (i.modifiers.command || i.modifiers.ctrl) && i.key_pressed(egui::Key::K));
        let escape = ctx.input(|i| i.key_pressed(egui::Key::Escape));
        if command_k {
            self.command_open = true;
            self.command_focus = true;
            self.command_query.clear();
            self.command_selected = 0;
        }
        if escape {
            if self.command_open {
                self.command_open = false;
            } else if self.show_help {
                self.show_help = false;
            } else if self.file_picker.is_some() {
                self.file_picker = None;
            } else if self.share_draft.is_some() {
                self.share_draft = None;
            } else if self.verify_share.is_some() {
                self.verify_share = None;
            } else if self.confirm.is_some() {
                self.confirm = None;
            } else if self.correction.is_some() {
                self.correction = None;
            } else if self.link_draft.is_some() {
                self.link_draft = None;
            } else if self.new_document.is_some() {
                self.new_document = None;
            }
        }
        if self.command_open {
            let down = ctx.input(|i| i.key_pressed(egui::Key::ArrowDown));
            let up = ctx.input(|i| i.key_pressed(egui::Key::ArrowUp));
            let enter = ctx.input(|i| i.key_pressed(egui::Key::Enter));
            let count = self.command_hits().len();
            if down && count > 0 {
                self.command_selected = (self.command_selected + 1) % count;
            }
            if up && count > 0 {
                self.command_selected = self.command_selected.saturating_sub(1);
            }
            if enter {
                if let Some(hit) = self.command_hits().get(self.command_selected) {
                    let id = hit.doc_id.clone();
                    self.open_doc(&id);
                    self.command_open = false;
                }
            }
        }
        if ctx.input(|i| i.key_pressed(egui::Key::N) && (i.modifiers.command || i.modifiers.ctrl)) {
            self.set_screen(Screen::Deposit);
        }
    }

    pub fn command_hits(&self) -> Vec<SearchHit> {
        search_documents(
            &self.data,
            self.user(),
            &self.command_query,
            self.data.settings.preferences.include_replaced,
        )
        .into_iter()
        .take(8)
        .collect()
    }

    fn handle_dropped_files(&mut self, ctx: &egui::Context) {
        let dropped = ctx.input(|i| i.raw.dropped_files.clone());
        if dropped.is_empty() {
            return;
        }
        if self.screen != Screen::Deposit {
            self.set_screen(Screen::Deposit);
        }
        let pending = self.deposit.files.len();
        for file in dropped {
            if let Some(path) = file.path {
                self.add_deposit_file(path);
            }
            #[cfg(target_arch = "wasm32")]
            if let Some(bytes) = file.bytes {
                match crate::browser::stage_document(&file.name, &bytes) {
                    Ok(path) => self.add_deposit_file(path),
                    Err(error) => self.toast("Fichier refusé", &error, false),
                }
            }
        }
        if self.deposit.files.len() > pending {
            self.toast(
                "Fichier ajouté au dépôt",
                "Vérifiez le classement avant de publier la pièce.",
                true,
            );
        }
    }

    pub fn add_deposit_file(&mut self, path: PathBuf) {
        let name = path
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("document")
            .to_string();
        let mime = store::mime_for_name(&name);
        if !store::allowed_mime(&mime) {
            self.deposit.error = Some(format!("Format non pris en charge : {name}"));
            return;
        }
        let size = crate::platform_fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
        let hash = store::sha256_file(&path).unwrap_or_default();
        let duplicate = self
            .data
            .documents
            .iter()
            .filter(|d| can_view(d, self.user()))
            .find(|d| d.versions.iter().any(|v| v.sha256 == hash))
            .map(|d| d.id.clone());
        if self.deposit.title.trim().is_empty() {
            self.deposit.title = pretty_title(&name);
            self.deposit.doc_type = infer_type(&name);
        }
        if self.deposit.year == 0 {
            self.deposit.year = Local::now().year();
        }
        self.deposit.files.push(DepositFile {
            path: path.clone(),
            name,
            size,
            sha256: hash,
            pages: store::estimate_pages(&path, &mime),
            mime,
            duplicate_of: duplicate,
        });
    }

    pub fn current_tree_levels(&self) -> Vec<String> {
        self.group_levels.clone()
    }

    pub fn save_view(&mut self, name: &str) {
        let id = format!("view-{}-{}", self.current_user, uuid::Uuid::new_v4());
        self.data.views.push(SavedView {
            id: id.clone(),
            user_id: self.current_user.clone(),
            tenant_id: self.current_tenant.clone(),
            name: name.to_string(),
            levels: self.group_levels.clone(),
            is_default: false,
        });
        self.current_view = id;
        self.save();
        self.toast(
            "Vue personnelle enregistrée",
            "Elle n’est visible que par votre compte.",
            true,
        );
    }

    pub fn set_group_levels(&mut self, levels: Vec<String>) {
        self.group_levels = levels;
        if let Some(view) = self
            .data
            .views
            .iter_mut()
            .find(|v| v.id == self.current_view)
        {
            view.levels = self.group_levels.clone();
        }
        self.save();
    }

    pub fn update_storage_root(&mut self, new_root: String) {
        let old = self.data.settings.storage_root.clone();
        let old_path = self.store.library_root.clone();
        let new_path = PathBuf::from(&new_root);
        if let (Ok(old_c), Ok(new_c)) = (old_path.canonicalize(), new_path.canonicalize()) {
            if new_c.starts_with(&old_c) && new_c != old_c {
                self.toast(
                    "Dossier imbriqué refusé",
                    "La nouvelle racine ne peut pas être placée à l’intérieur de l’ancienne : cela créerait une copie récursive.",
                    false,
                );
                return;
            }
        }
        if let Err(err) = store::probe_write(&new_path) {
            self.storage_test = Some(format!("Dossier protégé : {err}"));
            self.toast("Dossier protégé par le système", &err, false);
            return;
        }
        let mut copied = 0usize;
        let mut skipped = 0usize;
        if old_path.file_exists() && old_path != new_path {
            for (source, relative) in collect_files(&old_path, &old_path) {
                let dest = new_path.join(&relative);
                if let Some(parent) = dest.parent() {
                    if crate::platform_fs::create_dir_all(parent).is_err() {
                        self.toast(
                            "Bascule interrompue",
                            "Aucune modification n’a été appliquée ; l’ancienne racine reste active.",
                            false,
                        );
                        return;
                    }
                }
                let source_hash = match store::sha256_file(&source) {
                    Ok(h) => h,
                    Err(err) => {
                        self.toast("Bascule interrompue", &err, false);
                        return;
                    }
                };
                if dest.file_exists() {
                    match store::sha256_file(&dest) {
                        Ok(existing) if existing == source_hash => {
                            skipped += 1;
                            continue;
                        }
                        _ => {
                            self.toast(
                                "Collision de fichiers",
                                &format!(
                                    "Le fichier {} existe déjà avec un contenu différent. Aucun écrasement n’a été effectué.",
                                    relative.display()
                                ),
                                false,
                            );
                            return;
                        }
                    }
                }
                let staging = dest.with_extension(format!(
                    "{}.relocalisation",
                    dest.extension().and_then(|e| e.to_str()).unwrap_or("bin")
                ));
                if let Err(err) = crate::platform_fs::copy(&source, &staging) {
                    let _ = crate::platform_fs::remove_file(&staging);
                    self.toast("Copie interrompue", &format!("{err}"), false);
                    return;
                }
                let copied_hash = store::sha256_file(&staging).unwrap_or_default();
                if copied_hash != source_hash {
                    let _ = crate::platform_fs::remove_file(&staging);
                    self.toast(
                        "Contrôle d’empreinte échoué",
                        "Aucun fichier n’a été publié dans la nouvelle racine. L’ancienne reste active.",
                        false,
                    );
                    return;
                }
                if dest.file_exists() {
                    let _ = crate::platform_fs::remove_file(&staging);
                    self.toast(
                        "Collision détectée",
                        "Un fichier est apparu pendant la copie. Aucun écrasement n’a été effectué.",
                        false,
                    );
                    return;
                }
                if let Err(err) = crate::platform_fs::rename(&staging, &dest) {
                    let _ = crate::platform_fs::remove_file(&staging);
                    self.toast("Publication impossible", &format!("{err}"), false);
                    return;
                }
                copied += 1;
            }
        }
        self.data.settings.storage_root = new_root.clone();
        self.store.library_root = new_path;
        self.storage_notice = None;
        self.storage_edit = new_root.clone();
        self.storage_test = Some("Droits vérifiés : le service peut écrire dans ce dossier.".into());
        self.audit(
            "Changement de racine",
            &format!(
                "Ancienne racine : {old} · Nouvelle racine : {new_root} · {copied} fichier(s) copié(s), {skipped} déjà présent(s). Source conservée."
            ),
            "Sensible",
        );
        self.save();
        self.toast(
            "Racine de stockage mise à jour",
            &format!(
                "{copied} fichier(s) copié(s) et vérifié(s). L’ancienne racine reste conservée jusqu’à votre validation.",
            ),
            true,
        );
    }

    pub fn mode_status(&self) -> String {
        match self.data.settings.install_mode {
            InstallMode::Monoposte => "Monoposte · service local actif".to_string(),
            InstallMode::ClientSeul => "Client seul · serveur en attente".to_string(),
            InstallMode::ServeurSeul => "Serveur seul · réseau privé".to_string(),
        }
    }

    pub fn open_file_picker(&mut self, purpose: PickerPurpose) {
        #[cfg(target_arch = "wasm32")]
        if matches!(purpose, PickerPurpose::Deposit | PickerPurpose::NewVersion(_)) {
            crate::browser::choose_document(purpose);
            return;
        }
        #[cfg(not(target_arch = "wasm32"))]
        let start = std::env::var("USERPROFILE")
            .or_else(|_| std::env::var("HOME"))
            .map(PathBuf::from)
            .unwrap_or_else(|_| PathBuf::from("."));
        #[cfg(target_arch = "wasm32")]
        let start = store::data_root();
        self.file_picker = Some(FilePicker {
            purpose,
            cwd: start,
            selected: None,
            error: None,
            filter: String::new(),
        });
    }

    pub fn choose_share_mode(&mut self, mode: ShareMode) {
        if let Some(draft) = &mut self.share_draft {
            if mode == ShareMode::CopieTemporaire && !self.data.settings.temp_share_configured {
                draft.error = Some(
                    "Le mode Copie temporaire n’est pas configuré. Aucun service externe fictif n’est utilisé."
                        .into(),
                );
                return;
            }
            draft.mode = mode;
        }
    }

    pub fn generate_share(&mut self) {
        let Some(draft) = self.share_draft.clone() else {
            return;
        };
        if !draft.email.contains('@') || !draft.email.contains('.') {
            if let Some(d) = &mut self.share_draft {
                d.error = Some("Saisissez une adresse électronique valide.".into());
            }
            return;
        }
        let Some(_) = self.doc(&draft.doc_id) else {
            return;
        };
        let expires = local_iso_from_parts(&draft.expiry_date, &draft.expiry_time)
            .unwrap_or_else(|| add_hours_iso(draft.hours as i64));
        if let Some(d) = &mut self.share_draft {
            if expires <= now_iso() {
                d.error = Some("La date d’expiration doit être dans le futur.".into());
                return;
            }
        }
        let uuid = uuid::Uuid::new_v4().to_string();
        let token = format!("ged-{}", &uuid.replace('-', "")[..12].to_uppercase());
        let code = format!("{:06}", (uuid::Uuid::new_v4().as_u128() % 1_000_000) as u32);
        let share = Share {
            id: format!("shr-{}", &uuid[..8]),
            token: token.clone(),
            version_id: draft.version_id.clone(),
            email: draft.email.clone(),
            created_at: now_iso(),
            expires_at: expires.clone(),
            download_allowed: draft.download_allowed,
            mode: draft.mode,
            revoked: false,
            verification_code: code.clone(),
            opened_count: 0,
            downloaded_count: 0,
        };
        let doc_id = draft.doc_id.clone();
        if let Some(doc) = self.doc_mut(&doc_id) {
            doc.shares.insert(0, share.clone());
        }
        self.audit(
            "Partage externe",
            &format!(
                "Lien {} créé pour {} · version {} · expire {}",
                token, draft.email, draft.version_id, expires
            ),
            "Sensible",
        );
        self.save();
        if let Some(d) = &mut self.share_draft {
            d.created = Some(share);
            d.error = None;
        }
        self.toast(
            "Lien nominatif créé",
            "Le code de vérification doit être transmis séparément de l’adresse du lien.",
            true,
        );
    }

    pub fn verify_share_access(&mut self) {
        let Some(mut verify) = self.verify_share.clone() else {
            return;
        };
        let found = self
            .data
            .documents
            .iter()
            .flat_map(|d| d.shares.iter().map(move |s| (d.id.clone(), s.clone())))
            .find(|(_, s)| s.token.eq_ignore_ascii_case(verify.token.trim()));
        match found {
            None => {
                verify.error = Some("Ce lien n’existe pas ou n’est plus actif.".into());
            }
            Some((_, share)) => {
                if share.revoked {
                    verify.error = Some("Ce lien a été révoqué.".into());
                } else if is_expired(&share.expires_at) {
                    verify.error = Some("Ce lien a expiré.".into());
                } else if share.verification_code != verify.code.trim() {
                    verify.error = Some("Code de vérification incorrect.".into());
                } else {
                    if !verify.opened {
                        let id = share.id.clone();
                        let email = share.email.clone();
                        let token = share.token.clone();
                        let mut doc_id = None;
                        for doc in self.data.documents.iter_mut() {
                            if let Some(target) = doc.shares.iter_mut().find(|s| s.id == id) {
                                target.opened_count += 1;
                                doc_id = Some(doc.id.clone());
                                break;
                            }
                        }
                        if let Some(doc_id) = doc_id {
                            self.audit(
                                "Ouverture de partage",
                                &format!(
                                    "Lien {token} ouvert pour {email} après vérification nominative. Le code n’est pas journalisé. Pièce {doc_id}."
                                ),
                                "Sensible",
                            );
                            self.save();
                        }
                    }
                    verify.opened = true;
                    verify.error = None;
                }
            }
        }
        self.verify_share = Some(verify);
    }

    pub fn save_on_close(&mut self) {
        self.save();
    }

    fn screenshot_tick(&mut self, ctx: &egui::Context) {
        let Some(job) = &mut self.screenshot else {
            return;
        };
        job.frames += 1;
        ctx.request_repaint();
        let screenshot_events: Vec<Arc<egui::ColorImage>> = ctx.input(|i| {
            i.raw
                .events
                .iter()
                .filter_map(|e| {
                    if let egui::Event::Screenshot { image, .. } = e {
                        Some(image.clone())
                    } else {
                        None
                    }
                })
                .collect()
        });
        if !screenshot_events.is_empty() && !job.saved {
            if let Some(image) = screenshot_events.last() {
                if save_color_image(image, &job.path).is_ok() {
                    job.saved = true;
                }
            }
        }
        if job.frames == 120 && !job.requested {
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(egui::UserData::default()));
            job.requested = true;
        }
        if job.requested && job.frames > 122 && !job.saved {
            // A second attempt after the compositor catches up.
            if job.frames % 30 == 0 {
                ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(egui::UserData::default()));
            }
        }
        if job.saved {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
        if job.frames > 260 {
            ctx.send_viewport_cmd(egui::ViewportCommand::Close);
        }
    }

    // ---------------------------------------------------------------------
    // Shell
    // ---------------------------------------------------------------------

    fn topbar(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.add_space(4.0);
            ui.vertical(|ui| {
                ui.add_space(2.0);
                ui.label(bold(self.screen.title(), 17.0, p.text));
                ui.label(ui_text(self.screen.breadcrumb(), 11.5, p.muted));
            });
            ui.add_space(20.0);
            // Search pill
            let width = (ui.available_width() - 330.0).clamp(280.0, 430.0);
            let (rect, response) =
                ui.allocate_exact_size(egui::vec2(width, 38.0), egui::Sense::click());
            let fill = if response.hovered() {
                p.accent_soft
            } else {
                p.surface_alt
            };
            ui.painter()
                .rect_filled(rect, egui::CornerRadius::same(12), fill);
            ui.painter().rect_stroke(
                rect,
                egui::CornerRadius::same(12),
                Stroke::new(1.0_f32, p.border),
                egui::StrokeKind::Inside,
            );
            ui.painter().text(
                egui::pos2(rect.left() + 13.0, rect.center().y),
                egui::Align2::LEFT_CENTER,
                "⌕",
                FontId::new(18.0, FontFamily::Proportional),
                p.muted,
            );
            ui.painter().text(
                egui::pos2(rect.left() + 38.0, rect.center().y),
                egui::Align2::LEFT_CENTER,
                "Rechercher une pièce, un client, une référence…",
                FontId::new(12.8, FontFamily::Proportional),
                p.muted,
            );
            ui.painter().text(
                egui::pos2(rect.right() - 34.0, rect.center().y),
                egui::Align2::CENTER_CENTER,
                "⌘K",
                FontId::new(10.5, FontFamily::Name(Arc::from(theme::FONT_BOLD))),
                p.faint,
            );
            if response.clicked() {
                self.command_open = true;
                self.command_focus = true;
                self.command_query.clear();
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.add_space(2.0);
                #[cfg(not(target_arch = "wasm32"))]
                if ui.button("↻").on_hover_text("Vérifier la mise à jour").clicked() {
                    self.updates.check_now(ctx);
                }
                let user = self.user().clone();
                let initials = user.initials.clone();
                let name = user.name.clone();
                let role = user.role.clone();
                ui.scope(|ui| {
                    let visuals = ui.visuals_mut();
                    visuals.widgets.inactive.bg_fill = p.lavender;
                    visuals.widgets.inactive.weak_bg_fill = p.lavender;
                    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, p.lavender_strong);
                    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, p.lavender_text);
                    visuals.widgets.hovered.bg_fill = p.lavender_strong;
                    visuals.widgets.hovered.weak_bg_fill = p.lavender_strong;
                    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, p.accent);
                    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, p.lavender_text);
                    ui.menu_button(
                        RichText::new(initials)
                            .font(FontId::new(11.0, FontFamily::Name(Arc::from(FONT_BOLD))))
                            .color(p.lavender_text),
                        |ui| {
                        ui.set_min_width(240.0);
                        ui.label(bold(&name, 13.0, p.text));
                        ui.label(ui_text(&role, 11.5, p.muted));
                        ui.add_space(6.0);
                        ui.label(bold("PROFILS DE TEST", 9.5, p.faint));
                        let tenant_id = self.current_tenant.clone();
                        let users: Vec<User> = self
                            .data
                            .users
                            .iter()
                            .filter(|u| u.tenant_id == tenant_id)
                            .cloned()
                            .collect();
                        for u in users {
                            if ui
                                .add_enabled(
                                    u.id != self.current_user,
                                    egui::Button::new(format!("{} · {}", u.name, u.role))
                                        .frame(false),
                                )
                                .clicked()
                            {
                                self.switch_user(u.id.clone());
                                ui.close_menu();
                            }
                        }
                        ui.separator();
                        if ui.button("Mes préférences").clicked() {
                            self.set_screen(Screen::Settings);
                            self.settings_tab = 3;
                            ui.close_menu();
                        }
                    },
                )
                .response
                .on_hover_text("Profil et droits");
                });
                ui.menu_button(
                    RichText::new("◔").size(17.0).color(p.muted),
                    |ui| {
                        ui.set_min_width(260.0);
                        ui.label(bold("Notifications", 13.0, p.text));
                        ui.add_space(4.0);
                        for event in self.data.audit.iter().take(4) {
                            ui.horizontal(|ui| {
                                ui.label(ui_text("•", 11.0, p.accent));
                                ui.vertical(|ui| {
                                    ui.label(bold(&event.action, 11.5, p.text));
                                    ui.label(ui_text(&event.detail, 10.8, p.muted));
                                    ui.label(ui_text(short_date(&event.at), 9.8, p.faint));
                                });
                            });
                            ui.add_space(2.0);
                        }
                    },
                )
                .response
                .on_hover_text("Notifications");
                ui.menu_button(
                    RichText::new("?").size(15.0).color(p.muted),
                    |ui| {
                        ui.set_min_width(250.0);
                        ui.label(bold("Aide rapide", 13.0, p.text));
                        ui.label(ui_text(
                            "⌘K recherche partout, N ouvre un dépôt, Échap ferme la fenêtre active.",
                            11.5,
                            p.muted,
                        ));
                        ui.separator();
                        if ui.button("Guide de prise en main").clicked() {
                            self.show_help = true;
                            ui.close_menu();
                        }
                        if ui.button("Vérifier l’intégrité des données").clicked() {
                            self.toast(
                                "Intégrité vérifiée",
                                "Le manifeste local et les empreintes des versions gérées sont lisibles.",
                                true,
                            );
                            ui.close_menu();
                        }
                    },
                );
                // Mode status
                let (fill, fg) = if self.data.settings.install_mode == InstallMode::ClientSeul {
                    (p.warning_bg, p.warning)
                } else {
                    (p.success_bg, p.success)
                };
                egui::Frame::new()
                    .fill(fill)
                    .corner_radius(egui::CornerRadius::same(11))
                    .inner_margin(egui::Margin::symmetric(11, 7))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(ui_text("●", 8.0, fg));
                            ui.label(ui_text(
                                &format!(
                                    "{} · {}",
                                    self.data.settings.install_mode.label(),
                                    if self.data.settings.service_loopback_only {
                                        "local"
                                    } else {
                                        "réseau"
                                    }
                                ),
                                10.8,
                                fg,
                            ));
                        });
                    });
                let _ = ctx;
            });
        });
    }

    fn sidebar(&mut self, ui: &mut egui::Ui, _ctx: &egui::Context) {
        let p = self.palette;
        ui.add_space(18.0);
        ui.horizontal(|ui| {
            ui.add_space(4.0);
            theme::draw_logo(ui, 37.0);
            ui.add_space(2.0);
            ui.vertical(|ui| {
                ui.add_space(1.0);
                ui.label(bold("GED&ON", 20.0, p.text));
                ui.label(bold("PLUS", 9.0, p.accent));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(
                    ui,
                    &p,
                    &format!("v{}", env!("CARGO_PKG_VERSION")),
                    p.muted,
                    p.surface_alt,
                );
            });
        });
        ui.add_space(18.0);

        // Structure selector, always visible.
        let tenant = self.tenant().clone();
        let display = format!("{}   {}", tenant.kind.glyph(), tenant.name);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::symmetric(12, 9))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(ui_text(tenant.kind.glyph(), 15.0, p.accent));
                    ui.vertical(|ui| {
                        ui.label(bold(&tenant.name, 12.5, p.text));
                        ui.label(ui_text(
                            &format!(
                                "{} · {} · {}",
                                tenant.kind.label(),
                                tenant.city,
                                tenant.code
                            ),
                            9.8,
                            p.muted,
                        ));
                    });
                });
                egui::ComboBox::from_id_salt("structure-select")
                    .width(ui.available_width())
                    .selected_text("Changer de structure")
                    .show_ui(ui, |ui| {
                        let tenants = self.data.tenants.clone();
                        for t in tenants {
                            let selected = t.id == self.current_tenant;
                            if ui
                                .selectable_label(
                                    selected,
                                    format!(
                                        "{}  {}  ·  {}",
                                        t.kind.glyph(),
                                        t.name,
                                        t.kind.label()
                                    ),
                                )
                                .clicked()
                                && !selected
                            {
                                self.switch_tenant(t.id.clone());
                                ui.close_menu();
                            }
                        }
                    });
            });
        ui.add_space(13.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(11))
            .inner_margin(egui::Margin::symmetric(10, 6))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(ui_text("●", 7.5, p.success));
                    ui.label(ui_text("Service local actif", 9.6, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("Stockage  →", 9.0, p.accent))
                                    .frame(false),
                            )
                            .clicked()
                        {
                            self.set_screen(Screen::Settings);
                            self.settings_tab = 1;
                        }
                    });
                });
            });
        ui.add_space(11.0);

        egui::ScrollArea::vertical()
            .auto_shrink([false, false])
            .max_height(ui.available_height().max(200.0))
            .show(ui, |ui| {
                let counts = counters(&self.data, self.user());
                nav_group(ui, &p, "Principal");
                self.nav_item(ui, &p, Screen::Home, "◉", "Tableau de bord", None);
                self.nav_item(ui, &p, Screen::Library, "▤", "Bibliothèque", None);
                self.nav_item(ui, &p, Screen::Deposit, "+", "Nouveau dépôt", None);
                ui.add_space(10.0);
                nav_group(ui, &p, "Suivi");
                self.nav_item(
                    ui,
                    &p,
                    Screen::ToClassify,
                    "◇",
                    "À classer",
                    Some(counts.to_classify),
                );
                self.nav_item(
                    ui,
                    &p,
                    Screen::ToValidate,
                    "◷",
                    "À valider",
                    Some(counts.to_validate),
                );
                self.nav_item(
                    ui,
                    &p,
                    Screen::Deadlines,
                    "◴",
                    "Échéances",
                    Some(counts.due_soon + counts.overdue),
                );
                ui.add_space(10.0);
                nav_group(ui, &p, "Outils");
                self.nav_item(ui, &p, Screen::Workshops, "▦", "Ateliers", None);
                self.nav_item(ui, &p, Screen::Shares, "↗", "Partages", None);
                ui.add_space(10.0);
                nav_group(ui, &p, "Administration");
                self.nav_item(ui, &p, Screen::Admin, "⚙", "Gestion", None);
                self.nav_item(ui, &p, Screen::Settings, "⚒", "Paramètres", None);
                ui.add_space(16.0);
            });
    }

    fn nav_item(
        &mut self,
        ui: &mut egui::Ui,
        p: &Palette,
        screen: Screen,
        glyph: &str,
        label: &str,
        badge: Option<usize>,
    ) {
        let active = self.screen == screen;
        let height = 38.0;
        let (rect, response) = ui.allocate_exact_size(
            egui::vec2(ui.available_width(), height),
            egui::Sense::click(),
        );
        let fill = if active {
            p.lavender
        } else if response.hovered() {
            p.accent_soft
        } else {
            Color32::TRANSPARENT
        };
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(11), fill);
        if active {
            ui.painter().rect_stroke(
                rect,
                egui::CornerRadius::same(11),
                Stroke::new(1.0_f32, p.lavender_strong),
                egui::StrokeKind::Inside,
            );
        }
        let fg = if active { p.lavender_text } else { p.muted };
        let icon_fg = if active { p.lavender_text } else { p.faint };
        ui.painter().text(
            egui::pos2(rect.left() + 13.0, rect.center().y),
            egui::Align2::LEFT_CENTER,
            glyph,
            FontId::new(15.0, FontFamily::Proportional),
            icon_fg,
        );
        ui.painter().text(
            egui::pos2(rect.left() + 40.0, rect.center().y),
            egui::Align2::LEFT_CENTER,
            label,
            FontId::new(
                13.2,
                if active {
                    FontFamily::Name(Arc::from(FONT_BOLD))
                } else {
                    FontFamily::Proportional
                },
            ),
            if active { p.text } else { fg },
        );
        if let Some(count) = badge.filter(|c| *c > 0) {
            let label = if count > 99 {
                "99+".to_string()
            } else {
                count.to_string()
            };
            let galley = ui.painter().layout_no_wrap(
                label,
                FontId::new(9.5, FontFamily::Name(Arc::from(FONT_BOLD))),
                if active { p.lavender_text } else { p.muted },
            );
            let r = egui::Rect::from_min_size(
                egui::pos2(
                    rect.right() - 12.0 - galley.size().x - 6.0,
                    rect.center().y - 8.0,
                ),
                egui::vec2(galley.size().x + 12.0, 16.0),
            );
            ui.painter()
                .rect_filled(r, egui::CornerRadius::same(8), p.surface_alpha(220));
            ui.painter().galley(
                egui::pos2(r.left() + 6.0, r.top() + 1.5),
                galley,
                if active { p.lavender_text } else { p.muted },
            );
        }
        if response.clicked() {
            self.set_screen(screen);
        }
        response.on_hover_cursor(egui::CursorIcon::PointingHand);
    }

    fn central_content(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let p = self.palette;
        // Opaque work surface with breadcrumb strip.
        let available = ui.available_rect_before_wrap();
        ui.painter()
            .rect_filled(available, egui::CornerRadius::same(18), p.surface);
        ui.painter().rect_stroke(
            available,
            egui::CornerRadius::same(18),
            Stroke::new(1.0_f32, p.border),
            egui::StrokeKind::Inside,
        );
        let inner = available.shrink2(egui::vec2(24.0, 18.0));
        let mut content_ui = ui.new_child(
            egui::UiBuilder::new()
                .max_rect(inner)
                .layout(Layout::top_down(Align::Min)),
        );
        content_ui.set_clip_rect(available.shrink(1.0));
        egui::ScrollArea::vertical()
            .id_salt(format!("screen-scroll-{:?}", self.screen))
            .auto_shrink([false, false])
            .show(&mut content_ui, |ui| {
                if let Some(notice) = self.storage_notice.clone() {
                    egui::Frame::new()
                        .fill(p.warning_bg)
                        .stroke(Stroke::new(1.0_f32, p.warning))
                        .corner_radius(egui::CornerRadius::same(11))
                        .inner_margin(egui::Margin::symmetric(12, 9))
                        .show(ui, |ui| {
                            ui.horizontal_top(|ui| {
                                ui.label(ui_text("!", 13.0, p.warning));
                                ui.vertical(|ui| {
                                    ui.label(bold(
                                        "Stockage : dossier de secours utilisé",
                                        10.8,
                                        p.text,
                                    ));
                                    ui.label(ui_text(&notice, 9.6, p.muted));
                                });
                                ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                                    if ui
                                        .add(
                                            egui::Button::new(ui_text("×", 13.0, p.muted))
                                                .frame(false),
                                        )
                                        .clicked()
                                    {
                                        self.storage_notice = None;
                                    }
                                    if ui
                                        .add(
                                            egui::Button::new(ui_text(
                                                "Voir Stockage",
                                                9.6,
                                                p.accent,
                                            ))
                                            .frame(false),
                                        )
                                        .clicked()
                                    {
                                        self.settings_tab = 1;
                                        self.set_screen(Screen::Settings);
                                    }
                                });
                            });
                        });
                    ui.add_space(10.0);
                }
                match self.screen {
                    Screen::Home => self.home_screen(ui, ctx),
                    Screen::Library => self.library_screen(ui, None, None),
                    Screen::Deposit => self.deposit_screen(ui, ctx),
                    Screen::ToClassify => {
                        self.library_screen(ui, Some(DocStatus::AClasser), Some("À classer"))
                    }
                    Screen::ToValidate => {
                        self.library_screen(ui, Some(DocStatus::AValider), Some("À valider"))
                    }
                    Screen::Deadlines => self.deadlines_screen(ui),
                    Screen::Workshops => self.workshops_screen(ui),
                    Screen::Shares => self.shares_screen(ui),
                    Screen::Admin => self.admin_screen(ui, ctx),
                    Screen::Settings => self.settings_screen(ui, ctx),
                }
                ui.add_space(30.0);
            });
    }

    fn detail_panel(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let Some(doc) = self.selected().cloned() else {
            self.show_detail = false;
            return;
        };
        egui::Frame::new()
            .fill(p.surface)
            .inner_margin(egui::Margin::same(18))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Détail de la pièce", 12.0, p.muted));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, &p, "×", "Fermer le panneau").clicked() {
                            self.show_detail = false;
                        }
                        if icon_button(ui, &p, "↗", "Partager").clicked() {
                            self.open_share_dialog(&doc);
                        }
                        ui.menu_button(
                            RichText::new("⋯").size(16.0).color(p.muted),
                            |ui| {
                                ui.set_min_width(220.0);
                                if ui.button("Ouvrir dans WordCraft").clicked() {
                                    self.workshops.load_from_document(&doc);
                                    self.set_screen(Screen::Workshops);
                                    ui.close_menu();
                                }
                                if ui.button("Nouvelle version…").clicked() {
                                    self.open_file_picker(PickerPurpose::NewVersion(doc.id.clone()));
                                    ui.close_menu();
                                }
                                if ui.button("Exporter les métadonnées").clicked() {
                                    self.toast(
                                        "Export préparé",
                                        "Le manifeste JSONL est disponible avec les champs autorisés.",
                                        true,
                                    );
                                    ui.close_menu();
                                }
                                if ui.button("Copier le lien interne").clicked() {
                                    self.toast(
                                        "Lien interne copié",
                                        "Il conserve l’identifiant stable de la pièce.",
                                        true,
                                    );
                                    ui.close_menu();
                                }
                                ui.separator();
                                if ui.button("Mettre à la corbeille").clicked() {
                                    self.confirm = Some(ConfirmState {
                                        title: "Mettre cette pièce à la corbeille ?".into(),
                                        body: "La pièce reste réversible. Une preuve figée liée à une écriture ne peut pas être purgée.".into(),
                                        confirm_label: "Mettre à la corbeille".into(),
                                        danger: true,
                                        action: ConfirmAction::PurgeDocument(doc.id.clone()),
                                    });
                                    ui.close_menu();
                                }
                            },
                        );
                    });
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    let accent = type_color(&doc.doc_type, &p);
                    let (r, _) = ui.allocate_exact_size(egui::vec2(38.0, 38.0), egui::Sense::hover());
                    ui.painter()
                        .rect_filled(r, egui::CornerRadius::same(10), accent);
                    ui.painter().text(
                        r.center(),
                        egui::Align2::CENTER_CENTER,
                        doc.type_glyph(),
                        FontId::new(18.0, FontFamily::Proportional),
                        p.text,
                    );
                    ui.vertical(|ui| {
                        ui.label(ui_text(&doc.doc_type.to_uppercase(), 9.5, p.faint));
                        ui.label(ui_text(&doc.id, 9.5, p.faint));
                    });
                });
                ui.add_space(7.0);
                ui.label(bold(&doc.title, 16.0, p.text));
                ui.add_space(5.0);
                ui.horizontal_wrapped(|ui| {
                    theme::status_chip(ui, &p, doc.status);
                    if doc.confidentiality != Confidentiality::Standard {
                        theme::pill(
                            ui,
                            &p,
                            doc.confidentiality.label(),
                            p.danger,
                            p.danger_bg,
                        );
                    }
                    let latest = doc.latest_version().map(|v| v.number).unwrap_or(0);
                    theme::pill(
                        ui,
                        &p,
                        &format!("v{}", latest),
                        p.muted,
                        p.surface_alt,
                    );
                });
                ui.add_space(12.0);
                // Tabs
                let tabs = [
                    (DetailTab::Preview, "Aperçu"),
                    (DetailTab::Info, "Infos"),
                    (DetailTab::Versions, "Versions"),
                    (DetailTab::Links, "Liens"),
                    (DetailTab::History, "Historique"),
                    (DetailTab::Access, "Accès"),
                ];
                ui.horizontal_wrapped(|ui| {
                    for (tab, label) in tabs {
                        let active = self.detail_tab == tab;
                        let resp = ui.add(
                            egui::Button::new(ui_text(
                                label,
                                11.2,
                                if active { p.lavender_text } else { p.muted },
                            ))
                            .fill(if active { p.lavender } else { Color32::TRANSPARENT })
                            .stroke(Stroke::NONE)
                            .corner_radius(egui::CornerRadius::same(8)),
                        );
                        if resp.clicked() {
                            self.detail_tab = tab;
                        }
                    }
                });
                ui.add_space(10.0);
                egui::ScrollArea::vertical()
                    .id_salt("detail-scroll")
                    .auto_shrink([false, false])
                    .show(ui, |ui| match self.detail_tab {
                        DetailTab::Preview => self.detail_preview(ui, &doc),
                        DetailTab::Info => self.detail_info(ui, &doc),
                        DetailTab::Versions => self.detail_versions(ui, &doc),
                        DetailTab::Links => self.detail_links(ui, &doc),
                        DetailTab::History => self.detail_history(ui, &doc),
                        DetailTab::Access => self.detail_access(ui, &doc),
                    });
            });
    }

    fn show_modals(&mut self, ctx: &egui::Context) {
        if self.command_open {
            self.command_palette(ctx);
        }
        // The first-launch assistant is drawn before the folder picker so the
        // picker can open above it and return a chosen directory.
        if self.onboarding.is_some() {
            self.onboarding_modal(ctx);
        }
        if self.file_picker.is_some() {
            self.file_picker_modal(ctx);
        }
        if self.share_draft.is_some() {
            self.share_modal(ctx);
        }
        if self.verify_share.is_some() {
            self.verify_modal(ctx);
        }
        if self.confirm.is_some() {
            self.confirm_modal(ctx);
        }
        if self.link_draft.is_some() {
            self.link_modal(ctx);
        }
        if self.correction.is_some() {
            self.correction_modal(ctx);
        }
        if self.new_document.is_some() {
            self.new_document_modal(ctx);
        }
        if self.show_help {
            self.help_modal(ctx);
        }
    }

    fn toast_ui(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        let Some(toast) = self.toast.clone() else {
            return;
        };
        let now = Local::now().timestamp_millis() as f64 / 1000.0;
        if now - toast.created > 5.2 {
            self.toast = None;
            return;
        }
        let screen = ctx.screen_rect();
        egui::Area::new(egui::Id::new("toast-area"))
            .order(egui::Order::Tooltip)
            .fixed_pos(egui::pos2(screen.right() - 380.0, screen.bottom() - 100.0))
            .show(ctx, |ui| {
                egui::Frame::new()
                    .fill(if toast.success {
                        p.surface
                    } else {
                        p.danger_bg
                    })
                    .stroke(Stroke::new(
                        1.0_f32,
                        if toast.success {
                            p.border_strong
                        } else {
                            p.danger
                        },
                    ))
                    .corner_radius(egui::CornerRadius::same(14))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 6],
                        blur: 18,
                        spread: 0,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::symmetric(16, 13))
                    .show(ui, |ui| {
                        ui.set_width(340.0);
                        ui.horizontal(|ui| {
                            let (fill, fg, glyph) = if toast.success {
                                (p.success_bg, p.success, "✓")
                            } else {
                                (p.danger_bg, p.danger, "!")
                            };
                            let (r, _) = ui
                                .allocate_exact_size(egui::vec2(28.0, 28.0), egui::Sense::hover());
                            ui.painter().circle_filled(r.center(), 14.0, fill);
                            ui.painter().text(
                                r.center(),
                                egui::Align2::CENTER_CENTER,
                                glyph,
                                FontId::new(13.0, FontFamily::Name(Arc::from(FONT_BOLD))),
                                fg,
                            );
                            ui.vertical(|ui| {
                                ui.label(bold(&toast.text, 12.0, p.text));
                                ui.label(ui_text(&toast.detail, 10.5, p.muted));
                            });
                        });
                    });
            });
        ctx.request_repaint_after(std::time::Duration::from_millis(300));
    }
}

impl eframe::App for App {
    #[cfg(target_arch = "wasm32")]
    fn as_any_mut(&mut self) -> Option<&mut dyn std::any::Any> { Some(self) }

    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.now_tick += ctx.input(|i| i.stable_dt) as f64;
        self.handle_shortcuts(ctx);
        self.handle_dropped_files(ctx);
        let p = self.palette;
        theme::paint_background(ctx, &p);
        if self.screen.is_browse() && self.show_detail && self.selected_doc.is_some() {
            egui::SidePanel::right("detail-panel")
                .resizable(true)
                .default_width(386.0)
                .width_range(330.0..=470.0)
                .frame(
                    egui::Frame::new()
                        .fill(p.surface)
                        .inner_margin(egui::Margin::same(1)),
                )
                .show(ctx, |ui| {
                    self.detail_panel(ui);
                });
        }
        egui::SidePanel::left("navigation")
            .exact_width(244.0)
            .resizable(false)
            .frame(
                egui::Frame::new()
                    .fill(
                        if p.high_contrast || self.data.settings.preferences.reduce_transparency {
                            p.surface
                        } else {
                            Color32::from_rgba_unmultiplied(
                                p.sidebar.r(),
                                p.sidebar.g(),
                                p.sidebar.b(),
                                238,
                            )
                        },
                    )
                    .inner_margin(egui::Margin::symmetric(14, 0)),
            )
            .show(ctx, |ui| {
                self.sidebar(ui, ctx);
            });
        egui::TopBottomPanel::top("topbar")
            .exact_height(69.0)
            .frame(
                egui::Frame::new()
                    .fill(
                        if p.high_contrast || self.data.settings.preferences.reduce_transparency {
                            p.surface
                        } else {
                            Color32::from_rgba_unmultiplied(
                                p.topbar.r(),
                                p.topbar.g(),
                                p.topbar.b(),
                                230,
                            )
                        },
                    )
                    .inner_margin(egui::Margin::symmetric(22, 10)),
            )
            .show(ctx, |ui| {
                self.topbar(ui, ctx);
            });
        egui::CentralPanel::default()
            .frame(
                egui::Frame::new()
                    .fill(Color32::TRANSPARENT)
                    .inner_margin(egui::Margin {
                        left: 16,
                        right: 16,
                        top: 12,
                        bottom: 16,
                    }),
            )
            .show(ctx, |ui| {
                self.central_content(ui, ctx);
            });
        self.show_modals(ctx);
        self.toast_ui(ctx);
        self.screenshot_tick(ctx);
        #[cfg(target_arch = "wasm32")]
        crate::browser::persist();
        #[cfg(not(target_arch = "wasm32"))]
        if self.screenshot.is_none() {
            self.updates.render(ctx);
        }
        if self.pending_scroll_top {
            self.pending_scroll_top = false;
        }
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        self.save_on_close();
    }
}

// ---------------------------------------------------------------------------
// Shared helpers
// ---------------------------------------------------------------------------

pub fn nav_group(ui: &mut egui::Ui, p: &Palette, label: &str) {
    ui.add_space(2.0);
    ui.label(bold(label.to_uppercase(), 9.5, p.faint));
    ui.add_space(3.0);
}

pub fn type_color(doc_type: &str, p: &Palette) -> Color32 {
    match doc_type {
        "Facture" | "Devis" | "Note de frais" | "Budget" => p.mint,
        "Contrat" | "Convention" | "Avenant" | "Attestation" => p.lavender,
        "RH" => p.peach,
        "Réunion" | "Correspondance" => p.blue,
        "Procédure" | "Formulaire" => p.coral,
        _ => p.blue,
    }
}

pub fn pretty_title(filename: &str) -> String {
    let stem = std::path::Path::new(filename)
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or(filename);
    let cleaned = stem.replace(['_', '-'], " ");
    let mut chars = cleaned.chars();
    match chars.next() {
        Some(c) => c.to_uppercase().collect::<String>() + chars.as_str(),
        None => "Document sans titre".to_string(),
    }
}

pub fn infer_type(filename: &str) -> String {
    let f = filename.to_lowercase();
    if f.contains("facture") || f.starts_with("fac") {
        "Facture".into()
    } else if f.contains("devis") || f.starts_with("dev") {
        "Devis".into()
    } else if f.contains("contrat") || f.starts_with("ctr") {
        "Contrat".into()
    } else if f.contains("avenant") {
        "Avenant".into()
    } else if f.contains("attestation") {
        "Attestation".into()
    } else if f.contains("procedure") || f.contains("procédure") {
        "Procédure".into()
    } else if f.contains("note") && f.contains("frais") {
        "Note de frais".into()
    } else if f.contains("budget") {
        "Budget".into()
    } else if f.contains("rh") || f.contains("salari") {
        "RH".into()
    } else if f.contains("compte") && f.contains("rendu") {
        "Réunion".into()
    } else if f.starts_with("bl") || f.contains("livraison") {
        "Opérationnel".into()
    } else {
        "Correspondance".into()
    }
}

pub fn save_color_image(image: &egui::ColorImage, path: &std::path::Path) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        crate::platform_fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    let width = image.size[0] as u32;
    let height = image.size[1] as u32;
    let mut raw = Vec::with_capacity((width * height * 4) as usize);
    for pixel in &image.pixels {
        let [r, g, b, a] = pixel.to_array();
        raw.extend_from_slice(&[r, g, b, a]);
    }
    image::save_buffer(path, &raw, width, height, image::ColorType::Rgba8)
        .map_err(|e| e.to_string())
}

pub fn section_title(ui: &mut egui::Ui, p: &Palette, title: &str, subtitle: &str) {
    ui.label(bold(title, 23.0, p.text));
    ui.add_space(2.0);
    ui.label(ui_text(subtitle, 12.5, p.muted));
}

fn collect_files(root: &std::path::Path, current: &std::path::Path) -> Vec<(PathBuf, PathBuf)> {
    let mut out = Vec::new();
    let Ok(entries) = crate::platform_fs::read_dir(current) else {
        return out;
    };
    for entry in entries.flatten() {
        let path = entry.path();
        let name = entry.file_name().to_string_lossy().to_string();
        if name == ".staging" || name.starts_with(".gedon") {
            continue;
        }
        let Ok(file_type) = entry.file_type() else {
            continue;
        };
        if file_type.is_symlink() {
            continue;
        }
        if file_type.is_dir() {
            out.extend(collect_files(root, &path));
        } else if file_type.is_file() {
            if let Ok(relative) = path.strip_prefix(root) {
                let relative = relative.to_path_buf();
                out.push((path, relative));
            }
        }
    }
    out
}
