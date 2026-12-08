//! Data model, workbook data loading and local persistence.
//! The reference files are embedded at compile time so the program works from
//! any folder; the user's workspace is saved next to the executable or in
//! %LOCALAPPDATA%.

use crate::date;
use crate::json::{self, J};

pub const QUESTIONS_JSON: &str = include_str!("../data/questions.json");
pub const SCALES_JSON: &str = include_str!("../data/scales.json");
pub const LISTS_JSON: &str = include_str!("../data/workbook_lists.json");
pub const LEGAL_JSON: &str = include_str!("../data/duerp_legal.json");
pub const SEED_JSON: &str = include_str!("../data/demo_workspace.json");

// ------------------------------------------------------------------ scales

#[derive(Clone, Debug, Default)]
pub struct ScaleRow {
    pub level: i64,
    pub label: String,
    pub definition: String,
}

#[derive(Clone, Debug, Default)]
pub struct Band {
    pub min: i64,
    pub max: i64,
    pub label: String,
}

#[derive(Clone, Debug, Default)]
pub struct Scales {
    pub frequencies: Vec<ScaleRow>,
    pub gravities: Vec<ScaleRow>,
    pub social: Vec<ScaleRow>,
    pub economic: Vec<ScaleRow>,
    pub environmental: Vec<ScaleRow>,
    pub control: Vec<ScaleRow>,
    pub financial: Vec<(i64, String)>,
    pub bands: Vec<Band>,
    pub categories: Vec<String>,
}

#[derive(Clone, Debug, Default)]
pub struct Question {
    pub code: String,
    pub theme: String,
    pub question: String,
    pub tip: String,
    pub frameworks: String,
    pub default_status: String,
}

#[derive(Clone, Debug, Default)]
pub struct LegalPrinciple {
    pub key: String,
    pub number: String,
    pub label: String,
    pub hint: String,
}

#[derive(Clone, Debug, Default)]
pub struct LegalSource {
    pub id: String,
    pub label: String,
    pub article: String,
    pub url: String,
    pub summary: String,
}

#[derive(Clone, Debug, Default)]
pub struct Legal {
    pub disclaimer: String,
    pub checked_on: String,
    pub cse: i64,
    pub annual_update: i64,
    pub pap: i64,
    pub retention_years: i64,
    pub portal_from: i64,
    pub bands: Vec<Band>,
    pub principles: Vec<LegalPrinciple>,
    pub sources: Vec<LegalSource>,
}

// ------------------------------------------------------------------ state

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Meta {
    pub entreprise: String,
    pub activite: String,
    pub etudiant: String,
    pub date: String,
    pub scopes: i64,
    pub include_examples: bool,
    pub effectif: i64,
    pub site: String,
    pub siret: String,
    pub client: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Bilan {
    pub works: String,
    pub improve: String,
    pub verify: String,
    pub proposals: String,
}

#[derive(Clone, Debug, Default)]
pub struct AuditEntry {
    pub status: String,
    pub finding: String,
}

#[derive(Clone, Debug, Default)]
pub struct Risk {
    pub id: i64,
    pub category: String,
    pub title: String,
    pub situation: String,
    pub frequency: i64,
    pub scenario: String,
    pub social: i64,
    pub economic: i64,
    pub environmental: i64,
    pub control: i64,
    pub controls_text: String,
    pub plan: String,
    pub owner: String,
    pub deadline: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Action {
    pub question: Option<String>,
    pub text: String,
    pub owner: String,
    pub deadline: String,
    pub progress: String,
}

#[derive(Clone, Debug, Default)]
pub struct Milestone {
    pub label: String,
    pub date: String,
    pub target: String,
}

#[derive(Clone, Debug, Default)]
pub struct SBlock {
    pub result: String,
    pub scope: String,
    pub audience: String,
    pub single: bool,
}

#[derive(Clone, Debug, Default)]
pub struct MBlock {
    pub indicator: String,
    pub unit: String,
    pub baseline: String,
    pub target: String,
    pub current: String,
    pub source: String,
    pub frequency: String,
}

#[derive(Clone, Debug, Default)]
pub struct ABlock {
    pub obstacles: String,
    pub confidence: i64,
    pub done_before: bool,
    pub means_ready: bool,
    pub milestones: Vec<Milestone>,
}

#[derive(Clone, Debug, Default)]
pub struct RBlock {
    pub resources: String,
    pub people: String,
    pub budget: String,
    pub time: String,
    pub confirmed: bool,
}

#[derive(Clone, Debug, Default)]
pub struct TBlock {
    pub start: String,
    pub deadline: String,
}

#[derive(Clone, Debug, Default)]
pub struct Review {
    pub date: String,
    pub progress: i64,
    pub note: String,
}

#[derive(Clone, Debug, Default)]
pub struct Objective {
    pub id: i64,
    pub title: String,
    pub created: String,
    pub owner: String,
    pub priority: String,
    pub status: String,
    pub manual_progress: i64,
    pub linked_risk: Option<i64>,
    pub linked_action: Option<i64>,
    pub notes: String,
    pub s: SBlock,
    pub m: MBlock,
    pub a: ABlock,
    pub r: RBlock,
    pub t: TBlock,
    pub reviews: Vec<Review>,
}

// ------------------------------------------------------------------ DUERP

#[derive(Clone, Debug, Default, PartialEq)]
pub struct DuerpUnit {
    pub id: i64,
    pub name: String,
    pub effectif: i64,
    pub activities: String,
    pub locations: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct DuerpRisk {
    pub id: i64,
    pub unit_id: i64,
    pub family: String,
    pub title: String,
    pub situation: String,
    pub frequency: i64,
    pub gravity: i64,
    pub sex_impact: String,
    pub existing: String,
    pub prevention: String,
    pub residual_frequency: i64,
    pub residual_gravity: i64,
    pub owner: String,
    pub deadline: String,
    pub status: String,
    pub c2p: bool,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct DuerpAction {
    pub id: i64,
    pub risk_id: i64,
    pub measure: String,
    pub kind: String,
    pub owner: String,
    pub deadline: String,
    pub budget: String,
    pub indicator: String,
    pub status: String,
    pub conditions: String,
    pub resources: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Principle {
    pub key: String,
    pub status: String,
    pub note: String,
}

#[derive(Clone, Debug, Default)]
pub struct Version {
    pub label: String,
    pub date: String,
    pub reason: String,
    pub author: String,
    pub file: String,
}

#[derive(Clone, Debug, Default)]
pub struct UpdateEntry {
    pub date: String,
    pub reason: String,
    pub author: String,
    pub notes: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Participation {
    pub workers_done: bool,
    pub workers_date: String,
    pub workers_method: String,
    pub workers_people: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Cse {
    pub exists: bool,
    pub consulted: bool,
    pub date: String,
    pub notes: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Spst {
    pub name: String,
    pub transmitted: bool,
    pub date: String,
    pub notes: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Access {
    pub poster: bool,
    pub location: String,
    pub digital: bool,
    pub notes: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct C2p {
    pub exposed: i64,
    pub proportion: String,
    pub notes: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Deposit {
    pub status: String,
    pub date: String,
    pub reference: String,
}

#[derive(Clone, Debug, Default)]
pub struct Duerp {
    pub version: i64,
    pub method: String,
    pub pilot: String,
    pub last_update: String,
    pub update_reason: String,
    pub units: Vec<DuerpUnit>,
    pub next_unit_id: i64,
    pub risks: Vec<DuerpRisk>,
    pub next_risk_id: i64,
    pub actions: Vec<DuerpAction>,
    pub next_action_id: i64,
    pub participation: Participation,
    pub cse: Cse,
    pub spst: Spst,
    pub access: Access,
    pub c2p: C2p,
    pub sex_method: String,
    pub principles: Vec<Principle>,
    pub versions: Vec<Version>,
    pub updates: Vec<UpdateEntry>,
    pub deposit: Deposit,
}

impl Duerp {
    pub fn principal(&self) -> Principle {
        self.principles
            .first()
            .cloned()
            .unwrap_or_else(|| Principle {
                key: "eviter".into(),
                status: "Non examiné".into(),
                note: String::new(),
            })
    }
}

// ------------------------------------------------------------------ documents

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Doc {
    pub title: String,
    pub emitter: String,
    pub recipient: String,
    pub date: String,
    pub object: String,
    pub place: String,
    pub period: String,
    pub entourage: String,
    // Rapport d'étonnement (plan A-D + F.A.I.T.)
    pub intro: String,
    pub positives: String,
    pub surprises: String,
    pub conclusion: String,
    pub fait: String,
    pub analyse: String,
    pub impact: String,
    pub tendance: String,
    pub risk_kind: String,
    // Note d'opportunité (plan A-H)
    pub constat: String,
    pub priority: String,
    pub stakes: Vec<(String, String)>,
    pub causes: Vec<String>,
    pub inaction: String,
    pub preconisations: Vec<Preconisation>,
    pub advice: String,
    pub arbitrage: String,
    pub generated_html: String,
    pub generated_docx: String,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Preconisation {
    pub action: String,
    pub cause: String,
    pub benefit: String,
    pub constraint: String,
    pub cost: String,
}

impl Doc {
    pub fn new_rapport() -> Doc {
        Doc {
            title: "Rapport d'étonnement".into(),
            date: date::today_fr(),
            stakes: vec![
                ("Financier".into(), String::new()),
                ("Commercial".into(), String::new()),
                ("Organisationnel".into(), String::new()),
                ("Humain et social".into(), String::new()),
                ("Juridique et réglementaire".into(), String::new()),
            ],
            risk_kind: "Risque".into(),
            arbitrage: "À modifier".into(),
            ..Default::default()
        }
    }
    pub fn new_note() -> Doc {
        Doc {
            title: "Note d'opportunité".into(),
            date: date::today_fr(),
            stakes: vec![
                ("Financier".into(), String::new()),
                ("Commercial".into(), String::new()),
                ("Organisationnel".into(), String::new()),
                ("Humain et social".into(), String::new()),
                ("Juridique et réglementaire".into(), String::new()),
            ],
            causes: vec![String::new(), String::new()],
            preconisations: vec![
                Preconisation::default(),
                Preconisation::default(),
                Preconisation::default(),
            ],
            risk_kind: "Risque".into(),
            arbitrage: "GO".into(),
            ..Default::default()
        }
    }
}

// ------------------------------------------------------------------ dossier

#[derive(Clone, Debug, Default)]
pub struct State {
    pub version: i64,
    pub meta: Meta,
    pub bilan: Bilan,
    pub audit: Vec<AuditEntry>,
    pub risks: Vec<Risk>,
    pub actions: Vec<Action>,
    pub next_risk_id: i64,
    pub duerp: Duerp,
    pub objectives: Vec<Objective>,
    pub rapport: Doc,
    pub note: Doc,
}

#[derive(Clone, Debug, Default)]
pub struct Dossier {
    pub id: String,
    pub name: String,
    pub kind: String,
    pub client: String,
    pub entity: String,
    pub code: String,
    pub sector: String,
    pub effectif: i64,
    pub site: String,
    pub owner: String,
    pub created: String,
    pub updated: String,
    pub archived: bool,
    pub sample: bool,
    pub entity_id: String,
    pub entity_name: String,
    pub diagnostic_label: String,
    pub diagnostic_date: String,
    pub previous_id: Option<String>,
    pub diagnostic_number: i64,
    pub state: State,
}

#[derive(Clone, Debug)]
pub struct Kanban {
    /// Display names of the three action columns. The internal action statuses
    /// stay "À faire", "En cours" and "Réalisée" so the workbook rules keep
    /// working; only the board labels change.
    pub labels: [String; 3],
}

impl Default for Kanban {
    fn default() -> Self {
        Self {
            labels: ["À faire".into(), "En cours".into(), "Réalisée".into()],
        }
    }
}

impl Kanban {
    pub fn label(&self, column: usize) -> &str {
        &self.labels[column.min(2)]
    }

    pub fn set_label(&mut self, column: usize, label: &str) {
        let label = label.trim();
        if !label.is_empty() {
            self.labels[column.min(2)] = label.to_string();
        }
    }

    pub fn reset(&mut self) {
        self.labels = ["À faire".into(), "En cours".into(), "Réalisée".into()];
    }
}

#[derive(Clone, Debug, Default)]
pub struct Workspace {
    pub version: i64,
    pub active: String,
    pub dossiers: Vec<Dossier>,
    pub kanban: Kanban,
}

// ------------------------------------------------------------------ reference data

#[derive(Clone)]
pub struct Reference {
    pub questions: Vec<Question>,
    pub scales: Scales,
    pub statuses: Vec<String>,
    pub action_statuses: Vec<String>,
    pub validation_title: String,
    pub validation_message: String,
    pub legal: Legal,
}

pub fn load_reference() -> Reference {
    let q = json::parse(QUESTIONS_JSON).expect("questions.json");
    let s = json::parse(SCALES_JSON).expect("scales.json");
    let l = json::parse(LISTS_JSON).expect("workbook_lists.json");
    let legal = json::parse(LEGAL_JSON).expect("duerp_legal.json");

    let mut scales = Scales::default();
    scales.frequencies = scale_rows(s.get("frequencies"));
    scales.gravities = scale_rows(s.get("gravities"));
    scales.social = scale_rows(s.get("social"));
    scales.economic = scale_rows(s.get("economic"));
    scales.environmental = scale_rows(s.get("environmental"));
    scales.control = scale_rows(s.get("control"));
    for row in s.get("financial_thresholds").arr("rows") {
        let a = row.as_arr();
        if a.len() >= 2 {
            scales.financial.push((a[0].as_i64(), a[1].as_str().to_string()));
        }
    }
    for row in s.get("criticality_bands").arr("rows") {
        scales.bands.push(Band {
            min: row.i("min"),
            max: row.i("max"),
            label: row.s("label"),
        });
    }
    for row in s.get("categories").arr("rows") {
        scales.categories.push(row.as_str().to_string());
    }

    let questions = q
        .as_arr()
        .iter()
        .map(|row| Question {
            code: row.s("code"),
            theme: row.s("theme"),
            question: row.s("question"),
            tip: row.s("tip"),
            frameworks: row.s("frameworks"),
            default_status: row.s_or("default_status", "Non évalué"),
        })
        .collect();

    let statuses: Vec<String> = l
        .get("question_statuses")
        .arr("values")
        .iter()
        .map(|v| v.as_str().to_string())
        .collect();
    let action_statuses: Vec<String> = l
        .get("action_statuses")
        .arr("values")
        .iter()
        .map(|v| v.as_str().to_string())
        .collect();

    let mut lg = Legal {
        disclaimer: legal.s("disclaimer"),
        checked_on: legal.s("checked_on"),
        cse: legal.get("thresholds").i_or("cse", 11),
        annual_update: legal.get("thresholds").i_or("annual_update", 11),
        pap: legal.get("thresholds").i_or("pap", 50),
        retention_years: legal.get("thresholds").i_or("retention_years", 40),
        portal_from: legal.get("thresholds").i_or("portal_from", 150),
        ..Default::default()
    };
    for b in legal.arr("severity_bands") {
        lg.bands.push(Band {
            min: b.i("min"),
            max: b.i("max"),
            label: b.s("label"),
        });
    }
    for p in legal.arr("principles") {
        lg.principles.push(LegalPrinciple {
            key: p.s("key"),
            number: p.s("number"),
            label: p.s("label"),
            hint: p.s("hint"),
        });
    }
    for src in legal.arr("sources") {
        lg.sources.push(LegalSource {
            id: src.s("id"),
            label: src.s("label"),
            article: src.s("article"),
            url: src.s("url"),
            summary: src.s("summary"),
        });
    }

    Reference {
        questions,
        scales,
        statuses,
        action_statuses,
        validation_title: l.get("validation_error").s("title"),
        validation_message: l.get("validation_error").s("message"),
        legal: lg,
    }
}

fn scale_rows(v: &J) -> Vec<ScaleRow> {
    v.arr("rows")
        .iter()
        .map(|row| {
            let a = row.as_arr();
            ScaleRow {
                level: a.first().map(|x| x.as_i64()).unwrap_or(0),
                label: a.get(1).map(|x| x.as_str().to_string()).unwrap_or_default(),
                definition: a.get(2).map(|x| x.as_str().to_string()).unwrap_or_default(),
            }
        })
        .collect()
}

// ------------------------------------------------------------------ JSON mapping

fn opt_str(j: &J, key: &str) -> Option<String> {
    let v = j.get(key);
    if v.is_null() {
        None
    } else {
        Some(v.as_str().to_string())
    }
}

fn map_meta(j: &J) -> Meta {
    Meta {
        entreprise: j.s("entreprise"),
        activite: j.s("activite"),
        etudiant: j.s("etudiant"),
        date: j.s_or("date", &date::today_fr()),
        scopes: j.i_or("scopes", 15),
        include_examples: j.b_or("include_examples", true),
        effectif: j.i_or("effectif", 0),
        site: j.s("site"),
        siret: j.s("siret"),
        client: j.s("client"),
    }
}

fn map_risk(j: &J) -> Risk {
    Risk {
        id: j.i_or("id", 0),
        category: j.s_or("category", "Risques opérationnels"),
        title: j.s("title"),
        situation: j.s("situation"),
        frequency: j.i_or("frequency", 3),
        scenario: j.s("scenario"),
        social: j.i_or("social", 0),
        economic: j.i_or("economic", 0),
        environmental: j.i_or("environmental", 0),
        control: j.i_or("control", 0),
        controls_text: j.s("controls_text"),
        plan: j.s("plan"),
        owner: j.s("owner"),
        deadline: j.s("deadline"),
    }
}

fn map_action(j: &J) -> Action {
    Action {
        question: opt_str(j, "question").filter(|s| !s.is_empty()),
        text: j.s("text"),
        owner: j.s("owner"),
        deadline: j.s("deadline"),
        progress: j.s_or("progress", "À faire"),
    }
}

fn map_milestone(j: &J) -> Milestone {
    Milestone {
        label: j.s("label"),
        date: j.s("date"),
        target: j.s("target"),
    }
}

fn map_objective(j: &J) -> Objective {
    let s = j.get("s");
    let m = j.get("m");
    let a = j.get("a");
    let r = j.get("r");
    let t = j.get("t");
    Objective {
        id: j.i_or("id", 1),
        title: j.s("title"),
        created: j.s("created"),
        owner: j.s("owner"),
        priority: j.s_or("priority", "Moyenne"),
        status: j.s_or("status", "Brouillon"),
        manual_progress: j.i_or("manual_progress", 0),
        linked_risk: opt_str(j, "linked_risk").and_then(|x| x.parse().ok()),
        linked_action: opt_str(j, "linked_action").and_then(|x| x.parse().ok()),
        notes: j.s("notes"),
        s: SBlock {
            result: s.s("result"),
            scope: s.s("scope"),
            audience: s.s("audience"),
            single: s.b_or("single", false),
        },
        m: MBlock {
            indicator: m.s("indicator"),
            unit: m.s("unit"),
            baseline: m.s("baseline"),
            target: m.s("target"),
            current: m.s("current"),
            source: m.s("source"),
            frequency: m.s_or("frequency", "Mensuelle"),
        },
        a: ABlock {
            obstacles: a.s("obstacles"),
            confidence: a.i_or("confidence", 0),
            done_before: a.b_or("done_before", false),
            means_ready: a.b_or("means_ready", false),
            milestones: a.arr("milestones").iter().map(map_milestone).collect(),
        },
        r: RBlock {
            resources: r.s("resources"),
            people: r.s("people"),
            budget: r.s("budget"),
            time: r.s("time"),
            confirmed: r.b_or("confirmed", false),
        },
        t: TBlock {
            start: t.s("start"),
            deadline: t.s("deadline"),
        },
        reviews: j
            .arr("reviews")
            .iter()
            .map(|x| Review {
                date: x.s("date"),
                progress: x.i_or("progress", 0),
                note: x.s("note"),
            })
            .collect(),
    }
}

fn map_duerp(j: &J) -> Duerp {
    let mut d = Duerp {
        version: j.i_or("version", 1),
        method: j.s("method"),
        pilot: j.s("pilot"),
        last_update: j.s("last_update"),
        update_reason: j.s("update_reason"),
        next_unit_id: j.i_or("next_unit_id", 1),
        next_risk_id: j.i_or("next_risk_id", 1),
        next_action_id: j.i_or("next_action_id", 1),
        participation: Participation {
            workers_done: j.get("participation").b_or("workers_done", false),
            workers_date: j.get("participation").s("workers_date"),
            workers_method: j.get("participation").s("workers_method"),
            workers_people: j.get("participation").s("workers_people"),
        },
        cse: Cse {
            exists: j.get("cse").b_or("exists", false),
            consulted: j.get("cse").b_or("consulted", false),
            date: j.get("cse").s("date"),
            notes: j.get("cse").s("notes"),
        },
        spst: Spst {
            name: j.get("spst").s("name"),
            transmitted: j.get("spst").b_or("transmitted", false),
            date: j.get("spst").s("date"),
            notes: j.get("spst").s("notes"),
        },
        access: Access {
            poster: j.get("access").b_or("poster", false),
            location: j.get("access").s("location"),
            digital: j.get("access").b_or("digital", false),
            notes: j.get("access").s("notes"),
        },
        c2p: C2p {
            exposed: j.get("c2p").i_or("exposed", 0),
            proportion: j.get("c2p").s("proportion"),
            notes: j.get("c2p").s("notes"),
        },
        sex_method: j.s("sex_method"),
        deposit: Deposit {
            status: j
                .get("deposit")
                .s_or("status", "En attente du portail"),
            date: j.get("deposit").s("date"),
            reference: j.get("deposit").s("reference"),
        },
        ..Default::default()
    };
    for u in j.arr("units") {
        d.units.push(DuerpUnit {
            id: u.i_or("id", 0),
            name: u.s("name"),
            effectif: u.i_or("effectif", 0),
            activities: u.s("activities"),
            locations: u.s("locations"),
        });
    }
    for r in j.arr("risks") {
        d.risks.push(DuerpRisk {
            id: r.i_or("id", 0),
            unit_id: r.i_or("unit_id", 0),
            family: r.s("family"),
            title: r.s("title"),
            situation: r.s("situation"),
            frequency: r.i_or("frequency", 0),
            gravity: r.i_or("gravity", 0),
            sex_impact: r.s("sex_impact"),
            existing: r.s("existing"),
            prevention: r.s("prevention"),
            residual_frequency: r.i_or("residual_frequency", 0),
            residual_gravity: r.i_or("residual_gravity", 0),
            owner: r.s("owner"),
            deadline: r.s("deadline"),
            status: r.s_or("status", "À évaluer"),
            c2p: r.b_or("c2p", false),
        });
    }
    for a in j.arr("actions") {
        d.actions.push(DuerpAction {
            id: a.i_or("id", 0),
            risk_id: a.i_or("risk_id", 0),
            measure: a.s("measure"),
            kind: a.s_or("kind", "Prévention"),
            owner: a.s("owner"),
            deadline: a.s("deadline"),
            budget: a.s("budget"),
            indicator: a.s("indicator"),
            status: a.s_or("status", "À faire"),
            conditions: a.s("conditions"),
            resources: a.s("resources"),
        });
    }
    for p in j.get("principles").as_obj() {
        d.principles.push(Principle {
            key: p.0.clone(),
            status: p.1.s_or("status", "Non examiné"),
            note: p.1.s("note"),
        });
    }
    for v in j.arr("versions") {
        d.versions.push(Version {
            label: v.s("label"),
            date: v.s("date"),
            reason: v.s("reason"),
            author: v.s("author"),
            file: v.s("file"),
        });
    }
    for u in j.arr("updates") {
        d.updates.push(UpdateEntry {
            date: u.s("date"),
            reason: u.s("reason"),
            author: u.s("author"),
            notes: u.s("notes"),
        });
    }
    d
}

fn map_doc(j: &J, fallback: Doc) -> Doc {
    if j.as_obj().is_empty() {
        return fallback;
    }
    let mut doc = fallback;
    doc.title = j.s_or("title", &doc.title);
    doc.emitter = j.s("emitter");
    doc.recipient = j.s("recipient");
    doc.date = j.s_or("date", &date::today_fr());
    doc.object = j.s("object");
    doc.place = j.s("place");
    doc.period = j.s("period");
    doc.entourage = j.s("entourage");
    doc.intro = j.s("intro");
    doc.positives = j.s("positives");
    doc.surprises = j.s("surprises");
    doc.conclusion = j.s("conclusion");
    doc.fait = j.s("fait");
    doc.analyse = j.s("analyse");
    doc.impact = j.s("impact");
    doc.tendance = j.s("tendance");
    doc.risk_kind = j.s_or("risk_kind", "Risque");
    doc.constat = j.s("constat");
    doc.priority = j.s("priority");
    doc.inaction = j.s("inaction");
    doc.advice = j.s("advice");
    doc.arbitrage = j.s_or("arbitrage", "GO");
    doc.notes_merge(j);
    doc
}

impl Doc {
    fn notes_merge(&mut self, j: &J) {
        let stakes = j.arr("stakes");
        if !stakes.is_empty() {
            self.stakes = stakes
                .iter()
                .map(|x| (x.s("label"), x.s("value")))
                .collect();
        }
        let causes = j.arr("causes");
        if !causes.is_empty() {
            self.causes = causes.iter().map(|x| x.as_str().to_string()).collect();
        }
        let pre = j.arr("preconisations");
        if !pre.is_empty() {
            self.preconisations = pre
                .iter()
                .map(|x| Preconisation {
                    action: x.s("action"),
                    cause: x.s("cause"),
                    benefit: x.s("benefit"),
                    constraint: x.s("constraint"),
                    cost: x.s("cost"),
                })
                .collect();
        }
        self.generated_html = j.s("generated_html");
        self.generated_docx = j.s("generated_docx");
    }
}

fn map_state(j: &J, questions: &[Question], action_slots: usize) -> State {
    let mut st = State {
        version: j.i_or("version", 1),
        meta: map_meta(j.get("meta")),
        bilan: Bilan {
            works: j.get("bilan").s("works"),
            improve: j.get("bilan").s("improve"),
            verify: j.get("bilan").s("verify"),
            proposals: j.get("bilan").s("proposals"),
        },
        next_risk_id: j.i_or("next_risk_id", 1),
        ..Default::default()
    };
    st.audit = j
        .arr("audit")
        .iter()
        .map(|e| AuditEntry {
            status: e.s_or("status", "Non évalué"),
            finding: e.s("finding"),
        })
        .collect();
    st.audit.resize(
        questions.len(),
        AuditEntry {
            status: "Non évalué".into(),
            finding: String::new(),
        },
    );
    for (i, q) in questions.iter().enumerate() {
        if st.audit[i].status.is_empty() {
            st.audit[i].status = q.default_status.clone();
        }
    }
    st.risks = j.arr("risks").iter().map(map_risk).collect();
    if st.next_risk_id <= st.risks.iter().map(|r| r.id).max().unwrap_or(0) {
        st.next_risk_id = st.risks.iter().map(|r| r.id).max().unwrap_or(0) + 1;
    }
    st.actions = j.arr("actions").iter().map(map_action).collect();
    while st.actions.len() < action_slots {
        st.actions.push(Action {
            progress: "À faire".into(),
            ..Default::default()
        });
    }
    st.duerp = map_duerp(j.get("duerp"));
    st.objectives = j.arr("objectives").iter().map(map_objective).collect();
    st.rapport = map_doc(j.get("eatonnement"), Doc::new_rapport());
    st.note = map_doc(j.get("opportunite"), Doc::new_note());
    st
}

fn map_dossier(j: &J, questions: &[Question], action_slots: usize) -> Dossier {
    Dossier {
        id: j.s("id"),
        name: j.s("name"),
        kind: j.s_or("kind", "entreprise"),
        client: j.s("client"),
        entity: j.s("entity"),
        code: j.s("code"),
        sector: j.s("sector"),
        effectif: j.i_or("effectif", 0),
        site: j.s("site"),
        owner: j.s("owner"),
        created: j.s("created"),
        updated: j.s("updated"),
        archived: j.b_or("archived", false),
        sample: j.b_or("sample", false),
        entity_id: j.s("entity_id"),
        entity_name: j.s("entity_name"),
        diagnostic_label: j.s_or("diagnostic_label", "Diagnostic"),
        diagnostic_date: j.s_or("diagnostic_date", ""),
        previous_id: opt_str(j, "previous_id"),
        diagnostic_number: j.i_or("diagnostic_number", 1),
        state: map_state(j.get("state"), questions, action_slots),
    }
}

fn map_kanban(j: &J) -> Kanban {
    let mut k = Kanban::default();
    if !j.is_null() {
        for (column, key) in ["todo", "doing", "done"].iter().enumerate() {
            let fallback = k.label(column).to_string();
            let label = j.s_or(key, &fallback);
            k.set_label(column, &label);
        }
    }
    k
}

pub fn workspace_from_json(root: &J, questions: &[Question], action_slots: usize) -> Workspace {
    let mut ws = Workspace {
        version: root.i_or("version", 1),
        active: root.s("active"),
        dossiers: root
            .arr("dossiers")
            .iter()
            .map(|d| map_dossier(d, questions, action_slots))
            .collect(),
        kanban: map_kanban(root.get("kanban")),
    };
    if ws.dossiers.is_empty() {
        return demo_workspace(questions, action_slots);
    }
    if !ws.dossiers.iter().any(|d| d.id == ws.active) {
        ws.active = ws.dossiers[0].id.clone();
    }
    ws
}

pub const MAX_BACKUP_SIZE: u64 = 16 * 1024 * 1024;

pub fn parse_backup(text: &str, questions: &[Question]) -> Result<Workspace, String> {
    if text.len() as u64 > MAX_BACKUP_SIZE {
        return Err("La sauvegarde dépasse 16 Mo.".into());
    }
    let root = json::parse(text.trim_start_matches('\u{feff}')).map_err(|_| "La sauvegarde JSON est illisible.")?;
    if root.arr("dossiers").is_empty() || root.arr("dossiers").iter().any(|dossier| {
        dossier.s("id").is_empty() || dossier.get("state").is_null()
    }) {
        return Err("Ce fichier ne contient aucun dossier Risk Plus valide.".into());
    }
    Ok(workspace_from_json(&root, questions, crate::model::ACTION_SLOT_LIMIT))
}

pub fn load_workspace(questions: &[Question], action_slots: usize) -> (Workspace, Option<String>) {
    let primary = workspace_path();
    let fallback = workspace_fallback_path();
    let old_data = fallback.parent().and_then(std::path::Path::parent)
        .map(|dir| dir.join("RiskPlus").join("risk_plus_dossiers.json"));
    for path in [Some(primary), Some(fallback), old_data].into_iter().flatten() {
        if let Ok(text) = std::fs::read_to_string(&path) {
            if let Ok(ws) = parse_backup(&text, questions) {
                return (ws, Some(path.display().to_string()));
            }
        }
    }
    let root = json::parse(SEED_JSON).expect("seed workspace");
    let ws = workspace_from_json(&root, questions, action_slots);
    (ws, Some(workspace_path().display().to_string()))
}

pub fn workspace_path() -> std::path::PathBuf {
    #[cfg(target_os = "windows")]
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            if dir.join("risk_plus_workspace.json").is_file() {
                return dir.join("risk_plus_workspace.json");
            }
        }
    }
    workspace_fallback_path()
}

pub fn workspace_fallback_path() -> std::path::PathBuf {
    use std::path::PathBuf;
    #[cfg(target_os = "windows")]
    let folder = std::env::var_os("LOCALAPPDATA").map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(".")).join("RiskPlusNatif");
    #[cfg(target_os = "macos")]
    let folder = std::env::var_os("HOME").map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(".")).join("Library/Application Support/Risk Plus");
    #[cfg(all(not(target_arch = "wasm32"), not(any(target_os = "windows", target_os = "macos"))))]
    let folder = std::env::var_os("XDG_DATA_HOME").map(PathBuf::from).unwrap_or_else(|| {
        std::env::var_os("HOME").map(PathBuf::from).unwrap_or_else(|| PathBuf::from(".")).join(".local/share")
    }).join("risk-plus");
    #[cfg(target_arch = "wasm32")]
    let folder = PathBuf::from(".");
    folder.join("risk_plus_workspace.json")
}

pub fn save_workspace(ws: &Workspace) -> Result<std::path::PathBuf, String> {
    let text = json::write(&workspace_to_json(ws), true);
    let primary = workspace_path();
    let first = write_workspace(&primary, &text);
    if first.is_ok() {
        return Ok(primary);
    }
    let fallback = workspace_fallback_path();
    write_workspace(&fallback, &text)?;
    Ok(fallback)
}

/// The exact `EstimatedSize` computation read in the reference installer at
/// `0x411c6d`. Burn receives the 64-bit byte count as two 32-bit words and
/// computes `(lo >> 10) | (hi << 22)`, writes the value only when it is not
/// zero, and saturates at `0xFFFFFFFF` as soon as the high word crosses ten
/// bits (4 TiB).
pub fn estimated_size_kib(lo: u32, hi: u32) -> Option<u32> {
    if hi >> 10 != 0 {
        return Some(u32::MAX);
    }
    let kib = (lo >> 10) | (hi << 22);
    if kib == 0 {
        None
    } else {
        Some(kib)
    }
}

/// Size in KiB, following the rule read at `0x411c6d`; `kib_from_bytes` is the
/// same computation with the byte count split into its two 32-bit words.
pub fn kib_from_bytes(bytes: u64) -> Option<u32> {
    estimated_size_kib(bytes as u32, (bytes >> 32) as u32)
}

/// `BundleVersion` formatting read at `0x411c6d`: the format string is
/// `%hu.%hu.%hu.%hu` and its four arguments are, in order, the high and low
/// words of the first dword, then the high and low words of the second.
pub fn bundle_version(first: u32, second: u32) -> String {
    format!(
        "{}.{}.{}.{}",
        first >> 16,
        first & 0xffff,
        second >> 16,
        second & 0xffff
    )
}

/// `Cache` policy values read at `0x40fc13`: the manifest text is compared
/// case-insensitively and anything else is refused (`Invalid cache type: %ls`).
pub const CACHE_POLICIES: [(&str, u8); 3] = [("no", 0), ("yes", 1), ("always", 2)];

pub fn cache_mode(text: &str) -> Option<u8> {
    CACHE_POLICIES
        .iter()
        .find(|(name, _)| name.eq_ignore_ascii_case(text.trim()))
        .map(|(_, value)| *value)
}

/// Execution-mode table read at `0x4159c4`, in the order the switch uses.
pub const ACTION_MODES: [&str; 9] = [
    "None",
    "Uninstall",
    "Install",
    "AdminInstall",
    "Modify",
    "Repair",
    "MinorUpgrade",
    "MajorUpgrade",
    "Patch",
];

pub fn action_mode_label(mode: u32) -> &'static str {
    ACTION_MODES.get(mode as usize).copied().unwrap_or("Invalid")
}

/// `UninstallString` and `QuietUninstallString`, read at `0x411c6d`.
///
/// Burn formats `UninstallString` as `"\"%ls\" %ls"`; the suffix is `/modify`
/// only when `DisableModify` was parsed as `button` (internal mode 2), and
/// `" /uninstall"` otherwise. That suffix already starts with a space, so the
/// non-button form really contains two spaces between the quoted path and
/// `/uninstall` in the original's output. The quiet form is the fixed
/// `"\"%ls\" /uninstall /quiet"`. `modify_path` is the `"\"%ls\" /modify"`
/// value written for modes 0 and 1 when `DisableModify` is not `yes`.
pub fn uninstall_string(exe: &str, disable_modify_mode: u32) -> String {
    let suffix = if disable_modify_mode == 2 {
        "/modify"
    } else {
        " /uninstall"
    };
    format!("\"{exe}\" {suffix}")
}

pub fn quiet_uninstall_string(exe: &str) -> String {
    format!("\"{exe}\" /uninstall /quiet")
}

pub fn modify_path(exe: &str) -> String {
    format!("\"{exe}\" /modify")
}

/// Literal values read in the reference installer.
pub const INSTALLER_ENGINE_VERSION: &str = "3.14.1.8722"; // 0x411c6d
pub const INSTALLER_VARIABLE_COUNT: usize = 0x41; // 0x409322: while (uVar3 < 0x41) → 65
pub const INSTALLER_PACKAGE_STRIDE: usize = 0xe0; // 0x40fc13: package struct, bytes

fn write_workspace(path: &std::path::Path, text: &str) -> Result<(), String> {
    if let Some(dir) = path.parent() {
        std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
    }
    std::fs::write(path, text).map_err(|e| e.to_string())
}

// ------------------------------------------------------------------ JSON output

fn doc_to_json(d: &Doc) -> J {
    let mut o = Vec::new();
    let mut put = |k: &str, v: J| o.push((k.to_string(), v));
    put("title", J::str(&d.title));
    put("emitter", J::str(&d.emitter));
    put("recipient", J::str(&d.recipient));
    put("date", J::str(&d.date));
    put("object", J::str(&d.object));
    put("place", J::str(&d.place));
    put("period", J::str(&d.period));
    put("entourage", J::str(&d.entourage));
    put("intro", J::str(&d.intro));
    put("positives", J::str(&d.positives));
    put("surprises", J::str(&d.surprises));
    put("conclusion", J::str(&d.conclusion));
    put("fait", J::str(&d.fait));
    put("analyse", J::str(&d.analyse));
    put("impact", J::str(&d.impact));
    put("tendance", J::str(&d.tendance));
    put("risk_kind", J::str(&d.risk_kind));
    put("constat", J::str(&d.constat));
    put("priority", J::str(&d.priority));
    put("inaction", J::str(&d.inaction));
    put("advice", J::str(&d.advice));
    put("arbitrage", J::str(&d.arbitrage));
    put(
        "stakes",
        J::Arr(
            d.stakes
                .iter()
                .map(|(l, v)| J::Obj(vec![("label".into(), J::str(l)), ("value".into(), J::str(v))]))
                .collect(),
        ),
    );
    put("causes", J::Arr(d.causes.iter().map(J::str).collect()));
    put(
        "preconisations",
        J::Arr(
            d.preconisations
                .iter()
                .map(|p| {
                    J::Obj(vec![
                        ("action".into(), J::str(&p.action)),
                        ("cause".into(), J::str(&p.cause)),
                        ("benefit".into(), J::str(&p.benefit)),
                        ("constraint".into(), J::str(&p.constraint)),
                        ("cost".into(), J::str(&p.cost)),
                    ])
                })
                .collect(),
        ),
    );
    put("generated_html", J::str(&d.generated_html));
    put("generated_docx", J::str(&d.generated_docx));
    J::Obj(o)
}

fn duerp_to_json(d: &Duerp) -> J {
    let mut o = Vec::new();
    o.push(("version".into(), J::num(d.version)));
    o.push(("method".into(), J::str(&d.method)));
    o.push(("pilot".into(), J::str(&d.pilot)));
    o.push(("last_update".into(), J::str(&d.last_update)));
    o.push(("update_reason".into(), J::str(&d.update_reason)));
    o.push((
        "units".into(),
        J::Arr(
            d.units
                .iter()
                .map(|u| {
                    J::Obj(vec![
                        ("id".into(), J::num(u.id)),
                        ("name".into(), J::str(&u.name)),
                        ("effectif".into(), J::num(u.effectif)),
                        ("activities".into(), J::str(&u.activities)),
                        ("locations".into(), J::str(&u.locations)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push(("next_unit_id".into(), J::num(d.next_unit_id)));
    o.push((
        "risks".into(),
        J::Arr(
            d.risks
                .iter()
                .map(|r| {
                    J::Obj(vec![
                        ("id".into(), J::num(r.id)),
                        ("unit_id".into(), J::num(r.unit_id)),
                        ("family".into(), J::str(&r.family)),
                        ("title".into(), J::str(&r.title)),
                        ("situation".into(), J::str(&r.situation)),
                        ("frequency".into(), J::num(r.frequency)),
                        ("gravity".into(), J::num(r.gravity)),
                        ("sex_impact".into(), J::str(&r.sex_impact)),
                        ("existing".into(), J::str(&r.existing)),
                        ("prevention".into(), J::str(&r.prevention)),
                        ("residual_frequency".into(), J::num(r.residual_frequency)),
                        ("residual_gravity".into(), J::num(r.residual_gravity)),
                        ("owner".into(), J::str(&r.owner)),
                        ("deadline".into(), J::str(&r.deadline)),
                        ("status".into(), J::str(&r.status)),
                        ("c2p".into(), J::Bool(r.c2p)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push(("next_risk_id".into(), J::num(d.next_risk_id)));
    o.push((
        "actions".into(),
        J::Arr(
            d.actions
                .iter()
                .map(|a| {
                    J::Obj(vec![
                        ("id".into(), J::num(a.id)),
                        ("risk_id".into(), J::num(a.risk_id)),
                        ("measure".into(), J::str(&a.measure)),
                        ("kind".into(), J::str(&a.kind)),
                        ("owner".into(), J::str(&a.owner)),
                        ("deadline".into(), J::str(&a.deadline)),
                        ("budget".into(), J::str(&a.budget)),
                        ("indicator".into(), J::str(&a.indicator)),
                        ("status".into(), J::str(&a.status)),
                        ("conditions".into(), J::str(&a.conditions)),
                        ("resources".into(), J::str(&a.resources)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push(("next_action_id".into(), J::num(d.next_action_id)));
    o.push((
        "participation".into(),
        J::Obj(vec![
            ("workers_done".into(), J::Bool(d.participation.workers_done)),
            ("workers_date".into(), J::str(&d.participation.workers_date)),
            ("workers_method".into(), J::str(&d.participation.workers_method)),
            ("workers_people".into(), J::str(&d.participation.workers_people)),
        ]),
    ));
    o.push((
        "cse".into(),
        J::Obj(vec![
            ("exists".into(), J::Bool(d.cse.exists)),
            ("consulted".into(), J::Bool(d.cse.consulted)),
            ("date".into(), J::str(&d.cse.date)),
            ("notes".into(), J::str(&d.cse.notes)),
        ]),
    ));
    o.push((
        "spst".into(),
        J::Obj(vec![
            ("name".into(), J::str(&d.spst.name)),
            ("transmitted".into(), J::Bool(d.spst.transmitted)),
            ("date".into(), J::str(&d.spst.date)),
            ("notes".into(), J::str(&d.spst.notes)),
        ]),
    ));
    o.push((
        "access".into(),
        J::Obj(vec![
            ("poster".into(), J::Bool(d.access.poster)),
            ("location".into(), J::str(&d.access.location)),
            ("digital".into(), J::Bool(d.access.digital)),
            ("notes".into(), J::str(&d.access.notes)),
        ]),
    ));
    o.push((
        "c2p".into(),
        J::Obj(vec![
            ("exposed".into(), J::num(d.c2p.exposed)),
            ("proportion".into(), J::str(&d.c2p.proportion)),
            ("notes".into(), J::str(&d.c2p.notes)),
        ]),
    ));
    o.push(("sex_method".into(), J::str(&d.sex_method)));
    o.push((
        "principles".into(),
        J::Obj(
            d.principles
                .iter()
                .map(|p| {
                    (
                        p.key.clone(),
                        J::Obj(vec![
                            ("status".into(), J::str(&p.status)),
                            ("note".into(), J::str(&p.note)),
                        ]),
                    )
                })
                .collect(),
        ),
    ));
    o.push((
        "versions".into(),
        J::Arr(
            d.versions
                .iter()
                .map(|v| {
                    J::Obj(vec![
                        ("label".into(), J::str(&v.label)),
                        ("date".into(), J::str(&v.date)),
                        ("reason".into(), J::str(&v.reason)),
                        ("author".into(), J::str(&v.author)),
                        ("file".into(), J::str(&v.file)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push((
        "updates".into(),
        J::Arr(
            d.updates
                .iter()
                .map(|u| {
                    J::Obj(vec![
                        ("date".into(), J::str(&u.date)),
                        ("reason".into(), J::str(&u.reason)),
                        ("author".into(), J::str(&u.author)),
                        ("notes".into(), J::str(&u.notes)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push((
        "deposit".into(),
        J::Obj(vec![
            ("status".into(), J::str(&d.deposit.status)),
            ("date".into(), J::str(&d.deposit.date)),
            ("reference".into(), J::str(&d.deposit.reference)),
        ]),
    ));
    J::Obj(o)
}

fn objective_to_json(o: &Objective) -> J {
    let jm = |m: &Milestone| {
        J::Obj(vec![
            ("label".into(), J::str(&m.label)),
            ("date".into(), J::str(&m.date)),
            ("target".into(), J::str(&m.target)),
        ])
    };
    let jr = |r: &Review| {
        J::Obj(vec![
            ("date".into(), J::str(&r.date)),
            ("progress".into(), J::num(r.progress)),
            ("note".into(), J::str(&r.note)),
        ])
    };
    J::Obj(vec![
        ("id".into(), J::num(o.id)),
        ("title".into(), J::str(&o.title)),
        ("created".into(), J::str(&o.created)),
        ("owner".into(), J::str(&o.owner)),
        ("priority".into(), J::str(&o.priority)),
        ("status".into(), J::str(&o.status)),
        ("manual_progress".into(), J::num(o.manual_progress)),
        (
            "linked_risk".into(),
            o.linked_risk.map(J::num).unwrap_or(J::Null),
        ),
        (
            "linked_action".into(),
            o.linked_action.map(J::num).unwrap_or(J::Null),
        ),
        ("notes".into(), J::str(&o.notes)),
        (
            "s".into(),
            J::Obj(vec![
                ("result".into(), J::str(&o.s.result)),
                ("scope".into(), J::str(&o.s.scope)),
                ("audience".into(), J::str(&o.s.audience)),
                ("single".into(), J::Bool(o.s.single)),
            ]),
        ),
        (
            "m".into(),
            J::Obj(vec![
                ("indicator".into(), J::str(&o.m.indicator)),
                ("unit".into(), J::str(&o.m.unit)),
                ("baseline".into(), J::str(&o.m.baseline)),
                ("target".into(), J::str(&o.m.target)),
                ("current".into(), J::str(&o.m.current)),
                ("source".into(), J::str(&o.m.source)),
                ("frequency".into(), J::str(&o.m.frequency)),
            ]),
        ),
        (
            "a".into(),
            J::Obj(vec![
                ("obstacles".into(), J::str(&o.a.obstacles)),
                ("confidence".into(), J::num(o.a.confidence)),
                ("done_before".into(), J::Bool(o.a.done_before)),
                ("means_ready".into(), J::Bool(o.a.means_ready)),
                (
                    "milestones".into(),
                    J::Arr(o.a.milestones.iter().map(jm).collect()),
                ),
            ]),
        ),
        (
            "r".into(),
            J::Obj(vec![
                ("resources".into(), J::str(&o.r.resources)),
                ("people".into(), J::str(&o.r.people)),
                ("budget".into(), J::str(&o.r.budget)),
                ("time".into(), J::str(&o.r.time)),
                ("confirmed".into(), J::Bool(o.r.confirmed)),
            ]),
        ),
        (
            "t".into(),
            J::Obj(vec![
                ("start".into(), J::str(&o.t.start)),
                ("deadline".into(), J::str(&o.t.deadline)),
            ]),
        ),
        (
            "reviews".into(),
            J::Arr(o.reviews.iter().map(jr).collect()),
        ),
    ])
}

fn state_to_json(st: &State) -> J {
    let mut o = Vec::new();
    o.push(("version".into(), J::num(st.version)));
    o.push((
        "meta".into(),
        J::Obj(vec![
            ("entreprise".into(), J::str(&st.meta.entreprise)),
            ("activite".into(), J::str(&st.meta.activite)),
            ("etudiant".into(), J::str(&st.meta.etudiant)),
            ("date".into(), J::str(&st.meta.date)),
            ("scopes".into(), J::num(st.meta.scopes)),
            ("include_examples".into(), J::Bool(st.meta.include_examples)),
            ("effectif".into(), J::num(st.meta.effectif)),
            ("site".into(), J::str(&st.meta.site)),
            ("siret".into(), J::str(&st.meta.siret)),
            ("client".into(), J::str(&st.meta.client)),
        ]),
    ));
    o.push((
        "bilan".into(),
        J::Obj(vec![
            ("works".into(), J::str(&st.bilan.works)),
            ("improve".into(), J::str(&st.bilan.improve)),
            ("verify".into(), J::str(&st.bilan.verify)),
            ("proposals".into(), J::str(&st.bilan.proposals)),
        ]),
    ));
    o.push((
        "audit".into(),
        J::Arr(
            st.audit
                .iter()
                .map(|a| {
                    J::Obj(vec![
                        ("status".into(), J::str(&a.status)),
                        ("finding".into(), J::str(&a.finding)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push((
        "risks".into(),
        J::Arr(
            st.risks
                .iter()
                .map(|r| {
                    J::Obj(vec![
                        ("id".into(), J::num(r.id)),
                        ("category".into(), J::str(&r.category)),
                        ("title".into(), J::str(&r.title)),
                        ("situation".into(), J::str(&r.situation)),
                        ("frequency".into(), J::num(r.frequency)),
                        ("scenario".into(), J::str(&r.scenario)),
                        ("social".into(), J::num(r.social)),
                        ("economic".into(), J::num(r.economic)),
                        ("environmental".into(), J::num(r.environmental)),
                        ("control".into(), J::num(r.control)),
                        ("controls_text".into(), J::str(&r.controls_text)),
                        ("plan".into(), J::str(&r.plan)),
                        ("owner".into(), J::str(&r.owner)),
                        ("deadline".into(), J::str(&r.deadline)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push((
        "actions".into(),
        J::Arr(
            st.actions
                .iter()
                .map(|a| {
                    J::Obj(vec![
                        (
                            "question".into(),
                            a.question.clone().map(J::Str).unwrap_or(J::Null),
                        ),
                        ("text".into(), J::str(&a.text)),
                        ("owner".into(), J::str(&a.owner)),
                        ("deadline".into(), J::str(&a.deadline)),
                        ("progress".into(), J::str(&a.progress)),
                    ])
                })
                .collect(),
        ),
    ));
    o.push(("next_risk_id".into(), J::num(st.next_risk_id)));
    o.push(("duerp".into(), duerp_to_json(&st.duerp)));
    o.push((
        "objectives".into(),
        J::Arr(st.objectives.iter().map(objective_to_json).collect()),
    ));
    o.push(("eatonnement".into(), doc_to_json(&st.rapport)));
    o.push(("opportunite".into(), doc_to_json(&st.note)));
    J::Obj(o)
}

fn dossier_to_json(d: &Dossier) -> J {
    J::Obj(vec![
        ("id".into(), J::str(&d.id)),
        ("name".into(), J::str(&d.name)),
        ("kind".into(), J::str(&d.kind)),
        ("client".into(), J::str(&d.client)),
        ("entity".into(), J::str(&d.entity)),
        ("code".into(), J::str(&d.code)),
        ("sector".into(), J::str(&d.sector)),
        ("effectif".into(), J::num(d.effectif)),
        ("site".into(), J::str(&d.site)),
        ("owner".into(), J::str(&d.owner)),
        ("created".into(), J::str(&d.created)),
        ("updated".into(), J::str(&d.updated)),
        ("archived".into(), J::Bool(d.archived)),
        ("sample".into(), J::Bool(d.sample)),
        ("entity_id".into(), J::str(&d.entity_id)),
        ("entity_name".into(), J::str(&d.entity_name)),
        ("diagnostic_label".into(), J::str(&d.diagnostic_label)),
        ("diagnostic_date".into(), J::str(&d.diagnostic_date)),
        (
            "previous_id".into(),
            d.previous_id.clone().map(J::Str).unwrap_or(J::Null),
        ),
        ("diagnostic_number".into(), J::num(d.diagnostic_number)),
        ("state".into(), state_to_json(&d.state)),
    ])
}

pub fn workspace_to_json(ws: &Workspace) -> J {
    J::Obj(vec![
        ("version".into(), J::num(ws.version)),
        ("active".into(), J::str(&ws.active)),
        (
            "dossiers".into(),
            J::Arr(ws.dossiers.iter().map(dossier_to_json).collect()),
        ),
        (
            "kanban".into(),
            J::Obj(vec![
                ("todo".into(), J::str(ws.kanban.label(0))),
                ("doing".into(), J::str(ws.kanban.label(1))),
                ("done".into(), J::str(ws.kanban.label(2))),
            ]),
        ),
    ])
}

// ------------------------------------------------------------------ demo workspace

pub fn empty_state(questions: &[Question], action_slots: usize) -> State {
    State {
        version: 1,
        meta: Meta {
            date: date::today_fr(),
            scopes: 15,
            include_examples: true,
            ..Default::default()
        },
        audit: questions
            .iter()
            .map(|_| AuditEntry {
                status: "Non évalué".into(),
                finding: String::new(),
            })
            .collect(),
        actions: (0..action_slots)
            .map(|_| Action {
                progress: "À faire".into(),
                ..Default::default()
            })
            .collect(),
        next_risk_id: 1,
        duerp: default_duerp(),
        rapport: Doc::new_rapport(),
        note: Doc::new_note(),
        ..Default::default()
    }
}

pub fn default_duerp() -> Duerp {
    Duerp {
        version: 1,
        method: "Fréquence d'exposition × gravité (1 à 5), puis criticité de 1 à 25. La gravité tient compte du potentiel d'aggravation.".into(),
        last_update: date::today_fr(),
        principles: vec![
            ("eviter", "Éviter les risques"),
            ("evaluer", "Évaluer les risques qui ne peuvent pas être évités"),
            ("source", "Combattre les risques à la source"),
            ("adapter", "Adapter le travail à l'homme"),
            ("technique", "Tenir compte de l'évolution de la technique"),
            ("remplacer", "Remplacer ce qui est dangereux"),
            ("planifier", "Planifier la prévention"),
            ("collectif", "Prioriser la protection collective"),
            ("instructions", "Donner les instructions appropriées"),
        ]
        .iter()
        .map(|(k, _)| Principle {
            key: k.to_string(),
            status: "Non examiné".into(),
            note: String::new(),
        })
        .collect(),
        deposit: Deposit {
            status: "En attente du portail".into(),
            ..Default::default()
        },
        next_unit_id: 1,
        next_risk_id: 1,
        next_action_id: 1,
        ..Default::default()
    }
}

pub fn demo_workspace(questions: &[Question], action_slots: usize) -> Workspace {
    // The seed file carries the four demonstration dossiers, three SMART
    // objectives and the bakery DUERP example. It is the same sample content
    // as the previous edition, kept so the person sees every screen populated.
    let root = json::parse(SEED_JSON).expect("seed workspace");
    let mut ws = workspace_from_json(&root, questions, action_slots);
    if ws.dossiers.is_empty() {
        ws.dossiers.push(new_dossier(
            "Boulangerie Martin",
            "entreprise",
            questions,
            action_slots,
        ));
        ws.active = ws.dossiers[0].id.clone();
    }
    ws
}

pub fn new_dossier(name: &str, kind: &str, questions: &[Question], action_slots: usize) -> Dossier {
    let id = format!("dos-{}", js_random_id());
    let entity_id = format!("ent-{}", js_random_id());
    let today = date::today_fr();
    let mut state = empty_state(questions, action_slots);
    state.meta.entreprise = name.to_string();
    state.meta.client = name.to_string();
    state.meta.site = String::new();
    state.meta.date = today.clone();
    state.meta.scopes = 15;
    state.duerp = default_duerp();
    Dossier {
        id,
        name: name.to_string(),
        kind: kind.to_string(),
        client: name.to_string(),
        entity: String::new(),
        code: String::new(),
        sector: String::new(),
        effectif: 0,
        site: String::new(),
        owner: String::new(),
        created: today.clone(),
        updated: today.clone(),
        archived: false,
        sample: false,
        entity_id,
        entity_name: name.to_string(),
        diagnostic_label: format!("Diagnostic {}", date::today().y),
        diagnostic_date: date::format_iso(date::today()),
        previous_id: None,
        diagnostic_number: 1,
        state,
    }
}

pub fn js_random_id() -> String {
    use web_time::{SystemTime, UNIX_EPOCH};
    let n = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    format!("{:x}", n & 0xffff_ffff)
}

#[cfg(test)]
mod kanban_tests {
    use super::*;

    #[test]
    fn kanban_labels_are_saved_and_restored() {
        let mut ws = Workspace::default();
        ws.kanban.set_label(1, "En traitement");
        let text = json::write(&workspace_to_json(&ws), true);
        let root = json::parse(&text).expect("workspace JSON");
        let back = map_kanban(root.get("kanban"));
        assert_eq!(back.label(0), "À faire");
        assert_eq!(back.label(1), "En traitement");
        assert_eq!(back.label(2), "Réalisée");
    }

    #[test]
    fn kanban_refuses_empty_labels_and_can_reset() {
        let mut k = Kanban::default();
        k.set_label(0, "   ");
        assert_eq!(k.label(0), "À faire");
        k.set_label(0, "Backlog");
        assert_eq!(k.label(0), "Backlog");
        k.reset();
        assert_eq!(k.label(0), "À faire");
    }
}
