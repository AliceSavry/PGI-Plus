//! PGI Plus — the suite the person asked the application to live in.
//!
//! Projet Plus is one module of a wider business suite (`Compta Plus`,
//! `Gestion Plus`, `Risk Plus`, `RH Plus`, `Learning Plus`, `GED&ON Plus`).
//! This module keeps the shared suite data in the same `GestionDb` as the
//! commercial directory, so one file still carries everything, and draws the
//! suite hub plus the five modules the rebuild did not have yet.
//!
//! The accounting module is not a mock ledger: its journal is derived from the
//! invoices and the expense records, so every accounting figure is explained
//! by a document the person can see in Gestion Plus.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, Frame, Id, Layout, Margin, Pos2, Rect, RichText, ScrollArea, Sense,
    Stroke, StrokeKind, TextEdit, Ui, Vec2,
};

use crate::model::*;
use crate::theme::*;
use crate::views::stat_card;
use crate::{parse_hex, truncate, App, CrmTab, MenuAction, TemplateKind, View};

pub const VAT_RATE: f64 = 20.0;

// --------------------------------------------------------------------- modules

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum SuiteModule {
    Compta,
    Gestion,
    Projet,
    Risk,
    Rh,
    Learning,
    Ged,
}

impl SuiteModule {
    pub const ALL: [SuiteModule; 7] = [
        SuiteModule::Compta,
        SuiteModule::Gestion,
        SuiteModule::Projet,
        SuiteModule::Risk,
        SuiteModule::Rh,
        SuiteModule::Learning,
        SuiteModule::Ged,
    ];

    pub fn key(self) -> &'static str {
        match self {
            SuiteModule::Compta => "compta",
            SuiteModule::Gestion => "gestion",
            SuiteModule::Projet => "projet",
            SuiteModule::Risk => "risk",
            SuiteModule::Rh => "rh",
            SuiteModule::Learning => "learning",
            SuiteModule::Ged => "ged",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            SuiteModule::Compta => "Compta Plus",
            SuiteModule::Gestion => "Gestion Plus",
            SuiteModule::Projet => "Projet Plus",
            SuiteModule::Risk => "Risk Plus",
            SuiteModule::Rh => "RH Plus",
            SuiteModule::Learning => "Learning Plus",
            SuiteModule::Ged => "GED&ON Plus",
        }
    }
    pub fn role(self) -> &'static str {
        match self {
            SuiteModule::Compta => "Comptabilité générale",
            SuiteModule::Gestion => "Gestion commerciale",
            SuiteModule::Projet => "Gestion de projet",
            SuiteModule::Risk => "Gestion des risques",
            SuiteModule::Rh => "Ressources humaines",
            SuiteModule::Learning => "E-learning",
            SuiteModule::Ged => "Gestion documentaire",
        }
    }
    /// The records this plugin connects to the rest of the suite.
    pub fn shares(self) -> &'static str {
        match self {
            SuiteModule::Compta => "Chaque facture et chaque dépense pointe vers son dossier ; le journal s'en déduit.",
            SuiteModule::Gestion => "Chaque devis et chaque facture porte le dossier et le client concernés.",
            SuiteModule::Projet => "Chaque tâche est reliée à son responsable et aux documents qu'elle porte.",
            SuiteModule::Risk => "Chaque risque est relié à son dossier et à son pilote.",
            SuiteModule::Rh => "Chaque contrat est relié à un collaborateur de l'annuaire commun.",
            SuiteModule::Learning => "Chaque inscription est reliée à un collaborateur et à son parcours.",
            SuiteModule::Ged => "Chaque document est relié au dossier qui l'a produit.",
        }
    }
    pub fn description(self) -> &'static str {
        match self {
            SuiteModule::Compta => "Journal, balance et dépenses alimentés par les factures.",
            SuiteModule::Gestion => "Clients, catalogue, devis et factures partagés.",
            SuiteModule::Projet => "Dossiers, tâches, planning, documents et budget.",
            SuiteModule::Risk => "Registre des risques, criticité et plans d'action.",
            SuiteModule::Rh => "Collaborateurs, contrats, capacité et affectations.",
            SuiteModule::Learning => "Parcours, inscriptions et progression des équipes.",
            SuiteModule::Ged => "Tous les documents des modules, classés et ouvrables.",
        }
    }
    pub fn icon(self) -> Icon {
        match self {
            SuiteModule::Compta => Icon::Euro,
            SuiteModule::Gestion => Icon::Building,
            SuiteModule::Projet => Icon::Portfolio,
            SuiteModule::Risk => Icon::Warning,
            SuiteModule::Rh => Icon::UserPlus,
            SuiteModule::Learning => Icon::Sparkle,
            SuiteModule::Ged => Icon::Clip,
        }
    }
    /// (soft background, ink, bar) — one pastel family per module.
    pub fn colors(self) -> (Color32, Color32, Color32) {
        match self {
            SuiteModule::Compta => (Color32::from_rgb(230, 244, 236), Color32::from_rgb(76, 148, 115), Color32::from_rgb(140, 200, 170)),
            SuiteModule::Gestion => (Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), Color32::from_rgb(140, 171, 232)),
            SuiteModule::Projet => (Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), Color32::from_rgb(183, 166, 235)),
            SuiteModule::Risk => (Color32::from_rgb(255, 238, 238), Color32::from_rgb(178, 88, 88), Color32::from_rgb(235, 150, 150)),
            SuiteModule::Rh => (Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), Color32::from_rgb(238, 176, 126)),
            SuiteModule::Learning => (Color32::from_rgb(238, 247, 234), Color32::from_rgb(103, 146, 82), Color32::from_rgb(163, 203, 142)),
            SuiteModule::Ged => (Color32::from_rgb(236, 244, 250), Color32::from_rgb(83, 126, 158), Color32::from_rgb(151, 190, 215)),
        }
    }
    pub fn view(self) -> View {
        match self {
            SuiteModule::Compta => View::Compta,
            SuiteModule::Gestion => View::Crm,
            SuiteModule::Projet => View::Dashboard,
            SuiteModule::Risk => View::Risk,
            SuiteModule::Rh => View::Rh,
            SuiteModule::Learning => View::Learning,
            SuiteModule::Ged => View::Ged,
        }
    }
}

// ------------------------------------------------------------------ connexions
//
// The person asked whether the PGI Plus plugins are really wired to the
// software. They are: every suite record points at a record of another module
// (a risk at a dossier, a contract at a collaborator, a document at its
// project). This layer *derives* those connections from the records instead of
// storing a second copy, so the list can never drift: rename a dossier, delete
// a document or add a task and the connections follow at once.
//
// The original app.asar has no suite at all (0 matches for "facture" and
// "tranche"); the wiring is the person's requested extension, built on the
// links the original workspace already carries (task.assignee,
// task.attachments, quote.clientId/projectId, TaskModal.tsx:506-609).

/// What a suite record points at inside the software.
#[derive(Clone, Debug, PartialEq)]
pub enum LinkTarget {
    /// Open a dossier (Projet Plus) on its dashboard.
    Project(String),
    /// Open a collaborator in RH Plus.
    Person(String),
    /// Open a task sheet inside its dossier.
    Task(String, String),
    /// Open a page, deck, PDF or workbook through its own module.
    Document(DocKind, String, String),
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum PluginState {
    /// Every reference of this plugin resolves.
    Relie,
    /// The plugin is wired, but some records still miss their counterpart.
    Partiel,
    /// Records exist, none of their references resolves.
    ARelier,
    /// The plugin has no records yet.
    Vide,
}

impl PluginState {
    pub fn label(self) -> &'static str {
        match self {
            PluginState::Relie => "Relié",
            PluginState::Partiel => "Partiel",
            PluginState::ARelier => "À relier",
            PluginState::Vide => "Sans donnée",
        }
    }
    pub fn colors(self) -> (Color32, Color32) {
        match self {
            PluginState::Relie => (Color32::from_rgb(230, 246, 237), Color32::from_rgb(58, 133, 94)),
            PluginState::Partiel => (Color32::from_rgb(255, 246, 224), Color32::from_rgb(160, 118, 42)),
            PluginState::ARelier => (Color32::from_rgb(255, 238, 238), Color32::from_rgb(178, 88, 88)),
            PluginState::Vide => (Color32::from_rgb(240, 240, 246), Color32::from_rgb(120, 118, 134)),
        }
    }
}

/// One live connection between a plugin record and a software record.
#[derive(Clone, Debug)]
pub struct PluginLink {
    /// The plugin the record belongs to.
    pub module: SuiteModule,
    pub source: String,
    pub source_detail: String,
    /// "Projet", "Collaborateur" or "Document".
    pub target_kind: &'static str,
    /// Resolved name, or what is missing when `target` is None.
    pub target_label: String,
    pub target_detail: String,
    /// None = the reference does not resolve (to be completed).
    pub target: Option<LinkTarget>,
}

impl PluginLink {
    pub fn is_linked(&self) -> bool {
        self.target.is_some()
    }
}

/// The connections attached to one plugin, with its linked/missing counts.
#[derive(Clone, Debug)]
pub struct PluginReport {
    pub module: SuiteModule,
    pub links: Vec<PluginLink>,
    pub linked: usize,
    pub missing: usize,
    pub state: PluginState,
}

fn project_named<'a>(projects: &'a [Workspace], id: &str) -> Option<&'a Workspace> {
    if id.trim().is_empty() {
        return None;
    }
    projects.iter().find(|p| p.id == id)
}

fn person_named<'a>(people: &'a [Person], id: &str) -> Option<&'a Person> {
    if id.trim().is_empty() {
        return None;
    }
    people.iter().find(|p| p.id == id)
}

fn project_link(projects: &[Workspace], id: &str) -> (Option<LinkTarget>, String, String) {
    match project_named(projects, id) {
        Some(p) => (
            Some(LinkTarget::Project(p.id.clone())),
            p.project_name.clone(),
            format!("{} tâche(s){}", p.tasks.len(), if p.client_name.trim().is_empty() { String::new() } else { format!(" · {}", p.client_name) }),
        ),
        None => (None, if id.trim().is_empty() { "Aucun dossier".into() } else { "Dossier introuvable".into() }, "à relier".into()),
    }
}

fn person_link(people: &[Person], id: &str) -> (Option<LinkTarget>, String, String) {
    match person_named(people, id) {
        Some(p) => (Some(LinkTarget::Person(p.id.clone())), p.name.clone(), p.role.clone()),
        None => (None, if id.trim().is_empty() { "Aucun collaborateur".into() } else { "Collaborateur introuvable".into() }, "à relier".into()),
    }
}

/// Every connection the seven plugins currently have. Pure: it reads the
/// records it is given and returns the list, which is what makes it testable.
pub fn suite_links(suite: &PgiData, projects: &[Workspace], people: &[Person], gestion: &GestionDb) -> Vec<PluginLink> {
    let mut out = Vec::new();

    // Gestion Plus: a quote or an invoice that belongs to a dossier.
    for q in &gestion.quotes {
        let (target, label, detail) = project_link(projects, &q.project_id);
        out.push(PluginLink {
            module: SuiteModule::Gestion,
            source: format!("Devis {}", q.number),
            source_detail: format!("{} · {}", q.status.label(), money(q.total())),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
    }
    for inv in &gestion.invoices {
        let (target, label, detail) = project_link(projects, &inv.project_id);
        out.push(PluginLink {
            module: SuiteModule::Gestion,
            source: format!("Facture {}", inv.number),
            source_detail: format!("{} · {}", gestion.client_name(&inv.client_id), money(inv.amount)),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    // Compta Plus: the journal is derived from invoices and expenses, so each
    // of those documents is the accounting line's connection.
    for inv in &gestion.invoices {
        let (target, label, detail) = project_link(projects, &inv.project_id);
        out.push(PluginLink {
            module: SuiteModule::Compta,
            source: format!("Écriture · {}", inv.number),
            source_detail: format!("produit · {}", money(inv.amount)),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
    }
    for e in &suite.expenses {
        let (target, label, detail) = project_link(projects, &e.project_id);
        out.push(PluginLink {
            module: SuiteModule::Compta,
            source: format!("Dépense {}", e.reference),
            source_detail: format!("{} · {}", e.category.label(), money(e.total())),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    // Projet Plus: tasks that name an owner and tasks that carry documents.
    for w in projects {
        for task in &w.tasks {
            let (target, label, detail) = person_link(people, &task.assignee);
            out.push(PluginLink {
                module: SuiteModule::Projet,
                source: format!("Tâche · {}", truncate(&task.title, 34)),
                source_detail: format!("{} · {}", w.project_name, w.status_name(task.status)),
                target_kind: "Collaborateur",
                target_label: label,
                target_detail: detail,
                target,
            });
            for att in &task.attachments {
                let (kind, title): (DocKind, Option<String>) = match att.kind {
                    AttachKind::Page => (DocKind::Page, w.pages.iter().find(|p| p.id == att.id).map(|p| p.title.clone())),
                    AttachKind::Deck => (DocKind::Deck, w.decks.iter().find(|d| d.id == att.id).map(|d| d.title.clone())),
                    AttachKind::Grid => (DocKind::Grid, w.gridbooks.iter().find(|g| g.id == att.id).map(|g| g.title.clone())),
                };
                let resolved = title.is_some();
                out.push(PluginLink {
                    module: SuiteModule::Projet,
                    source: format!("Tâche · {}", truncate(&task.title, 34)),
                    source_detail: format!("pièce jointe · {}", kind.label()),
                    target_kind: "Document",
                    target_label: title.unwrap_or_else(|| "Document introuvable".into()),
                    target_detail: if resolved { w.project_name.clone() } else { "à relier".into() },
                    target: if resolved { Some(LinkTarget::Document(kind, att.id.clone(), w.id.clone())) } else { None },
                });
            }
        }
    }

    // Risk Plus: each risk points at its dossier and its owner.
    for r in &suite.risks {
        let (target, label, detail) = project_link(projects, &r.project_id);
        out.push(PluginLink {
            module: SuiteModule::Risk,
            source: format!("Risque · {}", truncate(&r.title, 34)),
            source_detail: format!("{} · score {}", r.category.label(), r.score()),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
        let (target, label, detail) = person_link(people, &r.owner_id);
        out.push(PluginLink {
            module: SuiteModule::Risk,
            source: format!("Risque · {}", truncate(&r.title, 34)),
            source_detail: format!("pilote · {}", r.status.label()),
            target_kind: "Collaborateur",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    // RH Plus: contracts are attached to the shared team directory.
    for c in &suite.contracts {
        let (target, label, detail) = person_link(people, &c.person_id);
        out.push(PluginLink {
            module: SuiteModule::Rh,
            source: format!("Contrat · {}", c.contract_type),
            source_detail: format!("{:.0} h/sem · depuis {}", c.weekly_h, fmt_short(&c.start)),
            target_kind: "Collaborateur",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    // Learning Plus: enrolments are attached to the same people.
    for e in &suite.enrollments {
        let (target, label, detail) = person_link(people, &e.person_id);
        let course = suite.course(&e.course_id).map(|c| c.title.clone()).unwrap_or_else(|| "Parcours supprimé".into());
        out.push(PluginLink {
            module: SuiteModule::Learning,
            source: format!("Inscription · {}", truncate(&course, 30)),
            source_detail: format!("{} % · échéance {}", e.progress, fmt_short(&e.due)),
            target_kind: "Collaborateur",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    // GED&ON Plus: every document points back at the dossier that produced it.
    for d in ged_docs_in(projects) {
        let (target, label, detail) = project_link(projects, &d.project_id);
        out.push(PluginLink {
            module: SuiteModule::Ged,
            source: format!("{} · {}", d.kind.label(), truncate(&d.title, 30)),
            source_detail: d.detail.clone(),
            target_kind: "Projet",
            target_label: label,
            target_detail: detail,
            target,
        });
    }

    out
}

/// Group the connections by plugin and compute each plugin's state.
pub fn suite_link_report(links: Vec<PluginLink>) -> Vec<PluginReport> {
    SuiteModule::ALL
        .iter()
        .map(|m| {
            let of_module: Vec<PluginLink> = links.iter().filter(|l| l.module == *m).cloned().collect();
            let linked = of_module.iter().filter(|l| l.is_linked()).count();
            let missing = of_module.len() - linked;
            let state = if of_module.is_empty() {
                PluginState::Vide
            } else if linked == 0 {
                PluginState::ARelier
            } else if missing == 0 {
                PluginState::Relie
            } else {
                PluginState::Partiel
            };
            PluginReport { module: *m, links: of_module, linked, missing, state }
        })
        .collect()
}

/// Every page, deck, PDF and workbook of every dossier, newest first.
/// Shared by GED&ON Plus and by the connection layer so the two can never
/// list different documents.
pub fn ged_docs_in(projects: &[Workspace]) -> Vec<GedDoc> {
    let mut docs = Vec::new();
    for ws in projects {
        for page in &ws.pages {
            docs.push(GedDoc {
                kind: DocKind::Page,
                id: page.id.clone(),
                title: page.title.clone(),
                project_id: ws.id.clone(),
                project_name: ws.project_name.clone(),
                detail: format!("{} caractères", page.body.chars().count()),
                updated: page.updated_at,
            });
        }
        for deck in &ws.decks {
            docs.push(GedDoc {
                kind: DocKind::Deck,
                id: deck.id.clone(),
                title: deck.title.clone(),
                project_id: ws.id.clone(),
                project_name: ws.project_name.clone(),
                detail: format!("{} diapositive(s)", deck.slides.len()),
                updated: deck.updated_at,
            });
        }
        for pdf in &ws.pdfs {
            docs.push(GedDoc {
                kind: DocKind::Pdf,
                id: pdf.id.clone(),
                title: pdf.title.clone(),
                project_id: ws.id.clone(),
                project_name: ws.project_name.clone(),
                detail: format!("{} page(s) · {:.0} Ko", pdf.pages.len(), pdf.bytes as f64 / 1024.0),
                updated: pdf.imported_at,
            });
        }
        for book in &ws.gridbooks {
            docs.push(GedDoc {
                kind: DocKind::Grid,
                id: book.id.clone(),
                title: book.title.clone(),
                project_id: ws.id.clone(),
                project_name: ws.project_name.clone(),
                detail: format!("{} feuille(s)", book.sheets.len()),
                updated: book.updated_at,
            });
        }
    }
    docs.sort_by(|a, b| b.updated.cmp(&a.updated));
    docs
}

// ---------------------------------------------------------------------- risks

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum RiskCategory {
    Budget,
    Planning,
    Qualite,
    Securite,
    Conformite,
    Fournisseur,
    Technique,
    Ressources,
}

impl RiskCategory {
    pub const ALL: [RiskCategory; 8] = [
        RiskCategory::Budget,
        RiskCategory::Planning,
        RiskCategory::Qualite,
        RiskCategory::Securite,
        RiskCategory::Conformite,
        RiskCategory::Fournisseur,
        RiskCategory::Technique,
        RiskCategory::Ressources,
    ];
    pub fn label(self) -> &'static str {
        match self {
            RiskCategory::Budget => "Budget",
            RiskCategory::Planning => "Planning",
            RiskCategory::Qualite => "Qualité",
            RiskCategory::Securite => "Sécurité",
            RiskCategory::Conformite => "Conformité",
            RiskCategory::Fournisseur => "Fournisseur",
            RiskCategory::Technique => "Technique",
            RiskCategory::Ressources => "Ressources",
        }
    }
    pub fn key(self) -> &'static str {
        match self {
            RiskCategory::Budget => "budget",
            RiskCategory::Planning => "planning",
            RiskCategory::Qualite => "qualite",
            RiskCategory::Securite => "securite",
            RiskCategory::Conformite => "conformite",
            RiskCategory::Fournisseur => "fournisseur",
            RiskCategory::Technique => "technique",
            RiskCategory::Ressources => "ressources",
        }
    }
    pub fn from_key(s: &str) -> RiskCategory {
        match s {
            "budget" => RiskCategory::Budget,
            "planning" => RiskCategory::Planning,
            "qualite" => RiskCategory::Qualite,
            "securite" => RiskCategory::Securite,
            "conformite" => RiskCategory::Conformite,
            "fournisseur" => RiskCategory::Fournisseur,
            "technique" => RiskCategory::Technique,
            _ => RiskCategory::Ressources,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum RiskStatus {
    Open,
    Mitigated,
    Closed,
}

impl RiskStatus {
    pub fn label(self) -> &'static str {
        match self {
            RiskStatus::Open => "Ouvert",
            RiskStatus::Mitigated => "Maîtrisé",
            RiskStatus::Closed => "Clos",
        }
    }
    pub fn key(self) -> &'static str {
        match self {
            RiskStatus::Open => "open",
            RiskStatus::Mitigated => "mitigated",
            RiskStatus::Closed => "closed",
        }
    }
    pub fn from_key(s: &str) -> RiskStatus {
        match s {
            "mitigated" => RiskStatus::Mitigated,
            "closed" => RiskStatus::Closed,
            _ => RiskStatus::Open,
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum RiskLevel {
    Faible,
    Modere,
    Eleve,
    Critique,
}

impl RiskLevel {
    pub fn label(self) -> &'static str {
        match self {
            RiskLevel::Faible => "Faible",
            RiskLevel::Modere => "Modéré",
            RiskLevel::Eleve => "Élevé",
            RiskLevel::Critique => "Critique",
        }
    }
    pub fn colors(self) -> (Color32, Color32) {
        match self {
            RiskLevel::Faible => (Color32::from_rgb(230, 246, 237), Color32::from_rgb(58, 133, 94)),
            RiskLevel::Modere => (Color32::from_rgb(255, 246, 224), Color32::from_rgb(170, 128, 52)),
            RiskLevel::Eleve => (Color32::from_rgb(255, 235, 226), Color32::from_rgb(190, 102, 62)),
            RiskLevel::Critique => (Color32::from_rgb(253, 228, 232), Color32::from_rgb(178, 70, 86)),
        }
    }
}

#[derive(Clone, Debug)]
pub struct RiskItem {
    pub id: String,
    pub project_id: String,
    pub title: String,
    pub category: RiskCategory,
    pub probability: u8,
    pub impact: u8,
    pub status: RiskStatus,
    pub owner_id: String,
    pub due: String,
    pub mitigation: String,
}

impl RiskItem {
    pub fn score(&self) -> u8 {
        self.probability.clamp(1, 5) * self.impact.clamp(1, 5)
    }
    pub fn level(&self) -> RiskLevel {
        match self.score() {
            20..=u8::MAX => RiskLevel::Critique,
            12..=19 => RiskLevel::Eleve,
            6..=11 => RiskLevel::Modere,
            _ => RiskLevel::Faible,
        }
    }
}

// -------------------------------------------------------------------- expenses

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum ExpenseCategory {
    Salaires,
    Achats,
    Logiciels,
    Locaux,
    Marketing,
    SousTraitance,
    Autre,
}

impl ExpenseCategory {
    pub const ALL: [ExpenseCategory; 7] = [
        ExpenseCategory::Salaires,
        ExpenseCategory::Achats,
        ExpenseCategory::Logiciels,
        ExpenseCategory::Locaux,
        ExpenseCategory::Marketing,
        ExpenseCategory::SousTraitance,
        ExpenseCategory::Autre,
    ];
    pub fn label(self) -> &'static str {
        match self {
            ExpenseCategory::Salaires => "Salaires",
            ExpenseCategory::Achats => "Achats",
            ExpenseCategory::Logiciels => "Logiciels",
            ExpenseCategory::Locaux => "Locaux",
            ExpenseCategory::Marketing => "Marketing",
            ExpenseCategory::SousTraitance => "Sous-traitance",
            ExpenseCategory::Autre => "Autre",
        }
    }
    pub fn key(self) -> &'static str {
        match self {
            ExpenseCategory::Salaires => "salaires",
            ExpenseCategory::Achats => "achats",
            ExpenseCategory::Logiciels => "logiciels",
            ExpenseCategory::Locaux => "locaux",
            ExpenseCategory::Marketing => "marketing",
            ExpenseCategory::SousTraitance => "soustraitance",
            ExpenseCategory::Autre => "autre",
        }
    }
    pub fn from_key(s: &str) -> ExpenseCategory {
        match s {
            "salaires" => ExpenseCategory::Salaires,
            "achats" => ExpenseCategory::Achats,
            "logiciels" => ExpenseCategory::Logiciels,
            "locaux" => ExpenseCategory::Locaux,
            "marketing" => ExpenseCategory::Marketing,
            "soustraitance" => ExpenseCategory::SousTraitance,
            _ => ExpenseCategory::Autre,
        }
    }
    /// The French general-ledger root used by the derived journal.
    pub fn account(self) -> &'static str {
        match self {
            ExpenseCategory::Salaires => "641",
            ExpenseCategory::Achats => "601",
            ExpenseCategory::Logiciels => "651",
            ExpenseCategory::Locaux => "613",
            ExpenseCategory::Marketing => "623",
            ExpenseCategory::SousTraitance => "611",
            ExpenseCategory::Autre => "658",
        }
    }
}

#[derive(Clone, Debug)]
pub struct Expense {
    pub id: String,
    pub reference: String,
    pub date: String,
    pub label: String,
    pub category: ExpenseCategory,
    pub amount_ht: f64,
    pub vat_rate: f64,
    pub project_id: String,
    pub supplier: String,
    pub paid: bool,
}

impl Expense {
    pub fn vat(&self) -> f64 {
        self.amount_ht * self.vat_rate / 100.0
    }
    pub fn total(&self) -> f64 {
        self.amount_ht + self.vat()
    }
}

// -------------------------------------------------------------------- learning

#[derive(Clone, Debug)]
pub struct TrainingCourse {
    pub id: String,
    pub title: String,
    pub category: String,
    pub duration_h: f64,
    pub level: String,
    pub description: String,
}

#[derive(Clone, Debug)]
pub struct Enrollment {
    pub id: String,
    pub course_id: String,
    pub person_id: String,
    pub progress: i32,
    pub due: String,
}

impl Enrollment {
    pub fn label(&self) -> &'static str {
        match self.progress {
            p if p >= 100 => "Terminé",
            0 => "À démarrer",
            _ => "En cours",
        }
    }
}

// -------------------------------------------------------------------- HR files

#[derive(Clone, Debug)]
pub struct HrContract {
    pub person_id: String,
    pub contract_type: String,
    pub weekly_h: f64,
    pub day_cost: f64,
    pub start: String,
}

// ------------------------------------------------------------- persistent data

#[derive(Clone, Debug, Default)]
pub struct PgiData {
    pub risks: Vec<RiskItem>,
    pub expenses: Vec<Expense>,
    pub courses: Vec<TrainingCourse>,
    pub enrollments: Vec<Enrollment>,
    pub contracts: Vec<HrContract>,
}

impl PgiData {
    pub fn is_empty(&self) -> bool {
        self.risks.is_empty()
            && self.expenses.is_empty()
            && self.courses.is_empty()
            && self.enrollments.is_empty()
            && self.contracts.is_empty()
    }

    pub fn seed() -> PgiData {
        PgiData {
            risks: vec![
                RiskItem {
                    id: "rk1".into(),
                    project_id: "prj-main".into(),
                    title: "Retard de la livraison des maquettes".into(),
                    category: RiskCategory::Planning,
                    probability: 4,
                    impact: 4,
                    status: RiskStatus::Open,
                    owner_id: "u2".into(),
                    due: "2026-12-05".into(),
                    mitigation: "Point hebdomadaire et renfort design sur deux jours.".into(),
                },
                RiskItem {
                    id: "rk2".into(),
                    project_id: "prj-main".into(),
                    title: "Dépassement du budget d'intégration".into(),
                    category: RiskCategory::Budget,
                    probability: 3,
                    impact: 5,
                    status: RiskStatus::Open,
                    owner_id: "u1".into(),
                    due: "2026-12-12".into(),
                    mitigation: "Suivi mensuel des engagements et validation avant achat.".into(),
                },
                RiskItem {
                    id: "rk3".into(),
                    project_id: "prj-main".into(),
                    title: "Non-conformité RGPD des formulaires".into(),
                    category: RiskCategory::Conformite,
                    probability: 4,
                    impact: 5,
                    status: RiskStatus::Open,
                    owner_id: "u3".into(),
                    due: "2026-11-28".into(),
                    mitigation: "Revue juridique et bandeau de consentement avant mise en ligne.".into(),
                },
                RiskItem {
                    id: "rk4".into(),
                    project_id: "prj-main".into(),
                    title: "Indisponibilité du serveur de recette".into(),
                    category: RiskCategory::Technique,
                    probability: 3,
                    impact: 3,
                    status: RiskStatus::Open,
                    owner_id: "u4".into(),
                    due: "2026-12-18".into(),
                    mitigation: "Environnement de secours et sauvegarde quotidienne.".into(),
                },
                RiskItem {
                    id: "rk5".into(),
                    project_id: String::new(),
                    title: "Fuite de données client".into(),
                    category: RiskCategory::Securite,
                    probability: 2,
                    impact: 5,
                    status: RiskStatus::Mitigated,
                    owner_id: "u3".into(),
                    due: "2026-12-20".into(),
                    mitigation: "Chiffrement au repos et revue des accès trimestrielle.".into(),
                },
                RiskItem {
                    id: "rk6".into(),
                    project_id: String::new(),
                    title: "Dépendance à un fournisseur unique".into(),
                    category: RiskCategory::Fournisseur,
                    probability: 2,
                    impact: 4,
                    status: RiskStatus::Open,
                    owner_id: "u5".into(),
                    due: "2027-01-15".into(),
                    mitigation: "Deuxième source qualifiée pour l'hébergement.".into(),
                },
                RiskItem {
                    id: "rk7".into(),
                    project_id: "prj-main".into(),
                    title: "Perte de compétence clé sur la data".into(),
                    category: RiskCategory::Ressources,
                    probability: 2,
                    impact: 4,
                    status: RiskStatus::Mitigated,
                    owner_id: "u6".into(),
                    due: "2026-12-31".into(),
                    mitigation: "Documentation des traitements et binôme de secours.".into(),
                },
                RiskItem {
                    id: "rk8".into(),
                    project_id: "prj-main".into(),
                    title: "Sous-estimation des tests de recette".into(),
                    category: RiskCategory::Qualite,
                    probability: 3,
                    impact: 4,
                    status: RiskStatus::Open,
                    owner_id: "u4".into(),
                    due: "2026-12-08".into(),
                    mitigation: "Scénarios de recette validés avec le client.".into(),
                },
            ],
            expenses: vec![
                Expense {
                    id: "ex1".into(),
                    reference: "DEP-2026-001".into(),
                    date: "2026-11-02".into(),
                    label: "Salaires équipe projet — novembre".into(),
                    category: ExpenseCategory::Salaires,
                    amount_ht: 9_600.0,
                    vat_rate: 0.0,
                    project_id: "prj-main".into(),
                    supplier: "Masse salariale".into(),
                    paid: true,
                },
                Expense {
                    id: "ex2".into(),
                    reference: "DEP-2026-002".into(),
                    date: "2026-11-03".into(),
                    label: "Licences Projet Plus et Risk Plus".into(),
                    category: ExpenseCategory::Logiciels,
                    amount_ht: 1_240.0,
                    vat_rate: 20.0,
                    project_id: "prj-main".into(),
                    supplier: "Atelier Logiciel".into(),
                    paid: true,
                },
                Expense {
                    id: "ex3".into(),
                    reference: "DEP-2026-003".into(),
                    date: "2026-11-05".into(),
                    label: "Loyer du coworking — novembre".into(),
                    category: ExpenseCategory::Locaux,
                    amount_ht: 2_400.0,
                    vat_rate: 20.0,
                    project_id: String::new(),
                    supplier: "Horizon Coworking".into(),
                    paid: true,
                },
                Expense {
                    id: "ex4".into(),
                    reference: "DEP-2026-004".into(),
                    date: "2026-11-14".into(),
                    label: "Sous-traitance design système".into(),
                    category: ExpenseCategory::SousTraitance,
                    amount_ht: 3_500.0,
                    vat_rate: 20.0,
                    project_id: "prj-main".into(),
                    supplier: "Studio Lumen".into(),
                    paid: false,
                },
                Expense {
                    id: "ex5".into(),
                    reference: "DEP-2026-005".into(),
                    date: "2026-11-18".into(),
                    label: "Campagne de lancement".into(),
                    category: ExpenseCategory::Marketing,
                    amount_ht: 850.0,
                    vat_rate: 20.0,
                    project_id: "prj-main".into(),
                    supplier: "Presse & Co".into(),
                    paid: true,
                },
                Expense {
                    id: "ex6".into(),
                    reference: "DEP-2026-006".into(),
                    date: "2026-11-24".into(),
                    label: "Matériel de démonstration".into(),
                    category: ExpenseCategory::Achats,
                    amount_ht: 2_100.0,
                    vat_rate: 20.0,
                    project_id: String::new(),
                    supplier: "Nordik Labs".into(),
                    paid: false,
                },
            ],
            courses: vec![
                TrainingCourse {
                    id: "fc1".into(),
                    title: "Sécurité et gestes au poste".into(),
                    category: "Sécurité".into(),
                    duration_h: 3.5,
                    level: "Tous".into(),
                    description: "Les réflexes de sécurité et les incidents à signaler.".into(),
                },
                TrainingCourse {
                    id: "fc2".into(),
                    title: "Excel avancé — tableaux croisés".into(),
                    category: "Bureautique".into(),
                    duration_h: 7.0,
                    level: "Intermédiaire".into(),
                    description: "Croiser les données de projet et construire un tableau de bord.".into(),
                },
                TrainingCourse {
                    id: "fc3".into(),
                    title: "Conduite de projet agile".into(),
                    category: "Management".into(),
                    duration_h: 14.0,
                    level: "Confirmé".into(),
                    description: "Priorisation, rituels et pilotage par la valeur.".into(),
                },
                TrainingCourse {
                    id: "fc4".into(),
                    title: "RGPD et protection des données".into(),
                    category: "Conformité".into(),
                    duration_h: 4.0,
                    level: "Tous".into(),
                    description: "Les obligations concrètes pour les projets clients.".into(),
                },
                TrainingCourse {
                    id: "fc5".into(),
                    title: "Management de proximité".into(),
                    category: "Management".into(),
                    duration_h: 7.0,
                    level: "Intermédiaire".into(),
                    description: "Entretiens, feedback et gestion des priorités d'équipe.".into(),
                },
            ],
            enrollments: vec![
                Enrollment { id: "fe1".into(), course_id: "fc4".into(), person_id: "u1".into(), progress: 100, due: "2026-11-20".into() },
                Enrollment { id: "fe2".into(), course_id: "fc3".into(), person_id: "u1".into(), progress: 60, due: "2026-12-15".into() },
                Enrollment { id: "fe3".into(), course_id: "fc2".into(), person_id: "u5".into(), progress: 40, due: "2026-12-10".into() },
                Enrollment { id: "fe4".into(), course_id: "fc4".into(), person_id: "u3".into(), progress: 80, due: "2026-11-30".into() },
                Enrollment { id: "fe5".into(), course_id: "fc1".into(), person_id: "u4".into(), progress: 100, due: "2026-11-12".into() },
                Enrollment { id: "fe6".into(), course_id: "fc1".into(), person_id: "u2".into(), progress: 0, due: "2026-12-22".into() },
                Enrollment { id: "fe7".into(), course_id: "fc5".into(), person_id: "u1".into(), progress: 25, due: "2027-01-10".into() },
                Enrollment { id: "fe8".into(), course_id: "fc3".into(), person_id: "u6".into(), progress: 55, due: "2026-12-20".into() },
                Enrollment { id: "fe9".into(), course_id: "fc4".into(), person_id: "u5".into(), progress: 100, due: "2026-11-25".into() },
                Enrollment { id: "fe10".into(), course_id: "fc2".into(), person_id: "u6".into(), progress: 10, due: "2027-01-05".into() },
            ],
            contracts: vec![
                HrContract { person_id: "u1".into(), contract_type: "CDI".into(), weekly_h: 35.0, day_cost: 480.0, start: "2024-03-01".into() },
                HrContract { person_id: "u2".into(), contract_type: "CDI".into(), weekly_h: 35.0, day_cost: 420.0, start: "2024-09-16".into() },
                HrContract { person_id: "u3".into(), contract_type: "CDI".into(), weekly_h: 35.0, day_cost: 450.0, start: "2025-01-06".into() },
                HrContract { person_id: "u4".into(), contract_type: "CDI".into(), weekly_h: 35.0, day_cost: 450.0, start: "2025-04-14".into() },
                HrContract { person_id: "u5".into(), contract_type: "CDD".into(), weekly_h: 28.0, day_cost: 380.0, start: "2026-02-02".into() },
                HrContract { person_id: "u6".into(), contract_type: "Freelance".into(), weekly_h: 21.0, day_cost: 520.0, start: "2026-05-11".into() },
            ],
        }
    }

    pub fn absorb(&mut self, other: &PgiData) {
        for r in &other.risks {
            if !self.risks.iter().any(|x| x.id == r.id) {
                self.risks.push(r.clone());
            }
        }
        for e in &other.expenses {
            if !self.expenses.iter().any(|x| x.id == e.id) {
                self.expenses.push(e.clone());
            }
        }
        for c in &other.courses {
            if !self.courses.iter().any(|x| x.id == c.id) {
                self.courses.push(c.clone());
            }
        }
        for e in &other.enrollments {
            if !self.enrollments.iter().any(|x| x.id == e.id) {
                self.enrollments.push(e.clone());
            }
        }
        for c in &other.contracts {
            if !self.contracts.iter().any(|x| x.person_id == c.person_id) {
                self.contracts.push(c.clone());
            }
        }
    }

    /// The suite block of `projects.ppplus`. The `SUITE` marker is written by
    /// the caller so an empty suite is still recognised as intentional.
    pub fn serialize(&self) -> String {
        let mut s = String::new();
        for r in &self.risks {
            s.push_str(&format!(
                "RISK\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&r.id),
                esc(&r.project_id),
                esc(&r.title),
                r.category.key(),
                r.probability,
                r.impact,
                r.status.key(),
                esc(&r.owner_id),
                esc(&r.due),
                esc(&r.mitigation)
            ));
        }
        for e in &self.expenses {
            s.push_str(&format!(
                "EXPENSE\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&e.id),
                esc(&e.reference),
                esc(&e.date),
                esc(&e.label),
                e.category.key(),
                e.amount_ht,
                e.vat_rate,
                esc(&e.project_id),
                esc(&e.supplier),
                if e.paid { 1 } else { 0 }
            ));
        }
        for c in &self.courses {
            s.push_str(&format!(
                "COURSE\t{}\t{}\t{}\t{}\t{}\t{}\n",
                esc(&c.id),
                esc(&c.title),
                esc(&c.category),
                c.duration_h,
                esc(&c.level),
                esc(&c.description)
            ));
        }
        for e in &self.enrollments {
            s.push_str(&format!(
                "ENROLL\t{}\t{}\t{}\t{}\t{}\n",
                esc(&e.id),
                esc(&e.course_id),
                esc(&e.person_id),
                e.progress,
                esc(&e.due)
            ));
        }
        for c in &self.contracts {
            s.push_str(&format!(
                "CONTRACT\t{}\t{}\t{}\t{}\t{}\n",
                esc(&c.person_id),
                esc(&c.contract_type),
                c.weekly_h,
                c.day_cost,
                esc(&c.start)
            ));
        }
        s
    }

    pub fn push_line(&mut self, f: &[&str]) -> bool {
        match f.first().copied() {
            Some("RISK") if f.len() >= 11 => self.risks.push(RiskItem {
                id: unesc(f[1]),
                project_id: unesc(f[2]),
                title: unesc(f[3]),
                category: RiskCategory::from_key(f[4]),
                probability: f[5].parse().unwrap_or(3).clamp(1, 5),
                impact: f[6].parse().unwrap_or(3).clamp(1, 5),
                status: RiskStatus::from_key(f[7]),
                owner_id: unesc(f[8]),
                due: unesc(f[9]),
                mitigation: unesc(f[10]),
            }),
            Some("EXPENSE") if f.len() >= 11 => self.expenses.push(Expense {
                id: unesc(f[1]),
                reference: unesc(f[2]),
                date: unesc(f[3]),
                label: unesc(f[4]),
                category: ExpenseCategory::from_key(f[5]),
                amount_ht: f[6].parse().unwrap_or(0.0),
                vat_rate: f[7].parse().unwrap_or(VAT_RATE),
                project_id: unesc(f[8]),
                supplier: unesc(f[9]),
                paid: f[10] == "1",
            }),
            Some("COURSE") if f.len() >= 7 => self.courses.push(TrainingCourse {
                id: unesc(f[1]),
                title: unesc(f[2]),
                category: unesc(f[3]),
                duration_h: f[4].parse().unwrap_or(0.0),
                level: unesc(f[5]),
                description: unesc(f[6]),
            }),
            Some("ENROLL") if f.len() >= 6 => self.enrollments.push(Enrollment {
                id: unesc(f[1]),
                course_id: unesc(f[2]),
                person_id: unesc(f[3]),
                progress: f[4].parse().unwrap_or(0).clamp(0, 100),
                due: unesc(f[5]),
            }),
            Some("CONTRACT") if f.len() >= 6 => self.contracts.push(HrContract {
                person_id: unesc(f[1]),
                contract_type: unesc(f[2]),
                weekly_h: f[3].parse().unwrap_or(35.0),
                day_cost: f[4].parse().unwrap_or(0.0),
                start: unesc(f[5]),
            }),
            _ => return false,
        }
        true
    }

    pub fn critical_open(&self) -> usize {
        self.risks.iter().filter(|r| r.level() == RiskLevel::Critique && r.status != RiskStatus::Closed).count()
    }
    pub fn open_risks(&self) -> usize {
        self.risks.iter().filter(|r| r.status == RiskStatus::Open).count()
    }
    pub fn mitigated_risks(&self) -> usize {
        self.risks.iter().filter(|r| r.status == RiskStatus::Mitigated).count()
    }
    pub fn average_score(&self) -> f64 {
        if self.risks.is_empty() {
            0.0
        } else {
            self.risks.iter().map(|r| r.score() as f64).sum::<f64>() / self.risks.len() as f64
        }
    }
    pub fn risk(&self, id: &str) -> Option<&RiskItem> {
        self.risks.iter().find(|r| r.id == id)
    }
    pub fn contract(&self, person_id: &str) -> Option<&HrContract> {
        self.contracts.iter().find(|c| c.person_id == person_id)
    }
    pub fn enrollments_for(&self, person_id: &str) -> Vec<&Enrollment> {
        self.enrollments.iter().filter(|e| e.person_id == person_id).collect()
    }
    pub fn course(&self, id: &str) -> Option<&TrainingCourse> {
        self.courses.iter().find(|c| c.id == id)
    }
    pub fn course_enrollments(&self, course_id: &str) -> Vec<&Enrollment> {
        self.enrollments.iter().filter(|e| e.course_id == course_id).collect()
    }
    pub fn course_average(&self, course_id: &str) -> i32 {
        let list = self.course_enrollments(course_id);
        if list.is_empty() {
            0
        } else {
            list.iter().map(|e| e.progress).sum::<i32>() / list.len() as i32
        }
    }
    pub fn completed(&self) -> usize {
        self.enrollments.iter().filter(|e| e.progress >= 100).count()
    }
    pub fn next_expense_reference(&self) -> String {
        let max = self
            .expenses
            .iter()
            .filter_map(|e| e.reference.rsplit('-').next().and_then(|n| n.parse::<u32>().ok()))
            .max()
            .unwrap_or(0);
        format!("DEP-2026-{:03}", max + 1)
    }

    /// Wire the risks that name no dossier to `project_id`. Only empty
    /// references are filled: a stale id is left visible so the person can see
    /// that a dossier disappeared instead of having it silently rewritten.
    pub fn attach_orphan_risks(&mut self, project_id: &str) -> usize {
        let mut n = 0;
        for r in &mut self.risks {
            if r.project_id.trim().is_empty() {
                r.project_id = project_id.to_string();
                n += 1;
            }
        }
        n
    }

    /// Same rule for the expense records feeding Compta Plus.
    pub fn attach_orphan_expenses(&mut self, project_id: &str) -> usize {
        let mut n = 0;
        for e in &mut self.expenses {
            if e.project_id.trim().is_empty() {
                e.project_id = project_id.to_string();
                n += 1;
            }
        }
        n
    }
}

// ------------------------------------------------------- derived accounting

#[derive(Clone, Debug)]
pub struct JournalLine {
    pub date: String,
    pub piece: String,
    pub account: String,
    pub label: String,
    pub debit: f64,
    pub credit: f64,
}

#[derive(Clone, Debug)]
pub struct BalanceRow {
    pub account: String,
    pub label: &'static str,
    pub debit: f64,
    pub credit: f64,
}

impl BalanceRow {
    pub fn solde(&self) -> f64 {
        self.debit - self.credit
    }
}

pub fn account_label(code: &str) -> &'static str {
    match code {
        "401" => "Fournisseurs",
        "411" => "Clients",
        "512" => "Banque",
        "601" => "Achats",
        "611" => "Sous-traitance",
        "613" => "Locaux",
        "623" => "Marketing",
        "641" => "Salaires",
        "651" => "Logiciels",
        "658" => "Autres charges",
        "706" => "Prestations de services",
        "44566" => "TVA déductible",
        "44571" => "TVA collectée",
        _ => "Divers",
    }
}

fn split_ttc(ttc: f64) -> (f64, f64) {
    let ht = ttc / (1.0 + VAT_RATE / 100.0);
    (ht, ttc - ht)
}

impl GestionDb {
    /// Every invoice and expense becomes a double-entry journal line.
    /// Invoices are TTC: 411 debit, 706 and 44571 credits. Expenses are HT:
    /// 6xx and 44566 debits, 401 credit. A paid document adds its cash leg.
    pub fn journal(&self) -> Vec<JournalLine> {
        let mut lines = Vec::new();
        for inv in &self.invoices {
            let (ht, vat) = split_ttc(inv.amount);
            let client = self.client(&inv.client_id).map(|c| c.name.clone()).unwrap_or_else(|| inv.client_id.clone());
            lines.push(JournalLine {
                date: inv.date.clone(),
                piece: inv.number.clone(),
                account: "411".into(),
                label: format!("Facture {} — {}", inv.number, client),
                debit: inv.amount,
                credit: 0.0,
            });
            lines.push(JournalLine {
                date: inv.date.clone(),
                piece: inv.number.clone(),
                account: "706".into(),
                label: format!("{} — {}", inv.label, inv.project_name),
                debit: 0.0,
                credit: ht,
            });
            lines.push(JournalLine {
                date: inv.date.clone(),
                piece: inv.number.clone(),
                account: "44571".into(),
                label: format!("TVA collectée sur {}", inv.number),
                debit: 0.0,
                credit: vat,
            });
            if inv.paid {
                lines.push(JournalLine {
                    date: inv.due_date.clone(),
                    piece: inv.number.clone(),
                    account: "512".into(),
                    label: format!("Encaissement {}", inv.number),
                    debit: inv.amount,
                    credit: 0.0,
                });
                lines.push(JournalLine {
                    date: inv.due_date.clone(),
                    piece: inv.number.clone(),
                    account: "411".into(),
                    label: format!("Solde client {}", inv.number),
                    debit: 0.0,
                    credit: inv.amount,
                });
            }
        }
        for exp in &self.suite.expenses {
            let account = exp.category.account();
            let ttc = exp.total();
            let vat = exp.vat();
            lines.push(JournalLine {
                date: exp.date.clone(),
                piece: exp.reference.clone(),
                account: account.into(),
                label: format!("{} — {}", exp.label, exp.supplier),
                debit: exp.amount_ht,
                credit: 0.0,
            });
            if vat.abs() > 0.004 {
                lines.push(JournalLine {
                    date: exp.date.clone(),
                    piece: exp.reference.clone(),
                    account: "44566".into(),
                    label: format!("TVA déductible sur {}", exp.reference),
                    debit: vat,
                    credit: 0.0,
                });
            }
            lines.push(JournalLine {
                date: exp.date.clone(),
                piece: exp.reference.clone(),
                account: "401".into(),
                label: format!("Fournisseur {} — {}", exp.supplier, exp.reference),
                debit: 0.0,
                credit: ttc,
            });
            if exp.paid {
                lines.push(JournalLine {
                    date: exp.date.clone(),
                    piece: exp.reference.clone(),
                    account: "401".into(),
                    label: format!("Règlement {}", exp.reference),
                    debit: ttc,
                    credit: 0.0,
                });
                lines.push(JournalLine {
                    date: exp.date.clone(),
                    piece: exp.reference.clone(),
                    account: "512".into(),
                    label: format!("Paiement {}", exp.reference),
                    debit: 0.0,
                    credit: ttc,
                });
            }
        }
        lines.sort_by(|a, b| a.date.cmp(&b.date).then(a.piece.cmp(&b.piece)).then(a.account.cmp(&b.account)));
        lines
    }

    pub fn revenue_ht(&self) -> f64 {
        self.invoices.iter().map(|i| split_ttc(i.amount).0).sum()
    }
    pub fn vat_collected(&self) -> f64 {
        self.invoices.iter().map(|i| split_ttc(i.amount).1).sum()
    }
    pub fn expense_ht(&self) -> f64 {
        self.suite.expenses.iter().map(|e| e.amount_ht).sum()
    }
    pub fn vat_deductible(&self) -> f64 {
        self.suite.expenses.iter().map(Expense::vat).sum()
    }
    pub fn result_ht(&self) -> f64 {
        self.revenue_ht() - self.expense_ht()
    }
    pub fn vat_due(&self) -> f64 {
        self.vat_collected() - self.vat_deductible()
    }
    pub fn receivables(&self) -> f64 {
        self.invoices.iter().filter(|i| !i.paid).map(|i| i.amount).sum()
    }
    pub fn balance(&self) -> Vec<BalanceRow> {
        let mut rows: Vec<BalanceRow> = Vec::new();
        for line in self.journal() {
            match rows.iter_mut().find(|r| r.account == line.account) {
                Some(row) => {
                    row.debit += line.debit;
                    row.credit += line.credit;
                }
                None => rows.push(BalanceRow {
                    account: line.account.clone(),
                    label: account_label(&line.account),
                    debit: line.debit,
                    credit: line.credit,
                }),
            }
        }
        rows.sort_by(|a, b| a.account.cmp(&b.account));
        rows
    }
    pub fn journal_totals(&self) -> (f64, f64) {
        self.journal().iter().fold((0.0, 0.0), |(d, c), l| (d + l.debit, c + l.credit))
    }
}

// ------------------------------------------------------------------- documents

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum DocKind {
    Page,
    Deck,
    Pdf,
    Grid,
}

impl DocKind {
    pub const ALL: [DocKind; 4] = [DocKind::Page, DocKind::Deck, DocKind::Pdf, DocKind::Grid];
    pub fn key(self) -> &'static str {
        match self {
            DocKind::Page => "page",
            DocKind::Deck => "deck",
            DocKind::Pdf => "pdf",
            DocKind::Grid => "grid",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            DocKind::Page => "Page Wordcraft",
            DocKind::Deck => "Présentation Deckcraft",
            DocKind::Pdf => "PDF importé",
            DocKind::Grid => "Classeur Gridcraft",
        }
    }
    pub fn short(self) -> &'static str {
        match self {
            DocKind::Page => "Page",
            DocKind::Deck => "Deck",
            DocKind::Pdf => "PDF",
            DocKind::Grid => "Classeur",
        }
    }
    pub fn icon(self) -> Icon {
        match self {
            DocKind::Page => Icon::Doc,
            DocKind::Deck => Icon::Presentation,
            DocKind::Pdf => Icon::Pdf,
            DocKind::Grid => Icon::Table,
        }
    }
    pub fn view(self) -> View {
        match self {
            DocKind::Page => View::Docs,
            DocKind::Deck => View::Presentation,
            DocKind::Pdf => View::Pdf,
            DocKind::Grid => View::Table,
        }
    }
}

#[derive(Clone, Debug)]
pub struct GedDoc {
    pub kind: DocKind,
    pub id: String,
    pub title: String,
    pub project_id: String,
    pub project_name: String,
    pub detail: String,
    pub updated: i64,
}

// ---------------------------------------------------------------------- drafts

#[derive(Clone)]
pub struct RiskDraft {
    pub project_id: String,
    pub title: String,
    pub category: RiskCategory,
    pub probability: u8,
    pub impact: u8,
    pub owner_id: String,
    pub mitigation: String,
    pub due: String,
}

impl Default for RiskDraft {
    fn default() -> Self {
        RiskDraft {
            project_id: String::new(),
            title: String::new(),
            category: RiskCategory::Planning,
            probability: 3,
            impact: 3,
            owner_id: "u1".into(),
            mitigation: String::new(),
            due: add_days(&today_str(), 14),
        }
    }
}

#[derive(Clone)]
pub struct ExpenseDraft {
    pub label: String,
    pub supplier: String,
    pub category: ExpenseCategory,
    pub amount_ht: String,
    pub vat_rate: String,
    pub date: String,
    pub project_id: String,
}

impl Default for ExpenseDraft {
    fn default() -> Self {
        ExpenseDraft {
            label: String::new(),
            supplier: String::new(),
            category: ExpenseCategory::Achats,
            amount_ht: String::new(),
            vat_rate: "20".into(),
            date: today_str(),
            project_id: String::new(),
        }
    }
}

#[derive(Clone)]
pub struct CourseDraft {
    pub title: String,
    pub category: String,
    pub duration_h: String,
    pub level: String,
    pub description: String,
}

impl Default for CourseDraft {
    fn default() -> Self {
        CourseDraft {
            title: String::new(),
            category: "Management".into(),
            duration_h: "7".into(),
            level: "Tous".into(),
            description: String::new(),
        }
    }
}

// ------------------------------------------------------------------ formatting

pub fn money(v: f64) -> String {
    let neg = v < -0.004;
    let a = v.abs();
    let raw = format!("{a:.2}");
    let (int, dec) = raw.split_once('.').unwrap_or((raw.as_str(), "00"));
    let mut grouped = String::new();
    for (i, c) in int.chars().rev().enumerate() {
        if i > 0 && i % 3 == 0 {
            grouped.push('\u{202f}');
        }
        grouped.push(c);
    }
    let grouped: String = grouped.chars().rev().collect();
    format!("{}{},{} €", if neg { "−" } else { "" }, grouped, dec)
}

pub fn hours(v: f64) -> String {
    if (v - v.round()).abs() < 0.05 {
        format!("{:.0} h", v)
    } else {
        format!("{v:.1} h").replace('.', ",")
    }
}

/// One decimal with the French comma (scores, averages).
pub fn decimal1(v: f64) -> String {
    format!("{v:.1}").replace('.', ",")
}

pub fn parse_money(s: &str) -> Option<f64> {
    let cleaned: String = s.chars().filter(|c| !c.is_whitespace() && *c != '\u{202f}' && *c != '\u{00a0}').collect();
    let cleaned = cleaned.replace(',', ".");
    cleaned.parse::<f64>().ok().filter(|v| v.is_finite() && *v >= 0.0)
}

pub fn valid_date(s: &str) -> bool {
    let b = s.as_bytes();
    if b.len() != 10 || b[4] != b'-' || b[7] != b'-' {
        return false;
    }
    let y: i32 = s[0..4].parse().unwrap_or(0);
    let m: u32 = s[5..7].parse().unwrap_or(0);
    let d: u32 = s[8..10].parse().unwrap_or(0);
    (2000..=2100).contains(&y) && (1..=12).contains(&m) && (1..=31).contains(&d)
}

fn ts_date(ms: i64) -> String {
    if ms <= 0 {
        "—".into()
    } else {
        fmt_short(&date_str(ms.div_euclid(86_400_000)))
    }
}

// ---------------------------------------------------------------- view helpers

/// A visible hairline for the white content panel. `t.line` is a white
/// highlight meant for the glass panels, so it disappears on white cards.
fn card_line() -> Color32 {
    Color32::from_rgba_unmultiplied(126, 116, 155, 46)
}

fn table_cell(ui: &mut Ui, w: f32, text: &str, font: egui::FontId, color: Color32, align: Align2) {    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, 24.0), Sense::hover());
    let pos = if align == Align2::RIGHT_CENTER {
        rect.right_center() - Vec2::new(4.0, 0.0)
    } else if align == Align2::LEFT_CENTER {
        rect.left_center() + Vec2::new(4.0, 0.0)
    } else {
        rect.center()
    };
    ui.painter().text(pos, align, text, font, color);
}

fn table_row(ui: &mut Ui, _t: &Theme, width: f32, index: usize, height: f32, add: impl FnOnce(&mut Ui)) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, height), Sense::hover());
    if index % 2 == 1 {
        ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 78));
    }
    let inner = rect.shrink2(Vec2::new(4.0, 0.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
        ui.spacing_mut().item_spacing.x = 0.0;
        ui.horizontal_centered(|ui| add(ui));
    });
}

fn mini_button(ui: &mut Ui, t: &Theme, label: &str, strong: bool) -> bool {
    let galley = ui.painter().layout_no_wrap(label.to_string(), regular(8.6), if strong { t.accent.ink } else { t.muted });
    let w = galley.size().x + 14.0;
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, 20.0), Sense::click());
    let fill = if resp.hovered() {
        Color32::from_rgba_unmultiplied(255, 255, 255, 200)
    } else if strong {
        Color32::from_rgba_unmultiplied(255, 255, 255, 165)
    } else {
        Color32::from_rgba_unmultiplied(255, 255, 255, 110)
    };
    ui.painter().rect_filled(rect, CornerRadius::same(7), fill);
    ui.painter().rect_stroke(rect, CornerRadius::same(7), Stroke::new(1.0, card_line()), StrokeKind::Inside);
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if strong { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

fn status_pill(ui: &mut Ui, text: &str, fg: Color32, bg: Color32, width: f32) -> Rect {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 20.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(9), bg);
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, text, regular(8.2), fg);
    rect
}

fn field_label(ui: &mut Ui, t: &Theme, text: &str) {
    ui.label(RichText::new(text).font(regular(8.6)).color(t.faint));
}

fn form_card(ui: &mut Ui, t: &Theme, add: impl FnOnce(&mut Ui)) {
    Frame::new()
        .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 175))
        .corner_radius(CornerRadius::same(14))
        .inner_margin(Margin::same(12))
        .stroke(Stroke::new(1.0, card_line()))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            // TextEdit paints its frame with these two visuals; without them a
            // white input on the white form is invisible.
            ui.visuals_mut().extreme_bg_color = Color32::from_rgb(247, 245, 252);
            ui.visuals_mut().widgets.inactive.bg_stroke = Stroke::new(1.0, card_line());
            ui.visuals_mut().widgets.hovered.bg_stroke = Stroke::new(1.0, t.accent.deep);
            add(ui);
        });
}

fn search_box(ui: &mut Ui, t: &Theme, value: &mut String, hint: &str, width: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 30.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 160));
    ui.painter().rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.0, t.line), StrokeKind::Inside);
    paint_icon(ui.painter(), Pos2::new(rect.left() + 15.0, rect.center().y), 9.0, Icon::Search, t.faint);
    let inner = Rect::from_min_max(Pos2::new(rect.left() + 28.0, rect.top() + 4.0), Pos2::new(rect.right() - 6.0, rect.bottom() - 3.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
        ui.add(TextEdit::singleline(value).hint_text(hint).frame(false).desired_width(inner.width()).font(regular(9.8)));
    });
}

fn module_heading(ui: &mut Ui, t: &Theme, m: SuiteModule, subtitle: &str) {
    let (r, _) = ui.allocate_exact_size(Vec2::splat(38.0), Sense::hover());
    let (soft, ink, _) = m.colors();
    ui.painter().rect_filled(r, CornerRadius::same(12), soft);
    paint_icon(ui.painter(), r.center(), 12.0, m.icon(), ink);
    ui.add_space(4.0);
    ui.vertical(|ui| {
        ui.label(RichText::new(m.label()).font(semibold(24.0)).color(t.ink));
        ui.label(RichText::new(subtitle).font(regular(10.8)).color(t.muted));
    });
}

fn kpi_chip(ui: &mut Ui, t: &Theme, text: &str) {
    let galley = ui.painter().layout_no_wrap(text.to_string(), regular(8.6), t.faint);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 18.0, 20.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 140));
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, t.faint);
}

fn module_card(
    ui: &mut Ui,
    t: &Theme,
    m: SuiteModule,
    current: bool,
    kpi: &str,
    state: PluginState,
    links: usize,
    missing: usize,
    w: f32,
) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, 142.0), Sense::click());
    glass_panel(ui.painter(), rect, t, 16, current);
    let (soft, ink, bar) = m.colors();
    if current {
        ui.painter().rect_stroke(rect.shrink(1.5), CornerRadius::same(15), Stroke::new(1.4, bar), StrokeKind::Inside);
    } else if resp.hovered() {
        ui.painter().rect_stroke(rect.shrink(1.5), CornerRadius::same(15), Stroke::new(1.2, t.line), StrokeKind::Inside);
    }
    let icon_rect = Rect::from_min_size(rect.min + Vec2::new(14.0, 13.0), Vec2::splat(30.0));
    ui.painter().rect_filled(icon_rect, CornerRadius::same(10), soft);
    paint_icon(ui.painter(), icon_rect.center(), 10.0, m.icon(), ink);
    ui.painter().text(Pos2::new(icon_rect.right() + 9.0, rect.top() + 22.0), Align2::LEFT_CENTER, m.label(), semibold(12.2), t.ink);
    ui.painter().text(Pos2::new(icon_rect.right() + 9.0, rect.top() + 37.0), Align2::LEFT_CENTER, m.role(), regular(8.8), t.faint);
    // The pill says whether the plugin is wired to the software, not merely
    // whether it exists: that was the person's question.
    let pill_text = format!("{} · {}", state.label(), links);
    let pill_w = 82.0;
    let (state_bg, state_fg) = state.colors();
    let pill = Rect::from_min_size(Pos2::new(rect.right() - pill_w - 12.0, rect.top() + 14.0), Vec2::new(pill_w, 19.0));
    ui.painter().rect_filled(pill, CornerRadius::same(9), state_bg);
    ui.painter().text(pill.center(), Align2::CENTER_CENTER, pill_text, regular(7.8), state_fg);
    if current {
        ui.painter().circle_filled(Pos2::new(rect.right() - 56.0, rect.top() + 42.0), 3.0, bar);
        ui.painter().text(Pos2::new(rect.right() - 50.0, rect.top() + 42.0), Align2::LEFT_CENTER, "ouvert", regular(7.6), t.faint);
    }
    ui.painter().text(Pos2::new(rect.left() + 15.0, rect.top() + 65.0), Align2::LEFT_CENTER, truncate(m.description(), 58), regular(9.0), t.muted);
    ui.painter().line_segment(
        [Pos2::new(rect.left() + 14.0, rect.top() + 82.0), Pos2::new(rect.right() - 14.0, rect.top() + 82.0)],
        Stroke::new(1.0, Color32::from_rgba_unmultiplied(120, 110, 150, 24)),
    );
    ui.painter().text(Pos2::new(rect.left() + 15.0, rect.top() + 101.0), Align2::LEFT_CENTER, truncate(kpi, 34), semibold(10.2), t.ink);
    if missing > 0 {
        let (mbg, mfg) = PluginState::Partiel.colors();
        let badge = Rect::from_min_size(Pos2::new(rect.right() - 82.0, rect.top() + 92.0), Vec2::new(70.0, 18.0));
        ui.painter().rect_filled(badge, CornerRadius::same(8), mbg);
        ui.painter().text(badge.center(), Align2::CENTER_CENTER, format!("{missing} à relier"), regular(7.6), mfg);
    } else {
        ui.painter().text(
            Pos2::new(rect.right() - 14.0, rect.top() + 101.0),
            Align2::RIGHT_CENTER,
            "aucun lien manquant",
            regular(7.6),
            t.faint,
        );
    }
    ui.painter().text(
        Pos2::new(rect.left() + 15.0, rect.bottom() - 15.0),
        Align2::LEFT_CENTER,
        if current { "Module ouvert · retrouver la vue" } else { "Ouvrir le module →" },
        regular(8.8),
        if current { ink } else { t.accent.ink },
    );
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

fn flow_card(ui: &mut Ui, t: &Theme, from: &str, to: &str, detail: &str, count: usize, w: f32) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, 58.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
    }
    ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
    ui.painter().circle_filled(Pos2::new(rect.left() + 20.0, rect.center().y), 11.0, Color32::from_rgba_unmultiplied(255, 255, 255, 190));
    paint_icon(ui.painter(), Pos2::new(rect.left() + 20.0, rect.center().y), 7.0, Icon::Link, t.accent.ink);
    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.top() + 19.0), Align2::LEFT_CENTER, format!("{from} → {to}"), semibold(9.8), t.ink);
    ui.painter().text(Pos2::new(rect.left() + 38.0, rect.top() + 35.0), Align2::LEFT_CENTER, truncate(detail, ((w - 116.0) / 5.0).max(20.0) as usize), regular(8.5), t.faint);
    let badge = Rect::from_center_size(Pos2::new(rect.right() - 22.0, rect.center().y), Vec2::splat(26.0));
    ui.painter().rect_filled(badge, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 175));
    ui.painter().text(badge.center(), Align2::CENTER_CENTER, count.to_string(), semibold(9.5), t.accent.ink);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

fn suite_tab(ui: &mut Ui, t: &Theme, label: &str, icon: Icon, active: bool) -> bool {
    let galley = ui.painter().layout_no_wrap(label.to_string(), if active { semibold(10.2) } else { regular(10.2) }, if active { t.accent.ink } else { t.muted });
    let w = galley.size().x + 40.0;
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, 30.0), Sense::click());
    if active || resp.hovered() {
        ui.painter().rect_filled(
            rect,
            CornerRadius::same(9),
            if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 105) },
        );
    }
    if active {
        ui.painter().rect_filled(Rect::from_min_size(rect.left_top() + Vec2::new(1.0, 7.0), Vec2::new(3.0, 16.0)), CornerRadius::same(2), t.accent.deep);
    }
    paint_icon(ui.painter(), Pos2::new(rect.left() + 15.0, rect.center().y), 8.0, icon, if active { t.accent.ink } else { t.faint });
    ui.painter().galley(Pos2::new(rect.left() + 27.0, rect.center().y - galley.size().y * 0.5), galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

// ----------------------------------------------------------------- application

impl App {
    fn module_active(&self, m: SuiteModule) -> bool {
        match m {
            SuiteModule::Compta => self.view == View::Compta,
            SuiteModule::Gestion => self.view == View::Crm,
            SuiteModule::Projet => self.view != View::Crm && self.view != View::Suite && !self.view.is_suite(),
            SuiteModule::Risk => self.view == View::Risk,
            SuiteModule::Rh => self.view == View::Rh,
            SuiteModule::Learning => self.view == View::Learning,
            SuiteModule::Ged => self.view == View::Ged,
        }
    }

    fn module_kpi(&self, m: SuiteModule) -> String {
        match m {
            SuiteModule::Compta => {
                let lines = self.gestion.journal().len();
                format!("{lines} écritures · {} dépenses", self.gestion.suite.expenses.len())
            }
            SuiteModule::Gestion => format!(
                "{} clients · {} devis · {} factures",
                self.gestion.clients.len(),
                self.gestion.quotes.len(),
                self.gestion.invoices.len()
            ),
            SuiteModule::Projet => {
                let open: usize = self.projects.iter().enumerate().map(|(i, p)| {
                    let w = if i == self.active_project { &self.ws } else { p };
                    w.tasks.iter().filter(|t| t.status != Status::Done).count()
                }).sum();
                format!("{} dossiers · {open} tâches ouvertes", self.projects.len())
            }
            SuiteModule::Risk => format!(
                "{} risques · {} critiques",
                self.gestion.suite.risks.len(),
                self.gestion.suite.critical_open()
            ),
            SuiteModule::Rh => format!(
                "{} collaborateurs · {} contrats",
                self.people.len(),
                self.gestion.suite.contracts.len()
            ),
            SuiteModule::Learning => format!(
                "{} parcours · {} inscriptions",
                self.gestion.suite.courses.len(),
                self.gestion.suite.enrollments.len()
            ),
            SuiteModule::Ged => {
                let docs = self.ged_docs();
                let attachments: usize = self.projects.iter().map(|p| p.tasks.iter().map(|t| t.attachments.len()).sum::<usize>()).sum();
                format!("{} documents · {} pièces jointes", docs.len(), attachments)
            }
        }
    }

    pub fn suite_tabstrip(&mut self, ui: &mut Ui, t: &Theme) {
        let mut go: Option<View> = None;
        ui.horizontal(|ui| {
            ScrollArea::horizontal().id_salt("pgi_suite_tabs").show(ui, |ui| {
                ui.horizontal(|ui| {
                    if suite_tab(ui, t, "PGI Plus", Icon::Box, self.view == View::Suite) {
                        go = Some(View::Suite);
                    }
                    ui.add_space(2.0);
                    for m in SuiteModule::ALL {
                        if suite_tab(ui, t, m.label(), m.icon(), self.module_active(m)) {
                            go = Some(m.view());
                        }
                    }
                    ui.add_space(4.0);
                    if suite_tab(ui, t, "Connexions", Icon::Link, self.view == View::Links) {
                        go = Some(View::Links);
                    }
                });
            });
        });
        if let Some(v) = go {
            self.go(v);
        }
    }

    pub fn suite_hub(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let reports = self.pgi_report();
        let wired = reports.iter().filter(|r| r.linked > 0).count();
        let linked_total: usize = reports.iter().map(|r| r.linked).sum();
        let missing_total: usize = reports.iter().map(|r| r.missing).sum();
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_hub")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(if self.suite_bottom { 250.0 } else { 0.0 });
        }
        let mut open_module: Option<SuiteModule> = None;
        let mut open_view: Option<View> = None;
        let mut repair_all = false;
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 350.0).max(420.0));
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(38.0), Sense::hover());
                        gradient_rect(ui.painter(), r, Color32::from_rgb(205, 192, 250), Color32::from_rgb(168, 219, 211));
                        ui.painter().rect_stroke(r, CornerRadius::same(12), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 220)), StrokeKind::Inside);
                        ui.painter().text(r.center(), Align2::CENTER_CENTER, "PGI", semibold(9.5), Color32::from_rgb(58, 48, 86));
                        ui.add_space(5.0);
                        ui.vertical(|ui| {
                            ui.label(RichText::new("PGI Plus").font(semibold(25.0)).color(t.ink));
                            ui.label(RichText::new("La suite de gestion intégrée : sept modules aujourd'hui, une seule base extensible.").font(regular(11.0)).color(t.muted));
                        });
                    });
                    ui.add_space(7.0);
                    ui.horizontal(|ui| {
                        kpi_chip(ui, t, &format!("{wired} / 7 plugins branchés"));
                        kpi_chip(ui, t, "Base commune PPLUSM2");
                        kpi_chip(ui, t, "Projet Plus 1.9");
                        kpi_chip(ui, t, "Sans compte, tout reste sur ce poste");
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if primary_button(ui, t, "Nouveau projet", Some(Icon::Plus)).clicked() {
                        self.apply_action(MenuAction::NewProject);
                    }
                    ui.add_space(6.0);
                    if ghost_button(ui, t, "Connexions PGI", Some(Icon::Link)).clicked() {
                        open_view = Some(View::Links);
                    }
                    ui.add_space(6.0);
                    if ghost_button(ui, t, "Ouvrir Gestion Plus", Some(Icon::Building)).clicked() {
                        open_view = Some(View::Crm);
                    }
                });
            });
            ui.add_space(12.0);

            let gap = 8.0;
            let w = ((width - gap * 4.0) / 5.0).max(150.0);
            let (debit, credit) = self.gestion.journal_totals();
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(
                    ui, t, w, "CA facturé", &money(self.gestion.invoiced_total()), &format!("{} facture(s)", self.gestion.invoices.len()), Icon::Euro,
                    Color32::from_rgb(230, 244, 236), Color32::from_rgb(76, 148, 115), 0.0, Color32::from_rgb(140, 200, 170),
                );
                stat_card(
                    ui, t, w, "Résultat HT", &money(self.gestion.result_ht()), "produits − charges", Icon::Chart,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232),
                );
                stat_card(
                    ui, t, w, "Risques critiques", &self.gestion.suite.critical_open().to_string(), &format!("{} risques ouverts", self.gestion.suite.open_risks()), Icon::Warning,
                    Color32::from_rgb(255, 238, 238), Color32::from_rgb(178, 88, 88), 0.0, Color32::from_rgb(235, 150, 150),
                );
                stat_card(
                    ui, t, w, "Collaborateurs", &self.people.len().to_string(), &format!("{} formations en cours", self.gestion.suite.enrollments.iter().filter(|e| e.progress > 0 && e.progress < 100).count()), Icon::UserPlus,
                    Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), 0.0, Color32::from_rgb(238, 176, 126),
                );
                stat_card(
                    ui, t, w, "Documents", &self.ged_docs().len().to_string(), "dans GED&ON Plus", Icon::Clip,
                    Color32::from_rgb(236, 244, 250), Color32::from_rgb(83, 126, 158), 0.0, Color32::from_rgb(151, 190, 215),
                );
            });
            ui.add_space(10.0);

            ui.horizontal(|ui| {
                ui.label(RichText::new("Modules de la suite").font(semibold(13.0)).color(t.ink));
                ui.add_space(6.0);
                ui.label(RichText::new("un clic ouvre le module ; Projet Plus reste le dossier ouvert").font(regular(9.2)).color(t.faint));
            });
            ui.add_space(8.0);
            let card_w = ((width - 20.0) / 3.0).max(250.0);
            for chunk in SuiteModule::ALL.chunks(3) {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 10.0;
                    for m in chunk {
                        let current = self.module_active(*m);
                        let kpi = self.module_kpi(*m);
                        let report = reports.iter().find(|r| r.module == *m);
                        let (state, links, missing) = report
                            .map(|r| (r.state, r.linked, r.missing))
                            .unwrap_or((PluginState::Vide, 0, 0));
                        if module_card(ui, t, *m, current, &kpi, state, links, missing, card_w) {
                            open_module = Some(*m);
                        }
                    }
                });
                ui.add_space(8.0);
            }

            form_card(ui, t, |ui| {
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(10), Color32::from_rgb(240, 235, 252));
                    paint_icon(ui.painter(), r.center(), 9.0, Icon::Link, Color32::from_rgb(122, 100, 176));
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        ui.label(
                            RichText::new(format!("{wired} plugins sur 7 sont branchés sur la base commune · {linked_total} connexions actives"))
                                .font(semibold(10.4))
                                .color(t.ink),
                        );
                        ui.label(
                            RichText::new(if missing_total > 0 {
                                format!("{missing_total} référence(s) attendent encore un dossier ou un collaborateur : la page Connexions dit lesquelles et permet de les relier.")
                            } else {
                                "Toutes les références sont résolues : chaque risque, contrat, formation et document pointe vers son dossier.".to_string()
                            })
                            .font(regular(8.8))
                            .color(t.faint),
                        );
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Voir les connexions", Some(Icon::ArrowRight)).clicked() {
                            open_view = Some(View::Links);
                        }
                        if missing_total > 0 {
                            ui.add_space(6.0);
                            if ghost_button(ui, t, "Relier au dossier ouvert", Some(Icon::Link)).clicked() {
                                repair_all = true;
                            }
                        }
                    });
                });
            });
            ui.add_space(12.0);

            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("Flux entre les modules").font(semibold(13.0)).color(t.ink));
                ui.add_space(6.0);
                ui.label(RichText::new("la donnée saisie une fois circule dans toute la suite").font(regular(9.2)).color(t.faint));
            });
            ui.add_space(8.0);
            let flow_w = ((width - 10.0) / 2.0).max(330.0);
            let accepted_linked = self.gestion.quotes.iter().filter(|q| q.status == QuoteStatus::Accepted && !q.project_id.is_empty()).count();
            let open_tasks: usize = self.projects.iter().enumerate().map(|(i, p)| {
                let w = if i == self.active_project { &self.ws } else { p };
                w.tasks.iter().filter(|t| t.status != Status::Done && !t.assignee.is_empty()).count()
            }).sum();
            let flows: [(&str, &str, String, usize, View); 6] = [
                ("Gestion Plus", "Projet Plus", "devis acceptés qui pilotent un dossier".into(), accepted_linked, View::Crm),
                ("Gestion Plus", "Compta Plus", "factures reprises dans le journal".into(), self.gestion.invoices.len(), View::Compta),
                ("Projet Plus", "Risk Plus", "risques rattachés à un projet".into(), self.gestion.suite.risks.iter().filter(|r| !r.project_id.is_empty()).count(), View::Risk),
                ("Projet Plus", "RH Plus", "tâches ouvertes affectées à un collaborateur".into(), open_tasks, View::Rh),
                ("RH Plus", "Learning Plus", "inscriptions aux parcours de formation".into(), self.gestion.suite.enrollments.len(), View::Learning),
                ("Tous les modules", "GED&ON Plus", "documents référencés et ouvrables".into(), self.ged_docs().len(), View::Ged),
            ];
            for pair in flows.chunks(2) {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 10.0;
                    for (from, to, detail, count, view) in pair {
                        if flow_card(ui, t, from, to, detail, *count, flow_w) {
                            open_view = Some(*view);
                        }
                    }
                });
                ui.add_space(7.0);
            }

            ui.add_space(6.0);
            form_card(ui, t, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Une base, sept métiers").font(semibold(11.0)).color(t.ink));
                    ui.add_space(6.0);
                    kpi_chip(ui, t, &format!("{:.0} écritures équilibrées", debit.max(credit)));
                });
                ui.add_space(4.0);
                ui.label(
                    RichText::new("Les clients, devis et factures viennent de Gestion Plus. Le journal de Compta Plus en découle, Risk Plus y rattache ses risques, RH Plus ses contrats et ses affectations, Learning Plus ses parcours, et GED&ON Plus rassemble les pages, présentations, PDF et classeurs produits dans Projet Plus. Tout est enregistré dans projects.ppplus : aucun compte, aucun cloud. La même base accueillera les prochains modules de la suite (qualité, paie, immobilier…) sans changer le fichier.")
                        .font(regular(9.2))
                        .color(t.muted),
                );
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    kpi_chip(ui, t, &format!("Débit {} = Crédit {}", money(debit), money(credit)));
                    kpi_chip(ui, t, "TVA 20 %");
                    kpi_chip(ui, t, "Export et serveur local conservés");
                });
            });
            ui.add_space(8.0);
        });
        if repair_all {
            self.pgi_attach_orphans();
        }
        if let Some(m) = open_module {
            self.go(m.view());
        } else if let Some(v) = open_view {
            self.go(v);
        }
    }

    pub fn compta_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_compta")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 320.0).max(420.0));
                    module_heading(ui, t, SuiteModule::Compta, "Comptabilité générale alimentée par Gestion Plus : factures, encaissements et dépenses.");
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        let (links, missing, state) = self.pgi_module_status(SuiteModule::Compta);
                        linked_chip(ui, t, state, links, missing);
                        kpi_chip(ui, t, "Exercice 2026");
                        kpi_chip(ui, t, "TVA 20 %");
                        kpi_chip(ui, t, &format!("{} factures", self.gestion.invoices.len()));
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if self.compta_tab == ComptaTab::Depenses {
                        if primary_button(ui, t, "Nouvelle dépense", Some(Icon::Plus)).clicked() {
                            self.expense_form = Some(ExpenseDraft::default());
                        }
                    } else if ghost_button(ui, t, "Voir les factures", Some(Icon::Doc)).clicked() {
                        self.crm_tab = CrmTab::Invoices;
                        self.go(View::Crm);
                    }
                });
            });
            ui.add_space(10.0);

            let gap = 8.0;
            let w = ((width - gap * 4.0) / 5.0).max(150.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(
                    ui, t, w, "Produits HT", &money(self.gestion.revenue_ht()), "factures / 1,20", Icon::Euro,
                    Color32::from_rgb(230, 244, 236), Color32::from_rgb(76, 148, 115), 0.0, Color32::from_rgb(140, 200, 170),
                );
                stat_card(
                    ui, t, w, "Charges HT", &money(self.gestion.expense_ht()), &format!("{} dépenses", self.gestion.suite.expenses.len()), Icon::Box,
                    Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), 0.0, Color32::from_rgb(238, 176, 126),
                );
                stat_card(
                    ui, t, w, "Résultat HT", &money(self.gestion.result_ht()), "produits − charges", Icon::Chart,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232),
                );
                stat_card(
                    ui, t, w, "TVA à décaisser", &money(self.gestion.vat_due()), "collectée − déductible", Icon::Save,
                    Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235),
                );
                stat_card(
                    ui, t, w, "Créances", &money(self.gestion.receivables()), "factures non encaissées", Icon::Timeline,
                    Color32::from_rgb(255, 235, 226), Color32::from_rgb(190, 102, 62), 0.0, Color32::from_rgb(235, 160, 120),
                );
            });
            ui.add_space(10.0);

            ui.horizontal(|ui| {
                for tab in ComptaTab::ALL {
                    let count = match tab {
                        ComptaTab::Journal => self.gestion.journal().len(),
                        ComptaTab::Balance => self.gestion.balance().len(),
                        ComptaTab::Depenses => self.gestion.suite.expenses.len(),
                    };
                    if compta_tab_chip(ui, t, tab.label(), count, self.compta_tab == tab).clicked() {
                        self.compta_tab = tab;
                    }
                    ui.add_space(2.0);
                }
            });
            ui.add_space(8.0);

            match self.compta_tab {
                ComptaTab::Journal => self.compta_journal(ui, t, width),
                ComptaTab::Balance => self.compta_balance(ui, t, width),
                ComptaTab::Depenses => self.compta_expenses(ui, t, width),
            }
            ui.add_space(10.0);
        });
    }

    fn compta_journal(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        let lines = self.gestion.journal();
        let (debit, credit) = self.gestion.journal_totals();
        form_card(ui, t, |ui| {
            let label_w = (width - 80.0 - 102.0 - 118.0 - 96.0 - 96.0).max(140.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                table_cell(ui, 64.0, "Date", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 102.0, "Pièce", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 118.0, "Compte", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, label_w, "Libellé", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 96.0, "Débit", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 96.0, "Crédit", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
            });
            ui.add_space(2.0);
            for (i, line) in lines.iter().enumerate() {
                table_row(ui, t, width - 24.0, i, 26.0, |ui| {
                    table_cell(ui, 64.0, &fmt_short(&line.date), regular(8.8), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, 102.0, &line.piece, regular(8.6), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, 118.0, &format!("{} · {}", line.account, account_label(&line.account)), regular(8.6), t.ink, Align2::LEFT_CENTER);
                    table_cell(ui, label_w, &truncate(&line.label, (label_w / 4.6) as usize), regular(8.7), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, 96.0, &if line.debit > 0.004 { money(line.debit) } else { String::new() }, regular(8.7), t.ink, Align2::RIGHT_CENTER);
                    table_cell(ui, 96.0, &if line.credit > 0.004 { money(line.credit) } else { String::new() }, regular(8.7), t.ink, Align2::RIGHT_CENTER);
                });
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                table_cell(ui, 64.0 + 102.0 + 118.0 + label_w, "Total du journal", semibold(9.0), t.ink, Align2::RIGHT_CENTER);
                table_cell(ui, 96.0, &money(debit), semibold(9.0), t.accent.ink, Align2::RIGHT_CENTER);
                table_cell(ui, 96.0, &money(credit), semibold(9.0), t.accent.ink, Align2::RIGHT_CENTER);
            });
            ui.add_space(2.0);
            let balanced = (debit - credit).abs() < 0.01;
            ui.label(
                RichText::new(if balanced {
                    "Journal équilibré : chaque facture et chaque dépense portent leur contrepartie."
                } else {
                    "Écart détecté : vérifiez la TVA et les dates."
                })
                .font(regular(8.6))
                .color(if balanced { t.faint } else { Color32::from_rgb(178, 70, 86) }),
            );
        });
    }

    fn compta_balance(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        let rows = self.gestion.balance();
        form_card(ui, t, |ui| {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                table_cell(ui, 84.0, "Compte", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, (width - 84.0 - 110.0 - 110.0 - 104.0).max(140.0), "Intitulé", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 110.0, "Débit", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 110.0, "Crédit", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 104.0, "Solde", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
            });
            ui.add_space(2.0);
            let label_w = (width - 84.0 - 110.0 - 110.0 - 104.0).max(140.0);
            for (i, row) in rows.iter().enumerate() {
                table_row(ui, t, width - 24.0, i, 26.0, |ui| {
                    table_cell(ui, 84.0, &row.account, regular(8.8), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, label_w, row.label, regular(8.8), t.ink, Align2::LEFT_CENTER);
                    table_cell(ui, 110.0, &money(row.debit), regular(8.7), t.ink, Align2::RIGHT_CENTER);
                    table_cell(ui, 110.0, &money(row.credit), regular(8.7), t.ink, Align2::RIGHT_CENTER);
                    let solde = row.solde();
                    table_cell(ui, 104.0, &money(solde), semibold(8.7), if solde < -0.004 { Color32::from_rgb(178, 70, 86) } else { t.ink }, Align2::RIGHT_CENTER);
                });
            }
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                kpi_chip(ui, t, &format!("Produits {}", money(self.gestion.revenue_ht())));
                kpi_chip(ui, t, &format!("Charges {}", money(self.gestion.expense_ht())));
                kpi_chip(ui, t, &format!("Résultat {}", money(self.gestion.result_ht())));
                kpi_chip(ui, t, &format!("TVA due {}", money(self.gestion.vat_due())));
            });
        });
    }

    fn compta_expenses(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        if let Some(mut form) = self.expense_form.take() {
            let mut cancel = false;
            let mut save = false;
            form_card(ui, t, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Nouvelle dépense").font(semibold(11.5)).color(t.ink));
                    ui.add_space(6.0);
                    kpi_chip(ui, t, "écriture 6xx + TVA 44566");
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        field_label(ui, t, "Libellé");
                        ui.add(TextEdit::singleline(&mut form.label).hint_text("Achat, salaire, loyer…").desired_width(260.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Fournisseur");
                        ui.add(TextEdit::singleline(&mut form.supplier).hint_text("Nom du fournisseur").desired_width(180.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Catégorie");
                        egui::ComboBox::from_id_salt("pgi_expense_cat")
                            .width(130.0)
                            .selected_text(form.category.label())
                            .show_ui(ui, |ui| {
                                for c in ExpenseCategory::ALL {
                                    ui.selectable_value(&mut form.category, c, c.label());
                                }
                            });
                    });
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        field_label(ui, t, "Montant HT (€)");
                        ui.add(TextEdit::singleline(&mut form.amount_ht).hint_text("1 250,00").desired_width(110.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "TVA (%)");
                        ui.add(TextEdit::singleline(&mut form.vat_rate).desired_width(60.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Date");
                        ui.add(TextEdit::singleline(&mut form.date).desired_width(100.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Projet");
                        let projects = self.projects.iter().map(|p| (p.id.clone(), p.project_name.clone())).collect::<Vec<_>>();
                        let selected = projects.iter().find(|(id, _)| *id == form.project_id).map(|(_, n)| n.clone()).unwrap_or_else(|| "Hors projet".into());
                        egui::ComboBox::from_id_salt("pgi_expense_project")
                            .width(170.0)
                            .selected_text(selected)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut form.project_id, String::new(), "Hors projet");
                                for (id, name) in &projects {
                                    ui.selectable_value(&mut form.project_id, id.clone(), name);
                                }
                            });
                    });
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if primary_button(ui, t, "Enregistrer la dépense", Some(Icon::Check)).clicked() {
                        save = true;
                    }
                    ui.add_space(4.0);
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        cancel = true;
                    }
                });
            });
            if cancel {
                self.expense_form = None;
            } else if save {
                match parse_money(&form.amount_ht) {
                    Some(amount) if !form.label.trim().is_empty() => {
                        let vat = parse_money(&form.vat_rate).unwrap_or(VAT_RATE);
                        let reference = self.gestion.suite.next_expense_reference();
                        self.gestion.suite.expenses.push(Expense {
                            id: new_id("ex"),
                            reference,
                            date: if valid_date(&form.date) { form.date.clone() } else { today_str() },
                            label: form.label.trim().to_string(),
                            category: form.category,
                            amount_ht: amount,
                            vat_rate: vat.clamp(0.0, 100.0),
                            project_id: form.project_id.clone(),
                            supplier: form.supplier.trim().to_string(),
                            paid: false,
                        });
                        self.expense_form = None;
                        self.mark_changed();
                        self.toast("Dépense enregistrée : le journal et la balance sont recalculés.");
                    }
                    _ => {
                        self.toast("Indiquez un libellé et un montant HT supérieur à zéro.");
                        self.expense_form = Some(form);
                    }
                }
            } else {
                self.expense_form = Some(form);
            }
            ui.add_space(8.0);
        }

        let expenses = self.gestion.suite.expenses.clone();
        form_card(ui, t, |ui| {
            let label_w = (width - 64.0 - 92.0 - 110.0 - 92.0 - 78.0 - 96.0 - 84.0 - 64.0).max(120.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = 0.0;
                table_cell(ui, 64.0, "Date", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 92.0, "Pièce", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, label_w, "Libellé", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 110.0, "Catégorie", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                table_cell(ui, 92.0, "HT", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 78.0, "TVA", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 96.0, "TTC", semibold(8.4), t.faint, Align2::RIGHT_CENTER);
                table_cell(ui, 84.0, "État", semibold(8.4), t.faint, Align2::CENTER_CENTER);
                table_cell(ui, 64.0, "", semibold(8.4), t.faint, Align2::CENTER_CENTER);
            });
            ui.add_space(2.0);
            let mut pay: Option<String> = None;
            let mut remove: Option<(String, String)> = None;
            for (i, exp) in expenses.iter().enumerate() {
                let label_w = (width - 64.0 - 92.0 - 110.0 - 92.0 - 78.0 - 96.0 - 84.0 - 64.0).max(120.0);
                table_row(ui, t, width - 24.0, i, 26.0, |ui| {
                    table_cell(ui, 64.0, &fmt_short(&exp.date), regular(8.7), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, 92.0, &exp.reference, regular(8.6), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, label_w, &truncate(&format!("{} · {}", exp.label, exp.supplier), (label_w / 4.4) as usize), regular(8.7), t.ink, Align2::LEFT_CENTER);
                    table_cell(ui, 110.0, exp.category.label(), regular(8.5), t.muted, Align2::LEFT_CENTER);
                    table_cell(ui, 92.0, &money(exp.amount_ht), regular(8.7), t.ink, Align2::RIGHT_CENTER);
                    table_cell(ui, 78.0, &money(exp.vat()), regular(8.6), t.muted, Align2::RIGHT_CENTER);
                    table_cell(ui, 96.0, &money(exp.total()), regular(8.7), t.ink, Align2::RIGHT_CENTER);
                    let (fg, bg) = if exp.paid { (Color32::from_rgb(58, 133, 94), Color32::from_rgb(230, 246, 237)) } else { (Color32::from_rgb(170, 128, 52), Color32::from_rgb(255, 246, 224)) };
                    status_pill(ui, if exp.paid { "Payée" } else { "À payer" }, fg, bg, 84.0);
                    ui.horizontal(|ui| {
                        ui.set_width(64.0);
                        if !exp.paid && mini_button(ui, t, "Payer", true) {
                            pay = Some(exp.id.clone());
                        }
                        if mini_button(ui, t, "×", false) {
                            remove = Some((exp.id.clone(), exp.label.clone()));
                        }
                    });
                });
            }
            if let Some(id) = pay {
                if let Some(e) = self.gestion.suite.expenses.iter_mut().find(|e| e.id == id) {
                    e.paid = true;
                }
                self.mark_changed();
                self.toast("Dépense réglée : la banque et le fournisseur sont mouvementés.");
            }
            if let Some((id, label)) = remove {
                if self.pgi_delete_armed.as_deref() == Some(&id) {
                    self.gestion.suite.expenses.retain(|e| e.id != id);
                    self.pgi_delete_armed = None;
                    self.mark_changed();
                    self.toast(format!("Dépense « {label} » supprimée."));
                } else {
                    self.pgi_delete_armed = Some(id);
                    self.toast(format!("Cliquez à nouveau sur × pour supprimer « {label} »."));
                }
            }
            ui.add_space(3.0);
            ui.horizontal(|ui| {
                kpi_chip(ui, t, &format!("{} dépenses", expenses.len()));
                kpi_chip(ui, t, &format!("Charges HT {}", money(self.gestion.expense_ht())));
                kpi_chip(ui, t, &format!("TVA déductible {}", money(self.gestion.vat_deductible())));
                kpi_chip(ui, t, &format!("Reste à payer {}", money(expenses.iter().filter(|e| !e.paid).map(Expense::total).sum::<f64>())));
            });
        });
    }

    pub fn risk_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_risk")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 340.0).max(420.0));
                    module_heading(ui, t, SuiteModule::Risk, "Registre des risques par projet : probabilité × impact, plan d'action et responsable.");
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        let (links, missing, state) = self.pgi_module_status(SuiteModule::Risk);
                        linked_chip(ui, t, state, links, missing);
                        kpi_chip(ui, t, &format!("{} risques", self.gestion.suite.risks.len()));
                        kpi_chip(ui, t, &format!("{} ouverts", self.gestion.suite.open_risks()));
                        kpi_chip(ui, t, &format!("{} maîtrisés", self.gestion.suite.mitigated_risks()));
                        kpi_chip(ui, t, &format!("score moyen {}", decimal1(self.gestion.suite.average_score())));
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if primary_button(ui, t, "Nouveau risque", Some(Icon::Plus)).clicked() {
                        self.risk_form = Some(RiskDraft::default());
                    }
                });
            });
            ui.add_space(10.0);
            let gap = 8.0;
            let w = ((width - gap * 3.0) / 4.0).max(160.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(
                    ui, t, w, "Risques ouverts", &self.gestion.suite.open_risks().to_string(), &format!("sur {} au registre", self.gestion.suite.risks.len()), Icon::Warning,
                    Color32::from_rgb(255, 238, 238), Color32::from_rgb(178, 88, 88), 0.0, Color32::from_rgb(235, 150, 150),
                );
                stat_card(
                    ui, t, w, "Critiques", &self.gestion.suite.critical_open().to_string(), "score 20 ou plus", Icon::Flag,
                    Color32::from_rgb(253, 228, 232), Color32::from_rgb(178, 70, 86), 0.0, Color32::from_rgb(235, 130, 145),
                );
                stat_card(
                    ui, t, w, "Maîtrisés", &self.gestion.suite.mitigated_risks().to_string(), "plan d'action engagé", Icon::Check,
                    Color32::from_rgb(230, 246, 237), Color32::from_rgb(58, 133, 94), 0.0, Color32::from_rgb(140, 200, 170),
                );
                stat_card(
                    ui, t, w, "Score moyen", &decimal1(self.gestion.suite.average_score()), "probabilité × impact", Icon::Chart,
                    Color32::from_rgb(255, 246, 224), Color32::from_rgb(170, 128, 52), 0.0, Color32::from_rgb(235, 196, 120),
                );
            });
            ui.add_space(10.0);

            ui.horizontal(|ui| {
                for filter in RiskFilter::ALL {
                    let count = match filter {
                        RiskFilter::Tous => self.gestion.suite.risks.len(),
                        RiskFilter::Ouverts => self.gestion.suite.open_risks(),
                        RiskFilter::Critiques => self.gestion.suite.critical_open(),
                        RiskFilter::Maitrises => self.gestion.suite.mitigated_risks(),
                    };
                    if risk_filter_chip(ui, t, filter.label(), count, self.risk_filter == filter).clicked() {
                        self.risk_filter = filter;
                    }
                    ui.add_space(2.0);
                }
            });
            ui.add_space(8.0);

            if let Some(mut form) = self.risk_form.take() {
                if form.project_id.is_empty() {
                    form.project_id = self.projects.first().map(|p| p.id.clone()).unwrap_or_default();
                }
                if form.owner_id.is_empty() {
                    form.owner_id = self.people.first().map(|p| p.id.clone()).unwrap_or_default();
                }
                let mut save = false;
                let mut cancel = false;
                let projects = self.projects.iter().map(|p| (p.id.clone(), p.project_name.clone())).collect::<Vec<_>>();
                let people_list = self.people.clone();
                form_card(ui, t, |ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Nouveau risque").font(semibold(11.5)).color(t.ink));
                        ui.add_space(6.0);
                        kpi_chip(ui, t, "score = probabilité × impact");
                    });
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            field_label(ui, t, "Titre");
                            ui.add(TextEdit::singleline(&mut form.title).hint_text("Ce qui peut arriver").desired_width(330.0).font(regular(9.8)));
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Catégorie");
                            egui::ComboBox::from_id_salt("pgi_risk_cat").width(130.0).selected_text(form.category.label()).show_ui(ui, |ui| {
                                for c in RiskCategory::ALL {
                                    ui.selectable_value(&mut form.category, c, c.label());
                                }
                            });
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Projet");
                            let selected = projects.iter().find(|(id, _)| *id == form.project_id).map(|(_, n)| n.clone()).unwrap_or_else(|| "Aucun projet".into());
                            egui::ComboBox::from_id_salt("pgi_risk_project").width(180.0).selected_text(selected).show_ui(ui, |ui| {
                                ui.selectable_value(&mut form.project_id, String::new(), "Aucun projet");
                                for (id, name) in &projects {
                                    ui.selectable_value(&mut form.project_id, id.clone(), name);
                                }
                            });
                        });
                    });
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            field_label(ui, t, "Responsable");
                            let selected = people_list.iter().find(|p| p.id == form.owner_id).map(|p| p.name.clone()).unwrap_or_else(|| "Non affecté".into());
                            egui::ComboBox::from_id_salt("pgi_risk_owner").width(180.0).selected_text(selected).show_ui(ui, |ui| {
                                for p in &people_list {
                                    ui.selectable_value(&mut form.owner_id, p.id.clone(), format!("{} · {}", p.name, p.role));
                                }
                            });
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Probabilité");
                            egui::ComboBox::from_id_salt("pgi_risk_prob").width(80.0).selected_text(format!("{} / 5", form.probability)).show_ui(ui, |ui| {
                                for v in 1..=5u8 {
                                    ui.selectable_value(&mut form.probability, v, format!("{v} / 5"));
                                }
                            });
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Impact");
                            egui::ComboBox::from_id_salt("pgi_risk_impact").width(80.0).selected_text(format!("{} / 5", form.impact)).show_ui(ui, |ui| {
                                for v in 1..=5u8 {
                                    ui.selectable_value(&mut form.impact, v, format!("{v} / 5"));
                                }
                            });
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Échéance");
                            ui.add(TextEdit::singleline(&mut form.due).desired_width(100.0).font(regular(9.8)));
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Score");
                            let level = risk_level(form.probability, form.impact);
                            let (light, dark) = level.colors();
                            ui.add_space(2.0);
                            let _ = status_pill(ui, &format!("{} · {}", form.probability as u16 * form.impact as u16, level.label()), dark, light, 104.0);
                        });
                    });
                    ui.add_space(4.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Plan d'action / mitigation");
                        ui.add(TextEdit::singleline(&mut form.mitigation).hint_text("Ce que l'on fait pour réduire le risque").desired_width(width - 60.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.horizontal(|ui| {
                        if primary_button(ui, t, "Enregistrer le risque", Some(Icon::Check)).clicked() {
                            save = true;
                        }
                        ui.add_space(4.0);
                        if ghost_button(ui, t, "Annuler", None).clicked() {
                            cancel = true;
                        }
                    });
                });
                if cancel {
                    self.risk_form = None;
                } else if save {
                    if form.title.trim().is_empty() {
                        self.toast("Donnez un titre au risque.");
                        self.risk_form = Some(form);
                    } else {
                        let id = new_id("rk");
                        self.gestion.suite.risks.push(RiskItem {
                            id,
                            project_id: form.project_id.clone(),
                            title: form.title.trim().to_string(),
                            category: form.category,
                            probability: form.probability,
                            impact: form.impact,
                            status: RiskStatus::Open,
                            owner_id: form.owner_id.clone(),
                            due: if valid_date(&form.due) { form.due.clone() } else { add_days(&today_str(), 14) },
                            mitigation: form.mitigation.trim().to_string(),
                        });
                        self.risk_form = None;
                        self.mark_changed();
                        self.toast("Risque ajouté au registre Risk Plus.");
                    }
                } else {
                    self.risk_form = Some(form);
                }
                ui.add_space(8.0);
            }

            let risks = self.gestion.suite.risks.clone();
            let filtered: Vec<&RiskItem> = risks.iter().filter(|r| risk_matches(r, self.risk_filter)).collect();
            if filtered.is_empty() {
                form_card(ui, t, |ui| {
                    ui.label(RichText::new("Aucun risque pour ce filtre.").font(regular(10.0)).color(t.faint));
                });
            }
            let mut set_status: Option<(String, RiskStatus)> = None;
            let mut remove: Option<(String, String)> = None;
            for risk in filtered {
                let level = risk.level();
                let (fg, bg) = level.colors();
                let project = self.projects.iter().find(|p| p.id == risk.project_id).map(|p| p.project_name.clone());
                let owner = self.people.iter().find(|p| p.id == risk.owner_id).map(|p| p.name.clone()).unwrap_or_else(|| "Non affecté".into());
                let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 78.0), Sense::hover());
                glass_panel(ui.painter(), rect, t, 13, false);
                let badge = Rect::from_min_size(rect.min + Vec2::new(12.0, 15.0), Vec2::new(48.0, 46.0));
                ui.painter().rect_filled(badge, CornerRadius::same(11), bg);
                ui.painter().text(Pos2::new(badge.center().x, badge.center().y - 6.0), Align2::CENTER_CENTER, risk.score().to_string(), semibold(17.0), fg);
                ui.painter().text(Pos2::new(badge.center().x, badge.center().y + 12.0), Align2::CENTER_CENTER, level.label(), regular(7.6), fg);
                ui.painter().text(Pos2::new(rect.left() + 72.0, rect.top() + 19.0), Align2::LEFT_CENTER, truncate(&risk.title, 58), semibold(11.0), t.ink);
                let context = format!(
                    "{} · {} · {} · échéance {}",
                    risk.category.label(),
                    project.unwrap_or_else(|| "Sans projet".into()),
                    owner,
                    if risk.due.trim().is_empty() { "—".to_string() } else { fmt_short(&risk.due) }
                );
                ui.painter().text(Pos2::new(rect.left() + 72.0, rect.top() + 37.0), Align2::LEFT_CENTER, truncate(&context, 84), regular(8.6), t.faint);
                ui.painter().text(
                    Pos2::new(rect.left() + 72.0, rect.top() + 55.0),
                    Align2::LEFT_CENTER,
                    truncate(if risk.mitigation.trim().is_empty() { "Aucun plan d'action." } else { &risk.mitigation }, 92),
                    regular(8.8),
                    t.muted,
                );
                let status_rect = Rect::from_min_size(Pos2::new(rect.right() - 330.0, rect.top() + 18.0), Vec2::new(78.0, 20.0));
                let (sfg, sbg) = risk_status_colors(risk.status);
                ui.painter().rect_filled(status_rect, CornerRadius::same(9), sbg);
                ui.painter().text(status_rect.center(), Align2::CENTER_CENTER, risk.status.label(), regular(8.2), sfg);
                let actions = Rect::from_min_size(Pos2::new(rect.right() - 242.0, rect.top() + 17.0), Vec2::new(228.0, 21.0));
                {
                    let mut child = ui.new_child(egui::UiBuilder::new().max_rect(actions).layout(Layout::left_to_right(Align::Center)));
                    child.spacing_mut().item_spacing.x = 4.0;
                    match risk.status {
                        RiskStatus::Open => {
                            if mini_button(&mut child, t, "Maîtriser", true) {
                                set_status = Some((risk.id.clone(), RiskStatus::Mitigated));
                            }
                        }
                        RiskStatus::Mitigated => {
                            if mini_button(&mut child, t, "Rouvrir", false) {
                                set_status = Some((risk.id.clone(), RiskStatus::Open));
                            }
                        }
                        RiskStatus::Closed => {
                            if mini_button(&mut child, t, "Rouvrir", false) {
                                set_status = Some((risk.id.clone(), RiskStatus::Open));
                            }
                        }
                    }
                    if risk.status != RiskStatus::Closed {
                        if mini_button(&mut child, t, "Clôturer", false) {
                            set_status = Some((risk.id.clone(), RiskStatus::Closed));
                        }
                    }
                    if mini_button(&mut child, t, "×", false) {
                        remove = Some((risk.id.clone(), risk.title.clone()));
                    }
                }
                ui.add_space(7.0);
            }
            if let Some((id, status)) = set_status {
                if let Some(r) = self.gestion.suite.risks.iter_mut().find(|r| r.id == id) {
                    r.status = status;
                }
                self.mark_changed();
            }
            if let Some((id, title)) = remove {
                if self.pgi_delete_armed.as_deref() == Some(&id) {
                    self.gestion.suite.risks.retain(|r| r.id != id);
                    self.pgi_delete_armed = None;
                    self.mark_changed();
                    self.toast(format!("Risque « {title} » supprimé du registre."));
                } else {
                    self.pgi_delete_armed = Some(id);
                    self.toast(format!("Cliquez à nouveau sur × pour supprimer « {title} »."));
                }
            }
            ui.add_space(4.0);
        });
    }

    pub fn rh_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        if self.hr_selected.is_empty() {
            self.hr_selected = self.people.first().map(|p| p.id.clone()).unwrap_or_default();
        }
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_rh")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            module_heading(ui, t, SuiteModule::Rh, "Collaborateurs, contrats et capacité : les personnes de Projet Plus, vues par les RH.");
            ui.add_space(5.0);
            let contracts = self.gestion.suite.contracts.len();
            let weekly: f64 = self.gestion.suite.contracts.iter().map(|c| c.weekly_h).sum();
            let cost: f64 = self.gestion.suite.contracts.iter().map(|c| c.day_cost).sum();
            ui.horizontal(|ui| {
                let (links, missing, state) = self.pgi_module_status(SuiteModule::Rh);
                linked_chip(ui, t, state, links, missing);
                kpi_chip(ui, t, &format!("{} collaborateurs", self.people.len()));
                kpi_chip(ui, t, &format!("{contracts} contrats"));
                kpi_chip(ui, t, &format!("{} / semaine", hours(weekly)));                kpi_chip(ui, t, &format!("{} € / jour cumulés", money(cost).trim_end_matches(" €")));
            });
            ui.add_space(10.0);
            let gap = 8.0;
            let w = ((width - gap * 3.0) / 4.0).max(160.0);
            let open_steps: usize = self.projects.iter().enumerate().map(|(i, p)| {
                let ws = if i == self.active_project { &self.ws } else { p };
                ws.tasks.iter().filter(|t| t.status != Status::Done).count()
            }).sum();
            let active_training = self.gestion.suite.enrollments.iter().filter(|e| e.progress > 0 && e.progress < 100).count();
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(ui, t, w, "Collaborateurs", &self.people.len().to_string(), "équipe partagée", Icon::UserPlus,
                    Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), 0.0, Color32::from_rgb(238, 176, 126));
                stat_card(ui, t, w, "Capacité", &hours(weekly), "par semaine, tous contrats", Icon::Timeline,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232));
                stat_card(ui, t, w, "Étapes ouvertes", &open_steps.to_string(), "affectées dans les projets", Icon::Board,
                    Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235));
                stat_card(ui, t, w, "Formations", &active_training.to_string(), "en cours dans Learning Plus", Icon::Sparkle,
                    Color32::from_rgb(238, 247, 234), Color32::from_rgb(103, 146, 82), 0.0, Color32::from_rgb(163, 203, 142));
            });
            ui.add_space(10.0);

            ui.horizontal(|ui| {
                ui.label(RichText::new("Équipe").font(semibold(13.0)).color(t.ink));
                ui.add_space(6.0);
                ui.label(RichText::new("cliquez une personne pour voir ses projets et ses formations").font(regular(9.0)).color(t.faint));
            });
            ui.add_space(6.0);
            let people = self.people.clone();
            let card_w = ((width - 10.0) / 2.0).max(320.0);
            let mut selected: Option<String> = None;
            for chunk in people.chunks(2) {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 10.0;
                    for p in chunk {
                        let contract = self.gestion.suite.contract(p.id.as_str()).cloned();
                        let open = self.person_open_steps(&p.id);
                        let projects = self.person_projects(&p.id);
                        let trainings = self.gestion.suite.enrollments_for(&p.id).len();
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(card_w, 76.0), Sense::click());
                        ui.painter().rect_filled(rect, CornerRadius::same(13), Color32::from_rgb(250, 248, 253));
                        ui.painter().rect_stroke(rect, CornerRadius::same(13), Stroke::new(1.0, Color32::from_rgb(221, 217, 231)), StrokeKind::Inside);
                        if self.hr_selected == p.id {
                            ui.painter().rect_stroke(rect.shrink(1.5), CornerRadius::same(12), Stroke::new(1.3, parse_hex(&p.color)), StrokeKind::Inside);
                        } else if resp.hovered() {
                            ui.painter().rect_stroke(rect.shrink(1.5), CornerRadius::same(12), Stroke::new(1.0, t.accent.soft), StrokeKind::Inside);
                        }
                        ui.painter().circle_filled(Pos2::new(rect.left() + 31.0, rect.center().y), 19.0, parse_hex(&p.color));
                        ui.painter().text(Pos2::new(rect.left() + 31.0, rect.center().y), Align2::CENTER_CENTER, &p.initials, semibold(10.5), Color32::from_rgb(70, 62, 88));
                        ui.painter().text(Pos2::new(rect.left() + 58.0, rect.top() + 20.0), Align2::LEFT_CENTER, &p.name, semibold(10.6), t.ink);
                        ui.painter().text(Pos2::new(rect.left() + 58.0, rect.top() + 37.0), Align2::LEFT_CENTER, &p.role, regular(8.6), t.faint);
                        let line = match &contract {
                            Some(c) => format!(
                                "{} · {} · {} €/j · {} étapes · {} projet(s) · {} formation(s)",
                                c.contract_type, hours(c.weekly_h), trim_num(c.day_cost), open, projects, trainings
                            ),
                            None => format!("Sans contrat RH · {open} étapes · {projects} projet(s) · {trainings} formation(s)"),
                        };
                        ui.painter().text(Pos2::new(rect.left() + 58.0, rect.top() + 55.0), Align2::LEFT_CENTER, truncate(&line, ((card_w - 70.0) / 4.2) as usize), regular(8.4), t.muted);
                        let resp = resp.on_hover_cursor(egui::CursorIcon::PointingHand);
                        if resp.clicked() {
                            selected = Some(p.id.clone());
                        }
                    }
                });
                ui.add_space(8.0);
            }
            if let Some(id) = selected {
                self.hr_selected = id;
            }

            if let Some(person) = self.people.iter().find(|p| p.id == self.hr_selected).cloned() {
                ui.add_space(2.0);
                form_card(ui, t, |ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("Détail — {}", person.name)).font(semibold(11.5)).color(t.ink));
                        ui.add_space(6.0);
                        kpi_chip(ui, t, &person.role);
                        if let Some(c) = self.gestion.suite.contract(&person.id) {
                            kpi_chip(ui, t, &format!("{} · depuis {}", c.contract_type, fmt_short(&c.start)));
                        }
                    });
                    ui.add_space(6.0);
                    ui.horizontal_top(|ui| {
                        let col = (width - 34.0) / 3.0;
                        ui.vertical(|ui| {
                            ui.set_width(col);
                            ui.label(RichText::new("Projets").font(semibold(9.2)).color(t.faint));
                            let projects = self.person_projects_list(&person.id);
                            if projects.is_empty() {
                                ui.label(RichText::new("Aucune affectation.").font(regular(8.8)).color(t.faint));
                            }
                            for (name, manager) in projects.iter().take(5) {
                                ui.label(
                                    RichText::new(format!("{}{}", truncate(name, 34), if *manager { " · responsable" } else { "" }))
                                        .font(regular(8.8))
                                        .color(t.muted),
                                );
                            }
                        });
                        ui.add_space(8.0);
                        ui.vertical(|ui| {
                            ui.set_width(col);
                            ui.label(RichText::new("Étapes ouvertes").font(semibold(9.2)).color(t.faint));
                            let steps = self.person_open_step_titles(&person.id);
                            if steps.is_empty() {
                                ui.label(RichText::new("Aucune étape ouverte.").font(regular(8.8)).color(t.faint));
                            }
                            for (title, project) in steps.iter().take(5) {
                                ui.label(RichText::new(truncate(title, 30)).font(regular(8.8)).color(t.muted));
                                ui.label(RichText::new(truncate(project, 26)).font(regular(7.6)).color(t.faint));
                            }
                        });
                        ui.add_space(8.0);
                        ui.vertical(|ui| {
                            ui.set_width(col);
                            ui.label(RichText::new("Formations").font(semibold(9.2)).color(t.faint));
                            let enrollments = self.gestion.suite.enrollments_for(&person.id);
                            if enrollments.is_empty() {
                                ui.label(RichText::new("Aucune inscription.").font(regular(8.8)).color(t.faint));
                            }
                            for e in enrollments.iter().take(5) {
                                let title = self.gestion.suite.course(&e.course_id).map(|c| c.title.clone()).unwrap_or_else(|| "Parcours supprimé".into());
                                ui.horizontal(|ui| {
                                    ui.label(RichText::new(truncate(&title, 24)).font(regular(8.6)).color(t.muted));
                                    ui.add_space(3.0);
                                    ui.label(RichText::new(format!("{} %", e.progress)).font(regular(8.2)).color(t.faint));
                                });
                            }
                        });
                    });
                });
            }
            ui.add_space(8.0);
        });
    }

    fn person_open_steps(&self, person_id: &str) -> usize {
        self.projects.iter().enumerate().map(|(i, p)| {
            let ws = if i == self.active_project { &self.ws } else { p };
            ws.tasks.iter().filter(|t| t.assignee == person_id && t.status != Status::Done).count()
        }).sum()
    }

    fn person_projects(&self, person_id: &str) -> usize {
        self.person_projects_list(person_id).len()
    }

    fn person_projects_list(&self, person_id: &str) -> Vec<(String, bool)> {
        self.projects.iter().enumerate().filter_map(|(i, p)| {
            let ws = if i == self.active_project { &self.ws } else { p };
            let manager = ws.manager_id == person_id;
            let assigned = ws.tasks.iter().any(|t| t.assignee == person_id);
            (manager || assigned).then(|| (ws.project_name.clone(), manager))
        }).collect()
    }

    fn person_open_step_titles(&self, person_id: &str) -> Vec<(String, String)> {
        self.projects.iter().enumerate().flat_map(|(i, p)| {
            let ws = if i == self.active_project { &self.ws } else { p };
            let name = ws.project_name.clone();
            ws.tasks.iter().filter(move |t| t.assignee == person_id && t.status != Status::Done).map(move |t| (t.title.clone(), name.clone()))
        }).take(5).collect()
    }

    pub fn learning_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_learning")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        if self.learning_person.is_empty() {
            self.learning_person = self.people.first().map(|p| p.id.clone()).unwrap_or_default();
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 360.0).max(420.0));
                    module_heading(ui, t, SuiteModule::Learning, "Parcours de formation de l'équipe : inscriptions, progression et heures.");
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        let (links, missing, state) = self.pgi_module_status(SuiteModule::Learning);
                        linked_chip(ui, t, state, links, missing);
                        kpi_chip(ui, t, &format!("{} parcours", self.gestion.suite.courses.len()));
                        kpi_chip(ui, t, &format!("{} inscriptions", self.gestion.suite.enrollments.len()));
                        kpi_chip(ui, t, &format!("{} terminés", self.gestion.suite.completed()));
                        kpi_chip(ui, t, &format!("{} h au catalogue", hours(self.gestion.suite.courses.iter().map(|c| c.duration_h).sum())));
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if primary_button(ui, t, "Nouveau parcours", Some(Icon::Plus)).clicked() {
                        self.course_form = Some(CourseDraft::default());
                    }
                    ui.add_space(6.0);
                    let people = self.people.clone();
                    let selected = people.iter().find(|p| p.id == self.learning_person).map(|p| p.name.clone()).unwrap_or_else(|| "Choisir".into());
                    egui::ComboBox::from_id_salt("pgi_learning_person").width(180.0).selected_text(selected).show_ui(ui, |ui| {
                        for p in &people {
                            ui.selectable_value(&mut self.learning_person, p.id.clone(), &p.name);
                        }
                    });
                });
            });
            ui.add_space(10.0);

            let gap = 8.0;
            let w = ((width - gap * 3.0) / 4.0).max(160.0);
            let avg = if self.gestion.suite.enrollments.is_empty() { 0 } else {
                self.gestion.suite.enrollments.iter().map(|e| e.progress).sum::<i32>() / self.gestion.suite.enrollments.len() as i32
            };
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(ui, t, w, "Parcours", &self.gestion.suite.courses.len().to_string(), "au catalogue", Icon::Sparkle,
                    Color32::from_rgb(238, 247, 234), Color32::from_rgb(103, 146, 82), 0.0, Color32::from_rgb(163, 203, 142));
                stat_card(ui, t, w, "Inscriptions", &self.gestion.suite.enrollments.len().to_string(), "collaborateurs inscrits", Icon::UserPlus,
                    Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), 0.0, Color32::from_rgb(238, 176, 126));
                stat_card(ui, t, w, "Progression", &format!("{avg} %"), "moyenne des inscriptions", Icon::Chart,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), avg as f32 / 100.0, Color32::from_rgb(140, 171, 232));
                stat_card(ui, t, w, "Terminés", &self.gestion.suite.completed().to_string(), "parcours achevés", Icon::Check,
                    Color32::from_rgb(230, 246, 237), Color32::from_rgb(58, 133, 94), 0.0, Color32::from_rgb(140, 200, 170));
            });
            ui.add_space(10.0);

            if let Some(mut form) = self.course_form.take() {
                let mut save = false;
                let mut cancel = false;
                form_card(ui, t, |ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Nouveau parcours").font(semibold(11.5)).color(t.ink));
                        ui.add_space(6.0);
                        kpi_chip(ui, t, "visible par RH Plus");
                    });
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            field_label(ui, t, "Titre");
                            ui.add(TextEdit::singleline(&mut form.title).hint_text("Nom du parcours").desired_width(320.0).font(regular(9.8)));
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Catégorie");
                            ui.add(TextEdit::singleline(&mut form.category).desired_width(130.0).font(regular(9.8)));
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Durée (h)");
                            ui.add(TextEdit::singleline(&mut form.duration_h).desired_width(70.0).font(regular(9.8)));
                        });
                        ui.add_space(6.0);
                        ui.vertical(|ui| {
                            field_label(ui, t, "Niveau");
                            ui.add(TextEdit::singleline(&mut form.level).desired_width(110.0).font(regular(9.8)));
                        });
                    });
                    ui.add_space(4.0);
                    ui.vertical(|ui| {
                        field_label(ui, t, "Description");
                        ui.add(TextEdit::singleline(&mut form.description).hint_text("Objectifs du parcours").desired_width(width - 60.0).font(regular(9.8)));
                    });
                    ui.add_space(6.0);
                    ui.horizontal(|ui| {
                        if primary_button(ui, t, "Créer le parcours", Some(Icon::Check)).clicked() {
                            save = true;
                        }
                        ui.add_space(4.0);
                        if ghost_button(ui, t, "Annuler", None).clicked() {
                            cancel = true;
                        }
                    });
                });
                if cancel {
                    self.course_form = None;
                } else if save {
                    if form.title.trim().is_empty() {
                        self.toast("Donnez un titre au parcours.");
                        self.course_form = Some(form);
                    } else {
                        self.gestion.suite.courses.push(TrainingCourse {
                            id: new_id("fc"),
                            title: form.title.trim().to_string(),
                            category: form.category.trim().to_string(),
                            duration_h: parse_money(&form.duration_h).unwrap_or(0.0),
                            level: form.level.trim().to_string(),
                            description: form.description.trim().to_string(),
                        });
                        self.course_form = None;
                        self.mark_changed();
                        self.toast("Parcours ajouté au catalogue Learning Plus.");
                    }
                } else {
                    self.course_form = Some(form);
                }
                ui.add_space(8.0);
            }

            let courses = self.gestion.suite.courses.clone();
            let card_w = ((width - 10.0) / 2.0).max(320.0);
            let mut enroll: Option<String> = None;
            for chunk in courses.chunks(2) {
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 10.0;
                    for course in chunk {
                        let enrolled = self.gestion.suite.course_enrollments(&course.id);
                        let avg = self.gestion.suite.course_average(&course.id);
                        let person_enrolled = enrolled.iter().any(|e| e.person_id == self.learning_person);
                        let (rect, _) = ui.allocate_exact_size(Vec2::new(card_w, 132.0), Sense::hover());
                        ui.painter().rect_filled(rect, CornerRadius::same(13), Color32::from_rgb(242, 249, 239));
                        ui.painter().rect_stroke(rect, CornerRadius::same(13), Stroke::new(1.0, Color32::from_rgb(209, 226, 201)), StrokeKind::Inside);
                        let icon = Rect::from_min_size(rect.min + Vec2::new(12.0, 12.0), Vec2::splat(26.0));
                        ui.painter().rect_filled(icon, CornerRadius::same(9), Color32::from_rgb(238, 247, 234));
                        paint_icon(ui.painter(), icon.center(), 9.0, Icon::Sparkle, Color32::from_rgb(103, 146, 82));
                        ui.painter().text(Pos2::new(icon.right() + 8.0, rect.top() + 24.0), Align2::LEFT_CENTER, truncate(&course.title, 44), semibold(10.6), t.ink);
                        let meta = format!("{} · {} · {}", course.category, hours(course.duration_h), course.level);
                        ui.painter().text(Pos2::new(rect.left() + 13.0, rect.top() + 55.0), Align2::LEFT_CENTER, truncate(&meta, 56), regular(8.4), t.faint);
                        ui.painter().text(Pos2::new(rect.left() + 13.0, rect.top() + 71.0), Align2::LEFT_CENTER, truncate(&course.description, 76), regular(8.3), t.muted);
                        let bar = Rect::from_min_size(Pos2::new(rect.left() + 13.0, rect.top() + 87.0), Vec2::new(card_w - 130.0, 7.0));
                        ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 24));
                        ui.painter().rect_filled(Rect::from_min_size(bar.min, Vec2::new(bar.width() * avg as f32 / 100.0, 7.0)), CornerRadius::same(3), Color32::from_rgb(128, 184, 120));
                        ui.painter().text(Pos2::new(rect.left() + 13.0, rect.top() + 107.0), Align2::LEFT_CENTER, format!("{} inscrit(s) · {} terminé(s) · {avg} %", enrolled.len(), enrolled.iter().filter(|e| e.progress >= 100).count()), regular(8.2), t.faint);
                        let btn = Rect::from_min_size(Pos2::new(rect.right() - 98.0, rect.top() + 96.0), Vec2::new(84.0, 24.0));
                        let resp = ui.interact(btn, Id::new(("pgi_enroll", &course.id)), Sense::click());
                        ui.painter().rect_filled(btn, CornerRadius::same(8), if person_enrolled { Color32::from_rgba_unmultiplied(246, 244, 250, 235) } else { Color32::from_rgb(236, 245, 232) });
                        ui.painter().rect_stroke(btn, CornerRadius::same(8), Stroke::new(1.0, card_line()), StrokeKind::Inside);
                        ui.painter().text(btn.center(), Align2::CENTER_CENTER, if person_enrolled { "Inscrit" } else { "Inscrire" }, regular(8.4), if person_enrolled { t.faint } else { Color32::from_rgb(103, 146, 82) });
                        if resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked() && !person_enrolled {
                            enroll = Some(course.id.clone());
                        }
                    }
                });
                ui.add_space(8.0);
            }
            if let Some(course_id) = enroll {
                if let Some(person) = self.people.iter().find(|p| p.id == self.learning_person).cloned() {
                    let course_title = self.gestion.suite.course(&course_id).map(|c| c.title.clone()).unwrap_or_default();
                    self.gestion.suite.enrollments.push(Enrollment {
                        id: new_id("fe"),
                        course_id,
                        person_id: person.id.clone(),
                        progress: 0,
                        due: add_days(&today_str(), 30),
                    });
                    self.mark_changed();
                    self.toast(format!("{} inscrit(e) à « {} ».", person.name, course_title));
                }
            }

            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("Inscriptions").font(semibold(13.0)).color(t.ink));
                ui.add_space(6.0);
                ui.label(RichText::new("la progression met à jour RH Plus et le suivi d'équipe").font(regular(9.0)).color(t.faint));
            });
            ui.add_space(6.0);
            let enrollments = self.gestion.suite.enrollments.clone();
            let mut bump: Option<(String, i32)> = None;
            let mut remove: Option<(String, String)> = None;
            form_card(ui, t, |ui| {
                let course_w = (width - 200.0 - 190.0 - 180.0).max(160.0);
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 0.0;
                    table_cell(ui, 200.0, "Collaborateur", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, course_w, "Parcours", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 190.0, "Progression", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 180.0, "Actions", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                });
                ui.add_space(2.0);
                for (i, e) in enrollments.iter().enumerate() {
                    let person = self.people.iter().find(|p| p.id == e.person_id).map(|p| p.name.clone()).unwrap_or_else(|| "Personne supprimée".into());
                    let course = self.gestion.suite.course(&e.course_id).map(|c| c.title.clone()).unwrap_or_else(|| "Parcours supprimé".into());
                    let course_w = (width - 200.0 - 190.0 - 180.0).max(160.0);
                    table_row(ui, t, width - 24.0, i, 30.0, |ui| {
                        table_cell(ui, 200.0, &truncate(&person, 30), regular(8.8), t.ink, Align2::LEFT_CENTER);
                        table_cell(ui, course_w, &truncate(&course, (course_w / 4.4) as usize), regular(8.7), t.muted, Align2::LEFT_CENTER);
                        let (rect, _) = ui.allocate_exact_size(Vec2::new(190.0, 24.0), Sense::hover());
                        let bar = Rect::from_min_size(rect.left_center() + Vec2::new(4.0, -3.5), Vec2::new(116.0, 7.0));
                        ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 24));
                        ui.painter().rect_filled(Rect::from_min_size(bar.min, Vec2::new(bar.width() * e.progress as f32 / 100.0, 7.0)), CornerRadius::same(3), Color32::from_rgb(128, 184, 120));
                        ui.painter().text(Pos2::new(bar.right() + 8.0, rect.center().y), Align2::LEFT_CENTER, format!("{} % · {}", e.progress, e.label()), regular(8.2), t.muted);
                        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(Rect::from_min_size(rect.left_top(), Vec2::new(180.0, 24.0))));
                        child.spacing_mut().item_spacing.x = 3.0;
                        if e.progress < 100 && mini_button(&mut child, t, "+10 %", true) {
                            bump = Some((e.id.clone(), 10));
                        }
                        if e.progress < 100 && mini_button(&mut child, t, "Terminer", false) {
                            bump = Some((e.id.clone(), 100));
                        }
                        if e.progress >= 100 && mini_button(&mut child, t, "×", false) {
                            remove = Some((e.id.clone(), format!("{person} — {course}")));
                        }
                    });
                }
                if let Some((id, add)) = bump {
                    if let Some(e) = self.gestion.suite.enrollments.iter_mut().find(|e| e.id == id) {
                        e.progress = (e.progress + add).min(100);
                    }
                    self.mark_changed();
                }
                if let Some((id, label)) = remove {
                    if self.pgi_delete_armed.as_deref() == Some(&id) {
                        self.gestion.suite.enrollments.retain(|e| e.id != id);
                        self.pgi_delete_armed = None;
                        self.mark_changed();
                        self.toast(format!("Inscription retirée : {label}."));
                    } else {
                        self.pgi_delete_armed = Some(id);
                        self.toast("Cliquez à nouveau sur × pour retirer cette inscription.");
                    }
                }
                ui.add_space(3.0);
                ui.horizontal(|ui| {
                    kpi_chip(ui, t, &format!("{} en cours", self.gestion.suite.enrollments.iter().filter(|e| e.progress > 0 && e.progress < 100).count()));
                    kpi_chip(ui, t, &format!("{} terminés", self.gestion.suite.completed()));
                });
            });
            ui.add_space(8.0);
        });
    }

    /// The dossiers as the rest of the app sees them, with the open project's
    /// live copy in place of its last committed one.
    pub fn project_snapshot(&self) -> Vec<Workspace> {
        let mut projects = self.projects.clone();
        if let Some(slot) = projects.get_mut(self.active_project) {
            *slot = self.ws.clone();
        }
        projects
    }

    /// Every live connection of the seven plugins, computed from the records.
    pub fn pgi_links(&self) -> Vec<PluginLink> {
        let projects = self.project_snapshot();
        suite_links(&self.gestion.suite, &projects, &self.people, &self.gestion)
    }

    /// The same connections grouped by plugin, with the linked/missing counts.
    pub fn pgi_report(&self) -> Vec<PluginReport> {
        suite_link_report(self.pgi_links())
    }

    pub fn pgi_module_status(&self, module: SuiteModule) -> (usize, usize, PluginState) {
        self.pgi_report()
            .iter()
            .find(|r| r.module == module)
            .map(|r| (r.linked, r.missing, r.state))
            .unwrap_or((0, 0, PluginState::Vide))
    }

    pub fn pgi_link_totals(&self) -> (usize, usize, usize) {
        let report = self.pgi_report();
        let linked: usize = report.iter().map(|r| r.linked).sum();
        let missing: usize = report.iter().map(|r| r.missing).sum();
        let wired = report.iter().filter(|r| r.linked > 0).count();
        (wired, linked, missing)
    }

    /// Follow a connection into the software: select the dossier or the
    /// collaborator, or open the document in its own module.
    pub fn open_pgi_link(&mut self, target: LinkTarget) {
        match target {
            LinkTarget::Project(id) => {
                if let Some(idx) = self.projects.iter().position(|p| p.id == id) {
                    if idx != self.active_project {
                        self.switch_project(idx);
                    }
                }
                self.go(View::Dashboard);
            }
            LinkTarget::Person(id) => {
                self.hr_selected = id;
                self.go(View::Rh);
            }
            LinkTarget::Task(project_id, task_id) => {
                if let Some(idx) = self.projects.iter().position(|p| p.id == project_id) {
                    if idx != self.active_project {
                        self.switch_project(idx);
                    }
                }
                self.open_linked_task(&task_id);
            }
            LinkTarget::Document(kind, id, project_id) => {
                self.open_ged_doc(kind, &id, &project_id);
            }
        }
    }

    fn open_linked_task(&mut self, task_id: &str) {
        if self.ws.task(task_id).is_some() {
            self.open_task(task_id);
        } else {
            self.go(View::Dashboard);
        }
    }

    /// Attach the risks and expenses that have no dossier yet to the open one.
    /// Returns (risks, expenses) so the person gets a precise confirmation.
    pub fn pgi_attach_orphans(&mut self) -> (usize, usize) {
        let project_id = self.ws.id.clone();
        let name = self.ws.project_name.clone();
        let risks = self.gestion.suite.attach_orphan_risks(&project_id);
        let expenses = self.gestion.suite.attach_orphan_expenses(&project_id);
        if risks + expenses > 0 {
            self.mark_changed();
            self.toast(format!(
                "{risks} risque(s) et {expenses} dépense(s) reliés au dossier « {name} »."
            ));
        } else {
            self.toast(format!("Aucun lien à compléter : tout est déjà rattaché dans « {name} »."));
        }
        (risks, expenses)
    }

    pub fn ged_docs(&self) -> Vec<GedDoc> {
        ged_docs_in(&self.project_snapshot())
    }

    fn open_ged_doc(&mut self, kind: DocKind, id: &str, project_id: &str) {
        if let Some(idx) = self.projects.iter().position(|p| p.id == project_id) {
            if idx != self.active_project {
                self.switch_project(idx);
            }
        }
        match kind {
            DocKind::Page => {
                if self.ws.select_document(AttachKind::Page, id) {
                    self.go(View::Docs);
                }
            }
            DocKind::Deck => {
                if self.ws.select_document(AttachKind::Deck, id) {
                    self.go(View::Presentation);
                }
            }
            DocKind::Grid => {
                if self.ws.select_document(AttachKind::Grid, id) {
                    self.go(View::Table);
                }
            }
            DocKind::Pdf => {
                if self.ws.pdfs.iter().any(|p| p.id == id) {
                    self.ws.selected_pdf_id = id.to_string();
                    self.go(View::Pdf);
                }
            }
        }
    }

    pub fn ged_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_ged")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        let docs = self.ged_docs();
        let mut open: Option<(DocKind, String, String)> = None;
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 330.0).max(420.0));
                    module_heading(ui, t, SuiteModule::Ged, "Tous les documents produits dans la suite, classés par type et par dossier.");
                    ui.add_space(5.0);
                    ui.horizontal(|ui| {
                        let (links, missing, state) = self.pgi_module_status(SuiteModule::Ged);
                        linked_chip(ui, t, state, links, missing);
                        kpi_chip(ui, t, &format!("{} documents", docs.len()));
                        kpi_chip(ui, t, &format!("{} pages", docs.iter().filter(|d| d.kind == DocKind::Page).count()));
                        kpi_chip(ui, t, &format!("{} présentations", docs.iter().filter(|d| d.kind == DocKind::Deck).count()));
                        kpi_chip(ui, t, &format!("{} PDF · {} classeurs", docs.iter().filter(|d| d.kind == DocKind::Pdf).count(), docs.iter().filter(|d| d.kind == DocKind::Grid).count()));
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ghost_button(ui, t, "Nouveau document", Some(Icon::Doc)).clicked() {
                        self.templates_kind = TemplateKind::Doc;
                        self.modal = crate::ModalKind::Templates;
                    }
                });
            });
            ui.add_space(10.0);
            let gap = 8.0;
            let w = ((width - gap * 3.0) / 4.0).max(160.0);
            let projects_covered = {
                let mut ids: Vec<&str> = docs.iter().map(|d| d.project_id.as_str()).collect();
                ids.sort();
                ids.dedup();
                ids.len()
            };
            let attachments: usize = self.projects.iter().map(|p| p.tasks.iter().map(|t| t.attachments.len()).sum::<usize>()).sum();
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(ui, t, w, "Documents", &docs.len().to_string(), "pages, decks, PDF et classeurs", Icon::Clip,
                    Color32::from_rgb(236, 244, 250), Color32::from_rgb(83, 126, 158), 0.0, Color32::from_rgb(151, 190, 215));
                stat_card(ui, t, w, "Dossiers", &projects_covered.to_string(), "projets couverts", Icon::Portfolio,
                    Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235));
                stat_card(ui, t, w, "Pièces jointes", &attachments.to_string(), "reliées à une tâche", Icon::Link,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232));
                stat_card(ui, t, w, "PDF importés", &docs.iter().filter(|d| d.kind == DocKind::Pdf).count().to_string(), "lus par PDFCraft", Icon::Pdf,
                    Color32::from_rgb(255, 238, 238), Color32::from_rgb(178, 88, 88), 0.0, Color32::from_rgb(235, 150, 150));
            });
            ui.add_space(10.0);

            ui.horizontal(|ui| {
                search_box(ui, t, &mut self.ged_query, "Rechercher un document, un dossier…", 330.0);
                ui.add_space(8.0);
                if ged_kind_chip(ui, t, "Tous", self.ged_kind.is_none()).clicked() {
                    self.ged_kind = None;
                }
                for kind in DocKind::ALL {
                    if ged_kind_chip(ui, t, kind.short(), self.ged_kind == Some(kind)).clicked() {
                        self.ged_kind = Some(kind);
                    }
                    ui.add_space(2.0);
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let projects = self.projects.clone();
                    let selected = projects.iter().find(|p| p.id == self.ged_project).map(|p| p.project_name.clone()).unwrap_or_else(|| "Tous les dossiers".into());
                    egui::ComboBox::from_id_salt("pgi_ged_project").width(190.0).selected_text(selected).show_ui(ui, |ui| {
                        ui.selectable_value(&mut self.ged_project, String::new(), "Tous les dossiers");
                        for p in &projects {
                            ui.selectable_value(&mut self.ged_project, p.id.clone(), p.project_name.clone());
                        }
                    });
                });
            });
            ui.add_space(8.0);

            let query = self.ged_query.trim().to_lowercase();
            let filtered: Vec<&GedDoc> = docs.iter().filter(|d| {
                let kind_ok = self.ged_kind.map(|k| k == d.kind).unwrap_or(true);
                let project_ok = self.ged_project.is_empty() || self.ged_project == d.project_id;
                let query_ok = query.is_empty() || d.title.to_lowercase().contains(&query) || d.project_name.to_lowercase().contains(&query);
                kind_ok && project_ok && query_ok
            }).collect();
            form_card(ui, t, |ui| {
                let title_w = (width - 130.0 - 170.0 - 160.0 - 74.0 - 70.0).max(160.0);
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = 0.0;
                    table_cell(ui, 130.0, "Type", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, title_w, "Titre", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 170.0, "Dossier", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 160.0, "Détail", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 74.0, "Modifié", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                    table_cell(ui, 70.0, "", semibold(8.4), t.faint, Align2::CENTER_CENTER);
                });
                ui.add_space(2.0);
                for (i, d) in filtered.iter().enumerate() {
                    let title_w = (width - 130.0 - 170.0 - 160.0 - 74.0 - 70.0).max(160.0);
                    table_row(ui, t, width - 24.0, i, 28.0, |ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::new(130.0, 24.0), Sense::hover());
                        paint_icon(ui.painter(), Pos2::new(r.left() + 12.0, r.center().y), 8.0, d.kind.icon(), t.faint);
                        ui.painter().text(Pos2::new(r.left() + 23.0, r.center().y), Align2::LEFT_CENTER, d.kind.short(), regular(8.4), t.muted);
                        table_cell(ui, title_w, &truncate(&d.title, (title_w / 4.6) as usize), regular(8.8), t.ink, Align2::LEFT_CENTER);
                        table_cell(ui, 170.0, &truncate(&d.project_name, 26), regular(8.6), t.muted, Align2::LEFT_CENTER);
                        table_cell(ui, 160.0, &truncate(&d.detail, 28), regular(8.5), t.faint, Align2::LEFT_CENTER);
                        table_cell(ui, 74.0, &ts_date(d.updated), regular(8.4), t.faint, Align2::LEFT_CENTER);
                        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(Rect::from_min_size(ui.cursor().left_top(), Vec2::new(70.0, 24.0))));
                        child.spacing_mut().item_spacing.x = 0.0;
                        if mini_button(&mut child, t, "Ouvrir", true) {
                            open = Some((d.kind, d.id.clone(), d.project_id.clone()));
                        }
                    });
                }
                if filtered.is_empty() {
                    ui.add_space(6.0);
                    ui.label(RichText::new("Aucun document ne correspond à ce filtre.").font(regular(9.6)).color(t.faint));
                }
                ui.add_space(3.0);
                ui.horizontal(|ui| {
                    kpi_chip(ui, t, &format!("{} document(s) affiché(s)", filtered.len()));
                    kpi_chip(ui, t, "Ouvrir place le document dans son module d'origine");
                });
            });
            ui.add_space(8.0);
        });
        if let Some((kind, id, project)) = open {
            self.open_ged_doc(kind, &id, &project);
        }
    }

    // --------------------------------------------------------- connexions view

    pub fn links_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let reports = self.pgi_report();
        let linked_total: usize = reports.iter().map(|r| r.linked).sum();
        let missing_total: usize = reports.iter().map(|r| r.missing).sum();
        let wired = reports.iter().filter(|r| r.linked > 0).count();
        let covered: usize = {
            let mut ids: Vec<String> = Vec::new();
            for r in &reports {
                for l in &r.links {
                    if let Some(LinkTarget::Project(id)) = &l.target {
                        if !ids.contains(id) {
                            ids.push(id.clone());
                        }
                    }
                }
            }
            ids.len()
        };
        let mut scroll = ScrollArea::vertical()
            .id_salt("pgi_links")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        let mut selected = self.links_selected;
        let mut open: Option<LinkTarget> = None;
        let mut go_module = false;
        let mut repair = false;
        let mut missing_only = self.links_missing_only;
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() - 380.0).max(420.0));
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(38.0), Sense::hover());
                        gradient_rect(ui.painter(), r, Color32::from_rgb(214, 199, 250), Color32::from_rgb(174, 222, 214));
                        ui.painter().rect_stroke(r, CornerRadius::same(12), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 220)), StrokeKind::Inside);
                        paint_icon(ui.painter(), r.center(), 11.0, Icon::Link, Color32::from_rgb(58, 48, 86));
                        ui.add_space(5.0);
                        ui.vertical(|ui| {
                            ui.label(RichText::new("Connexions des plugins").font(semibold(25.0)).color(t.ink));
                            ui.label(RichText::new("Ce que chaque plugin partage réellement avec les logiciels de la suite, ligne par ligne.").font(regular(11.0)).color(t.muted));
                        });
                    });
                    ui.add_space(7.0);
                    ui.horizontal(|ui| {
                        kpi_chip(ui, t, &format!("{wired} / 7 plugins branchés"));
                        kpi_chip(ui, t, &format!("{linked_total} connexions actives"));
                        kpi_chip(ui, t, &format!("{missing_total} à relier"));
                        kpi_chip(ui, t, "liens recalculés à chaque affichage");
                    });
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if missing_total > 0 {
                        if primary_button(ui, t, "Relier au dossier ouvert", Some(Icon::Link)).clicked() {
                            repair = true;
                        }
                        ui.add_space(6.0);
                    }
                    if ghost_button(ui, t, "Ouvrir le module", Some(Icon::ArrowRight)).clicked() {
                        go_module = true;
                    }
                });
            });
            ui.add_space(12.0);

            let gap = 8.0;
            let w = ((width - gap * 3.0) / 4.0).max(160.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(ui, t, w, "Plugins branchés", &format!("{wired} / 7"), "au moins une connexion active", Icon::Link,
                    Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235));
                stat_card(ui, t, w, "Connexions actives", &linked_total.to_string(), "entre plugins et logiciels", Icon::Check,
                    Color32::from_rgb(230, 246, 237), Color32::from_rgb(58, 133, 94), 0.0, Color32::from_rgb(140, 200, 170));
                stat_card(ui, t, w, "À relier", &missing_total.to_string(), "référence(s) sans contrepartie", Icon::Warning,
                    Color32::from_rgb(255, 246, 224), Color32::from_rgb(160, 118, 42), 0.0, Color32::from_rgb(235, 196, 120));
                stat_card(ui, t, w, "Dossiers couverts", &covered.to_string(), "reliés par au moins un module", Icon::Portfolio,
                    Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232));
            });
            ui.add_space(12.0);

            ui.horizontal(|ui| {
                for m in SuiteModule::ALL {
                    let r = reports.iter().find(|r| r.module == m);
                    let (state, links) = r.map(|r| (r.state, r.linked)).unwrap_or((PluginState::Vide, 0));
                    if plugin_chip(ui, t, m, state, links, selected == m) {
                        selected = m;
                    }
                    ui.add_space(3.0);
                }
            });
            ui.add_space(10.0);

            let report = reports.iter().find(|r| r.module == selected);
            let (state, links, missing) = report.map(|r| (r.state, r.linked, r.missing)).unwrap_or((PluginState::Vide, 0, 0));
            let left_w = 296.0f32.min(width * 0.32);
            ui.horizontal_top(|ui| {
                ui.allocate_ui_with_layout(Vec2::new(left_w, 380.0), Layout::top_down(Align::Min), |ui| {
                    form_card(ui, t, |ui| {
                        let (soft, ink, _bar) = selected.colors();
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(13), soft);
                        paint_icon(ui.painter(), r.center(), 12.0, selected.icon(), ink);
                        ui.add_space(4.0);
                        ui.label(RichText::new(selected.label()).font(semibold(15.0)).color(t.ink));
                        ui.label(RichText::new(selected.role()).font(regular(9.4)).color(t.faint));
                        ui.add_space(6.0);
                        let (sbg, sfg) = state.colors();
                        let _ = status_pill(ui, &format!("{} · {} liens", state.label(), links), sfg, sbg, 118.0);
                        ui.add_space(7.0);
                        ui.label(RichText::new(format!("{links} connexion(s) active(s)")).font(semibold(19.0)).color(t.ink));
                        if missing > 0 {
                            ui.label(RichText::new(format!("{missing} référence(s) à relier")).font(regular(9.2)).color(Color32::from_rgb(160, 118, 42)));
                        } else if links > 0 {
                            ui.label(RichText::new("Toutes les références sont résolues.").font(regular(9.2)).color(Color32::from_rgb(58, 133, 94)));
                        } else {
                            ui.label(RichText::new("Aucun enregistrement pour l'instant.").font(regular(9.2)).color(t.faint));
                        }
                        ui.add_space(8.0);
                        ui.label(RichText::new(selected.shares()).font(regular(9.0)).color(t.muted));
                        ui.add_space(8.0);
                        if ghost_button(ui, t, "Ouvrir le module", Some(Icon::ArrowRight)).clicked() {
                            go_module = true;
                        }
                        if missing > 0 && ghost_button(ui, t, "Relier au dossier ouvert", Some(Icon::Link)).clicked() {
                            repair = true;
                        }
                        ui.add_space(4.0);
                        ui.label(
                            RichText::new("Un lien est une référence réelle : renommer un dossier, supprimer un document ou changer un responsable met cette liste à jour immédiatement.")
                                .font(regular(8.4))
                                .color(t.faint),
                        );
                    });
                });
                ui.add_space(10.0);
                let right_w = (width - left_w - 10.0).max(380.0);
                ui.allocate_ui_with_layout(Vec2::new(right_w, 380.0), Layout::top_down(Align::Min), |ui| {
                    form_card(ui, t, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("Journal des connexions").font(semibold(11.5)).color(t.ink));
                            ui.add_space(6.0);
                            kpi_chip(ui, t, "Ouvrir amène au dossier, au collaborateur ou au document lié");
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ged_kind_chip(ui, t, "À relier", missing_only).clicked() {
                                    missing_only = !missing_only;
                                }
                                ui.add_space(3.0);
                                if ged_kind_chip(ui, t, "Tout", !missing_only).clicked() {
                                    missing_only = false;
                                }
                            });
                        });
                        ui.add_space(5.0);
                        let row_w = (right_w - 24.0).max(320.0);
                        let action_x = row_w - 66.0;
                        let kind_x = action_x - 96.0;
                        let target_x = 268.0f32.min(row_w * 0.34).max(150.0);
                        let target_w = (kind_x - target_x - 10.0).max(70.0);
                        ui.horizontal(|ui| {
                            ui.spacing_mut().item_spacing.x = 0.0;
                            table_cell(ui, target_x, "Enregistrement du plugin", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                            table_cell(ui, target_w, "Relié à", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                            table_cell(ui, 84.0, "Type", semibold(8.4), t.faint, Align2::LEFT_CENTER);
                            table_cell(ui, 66.0, "", semibold(8.4), t.faint, Align2::CENTER_CENTER);
                        });
                        ui.add_space(2.0);
                        let mut rows: Vec<&PluginLink> = report
                            .map(|r| r.links.iter().filter(|l| !missing_only || !l.is_linked()).collect())
                            .unwrap_or_default();
                        // Unresolved references first: they are the ones to act on.
                        rows.sort_by_key(|l| l.is_linked());
                        if rows.is_empty() {
                            ui.add_space(10.0);
                            ui.label(
                                RichText::new(if missing_only {
                                    "Aucun lien à compléter pour ce plugin : tout est branché."
                                } else {
                                    "Ce plugin n'a encore aucun enregistrement reliant un logiciel."
                                })
                                .font(regular(9.6))
                                .color(t.faint),
                            );
                        }
                        for (i, l) in rows.iter().enumerate() {
                            let (rect, resp) = ui.allocate_exact_size(Vec2::new(row_w, 44.0), Sense::click());
                            if i % 2 == 1 {
                                ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 78));
                            }
                            if resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
                            }
                            let (soft, ink, _bar) = selected.colors();
                            ui.painter().circle_filled(Pos2::new(rect.left() + 12.0, rect.center().y), 9.0, soft);
                            paint_icon(ui.painter(), Pos2::new(rect.left() + 12.0, rect.center().y), 5.6, selected.icon(), ink);
                            ui.painter().text(Pos2::new(rect.left() + 26.0, rect.center().y - 8.0), Align2::LEFT_CENTER, truncate(&l.source, (target_x / 5.0) as usize), semibold(9.2), t.ink);
                            ui.painter().text(Pos2::new(rect.left() + 26.0, rect.center().y + 8.0), Align2::LEFT_CENTER, truncate(&l.source_detail, (target_x / 4.6) as usize), regular(8.2), t.faint);
                            paint_icon(ui.painter(), Pos2::new(rect.left() + target_x - 12.0, rect.center().y), 6.0, Icon::ArrowRight, if l.is_linked() { t.faint } else { Color32::from_rgb(160, 118, 42) });
                            let target_color = if l.is_linked() { t.ink } else { Color32::from_rgb(160, 118, 42) };
                            ui.painter().text(Pos2::new(rect.left() + target_x, rect.center().y - 8.0), Align2::LEFT_CENTER, truncate(&l.target_label, (target_w / 5.0) as usize), regular(9.2), target_color);
                            ui.painter().text(Pos2::new(rect.left() + target_x, rect.center().y + 8.0), Align2::LEFT_CENTER, truncate(&l.target_detail, (target_w / 4.6) as usize), regular(8.2), t.faint);
                            let kind = Rect::from_min_size(Pos2::new(rect.left() + kind_x, rect.center().y - 10.0), Vec2::new(84.0, 20.0));
                            ui.painter().rect_filled(kind, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
                            ui.painter().text(kind.center(), Align2::CENTER_CENTER, l.target_kind, regular(8.0), t.muted);
                            let action = Rect::from_min_size(Pos2::new(rect.left() + action_x, rect.center().y - 10.0), Vec2::new(66.0, 20.0));
                            let mut child = ui.new_child(egui::UiBuilder::new().max_rect(action));
                            child.spacing_mut().item_spacing.x = 0.0;
                            if l.is_linked() {
                                if mini_button(&mut child, t, "Ouvrir", true) {
                                    if let Some(target) = &l.target {
                                        open = Some(target.clone());
                                    }
                                }
                            } else if selected == SuiteModule::Risk || selected == SuiteModule::Compta {
                                if mini_button(&mut child, t, "Relier", true) {
                                    repair = true;
                                }
                            } else {
                                ui.painter().text(action.center(), Align2::CENTER_CENTER, "à relier", regular(8.0), t.faint);
                            }
                        }
                        ui.add_space(5.0);
                        ui.horizontal(|ui| {
                            kpi_chip(ui, t, &format!("{} ligne(s) affichée(s)", rows.len()));
                            kpi_chip(ui, t, "références lues dans les enregistrements, jamais recopiées");
                        });
                    });
                });
            });
            ui.add_space(10.0);
            form_card(ui, t, |ui| {
                ui.label(RichText::new("Comment les plugins sont branchés").font(semibold(11.0)).color(t.ink));
                ui.add_space(3.0);
                ui.label(
                    RichText::new("Les sept modules lisent la même base : Gestion Plus porte les clients, devis et factures ; Compta Plus en déduit le journal ; Projet Plus porte les dossiers, tâches et documents ; Risk Plus y rattache ses risques, RH Plus ses contrats, Learning Plus ses inscriptions et GED&ON Plus ses documents. La page ne stocke aucun lien en double : elle relit les identifiants de chaque fiche, c'est pourquoi un dossier renommé ou un document supprimé s'y voit tout de suite. « Relier au dossier ouvert » rattache les risques et les dépenses sans dossier au dossier ouvert ; les autres références (un devis d'un autre client, par exemple) restent visibles pour être complétées à la main.")
                        .font(regular(9.0))
                        .color(t.muted),
                );
            });
            ui.add_space(8.0);
        });
        self.links_selected = selected;
        self.links_missing_only = missing_only;
        if repair {
            self.pgi_attach_orphans();
        }
        if go_module {
            self.go(selected.view());
        }
        if let Some(target) = open {
            self.open_pgi_link(target);
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ComptaTab {
    Journal,
    Balance,
    Depenses,
}

impl ComptaTab {
    pub const ALL: [ComptaTab; 3] = [ComptaTab::Journal, ComptaTab::Balance, ComptaTab::Depenses];
    pub fn label(self) -> &'static str {
        match self {
            ComptaTab::Journal => "Journal",
            ComptaTab::Balance => "Balance",
            ComptaTab::Depenses => "Dépenses",
        }
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum RiskFilter {
    Tous,
    Ouverts,
    Critiques,
    Maitrises,
}

impl RiskFilter {
    pub const ALL: [RiskFilter; 4] = [RiskFilter::Tous, RiskFilter::Ouverts, RiskFilter::Critiques, RiskFilter::Maitrises];
    pub fn label(self) -> &'static str {
        match self {
            RiskFilter::Tous => "Tous",
            RiskFilter::Ouverts => "Ouverts",
            RiskFilter::Critiques => "Critiques",
            RiskFilter::Maitrises => "Maîtrisés",
        }
    }
}

fn risk_matches(r: &RiskItem, filter: RiskFilter) -> bool {
    match filter {
        RiskFilter::Tous => true,
        RiskFilter::Ouverts => r.status == RiskStatus::Open,
        RiskFilter::Critiques => r.level() == RiskLevel::Critique && r.status != RiskStatus::Closed,
        RiskFilter::Maitrises => r.status == RiskStatus::Mitigated,
    }
}

fn risk_status_colors(status: RiskStatus) -> (Color32, Color32) {
    match status {
        RiskStatus::Open => (Color32::from_rgb(178, 88, 88), Color32::from_rgb(255, 238, 238)),
        RiskStatus::Mitigated => (Color32::from_rgb(58, 133, 94), Color32::from_rgb(230, 246, 237)),
        RiskStatus::Closed => (Color32::from_rgb(110, 106, 120), Color32::from_rgb(240, 238, 245)),
    }
}

fn risk_level(probability: u8, impact: u8) -> RiskLevel {
    match probability.clamp(1, 5) * impact.clamp(1, 5) {
        20..=u8::MAX => RiskLevel::Critique,
        12..=19 => RiskLevel::Eleve,
        6..=11 => RiskLevel::Modere,
        _ => RiskLevel::Faible,
    }
}

fn compta_tab_chip(ui: &mut Ui, t: &Theme, label: &str, count: usize, active: bool) -> egui::Response {
    let text = format!("{label} · {count}");
    let galley = ui.painter().layout_no_wrap(text.clone(), if active { semibold(9.4) } else { regular(9.4) }, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 26.0, 27.0), Sense::click());
    ui.painter().rect_filled(
        rect,
        CornerRadius::same(9),
        if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 95) },
    );
    if active {
        ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, t.line), StrokeKind::Inside);
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn risk_filter_chip(ui: &mut Ui, t: &Theme, label: &str, count: usize, active: bool) -> egui::Response {
    let text = format!("{label} · {count}");
    let galley = ui.painter().layout_no_wrap(text.clone(), if active { semibold(9.4) } else { regular(9.4) }, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 24.0, 26.0), Sense::click());
    ui.painter().rect_filled(
        rect,
        CornerRadius::same(9),
        if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 95) },
    );
    if active {
        ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, t.line), StrokeKind::Inside);
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn ged_kind_chip(ui: &mut Ui, t: &Theme, label: &str, active: bool) -> egui::Response {
    let galley = ui.painter().layout_no_wrap(label.to_string(), if active { semibold(9.2) } else { regular(9.2) }, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 22.0, 26.0), Sense::click());
    ui.painter().rect_filled(
        rect,
        CornerRadius::same(9),
        if active { Color32::from_rgba_unmultiplied(255, 255, 255, 205) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 90) },
    );
    if active {
        ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, t.line), StrokeKind::Inside);
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

/// A passive chip at the top of each module: how many connections this plugin
/// currently has with the rest of the software. Clicking it is not needed; the
/// chip exists so the module itself says it is wired, not stand-alone.
fn linked_chip(ui: &mut Ui, _t: &Theme, state: PluginState, links: usize, missing: usize) {
    let text = if missing > 0 {
        format!("{} · {} liens · {} à relier", state.label(), links, missing)
    } else {
        format!("{} · {} liens", state.label(), links)
    };
    let (bg, fg) = state.colors();
    let galley = ui.painter().layout_no_wrap(text, regular(8.6), fg);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 34.0, 20.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(9), bg);
    paint_icon(ui.painter(), Pos2::new(rect.left() + 13.0, rect.center().y), 6.0, Icon::Link, fg);
    ui.painter().galley(Pos2::new(rect.left() + 24.0, rect.center().y - galley.size().y * 0.5), galley, fg);
}

/// One plugin in the connections selector: icon, name, state and link count.
fn plugin_chip(ui: &mut Ui, t: &Theme, m: SuiteModule, state: PluginState, links: usize, selected: bool) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(138.0, 36.0), Sense::click());
    let (soft, ink, bar) = m.colors();
    let (sbg, sfg) = state.colors();
    ui.painter().rect_filled(
        rect,
        CornerRadius::same(10),
        if selected { Color32::from_rgba_unmultiplied(255, 255, 255, 220) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 125) },
    );
    if selected {
        ui.painter().rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.2, bar), StrokeKind::Inside);
    } else if resp.hovered() {
        ui.painter().rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.0, t.line), StrokeKind::Inside);
    }
    ui.painter().circle_filled(Pos2::new(rect.left() + 16.0, rect.center().y), 9.0, soft);
    paint_icon(ui.painter(), Pos2::new(rect.left() + 16.0, rect.center().y), 5.6, m.icon(), ink);
    ui.painter().text(Pos2::new(rect.left() + 30.0, rect.top() + 14.0), Align2::LEFT_CENTER, truncate(m.label(), 16), if selected { semibold(8.8) } else { regular(8.8) }, t.ink);
    ui.painter().circle_filled(Pos2::new(rect.left() + 33.0, rect.top() + 26.0), 2.4, sfg);
    ui.painter().text(Pos2::new(rect.left() + 39.0, rect.top() + 26.0), Align2::LEFT_CENTER, state.label(), regular(7.4), sfg);
    ui.painter().text(Pos2::new(rect.right() - 12.0, rect.center().y), Align2::RIGHT_CENTER, links.to_string(), semibold(10.0), if selected { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

// ----------------------------------------------------------------------- tests

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::*;

    #[test]
    fn pgi_journal_is_balanced() {
        let db = GestionDb::seed();
        let (debit, credit) = db.journal_totals();
        assert!(debit > 0.0);
        assert!((debit - credit).abs() < 0.01, "journal {debit} vs {credit}");
        let balance = db.balance();
        let sum_debit: f64 = balance.iter().map(|r| r.debit).sum();
        let sum_credit: f64 = balance.iter().map(|r| r.credit).sum();
        assert!((sum_debit - sum_credit).abs() < 0.01);
    }

    #[test]
    fn pgi_risk_score_levels() {
        for (p, i, level) in [(1u8, 1u8, RiskLevel::Faible), (2, 3, RiskLevel::Modere), (3, 4, RiskLevel::Eleve), (4, 5, RiskLevel::Critique)] {
            assert_eq!(risk_level(p, i), level);
        }
        let mut risk = PgiData::seed().risks[0].clone();
        risk.probability = 5;
        risk.impact = 5;
        assert_eq!(risk.score(), 25);
        assert_eq!(risk.level(), RiskLevel::Critique);
    }

    #[test]
    fn pgi_suite_records_round_trip() {
        let mut db = GestionDb::seed();
        db.suite.risks.push(RiskItem {
            id: "rk-test".into(),
            project_id: "prj-main".into(),
            title: "Risque\ttest".into(),
            category: RiskCategory::Conformite,
            probability: 4,
            impact: 5,
            status: RiskStatus::Mitigated,
            owner_id: "u3".into(),
            due: "2026-12-31".into(),
            mitigation: "Ligne\nmulti-ligne".into(),
        });
        db.suite.expenses.push(Expense {
            id: "ex-test".into(),
            reference: "DEP-2026-099".into(),
            date: "2026-12-01".into(),
            label: "Test".into(),
            category: ExpenseCategory::Logiciels,
            amount_ht: 99.5,
            vat_rate: 20.0,
            project_id: String::new(),
            supplier: "Test".into(),
            paid: true,
        });
        let data = serialize_projects(&[seed_workspace()], 0, &db);
        let (_, _, back) = deserialize_projects(&data).expect("portfolio parses");
        assert!(back.suite.risks.iter().any(|r| r.id == "rk-test" && r.title == "Risque\ttest" && r.mitigation == "Ligne\nmulti-ligne"));
        assert!(back.suite.expenses.iter().any(|e| e.id == "ex-test" && (e.amount_ht - 99.5).abs() < 0.001));
        assert_eq!(back.suite.courses.len(), db.suite.courses.len());
        assert_eq!(back.suite.enrollments.len(), db.suite.enrollments.len());
        assert_eq!(back.suite.contracts.len(), db.suite.contracts.len());
    }

    #[test]
    fn pgi_legacy_portfolio_gets_the_seed_suite() {
        let ws = serialize_workspace(&seed_workspace());
        let legacy = format!("PPLUSM2\nACTIVE\t0\nGESTION\t1\nWS\t{}\n", esc(&ws));
        let (_, _, db) = deserialize_projects(&legacy).expect("legacy parses");
        assert!(db.suite.risks.len() >= 6);
        assert!(!db.suite.expenses.is_empty());
        let empty = format!("PPLUSM2\nACTIVE\t0\nGESTION\t1\nSUITE\t1\nWS\t{}\n", esc(&ws));
        let (_, _, db) = deserialize_projects(&empty).expect("empty suite parses");
        assert!(db.suite.is_empty());
    }

    #[test]
    fn pgi_suite_persists_to_disk() {
        let dir = std::env::current_dir()
            .unwrap_or_else(|_| std::path::PathBuf::from("."))
            .join("target")
            .join(format!("pgi-suite-{}", now_ms()));
        let mut db = GestionDb::seed();
        db.suite.risks.push(RiskItem {
            id: "rk-disk".into(),
            project_id: "prj-main".into(),
            title: "Risque enregistré sur disque".into(),
            category: RiskCategory::Budget,
            probability: 5,
            impact: 4,
            status: RiskStatus::Open,
            owner_id: "u1".into(),
            due: "2027-01-15".into(),
            mitigation: "Plan de repli".into(),
        });
        db.suite.expenses.push(Expense {
            id: "ex-disk".into(),
            reference: "DEP-2026-100".into(),
            date: "2026-12-02".into(),
            label: "Dépense enregistrée".into(),
            category: ExpenseCategory::Logiciels,
            amount_ht: 120.0,
            vat_rate: 20.0,
            project_id: String::new(),
            supplier: "Éditeur".into(),
            paid: false,
        });
        let install = Install { data_dir: dir.to_string_lossy().to_string(), ..Install::default() };
        save_projects_to(&dir, &dir, &[seed_workspace()], 0, &Appearance::default(), &install, &people(), &db).expect("save suite");
        let (_, _, _, _, _, back) = load_projects_from(&dir);
        assert!(back.suite.risks.iter().any(|r| r.id == "rk-disk" && r.score() == 20));
        assert!(back.suite.expenses.iter().any(|e| e.id == "ex-disk" && (e.total() - 144.0).abs() < 0.001));
        assert_eq!(back.suite.courses.len(), db.suite.courses.len());
        // The single-project file served to clients carries the same block.
        let served = std::fs::read_to_string(dir.join("workspace.ppplus")).expect("served file");
        assert!(served.contains("SUITE\t1"));
        assert!(served.contains("RISK\trk-disk"));
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn suite_links_resolve_the_seed_records() {
        let suite = PgiData::seed();
        let projects = vec![seed_workspace()];
        let team = people();
        let gestion = GestionDb::seed();
        let links = suite_links(&suite, &projects, &team, &gestion);
        let report = suite_link_report(links.clone());
        assert_eq!(report.len(), 7);
        // All seven plugins have at least one resolved connection: none is a
        // stand-alone demo anymore.
        assert!(report.iter().all(|r| r.linked > 0), "every plugin must be wired");
        // A resolved link never has an empty label.
        assert!(links.iter().filter(|l| l.is_linked()).all(|l| !l.target_label.trim().is_empty()));
        // Risk Plus points at both a dossier and an owner for every risk.
        let risk = report.iter().find(|r| r.module == SuiteModule::Risk).unwrap();
        assert_eq!(risk.links.len(), suite.risks.len() * 2);
        assert_eq!(risk.linked + risk.missing, risk.links.len());
        // The two general risks have no dossier yet: shown, not invented.
        assert_eq!(risk.missing, 2);
        assert_eq!(risk.state, PluginState::Partiel);
        // Contracts and enrolments all resolve against the shared directory.
        let rh = report.iter().find(|r| r.module == SuiteModule::Rh).unwrap();
        assert_eq!(rh.linked, suite.contracts.len());
        assert_eq!(rh.missing, 0);
        let learning = report.iter().find(|r| r.module == SuiteModule::Learning).unwrap();
        assert_eq!(learning.linked, suite.enrollments.len());
        assert_eq!(learning.missing, 0);
        // GED&ON Plus lists every document of every dossier and reaches it.
        let ged = report.iter().find(|r| r.module == SuiteModule::Ged).unwrap();
        assert_eq!(ged.linked, ged_docs_in(&projects).len());
        assert!(ged.links.iter().all(|l| matches!(l.target, Some(LinkTarget::Project(..)))));
    }

    #[test]
    fn repair_wires_orphan_risks_and_expenses() {
        let mut suite = PgiData::seed();
        let risks_before = suite.risks.iter().filter(|r| r.project_id.trim().is_empty()).count();
        assert_eq!(risks_before, 2);
        assert_eq!(suite.attach_orphan_risks("prj-main"), risks_before);
        assert_eq!(suite.attach_orphan_risks("prj-main"), 0, "a second click must not re-link");
        let expenses_before = suite.expenses.iter().filter(|e| e.project_id.trim().is_empty()).count();
        assert!(expenses_before > 0);
        assert_eq!(suite.attach_orphan_expenses("prj-main"), expenses_before);
        assert_eq!(suite.attach_orphan_expenses("prj-main"), 0);

        let projects = vec![seed_workspace()];
        let report = suite_link_report(suite_links(&suite, &projects, &people(), &GestionDb::seed()));
        let risk = report.iter().find(|r| r.module == SuiteModule::Risk).unwrap();
        assert_eq!(risk.missing, 0);
        assert_eq!(risk.state, PluginState::Relie);
        let compta = report.iter().find(|r| r.module == SuiteModule::Compta).unwrap();
        assert_eq!(compta.missing, 0);
    }

    #[test]
    fn a_stale_reference_is_reported_and_never_rewritten() {
        let mut suite = PgiData::seed();
        suite.risks[0].project_id = "dossier-supprime".into();
        let projects = vec![seed_workspace()];
        let report = suite_link_report(suite_links(&suite, &projects, &people(), &GestionDb::seed()));
        let risk = report.iter().find(|r| r.module == SuiteModule::Risk).unwrap();
        assert!(risk.links.iter().any(|l| !l.is_linked() && l.target_label == "Dossier introuvable"));
        let mut again = suite.clone();
        again.attach_orphan_risks("prj-main");
        assert_eq!(again.risks[0].project_id, "dossier-supprime", "only empty references are filled");
    }

    #[test]
    fn pgi_money_and_dates() {
        assert_eq!(money(0.0), "0,00 €");
        assert_eq!(money(1_234.5), "1\u{202f}234,50 €");
        assert_eq!(money(-12.0), "−12,00 €");
        assert_eq!(money(-17_148.33), "−17\u{202f}148,33 €");
        assert!(valid_date("2026-12-01"));
        assert!(!valid_date("01/12/2026"));
        assert_eq!(parse_money("1 234,50"), Some(1234.5));
    }
}
