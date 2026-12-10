use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, Frame, Id, Layout, Margin, Modal, Pos2, Rect, RichText, ScrollArea,
    Sense, Stroke, StrokeKind, TextEdit, Ui, Vec2, ViewportCommand,
};
use std::path::PathBuf;
use std::time::Duration;
use web_time::Instant;

mod grid;
mod grid_view;
mod install;
mod model;
mod pdf;
mod pdf_view;
mod pgi;
mod rss;
mod sync;
mod billing;
mod backup_json;
#[cfg(not(target_arch = "wasm32"))]
mod desktop_files;
mod deckcraft;
mod theme;
mod views;
mod wordcraft;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/json.rs"]
mod json;
#[cfg(not(target_arch = "wasm32"))]
#[path = "../../../risk-plus/native/src/updates.rs"]
mod updates;
#[cfg(target_arch = "wasm32")]
mod browser;

use model::*;
use pgi::{ComptaTab, CourseDraft, DocKind, ExpenseDraft, RiskDraft, RiskFilter, SuiteModule};
use theme::*;
use std::sync::mpsc::Receiver;

const TAG_LIST: [&str; 6] = ["Produit", "Design", "Développement", "Recherche", "Marketing", "Ops"];
const ICONS: [&str; 8] = ["●", "◆", "▲", "■", "★", "☾", "☀", "✿"];

/// The original window title (`main.cjs:60`) and single-instance window name.
const WINDOW_TITLE: &str = "Projet Plus";
// Keep the unauthenticated development transport out of the public preview.
const NETWORK_SHARING_AVAILABLE: bool = false;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum View {
    Projects,
    Dashboard,
    Kanban,
    Gantt,
    Table,
    Docs,
    Pdf,
    Presentation,
    Charts,
    Watch,
    Crm,
    Billing,
    Suite,
    Compta,
    Risk,
    Rh,
    Learning,
    Ged,
    Links,
}

impl View {
    pub const ALL: [View; 19] = [
        View::Projects,
        View::Dashboard,
        View::Kanban,
        View::Gantt,
        View::Table,
        View::Docs,
        View::Pdf,
        View::Presentation,
        View::Charts,
        View::Watch,
        View::Crm,
        View::Billing,
        View::Suite,
        View::Compta,
        View::Risk,
        View::Rh,
        View::Learning,
        View::Ged,
        View::Links,
    ];
    /// The modules added for the PGI Plus suite. They use the suite tab strip
    /// and the shared suite data rather than the open project's tabs.
    pub fn is_suite(self) -> bool {
        matches!(self, View::Suite | View::Compta | View::Risk | View::Rh | View::Learning | View::Ged | View::Links)
    }
    /// The project-management area, including Gestion Plus and billing.
    pub fn is_project(self) -> bool {
        matches!(
            self,
            View::Projects
                | View::Dashboard
                | View::Kanban
                | View::Gantt
                | View::Table
                | View::Docs
                | View::Pdf
                | View::Presentation
                | View::Charts
                | View::Watch
                | View::Crm
                | View::Billing
        )
    }
    pub fn id(self) -> &'static str {
        match self {
            View::Projects => "projects",
            View::Dashboard => "dashboard",
            View::Kanban => "kanban",
            View::Gantt => "gantt",
            View::Table => "table",
            View::Docs => "docs",
            View::Pdf => "pdf",
            View::Presentation => "presentation",
            View::Charts => "charts",
            View::Watch => "watch",
            View::Crm => "crm",
            View::Billing => "billing",
            View::Suite => "suite",
            View::Compta => "compta",
            View::Risk => "risk",
            View::Rh => "rh",
            View::Learning => "learning",
            View::Ged => "ged",
            View::Links => "links",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            View::Projects => "Projets",
            View::Dashboard => "Tableau de bord",
            View::Kanban => "Kanban",
            View::Gantt => "Gantt",
            View::Table => "Gridcraft",
            View::Docs => "Wordcraft",
            View::Pdf => "PDFCraft",
            View::Presentation => "Deckcraft",
            View::Charts => "Graphiques",
            View::Watch => "Veille",
            View::Crm => "Gestion Plus",
            View::Billing => "Facturation",
            View::Suite => "PGI Plus",
            View::Compta => "Compta Plus",
            View::Risk => "Risk Plus",
            View::Rh => "RH Plus",
            View::Learning => "Learning Plus",
            View::Ged => "GED&ON Plus",
            View::Links => "Connexions",
        }
    }
    pub fn icon(self) -> Icon {
        match self {
            View::Projects => Icon::Portfolio,
            View::Dashboard => Icon::Home,
            View::Kanban => Icon::Board,
            View::Gantt => Icon::Timeline,
            View::Table => Icon::Table,
            View::Docs => Icon::Doc,
            View::Pdf => Icon::Pdf,
            View::Presentation => Icon::Presentation,
            View::Charts => Icon::Chart,
            View::Watch => Icon::Rss,
            View::Crm => Icon::Building,
            View::Billing => Icon::Euro,
            View::Suite => Icon::Box,
            View::Compta => Icon::Euro,
            View::Risk => Icon::Warning,
            View::Rh => Icon::UserPlus,
            View::Learning => Icon::Sparkle,
            View::Ged => Icon::Clip,
            View::Links => Icon::Link,
        }
    }
}

/// The four tabs of the shared Gestion Plus workspace. The original CrmView
/// has clients, products and quotes (CrmView.tsx:21); invoices are the
/// requested shared billing addition.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum CrmTab {
    Clients,
    Products,
    Quotes,
    Invoices,
}

impl CrmTab {
    pub fn label(self) -> &'static str {
        match self {
            CrmTab::Clients => "Clients",
            CrmTab::Products => "Produits",
            CrmTab::Quotes => "Devis",
            CrmTab::Invoices => "Factures",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum CrmForm {
    Client,
    Product,
    Quote,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ModalKind {
    None,
    Task,
    Settings,
    NewProject,
    ProjectEdit,
    ConfirmDeleteProject,
    Formula,
    Palette,
    About,
    Help,
    Import,
    PdfImport,
    ConfirmReset,
    Templates,
    GpLinks,
    SyncHelp,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum TaskTab {
    Details,
    Sub,
    Deps,
    Docs,
    Gp,
    Notes,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum TemplateKind {
    Doc,
    Deck,
}

#[derive(Clone)]
pub struct TaskDraft {
    pub task: Task,
    pub is_new: bool,
    pub tab: TaskTab,
    /// Text typed in the "new note" field of the checklist.
    pub note_input: String,
    /// Checklist row currently edited in place, by index.
    pub note_editing: Option<usize>,
    /// Focus the row that was just clicked.
    pub note_focus: bool,
    /// Focus the new-note field after one note was added.
    pub note_add_focus: bool,
}

impl TaskDraft {
    pub fn new(task: Task, is_new: bool, tab: TaskTab) -> TaskDraft {
        TaskDraft {
            task,
            is_new,
            tab,
            note_input: String::new(),
            note_editing: None,
            note_focus: false,
            note_add_focus: false,
        }
    }
}

/// One document shown in the fiche's contextual preview, above the task sheet.
/// The sheet stays open underneath, so a quick look never loses unsaved edits.
#[derive(Clone)]
pub struct DocPreview {
    pub kind: AttachKind,
    pub id: String,
    /// Worksheet shown for a Gridcraft workbook (local to the preview).
    pub sheet: usize,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum SettingsTab {
    Appearance,
    Project,
    Install,
    Data,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum SettingsSort {
    Due,
    Priority,
    Progress,
}

pub struct KanbanState {
    pub search: String,
    pub priority: Option<Priority>,
    pub sort: SettingsSort,
    pub mine_only: bool,
    pub compose: Option<Status>,
    pub compose_text: String,
    pub drag: Option<String>,
    pub hover_column: Option<Status>,
    /// Inline rename of one category (click its name in the column header).
    pub renaming: Option<Status>,
    pub rename_text: String,
    pub rename_focus: bool,
}

#[derive(Clone)]
pub struct GanttDrag {
    pub id: String,
    pub base_start: String,
    pub base_end: String,
    pub start_x: f32,
    pub moved: bool,
    pub resize: bool,
}

pub struct GanttState {
    pub px_day: f32,
    pub hide_done: bool,
    pub drag: Option<GanttDrag>,
    pub scroll_x: f32,
    pub pan_from: Option<(f32, f32)>,
    /// Empty = the whole project. Otherwise the step whose own Gantt is shown
    /// (the step and everything below it).
    pub scope: String,
    /// Steps whose sub-steps are folded in the list.
    pub collapsed: Vec<String>,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum SyncKind {
    Test,
    Pull,
    Push,
}

pub struct WatchState {
    pub search: String,
    pub filter: Option<Curation>,
    pub feed_url: String,
    pub feed_title: String,
    pub feed_category: String,
    pub method_open: bool,
    pub show_add: bool,
    pub import_path: String,
}

pub struct TableState {
    pub sort_col: usize,
    pub asc: bool,
    pub search: String,
}

/// Basic file-browser state for the PDFCraft import dialog. egui has no native
/// file picker, so the rebuild lists folders and .pdf files itself.
#[derive(Clone)]
pub struct PdfFileEntry {
    pub name: String,
    pub path: PathBuf,
    pub is_dir: bool,
    pub size: u64,
}

pub struct PdfState {
    pub selected_page: usize,
    pub browser_dir: PathBuf,
    pub browser_path: String,
    pub entries: Vec<PdfFileEntry>,
    pub error: Option<String>,
}

impl Default for PdfState {
    fn default() -> Self {
        PdfState {
            selected_page: 0,
            browser_dir: pdf_view::default_pdf_dir(),
            browser_path: String::new(),
            entries: Vec::new(),
            error: None,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum GridTab {
    Home,
    Insert,
    Formulas,
    Data,
    View,
}

#[derive(Clone)]
pub struct GridEditState {
    pub row: u16,
    pub col: u16,
    pub draft: String,
}

pub struct GridState {
    pub book: usize,
    pub sheet: usize,
    pub sel: (u16, u16),
    pub anchor: (u16, u16),
    pub editing: Option<GridEditState>,
    pub tab: GridTab,
    pub sidebar: bool,
    pub show_gridlines: bool,
    pub zoom: f32,
    pub rename_sheet: Option<String>,
    pub find: String,
    pub goto: String,
    pub scroll_to_sel: bool,
    pub showing_formulas: bool,
    pub focus_edit: bool,
}

impl Default for GridState {
    fn default() -> Self {
        GridState {
            book: 0,
            sheet: 0,
            sel: (0, 0),
            anchor: (0, 0),
            editing: None,
            tab: GridTab::Home,
            sidebar: true,
            show_gridlines: true,
            zoom: 1.0,
            rename_sheet: None,
            find: String::new(),
            goto: String::new(),
            scroll_to_sel: false,
            showing_formulas: false,
            focus_edit: false,
        }
    }
}

pub struct DocsState {
    pub editing: bool,
    pub draft: String,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum WordTab {
    Home,
    Insert,
    Layout,
    Review,
    View,
}

pub struct WordState {
    pub tab: WordTab,
    pub nav: bool,
    pub ruler: bool,
    pub watermark: bool,
    pub zoom: f32,
    pub sel: (usize, usize),
    pub find: String,
    pub replace: String,
    pub show_find: bool,
    pub margin: f32,
    pub landscape: bool,
    pub web: bool,
    pub draft_mode: bool,
}

impl Default for WordState {
    fn default() -> Self {
        WordState {
            tab: WordTab::Home,
            nav: true,
            ruler: true,
            watermark: false,
            zoom: 1.0,
            sel: (0, 0),
            find: String::new(),
            replace: String::new(),
            show_find: false,
            margin: 1.0,
            landscape: false,
            web: false,
            draft_mode: false,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum DeckTab {
    Home,
    Insert,
    SlideShow,
    View,
}

pub struct DeckState {
    pub presenting: bool,
    pub slide: usize,
    pub black: bool,
    pub notes: bool,
    pub sorter: bool,
    pub tab: DeckTab,
    pub zoom: f32,
}

impl Default for DeckState {
    fn default() -> Self {
        DeckState { presenting: false, slide: 0, black: false, notes: false, sorter: false, tab: DeckTab::Home, zoom: 1.0 }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ChartKind {
    Bar,
    Donut,
    Line,
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ChartDim {
    Status,
    Assignee,
    Tag,
}
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ChartMeasure {
    Count,
    Budget,
    Progress,
}

pub struct ChartState {
    pub kind: ChartKind,
    pub dim: ChartDim,
    pub measure: ChartMeasure,
    pub values: bool,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum NewProjectMode {
    Blank,
    Sample,
    Duplicate,
}

pub struct NewProjectState {
    pub name: String,
    pub mode: NewProjectMode,
}

#[derive(Clone)]
pub struct ProjectEditDraft {
    pub name: String,
    pub description: String,
    pub client_id: String,
    pub client_name: String,
    pub reference: String,
    pub accent: String,
}

#[derive(Clone)]
pub struct Toast {
    pub message: String,
    pub at: Instant,
}

/// The small form below the payment schedule. `editing` holds the id of the
/// stage being changed; empty means a new stage.
#[derive(Clone)]
pub struct TrancheDraft {
    pub label: String,
    pub percent_mode: bool,
    pub value: f64,
    pub trigger: TrancheTrigger,
    pub threshold: i32,
    pub due_date: String,
    pub editing: Option<String>,
}

impl Default for TrancheDraft {
    fn default() -> Self {
        TrancheDraft {
            label: "Nouvelle tranche".into(),
            percent_mode: true,
            value: 30.0,
            trigger: TrancheTrigger::Progress,
            threshold: 60,
            due_date: today_str(),
            editing: None,
        }
    }
}

pub struct App {
    /// The project currently open. `projects[active_project]` is kept in sync
    /// with this field, so every editor keeps working on one Workspace while
    /// the portfolio and the sidebar can show all of them.
    pub ws: Workspace,
    pub projects: Vec<Workspace>,
    /// One shared Gestion Plus database for every project: clients, catalogue,
    /// quotes and invoices are never duplicated per project.
    pub gestion: GestionDb,
    pub active_project: usize,
    pub portfolio_search: String,
    pub portfolio_attention_only: bool,
    pub project_edit: Option<(usize, ProjectEditDraft)>,
    pub delete_project: Option<usize>,
    pub appearance: Appearance,
    pub install: Install,
    pub people: Vec<Person>,
    pub view: View,
    pub rail_collapsed: bool,
    pub modal: ModalKind,
    pub task_draft: Option<TaskDraft>,
    /// A document opened from the fiche's Documents tab: a contextual window
    /// drawn above the task sheet, so the person keeps their place.
    pub doc_preview: Option<DocPreview>,
    pub settings_tab: SettingsTab,
    pub new_project: NewProjectState,
    pub formula_draft: Formula,
    pub palette_query: String,
    pub palette_sel: usize,
    pub import_path: String,
    pub menu_open: Option<&'static str>,
    pub menu_pos: Option<Pos2>,
    /// Position of the titlebar dossier switcher (None = closed). The person
    /// asked to move between dossiers directly, with the open one saved first.
    pub project_menu_pos: Option<Pos2>,
    /// True for the frame that opened the dossier menu, so its opening click
    /// does not immediately close it.
    pub project_menu_just_opened: bool,
    pub settings_menu_open: bool,
    pub docs_section_open: bool,
    pub decks_section_open: bool,
    pub undo: Vec<Workspace>,
    pub redo: Vec<Workspace>,
    pub dirty: bool,
    pub save_due: Option<Instant>,
    pub last_saved: Option<Instant>,
    pub toast: Option<Toast>,
    pub kanban: KanbanState,
    pub gantt: GanttState,
    pub table: TableState,
    pub grid: GridState,
    pub pdf: PdfState,    pub docs: DocsState,
    pub word: WordState,
    pub deck: DeckState,
    pub charts: ChartState,
    pub watch: WatchState,
    pub crm_tab: CrmTab,
    pub crm_query: String,
    pub crm_selected_quote: String,
    pub crm_form: Option<CrmForm>,
    pub crm_delete_armed: Option<String>,
    pub crm_client_draft: CrmClient,
    pub crm_product_draft: CrmProduct,
    pub crm_quote_client: String,
    pub crm_quote_title: String,
    pub crm_line_product: String,
    /// Shared invoice ledger filter.
    pub crm_invoice_query: String,
    pub tranche_draft: TrancheDraft,
    pub billing_delete_armed: Option<String>,
    /// PGI Plus module state. The suite data itself lives in
    /// `gestion.suite`, beside the commercial directory.
    pub compta_tab: ComptaTab,
    pub risk_filter: RiskFilter,
    pub risk_form: Option<RiskDraft>,
    pub expense_form: Option<ExpenseDraft>,
    pub course_form: Option<CourseDraft>,
    pub learning_person: String,
    pub hr_selected: String,
    pub ged_query: String,
    pub ged_kind: Option<DocKind>,
    pub ged_project: String,
    /// PGI Plus connections page: the selected plugin and its "à relier" filter.
    pub links_selected: SuiteModule,
    pub links_missing_only: bool,
    /// Two-click confirmation shared by the suite lists (delete arms, a second
    /// click removes).
    pub pgi_delete_armed: Option<String>,
    /// Screenshot-only hook: scroll the suite hub to its cross-module flows.
    pub suite_bottom: bool,
    pub watch_pending: Vec<String>,
    pub watch_rx: Option<Receiver<(String, Result<String, String>)>>,
    pub sync_rx: Option<Receiver<(SyncKind, Result<String, String>)>>,
    pub sync_busy: bool,
    pub templates_kind: TemplateKind,
    pub server: Option<sync::ServerHandle>,
    pub server_notice: String,
    pub confirm_reset: bool,
    pub screenshot_path: Option<PathBuf>,
    pub frame_count: u64,
    pub screenshot_requested: bool,
    pub done_screenshot: bool,
    pub started: Instant,
    pub fullscreen_request: Option<bool>,
    pub is_fullscreen: bool,
    pub quit_request: bool,
    #[cfg(not(target_arch = "wasm32"))]
    updates: updates::UpdateCheck,
}

impl App {
    fn check_updates(&mut self) {
        #[cfg(target_arch = "wasm32")]
        browser::check_update();
        #[cfg(not(target_arch = "wasm32"))]
        self.updates.request_manual();
    }

    pub fn new(cc: &eframe::CreationContext<'_>, screenshot_path: Option<PathBuf>, initial_view: View, initial_modal: Option<String>, pdf_import: Option<PathBuf>) -> App {
        install_fonts(&cc.egui_ctx);
        let (projects, active_project, appearance, install, people, gestion) = if screenshot_path.is_some() {
            (screenshot_projects(), 0, Appearance::default(), Install::default(), people(), GestionDb::seed())
        } else {
            load_projects()
        };
        let ws = projects.get(active_project).cloned().unwrap_or_else(seed_workspace);
        let mut app = App {
            ws,
            projects,
            gestion,
            active_project,
            portfolio_search: String::new(),
            portfolio_attention_only: false,
            project_edit: None,
            delete_project: None,
            appearance,
            install,
            people,
            view: initial_view,
            rail_collapsed: false,
            modal: ModalKind::None,
            task_draft: None,
            doc_preview: None,
            settings_tab: SettingsTab::Appearance,
            new_project: NewProjectState { name: "Mon nouveau projet".into(), mode: NewProjectMode::Blank },
            formula_draft: Formula { id: String::new(), name: String::new(), expression: String::new(), format: "currency".into() },
            palette_query: String::new(),
            palette_sel: 0,
            import_path: String::new(),
            menu_open: None,
            menu_pos: None,
            project_menu_pos: None,
            project_menu_just_opened: false,
            settings_menu_open: false,
            docs_section_open: true,
            decks_section_open: true,
            undo: Vec::new(),
            redo: Vec::new(),
            dirty: false,
            save_due: None,
            last_saved: None,
            toast: None,
            kanban: KanbanState {
                search: String::new(),
                priority: None,
                sort: SettingsSort::Due,
                mine_only: false,
                compose: None,
                compose_text: String::new(),
                drag: None,
                hover_column: None,
                renaming: None,
                rename_text: String::new(),
                rename_focus: false,
            },
            gantt: GanttState { px_day: 32.0, hide_done: false, drag: None, scroll_x: 0.0, pan_from: None, scope: String::new(), collapsed: Vec::new() },
            table: TableState { sort_col: 0, asc: true, search: String::new() },
            grid: GridState::default(),
            pdf: PdfState::default(),
            docs: DocsState { editing: false, draft: String::new() },
            word: WordState::default(),
            deck: DeckState::default(),
            charts: ChartState { kind: ChartKind::Bar, dim: ChartDim::Status, measure: ChartMeasure::Count, values: true },
            watch: WatchState {
                search: String::new(),
                filter: None,
                feed_url: String::new(),
                feed_title: String::new(),
                feed_category: "Projet".into(),
                method_open: true,
                show_add: false,
                import_path: String::new(),
            },
            crm_tab: CrmTab::Clients,
            crm_query: String::new(),
            crm_selected_quote: String::new(),
            crm_form: None,
            crm_delete_armed: None,
            crm_client_draft: CrmClient::new(),
            crm_product_draft: CrmProduct::new(),
            crm_quote_client: String::new(),
            crm_quote_title: String::new(),
            crm_line_product: String::new(),
            crm_invoice_query: String::new(),
            tranche_draft: TrancheDraft::default(),
            billing_delete_armed: None,
            compta_tab: ComptaTab::Journal,
            risk_filter: RiskFilter::Tous,
            risk_form: None,
            expense_form: None,
            course_form: None,
            learning_person: String::new(),
            hr_selected: String::new(),
            ged_query: String::new(),
            ged_kind: None,
            ged_project: String::new(),
            links_selected: SuiteModule::Risk,
            links_missing_only: false,
            pgi_delete_armed: None,
            suite_bottom: false,
            watch_pending: Vec::new(),
            watch_rx: None,
            sync_rx: None,
            sync_busy: false,
            templates_kind: TemplateKind::Doc,
            server: None,
            server_notice: String::new(),
            confirm_reset: false,
            screenshot_path,
            #[cfg(not(target_arch = "wasm32"))]
            updates: updates::UpdateCheck::new(updates::Channel {
                product: "Projet Plus", prefix: "projet-plus-multiplateforme-v",
                asset: if cfg!(windows) { "ProjetPlus.exe" } else if cfg!(target_os = "macos") { "ProjetPlus-macOS.dmg" } else if cfg!(target_arch = "aarch64") { "ProjetPlus-Chromebook-arm64.deb" } else { "ProjetPlus-Chromebook-amd64.deb" },
                download: "https://alicesavry.github.io/PGI-Plus/#projet-plus",
            }, model::configured_data_dir().join("derniere-version-signalee.txt")),
            frame_count: 0,
            screenshot_requested: false,
            done_screenshot: false,
            started: Instant::now(),
            fullscreen_request: None,
            is_fullscreen: false,
            quit_request: false,
        };
        match initial_modal.as_deref() {
            Some("task") => app.new_task(Status::Doing),
            Some("taskdocs") => {
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Docs;
                }
            }
            Some("taskdocpage") => {
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Docs;
                }
                app.open_doc_preview(AttachKind::Page, "p2");
            }
            Some("taskdocdeck") => {
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Docs;
                }
                app.open_doc_preview(AttachKind::Deck, "d-main");
            }
            Some("taskdocgrid") => {
                app.open_task("t6");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Docs;
                }
                app.open_doc_preview(AttachKind::Grid, "g-budget");
            }
            Some("taskgp") => {
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Gp;
                }
            }
            Some("taskdeps") => {
                app.open_task("t9");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Deps;
                }
            }
            Some("tasksub") => {
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Sub;
                }
            }
            Some("tasknotes") => {
                // Demo content only for --screenshot; the person's workspace is untouched.
                if app.screenshot_path.is_some() {
                    if let Some(t) = app.ws.tasks.iter_mut().find(|t| t.id == "t4") {
                        t.notes = "- [x] Valider la palette pastel et les contrastes\n- [ ] Documenter les états des composants\n- [ ] Relire les tokens avec l'équipe".into();
                    }
                }
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Notes;
                }
            }
            Some("tasknotesdone") => {
                if app.screenshot_path.is_some() {
                    if let Some(t) = app.ws.tasks.iter_mut().find(|t| t.id == "t4") {
                        t.notes = "- [x] Valider la palette pastel et les contrastes\n- [x] Documenter les états des composants\n- [x] Relire les tokens avec l'équipe".into();
                    }
                }
                app.open_task("t4");
                if let Some(d) = &mut app.task_draft {
                    d.tab = TaskTab::Notes;
                }
            }
            Some("ganttsub") => {
                app.view = View::Gantt;
                app.gantt.scope = "t4".into();
            }
            Some("crm-new-client") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Clients;
                app.crm_form = Some(CrmForm::Client);
            }
            Some("crm-new-product") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Products;
                app.crm_form = Some(CrmForm::Product);
            }
            Some("crm-new-quote") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Quotes;
                app.crm_quote_client = app.gestion.clients.first().map(|c| c.id.clone()).unwrap_or_default();
                app.crm_form = Some(CrmForm::Quote);
            }
            Some("crm-clients") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Clients;
            }
            Some("crm-products") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Products;
            }
            Some("crm-quotes") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Quotes;
                app.crm_selected_quote = app.gestion.quotes.first().map(|q| q.id.clone()).unwrap_or_default();
            }
            Some("crm-invoices") => {
                app.view = View::Crm;
                app.crm_tab = CrmTab::Invoices;
            }
            Some("billing") => app.view = View::Billing,
            Some("suite") => app.view = View::Suite,
            Some("suite-bottom") => {
                app.view = View::Suite;
                app.suite_bottom = true;
            }
            Some("compta") => app.view = View::Compta,
            Some("compta-expense") => {
                app.view = View::Compta;
                app.compta_tab = ComptaTab::Depenses;
                let mut draft = ExpenseDraft::default();
                draft.project_id = app.projects.first().map(|p| p.id.clone()).unwrap_or_default();
                app.expense_form = Some(draft);
            }
            Some("risk") => app.view = View::Risk,
            Some("risk-new") => {
                app.view = View::Risk;
                let mut draft = RiskDraft::default();
                draft.project_id = app.projects.first().map(|p| p.id.clone()).unwrap_or_default();
                app.risk_form = Some(draft);
            }
            Some("rh") => app.view = View::Rh,
            Some("learning") => app.view = View::Learning,
            Some("learning-new") => {
                app.view = View::Learning;
                app.course_form = Some(CourseDraft::default());
            }
            Some("ged") => app.view = View::Ged,
            Some("links") => app.view = View::Links,
            Some("links-risk") => {
                app.view = View::Links;
                app.links_selected = SuiteModule::Risk;
            }
            Some("links-compta") => {
                app.view = View::Links;
                app.links_selected = SuiteModule::Compta;
            }
            Some("ged-pdf") => {
                app.view = View::Ged;
                app.ged_kind = Some(DocKind::Pdf);
            }
            Some("settings") => {
                app.settings_tab = SettingsTab::Appearance;
                app.modal = ModalKind::Settings;
            }
            Some("install") => {
                app.settings_tab = SettingsTab::Install;
                app.modal = ModalKind::Settings;
            }
            Some("project") => {
                app.settings_tab = SettingsTab::Project;
                app.modal = ModalKind::Settings;
            }
            Some("data") => {
                app.settings_tab = SettingsTab::Data;
                app.modal = ModalKind::Settings;
            }
            Some("gp") => app.modal = ModalKind::GpLinks,
            Some("sync") => app.modal = ModalKind::SyncHelp,
            Some("templates-deck") => {
                app.templates_kind = TemplateKind::Deck;
                app.modal = ModalKind::Templates;
            }
            Some("template-created") => {
                app.new_page_from_template(0);
                app.docs.editing = false;
            }
            Some("deck-created") => {
                app.new_deck_from_template(1);
            }
            Some("newproject") => app.modal = ModalKind::NewProject,
            Some("projectedit") => {
                let idx = 1.min(app.projects.len().saturating_sub(1));
                app.open_project_edit(idx);
            }
            Some("deleteproject") => {
                app.delete_project = Some(app.projects.len().saturating_sub(1));
                app.modal = ModalKind::ConfirmDeleteProject;
            }
            Some("palette") => app.modal = ModalKind::Palette,
            Some("about") => app.modal = ModalKind::About,
            Some("help") => app.modal = ModalKind::Help,
            Some("present") => {
                app.view = View::Presentation;
                app.deck.presenting = true;
                app.deck.slide = 0;
            }
            Some("menu") => app.menu_open = Some("fichier"),
            Some("templates") => {
                app.templates_kind = TemplateKind::Doc;
                app.modal = ModalKind::Templates;
            }
            Some("watch") => app.view = View::Watch,
            Some("pdf") => app.view = View::Pdf,
            Some("pdfimport") => app.open_pdf_import(),
            Some("dossiers") => {
                app.project_menu_pos = Some(Pos2::new(470.0, 70.0));
                app.project_menu_just_opened = true;
            }
            Some("kanban-rename") => {
                app.view = View::Kanban;
                app.kanban.renaming = Some(Status::Todo);
                app.kanban.rename_text = app.ws.status_name(Status::Todo).to_string();
                app.kanban.rename_focus = true;
            }
            _ => {}
        }
        if app.screenshot_path.is_none() {
            app.maybe_start_server();
        }
        if let Some(path) = pdf_import {
            app.pdf_import_path(&path);
        }
        app
    }

    // ------------------------------------------------------------------ serveur

    pub fn data_dir_path(&self) -> PathBuf {
        if self.install.data_dir.trim().is_empty() {
            default_data_dir()
        } else {
            PathBuf::from(self.install.data_dir.trim())
        }
    }

    pub fn maybe_start_server(&mut self) {
        if !NETWORK_SHARING_AVAILABLE || self.screenshot_path.is_some() {
            return;
        }
        if self.install.mode == InstallMode::Client || !self.install.server_autostart {
            return;
        }
        if self.server.is_some() {
            return;
        }
        let dir = self.data_dir_path();
        let _ = std::fs::create_dir_all(&dir);
        let file = dir.join("workspace.ppplus");
        // The server always exposes the project that is currently open, with
        // the shared Gestion Plus database alongside it.
        let mut body = serialize_workspace(&self.ws);
        body.push_str(&serialize_gestion_records(&self.gestion));
        let _ = std::fs::write(&file, body);
        let handle = sync::start_server(self.install.mode, self.install.port, dir);
        let status = handle.status();
        self.server_notice = status.message.clone();
        self.server = Some(handle);
    }

    pub fn stop_server(&mut self) {
        if let Some(handle) = self.server.take() {
            handle.stop();
            self.server_notice = "Serveur arrêté.".into();
        }
    }

    pub fn restart_server(&mut self) {
        self.stop_server();
        std::thread::sleep(std::time::Duration::from_millis(150));
        self.maybe_start_server();
    }

    pub fn server_status(&self) -> sync::ServerStatus {
        self.server.as_ref().map(|h| h.status()).unwrap_or_default()
    }

    fn start_sync(&mut self, kind: SyncKind) {
        if !NETWORK_SHARING_AVAILABLE {
            self.toast("Le partage réseau est indisponible dans cette édition.");
            return;
        }
        if self.sync_rx.is_some() {
            return;
        }
        if self.install.mode == InstallMode::Local && kind != SyncKind::Test {
            self.toast("Cet ordinateur est en poste local : choisissez « Poste client » pour synchroniser.");
            return;
        }
        if self.screenshot_path.is_some() {
            self.toast("Synchronisation ignorée en mode capture.");
            return;
        }
        let host = self.install.host.clone();
        let port = self.install.port;
        // The transport carries the active project and the one shared
        // Gestion Plus database together; the server stores the body as-is.
        let mut payload = serialize_workspace(&self.ws);
        payload.push_str(&serialize_gestion_records(&self.gestion));
        let (tx, rx) = std::sync::mpsc::channel();
        self.sync_rx = Some(rx);
        self.sync_busy = true;
        let notice = format!("Connexion à {host}:{port}…");
        self.server_notice = notice;
        std::thread::spawn(move || {
            let result = match kind {
                SyncKind::Test => sync::health(&host, port),
                SyncKind::Pull => sync::fetch_workspace(&host, port),
                SyncKind::Push => sync::push_workspace(&host, port, &payload),
            };
            let _ = tx.send((kind, result));
        });
    }

    fn poll_sync(&mut self) {
        let Some(rx) = self.sync_rx.take() else { return };
        match rx.try_recv() {
            Ok((kind, result)) => {
                self.sync_busy = false;
                match (kind, result) {
                    (SyncKind::Test, Ok(body)) => {
                        self.server_notice = format!("Connexion réussie : {body}");
                        self.toast("Le poste serveur répond.");
                    }
                    (SyncKind::Pull, Ok(body)) => match parse_workspace(&body) {
                        Some((ws, shared)) => {
                            self.snapshot();
                            self.ws = ws;
                            self.commit_active();
                            if !shared.is_empty() {
                                self.absorb_gestion(GestionDb {
                                    clients: shared.clients,
                                    products: shared.products,
                                    quotes: shared.quotes,
                                    invoices: shared.invoices,
                                    invoice_seq: shared.invoice_seq,
                                    suite: shared.suite,
                                });
                                self.ws = self.projects[self.active_project].clone();
                            }
                            self.mark_changed();
                            self.save_now();
                            self.server_notice = "Projet actif et base Gestion Plus récupérés depuis le serveur.".into();
                            self.toast("Le projet actif et la base commune ont été récupérés depuis le poste serveur.");
                        }
                        None => {
                            self.server_notice = "Base reçue illisible.".into();
                            self.toast("La base reçue est illisible.");
                        }
                    },
                    (SyncKind::Push, Ok(_)) => {
                        self.server_notice = "Base envoyée au serveur.".into();
                        self.toast("Projet envoyé au poste serveur.");
                    }
                    (_, Err(e)) => {
                        self.server_notice = e.clone();
                        self.toast(e);
                    }
                }
            }
            Err(std::sync::mpsc::TryRecvError::Empty) => {
                if !self.sync_busy {
                    self.sync_rx = Some(rx);
                } else {
                    self.sync_rx = Some(rx);
                }
            }
            Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                self.sync_busy = false;
                self.toast("La synchronisation n'a pas répondu.");
            }
        }
    }
    pub fn theme(&self) -> Theme {
        Theme::new(&self.appearance)
    }

    pub fn mark_changed(&mut self) {
        self.dirty = true;
        self.save_due = Some(Instant::now() + Duration::from_millis(700));
        self.commit_active();
    }

    /// Copy the open workspace into the project list so the portfolio always
    /// shows what the person just edited.
    pub fn commit_active(&mut self) {
        if let Some(slot) = self.projects.get_mut(self.active_project) {
            *slot = self.ws.clone();
        }
    }

    /// Switch to another project. The previous one is committed first, so its
    /// tasks, documents and budget are never overwritten by the next project.
    pub fn switch_project(&mut self, idx: usize) {
        if idx >= self.projects.len() || idx == self.active_project {
            return;
        }
        self.commit_active();
        self.active_project = idx;
        self.ws = self.projects[idx].clone();
        self.undo.clear();
        self.redo.clear();
        self.task_draft = None;
        self.modal = ModalKind::None;
        self.menu_open = None;
        self.docs.editing = false;
        self.deck.presenting = false;
        self.crm_form = None;
        self.crm_delete_armed = None;
        self.crm_query.clear();
        self.crm_selected_quote = self.gestion.quotes.first().map(|q| q.id.clone()).unwrap_or_default();
        self.gantt.scope.clear();
        self.gantt.collapsed.clear();
        self.kanban.renaming = None;
        self.pdf.selected_page = 0;
        self.project_menu_pos = None;
        self.dirty = true;
        let mut save_error: Option<String> = None;
        if self.screenshot_path.is_none() {
            self.commit_active();
            match save_projects(&self.projects, self.active_project, &self.appearance, &self.install, &self.people, &self.gestion) {
                Ok(()) => {
                    self.dirty = false;
                    self.save_due = None;
                    self.last_saved = Some(Instant::now());
                }
                Err(e) => save_error = Some(e),
            }
        }
        let name = self.ws.project_name.clone();
        match save_error {
            Some(e) => self.toast(format!("Dossier « {name} » ouvert, mais l'enregistrement a échoué : {e}")),
            None => self.toast(format!("Dossier « {name} » ouvert — le dossier précédent est enregistré sur place.")),
        }
    }

    fn unique_project_name(&self, wanted: &str) -> String {
        self.unique_project_name_except(wanted, None)
    }

    fn unique_project_name_except(&self, wanted: &str, except: Option<usize>) -> String {
        let base = wanted.trim();
        let base = if base.is_empty() { "Nouveau projet" } else { base };
        let taken = |name: &str| self.projects.iter().enumerate().any(|(i, p)| Some(i) != except && p.project_name.eq_ignore_ascii_case(name));
        if !taken(base) {
            return base.to_string();
        }
        for n in 2..1000 {
            let candidate = format!("{base} ({n})");
            if !taken(&candidate) {
                return candidate;
            }
        }
        format!("{base} (copie)")
    }

    fn activate_new_project(&mut self, project: Workspace) {
        self.commit_active();
        self.projects.push(project);
        self.active_project = self.projects.len() - 1;
        self.ws = self.projects[self.active_project].clone();
        self.undo.clear();
        self.redo.clear();
        self.task_draft = None;
        self.modal = ModalKind::None;
        self.docs.editing = false;
        self.deck.presenting = false;
        self.view = View::Dashboard;
        self.gantt.scope.clear();
        self.gantt.collapsed.clear();
        self.mark_changed();
        if self.screenshot_path.is_none() {
            self.save_now();
        }
    }

    /// Create a project from the person's chosen template. Unlike the original
    /// workspace, a new project is added next to the others instead of
    /// replacing the open one.
    fn create_project(&mut self, name: &str, mode: NewProjectMode) {
        let name = self.unique_project_name(name);
        let accent = project_accent(self.projects.len());
        let mut project = match mode {
            NewProjectMode::Blank => blank_workspace(&name),
            NewProjectMode::Sample => {
                let mut p = seed_workspace();
                p.project_name = name.clone();
                p
            }
            NewProjectMode::Duplicate => {
                self.commit_active();
                let mut p = self.ws.clone();
                p.project_name = name.clone();
                p
            }
        };
        project.accent = accent;
        // A copied or sample project must never share the original's identity
        // or claim invoices already issued to it.
        if mode != NewProjectMode::Blank {
            project.id = new_id("prj");
            for t in &mut project.tranches {
                t.id = new_id("tr");
                t.invoice_id.clear();
                t.released = false;
            }
        }
        self.activate_new_project(project);
        self.toast(format!("Projet « {name} » ajouté. Ouvrez le portefeuille pour passer de l'un à l'autre."));
    }

    fn import_portfolio(&mut self, imported: Vec<Workspace>) -> usize {
        self.commit_active();
        let mut count = 0;
        for mut project in imported {
            project.project_name = self.unique_project_name(&project.project_name);
            project.accent = project_accent(self.projects.len());
            self.projects.push(project);
            count += 1;
        }
        if count > 0 {
            self.active_project = self.projects.len() - 1;
            self.ws = self.projects[self.active_project].clone();
            self.undo.clear();
            self.redo.clear();
            self.task_draft = None;
            self.modal = ModalKind::None;
            self.docs.editing = false;
            self.deck.presenting = false;
            self.view = View::Dashboard;
            self.gantt.scope.clear();
            self.gantt.collapsed.clear();
            self.mark_changed();
            if self.screenshot_path.is_none() {
                self.save_now();
            }
        }
        count
    }

    /// Bring an imported portfolio's shared Gestion Plus records into the one
    /// common directory, skipping duplicates by name or number.
    fn absorb_gestion(&mut self, db: GestionDb) {
        self.gestion.invoice_seq = self.gestion.invoice_seq.max(db.invoice_seq);
        self.gestion.suite.absorb(&db.suite);
        for c in db.clients {
            if !self.gestion.clients.iter().any(|x| x.id == c.id || x.name.trim().eq_ignore_ascii_case(c.name.trim())) {
                self.gestion.clients.push(c);
            }
        }
        for p in db.products {
            if !self.gestion.products.iter().any(|x| x.id == p.id || x.name.trim().eq_ignore_ascii_case(p.name.trim())) {
                self.gestion.products.push(p);
            }
        }
        for q in db.quotes {
            if !self.gestion.quotes.iter().any(|x| x.id == q.id || x.number == q.number) {
                self.gestion.quotes.push(q);
            }
        }
        for i in db.invoices {
            if !self.gestion.invoices.iter().any(|x| x.id == i.id || x.number == i.number) {
                self.gestion.invoices.push(i);
            }
        }
        model::reconcile_gestion(&mut self.projects, &mut self.gestion);
        self.mark_changed();
    }

    fn duplicate_project(&mut self, idx: usize) {
        let Some(source) = self.projects.get(idx).cloned() else { return };
        self.commit_active();
        let name = self.unique_project_name(&format!("Copie de {}", source.project_name));
        let mut copy = if idx == self.active_project { self.ws.clone() } else { source };
        copy.id = new_id("prj");
        copy.project_name = name.clone();
        copy.accent = project_accent(self.projects.len());
        // A copy must never claim the original's invoices; it gets its own
        // schedule, ready to bill independently.
        for t in &mut copy.tranches {
            t.id = new_id("tr");
            t.invoice_id.clear();
            t.released = false;
        }
        self.activate_new_project(copy);
        self.toast(format!("« {name} » créé avec son propre échéancier, sans reprendre les factures."));
    }

    fn remove_project(&mut self, idx: usize) {
        if self.projects.len() <= 1 {
            self.delete_project = None;
            self.modal = ModalKind::None;
            self.toast("Un espace doit garder au moins un projet.");
            return;
        }
        if idx >= self.projects.len() {
            self.delete_project = None;
            return;
        }
        self.commit_active();
        let removed = self.projects.remove(idx);
        if idx < self.active_project {
            self.active_project -= 1;
        } else if idx == self.active_project {
            self.active_project = self.active_project.min(self.projects.len() - 1);
            self.ws = self.projects[self.active_project].clone();
            self.undo.clear();
            self.redo.clear();
            self.task_draft = None;
        }
        self.delete_project = None;
        self.modal = ModalKind::None;
        self.mark_changed();
        if self.screenshot_path.is_none() {
            self.save_now();
        }
        self.toast(format!("Projet « {} » supprimé.", removed.project_name));
    }

    fn open_project_edit(&mut self, idx: usize) {
        let Some(p) = self.projects.get(idx) else { return };
        self.project_edit = Some((
            idx,
            ProjectEditDraft {
                name: p.project_name.clone(),
                description: p.project_description.clone(),
                client_id: p.client_id.clone(),
                client_name: p.client_name.clone(),
                reference: p.reference.clone(),
                accent: p.accent.clone(),
            },
        ));
        self.modal = ModalKind::ProjectEdit;
    }

    fn save_project_edit(&mut self) {
        let Some((idx, draft)) = self.project_edit.take() else { return };
        let wanted = if draft.name.trim().is_empty() { "Nouveau projet".to_string() } else { draft.name.trim().to_string() };
        let name = self.unique_project_name_except(&wanted, Some(idx));
        let linked_client = self.gestion.client(&draft.client_id).cloned();
        let client_name = linked_client.as_ref().map(|c| c.name.clone()).unwrap_or_else(|| draft.client_name.trim().to_string());
        let Some(project) = self.projects.get_mut(idx) else { return };
        project.project_name = name.clone();
        project.project_description = draft.description.trim().to_string();
        project.client_id = if linked_client.is_some() { draft.client_id.clone() } else { String::new() };
        project.client_name = client_name;
        project.reference = draft.reference.trim().to_string();
        project.accent = draft.accent;
        if idx == self.active_project {
            self.ws.project_name = project.project_name.clone();
            self.ws.project_description = project.project_description.clone();
            self.ws.client_id = project.client_id.clone();
            self.ws.client_name = project.client_name.clone();
            self.ws.reference = project.reference.clone();
            self.ws.accent = project.accent.clone();
        }
        let project_id = project.id.clone();
        for inv in &mut self.gestion.invoices {
            if inv.project_id == project_id {
                inv.project_name = name.clone();
            }
        }
        self.modal = ModalKind::None;
        self.mark_changed();
        if self.screenshot_path.is_none() {
            self.save_now();
        }
        self.toast(format!("Projet « {name} » mis à jour."));
    }

    pub fn snapshot(&mut self) {
        self.undo.push(self.ws.clone());
        if self.undo.len() > 80 {
            self.undo.remove(0);
        }
        self.redo.clear();
        self.mark_changed();
    }

    pub fn undo(&mut self) {
        if let Some(prev) = self.undo.pop() {
            self.redo.push(self.ws.clone());
            self.ws = prev;
            self.mark_changed();
            self.toast("Modification annulée.");
        } else {
            self.toast("Aucune modification à annuler.");
        }
    }

    pub fn redo(&mut self) {
        if let Some(next) = self.redo.pop() {
            self.undo.push(self.ws.clone());
            self.ws = next;
            self.mark_changed();
            self.toast("Modification rétablie.");
        } else {
            self.toast("Aucune modification à rétablir.");
        }
    }

    pub fn toast(&mut self, msg: impl Into<String>) {
        self.toast = Some(Toast { message: msg.into(), at: Instant::now() });
    }

    pub fn save_now(&mut self) {
        if self.screenshot_path.is_some() {
            return;
        }
        self.commit_active();
        match save_projects(&self.projects, self.active_project, &self.appearance, &self.install, &self.people, &self.gestion) {
            Ok(()) => {
                self.dirty = false;
                self.save_due = None;
                self.last_saved = Some(Instant::now());
                self.toast("Dossier enregistré sur cet ordinateur.");
            }
            Err(e) => self.toast(format!("Impossible d'enregistrer : {e}")),
        }
    }

    pub fn export_all_projects(&mut self) {
        self.commit_active();
        let data = serialize_projects(&self.projects, self.active_project, &self.gestion);
        self.write_export("tous-les-projets.ppplus", &data);
    }

    pub fn export_copy(&mut self) {
        let slug: String = self.ws.project_name.to_lowercase().chars()
            .map(|c| if c.is_alphanumeric() { c } else { '-' }).collect();
        let data = serialize_projects(std::slice::from_ref(&self.ws), 0, &self.gestion);
        self.write_export(&format!("{}.ppplus", slug.trim_matches('-')), &data);
    }

    fn write_export(&mut self, name: &str, data: &str) {
        #[cfg(target_arch = "wasm32")]
        let result = browser::download(name, data).map(|_| name.to_string());
        #[cfg(not(target_arch = "wasm32"))]
        let result = {
            let path = self.data_dir_path().join("exports").join(name);
            std::fs::create_dir_all(path.parent().unwrap())
                .and_then(|_| std::fs::write(&path, data))
                .map(|_| path.display().to_string()).map_err(|e| e.to_string())
        };
        match result {
            Ok(path) => self.toast(format!("Copie exportée : {path}")),
            Err(error) => self.toast(format!("Export impossible : {error}")),
        }
    }

    pub fn go(&mut self, v: View) {
        self.view = v;
        self.docs.editing = false;
        self.deck.presenting = false;
    }

    pub fn open_task(&mut self, id: &str) {
        if let Some(t) = self.ws.task(id) {
            self.task_draft = Some(TaskDraft::new(t.clone(), false, TaskTab::Details));
            self.modal = ModalKind::Task;
        }
    }

    pub fn new_task(&mut self, status: Status) {
        let mut t = Task::new(status);
        t.assignee = if self.people.iter().any(|p| p.id == self.ws.manager_id) {
            self.ws.manager_id.clone()
        } else {
            self.people.first().map(|p| p.id.clone()).unwrap_or_else(|| "u1".into())
        };
        self.task_draft = Some(TaskDraft::new(t, true, TaskTab::Details));
        self.modal = ModalKind::Task;
    }

    /// Opens a new step below `parent_id`, with the parent's owner, tag and
    /// dates as sensible defaults. The task sheet stays open until it is saved.
    pub fn new_subtask(&mut self, parent_id: &str) {
        let Some(parent) = self.ws.task(parent_id).cloned() else {
            self.toast("Cette étape n'existe plus.");
            return;
        };
        let t = Task::subtask_of(&parent);
        self.task_draft = Some(TaskDraft::new(t, true, TaskTab::Details));
        self.modal = ModalKind::Task;
        self.toast(format!("Nouvelle sous-étape dans « {} ».", parent.title));
    }

    pub fn save_task_draft(&mut self) {
        let Some(mut draft) = self.task_draft.take() else { return };
        if draft.task.title.trim().is_empty() {
            self.task_draft = Some(draft);
            self.toast("Donnez un titre à la tâche.");
            return;
        }
        draft.task.title = draft.task.title.trim().to_string();
        if parse_date(&draft.task.end) < parse_date(&draft.task.start) {
            draft.task.end = draft.task.start.clone();
        }
        draft.task.progress = draft.task.progress.clamp(0, 100);
        // A step cannot be nested inside itself or inside one of its own
        // sub-steps. A stale parent id simply becomes a root step.
        if !draft.task.parent.is_empty()
            && (draft.task.parent == draft.task.id
                || self.ws.task(&draft.task.parent).is_none()
                || (!draft.is_new && self.ws.is_descendant(&draft.task.parent, &draft.task.id)))
        {
            draft.task.parent.clear();
        }
        draft.task.deps.retain(|d| self.ws.tasks.iter().any(|t| &t.id == d) && d != &draft.task.id);
        draft.task.attachments.retain(|a| match a.kind {
            AttachKind::Page => self.ws.pages.iter().any(|p| p.id == a.id),
            AttachKind::Deck => self.ws.decks.iter().any(|d| d.id == a.id),
            // "table" was the single-grid id of PPLUS4; keep it while the
            // project still has a workbook so old attachments are not lost.
            AttachKind::Grid => a.id == "table" || self.ws.gridbooks.iter().any(|g| g.id == a.id),
        });
        draft.task.updated_at = now_ms();
        self.snapshot();
        if draft.is_new {
            self.ws.tasks.push(draft.task.clone());
            self.toast("Tâche créée.");
        } else {
            if let Some(t) = self.ws.tasks.iter_mut().find(|t| t.id == draft.task.id) {
                *t = draft.task.clone();
            }
            self.toast("Modifications enregistrées.");
        }
        self.modal = ModalKind::None;
        self.doc_preview = None;
    }

    pub fn dep_would_cycle(&self, task_id: &str, dep_id: &str) -> bool {
        if task_id == dep_id {
            return true;
        }
        let mut stack = vec![dep_id.to_string()];
        let mut seen: Vec<String> = Vec::new();
        while let Some(cur) = stack.pop() {
            if seen.iter().any(|s| s == &cur) {
                continue;
            }
            seen.push(cur.clone());
            if let Some(t) = self.ws.task(&cur) {
                for d in &t.deps {
                    if d == task_id {
                        return true;
                    }
                    stack.push(d.clone());
                }
            }
        }
        false
    }

    pub fn delete_task(&mut self, id: &str) {
        let title = self.ws.task(id).map(|t| t.title.clone()).unwrap_or_default();
        let mut doomed = vec![id.to_string()];
        doomed.extend(self.ws.descendant_ids(id));
        let sub_count = doomed.len() - 1;
        self.snapshot();
        self.ws.tasks.retain(|t| !doomed.contains(&t.id));
        for t in &mut self.ws.tasks {
            t.deps.retain(|d| !doomed.contains(d));
        }
        if doomed.contains(&self.gantt.scope) {
            self.gantt.scope.clear();
        }
        self.gantt.collapsed.retain(|c| !doomed.contains(c));
        self.modal = ModalKind::None;
        self.task_draft = None;
        self.doc_preview = None;
        if sub_count > 0 {
            self.toast(format!("« {title} » et ses {sub_count} sous-étape(s) supprimées."));
        } else {
            self.toast(format!("« {title} » supprimée."));
        }
    }

    pub fn new_page(&mut self) {
        self.snapshot();
        let page = Page {
            id: new_id("p"),
            title: "Sans titre".into(),
            emoji: "📄".into(),
            updated_at: now_ms(),
            body: "# Nouvelle page\nÉcrivez ici. Les modifications sont enregistrées automatiquement.".into(),
        };
        self.ws.selected_page_id = page.id.clone();
        self.ws.pages.insert(0, page);
        self.go(View::Docs);
        self.docs.editing = true;
        self.docs.draft = self.ws.page(&self.ws.selected_page_id).map(|p| p.body.clone()).unwrap_or_default();
        self.toast("Nouvelle page créée.");
    }

    pub fn new_deck(&mut self) {
        self.snapshot();
        let d = Deck::new("Présentation sans titre");
        self.ws.selected_deck_id = d.id.clone();
        self.ws.decks.push(d);
        self.go(View::Presentation);
        self.deck.slide = 0;
        self.toast("Nouvelle présentation créée.");
    }

    fn people_name(&self, id: &str) -> String {
        self.people.iter().find(|p| p.id == id).map(|p| p.name.clone()).unwrap_or_else(|| "—".into())
    }

    pub(crate) fn apply_action(&mut self, action: MenuAction) {
        self.menu_open = None;
        match action {
            MenuAction::NewProject => {
                self.new_project.name = "Mon nouveau projet".into();
                self.new_project.mode = NewProjectMode::Blank;
                self.modal = ModalKind::NewProject;
            }
            MenuAction::Save => self.save_now(),
            MenuAction::Export => self.export_copy(),
            MenuAction::ExportAll => self.export_all_projects(),
            MenuAction::Import => {
                #[cfg(target_arch = "wasm32")]
                browser::choose_file(false);
                #[cfg(not(target_arch = "wasm32"))]
                match desktop_files::choose_backup() {
                    Ok(Some(path)) => self.import_local_file(&path),
                    Ok(None) => {}
                    Err(_) => {
                        self.import_path.clear();
                        self.modal = ModalKind::Import;
                    }
                }
            }
            MenuAction::PdfImport => self.open_pdf_import(),
            MenuAction::Reset => self.modal = ModalKind::ConfirmReset,
            MenuAction::NewTask => self.new_task(Status::Todo),
            MenuAction::NewDoc => self.new_page(),
            MenuAction::NewDeck => self.new_deck(),
            MenuAction::NewFormula => {
                self.formula_draft = Formula { id: String::new(), name: String::new(), expression: String::new(), format: "currency".into() };
                self.modal = ModalKind::Formula;
            }
            MenuAction::Templates(kind) => {
                self.templates_kind = kind;
                self.modal = ModalKind::Templates;
            }
            MenuAction::GpLinks => self.modal = ModalKind::GpLinks,
            MenuAction::SyncHelp => self.modal = ModalKind::SyncHelp,
            MenuAction::View(v) => self.go(v),
            MenuAction::ToggleRail => self.rail_collapsed = !self.rail_collapsed,
            MenuAction::NextDossier => {
                let n = self.projects.len();
                if n > 1 {
                    let idx = (self.active_project + 1) % n;
                    self.switch_project(idx);
                }
            }
            MenuAction::PrevDossier => {
                let n = self.projects.len();
                if n > 1 {
                    let idx = (self.active_project + n - 1) % n;
                    self.switch_project(idx);
                }
            }
            MenuAction::CheckUpdate => self.check_updates(),
            MenuAction::Help => self.modal = ModalKind::Help,
            MenuAction::About => self.modal = ModalKind::About,
            MenuAction::Appearance => {
                self.settings_tab = SettingsTab::Appearance;
                self.modal = ModalKind::Settings;
            }
            MenuAction::Install => {
                self.settings_tab = SettingsTab::Install;
                self.modal = ModalKind::Settings;
            }
            MenuAction::Undo => self.undo(),
            MenuAction::Redo => self.redo(),
            MenuAction::Search => {
                self.palette_query.clear();
                self.palette_sel = 0;
                self.modal = ModalKind::Palette;
            }
            MenuAction::Fullscreen => {
                self.fullscreen_request = Some(!self.is_fullscreen);
            }
            MenuAction::Quit => self.quit_request = true,
        }
    }

    pub fn run_palette_action(&mut self, action: PaletteAction) {
        self.modal = ModalKind::None;
        match action {
            PaletteAction::View(v) => self.go(v),
            PaletteAction::Project(i) => {
                self.switch_project(i);
                self.go(View::Dashboard);
            }
            PaletteAction::Task(id) => self.open_task(&id),
            PaletteAction::Page(id) => {
                self.ws.selected_page_id = id;
                self.go(View::Docs);
            }
            PaletteAction::Deck(id) => {
                self.ws.selected_deck_id = id;
                self.go(View::Presentation);
            }
            PaletteAction::Action(a) => self.apply_action(a),
        }
    }

    // -------------------------------------------------------------------- veille

    fn queue_feed(&mut self, id: &str) {
        if !self.watch_pending.iter().any(|x| x == id) {
            self.watch_pending.push(id.to_string());
        }
    }

    pub fn refresh_all_feeds(&mut self) {
        let ids: Vec<String> = self.ws.feeds.iter().filter(|f| !f.url.trim().is_empty()).map(|f| f.id.clone()).collect();
        for id in ids {
            self.queue_feed(&id);
        }
        if self.watch_pending.is_empty() {
            self.toast("Ajoutez d'abord l'adresse d'un flux RSS.");
        }
    }

    fn poll_watch(&mut self, ctx: &egui::Context) {
        if self.watch_rx.is_none() {
            if let Some(id) = self.watch_pending.first().cloned() {
                self.watch_pending.remove(0);
                let url = self.ws.feed(&id).map(|f| f.url.clone()).unwrap_or_default();
                if !url.trim().is_empty() {
                    let (tx, rx) = std::sync::mpsc::channel();
                    self.watch_rx = Some(rx);
                    #[cfg(not(target_arch = "wasm32"))]
                    std::thread::spawn(move || {
                        let result = rss::fetch(&url);
                        let _ = tx.send((id, result));
                    });
                    #[cfg(target_arch = "wasm32")]
                    wasm_bindgen_futures::spawn_local(async move {
                        let _ = tx.send((id, browser::read_feed(&url).await));
                    });
                }
            }
        }
        let Some(rx) = self.watch_rx.take() else { return };
        match rx.try_recv() {
            Ok((id, result)) => {
                let mut msg = String::new();
                if let Some(feed) = self.ws.feeds.iter_mut().find(|f| f.id == id) {
                    match result {
                        Ok(xml) => match rss::parse(&xml) {
                            Ok(parsed) => {
                                if parsed.items.is_empty() {
                                    feed.last_error = "Réponse reçue, mais aucun article RSS/Atom ou JSON Feed reconnu. Vérifiez que l'adresse pointe bien vers un flux.".into();
                                    msg = "Ce flux ne contient aucun article lisible.".into();
                                } else {
                                    if feed.title.trim().is_empty() || feed.title == "Nouveau flux" {
                                        feed.title = parsed.title;
                                    }
                                    let mut added = 0;
                                    for item in parsed.items {
                                        let exists = feed.items.iter().any(|i| (!item.link.is_empty() && i.link == item.link) || i.title == item.title);
                                        if !exists {
                                            feed.items.insert(0, item);
                                            added += 1;
                                        }
                                    }
                                    feed.items.truncate(300);
                                    feed.last_sync = now_ms();
                                    feed.last_error.clear();
                                    msg = if added == 0 {
                                        format!("« {} » est à jour.", feed.title)
                                    } else {
                                        format!("{} nouveau{} dans « {} ».", added, if added > 1 { "x" } else { "" }, feed.title)
                                    };
                                }
                            }
                            Err(e) => {
                                feed.last_error = e.clone();
                                msg = format!("Flux illisible : {e}");
                            }
                        },
                        Err(e) => {
                            feed.last_error = e.clone();
                            msg = format!("Flux indisponible : {e}");
                        }
                    }
                }
                if !msg.is_empty() {
                    self.toast(msg);
                }
                self.mark_changed();
                if !self.watch_pending.is_empty() {
                    ctx.request_repaint();
                }
            }
            Err(std::sync::mpsc::TryRecvError::Empty) => {
                self.watch_rx = Some(rx);
                ctx.request_repaint_after(Duration::from_millis(160));
            }
            Err(std::sync::mpsc::TryRecvError::Disconnected) => {}
        }
    }

    pub fn add_feed(&mut self) {
        let url = self.watch.feed_url.trim().to_string();
        if url.is_empty() {
            self.toast("Indiquez l'adresse d'un flux RSS (https://…).");
            return;
        }
        if !url.starts_with("http://") && !url.starts_with("https://") {
            self.toast("L'adresse doit commencer par https:// ou http://.");
            return;
        }
        if self.ws.feeds.iter().any(|f| f.url == url) {
            self.toast("Ce flux est déjà dans la liste.");
            return;
        }
        self.snapshot();
        let title = if self.watch.feed_title.trim().is_empty() { "Nouveau flux" } else { self.watch.feed_title.trim() };
        let category = if self.watch.feed_category.trim().is_empty() { "Projet" } else { self.watch.feed_category.trim() };
        let mut feed = Feed::new(title, &url, category);
        feed.last_sync = 0;
        self.ws.selected_feed_id = feed.id.clone();
        let id = feed.id.clone();
        self.ws.feeds.push(feed);
        self.watch.feed_url.clear();
        self.watch.feed_title.clear();
        self.watch.show_add = false;
        self.queue_feed(&id);
        self.toast("Flux ajouté, réception en cours…");
    }

    pub fn import_watch_file(&mut self) {
        let path = self.watch.import_path.trim().to_string();
        if path.is_empty() {
            self.toast("Indiquez le chemin d'un fichier RSS ou Atom (.xml).");
            return;
        }
        let text = match std::fs::read_to_string(&path) {
            Ok(t) => t,
            Err(e) => {
                self.toast(format!("Fichier illisible : {e}"));
                return;
            }
        };
        let parsed = match rss::parse(&text) {
            Ok(parsed) => parsed,
            Err(e) => {
                self.toast(format!("Fichier illisible : {e}"));
                return;
            }
        };
        if parsed.items.is_empty() {
            self.toast("Aucun article reconnu dans ce fichier.");
            return;
        }
        self.snapshot();
        let mut feed_id = self.ws.selected_feed_id.clone();
        if self.ws.feed(&feed_id).is_none() {
            let title = PathBuf::from(&path).file_stem().map(|s| s.to_string_lossy().to_string()).unwrap_or_else(|| "Veille importée".into());
            let feed = Feed::new(&title, "", "Import");
            feed_id = feed.id.clone();
            self.ws.selected_feed_id = feed_id.clone();
            self.ws.feeds.push(feed);
        }
        if let Some(feed) = self.ws.feeds.iter_mut().find(|f| f.id == feed_id) {
            if feed.title.trim().is_empty() || feed.title == "Nouveau flux" {
                feed.title = if parsed.title.is_empty() { "Veille importée".into() } else { parsed.title };
            }
            let mut added = 0;
            for item in parsed.items {
                let exists = feed.items.iter().any(|i| (!item.link.is_empty() && i.link == item.link) || i.title == item.title);
                if !exists {
                    feed.items.insert(0, item);
                    added += 1;
                }
            }
            feed.items.truncate(300);
            feed.last_sync = now_ms();
            feed.last_error.clear();
            self.watch.import_path.clear();
            self.mark_changed();
            self.toast(format!("{added} article(s) importé(s)."));
        }
    }

    pub fn convert_watch_item(&mut self, feed_id: &str, item_id: &str) {
        let Some(item) = self.ws.feed(feed_id).and_then(|f| f.items.iter().find(|i| i.id == item_id)).cloned() else { return };
        self.snapshot();
        let mut task = Task::new(Status::Todo);
        task.title = if item.title.chars().count() > 90 { format!("{}…", item.title.chars().take(89).collect::<String>()) } else { item.title.clone() };
        task.tag = "Recherche".into();
        task.assignee = if self.ws.manager_id.is_empty() { self.people.first().map(|p| p.id.clone()).unwrap_or_else(|| "u1".into()) } else { self.ws.manager_id.clone() };
        task.notes = format!(
            "Issue de la veille.\n\n{}{}\n\n{}",
            if item.link.is_empty() { String::new() } else { format!("Source : {}\n", item.link) },
            item.published,
            item.summary
        );
        let id = task.id.clone();
        self.ws.tasks.push(task);
        self.mark_changed();
        self.open_task(&id);
        self.toast("Veille convertie en tâche.");
    }

    // ------------------------------------------------------------------ modèle

    pub fn new_page_from_template(&mut self, index: usize) {
        let templates = doc_templates();
        let Some(tpl) = templates.get(index) else { return };
        self.snapshot();
        let page = Page {
            id: new_id("p"),
            title: tpl.name.to_string(),
            emoji: tpl.emoji.to_string(),
            updated_at: now_ms(),
            body: tpl.body.to_string(),
        };
        self.ws.selected_page_id = page.id.clone();
        self.ws.pages.insert(0, page);
        self.go(View::Docs);
        self.docs.editing = true;
        self.docs.draft = self.ws.page(&self.ws.selected_page_id).map(|p| p.body.clone()).unwrap_or_default();
        self.modal = ModalKind::None;
        self.toast(format!("Modèle « {} » créé.", tpl.name));
    }

    pub fn new_deck_from_template(&mut self, index: usize) {
        let templates = deck_templates();
        let Some(tpl) = templates.get(index) else { return };
        self.snapshot();
        let deck = deck_from_template(tpl);
        self.ws.selected_deck_id = deck.id.clone();
        self.ws.decks.push(deck);
        self.go(View::Presentation);
        self.deck.slide = 0;
        self.modal = ModalKind::None;
        self.toast(format!("Modèle « {} » créé.", tpl.name));
    }

    fn titlebar(&mut self, ui: &mut Ui, t: &Theme) {
        let rect = ui.max_rect();
        let compact = rect.width() < 1160.0;
        let mut menu_hits: Vec<(&'static str, Rect)> = Vec::new();
        let mut rail_click = false;
        let mut project_anchor: Option<Pos2> = None;
        let mut search_click = false;
        let mut undo_click = false;
        let mut redo_click = false;
        let mut help_click = false;
        let mut palette_click = false;
        let mut avatar_click = false;

        ui.horizontal(|ui| {
            ui.add_space(2.0);
            let (r, resp) = icon_button_resp(ui, t, Icon::PanelLeft, 18.0, false);
            rail_click = resp.clicked();
            let _ = r;
            ui.add_space(4.0);
            // Brand mark
            let (mark, mresp) = ui.allocate_exact_size(Vec2::splat(36.0), Sense::hover());
            let g = ui.painter();
            g.rect_filled(mark.shrink(2.0), CornerRadius::same(9), Color32::from_rgb(255, 184, 116));
            g.text(mark.center(), Align2::CENTER_CENTER, "P+", semibold(16.0), Color32::from_rgb(19, 32, 54));
            let _ = mresp;
            ui.add_space(6.0);
            ui.vertical(|ui| {
                ui.add_space(4.0);
                ui.label(RichText::new("PGI Plus").font(semibold(14.0)).color(t.ink));
                ui.label(RichText::new("Projet Plus · gestion de projet").font(regular(10.5)).color(t.faint));
            });
            ui.add_space(18.0);
            for (id, label) in [("fichier", "Fichier"), ("edition", "Édition"), ("affichage", "Affichage"), ("insertion", "Insertion"), ("aide", "Aide")] {
                let font = if self.menu_open == Some(id) { semibold(12.5) } else { regular(12.5) };
                let color = if self.menu_open == Some(id) { t.accent.ink } else { t.muted };
                let galley = ui.painter().layout_no_wrap(label.to_string(), font, color);
                let (r, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 16.0, 32.0), Sense::click());
                if self.menu_open == Some(id) || resp.hovered() {
                    ui.painter().rect_filled(r, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
                }
                ui.painter().galley(r.center() - galley.size() * 0.5, galley, color);
                if resp.clicked() {
                    self.menu_open = if self.menu_open == Some(id) { None } else { Some(id) };
                    self.menu_pos = Some(Pos2::new(r.left(), r.bottom() + 8.0));
                }
                if self.menu_open == Some(id) && self.menu_pos.is_none() {
                    self.menu_pos = Some(Pos2::new(r.left(), r.bottom() + 8.0));
                }
                menu_hits.push((id, r));
                ui.add_space(1.0);
            }
            ui.add_space(10.0);
            // project pill: click to see every project
            let name = self.ws.project_name.clone();
            let accent = parse_hex(&self.ws.accent);
            let galley = ui.painter().layout_no_wrap(name.clone(), regular(12.0), t.muted);
            let pw = (galley.size().x + 54.0).min(230.0);
            let (pr, presp) = ui.allocate_exact_size(Vec2::new(pw, 30.0), Sense::click());
            ui.painter().rect_filled(pr, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 105));
            ui.painter().rect_stroke(pr, CornerRadius::same(10), Stroke::new(1.0, t.line), StrokeKind::Inside);
            ui.painter().circle_filled(Pos2::new(pr.left() + 13.0, pr.center().y), 4.5, accent);
            ui.painter().galley(Pos2::new(pr.left() + 23.0, pr.center().y - galley.size().y * 0.5), galley, t.muted);
            paint_icon(ui.painter(), Pos2::new(pr.right() - 14.0, pr.center().y), 8.0, Icon::ChevronDown, t.faint);
            project_anchor = if presp.on_hover_text("Changer de dossier — le dossier ouvert est enregistré automatiquement, sans export").clicked() {
                Some(Pos2::new(pr.left(), pr.bottom() + 8.0))
            } else {
                None
            };
            ui.add_space(4.0);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                // avatar
                let (ar, aresp) = ui.allocate_exact_size(Vec2::splat(32.0), Sense::click());
                let first = self.people.first().cloned();
                if let Some(p) = first {
                    ui.painter().circle_filled(ar.center(), 16.0, parse_hex(&p.color));
                    ui.painter().text(ar.center(), Align2::CENTER_CENTER, &p.initials, semibold(11.0), Color32::from_rgb(73, 63, 90));
                }
                avatar_click = aresp.clicked();
                ui.add_space(6.0);
                if ui.button("↻").on_hover_text("Vérifier la mise à jour").clicked() {
                    self.check_updates();
                }
                let (_, hresp) = icon_button_resp(ui, t, Icon::Help, 16.0, false);
                help_click = hresp.clicked();
                ui.add_space(1.0);
                let (_, palresp) = icon_button_resp(ui, t, Icon::Palette, 16.0, false);
                palette_click = palresp.clicked();
                ui.add_space(1.0);
                let (_, r2) = icon_button_resp(ui, t, Icon::Redo, 16.0, false);
                redo_click = r2.clicked();
                let (_, r1) = icon_button_resp(ui, t, Icon::Undo, 16.0, false);
                undo_click = r1.clicked();
                ui.add_space(8.0);
                if compact {
                    if icon_button(ui, t, Icon::Search, 16.0, false).on_hover_text("Rechercher").clicked() {
                        search_click = true;
                    }
                } else {
                    // save chip
                    let saved = self.last_saved.is_some();
                    let text = if self.dirty { "Sauvegarde…" } else if saved { "Enregistré" } else { "Sauvegarde locale" };
                    let galley = ui.painter().layout_no_wrap(text.to_string(), regular(11.0), t.muted);
                    let (sr, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 30.0, 26.0), Sense::hover());
                    ui.painter().rect_filled(sr, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 24));
                    ui.painter().circle_filled(Pos2::new(sr.left() + 13.0, sr.center().y), 3.2, Color32::from_rgb(122, 190, 160));
                    ui.painter().galley(Pos2::new(sr.left() + 21.0, sr.center().y - galley.size().y * 0.5), galley, t.muted);
                    ui.add_space(8.0);
                    // search pill
                    let (sp, spresp) = ui.allocate_exact_size(Vec2::new(218.0, 30.0), Sense::click());
                    ui.painter().rect_filled(sp, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 25));
                    ui.painter().rect_stroke(sp, CornerRadius::same(10), Stroke::new(1.0, t.line), StrokeKind::Inside);
                    paint_icon(ui.painter(), Pos2::new(sp.left() + 16.0, sp.center().y), 10.0, Icon::Search, t.faint);
                    ui.painter().text(
                        Pos2::new(sp.left() + 30.0, sp.center().y),
                        Align2::LEFT_CENTER,
                        "Rechercher dans le projet…",
                        regular(11.5),
                        t.faint,
                    );
                    let kbd = Rect::from_center_size(Pos2::new(sp.right() - 28.0, sp.center().y), Vec2::new(38.0, 20.0));
                    ui.painter().rect_filled(kbd, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 30));
                    ui.painter().text(kbd.center(), Align2::CENTER_CENTER, "Ctrl K", regular(9.0), t.faint);
                    search_click = spresp.clicked();
                }
                ui.add_space(2.0);
            });
        });
        // click outside closes menus (the popup handles its own area)
        if self.menu_open.is_some() {
            if let Some(pos) = ui.ctx().input(|i| i.pointer.interact_pos()) {
                if ui.ctx().input(|i| i.pointer.any_click()) {
                    if let Some(mp) = self.menu_pos {
                        let popup = Rect::from_min_size(mp, Vec2::new(280.0, 360.0));
                        if !popup.contains(pos) && !rect.contains(pos) {
                            self.menu_open = None;
                        }
                    }
                }
            }
        }
        let _ = menu_hits;
        if rail_click {
            self.rail_collapsed = !self.rail_collapsed;
        }
        if let Some(anchor) = project_anchor {
            self.menu_open = None;
            let opening = self.project_menu_pos.is_none();
            self.project_menu_pos = if opening { Some(anchor) } else { None };
            self.project_menu_just_opened = opening;
        }
        if search_click {
            self.palette_query.clear();
            self.palette_sel = 0;
            self.modal = ModalKind::Palette;
        }
        if undo_click {
            self.undo();
        }
        if redo_click {
            self.redo();
        }
        if help_click {
            self.modal = ModalKind::Help;
        }
        if palette_click {
            self.settings_tab = SettingsTab::Appearance;
            self.modal = ModalKind::Settings;
        }
        if avatar_click {
            self.settings_tab = SettingsTab::Project;
            self.modal = ModalKind::Settings;
        }
    }

    fn menu_popup(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(open) = self.menu_open else { return };
        let Some(pos) = self.menu_pos else { return };
        let mut chosen: Option<MenuAction> = None;
        egui::Area::new(Id::new("main_menu"))
            .order(egui::Order::Foreground)
            .fixed_pos(pos)
            .show(ctx, |ui| {
                Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(252, 250, 255, 248))
                    .corner_radius(CornerRadius::same(14))
                    .inner_margin(Margin::same(7))
                    .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 255)))
                    .shadow(egui::epaint::Shadow { offset: [0, 12], blur: 32, spread: 0, color: Color32::from_rgba_unmultiplied(70, 58, 100, 40) })
                    .show(ui, |ui| {
                        ui.set_width(268.0);
                        for item in self.menu_items(open) {
                            match item {
                                MenuItem::Separator => {
                                    ui.add_space(4.0);
                                    divider(ui, t);
                                    ui.add_space(4.0);
                                }
                                MenuItem::Entry { label, action, shortcut, danger, disabled, checked, icon } => {
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 31.0), Sense::click());
                                    if resp.hovered() && !disabled {
                                        ui.painter().rect_filled(rect.shrink2(Vec2::new(2.0, 1.0)), CornerRadius::same(8), Color32::from_rgba_unmultiplied(185, 167, 245, 40));
                                    }
                                    let color = if disabled {
                                        Color32::from_rgb(178, 172, 190)
                                    } else if danger {
                                        Color32::from_rgb(190, 85, 95)
                                    } else {
                                        t.ink
                                    };
                                    if let Some(ic) = icon {
                                        paint_icon(ui.painter(), Pos2::new(rect.left() + 16.0, rect.center().y), 10.0, ic, color);
                                    }
                                    ui.painter().text(
                                        Pos2::new(rect.left() + 32.0, rect.center().y),
                                        Align2::LEFT_CENTER,
                                        &label,
                                        regular(12.0),
                                        color,
                                    );
                                    if checked {
                                        paint_icon(ui.painter(), Pos2::new(rect.right() - 16.0, rect.center().y), 9.0, Icon::Check, t.accent.ink);
                                    } else if let Some(sc) = shortcut {
                                        ui.painter().text(
                                            Pos2::new(rect.right() - 12.0, rect.center().y),
                                            Align2::RIGHT_CENTER,
                                            sc,
                                            regular(9.5),
                                            t.faint,
                                        );
                                    }
                                    if resp.clicked() && !disabled {
                                        chosen = Some(action);
                                    }
                                }
                            }
                        }
                    });
            });
        if let Some(a) = chosen {
            self.apply_action(a);
        }
    }

    /// Titlebar dossier menu: every dossier in one list, with the open one
    /// saved first. This is the requested direct switch: no export step.
    fn project_switcher(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(pos) = self.project_menu_pos else { return };
        let mut switch_to: Option<usize> = None;
        let mut close = false;
        let mut open_all = false;
        let mut new_project = false;
        let mut import_dossier = false;
        let rows: Vec<(usize, String, String, usize, i32, bool)> = self
            .projects
            .iter()
            .enumerate()
            .map(|(i, p)| {
                (
                    i,
                    p.project_name.clone(),
                    p.accent.clone(),
                    p.open_count(),
                    p.progress(),
                    i == self.active_project,
                )
            })
            .collect();
        let mut rect = Rect::NOTHING;
        egui::Area::new(Id::new("dossier_switcher"))
            .order(egui::Order::Foreground)
            .fixed_pos(pos)
            .show(ctx, |ui| {
                let frame = Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(252, 250, 255, 250))
                    .corner_radius(CornerRadius::same(18))
                    .inner_margin(Margin::same(8))
                    .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 255)))
                    .shadow(egui::epaint::Shadow { offset: [0, 14], blur: 40, spread: 0, color: Color32::from_rgba_unmultiplied(62, 50, 96, 50) });
                let inner = frame.show(ui, |ui| {
                    ui.set_width(356.0);
                    ui.horizontal(|ui| {
                        ui.add_space(8.0);
                        ui.vertical(|ui| {
                            ui.label(RichText::new("Dossiers").font(semibold(15.0)).color(t.ink));
                            ui.label(RichText::new("Changer de dossier, sans exporter celui qui est ouvert.").font(regular(9.2)).color(t.faint));
                        });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if icon_button(ui, t, Icon::Close, 12.0, false).clicked() {
                                close = true;
                            }
                        });
                    });
                    ui.add_space(6.0);
                    ScrollArea::vertical()
                        .id_salt("dossier_switcher_scroll")
                        .max_height(330.0)
                        .auto_shrink([false, true])
                        .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
                        .show(ui, |ui| {
                            ui.set_width(340.0);
                            for (i, name, accent, open, progress, active) in &rows {
                                let (row, resp) = ui.allocate_exact_size(Vec2::new(340.0, 48.0), Sense::click());
                                if resp.hovered() || *active {
                                    ui.painter().rect_filled(row, CornerRadius::same(11), if *active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 160) });
                                }
                                let accent = parse_hex(accent);
                                ui.painter().rect_filled(
                                    Rect::from_min_size(Pos2::new(row.left() + 6.0, row.top() + 10.0), Vec2::new(4.0, 28.0)),
                                    CornerRadius::same(2),
                                    accent,
                                );
                                ui.painter().text(Pos2::new(row.left() + 20.0, row.top() + 19.0), Align2::LEFT_CENTER, truncate(name, 30), if *active { semibold(11.5) } else { regular(11.5) }, t.ink);
                                ui.painter().text(
                                    Pos2::new(row.left() + 20.0, row.top() + 34.0),
                                    Align2::LEFT_CENTER,
                                    format!("{open} tâche(s) ouverte(s) · {progress} %"),
                                    regular(8.8),
                                    t.faint,
                                );
                                if *active {
                                    paint_icon(ui.painter(), Pos2::new(row.right() - 18.0, row.center().y), 9.0, Icon::Check, t.accent.ink);
                                }
                                if resp.on_hover_text(format!("Ouvrir « {name} »")).clicked() {
                                    switch_to = Some(*i);
                                }
                                ui.add_space(2.0);
                            }
                        });
                    ui.add_space(4.0);
                    divider(ui, t);
                    if menu_line(ui, t, "Tous les dossiers", Icon::Portfolio, false) {
                        open_all = true;
                    }
                    if menu_line(ui, t, "Nouveau dossier…", Icon::Plus, false) {
                        new_project = true;
                    }
                    if menu_line(ui, t, "Ouvrir un dossier exporté…", Icon::Upload, false) {
                        import_dossier = true;
                    }
                    ui.add_space(2.0);
                    ui.horizontal(|ui| {
                        ui.add_space(8.0);
                        paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 5.0, ui.cursor().top() + 7.0), 6.0, Icon::Save, t.accent.ink);
                        ui.add_space(15.0);
                        ui.label(RichText::new("Le dossier ouvert est enregistré sur place. Aucun export n'est nécessaire.").font(regular(8.8)).color(t.muted));
                    });
                });
                rect = inner.response.rect;
            });
        let pointer = ctx.input(|i| i.pointer.interact_pos());
        let clicked = ctx.input(|i| i.pointer.any_click());
        if self.project_menu_just_opened {
            self.project_menu_just_opened = false;
        } else if clicked && pointer.map(|p| !rect.contains(p)).unwrap_or(true) {
            close = true;
        }
        if let Some(i) = switch_to {
            self.project_menu_pos = None;
            self.switch_project(i);
            close = false;
        }
        if open_all {
            self.go(View::Projects);
            close = true;
        }
        if new_project {
            self.apply_action(MenuAction::NewProject);
            close = true;
        }
        if import_dossier {
            self.import_path.clear();
            self.modal = ModalKind::Import;
            close = true;
        }
        if close {
            self.project_menu_pos = None;
        }
    }

    fn menu_items(&self, menu: &str) -> Vec<MenuItem> {
        use MenuAction::*;
        let mut v = Vec::new();
        match menu {
            "fichier" => {
                v.push(MenuItem::entry("Nouveau projet…", NewProject, Some("Ctrl N"), Icon::Doc));
                v.push(MenuItem::entry("Importer un projet…", Import, None, Icon::Upload));
                v.push(MenuItem::entry("Importer un PDF (PDFCraft)…", PdfImport, None, Icon::Pdf));
                v.push(MenuItem::entry("Dossier suivant", NextDossier, Some("Ctrl Pg. suiv"), Icon::ChevronRight));
                v.push(MenuItem::entry("Dossier précédent", PrevDossier, Some("Ctrl Pg. préc"), Icon::ChevronDown));
                v.push(MenuItem::entry("Enregistrer", Save, Some("Ctrl S"), Icon::Save));
                v.push(MenuItem::entry("Exporter une copie du projet", Export, Some("Ctrl P"), Icon::Download));
                v.push(MenuItem::entry("Exporter tous les projets", ExportAll, None, Icon::Save));
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Documents depuis un modèle…", Templates(TemplateKind::Doc), None, Icon::Doc));
                v.push(MenuItem::entry("Présentations depuis un modèle…", Templates(TemplateKind::Deck), None, Icon::Presentation));
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Réinitialiser le projet ouvert…", Reset, None, Icon::Warning).danger());
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Quitter", Quit, None, Icon::Close));
            }
            "edition" => {
                v.push(MenuItem::entry("Annuler", Undo, Some("Ctrl Z"), Icon::Undo).disabled(self.undo.is_empty()));
                v.push(MenuItem::entry("Rétablir", Redo, Some("Ctrl Y"), Icon::Redo).disabled(self.redo.is_empty()));
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Rechercher dans le projet", Search, Some("Ctrl K"), Icon::Search));
                v.push(MenuItem::entry("Nouveau document", NewDoc, None, Icon::Doc));
                v.push(MenuItem::entry("Nouvelle tâche", NewTask, Some("N"), Icon::Check));
            }
            "affichage" => {
                for view in crate::View::ALL {
                    v.push(MenuItem::entry(view.label(), View(view), None, view.icon()).checked(self.view == view));
                }
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry(if self.rail_collapsed { "Afficher la navigation" } else { "Masquer la navigation" }, ToggleRail, None, Icon::PanelLeft));
                v.push(MenuItem::entry("Plein écran", Fullscreen, None, Icon::Fullscreen));
                v.push(MenuItem::entry("Apparence de l'espace", Appearance, None, Icon::Palette));
                v.push(MenuItem::entry("Installation et poste", Install, None, Icon::Server));
            }
            "insertion" => {
                v.push(MenuItem::entry("Nouvelle tâche", NewTask, Some("N"), Icon::Check));
                v.push(MenuItem::entry("Nouveau document", NewDoc, None, Icon::Doc));
                v.push(MenuItem::entry("Nouvelle présentation", NewDeck, None, Icon::Presentation));
                v.push(MenuItem::entry("Nouveau flux de veille", MenuAction::View(crate::View::Watch), None, Icon::Rss));
                v.push(MenuItem::entry("Lien Gestion Plus…", GpLinks, None, Icon::Link));
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Nouveau graphique", MenuAction::View(crate::View::Charts), None, Icon::Chart));
                v.push(MenuItem::entry("Nouvelle formule", NewFormula, None, Icon::Table));
                v.push(MenuItem::entry("Ouvrir une sauvegarde…", Import, None, Icon::Upload));
                v.push(MenuItem::entry("Importer un PDF (PDFCraft)…", PdfImport, None, Icon::Pdf));
            }
            _ => {
                v.push(MenuItem::entry("Aide et raccourcis", Help, Some("?"), Icon::Help));
                v.push(MenuItem::entry("À propos de Projet Plus", About, None, Icon::Sparkle));
                v.push(MenuItem::Separator);
                v.push(MenuItem::entry("Installation locale", Install, None, Icon::Server));
                v.push(MenuItem::entry("Guide serveur et client", SyncHelp, None, Icon::Server));
            }
        }
        v
    }

    fn sidebar(&mut self, ui: &mut Ui, t: &Theme) {
        let w = ui.available_width();
        ui.horizontal(|ui| {
            let (r, resp) = ui.allocate_exact_size(Vec2::splat(32.0), Sense::click());
            gradient_rect(ui.painter(), r.shrink(1.0), Color32::from_rgb(204, 191, 249), Color32::from_rgb(170, 220, 211));
            ui.painter().rect_stroke(r.shrink(1.0), CornerRadius::same(10), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 200)), StrokeKind::Inside);
            ui.painter().text(r.center(), Align2::CENTER_CENTER, "P", semibold(15.0), Color32::from_rgb(58, 48, 86));
            let _ = resp;
            ui.add_space(4.0);
            ui.vertical(|ui| {
                ui.label(RichText::new("PGI Plus").font(semibold(13.0)).color(t.ink));
                let st = self.server_status();
                let sub = if st.running {
                    format!("Projet Plus · serveur {}", st.port)
                } else {
                    format!("Projet Plus · {}", self.install.mode.label())
                };
                ui.label(RichText::new(sub).font(regular(10.0)).color(t.faint));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 6.0, ui.cursor().top() + 14.0), 8.0, Icon::ChevronDown, t.faint);
                ui.add_space(10.0);
            });
        });
        ui.add_space(10.0);
        // search
        let (sr, sresp) = ui.allocate_exact_size(Vec2::new(w, 32.0), Sense::click());
        ui.painter().rect_filled(sr, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 100));
        ui.painter().rect_stroke(sr, CornerRadius::same(10), Stroke::new(1.0, t.line), StrokeKind::Inside);
        paint_icon(ui.painter(), Pos2::new(sr.left() + 16.0, sr.center().y), 10.0, Icon::Search, t.faint);
        ui.painter().text(Pos2::new(sr.left() + 32.0, sr.center().y), Align2::LEFT_CENTER, "Rechercher", regular(11.5), t.faint);
        let kbd = Rect::from_center_size(Pos2::new(sr.right() - 26.0, sr.center().y), Vec2::new(34.0, 19.0));
        ui.painter().rect_filled(kbd, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
        ui.painter().text(kbd.center(), Align2::CENTER_CENTER, "Ctrl K", regular(8.5), t.faint);
        if sresp.clicked() {
            self.palette_query.clear();
            self.palette_sel = 0;
            self.modal = ModalKind::Palette;
        }
        ui.add_space(12.0);
        let scroll_h = (ui.available_height() - 204.0).max(180.0);
        ScrollArea::vertical()
            .id_salt("sidebar_scroll")
            .auto_shrink([false, false])
            .max_height(scroll_h)
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
            .show(ui, |ui| {
                ui.set_width(w);
                // One more suite entry (Connexions) now shares this column; a
                // slightly tighter rhythm keeps every item fully visible.
                ui.spacing_mut().item_spacing.y = 3.0;
                if nav_item(ui, t, Icon::Box, "PGI Plus", Some("7"), self.view == View::Suite) {
                    self.go(View::Suite);
                }
                if nav_item(ui, t, Icon::Home, "Tableau de bord", None, self.view == View::Dashboard) {
                    self.go(View::Dashboard);
                }
                let mine = self.ws.tasks.iter().filter(|t| t.assignee == self.ws.manager_id && t.status != Status::Done).count();
                if nav_item(ui, t, Icon::Check, "Mon travail", Some(&mine.to_string()), self.kanban.mine_only && self.view == View::Kanban) {
                    self.kanban.mine_only = true;
                    self.go(View::Kanban);
                }
                if nav_item(ui, t, Icon::Chart, "Toutes les tâches", Some(&self.ws.tasks.len().to_string()), self.view == View::Kanban && !self.kanban.mine_only) {
                    self.kanban.mine_only = false;
                    self.go(View::Kanban);
                }
                if nav_item(ui, t, Icon::Portfolio, "Tous les dossiers", Some(&self.projects.len().to_string()), self.view == View::Projects) {
                    self.go(View::Projects);
                }
                if nav_item(ui, t, Icon::Building, "Gestion Plus", Some(&self.gestion.invoices.len().to_string()), self.view == View::Crm) {
                    self.go(View::Crm);
                }
                let ready = self.ws.ready_tranche_count(&self.gestion);
                if nav_item(ui, t, Icon::Euro, "Facturation", Some(&ready.to_string()), self.view == View::Billing) {
                    self.go(View::Billing);
                }
                ui.add_space(12.0);
                section_heading(ui, t, "Modules PGI Plus", false);
                let compta_n = self.gestion.journal().len().to_string();
                if nav_item(ui, t, Icon::Euro, "Compta Plus", Some(&compta_n), self.view == View::Compta) {
                    self.go(View::Compta);
                }
                let risk_n = self.gestion.suite.risks.len().to_string();
                if nav_item(ui, t, Icon::Warning, "Risk Plus", Some(&risk_n), self.view == View::Risk) {
                    self.go(View::Risk);
                }
                let rh_n = self.gestion.suite.contracts.len().to_string();
                if nav_item(ui, t, Icon::UserPlus, "RH Plus", Some(&rh_n), self.view == View::Rh) {
                    self.go(View::Rh);
                }
                let learning_n = self.gestion.suite.courses.len().to_string();
                if nav_item(ui, t, Icon::Sparkle, "Learning Plus", Some(&learning_n), self.view == View::Learning) {
                    self.go(View::Learning);
                }
                let ged_n: usize = self
                    .projects
                    .iter()
                    .enumerate()
                    .map(|(i, p)| {
                        let ws = if i == self.active_project { &self.ws } else { p };
                        ws.pages.len() + ws.decks.len() + ws.pdfs.len() + ws.gridbooks.len()
                    })
                    .sum();
                if nav_item(ui, t, Icon::Clip, "GED&ON Plus", Some(&ged_n.to_string()), self.view == View::Ged) {
                    self.go(View::Ged);
                }
                let (_, links_n, _) = self.pgi_link_totals();
                if nav_item(ui, t, Icon::Link, "Connexions", Some(&links_n.to_string()), self.view == View::Links) {
                    self.go(View::Links);
                }
                ui.add_space(14.0);
                if section_heading(ui, t, "Dossiers", true) {
                    self.apply_action(MenuAction::NewProject);
                }
                let project_rows: Vec<(usize, String, String, usize, bool)> = self
                    .projects
                    .iter()
                    .enumerate()
                    .map(|(i, p)| (i, p.project_name.clone(), p.accent.clone(), p.open_count(), i == self.active_project))
                    .collect();
                let mut switch_to = None;
                ScrollArea::vertical()
                    .id_salt("sidebar_projects")
                    .max_height(148.0)
                    .auto_shrink([false, true])
                    .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
                    .show(ui, |ui| {
                        ui.set_width(w);
                        for (i, name, accent, open, active) in project_rows {
                            if project_link(ui, t, &name, &accent, open, active, &self.appearance.icon) {
                                switch_to = Some(i);
                            }
                        }
                    });
                if let Some(i) = switch_to {
                    if i == self.active_project {
                        self.go(View::Dashboard);
                    } else {
                        self.switch_project(i);
                        self.go(View::Dashboard);
                    }
                }
                for view in [View::Kanban, View::Gantt, View::Table, View::Docs, View::Pdf, View::Presentation, View::Charts] {
                    if nav_item(ui, t, view.icon(), view.label(), None, self.view == view) {
                        self.go(view);
                    }
                }
                let new_watch = self.ws.watch_count(Curation::AQualifier);
                if nav_item(ui, t, Icon::Rss, "Veille & curation", Some(&new_watch.to_string()), self.view == View::Watch) {
                    self.go(View::Watch);
                }
                ui.add_space(4.0);
                let gp_count = self.ws.gp_link_count();
                if nav_item(ui, t, Icon::Link, "Liens Gestion Plus", Some(&gp_count.to_string()), false) {
                    self.modal = ModalKind::GpLinks;
                }
                ui.add_space(14.0);
                // Documents
                let header = section_heading_click(ui, t, "Wordcraft", self.docs_section_open, true);
                if header.0 {
                    self.docs_section_open = !self.docs_section_open;
                }
                if header.1 {
                    self.templates_kind = TemplateKind::Doc;
                    self.modal = ModalKind::Templates;
                }
                if self.docs_section_open {
                    let pages: Vec<(String, String, String)> = self.ws.pages.iter().map(|p| (p.id.clone(), p.emoji.clone(), p.title.clone())).collect();
                    for (id, emoji, title) in pages {
                        let active = self.view == View::Docs && self.ws.selected_page_id == id;
                        if page_link(ui, t, &emoji, &truncate(&title, 24), active) {
                            self.ws.selected_page_id = id;
                            self.go(View::Docs);
                        }
                    }
                    if page_add(ui, t, "Nouveau document") {
                        self.templates_kind = TemplateKind::Doc;
                        self.modal = ModalKind::Templates;
                    }
                    if page_add_icon(ui, t, Icon::Sparkle, "Partir d'un modèle") {
                        self.templates_kind = TemplateKind::Doc;
                        self.modal = ModalKind::Templates;
                    }
                }
                ui.add_space(12.0);
                let header = section_heading_click(ui, t, "Deckcraft", self.decks_section_open, true);
                if header.0 {
                    self.decks_section_open = !self.decks_section_open;
                }
                if header.1 {
                    self.templates_kind = TemplateKind::Deck;
                    self.modal = ModalKind::Templates;
                }
                if self.decks_section_open {
                    let decks: Vec<(String, String, usize)> = self.ws.decks.iter().map(|d| (d.id.clone(), d.title.clone(), d.slides.len())).collect();
                    for (id, title, n) in decks {
                        let active = self.view == View::Presentation && self.ws.selected_deck_id == id;
                        if deck_link(ui, t, &truncate(&title, 22), n, active) {
                            self.ws.selected_deck_id = id;
                            self.go(View::Presentation);
                        }
                    }
                    if page_add_icon(ui, t, Icon::Presentation, "Modèles de présentation") {
                        self.templates_kind = TemplateKind::Deck;
                        self.modal = ModalKind::Templates;
                    }
                    if page_add_icon(ui, t, Icon::Upload, "Importer un fichier") {
                        self.import_path.clear();
                        self.modal = ModalKind::Import;
                    }
                }
                ui.add_space(14.0);
                if section_heading(ui, t, "Équipe & responsables", true) {
                    self.settings_tab = SettingsTab::Project;
                    self.modal = ModalKind::Settings;
                }
                let manager = self.people.iter().find(|p| p.id == self.ws.manager_id).cloned();
                if let Some(m) = &manager {
                    let (r, _) = ui.allocate_exact_size(Vec2::new(w, 38.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 140));
                    ui.painter().circle_filled(Pos2::new(r.left() + 20.0, r.center().y), 12.0, parse_hex(&m.color));
                    ui.painter().text(Pos2::new(r.left() + 20.0, r.center().y), Align2::CENTER_CENTER, &m.initials, semibold(8.0), Color32::from_rgb(70, 62, 88));
                    ui.painter().text(Pos2::new(r.left() + 38.0, r.center().y - 7.0), Align2::LEFT_CENTER, truncate(&m.name, 21), semibold(10.0), t.ink);
                    ui.painter().text(Pos2::new(r.left() + 38.0, r.center().y + 8.0), Align2::LEFT_CENTER, "Responsable du projet", regular(8.5), t.faint);
                }
                ui.horizontal(|ui| {
                    for p in self.people.iter().filter(|p| p.id != self.ws.manager_id).take(5) {
                        let (r, resp) = ui.allocate_exact_size(Vec2::new(28.0, 28.0), Sense::click());
                        ui.painter().circle_filled(r.center(), 12.0, parse_hex(&p.color));
                        ui.painter().text(r.center(), Align2::CENTER_CENTER, &p.initials, semibold(8.5), Color32::from_rgb(70, 62, 88));
                        if resp.on_hover_text(format!("{} · {}", p.name, p.role)).clicked() {
                            self.settings_tab = SettingsTab::Project;
                            self.modal = ModalKind::Settings;
                        }
                        ui.add_space(-4.0);
                    }
                    if page_add_icon(ui, t, Icon::UserPlus, "Gérer l'équipe") {
                        self.settings_tab = SettingsTab::Project;
                        self.modal = ModalKind::Settings;
                    }
                });
                ui.add_space(10.0);
            });
        ui.add_space(4.0);
        // settings row
        let (set_rect, set_resp) = ui.allocate_exact_size(Vec2::new(w, 30.0), Sense::click());
        if set_resp.hovered() {
            ui.painter().rect_filled(set_rect, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 110));
        }
        paint_icon(ui.painter(), Pos2::new(set_rect.left() + 14.0, set_rect.center().y), 9.0, Icon::Settings, t.muted);
        ui.painter().text(Pos2::new(set_rect.left() + 30.0, set_rect.center().y), Align2::LEFT_CENTER, "Paramètres", regular(11.5), t.ink);
        paint_icon(ui.painter(), Pos2::new(set_rect.right() - 14.0, set_rect.center().y), 7.0, if self.settings_menu_open { Icon::ChevronDown } else { Icon::ChevronRight }, t.faint);
        if set_resp.clicked() {
            self.settings_menu_open = !self.settings_menu_open;
        }
        if self.settings_menu_open {
            let mut action = None;
            Frame::new()
                .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 200))
                .corner_radius(CornerRadius::same(10))
                .inner_margin(Margin::same(4))
                .stroke(Stroke::new(1.0, t.line))
                .show(ui, |ui| {
                    ui.set_width(w - 8.0);
                    for (label, act) in [
                        ("Enregistrer maintenant", MenuAction::Save),
                        ("Apparence et icône", MenuAction::Appearance),
                        ("Installation et poste", MenuAction::Install),
                        ("Réinitialiser l'espace", MenuAction::Reset),
                        ("Raccourcis et aide", MenuAction::Help),
                    ] {
                        if menu_row(ui, t, label) {
                            action = Some(act);
                        }
                    }
                });
            if let Some(a) = action {
                self.settings_menu_open = false;
                self.apply_action(a);
            }
        }
        ui.add_space(6.0);
        // local card
        let (lr, _) = ui.allocate_exact_size(Vec2::new(w, 88.0), Sense::hover());
        ui.painter().rect_filled(lr, CornerRadius::same(13), Color32::from_rgba_unmultiplied(255, 255, 255, 125));
        ui.painter().rect_stroke(lr, CornerRadius::same(13), Stroke::new(1.0, t.line), StrokeKind::Inside);
        let st = self.server_status();
        ui.painter().circle_filled(Pos2::new(lr.left() + 18.0, lr.top() + 20.0), 8.0, if st.running { t.accent.soft } else { Color32::from_rgb(238, 235, 244) });
        paint_icon(ui.painter(), Pos2::new(lr.left() + 18.0, lr.top() + 20.0), 8.0, if st.running { Icon::Server } else { Icon::Check }, if st.running { t.accent.ink } else { t.faint });
        ui.painter().text(Pos2::new(lr.left() + 32.0, lr.top() + 15.0), Align2::LEFT_CENTER, if st.running { "Serveur actif" } else { "Base locale" }, semibold(11.0), t.ink);
        let sub = if st.running { format!("{} · port {}", self.install.mode.label(), st.port) } else { self.install.mode.label().to_string() };
        ui.painter().text(Pos2::new(lr.left() + 32.0, lr.top() + 30.0), Align2::LEFT_CENTER, sub, regular(9.5), t.faint);
        let save_btn = Rect::from_min_size(Pos2::new(lr.left() + 10.0, lr.top() + 44.0), Vec2::new(w / 2.0 - 14.0, 26.0));
        let new_btn = Rect::from_min_size(Pos2::new(lr.center().x + 4.0, lr.top() + 44.0), Vec2::new(w / 2.0 - 14.0, 26.0));
        let sresp = ui.interact(save_btn, Id::new("side_save"), Sense::click());
        let nresp = ui.interact(new_btn, Id::new("side_new"), Sense::click());
        ui.painter().rect_filled(save_btn, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 180));
        ui.painter().rect_filled(new_btn, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 90));
        ui.painter().text(save_btn.center(), Align2::CENTER_CENTER, "Enregistrer", regular(10.0), t.ink);
        ui.painter().text(new_btn.center(), Align2::CENTER_CENTER, "Nouveau projet", regular(10.0), t.muted);
        if sresp.clicked() {
            self.save_now();
        }
        if nresp.clicked() {
            self.apply_action(MenuAction::NewProject);
        }
        ui.add_space(6.0);
        let (vr, _) = ui.allocate_exact_size(Vec2::new(w, 18.0), Sense::hover());
        ui.painter().text(vr.left_center(), Align2::LEFT_CENTER, "PGI Plus · Projet Plus 1.9", regular(9.0), t.faint);
        ui.painter().text(vr.right_center(), Align2::RIGHT_CENTER, "Aucun compte", regular(9.0), t.faint);
    }

    fn tabstrip(&mut self, ui: &mut Ui, t: &Theme) {
        ui.horizontal(|ui| {
            ScrollArea::horizontal().show(ui, |ui| {
                ui.horizontal(|ui| {
                    // The portfolio is a sidebar entry; keeping it out of the
                    // project tabs leaves room for the ten working views.
                    for view in [
                        View::Dashboard,
                        View::Kanban,
                        View::Gantt,
                        View::Table,
                        View::Docs,
                        View::Pdf,
                        View::Presentation,
                        View::Charts,
                    ] {
                        let active = self.view == view;
                        let clicked = tab_button(ui, t, view, active);
                        if clicked {
                            self.kanban.mine_only = false;
                            self.go(view);
                        }
                        ui.add_space(1.0);
                    }
                });
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Nouvelle tâche", Some(Icon::Plus)).clicked() {
                    self.new_task(Status::Todo);
                }
            });
        });
    }

    fn statusbar(&mut self, ui: &mut Ui, t: &Theme) {
        let rect = ui.max_rect();
        ui.horizontal(|ui| {
            ui.add_space(6.0);
            let (dot_rect, _) = ui.allocate_exact_size(Vec2::new(8.0, 8.0), Sense::hover());
            ui.painter().circle_filled(dot_rect.center(), 3.2, Color32::from_rgb(116, 196, 164));
            ui.label(RichText::new("Prêt").font(regular(10.0)).color(t.muted));
            ui.add_space(8.0);
            ui.label(RichText::new("·").font(regular(10.0)).color(t.faint));
            ui.add_space(8.0);
            ui.label(RichText::new(&self.ws.project_name).font(regular(10.0)).color(t.muted));
            ui.add_space(6.0);
            ui.label(
                RichText::new(format!("dossier {} / {}", self.active_project + 1, self.projects.len()))
                    .font(regular(9.5))
                    .color(t.faint),
            );
            if self.view.is_suite() {
                ui.add_space(8.0);
                ui.label(RichText::new(format!("· module {}", self.view.label())).font(regular(9.5)).color(t.accent.ink));
            }
            ui.add_space(12.0);
            if rect.width() >= 970.0 {
                let invoice_count = self.gestion.invoices.len();
                let invoices_label = if invoice_count == 1 { "1 facture".to_string() } else { format!("{invoice_count} factures") };
                ui.label(
                    RichText::new(format!(
                        "{} tâches · {} documents · {} présentations · {} clients · {} devis · {} · {} flux",
                        self.ws.tasks.len(),
                        self.ws.pages.len(),
                        self.ws.decks.len(),
                        self.gestion.clients.len(),
                        self.gestion.quotes.len(),
                        invoices_label,
                        self.ws.feeds.len()
                    ))
                    .font(regular(10.0))
                    .color(t.faint),
                );
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.add_space(8.0);
                ui.label(RichText::new("PGI Plus · Projet Plus 1.9").font(regular(9.5)).color(t.faint));
                ui.add_space(12.0);
                let st = self.server_status();
                let (dot2, _) = ui.allocate_exact_size(Vec2::new(8.0, 8.0), Sense::hover());
                ui.painter().circle_filled(dot2.center(), 3.0, if st.running { Color32::from_rgb(116, 196, 164) } else { t.faint });
                let text = if st.running { format!("Serveur actif · port {}", st.port) } else { "Sauvegarde locale active".to_string() };
                ui.label(RichText::new(text).font(regular(9.5)).color(t.muted));
            });
        });
        let _ = rect;
    }

    fn build_content(&mut self, ui: &mut Ui, t: &Theme) {
        match self.view {
            View::Projects => self.projects_view(ui, t),
            View::Dashboard => self.dashboard(ui, t),
            View::Kanban => self.kanban_view(ui, t),
            View::Gantt => self.gantt_view(ui, t),
            View::Table => self.gridcraft_view(ui, t),
            View::Docs => self.wordcraft_view(ui, t),
            View::Pdf => self.pdfcraft_view(ui, t),
            View::Presentation => self.deckcraft_view(ui, t),
            View::Charts => self.charts_view(ui, t),
            View::Watch => self.watch_view(ui, t),
            View::Crm => self.crm_view(ui, t),
            View::Billing => self.billing_view(ui, t),
            View::Suite => self.suite_hub(ui, t),
            View::Compta => self.compta_view(ui, t),
            View::Risk => self.risk_view(ui, t),
            View::Rh => self.rh_view(ui, t),
            View::Learning => self.learning_view(ui, t),
            View::Ged => self.ged_view(ui, t),
            View::Links => self.links_view(ui, t),
        }
    }

    fn modals(&mut self, ctx: &egui::Context, t: &Theme) {
        // The document window belongs to a fiche: when the fiche closes, it
        // closes with it. It is drawn after the sheet so it sits on top.
        if self.modal != ModalKind::Task || self.task_draft.is_none() {
            self.doc_preview = None;
        }
        match self.modal {
            ModalKind::None => {}
            ModalKind::Task => self.task_modal(ctx, t),
            ModalKind::Settings => self.settings_modal(ctx, t),
            ModalKind::NewProject => self.new_project_modal(ctx, t),
            ModalKind::ProjectEdit => self.project_edit_modal(ctx, t),
            ModalKind::ConfirmDeleteProject => self.delete_project_modal(ctx, t),
            ModalKind::Formula => self.formula_modal(ctx, t),
            ModalKind::Palette => self.palette_modal(ctx, t),
            ModalKind::About => self.about_modal(ctx, t),
            ModalKind::Help => self.help_modal(ctx, t),
            ModalKind::Import => self.import_modal(ctx, t),
            ModalKind::PdfImport => self.pdf_import_modal(ctx, t),
            ModalKind::ConfirmReset => self.reset_modal(ctx, t),
            ModalKind::Templates => self.templates_modal(ctx, t),
            ModalKind::GpLinks => self.gp_links_modal(ctx, t),
            ModalKind::SyncHelp => self.sync_help_modal(ctx, t),
        }
        self.doc_preview_modal(ctx, t);
    }

    fn modal_frame(t: &Theme) -> Frame {
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(250, 248, 255, 250))
            .corner_radius(CornerRadius::same(20))
            .inner_margin(Margin::same(22))
            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 255)))
            .shadow(egui::epaint::Shadow { offset: [0, 18], blur: 48, spread: 0, color: Color32::from_rgba_unmultiplied(60, 50, 95, 55) })
    }

    fn task_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(mut draft) = self.task_draft.clone() else {
            self.modal = ModalKind::None;
            return;
        };
        let mut close = false;
        let mut save = false;
        let mut delete = false;
        let mut confirm_delete = false;
        let mut add_sub = false;
        let mut open_child: Option<String> = None;
        let mut open_doc: Option<(AttachKind, String)> = None;
        Modal::new(Id::new("task_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(600.0);
                ui.horizontal(|ui| {
                    paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 8.0, ui.cursor().top() + 12.0), 10.0, Icon::Board, t.muted);
                    ui.add_space(20.0);
                    let kicker = if draft.is_new {
                        "Nouvelle tâche".to_string()
                    } else if draft.task.parent.is_empty() {
                        "Détail de la tâche".to_string()
                    } else {
                        let parent = self.ws.task(&draft.task.parent).map(|p| p.title.clone()).unwrap_or_default();
                        format!("Sous-étape de « {} »", truncate(&parent, 34))
                    };
                    ui.label(RichText::new(kicker).font(regular(11.0)).color(t.muted));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                        let st = draft.task.status;
                        let (fg, bg) = (t.status[st.order()], t.status_soft[st.order()]);
                        chip(ui, self.ws.status_name(st), fg, bg);
                    });
                });
                ui.add_space(8.0);
                let mut title = draft.task.title.clone();
                ui.add(
                    TextEdit::singleline(&mut title)
                        .hint_text("Titre de la tâche")
                        .font(semibold(22.0))
                        .margin(Vec2::new(10.0, 8.0))
                        .desired_width(f32::INFINITY),
                );
                draft.task.title = title;
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    for (label, tab) in [
                        ("Détails", TaskTab::Details),
                        ("Sous-étapes", TaskTab::Sub),
                        ("Antériorités", TaskTab::Deps),
                        ("Documents", TaskTab::Docs),
                        ("Gestion Plus", TaskTab::Gp),
                        ("Notes", TaskTab::Notes),
                    ] {
                        let active = draft.tab == tab;
                        if pill(ui, t, label, active, true).clicked() {
                            draft.tab = tab;
                        }
                    }
                });
                ui.add_space(8.0);
                ScrollArea::vertical().id_salt("task_scroll").max_height(400.0).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    match draft.tab {
                        TaskTab::Details => {
                            egui::Grid::new("task_grid").num_columns(2).spacing([22.0, 12.0]).show(ui, |ui| {
                                form_label(ui, t, "Statut");
                                combo_status(ui, t, &mut draft.task.status, "st", &self.ws.status_names);
                                ui.end_row();
                                form_label(ui, t, "Priorité");
                                combo_priority(ui, t, &mut draft.task.priority, "pr");
                                ui.end_row();
                                form_label(ui, t, "Assigné à");
                                let mut assignee = draft.task.assignee.clone();
                                egui::ComboBox::from_id_salt("assignee")
                                    .selected_text(self.people_name(&assignee))
                                    .width(200.0)
                                    .show_ui(ui, |ui| {
                                        for p in &self.people {
                                            ui.selectable_value(&mut assignee, p.id.clone(), &p.name);
                                        }
                                    });
                                draft.task.assignee = assignee;
                                ui.end_row();
                                form_label(ui, t, "Étiquette");
                                let mut tag = draft.task.tag.clone();
                                egui::ComboBox::from_id_salt("tag")
                                    .selected_text(&tag)
                                    .width(200.0)
                                    .show_ui(ui, |ui| {
                                        for tg in TAG_LIST {
                                            ui.selectable_value(&mut tag, tg.to_string(), tg);
                                        }
                                    });
                                draft.task.tag = tag;
                                ui.end_row();
                                form_label(ui, t, "Date de début");
                                ui.add(TextEdit::singleline(&mut draft.task.start).desired_width(200.0));
                                ui.end_row();
                                form_label(ui, t, "Date de fin");
                                ui.add(TextEdit::singleline(&mut draft.task.end).desired_width(200.0));
                                ui.end_row();
                                form_label(ui, t, "Budget (€)");
                                ui.add(egui::DragValue::new(&mut draft.task.budget).range(0..=10_000_000).speed(100.0));
                                ui.end_row();
                                form_label(ui, t, "Durée");
                                ui.label(RichText::new(format!("{} jours", draft.task.duration())).font(regular(12.0)).color(t.ink));
                                ui.end_row();
                                form_label(ui, t, "Avancement");
                                ui.horizontal(|ui| {
                                    ui.add(egui::Slider::new(&mut draft.task.progress, 0..=100).suffix(" %").show_value(true));
                                    if small_text(ui, t, "−10").clicked() {
                                        draft.task.progress = (draft.task.progress - 10).max(0);
                                    }
                                    if small_text(ui, t, "+10").clicked() {
                                        draft.task.progress = (draft.task.progress + 10).min(100);
                                    }
                                    if small_text(ui, t, "0").clicked() {
                                        draft.task.progress = 0;
                                    }
                                    if small_text(ui, t, "100").clicked() {
                                        draft.task.progress = 100;
                                    }
                                });
                                ui.end_row();
                                ui.label("");
                                ui.label(RichText::new("Astuce : Ctrl + Entrée enregistre la tâche.").font(regular(9.5)).color(t.faint));
                                ui.end_row();
                            });
                        }
                        TaskTab::Sub => {
                            let task_id = draft.task.id.clone();
                            ui.label(RichText::new("Une étape peut contenir ses propres phases. Choisissez son étape parente, créez des sous-étapes, puis ouvrez le Gantt d'une seule étape depuis la timeline.").font(regular(10.5)).color(t.muted));
                            ui.add_space(7.0);
                            form_label(ui, t, "Étape parente");
                            let parent_label = if draft.task.parent.is_empty() {
                                "Aucune (étape principale)".to_string()
                            } else {
                                self.ws
                                    .task(&draft.task.parent)
                                    .map(|p| p.title.clone())
                                    .unwrap_or_else(|| "Étape supprimée".into())
                            };
                            egui::ComboBox::from_id_salt("task_parent")
                                .width(ui.available_width().min(400.0))
                                .selected_text(truncate(&parent_label, 56))
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(draft.task.parent.is_empty(), "Aucune (étape principale)").clicked() {
                                        draft.task.parent.clear();
                                    }
                                    let candidates: Vec<Task> = self
                                        .ws
                                        .tasks
                                        .iter()
                                        .filter(|c| c.id != task_id && !self.ws.is_descendant(&c.id, &task_id))
                                        .cloned()
                                        .collect();
                                    for candidate in candidates {
                                        let depth = self.ws.task_depth(&candidate.id);
                                        let prefix = if depth == 0 { String::new() } else { format!("{}↳ ", "    ".repeat(depth.min(5))) };
                                        if ui
                                            .selectable_label(draft.task.parent == candidate.id, format!("{prefix}{}", candidate.title))
                                            .clicked()
                                        {
                                            draft.task.parent = candidate.id.clone();
                                        }
                                    }
                                });
                            ui.add_space(3.0);
                            ui.label(RichText::new("Les indicateurs du projet comptent l'étape principale, pas ses sous-étapes : aucun double comptage.").font(regular(8.8)).color(t.faint));
                            ui.add_space(10.0);

                            let kids: Vec<Task> = self.ws.children(&task_id).into_iter().cloned().collect();
                            let avg = self.ws.children_avg_progress(&task_id);
                            let span = self.ws.subtree_span(&task_id);
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Sous-étapes").font(semibold(12.0)).color(t.ink));
                                if !kids.is_empty() {
                                    chip(ui, &kids.len().to_string(), t.accent.ink, t.accent.soft);
                                }
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    if small_primary(ui, t, "+ Créer une sous-étape").clicked() {
                                        add_sub = true;
                                    }
                                });
                            });
                            ui.add_space(5.0);
                            if kids.is_empty() {
                                Frame::new()
                                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 105))
                                    .corner_radius(CornerRadius::same(10))
                                    .inner_margin(Margin::same(12))
                                    .stroke(Stroke::new(1.0, t.line))
                                    .show(ui, |ui| {
                                        ui.set_width(ui.available_width());
                                        ui.label(RichText::new("Aucune sous-étape pour l'instant. Une sous-étape est une phase de cette étape : elle apparaît sous elle dans le Gantt et peut avoir sa propre timeline.").font(regular(9.6)).color(t.muted));
                                    });
                            } else {
                                ui.horizontal_wrapped(|ui| {
                                    if let Some((start, end)) = span.clone() {
                                        if small_text(ui, t, "Aligner les dates sur les sous-étapes").on_hover_text(format!("{} → {}", fmt_short(&start), fmt_short(&end))).clicked() {
                                            draft.task.start = start;
                                            draft.task.end = end;
                                        }
                                    }
                                    if let Some(mean) = avg {
                                        if small_text(ui, t, &format!("Reporter la moyenne ({mean} %)")).clicked() {
                                            draft.task.progress = mean;
                                        }
                                    }
                                });
                                ui.add_space(5.0);
                                for kid in kids {
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 42.0), Sense::click());
                                    ui.painter().rect_filled(rect, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, if resp.hovered() { 190 } else { 110 }));
                                    ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 45)), StrokeKind::Inside);
                                    let fg = t.status[kid.status.order()];
                                    ui.painter().circle_filled(Pos2::new(rect.left() + 16.0, rect.center().y), 4.2, fg);
                                    ui.painter().text(Pos2::new(rect.left() + 28.0, rect.center().y - 7.0), Align2::LEFT_CENTER, truncate(&kid.title, 42), regular(10.2), t.ink);
                                    ui.painter().text(
                                        Pos2::new(rect.left() + 28.0, rect.center().y + 8.0),
                                        Align2::LEFT_CENTER,
                                        format!("{} · {} → {} · {} %", self.ws.status_name(kid.status), fmt_short(&kid.start), fmt_short(&kid.end), kid.progress),
                                        regular(8.3),
                                        t.faint,
                                    );
                                    if self.ws.has_children(&kid.id) {
                                        ui.painter().text(Pos2::new(rect.right() - 58.0, rect.center().y), Align2::RIGHT_CENTER, format!("{} sous-étapes", self.ws.child_count(&kid.id)), regular(8.0), t.faint);
                                    }
                                    paint_icon(ui.painter(), Pos2::new(rect.right() - 14.0, rect.center().y), 7.0, Icon::ArrowRight, if resp.hovered() { t.accent.ink } else { t.faint });
                                    if resp.on_hover_text("Ouvrir cette sous-étape").clicked() {
                                        open_child = Some(kid.id.clone());
                                    }
                                    ui.add_space(4.0);
                                }
                            }
                        }
                        TaskTab::Deps => {
                            ui.label(RichText::new("Cochez les tâches qui doivent être terminées avant celle-ci. La timeline dessine la flèche et signale les décalages.").font(regular(10.5)).color(t.muted));
                            ui.add_space(4.0);
                            let deps_now: Vec<Task> = draft.task.deps.iter().filter_map(|id| self.ws.task(id).cloned()).collect();
                            let latest = deps_now.iter().map(|d| parse_date(&d.end)).max().unwrap_or(0);
                            let earliest = if latest == 0 { String::new() } else { date_str(latest + 1) };
                            let late = latest > 0 && parse_date(&draft.task.start) < latest + 1;
                            Frame::new()
                                .fill(if late { Color32::from_rgb(255, 243, 236) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 130) })
                                .corner_radius(CornerRadius::same(10))
                                .inner_margin(Margin::same(10))
                                .stroke(Stroke::new(1.0, if late { Color32::from_rgb(240, 190, 160) } else { t.line }))
                                .show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.horizontal(|ui| {
                                        paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 8.0, ui.cursor().top() + 8.0), 8.0, if late { Icon::Warning } else { Icon::Link }, if late { t.priority[2] } else { t.accent.ink });
                                        ui.add_space(22.0);
                                        ui.vertical(|ui| {
                                            ui.label(RichText::new(if latest == 0 { "Aucune antériorité".to_string() } else { format!("Démarrage au plus tôt : {}", fmt_long(&earliest)) }).font(semibold(10.5)).color(t.ink));
                                            ui.label(RichText::new(if late { "La tâche démarre avant la fin de ses antériorités : alignez-la ou ajustez les dates." } else { "Les antériorités sont respectées par les dates actuelles." }).font(regular(9.2)).color(if late { Color32::from_rgb(170, 100, 70) } else { t.muted }));
                                        });
                                        if late {
                                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                                if small_primary(ui, t, "Aligner").clicked() {
                                                    let dur = draft.task.duration().max(1);
                                                    draft.task.start = earliest.clone();
                                                    draft.task.end = add_days(&draft.task.start, dur - 1);
                                                }
                                            });
                                        }
                                    });
                                });
                            ui.add_space(8.0);
                            let mut others: Vec<Task> = self.ws.tasks.iter().filter(|x| x.id != draft.task.id).cloned().collect();
                            others.sort_by(|a, b| a.start.cmp(&b.start));
                            if others.is_empty() {
                                ui.label(RichText::new("Créez une autre tâche pour pouvoir la relier.").font(regular(10.0)).color(t.faint));
                            }
                            for other in others {
                                let would_loop = self.dep_would_cycle(&draft.task.id, &other.id);
                                let mut checked = draft.task.deps.contains(&other.id);
                                ui.horizontal(|ui| {
                                    if ui.add_enabled(!would_loop, egui::Checkbox::new(&mut checked, "")).changed() {
                                        if checked {
                                            draft.task.deps.push(other.id.clone());
                                        } else {
                                            draft.task.deps.retain(|d| d != &other.id);
                                        }
                                    }
                                    let fg = t.status[other.status.order()];
                                    dot(ui, fg, 7.0);
                                    ui.label(RichText::new(&other.title).font(regular(11.0)).color(if would_loop { t.faint } else { t.ink }));
                                    if would_loop {
                                        ui.label(RichText::new("créerait une boucle").font(regular(8.5)).color(t.priority[3]));
                                    } else if checked {
                                        ui.label(RichText::new(if parse_date(&draft.task.start) < parse_date(&other.end) + 1 { "⚠ fin après le début" } else { "✓ ordre respecté" }).font(regular(8.5)).color(if parse_date(&draft.task.start) < parse_date(&other.end) + 1 { t.priority[2] } else { t.status[3] }));
                                    }
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        ui.label(RichText::new(format!("{} → {}", fmt_short(&other.start), fmt_short(&other.end))).font(regular(8.8)).color(t.faint));
                                        let p = self.people.iter().find(|p| p.id == other.assignee);
                                        if let Some(p) = p {
                                            ui.painter().circle_filled(Pos2::new(ui.cursor().right() - 10.0, ui.cursor().top() + 8.0), 8.0, parse_hex(&p.color));
                                            ui.add_space(24.0);
                                        }
                                    });
                                });
                                ui.add_space(2.0);
                            }
                            let successors: Vec<Task> = self.ws.tasks.iter().filter(|x| x.deps.contains(&draft.task.id)).cloned().collect();
                            if !successors.is_empty() {
                                ui.add_space(10.0);
                                ui.label(RichText::new("Ils dépendent de cette tâche").font(semibold(10.0)).color(t.ink));
                                ui.horizontal_wrapped(|ui| {
                                    for s in successors {
                                        chip(ui, &truncate(&s.title, 34), t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 180));
                                    }
                                });
                            }
                        }
                        TaskTab::Docs => {
                            let attached = draft.task.attachments.clone();
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Documents de l'étape").font(semibold(12.0)).color(t.ink));
                                if !attached.is_empty() {
                                    let n = attached.len();
                                    chip(ui, &format!("{n} rattaché{}", if n > 1 { "s" } else { "" }), t.accent.ink, t.accent.soft);
                                }
                            });
                            ui.label(
                                RichText::new("Cliquez sur un document pour l'ouvrir dans une fenêtre d'aperçu, par-dessus cette fiche : vous ne perdez pas votre place.")
                                    .font(regular(10.5))
                                    .color(t.muted),
                            );
                            ui.add_space(7.0);

                            let mut detach: Option<Attachment> = None;
                            if attached.is_empty() {
                                Frame::new()
                                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 105))
                                    .corner_radius(CornerRadius::same(10))
                                    .stroke(Stroke::new(1.0, t.line))
                                    .inner_margin(Margin::same(12))
                                    .show(ui, |ui| {
                                        ui.set_width(ui.available_width());
                                        ui.label(RichText::new("Aucun document rattaché pour l'instant. Choisissez un document ci-dessous : il apparaîtra ici, prêt à être ouvert.").font(regular(9.6)).color(t.muted));
                                    });
                            } else {
                                for a in &attached {
                                    let (emoji, meta) = match a.kind {
                                        AttachKind::Page => (
                                            self.ws.page(&a.id).map(|p| p.emoji.clone()).unwrap_or_else(|| "📄".into()),
                                            "Wordcraft · document".to_string(),
                                        ),
                                        AttachKind::Deck => {
                                            let n = self.ws.decks.iter().find(|d| d.id == a.id).map(|d| d.slides.len()).unwrap_or(0);
                                            ("🎞".to_string(), format!("Deckcraft · {n} diapositive{}", if n > 1 { "s" } else { "" }))
                                        }
                                        AttachKind::Grid => {
                                            let n = self.ws.grid_book(&a.id).map(|g| g.sheets.len()).unwrap_or(0);
                                            ("▦".to_string(), format!("Gridcraft · {n} feuille{}", if n > 1 { "s" } else { "" }))
                                        }
                                    };
                                    let title = self.ws.attachment_title(a);
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 44.0), Sense::click());
                                    let hover = resp.hovered();
                                    ui.painter().rect_filled(rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, if hover { 205 } else { 138 }));
                                    ui.painter().rect_stroke(
                                        rect,
                                        CornerRadius::same(10),
                                        Stroke::new(1.0, if hover { t.accent.color } else { Color32::from_rgba_unmultiplied(120, 110, 150, 34) }),
                                        StrokeKind::Inside,
                                    );
                                    let tile = Rect::from_center_size(Pos2::new(rect.left() + 24.0, rect.center().y), Vec2::splat(28.0));
                                    ui.painter().rect_filled(tile, CornerRadius::same(8), t.accent.soft);
                                    ui.painter().text(tile.center(), Align2::CENTER_CENTER, emoji, regular(14.0), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 46.0, rect.center().y - 7.0), Align2::LEFT_CENTER, truncate(&title, 46), semibold(10.6), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 46.0, rect.center().y + 9.0), Align2::LEFT_CENTER, meta, regular(8.4), t.faint);
                                    let detach_rect = Rect::from_center_size(Pos2::new(rect.right() - 22.0, rect.center().y), Vec2::splat(26.0));
                                    let detach_resp = ui.interact(detach_rect, Id::new(("doc_detach", a.kind.key(), &a.id)), Sense::click());
                                    if detach_resp.hovered() {
                                        ui.painter().circle_filled(detach_rect.center(), 12.0, Color32::from_rgba_unmultiplied(255, 235, 238, 235));
                                    }
                                    paint_icon(ui.painter(), detach_rect.center(), 8.0, Icon::Close, if detach_resp.hovered() { t.priority[3] } else { t.faint });
                                    ui.painter().text(Pos2::new(detach_rect.left() - 26.0, rect.center().y), Align2::RIGHT_CENTER, "Aperçu", regular(9.2), t.accent.ink);
                                    paint_icon(ui.painter(), Pos2::new(detach_rect.left() - 12.0, rect.center().y), 6.5, Icon::ArrowRight, t.accent.ink);
                                    if detach_resp.on_hover_text("Détacher de cette fiche").clicked() {
                                        detach = Some(a.clone());
                                    } else if resp.on_hover_text("Ouvrir l'aperçu du document").clicked() {
                                        open_doc = Some((a.kind, a.id.clone()));
                                    }
                                }
                            }
                            if let Some(a) = detach {
                                draft.task.attachments.retain(|x| !(x.kind == a.kind && x.id == a.id));
                            }

                            let mut candidates: Vec<(AttachKind, String, String, String)> = Vec::new();
                            for p in &self.ws.pages {
                                if !draft.task.attachments.iter().any(|a| a.kind == AttachKind::Page && a.id == p.id) {
                                    candidates.push((AttachKind::Page, p.id.clone(), p.title.clone(), p.emoji.clone()));
                                }
                            }
                            for d in &self.ws.decks {
                                if !draft.task.attachments.iter().any(|a| a.kind == AttachKind::Deck && a.id == d.id) {
                                    candidates.push((AttachKind::Deck, d.id.clone(), d.title.clone(), "🎞".into()));
                                }
                            }
                            for g in &self.ws.gridbooks {
                                if !draft.task.attachments.iter().any(|a| a.kind == AttachKind::Grid && a.id == g.id) {
                                    candidates.push((AttachKind::Grid, g.id.clone(), g.title.clone(), "▦".into()));
                                }
                            }
                            ui.add_space(12.0);
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Rattacher un document").font(semibold(11.0)).color(t.ink));
                                ui.label(RichText::new("un clic l'ajoute à la fiche").font(regular(8.6)).color(t.faint));
                            });
                            ui.add_space(4.0);
                            if candidates.is_empty() {
                                ui.label(RichText::new("Tous les documents du projet sont déjà rattachés à cette étape.").font(regular(9.2)).color(t.faint));
                            } else {
                                for (kind, id, title, emoji) in candidates {
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 34.0), Sense::click());
                                    let hover = resp.hovered();
                                    ui.painter().rect_filled(rect, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, if hover { 185 } else { 74 }));
                                    ui.painter().text(Pos2::new(rect.left() + 12.0, rect.center().y), Align2::LEFT_CENTER, emoji, regular(12.0), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 34.0, rect.center().y - 6.0), Align2::LEFT_CENTER, truncate(&title, 48), regular(10.0), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 34.0, rect.center().y + 8.0), Align2::LEFT_CENTER, kind.label(), regular(8.0), t.faint);
                                    let plus = Pos2::new(rect.right() - 20.0, rect.center().y);
                                    ui.painter().circle_stroke(plus, 8.0, Stroke::new(1.1, if hover { t.accent.ink } else { t.faint }));
                                    ui.painter().text(plus, Align2::CENTER_CENTER, "+", regular(10.5), if hover { t.accent.ink } else { t.faint });
                                    if resp.on_hover_text("Rattacher à cette fiche").clicked() {
                                        draft.task.attachments.push(Attachment { kind, id: id.clone() });
                                    }
                                }
                            }
                            ui.add_space(8.0);
                            ui.label(RichText::new("Les documents restent dans Wordcraft, Deckcraft ou Gridcraft : la fiche ne fait que les référencer.").font(regular(9.0)).color(t.faint));
                        }
                        TaskTab::Gp => {
                            ui.label(RichText::new("Reliez cette étape à une fiche Gestion Plus : client, produit ou devis. Le lien reste indicatif et s'ouvre dans votre navigateur.").font(regular(10.5)).color(t.muted));
                            ui.add_space(8.0);
                            form_label(ui, t, "Client");
                            let selected_client = self
                                .gestion
                                .clients
                                .iter()
                                .find(|c| c.id == draft.task.client_id)
                                .map(|c| c.name.clone())
                                .or_else(|| if draft.task.gp.client.trim().is_empty() { None } else { Some(draft.task.gp.client.clone()) })
                                .unwrap_or_else(|| "Aucun client".into());
                            egui::ComboBox::from_id_salt("task_gp_client")
                                .width(ui.available_width())
                                .selected_text(truncate(&selected_client, 54))
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(draft.task.client_id.is_empty() && draft.task.gp.client.is_empty(), "Aucun client").clicked() {
                                        draft.task.client_id.clear();
                                        draft.task.gp.client.clear();
                                    }
                                    for client in &self.gestion.clients {
                                        if ui.selectable_label(draft.task.client_id == client.id, &client.name).clicked() {
                                            draft.task.client_id = client.id.clone();
                                            draft.task.gp.client = client.name.clone();
                                        }
                                    }
                                });
                            ui.add_space(6.0);
                            form_label(ui, t, "Produit / prestation");
                            let selected_product = self
                                .gestion
                                .products
                                .iter()
                                .find(|p| p.id == draft.task.product_id)
                                .map(|p| p.name.clone())
                                .or_else(|| if draft.task.gp.produit.trim().is_empty() { None } else { Some(draft.task.gp.produit.clone()) })
                                .unwrap_or_else(|| "Aucun produit".into());
                            egui::ComboBox::from_id_salt("task_gp_product")
                                .width(ui.available_width())
                                .selected_text(truncate(&selected_product, 54))
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(draft.task.product_id.is_empty() && draft.task.gp.produit.is_empty(), "Aucun produit").clicked() {
                                        draft.task.product_id.clear();
                                        draft.task.gp.produit.clear();
                                    }
                                    for product in &self.gestion.products {
                                        if ui.selectable_label(draft.task.product_id == product.id, &product.name).clicked() {
                                            draft.task.product_id = product.id.clone();
                                            draft.task.gp.produit = product.name.clone();
                                        }
                                    }
                                });
                            ui.add_space(6.0);
                            form_label(ui, t, "Devis");
                            let selected_quote = self
                                .gestion
                                .quotes
                                .iter()
                                .find(|q| q.id == draft.task.quote_id)
                                .map(|q| format!("{} · {}", q.number, q.title))
                                .or_else(|| if draft.task.gp.devis.trim().is_empty() { None } else { Some(draft.task.gp.devis.clone()) })
                                .unwrap_or_else(|| "Aucun devis".into());
                            egui::ComboBox::from_id_salt("task_gp_quote")
                                .width(ui.available_width())
                                .selected_text(truncate(&selected_quote, 54))
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(draft.task.quote_id.is_empty() && draft.task.gp.devis.is_empty(), "Aucun devis").clicked() {
                                        draft.task.quote_id.clear();
                                        draft.task.gp.devis.clear();
                                    }
                                    for quote in &self.gestion.quotes {
                                        if ui.selectable_label(draft.task.quote_id == quote.id, format!("{} · {}", quote.number, quote.title)).clicked() {
                                            draft.task.quote_id = quote.id.clone();
                                            draft.task.gp.devis = quote.number.clone();
                                        }
                                    }
                                });
                            ui.add_space(6.0);
                            form_label(ui, t, "Lien vers la fiche (optionnel)");
                            ui.add(TextEdit::singleline(&mut draft.task.gp.url).desired_width(f32::INFINITY).hint_text("https://…"));
                            ui.add_space(8.0);
                            ui.horizontal(|ui| {
                                if !self.ws.gp_url.trim().is_empty() {
                                    if ghost_button(ui, t, "Ouvrir Gestion Plus", Some(Icon::Link)).clicked() {
                                        ui.ctx().open_url(egui::OpenUrl { url: self.ws.gp_url.clone(), new_tab: true });
                                    }
                                }
                                if !draft.task.gp.url.trim().is_empty() {
                                    if ghost_button(ui, t, "Ouvrir la fiche", Some(Icon::Link)).clicked() {
                                        ui.ctx().open_url(egui::OpenUrl { url: draft.task.gp.url.clone(), new_tab: true });
                                    }
                                }
                                if !draft.task.gp.is_empty() && ghost_button(ui, t, "Retirer le lien", Some(Icon::Trash)).clicked() {
                                    draft.task.gp = GpLink::default();
                                    draft.task.client_id.clear();
                                    draft.task.product_id.clear();
                                    draft.task.quote_id.clear();
                                }
                            });
                            if !draft.task.gp.is_empty() {
                                ui.add_space(8.0);
                                Frame::new().fill(t.accent.soft).corner_radius(CornerRadius::same(10)).inner_margin(Margin::same(10)).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.label(RichText::new(draft.task.gp.summary()).font(semibold(10.5)).color(t.accent.ink));
                                });
                            }
                        }
                        TaskTab::Notes => task_notes_panel(ui, t, &mut draft),
                    }
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    if !draft.is_new {
                        if confirm_delete {
                            let sub_n = self.ws.descendant_ids(&draft.task.id).len();
                            let label = if sub_n > 0 {
                                format!("Confirmer la suppression (+ {sub_n} sous-étape(s))")
                            } else {
                                "Confirmer la suppression".to_string()
                            };
                            if ui.add(egui::Button::new(RichText::new(label).font(regular(11.0)).color(Color32::from_rgb(180, 60, 75)))).clicked() {
                                delete = true;
                            }
                            if ui.button("Annuler").clicked() {
                                confirm_delete = false;
                            }
                        } else if ghost_button(ui, t, "Supprimer", Some(Icon::Trash)).clicked() {
                            confirm_delete = true;
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, if draft.is_new { "Créer la tâche" } else { "Enregistrer" }, Some(Icon::Check)).clicked() {
                            save = true;
                        }
                        if ghost_button(ui, t, "Annuler", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if add_sub {
            let parent_id = draft.task.id.clone();
            // Create or save the step first, so the new one has a real parent.
            self.task_draft = Some(draft);
            self.save_task_draft();
            if self.modal == ModalKind::None {
                self.new_subtask(&parent_id);
            }
            return;
        }
        if let Some(child) = open_child {
            self.task_draft = Some(draft);
            self.save_task_draft();
            if self.modal == ModalKind::None {
                self.open_task(&child);
            }
            return;
        }
        if close {
            self.task_draft = None;
            self.doc_preview = None;
            self.modal = ModalKind::None;
            return;
        }
        if save {
            self.task_draft = Some(draft);
            self.save_task_draft();
            self.doc_preview = None;
            return;
        }
        if delete {
            let id = draft.task.id.clone();
            self.delete_task(&id);
            self.doc_preview = None;
            return;
        }
        self.task_draft = Some(draft);
        if let Some((kind, id)) = open_doc {
            self.open_doc_preview(kind, &id);
        }
    }

    /// Opens the contextual document window above the fiche. The task sheet is
    /// not closed, so looking at a document never discards an unsaved edit.
    pub fn open_doc_preview(&mut self, kind: AttachKind, id: &str) {
        self.doc_preview = Some(DocPreview { kind, id: id.to_string(), sheet: 0 });
    }

    fn preview_age(ms: i64) -> String {
        let mins = ((now_ms() - ms).max(0)) / 60_000;
        if mins < 2 {
            "à l'instant".to_string()
        } else if mins < 60 {
            format!("il y a {mins} min")
        } else if mins < 1440 {
            format!("il y a {} h", mins / 60)
        } else {
            format!("il y a {} j", mins / 1440)
        }
    }

    /// The contextual window opened by clicking a document in a fiche
    /// (request of the person). Its own preview first; the full module stays
    /// one click away.
    fn doc_preview_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(preview) = self.doc_preview.clone() else { return };
        let mut close = false;
        let mut open_module = false;
        let mut toggle_attach = false;
        let mut sheet = preview.sheet;

        let page = if preview.kind == AttachKind::Page { self.ws.page(&preview.id).cloned() } else { None };
        let deck = if preview.kind == AttachKind::Deck {
            self.ws.decks.iter().find(|d| d.id == preview.id).cloned()
        } else {
            None
        };
        let book = if preview.kind == AttachKind::Grid {
            self.ws
                .grid_book(&preview.id)
                .or_else(|| if preview.id == "table" { self.ws.gridbooks.first() } else { None })
                .cloned()
        } else {
            None
        };
        let exists = page.is_some() || deck.is_some() || book.is_some();
        let title = self.ws.attachment_title(&Attachment { kind: preview.kind, id: preview.id.clone() });
        let (emoji, meta) = match preview.kind {
            AttachKind::Page => page
                .as_ref()
                .map(|p| {
                    (
                        p.emoji.clone(),
                        format!("Wordcraft · {} mots · modifié {}", p.body.split_whitespace().count(), App::preview_age(p.updated_at)),
                    )
                })
                .unwrap_or_else(|| ("📄".to_string(), "Wordcraft · document".to_string())),
            AttachKind::Deck => deck
                .as_ref()
                .map(|d| {
                    let n = d.slides.len();
                    (
                        "🎞".to_string(),
                        format!("Deckcraft · {n} diapositive{} · thème {}", if n > 1 { "s" } else { "" }, d.theme),
                    )
                })
                .unwrap_or_else(|| ("🎞".to_string(), "Deckcraft · présentation".to_string())),
            AttachKind::Grid => book
                .as_ref()
                .map(|g| {
                    let n = g.sheets.len();
                    (
                        "▦".to_string(),
                        format!("Gridcraft · {n} feuille{} · classeur", if n > 1 { "s" } else { "" }),
                    )
                })
                .unwrap_or_else(|| ("▦".to_string(), "Gridcraft · classeur".to_string())),
        };
        let attached = self
            .task_draft
            .as_ref()
            .map(|d| d.task.attachments.iter().any(|a| a.kind == preview.kind && a.id == preview.id))
            .unwrap_or(false);
        let module_label = match preview.kind {
            AttachKind::Page => "Wordcraft",
            AttachKind::Deck => "Deckcraft",
            AttachKind::Grid => "Gridcraft",
        };

        let response = Modal::new(Id::new("doc_preview_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 72))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(820.0);
                ui.horizontal(|ui| {
                    let (tile, _) = ui.allocate_exact_size(Vec2::splat(42.0), Sense::hover());
                    ui.painter().rect_filled(tile, CornerRadius::same(12), t.accent.soft);
                    ui.painter().text(tile.center(), Align2::CENTER_CENTER, &emoji, regular(20.0), t.ink);
                    ui.add_space(7.0);
                    ui.vertical(|ui| {
                        ui.label(RichText::new(format!("{} · aperçu", preview.kind.label())).font(regular(10.0)).color(t.faint));
                        ui.label(RichText::new(truncate(&title, 52)).font(semibold(21.0)).color(t.ink));
                        ui.label(RichText::new(&meta).font(regular(9.4)).color(t.muted));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 17.0, false).on_hover_text("Fermer l'aperçu").clicked() {
                            close = true;
                        }
                        ui.add_space(4.0);
                        chip(ui, if attached { "Rattaché" } else { "Non rattaché" }, if attached { t.accent.ink } else { t.muted }, if attached { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 150) });
                    });
                });
                ui.add_space(9.0);

                if !exists {
                    Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(255, 245, 245, 210))
                        .corner_radius(CornerRadius::same(12))
                        .inner_margin(Margin::same(18))
                        .stroke(Stroke::new(1.0, Color32::from_rgb(240, 205, 210)))
                        .show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(RichText::new("Ce document n'existe plus dans le projet. Il a peut-être été supprimé ; la fiche en garde la référence.").font(regular(10.5)).color(t.muted));
                        });
                } else {
                    match preview.kind {
                        AttachKind::Page => {
                            if let Some(page) = &page {
                                ScrollArea::vertical()
                                    .id_salt("doc_preview_page_scroll")
                                    .max_height(410.0)
                                    .auto_shrink([false, false])
                                    .show(ui, |ui| {
                                        ui.set_width(ui.available_width());
                                        Frame::new()
                                            .fill(Color32::from_rgb(255, 254, 253))
                                            .corner_radius(CornerRadius::same(12))
                                            .inner_margin(Margin::symmetric(38, 32))
                                            .stroke(Stroke::new(1.0, Color32::from_rgb(231, 231, 238)))
                                            .shadow(egui::epaint::Shadow {
                                                offset: [0, 8],
                                                blur: 26,
                                                spread: 0,
                                                color: Color32::from_rgba_unmultiplied(60, 50, 95, 28),
                                            })
                                            .show(ui, |ui| {
                                                ui.set_width(ui.available_width());
                                                let w = ui.available_width();
                                                crate::wordcraft::draw_document(ui, t, &page.body, w, 0.95, false);
                                            });
                                    });
                                ui.add_space(4.0);
                                ui.label(
                                    RichText::new("Aperçu en lecture seule. « Ouvrir dans Wordcraft » permet de modifier le document.")
                                        .font(regular(8.8))
                                        .color(t.faint),
                                );
                            }
                        }
                        AttachKind::Deck => {
                            if let Some(deck) = &deck {
                                ScrollArea::vertical()
                                    .id_salt("doc_preview_deck_scroll")
                                    .max_height(410.0)
                                    .auto_shrink([false, false])
                                    .show(ui, |ui| {
                                        ui.set_width(ui.available_width());
                                        for (i, slide) in deck.slides.iter().enumerate() {
                                            let cover = slide.layout == "cover" || slide.layout == "section";
                                            Frame::new()
                                                .fill(if cover {
                                                    Color32::from_rgba_unmultiplied(244, 240, 255, 236)
                                                } else {
                                                    Color32::from_rgba_unmultiplied(255, 255, 255, 210)
                                                })
                                                .corner_radius(CornerRadius::same(12))
                                                .inner_margin(Margin::same(14))
                                                .stroke(Stroke::new(
                                                    1.0,
                                                    if cover { Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 80) } else { t.line },
                                                ))
                                                .show(ui, |ui| {
                                                    ui.set_width(ui.available_width());
                                                    ui.horizontal(|ui| {
                                                        let (num, _) = ui.allocate_exact_size(Vec2::splat(28.0), Sense::hover());
                                                        ui.painter().circle_filled(num.center(), 12.0, t.accent.soft);
                                                        ui.painter().text(num.center(), Align2::CENTER_CENTER, format!("{}", i + 1), semibold(8.5), t.accent.ink);
                                                        ui.add_space(4.0);
                                                        ui.vertical(|ui| {
                                                            ui.label(
                                                                RichText::new(truncate(&slide.title, 70))
                                                                    .font(if cover { semibold(16.0) } else { semibold(13.0) })
                                                                    .color(t.ink),
                                                            );
                                                            ui.label(
                                                                RichText::new(format!(
                                                                    "{} · diapositive {} sur {}",
                                                                    crate::deckcraft::layout_label(&slide.layout),
                                                                    i + 1,
                                                                    deck.slides.len()
                                                                ))
                                                                .font(regular(8.2))
                                                                .color(t.faint),
                                                            );
                                                        });
                                                    });
                                                    let body = slide.body.trim();
                                                    if !body.is_empty() {
                                                        ui.add_space(3.0);
                                                        for line in body.lines().map(str::trim).filter(|l| !l.is_empty()) {
                                                            ui.horizontal_top(|ui| {
                                                                let (d, _) = ui.allocate_exact_size(Vec2::new(12.0, 14.0), Sense::hover());
                                                                ui.painter().circle_filled(Pos2::new(d.left() + 4.0, d.center().y), 2.2, t.accent.deep);
                                                                ui.label(RichText::new(line).font(regular(10.0)).color(t.muted));
                                                            });
                                                        }
                                                    }
                                                    if !slide.notes.trim().is_empty() {
                                                        ui.add_space(3.0);
                                                        ui.label(RichText::new(format!("Notes : {}", truncate(slide.notes.trim(), 150))).font(regular(8.4)).italics().color(t.faint));
                                                    }
                                                });
                                            ui.add_space(6.0);
                                        }
                                    });
                                ui.add_space(4.0);
                                ui.label(
                                    RichText::new("Aperçu des diapositives. « Ouvrir dans Deckcraft » lance le mode édition ou le diaporama.")
                                        .font(regular(8.8))
                                        .color(t.faint),
                                );
                            }
                        }
                        AttachKind::Grid => {
                            if let Some(book) = &book {
                                let si = sheet.min(book.sheets.len().saturating_sub(1));
                                let calc = crate::grid::calculate(book);
                                let sheet_ref = &book.sheets[si];
                                // A preview, not the full sheet: keep the table inside
                                // the window and never let one long note cell stretch it.
                                let rows = sheet_ref.used_rows().min(16u16);
                                let cols = sheet_ref.used_cols().min(8u16);
                                let cell_w = |c: u16| if c == 0 { 150.0 } else { 88.0 };
                                if book.sheets.len() > 1 {
                                    ui.horizontal_wrapped(|ui| {
                                        for (i, s) in book.sheets.iter().enumerate() {
                                            if pill(ui, t, &s.name, i == si, true).clicked() {
                                                sheet = i;
                                            }
                                        }
                                    });
                                    ui.add_space(4.0);
                                }
                                ScrollArea::both()
                                    .id_salt("doc_preview_grid_scroll")
                                    .max_height(372.0)
                                    .auto_shrink([false, false])
                                    .show(ui, |ui| {
                                        egui::Grid::new("doc_preview_grid").spacing([1.0, 1.0]).show(ui, |ui| {
                                            Frame::new()
                                                .fill(Color32::TRANSPARENT)
                                                .inner_margin(Margin::symmetric(7, 5))
                                                .show(ui, |ui| {
                                                    ui.set_min_width(20.0);
                                                    ui.label(RichText::new("").font(regular(8.2)));
                                                });
                                            for c in 0..cols {
                                                Frame::new()
                                                    .fill(Color32::from_rgb(230, 235, 247))
                                                    .inner_margin(Margin::symmetric(7, 5))
                                                    .corner_radius(CornerRadius::same(4))
                                                    .show(ui, |ui| {
                                                        ui.set_min_width(cell_w(c));
                                                        ui.set_max_width(cell_w(c));
                                                        ui.label(RichText::new(crate::grid::col_name(c)).font(semibold(8.5)).color(t.muted));
                                                    });
                                            }
                                            ui.end_row();
                                            for r in 0..rows {
                                                Frame::new()
                                                    .fill(Color32::from_rgb(245, 245, 250))
                                                    .inner_margin(Margin::symmetric(7, 5))
                                                    .corner_radius(CornerRadius::same(4))
                                                    .show(ui, |ui| {
                                                        ui.set_min_width(20.0);
                                                        ui.label(RichText::new(format!("{}", r + 1)).font(regular(8.2)).color(t.faint));
                                                    });
                                                for c in 0..cols {
                                                    let style = sheet_ref.style(r, c);
                                                    let value = calc.display(book, si, r, c);
                                                    let mut fill = crate::grid_view::fill_color(style.fill);
                                                    if fill == Color32::TRANSPARENT {
                                                        fill = Color32::from_rgba_unmultiplied(255, 255, 255, 190);
                                                    }
                                                    Frame::new()
                                                        .fill(fill)
                                                        .inner_margin(Margin::symmetric(7, 5))
                                                        .corner_radius(CornerRadius::same(3))
                                                        .show(ui, |ui| {
                                                            ui.set_min_width(cell_w(c));
                                                            ui.set_max_width(cell_w(c));
                                                            ui.label(
                                                                RichText::new(truncate(&value, if c == 0 { 26 } else { 15 }))
                                                                    .font(if style.bold { semibold(9.4) } else { regular(9.4) })
                                                                    .color(if style.italic { t.muted } else { t.ink }),
                                                            );
                                                        });
                                                }
                                                ui.end_row();
                                            }
                                        });
                                    });
                                ui.add_space(4.0);
                                ui.label(
                                    RichText::new(if rows < sheet_ref.used_rows() || cols < sheet_ref.used_cols() {
                                        "Aperçu limité aux 16 premières lignes et 8 premières colonnes du classeur."
                                    } else {
                                        "Aperçu du classeur. « Ouvrir dans Gridcraft » permet de modifier les cellules et les formules."
                                    })
                                    .font(regular(8.8))
                                    .color(t.faint),
                                );
                            }
                        }
                    }
                }

                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if exists {
                        let label = if attached { "Détacher de cette fiche" } else { "Rattacher à cette fiche" };
                        if ghost_button(ui, t, label, Some(if attached { Icon::Close } else { Icon::Clip })).clicked() {
                            toggle_attach = true;
                        }
                        ui.add_space(4.0);
                        ui.label(RichText::new("le choix est conservé avec « Enregistrer » dans la fiche").font(regular(8.2)).color(t.faint));
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, &format!("Ouvrir dans {module_label}"), Some(Icon::ArrowRight)).clicked() {
                            open_module = true;
                        }
                        if ghost_button(ui, t, "Fermer", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if response.should_close() {
            close = true;
        }

        if toggle_attach {
            if let Some(draft) = self.task_draft.as_mut() {
                if attached {
                    draft.task.attachments.retain(|a| !(a.kind == preview.kind && a.id == preview.id));
                } else {
                    draft.task.attachments.push(Attachment { kind: preview.kind, id: preview.id.clone() });
                }
            }
        }
        if open_module {
            self.doc_preview = None;
            if self.task_draft.as_ref().map(|d| d.task.title.trim().is_empty()).unwrap_or(false) {
                self.toast("Donnez d'abord un titre à la tâche, puis enregistrez-la.");
                return;
            }
            if self.task_draft.is_some() {
                self.save_task_draft();
            }
            self.open_doc_in_module(preview.kind, &preview.id, sheet);
        } else if close {
            self.doc_preview = None;
        } else {
            self.doc_preview = Some(DocPreview { kind: preview.kind, id: preview.id.clone(), sheet });
        }
    }

    /// Selects a document in its own module, the way the original fiche's
    /// « Ouvrir » button does, then switches to that module.
    fn open_doc_in_module(&mut self, kind: AttachKind, id: &str, sheet: usize) {
        if !self.ws.select_document(kind, id) {
            self.toast("Ce document n'existe plus dans le projet.");
            return;
        }
        match kind {
            AttachKind::Page => {
                self.go(View::Docs);
                self.docs.editing = false;
                self.docs.draft = self.ws.page(&self.ws.selected_page_id).map(|p| p.body.clone()).unwrap_or_default();
                self.word.sel = (0, 0);
            }
            AttachKind::Deck => {
                self.deck.slide = 0;
                self.go(View::Presentation);
            }
            AttachKind::Grid => {
                self.grid.sheet = sheet;
                self.grid.sel = (0, 0);
                self.go(View::Table);
            }
        }
    }

    fn settings_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut changed = false;
        Modal::new(Id::new("settings_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(680.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Réglages").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Votre espace, à votre façon").font(semibold(21.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 17.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    for (label, tab) in [
                        ("Apparence", SettingsTab::Appearance),
                        ("Projet", SettingsTab::Project),
                        ("Installation", SettingsTab::Install),
                        ("Données", SettingsTab::Data),
                    ] {
                        if pill(ui, t, label, self.settings_tab == tab, true).clicked() {
                            self.settings_tab = tab;
                        }
                        ui.add_space(2.0);
                    }
                });
                ui.add_space(8.0);
                ScrollArea::vertical()
                    .id_salt("settings_body")
                    .max_height(470.0)
                    .auto_shrink([false, false])
                    .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        match self.settings_tab {
                            SettingsTab::Appearance => {
                                section_title(ui, t, "Couleur d'accent", "Elle colore les boutons, onglets actifs et repères du projet.");
                                ui.horizontal(|ui| {
                                    for (id, label) in ACCENTS {
                                        let a = accent(id);
                                        let (rect, resp) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::click());
                                        ui.painter().circle_filled(rect.center(), 16.0, a.color);
                                        if resp.hovered() || self.appearance.accent == id {
                                            ui.painter().circle_stroke(rect.center(), 19.0, Stroke::new(2.0, a.ink));
                                        }
                                        if self.appearance.accent == id {
                                            paint_icon(ui.painter(), rect.center(), 9.0, Icon::Check, a.ink);
                                        }
                                        if resp.clicked() {
                                            self.appearance.accent = id.into();
                                            changed = true;
                                        }
                                        if resp.on_hover_text(label).clicked() {}
                                        ui.add_space(5.0);
                                    }
                                });
                                ui.add_space(14.0);
                                section_title(ui, t, "Icône du projet", "Une empreinte simple pour reconnaître cet espace.");
                                ui.horizontal_wrapped(|ui| {
                                    for ic in ICONS {
                                        let active = self.appearance.icon == ic;
                                        let (rect, resp) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::click());
                                        if active || resp.hovered() {
                                            ui.painter().rect_filled(rect, CornerRadius::same(10), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 120) });
                                        }
                                        ui.painter().text(rect.center(), Align2::CENTER_CENTER, ic, regular(19.0), t.ink);
                                        if resp.clicked() {
                                            self.appearance.icon = ic.into();
                                            changed = true;
                                        }
                                        ui.add_space(3.0);
                                    }
                                });
                                ui.add_space(14.0);
                                section_title(ui, t, "Ambiance", "Le fond de l'espace, en dégradés très doux.");
                                ui.horizontal_wrapped(|ui| {
                                    for (id, label) in AMBIANCES {
                                        let active = self.appearance.ambiance == id;
                                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(148.0, 62.0), Sense::click());
                                        let demo = Appearance { accent: self.appearance.accent.clone(), icon: self.appearance.icon.clone(), ambiance: id.into(), glass: self.appearance.glass };
                                        let th = Theme::new(&demo);
                                        ui.painter().rect_filled(rect, CornerRadius::same(11), th.bg_mid);
                                        ui.painter().circle_filled(Pos2::new(rect.left() + 34.0, rect.top() + 24.0), 22.0, Color32::from_rgba_unmultiplied(th.blob_a.r(), th.blob_a.g(), th.blob_a.b(), 100));
                                        ui.painter().circle_filled(Pos2::new(rect.right() - 30.0, rect.bottom() - 16.0), 24.0, Color32::from_rgba_unmultiplied(th.blob_b.r(), th.blob_b.g(), th.blob_b.b(), 90));
                                        ui.painter().rect_stroke(rect, CornerRadius::same(11), Stroke::new(if active { 2.0 } else { 1.0 }, if active { t.accent.deep } else { t.line }), StrokeKind::Inside);
                                        ui.painter().text(Pos2::new(rect.left() + 11.0, rect.bottom() - 10.0), Align2::LEFT_BOTTOM, label, semibold(10.0), t.ink);
                                        if resp.clicked() {
                                            self.appearance.ambiance = id.into();
                                            changed = true;
                                        }
                                        ui.add_space(7.0);
                                    }
                                });
                                ui.add_space(14.0);
                                section_title(ui, t, "Effet verre", "Plus le curseur monte, plus les cartes sont opaques.");
                                let mut glass = self.appearance.glass;
                                if ui.add(egui::Slider::new(&mut glass, 0.0..=1.0).show_value(false)).changed() {
                                    self.appearance.glass = glass;
                                    changed = true;
                                }
                                ui.add_space(10.0);
                                let preview = Frame::new()
                                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 210))
                                    .corner_radius(CornerRadius::same(14))
                                    .inner_margin(Margin::same(12))
                                    .stroke(Stroke::new(1.0, t.line));
                                preview.show(ui, |ui| {
                                    ui.horizontal(|ui| {
                                        let (r, _) = ui.allocate_exact_size(Vec2::splat(34.0), Sense::hover());
                                        ui.painter().circle_filled(r.center(), 16.0, t.accent.soft);
                                        ui.painter().text(r.center(), Align2::CENTER_CENTER, &self.appearance.icon, regular(15.0), t.ink);
                                        ui.add_space(4.0);
                                        ui.vertical(|ui| {
                                            ui.label(RichText::new("Aperçu").font(semibold(11.5)).color(t.ink));
                                            ui.label(RichText::new("Votre espace, à votre couleur.").font(regular(9.5)).color(t.muted));
                                        });
                                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                            primary_button(ui, t, "Nouvelle tâche", Some(Icon::Plus));
                                        });
                                    });
                                });
                                ui.add_space(8.0);
                                ui.horizontal(|ui| {
                                    if ghost_button(ui, t, "Style Gestion Plus", Some(Icon::Sparkle)).clicked() {
                                        self.appearance.accent = "gestion".into();
                                        self.appearance.ambiance = "gestion".into();
                                        changed = true;
                                    }
                                    if ghost_button(ui, t, "Réinitialiser l'apparence", None).clicked() {
                                        self.appearance = Appearance::default();
                                        changed = true;
                                    }
                                });
                            }
                            SettingsTab::Project => {
                                section_title(ui, t, "Projet", "Le nom et la description apparaissent dans l'espace et les exports.");
                                field(ui, t, "Nom du projet", &mut self.ws.project_name, false);
                                ui.add_space(8.0);
                                form_label(ui, t, "Description");
                                let mut desc = self.ws.project_description.clone();
                                if ui.add(TextEdit::multiline(&mut desc).desired_rows(2).desired_width(f32::INFINITY)).changed() {
                                    self.ws.project_description = desc;
                                    changed = true;
                                }
                                ui.add_space(10.0);
                                ui.horizontal(|ui| {
                                    ui.vertical(|ui| {
                                        form_label(ui, t, "Client Gestion Plus");
                                        let clients = self.gestion.clients.clone();
                                        let selected = clients.iter().find(|c| c.id == self.ws.client_id).map(|c| c.name.clone()).unwrap_or_else(|| {
                                            if self.ws.client_name.trim().is_empty() { "Aucun client lié".into() } else { format!("{} (non lié)", self.ws.client_name) }
                                        });
                                        egui::ComboBox::from_id_salt("settings_project_client")
                                            .width(300.0)
                                            .selected_text(truncate(&selected, 32))
                                            .show_ui(ui, |ui| {
                                                if ui.selectable_label(self.ws.client_id.is_empty(), "Aucun client lié").clicked() {
                                                    self.ws.client_id.clear();
                                                    self.ws.client_name.clear();
                                                    changed = true;
                                                }
                                                for client in &clients {
                                                    if ui.selectable_label(self.ws.client_id == client.id, &client.name).clicked() {
                                                        self.ws.client_id = client.id.clone();
                                                        self.ws.client_name = client.name.clone();
                                                        changed = true;
                                                    }
                                                }
                                            });
                                        if small_text(ui, t, "Gérer les clients dans Gestion Plus →").clicked() {
                                            self.modal = ModalKind::None;
                                            self.view = View::Crm;
                                            self.crm_tab = CrmTab::Clients;
                                        }
                                    });
                                    ui.add_space(14.0);
                                    ui.vertical(|ui| {
                                        form_label(ui, t, "Référence interne");
                                        if ui.add(TextEdit::singleline(&mut self.ws.reference).desired_width(180.0).hint_text("PRJ-2026-014")).changed() {
                                            changed = true;
                                        }
                                    });
                                });
                                ui.add_space(8.0);
                                form_label(ui, t, "Adresse de Gestion Plus");
                                if ui.add(TextEdit::singleline(&mut self.ws.gp_url).desired_width(f32::INFINITY).hint_text("https://gestionplus.exemple.fr")).changed() {
                                    changed = true;
                                }
                                ui.add_space(10.0);
                                form_label(ui, t, "Couleur de ce projet");
                                ui.horizontal(|ui| {
                                    for accent in PROJECT_ACCENTS {
                                        let color = parse_hex(accent);
                                        let (rect, resp) = ui.allocate_exact_size(Vec2::splat(28.0), Sense::click());
                                        ui.painter().circle_filled(rect.center(), 11.0, color);
                                        if self.ws.accent == accent {
                                            ui.painter().circle_stroke(rect.center(), 13.0, Stroke::new(1.6, t.ink));
                                            ui.painter().circle_filled(rect.center(), 3.5, Color32::WHITE);
                                        }
                                        if resp.clicked() {
                                            self.ws.accent = accent.to_string();
                                            changed = true;
                                        }
                                    }
                                });
                                ui.add_space(10.0);
                                ui.label(
                                    RichText::new(format!(
                                        "Ce projet est l'un de vos {} projets. Le portefeuille permet de les ouvrir, dupliquer ou supprimer sans toucher aux autres.",
                                        self.projects.len()
                                    ))
                                    .font(regular(9.2))
                                    .color(t.faint),
                                );
                                if ghost_button(ui, t, "Ouvrir le portefeuille", Some(Icon::Portfolio)).clicked() {
                                    close = true;
                                    self.go(View::Projects);
                                }
                                ui.add_space(14.0);
                                section_title(ui, t, "Responsables", "Désignez qui pilote le projet, puis personnalisez l'équipe.");
                                let mut owner = self.ws.manager_id.clone();
                                let owner_name = self.people.iter().find(|p| p.id == owner).map(|p| format!("{} · {}", p.name, p.role)).unwrap_or_else(|| "Choisir un responsable".into());
                                egui::ComboBox::from_id_salt("project_owner")
                                    .selected_text(owner_name)
                                    .width(410.0)
                                    .show_ui(ui, |ui| {
                                        for p in &self.people {
                                            ui.selectable_value(&mut owner, p.id.clone(), format!("{} · {}", p.name, p.role));
                                        }
                                    });
                                if owner != self.ws.manager_id {
                                    self.ws.manager_id = owner.clone();
                                    changed = true;
                                }
                                ui.add_space(12.0);
                                ui.label(RichText::new("Équipe").font(semibold(12.0)).color(t.ink));
                                ui.label(RichText::new("Cliquez sur la pastille pour changer la couleur. Le responsable ne peut pas être retiré avant d'en désigner un autre.").font(regular(9.2)).color(t.faint));
                                ui.add_space(4.0);
                                let manager_now = self.ws.manager_id.clone();
                                let people_len = self.people.len();
                                let mut remove_person: Option<String> = None;
                                let mut add_person = false;
                                for p in &mut self.people {
                                    ui.horizontal(|ui| {
                                        let (r, resp) = ui.allocate_exact_size(Vec2::splat(26.0), Sense::click());
                                        ui.painter().circle_filled(r.center(), 11.0, parse_hex(&p.color));
                                        ui.painter().text(r.center(), Align2::CENTER_CENTER, &p.initials, semibold(8.5), Color32::from_rgb(70, 62, 88));
                                        if resp.on_hover_text("Changer la couleur").clicked() {
                                            let idx = PERSON_COLORS.iter().position(|c| *c == p.color).unwrap_or(0);
                                            p.color = PERSON_COLORS[(idx + 1) % PERSON_COLORS.len()].into();
                                            changed = true;
                                        }
                                        let mut name = p.name.clone();
                                        if ui.add(TextEdit::singleline(&mut name).desired_width(170.0).font(regular(11.0))).changed() {
                                            p.name = name;
                                            p.initials = initials(&p.name);
                                            changed = true;
                                        }
                                        let mut role = p.role.clone();
                                        if ui.add(TextEdit::singleline(&mut role).desired_width(170.0).font(regular(10.5)).text_color(t.muted)).changed() {
                                            p.role = role;
                                            changed = true;
                                        }
                                        if p.id == manager_now {
                                            chip(ui, "Responsable", t.accent.ink, t.accent.soft);
                                        } else if people_len > 1 {
                                            if icon_button(ui, t, Icon::Trash, 10.0, false).on_hover_text("Retirer de l'équipe").clicked() {
                                                remove_person = Some(p.id.clone());
                                            }
                                        }
                                    });
                                    ui.add_space(2.0);
                                }
                                if let Some(id) = remove_person {
                                    self.people.retain(|p| p.id != id);
                                    for task in &mut self.ws.tasks {
                                        if task.assignee == id {
                                            task.assignee = self.ws.manager_id.clone();
                                        }
                                    }
                                    changed = true;
                                }
                                ui.add_space(4.0);
                                if ghost_button(ui, t, "Ajouter un membre", Some(Icon::UserPlus)).clicked() {
                                    add_person = true;
                                }
                                if add_person {
                                    let idx = self.people.len();
                                    let n = self.people.len() + 1;
                                    self.people.push(new_person(&format!("Membre {n}"), "Contributeur", idx));
                                    changed = true;
                                }
                            }
                            SettingsTab::Install => {
                                if !cfg!(target_os = "windows") {
                                    ui.label(RichText::new("Les dossiers sont enregistrés sur cet appareil.").color(t.ink));
                                    return;
                                }
                                let install_state = install::state();
                                let installed_here = install_state.is_installed();
                                Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 140)).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(11)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.label(RichText::new(if installed_here { install::MODIFY_HEADER } else { install::INSTALL_HEADER }).font(semibold(10.5)).color(t.ink));
                                    ui.label(RichText::new(format!("Version installateur {} · {}", install::BUNDLE_VERSION, install::WINDOWS_64_ONLY_MESSAGE)).font(regular(8.5)).color(t.faint));
                                    let status = if !installed_here {
                                        install::INSTALL_MESSAGE.to_string()
                                    } else if install_state.is_complete() {
                                        format!("{} — Projet Plus est dans votre menu Démarrer.", install::SUCCESS_INSTALL_HEADER)
                                    } else if install_state.registered {
                                        "L'entrée Applications est présente, mais le raccourci du menu Démarrer manque : cliquez sur Réparer.".to_string()
                                    } else {
                                        "Le raccourci du menu Démarrer est présent, mais l'entrée Applications manque : cliquez sur Réparer.".to_string()
                                    };
                                    ui.label(RichText::new(status).font(regular(9.5)).color(t.muted));
                                    ui.add_space(6.0);
                                    ui.horizontal(|ui| {
                                        if installed_here {
                                            if primary_button(ui, t, install::REPAIR_BUTTON, Some(Icon::Check)).clicked() {
                                                match install::repair() {
                                                    Ok(report) => self.toast(format!(
                                                        "{} — {}",
                                                        install::SUCCESS_REPAIR_HEADER,
                                                        if report.shortcut_restored {
                                                            "raccourci restauré, entrée Applications vérifiée."
                                                        } else {
                                                            "raccourci et entrée Applications vérifiés."
                                                        }
                                                    )),
                                                    Err(e) => self.toast(format!("{} : {e}", install::FAILURE_REPAIR_HEADER)),
                                                }
                                            }
                                            if small_text(ui, t, install::UNINSTALL_BUTTON).clicked() {
                                                match install::uninstall() {
                                                    Ok(()) => self.toast(format!("{} — vos projets sont conservés.", install::SUCCESS_UNINSTALL_HEADER)),
                                                    Err(e) => self.toast(format!("{} : {e}", install::FAILURE_UNINSTALL_HEADER)),
                                                }
                                            }
                                        } else if primary_button(ui, t, install::INSTALL_BUTTON, Some(Icon::Download)).clicked() {
                                            match install::install() {
                                                Ok(path) => self.toast(format!("{} — {}", install::SUCCESS_INSTALL_HEADER, path.display())),
                                                Err(e) => self.toast(format!("{} : {e}", install::FAILURE_INSTALL_HEADER)),
                                            }
                                        }
                                    });
                                });
                                ui.add_space(10.0);
                                section_title(ui, t, "Type d'installation", "Choisissez comment cet ordinateur participe au projet.");
                                for mode in [InstallMode::Local, InstallMode::Server, InstallMode::Client] {
                                    let active = self.install.mode == mode;
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 54.0), Sense::click());
                                    if active || resp.hovered() {
                                        ui.painter().rect_filled(rect, CornerRadius::same(11), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 110) });
                                    }
                                    if active {
                                        ui.painter().circle_stroke(Pos2::new(rect.left() + 20.0, rect.center().y), 7.0, Stroke::new(1.5, t.accent.ink));
                                        ui.painter().circle_filled(Pos2::new(rect.left() + 20.0, rect.center().y), 3.0, t.accent.ink);
                                    } else {
                                        ui.painter().circle_stroke(Pos2::new(rect.left() + 20.0, rect.center().y), 7.0, Stroke::new(1.2, t.faint));
                                    }
                                    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.center().y - 8.0), Align2::LEFT_CENTER, mode.label(), semibold(11.5), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.center().y + 9.0), Align2::LEFT_CENTER, mode.description(), regular(9.5), t.muted);
                                    if resp.clicked() {
                                        self.install.mode = mode;
                                        changed = true;
                                        self.restart_server();
                                    }
                                    ui.add_space(5.0);
                                }
                                ui.add_space(10.0);
                                ui.horizontal(|ui| {
                                    ui.vertical(|ui| {
                                        form_label(ui, t, "Adresse du serveur");
                                        ui.add(TextEdit::singleline(&mut self.install.host).desired_width(190.0).hint_text("192.168.1.20"));
                                    });
                                    ui.add_space(12.0);
                                    ui.vertical(|ui| {
                                        form_label(ui, t, "Port");
                                        let mut p = self.install.port.to_string();
                                        if ui.add(TextEdit::singleline(&mut p).desired_width(90.0)).changed() {
                                            if let Ok(v) = p.parse::<u16>() {
                                                self.install.port = v;
                                                changed = true;
                                            }
                                        }
                                    });
                                    ui.add_space(12.0);
                                    ui.vertical(|ui| {
                                        form_label(ui, t, "Serveur au lancement");
                                        if ui.checkbox(&mut self.install.server_autostart, RichText::new("Démarrer").font(regular(10.0)).color(t.muted)).changed() {
                                            changed = true;
                                        }
                                    });
                                });
                                ui.add_space(8.0);
                                form_label(ui, t, "Dossier des données");
                                ui.add(TextEdit::singleline(&mut self.install.data_dir).desired_width(f32::INFINITY));
                                ui.add_space(8.0);
                                let st = self.server_status();
                                let running = st.running;
                                Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 140)).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(11)).stroke(Stroke::new(1.0, if running { t.accent.color } else { t.line })).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.horizontal(|ui| {
                                        dot(ui, if running { Color32::from_rgb(116, 196, 164) } else { t.faint }, 8.0);
                                        ui.label(RichText::new(if running { format!("Serveur actif · {}:{}", st.bind, st.port) } else { "Serveur arrêté".into() }).font(semibold(10.5)).color(t.ink));
                                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                            if running {
                                                if small_text(ui, t, "Arrêter").clicked() {
                                                    self.stop_server();
                                                }
                                                if small_text(ui, t, "Redémarrer").clicked() {
                                                    self.restart_server();
                                                }
                                            } else if small_text(ui, t, "Démarrer").clicked() {
                                                self.maybe_start_server();
                                            }
                                        });
                                    });
                                    ui.label(RichText::new(format!("{} · {} requête(s) reçue(s)", st.message, st.connections)).font(regular(9.0)).color(t.muted));
                                    if !self.server_notice.is_empty() && self.server_notice != st.message {
                                        ui.label(RichText::new(&self.server_notice).font(regular(8.8)).color(t.faint));
                                    }
                                });
                                ui.add_space(8.0);
                                ui.label(RichText::new("Synchronisation avec le poste serveur").font(semibold(10.0)).color(t.ink));
                                ui.horizontal(|ui| {
                                    if ghost_button(ui, t, "Tester", Some(Icon::Link)).clicked() {
                                        self.start_sync(SyncKind::Test);
                                    }
                                    if ghost_button(ui, t, "Récupérer", Some(Icon::Download)).clicked() {
                                        self.start_sync(SyncKind::Pull);
                                    }
                                    if ghost_button(ui, t, "Envoyer", Some(Icon::Upload)).clicked() {
                                        self.start_sync(SyncKind::Push);
                                    }
                                    if self.sync_busy {
                                        ui.label(RichText::new("Communication en cours…").font(regular(9.0)).color(t.accent.ink));
                                    }
                                });
                                ui.add_space(6.0);
                                if !self.server_notice.is_empty() {
                                    ui.label(RichText::new(&self.server_notice).font(regular(9.0)).color(t.muted));
                                }
                                ui.add_space(8.0);
                                Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130)).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(11)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.label(RichText::new("Ce que fait chaque poste").font(semibold(10.5)).color(t.ink));
                                    ui.add_space(3.0);
                                    ui.label(RichText::new("• Poste local : le client et le serveur vivent sur cet ordinateur. Aucun réglage réseau.").font(regular(9.5)).color(t.muted));
                                    ui.label(RichText::new("• Poste serveur : le projet ouvert est servi sur le réseau local (port 8749 par défaut). Laissez l'application ouverte ou lancez-la avec --headless.").font(regular(9.5)).color(t.muted));
                                    ui.label(RichText::new("• Poste client : indiquez l'adresse du serveur, testez la connexion, puis récupérez ou envoyez le projet ouvert. Les autres projets restent sur ce poste.").font(regular(9.5)).color(t.muted));
                                    ui.add_space(5.0);
                                    if small_text(ui, t, "Comment installer sur un autre poste ?").clicked() {
                                        self.modal = ModalKind::SyncHelp;
                                    }
                                });
                            }
                            SettingsTab::Data => {
                                section_title(ui, t, "Vos données", "Tout reste sur cet ordinateur. Aucun compte n'est nécessaire.");
                                Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130)).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(12)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    ui.label(RichText::new(format!("{} projets enregistrés · projet ouvert : {} tâches, {} documents, {} présentations", self.projects.len(), self.ws.tasks.len(), self.ws.pages.len(), self.ws.decks.len())).font(semibold(11.0)).color(t.ink));
                                    ui.label(RichText::new(format!("{} articles de veille · {} liens Gestion Plus dans le projet ouvert", self.ws.feeds.iter().map(|f| f.items.len()).sum::<usize>(), self.ws.gp_link_count())).font(regular(9.5)).color(t.muted));
                                    ui.label(RichText::new(format!("Dossier : {}", self.install.data_dir)).font(regular(9.0)).color(t.faint));
                                    ui.label(RichText::new("Sauvegarde automatique de tous les projets après chaque modification.").font(regular(9.5)).color(t.muted));
                                });
                                ui.add_space(10.0);
                                ui.horizontal(|ui| {
                                    if ghost_button(ui, t, "Enregistrer maintenant", Some(Icon::Save)).clicked() {
                                        self.save_now();
                                    }
                                    if ghost_button(ui, t, "Exporter ce projet", Some(Icon::Download)).clicked() {
                                        self.export_copy();
                                    }
                                    if ghost_button(ui, t, "Exporter tous les projets", Some(Icon::Save)).clicked() {
                                        self.export_all_projects();
                                    }
                                    if ghost_button(ui, t, "Voir tous les projets", Some(Icon::Portfolio)).clicked() {
                                        close = true;
                                        self.go(View::Projects);
                                    }
                                });
                                ui.add_space(10.0);
                                form_label(ui, t, "Importer un projet");
                                ui.horizontal(|ui| {
                                    ui.add(TextEdit::singleline(&mut self.import_path).desired_width(420.0).hint_text("C:\\…\\mon-projet.projetplus.json"));
                                    if ghost_button(ui, t, "Importer", Some(Icon::Upload)).clicked() {
                                        close = true;
                                        self.modal = ModalKind::Import;
                                    }
                                });
                                ui.add_space(18.0);
                                section_title(ui, t, "Réinitialiser", "Revenir au projet exemple. Vos modifications locales seront remplacées.");
                                if ghost_button(ui, t, "Réinitialiser l'espace…", Some(Icon::Warning)).clicked() {
                                    close = true;
                                    self.modal = ModalKind::ConfirmReset;
                                }
                            }
                        }
                    });
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Les réglages sont enregistrés automatiquement.").font(regular(9.0)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Terminé", Some(Icon::Check)).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if changed {
            self.mark_changed();
        }
        if close && self.modal == ModalKind::Settings {
            self.modal = ModalKind::None;
        }
    }

    fn new_project_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut create = false;
        Modal::new(Id::new("new_project"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(470.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Nouveau projet").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Créer un espace de travail").font(semibold(20.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                form_label(ui, t, "Nom du projet");
                ui.add(TextEdit::singleline(&mut self.new_project.name).desired_width(f32::INFINITY).hint_text("Ex. Refonte du site vitrine"));
                ui.add_space(10.0);
                ui.label(RichText::new("Comment démarrer ?").font(semibold(11.0)).color(t.ink));
                ui.add_space(4.0);
                for mode in [NewProjectMode::Blank, NewProjectMode::Sample, NewProjectMode::Duplicate] {
                    let active = self.new_project.mode == mode;
                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(426.0, 52.0), Sense::click());
                    if active || resp.hovered() {
                        ui.painter().rect_filled(rect, CornerRadius::same(11), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 100) });
                    }
                    ui.painter().circle_stroke(Pos2::new(rect.left() + 20.0, rect.center().y), 7.0, Stroke::new(1.4, if active { t.accent.ink } else { t.faint }));
                    if active {
                        ui.painter().circle_filled(Pos2::new(rect.left() + 20.0, rect.center().y), 3.2, t.accent.ink);
                    }
                    let (title, sub) = match mode {
                        NewProjectMode::Blank => ("Projet vierge", "Une page d'accueil et un espace vide, prêt à être rempli."),
                        NewProjectMode::Sample => ("Reprendre le projet exemple", "15 tâches, un budget, un planning et des documents de démonstration."),
                        NewProjectMode::Duplicate => ("Dupliquer le projet ouvert", "Une copie complète de ses tâches, documents et formules, à modifier séparément."),
                    };
                    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.center().y - 8.0), Align2::LEFT_CENTER, title, semibold(11.0), t.ink);
                    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.center().y + 9.0), Align2::LEFT_CENTER, sub, regular(9.2), t.muted);
                    if resp.clicked() {
                        self.new_project.mode = mode;
                    }
                    ui.add_space(5.0);
                }
                ui.add_space(6.0);
                ui.label(RichText::new("Le nouveau projet s'ajoute à vos projets. Celui qui est ouvert reste intact et accessible depuis le portefeuille.").font(regular(9.2)).color(t.faint));
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Ajouter le projet", Some(Icon::Plus)).clicked() {
                            create = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if create {
            let title = if self.new_project.name.trim().is_empty() { "Nouveau projet".to_string() } else { self.new_project.name.trim().to_string() };
            let mode = self.new_project.mode;
            self.modal = ModalKind::None;
            self.create_project(&title, mode);
        }
    }

    fn project_edit_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some((idx, initial)) = self.project_edit.clone() else {
            self.modal = ModalKind::None;
            return;
        };
        if idx >= self.projects.len() {
            self.project_edit = None;
            self.modal = ModalKind::None;
            return;
        }
        let mut draft = initial;
        let mut close = false;
        let mut save = false;
        let mut open_after = false;
        Modal::new(Id::new("project_edit"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(500.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new(format!("Projet {} / {}", idx + 1, self.projects.len())).font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Modifier le projet").font(semibold(20.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                form_label(ui, t, "Nom du projet");
                ui.add(TextEdit::singleline(&mut draft.name).desired_width(f32::INFINITY).hint_text("Ex. Refonte du site vitrine"));
                ui.add_space(8.0);
                form_label(ui, t, "Description");
                ui.add(TextEdit::multiline(&mut draft.description).desired_rows(2).desired_width(f32::INFINITY));
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        form_label(ui, t, "Client Gestion Plus");
                        let clients = self.gestion.clients.clone();
                        let selected = clients.iter().find(|c| c.id == draft.client_id).map(|c| c.name.clone()).unwrap_or_else(|| {
                            if draft.client_name.trim().is_empty() { "Aucun client lié".into() } else { format!("{} (non lié)", draft.client_name) }
                        });
                        egui::ComboBox::from_id_salt("project_edit_client")
                            .width(260.0)
                            .selected_text(truncate(&selected, 30))
                            .show_ui(ui, |ui| {
                                if ui.selectable_label(draft.client_id.is_empty(), "Aucun client lié").clicked() {
                                    draft.client_id.clear();
                                    draft.client_name.clear();
                                }
                                for client in &clients {
                                    if ui.selectable_label(draft.client_id == client.id, &client.name).clicked() {
                                        draft.client_id = client.id.clone();
                                        draft.client_name = client.name.clone();
                                    }
                                }
                            });
                    });
                    ui.add_space(10.0);
                    ui.vertical(|ui| {
                        form_label(ui, t, "Référence");
                        ui.add(TextEdit::singleline(&mut draft.reference).desired_width(160.0).hint_text("PRJ-2026-014"));
                    });
                });
                ui.label(RichText::new("Le client vient de la base commune Gestion Plus. Ajoutez-en un depuis Gestion Plus → Clients.").font(regular(8.8)).color(t.faint));
                ui.add_space(10.0);
                form_label(ui, t, "Couleur du projet");
                ui.label(RichText::new("Elle sert à distinguer les projets dans la liste et le portefeuille.").font(regular(9.0)).color(t.faint));
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    for accent in PROJECT_ACCENTS {
                        let color = parse_hex(accent);
                        let (rect, resp) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::click());
                        ui.painter().circle_filled(rect.center(), 12.0, color);
                        if draft.accent == accent {
                            ui.painter().circle_stroke(rect.center(), 14.0, Stroke::new(1.8, t.ink));
                            ui.painter().circle_filled(rect.center(), 4.0, Color32::from_rgb(255, 255, 255));
                        } else if resp.hovered() {
                            ui.painter().circle_stroke(rect.center(), 14.0, Stroke::new(1.2, t.faint));
                        }
                        if resp.clicked() {
                            draft.accent = accent.to_string();
                        }
                    }
                });
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    if idx != self.active_project && ghost_button(ui, t, "Ouvrir ce projet", Some(Icon::ArrowRight)).clicked() {
                        open_after = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Enregistrer", Some(Icon::Save)).clicked() {
                            save = true;
                        }
                    });
                });
            });
        if close {
            self.project_edit = None;
            self.modal = ModalKind::None;
        }
        if save {
            self.project_edit = Some((idx, draft));
            self.save_project_edit();
        } else if open_after {
            self.project_edit = None;
            self.modal = ModalKind::None;
            self.switch_project(idx);
            self.go(View::Dashboard);
        }
    }

    fn delete_project_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(idx) = self.delete_project else {
            self.modal = ModalKind::None;
            return;
        };
        let Some(project) = self.projects.get(idx) else {
            self.delete_project = None;
            self.modal = ModalKind::None;
            return;
        };
        let name = project.project_name.clone();
        let tasks = project.tasks.len();
        let docs = project.pages.len();
        let budget = project.total_budget();
        let last_one = self.projects.len() <= 1;
        let mut close = false;
        let mut confirm = false;
        Modal::new(Id::new("delete_project"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(460.0);
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(38.0), Sense::hover());
                    ui.painter().circle_filled(r.center(), 19.0, Color32::from_rgb(253, 235, 235));
                    paint_icon(ui.painter(), r.center(), 10.0, Icon::Trash, Color32::from_rgb(184, 95, 100));
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Supprimer le projet").font(semibold(19.0)).color(t.ink));
                        ui.label(RichText::new("Cette action ne peut pas être annulée.").font(regular(9.8)).color(t.muted));
                    });
                });
                ui.add_space(12.0);
                let card = Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
                    .corner_radius(CornerRadius::same(12))
                    .stroke(Stroke::new(1.0, t.line))
                    .inner_margin(Margin::same(12));
                card.show(ui, |ui| {
                    ui.set_width(420.0);
                    ui.label(RichText::new(&name).font(semibold(13.5)).color(t.ink));
                    ui.label(
                        RichText::new(format!("{tasks} tâches · {docs} documents · budget {}", format_money(budget)))
                            .font(regular(9.5))
                            .color(t.muted),
                    );
                });
                ui.add_space(10.0);
                if last_one {
                    ui.label(RichText::new("Il doit rester au moins un projet. Créez-en un autre avant de supprimer celui-ci.").font(regular(10.0)).color(Color32::from_rgb(184, 108, 112)));
                } else {
                    ui.label(RichText::new("Toutes ses tâches, documents, présentations, clients et devis, ainsi que son budget, seront supprimés. Les autres projets ne sont pas modifiés.").font(regular(9.5)).color(t.faint));
                }
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let label = if last_one { "Conserver le projet" } else { "Supprimer définitivement" };
                        if primary_button(ui, t, label, Some(Icon::Trash)).clicked() && !last_one {
                            confirm = true;
                        }
                    });
                });
            });
        if close {
            self.delete_project = None;
            self.modal = ModalKind::None;
        }
        if confirm {
            self.remove_project(idx);
        }
    }

    fn formula_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut add = false;
        Modal::new(Id::new("formula_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(500.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Base de données").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Nouvelle formule").font(semibold(20.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(8.0);
                form_label(ui, t, "Nom de la colonne");
                ui.add(TextEdit::singleline(&mut self.formula_draft.name).desired_width(f32::INFINITY).hint_text("Ex. Coût restant"));
                ui.add_space(6.0);
                form_label(ui, t, "Expression");
                ui.add(TextEdit::multiline(&mut self.formula_draft.expression).desired_rows(3).desired_width(f32::INFINITY).hint_text("Budget * (1 - Avancement / 100)"));
                ui.add_space(4.0);
                ui.label(RichText::new("Partir d'un modèle :").font(regular(9.0)).color(t.faint));
                ui.horizontal_wrapped(|ui| {
                    for preset in formula_presets() {
                        if small_text(ui, t, preset.name).on_hover_text(preset.description).clicked() {
                            self.formula_draft.name = preset.name.to_string();
                            self.formula_draft.expression = preset.expression.to_string();
                            self.formula_draft.format = preset.format.to_string();
                        }
                    }
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        form_label(ui, t, "Format");
                        egui::ComboBox::from_id_salt("formula_format")
                            .selected_text(match self.formula_draft.format.as_str() { "currency" => "Monétaire", "percent" => "Pourcentage", "number" => "Nombre", _ => "Texte" })
                            .width(150.0)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut self.formula_draft.format, "currency".into(), "Monétaire");
                                ui.selectable_value(&mut self.formula_draft.format, "percent".into(), "Pourcentage");
                                ui.selectable_value(&mut self.formula_draft.format, "number".into(), "Nombre");
                                ui.selectable_value(&mut self.formula_draft.format, "text".into(), "Texte");
                            });
                    });
                });
                ui.add_space(8.0);
                ui.label(RichText::new("Champs disponibles : {Budget}, {Avancement}, {Statut}, {Priorité}, {Assigné}, {Tag}, {Début}, {Fin}, {Durée}. Fonctions : IF, ROUND, ABS, CONCAT.").font(regular(9.0)).color(t.muted));
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Ajouter la formule", Some(Icon::Plus)).clicked() {
                            add = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if add {
            if self.formula_draft.name.trim().is_empty() || self.formula_draft.expression.trim().is_empty() {
                self.toast("Donnez un nom et une expression à la formule.");
            } else {
                self.snapshot();
                self.formula_draft.id = new_id("f");
                self.formula_draft.name = self.formula_draft.name.trim().to_string();
                self.ws.formulas.push(self.formula_draft.clone());
                self.modal = ModalKind::None;
                self.toast("Formule ajoutée.");
            }
        }
    }

    fn palette_results(&self) -> Vec<(String, PaletteAction, String)> {
        let q = self.palette_query.trim().to_lowercase();
        let mut rows: Vec<(String, PaletteAction, String)> = Vec::new();
        for (label, act) in [
            ("Nouvelle tâche", PaletteAction::Action(MenuAction::NewTask)),
            ("Nouveau document", PaletteAction::Action(MenuAction::NewDoc)),
            ("Nouvelle présentation", PaletteAction::Action(MenuAction::NewDeck)),
            ("Document depuis un modèle", PaletteAction::Action(MenuAction::Templates(TemplateKind::Doc))),
            ("Présentation depuis un modèle", PaletteAction::Action(MenuAction::Templates(TemplateKind::Deck))),
            ("Veille et curation", PaletteAction::View(View::Watch)),
            ("Liens Gestion Plus", PaletteAction::Action(MenuAction::GpLinks)),
            ("Enregistrer le projet", PaletteAction::Action(MenuAction::Save)),
            ("Exporter une copie", PaletteAction::Action(MenuAction::Export)),
            ("Apparence de l'espace", PaletteAction::Action(MenuAction::Appearance)),
            ("Installation et poste", PaletteAction::Action(MenuAction::Install)),
            ("Aide et raccourcis", PaletteAction::Action(MenuAction::Help)),
        ] {
            rows.push(("Actions".into(), act, label.into()));
        }
        for v in View::ALL {
            rows.push(("Vues".into(), PaletteAction::View(v), v.label().to_string()));
        }
        for (i, p) in self.projects.iter().enumerate() {
            rows.push(("Projets".into(), PaletteAction::Project(i), format!("{} · {} % · {} tâches", p.project_name, p.progress(), p.tasks.len())));
        }
        for t in &self.ws.tasks {
            rows.push(("Tâches".into(), PaletteAction::Task(t.id.clone()), format!("{} · {}", t.title, self.ws.status_name(t.status))));
        }
        for p in &self.ws.pages {
            rows.push(("Documents".into(), PaletteAction::Page(p.id.clone()), p.title.clone()));
        }
        for d in &self.ws.decks {
            rows.push(("Présentations".into(), PaletteAction::Deck(d.id.clone()), d.title.clone()));
        }
        if !q.is_empty() {
            rows.retain(|(_, _, label)| label.to_lowercase().contains(&q));
        }
        rows
    }

    fn palette_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let rows = self.palette_results();
        if self.palette_sel >= rows.len() {
            self.palette_sel = rows.len().saturating_sub(1);
        }
        let mut close = false;
        let mut choose: Option<PaletteAction> = None;
        Modal::new(Id::new("palette_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(30, 24, 48, 110))
            .frame(Frame::new().fill(Color32::from_rgba_unmultiplied(250, 248, 255, 252)).corner_radius(CornerRadius::same(18)).inner_margin(Margin::same(12)).shadow(egui::epaint::Shadow { offset: [0, 18], blur: 48, spread: 0, color: Color32::from_rgba_unmultiplied(60, 50, 95, 55) }))
            .show(ctx, |ui| {
                ui.set_width(560.0);
                ui.horizontal(|ui| {
                    paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 12.0, ui.cursor().top() + 18.0), 12.0, Icon::Search, t.faint);
                    ui.add_space(24.0);
                    let resp = ui.add(
                        TextEdit::singleline(&mut self.palette_query)
                            .hint_text("Rechercher un projet, une tâche, une page, une action…")
                            .font(regular(14.0))
                            .margin(Vec2::new(6.0, 10.0))
                            .desired_width(470.0)
                            .frame(false),
                    );
                    resp.request_focus();
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let k = Rect::from_center_size(Pos2::new(ui.cursor().left() + 18.0, ui.cursor().top() + 18.0), Vec2::new(38.0, 20.0));
                        ui.painter().rect_filled(k, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
                        ui.painter().text(k.center(), Align2::CENTER_CENTER, "Esc", regular(8.5), t.faint);
                        ui.add_space(40.0);
                    });
                });
                divider(ui, t);
                ui.add_space(4.0);
                ScrollArea::vertical().id_salt("palette_scroll").max_height(360.0).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    let mut last_group = String::new();
                    for (i, (group, action, label)) in rows.iter().enumerate() {
                        if *group != last_group {
                            ui.add_space(4.0);
                            ui.label(RichText::new(group).font(semibold(9.0)).color(t.faint));
                            last_group = group.clone();
                        }
                        let active = i == self.palette_sel;
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 32.0), Sense::click());
                        if active || resp.hovered() {
                            ui.painter().rect_filled(rect, CornerRadius::same(8), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 110) });
                        }
                        let icon = if *group == "Tâches" {
                            Icon::Check
                        } else if *group == "Documents" {
                            Icon::Doc
                        } else if *group == "Présentations" {
                            Icon::Presentation
                        } else if *group == "Vues" {
                            Icon::Board
                        } else if *group == "Projets" {
                            Icon::Portfolio
                        } else {
                            Icon::Sparkle
                        };
                        paint_icon(ui.painter(), Pos2::new(rect.left() + 14.0, rect.center().y), 9.0, icon, if active { t.accent.ink } else { t.muted });
                        ui.painter().text(Pos2::new(rect.left() + 30.0, rect.center().y), Align2::LEFT_CENTER, label, regular(11.5), t.ink);
                        if resp.clicked() {
                            choose = Some(action.clone());
                        }
                    }
                    if rows.is_empty() {
                        ui.add_space(18.0);
                        ui.label(RichText::new("Aucun résultat. Essayez un autre mot.").font(regular(11.0)).color(t.faint));
                    }
                });
                divider(ui, t);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("↑↓ pour naviguer · Entrée pour ouvrir").font(regular(8.5)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new("Recherche globale").font(regular(8.5)).color(t.faint));
                    });
                });
            });
        // keyboard navigation while palette open
        if self.modal == ModalKind::Palette {
            let (up, down, enter, esc) = ctx.input(|i| {
                (
                    i.key_pressed(egui::Key::ArrowUp),
                    i.key_pressed(egui::Key::ArrowDown),
                    i.key_pressed(egui::Key::Enter),
                    i.key_pressed(egui::Key::Escape),
                )
            });
            if up && !rows.is_empty() {
                self.palette_sel = if self.palette_sel == 0 { rows.len() - 1 } else { self.palette_sel - 1 };
            }
            if down && !rows.is_empty() {
                self.palette_sel = (self.palette_sel + 1) % rows.len();
            }
            if enter {
                if let Some((_, a, _)) = rows.get(self.palette_sel) {
                    choose = Some(a.clone());
                }
            }
            if esc {
                close = true;
            }
        }
        if close {
            self.modal = ModalKind::None;
        }
        if let Some(a) = choose {
            self.run_palette_action(a);
        }
    }

    fn about_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        Modal::new(Id::new("about_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(480.0);
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(46.0), Sense::hover());
                    gradient_rect(ui.painter(), r, Color32::from_rgb(204, 191, 249), Color32::from_rgb(170, 220, 211));
                    ui.painter().rect_stroke(r, CornerRadius::same(14), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 230)), StrokeKind::Inside);
                    ui.painter().text(r.center(), Align2::CENTER_CENTER, "P", semibold(22.0), Color32::from_rgb(58, 48, 86));
                    ui.add_space(4.0);
                    ui.vertical(|ui| {
                        ui.label(RichText::new("PGI Plus · Projet Plus").font(semibold(21.0)).color(t.ink));
                        ui.label(RichText::new("Version 1.9 · édition bureau pastel de la suite PGI Plus").font(regular(10.0)).color(t.faint));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(12.0);
                ui.label(RichText::new("Projet Plus est le module de gestion de projet de PGI Plus. La suite réunit Compta Plus, Gestion Plus, Risk Plus, RH Plus, Learning Plus et GED&ON Plus autour d'une seule base : les clients, devis et factures alimentent la comptabilité, les risques se rattachent aux projets, les contrats aux personnes, les formations aux équipes et tous les documents à la GED. Aucun compte n'est requis.").font(regular(11.0)).color(t.muted));
                ui.add_space(10.0);
                for (title, detail) in [
                    ("Aucun compte requis", "Votre espace s'ouvre directement, comme un document."),
                    ("Enregistré sur cet ordinateur", "Les modifications sont sauvegardées automatiquement."),
                    ("Vos fichiers restent à vous", "Exportez une copie complète en un clic."),
                ] {
                    ui.horizontal(|ui| {
                        paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 9.0, ui.cursor().top() + 10.0), 8.0, Icon::Check, t.accent.ink);
                        ui.add_space(26.0);
                        ui.vertical(|ui| {
                            ui.label(RichText::new(title).font(semibold(10.5)).color(t.ink));
                            ui.label(RichText::new(detail).font(regular(9.5)).color(t.muted));
                        });
                    });
                    ui.add_space(4.0);
                }
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Installation", Some(Icon::Server)).clicked() {
                        self.settings_tab = SettingsTab::Install;
                        self.modal = ModalKind::Settings;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Fermer", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
    }

    fn help_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        Modal::new(Id::new("help_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(460.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Aide").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Raccourcis et bonnes pratiques").font(semibold(20.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                for (label, key) in [
                    ("Rechercher dans le projet", "Ctrl K"),
                    ("Projet suivant / précédent", "Ctrl Pg↓ / Pg↑"),
                    ("Enregistrer maintenant", "Ctrl S"),
                    ("Annuler la dernière action", "Ctrl Z"),
                    ("Rétablir", "Ctrl Y"),
                    ("Nouvelle tâche", "N"),
                    ("Exporter une copie", "Ctrl P"),
                    ("Lancer un diaporama", "F5"),
                    ("Fermer une fenêtre", "Échap"),
                ] {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(label).font(regular(11.0)).color(t.ink));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            let font = regular(9.0);
                            let galley = ui.painter().layout_no_wrap(key.to_string(), font, t.muted);
                            let (r, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 16.0, 21.0), Sense::hover());
                            ui.painter().rect_filled(r, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 160));
                            ui.painter().galley(r.center() - galley.size() * 0.5, galley, t.muted);
                        });
                    });
                    ui.add_space(2.0);
                }
                ui.add_space(8.0);
                let tip = Frame::new().fill(t.accent.soft).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(10));
                tip.show(ui, |ui| {
                    ui.set_width(420.0);
                    ui.label(RichText::new("Chaque projet garde ses propres tâches, documents et budget. Passez de l'un à l'autre par le portefeuille ou la liste de gauche. Glissez les cartes du Kanban et les barres du Gantt : tout est enregistré automatiquement sur cet ordinateur.").font(regular(10.0)).color(t.accent.ink));
                });
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Enregistrer maintenant", Some(Icon::Save)).clicked() {
                        self.save_now();
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Fermer", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
    }

    fn import_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut import = false;
        Modal::new(Id::new("import_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(520.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Fichier").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Importer un projet").font(semibold(20.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                ui.label(RichText::new("Indiquez le chemin complet d'une sauvegarde Projet Plus (.json ou .ppplus), d'un portefeuille complet (tous-les-projets.ppplus), d'un fichier texte ou d'une présentation. Ce qui est importé s'ajoute aux autres projets : le projet ouvert reste intact.").font(regular(10.5)).color(t.muted));
                ui.add_space(8.0);
                form_label(ui, t, "Chemin du fichier");
                ui.add(TextEdit::singleline(&mut self.import_path).desired_width(f32::INFINITY).hint_text("Projet.json ou tous-les-projets.ppplus"));
                ui.add_space(8.0);
                ui.label(RichText::new("Pour un PDF, PDFCraft lit le texte page par page (onglet PDFCraft). Les autres formats texte sont repris tels quels ; les fichiers binaires ne sont pas convertis.").font(regular(9.0)).color(t.faint));
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Importer", Some(Icon::Upload)).clicked() {
                            import = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if import {
            let path = self.import_path.trim().to_string();
            if path.is_empty() {
                self.toast("Indiquez le chemin du fichier à importer.");
            } else {
                self.import_local_file(&path);
            }
        }
    }

    fn import_local_file(&mut self, path: &str) {
        #[cfg(not(target_arch = "wasm32"))]
        {
            if path.to_lowercase().ends_with(".pdf") {
                self.pdf_import_path(std::path::Path::new(path));
                return;
            }
            match desktop_files::read_backup(std::path::Path::new(path)) {
                Ok(text) => self.import_text(path, &text),
                Err(error) => self.toast(format!("Fichier illisible : {error}")),
            }
        }
        #[cfg(target_arch = "wasm32")]
        let _ = path;
    }

    fn import_text(&mut self, path: &str, text: &str) {
        if text.starts_with("PPLUSM1") || text.starts_with("PPLUSM2") {
            if let Some((portfolio, _, db)) = deserialize_projects(text) {
                let count = portfolio.len();
                let added = self.import_portfolio(portfolio);
                self.absorb_gestion(db);
                self.modal = ModalKind::None;
                self.toast(format!("{added} projet(s) importé(s) sur {count} depuis le portefeuille."));
            } else {
                self.toast("Le fichier de portefeuille est illisible.");
            }
        } else if PathBuf::from(path).extension().is_some_and(|ext| ext.eq_ignore_ascii_case("json"))
            || text.trim_start().starts_with('{')
        {
            match backup_json::import_json(text) {
                Ok(imported) => {
                    let mut project = imported.project;
                    project.project_name = self.unique_project_name(&project.project_name);
                    project.accent = project_accent(self.projects.len());
                    let name = project.project_name.clone();
                    self.people.extend(imported.people);
                    self.gestion.clients.extend(imported.gestion.clients);
                    self.gestion.products.extend(imported.gestion.products);
                    self.gestion.quotes.extend(imported.gestion.quotes);
                    self.activate_new_project(project);
                    self.toast(format!("Sauvegarde JSON « {name} » rouverte."));
                }
                Err(error) => self.toast(error),
            }
        } else if let Some(ws) = deserialize_workspace(text) {
            let mut imported = ws;
            imported.accent = project_accent(self.projects.len());
            imported.project_name = self.unique_project_name(&imported.project_name);
            let name = imported.project_name.clone();
            self.modal = ModalKind::None;
            self.activate_new_project(imported);
            self.toast(format!("Projet « {name} » importé et ajouté à vos projets."));
        } else {
            self.snapshot();
            let title = PathBuf::from(&path)
                .file_stem()
                .map(|s| s.to_string_lossy().to_string())
                .unwrap_or_else(|| "Document importé".into());
            let page = Page {
                id: new_id("p"),
                title: title.clone(),
                emoji: "📄".into(),
                updated_at: now_ms(),
                body: format!("# {title}\n{}", text.chars().take(20000).collect::<String>()),
            };
            self.ws.selected_page_id = page.id.clone();
            self.ws.pages.insert(0, page);
            self.go(View::Docs);
            self.modal = ModalKind::None;
            self.mark_changed();
            self.toast("Fichier importé comme document.");
        }
    }

    fn reset_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut confirm = false;
        Modal::new(Id::new("reset_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(430.0);
                ui.label(RichText::new("Réinitialiser l'espace").font(semibold(19.0)).color(t.ink));
                ui.add_space(6.0);
                ui.label(RichText::new("Le projet ouvert reviendra au projet exemple « Lancement Projet Plus ». Ses tâches, pages et formules locales seront remplacées ; les autres projets ne sont pas modifiés. Cette action ne peut pas être annulée.").font(regular(11.0)).color(t.muted));
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Réinitialiser", Some(Icon::Warning)).clicked() {
                            confirm = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if confirm {
            self.ws = seed_workspace();
            self.undo.clear();
            self.redo.clear();
            self.view = View::Dashboard;
            self.modal = ModalKind::None;
            self.mark_changed();
            self.save_now();
            self.toast("L'espace de travail a été réinitialisé.");
        }
    }

    fn templates_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut chosen: Option<usize> = None;
        let mut blank = false;
        let kind = self.templates_kind;
        Modal::new(Id::new("templates_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(780.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new(if kind == TemplateKind::Doc { "Wordcraft · modèles" } else { "Deckcraft · modèles" }).font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new(if kind == TemplateKind::Doc { "Partir d'un document solide" } else { "Partir d'une présentation solide" }).font(semibold(21.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 17.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    for (label, k) in [("Documents", TemplateKind::Doc), ("Présentations", TemplateKind::Deck)] {
                        if pill(ui, t, label, kind == k, true).clicked() {
                            self.templates_kind = k;
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, if kind == TemplateKind::Doc { "Page vierge" } else { "Présentation vierge" }, Some(Icon::Plus)).clicked() {
                            blank = true;
                        }
                    });
                });
                ui.add_space(6.0);
                ui.label(RichText::new(if kind == TemplateKind::Doc { "Chaque modèle crée un vrai document modifiable, avec sa structure et ses checklists." } else { "Chaque modèle crée une vraie présentation, avec ses diapositives et ses notes." }).font(regular(9.5)).color(t.faint));
                ui.add_space(8.0);
                ScrollArea::vertical().id_salt("templates_scroll").max_height(470.0).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    if kind == TemplateKind::Doc {
                        let templates = doc_templates();
                        for pair in templates.chunks(2) {
                            ui.horizontal_top(|ui| {
                                for (offset, tpl) in pair.iter().enumerate() {
                                    let idx = (pair.as_ptr() as usize - templates.as_ptr() as usize) / std::mem::size_of::<DocTemplate>() + offset;
                                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(356.0, 88.0), Sense::click());
                                    let hovered = resp.hovered();
                                    ui.painter().rect_filled(rect, CornerRadius::same(12), if hovered { Color32::from_rgb(255, 254, 255) } else { Color32::from_rgba_unmultiplied(255, 253, 255, 210) });
                                    ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, if hovered { t.accent.color } else { t.line }), StrokeKind::Inside);
                                    ui.painter().text(Pos2::new(rect.left() + 22.0, rect.top() + 30.0), Align2::LEFT_CENTER, tpl.emoji, regular(22.0), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 54.0, rect.top() + 26.0), Align2::LEFT_CENTER, tpl.name, semibold(12.5), t.ink);
                                    ui.painter().text(Pos2::new(rect.left() + 54.0, rect.top() + 47.0), Align2::LEFT_CENTER, truncate(tpl.description, 56), regular(9.3), t.muted);
                                    ui.painter().text(Pos2::new(rect.left() + 54.0, rect.top() + 66.0), Align2::LEFT_CENTER, "Créer ce document  →", regular(8.8), t.accent.ink);
                                    if resp.clicked() {
                                        chosen = Some(idx);
                                    }
                                    ui.add_space(8.0);
                                }
                            });
                            ui.add_space(7.0);
                        }
                    } else {
                        let templates = deck_templates();
                        for (idx, tpl) in templates.iter().enumerate() {
                            let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 74.0), Sense::click());
                            let hovered = resp.hovered();
                            ui.painter().rect_filled(rect, CornerRadius::same(12), if hovered { Color32::from_rgb(255, 254, 255) } else { Color32::from_rgba_unmultiplied(255, 253, 255, 210) });
                            ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, if hovered { t.accent.color } else { t.line }), StrokeKind::Inside);
                            ui.painter().text(Pos2::new(rect.left() + 22.0, rect.center().y), Align2::LEFT_CENTER, "▣", regular(20.0), t.ink);
                            ui.painter().text(Pos2::new(rect.left() + 54.0, rect.center().y - 12.0), Align2::LEFT_CENTER, tpl.name, semibold(12.0), t.ink);
                            ui.painter().text(Pos2::new(rect.left() + 54.0, rect.center().y + 5.0), Align2::LEFT_CENTER, tpl.description, regular(9.3), t.muted);
                            ui.painter().text(Pos2::new(rect.right() - 16.0, rect.center().y), Align2::RIGHT_CENTER, format!("{} diapositives  →", tpl.slides.len()), regular(9.0), t.accent.ink);
                            if resp.clicked() {
                                chosen = Some(idx);
                            }
                            ui.add_space(6.0);
                        }
                    }
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Les modèles n'écrasent jamais un document existant.").font(regular(9.0)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, "Annuler", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if blank {
            if kind == TemplateKind::Doc {
                self.new_page();
                self.modal = ModalKind::None;
            } else {
                self.new_deck();
                self.modal = ModalKind::None;
            }
        }
        if let Some(idx) = chosen {
            if kind == TemplateKind::Doc {
                self.new_page_from_template(idx);
            } else {
                self.new_deck_from_template(idx);
            }
        }
    }

    fn gp_links_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut open_after: Option<String> = None;
        Modal::new(Id::new("gp_links"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(760.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Passerelle").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Liens avec Gestion Plus").font(semibold(21.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 17.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(6.0);
                ui.label(RichText::new("Une étape du Kanban ou du Gantt peut pointer vers un client, un produit ou un devis de Gestion Plus. Le lien est conservé dans le projet et dans les exports.").font(regular(10.5)).color(t.muted));
                ui.add_space(8.0);
                let linked: Vec<Task> = self.ws.tasks.iter().filter(|x| !x.gp.is_empty()).cloned().collect();
                if linked.is_empty() {
                    ui.add_space(18.0);
                    ui.label(RichText::new("Aucun lien pour le moment. Ouvrez une tâche, onglet « Gestion Plus », puis choisissez un client, un produit ou un devis.").font(regular(10.5)).color(t.faint));
                }
                ScrollArea::vertical().id_salt("gp_links_scroll").max_height(430.0).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    for task in linked {
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 54.0), Sense::click());
                        if resp.hovered() {
                            ui.painter().rect_filled(rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 170));
                        }
                        ui.painter().circle_filled(Pos2::new(rect.left() + 15.0, rect.center().y), 4.0, t.status[task.status.order()]);
                        ui.painter().text(Pos2::new(rect.left() + 28.0, rect.center().y - 9.0), Align2::LEFT_CENTER, truncate(&task.title, 48), semibold(10.5), t.ink);
                        ui.painter().text(Pos2::new(rect.left() + 28.0, rect.center().y + 8.0), Align2::LEFT_CENTER, truncate(&task.gp.summary(), 88), regular(8.8), t.muted);
                        if !task.gp.url.trim().is_empty() {
                            let open = Rect::from_min_size(Pos2::new(rect.right() - 116.0, rect.center().y - 12.0), Vec2::new(106.0, 24.0));
                            let oresp = ui.interact(open, Id::new(("gp_open", &task.id)), Sense::click());
                            ui.painter().rect_filled(open, CornerRadius::same(8), t.accent.soft);
                            ui.painter().text(open.center(), Align2::CENTER_CENTER, "Ouvrir la fiche", regular(8.8), t.accent.ink);
                            if oresp.clicked() {
                                ui.ctx().open_url(egui::OpenUrl { url: task.gp.url.clone(), new_tab: true });
                            }
                        }
                        if resp.clicked() {
                            open_after = Some(task.id.clone());
                        }
                    }
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Suggestions Gestion Plus :").font(semibold(9.0)).color(t.faint));
                    for c in GP_CLIENTS.iter().take(3) {
                        chip(ui, c, t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 180));
                    }
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Le lien vers Gestion Plus est une référence : aucune donnée n'est modifiée de l'autre côté.").font(regular(8.8)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Fermer", None).clicked() {
                            close = true;
                        }
                        if !self.ws.gp_url.trim().is_empty() && ghost_button(ui, t, "Ouvrir Gestion Plus", Some(Icon::Link)).clicked() {
                            ui.ctx().open_url(egui::OpenUrl { url: self.ws.gp_url.clone(), new_tab: true });
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
        if let Some(id) = open_after {
            self.modal = ModalKind::None;
            self.open_task(&id);
        }
    }

    fn sync_help_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        Modal::new(Id::new("sync_help"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(App::modal_frame(t))
            .show(ctx, |ui| {
                ui.set_width(620.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Installation").font(regular(10.5)).color(t.faint));
                        ui.label(RichText::new("Local, serveur ou client").font(semibold(21.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 17.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(8.0);
                for (title, text) in [
                    ("Poste local", "Le client et le serveur vivent sur cet ordinateur. C'est le mode par défaut : aucune configuration réseau."),
                    ("Poste serveur", "Cet ordinateur héberge la base et la partage sur le réseau local. Laissez Projet Plus ouvert, ou lancez l'exécutable avec --headless --port 8749."),
                    ("Poste client", "Indiquez l'adresse du poste serveur, puis « Tester », « Récupérer » pour ouvrir le projet partagé et « Envoyer » après vos modifications. Le portefeuille local garde ses autres projets."),
                ] {
                    ui.label(RichText::new(title).font(semibold(11.5)).color(t.ink));
                    ui.label(RichText::new(text).font(regular(10.0)).color(t.muted));
                    ui.add_space(6.0);
                }
                ui.add_space(6.0);
                let server = self.server_status();
                let state = if server.running { format!("Serveur actif sur {}:{}", server.bind, server.port) } else { "Serveur arrêté sur cet ordinateur.".to_string() };
                Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 140)).corner_radius(CornerRadius::same(10)).inner_margin(Margin::same(10)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(RichText::new(state).font(semibold(10.0)).color(t.ink));
                    ui.label(RichText::new("Le serveur ne fait que partager le fichier de travail : chaque poste garde sa propre copie, que vous synchronisez quand vous le souhaitez.").font(regular(9.2)).color(t.faint));
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Les sauvegardes restent dans le dossier de données choisi.").font(regular(8.8)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Fermer", None).clicked() {
                            close = true;
                        }
                    });
                });
            });
        if close {
            self.modal = ModalKind::None;
        }
    }

    fn toast_ui(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(toast) = &self.toast else { return };
        if toast.at.elapsed() > Duration::from_millis(3200) {
            self.toast = None;
            return;
        }
        let text = toast.message.clone();
        egui::Area::new(Id::new("toast"))
            .order(egui::Order::Foreground)
            .anchor(Align2::CENTER_BOTTOM, Vec2::new(0.0, -26.0))
            .show(ctx, |ui| {
                Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(252, 250, 255, 248))
                    .corner_radius(CornerRadius::same(12))
                    .inner_margin(Margin::same(10))
                    .stroke(Stroke::new(1.0, t.line))
                    .shadow(egui::epaint::Shadow { offset: [0, 8], blur: 26, spread: 0, color: Color32::from_rgba_unmultiplied(70, 58, 100, 35) })
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + 8.0, ui.cursor().top() + 8.0), 8.0, Icon::Check, Color32::from_rgb(90, 170, 140));
                            ui.add_space(22.0);
                            ui.label(RichText::new(text).font(regular(10.5)).color(t.ink));
                        });
                    });
            });
        ctx.request_repaint_after(Duration::from_millis(300));
    }

    fn keyboard(&mut self, ctx: &egui::Context) {
        let typing = ctx.wants_keyboard_input();
        let (cmd, key_k, key_s, key_z, key_y, key_p, key_n, key_f5, key_esc, key_question, shift, next_project, prev_project) = ctx.input(|i| {
            (
                i.modifiers.command,
                i.key_pressed(egui::Key::K),
                i.key_pressed(egui::Key::S),
                i.key_pressed(egui::Key::Z),
                i.key_pressed(egui::Key::Y),
                i.key_pressed(egui::Key::P),
                i.key_pressed(egui::Key::N),
                i.key_pressed(egui::Key::F5),
                i.key_pressed(egui::Key::Escape),
                i.key_pressed(egui::Key::Questionmark),
                i.modifiers.shift,
                i.modifiers.command && i.key_pressed(egui::Key::PageDown),
                i.modifiers.command && i.key_pressed(egui::Key::PageUp),
            )
        });
        if (next_project || prev_project) && self.projects.len() > 1 && !typing {
            let n = self.projects.len();
            let idx = if next_project { (self.active_project + 1) % n } else { (self.active_project + n - 1) % n };
            self.switch_project(idx);
            self.go(View::Dashboard);
            return;
        }
        if cmd && key_k {
            self.palette_query.clear();
            self.palette_sel = 0;
            self.modal = ModalKind::Palette;
            return;
        }
        if cmd && key_s {
            self.save_now();
            return;
        }
        if cmd && key_p {
            self.export_copy();
            return;
        }
        if cmd && key_n {
            self.apply_action(MenuAction::NewProject);
            return;
        }
        if ctx.input(|i| i.key_pressed(egui::Key::F11)) {
            self.fullscreen_request = Some(!self.is_fullscreen);
            return;
        }
        if cmd && key_z {
            if shift { self.redo(); } else { self.undo(); }
            return;
        }
        if cmd && key_y {
            self.redo();
            return;
        }
        if key_esc {
            if self.doc_preview.is_some() {
                self.doc_preview = None;
                return;
            }
            if self.deck.presenting {
                self.deck.presenting = false;
                self.deck.black = false;
                return;
            }
            if self.modal != ModalKind::None {
                if self.modal == ModalKind::Task {
                    self.task_draft = None;
                }
                self.modal = ModalKind::None;
                return;
            }
            self.menu_open = None;
            self.settings_menu_open = false;
            return;
        }
        if key_f5 && self.view == View::Presentation {
            self.deck.presenting = true;
            self.deck.slide = 0;
            return;
        }
        if self.deck.presenting {
            let (right, left, space, b) = ctx.input(|i| {
                (
                    i.key_pressed(egui::Key::ArrowRight) || i.key_pressed(egui::Key::PageDown),
                    i.key_pressed(egui::Key::ArrowLeft) || i.key_pressed(egui::Key::PageUp),
                    i.key_pressed(egui::Key::Space),
                    i.key_pressed(egui::Key::B),
                )
            });
            if b {
                self.deck.black = !self.deck.black;
            }
            if let Some(d) = self.ws.decks.iter().find(|d| d.id == self.ws.selected_deck_id) {
                let n = d.slides.len();
                if (right || space) && n > 0 {
                    self.deck.slide = (self.deck.slide + 1).min(n.saturating_sub(1));
                }
                if left && n > 0 {
                    self.deck.slide = self.deck.slide.saturating_sub(1);
                }
            }
            return;
        }
        if self.modal == ModalKind::Task {
            if ctx.input(|i| i.modifiers.command && i.key_pressed(egui::Key::Enter)) {
                self.save_task_draft();
            }
            return;
        }
        if !typing && !cmd {
            if key_n {
                self.new_task(Status::Todo);
            }
            if key_question {
                self.modal = ModalKind::Help;
            }
        }
    }

    fn handle_screenshot(&mut self, ctx: &egui::Context) {
        let Some(path) = self.screenshot_path.clone() else { return };
        self.frame_count += 1;
        ctx.request_repaint();
        if self.frame_count >= 120 && !self.screenshot_requested {
            ctx.send_viewport_cmd(ViewportCommand::Screenshot(egui::UserData::default()));
            self.screenshot_requested = true;
        }
        let image = ctx.input(|i| {
            i.events.iter().find_map(|e| {
                if let egui::Event::Screenshot { image, .. } = e {
                    Some(image.clone())
                } else {
                    None
                }
            })
        });
        if let Some(img) = image {
            if self.done_screenshot {
                return;
            }
            let (w, h) = (img.width() as u32, img.height() as u32);
            let mut data = Vec::with_capacity((w * h * 4) as usize);
            for p in &img.pixels {
                data.extend_from_slice(&[p.r(), p.g(), p.b(), p.a()]);
            }
            if let Some(parent) = path.parent() {
                let _ = std::fs::create_dir_all(parent);
            }
            match image::save_buffer(&path, &data, w, h, image::ColorType::Rgba8) {
                Ok(()) => {
                    self.done_screenshot = true;
                    ctx.send_viewport_cmd(ViewportCommand::Close);
                }
                Err(e) => {
                    eprintln!("screenshot failed: {e}");
                    ctx.send_viewport_cmd(ViewportCommand::Close);
                    self.done_screenshot = true;
                }
            }
        }
    }
}

impl eframe::App for App {
    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.keyboard(ctx);
        if self.screenshot_path.is_none() {
            #[cfg(target_arch = "wasm32")]
        browser::dispatch(self, ctx);
        self.poll_watch(ctx);
            self.poll_sync();
        }
        if self.server.is_some() || self.sync_busy || !self.watch_pending.is_empty() {
            ctx.request_repaint_after(Duration::from_millis(250));
        }
        if let Some(v) = self.fullscreen_request.take() {
            ctx.send_viewport_cmd(ViewportCommand::Fullscreen(v));
            self.is_fullscreen = v;
        }
        if self.quit_request {
            self.quit_request = false;
            if self.dirty && self.screenshot_path.is_none() {
                self.commit_active();
                let _ = save_projects(&self.projects, self.active_project, &self.appearance, &self.install, &self.people, &self.gestion);
            }
            ctx.send_viewport_cmd(ViewportCommand::Close);
        }
        if let Some(due) = self.save_due {
            if Instant::now() >= due && self.dirty {
                self.save_now();
            }
        }
        let t = self.theme();
        egui::CentralPanel::default()
            .frame(Frame::new().fill(Color32::TRANSPARENT))
            .show(ctx, |ui| {
                let full = ui.max_rect();
                paint_background(ui.painter(), full, &t);
                let pad = 12.0;
                let title_rect = Rect::from_min_max(
                    Pos2::new(full.left() + pad, full.top() + 8.0),
                    Pos2::new(full.right() - pad, full.top() + 66.0),
                );
                let body_top = title_rect.bottom() + 8.0;
                let status_h = 26.0;
                let body_bottom = full.bottom() - pad;
                let status_rect = Rect::from_min_max(
                    Pos2::new(full.left() + pad, body_bottom - status_h),
                    Pos2::new(full.right() - pad, body_bottom),
                );
                let side_w = if self.rail_collapsed { 0.0 } else { 252.0 };
                let content_left = if self.rail_collapsed { full.left() + pad } else { full.left() + pad + side_w + 10.0 };
                let content_rect = Rect::from_min_max(
                    Pos2::new(content_left, body_top),
                    Pos2::new(full.right() - pad, body_bottom),
                );

                // titlebar
                glass_panel(ui.painter(), title_rect, &t, 18, false);
                let title_inner = title_rect.shrink2(Vec2::new(14.0, 8.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(title_inner), |ui| {
                    ui.set_clip_rect(ui.clip_rect().intersect(title_inner));
                    self.titlebar(ui, &t);
                });

                // sidebar
                if !self.rail_collapsed {
                    let side_rect = Rect::from_min_max(
                        Pos2::new(full.left() + pad, body_top),
                        Pos2::new(full.left() + pad + side_w, body_bottom),
                    );
                    glass_panel(ui.painter(), side_rect, &t, 18, false);
                    let inner = side_rect.shrink2(Vec2::new(13.0, 13.0));
                    ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
                        ui.set_clip_rect(ui.clip_rect().intersect(inner));
                        self.sidebar(ui, &t);
                    });
                }

                // content panel
                glass_panel(ui.painter(), content_rect, &t, 20, false);
                let content_inner = content_rect.shrink2(Vec2::new(18.0, 12.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(content_inner), |ui| {
                    ui.set_clip_rect(ui.clip_rect().intersect(content_inner));
                    let tabs_rect = Rect::from_min_size(content_inner.min, Vec2::new(content_inner.width(), 38.0));
                    ui.scope_builder(egui::UiBuilder::new().max_rect(tabs_rect), |ui| {
                        if self.view.is_suite() {
                            self.suite_tabstrip(ui, &t);
                        } else {
                            self.tabstrip(ui, &t);
                        }
                    });
                    let main_rect = Rect::from_min_max(
                        Pos2::new(content_inner.left(), tabs_rect.bottom() + 6.0),
                        Pos2::new(content_inner.right(), content_inner.bottom() - 24.0),
                    );
                    ui.scope_builder(egui::UiBuilder::new().max_rect(main_rect), |ui| {
                        ui.set_clip_rect(ui.clip_rect().intersect(main_rect));
                        ui.set_max_height(main_rect.height());
                        ui.set_max_width(main_rect.width());
                        self.build_content(ui, &t);
                    });
                    let status_inner = Rect::from_min_max(
                        Pos2::new(content_inner.left(), content_inner.bottom() - 20.0),
                        Pos2::new(content_inner.right(), content_inner.bottom()),
                    );
                    ui.scope_builder(egui::UiBuilder::new().max_rect(status_inner), |ui| {
                        self.statusbar(ui, &t);
                    });
                });
                let _ = status_rect;

                self.menu_popup(ctx, &t);
                self.project_switcher(ctx, &t);
                self.deck_present_overlay(ctx, &t);
                self.modals(ctx, &t);
                self.toast_ui(ctx, &t);
            });
        self.handle_screenshot(ctx);
        #[cfg(not(target_arch = "wasm32"))]
        if self.screenshot_path.is_none() {
            self.updates.render(ctx);
        }
    }

    fn on_exit(&mut self, _gl: Option<&eframe::glow::Context>) {
        if self.dirty && self.screenshot_path.is_none() {
            self.commit_active();
            let _ = save_projects(&self.projects, self.active_project, &self.appearance, &self.install, &self.people, &self.gestion);
        }
    }
}

// ------------------------------------------------------------------ menu types

#[derive(Clone)]
pub enum MenuAction {
    NewProject,
    Save,
    Export,
    ExportAll,
    Import,
    PdfImport,
    Reset,
    NewTask,
    NewDoc,
    NewDeck,
    NewFormula,
    Templates(TemplateKind),
    GpLinks,
    SyncHelp,
    View(View),
    ToggleRail,
    NextDossier,
    PrevDossier,
    Help,
    About,
    Appearance,
    Install,
    Undo,
    Redo,
    Search,
    Fullscreen,
    CheckUpdate,
    Quit,
}

pub enum MenuItem {
    Separator,
    Entry { label: String, action: MenuAction, shortcut: Option<&'static str>, danger: bool, disabled: bool, checked: bool, icon: Option<Icon> },
}

impl MenuItem {
    fn entry(label: &str, action: MenuAction, shortcut: Option<&'static str>, icon: Icon) -> MenuItem {
        MenuItem::Entry { label: label.into(), action, shortcut, danger: false, disabled: false, checked: false, icon: Some(icon) }
    }
    fn danger(mut self) -> Self {
        if let MenuItem::Entry { danger, .. } = &mut self {
            *danger = true;
        }
        self
    }
    fn disabled(mut self, value: bool) -> Self {
        if let MenuItem::Entry { disabled, .. } = &mut self {
            *disabled = value;
        }
        self
    }
    fn checked(mut self, value: bool) -> Self {
        if let MenuItem::Entry { checked, .. } = &mut self {
            *checked = value;
        }
        self
    }
}

#[derive(Clone)]
pub enum PaletteAction {
    View(View),
    Project(usize),
    Task(String),
    Page(String),
    Deck(String),
    Action(MenuAction),
}

// ------------------------------------------------------------------ small widgets

pub(crate) fn parse_hex(s: &str) -> Color32 {
    let s = s.trim_start_matches('#');
    if s.len() >= 6 {
        let r = u8::from_str_radix(&s[0..2], 16).unwrap_or(220);
        let g = u8::from_str_radix(&s[2..4], 16).unwrap_or(220);
        let b = u8::from_str_radix(&s[4..6], 16).unwrap_or(230);
        Color32::from_rgb(r, g, b)
    } else {
        Color32::from_rgb(230, 226, 240)
    }
}

pub fn truncate(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        s.to_string()
    } else {
        let mut out: String = s.chars().take(max.saturating_sub(1)).collect();
        out.push('…');
        out
    }
}

/// A pastel checkbox for one note. Unlike egui's default checkbox it matches
/// the liquid-glass fiche and is large enough to hit comfortably.
fn note_checkbox(ui: &mut Ui, t: &Theme, done: &mut bool) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(21.0), Sense::click());
    let box_rect = rect.shrink(1.5);
    let fill = if *done {
        t.accent.color
    } else if resp.hovered() {
        Color32::from_rgba_unmultiplied(255, 255, 255, 235)
    } else {
        Color32::from_rgba_unmultiplied(255, 255, 255, 180)
    };
    ui.painter().rect_filled(box_rect, CornerRadius::same(6), fill);
    ui.painter().rect_stroke(
        box_rect,
        CornerRadius::same(6),
        Stroke::new(1.3, if *done { t.accent.deep } else { t.accent.color }),
        StrokeKind::Inside,
    );
    if *done {
        paint_icon(ui.painter(), box_rect.center(), 7.0, Icon::Check, Color32::WHITE);
    }
    if resp.clicked() {
        *done = !*done;
    }
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// Notes of a fiche, one checkbox per note: checked means treated. The stored
/// note string stays backward compatible (a plain note loads untreated), and
/// every change is written straight back into the task draft, so the normal
/// Enregistrer button persists the treated state with the rest of the sheet.
fn task_notes_panel(ui: &mut Ui, t: &Theme, draft: &mut TaskDraft) {
    let mut items = draft.task.note_items();
    let mut changed = false;
    let mut removed: Option<usize> = None;
    let mut add = false;
    let total = items.len();
    let treated = items.iter().filter(|item| item.done).count();
    let all_treated = total > 0 && treated == total;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            ui.label(RichText::new("Notes à traiter").font(semibold(14.0)).color(t.ink));
            ui.label(
                RichText::new("Une note cochée est une note traitée : elle reste dans la fiche, barrée. Cliquez sur son texte pour le modifier.")
                    .font(regular(9.3))
                    .color(t.faint),
            );
        });
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            let (fg, bg) = if all_treated {
                (Color32::from_rgb(30, 122, 89), Color32::from_rgb(216, 242, 229))
            } else if total == 0 {
                (t.faint, Color32::from_rgba_unmultiplied(255, 255, 255, 140))
            } else {
                (t.accent.ink, t.accent.soft)
            };
            chip(ui, &format!("{treated}/{total} traitées"), fg, bg);
        });
    });
    if total > 0 {
        ui.add_space(5.0);
        progress(
            ui,
            t,
            treated as f32 / total as f32,
            if all_treated { Color32::from_rgb(84, 186, 145) } else { t.accent.deep },
            ui.available_width(),
            6.0,
        );
    }
    ui.add_space(8.0);

    if all_treated {
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(198, 238, 218, 120))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::symmetric(10, 8))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    paint_icon(
                        ui.painter(),
                        Pos2::new(ui.cursor().left() + 7.0, ui.cursor().top() + 8.0),
                        6.0,
                        Icon::Check,
                        Color32::from_rgb(38, 128, 92),
                    );
                    ui.add_space(18.0);
                    ui.label(
                        RichText::new("Toutes les notes de cette fiche sont traitées.")
                            .font(semibold(10.3))
                            .color(Color32::from_rgb(36, 112, 82)),
                    );
                });
            });
        ui.add_space(6.0);
    }

    if total == 0 {
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::symmetric(12, 12))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Aucune note pour cette fiche.").font(semibold(10.5)).color(t.ink));
                ui.label(
                    RichText::new("Ajoutez votre première note : elle devient une case à cocher.")
                        .font(regular(9.4))
                        .color(t.faint),
                );
            });
        ui.add_space(6.0);
    }

    for (idx, item) in items.iter_mut().enumerate() {
        let done = item.done;
        Frame::new()
            .fill(if done {
                Color32::from_rgba_unmultiplied(250, 249, 255, 135)
            } else {
                Color32::from_rgba_unmultiplied(255, 255, 255, 210)
            })
            .stroke(Stroke::new(
                1.0,
                Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 40),
            ))
            .corner_radius(CornerRadius::same(10))
            .inner_margin(Margin::symmetric(10, 6))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let mut checked = done;
                    if note_checkbox(ui, t, &mut checked).clicked() {
                        item.done = checked;
                        changed = true;
                    }
                    let trailing_w = if done { 100.0 } else { 34.0 };
                    let text_w = (ui.available_width() - trailing_w).max(100.0);
                    if draft.note_editing == Some(idx) {
                        let resp = ui
                            .allocate_ui_with_layout(
                                Vec2::new(text_w, 24.0),
                                Layout::left_to_right(Align::Center),
                                |ui| {
                                    ui.add(
                                        TextEdit::singleline(&mut item.text)
                                            .id(Id::new(("task_note_edit", idx)))
                                            .font(regular(10.6))
                                            .margin(Vec2::new(5.0, 3.0))
                                            .desired_width(f32::INFINITY),
                                    )
                                },
                            )
                            .inner;
                        if draft.note_focus {
                            resp.request_focus();
                            draft.note_focus = false;
                        }
                        let escape = ui.input(|i| i.key_pressed(egui::Key::Escape));
                        let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
                        if escape || enter || (resp.lost_focus() && !escape) {
                            draft.note_editing = None;
                        }
                        if resp.changed() {
                            changed = true;
                        }
                    } else {
                        let text = if item.text.trim().is_empty() { "Note vide" } else { item.text.as_str() };
                        let mut rich = RichText::new(text).font(regular(10.6)).color(if done { t.faint } else { t.ink });
                        if done {
                            rich = rich.strikethrough();
                        }
                        let label = ui
                            .allocate_ui_with_layout(
                                Vec2::new(text_w, 22.0),
                                Layout::left_to_right(Align::Center),
                                |ui| ui.add(egui::Label::new(rich).sense(Sense::click()).truncate()),
                            )
                            .inner;
                        if label.on_hover_text("Cliquez pour modifier cette note").clicked() {
                            draft.note_editing = Some(idx);
                            draft.note_focus = true;
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Trash, 8.0, false)
                            .on_hover_text("Supprimer cette note")
                            .clicked()
                        {
                            removed = Some(idx);
                        }
                        if done {
                            ui.label(
                                RichText::new("Traitée")
                                    .font(regular(8.2))
                                    .color(Color32::from_rgb(42, 132, 98)),
                            );
                        }
                    });
                });
            });
        ui.add_space(4.0);
    }
    if let Some(idx) = removed {
        items.remove(idx);
        changed = true;
        draft.note_editing = None;
    }
    if changed {
        draft.task.set_note_items(&items);
    }

    ui.add_space(4.0);
    let input_id = Id::new("task_note_add");
    if draft.note_add_focus {
        ui.memory_mut(|m| m.request_focus(input_id));
        draft.note_add_focus = false;
    }
    Frame::new()
        .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 160))
        .stroke(Stroke::new(
            1.0,
            Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 35),
        ))
        .corner_radius(CornerRadius::same(10))
        .inner_margin(Margin::symmetric(9, 6))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                paint_icon(
                    ui.painter(),
                    Pos2::new(ui.cursor().left() + 8.0, ui.cursor().top() + 10.0),
                    7.0,
                    Icon::Plus,
                    t.accent.ink,
                );
                ui.add_space(20.0);
                let input_w = (ui.available_width() - 84.0).max(100.0);
                let resp = ui.add_sized(
                    [input_w, 24.0],
                    TextEdit::singleline(&mut draft.note_input)
                        .id(input_id)
                        .hint_text("Écrire une note à traiter…")
                        .font(regular(10.3))
                        .margin(Vec2::new(5.0, 3.0)),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    add = true;
                }
                if small_primary(ui, t, "Ajouter").clicked() {
                    add = true;
                }
            });
        });
    if add {
        let text = draft.note_input.trim().to_string();
        if !text.is_empty() {
            items.push(NoteItem::new(text));
            draft.task.set_note_items(&items);
            draft.note_input.clear();
            draft.note_editing = None;
            draft.note_add_focus = true;
        }
    }
}

fn small_text(ui: &mut Ui, t: &Theme, label: &str) -> egui::Response {
    let font = regular(9.8);
    let galley = ui.painter().layout_no_wrap(label.to_string(), font, t.muted);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 16.0, 24.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 170));
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, t.muted);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn small_primary(ui: &mut Ui, t: &Theme, label: &str) -> egui::Response {
    let font = semibold(9.8);
    let galley = ui.painter().layout_no_wrap(label.to_string(), font, t.accent.ink);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 20.0, 26.0), Sense::click());
    ui.painter().rect_filled(rect, CornerRadius::same(8), t.accent.soft);
    ui.painter().rect_stroke(rect, CornerRadius::same(8), Stroke::new(1.0_f32, t.accent.color), StrokeKind::Inside);
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, t.accent.ink);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// One row of the dossier menu.
fn menu_line(ui: &mut Ui, t: &Theme, label: &str, icon: Icon, danger: bool) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 30.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect.shrink2(Vec2::new(3.0, 1.0)), CornerRadius::same(8), Color32::from_rgba_unmultiplied(185, 167, 245, 38));
    }
    let color = if danger { Color32::from_rgb(190, 85, 95) } else { t.ink };
    paint_icon(ui.painter(), Pos2::new(rect.left() + 17.0, rect.center().y), 8.0, icon, color);
    ui.painter().text(Pos2::new(rect.left() + 32.0, rect.center().y), Align2::LEFT_CENTER, label, regular(10.8), color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

fn icon_button_resp(ui: &mut Ui, t: &Theme, icon: Icon, size: f32, active: bool) -> (Rect, egui::Response) {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(size + 14.0), Sense::click());
    if active || resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(8), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 150) });
    }
    paint_icon(ui.painter(), rect.center(), size * 0.55, icon, if active { t.accent.ink } else { t.muted });
    (rect, resp.on_hover_cursor(egui::CursorIcon::PointingHand))
}

fn project_link(ui: &mut Ui, t: &Theme, name: &str, accent: &str, open: usize, active: bool, icon: &str) -> bool {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 32.0), Sense::click());
    if active || resp.hovered() {
        let fill = if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 90) };
        ui.painter().rect_filled(rect, CornerRadius::same(9), fill);
    }
    let accent = parse_hex(accent);
    if active {
        ui.painter().rect_filled(Rect::from_min_size(rect.left_top() + Vec2::new(1.0, 7.0), Vec2::new(3.0, 18.0)), CornerRadius::same(2), accent);
    }
    let badge = Rect::from_center_size(Pos2::new(rect.left() + 17.0, rect.center().y), Vec2::splat(20.0));
    ui.painter().rect_filled(badge, CornerRadius::same(6), Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 110));
    ui.painter().text(badge.center(), Align2::CENTER_CENTER, icon, regular(10.0), Color32::from_rgb(70, 62, 88));
    ui.painter().text(Pos2::new(rect.left() + 33.0, rect.center().y), Align2::LEFT_CENTER, truncate(name, 21), if active { semibold(10.5) } else { regular(10.5) }, t.ink);
    let text = open.to_string();
    let galley = ui.painter().layout_no_wrap(text, regular(8.8), t.faint);
    let count_badge = Rect::from_center_size(Pos2::new(rect.right() - 14.0, rect.center().y), Vec2::new(galley.size().x + 11.0, 17.0));
    ui.painter().rect_filled(count_badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 145));
    ui.painter().galley(count_badge.center() - galley.size() * 0.5, galley, t.faint);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
        .on_hover_text(format!("{name}\n{open} tâche(s) ouverte(s)"))
        .clicked()
}

fn nav_item(ui: &mut Ui, t: &Theme, icon: Icon, label: &str, count: Option<&str>, active: bool) -> bool {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 31.0), Sense::click());
    if active || resp.hovered() {
        let fill = if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 95) };
        ui.painter().rect_filled(rect, CornerRadius::same(9), fill);
    }
    if active {
        ui.painter().rect_filled(Rect::from_min_size(rect.left_top() + Vec2::new(1.0, 7.0), Vec2::new(3.0, 17.0)), CornerRadius::same(2), t.accent.deep);
    }
    paint_icon(ui.painter(), Pos2::new(rect.left() + 16.0, rect.center().y), 9.0, icon, if active { t.accent.ink } else { t.muted });
    ui.painter().text(Pos2::new(rect.left() + 32.0, rect.center().y), Align2::LEFT_CENTER, label, if active { semibold(11.5) } else { regular(11.5) }, if active { t.ink } else { t.ink });
    if let Some(c) = count {
        let text = c.to_string();
        let galley = ui.painter().layout_no_wrap(text.clone(), regular(9.5), t.faint);
        let badge = Rect::from_center_size(Pos2::new(rect.right() - 18.0, rect.center().y), Vec2::new(galley.size().x + 13.0, 18.0));
        ui.painter().rect_filled(badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
        ui.painter().galley(badge.center() - galley.size() * 0.5, galley, t.faint);
    }
    resp.clicked()
}

fn section_heading(ui: &mut Ui, t: &Theme, label: &str, plus: bool) -> bool {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 24.0), Sense::hover());
    ui.painter().text(Pos2::new(rect.left() + 6.0, rect.center().y), Align2::LEFT_CENTER, label.to_uppercase(), semibold(8.5), t.faint);
    if !plus {
        return false;
    }
    let plus_rect = Rect::from_center_size(Pos2::new(rect.right() - 13.0, rect.center().y), Vec2::splat(22.0));
    let plus_resp = ui
        .interact(plus_rect, Id::new(("sec_plus_hover", label)), Sense::click())
        .on_hover_cursor(egui::CursorIcon::PointingHand);
    if plus_resp.hovered() {
        ui.painter().rect_filled(plus_rect, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 135));
    }
    paint_icon(ui.painter(), plus_rect.center(), 7.0, Icon::Plus, if plus_resp.hovered() { t.accent.ink } else { t.faint });
    plus_resp.clicked()
}

fn section_heading_click(ui: &mut Ui, t: &Theme, label: &str, open: bool, plus: bool) -> (bool, bool) {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 24.0), Sense::click());
    paint_icon(ui.painter(), Pos2::new(rect.left() + 9.0, rect.center().y), 6.0, if open { Icon::ChevronDown } else { Icon::ChevronRight }, t.faint);
    ui.painter().text(Pos2::new(rect.left() + 19.0, rect.center().y), Align2::LEFT_CENTER, label.to_uppercase(), semibold(8.5), t.faint);
    let plus_rect = Rect::from_center_size(Pos2::new(rect.right() - 13.0, rect.center().y), Vec2::splat(22.0));
    let plus_resp = ui
        .interact(plus_rect, Id::new(("sec_plus", label)), Sense::click())
        .on_hover_cursor(egui::CursorIcon::PointingHand);
    if plus_resp.hovered() {
        ui.painter().rect_filled(plus_rect, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
    }
    if plus {
        paint_icon(ui.painter(), plus_rect.center(), 7.0, Icon::Plus, if plus_resp.hovered() { t.accent.ink } else { t.faint });
    }
    (resp.clicked(), plus_resp.clicked())
}

fn page_link(ui: &mut Ui, t: &Theme, emoji: &str, title: &str, active: bool) -> bool {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 27.0), Sense::click());
    if active || resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(8), if active { Color32::from_rgba_unmultiplied(255, 255, 255, 190) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 90) });
    }
    ui.painter().text(Pos2::new(rect.left() + 8.0, rect.center().y), Align2::LEFT_CENTER, emoji, regular(11.0), t.ink);
    ui.painter().text(Pos2::new(rect.left() + 27.0, rect.center().y), Align2::LEFT_CENTER, title, regular(10.5), if active { t.ink } else { t.muted });
    resp.clicked()
}

fn deck_link(ui: &mut Ui, t: &Theme, title: &str, n: usize, active: bool) -> bool {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 27.0), Sense::click());
    if active || resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(8), if active { Color32::from_rgba_unmultiplied(255, 255, 255, 190) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 90) });
    }
    ui.painter().text(Pos2::new(rect.left() + 8.0, rect.center().y), Align2::LEFT_CENTER, "📽️", regular(10.5), t.ink);
    ui.painter().text(Pos2::new(rect.left() + 27.0, rect.center().y), Align2::LEFT_CENTER, title, regular(10.5), if active { t.ink } else { t.muted });
    ui.painter().text(Pos2::new(rect.right() - 10.0, rect.center().y), Align2::RIGHT_CENTER, n.to_string(), regular(8.5), t.faint);
    resp.clicked()
}

fn page_add(ui: &mut Ui, t: &Theme, label: &str) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 25.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 100));
    }
    paint_icon(ui.painter(), Pos2::new(rect.left() + 11.0, rect.center().y), 6.5, Icon::Plus, t.faint);
    ui.painter().text(Pos2::new(rect.left() + 22.0, rect.center().y), Align2::LEFT_CENTER, label, regular(9.5), t.faint);
    resp.clicked()
}

fn page_add_icon(ui: &mut Ui, t: &Theme, icon: Icon, label: &str) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 25.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 100));
    }
    paint_icon(ui.painter(), Pos2::new(rect.left() + 11.0, rect.center().y), 6.5, icon, t.faint);
    ui.painter().text(Pos2::new(rect.left() + 22.0, rect.center().y), Align2::LEFT_CENTER, label, regular(9.5), t.faint);
    resp.clicked()
}

fn menu_row(ui: &mut Ui, t: &Theme, label: &str) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 26.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(185, 167, 245, 30));
    }
    ui.painter().text(Pos2::new(rect.left() + 8.0, rect.center().y), Align2::LEFT_CENTER, label, regular(10.0), t.ink);
    resp.clicked()
}

fn tab_button(ui: &mut Ui, t: &Theme, view: View, active: bool) -> bool {
    let text = view.label();
    let font = if active { semibold(11.0) } else { regular(11.0) };
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 27.0, 30.0), Sense::click());
    if active {
        ui.painter().rect_filled(rect, CornerRadius::same(10), t.accent.soft);
        ui.painter().rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.0, Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 160)), StrokeKind::Inside);
    } else if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
    }
    paint_icon(ui.painter(), Pos2::new(rect.left() + 12.0, rect.center().y), 8.0, view.icon(), if active { t.accent.ink } else { t.faint });
    ui.painter().galley(Pos2::new(rect.left() + 22.0, rect.center().y - galley.size().y * 0.5), galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

pub(crate) fn form_label(ui: &mut Ui, t: &Theme, label: &str) {
    ui.label(RichText::new(label).font(semibold(10.5)).color(t.muted));
}

fn section_title(ui: &mut Ui, t: &Theme, title: &str, sub: &str) {
    ui.label(RichText::new(title).font(semibold(14.0)).color(t.ink));
    ui.label(RichText::new(sub).font(regular(10.0)).color(t.faint));
    ui.add_space(6.0);
}

fn field(ui: &mut Ui, t: &Theme, label: &str, value: &mut String, multiline: bool) {
    form_label(ui, t, label);
    if multiline {
        ui.add(TextEdit::multiline(value).desired_rows(3).desired_width(f32::INFINITY));
    } else {
        ui.add(TextEdit::singleline(value).desired_width(f32::INFINITY));
    }
}

fn combo_status(ui: &mut Ui, t: &Theme, value: &mut Status, id: &str, names: &[String; 4]) {
    let _ = t;
    egui::ComboBox::from_id_salt(id)
        .selected_text(names[value.order()].clone())
        .width(200.0)
        .show_ui(ui, |ui| {
            for st in Status::ALL {
                ui.selectable_value(value, st, names[st.order()].clone());
            }
        });
}

fn combo_priority(ui: &mut Ui, _t: &Theme, value: &mut Priority, id: &str) {
    egui::ComboBox::from_id_salt(id)
        .selected_text(value.label())
        .width(200.0)
        .show_ui(ui, |ui| {
            for p in Priority::ALL {
                ui.selectable_value(value, p, p.label());
            }
        });
}

// ------------------------------------------------------------------ main

/// Three visibly different projects so the screenshot shows what the person
/// asked for: several projects managed side by side. Only used by
/// `--screenshot`; a normal launch opens the person's own projects.
fn screenshot_projects() -> Vec<Workspace> {
    let base = seed_workspace();
    let mut site = base.clone();
    site.id = "prj-site".into();
    site.project_name = "Refonte du site vitrine".into();
    site.accent = PROJECT_ACCENTS[1].to_string();
    site.client_id = "c1".into();
    site.client_name = "Atelier Nova".into();
    site.billing_quote_id = "q2".into();
    site.reference = "WEB-2026-07".into();
    site.project_description = "Refondre le site public et la prise de contact, avec un lancement avant les fêtes.".into();
    for (i, task) in site.tasks.iter_mut().enumerate() {
        if i % 2 == 0 {
            task.progress = (task.progress + 26).min(100);
        }
        if i % 4 == 0 {
            task.status = Status::Done;
            task.progress = 100;
        }
    }
    site.tasks.truncate(11);

    let mut plan = base.clone();
    plan.id = "prj-plan".into();
    plan.project_name = "Plan de reprise commerciale".into();
    plan.accent = PROJECT_ACCENTS[3].to_string();
    plan.client_id = "c3".into();
    plan.client_name = "Studio Lumen".into();
    plan.billing_quote_id = "q3".into();
    plan.reference = "COM-2026-03".into();
    plan.project_description = "Relancer l'activité commerciale sur le second semestre et former les équipes terrain.".into();
    plan.tasks.truncate(7);
    for (i, task) in plan.tasks.iter_mut().enumerate() {
        task.progress = (task.progress / 2 + i as i32 * 3).min(100);
        if i == 0 {
            task.status = Status::Done;
            task.progress = 100;
        }
    }
    // Demo copies must not claim the seed's paid invoice.
    for p in [&mut site, &mut plan] {
        for t in &mut p.tranches {
            t.invoice_id.clear();
            t.released = false;
        }
    }
    let mut base = base;
    base.pdfs = vec![crate::pdf_view::demo_pdf()];
    base.selected_pdf_id = "pdf-demo".into();
    vec![base, site, plan]
}

/// Original rule (`main.cjs:84-92`): a second launch brings the first
/// window back and focuses it instead of opening a second workspace.
#[cfg(target_os = "windows")]
fn claim_single_instance() -> bool {
    #[link(name = "kernel32")]
    extern "system" {
        fn CreateMutexW(attributes: *const core::ffi::c_void, initial_owner: i32, name: *const u16) -> *mut core::ffi::c_void;
        fn GetLastError() -> u32;
    }
    #[link(name = "user32")]
    extern "system" {
        fn FindWindowW(class_name: *const u16, window_name: *const u16) -> *mut core::ffi::c_void;
        fn ShowWindow(window: *mut core::ffi::c_void, command: i32) -> i32;
        fn SetForegroundWindow(window: *mut core::ffi::c_void) -> i32;
    }
    const ERROR_ALREADY_EXISTS: u32 = 183;
    const SW_RESTORE: i32 = 9;

    let mut name: Vec<u16> = "Local\\ProjetPlus.SingleInstance".encode_utf16().collect();
    name.push(0);
    let handle = unsafe { CreateMutexW(std::ptr::null(), 0, name.as_ptr()) };
    if handle.is_null() {
        return true; // cannot tell, never block the app
    }
    if unsafe { GetLastError() } != ERROR_ALREADY_EXISTS {
        return true;
    }
    let mut title: Vec<u16> = WINDOW_TITLE.encode_utf16().collect();
    title.push(0);
    let window = unsafe { FindWindowW(std::ptr::null(), title.as_ptr()) };
    if !window.is_null() {
        unsafe {
            ShowWindow(window, SW_RESTORE);
            SetForegroundWindow(window);
        }
    }
    false
}

#[cfg(not(target_os = "windows"))]
fn claim_single_instance() -> bool {
    true
}

/// The original startup failure (`main.cjs:128-132`) is a native error box
/// titled “Projet Plus”, then the app quits. It never opens an empty
/// workspace over the person's data.
#[cfg(target_os = "windows")]
fn show_startup_error(text: &str) {
    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(window: *mut core::ffi::c_void, text: *const u16, caption: *const u16, flags: u32) -> i32;
    }
    let mut body: Vec<u16> = text.encode_utf16().collect();
    body.push(0);
    let mut caption: Vec<u16> = WINDOW_TITLE.encode_utf16().collect();
    caption.push(0);
    unsafe { MessageBoxW(std::ptr::null_mut(), body.as_ptr(), caption.as_ptr(), 0x10) };
}

#[cfg(not(target_os = "windows"))]
fn show_startup_error(text: &str) {
    eprintln!("{WINDOW_TITLE}: {text}");
}

#[cfg(not(target_arch = "wasm32"))]
fn main() -> eframe::Result<()> {
    let args: Vec<String> = std::env::args().collect();
    let mut screenshot_path = None;
    let mut initial_view = View::Dashboard;
    let mut initial_modal: Option<String> = None;
    let mut headless = false;
    let mut server_port: u16 = 8749;
    let mut server_data = default_data_dir();
    let mut feed_test: Option<String> = None;
    let mut pdf_test: Option<String> = None;
    let mut pdf_import: Option<PathBuf> = None;
    let mut setup_action: Option<install::Action> = None;
    let mut layout_dir: Option<PathBuf> = None;
    let mut quiet = false;
    let mut i = 1;
    while i < args.len() {
        if args[i] == "--screenshot" && i + 1 < args.len() {
            screenshot_path = Some(PathBuf::from(&args[i + 1]));
            i += 2;
        } else if args[i] == "--feed-test" && i + 1 < args.len() {
            feed_test = Some(args[i + 1].clone());
            i += 2;
        } else if args[i] == "--pdf-test" && i + 1 < args.len() {
            pdf_test = Some(args[i + 1].clone());
            i += 2;
        } else if args[i] == "--pdf-import" && i + 1 < args.len() {
            pdf_import = Some(PathBuf::from(&args[i + 1]));
            i += 2;
        } else if args[i] == "--modal" && i + 1 < args.len() {
            initial_modal = Some(args[i + 1].clone());
            i += 2;
        } else if args[i] == "--headless" || args[i] == "--serve" {
            headless = true;
            i += 1;
        } else if args[i] == "--port" && i + 1 < args.len() {
            server_port = args[i + 1].parse().unwrap_or(8749);
            i += 2;
        } else if args[i] == "--data" && i + 1 < args.len() {
            server_data = PathBuf::from(&args[i + 1]);
            i += 2;
        } else if args[i] == "--view" && i + 1 < args.len() {
            initial_view = match args[i + 1].as_str() {
                "projects" => View::Projects,
                "kanban" => View::Kanban,
                "gantt" => View::Gantt,
                "table" => View::Table,
                "docs" => View::Docs,
                "pdf" => View::Pdf,
                "presentation" => View::Presentation,
                "charts" => View::Charts,
                "watch" => View::Watch,
                "crm" => View::Crm,
                "billing" => View::Billing,
                "suite" | "pgi" => View::Suite,
                "compta" => View::Compta,
                "risk" => View::Risk,
                "rh" => View::Rh,
                "learning" => View::Learning,
                "ged" => View::Ged,
                "links" | "connexions" => View::Links,
                _ => View::Dashboard,
            };
            i += 2;
        // Burn's command line (`FUN_004178e6`, 0x4178e6): a switch may start
        // with `/` or `-`, matching is case-insensitive, and the last action
        // switch wins. `/package` and `/update` are install, `/modify` opens the
        // Manage page, `/repair` repairs, `/uninstall` uninstalls and `/layout
        // [dossier]` writes a local copy; install is the default action, so the
        // parser has no `install` literal. `/quiet`/`/q`/`/silent`/`/s` and
        // `/passive` only reduce the UI. The app's `--` spellings are accepted.
        } else if install::switch_name(&args[i]).map_or(false, install::is_layout_switch) {
            let folder = args
                .get(i + 1)
                .filter(|next| !next.starts_with('-') && !next.starts_with('/'));
            layout_dir = Some(folder.map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")));
            i += if folder.is_some() { 2 } else { 1 };
        } else if let Some(name) = install::switch_name(&args[i]) {
            if let Some(action) = install::Action::from_switch(name) {
                setup_action = Some(action);
            } else if install::is_display_reducing_switch(name) {
                quiet = true;
            } else if install::is_restart_switch(name) {
                // Accepted for parity; the rebuild never restarts Windows.
            }
            i += 1;
        } else {
            i += 1;
        }
    }

    // `/layout [dossier]` (action 2): the single-file equivalent of Burn's
    // package layout, « prépare une copie locale » (thm.wxl HelpText).
    if let Some(folder) = layout_dir {
        match install::layout(&folder) {
            Ok(path) => println!("Copie locale prête : {}", path.display()),
            Err(error) => {
                eprintln!("La copie locale a échoué : {error}");
                std::process::exit(1);
            }
        }
        return Ok(());
    }

    let mut setup_failed = false;
    if let Some(action) = setup_action {
        match action {
            install::Action::Install => match install::install() {
                Ok(path) => println!("Projet Plus installé : {}", path.display()),
                Err(e) => {
                    if !quiet {
                        show_startup_error(&format!("{} : {e}", install::FAILURE_INSTALL_HEADER));
                    }
                    eprintln!("{} : {e}", install::FAILURE_INSTALL_HEADER);
                    setup_failed = true;
                }
            },
            // Action 6: the Manage page. Unlike install/repair/uninstall this
            // is a UI state, so the app opens on « Gérer Projet Plus ».
            install::Action::Modify => {
                initial_modal = Some("install".to_string());
            }
            install::Action::Repair => match install::repair() {
                Ok(report) => println!(
                    "{} — {}",
                    install::SUCCESS_REPAIR_HEADER,
                    if report.shortcut_restored {
                        "raccourci restauré, entrée Applications vérifiée."
                    } else {
                        "raccourci et entrée Applications vérifiés."
                    }
                ),
                Err(e) => {
                    if !quiet {
                        show_startup_error(&format!("{} : {e}", install::FAILURE_REPAIR_HEADER));
                    }
                    eprintln!("{} : {e}", install::FAILURE_REPAIR_HEADER);
                    setup_failed = true;
                }
            },
            install::Action::Uninstall => match install::uninstall() {
                Ok(()) => println!("Projet Plus retiré de ce poste. Vos projets sont conservés."),
                Err(e) => {
                    if !quiet {
                        show_startup_error(&format!("{} : {e}", install::FAILURE_UNINSTALL_HEADER));
                    }
                    eprintln!("{} : {e}", install::FAILURE_UNINSTALL_HEADER);
                    setup_failed = true;
                }
            },
        }
        // Burn reports a failed apply through its process exit code; the CLI
        // must not claim success when the install or repair was refused.
        if setup_failed {
            std::process::exit(1);
        }
        // `/modify` opens the Manage page; every other action is complete here.
        if action != install::Action::Modify {
            return Ok(());
        }
    }

    if let Some(url) = feed_test {
        match rss::fetch(&url) {
            Ok(xml) => match rss::parse(&xml) {
                Ok(parsed) => {
                    println!("OK · {} article(s) · chaîne « {} »", parsed.items.len(), parsed.title);
                    for item in parsed.items.iter().take(3) {
                        println!("- {} · {}", item.title, item.published);
                    }
                }
                Err(e) => println!("ERREUR · {e}"),
            },
            Err(e) => println!("ERREUR · {e}"),
        }
        return Ok(());
    }

    if let Some(path) = pdf_test {
        match pdf::extract(std::path::Path::new(&path)) {
            Ok(doc) => {
                println!(
                    "OK · « {} » · {} page(s) · {} caractère(s) · {} octet(s)",
                    doc.title,
                    doc.pages.len(),
                    doc.character_count(),
                    doc.bytes
                );
                for page in doc.pages.iter().take(4) {
                    let first = page.text.lines().find(|l| !l.trim().is_empty()).unwrap_or("");
                    println!("- page {} · {} caractère(s) · {}", page.number, page.text.chars().count(), truncate(first, 90));
                }
                if let Some(first) = doc.pages.first() {
                    let preview: String = first.text.chars().take(900).collect();
                    println!("--- aperçu page 1 ---\n{preview}");
                }
                for warning in &doc.warnings {
                    println!("! {warning}");
                }
            }
            Err(e) => println!("ERREUR · {e}"),
        }
        return Ok(());
    }

    // A corrupt portfolio must never be replaced by the seed on the next
    // save. Screenshot mode intentionally uses demo projects, so it skips
    // the person's data.
    if screenshot_path.is_none() {
        if let Some(error) = model::startup_data_error() {
            show_startup_error(&error);
            return Ok(());
        }
    }

    if headless {
        if !NETWORK_SHARING_AVAILABLE {
            eprintln!("Le partage réseau est indisponible dans cette édition.");
            return Ok(());
        }
        sync::run_headless(server_port, server_data);
    }

    // One workspace at a time, as in the original: the second launch
    // restores and focuses the first window.
    if screenshot_path.is_none() && !claim_single_instance() {
        return Ok(());
    }

    let mut viewport = egui::ViewportBuilder::default()
        .with_inner_size([1360.0, 900.0])
        .with_min_inner_size([700.0, 450.0])
        .with_title(WINDOW_TITLE)
        .with_transparent(false);
    if screenshot_path.is_some() {
        viewport = viewport.with_active(false);
        #[cfg(target_os = "windows")]
        {
            viewport = viewport.with_window_level(egui::WindowLevel::AlwaysOnBottom);
        }
    }
    let native = eframe::NativeOptions {
        viewport,
        renderer: eframe::Renderer::Glow,
        vsync: true,
        multisampling: 4,
        ..Default::default()
    };
    let shot = screenshot_path.clone();
    eframe::run_native(
        "Projet Plus",
        native,
        Box::new(move |cc| Ok(Box::new(App::new(cc, shot.clone(), initial_view, initial_modal.clone(), pdf_import.clone())))),
    )
}
