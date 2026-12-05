use std::fmt;
use std::fs;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const PROJECT_START: &str = "2026-11-02";
pub const PROJECT_END: &str = "2026-12-22";
pub const DEMO_TODAY: &str = "2026-11-27";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Status {
    Backlog,
    Todo,
    Doing,
    Done,
}

impl Status {
    pub const ALL: [Status; 4] = [Status::Backlog, Status::Todo, Status::Doing, Status::Done];
    pub fn key(self) -> &'static str {
        match self {
            Status::Backlog => "backlog",
            Status::Todo => "todo",
            Status::Doing => "doing",
            Status::Done => "done",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Status::Backlog => "Idées",
            Status::Todo => "À faire",
            Status::Doing => "En cours",
            Status::Done => "Terminé",
        }
    }
    pub fn from_key(s: &str) -> Status {
        match s {
            "backlog" => Status::Backlog,
            "doing" => Status::Doing,
            "done" => Status::Done,
            _ => Status::Todo,
        }
    }
    pub fn order(self) -> usize {
        match self {
            Status::Backlog => 0,
            Status::Todo => 1,
            Status::Doing => 2,
            Status::Done => 3,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Priority {
    Basse,
    Moyenne,
    Haute,
    Urgente,
}

impl Priority {
    pub const ALL: [Priority; 4] = [Priority::Basse, Priority::Moyenne, Priority::Haute, Priority::Urgente];
    pub fn label(self) -> &'static str {
        match self {
            Priority::Basse => "Basse",
            Priority::Moyenne => "Moyenne",
            Priority::Haute => "Haute",
            Priority::Urgente => "Urgente",
        }
    }
    pub fn from_label(s: &str) -> Priority {
        match s {
            "Basse" => Priority::Basse,
            "Haute" => Priority::Haute,
            "Urgente" => Priority::Urgente,
            _ => Priority::Moyenne,
        }
    }
    pub fn rank(self) -> i32 {
        match self {
            Priority::Basse => 0,
            Priority::Moyenne => 1,
            Priority::Haute => 2,
            Priority::Urgente => 3,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum AttachKind {
    Page,
    Deck,
    Grid,
}

impl AttachKind {
    pub fn key(self) -> &'static str {
        match self {
            AttachKind::Page => "page",
            AttachKind::Deck => "deck",
            AttachKind::Grid => "grid",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            AttachKind::Page => "Wordcraft",
            AttachKind::Deck => "Deckcraft",
            AttachKind::Grid => "Gridcraft",
        }
    }
    pub fn from_key(s: &str) -> AttachKind {
        match s {
            "deck" => AttachKind::Deck,
            "grid" => AttachKind::Grid,
            _ => AttachKind::Page,
        }
    }
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Attachment {
    pub kind: AttachKind,
    pub id: String,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct GpLink {
    pub client: String,
    pub produit: String,
    pub devis: String,
    pub url: String,
}

impl GpLink {
    pub fn is_empty(&self) -> bool {
        self.client.trim().is_empty() && self.produit.trim().is_empty() && self.devis.trim().is_empty() && self.url.trim().is_empty()
    }
    pub fn summary(&self) -> String {
        let mut parts = Vec::new();
        if !self.client.trim().is_empty() {
            parts.push(format!("Client · {}", self.client.trim()));
        }
        if !self.produit.trim().is_empty() {
            parts.push(format!("Produit · {}", self.produit.trim()));
        }
        if !self.devis.trim().is_empty() {
            parts.push(format!("Devis · {}", self.devis.trim()));
        }
        parts.join("  ·  ")
    }
}

pub const GP_CLIENTS: [&str; 5] = ["Atelier Horizon", "Maison Lumen", "Cobalt Studio", "Rivière & Fils", "Nordik Labs"];
pub const GP_PRODUITS: [&str; 5] = ["Projet Plus — Licence équipe", "Pack intégration", "Accompagnement 10 jours", "Formation utilisateurs", "Support annuel"];
pub const GP_DEVIS: [&str; 5] = ["DEV-2026-0142", "DEV-2026-0157", "DEV-2026-0163", "DEV-2026-0171", "DEV-2026-0188"];

#[derive(Clone, Debug)]
pub struct Task {
    pub id: String,
    pub title: String,
    pub status: Status,
    pub priority: Priority,
    pub assignee: String,
    pub tag: String,
    pub start: String,
    pub end: String,
    pub progress: i32,
    pub budget: i64,
    pub deps: Vec<String>,
    pub notes: String,
    pub attachments: Vec<Attachment>,
    pub gp: GpLink,
    /// Links into the Gestion Plus records of the same project. The original
    /// stores `clientId`, `productId` and `quoteId` on every task
    /// (workspace-data.ts:57-59); the rebuild keeps the same three links.
    pub client_id: String,
    pub product_id: String,
    pub quote_id: String,
    pub updated_at: i64,
}

impl Task {
    pub fn new(status: Status) -> Task {
        Task {
            id: new_id("t"),
            title: String::new(),
            status,
            priority: Priority::Moyenne,
            assignee: "u1".into(),
            tag: "Produit".into(),
            start: DEMO_TODAY.into(),
            end: add_days(DEMO_TODAY, 3),
            progress: 0,
            budget: 0,
            deps: vec![],
            notes: String::new(),
            attachments: vec![],
            gp: GpLink::default(),
            client_id: String::new(),
            product_id: String::new(),
            quote_id: String::new(),
            updated_at: now_ms(),
        }
    }
    pub fn duration(&self) -> i64 {
        (parse_date(&self.end) - parse_date(&self.start) + 1).max(0)
    }
}

// --- Gestion Plus : clients, produits et devis --------------------------------
//
// The work interface at /espace (CrmView.tsx, workspace-data.ts:93-134 and
// 247-395) holds the same three lists inside each project. They are copied into
// the desktop app with the original seed records, so a project keeps its own
// clients, catalogue and quotes.

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct CrmClient {
    pub id: String,
    pub name: String,
    pub contact: String,
    pub email: String,
    pub phone: String,
    pub city: String,
    pub segment: String,
    pub color: String,
}

impl CrmClient {
    pub fn new() -> CrmClient {
        CrmClient {
            id: new_id("c"),
            segment: "PME".into(),
            color: "#d8d3f0".into(),
            ..Default::default()
        }
    }
    pub fn initials(&self) -> String {
        self.name
            .split_whitespace()
            .filter_map(|part| part.chars().next())
            .take(2)
            .collect::<String>()
            .to_uppercase()
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct CrmProduct {
    pub id: String,
    pub name: String,
    pub category: String,
    pub price: f64,
    pub unit: String,
    pub description: String,
}

impl CrmProduct {
    pub fn new() -> CrmProduct {
        CrmProduct {
            id: new_id("pr"),
            category: "Logiciel".into(),
            unit: "forfait".into(),
            ..Default::default()
        }
    }
}

/// Quote states and their original colours (workspace-data.ts:237-245).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum QuoteStatus {
    Draft,
    Sent,
    Accepted,
    Refused,
}

impl QuoteStatus {
    pub const ALL: [QuoteStatus; 4] = [QuoteStatus::Draft, QuoteStatus::Sent, QuoteStatus::Accepted, QuoteStatus::Refused];
    pub fn key(self) -> &'static str {
        match self {
            QuoteStatus::Draft => "brouillon",
            QuoteStatus::Sent => "envoye",
            QuoteStatus::Accepted => "accepte",
            QuoteStatus::Refused => "refuse",
        }
    }
    pub fn from_key(s: &str) -> QuoteStatus {
        match s {
            "envoye" | "envoyé" => QuoteStatus::Sent,
            "accepte" | "accepté" => QuoteStatus::Accepted,
            "refuse" | "refusé" => QuoteStatus::Refused,
            _ => QuoteStatus::Draft,
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            QuoteStatus::Draft => "Brouillon",
            QuoteStatus::Sent => "Envoyé",
            QuoteStatus::Accepted => "Accepté",
            QuoteStatus::Refused => "Refusé",
        }
    }
    pub fn color(self) -> &'static str {
        match self {
            QuoteStatus::Draft => "#6F7F91",
            QuoteStatus::Sent => "#F5821F",
            QuoteStatus::Accepted => "#1B9A68",
            QuoteStatus::Refused => "#D64545",
        }
    }
    pub fn soft(self) -> &'static str {
        match self {
            QuoteStatus::Draft => "#EDF2F7",
            QuoteStatus::Sent => "#FFF1E2",
            QuoteStatus::Accepted => "#E7F7F0",
            QuoteStatus::Refused => "#FDECEC",
        }
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct QuoteLine {
    pub id: String,
    pub product_id: String,
    pub label: String,
    pub qty: i64,
    pub unit_price: f64,
    pub discount: f64,
}

impl QuoteLine {
    /// `qty * unitPrice * (1 - discount / 100)`
    /// (CrmView.tsx:613; workspace-data.ts:1107-1112).
    pub fn total(&self) -> f64 {
        self.qty as f64 * self.unit_price * (1.0 - self.discount / 100.0)
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct CrmQuote {
    pub id: String,
    pub number: String,
    pub client_id: String,
    pub title: String,
    pub status: QuoteStatus,
    pub date: String,
    pub valid_until: String,
    pub lines: Vec<QuoteLine>,
    pub notes: String,
}

impl CrmQuote {
    pub fn total(&self) -> f64 {
        self.lines.iter().map(QuoteLine::total).sum()
    }
}

impl Default for QuoteStatus {
    fn default() -> Self {
        QuoteStatus::Draft
    }
}

/// Next quote number: `GP-2026-` + (44 + existing count), 3 digits
/// (CrmView.tsx:153).
pub fn next_quote_number(existing: usize) -> String {
    format!("GP-2026-{:03}", 44 + existing)
}

// --- veille & curation ---------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Curation {
    AQualifier,
    Retenu,
    AExplorer,
    Ecarte,
}

impl Curation {
    pub const ALL: [Curation; 4] = [Curation::AQualifier, Curation::Retenu, Curation::AExplorer, Curation::Ecarte];
    pub fn key(self) -> &'static str {
        match self {
            Curation::AQualifier => "a-qualifier",
            Curation::Retenu => "retenu",
            Curation::AExplorer => "a-explorer",
            Curation::Ecarte => "ecarte",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Curation::AQualifier => "À qualifier",
            Curation::Retenu => "Retenu",
            Curation::AExplorer => "À explorer",
            Curation::Ecarte => "Écarté",
        }
    }
    pub fn hint(self) -> &'static str {
        match self {
            Curation::AQualifier => "Pas encore lu",
            Curation::Retenu => "Utile au projet",
            Curation::AExplorer => "À creuser",
            Curation::Ecarte => "Hors sujet",
        }
    }
    pub fn from_key(s: &str) -> Curation {
        match s {
            "retenu" => Curation::Retenu,
            "a-explorer" => Curation::AExplorer,
            "ecarte" => Curation::Ecarte,
            _ => Curation::AQualifier,
        }
    }
    pub fn order(self) -> usize {
        match self {
            Curation::AQualifier => 0,
            Curation::Retenu => 1,
            Curation::AExplorer => 2,
            Curation::Ecarte => 3,
        }
    }
}

#[derive(Clone, Debug)]
pub struct FeedItem {
    pub id: String,
    pub title: String,
    pub link: String,
    pub summary: String,
    pub published: String,
    pub status: Curation,
    pub score: i32,
    pub note: String,
    pub added_at: i64,
}

impl FeedItem {
    pub fn is_new(&self) -> bool {
        self.status == Curation::AQualifier
    }
}

#[derive(Clone, Debug)]
pub struct Feed {
    pub id: String,
    pub title: String,
    pub url: String,
    pub category: String,
    pub last_sync: i64,
    pub last_error: String,
    pub items: Vec<FeedItem>,
}

impl Feed {
    pub fn new(title: &str, url: &str, category: &str) -> Feed {
        Feed {
            id: new_id("fl"),
            title: title.into(),
            url: url.into(),
            category: category.into(),
            last_sync: 0,
            last_error: String::new(),
            items: vec![],
        }
    }
    pub fn count(&self, c: Curation) -> usize {
        self.items.iter().filter(|i| i.status == c).count()
    }
}

#[derive(Clone, Debug)]
pub struct Page {
    pub id: String,
    pub title: String,
    pub emoji: String,
    pub updated_at: i64,
    pub body: String,
}

#[derive(Clone, Debug)]
pub struct Slide {
    pub id: String,
    pub layout: String,
    pub title: String,
    pub body: String,
    pub notes: String,
}

impl Slide {
    pub fn new(layout: &str) -> Slide {
        Slide {
            id: new_id("s"),
            layout: layout.into(),
            title: String::new(),
            body: String::new(),
            notes: String::new(),
        }
    }
}

#[derive(Clone, Debug)]
pub struct Deck {
    pub id: String,
    pub title: String,
    pub theme: String,
    pub slides: Vec<Slide>,
    pub selected_slide_id: String,
    pub updated_at: i64,
    /// Deck-wide transition: none, fade, slide or zoom.
    pub transition: String,
}

impl Deck {
    pub fn new(title: &str) -> Deck {
        let s = Slide {
            id: new_id("s"),
            layout: "cover".into(),
            title: title.to_string(),
            body: "Une présentation à personnaliser".into(),
            notes: String::new(),
        };
        Deck {
            id: new_id("d"),
            title: title.into(),
            theme: "brume".into(),
            selected_slide_id: s.id.clone(),
            slides: vec![s],
            updated_at: now_ms(),
            transition: "fade".into(),
        }
    }
    pub fn selected(&self) -> Option<&Slide> {
        self.slides.iter().find(|s| s.id == self.selected_slide_id)
    }
}

#[derive(Clone, Debug)]
pub struct Formula {
    pub id: String,
    pub name: String,
    pub expression: String,
    pub format: String,
}

#[derive(Clone, Debug)]
pub struct Person {
    pub id: String,
    pub name: String,
    pub role: String,
    pub initials: String,
    pub color: String,
}

/// Pastel accents used to tell projects apart in the sidebar and the
/// portfolio. The person asked for several readable projects at once; these
/// colours are a rebuild addition, not a value of the original application.
pub const PROJECT_ACCENTS: [&str; 6] = ["#B9A6F0", "#A9C7F5", "#F3BFD2", "#AFE0C8", "#F4D3A3", "#C3CBF2"];

pub fn project_accent(index: usize) -> String {
    PROJECT_ACCENTS[index % PROJECT_ACCENTS.len()].to_string()
}

#[derive(Clone, Debug)]
pub struct Workspace {
    pub project_name: String,
    pub accent: String,
    pub project_description: String,
    pub manager_id: String,
    pub client_name: String,
    pub reference: String,
    pub gp_url: String,
    pub tasks: Vec<Task>,
    pub pages: Vec<Page>,
    pub formulas: Vec<Formula>,
    pub selected_page_id: String,
    pub decks: Vec<Deck>,
    pub selected_deck_id: String,
    pub feeds: Vec<Feed>,
    pub watch_objective: String,
    pub watch_cadence: String,
    pub selected_feed_id: String,
    pub gridbooks: Vec<crate::grid::GridBook>,
    pub selected_grid_id: String,
    pub clients: Vec<CrmClient>,
    pub products: Vec<CrmProduct>,
    pub quotes: Vec<CrmQuote>,
}

impl Workspace {
    pub fn task(&self, id: &str) -> Option<&Task> {
        self.tasks.iter().find(|t| t.id == id)
    }
    pub fn page(&self, id: &str) -> Option<&Page> {
        self.pages.iter().find(|p| p.id == id)
    }
    pub fn feed(&self, id: &str) -> Option<&Feed> {
        self.feeds.iter().find(|f| f.id == id)
    }
    pub fn grid_book(&self, id: &str) -> Option<&crate::grid::GridBook> {
        self.gridbooks.iter().find(|g| g.id == id)
    }
    pub fn grid_book_mut(&mut self, id: &str) -> Option<&mut crate::grid::GridBook> {
        self.gridbooks.iter_mut().find(|g| g.id == id)
    }
    pub fn watch_count(&self, c: Curation) -> usize {
        self.feeds.iter().flat_map(|f| f.items.iter()).filter(|i| i.status == c).count()
    }
    pub fn gp_link_count(&self) -> usize {
        self.tasks.iter().filter(|t| !t.gp.is_empty()).count()
    }
    pub fn crm_client(&self, id: &str) -> Option<&CrmClient> {
        self.clients.iter().find(|c| c.id == id)
    }
    pub fn crm_product(&self, id: &str) -> Option<&CrmProduct> {
        self.products.iter().find(|p| p.id == id)
    }
    pub fn crm_quote(&self, id: &str) -> Option<&CrmQuote> {
        self.quotes.iter().find(|q| q.id == id)
    }
    /// Revenue of accepted quotes (CrmView.tsx:67-69).
    pub fn crm_accepted_revenue(&self) -> f64 {
        self.quotes.iter().filter(|q| q.status == QuoteStatus::Accepted).map(CrmQuote::total).sum()
    }
    /// Value of quotes still in play, sent or draft (CrmView.tsx:71-73).
    pub fn crm_pipeline(&self) -> f64 {
        self.quotes
            .iter()
            .filter(|q| q.status == QuoteStatus::Sent || q.status == QuoteStatus::Draft)
            .map(CrmQuote::total)
            .sum()
    }
    pub fn crm_pending(&self) -> usize {
        self.quotes.iter().filter(|q| q.status == QuoteStatus::Sent).count()
    }
    /// The original stores the three ids on a task and reads them back
    /// (WorkspaceApp.tsx:850-925). Deleting a record only detaches tasks.
    pub fn crm_tasks_for_client(&self, id: &str) -> Vec<&Task> {
        self.tasks.iter().filter(|t| t.client_id == id).collect()
    }
    pub fn crm_tasks_for_product(&self, id: &str) -> Vec<&Task> {
        self.tasks.iter().filter(|t| t.product_id == id).collect()
    }
    pub fn crm_tasks_for_quote(&self, id: &str) -> Vec<&Task> {
        self.tasks.iter().filter(|t| t.quote_id == id).collect()
    }
    pub fn crm_linked_task_count(&self) -> usize {
        self.tasks.iter().filter(|t| !t.client_id.is_empty() || !t.quote_id.is_empty()).count()
    }
    pub fn crm_quotes_for_client(&self, id: &str) -> usize {
        self.quotes.iter().filter(|q| q.client_id == id).count()
    }
    pub fn crm_revenue_for_client(&self, id: &str) -> f64 {
        self.quotes
            .iter()
            .filter(|q| q.client_id == id && q.status == QuoteStatus::Accepted)
            .map(CrmQuote::total)
            .sum()
    }
    pub fn next_quote_number(&self) -> String {
        next_quote_number(self.quotes.len())
    }
    pub fn attachment_count(&self) -> usize {
        self.tasks.iter().map(|t| t.attachments.len()).sum()
    }
    pub fn avg_progress_status(&self, st: Status) -> i32 {
        let v: Vec<&Task> = self.tasks.iter().filter(|t| t.status == st).collect();
        if v.is_empty() {
            0
        } else {
            (v.iter().map(|t| t.progress as f64).sum::<f64>() / v.len() as f64).round() as i32
        }
    }
    pub fn attachment_title(&self, a: &Attachment) -> String {
        match a.kind {
            AttachKind::Page => self.page(&a.id).map(|p| p.title.clone()).unwrap_or_else(|| "Document supprimé".into()),
            AttachKind::Deck => self.decks.iter().find(|d| d.id == a.id).map(|d| d.title.clone()).unwrap_or_else(|| "Présentation supprimée".into()),
            AttachKind::Grid => self
                .grid_book(&a.id)
                .or_else(|| if a.id == "table" { self.gridbooks.first() } else { None })
                .map(|g| g.title.clone())
                .unwrap_or_else(|| "Classeur Gridcraft".into()),
        }
    }
    pub fn total_budget(&self) -> i64 {
        self.tasks.iter().map(|t| t.budget).sum()
    }
    pub fn consumed_budget(&self) -> i64 {
        (self.tasks.iter().map(|t| t.budget as f64 * t.progress as f64 / 100.0).sum::<f64>()).round() as i64
    }
    pub fn progress(&self) -> i32 {
        if self.tasks.is_empty() {
            0
        } else {
            (self.tasks.iter().map(|t| t.progress as f64).sum::<f64>() / self.tasks.len() as f64).round() as i32
        }
    }
    pub fn done_count(&self) -> usize {
        self.tasks.iter().filter(|t| t.status == Status::Done).count()
    }
    /// True when at least one predecessor is still open.
    /// Original: DashboardView.tsx `blockedTasks`, GanttView.tsx `blockedTasks`.
    pub fn is_blocked(&self, task: &Task) -> bool {
        task.status != Status::Done
            && task
                .deps
                .iter()
                .any(|id| self.task(id).map(|p| p.status != Status::Done).unwrap_or(false))
    }
    pub fn blocked_count(&self) -> usize {
        self.tasks.iter().filter(|t| self.is_blocked(t)).count()
    }
    pub fn overdue_count(&self) -> usize {
        self.tasks.iter().filter(|t| t.status != Status::Done && t.end.as_str() < DEMO_TODAY).count()
    }
    /// "Points d'attention" = open and (under 40 %, overdue, or blocked).
    /// Original: DashboardView.tsx line 63 (`risky`).
    pub fn attention_count(&self) -> usize {
        self.tasks
            .iter()
            .filter(|t| {
                t.status != Status::Done
                    && (t.progress < 40 || t.end.as_str() < DEMO_TODAY || self.is_blocked(t))
            })
            .count()
    }
    /// Planned completion curve at a date: mean over tasks of the elapsed
    /// fraction of each task's span, in percent.
    /// Original: DashboardView.tsx lines 89-96 (`plannedAt`).
    pub fn planned_at(&self, date: &str) -> f64 {
        if self.tasks.is_empty() {
            return 0.0;
        }
        let total: f64 = self
            .tasks
            .iter()
            .map(|t| {
                let span = days_between(&t.start, &t.end).max(1) as f64;
                (days_between(&t.start, date) as f64 / span).clamp(0.0, 1.0)
            })
            .sum();
        total / self.tasks.len() as f64 * 100.0
    }
    /// Actual completion curve at a date: each task contributes its progress
    /// weighted by the elapsed share of its start→today span.
    /// Original: DashboardView.tsx lines 97-104 (`actualAt`).
    pub fn actual_at(&self, date: &str) -> f64 {
        if self.tasks.is_empty() {
            return 0.0;
        }
        let total: f64 = self
            .tasks
            .iter()
            .map(|t| {
                let span = days_between(&t.start, DEMO_TODAY).max(1) as f64;
                (t.progress as f64 / 100.0)
                    * (days_between(&t.start, date) as f64 / span).clamp(0.0, 1.0)
            })
            .sum();
        total / self.tasks.len() as f64 * 100.0
    }
    /// "+N points cette semaine": today's actual minus seven days ago.
    /// Original: DashboardView.tsx line 121 (`weeklyGain`).
    pub fn weekly_gain(&self) -> i32 {
        (self.actual_at(DEMO_TODAY) - self.actual_at(&add_days(DEMO_TODAY, -7))).round() as i32
    }
    pub fn open_count(&self) -> usize {
        self.tasks.iter().filter(|t| t.status != Status::Done).count()
    }
    pub fn count_status(&self, st: Status) -> usize {
        self.tasks.iter().filter(|t| t.status == st).count()
    }
    pub fn next_deadlines(&self) -> Vec<&Task> {
        let mut v: Vec<&Task> = self.tasks.iter().filter(|t| t.status != Status::Done).collect();
        v.sort_by(|a, b| a.end.cmp(&b.end));
        v.into_iter().take(5).collect()
    }
    pub fn workload(&self, people: &[Person]) -> Vec<(Person, usize)> {
        let mut v: Vec<(Person, usize)> = people
            .iter()
            .map(|p| {
                let n = self.tasks.iter().filter(|t| t.assignee == p.id && t.status != Status::Done).count();
                (p.clone(), n)
            })
            .collect();
        v.sort_by(|a, b| b.1.cmp(&a.1));
        v
    }
}

pub fn new_id(prefix: &str) -> String {
    let n = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_nanos();
    format!("{prefix}-{:x}", n % 0xffffff)
}

pub fn now_ms() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_millis() as i64
}

// --- dates (no external crate) -------------------------------------------------

pub fn days_from_civil(y: i32, m: u32, d: u32) -> i64 {
    let y = if m <= 2 { y - 1 } else { y } as i64;
    let era = if y >= 0 { y } else { y - 399 } / 400;
    let yoe = y - era * 400;
    let mp = ((m as i64) + 9) % 12;
    let doy = (153 * mp + 2) / 5 + d as i64 - 1;
    let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    era * 146097 + doe - 719468
}

pub fn civil_from_days(z: i64) -> (i32, u32, u32) {
    let z = z + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = z - era * 146097;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = (doy - (153 * mp + 2) / 5 + 1) as u32;
    let m = if mp < 10 { mp + 3 } else { mp - 9 } as u32;
    ((if m <= 2 { y + 1 } else { y }) as i32, m, d)
}

pub fn parse_date(s: &str) -> i64 {
    let mut it = s.split('-');
    let y = it.next().and_then(|v| v.parse::<i32>().ok()).unwrap_or(2026);
    let m = it.next().and_then(|v| v.parse::<u32>().ok()).unwrap_or(1);
    let d = it.next().and_then(|v| v.parse::<u32>().ok()).unwrap_or(1);
    days_from_civil(y, m, d)
}

pub fn date_str(days: i64) -> String {
    let (y, m, d) = civil_from_days(days);
    format!("{:04}-{:02}-{:02}", y, m, d)
}

pub fn add_days(s: &str, n: i64) -> String {
    date_str(parse_date(s) + n)
}

/// Whole days from `a` to `b` (positive when `b` is later).
/// Mirrors `daysBetween` in workspace-data.ts.
pub fn days_between(a: &str, b: &str) -> i64 {
    parse_date(b) - parse_date(a)
}

const MONTHS_FR: [&str; 12] = [
    "janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.",
];

pub fn fmt_short(s: &str) -> String {
    let (_, m, d) = civil_from_days(parse_date(s));
    format!("{} {}", d, MONTHS_FR[(m as usize - 1).min(11)])
}

pub fn fmt_long(s: &str) -> String {
    let (y, m, d) = civil_from_days(parse_date(s));
    let months = [
        "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre",
    ];
    format!("{} {} {}", d, months[(m as usize - 1).min(11)], y)
}

pub fn weekday_fr(s: &str) -> &'static str {
    let days = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"];
    let wd = (parse_date(s) + 3).rem_euclid(7) as usize;
    days[wd.min(6)]
}

pub fn today_str() -> String {
    let secs = SystemTime::now().duration_since(UNIX_EPOCH).unwrap_or_default().as_secs() as i64;
    date_str(secs.div_euclid(86400))
}

pub fn format_money(v: i64) -> String {
    let s = v.to_string();
    let mut out = String::new();
    for (i, c) in s.chars().rev().enumerate() {
        if i > 0 && i % 3 == 0 {
            out.push('\u{202f}');
        }
        out.push(c);
    }
    let rev: String = out.chars().rev().collect();
    format!("{rev} €")
}

pub fn initials(name: &str) -> String {
    name.split_whitespace()
        .filter_map(|w| w.chars().next())
        .take(2)
        .collect::<String>()
        .to_uppercase()
}

// --- seed data -----------------------------------------------------------------

pub fn people() -> Vec<Person> {
    vec![
        Person { id: "u1".into(), name: "Camille Durand".into(), role: "Cheffe de projet".into(), initials: "CD".into(), color: "#EBD9CE".into() },
        Person { id: "u2".into(), name: "Yanis Morel".into(), role: "Designer produit".into(), initials: "YM".into(), color: "#CFE7D9".into() },
        Person { id: "u3".into(), name: "Léa Fontaine".into(), role: "Développeuse".into(), initials: "LF".into(), color: "#DCD6F5".into() },
        Person { id: "u4".into(), name: "Maxime Roy".into(), role: "Développeur".into(), initials: "MR".into(), color: "#F4DDC9".into() },
        Person { id: "u5".into(), name: "Sofia Benali".into(), role: "Marketing".into(), initials: "SB".into(), color: "#F5D9E5".into() },
        Person { id: "u6".into(), name: "Noah Petit".into(), role: "Data".into(), initials: "NP".into(), color: "#D7E5F6".into() },
    ]
}

fn t(id: &str, title: &str, status: Status, priority: Priority, assignee: &str, tag: &str, start: &str, end: &str, progress: i32, budget: i64, deps: &[&str], notes: &str) -> Task {
    let n = id.trim_start_matches('t').parse::<i64>().unwrap_or(1);
    Task {
        id: id.into(),
        title: title.into(),
        status,
        priority,
        assignee: assignee.into(),
        tag: tag.into(),
        start: start.into(),
        end: end.into(),
        progress,
        budget,
        deps: deps.iter().map(|s| s.to_string()).collect(),
        notes: notes.into(),
        attachments: vec![],
        gp: GpLink::default(),
        client_id: String::new(),
        product_id: String::new(),
        quote_id: String::new(),
        updated_at: now_ms() - n * 3_600_000,
    }
}

fn feed_item(id: &str, title: &str, link: &str, summary: &str, published: &str, status: Curation, score: i32, note: &str, age_h: i64) -> FeedItem {
    FeedItem {
        id: id.into(),
        title: title.into(),
        link: link.into(),
        summary: summary.into(),
        published: published.into(),
        status,
        score,
        note: note.into(),
        added_at: now_ms() - age_h * 3_600_000,
    }
}

pub fn seed_feeds() -> Vec<Feed> {
    let mut produit = Feed::new("Veille produit & UX", "https://www.nngroup.com/feed/rss/", "Produit");
    produit.id = "fl-produit".into();
    produit.last_sync = now_ms() - 7_200_000;
    produit.items = vec![
        feed_item(
            "fi1",
            "Pilotage de projet : ce qui fait vraiment gagner du temps",
            "https://example.org/veille/pilotage-projet",
            "Une synthèse des pratiques de pilotage : rituels courts, indicateurs vivants et décisions tracées. Les équipes qui partagent un tableau de bord unique réduisent de 30 % le temps passé à faire le point.",
            "24 nov. 2026",
            Curation::Retenu,
            2,
            "À reprendre dans la note de cadrage du pilote.",
            30,
        ),
        feed_item(
            "fi2",
            "Concevoir une timeline lisible : 7 règles concrètes",
            "https://example.org/veille/timeline-lisible",
            "Zoom, défilement horizontal, antériorités explicites et repère du jour : les points qui font la différence entre un planning utile et un mur de barres.",
            "22 nov. 2026",
            Curation::AExplorer,
            1,
            "Comparer avec notre Gantt.",
            54,
        ),
        feed_item(
            "fi3",
            "Le liquid glass arrive dans les interfaces de gestion",
            "https://example.org/veille/liquid-glass",
            "Transparences douces, profondeur et couleurs pastel : une esthétique qui reste lisible quand les contrastes sont maîtrisés.",
            "20 nov. 2026",
            Curation::AQualifier,
            0,
            "",
            78,
        ),
        feed_item(
            "fi4",
            "Pourquoi les équipes abandonnent leur outil de suivi",
            "https://example.org/veille/abandon-outil",
            "Trop de champs obligatoires, pas de vue d'ensemble, saisie dupliquée : trois causes récurrentes d'abandon.",
            "18 nov. 2026",
            Curation::Ecarte,
            0,
            "Déjà couvert par les entretiens.",
            120,
        ),
    ];
    let mut tech = Feed::new("Tech & IA", "https://blog.rust-lang.org/feed.xml", "Technologie");
    tech.id = "fl-tech".into();
    tech.last_sync = now_ms() - 86_400_000;
    tech.items = vec![
        feed_item(
            "fi5",
            "Rust 2026 : des builds plus rapides pour les applications de bureau",
            "https://example.org/tech/rust-builds",
            "Les améliorations du compilateur réduisent le temps de compilation des interfaces natives, avec un impact direct sur les itérations.",
            "23 nov. 2026",
            Curation::Retenu,
            1,
            "Utile pour la chaîne de publication.",
            42,
        ),
        feed_item(
            "fi6",
            "RSS, toujours le meilleur socle pour une veille maîtrisée",
            "https://example.org/tech/rss-veille",
            "Les flux RSS restent le format le plus stable pour collecter la veille sans dépendre d'un algorithme de plateforme.",
            "19 nov. 2026",
            Curation::AExplorer,
            2,
            "Base de la méthode de curation.",
            96,
        ),
    ];
    let mut design = Feed::new("Design système", "https://www.smashingmagazine.com/feed/", "Design");
    design.id = "fl-design".into();
    design.last_sync = now_ms() - 172_800_000;
    design.items = vec![feed_item(
        "fi7",
        "Couleurs pastel : garder un contraste accessible",
        "https://example.org/design/pastel-contraste",
        "Des palettes douces peuvent rester accessibles si le texte garde un écart de luminance suffisant avec le fond.",
        "17 nov. 2026",
        Curation::AQualifier,
        0,
        "",
        150,
    )];
    vec![produit, tech, design]
}

pub fn seed_crm_clients() -> Vec<CrmClient> {
    vec![
        CrmClient { id: "c1".into(), name: "Atelier Nova".into(), contact: "Claire Roussel".into(), email: "claire@atelier-nova.fr".into(), phone: "01 84 22 10 40".into(), city: "Lyon".into(), segment: "Agence".into(), color: "#d8d3f0".into() },
        CrmClient { id: "c2".into(), name: "Groupe Méridian".into(), contact: "Thomas Vasseur".into(), email: "t.vasseur@meridian.fr".into(), phone: "01 44 08 72 15".into(), city: "Paris".into(), segment: "Grand compte".into(), color: "#d5e2f2".into() },
        CrmClient { id: "c3".into(), name: "Studio Lumen".into(), contact: "Inès Belkacem".into(), email: "ines@studio-lumen.fr".into(), phone: "05 56 31 88 02".into(), city: "Bordeaux".into(), segment: "Studio".into(), color: "#f2d7e2".into() },
        CrmClient { id: "c4".into(), name: "Coopérative Horizon".into(), contact: "Pauline Girard".into(), email: "p.girard@horizon.coop".into(), phone: "02 40 12 55 31".into(), city: "Nantes".into(), segment: "Coopérative".into(), color: "#cfe3d4".into() },
        CrmClient { id: "c5".into(), name: "Maison Vertu".into(), contact: "Antoine Delmas".into(), email: "a.delmas@maisonvertu.fr".into(), phone: "04 78 90 12 06".into(), city: "Lyon".into(), segment: "PME".into(), color: "#f2d6c1".into() },
    ]
}

pub fn seed_crm_products() -> Vec<CrmProduct> {
    vec![
        CrmProduct { id: "pr1".into(), name: "Licence Projet Plus — Équipe".into(), category: "Logiciel".into(), price: 4900.0, unit: "an".into(), description: "Jusqu'à 15 utilisateurs, Kanban, Gantt, documents et tableaux.".into() },
        CrmProduct { id: "pr2".into(), name: "Licence Risk Plus — Équipe".into(), category: "Logiciel".into(), price: 3600.0, unit: "an".into(), description: "Cartographie des risques, plans d'action et suivi des contrôles.".into() },
        CrmProduct { id: "pr3".into(), name: "Accompagnement au déploiement".into(), category: "Service".into(), price: 7500.0, unit: "forfait".into(), description: "Paramétrage, migration des données et deux ateliers de lancement.".into() },
        CrmProduct { id: "pr4".into(), name: "Formation Kanban & Gantt".into(), category: "Formation".into(), price: 1800.0, unit: "session".into(), description: "Une journée pour six personnes, supports et exercices inclus.".into() },
        CrmProduct { id: "pr5".into(), name: "Audit de processus projet".into(), category: "Conseil".into(), price: 4200.0, unit: "forfait".into(), description: "Diagnostic des pratiques, recommandations et feuille de route.".into() },
        CrmProduct { id: "pr6".into(), name: "Support prioritaire".into(), category: "Service".into(), price: 1200.0, unit: "an".into(), description: "Réponse en quatre heures ouvrées et revue trimestrielle.".into() },
    ]
}

pub fn seed_crm_quotes() -> Vec<CrmQuote> {
    let line = |id: &str, product: &str, label: &str, qty: i64, price: f64, discount: f64| QuoteLine {
        id: id.into(),
        product_id: product.into(),
        label: label.into(),
        qty,
        unit_price: price,
        discount,
    };
    vec![
        CrmQuote {
            id: "q1".into(),
            number: "GP-2026-041".into(),
            client_id: "c2".into(),
            title: "Déploiement Projet Plus — 15 utilisateurs".into(),
            status: QuoteStatus::Accepted,
            date: "2026-11-06".into(),
            valid_until: "2026-12-06".into(),
            notes: "Formation incluse la première semaine de décembre.".into(),
            lines: vec![
                line("ql1", "pr1", "Licence Projet Plus — Équipe", 1, 4900.0, 0.0),
                line("ql2", "pr3", "Accompagnement au déploiement", 1, 7500.0, 10.0),
                line("ql3", "pr4", "Formation Kanban & Gantt", 2, 1800.0, 0.0),
            ],
        },
        CrmQuote {
            id: "q2".into(),
            number: "GP-2026-042".into(),
            client_id: "c1".into(),
            title: "Projet Plus + Risk Plus pour l'agence".into(),
            status: QuoteStatus::Sent,
            date: "2026-11-19".into(),
            valid_until: "2026-12-19".into(),
            notes: "Deux environnements séparés, facturation annuelle.".into(),
            lines: vec![
                line("ql4", "pr1", "Licence Projet Plus — Équipe", 1, 4900.0, 5.0),
                line("ql5", "pr2", "Licence Risk Plus — Équipe", 1, 3600.0, 0.0),
            ],
        },
        CrmQuote {
            id: "q3".into(),
            number: "GP-2026-043".into(),
            client_id: "c3".into(),
            title: "Audit et formation pour Studio Lumen".into(),
            status: QuoteStatus::Draft,
            date: "2026-11-25".into(),
            valid_until: "2026-12-25".into(),
            notes: "À compléter avec le périmètre des ateliers.".into(),
            lines: vec![
                line("ql6", "pr5", "Audit de processus projet", 1, 4200.0, 0.0),
                line("ql7", "pr4", "Formation Kanban & Gantt", 1, 1800.0, 15.0),
            ],
        },
    ]
}

pub fn seed_workspace() -> Workspace {
    let mut tasks = vec![
        t("t1", "Cadrage du projet et objectifs", Status::Done, Priority::Haute, "u1", "Produit", "2026-11-02", "2026-11-06", 100, 4200, &[], "Périmètre validé avec la direction : Kanban, Gantt, pages, bases de données et graphiques."),
        t("t2", "Ateliers besoins utilisateurs", Status::Done, Priority::Moyenne, "u1", "Recherche", "2026-11-04", "2026-11-10", 100, 3600, &["t1"], "12 entretiens, 3 parcours clés identifiés."),
        t("t3", "MVP du tableau Kanban", Status::Done, Priority::Haute, "u3", "Développement", "2026-11-09", "2026-11-18", 100, 9800, &["t1"], "Colonnes, glisser-déposer et filtres livrés."),
        t("t4", "Design system et composants", Status::Doing, Priority::Haute, "u2", "Design", "2026-11-12", "2026-11-25", 72, 8400, &["t2"], "Tokens de couleur, typographie et états des composants."),
        t("t5", "Éditeur de pages et modèles", Status::Doing, Priority::Haute, "u4", "Produit", "2026-11-16", "2026-11-28", 58, 11200, &["t2"], "Édition riche, autosauvegarde et insertion de blocs."),
        t("t6", "Base de données et formules", Status::Doing, Priority::Urgente, "u6", "Développement", "2026-11-18", "2026-12-01", 44, 12600, &["t3"], "Colonnes calculées, agrégats et filtres."),
        t("t7", "Timeline et antériorités", Status::Doing, Priority::Moyenne, "u3", "Produit", "2026-11-23", "2026-12-04", 26, 10400, &["t4"], "Glisser les barres, gérer les dépendances et le chemin critique."),
        t("t8", "Graphiques de suivi de projet", Status::Todo, Priority::Moyenne, "u6", "Produit", "2026-11-26", "2026-12-08", 12, 7200, &["t6"], "Barres, lignes et donut alimentés par la base."),
        t("t9", "Tests utilisateurs du pilote", Status::Todo, Priority::Haute, "u1", "Recherche", "2026-12-01", "2026-12-09", 0, 5400, &["t5", "t6"], "8 sessions filmées, grille d'observation partagée."),
        t("t10", "Corrections UX prioritaires", Status::Backlog, Priority::Moyenne, "u2", "Design", "2026-12-08", "2026-12-14", 0, 6800, &["t9"], "Traiter les frictions relevées pendant les tests."),
        t("t11", "Documentation et centre d'aide", Status::Backlog, Priority::Basse, "u5", "Marketing", "2026-12-03", "2026-12-11", 20, 3200, &["t5"], "Guides courts par usage et FAQ."),
        t("t12", "Migration des données clients", Status::Todo, Priority::Haute, "u4", "Ops", "2026-11-30", "2026-12-07", 30, 7600, &["t1"], "Importer les projets et tâches depuis les tableurs existants."),
        t("t13", "Formation de l'équipe pilote", Status::Backlog, Priority::Basse, "u5", "Ops", "2026-12-14", "2026-12-17", 0, 2600, &["t11"], "Deux ateliers de 45 minutes et un mémo d'une page."),
        t("t14", "Lancement du pilote", Status::Todo, Priority::Urgente, "u1", "Produit", "2026-12-17", "2026-12-20", 0, 4800, &["t9", "t10", "t12"], "Ouverture à trois équipes, suivi quotidien la première semaine."),
        t("t15", "Rétrospective et suite", Status::Backlog, Priority::Moyenne, "u1", "Produit", "2026-12-21", "2026-12-22", 0, 1800, &["t14"], "Bilan du pilote, métriques et backlog de la prochaine version."),
    ];
    // Documents rattachés aux étapes, et passerelles vers Gestion Plus.
    // The original records client/product/quote ids on nine seed tasks
    // (workspace-data.ts:893-903).
    let seed_links: [(&str, &str, &str, &str); 9] = [
        ("t1", "c2", "pr1", "q1"),
        ("t3", "c2", "pr1", "q1"),
        ("t4", "c1", "pr2", "q2"),
        ("t5", "c2", "pr3", "q1"),
        ("t6", "c1", "pr1", "q2"),
        ("t8", "c2", "pr1", ""),
        ("t9", "c1", "pr4", "q2"),
        ("t12", "c3", "pr5", "q3"),
        ("t14", "c2", "pr3", "q1"),
    ];
    for (id, client, product, quote) in seed_links {
        if let Some(task) = tasks.iter_mut().find(|x| x.id == id) {
            task.client_id = client.into();
            task.product_id = product.into();
            task.quote_id = quote.into();
        }
    }
    if let Some(task) = tasks.iter_mut().find(|x| x.id == "t4") {
        task.attachments = vec![
            Attachment { kind: AttachKind::Page, id: "p2".into() },
            Attachment { kind: AttachKind::Deck, id: "d-main".into() },
        ];
        task.gp = GpLink { client: "Atelier Nova".into(), produit: "Licence Risk Plus — Équipe".into(), devis: "GP-2026-042".into(), url: "https://gestionplus.local/devis/GP-2026-042".into() };
    }
    if let Some(task) = tasks.iter_mut().find(|x| x.id == "t5") {
        task.attachments = vec![Attachment { kind: AttachKind::Page, id: "p1".into() }, Attachment { kind: AttachKind::Grid, id: "g-budget".into() }];
    }
    if let Some(task) = tasks.iter_mut().find(|x| x.id == "t6") {
        task.attachments = vec![Attachment { kind: AttachKind::Grid, id: "g-budget".into() }];
        task.gp = GpLink { client: "Atelier Nova".into(), produit: "Licence Projet Plus — Équipe".into(), devis: "GP-2026-042".into(), url: String::new() };
    }
    if let Some(task) = tasks.iter_mut().find(|x| x.id == "t9") {
        task.attachments = vec![Attachment { kind: AttachKind::Page, id: "p4".into() }];
    }
    let pages = vec![
        Page {
            id: "p1".into(),
            title: "Bienvenue dans Projet Plus".into(),
            emoji: "👋".into(),
            updated_at: now_ms() - 1440000,
            body: "# Un espace simple pour vos projets\nCe projet rassemble tableaux, plannings, pages et données au même endroit. Tout se modifie directement.\n\n- Commencez par le tableau Kanban pour voir ce qui avance.\n- Ouvrez la timeline pour vérifier les dépendances et les échéances.\n- Utilisez les formules pour calculer vos coûts.\n\n> Astuce : les modifications sont enregistrées automatiquement sur cet ordinateur.\n\n## Ce que contient cet espace\nLe projet « Lancement Projet Plus » est un exemple complet : 15 tâches, 6 personnes, un budget et un planning.\n\n## Prochaines étapes\n- [x] Créer le tableau Kanban\n- [x] Planifier la timeline\n- [ ] Ajouter les formules de budget\n- [ ] Partager l'espace avec l'équipe".into(),
        },
        Page {
            id: "p2".into(),
            title: "Roadmap 2026".into(),
            emoji: "🧭".into(),
            updated_at: now_ms() - 18000000,
            body: "# Roadmap produit\nUne année en trois temps, du socle collaboratif aux automatisations avancées.\n\n## T1 — Socle\n- Pages et documents avec mise en forme\n- Tableaux Kanban et vues filtrées\n- Partage d'un espace et rôles simples\n\n## T2 — Pilotage\n- Timeline Gantt et antériorités\n- Bases de données et colonnes calculées\n- Graphiques de suivi\n\n## T3 — Automatisation\n- Modèles de projets et duplication\n- Rappels et résumés hebdomadaires\n- Connexions avec les outils de l'équipe\n\n> Notre cap : un outil qu'on comprend en cinq minutes et qu'on garde longtemps.".into(),
        },
        Page {
            id: "p3".into(),
            title: "Lancement Projet Plus".into(),
            emoji: "🚀".into(),
            updated_at: now_ms() - 936000,
            body: "# Objectif du lancement\nOuvrir l'application à trois équipes pilotes avant la fin de l'année, avec un parcours complet : cadrage, planification, exécution et bilan.\n\n## Périmètre du pilote\n- [x] Définir les profils et les rôles\n- [x] Préparer la migration des données\n- [ ] Former les référents\n- [ ] Mettre en place le suivi hebdomadaire\n\n## Indicateurs de réussite\n- Projets créés : 12\n- Tâches terminées : 70 %\n- Satisfaction : plus de 8/10\n\n## Risques identifiés\n- Migration plus longue que prévu sur les gros volumes.\n- Adoption inégale entre les équipes.\n- Charge de l'équipe support la première semaine.".into(),
        },
        Page {
            id: "p4".into(),
            title: "Compte-rendu — réunion du 24 nov.".into(),
            emoji: "📝".into(),
            updated_at: now_ms() - 180000000,
            body: "# Réunion de suivi\nPrésents : Camille, Yanis, Léa, Maxime, Sofia, Noah.\n\n## Décisions\n- La timeline sera livrée en deux temps : affichage, puis glisser-déposer.\n- On garde deux formules de démonstration : coût restant et alerte d'avancement.\n- Les tests utilisateurs sont confirmés la semaine du 1er décembre.\n\n## Actions\n- [x] Préparer le prototype de la timeline\n- [ ] Relire le parcours de migration\n- [ ] Envoyer les invitations aux équipes pilotes\n\n> On ne rajoute rien avant le pilote. On rend ce qui existe évident à utiliser.".into(),
        },
    ];
    let mut deck = Deck::new("Lancement Projet Plus");
    deck.id = "d-main".into();
    deck.theme = "brume".into();
    deck.slides = vec![
        Slide { id: "s1".into(), layout: "cover".into(), title: "Projet Plus".into(), body: "Concevoir, tester et lancer la première version avec trois équipes pilotes.".into(), notes: "Présenter en 8 minutes. Poser le contexte, montrer le planning, conclure sur les indicateurs.".into() },
        Slide { id: "s2".into(), layout: "section".into(), title: "Le contexte".into(), body: "Pourquoi ce projet, et ce qu'il change pour les équipes.".into(), notes: "Changer de partie avec N ou les flèches.".into() },
        Slide { id: "s3".into(), layout: "bullets".into(), title: "Le problème".into(), body: "Les projets vivent dans des fichiers séparés.\nLe suivi demande trois outils et deux réunions.\nLes décisions ne laissent aucune trace.".into(), notes: "Insister sur le coût du suivi manuel.".into() },
        Slide { id: "s4".into(), layout: "twoCols".into(), title: "Notre réponse".into(), body: "Un espace unique : Kanban, Gantt, pages et données.\nTout se modifie directement, sans formation.".into(), notes: "Faire le lien avec l'existant.".into() },
        Slide { id: "s5".into(), layout: "metric".into(), title: "8 min".into(), body: "Pour cadrer un projet et partager son planning.".into(), notes: "Le chiffre vient de 12 entretiens.".into() },
        Slide { id: "s6".into(), layout: "quote".into(), title: "« On rend ce qui existe évident à utiliser. »".into(), body: "Camille Durand, cheffe de projet".into(), notes: "Laisser un silence après la citation.".into() },
        Slide { id: "s7".into(), layout: "bullets".into(), title: "Prochaines étapes".into(), body: "Former les référents des trois équipes.\nLancer le pilote le 17 décembre.\nFaire un bilan et décider de la suite.".into(), notes: "Conclure sur une demande claire : valider le pilote.".into() },
    ];
    deck.selected_slide_id = "s1".into();
    let mut pitch = Deck::new("Modèle — Pitch en 5 minutes");
    pitch.id = "d-pitch".into();
    pitch.theme = "nuit".into();
    pitch.slides = vec![
        Slide { id: "s8".into(), layout: "cover".into(), title: "Pitch produit".into(), body: "Une présentation à personnaliser en cinq minutes.".into(), notes: String::new() },
        Slide { id: "s9".into(), layout: "bullets".into(), title: "Le constat".into(), body: "Vos outils sont dispersés.\nVos décisions se perdent.".into(), notes: String::new() },
        Slide { id: "s10".into(), layout: "metric".into(), title: "3×".into(), body: "moins de temps passé à faire le point.".into(), notes: String::new() },
        Slide { id: "s11".into(), layout: "quote".into(), title: "« Simple à prendre en main, solide sur la durée. »".into(), body: "L'équipe produit".into(), notes: String::new() },
    ];
    pitch.selected_slide_id = "s8".into();
    let mut budget = crate::grid::seed_workbook();
    budget.id = "g-budget".into();
    let mut pilotage = crate::grid::GridBook::new("Pilotage du portefeuille");
    pilotage.id = "g-pilotage".into();
    {
        let s = pilotage.sheet_mut();
        s.name = "Synthèse".into();
        s.set(0, 0, "Portefeuille · décembre 2026");
        s.set_style(0, 0, crate::grid::CellStyle::title());
        for (c, label) in ["Projet", "Avancement", "Budget", "Consommé"].iter().enumerate() {
            s.set(2, c as u16, *label);
            s.set_style(2, c as u16, crate::grid::CellStyle::header());
        }
        let rows = [
            ("Lancement Projet Plus", 0.52, 99600.0, 42176.0),
            ("Refonte du site", 0.78, 64000.0, 51000.0),
            ("Application mobile", 0.31, 79000.0, 23800.0),
        ];
        for (i, (name, progress, budget, used)) in rows.iter().enumerate() {
            let r = i as u16 + 3;
            s.set(r, 0, *name);
            s.set(r, 1, format!("{}", progress));
            s.set_style(r, 1, crate::grid::CellStyle { format: crate::grid::NumFormat::Percent, ..Default::default() });
            s.set(r, 2, format!("{}", budget));
            s.set(r, 3, format!("{}", used));
            s.set_style(r, 2, crate::grid::CellStyle { format: crate::grid::NumFormat::Currency, ..Default::default() });
            s.set_style(r, 3, crate::grid::CellStyle { format: crate::grid::NumFormat::Currency, ..Default::default() });
        }
        s.set(6, 0, "TOTAL");
        s.set(6, 1, "=SUM(B4:B6)");
        s.set(6, 2, "=SUM(C4:C6)");
        s.set(6, 3, "=SUM(D4:D6)");
        for c in 0..4 {
            s.set_style(6, c, crate::grid::CellStyle::total());
        }
        s.widths.insert(0, 70.0);
    }
    Workspace {
        project_name: "Lancement Projet Plus".into(),
        accent: PROJECT_ACCENTS[0].to_string(),
        project_description: "Concevoir, tester et lancer la première version de Projet Plus avec trois équipes pilotes.".into(),
        manager_id: "u1".into(),
        client_name: "Atelier Horizon".into(),
        reference: "PRJ-2026-014".into(),
        gp_url: "https://gestionplus.local".into(),
        tasks,
        pages,
        formulas: vec![
            Formula { id: "f1".into(), name: "Coût restant".into(), expression: "Budget * (1 - Avancement / 100)".into(), format: "currency".into() },
            Formula { id: "f2".into(), name: "Alerte".into(), expression: "IF(Statut == \"Terminé\", \"OK\", IF(Avancement < 40, \"À risque\", \"Sous contrôle\"))".into(), format: "text".into() },
        ],
        selected_page_id: "p1".into(),
        decks: vec![deck, pitch],
        selected_deck_id: "d-main".into(),
        feeds: seed_feeds(),
        watch_objective: "Repérer les pratiques de pilotage, d'interface et d'accessibilité qui peuvent améliorer Projet Plus.".into(),
        watch_cadence: "Un passage de 20 minutes chaque mardi, tri des flux puis qualification des nouveautés.".into(),
        selected_feed_id: "fl-produit".into(),
        selected_grid_id: budget.id.clone(),
        gridbooks: vec![budget, pilotage],
        clients: seed_crm_clients(),
        products: seed_crm_products(),
        quotes: seed_crm_quotes(),
    }
}

pub fn blank_workspace(title: &str) -> Workspace {
    let mut page = Page {
        id: "p1".into(),
        title: "Bienvenue dans votre projet".into(),
        emoji: "📄".into(),
        updated_at: now_ms(),
        body: "# Votre nouveau projet\nCe document est votre espace de travail. Écrivez comme dans un traitement de texte : titres, listes et checklists sont disponibles.\n\n## Pour bien démarrer\n- [ ] Décrire l'objectif du projet\n- [ ] Créer les premières tâches dans le Kanban\n- [ ] Planifier les dates et antériorités dans le Gantt\n- [ ] Ajouter un budget et une formule de calcul\n\n> Tout est enregistré automatiquement sur cet ordinateur. Aucun compte n'est nécessaire.".into(),
    };
    page.updated_at = now_ms();
    let deck = Deck::new(&format!("Présentation de {title}"));
    let mut veille = Feed::new("Veille du projet", "", "Projet");
    veille.id = "fl-projet".into();
    let mut grid = crate::grid::GridBook::new(&format!("Budget de {title}"));
    grid.id = "g-blank".into();
    grid.sheet_mut().name = "Feuille 1".into();
    Workspace {
        project_name: title.into(),
        accent: PROJECT_ACCENTS[1].to_string(),
        project_description: "Décrivez l'objectif de votre projet en quelques mots.".into(),
        manager_id: "u1".into(),
        client_name: String::new(),
        reference: String::new(),
        gp_url: "https://gestionplus.local".into(),
        tasks: vec![],
        pages: vec![page],
        formulas: vec![],
        selected_page_id: "p1".into(),
        selected_deck_id: deck.id.clone(),
        decks: vec![deck],
        feeds: vec![veille],
        watch_objective: "Décrivez ce que vous voulez surveiller pour ce projet.".into(),
        watch_cadence: "Choisissez un rendez-vous fixe : un passage court, régulier, suffit.".into(),
        selected_feed_id: "fl-projet".into(),
        selected_grid_id: grid.id.clone(),
        gridbooks: vec![grid],
        clients: vec![],
        products: vec![],
        quotes: vec![],
    }
}

// --- modèles de documents ------------------------------------------------------

pub struct DocTemplate {
    pub name: &'static str,
    pub emoji: &'static str,
    pub description: &'static str,
    pub body: &'static str,
}

pub fn doc_templates() -> Vec<DocTemplate> {
    vec![
        DocTemplate {
            name: "Note de cadrage",
            emoji: "🧭",
            description: "Objectif, périmètre, acteurs et critères de réussite.",
            body: r#"# Note de cadrage

## Le besoin
Décrivez en trois phrases le problème à résoudre et pour qui.

## Objectif du projet
- Résultat attendu :
- Bénéfice pour l'équipe :
- Ce que nous ne ferons pas :

## Périmètre
- [ ] Inclus :
- [ ] Exclu :

## Acteurs
| Rôle | Personne | Responsabilité |
|---|---|---|
| Responsable projet | | Décide et arbitre |
| Référent métier | | Valide les besoins |
| Équipe | | Réalise et teste |

## Critères de réussite
- Un indicateur mesurable :
- Une échéance :
- Une condition de satisfaction :

## Risques et parades
> Risque principal :
> Parade proposée :

## Prochaines étapes
- [ ] Valider le cadrage
- [ ] Planifier les premières tâches
- [ ] Partager la note avec l'équipe
"#,
        },
        DocTemplate {
            name: "Cahier des charges",
            emoji: "📘",
            description: "Le contrat fonctionnel : besoins, règles et livrables.",
            body: r#"# Cahier des charges

## Contexte
Qui utilise l'outil, dans quel cadre, et pourquoi maintenant ?

## Besoins fonctionnels
### Besoin 1 — nom
- Description :
- Règle de gestion :
- Priorité : Haute / Moyenne / Basse

### Besoin 2 — nom
- Description :
- Règle de gestion :
- Priorité :

## Contraintes
- Techniques :
- Délais :
- Budget :
- Sécurité et données personnelles :

## Livrables attendus
- [ ] Version utilisable
- [ ] Documentation
- [ ] Jeu de données de démonstration
- [ ] Recette et procès-verbal de validation

## Critères d'acceptation
1. Le besoin est couvert et testé.
2. Les données restent accessibles et exportables.
3. Aucun blocage connu ne subsiste.

> Toute évolution de périmètre fait l'objet d'un avenant écrit.
"#,
        },
        DocTemplate {
            name: "Compte-rendu de réunion",
            emoji: "🗒️",
            description: "Décisions, actions et prochaine échéance.",
            body: r#"# Compte-rendu — réunion du

Présents :
Absents :

## Ordre du jour
1.
2.
3.

## Points discutés
### Sujet 1
- Ce qui a été dit :
- Point de vigilance :

### Sujet 2
- Ce qui a été dit :
- Point de vigilance :

## Décisions
- Décision 1 :
- Décision 2 :

## Actions
| Action | Responsable | Échéance |
|---|---|---|
| | | |
| | | |

## Prochaine réunion
> Date :
> Ordre du jour prévisionnel :
"#,
        },
        DocTemplate {
            name: "Spécifications fonctionnelles",
            emoji: "⚙️",
            description: "Écrans, règles et cas limites à couvrir.",
            body: r#"# Spécifications fonctionnelles

## Parcours utilisateur
1. L'utilisateur ouvre…
2. Il choisit…
3. Le système enregistre…

## Écran principal
- Champs :
- Actions :
- États vides :
- États d'erreur :

## Règles de calcul
| Donnée | Règle | Exemple |
|---|---|---|
| Avancement | moyenne des tâches | 37 % |
| Budget consommé | budget × avancement | 42 176 € |

## Cas limites
- Que se passe-t-il si le champ est vide ?
- Que se passe-t-il si deux personnes modifient la même fiche ?
- Que se passe-t-il hors connexion ?

## Critères de recette
- [ ] Cas nominal
- [ ] Cas d'erreur
- [ ] Données absentes
- [ ] Reprise après fermeture
"#,
        },
        DocTemplate {
            name: "Plan de lancement",
            emoji: "🚀",
            description: "Phases, jalons, communication et support.",
            body: r#"# Plan de lancement

## Objectif
Donner une date, un périmètre et un public au lancement.

## Phases
### T-3 semaines — Préparation
- [ ] Figer le périmètre
- [ ] Former les référents
- [ ] Préparer les données

### T-1 semaine — Répétition
- [ ] Tester le parcours complet
- [ ] Vérifier les sauvegardes
- [ ] Préparer les messages

### Jour J — Ouverture
- [ ] Ouvrir aux premiers utilisateurs
- [ ] Surveiller les erreurs
- [ ] Répondre aux questions

## Communication
| Public | Message | Canal | Date |
|---|---|---|---|
| Équipe | | | |
| Direction | | | |

## Plan de secours
> En cas de blocage : revenir à la version précédente, prévenir les utilisateurs et ouvrir un suivi.

## Bilan
- Ce qui a fonctionné :
- Ce qui doit être corrigé :
"#,
        },
        DocTemplate {
            name: "Rapport d'avancement",
            emoji: "📈",
            description: "Où en est le projet, et qu'est-ce qui bloque ?",
            body: r#"# Rapport d'avancement — semaine du

## Indicateurs
- Avancement global : %
- Tâches terminées : /
- Budget consommé : €
- Points d'attention :

## Ce qui a avancé
-
-

## Ce qui bloque
| Sujet | Impact | Décision attendue |
|---|---|---|
| | | |

## Décisions de la semaine
-
-

## Priorités de la semaine prochaine
- [ ]
- [ ]

> Un rapport court et daté vaut mieux qu'un rapport parfait jamais publié.
"#,
        },
        DocTemplate {
            name: "Registre des risques",
            emoji: "⚠️",
            description: "Identifier, évaluer et suivre les risques.",
            body: r#"# Registre des risques

| Risque | Probabilité | Impact | Parade | Responsable | État |
|---|---|---|---|---|---|
| | Faible / Moyenne / Haute | Faible / Moyen / Fort | | | Ouvert |
| | | | | | |

## Échelle utilisée
- Probabilité : faible, moyenne, haute.
- Impact : faible, moyen, fort.
- Criticité : probabilité × impact.

## Risques clos
- Risque :
  - Ce qui l'a neutralisé :
"#,
        },
        DocTemplate {
            name: "Charte d'équipe",
            emoji: "🤝",
            description: "Comment l'équipe travaille et décide ensemble.",
            body: r#"# Charte d'équipe

## Notre intention
Une phrase simple sur la façon dont nous voulons travailler.

## Rituels
| Rituel | Quand | Durée | Objectif |
|---|---|---|---|
| Point d'équipe | Lundi 9 h | 20 min | Aligner la semaine |
| Revue | Jeudi 16 h | 45 min | Montrer et décider |

## Nos règles
- Une décision se prend avec la personne qui porte le sujet.
- Un désaccord se tranche en 24 h, pas en réunion de plus.
- On écrit ce qui est décidé, au même endroit.

## Communication
- Urgent : messagerie, réponse sous 2 h.
- Normal : commentaire ou tâche, réponse sous 24 h.
- Pas de réunion sans ordre du jour.

## Entraide
> Si une tâche bloque plus d'une journée, on demande de l'aide plutôt que de la garder.
"#,
        },
        DocTemplate {
            name: "Procédure interne",
            emoji: "📋",
            description: "Étapes reproductibles, contrôles et contacts.",
            body: r#"# Procédure — nom de la procédure

## Objectif
À quoi sert cette procédure, et quand doit-on l'appliquer ?

## Prérequis
- Accès nécessaire :
- Documents à préparer :
- Personne à prévenir :

## Étapes
1. Ouvrir…
2. Vérifier…
3. Enregistrer…
4. Contrôler…

## Points de contrôle
- [ ] Les données sont complètes.
- [ ] La sauvegarde existe.
- [ ] La personne concernée est prévenue.

## En cas de problème
> Contacter :
> Solution de repli :

## Historique
| Date | Auteur | Modification |
|---|---|---|
| | | |
"#,
        },
        DocTemplate {
            name: "Journal des décisions",
            emoji: "🧾",
            description: "Garder la trace des choix et de leurs raisons.",
            body: r#"# Journal des décisions

## Décision 1 — intitulé
- Date :
- Décideur :
- Contexte :
- Options envisagées :
  1.
  2.
- Décision retenue :
- Conséquences :
- À revoir le :

## Décision 2 — intitulé
- Date :
- Décideur :
- Contexte :
- Décision retenue :
- Conséquences :

> Une décision sans raison écrite sera rouverte dans six mois.
"#,
        },
        DocTemplate {
            name: "Rétrospective",
            emoji: "🔁",
            description: "Ce qui a marché, ce qui a résisté, ce qu'on change.",
            body: r#"# Rétrospective — période

## Ce qui a bien fonctionné
-
-

## Ce qui a résisté
-
-

## Ce que nous avons appris
-
-

## Ce que nous changeons
| Changement | Responsable | À partir de |
|---|---|---|
| | | |

## Une action pour la prochaine période
- [ ]

> Une seule action tenue vaut mieux que cinq intentions.
"#,
        },
        DocTemplate {
            name: "Note de service",
            emoji: "📣",
            description: "Une annonce courte, claire et datée.",
            body: r#"# Note de service

**À l'attention de :**
**Date :**
**Objet :**

## L'information
Le message en trois phrases maximum : ce qui change, pour qui, à partir de quand.

## Ce que cela implique
- Pour l'équipe :
- Pour les outils :
- Pour les délais :

## Ce que vous devez faire
1.
2.

**Contact pour les questions :**

> Merci de lire cette note avant le .
"#,
        },
    ]
}

pub struct DeckTemplate {
    pub name: &'static str,
    pub description: &'static str,
    pub theme: &'static str,
    pub slides: Vec<(&'static str, &'static str, &'static str)>,
}

pub fn deck_templates() -> Vec<DeckTemplate> {
    vec![
        DeckTemplate {
            name: "Pitch investisseur",
            description: "Problème, solution, marché, traction et demande.",
            theme: "nuit",
            slides: vec![
                ("cover", "Projet Plus", "Piloter les projets sans disperser les équipes."),
                ("bullets", "Le problème", "Les projets vivent dans des fichiers séparés.\nLe suivi demande trois outils et deux réunions.\nLes décisions ne laissent aucune trace."),
                ("twoCols", "Notre réponse", "Un espace unique : Kanban, Gantt, documents et données.\nTout se modifie directement, sans formation."),
                ("metric", "3×", "moins de temps passé à faire le point chaque semaine."),
                ("bullets", "Le marché", "Toutes les équipes projet de 3 à 30 personnes.\nUn besoin qui grandit avec la taille de l'entreprise."),
                ("quote", "« On rend ce qui existe évident à utiliser. »", "L'équipe produit"),
                ("bullets", "Notre demande", "Un pilote de trois équipes.\nUn accompagnement de dix jours.\nUn retour à six mois."),
            ],
        },
        DeckTemplate {
            name: "Lancement produit",
            description: "Contexte, bénéfices, parcours et prochaines étapes.",
            theme: "aube",
            slides: vec![
                ("cover", "Nouvelle version", "Ce qui change, pour qui, et à partir de quand."),
                ("section", "Le contexte", "Pourquoi cette version arrive maintenant."),
                ("bullets", "Les bénéfices", "Une vue d'ensemble enfin lisible.\nDes documents reliés aux étapes.\nUn suivi de projet qui se met à jour."),
                ("twoCols", "Le parcours", "Ouvrir le projet.\nPlanifier dans le Gantt.\nSuivre dans le Kanban.\nPartager le tableau de bord."),
                ("image", "Un avant / après", "Montrez le tableau de bord avant, puis après la mise à jour."),
                ("bullets", "Prochaines étapes", "Former les référents.\nOuvrir aux trois équipes pilotes.\nFaire un bilan à quatre semaines."),
            ],
        },
        DeckTemplate {
            name: "Bilan de projet",
            description: "Résultats, écarts, décisions et suite.",
            theme: "jardin",
            slides: vec![
                ("cover", "Bilan du projet", "Ce qui a été livré, ce qu'on en retient."),
                ("metric", "37 %", "d'avancement global au moment du bilan."),
                ("bullets", "Ce qui a été livré", "Les fondations et le tableau Kanban.\nLa timeline et les antériorités.\nLes documents et les modèles."),
                ("twoCols", "Les écarts", "Ce qui était prévu.\nCe qui a été réalisé.\nCe qui a été reporté et pourquoi."),
                ("quote", "« Ce qui compte, c'est ce que l'équipe utilise. »", "Le responsable projet"),
                ("bullets", "La suite", "Corriger ce qui bloque.\nRenforcer la formation.\nOuvrir un nouveau cycle."),
            ],
        },
        DeckTemplate {
            name: "Formation express",
            description: "Un parcours en cinq écrans pour prendre en main l'outil.",
            theme: "brume",
            slides: vec![
                ("cover", "Prendre en main Projet Plus", "Quatre gestes pour commencer."),
                ("bullets", "1. Voir l'ensemble", "Le tableau de bord résume l'avancement.\nCliquez sur une échéance pour ouvrir la tâche."),
                ("bullets", "2. Planifier", "Glissez les barres du Gantt.\nReliez les antériorités depuis la fiche."),
                ("bullets", "3. Suivre", "Faites avancer les cartes du Kanban.\nLe pourcentage se règle à 10, 50 ou 90 %."),
                ("bullets", "4. Partager", "Reliez un document à une étape.\nExportez une copie en un clic."),
            ],
        },
        DeckTemplate {
            name: "Comité de pilotage",
            description: "Un point court pour décider, pas pour raconter.",
            theme: "brume",
            slides: vec![
                ("cover", "Comité de pilotage", "Les décisions à prendre aujourd'hui."),
                ("bullets", "Où nous en sommes", "Avancement, budget, échéances.\nLes trois chiffres qui comptent."),
                ("twoCols", "Les points de vigilance", "Ce qui risque de déraper.\nCe qui demande un arbitrage."),
                ("bullets", "Les décisions attendues", "Une décision par ligne.\nUn responsable par décision.\nUne date par décision."),
                ("bullets", "La suite", "Actions et prochain comité."),
            ],
        },
        DeckTemplate {
            name: "Rétrospective d'équipe",
            description: "Célébrer, comprendre, changer une chose.",
            theme: "aube",
            slides: vec![
                ("cover", "Rétrospective", "Une période, trois regards."),
                ("bullets", "Ce qui a marché", "Les réussites à garder.\nLes gestes qui ont aidé."),
                ("bullets", "Ce qui a résisté", "Les frictions.\nLes sujets reportés."),
                ("metric", "1", "changement concret pour la prochaine période."),
                ("quote", "« Une action tenue vaut mieux que cinq intentions. »", "L'équipe"),
            ],
        },
    ]
}

pub fn deck_from_template(t: &DeckTemplate) -> Deck {
    let mut d = Deck::new(t.name);
    d.theme = t.theme.into();
    d.slides = t
        .slides
        .iter()
        .map(|(layout, title, body)| Slide { id: new_id("s"), layout: (*layout).into(), title: (*title).into(), body: (*body).into(), notes: String::new() })
        .collect();
    d.selected_slide_id = d.slides.first().map(|s| s.id.clone()).unwrap_or_default();
    d.updated_at = now_ms();
    d
}

pub struct FormulaPreset {
    pub name: &'static str,
    pub expression: &'static str,
    pub format: &'static str,
    pub description: &'static str,
}

pub fn formula_presets() -> Vec<FormulaPreset> {
    vec![
        FormulaPreset { name: "Coût restant", expression: "Budget * (1 - Avancement / 100)", format: "currency", description: "Ce qu'il reste à dépenser sur la tâche." },
        FormulaPreset { name: "Alerte avancement", expression: "IF(Avancement < 40, \"À risque\", IF(Avancement < 90, \"Sous contrôle\", \"Terminé\"))", format: "text", description: "Une lecture immédiate de l'état." },
        FormulaPreset { name: "Budget consommé", expression: "Budget * Avancement / 100", format: "currency", description: "La part déjà engagée." },
        FormulaPreset { name: "Jours restants", expression: "DAYS(\"2026-12-22\", Fin)", format: "number", description: "Le temps restant avant l'échéance du projet." },
        FormulaPreset { name: "Reste à faire", expression: "100 - Avancement", format: "percent", description: "Le complément d'avancement." },
    ]
}

// --- appearance & install ------------------------------------------------------

#[derive(Clone, Debug)]
pub struct Appearance {
    pub accent: String,
    pub icon: String,
    pub ambiance: String,
    pub glass: f32,
}

impl Default for Appearance {
    fn default() -> Self {
        Appearance { accent: "gestion".into(), icon: "◆".into(), ambiance: "gestion".into(), glass: 0.58 }
    }
}

pub const PERSON_COLORS: [&str; 8] = ["#EBD9CE", "#CFE7D9", "#DCD6F5", "#F4DDC9", "#F5D9E5", "#D7E5F6", "#F7E9C9", "#D9EDEA"];

pub fn new_person(name: &str, role: &str, index: usize) -> Person {
    Person {
        id: new_id("u"),
        name: name.into(),
        role: role.into(),
        initials: initials(name),
        color: PERSON_COLORS[index % PERSON_COLORS.len()].into(),
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum InstallMode {
    Local,
    Server,
    Client,
}

impl InstallMode {
    pub fn key(self) -> &'static str {
        match self {
            InstallMode::Local => "local",
            InstallMode::Server => "server",
            InstallMode::Client => "client",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            InstallMode::Local => "Poste local",
            InstallMode::Server => "Poste serveur",
            InstallMode::Client => "Poste client",
        }
    }
    pub fn from_key(s: &str) -> Self {
        match s {
            "server" => InstallMode::Server,
            "client" => InstallMode::Client,
            _ => InstallMode::Local,
        }
    }
    pub fn description(self) -> &'static str {
        match self {
            InstallMode::Local => "Client et serveur sur cet ordinateur : tout fonctionne sans réseau.",
            InstallMode::Server => "Cet ordinateur héberge la base et la partage sur le réseau local.",
            InstallMode::Client => "Cet ordinateur se connecte au poste serveur pour retrouver le projet.",
        }
    }
}

#[derive(Clone, Debug)]
pub struct Install {
    pub mode: InstallMode,
    pub host: String,
    pub port: u16,
    pub data_dir: String,
    pub server_autostart: bool,
}

impl Default for Install {
    fn default() -> Self {
        Install { mode: InstallMode::Local, host: "127.0.0.1".into(), port: 8749, data_dir: default_data_dir().to_string_lossy().to_string(), server_autostart: true }
    }
}

pub fn app_dir() -> PathBuf {
    let base = std::env::var_os("APPDATA").map(PathBuf::from).unwrap_or_else(|| std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")));
    base.join("ProjetPlusLiquid")
}

pub fn default_data_dir() -> PathBuf {
    app_dir()
}

// --- persistence (a small, robust tab-separated format) -----------------------

fn esc(s: &str) -> String {
    s.replace('\\', "\\\\").replace('\t', "\\t").replace('\n', "\\n").replace('\r', "\\r")
}
fn unesc(s: &str) -> String {
    let mut out = String::new();
    let mut chars = s.chars();
    while let Some(c) = chars.next() {
        if c == '\\' {
            match chars.next() {
                Some('t') => out.push('\t'),
                Some('n') => out.push('\n'),
                Some('r') => out.push('\r'),
                Some('\\') => out.push('\\'),
                Some(x) => out.push(x),
                None => out.push('\\'),
            }
        } else {
            out.push(c);
        }
    }
    out
}

pub fn serialize_workspace(w: &Workspace) -> String {
    let mut s = String::from("PPLUS5\n");
    s.push_str(&format!(
        "PROJECT\t{}\t{}\t{}\t{}\t{}\n",
        esc(&w.project_name),
        esc(&w.project_description),
        esc(&w.manager_id),
        esc(&w.client_name),
        esc(&w.reference)
    ));
    s.push_str(&format!("ACCENT\t{}\n", esc(&w.accent)));
    s.push_str(&format!("GPURL\t{}\n", esc(&w.gp_url)));
    s.push_str(&format!("SELECTED\t{}\t{}\t{}\n", esc(&w.selected_page_id), esc(&w.selected_deck_id), esc(&w.selected_feed_id)));
    s.push_str(&format!("GRIDSEL\t{}\n", esc(&w.selected_grid_id)));
    for t in &w.tasks {
        s.push_str(&format!(
            "TASK\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&t.id), esc(&t.title), t.status.key(), t.priority.label(), esc(&t.assignee), esc(&t.tag),
            esc(&t.start), esc(&t.end), t.progress, t.budget, esc(&t.deps.join(",")), esc(&t.notes)
        ));
        s.push_str(&format!(
            "TASKX\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&t.id), t.updated_at, esc(&t.gp.client), esc(&t.gp.produit), esc(&t.gp.devis), esc(&t.gp.url)
        ));
        for a in &t.attachments {
            s.push_str(&format!("ATTACH\t{}\t{}\t{}\n", esc(&t.id), a.kind.key(), esc(&a.id)));
        }
        if !t.client_id.is_empty() || !t.product_id.is_empty() || !t.quote_id.is_empty() {
            s.push_str(&format!("TASKLINK\t{}\t{}\t{}\t{}\n", esc(&t.id), esc(&t.client_id), esc(&t.product_id), esc(&t.quote_id)));
        }
    }
    for p in &w.pages {
        s.push_str(&format!("PAGE\t{}\t{}\t{}\t{}\t{}\n", esc(&p.id), esc(&p.emoji), p.updated_at, esc(&p.title), esc(&p.body)));
    }
    for f in &w.formulas {
        s.push_str(&format!("FORMULA\t{}\t{}\t{}\t{}\n", esc(&f.id), esc(&f.name), esc(&f.expression), esc(&f.format)));
    }
    for d in &w.decks {
        s.push_str(&format!("DECK\t{}\t{}\t{}\t{}\t{}\t{}\n", esc(&d.id), esc(&d.title), esc(&d.theme), esc(&d.selected_slide_id), d.updated_at, esc(&d.transition)));
        for sl in &d.slides {
            s.push_str(&format!("SLIDE\t{}\t{}\t{}\t{}\t{}\t{}\n", esc(&d.id), esc(&sl.id), esc(&sl.layout), esc(&sl.title), esc(&sl.body), esc(&sl.notes)));
        }
    }
    for b in &w.gridbooks {
        crate::grid::serialize_book(b, &mut s);
    }
    for feed in &w.feeds {
        s.push_str(&format!(
            "FEED\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&feed.id), esc(&feed.title), esc(&feed.url), esc(&feed.category), feed.last_sync, esc(&feed.last_error)
        ));
        for it in &feed.items {
            s.push_str(&format!(
                "FEEDITEM\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&feed.id), esc(&it.id), esc(&it.title), esc(&it.link), esc(&it.published), it.status.key(), it.score,
                esc(&it.summary), esc(&it.note), it.added_at
            ));
        }
    }
    s.push_str(&format!("WATCH\t{}\t{}\n", esc(&w.watch_objective), esc(&w.watch_cadence)));
    for c in &w.clients {
        s.push_str(&format!(
            "CLIENT\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&c.id), esc(&c.name), esc(&c.contact), esc(&c.email), esc(&c.phone), esc(&c.city), esc(&c.segment), esc(&c.color)
        ));
    }
    for p in &w.products {
        s.push_str(&format!(
            "PRODUCT\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&p.id), esc(&p.name), esc(&p.category), p.price, esc(&p.unit), esc(&p.description)
        ));
    }
    for q in &w.quotes {
        s.push_str(&format!(
            "QUOTE\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            esc(&q.id), esc(&q.number), esc(&q.client_id), esc(&q.title), q.status.key(), esc(&q.date), esc(&q.valid_until), esc(&q.notes)
        ));
        for line in &q.lines {
            s.push_str(&format!(
                "QUOTELINE\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&q.id), esc(&line.id), esc(&line.product_id), esc(&line.label), line.qty, line.unit_price, line.discount
            ));
        }
    }
    s
}

pub fn deserialize_workspace(data: &str) -> Option<Workspace> {
    let mut w = seed_workspace();
    let mut ok = false;
    let mut tasks = Vec::new();
    let mut pages = Vec::new();
    let mut formulas = Vec::new();
    let mut decks: Vec<Deck> = Vec::new();
    let mut feeds: Vec<Feed> = Vec::new();
    let mut task_meta: Vec<(String, i64, GpLink)> = Vec::new();
    let mut attaches: Vec<(String, Attachment)> = Vec::new();
    let mut task_links: Vec<(String, String, String, String)> = Vec::new();
    let mut clients: Vec<CrmClient> = Vec::new();
    let mut products: Vec<CrmProduct> = Vec::new();
    let mut quotes: Vec<CrmQuote> = Vec::new();
    let mut gridbooks: Vec<crate::grid::GridBook> = Vec::new();
    let mut selected_page = String::new();
    let mut selected_deck = String::new();
    let mut selected_feed = String::new();
    let mut selected_grid = String::new();
    for line in data.lines() {
        let f: Vec<&str> = line.split('\t').collect();
        match f.first().copied() {
            Some("PPLUS1") | Some("PPLUS2") | Some("PPLUS3") | Some("PPLUS4") | Some("PPLUS5") => {}
            Some("PROJECT") if f.len() >= 3 => {
                w.project_name = unesc(f[1]);
                w.project_description = unesc(f[2]);
                if f.len() >= 4 {
                    w.manager_id = unesc(f[3]);
                }
                if f.len() >= 5 {
                    w.client_name = unesc(f[4]);
                }
                if f.len() >= 6 {
                    w.reference = unesc(f[5]);
                }
                ok = true;
            }
            Some("ACCENT") if f.len() >= 2 => w.accent = unesc(f[1]),
            Some("GPURL") if f.len() >= 2 => w.gp_url = unesc(f[1]),
            Some("GRIDSEL") if f.len() >= 2 => selected_grid = unesc(f[1]),
            Some("GBOOK") => {
                if let Some(book) = crate::grid::parse_book_parts(&f) {
                    gridbooks.push(book);
                }
            }
            Some("GSHEET") if f.len() >= 4 => {
                let book_id = unesc(f[1]);
                if let Some(book) = gridbooks.iter_mut().find(|b| b.id == book_id) {
                    if let Some(sheet) = crate::grid::parse_sheet_parts(&f) {
                        book.sheets.push(sheet);
                    }
                }
            }
            Some("GCELL") if f.len() >= 14 => {
                let book_id = unesc(f[1]);
                let sheet_id = unesc(f[2]);
                if let Some(book) = gridbooks.iter_mut().find(|b| b.id == book_id) {
                    if let Some(sheet) = book.sheets.iter_mut().find(|s| s.id == sheet_id) {
                        if let Some((r, c, cell)) = crate::grid::parse_cell_parts(&f) {
                            sheet.cells.insert((r, c), cell);
                        }
                    }
                }
            }
            Some("SELECTED") if f.len() >= 3 => {
                selected_page = unesc(f[1]);
                selected_deck = unesc(f[2]);
                if f.len() >= 4 {
                    selected_feed = unesc(f[3]);
                }
            }
            Some("TASK") if f.len() >= 13 => {
                let deps = unesc(f[11]);
                tasks.push(Task {
                    id: unesc(f[1]),
                    title: unesc(f[2]),
                    status: Status::from_key(f[3]),
                    priority: Priority::from_label(f[4]),
                    assignee: unesc(f[5]),
                    tag: unesc(f[6]),
                    start: unesc(f[7]),
                    end: unesc(f[8]),
                    progress: f[9].parse().unwrap_or(0).clamp(0, 100),
                    budget: f[10].parse().unwrap_or(0),
                    deps: if deps.is_empty() { vec![] } else { deps.split(',').map(|s| s.to_string()).collect() },
                    notes: unesc(f[12]),
                    attachments: vec![],
                    gp: GpLink::default(),
                    client_id: String::new(),
                    product_id: String::new(),
                    quote_id: String::new(),
                    updated_at: 0,
                });
            }
            Some("TASKX") if f.len() >= 7 => task_meta.push((
                unesc(f[1]),
                f[2].parse().unwrap_or(0),
                GpLink { client: unesc(f[3]), produit: unesc(f[4]), devis: unesc(f[5]), url: unesc(f[6]) },
            )),
            Some("ATTACH") if f.len() >= 4 => attaches.push((unesc(f[1]), Attachment { kind: AttachKind::from_key(f[2]), id: unesc(f[3]) })),
            Some("TASKLINK") if f.len() >= 5 => {
                task_links.push((unesc(f[1]), unesc(f[2]), unesc(f[3]), unesc(f[4])));
            }
            Some("PAGE") if f.len() >= 6 => pages.push(Page {
                id: unesc(f[1]),
                emoji: unesc(f[2]),
                updated_at: f[3].parse().unwrap_or_else(|_| now_ms()),
                title: unesc(f[4]),
                body: unesc(f[5]),
            }),
            Some("FORMULA") if f.len() >= 5 => formulas.push(Formula {
                id: unesc(f[1]),
                name: unesc(f[2]),
                expression: unesc(f[3]),
                format: unesc(f[4]),
            }),
            Some("DECK") if f.len() >= 6 => decks.push(Deck {
                id: unesc(f[1]),
                title: unesc(f[2]),
                theme: unesc(f[3]),
                selected_slide_id: unesc(f[4]),
                updated_at: f[5].parse().unwrap_or_else(|_| now_ms()),
                slides: vec![],
                transition: f.get(6).map(|s| unesc(s)).unwrap_or_else(|| "fade".into()),
            }),
            Some("SLIDE") if f.len() >= 7 => {
                let deck_id = unesc(f[1]);
                if let Some(d) = decks.iter_mut().find(|d| d.id == deck_id) {
                    d.slides.push(Slide {
                        id: unesc(f[2]),
                        layout: unesc(f[3]),
                        title: unesc(f[4]),
                        body: unesc(f[5]),
                        notes: unesc(f[6]),
                    });
                }
            }
            Some("FEED") if f.len() >= 7 => feeds.push(Feed {
                id: unesc(f[1]),
                title: unesc(f[2]),
                url: unesc(f[3]),
                category: unesc(f[4]),
                last_sync: f[5].parse().unwrap_or(0),
                last_error: unesc(f[6]),
                items: vec![],
            }),
            Some("FEEDITEM") if f.len() >= 11 => {
                let feed_id = unesc(f[1]);
                if let Some(feed) = feeds.iter_mut().find(|x| x.id == feed_id) {
                    feed.items.push(FeedItem {
                        id: if f[2].is_empty() { new_id("fi") } else { unesc(f[2]) },
                        title: unesc(f[3]),
                        link: unesc(f[4]),
                        published: unesc(f[5]),
                        status: Curation::from_key(f[6]),
                        score: f[7].parse().unwrap_or(0),
                        summary: unesc(f[8]),
                        note: unesc(f[9]),
                        added_at: f[10].parse::<i64>().unwrap_or_else(|_| now_ms()),
                    });
                }
            }
            Some("WATCH") if f.len() >= 3 => {
                w.watch_objective = unesc(f[1]);
                w.watch_cadence = unesc(f[2]);
            }
            Some("CLIENT") if f.len() >= 9 => clients.push(CrmClient {
                id: unesc(f[1]),
                name: unesc(f[2]),
                contact: unesc(f[3]),
                email: unesc(f[4]),
                phone: unesc(f[5]),
                city: unesc(f[6]),
                segment: unesc(f[7]),
                color: unesc(f[8]),
            }),
            Some("PRODUCT") if f.len() >= 7 => products.push(CrmProduct {
                id: unesc(f[1]),
                name: unesc(f[2]),
                category: unesc(f[3]),
                price: f[4].parse().unwrap_or(0.0),
                unit: unesc(f[5]),
                description: unesc(f[6]),
            }),
            Some("QUOTE") if f.len() >= 9 => quotes.push(CrmQuote {
                id: unesc(f[1]),
                number: unesc(f[2]),
                client_id: unesc(f[3]),
                title: unesc(f[4]),
                status: QuoteStatus::from_key(f[5]),
                date: unesc(f[6]),
                valid_until: unesc(f[7]),
                notes: unesc(f[8]),
                lines: vec![],
            }),
            Some("QUOTELINE") if f.len() >= 8 => {
                let quote_id = unesc(f[1]);
                if let Some(q) = quotes.iter_mut().find(|q| q.id == quote_id) {
                    q.lines.push(QuoteLine {
                        id: unesc(f[2]),
                        product_id: unesc(f[3]),
                        label: unesc(f[4]),
                        qty: f[5].parse().unwrap_or(1).max(0),
                        unit_price: f[6].parse().unwrap_or(0.0),
                        discount: f[7].parse().unwrap_or(0.0),
                    });
                }
            }
            _ => {}
        }
    }
    if !ok {
        return None;
    }
    for (id, updated, gp) in task_meta {
        if let Some(task) = tasks.iter_mut().find(|t| t.id == id) {
            task.updated_at = updated;
            task.gp = gp;
        }
    }
    for (id, client, product, quote) in task_links {
        if let Some(task) = tasks.iter_mut().find(|t| t.id == id) {
            task.client_id = client;
            task.product_id = product;
            task.quote_id = quote;
        }
    }
    for (task_id, a) in attaches {
        if let Some(task) = tasks.iter_mut().find(|t| t.id == task_id) {
            if !task.attachments.iter().any(|x| x.kind == a.kind && x.id == a.id) {
                task.attachments.push(a);
            }
        }
    }
    for task in &mut tasks {
        if task.updated_at == 0 {
            task.updated_at = now_ms();
        }
    }
    w.tasks = tasks;
    if !pages.is_empty() {
        w.pages = pages;
    }
    w.formulas = formulas;
    if !decks.is_empty() {
        for d in &mut decks {
            if d.slides.is_empty() {
                d.slides.push(Slide::new("cover"));
            }
            if !d.slides.iter().any(|s| s.id == d.selected_slide_id) {
                d.selected_slide_id = d.slides[0].id.clone();
            }
        }
        w.decks = decks;
    }
    if !feeds.is_empty() {
        w.feeds = feeds;
    }
    if !gridbooks.is_empty() {
        for b in &mut gridbooks {
            if b.sheets.is_empty() {
                b.sheets.push(crate::grid::GridSheet::new("Feuille 1"));
            }
            if b.selected_sheet >= b.sheets.len() {
                b.selected_sheet = 0;
            }
        }
        w.gridbooks = gridbooks;
    } else {
        // PPLUS1–4 had no Gridcraft workbook yet: seed the same starter budget
        // so the new spreadsheet is usable instead of empty on first open.
        let mut b = crate::grid::seed_workbook();
        b.id = "g-budget".into();
        w.selected_grid_id = b.id.clone();
        w.gridbooks = vec![b];
    }
    w.selected_grid_id = if w.gridbooks.iter().any(|g| g.id == selected_grid) {
        selected_grid
    } else {
        w.gridbooks.first().map(|g| g.id.clone()).unwrap_or_default()
    };
    w.selected_page_id = if w.pages.iter().any(|p| p.id == selected_page) { selected_page } else { w.pages.first().map(|p| p.id.clone()).unwrap_or_default() };
    w.selected_deck_id = if w.decks.iter().any(|d| d.id == selected_deck) { selected_deck } else { w.decks.first().map(|d| d.id.clone()).unwrap_or_default() };
    w.selected_feed_id = if w.feeds.iter().any(|x| x.id == selected_feed) { selected_feed } else { w.feeds.first().map(|x| x.id.clone()).unwrap_or_default() };
    // PPLUS1-3 never stored Gestion Plus records; an empty vector is the
    // honest result, rather than seeding records the person never had.
    w.clients = clients;
    w.products = products;
    w.quotes = quotes;
    Some(w)
}

pub fn serialize_settings(a: &Appearance, i: &Install, people: &[Person]) -> String {
    let mut s = String::from("PPSETTINGS2\n");
    s.push_str(&format!("APPEARANCE\t{}\t{}\t{}\t{}\n", esc(&a.accent), esc(&a.icon), esc(&a.ambiance), a.glass));
    s.push_str(&format!(
        "INSTALL\t{}\t{}\t{}\t{}\t{}\n",
        i.mode.key(),
        esc(&i.host),
        i.port,
        esc(&i.data_dir),
        if i.server_autostart { 1 } else { 0 }
    ));
    for p in people {
        s.push_str(&format!("PERSON\t{}\t{}\t{}\t{}\t{}\n", esc(&p.id), esc(&p.name), esc(&p.role), esc(&p.initials), esc(&p.color)));
    }
    s
}

pub fn load_settings(data: &str) -> Option<(Appearance, Install, Vec<Person>)> {
    let mut a = Appearance::default();
    let mut i = Install::default();
    let mut people_list: Vec<Person> = Vec::new();
    for line in data.lines() {
        let f: Vec<&str> = line.split('\t').collect();
        match f.first().copied() {
            Some("APPEARANCE") if f.len() >= 5 => {
                a.accent = unesc(f[1]);
                a.icon = unesc(f[2]);
                a.ambiance = unesc(f[3]);
                a.glass = f[4].parse::<f32>().unwrap_or(0.55).clamp(0.0, 1.0);
            }
            Some("INSTALL") if f.len() >= 5 => {
                i.mode = InstallMode::from_key(f[1]);
                i.host = unesc(f[2]);
                i.port = f[3].parse().unwrap_or(8749);
                i.data_dir = unesc(f[4]);
                i.server_autostart = f.get(5).map(|v| *v != "0").unwrap_or(true);
            }
            Some("PERSON") if f.len() >= 6 => people_list.push(Person {
                id: unesc(f[1]),
                name: unesc(f[2]),
                role: unesc(f[3]),
                initials: unesc(f[4]),
                color: unesc(f[5]),
            }),
            _ => {}
        }
    }
    if people_list.is_empty() {
        people_list = people();
    }
    Some((a, i, people_list))
}

/// Multi-project store (rebuild addition). `workspace.ppplus` remains the
/// active project's file so the local server and older builds can still read
/// it; `projects.ppplus` holds every project and which one was open.
pub fn serialize_projects(projects: &[Workspace], active: usize) -> String {
    let mut s = String::from("PPLUSM1\n");
    s.push_str(&format!("ACTIVE\t{}\n", active));
    for w in projects {
        s.push_str(&format!("WS\t{}\n", esc(&serialize_workspace(w))));
    }
    s
}

pub fn deserialize_projects(data: &str) -> Option<(Vec<Workspace>, usize)> {
    let mut projects = Vec::new();
    let mut active = 0usize;
    for line in data.lines() {
        let (tag, rest) = match line.split_once('\t') {
            Some(x) => x,
            None => continue,
        };
        match tag {
            "ACTIVE" => active = rest.trim().parse().unwrap_or(0),
            "WS" => {
                if let Some(w) = deserialize_workspace(&unesc(rest)) {
                    projects.push(w);
                }
            }
            _ => {}
        }
    }
    if projects.is_empty() {
        return None;
    }
    for (i, w) in projects.iter_mut().enumerate() {
        if w.accent.trim().is_empty() {
            w.accent = project_accent(i);
        }
    }
    let active = active.min(projects.len() - 1);
    Some((projects, active))
}

pub fn load_projects() -> (Vec<Workspace>, usize, Appearance, Install, Vec<Person>) {
    load_projects_from(&app_dir())
}

/// The data folder configured in `settings.ppplus`, or the default one.
pub fn configured_data_dir() -> PathBuf {
    let settings = fs::read_to_string(app_dir().join("settings.ppplus"))
        .ok()
        .and_then(|s| load_settings(&s));
    match settings {
        Some((_, i, _)) if !i.data_dir.trim().is_empty() => PathBuf::from(i.data_dir.trim()),
        _ => app_dir(),
    }
}

/// Refuse to start on a data file that exists but cannot be read. Without
/// this, `load_projects` silently falls back to the seed and the next save
/// would replace the person's portfolio. This is the original's rule
/// (`main.cjs:128-132`: show the startup error, do not open an empty
/// workspace), adapted to the multi-project files.
pub fn startup_data_error() -> Option<String> {
    startup_data_error_in(&configured_data_dir())
}

pub fn startup_data_error_in(dir: &Path) -> Option<String> {
    fn message(file: &str, detail: &str) -> String {
        format!(
            "Le fichier de données « {file} » est illisible{detail}.\n\nImpossible d’ouvrir l’espace de travail. Réinstallez Projet Plus.\n\nLe fichier n’a pas été modifié."
        )
    }
    let projects = dir.join("projects.ppplus");
    if projects.exists() {
        return match fs::read_to_string(&projects) {
            Ok(s) if s.trim().is_empty() => Some(message("projects.ppplus", " (fichier vide)")),
            Ok(s) if deserialize_projects(&s).is_none() => Some(message("projects.ppplus", "")),
            Ok(_) => None,
            Err(e) => Some(message("projects.ppplus", &format!(" ({e})"))),
        };
    }
    let workspace = dir.join("workspace.ppplus");
    if workspace.exists() {
        return match fs::read_to_string(&workspace) {
            Ok(s) if s.trim().is_empty() => Some(message("workspace.ppplus", " (fichier vide)")),
            Ok(s) if deserialize_workspace(&s).is_none() => Some(message("workspace.ppplus", "")),
            Ok(_) => None,
            Err(e) => Some(message("workspace.ppplus", &format!(" ({e})"))),
        };
    }
    None
}

pub fn load_projects_from(app: &Path) -> (Vec<Workspace>, usize, Appearance, Install, Vec<Person>) {
    let settings = fs::read_to_string(app.join("settings.ppplus"))
        .ok()
        .and_then(|s| load_settings(&s));
    let (a, i, p) = settings.unwrap_or_else(|| (Appearance::default(), Install::default(), people()));
    let data_dir = if i.data_dir.trim().is_empty() { app.to_path_buf() } else { PathBuf::from(i.data_dir.trim()) };
    let mut loaded = fs::read_to_string(data_dir.join("projects.ppplus"))
        .ok()
        .and_then(|s| deserialize_projects(&s));
    if loaded.is_none() {
        // First run after the multi-project update: the existing workspace
        // becomes the first project instead of being lost.
        let one = fs::read_to_string(data_dir.join("workspace.ppplus"))
            .ok()
            .and_then(|s| deserialize_workspace(&s));
        loaded = Some((vec![one.unwrap_or_else(seed_workspace)], 0));
    }
    let (mut projects, active) = loaded.unwrap_or_else(|| (vec![seed_workspace()], 0));
    if projects.is_empty() {
        projects.push(seed_workspace());
    }
    for (idx, w) in projects.iter_mut().enumerate() {
        if w.accent.trim().is_empty() {
            w.accent = project_accent(idx);
        }
    }
    let active = active.min(projects.len() - 1);
    (projects, active, a, i, p)
}

pub fn save_projects(projects: &[Workspace], active: usize, a: &Appearance, i: &Install, people: &[Person]) -> Result<(), String> {
    let dir = if i.data_dir.trim().is_empty() { default_data_dir() } else { PathBuf::from(i.data_dir.trim()) };
    save_projects_to(&dir, &app_dir(), projects, active, a, i, people)
}

/// Same as `save_projects`, with the data and settings folders made explicit
/// (used by the tests and by a portable data folder).
pub fn save_projects_to(dir: &Path, app: &Path, projects: &[Workspace], active: usize, a: &Appearance, i: &Install, people: &[Person]) -> Result<(), String> {
    if projects.is_empty() {
        return Err("Aucun projet à enregistrer.".into());
    }
    fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    fs::write(dir.join("projects.ppplus"), serialize_projects(projects, active)).map_err(|e| e.to_string())?;
    // Keep the active project in the single-project file for the local server.
    let current = projects.get(active).unwrap_or(&projects[0]);
    fs::write(dir.join("workspace.ppplus"), serialize_workspace(current)).map_err(|e| e.to_string())?;
    fs::create_dir_all(app).map_err(|e| e.to_string())?;
    fs::write(app.join("settings.ppplus"), serialize_settings(a, i, people)).map_err(|e| e.to_string())?;
    Ok(())
}

pub fn load_all() -> (Workspace, Appearance, Install, Vec<Person>) {
    let (projects, active, a, i, p) = load_projects();
    (projects.get(active).cloned().unwrap_or_else(seed_workspace), a, i, p)
}

pub fn save_all(w: &Workspace, a: &Appearance, i: &Install, people: &[Person]) -> Result<(), String> {
    let dir = if i.data_dir.trim().is_empty() { default_data_dir() } else { PathBuf::from(i.data_dir.trim()) };
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    fs::write(dir.join("workspace.ppplus"), serialize_workspace(w)).map_err(|e| e.to_string())?;
    let app = app_dir();
    fs::create_dir_all(&app).map_err(|e| e.to_string())?;
    fs::write(app.join("settings.ppplus"), serialize_settings(a, i, people)).map_err(|e| e.to_string())?;
    Ok(())
}

// --- formula evaluator ---------------------------------------------------------

#[derive(Clone, Debug)]
pub enum Value {
    Num(f64),
    Text(String),
    Bool(bool),
}

impl Value {
    pub fn num(&self) -> f64 {
        match self {
            Value::Num(n) => *n,
            Value::Bool(b) => if *b { 1.0 } else { 0.0 },
            Value::Text(t) => t.parse().unwrap_or(0.0),
        }
    }
    pub fn text(&self) -> String {
        match self {
            Value::Num(n) => {
                if (n.fract()).abs() < 0.0001 { format!("{}", *n as i64) } else { format!("{n:.2}") }
            }
            Value::Text(t) => t.clone(),
            Value::Bool(b) => if *b { "Oui".into() } else { "Non".into() },
        }
    }
}

fn field_value(task: &Task, name: &str, people: &[Person]) -> Value {
    match name {
        "Budget" => Value::Num(task.budget as f64),
        "Avancement" => Value::Num(task.progress as f64),
        "Statut" => Value::Text(task.status.label().into()),
        "Priorité" => Value::Text(task.priority.label().into()),
        "Tag" => Value::Text(task.tag.clone()),
        "Nom" => Value::Text(task.title.clone()),
        "Début" => Value::Text(task.start.clone()),
        "Fin" => Value::Text(task.end.clone()),
        "Durée" => Value::Num(task.duration() as f64),
        "Assigné" => people.iter().find(|p| p.id == task.assignee).map(|p| Value::Text(p.name.clone())).unwrap_or(Value::Text("".into())),
        _ => Value::Text(name.into()),
    }
}

pub fn eval_formula(expr: &str, task: &Task, people: &[Person]) -> Value {
    let tokens = tokenize(expr);
    let mut p = FormulaParser { tokens, pos: 0, task, people };
    match p.parse_or() {
        Some(v) if p.pos >= p.tokens.len() => v,
        _ => Value::Text("#ERREUR".into()),
    }
}

#[derive(Clone, Debug, PartialEq)]
enum Tok {
    Num(f64),
    Str(String),
    Id(String),
    Op(String),
}

fn tokenize(s: &str) -> Vec<Tok> {
    let cs: Vec<char> = s.chars().collect();
    let mut out = Vec::new();
    let mut i = 0;
    while i < cs.len() {
        let c = cs[i];
        if c.is_whitespace() { i += 1; continue; }
        if c.is_ascii_digit() || (c == '.' && i + 1 < cs.len() && cs[i + 1].is_ascii_digit()) {
            let mut n = String::new();
            while i < cs.len() && (cs[i].is_ascii_digit() || cs[i] == '.') {
                n.push(cs[i]);
                i += 1;
            }
            out.push(Tok::Num(n.parse().unwrap_or(0.0)));
            continue;
        }
        if c == '"' || c == '\'' {
            let quote = c;
            i += 1;
            let mut t = String::new();
            while i < cs.len() && cs[i] != quote {
                if cs[i] == '\\' && i + 1 < cs.len() { i += 1; }
                t.push(cs[i]);
                i += 1;
            }
            i += 1;
            out.push(Tok::Str(t));
            continue;
        }
        if c == '{' {
            i += 1;
            let mut t = String::new();
            while i < cs.len() && cs[i] != '}' { t.push(cs[i]); i += 1; }
            i += 1;
            out.push(Tok::Id(t));
            continue;
        }
        if c.is_alphabetic() || c == '_' {
            let mut t = String::new();
            while i < cs.len() && (cs[i].is_alphanumeric() || cs[i] == '_' || cs[i] == 'é' || cs[i] == 'è' || cs[i] == 'à') {
                t.push(cs[i]);
                i += 1;
            }
            out.push(Tok::Id(t));
            continue;
        }
        if i + 1 < cs.len() {
            let two: String = [cs[i], cs[i + 1]].iter().collect();
            if ["==", "!=", "<=", ">=", "&&", "||"].contains(&two.as_str()) {
                out.push(Tok::Op(two));
                i += 2;
                continue;
            }
        }
        out.push(Tok::Op(c.to_string()));
        i += 1;
    }
    out
}

struct FormulaParser<'a> {
    tokens: Vec<Tok>,
    pos: usize,
    task: &'a Task,
    people: &'a [Person],
}

impl<'a> FormulaParser<'a> {
    fn peek(&self) -> Option<&Tok> { self.tokens.get(self.pos) }
    fn eat_op(&mut self, op: &str) -> bool {
        if let Some(Tok::Op(o)) = self.peek() {
            if o == op { self.pos += 1; return true; }
        }
        false
    }
    fn parse_or(&mut self) -> Option<Value> {
        let mut v = self.parse_and()?;
        while self.eat_op("||") {
            let r = self.parse_and()?;
            v = Value::Bool(v.num() != 0.0 || r.num() != 0.0);
        }
        Some(v)
    }
    fn parse_and(&mut self) -> Option<Value> {
        let mut v = self.parse_cmp()?;
        while self.eat_op("&&") {
            let r = self.parse_cmp()?;
            v = Value::Bool(v.num() != 0.0 && r.num() != 0.0);
        }
        Some(v)
    }
    fn truthy(v: &Value) -> bool {
        match v {
            Value::Bool(b) => *b,
            Value::Num(n) => *n != 0.0,
            Value::Text(t) => !t.is_empty() && t != "0" && t.to_lowercase() != "false",
        }
    }
    fn cmp_text(a: &Value, b: &Value) -> (String, String) {
        (a.text().to_lowercase(), b.text().to_lowercase())
    }
    fn parse_cmp(&mut self) -> Option<Value> {
        let mut v = self.parse_add()?;
        loop {
            let op = if let Some(Tok::Op(o)) = self.peek() { o.clone() } else { break };
            if !["==", "!=", "<", ">", "<=", ">="].contains(&op.as_str()) { break; }
            self.pos += 1;
            let r = self.parse_add()?;
            let res = match op.as_str() {
                "==" => {
                    let (a, b) = Self::cmp_text(&v, &r);
                    Value::Bool(a == b || (v.num() - r.num()).abs() < 0.00001)
                }
                "!=" => {
                    let (a, b) = Self::cmp_text(&v, &r);
                    Value::Bool(!(a == b || (v.num() - r.num()).abs() < 0.00001))
                }
                "<" => Value::Bool(v.num() < r.num()),
                ">" => Value::Bool(v.num() > r.num()),
                "<=" => Value::Bool(v.num() <= r.num()),
                ">=" => Value::Bool(v.num() >= r.num()),
                _ => unreachable!(),
            };
            v = res;
        }
        Some(v)
    }
    fn parse_add(&mut self) -> Option<Value> {
        let mut v = self.parse_mul()?;
        loop {
            if self.eat_op("+") {
                let r = self.parse_mul()?;
                v = if matches!(v, Value::Text(_)) || matches!(r, Value::Text(_)) {
                    Value::Text(format!("{}{}", v.text(), r.text()))
                } else { Value::Num(v.num() + r.num()) };
            } else if self.eat_op("-") {
                let r = self.parse_mul()?;
                v = Value::Num(v.num() - r.num());
            } else { break; }
        }
        Some(v)
    }
    fn parse_mul(&mut self) -> Option<Value> {
        let mut v = self.parse_unary()?;
        loop {
            if self.eat_op("*") {
                let r = self.parse_unary()?;
                v = Value::Num(v.num() * r.num());
            } else if self.eat_op("/") {
                let r = self.parse_unary()?;
                let d = r.num();
                v = Value::Num(if d == 0.0 { 0.0 } else { v.num() / d });
            } else if self.eat_op("%") {
                let r = self.parse_unary()?;
                v = Value::Num(if r.num() == 0.0 { 0.0 } else { v.num() % r.num() });
            } else { break; }
        }
        Some(v)
    }
    fn parse_unary(&mut self) -> Option<Value> {
        if self.eat_op("-") { return Some(Value::Num(-self.parse_unary()?.num())); }
        if self.eat_op("+") { return self.parse_unary(); }
        if self.eat_op("!") { return Some(Value::Bool(!Self::truthy(&self.parse_unary()?))); }
        self.parse_primary()
    }
    fn parse_args(&mut self) -> Option<Vec<Value>> {
        let mut args = Vec::new();
        if self.eat_op(")") { return Some(args); }
        loop {
            args.push(self.parse_or()?);
            if self.eat_op(",") { continue; }
            if self.eat_op(")") { break; }
            return None;
        }
        Some(args)
    }
    fn parse_primary(&mut self) -> Option<Value> {
        let t = self.peek()?.clone();
        match t {
            Tok::Num(n) => { self.pos += 1; Some(Value::Num(n)) }
            Tok::Str(s) => { self.pos += 1; Some(Value::Text(s)) }
            Tok::Op(o) if o == "(" => {
                self.pos += 1;
                let v = self.parse_or()?;
                if !self.eat_op(")") { return None; }
                Some(v)
            }
            Tok::Id(name) => {
                self.pos += 1;
                if self.peek() == Some(&Tok::Op("(".into())) {
                    self.pos += 1;
                    let args = self.parse_args()?;
                    let up = name.to_uppercase();
                    return Some(match up.as_str() {
                        "IF" => {
                            let cond = args.first().map(Self::truthy).unwrap_or(false);
                            if cond { args.get(1).cloned().unwrap_or(Value::Text("".into())) }
                            else { args.get(2).cloned().unwrap_or(Value::Text("".into())) }
                        }
                        "AND" => Value::Bool(args.iter().all(Self::truthy)),
                        "OR" => Value::Bool(args.iter().any(Self::truthy)),
                        "NOT" => Value::Bool(!args.first().map(Self::truthy).unwrap_or(false)),
                        "ROUND" => {
                            let n = args.first().map(|v| v.num()).unwrap_or(0.0);
                            let d = args.get(1).map(|v| v.num() as i32).unwrap_or(0);
                            let f = 10f64.powi(d);
                            Value::Num((n * f).round() / f)
                        }
                        "ABS" => Value::Num(args.first().map(|v| v.num()).unwrap_or(0.0).abs()),
                        "CONCAT" => Value::Text(args.iter().map(|v| v.text()).collect()),
                        "UPPER" => Value::Text(args.first().map(|v| v.text().to_uppercase()).unwrap_or_default()),
                        "LOWER" => Value::Text(args.first().map(|v| v.text().to_lowercase()).unwrap_or_default()),
                        "LEN" => Value::Num(args.first().map(|v| v.text().chars().count() as f64).unwrap_or(0.0)),
                        "DAYS" => {
                            let a = args.first().map(|v| parse_date(&v.text())).unwrap_or(0);
                            let b = args.get(1).map(|v| parse_date(&v.text())).unwrap_or(0);
                            Value::Num((b - a) as f64)
                        }
                        _ => Value::Text("#ERREUR".into()),
                    });
                }
                let up = name.to_uppercase();
                match up.as_str() {
                    "TRUE" => Some(Value::Bool(true)),
                    "FALSE" => Some(Value::Bool(false)),
                    "TODAY" => Some(Value::Text(today_str())),
                    _ => Some(field_value(self.task, &name, self.people)),
                }
            }
            _ => None,
        }
    }
}

pub fn format_formula_value(v: &Value, format: &str) -> String {
    if let Value::Text(t) = v {
        if t == "#ERREUR" { return t.clone(); }
    }
    match format {
        "currency" => format_money(v.num().round() as i64),
        "percent" => format!("{} %", v.num().round() as i64),
        "number" => format!("{}", v.num()),
        _ => v.text(),
    }
}

impl fmt::Display for Status {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result { write!(f, "{}", self.label()) }
}


#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn debug_if() {
        let t = seed_workspace().tasks[0].clone();
        let ppl = people();
        let expr = "IF(Statut == \"Terminé\", \"OK\", IF(Avancement < 40, \"À risque\", \"Sous contrôle\"))";
        let tokens = tokenize(expr);
        println!("TOKENS: {:?}", tokens);
        let mut p = FormulaParser { tokens: tokens.clone(), pos: 0, task: &t, people: &ppl };
        let v = p.parse_or();
        println!("VALUE: {:?} POS: {} OF {} NEXT: {:?}", v, p.pos, tokens.len(), tokens.get(p.pos));
    }

    #[test]
    fn round_trip_workspace() {
        let ws = seed_workspace();
        let s = serialize_workspace(&ws);
        let back = deserialize_workspace(&s).expect("parse");
        assert_eq!(back.tasks.len(), ws.tasks.len());
        assert_eq!(back.pages.len(), ws.pages.len());
        assert_eq!(back.decks.len(), ws.decks.len());
        assert_eq!(back.project_name, ws.project_name);
        assert_eq!(back.decks[0].slides.len(), ws.decks[0].slides.len());
        assert_eq!(back.tasks[3].deps, ws.tasks[3].deps);
        assert_eq!(back.formulas.len(), ws.formulas.len());
        assert_eq!(back.manager_id, ws.manager_id);
        assert_eq!(back.feeds.len(), ws.feeds.len());
        assert_eq!(back.feeds[0].items.len(), ws.feeds[0].items.len());
        assert_eq!(back.tasks[3].attachments.len(), ws.tasks[3].attachments.len());
        assert_eq!(back.tasks[3].gp.client, ws.tasks[3].gp.client);
        assert_eq!(back.gp_url, ws.gp_url);
        assert_eq!(back.watch_objective, ws.watch_objective);
        assert_eq!(back.clients.len(), ws.clients.len());
        assert_eq!(back.products.len(), ws.products.len());
        assert_eq!(back.quotes.len(), ws.quotes.len());
        assert_eq!(back.quotes[0].lines.len(), ws.quotes[0].lines.len());
        assert_eq!(back.tasks[3].client_id, ws.tasks[3].client_id);
        assert_eq!(back.gridbooks.len(), ws.gridbooks.len());
        assert_eq!(back.selected_grid_id, ws.selected_grid_id);
        assert_eq!(back.gridbooks[0].sheets.len(), 3);
        assert_eq!(back.gridbooks[0].sheets[0].raw(3, 1), "Budget");
        assert_eq!(back.gridbooks[0].sheets[0].style(3, 1).bold, true);
        assert_eq!(back.gridbooks[0].sheets[0].raw(11, 1), "=SUM(B5:B11)");
        assert_eq!(back.decks[0].transition, ws.decks[0].transition);
    }

    #[test]
    fn gridcraft_workbook_round_trips_with_values() {
        let mut ws = seed_workspace();
        ws.gridbooks[0].sheets[0].set(20, 0, "Ligne ajoutée");
        ws.gridbooks[0].sheets[0].set_style(
            20,
            0,
            crate::grid::CellStyle { bold: true, italic: true, align: Some(crate::grid::Align::Center), fill: crate::grid::Fill::Lilac, ..Default::default() },
        );
        ws.gridbooks[0].sheets[0].widths.insert(0, 12.0);
        ws.gridbooks.push(crate::grid::GridBook::new("Deuxième classeur"));
        let back = deserialize_workspace(&serialize_workspace(&ws)).expect("parse");
        assert_eq!(back.gridbooks.len(), 3);
        let sheet = &back.gridbooks[0].sheets[0];
        assert_eq!(sheet.raw(20, 0), "Ligne ajoutée");
        let st = sheet.style(20, 0);
        assert!(st.bold && st.italic);
        assert_eq!(st.align, Some(crate::grid::Align::Center));
        assert_eq!(st.fill, crate::grid::Fill::Lilac);
        assert_eq!(sheet.widths.get(&0), Some(&12.0));
        let calc = crate::grid::calculate(&back.gridbooks[0]);
        assert_eq!(calc.value(0, 11, 1).to_number().unwrap(), 94_800.0);
        assert_eq!(calc.value(0, 11, 2).to_number().unwrap(), 54_600.0);
    }

    #[test]
    fn gestion_plus_seed_formulas_and_links() {
        let ws = seed_workspace();
        assert_eq!(ws.clients.len(), 5);
        assert_eq!(ws.products.len(), 6);
        assert_eq!(ws.quotes.len(), 3);
        // qty * unitPrice * (1 - discount / 100), summed per quote.
        assert_eq!(ws.quotes[0].total(), 15_250.0);
        assert_eq!(ws.quotes[1].total(), 8_255.0);
        assert_eq!(ws.quotes[2].total(), 5_730.0);
        assert_eq!(ws.crm_accepted_revenue(), 15_250.0);
        assert_eq!(ws.crm_pipeline(), 13_985.0);
        assert_eq!(ws.crm_pending(), 1);
        assert_eq!(ws.next_quote_number(), "GP-2026-047");
        assert_eq!(ws.crm_tasks_for_quote("q1").len(), 4);
        assert_eq!(ws.crm_tasks_for_client("c2").len(), 5);
        // Nine seed tasks carry client/product/quote ids (workspace-data.ts:893).
        assert_eq!(ws.crm_linked_task_count(), 9);
        let back = deserialize_workspace(&serialize_workspace(&ws)).expect("parse");
        assert_eq!(back.clients[0].name, "Atelier Nova");
        assert_eq!(back.products[2].price, 7_500.0);
        assert_eq!(back.quotes[0].status, QuoteStatus::Accepted);
        assert_eq!(back.quotes[0].lines[1].discount, 10.0);
        assert_eq!(back.tasks[3].client_id, "c1");
        assert_eq!(back.tasks[3].quote_id, "q2");
        assert_eq!(back.crm_accepted_revenue(), 15_250.0);
    }

    #[test]
    fn several_projects_round_trip_independently() {
        let first = seed_workspace();
        let mut second = blank_workspace("Refonte du site");
        second.accent = PROJECT_ACCENTS[2].to_string();
        second.client_name = "Maison Lumen".into();
        let mut task = Task::new(Status::Doing);
        task.title = "Maquette de la page d'accueil".into();
        task.progress = 35;
        task.budget = 4_200;
        second.tasks.push(task);
        // Editing one project must not change the other.
        let mut first_changed = first.clone();
        first_changed.tasks[0].progress = 99;
        let data = serialize_projects(&[first_changed.clone(), second.clone()], 1);
        let (back, active) = deserialize_projects(&data).expect("multi parse");
        assert_eq!(active, 1);
        assert_eq!(back.len(), 2);
        assert_eq!(back[0].tasks[0].progress, 99);
        assert_eq!(back[1].project_name, "Refonte du site");
        assert_eq!(back[1].accent, PROJECT_ACCENTS[2]);
        assert_eq!(back[1].tasks.len(), 1);
        assert_eq!(back[1].tasks[0].title, "Maquette de la page d'accueil");
        assert_eq!(back[1].client_name, "Maison Lumen");
        assert_ne!(back[0].project_name, back[1].project_name);
    }

    #[test]
    fn projects_persist_to_disk_and_reopen_on_the_same_project() {
        // Keep the fixture inside the project: some sandboxes let the test
        // process write the workspace but not the OS temp folder.
        let dir = std::env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join("target")
            .join(format!("pplus-projects-{}", now_ms()));
        let mut first = seed_workspace();
        first.project_name = "Projet A".into();
        let mut second = blank_workspace("Projet B");
        second.accent = PROJECT_ACCENTS[4].to_string();
        let mut task = Task::new(Status::Todo);
        task.title = "Tâche propre au projet B".into();
        second.tasks.push(task);
        let app = Appearance::default();
        let install = Install { data_dir: dir.to_string_lossy().to_string(), ..Install::default() };
        let crew = people();
        save_projects_to(&dir, &dir, &[first.clone(), second.clone()], 1, &app, &install, &crew).expect("save");
        let (mut reopened, active, _a, _i, _p) = load_projects_from(&dir);
        assert_eq!(active, 1);
        assert_eq!(reopened.len(), 2);
        assert_eq!(reopened[0].project_name, "Projet A");
        assert_eq!(reopened[1].project_name, "Projet B");
        assert_eq!(reopened[1].tasks.len(), 1);
        assert_eq!(reopened[1].tasks[0].title, "Tâche propre au projet B");
        assert_eq!(reopened[0].tasks.len(), 15);
        // Switch back and restart: the active index survives too.
        save_projects_to(&dir, &dir, &reopened, 0, &app, &install, &crew).expect("save 2");
        let (again, active, _a, _i, _p) = load_projects_from(&dir);
        assert_eq!(active, 0);
        assert_eq!(again[1].tasks.len(), 1);
        reopened.clear();
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn unreadable_portfolio_is_refused_not_reseeded() {
        let dir = std::env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join("target")
            .join(format!("pplus-guard-{}", now_ms()));
        std::fs::create_dir_all(&dir).unwrap();
        std::fs::write(dir.join("projects.ppplus"), serialize_projects(&[seed_workspace()], 0)).unwrap();
        assert!(startup_data_error_in(&dir).is_none(), "a valid portfolio opens normally");
        std::fs::write(dir.join("projects.ppplus"), "PPLUSM1\nACTIVE\t0\nWS\tbroken").unwrap();
        let error = startup_data_error_in(&dir).expect("a corrupt portfolio must be refused");
        assert!(error.contains("projects.ppplus"));
        assert!(error.contains("Impossible d’ouvrir l’espace de travail"));
        assert!(error.contains("n’a pas été modifié"));
        std::fs::remove_file(dir.join("projects.ppplus")).unwrap();
        assert!(startup_data_error_in(&dir).is_none(), "a first run has no file to protect");
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn old_single_project_file_is_read_as_one_project() {
        let data = serialize_workspace(&seed_workspace());
        let ws = deserialize_workspace(&data).expect("single parse");
        assert_eq!(ws.project_name, "Lancement Projet Plus");
        assert_eq!(ws.tasks.len(), 15);
        assert_eq!(ws.accent, PROJECT_ACCENTS[0]);
    }

    #[test]
    fn templates_are_complete() {
        let docs = doc_templates();
        assert!(docs.len() >= 10);
        for d in &docs {
            assert!(d.body.contains("# "), "{} doit avoir un titre", d.name);
            assert!(!d.description.is_empty());
        }
        let decks = deck_templates();
        assert!(decks.len() >= 5);
        for d in &decks {
            assert!(d.slides.len() >= 4, "{} doit avoir des diapositives", d.name);
        }
        assert!(formula_presets().len() >= 3);
    }

    #[test]
    fn seed_dashboard_matches_original() {
        // Original: DashboardView.tsx lines 47-121 and GanttView.tsx lines 218-225.
        let ws = seed_workspace();
        assert_eq!(ws.progress(), 37);
        assert_eq!(ws.total_budget(), 99_600);
        assert_eq!(ws.consumed_budget(), 42_176);
        assert_eq!(ws.attention_count(), 10);
        assert_eq!(ws.blocked_count(), 8);
        assert_eq!(ws.overdue_count(), 1);
        // Tasks starting after "today" (t11, t12, t13, t14, t15) weigh 0.
        assert_eq!(ws.weekly_gain(), 16);
        assert!((ws.actual_at(DEMO_TODAY) - 34.1333).abs() < 0.01);
        assert!((ws.actual_at(&add_days(DEMO_TODAY, -7)) - 18.1297).abs() < 0.01);
        assert!((ws.planned_at("2026-11-02") - 0.0).abs() < 0.01);
        assert!((ws.planned_at("2026-11-30") - 45.95).abs() < 0.2);
        assert!((ws.planned_at("2026-12-21") - 93.33).abs() < 0.2);
        assert!((ws.planned_at(PROJECT_END) - 100.0).abs() < 0.01);
        // Tasks t7, t8, t9, t10, t11, t13, t14 and t15 have an open predecessor.
        let blocked: Vec<&str> = ws.tasks.iter().filter(|t| ws.is_blocked(t)).map(|t| t.id.as_str()).collect();
        assert_eq!(blocked, vec!["t7", "t8", "t9", "t10", "t11", "t13", "t14", "t15"]);
    }

    #[test]
    fn seed_formulas_evaluate() {
        let ws = seed_workspace();
        let people = people();
        for t in &ws.tasks {
            let a = eval_formula("Budget * (1 - Avancement / 100)", t, &people);
            let b = eval_formula("IF(Statut == \"Terminé\", \"OK\", IF(Avancement < 40, \"À risque\", \"Sous contrôle\"))", t, &people);
            println!("{} -> {:?} / {:?}", t.title, a, b);
            assert_ne!(a.text(), "#ERREUR");
            assert_ne!(b.text(), "#ERREUR");
        }
    }
}
