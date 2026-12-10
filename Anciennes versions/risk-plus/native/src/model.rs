//! Business rules taken from the workbook (formulas mapped in MECHANICS.md)
//! plus the documented extensions (DUERP, SMART objectives, documents).

use crate::data::*;
use crate::date::{self, Date};

pub const ACTION_SLOT_LIMIT: usize = 10;
pub const PRIORITY_RISK_LIMIT: usize = 12;
pub const CRITICALITY_SCALE: f64 = 25.0;

pub const THEMES: [&str; 5] = [
    "Tronc commun",
    "Qualité",
    "Environnement",
    "Santé et sécurité",
    "Organisation SSE",
];

pub const CONSIGNES_STEPS: [&str; 5] = [
    "Choisissez un scope avec votre enseignant. Il comprend 50 questions : 25 communes et 25 dans le thème spécifique.",
    "Les questions du scope choisi restent en couleur ; les autres sont grisées. Lisez la question et les pistes pour trouver l'information.",
    "Observez une situation, interrogez une personne ou consultez un document accessible. Notez un exemple précis.",
    "Choisissez un statut : il apparaît dans la synthèse. Renseignez le constat pour documenter votre réponse ou justifier une exclusion.",
    "Dans « Plan d'actions », proposez deux ou trois améliorations réalistes avec un responsable et une échéance.",
];

pub const EVIDENCE_TIPS: [&str; 3] = [
    "Une preuve peut être une observation, un entretien précis ou un document. Précisez si la pratique est écrite, habituelle ou observée ponctuellement.",
    "Si vous ne trouvez pas l'information, laissez « Non évalué » et demandez à votre tuteur qui pourrait vous aider.",
    "Une PME non certifiée peut déjà appliquer des pratiques proches de celles attendues par les référentiels. Les rapprochements servent à les reconnaître.",
];

pub const DISCLAIMER: &str = "Votre diagnostic porte sur les questions et les situations étudiées. Il ne permet pas d'affirmer que toute l'entreprise respecte une norme ou est certifiée.";
pub const GRAVITY_RULE: &str = "La gravité globale est le maximum des trois dimensions. Si au moins deux dimensions atteignent 3 et que le maximum est inférieur à 5, un point de co-gravité est ajouté (plafond : 5).";
pub const PRIORITY_RULE: &str = "Les risques sont classés par maîtrise croissante puis gravité décroissante. Les douze premiers risques admissibles sont retenus. Les exemples peuvent être exclus du classement.";

pub const DUERP_FAMILIES: [&str; 12] = [
    "Risques chimiques et produits dangereux",
    "Risques physiques (bruit, vibrations, ambiances)",
    "Risques de manutention et postures",
    "Risques liés aux machines et équipements",
    "Risques électriques",
    "Risques de chute et de circulation",
    "Risques incendie et explosion",
    "Risques biologiques",
    "Risques organisationnels et psychosociaux",
    "Risques routiers et déplacements",
    "Risques liés aux tiers et coactivité",
    "Risques opérationnels",
];

pub const DUERP_RISK_STATUSES: [&str; 5] =
    ["À évaluer", "À traiter", "Action définie", "Maîtrisé", "Vérifié"];
pub const DUERP_ACTION_STATUSES: [&str; 4] = ["À faire", "En cours", "Réalisée", "Abandonnée"];
pub const DUERP_ACTION_TYPES: [&str; 5] =
    ["Prévention", "Protection", "Formation", "Organisation", "Technique"];
pub const DUERP_SEX_VALUES: [&str; 4] =
    ["Non différencié", "Surtout les femmes", "Surtout les hommes", "Tous concernés"];
pub const DUERP_PRINCIPLE_STATUSES: [&str; 4] =
    ["Non examiné", "À améliorer", "En place", "Non applicable"];
pub const DUERP_DEPOSIT_STATUSES: [&str; 3] =
    ["En attente du portail", "Déposé", "Non applicable"];
pub const DUERP_UPDATE_REASONS: [&str; 6] = [
    "Mise à jour annuelle",
    "Aménagement important",
    "Information nouvelle sur un risque",
    "Accident ou incident",
    "Nouvelle activité ou nouveau poste",
    "Autre",
];


pub struct ScopeDef {
    pub key: &'static str,
    pub bit: i64,
}

pub const SCOPES: [ScopeDef; 4] = [
    ScopeDef { key: "ISO 9001", bit: 1 },
    ScopeDef { key: "ISO 14001", bit: 2 },
    ScopeDef { key: "ISO 45001", bit: 4 },
    ScopeDef { key: "MASE", bit: 8 },
];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Default)]
pub enum Tone {
    #[default]
    Neutral,
    Green,
    Amber,
    Red,
    Blue,
    Violet,
    Rose,
    Peach,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Page {
    Dashboard,
    Audit,
    Risks,
    Priority,
    Matrix,
    Actions,
    Kanban,
    Duerp,
    Objectives,
    Bilan,
    Guide,
    Dossiers,
    Documents,
    Ecosystem,
    Assistant,
}

impl Page {
    pub const ALL: [Page; 15] = [
        Page::Dashboard,
        Page::Audit,
        Page::Risks,
        Page::Priority,
        Page::Matrix,
        Page::Actions,
        Page::Kanban,
        Page::Duerp,
        Page::Objectives,
        Page::Bilan,
        Page::Documents,
        Page::Guide,
        Page::Dossiers,
        Page::Ecosystem,
        Page::Assistant,
    ];
    pub fn label(self) -> &'static str {
        match self {
            Page::Dashboard => "Tableau de bord",
            Page::Audit => "Diagnostic qualité",
            Page::Risks => "Analyse des risques",
            Page::Priority => "Risques prioritaires",
            Page::Matrix => "Matrice de criticité",
            Page::Actions => "Plan d'actions",
            Page::Kanban => "Tableau Kanban",
            Page::Duerp => "DUERP",
            Page::Objectives => "Objectifs SMART",
            Page::Bilan => "Mon bilan",
            Page::Guide => "Guide & échelles",
            Page::Dossiers => "Dossiers & entités",
            Page::Documents => "Documents",
            Page::Ecosystem => "PGI Plus",
            Page::Assistant => "Assistant IA",
        }
    }
    pub fn monogram(self) -> &'static str {
        match self {
            Page::Dashboard => "TB",
            Page::Audit => "DQ",
            Page::Risks => "AR",
            Page::Priority => "RP",
            Page::Matrix => "MC",
            Page::Actions => "PA",
            Page::Kanban => "KB",
            Page::Duerp => "DU",
            Page::Objectives => "OS",
            Page::Bilan => "BI",
            Page::Guide => "GE",
            Page::Dossiers => "DO",
            Page::Documents => "DC",
            Page::Ecosystem => "PG",
            Page::Assistant => "IA",
        }
    }
    pub fn subtitle(self) -> &'static str {
        match self {
            Page::Dashboard => "Votre diagnostic, vos risques et vos preuves en un coup d'œil",
            Page::Audit => "Les 125 questions du classeur, statut par statut",
            Page::Risks => "Identifier, coter et maîtriser les risques de la PME",
            Page::Priority => "Le classement exact du classeur, limité aux douze premiers",
            Page::Matrix => "Fréquence × gravité : où se concentrent les risques",
            Page::Actions => "Dix propositions d'amélioration, avec responsable et échéance",
            Page::Kanban => "Les actions du plan, colonne par colonne, avec des catégories renommables",
            Page::Duerp => "Document unique d'évaluation des risques professionnels",
            Page::Objectives => "Des objectifs spécifiques, mesurables, atteignables, réalistes et datés",
            Page::Bilan => "Ce qui fonctionne, ce qui reste à vérifier et vos propositions",
            Page::Guide => "Les échelles du classeur, la méthode et les raccourcis",
            Page::Dossiers => "Plusieurs entreprises, sites ou diagnostics datés",
            Page::Documents => "Rapport d'étonnement et note d'opportunité",
            Page::Ecosystem => "Un dossier partagé avec Compta, Gestion, Projet, RH, Learning et GED&ON",
            Page::Assistant => "ChatGPT dans Risk Plus, et une passerelle MCP pour vos outils",
        }
    }
    pub fn group(self) -> &'static str {
        match self {
            Page::Dashboard => "PILOTAGE",
            Page::Audit | Page::Risks | Page::Priority | Page::Matrix | Page::Actions | Page::Kanban => {
                "DIAGNOSTIC QUALITÉ"
            }
            Page::Duerp => "SANTÉ & SÉCURITÉ",
            Page::Objectives | Page::Bilan | Page::Documents => "SUIVI & DOCUMENTS",
            Page::Guide => "RÉFÉRENCES",
            Page::Dossiers => "GESTION",
            Page::Ecosystem => "ÉCOSYSTÈME",
            Page::Assistant => "INTELLIGENCE",
        }
    }
}

pub fn page_from_key(key: &str) -> Option<Page> {
    match key {
        "dashboard" | "accueil" | "tableau" => Some(Page::Dashboard),
        "audit" | "diagnostic" => Some(Page::Audit),
        "risks" | "risques" => Some(Page::Risks),
        "priority" | "prioritaires" | "priorites" | "priorite" => Some(Page::Priority),
        "matrix" | "matrice" => Some(Page::Matrix),
        "actions" => Some(Page::Actions),
        "kanban" | "tableau-kanban" | "colonnes" => Some(Page::Kanban),
        "duerp" => Some(Page::Duerp),
        "objectives" | "objectifs" | "smart" => Some(Page::Objectives),
        "bilan" => Some(Page::Bilan),
        "guide" => Some(Page::Guide),
        "dossiers" => Some(Page::Dossiers),
        "documents" => Some(Page::Documents),
        "pgi" | "pgi-plus" | "ecosysteme" | "ecosystem" | "suite" => Some(Page::Ecosystem),
        "assistant" | "chatgpt" | "ia" | "mcp" => Some(Page::Assistant),
        _ => None,
    }
}

// ------------------------------------------------------------------ Kanban

/// The three canonical action statuses behind the Kanban columns. Their
/// display names live in `data::Kanban` and are editable: the statuses
/// themselves stay untouched so the workbook rules keep working.
pub const KANBAN_STATUSES: [&str; 3] = ["À faire", "En cours", "Réalisée"];

pub fn kanban_column(progress: &str) -> usize {
    match progress {
        "Réalisée" => 2,
        "En cours" => 1,
        _ => 0,
    }
}

pub fn kanban_next(column: usize) -> Option<&'static str> {
    KANBAN_STATUSES.get(column + 1).copied()
}

pub fn kanban_previous(column: usize) -> Option<&'static str> {
    column.checked_sub(1).and_then(|i| KANBAN_STATUSES.get(i)).copied()
}

// ------------------------------------------------------------------ statuses

pub fn status_info(status: &str) -> (&'static str, Tone) {
    match status {
        "Conforme" => ("Conforme", Tone::Green),
        "NC mineure" => ("NC mineure", Tone::Amber),
        "NC majeure" => ("NC majeure", Tone::Red),
        "Amélioration" => ("Amélioration", Tone::Blue),
        "Non applicable" => ("Non applicable", Tone::Violet),
        "Non évalué" | "" => ("Non évalué", Tone::Neutral),
        _ => ("Statut invalide", Tone::Red),
    }
}

pub fn documented(entry: &AuditEntry, statuses: &[String]) -> bool {
    let status = entry.status.as_str();
    statuses.iter().any(|s| s == status)
        && status != "Non évalué"
        && !entry.finding.trim().is_empty()
}

pub fn evaluated(entry: &AuditEntry, statuses: &[String]) -> bool {
    let status = entry.status.as_str();
    statuses.iter().any(|s| s == status)
        && status != "Non évalué"
        && status != "Non applicable"
}

pub fn doc_state(entry: &AuditEntry, statuses: &[String]) -> (String, Tone) {
    let status = entry.status.as_str();
    if status.is_empty() || status == "Non évalué" {
        return ("À évaluer".into(), Tone::Neutral);
    }
    if !statuses.iter().any(|s| s == status) {
        return ("Statut invalide".into(), Tone::Red);
    }
    if !entry.finding.trim().is_empty() {
        return ("Documenté".into(), Tone::Green);
    }
    if status == "Non applicable" {
        return ("Justifier l'exclusion".into(), Tone::Red);
    }
    ("Ajouter un constat".into(), Tone::Amber)
}

pub fn is_active(state: &State, q: &Question) -> bool {
    let scopes = state.meta.scopes;
    if scopes == 0 {
        return false;
    }
    SCOPES
        .iter()
        .any(|s| scopes & s.bit != 0 && q.frameworks.contains(s.key))
}

pub fn active_scopes(state: &State) -> Vec<&'static str> {
    SCOPES
        .iter()
        .filter(|s| state.meta.scopes & s.bit != 0)
        .map(|s| s.key)
        .collect()
}

pub fn scope_summary(state: &State) -> String {
    let active = active_scopes(state);
    match active.len() {
        0 => "Aucun périmètre".into(),
        1 => active[0].to_string(),
        2 => format!("{} + {}", active[0], active[1]),
        n => format!("{} périmètres · {} +{}", n, active[0], n - 1),
    }
}

pub fn question_body(text: &str) -> String {
    if let Some((head, rest)) = text.split_once(" — ") {
        if head.starts_with('Q') && head[1..].chars().all(|c| c.is_ascii_digit()) {
            return rest.to_string();
        }
    }
    text.to_string()
}

pub fn question_count_for_scope(questions: &[Question], key: &str) -> usize {
    questions.iter().filter(|q| q.frameworks.contains(key)).count()
}

// ------------------------------------------------------------------ metrics

#[derive(Clone, Debug, Default)]
pub struct ThemeStat {
    pub theme: String,
    pub planned: i64,
    pub documented: i64,
    pub na: i64,
    pub to_complete: i64,
    pub nc_major: i64,
    pub nc_minor: i64,
    pub improvement: i64,
    pub conform: i64,
    pub evaluated: i64,
    pub doc_rate: Option<f64>,
    pub na_rate: Option<f64>,
    pub to_complete_rate: Option<f64>,
    pub nc_major_rate: Option<f64>,
    pub nc_minor_rate: Option<f64>,
    pub improvement_rate: Option<f64>,
    pub conform_rate: Option<f64>,
    pub progress: Option<f64>,
    pub lecture: String,
    pub lecture_tone: Tone,
}

#[derive(Clone, Debug, Default)]
pub struct FrameworkStat {
    pub scope: String,
    pub planned: i64,
    pub documented: i64,
    pub na: i64,
    pub evaluated: i64,
    pub conform: i64,
    pub improvement: i64,
    pub nc_minor: i64,
    pub nc_major: i64,
    pub doc_rate: Option<f64>,
    pub progress: Option<f64>,
    pub points: Option<f64>,
}

#[derive(Clone, Debug, Default)]
pub struct Metrics {
    pub planned: i64,
    pub documented: i64,
    pub na_justified: i64,
    pub not_evaluated: i64,
    pub evaluated: i64,
    pub actions_proposed: i64,
    pub progress: Option<f64>,
    pub conformity: Option<f64>,
    pub conform: i64,
    pub improvement: i64,
    pub nc_minor: i64,
    pub nc_major: i64,
    pub na: i64,
    pub themes: Vec<ThemeStat>,
    pub frameworks: Vec<FrameworkStat>,
    pub risks_total: i64,
    pub risks_critique: i64,
    pub risks_majeur: i64,
    pub risks_important: i64,
    pub risks_faible: i64,
    pub risks_mineur: i64,
    pub risks_insufficient: i64,
    pub admissible_count: i64,
    pub priority_indices: Vec<usize>,
}

fn rate(v: i64, total: i64) -> Option<f64> {
    if total == 0 {
        None
    } else {
        Some(v as f64 / total as f64)
    }
}

pub fn lecture(stat: &ThemeStat) -> (String, Tone) {
    if stat.planned == 0 {
        return ("Non prévu pour ce scope".into(), Tone::Neutral);
    }
    if stat.evaluated + stat.na < stat.planned {
        return ("À poursuivre".into(), Tone::Peach);
    }
    if stat.documented < stat.planned {
        return ("Constats à compléter".into(), Tone::Amber);
    }
    ("Questions documentées".into(), Tone::Green)
}

pub fn compute_metrics(state: &State, questions: &[Question], statuses: &[String]) -> Metrics {
    let mut m = Metrics::default();
    let mut themes: Vec<ThemeStat> = THEMES
        .iter()
        .map(|t| ThemeStat {
            theme: t.to_string(),
            ..Default::default()
        })
        .collect();
    let mut frameworks: Vec<FrameworkStat> = SCOPES
        .iter()
        .map(|s| FrameworkStat {
            scope: s.key.to_string(),
            ..Default::default()
        })
        .collect();

    let mut counts = std::collections::BTreeMap::<String, i64>::new();
    for (i, q) in questions.iter().enumerate() {
        if !is_active(state, q) {
            continue;
        }
        let Some(entry) = state.audit.get(i) else {
            continue;
        };
        m.planned += 1;
        let doc = documented(entry, statuses);
        let na = entry.status == "Non applicable" && doc;
        if doc {
            m.documented += 1;
        }
        if na {
            m.na_justified += 1;
        }
        let eval = evaluated(entry, statuses);
        if eval {
            m.evaluated += 1;
        }
        *counts.entry(entry.status.clone()).or_insert(0) += 1;
        let ti = THEMES.iter().position(|t| *t == q.theme).unwrap_or(0);
        let ts = &mut themes[ti];
        ts.planned += 1;
        if eval {
            ts.evaluated += 1;
        }
        if doc {
            ts.documented += 1;
        }
        if na {
            ts.na += 1;
        }
        match entry.status.as_str() {
            "Conforme" => ts.conform += 1,
            "Amélioration" => ts.improvement += 1,
            "NC mineure" => ts.nc_minor += 1,
            "NC majeure" => ts.nc_major += 1,
            _ => {}
        }
        for (fi, s) in SCOPES.iter().enumerate() {
            if !q.frameworks.contains(s.key) {
                continue;
            }
            let fs = &mut frameworks[fi];
            fs.planned += 1;
            if eval {
                fs.evaluated += 1;
            }
            if doc {
                fs.documented += 1;
            }
            if na {
                fs.na += 1;
            }
            match entry.status.as_str() {
                "Conforme" => fs.conform += 1,
                "Amélioration" => fs.improvement += 1,
                "NC mineure" => fs.nc_minor += 1,
                "NC majeure" => fs.nc_major += 1,
                _ => {}
            }
        }
    }
    for ts in &mut themes {
        ts.to_complete = (ts.planned - ts.documented).max(0);
        ts.doc_rate = rate(ts.documented, ts.planned);
        ts.na_rate = rate(ts.na, ts.planned);
        ts.to_complete_rate = rate(ts.to_complete, ts.planned);
        ts.nc_major_rate = rate(ts.nc_major, ts.planned);
        ts.nc_minor_rate = rate(ts.nc_minor, ts.planned);
        ts.improvement_rate = rate(ts.improvement, ts.planned);
        ts.conform_rate = rate(ts.conform, ts.planned);
        let denom = (ts.planned - ts.na).max(0);
        ts.progress = rate(ts.evaluated, denom);
        let (label, tone) = lecture(ts);
        ts.lecture = label;
        ts.lecture_tone = tone;
    }
    for fs in &mut frameworks {
        fs.doc_rate = rate(fs.documented, fs.planned);
        fs.progress = rate(fs.evaluated, (fs.planned - fs.na).max(0));
        fs.points = rate(fs.conform + fs.improvement, fs.evaluated);
    }
    m.not_evaluated = (m.planned - m.evaluated - m.na_justified).max(0);
    let denom = (m.planned - m.na_justified).max(0);
    m.progress = rate(m.evaluated, denom);
    let conform = counts.get("Conforme").copied().unwrap_or(0);
    let improvement = counts.get("Amélioration").copied().unwrap_or(0);
    m.conform = conform;
    m.improvement = improvement;
    m.nc_minor = counts.get("NC mineure").copied().unwrap_or(0);
    m.nc_major = counts.get("NC majeure").copied().unwrap_or(0);
    m.na = counts.get("Non applicable").copied().unwrap_or(0);
    m.conformity = rate(conform + improvement, m.evaluated);
    m.actions_proposed = state
        .actions
        .iter()
        .filter(|a| !a.text.trim().is_empty())
        .count() as i64;

    for r in &state.risks {
        let level = risk_level(risk_criticality(r));
        match level.label.as_str() {
            "Critique" => m.risks_critique += 1,
            "Majeur" => m.risks_majeur += 1,
            "Important" => m.risks_important += 1,
            "Faible" => m.risks_faible += 1,
            "Mineur" => m.risks_mineur += 1,
            _ => {}
        }
        if (0..=2).contains(&r.control) {
            m.risks_insufficient += 1;
        }
    }
    m.risks_total = state.risks.len() as i64;
    m.admissible_count = state
        .risks
        .iter()
        .filter(|r| risk_admissible(r, state.meta.include_examples))
        .count() as i64;
    m.priority_indices = priority_indices(state);
    m.themes = themes;
    m.frameworks = frameworks;
    m
}

pub fn nc_total(m: &Metrics) -> i64 {
    m.nc_minor + m.nc_major
}

// ------------------------------------------------------------------ risks

pub fn risk_gravity(risk: &Risk) -> Option<i64> {
    let vals = [risk.social, risk.economic, risk.environmental];
    if vals.iter().any(|v| *v < 0 || *v > 5) {
        return None;
    }
    let max = *vals.iter().max().unwrap_or(&0);
    let high = vals.iter().filter(|v| **v >= 3).count();
    let bonus = if max < 5 && high >= 2 { 1 } else { 0 };
    Some((max + bonus).min(5))
}

pub fn risk_criticality(risk: &Risk) -> Option<i64> {
    let g = risk_gravity(risk)?;
    if !(1..=5).contains(&risk.frequency) {
        return None;
    }
    Some(risk.frequency * g)
}

pub fn risk_criticality_ratio(risk: &Risk) -> Option<f64> {
    risk_criticality(risk).map(|c| c as f64 / CRITICALITY_SCALE)
}

#[derive(Clone, Debug)]
pub struct RiskLevel {
    pub label: String,
    pub tone: Tone,
    pub exact: bool,
    pub min: i64,
    pub max: i64,
}

pub fn risk_level(criticality: Option<i64>) -> RiskLevel {
    let Some(c) = criticality else {
        return RiskLevel {
            label: "Non coté".into(),
            tone: Tone::Neutral,
            exact: false,
            min: 0,
            max: 0,
        };
    };
    if c <= 0 {
        return RiskLevel {
            label: "Non coté".into(),
            tone: Tone::Neutral,
            exact: false,
            min: 0,
            max: 0,
        };
    }
    // Source order: 25, 15-20, 8-12, 3-6, 1-2. First floor wins (defensive).
    let bands = [
        (25, 25, "Critique", Tone::Red),
        (15, 20, "Majeur", Tone::Peach),
        (8, 12, "Important", Tone::Amber),
        (3, 6, "Faible", Tone::Green),
        (1, 2, "Mineur", Tone::Blue),
    ];
    let mut chosen = &bands[4];
    for b in &bands {
        if c >= b.0 {
            chosen = b;
            break;
        }
    }
    RiskLevel {
        label: chosen.2.into(),
        tone: chosen.3,
        exact: c >= chosen.0 && c <= chosen.1,
        min: chosen.0,
        max: chosen.1,
    }
}

pub fn risk_priority(risk: &Risk) -> Option<f64> {
    let ratio = risk_criticality_ratio(risk)?;
    Some(ratio * ((5.0 - risk.control as f64) / 5.0))
}

pub fn risk_priority_sort_key(risk: &Risk) -> i64 {
    match risk_gravity(risk) {
        Some(g) => 6 * risk.control + 5 - g,
        None => 999,
    }
}

pub fn risk_is_example(risk: &Risk) -> bool {
    risk.title.starts_with("EX1 :") || risk.title.starts_with("EX2 :")
}

pub fn risk_admissible(risk: &Risk, include_examples: bool) -> bool {
    if risk.title.trim().is_empty() {
        return false;
    }
    if !(1..=5).contains(&risk.frequency) || !(0..=5).contains(&risk.control) {
        return false;
    }
    let Some(g) = risk_gravity(risk) else {
        return false;
    };
    if !(0..=5).contains(&g) {
        return false;
    }
    include_examples || !risk_is_example(risk)
}

pub fn priority_indices(state: &State) -> Vec<usize> {
    let include = state.meta.include_examples;
    let mut candidates: Vec<(usize, i64)> = state
        .risks
        .iter()
        .enumerate()
        .filter(|(_, r)| risk_admissible(r, include))
        .map(|(i, r)| (i, risk_priority_sort_key(r)))
        .collect();
    candidates.sort_by_key(|(i, key)| (*key, *i));
    candidates
        .into_iter()
        .take(PRIORITY_RISK_LIMIT)
        .map(|(i, _)| i)
        .collect()
}

pub fn risk_rank(state: &State, risk_id: i64) -> Option<usize> {
    priority_indices(state)
        .iter()
        .position(|i| state.risks[*i].id == risk_id)
        .map(|p| p + 1)
}

pub fn risk_ref(rank: usize) -> String {
    format!("R{rank:02}")
}

pub fn scale_row(rows: &[ScaleRow], value: Option<i64>) -> Option<&ScaleRow> {
    let v = value?;
    rows.iter().find(|r| r.level == v)
}

pub fn scale_label(rows: &[ScaleRow], value: Option<i64>) -> String {
    scale_row(rows, value)
        .map(|r| r.label.clone())
        .unwrap_or_else(|| "Non évaluée".into())
}

pub fn scale_text(rows: &[ScaleRow], value: Option<i64>) -> String {
    scale_row(rows, value)
        .map(|r| format!("{} - {}", r.label, r.definition))
        .unwrap_or_else(|| "Non évaluée".into())
}

// ------------------------------------------------------------------ actions

pub fn action_constat(state: &State, questions: &[Question], action: &Action) -> String {
    let Some(code) = action.question.as_deref() else {
        return String::new();
    };
    let Some(q) = questions.iter().position(|q| q.code == code) else {
        return String::new();
    };
    state
        .audit
        .get(q)
        .map(|e| e.finding.clone())
        .unwrap_or_default()
}

pub fn question_has_action(state: &State, code: &str) -> bool {
    state.actions.iter().any(|a| {
        a.question.as_deref() == Some(code) && !a.text.trim().is_empty()
    })
}

pub fn action_check(
    state: &State,
    questions: &[Question],
    action: &Action,
    statuses: &[String],
    today: Date,
) -> (String, Tone) {
    let Some(code) = action.question.as_deref() else {
        return ("Aucune question liée".into(), Tone::Neutral);
    };
    if !questions.iter().any(|q| q.code == code) {
        return ("Question inconnue".into(), Tone::Red);
    }
    if action.text.trim().is_empty() || action.owner.trim().is_empty() {
        return ("Compléter action, responsable et échéance".into(), Tone::Amber);
    }
    let Some(due) = date::parse_date(&action.deadline) else {
        return ("Compléter action, responsable et échéance".into(), Tone::Amber);
    };
    if action.progress == "Réalisée" {
        return ("Réalisée".into(), Tone::Green);
    }
    if due < today {
        return ("Échéance dépassée".into(), Tone::Red);
    }
    let _ = statuses;
    ("À suivre".into(), Tone::Blue)
}

// ------------------------------------------------------------------ SMART

#[derive(Clone, Debug, Default)]
pub struct SmartTest {
    pub label: String,
    pub ok: bool,
    pub hint: String,
}

#[derive(Clone, Debug, Default)]
pub struct SmartCheck {
    pub valid: bool,
    pub missing: Vec<String>,
    pub tests: Vec<SmartTest>,
    pub score: usize,
    pub total: usize,
    pub notes: Vec<String>,
}

#[derive(Clone, Debug, Default)]
pub struct SmartChecks {
    pub s: SmartCheck,
    pub m: SmartCheck,
    pub a: SmartCheck,
    pub r: SmartCheck,
    pub t: SmartCheck,
}

pub const SMART_VERBS: [&str; 27] = [
    "réduire", "augmenter", "former", "installer", "obtenir", "mettre", "créer", "mettre en place",
    "supprimer", "remplacer", "organiser", "planifier", "mesurer", "suivre", "documenter",
    "certifier", "atteindre", "diminuer", "améliorer", "optimiser", "renforcer", "développer",
    "favoriser", "moderniser", "booster", "sécuriser", "formaliser",
];

const SMART_VAGUE: [&str; 7] = [
    "améliorer",
    "optimiser",
    "renforcer",
    "développer",
    "favoriser",
    "moderniser",
    "booster",
];

fn contains_word(haystack: &str, needle: &str) -> bool {
    let hay = haystack.to_lowercase();
    let ndl = needle.to_lowercase();
    let mut start = 0usize;
    while let Some(pos) = hay[start..].find(&ndl) {
        let abs = start + pos;
        let before_ok = abs == 0
            || !hay[..abs]
                .chars()
                .next_back()
                .map(|c| c.is_alphanumeric())
                .unwrap_or(false);
        let after = abs + ndl.len();
        let after_ok = after >= hay.len()
            || !hay[after..]
                .chars()
                .next()
                .map(|c| c.is_alphanumeric())
                .unwrap_or(false);
        if before_ok && after_ok {
            return true;
        }
        start = after;
    }
    false
}

fn smart_number(text: &str) -> Option<f64> {
    let cleaned: String = text
        .chars()
        .filter(|c| c.is_ascii_digit() || *c == '.' || *c == ',' || *c == '-')
        .collect();
    if cleaned.is_empty() {
        return None;
    }
    cleaned.replace(',', ".").parse().ok()
}

fn has_digit(text: &str) -> bool {
    text.chars().any(|c| c.is_ascii_digit())
}

pub fn objective_checks(obj: &Objective) -> SmartChecks {
    SmartChecks {
        s: check_s(obj),
        m: check_m(obj),
        a: check_a(obj),
        r: check_r(obj),
        t: check_t(obj),
    }
}

fn check_s(obj: &Objective) -> SmartCheck {
    let result = obj.s.result.trim();
    let scope = obj.s.scope.trim();
    let audience = obj.s.audience.trim();
    let mut missing = Vec::new();
    if result.chars().count() < 12 {
        missing.push("le résultat attendu (12 caractères minimum)".to_string());
    }
    if scope.is_empty() {
        missing.push("le périmètre concerné".to_string());
    }
    if audience.is_empty() {
        missing.push("les personnes ou clients concernés".to_string());
    }
    if !obj.s.single {
        missing.push("la confirmation qu'il s'agit d'un seul résultat".to_string());
    }
    let verb = SMART_VERBS
        .iter()
        .find(|v| contains_word(result, v))
        .copied()
        .unwrap_or("");
    let vague: Vec<&str> = SMART_VAGUE
        .iter()
        .filter(|w| result.to_lowercase().contains(**w))
        .copied()
        .collect();
    let mut tests = vec![
        SmartTest {
            label: "Verbe d'action".into(),
            ok: !verb.is_empty(),
            hint: if verb.is_empty() {
                "Commencez par réduire, former, installer, obtenir…".into()
            } else {
                format!("« {verb} » détecté.")
            },
        },
        SmartTest {
            label: "Périmètre précis".into(),
            ok: !scope.is_empty(),
            hint: "Site, atelier, service ou processus concerné.".into(),
        },
        SmartTest {
            label: "Public concerné".into(),
            ok: !audience.is_empty(),
            hint: "Équipe, clients, fournisseurs ou intérimaires.".into(),
        },
        SmartTest {
            label: "Un seul résultat".into(),
            ok: obj.s.single,
            hint: "Un objectif, pas une liste de souhaits.".into(),
        },
    ];
    if !vague.is_empty() && !has_digit(result) {
        tests.push(SmartTest {
            label: "Formulation vérifiable".into(),
            ok: false,
            hint: format!("« {} » sans chiffre ni indicateur reste difficile à prouver.", vague[0]),
        });
    } else {
        tests.push(SmartTest {
            label: "Formulation vérifiable".into(),
            ok: true,
            hint: "La formulation peut être observée.".into(),
        });
    }
    let score = tests.iter().take(4).filter(|t| t.ok).count();
    SmartCheck {
        valid: missing.is_empty(),
        missing,
        tests,
        score,
        total: 4,
        notes: Vec::new(),
    }
}

fn check_m(obj: &Objective) -> SmartCheck {
    let base = smart_number(&obj.m.baseline);
    let target = smart_number(&obj.m.target);
    let mut missing = Vec::new();
    if obj.m.indicator.trim().is_empty() {
        missing.push("l'indicateur mesuré".into());
    }
    if obj.m.unit.trim().is_empty() {
        missing.push("l'unité de l'indicateur".into());
    }
    if base.is_none() {
        missing.push("une valeur de départ numérique".into());
    }
    if target.is_none() {
        missing.push("une cible numérique".into());
    }
    if obj.m.source.trim().is_empty() {
        missing.push("la source de la mesure".into());
    }
    if obj.m.frequency.trim().is_empty() {
        missing.push("la fréquence de mesure".into());
    }
    if let (Some(b), Some(t)) = (base, target) {
        if (t - b).abs() < 1e-9 {
            missing.push("une cible différente de la valeur de départ".into());
        }
    }
    let tests = vec![
        SmartTest {
            label: "Indicateur nommé".into(),
            ok: !obj.m.indicator.trim().is_empty(),
            hint: "Un nom, pas « des indicateurs ».".into(),
        },
        SmartTest {
            label: "Unité".into(),
            ok: !obj.m.unit.trim().is_empty(),
            hint: "%, jours, euros, nombre de dossiers…".into(),
        },
        SmartTest {
            label: "Départ chiffré".into(),
            ok: base.is_some(),
            hint: "La situation actuelle, mesurée.".into(),
        },
        SmartTest {
            label: "Cible chiffrée".into(),
            ok: target.is_some(),
            hint: "Le résultat à atteindre.".into(),
        },
        SmartTest {
            label: "Source de la mesure".into(),
            ok: !obj.m.source.trim().is_empty(),
            hint: "Registre, logiciel, audit, enquête…".into(),
        },
        SmartTest {
            label: "Cible différente du départ".into(),
            ok: matches!((base, target), (Some(b), Some(t)) if (t - b).abs() > 1e-9),
            hint: "Sinon, il n'y a rien à démontrer.".into(),
        },
    ];
    let score = tests.iter().filter(|t| t.ok).count();
    SmartCheck {
        valid: missing.is_empty(),
        missing,
        tests,
        score,
        total: 6,
        notes: Vec::new(),
    }
}

fn check_a(obj: &Objective) -> SmartCheck {
    let base = smart_number(&obj.m.baseline);
    let resources = obj.r.resources.trim();
    let obstacles = obj.a.obstacles.trim();
    let milestones: Vec<&Milestone> = obj
        .a
        .milestones
        .iter()
        .filter(|m| !m.label.trim().is_empty() && date::parse_date(&m.date).is_some())
        .collect();
    let confidence = obj.a.confidence;
    let mut tests = vec![
        SmartTest {
            label: "Situation de départ mesurée".into(),
            ok: base.is_some(),
            hint: "Reprise de la valeur de départ du M.".into(),
        },
        SmartTest {
            label: "Moyens identifiés".into(),
            ok: !resources.is_empty(),
            hint: "Les moyens du R sont décrits.".into(),
        },
        SmartTest {
            label: "Obstacles et parades décrits".into(),
            ok: obstacles.chars().count() >= 12,
            hint: "Ce qui peut empêcher d'y arriver, et quoi faire.".into(),
        },
        SmartTest {
            label: "Au moins un jalon daté".into(),
            ok: !milestones.is_empty(),
            hint: "Une étape intermédiaire vérifiable.".into(),
        },
        SmartTest {
            label: "Expérience similaire déjà réussie".into(),
            ok: obj.a.done_before,
            hint: "Bonus de confiance, non obligatoire.".into(),
        },
    ];
    let core_score = tests.iter().take(4).filter(|t| t.ok).count();
    let mut missing = Vec::new();
    if obstacles.chars().count() < 12 {
        missing.push("les obstacles et les parades (12 caractères minimum)".into());
    }
    if milestones.is_empty() {
        missing.push("au moins un jalon daté".into());
    }
    if confidence < 3 {
        missing.push("une confiance d'au moins 3 sur 5".into());
    }
    if base.is_none() {
        missing.push("la mesure de départ (à compléter dans M)".into());
    }
    if resources.is_empty() {
        missing.push("les moyens concrets (à compléter dans R)".into());
    }
    if core_score < 3 {
        missing.push("au moins 3 preuves d'atteignabilité sur 4".into());
    }
    let mut notes = Vec::new();
    if let (Some(b), Some(t)) = (base, smart_number(&obj.m.target)) {
        if b != 0.0 && ((t - b) / b).abs() > 1.0 {
            notes.push("La cible s'écarte de plus de 100 % de la situation de départ : découpez-la en jalons.".into());
        }
    }
    let tests_done = tests.iter().filter(|t| t.ok).count();
    if tests.len() > 4 {
        tests.truncate(4);
    }
    let _ = tests_done;
    SmartCheck {
        valid: missing.is_empty(),
        missing,
        tests,
        score: core_score,
        total: 4,
        notes,
    }
}

fn check_r(obj: &Objective) -> SmartCheck {
    let resources = obj.r.resources.trim();
    let mut missing = Vec::new();
    if resources.chars().count() < 10 {
        missing.push("les moyens concrets (10 caractères minimum)".into());
    }
    if obj.r.budget.trim().is_empty() {
        missing.push("le budget, même s'il vaut 0".into());
    }
    if !obj.r.confirmed {
        missing.push("la confirmation que les moyens sont validés".into());
    }
    let tests = vec![
        SmartTest {
            label: "Moyens décrits".into(),
            ok: resources.chars().count() >= 10,
            hint: "Temps, personnes, outils, formation…".into(),
        },
        SmartTest {
            label: "Budget renseigné".into(),
            ok: !obj.r.budget.trim().is_empty(),
            hint: "0 est une réponse valable.".into(),
        },
        SmartTest {
            label: "Moyens validés".into(),
            ok: obj.r.confirmed,
            hint: "Accord du responsable ou du client.".into(),
        },
    ];
    let score = tests.iter().filter(|t| t.ok).count();
    SmartCheck {
        valid: missing.is_empty(),
        missing,
        tests,
        score,
        total: 3,
        notes: Vec::new(),
    }
}

fn check_t(obj: &Objective) -> SmartCheck {
    let start = date::parse_date(&obj.t.start);
    let deadline = date::parse_date(&obj.t.deadline);
    let today = date::today();
    let mut missing = Vec::new();
    if start.is_none() {
        missing.push("une date de début valide (JJ/MM/AAAA)".into());
    }
    if deadline.is_none() {
        missing.push("une date d'échéance valide (JJ/MM/AAAA)".into());
    }
    if let (Some(s), Some(d)) = (start, deadline) {
        if d < s {
            missing.push("une échéance postérieure à la date de début".into());
        }
    }
    if let Some(d) = deadline {
        if d < today && obj.status != "Atteint" {
            missing.push("une échéance à venir (la date est déjà passée)".into());
        }
    }
    let tests = vec![
        SmartTest {
            label: "Date de début".into(),
            ok: start.is_some(),
            hint: "Quand l'objectif démarre.".into(),
        },
        SmartTest {
            label: "Date d'échéance".into(),
            ok: deadline.is_some(),
            hint: "Quand il doit être atteint.".into(),
        },
        SmartTest {
            label: "Échéance après le début".into(),
            ok: matches!((start, deadline), (Some(s), Some(d)) if d >= s),
            hint: "Une chronologie cohérente.".into(),
        },
        SmartTest {
            label: "Échéance à venir".into(),
            ok: deadline.map(|d| d >= today).unwrap_or(false),
            hint: "Sinon, prolongez ou clôturez l'objectif.".into(),
        },
    ];
    let mut notes = Vec::new();
    if let Some(d) = deadline {
        if obj.a.milestones.iter().any(|m| {
            date::parse_date(&m.date).map(|md| md > d).unwrap_or(false)
        }) {
            notes.push("Un jalon est daté après l'échéance finale.".into());
        }
    }
    let score = tests.iter().filter(|t| t.ok).count();
    SmartCheck {
        valid: missing.is_empty(),
        missing,
        tests,
        score,
        total: 4,
        notes,
    }
}

pub fn objective_is_valid(obj: &Objective) -> bool {
    !obj.title.trim().is_empty() && {
        let c = objective_checks(obj);
        c.s.valid && c.m.valid && c.a.valid && c.r.valid && c.t.valid
    }
}

pub fn objective_letter(c: &SmartChecks, letter: char) -> bool {
    match letter {
        'S' => c.s.valid,
        'M' => c.m.valid,
        'A' => c.a.valid,
        'R' => c.r.valid,
        'T' => c.t.valid,
        _ => false,
    }
}

pub fn objective_progress(obj: &Objective) -> f64 {
    if obj.status == "Atteint" {
        return 1.0;
    }
    let base = smart_number(&obj.m.baseline);
    let target = smart_number(&obj.m.target);
    let current = smart_number(&obj.m.current);
    if let (Some(b), Some(t), Some(c)) = (base, target, current) {
        if (t - b).abs() > 1e-9 {
            return ((c - b) / (t - b)).clamp(0.0, 1.0);
        }
    }
    (obj.manual_progress as f64 / 100.0).clamp(0.0, 1.0)
}

pub fn objective_health(obj: &Objective) -> (String, Tone) {
    let progress = objective_progress(obj);
    if obj.status == "Atteint" || progress >= 1.0 {
        return ("Atteint".into(), Tone::Green);
    }
    if obj.status == "Abandonné" {
        return ("Abandonné".into(), Tone::Neutral);
    }
    let Some(deadline) = date::parse_date(&obj.t.deadline) else {
        return ("Date à définir".into(), Tone::Amber);
    };
    let days = date::days_between(date::today(), deadline);
    if days < 0 {
        return ("En retard".into(), Tone::Red);
    }
    if days <= 30 && progress < 0.8 {
        return ("À risque".into(), Tone::Amber);
    }
    if days <= 60 && progress < 0.5 {
        return ("À risque".into(), Tone::Amber);
    }
    ("Dans les temps".into(), Tone::Blue)
}

#[derive(Clone, Debug, Default)]
pub struct ObjectivesSummary {
    pub total: usize,
    pub active: usize,
    pub achieved: usize,
    pub late: usize,
    pub risk: usize,
    pub drafts: usize,
    pub avg_progress: Option<f64>,
    pub letters: [(char, usize); 5],
}

pub fn compute_objectives(state: &State) -> ObjectivesSummary {
    let mut sum = ObjectivesSummary::default();
    sum.total = state.objectives.len();
    let mut progress = Vec::new();
    let mut letters = [('S', 0), ('M', 0), ('A', 0), ('R', 0), ('T', 0)];
    for obj in &state.objectives {
        if obj.status == "Abandonné" {
            continue;
        }
        sum.active += 1;
        progress.push(objective_progress(obj));
        let h = objective_health(obj);
        if h.0 == "Atteint" {
            sum.achieved += 1;
        } else if h.0 == "En retard" {
            sum.late += 1;
        } else if h.0 == "À risque" {
            sum.risk += 1;
        }
        let c = objective_checks(obj);
        if !objective_is_valid(obj) {
            sum.drafts += 1;
        }
        for (i, letter) in ['S', 'M', 'A', 'R', 'T'].iter().enumerate() {
            if objective_letter(&c, *letter) {
                letters[i].1 += 1;
            }
        }
    }
    if !progress.is_empty() {
        sum.avg_progress = Some(progress.iter().sum::<f64>() / progress.len() as f64);
    }
    sum.letters = letters;
    sum
}

// ------------------------------------------------------------------ quality index

#[derive(Clone, Debug, Default)]
pub struct IndexComponent {
    pub label: String,
    pub value: Option<f64>,
    pub weight: f64,
    pub contribution: f64,
}

#[derive(Clone, Debug, Default)]
pub struct QualityIndex {
    pub index: f64,
    pub components: Vec<IndexComponent>,
    pub available_weight: f64,
}

pub fn quality_index(state: &State, questions: &[Question], statuses: &[String]) -> QualityIndex {
    let m = compute_metrics(state, questions, statuses);
    let o = compute_objectives(state);
    let actions_done = state
        .actions
        .iter()
        .filter(|a| a.progress == "Réalisée")
        .count() as f64;
    let action_rate = if m.actions_proposed > 0 {
        Some(actions_done / m.actions_proposed as f64)
    } else {
        None
    };
    let mut components = vec![
        IndexComponent {
            label: "Avancement du diagnostic".into(),
            value: m.progress,
            weight: 0.35,
            contribution: 0.0,
        },
        IndexComponent {
            label: "Conformité des points évalués".into(),
            value: m.conformity,
            weight: 0.20,
            contribution: 0.0,
        },
        IndexComponent {
            label: "Avancement des objectifs SMART".into(),
            value: o.avg_progress,
            weight: 0.25,
            contribution: 0.0,
        },
        IndexComponent {
            label: "Actions réalisées".into(),
            value: action_rate,
            weight: 0.20,
            contribution: 0.0,
        },
    ];
    let total: f64 = components
        .iter()
        .filter(|c| c.value.is_some())
        .map(|c| c.weight)
        .sum();
    let mut index = 0.0;
    for c in &mut components {
        if let Some(v) = c.value {
            c.contribution = v * c.weight;
            index += c.contribution;
        }
    }
    if total > 0.0 {
        index /= total;
    }
    QualityIndex {
        index,
        components,
        available_weight: total,
    }
}

// ------------------------------------------------------------------ DUERP

#[derive(Clone, Debug, Default)]
pub struct DuerpRow {
    pub risk_index: usize,
    pub score: Option<i64>,
    pub residual: Option<i64>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CheckStatus {
    Done,
    Todo,
    Na,
    Watch,
}

#[derive(Clone, Debug)]
pub struct ComplianceItem {
    pub key: String,
    pub label: String,
    pub detail: String,
    pub source: String,
    pub status: CheckStatus,
}

#[derive(Clone, Debug, Default)]
pub struct DuerpSummary {
    pub effectif: i64,
    pub counts: [(String, i64); 4],
    pub high_count: i64,
    pub unscored: i64,
    pub all_scored: bool,
    pub done_actions: i64,
    pub open_actions: i64,
    pub late_count: i64,
    pub budget_total: f64,
    pub rows: Vec<DuerpRow>,
    pub units_covered: i64,
    pub compliance: f64,
    pub compliance_done: i64,
    pub compliance_count: i64,
    pub watch_count: i64,
    pub pap_required: bool,
    pub cse_required: bool,
    pub items: Vec<ComplianceItem>,
}

fn duerp_band(score: Option<i64>, bands: &[Band]) -> (String, Tone) {
    let Some(s) = score else {
        return ("Non coté".into(), Tone::Neutral);
    };
    for b in bands {
        if s >= b.min && s <= b.max {
            let tone = match b.label.as_str() {
                "Faible" => Tone::Green,
                "Modéré" => Tone::Amber,
                "Élevé" => Tone::Peach,
                _ => Tone::Red,
            };
            return (b.label.clone(), tone);
        }
    }
    ("Critique".into(), Tone::Red)
}

pub fn duerp_score(f: i64, g: i64) -> Option<i64> {
    if (1..=5).contains(&f) && (1..=5).contains(&g) {
        Some(f * g)
    } else {
        None
    }
}

pub fn duerp_risk_score(r: &DuerpRisk) -> Option<i64> {
    duerp_score(r.frequency, r.gravity)
}

pub fn duerp_residual(r: &DuerpRisk) -> Option<i64> {
    duerp_score(r.residual_frequency, r.residual_gravity)
}

pub fn duerp_level(score: Option<i64>, legal: &Legal) -> (String, Tone) {
    duerp_band(score, &legal.bands)
}

fn parse_budget(text: &str) -> f64 {
    let cleaned: String = text
        .chars()
        .filter(|c| c.is_ascii_digit() || *c == '.' || *c == ',')
        .collect();
    cleaned.replace(',', ".").parse().unwrap_or(0.0)
}

pub fn compute_duerp(state: &State, legal: &Legal) -> DuerpSummary {
    let d = &state.duerp;
    let mut s = DuerpSummary {
        effectif: state.meta.effectif,
        ..Default::default()
    };
    let mut counts = [("Faible".to_string(), 0i64), ("Modéré".into(), 0), ("Élevé".into(), 0), ("Critique".into(), 0)];
    for (i, r) in d.risks.iter().enumerate() {
        let score = duerp_risk_score(r);
        let (label, _) = duerp_level(score, legal);
        if score.is_none() {
            s.unscored += 1;
        } else {
            if let Some(slot) = counts.iter_mut().find(|(l, _)| *l == label) {
                slot.1 += 1;
            }
            if score.unwrap_or(0) >= 10 {
                s.high_count += 1;
            }
        }
        s.rows.push(DuerpRow {
            risk_index: i,
            score,
            residual: duerp_residual(r),
        });
    }
    s.rows.sort_by_key(|row| (-(row.score.unwrap_or(0)), d.risks[row.risk_index].id));
    s.counts = counts;
    s.all_scored = !d.risks.is_empty() && s.unscored == 0;

    let today = date::today();
    for a in &d.actions {
        match a.status.as_str() {
            "Réalisée" => s.done_actions += 1,
            "Abandonnée" => {}
            _ => s.open_actions += 1,
        }
        if let Some(due) = date::parse_date(&a.deadline) {
            if due < today && a.status != "Réalisée" && a.status != "Abandonnée" {
                s.late_count += 1;
            }
        }
        s.budget_total += parse_budget(&a.budget);
    }
    let mut covered = 0;
    for u in &d.units {
        let unit_risks: Vec<&DuerpRisk> = d.risks.iter().filter(|r| r.unit_id == u.id).collect();
        if !unit_risks.is_empty() {
            covered += 1;
        }
    }
    s.units_covered = covered;
    let all_sex = !d.risks.is_empty() && d.risks.iter().all(|r| !r.sex_impact.trim().is_empty());
    let every_risk_has_action = !d.risks.is_empty()
        && d.risks.iter().all(|r| {
            !r.prevention.trim().is_empty() || d.actions.iter().any(|a| a.risk_id == r.id)
        });
    let every_unit_has_risk = !d.units.is_empty() && covered == d.units.len() as i64;

    let mut items = Vec::new();
    items.push(ComplianceItem {
        key: "duerp".into(),
        label: "DUERP établi, daté et identifié".into(),
        detail: format!(
            "Dernière mise à jour : {}.",
            if d.last_update.is_empty() {
                "non renseignée".to_string()
            } else {
                d.last_update.clone()
            }
        ),
        source: "L4121-3 ; R4121-1".into(),
        status: if !d.risks.is_empty() && !d.last_update.is_empty() {
            CheckStatus::Done
        } else {
            CheckStatus::Todo
        },
    });
    items.push(ComplianceItem {
        key: "units".into(),
        label: "Inventaire par unité de travail".into(),
        detail: format!("{}/{} unité(s) couverte(s) par au moins un risque.", covered, d.units.len()),
        source: "R4121-1".into(),
        status: if every_unit_has_risk { CheckStatus::Done } else { CheckStatus::Todo },
    });
    items.push(ComplianceItem {
        key: "scoring".into(),
        label: "Tous les risques sont cotés".into(),
        detail: format!("{}/{} risque(s) coté(s) fréquence × gravité.", d.risks.len() as i64 - s.unscored, d.risks.len()),
        source: "L4121-3 ; R4121-1".into(),
        status: if s.all_scored { CheckStatus::Done } else { CheckStatus::Todo },
    });
    items.push(ComplianceItem {
        key: "actions".into(),
        label: "Actions de prévention et de protection définies".into(),
        detail: format!("{} action(s) au registre ; {} encore ouverte(s).", d.actions.len(), s.open_actions),
        source: "L4121-3-1 III".into(),
        status: if every_risk_has_action { CheckStatus::Done } else { CheckStatus::Todo },
    });
    // Update item, exact R4121-2 rule.
    let annual = state.meta.effectif >= legal.annual_update;
    let update = match date::parse_date(&d.last_update) {
        None => ComplianceItem {
            key: "update".into(),
            label: "Mise à jour du DUERP".into(),
            detail: "Aucune date de mise à jour enregistrée.".into(),
            source: "R4121-2".into(),
            status: CheckStatus::Todo,
        },
        Some(last) => {
            let age = date::days_between(last, today).max(0);
            if annual {
                let due = last.add_days(365);
                if age <= 365 {
                    ComplianceItem {
                        key: "update".into(),
                        label: "Mise à jour du DUERP".into(),
                        detail: format!(
                            "Dernière mise à jour le {} ; prochaine échéance le {}.",
                            d.last_update,
                            date::format_fr(due)
                        ),
                        source: "R4121-2".into(),
                        status: CheckStatus::Done,
                    }
                } else {
                    ComplianceItem {
                        key: "update".into(),
                        label: "Mise à jour du DUERP".into(),
                        detail: format!("Dernière mise à jour le {} : mise à jour annuelle en retard.", d.last_update),
                        source: "R4121-2".into(),
                        status: CheckStatus::Todo,
                    }
                }
            } else {
                ComplianceItem {
                    key: "update".into(),
                    label: "Mise à jour du DUERP".into(),
                    detail: format!(
                        "Dernière mise à jour le {} ; pas d'échéance annuelle obligatoire sous 11 salariés, mise à jour lors de tout changement.",
                        d.last_update
                    ),
                    source: "R4121-2".into(),
                    status: CheckStatus::Done,
                }
            }
        }
    };
    items.push(update);

    let participation = &d.participation;
    items.push(ComplianceItem {
        key: "participation".into(),
        label: "Travailleurs associés à l'élaboration".into(),
        detail: if participation.workers_done {
            format!("Fait le {} : {}", participation.workers_date, participation.workers_method)
        } else {
            "Date, méthode et personnes à consigner.".into()
        },
        source: "L4121-3 ; L4121-3-1 I".into(),
        status: if participation.workers_done { CheckStatus::Done } else { CheckStatus::Todo },
    });
    let cse_required = state.meta.effectif >= legal.cse || d.cse.exists;
    items.push(ComplianceItem {
        key: "cse".into(),
        label: "Consultation du CSE".into(),
        detail: if d.cse.consulted && !d.cse.date.is_empty() {
            format!("Consulté le {}.", d.cse.date)
        } else if cse_required {
            "CSE existant : consultation à tracer.".into()
        } else {
            "Pas de CSE obligatoire sous 11 salariés.".into()
        },
        source: "L4121-3 ; R4121-3".into(),
        status: if d.cse.consulted && !d.cse.date.is_empty() {
            CheckStatus::Done
        } else if cse_required {
            CheckStatus::Todo
        } else {
            CheckStatus::Na
        },
    });
    items.push(ComplianceItem {
        key: "spst".into(),
        label: "DUERP transmis au service de prévention et de santé au travail".into(),
        detail: if d.spst.transmitted && !d.spst.date.is_empty() {
            format!(
                "Transmis le {} à {}.",
                d.spst.date,
                if d.spst.name.is_empty() { "un service non nommé" } else { &d.spst.name }
            )
        } else {
            "Nom du service, date et preuve de transmission à compléter.".into()
        },
        source: "L4121-3-1 VI".into(),
        status: if d.spst.transmitted && !d.spst.date.is_empty() { CheckStatus::Done } else { CheckStatus::Todo },
    });
    items.push(ComplianceItem {
        key: "retention".into(),
        label: format!("Versions conservées ({} ans)", legal.retention_years),
        detail: if let Some(last) = d.versions.last() {
            format!("{} version(s) enregistrée(s). La plus récente : {} ({}).", d.versions.len(), last.label, last.date)
        } else {
            "Aucune version enregistrée.".into()
        },
        source: "L4121-3-1 V ; R4121-4".into(),
        status: if d.versions.is_empty() { CheckStatus::Todo } else { CheckStatus::Done },
    });
    items.push(ComplianceItem {
        key: "access".into(),
        label: "DUERP accessible et avis affiché".into(),
        detail: if d.access.poster {
            format!(
                "Avis affiché : {}.",
                if d.access.location.is_empty() { "lieu non précisé" } else { &d.access.location }
            )
        } else {
            "Afficher l'avis d'accès et préciser le lieu de consultation.".into()
        },
        source: "R4121-4".into(),
        status: if d.access.poster { CheckStatus::Done } else { CheckStatus::Todo },
    });
    let pap_required = state.meta.effectif >= legal.pap;
    let high_risks: Vec<&DuerpRisk> = d
        .risks
        .iter()
        .filter(|r| duerp_risk_score(r).unwrap_or(0) >= 10)
        .collect();
    let high_covered = high_risks.iter().all(|r| {
        !r.prevention.trim().is_empty() || d.actions.iter().any(|a| a.risk_id == r.id)
    });
    let programme_complete = !d.actions.is_empty()
        && high_covered
        && d.actions.iter().all(|a| {
            !a.measure.trim().is_empty()
                && !a.owner.trim().is_empty()
                && !a.deadline.trim().is_empty()
                && !a.budget.trim().is_empty()
                && !a.indicator.trim().is_empty()
                && !a.conditions.trim().is_empty()
                && !a.resources.trim().is_empty()
        });
    items.push(ComplianceItem {
        key: "pap".into(),
        label: "Programme annuel de prévention détaillé".into(),
        detail: if pap_required {
            "Obligatoire à partir de 50 salariés : mesures, conditions d'exécution, indicateurs, coût, ressources et calendrier.".into()
        } else {
            "Non obligatoire sous 50 salariés : les actions de prévention sont consignées dans le DUERP.".into()
        },
        source: "L4121-3-1 III 1° et 2°".into(),
        status: if pap_required {
            if programme_complete { CheckStatus::Done } else { CheckStatus::Todo }
        } else {
            CheckStatus::Na
        },
    });
    items.push(ComplianceItem {
        key: "sex".into(),
        label: "Impact différencié selon le sexe pris en compte".into(),
        detail: if d.sex_method.trim().is_empty() {
            "Décrire la méthode et vérifier chaque situation de travail.".into()
        } else {
            d.sex_method.clone()
        },
        source: "L4121-3".into(),
        status: if all_sex && !d.sex_method.trim().is_empty() { CheckStatus::Done } else { CheckStatus::Todo },
    });
    let c2p_relevant = d.c2p.exposed > 0 || d.risks.iter().any(|r| r.c2p);
    items.push(ComplianceItem {
        key: "c2p".into(),
        label: "Annexe expositions professionnelles (C2P)".into(),
        detail: if c2p_relevant {
            format!("{} salarié(s) exposé(s). {}", d.c2p.exposed, d.c2p.proportion)
        } else {
            "Aucune exposition aux facteurs de risques professionnels déclarée.".into()
        },
        source: "R4121-1-1".into(),
        status: if c2p_relevant && !d.c2p.proportion.trim().is_empty() {
            CheckStatus::Done
        } else if c2p_relevant {
            CheckStatus::Todo
        } else {
            CheckStatus::Na
        },
    });
    items.push(ComplianceItem {
        key: "deposit".into(),
        label: "Dépôt dématérialisé sur le portail numérique".into(),
        detail: if d.deposit.status == "Déposé" {
            format!("Déposé le {} ({}).", d.deposit.date, d.deposit.reference)
        } else {
            "Prévu par la loi ; en attente du portail. Conserver une copie interne (R4121-4).".into()
        },
        source: "L4121-3-1 V B".into(),
        status: if d.deposit.status == "Déposé" { CheckStatus::Done } else { CheckStatus::Watch },
    });
    let counted: Vec<&ComplianceItem> = items
        .iter()
        .filter(|i| matches!(i.status, CheckStatus::Done | CheckStatus::Todo))
        .collect();
    s.compliance_done = items.iter().filter(|i| i.status == CheckStatus::Done).count() as i64;
    s.compliance_count = counted.len() as i64;
    s.compliance = if counted.is_empty() {
        0.0
    } else {
        s.compliance_done as f64 / counted.len() as f64
    };
    s.watch_count = items.iter().filter(|i| i.status == CheckStatus::Watch).count() as i64;
    s.pap_required = pap_required;
    s.cse_required = cse_required;
    s.items = items;
    s
}

// ------------------------------------------------------------------ dossiers

pub fn touch_dossier(d: &mut Dossier) {
    if !d.state.meta.entreprise.trim().is_empty() {
        d.name = d.state.meta.entreprise.clone();
        d.entity_name = d.state.meta.entreprise.clone();
    }
    d.site = d.state.meta.site.clone();
    d.sector = d.state.meta.activite.clone();
    d.owner = d.state.meta.etudiant.clone();
    d.effectif = d.state.meta.effectif;
    d.updated = date::today_fr();
}

pub fn active_index(ws: &Workspace) -> usize {
    ws.dossiers
        .iter()
        .position(|d| d.id == ws.active)
        .unwrap_or(0)
}

pub fn active_dossier(ws: &Workspace) -> &Dossier {
    let i = active_index(ws);
    &ws.dossiers[i]
}

pub fn active_state(ws: &Workspace) -> &State {
    &active_dossier(ws).state
}

pub fn active_state_mut(ws: &mut Workspace) -> &mut State {
    let i = active_index(ws);
    &mut ws.dossiers[i].state
}

#[derive(Clone, Debug, Default)]
pub struct EntityGroup {
    pub entity_id: String,
    pub name: String,
    pub kind: String,
    pub diags: Vec<usize>,
}

pub fn entity_groups(ws: &Workspace) -> Vec<EntityGroup> {
    let mut groups: Vec<EntityGroup> = Vec::new();
    for (i, d) in ws.dossiers.iter().enumerate() {
        let eid = if d.entity_id.is_empty() { d.id.clone() } else { d.entity_id.clone() };
        if let Some(g) = groups.iter_mut().find(|g| g.entity_id == eid) {
            g.diags.push(i);
        } else {
            groups.push(EntityGroup {
                entity_id: eid,
                name: if d.entity_name.is_empty() { d.name.clone() } else { d.entity_name.clone() },
                kind: d.kind.clone(),
                diags: vec![i],
            });
        }
    }
    groups
}

pub fn previous_diagnostic<'a>(ws: &'a Workspace, d: &'a Dossier) -> Option<&'a Dossier> {
    let mut siblings: Vec<&Dossier> = ws
        .dossiers
        .iter()
        .filter(|x| x.entity_id == d.entity_id && x.id != d.id && x.diagnostic_date <= d.diagnostic_date)
        .collect();
    siblings.sort_by(|a, b| b.diagnostic_date.cmp(&a.diagnostic_date));
    siblings.first().copied()
}

#[derive(Clone, Debug, Default)]
pub struct DiagnosticDelta {
    pub previous_label: String,
    pub progress: Option<f64>,
    pub evaluated: i64,
    pub risks: i64,
    pub actions: i64,
    pub objectives: i64,
}

pub fn diagnostic_delta(
    ws: &Workspace,
    d: &Dossier,
    questions: &[Question],
    statuses: &[String],
) -> Option<DiagnosticDelta> {
    let prev = previous_diagnostic(ws, d)?;
    let a = compute_metrics(&d.state, questions, statuses);
    let b = compute_metrics(&prev.state, questions, statuses);
    Some(DiagnosticDelta {
        previous_label: prev.diagnostic_label.clone(),
        progress: match (a.progress, b.progress) {
            (Some(x), Some(y)) => Some(x - y),
            _ => None,
        },
        evaluated: a.evaluated - b.evaluated,
        risks: a.risks_total - b.risks_total,
        actions: a.actions_proposed - b.actions_proposed,
        objectives: d.state.objectives.len() as i64 - prev.state.objectives.len() as i64,
    })
}

pub fn add_diagnostic(
    ws: &mut Workspace,
    source_index: usize,
    label: String,
    date_iso: String,
    copy_risks: bool,
    copy_actions: bool,
    questions: &[Question],
    action_slots: usize,
) {
    let src = ws.dossiers[source_index].clone();
    let mut new_state = empty_state(questions, action_slots);
    new_state.meta = src.state.meta.clone();
    new_state.meta.date = date::parse_iso(&date_iso)
        .map(date::format_fr)
        .unwrap_or_else(date::today_fr);
    new_state.meta.scopes = src.state.meta.scopes;
    new_state.meta.include_examples = src.state.meta.include_examples;
    new_state.duerp = default_duerp();
    new_state.duerp.units = src.state.duerp.units.clone();
    new_state.duerp.method = src.state.duerp.method.clone();
    new_state.duerp.participation = src.state.duerp.participation.clone();
    new_state.duerp.cse = src.state.duerp.cse.clone();
    new_state.duerp.spst = src.state.duerp.spst.clone();
    new_state.duerp.access = src.state.duerp.access.clone();
    new_state.duerp.principles = src.state.duerp.principles.clone();
    for p in new_state.duerp.principles.iter_mut() {
        if p.status == "Non examiné" {
            p.status = "Non examiné".into();
        }
    }
    if copy_risks {
        new_state.risks = src.state.risks.clone();
        new_state.next_risk_id = src.state.next_risk_id;
    }
    if copy_actions {
        new_state.actions = src.state.actions.clone();
    }
    // Carry active objectives so annual tracking is not interrupted.
    new_state.objectives = src
        .state
        .objectives
        .iter()
        .filter(|o| o.status != "Abandonné" && o.status != "Atteint")
        .cloned()
        .collect();
    let mut number = src.diagnostic_number + 1;
    let mut final_label = label;
    loop {
        let clash = ws.dossiers.iter().any(|x| {
            x.entity_id == src.entity_id && x.diagnostic_label == final_label
        });
        if !clash {
            break;
        }
        number += 1;
        final_label = format!("{} · {}", src.diagnostic_label, number - src.diagnostic_number);
    }
    let id = format!("dos-{}", js_random_id());
    let today = date::today_fr();
    let mut d = Dossier {
        id,
        name: src.name.clone(),
        kind: src.kind.clone(),
        client: src.client.clone(),
        entity: src.entity.clone(),
        code: String::new(),
        sector: src.sector.clone(),
        effectif: src.effectif,
        site: src.site.clone(),
        owner: src.owner.clone(),
        created: today.clone(),
        updated: today,
        archived: false,
        sample: false,
        entity_id: src.entity_id.clone(),
        entity_name: src.entity_name.clone(),
        diagnostic_label: final_label,
        diagnostic_date: date_iso,
        previous_id: Some(src.id.clone()),
        diagnostic_number: number,
        state: new_state,
    };
    touch_dossier(&mut d);
    ws.dossiers.push(d);
    ws.active = ws.dossiers.last().unwrap().id.clone();
}

// ------------------------------------------------------------------ documents

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DocKind {
    Rapport,
    Note,
}

#[derive(Clone, Debug)]
pub struct DocCriterion {
    pub label: String,
    pub ok: bool,
}

pub fn doc_criteria(kind: DocKind, doc: &Doc, state: &State, questions: &[Question]) -> Vec<DocCriterion> {
    let has = |s: &str| !s.trim().is_empty();
    let mut out = Vec::new();
    match kind {
        DocKind::Rapport => {
            out.push(DocCriterion { label: "Identification (émetteur, destinataire, date)".into(), ok: has(&doc.emitter) && has(&doc.recipient) && has(&doc.date) });
            out.push(DocCriterion { label: "Objet et lieu précisés".into(), ok: has(&doc.object) && has(&doc.place) });
            out.push(DocCriterion { label: "Période et entourage".into(), ok: has(&doc.period) && has(&doc.entourage) });
            out.push(DocCriterion { label: "Introduction et environnement".into(), ok: doc.intro.chars().count() >= 40 });
            out.push(DocCriterion { label: "Points positifs observés".into(), ok: doc.positives.chars().count() >= 30 });
            out.push(DocCriterion { label: "Points d'étonnement (F.A.I.T.)".into(), ok: has(&doc.fait) && has(&doc.analyse) && has(&doc.impact) && has(&doc.tendance) });
            out.push(DocCriterion { label: "Conclusion et ouverture".into(), ok: doc.conclusion.chars().count() >= 30 });
            out.push(DocCriterion { label: "Risque ou qualité nommé".into(), ok: has(&doc.risk_kind) });
            out.push(DocCriterion { label: "Longueur 1 à 2 pages".into(), ok: doc_word_count(doc, DocKind::Rapport) >= 180 });
            out.push(DocCriterion { label: "Relecture (orthographe, ton)".into(), ok: has(&doc.advice) });
            let _ = (state, questions);
        }
        DocKind::Note => {
            out.push(DocCriterion { label: "En-tête (destinataire, émetteur, date, objet)".into(), ok: has(&doc.recipient) && has(&doc.emitter) && has(&doc.date) && has(&doc.object) });
            out.push(DocCriterion { label: "Constat et priorité chiffrés".into(), ok: has(&doc.constat) && has(&doc.priority) });
            out.push(DocCriterion { label: "Cinq enjeux qualifiés".into(), ok: doc.stakes.iter().filter(|(_, v)| has(v)).count() >= 3 });
            out.push(DocCriterion { label: "Au moins deux causes".into(), ok: doc.causes.iter().filter(|c| has(c)).count() >= 2 });
            out.push(DocCriterion { label: "Conséquences de l'inaction".into(), ok: doc.inaction.chars().count() >= 30 });
            out.push(DocCriterion { label: "Tableau des préconisations".into(), ok: doc.preconisations.iter().filter(|p| has(&p.action)).count() >= 2 });
            out.push(DocCriterion { label: "Recommandation argumentée".into(), ok: doc.advice.chars().count() >= 30 });
            out.push(DocCriterion { label: "Arbitrage (GO, à modifier, pas de suite)".into(), ok: has(&doc.arbitrage) });
            out.push(DocCriterion { label: "Longueur d'une page (estimation)".into(), ok: doc_word_count(doc, DocKind::Note) <= 550 });
        }
    }
    let _ = state;
    out
}

pub fn doc_word_count(doc: &Doc, kind: DocKind) -> usize {
    let parts: Vec<&str> = match kind {
        DocKind::Rapport => vec![
            &doc.intro, &doc.positives, &doc.surprises, &doc.fait, &doc.analyse, &doc.impact,
            &doc.tendance, &doc.conclusion,
        ],
        DocKind::Note => vec![
            &doc.constat, &doc.priority, &doc.inaction, &doc.advice,
        ],
    };
    let mut n = 0;
    for p in parts {
        n += p.split_whitespace().count();
    }
    for (_, v) in &doc.stakes {
        n += v.split_whitespace().count();
    }
    for c in &doc.causes {
        n += c.split_whitespace().count();
    }
    for p in &doc.preconisations {
        n += format!("{} {} {} {} {}", p.action, p.cause, p.benefit, p.constraint, p.cost)
            .split_whitespace()
            .count();
    }
    n
}

pub fn doc_completeness(kind: DocKind, doc: &Doc, state: &State, questions: &[Question]) -> (usize, usize) {
    let c = doc_criteria(kind, doc, state, questions);
    let done = c.iter().filter(|x| x.ok).count();
    (done, c.len())
}

pub fn export_doc_html(
    kind: DocKind,
    doc: &Doc,
    state: &State,
    questions: &[Question],
    statuses: &[String],
) -> String {
    let m = compute_metrics(state, questions, statuses);
    let esc = html_escape;
    let title = match kind {
        DocKind::Rapport => "Rapport d'étonnement",
        DocKind::Note => "Note d'opportunité",
    };
    let mut h = String::new();
    h.push_str("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\">");
    h.push_str(&format!("<title>{}</title>", esc(title)));
    h.push_str("<style>@page{size:A4;margin:18mm}body{font:11pt/1.55 'Segoe UI',sans-serif;color:#2b2a3d;margin:0}h1{font-size:22pt;margin:0 0 4mm}h2{font-size:13pt;margin:7mm 0 2mm;color:#5b4fd6}h3{font-size:11pt;margin:4mm 0 1mm}.meta{color:#6b6880;font-size:9.5pt;margin-bottom:7mm}.box{background:#f6f4ff;border:1px solid #e5e0ff;border-radius:6px;padding:4mm;margin:3mm 0}table{border-collapse:collapse;width:100%;font-size:9.5pt}th,td{border:1px solid #e2ddf5;padding:2mm;text-align:left;vertical-align:top}th{background:#f1edff}ul{margin:2mm 0 2mm 5mm}.pill{display:inline-block;background:#ede9fe;color:#5b4fd6;border-radius:20px;padding:1mm 3mm;font-size:8.5pt}footer{margin-top:8mm;color:#8b88a0;font-size:8pt;border-top:1px solid #e5e0ff;padding-top:2mm}</style></head><body>");
    h.push_str(&format!("<h1>{}</h1>", esc(title)));
    h.push_str(&format!(
        "<div class=\"meta\">{} · {} → {} · {} · {}</div>",
        esc(&doc.date),
        esc(&doc.emitter),
        esc(&doc.recipient),
        esc(&doc.object),
        esc(&doc.place)
    ));
    match kind {
        DocKind::Rapport => {
            h.push_str("<h2>Introduction et environnement</h2>");
            h.push_str(&format!("<p>{}</p>", esc(&doc.intro)));
            if !doc.period.trim().is_empty() || !doc.entourage.trim().is_empty() {
                h.push_str(&format!("<p><em>Période : {}. Entourage : {}.</em></p>", esc(&doc.period), esc(&doc.entourage)));
            }
            h.push_str("<h2>Points positifs</h2>");
            h.push_str(&format!("<p>{}</p>", esc(&doc.positives)));
            h.push_str("<h2>Points d'étonnement</h2>");
            h.push_str(&format!("<p>{}</p>", esc(&doc.surprises)));
            h.push_str("<div class=\"box\"><span class=\"pill\">Méthode F.A.I.T. · ");
            h.push_str(&esc(&doc.risk_kind));
            h.push_str("</span>");
            h.push_str(&format!("<h3>F — Fait observé</h3><p>{}</p>", esc(&doc.fait)));
            h.push_str(&format!("<h3>A — Analyse</h3><p>{}</p>", esc(&doc.analyse)));
            h.push_str(&format!("<h3>I — Impact</h3><p>{}</p>", esc(&doc.impact)));
            h.push_str(&format!("<h3>T — Tendance</h3><p>{}</p></div>", esc(&doc.tendance)));
            h.push_str("<h2>Conclusion et ouverture</h2>");
            h.push_str(&format!("<p>{}</p>", esc(&doc.conclusion)));
        }
        DocKind::Note => {
            h.push_str("<h2>Constat et priorité</h2>");
            h.push_str(&format!("<p>{}</p>", esc(&doc.constat)));
            h.push_str(&format!("<p><strong>Priorité :</strong> {}</p>", esc(&doc.priority)));
            h.push_str(&format!(
                "<div class=\"box\">Diagnostic : {} % d'avancement, {} point(s) satisfait(s), {} non-conformité(s).</div>",
                pct(m.progress),
                pct(m.conformity),
                nc_total(&m)
            ));
            h.push_str("<h2>Enjeux</h2><ul>");
            for (label, value) in &doc.stakes {
                if !value.trim().is_empty() {
                    h.push_str(&format!("<li><strong>{}</strong> — {}</li>", esc(label), esc(value)));
                }
            }
            h.push_str("</ul>");
            h.push_str("<h2>Causes</h2><ul>");
            for c in &doc.causes {
                if !c.trim().is_empty() {
                    h.push_str(&format!("<li>{}</li>", esc(c)));
                }
            }
            h.push_str("</ul>");
            h.push_str(&format!("<h2>Conséquences de l'inaction</h2><p>{}</p>", esc(&doc.inaction)));
            h.push_str("<h2>Préconisations</h2><table><thead><tr><th>Action</th><th>Cause(s)</th><th>Bénéfices</th><th>Contraintes</th><th>Coût / délai</th></tr></thead><tbody>");
            for p in &doc.preconisations {
                h.push_str(&format!(
                    "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
                    esc(&p.action), esc(&p.cause), esc(&p.benefit), esc(&p.constraint), esc(&p.cost)
                ));
            }
            h.push_str("</tbody></table>");
            h.push_str(&format!("<h2>Recommandation</h2><p>{}</p>", esc(&doc.advice)));
            h.push_str(&format!("<h2>Arbitrage proposé</h2><p>{}</p>", esc(&doc.arbitrage)));
        }
    }
    h.push_str(&format!(
        "<footer>{} · {} · généré par Risk Plus le {}. Document de travail, non certifiant.</footer></body></html>",
        esc(&state.meta.entreprise),
        esc(&state.meta.site),
        esc(&date::today_fr())
    ));
    h
}

pub fn html_escape(s: &str) -> String {
    s.replace('&', "&amp;")
        .replace('<', "&lt;")
        .replace('>', "&gt;")
        .replace('"', "&quot;")
}

pub fn pct(v: Option<f64>) -> String {
    match v {
        None => "—".into(),
        Some(x) => format!("{:.0} %", x * 100.0),
    }
}

pub fn pct0(v: f64) -> String {
    format!("{:.0} %", v * 100.0)
}

pub fn doc_slug(text: &str) -> String {
    let mut out = String::new();
    let mut last_dash = false;
    for c in text.chars() {
        if c.is_alphanumeric() {
            for lc in c.to_lowercase() {
                out.push(lc);
            }
            last_dash = false;
        } else if !last_dash {
            out.push('-');
            last_dash = true;
        }
    }
    out.trim_matches('-').chars().take(60).collect()
}

// ------------------------------------------------------------------ export workspace helpers

pub fn quality_actions_done(state: &State) -> i64 {
    state.actions.iter().filter(|a| a.progress == "Réalisée").count() as i64
}

pub fn duerp_unit_name(state: &State, unit_id: i64) -> String {
    state
        .duerp
        .units
        .iter()
        .find(|u| u.id == unit_id)
        .map(|u| u.name.clone())
        .unwrap_or_else(|| "Unité non renseignée".into())
}

pub fn duerp_ensure_actions(state: &mut State) -> usize {
    let mut created = 0;
    let risks = state.duerp.risks.clone();
    for risk in &risks {
        if risk.prevention.trim().is_empty() {
            continue;
        }
        if state.duerp.actions.iter().any(|a| a.risk_id == risk.id) {
            continue;
        }
        let id = state.duerp.next_action_id.max(1);
        state.duerp.next_action_id = id + 1;
        state.duerp.actions.push(DuerpAction {
            id,
            risk_id: risk.id,
            measure: risk.prevention.trim().to_string(),
            kind: "Prévention".into(),
            owner: risk.owner.clone(),
            deadline: risk.deadline.clone(),
            status: "À faire".into(),
            ..Default::default()
        });
        created += 1;
    }
    created
}

pub fn duerp_html(state: &State, legal: &Legal, s: &DuerpSummary) -> String {
    let e = html_escape;
    let mut h = String::new();
    h.push_str("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\"><title>DUERP</title><style>@page{size:A4;margin:16mm}body{font:10.5pt/1.5 'Segoe UI',sans-serif;color:#2b2a3d}h1{font-size:21pt;margin:0 0 2mm}h2{font-size:13pt;margin:6mm 0 2mm;color:#1e7c68}.meta{color:#6b6880;font-size:9.5pt;margin-bottom:5mm}table{border-collapse:collapse;width:100%;font-size:8.6pt;margin:2mm 0}th,td{border:1px solid #cfd8e3;padding:1.6mm;text-align:left;vertical-align:top}th{background:#e8f7f2}.pill{display:inline-block;background:#e8f7f2;color:#1e7c68;border-radius:12px;padding:1mm 2.5mm;font-size:8pt}footer{margin-top:6mm;color:#8b88a0;font-size:8pt}</style></head><body>");
    h.push_str(&format!("<h1>Document unique d'évaluation des risques professionnels</h1>"));
    h.push_str(&format!(
        "<div class=\"meta\">{} · {} · effectif {} · dernière mise à jour {} · méthode : {}</div>",
        e(&state.meta.entreprise),
        e(&state.meta.site),
        s.effectif,
        e(&state.duerp.last_update),
        e(&state.duerp.method)
    ));
    h.push_str(&format!(
        "<div class=\"pill\">{} risque(s) · {} unité(s) · criticité élevée : {} · actions : {} · conformité suivie : {} %</div>",
        s.rows.len(), state.duerp.units.len(), s.high_count, state.duerp.actions.len(), (s.compliance * 100.0).round()
    ));
    h.push_str("<h2>Inventaire par unité de travail</h2>");
    for unit in &state.duerp.units {
        h.push_str(&format!("<h3>{} (effectif {})</h3>", e(&unit.name), unit.effectif));
        h.push_str(&format!("<p>{}</p>", e(&unit.activities)));
        h.push_str("<table><thead><tr><th>Réf.</th><th>Risque</th><th>Famille</th><th>F</th><th>G</th><th>Criticité</th><th>Prévention</th></tr></thead><tbody>");
        for r in state.duerp.risks.iter().filter(|r| r.unit_id == unit.id) {
            let score = duerp_risk_score(r);
            h.push_str(&format!(
                "<tr><td>DR{:02}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{} ({})</td><td>{}</td></tr>",
                r.id,
                e(&r.title),
                e(&r.family),
                r.frequency,
                r.gravity,
                score.unwrap_or(0),
                e(&duerp_level(score, legal).0),
                e(&r.prevention)
            ));
        }
        h.push_str("</tbody></table>");
    }
    h.push_str("<h2>Plan de prévention</h2><table><thead><tr><th>Mesure</th><th>Type</th><th>Responsable</th><th>Échéance</th><th>Budget</th><th>Indicateur</th><th>Statut</th></tr></thead><tbody>");
    for a in &state.duerp.actions {
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            e(&a.measure), e(&a.kind), e(&a.owner), e(&a.deadline), e(&a.budget), e(&a.indicator), e(&a.status)
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Neuf principes généraux de prévention</h2><ul>");
    for p in &state.duerp.principles {
        let label = legal
            .principles
            .iter()
            .find(|l| l.key == p.key)
            .map(|l| l.label.clone())
            .unwrap_or_else(|| p.key.clone());
        h.push_str(&format!("<li><strong>{}</strong> — {}</li>", e(&label), e(&p.status)));
    }
    h.push_str("</ul>");
    h.push_str("<h2>Conformité et preuves</h2><table><thead><tr><th>Point</th><th>Source</th><th>État</th><th>Détail</th></tr></thead><tbody>");
    for i in &s.items {
        let status = match i.status {
            CheckStatus::Done => "Documenté",
            CheckStatus::Todo => "À compléter",
            CheckStatus::Na => "Non applicable",
            CheckStatus::Watch => "En veille",
        };
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            e(&i.label), e(&i.source), status, e(&i.detail)
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str(&format!("<footer>{}</footer></body></html>", e(&legal.disclaimer)));
    h
}

pub fn export_quality_html(state: &State, questions: &[Question], statuses: &[String]) -> String {
    let m = compute_metrics(state, questions, statuses);
    let e = html_escape;
    let mut h = String::new();
    h.push_str("<!doctype html><html lang=\"fr\"><head><meta charset=\"utf-8\"><title>Synthèse du diagnostic</title><style>@page{size:A4;margin:16mm}body{font:10.5pt/1.5 'Segoe UI',sans-serif;color:#2b2a3d}h1{font-size:21pt;margin:0 0 2mm}h2{font-size:13pt;margin:6mm 0 2mm;color:#5b4fd6}.meta{color:#6b6880;font-size:9.5pt;margin-bottom:5mm}table{border-collapse:collapse;width:100%;font-size:9pt;margin:2mm 0}th,td{border:1px solid #ded8f5;padding:1.6mm;text-align:left;vertical-align:top}th{background:#f1edff}.kpi{display:inline-block;background:#f5f2ff;border:1px solid #e5e0ff;border-radius:8px;padding:2mm 3mm;margin:0 2mm 2mm 0}.kpi b{font-size:15pt;display:block}footer{margin-top:6mm;color:#8b88a0;font-size:8pt;border-top:1px solid #e5e0ff;padding-top:2mm}</style></head><body>");
    h.push_str("<h1>Synthèse du diagnostic qualité</h1>");
    h.push_str(&format!(
        "<div class=\"meta\">{} · {} · {} · {} · périmètre : {}</div>",
        e(&state.meta.entreprise),
        e(&state.meta.site),
        e(&state.meta.activite),
        e(&state.meta.date),
        e(&scope_summary(state))
    ));
    h.push_str(&format!(
        "<div><span class=\"kpi\"><b>{}</b>avancement</span><span class=\"kpi\"><b>{}</b>points satisfaits</span><span class=\"kpi\"><b>{}</b>non-conformités</span><span class=\"kpi\"><b>{}</b>risques prioritaires</span></div>",
        pct(m.progress),
        pct(m.conformity),
        nc_total(&m),
        m.priority_indices.len()
    ));
    h.push_str("<h2>Indicateurs du classeur</h2><table><tbody>");
    for (label, value) in [
        ("Questions prévues", format!("{}", m.planned)),
        ("Questions évaluées (hors non applicables)", format!("{}", m.evaluated)),
        ("Questions documentées", format!("{}", m.documented)),
        ("Exclusions justifiées", format!("{}", m.na_justified)),
        ("Questions non évaluées", format!("{}", m.not_evaluated)),
        ("Améliorations proposées", format!("{}", m.actions_proposed)),
    ] {
        h.push_str(&format!("<tr><td>{}</td><td>{}</td></tr>", label, value));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Lecture par thème</h2><table><thead><tr><th>Thème</th><th>Prévues</th><th>Documentées</th><th>Évaluées</th><th>Avancement</th><th>Lecture</th></tr></thead><tbody>");
    for t in &m.themes {
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            e(&t.theme), t.planned, t.documented, t.evaluated, pct(t.progress), e(&t.lecture)
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Points par référentiel</h2><table><thead><tr><th>Référentiel</th><th>Prévues</th><th>Évaluées</th><th>Points satisfaits</th></tr></thead><tbody>");
    for f in &m.frameworks {
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            e(&f.scope), f.planned, f.evaluated, pct(f.points)
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Risques prioritaires</h2><table><thead><tr><th>Rang</th><th>Risque</th><th>Catégorie</th><th>F</th><th>G</th><th>Criticité</th><th>Maîtrise</th><th>Priorité</th></tr></thead><tbody>");
    for (rank, idx) in m.priority_indices.iter().enumerate() {
        let r = &state.risks[*idx];
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            risk_ref(rank + 1), e(&r.title), e(&r.category), r.frequency,
            risk_gravity(r).unwrap_or(0), risk_criticality(r).unwrap_or(0), r.control,
            pct(risk_priority(r))
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Plan d'actions</h2><table><thead><tr><th>Question</th><th>Action</th><th>Responsable</th><th>Échéance</th><th>Avancement</th></tr></thead><tbody>");
    for a in state.actions.iter().filter(|a| !a.text.trim().is_empty()) {
        h.push_str(&format!(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>",
            e(a.question.as_deref().unwrap_or("")), e(&a.text), e(&a.owner), e(&a.deadline), e(&a.progress)
        ));
    }
    h.push_str("</tbody></table>");
    h.push_str("<h2>Mon bilan</h2>");
    for (label, value) in [
        ("Ce qui fonctionne bien", &state.bilan.works),
        ("Ce qui peut être amélioré", &state.bilan.improve),
        ("Ce qu'il reste à vérifier", &state.bilan.verify),
        ("Propositions prioritaires", &state.bilan.proposals),
    ] {
        h.push_str(&format!("<p><strong>{}</strong><br>{}</p>", label, e(value)));
    }
    h.push_str(&format!("<footer>{}<br>Document de travail généré par Risk Plus le {}.</footer></body></html>", e(DISCLAIMER), e(&date::today_fr())));
    h
}

pub fn entity_quality_trend(
    ws: &Workspace,
    entity_id: &str,
    questions: &[Question],
    statuses: &[String],
) -> Vec<(String, Option<f64>)> {
    let mut rows: Vec<(String, Option<f64>)> = ws
        .dossiers
        .iter()
        .filter(|d| d.entity_id == entity_id)
        .map(|d| {
            (
                d.diagnostic_label.clone(),
                compute_metrics(&d.state, questions, statuses).progress,
            )
        })
        .collect();
    rows.reverse();
    rows
}

pub fn all_deadlines(state: &State) -> Vec<(String, String, Tone, String)> {
    let mut rows = Vec::new();
    for a in &state.actions {
        if a.question.is_none() || a.text.trim().is_empty() || a.deadline.trim().is_empty() {
            continue;
        }
        rows.push((
            a.deadline.clone(),
            a.text.clone(),
            Tone::Peach,
            "Action qualité".to_string(),
        ));
    }
    for o in &state.objectives {
        if o.status == "Abandonné" || o.status == "Atteint" {
            continue;
        }
        rows.push((
            o.t.deadline.clone(),
            o.title.clone(),
            Tone::Violet,
            "Objectif SMART".to_string(),
        ));
    }
    for a in &state.duerp.actions {
        if a.status == "Réalisée" || a.status == "Abandonnée" || a.deadline.trim().is_empty() {
            continue;
        }
        rows.push((
            a.deadline.clone(),
            a.measure.clone(),
            Tone::Amber,
            "Prévention DUERP".to_string(),
        ));
    }
    let today = date::today();
    rows.retain(|(d, _, _, _)| {
        date::parse_date(d)
            .map(|dd| date::days_between(today, dd) >= -30 && date::days_between(today, dd) <= 120)
            .unwrap_or(false)
    });
    rows.sort_by_key(|(d, _, _, _)| date::parse_date(d).map(|x| x.days()).unwrap_or(i64::MAX));
    rows
}
