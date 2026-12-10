//! PGI Plus ecosystem layer.
//!
//! Risk Plus is one module of a suite (Compta Plus, Gestion Plus, Projet Plus,
//! Risk Plus, RH Plus, Learning Plus, GED&ON Plus). The suite has no server:
//! modules share a folder and each publishes one versioned JSON file there.
//! Risk Plus writes `pgi_plus_risk.json` and reads every other
//! `pgi_plus_*.json` file. Nothing is sent over the network.

use crate::data::{self, Workspace};
use crate::date;
use crate::json::{self, J};
use crate::model::{self, Tone};
use std::path::{Path, PathBuf};
use web_time::{SystemTime, UNIX_EPOCH};

pub const SCHEMA: &str = "pgi-plus/1";
pub const SCHEMA_VERSION: i64 = 1;
pub const RISK_FILE: &str = "pgi_plus_risk.json";
pub const CONFIG_FILE: &str = "risk_plus_pgi.json";
pub const SUITE_NAME: &str = "PGI Plus";
pub const PRODUCER: &str = "risk-plus";
pub const PRODUCER_VERSION: &str = "3.2.0";
pub const JOURNAL_LIMIT: usize = 8;
pub const SHARED_FOLDER: &str = "PGI Plus";

/// The six object families Risk Plus can publish. The identifiers are stable:
/// the other modules read them from the exchange contract.
pub const OBJECT_KEYS: [&str; 6] = [
    "diagnostic",
    "risks",
    "actions",
    "objectives",
    "documents",
    "duerp",
];

pub fn object_label(key: &str) -> &'static str {
    match key {
        "diagnostic" => "Diagnostic qualité",
        "risks" => "Risques",
        "actions" => "Plan d'actions",
        "objectives" => "Objectifs SMART",
        "documents" => "Documents",
        "duerp" => "DUERP",
        _ => "Objets",
    }
}

pub fn object_monogram(key: &str) -> &'static str {
    match key {
        "diagnostic" => "DQ",
        "risks" => "AR",
        "actions" => "PA",
        "objectives" => "OS",
        "documents" => "DC",
        "duerp" => "DU",
        _ => "··",
    }
}

pub fn object_tone(key: &str) -> Tone {
    match key {
        "diagnostic" => Tone::Blue,
        "risks" => Tone::Peach,
        "actions" => Tone::Green,
        "objectives" => Tone::Violet,
        "documents" => Tone::Rose,
        "duerp" => Tone::Green,
        _ => Tone::Neutral,
    }
}

// ------------------------------------------------------------------ modules

#[derive(Clone, Copy)]
pub struct ModuleDef {
    pub key: &'static str,
    pub name: &'static str,
    pub role: &'static str,
    pub monogram: &'static str,
    pub tone: Tone,
    /// Executable names looked for beside Risk Plus and in the usual install
    /// folders. The list is data, so a new edition only adds a name.
    pub executables: &'static [&'static str],
    /// Objects this module owns for the rest of the suite.
    pub provides: &'static [&'static str],
    /// Objects it can consume from Risk Plus.
    pub consumes: &'static [&'static str],
    pub own: bool,
}

pub const MODULES: [ModuleDef; 7] = [
    ModuleDef {
        key: "compta",
        name: "Compta Plus",
        role: "Comptabilité générale, auxiliaire et FEC",
        monogram: "CP",
        tone: Tone::Blue,
        executables: &["compta-plus.exe", "comptaplus.exe", "compta_plus.exe"],
        provides: &["Comptes", "Écritures", "FEC"],
        consumes: &["Actions", "Coûts"],
        own: false,
    },
    ModuleDef {
        key: "gestion",
        name: "Gestion Plus",
        role: "Ventes, achats, facturation et tiers",
        monogram: "GP",
        tone: Tone::Amber,
        executables: &["gestion-plus.exe", "gestionplus.exe", "gestion_plus.exe"],
        provides: &["Clients", "Fournisseurs", "Factures"],
        consumes: &["Risques clients", "Actions commerciales"],
        own: false,
    },
    ModuleDef {
        key: "projet",
        name: "Projet Plus",
        role: "Projets, jalons, ressources et planning",
        monogram: "PP",
        tone: Tone::Green,
        executables: &["projet-plus.exe", "projetplus.exe", "projet_plus.exe"],
        provides: &["Projets", "Jalons", "Ressources"],
        consumes: &["Actions", "Objectifs", "Échéances"],
        own: false,
    },
    ModuleDef {
        key: "risk",
        name: "Risk Plus",
        role: "Diagnostic qualité, risques et DUERP",
        monogram: "R+",
        tone: Tone::Peach,
        executables: &["risk-plus.exe", "riskplus.exe"],
        provides: &["Diagnostic", "Risques", "DUERP", "Actions"],
        consumes: &["Projets", "Documents", "Formations", "Effectifs"],
        own: true,
    },
    ModuleDef {
        key: "rh",
        name: "RH Plus",
        role: "Effectifs, unités de travail et compétences",
        monogram: "RH",
        tone: Tone::Violet,
        executables: &["rh-plus.exe", "rhplus.exe", "rh_plus.exe"],
        provides: &["Effectifs", "Unités", "Compétences"],
        consumes: &["Risques professionnels", "DUERP", "Actions"],
        own: false,
    },
    ModuleDef {
        key: "learning",
        name: "Learning Plus",
        role: "Formations, parcours et preuves de compétence",
        monogram: "LP",
        tone: Tone::Rose,
        executables: &["learning-plus.exe", "learningplus.exe", "learning_plus.exe"],
        provides: &["Formations", "Parcours", "Preuves"],
        consumes: &["Objectifs", "Compétences", "Actions"],
        own: false,
    },
    ModuleDef {
        key: "ged",
        name: "GED&ON Plus",
        role: "Documents, versions et preuves",
        monogram: "GO",
        tone: Tone::Green,
        executables: &["gedon-plus.exe", "ged-on-plus.exe", "gedonplus.exe", "ged_plus.exe"],
        provides: &["Documents", "Versions", "Preuves"],
        consumes: &["Rapports", "Notes", "DUERP"],
        own: false,
    },
];

pub fn module(key: &str) -> Option<&'static ModuleDef> {
    MODULES.iter().find(|m| m.key == key)
}

pub fn own_module() -> &'static ModuleDef {
    &MODULES[3]
}

// ------------------------------------------------------------------ config

#[derive(Clone, Debug, PartialEq)]
pub struct Link {
    pub key: String,
    pub path: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    pub at: String,
    pub action: String,
    pub detail: String,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Config {
    pub workspace_id: String,
    pub shared_dir: String,
    pub auto_publish: bool,
    pub publish: Vec<String>,
    pub links: Vec<Link>,
    pub journal: Vec<Entry>,
}

impl Config {
    pub fn fresh(save_path: &str) -> Config {
        Config {
            workspace_id: new_workspace_id(),
            shared_dir: default_shared_dir(save_path).display().to_string(),
            auto_publish: true,
            publish: OBJECT_KEYS.iter().map(|k| k.to_string()).collect(),
            links: Vec::new(),
            journal: Vec::new(),
        }
    }

    pub fn load(save_path: &str) -> Config {
        let text = std::fs::read_to_string(config_path(save_path)).unwrap_or_default();
        match json::parse(&text) {
            Ok(root) if root.has("workspace_id") => config_from_json(&root, save_path),
            _ => Config::fresh(save_path),
        }
    }

    pub fn save(&self, save_path: &str) -> Result<PathBuf, String> {
        let path = config_path(save_path);
        if let Some(dir) = path.parent() {
            std::fs::create_dir_all(dir).map_err(|e| e.to_string())?;
        }
        std::fs::write(&path, json::write(&config_to_json(self), true))
            .map_err(|e| format!("{} : {e}", path.display()))?;
        Ok(path)
    }

    pub fn publishes(&self, key: &str) -> bool {
        self.publish.iter().any(|k| k == key)
    }

    pub fn toggle(&mut self, key: &str) {
        if let Some(i) = self.publish.iter().position(|k| k == key) {
            self.publish.remove(i);
        } else {
            self.publish.push(key.to_string());
        }
        // Keep the canonical order, so the JSON file is stable between runs.
        self.publish.sort_by_key(|k| {
            OBJECT_KEYS
                .iter()
                .position(|o| o == k)
                .unwrap_or(OBJECT_KEYS.len())
        });
    }

    pub fn link(&self, key: &str) -> Option<&str> {
        self.links
            .iter()
            .find(|l| l.key == key && !l.path.trim().is_empty())
            .map(|l| l.path.trim())
    }

    pub fn set_link(&mut self, key: &str, path: &str) {
        let path = path.trim().to_string();
        if let Some(link) = self.links.iter_mut().find(|l| l.key == key) {
            link.path = path;
        } else {
            self.links.push(Link {
                key: key.to_string(),
                path,
            });
        }
    }

    pub fn note(&mut self, action: &str, detail: &str) {
        self.journal.insert(
            0,
            Entry {
                at: stamp(),
                action: action.to_string(),
                detail: detail.to_string(),
            },
        );
        self.journal.truncate(JOURNAL_LIMIT);
    }
}

pub fn config_path(save_path: &str) -> PathBuf {
    Path::new(save_path).with_file_name(CONFIG_FILE)
}

pub fn default_shared_dir(save_path: &str) -> PathBuf {
    Path::new(save_path)
        .parent()
        .unwrap_or_else(|| Path::new("."))
        .join(SHARED_FOLDER)
}

pub fn config_to_json(cfg: &Config) -> J {
    J::Obj(vec![
        ("version".into(), J::num(1.0)),
        ("workspace_id".into(), J::str(&cfg.workspace_id)),
        ("shared_dir".into(), J::str(&cfg.shared_dir)),
        ("auto_publish".into(), J::Bool(cfg.auto_publish)),
        (
            "publish".into(),
            J::Arr(cfg.publish.iter().map(|k| J::str(k)).collect()),
        ),
        (
            "links".into(),
            J::Arr(
                cfg.links
                    .iter()
                    .map(|l| {
                        J::Obj(vec![
                            ("key".into(), J::str(&l.key)),
                            ("path".into(), J::str(&l.path)),
                        ])
                    })
                    .collect(),
            ),
        ),
        (
            "journal".into(),
            J::Arr(
                cfg.journal
                    .iter()
                    .map(|e| {
                        J::Obj(vec![
                            ("at".into(), J::str(&e.at)),
                            ("action".into(), J::str(&e.action)),
                            ("detail".into(), J::str(&e.detail)),
                        ])
                    })
                    .collect(),
            ),
        ),
    ])
}

pub fn config_from_json(root: &J, save_path: &str) -> Config {
    let mut cfg = Config::fresh(save_path);
    if !root.s("workspace_id").is_empty() {
        cfg.workspace_id = root.s("workspace_id");
    }
    if !root.s("shared_dir").is_empty() {
        cfg.shared_dir = root.s("shared_dir");
    }
    cfg.auto_publish = root.b_or("auto_publish", true);
    if root.has("publish") {
        cfg.publish = root
            .arr("publish")
            .iter()
            .map(|v| v.as_str().to_string())
            .filter(|k| OBJECT_KEYS.contains(&k.as_str()))
            .collect();
    }
    cfg.links = root
        .arr("links")
        .iter()
        .filter_map(|l| {
            let key = l.s("key");
            if key.is_empty() {
                None
            } else {
                Some(Link {
                    key,
                    path: l.s("path"),
                })
            }
        })
        .collect();
    cfg.journal = root
        .arr("journal")
        .iter()
        .take(JOURNAL_LIMIT)
        .map(|e| Entry {
            at: e.s("at"),
            action: e.s("action"),
            detail: e.s("detail"),
        })
        .collect();
    cfg
}

pub fn new_workspace_id() -> String {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos() as u64)
        .unwrap_or(1);
    #[cfg(not(target_arch = "wasm32"))]
    let pid = std::process::id() as u64;
    #[cfg(target_arch = "wasm32")]
    let pid = 0;
    format!("pgi-{:08x}", (nanos ^ (pid << 17)) as u32)
}

pub fn stamp() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let d = date::today();
    let h = (secs % 86_400) / 3_600;
    let m = (secs % 3_600) / 60;
    format!("{} {:02}:{:02}", date::format_iso(d), h, m)
}

// ------------------------------------------------------------------ snapshot

#[derive(Clone, Debug, Default)]
pub struct Counts {
    pub questions: i64,
    pub evaluated: i64,
    pub planned: i64,
    pub risks: i64,
    pub priority_risks: i64,
    pub actions: i64,
    pub open_actions: i64,
    pub objectives: i64,
    pub documents: i64,
    pub duerp_risks: i64,
    pub duerp_units: i64,
}

impl Counts {
    pub fn published(&self, key: &str) -> i64 {
        match key {
            "diagnostic" => 1,
            "risks" => self.risks,
            "actions" => self.actions,
            "objectives" => self.objectives,
            "documents" => self.documents,
            "duerp" => self.duerp_risks,
            _ => 0,
        }
    }
}

pub fn counts(ws: &Workspace, reference: &data::Reference) -> Counts {
    let idx = model::active_index(ws);
    let st = &ws.dossiers[idx].state;
    let m = model::compute_metrics(st, &reference.questions, &reference.statuses);
    let mut documents = 0;
    if model::doc_word_count(&st.rapport, model::DocKind::Rapport) > 0 {
        documents += 1;
    }
    if model::doc_word_count(&st.note, model::DocKind::Note) > 0 {
        documents += 1;
    }
    Counts {
        questions: reference.questions.len() as i64,
        evaluated: m.evaluated as i64,
        planned: m.planned as i64,
        risks: st.risks.len() as i64,
        priority_risks: m.priority_indices.len() as i64,
        actions: st.actions.len() as i64,
        open_actions: st
            .actions
            .iter()
            .filter(|a| a.progress != "Réalisée")
            .count() as i64,
        objectives: st.objectives.len() as i64,
        documents,
        duerp_risks: st.duerp.risks.len() as i64,
        duerp_units: st.duerp.units.len() as i64,
    }
}

fn object_exists(cfg: &Config, key: &str) -> bool {
    cfg.publishes(key)
}

// ------------------------------------------------------------------ exchange

pub fn exchange_json(ws: &Workspace, cfg: &Config, reference: &data::Reference) -> J {
    let idx = model::active_index(ws);
    let d = &ws.dossiers[idx];
    let st = &d.state;
    let m = model::compute_metrics(st, &reference.questions, &reference.statuses);
    let c = counts(ws, reference);
    let org_name = if !d.entity_name.trim().is_empty() {
        d.entity_name.clone()
    } else if !st.meta.entreprise.trim().is_empty() {
        st.meta.entreprise.clone()
    } else {
        d.name.clone()
    };
    let site = if !d.site.trim().is_empty() {
        d.site.clone()
    } else {
        st.meta.site.clone()
    };
    let owner = if !d.owner.trim().is_empty() {
        d.owner.clone()
    } else {
        st.meta.etudiant.clone()
    };
    let effectif = if d.effectif > 0 {
        d.effectif
    } else {
        st.meta.effectif
    };

    let diagnostic = J::Obj(vec![
        ("id".into(), J::str(&d.id)),
        ("label".into(), J::str(&d.diagnostic_label)),
        ("date".into(), J::str(&d.diagnostic_date)),
        ("progress".into(), J::num(m.progress.unwrap_or(0.0))),
        ("evaluated".into(), J::num(m.evaluated as i64)),
        ("planned".into(), J::num(m.planned as i64)),
        ("conformity".into(), J::num(m.conformity.unwrap_or(0.0))),
        ("non_conformities".into(), J::num(model::nc_total(&m) as i64)),
        ("scopes".into(), J::num(st.meta.scopes)),
    ]);

    let risks = if object_exists(cfg, "risks") {
        J::Arr(
            st.risks
                .iter()
                .map(|r| {
                    J::Obj(vec![
                        ("id".into(), J::num(r.id)),
                        (
                            "reference".into(),
                            J::str(
                                model::risk_rank(st, r.id)
                                    .map(model::risk_ref)
                                    .unwrap_or_else(|| format!("R{:02}", r.id)),
                            ),
                        ),
                        ("title".into(), J::str(&r.title)),
                        ("category".into(), J::str(&r.category)),
                        (
                            "gravity".into(),
                            J::num(model::risk_gravity(r).unwrap_or(0)),
                        ),
                        (
                            "criticality".into(),
                            J::num(model::risk_criticality(r).unwrap_or(0)),
                        ),
                        (
                            "priority".into(),
                            J::num(model::risk_priority(r).unwrap_or(0.0)),
                        ),
                        ("control".into(), J::num(r.control)),
                        ("owner".into(), J::str(&r.owner)),
                        ("deadline".into(), J::str(&r.deadline)),
                    ])
                })
                .collect(),
        )
    } else {
        J::Arr(Vec::new())
    };

    let actions = if object_exists(cfg, "actions") {
        J::Arr(
            st.actions
                .iter()
                .enumerate()
                .map(|(i, a)| {
                    J::Obj(vec![
                        ("id".into(), J::str(format!("A{:02}", i + 1))),
                        ("text".into(), J::str(&a.text)),
                        ("owner".into(), J::str(&a.owner)),
                        ("deadline".into(), J::str(&a.deadline)),
                        ("status".into(), J::str(&a.progress)),
                        (
                            "question".into(),
                            J::str(a.question.clone().unwrap_or_default()),
                        ),
                    ])
                })
                .collect(),
        )
    } else {
        J::Arr(Vec::new())
    };

    let objectives = if object_exists(cfg, "objectives") {
        J::Arr(
            st.objectives
                .iter()
                .map(|o| {
                    J::Obj(vec![
                        ("id".into(), J::num(o.id)),
                        ("title".into(), J::str(&o.title)),
                        ("owner".into(), J::str(&o.owner)),
                        ("status".into(), J::str(&o.status)),
                        ("progress".into(), J::num(model::objective_progress(o))),
                        ("deadline".into(), J::str(&o.t.deadline)),
                    ])
                })
                .collect(),
        )
    } else {
        J::Arr(Vec::new())
    };

    let documents = if object_exists(cfg, "documents") {
        let mut rows = Vec::new();
        for (kind, doc, label) in [
            (
                model::DocKind::Rapport,
                &st.rapport,
                "Rapport d'étonnement",
            ),
            (model::DocKind::Note, &st.note, "Note d'opportunité"),
        ] {
            let words = model::doc_word_count(doc, kind);
            if words == 0 {
                continue;
            }
            let (done, total) = model::doc_completeness(
                kind,
                doc,
                st,
                &reference.questions,
            );
            rows.push(J::Obj(vec![
                ("kind".into(), J::str(match kind {
                    model::DocKind::Rapport => "rapport",
                    model::DocKind::Note => "note",
                })),
                ("label".into(), J::str(label)),
                ("title".into(), J::str(&doc.title)),
                ("words".into(), J::num(words as i64)),
                ("criteria_done".into(), J::num(done as i64)),
                ("criteria_total".into(), J::num(total as i64)),
                ("date".into(), J::str(&doc.date)),
            ]));
        }
        J::Arr(rows)
    } else {
        J::Arr(Vec::new())
    };

    let duerp = if object_exists(cfg, "duerp") {
        J::Arr(
            st.duerp
                .risks
                .iter()
                .map(|r| {
                    let unit = st
                        .duerp
                        .units
                        .iter()
                        .find(|u| u.id == r.unit_id)
                        .map(|u| u.name.clone())
                        .unwrap_or_default();
                    J::Obj(vec![
                        ("id".into(), J::num(r.id)),
                        ("unit".into(), J::str(unit)),
                        ("family".into(), J::str(&r.family)),
                        ("title".into(), J::str(&r.title)),
                        ("frequency".into(), J::num(r.frequency)),
                        ("gravity".into(), J::num(r.gravity)),
                        (
                            "criticality".into(),
                            J::num(r.frequency * r.gravity),
                        ),
                        ("owner".into(), J::str(&r.owner)),
                        ("deadline".into(), J::str(&r.deadline)),
                        ("status".into(), J::str(&r.status)),
                    ])
                })
                .collect(),
        )
    } else {
        J::Arr(Vec::new())
    };

    let modules = J::Obj(
        MODULES
            .iter()
            .map(|m| {
                let (status, _) = status(cfg, m);
                (
                    m.key.to_string(),
                    J::Obj(vec![
                        ("name".into(), J::str(m.name)),
                        ("role".into(), J::str(m.role)),
                        ("status".into(), J::str(status)),
                        (
                            "provides".into(),
                            J::Arr(m.provides.iter().map(|s| J::str(*s)).collect()),
                        ),
                        (
                            "consumes".into(),
                            J::Arr(m.consumes.iter().map(|s| J::str(*s)).collect()),
                        ),
                        (
                            "exchange_file".into(),
                            J::str(format!("pgi_plus_{}.json", m.key)),
                        ),
                    ]),
                )
            })
            .collect(),
    );

    J::Obj(vec![
        ("schema".into(), J::str(SCHEMA)),
        ("schema_version".into(), J::num(SCHEMA_VERSION)),
        ("module".into(), J::str("risk")),
        ("module_name".into(), J::str("Risk Plus")),
        ("producer".into(), J::str(PRODUCER)),
        ("producer_version".into(), J::str(PRODUCER_VERSION)),
        ("generated_at".into(), J::str(stamp())),
        (
            "workspace".into(),
            J::Obj(vec![
                ("id".into(), J::str(&cfg.workspace_id)),
                ("name".into(), J::str(&d.name)),
                ("dossier_id".into(), J::str(&d.id)),
                ("active".into(), J::Bool(true)),
            ]),
        ),
        (
            "organization".into(),
            J::Obj(vec![
                ("name".into(), J::str(org_name)),
                ("site".into(), J::str(site)),
                ("sector".into(), J::str(&d.sector)),
                ("effectif".into(), J::num(effectif)),
                ("owner".into(), J::str(owner)),
                ("kind".into(), J::str(&d.kind)),
                ("diagnostic_date".into(), J::str(&d.diagnostic_date)),
            ]),
        ),
        ("diagnostic".into(), diagnostic.clone()),
        (
            "counts".into(),
            J::Obj(vec![
                ("questions".into(), J::num(c.questions)),
                ("evaluated".into(), J::num(c.evaluated)),
                ("planned".into(), J::num(c.planned)),
                ("risks".into(), J::num(c.risks)),
                ("priority_risks".into(), J::num(c.priority_risks)),
                ("actions".into(), J::num(c.actions)),
                ("open_actions".into(), J::num(c.open_actions)),
                ("objectives".into(), J::num(c.objectives)),
                ("documents".into(), J::num(c.documents)),
                ("duerp_risks".into(), J::num(c.duerp_risks)),
                ("duerp_units".into(), J::num(c.duerp_units)),
            ]),
        ),
        (
            "objects".into(),
            J::Obj(vec![
                (
                    "diagnostic".into(),
                    if object_exists(cfg, "diagnostic") {
                        J::Arr(vec![diagnostic.clone()])
                    } else {
                        J::Arr(Vec::new())
                    },
                ),
                ("risks".into(), risks),
                ("actions".into(), actions),
                ("objectives".into(), objectives),
                ("documents".into(), documents),
                ("duerp".into(), duerp),
            ]),
        ),
        ("modules".into(), modules),
        ("contract".into(), contract_json()),
    ])
}

fn contract_json() -> J {
    J::Obj(vec![
        ("folder".into(), J::str(SHARED_FOLDER)),
        ("file_per_module".into(), J::Bool(true)),
        ("format".into(), J::str("JSON UTF-8")),
        (
            "files".into(),
            J::Arr(vec![
                J::str(RISK_FILE),
                J::str("pgi_plus_compta.json"),
                J::str("pgi_plus_gestion.json"),
                J::str("pgi_plus_projet.json"),
                J::str("pgi_plus_rh.json"),
                J::str("pgi_plus_learning.json"),
                J::str("pgi_plus_ged.json"),
            ]),
        ),
        ("identity_key".into(), J::str("organization.name")),
        ("date_key".into(), J::str("diagnostic.date")),
        (
            "launch_arguments".into(),
            J::Arr(vec![
                J::str("--pgi-dossier <dossier_id>"),
                J::str("--pgi-shared <shared_folder>"),
            ]),
        ),
    ])
}

pub fn publish(ws: &Workspace, cfg: &Config, reference: &data::Reference) -> Result<PathBuf, String> {
    let dir = expanded(&cfg.shared_dir);
    if dir.as_os_str().is_empty() {
        return Err("Aucun dossier partagé n'est configuré.".to_string());
    }
    std::fs::create_dir_all(&dir)
        .map_err(|e| format!("Impossible de créer {} : {e}", dir.display()))?;
    let path = dir.join(RISK_FILE);
    let text = json::write(&exchange_json(ws, cfg, reference), true);
    std::fs::write(&path, &text).map_err(|e| format!("Écriture impossible : {e}"))?;
    Ok(path)
}

// ------------------------------------------------------------------ incoming

#[derive(Clone, Debug, PartialEq)]
pub struct Incoming {
    pub key: String,
    pub name: String,
    pub producer: String,
    pub generated_at: String,
    pub organization: String,
    pub counts: Vec<(String, i64)>,
    pub path: String,
}

pub fn incoming(cfg: &Config) -> Vec<Incoming> {
    let dir = expanded(&cfg.shared_dir);
    let Ok(entries) = std::fs::read_dir(&dir) else {
        return Vec::new();
    };
    let mut paths: Vec<PathBuf> = entries
        .flatten()
        .map(|e| e.path())
        .filter(|p| {
            p.file_name()
                .and_then(|n| n.to_str())
                .map(|n| {
                    n.starts_with("pgi_plus_")
                        && n.ends_with(".json")
                        && n != RISK_FILE
                })
                .unwrap_or(false)
        })
        .collect();
    paths.sort();
    let mut out = Vec::new();
    for path in paths {
        let Ok(text) = std::fs::read_to_string(&path) else {
            continue;
        };
        let Ok(root) = json::parse(&text) else {
            continue;
        };
        out.extend(incoming_from_json(&root, &path.display().to_string()));
    }
    out
}

pub fn incoming_from_json(root: &J, path: &str) -> Vec<Incoming> {
    if root.has("module") {
        return incoming_from_module(root, path).into_iter().collect();
    }
    let mut out = Vec::new();
    for (key, value) in root.get("modules").as_obj() {
        if key == "risk" {
            continue;
        }
        let mut section = value.clone();
        section.set("module", J::str(key));
        if let Some(item) = incoming_from_module(&section, path) {
            out.push(item);
        }
    }
    out
}

fn incoming_from_module(root: &J, path: &str) -> Option<Incoming> {
    let key = root.s("module");
    if key.is_empty() || key == "risk" {
        return None;
    }
    let def = module(&key);
    let mut counts: Vec<(String, i64)> = root
        .get("counts")
        .as_obj()
        .iter()
        .filter(|(_, v)| matches!(v, J::Num(_)))
        .map(|(k, v)| (label_count(k), v.as_i64()))
        .collect();
    if counts.is_empty() {
        for (k, v) in root.get("objects").as_obj() {
            let n = match v {
                J::Arr(a) => a.len() as i64,
                J::Obj(o) => o.len() as i64,
                _ => 0,
            };
            if n > 0 {
                counts.push((label_count(k), n));
            }
        }
    }
    Some(Incoming {
        key: key.clone(),
        name: def
            .map(|d| d.name.to_string())
            .unwrap_or_else(|| root.s_or("module_name", &key)),
        producer: root.s("producer"),
        generated_at: root.s("generated_at"),
        organization: root
            .get("organization")
            .s_or("name", &root.get("workspace").s("name")),
        counts,
        path: path.to_string(),
    })
}

fn label_count(key: &str) -> String {
    match key {
        "questions" => "questions".into(),
        "evaluated" => "évaluées".into(),
        "planned" => "prévues".into(),
        "risks" => "risques".into(),
        "priority_risks" => "prioritaires".into(),
        "actions" => "actions".into(),
        "open_actions" => "actions ouvertes".into(),
        "objectives" => "objectifs".into(),
        "documents" => "documents".into(),
        "duerp_risks" => "risques DUERP".into(),
        "duerp_units" => "unités".into(),
        "projects" | "projets" => "projets".into(),
        "milestones" | "jalons" => "jalons".into(),
        "employees" | "effectifs" => "effectifs".into(),
        "trainings" | "formations" => "formations".into(),
        "invoices" | "factures" => "factures".into(),
        "clients" | "customers" => "clients".into(),
        "work_units" => "unités de travail".into(),
        "skills" => "compétences".into(),
        "open_tasks" => "tâches ouvertes".into(),
        other => other.replace('_', " "),
    }
}

// ------------------------------------------------------------------ detection

pub fn expanded(path: &str) -> PathBuf {
    let mut text = path.trim().to_string();
    for var in ["LOCALAPPDATA", "APPDATA", "PROGRAMFILES", "PROGRAMDATA", "USERPROFILE"] {
        let needle = format!("%{var}%");
        if text.to_uppercase().contains(&needle) {
            if let Ok(value) = std::env::var(var) {
                text = text.replace(&needle, &value);
            }
        }
    }
    PathBuf::from(text)
}

fn search_dirs(cfg: &Config) -> Vec<PathBuf> {
    let mut dirs = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            dirs.push(parent.to_path_buf());
            if let Some(up) = parent.parent() {
                dirs.push(up.to_path_buf());
            }
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        dirs.push(cwd);
    }
    for var in ["PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA", "PROGRAMDATA"] {
        if let Ok(base) = std::env::var(var) {
            let base = PathBuf::from(base);
            dirs.push(base.join(SHARED_FOLDER));
            if var == "LOCALAPPDATA" {
                dirs.push(base.join("Programs").join(SHARED_FOLDER));
            }
        }
    }
    let shared = expanded(&cfg.shared_dir);
    if let Some(parent) = shared.parent() {
        dirs.push(parent.to_path_buf());
    }
    dirs.push(shared);
    dirs.sort();
    dirs.dedup();
    dirs
}

pub fn module_path(cfg: &Config, def: &ModuleDef) -> Option<PathBuf> {
    if def.own {
        return std::env::current_exe().ok();
    }
    if let Some(path) = cfg.link(def.key) {
        let candidate = expanded(path);
        if candidate.is_file() {
            return Some(candidate);
        }
        if candidate.is_dir() {
            for name in def.executables {
                let c = candidate.join(name);
                if c.is_file() {
                    return Some(c);
                }
            }
        }
    }
    for dir in search_dirs(cfg) {
        for name in def.executables {
            let candidate = dir.join(name);
            if candidate.is_file() {
                return Some(candidate);
            }
        }
    }
    None
}

pub fn status(cfg: &Config, def: &ModuleDef) -> (String, Tone) {
    if def.own {
        return ("Actif".into(), Tone::Green);
    }
    if module_path(cfg, def).is_some() {
        return ("Connecté".into(), Tone::Green);
    }
    if has_exchange(cfg, def.key) {
        return ("Données reçues".into(), Tone::Blue);
    }
    if cfg.link(def.key).is_some() {
        return ("Introuvable".into(), Tone::Rose);
    }
    ("À connecter".into(), Tone::Neutral)
}

/// True when the module has published its own file in the shared folder, even
/// if its program is not installed on this computer.
pub fn has_exchange(cfg: &Config, key: &str) -> bool {
    expanded(&cfg.shared_dir)
        .join(format!("pgi_plus_{key}.json"))
        .is_file()
}

pub fn connected_count(cfg: &Config) -> usize {
    MODULES
        .iter()
        .filter(|m| module_path(cfg, m).is_some())
        .count()
}

pub fn launch(cfg: &Config, def: &ModuleDef, dossier_id: &str) -> Result<(), String> {
    if def.own {
        return Err("Risk Plus est déjà ouvert.".to_string());
    }
    let path = module_path(cfg, def).ok_or_else(|| {
        format!(
            "{} n'est pas installé sur ce poste. Indiquez son programme pour le connecter.",
            def.name
        )
    })?;
    let mut command = std::process::Command::new(&path);
    command
        .arg("--pgi-dossier")
        .arg(dossier_id)
        .arg("--pgi-shared")
        .arg(expanded(&cfg.shared_dir));
    command
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("Impossible d'ouvrir {} : {e}", def.name))
}

#[cfg(target_arch = "wasm32")]
pub fn open_folder(_: &str) -> Result<(), String> {
    Err("L’ouverture du dossier partagé est disponible sur ordinateur.".to_string())
}

#[cfg(not(target_arch = "wasm32"))]
pub fn open_folder(path: &str) -> Result<(), String> {
    let dir = expanded(path);
    if dir.as_os_str().is_empty() {
        return Err("Aucun dossier partagé n'est configuré.".to_string());
    }
    std::fs::create_dir_all(&dir).ok();
    #[cfg(target_os = "windows")]
    let mut command = {
        let mut c = std::process::Command::new("explorer");
        c.arg(&dir);
        c
    };
    #[cfg(target_os = "macos")]
    let mut command = {
        let mut c = std::process::Command::new("open");
        c.arg(&dir);
        c
    };
    #[cfg(all(unix, not(target_os = "macos")))]
    let mut command = {
        let mut c = std::process::Command::new("xdg-open");
        c.arg(&dir);
        c
    };
    command
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("Impossible d'ouvrir le dossier : {e}"))
}

/// Human description of the exchange contract, shown in the UI.
pub fn contract_lines() -> Vec<(&'static str, &'static str)> {
    vec![
        ("Schéma", SCHEMA),
        ("Dossier partagé", "PGI Plus, à côté de la sauvegarde"),
        ("Fichier Risk Plus", RISK_FILE),
        ("Un fichier par module", "pgi_plus_<module>.json"),
        ("Identité commune", "organization.name + workspace.id"),
        ("Lancement", "--pgi-dossier … --pgi-shared …"),
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn registry_is_complete() {
        assert_eq!(MODULES.len(), 7);
        assert_eq!(own_module().name, "Risk Plus");
        assert!(MODULES.iter().any(|m| m.name == "GED&ON Plus"));
        assert_eq!(SCHEMA, "pgi-plus/1");
    }

    #[test]
    fn config_round_trip() {
        let mut cfg = Config::fresh("C:/tmp/risk_plus_workspace.json");
        cfg.workspace_id = "pgi-test".into();
        cfg.set_link("projet", "C:/PGI/projet-plus.exe");
        cfg.toggle("documents");
        let back = config_from_json(
            &config_to_json(&cfg),
            "C:/tmp/risk_plus_workspace.json",
        );
        assert_eq!(back.workspace_id, "pgi-test");
        assert_eq!(back.link("projet"), Some("C:/PGI/projet-plus.exe"));
        assert!(!back.publishes("documents"));
    }
}
