//! The local MCP gateway: fourteen tools over the active Risk Plus dossier.
//!
//! Transport lives in `mcp_server.rs`. This module owns the protocol result
//! shapes, the tool schemas, and the read/write operations on the workspace.
//! Read tools never modify anything; write tools update an in-memory copy and
//! queue it for the open window (`Shared::pending`), which saves it through the
//! normal autosave path. Nothing here talks to the network.
//!
//! Application extension, not a workbook formula. MECHANICS.md §23 lists the
//! values.

use crate::ai;
use crate::data::{Action, Objective, Reference, Risk, State, Workspace};
use crate::date;
use crate::json::{self, J};
use crate::model;
use std::sync::{Arc, Mutex};
use std::time::SystemTime;

pub const PROTOCOL_VERSION: &str = "2025-06-18";
pub const SUPPORTED_PROTOCOLS: [&str; 3] = ["2024-11-05", "2025-03-26", "2025-06-18"];
pub const SERVER_NAME: &str = "risk-plus";
pub const SERVER_TITLE: &str = "Risk Plus";
pub const SERVER_VERSION: &str = "3.2.0";
pub const BODY_LIMIT: usize = 2 * 1024 * 1024;
pub const MAX_CALLS_KEPT: usize = 40;

pub struct ToolDef {
    pub name: &'static str,
    pub title: &'static str,
    pub description: &'static str,
    pub schema: &'static str,
    pub write: bool,
}

/// The complete tool surface advertised by `tools/list` and shown in the app.
/// Keep this list and `MECHANICS.md` §23 in step: `--selftest` checks the count.
pub const TOOLS: &[ToolDef] = &[
    ToolDef {
        name: "riskplus_overview",
        title: "Vue d'ensemble",
        description: "Résumé du dossier actif : identité, avancement du diagnostic, non-conformités, risques, DUERP, objectifs et indice qualité. À appeler en premier.",
        schema: r#"{"type":"object","properties":{},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_list_risks",
        title: "Lister les risques",
        description: "Liste les risques du dossier actif, triés par priorité (6×maîtrise+5−gravité), avec fréquence, gravité, criticité, priorité, responsable et échéance.",
        schema: r#"{"type":"object","properties":{"filter":{"type":"string","description":"Filtre libre sur le titre, la catégorie, le responsable ou le plan d'action"},"limit":{"type":"integer","minimum":1,"maximum":50,"description":"Nombre de risques (20 par défaut)"}},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_get_risk",
        title: "Détail d'un risque",
        description: "Détail complet d'un risque par son identifiant : cotation, scénario, moyens de maîtrise, plan, responsable, échéance et rang prioritaire.",
        schema: r#"{"type":"object","properties":{"risk_id":{"type":"integer","description":"Identifiant du risque (champ id de riskplus_list_risks)"}},"required":["risk_id"],"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_list_actions",
        title: "Lister les actions",
        description: "Liste les dix emplacements du plan d'actions avec leur question liée, responsable, échéance et avancement.",
        schema: r#"{"type":"object","properties":{},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_list_audit_gaps",
        title: "Lister les écarts du diagnostic",
        description: "Liste les questions du diagnostic qui ne sont pas conformes, à améliorer, ou dont le statut correspond au filtre. Renvoie le code, le thème, le statut et le constat saisi.",
        schema: r#"{"type":"object","properties":{"status":{"type":"string","description":"Filtrer sur un statut exact (Conforme, NC mineure, NC majeure, Amélioration, Non applicable, Non évalué)"},"theme":{"type":"string","description":"Filtrer sur un thème"},"limit":{"type":"integer","minimum":1,"maximum":125,"description":"Nombre de questions (30 par défaut)"}},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_list_objectives",
        title: "Lister les objectifs SMART",
        description: "Liste les objectifs avec leurs cinq lettres SMART, leur avancement, leur santé et leur échéance.",
        schema: r#"{"type":"object","properties":{},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_duerp_summary",
        title: "Résumé du DUERP",
        description: "Résume le DUERP : unités de travail, risques professionnels cotés, criticité élevée, actions de prévention et preuves de conformité.",
        schema: r#"{"type":"object","properties":{},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_search",
        title: "Rechercher dans le dossier",
        description: "Recherche un texte dans les risques, les questions du diagnostic, les actions, le DUERP et les objectifs du dossier actif.",
        schema: r#"{"type":"object","properties":{"query":{"type":"string","description":"Texte à rechercher (2 caractères minimum)"}},"required":["query"],"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_context",
        title: "Contexte complet",
        description: "Renvoie le contexte lisible du dossier actif, celui que l'assistant ChatGPT intégré utilise (plafonné à 12 000 caractères).",
        schema: r#"{"type":"object","properties":{},"additionalProperties":false}"#,
        write: false,
    },
    ToolDef {
        name: "riskplus_add_risk",
        title: "Créer un risque",
        description: "Crée un risque dans le dossier actif. La gravité est déduite du maximum des trois impacts (social, économique, environnemental) avec le bonus du classeur ; la criticité vaut fréquence × gravité. La modification apparaît dans l'application et sera enregistrée par l'autosauvegarde.",
        schema: r#"{"type":"object","properties":{"title":{"type":"string","description":"Intitulé du risque"},"category":{"type":"string","description":"Catégorie du classeur (Risques opérationnels, Stratégiques, Financiers, Humains, Juridiques, Environnementaux, Image)"},"frequency":{"type":"integer","minimum":1,"maximum":5},"social":{"type":"integer","minimum":0,"maximum":5},"economic":{"type":"integer","minimum":0,"maximum":5},"environmental":{"type":"integer","minimum":0,"maximum":5},"control":{"type":"integer","minimum":0,"maximum":5,"description":"Niveau de maîtrise de 0 à 5"},"situation":{"type":"string"},"scenario":{"type":"string"},"controls_text":{"type":"string","description":"Moyens de maîtrise existants"},"plan":{"type":"string","description":"Plan d'action"},"owner":{"type":"string"},"deadline":{"type":"string"}},"required":["title"],"additionalProperties":false}"#,
        write: true,
    },
    ToolDef {
        name: "riskplus_update_risk",
        title: "Modifier un risque",
        description: "Modifie les champs fournis d'un risque existant (intitulé, catégorie, cotation, maîtrise, plan, responsable, échéance). Les champs omis restent inchangés.",
        schema: r#"{"type":"object","properties":{"risk_id":{"type":"integer"},"title":{"type":"string"},"category":{"type":"string"},"frequency":{"type":"integer","minimum":1,"maximum":5},"social":{"type":"integer","minimum":0,"maximum":5},"economic":{"type":"integer","minimum":0,"maximum":5},"environmental":{"type":"integer","minimum":0,"maximum":5},"control":{"type":"integer","minimum":0,"maximum":5},"situation":{"type":"string"},"scenario":{"type":"string"},"controls_text":{"type":"string"},"plan":{"type":"string"},"owner":{"type":"string"},"deadline":{"type":"string"}},"required":["risk_id"],"additionalProperties":false}"#,
        write: true,
    },
    ToolDef {
        name: "riskplus_add_action",
        title: "Créer une action",
        description: "Remplit le premier emplacement libre du plan d'actions (dix au maximum). Peut être reliée à une question du diagnostic par son code.",
        schema: r#"{"type":"object","properties":{"text":{"type":"string"},"question":{"type":"string","description":"Code de question, par exemple Q01"},"owner":{"type":"string"},"deadline":{"type":"string","description":"Date AAAA-MM-JJ de préférence"},"progress":{"type":"string","description":"À faire, En cours ou Réalisée"}},"required":["text"],"additionalProperties":false}"#,
        write: true,
    },
    ToolDef {
        name: "riskplus_update_audit",
        title: "Renseigner une question",
        description: "Met à jour le statut et le constat d'une question du diagnostic, par son code. Le statut doit appartenir à la liste du classeur.",
        schema: r#"{"type":"object","properties":{"question_code":{"type":"string","description":"Code de la question, par exemple Q01"},"status":{"type":"string","description":"Conforme, NC mineure, NC majeure, Amélioration, Non applicable ou Non évalué"},"finding":{"type":"string","description":"Constat saisi"}},"required":["question_code"],"additionalProperties":false}"#,
        write: true,
    },
    ToolDef {
        name: "riskplus_add_objective",
        title: "Créer un objectif SMART",
        description: "Crée un objectif SMART dans le dossier actif. Les cinq lettres sont vérifiées par l'application ; l'objectif reste modifiable.",
        schema: r#"{"type":"object","properties":{"title":{"type":"string"},"owner":{"type":"string"},"deadline":{"type":"string","description":"Échéance AAAA-MM-JJ"},"indicator":{"type":"string"},"baseline":{"type":"string"},"target":{"type":"string"},"resources":{"type":"string"}},"required":["title"],"additionalProperties":false}"#,
        write: true,
    },
];

#[derive(Clone, Debug)]
pub struct CallRecord {
    pub at: SystemTime,
    pub tool: String,
    pub ok: bool,
    pub summary: String,
}

pub struct Shared {
    pub ws: Workspace,
    pub reference: Reference,
    pub revision: u64,
    /// Set by a write tool; the open window takes it, replaces its workspace and
    /// lets the normal autosave write it. The MCP server itself never writes to
    /// the workspace file.
    pub pending: Option<Workspace>,
    pub calls: Vec<CallRecord>,
    pub token: String,
    pub require_token: bool,
    pub protocol_version: String,
}

impl Shared {
    pub fn new(
        ws: Workspace,
        reference: Reference,
        token: String,
        require_token: bool,
    ) -> Self {
        Shared {
            ws,
            reference,
            revision: 1,
            pending: None,
            calls: Vec::new(),
            token,
            require_token,
            protocol_version: PROTOCOL_VERSION.to_string(),
        }
    }

    pub fn record(&mut self, tool: &str, ok: bool, text: &str) {
        let summary: String = text.chars().take(160).collect();
        self.calls.insert(
            0,
            CallRecord {
                at: SystemTime::now(),
                tool: tool.to_string(),
                ok,
                summary,
            },
        );
        self.calls.truncate(MAX_CALLS_KEPT);
    }
}

pub type SharedRef = Arc<Mutex<Shared>>;

pub fn tools_json() -> J {
    let mut rows = Vec::new();
    for tool in TOOLS {
        let mut row = J::Obj(Vec::new());
        row.set("name", J::str(tool.name));
        row.set("title", J::str(tool.title));
        row.set("description", J::str(tool.description));
        row.set(
            "inputSchema",
            json::parse(tool.schema).unwrap_or_else(|_| J::Obj(Vec::new())),
        );
        let mut annotations = J::Obj(Vec::new());
        annotations.set("readOnlyHint", J::Bool(!tool.write));
        annotations.set("destructiveHint", J::Bool(false));
        annotations.set("openWorldHint", J::Bool(false));
        row.set("annotations", annotations);
        rows.push(row);
    }
    J::Arr(rows)
}

pub fn tool_names() -> Vec<&'static str> {
    TOOLS.iter().map(|t| t.name).collect()
}

// ------------------------------------------------------------------ JSON-RPC

fn result(id: J, value: J) -> J {
    let mut root = J::Obj(Vec::new());
    root.set("jsonrpc", J::str("2.0"));
    root.set("id", id);
    root.set("result", value);
    root
}

fn error(id: J, code: i64, message: &str) -> J {
    let mut err = J::Obj(Vec::new());
    err.set("code", J::num(code));
    err.set("message", J::str(message));
    let mut root = J::Obj(Vec::new());
    root.set("jsonrpc", J::str("2.0"));
    root.set("id", id);
    root.set("error", err);
    root
}

fn notification(method: &str) -> bool {
    method.starts_with("notifications/")
}

/// Handles one JSON-RPC message. Returns `J::Null` for notifications, which the
/// HTTP transport answers with 202 and the stdio transport stays silent about.
pub fn handle(shared: &SharedRef, request: &J) -> J {
    let id = if request.has("id") {
        request.get("id").clone()
    } else {
        J::Null
    };
    let method = request.s("method");
    if notification(&method) {
        return J::Null;
    }
    match method.as_str() {
        "initialize" => {
            let requested = request.get("params").s("protocolVersion");
            let chosen = if SUPPORTED_PROTOCOLS.contains(&requested.as_str()) {
                requested
            } else {
                PROTOCOL_VERSION.to_string()
            };
            if let Ok(mut s) = shared.lock() {
                s.protocol_version = chosen.clone();
            }
            let mut info = J::Obj(Vec::new());
            info.set("name", J::str(SERVER_NAME));
            info.set("title", J::str(SERVER_TITLE));
            info.set("version", J::str(SERVER_VERSION));
            let mut tools = J::Obj(Vec::new());
            tools.set("listChanged", J::Bool(false));
            let mut caps = J::Obj(Vec::new());
            caps.set("tools", tools);
            let mut value = J::Obj(Vec::new());
            value.set("protocolVersion", J::str(chosen));
            value.set("capabilities", caps);
            value.set("serverInfo", info);
            value.set(
                "instructions",
                J::str(
                    "Risk Plus expose le diagnostic qualité, les risques, les actions, le DUERP et les objectifs du dossier actif. \
Appelle riskplus_overview en premier. Les outils riskplus_add_* et riskplus_update_* modifient le dossier : annonce-le à la personne \
et ne les utilise que sur demande explicite. Les données envoyées restent sur son poste.",
                ),
            );
            result(id, value)
        }
        "ping" => result(id, J::Obj(Vec::new())),
        "tools/list" => {
            let mut value = J::Obj(Vec::new());
            value.set("tools", tools_json());
            result(id, value)
        }
        "tools/call" => {
            let name = request.get("params").s("name");
            let args = request.get("params").get("arguments").clone();
            let args = if matches!(args, J::Null) {
                J::Obj(Vec::new())
            } else {
                args
            };
            match call_tool(shared, &name, &args) {
                Ok(text) => {
                    if let Ok(mut s) = shared.lock() {
                        s.record(&name, true, &text);
                    }
                    let mut part = J::Obj(Vec::new());
                    part.set("type", J::str("text"));
                    part.set("text", J::str(text));
                    let mut value = J::Obj(Vec::new());
                    value.set("content", J::Arr(vec![part]));
                    value.set("isError", J::Bool(false));
                    result(id, value)
                }
                Err(message) => {
                    if let Ok(mut s) = shared.lock() {
                        s.record(&name, false, &message);
                    }
                    let mut part = J::Obj(Vec::new());
                    part.set("type", J::str("text"));
                    part.set("text", J::str(message));
                    let mut value = J::Obj(Vec::new());
                    value.set("content", J::Arr(vec![part]));
                    value.set("isError", J::Bool(true));
                    result(id, value)
                }
            }
        }
        "resources/list" => {
            let mut value = J::Obj(Vec::new());
            value.set("resources", J::Arr(Vec::new()));
            result(id, value)
        }
        "prompts/list" => {
            let mut value = J::Obj(Vec::new());
            value.set("prompts", J::Arr(Vec::new()));
            result(id, value)
        }
        "logging/setLevel" => result(id, J::Obj(Vec::new())),
        other => error(id, -32601, &format!("Méthode MCP inconnue : {other}")),
    }
}

pub fn check_bearer(header: &str, token: &str) -> bool {
    let header = header.trim();
    let value = header
        .strip_prefix("Bearer ")
        .or_else(|| header.strip_prefix("bearer "))
        .unwrap_or(header)
        .trim();
    !token.is_empty() && value == token
}

// ------------------------------------------------------------------ tools

fn clamp(value: i64, min: i64, max: i64) -> i64 {
    value.max(min).min(max)
}

fn text_result(text: String) -> Result<String, String> {
    Ok(text)
}

fn call_tool(shared: &SharedRef, name: &str, args: &J) -> Result<String, String> {
    let mut guard = shared
        .lock()
        .map_err(|_| "La passerelle est indisponible (verrou interne).".to_string())?;
    match name {
        "riskplus_overview" => text_result(overview_text(&guard)),
        "riskplus_list_risks" => text_result(list_risks(&guard, args)),
        "riskplus_get_risk" => {
            let id = args.i("risk_id");
            text_result(risk_detail(&guard, id))
        }
        "riskplus_list_actions" => text_result(list_actions(&guard)),
        "riskplus_list_audit_gaps" => text_result(list_audit_gaps(&guard, args)),
        "riskplus_list_objectives" => text_result(list_objectives(&guard)),
        "riskplus_duerp_summary" => text_result(duerp_text(&guard)),
        "riskplus_search" => {
            let query = args.s("query");
            if query.trim().chars().count() < 2 {
                return Err("La recherche demande au moins 2 caractères.".into());
            }
            text_result(search_text(&guard, query.trim()))
        }
        "riskplus_context" => {
            let reference = &guard.reference;
            text_result(ai::context_pack(
                &guard.ws,
                &reference.questions,
                &reference.statuses,
                &reference.legal,
            ))
        }
        "riskplus_add_risk" => add_risk(&mut guard, args),
        "riskplus_update_risk" => update_risk(&mut guard, args),
        "riskplus_add_action" => add_action(&mut guard, args),
        "riskplus_update_audit" => update_audit(&mut guard, args),
        "riskplus_add_objective" => add_objective(&mut guard, args),
        other => Err(format!(
            "Outil inconnu : {other}. Outils disponibles : {}",
            tool_names().join(", ")
        )),
    }
}

fn state<'a>(ws: &'a Workspace) -> &'a State {
    model::active_state(ws)
}

fn state_mut(ws: &mut Workspace) -> &mut State {
    model::active_state_mut(ws)
}

fn dossier_name(ws: &Workspace) -> String {
    let d = &ws.dossiers[model::active_index(ws)];
    format!("{} · {}", d.name, d.diagnostic_label)
}

fn overview_text(shared: &Shared) -> String {
    let st = state(&shared.ws);
    let r = &shared.reference;
    let m = model::compute_metrics(st, &r.questions, &r.statuses);
    let d = model::compute_duerp(st, &r.legal);
    let o = model::compute_objectives(st);
    let qi = model::quality_index(st, &r.questions, &r.statuses);
    let mut s = String::new();
    s.push_str("# Risk Plus — vue d'ensemble\n");
    s.push_str(&format!("Dossier : {}\n", dossier_name(&shared.ws)));
    s.push_str(&format!(
        "Entreprise : {} · site : {} · effectif : {} · périmètre : {}\n",
        if st.meta.entreprise.trim().is_empty() { "(non renseignée)" } else { st.meta.entreprise.trim() },
        if st.meta.site.trim().is_empty() { "(non renseigné)" } else { st.meta.site.trim() },
        st.meta.effectif,
        model::scope_summary(st)
    ));
    s.push_str(&format!(
        "\nDiagnostic : {}/{} questions évaluées ({}) · {} documentées · {} NC majeure(s) · {} NC mineure(s)\n",
        m.evaluated,
        m.planned,
        model::pct(m.progress),
        m.documented,
        m.nc_major,
        m.nc_minor
    ));
    s.push_str(&format!(
        "Points satisfaits : {} · indice qualité : {:.0}/100\n",
        model::pct(m.conformity),
        qi.index
    ));
    s.push_str(&format!(
        "\nRisques : {} au total, {} critique(s), {} majeur(s), {} prioritaire(s) retenu(s)\n",
        m.risks_total,
        m.risks_critique,
        m.risks_majeur,
        m.priority_indices.len()
    ));
    s.push_str(&format!(
        "DUERP : {} risque(s) professionnel(s) sur {} unité(s), {} à criticité élevée, {} preuve(s) sur {}\n",
        d.rows.len(),
        st.duerp.units.len(),
        d.high_count,
        d.compliance_done,
        d.compliance_count
    ));
    s.push_str(&format!(
        "Objectifs SMART : {} actif(s), {} atteint(s), {} en retard, avancement moyen {}\n",
        o.active,
        o.achieved,
        o.late,
        model::pct(o.avg_progress)
    ));
    let actions = st.actions.iter().filter(|a| !a.text.trim().is_empty()).count();
    s.push_str(&format!("Actions renseignées : {}/{} emplacements\n", actions, st.actions.len()));
    s.push_str("\nPour la suite : riskplus_list_risks, riskplus_list_audit_gaps, riskplus_duerp_summary ou riskplus_context.");
    s
}

fn risk_line(r: &Risk, rank: Option<usize>) -> String {
    let g = model::risk_gravity(r).unwrap_or(0);
    let c = model::risk_criticality(r).unwrap_or(0);
    let level = model::risk_level(model::risk_criticality(r));
    let p = model::risk_priority(r).map(|v| (v * 100.0).round() as i64).unwrap_or(0);
    let ref_text = rank.map(model::risk_ref).unwrap_or_else(|| format!("id {}", r.id));
    format!(
        "- {ref_text} [id {}] {} · {} · F{}×G{}={} ({}) · priorité {} % · maîtrise {}/5 · responsable {} · échéance {}",
        r.id,
        r.category,
        r.title,
        r.frequency,
        g,
        c,
        level.label,
        p,
        r.control,
        if r.owner.trim().is_empty() { "(à définir)" } else { r.owner.trim() },
        if r.deadline.trim().is_empty() { "(à définir)" } else { r.deadline.trim() }
    )
}

fn list_risks(shared: &Shared, args: &J) -> String {
    let st = state(&shared.ws);
    let filter = args.s("filter").to_lowercase();
    let limit = clamp(args.i_or("limit", 20), 1, 50) as usize;
    let mut order: Vec<usize> = (0..st.risks.len()).collect();
    order.sort_by_key(|i| model::risk_priority_sort_key(&st.risks[*i]));
    let mut shown = 0;
    let mut s = format!("# Risques — {}\n\n", dossier_name(&shared.ws));
    for (_rank, i) in order.iter().enumerate() {
        let r = &st.risks[*i];
        let hay = format!("{} {} {} {}", r.title, r.category, r.owner, r.plan).to_lowercase();
        if !filter.is_empty() && !hay.contains(&filter) {
            continue;
        }
        if shown >= limit {
            break;
        }
        let pr = model::risk_rank(st, r.id);
        s.push_str(&risk_line(r, pr));
        s.push('\n');
        shown += 1;
    }
    if shown == 0 {
        s.push_str("Aucun risque ne correspond");
        if !filter.is_empty() {
            s.push_str(&format!(" au filtre « {} »", args.s("filter")));
        }
        s.push_str(". Utilise riskplus_add_risk pour en créer un.\n");
    } else if shown < st.risks.len() {
        s.push_str(&format!(
            "\n({} risque(s) affiché(s) sur {} — augmente limit pour en voir davantage.)\n",
            shown,
            st.risks.len()
        ));
    }
    s
}

fn risk_detail(shared: &Shared, id: i64) -> String {
    let st = state(&shared.ws);
    let Some(r) = st.risks.iter().find(|r| r.id == id) else {
        return format!("Aucun risque avec l'identifiant {id}. Utilise riskplus_list_risks pour obtenir les identifiants.");
    };
    let g = model::risk_gravity(r).unwrap_or(0);
    let c = model::risk_criticality(r).unwrap_or(0);
    let level = model::risk_level(model::risk_criticality(r));
    let p = model::risk_priority(r).map(|v| (v * 100.0).round() as i64).unwrap_or(0);
    let rank = model::risk_rank(st, r.id)
        .map(|v| format!("{}", model::risk_ref(v)))
        .unwrap_or_else(|| "hors des douze prioritaires".into());
    let mut s = String::new();
    s.push_str(&format!("# Risque id {} — {}\n\n", r.id, r.title));
    s.push_str(&format!("- Rang prioritaire : {rank}\n"));
    s.push_str(&format!("- Catégorie : {}\n", r.category));
    s.push_str(&format!("- Cotation : fréquence {} × gravité {} = criticité {} ({})\n", r.frequency, g, c, level.label));
    s.push_str(&format!("- Pourcentage de priorité : {p} % (criticité × maîtrise)\n"));
    s.push_str(&format!("- Impacts : social {}, économique {}, environnemental {}\n", r.social, r.economic, r.environmental));
    s.push_str(&format!("- Maîtrise : {}/5\n", r.control));
    s.push_str(&format!("- Responsable : {}\n", if r.owner.trim().is_empty() { "(à définir)" } else { r.owner.trim() }));
    s.push_str(&format!("- Échéance : {}\n", if r.deadline.trim().is_empty() { "(à définir)" } else { r.deadline.trim() }));
    if !r.situation.trim().is_empty() {
        s.push_str(&format!("\n## Situation\n{}\n", r.situation));
    }
    if !r.scenario.trim().is_empty() {
        s.push_str(&format!("\n## Scénario\n{}\n", r.scenario));
    }
    if !r.controls_text.trim().is_empty() {
        s.push_str(&format!("\n## Moyens de maîtrise\n{}\n", r.controls_text));
    }
    if !r.plan.trim().is_empty() {
        s.push_str(&format!("\n## Plan d'action\n{}\n", r.plan));
    }
    s
}

fn list_actions(shared: &Shared) -> String {
    let st = state(&shared.ws);
    let mut s = format!("# Plan d'actions — {}\n\n", dossier_name(&shared.ws));
    let mut any = false;
    for (i, a) in st.actions.iter().enumerate() {
        if a.text.trim().is_empty() {
            continue;
        }
        any = true;
        s.push_str(&format!(
            "- Emplacement {} : {} · question {} · responsable {} · échéance {} · avancement {}\n",
            i + 1,
            a.text,
            a.question.clone().unwrap_or_else(|| "(aucune)".into()),
            if a.owner.trim().is_empty() { "(à définir)" } else { a.owner.trim() },
            if a.deadline.trim().is_empty() { "(à définir)" } else { a.deadline.trim() },
            a.progress
        ));
    }
    if !any {
        s.push_str("Aucune action renseignée. riskplus_add_action remplit le premier emplacement libre.\n");
    }
    s
}

fn list_audit_gaps(shared: &Shared, args: &J) -> String {
    let st = state(&shared.ws);
    let r = &shared.reference;
    let status = args.s("status");
    let theme = args.s("theme").to_lowercase();
    let limit = clamp(args.i_or("limit", 30), 1, 125) as usize;
    let mut s = format!("# Écarts du diagnostic — {}\n\n", dossier_name(&shared.ws));
    let mut shown = 0;
    let mut total = 0;
    for (i, q) in r.questions.iter().enumerate() {
        if !model::is_active(st, q) {
            continue;
        }
        let Some(entry) = st.audit.get(i) else { continue };
        if !status.trim().is_empty() && entry.status != status {
            continue;
        }
        if status.trim().is_empty()
            && !matches!(entry.status.as_str(), "NC majeure" | "NC mineure" | "Amélioration")
        {
            continue;
        }
        if !theme.is_empty() && !q.theme.to_lowercase().contains(&theme) {
            continue;
        }
        total += 1;
        if shown >= limit {
            continue;
        }
        shown += 1;
        s.push_str(&format!(
            "- {} · {} · [{}] {} — constat : {}\n",
            q.code,
            q.theme,
            entry.status,
            model::question_body(&q.question),
            if entry.finding.trim().is_empty() { "(aucun)" } else { entry.finding.trim() }
        ));
    }
    if shown == 0 {
        s.push_str("Aucune question ne correspond.\n");
    } else if total > shown {
        s.push_str(&format!("\n({} affichée(s) sur {} ; augmente limit.)\n", shown, total));
    }
    s
}

fn list_objectives(shared: &Shared) -> String {
    let st = state(&shared.ws);
    let mut s = format!("# Objectifs SMART — {}\n\n", dossier_name(&shared.ws));
    if st.objectives.is_empty() {
        s.push_str("Aucun objectif. riskplus_add_objective en crée un.\n");
        return s;
    }
    for o in &st.objectives {
        let c = model::objective_checks(o);
        let letters: String = ['S', 'M', 'A', 'R', 'T']
            .iter()
            .map(|l| if model::objective_letter(&c, *l) { *l } else { '·' })
            .collect();
        let health = model::objective_health(o);
        s.push_str(&format!(
            "- [id {}] {} · statut {} · lettres {} · avancement {} % · santé {} · échéance {}\n",
            o.id,
            o.title,
            o.status,
            letters,
            (model::objective_progress(o) * 100.0).round() as i64,
            health.0,
            if o.t.deadline.trim().is_empty() { "(à définir)" } else { o.t.deadline.trim() }
        ));
        if !o.m.indicator.trim().is_empty() {
            s.push_str(&format!(
                "  indicateur : {} · départ {} · cible {}\n",
                o.m.indicator, o.m.baseline, o.m.target
            ));
        }
    }
    s
}

fn duerp_text(shared: &Shared) -> String {
    let st = state(&shared.ws);
    let d = model::compute_duerp(st, &shared.reference.legal);
    let mut s = format!("# DUERP — {}\n\n", dossier_name(&shared.ws));
    s.push_str(&format!(
        "Version {} · méthode {} · pilote {} · dernière mise à jour {}\n",
        st.duerp.version,
        if st.duerp.method.trim().is_empty() { "(à définir)" } else { st.duerp.method.trim() },
        if st.duerp.pilot.trim().is_empty() { "(à définir)" } else { st.duerp.pilot.trim() },
        if st.duerp.last_update.trim().is_empty() { "(à définir)" } else { st.duerp.last_update.trim() }
    ));
    s.push_str(&format!(
        "{} risque(s) professionnel(s) · {} unité(s) · {} à criticité élevée · {} non coté(s)\n",
        d.rows.len(),
        st.duerp.units.len(),
        d.high_count,
        d.unscored
    ));
    s.push_str(&format!(
        "Actions de prévention : {} réalisée(s), {} ouverte(s), {} en retard\n",
        d.done_actions, d.open_actions, d.late_count
    ));
    s.push_str(&format!(
        "Conformité : {} preuve(s) sur {} · programme annuel de prévention requis : {}\n",
        d.compliance_done, d.compliance_count, if d.pap_required { "oui" } else { "non" }
    ));
    s.push_str("\n## Unités de travail\n");
    for u in &st.duerp.units {
        let count = st.duerp.risks.iter().filter(|r| r.unit_id == u.id).count();
        s.push_str(&format!("- {} · {} risque(s) · effectif {}\n", u.name, count, u.effectif));
    }
    s.push_str("\n## Risques professionnels\n");
    for r in &st.duerp.risks {
        let score = if r.frequency > 0 && r.gravity > 0 {
            Some(r.frequency * r.gravity)
        } else {
            None
        };
        s.push_str(&format!(
            "- [id {}] {} · {} · F{}×G{}={} · statut {} · prévention : {}\n",
            r.id,
            r.title,
            r.family,
            r.frequency,
            r.gravity,
            score.map(|v| v.to_string()).unwrap_or_else(|| "non coté".into()),
            r.status,
            if r.prevention.trim().is_empty() { "(à compléter)" } else { r.prevention.trim() }
        ));
    }
    s
}

fn search_text(shared: &Shared, query: &str) -> String {
    let st = state(&shared.ws);
    let q = query.to_lowercase();
    let mut s = format!("# Recherche « {query} » — {}\n\n", dossier_name(&shared.ws));
    let mut hits = 0;
    for r in &st.risks {
        if format!("{} {} {} {}", r.title, r.category, r.owner, r.plan).to_lowercase().contains(&q) {
            s.push_str(&format!("- Risque [id {}] {} — {}\n", r.id, r.title, r.category));
            hits += 1;
        }
    }
    for (i, qq) in shared.reference.questions.iter().enumerate() {
        let Some(entry) = st.audit.get(i) else { continue };
        if format!("{} {} {}", qq.code, qq.question, entry.finding).to_lowercase().contains(&q) {
            s.push_str(&format!("- Question {} [{}] {}\n", qq.code, entry.status, model::question_body(&qq.question)));
            hits += 1;
        }
    }
    for (i, a) in st.actions.iter().enumerate() {
        if a.text.to_lowercase().contains(&q) {
            s.push_str(&format!("- Action {} : {}\n", i + 1, a.text));
            hits += 1;
        }
    }
    for r in &st.duerp.risks {
        if format!("{} {} {}", r.title, r.family, r.prevention).to_lowercase().contains(&q) {
            s.push_str(&format!("- DUERP [id {}] {} — {}\n", r.id, r.title, r.family));
            hits += 1;
        }
    }
    for o in &st.objectives {
        if format!("{} {} {}", o.title, o.m.indicator, o.notes).to_lowercase().contains(&q) {
            s.push_str(&format!("- Objectif [id {}] {}\n", o.id, o.title));
            hits += 1;
        }
    }
    if hits == 0 {
        s.push_str("Aucun résultat.\n");
    } else {
        s.push_str(&format!("\n{hits} résultat(s), 40 au maximum.\n"));
    }
    s.chars().take(6000).collect()
}

fn add_risk(shared: &mut Shared, args: &J) -> Result<String, String> {
    let title = args.s("title").trim().to_string();
    if title.is_empty() {
        return Err("Le titre du risque est obligatoire.".into());
    }
    let reference = &shared.reference;
    let category = {
        let wanted = args.s_or("category", "Risques opérationnels");
        if reference.scales.categories.iter().any(|c| c == &wanted) {
            wanted
        } else {
            "Risques opérationnels".to_string()
        }
    };
    let st = state_mut(&mut shared.ws);
    let id = if st.next_risk_id > 0 {
        st.next_risk_id
    } else {
        st.risks.iter().map(|r| r.id).max().unwrap_or(0) + 1
    };
    st.next_risk_id = id + 1;
    let risk = Risk {
        id,
        category,
        title: title.clone(),
        situation: args.s("situation"),
        frequency: clamp(args.i_or("frequency", 3), 1, 5),
        scenario: args.s("scenario"),
        social: clamp(args.i_or("social", 3), 0, 5),
        economic: clamp(args.i_or("economic", 3), 0, 5),
        environmental: clamp(args.i_or("environmental", 3), 0, 5),
        control: clamp(args.i_or("control", 3), 0, 5),
        controls_text: args.s("controls_text"),
        plan: args.s("plan"),
        owner: args.s("owner"),
        deadline: args.s("deadline"),
    };
    let g = model::risk_gravity(&risk).unwrap_or(0);
    let c = model::risk_criticality(&risk).unwrap_or(0);
    st.risks.push(risk);
    shared.revision += 1;
    shared.pending = Some(shared.ws.clone());
    Ok(format!(
        "Risque créé : id {id}, « {title} », catégorie {}, fréquence {}, gravité {}, criticité {c}. \
Il apparaît dans Risk Plus et sera enregistré par l'autosauvegarde. Utilise riskplus_get_risk {id} pour le relire.",
        args.s_or("category", "Risques opérationnels"),
        clamp(args.i_or("frequency", 3), 1, 5),
        g,
    ))
}

fn update_risk(shared: &mut Shared, args: &J) -> Result<String, String> {
    let id = args.i("risk_id");
    let categories = shared.reference.scales.categories.clone();
    let st = state_mut(&mut shared.ws);
    let Some(risk) = st.risks.iter_mut().find(|r| r.id == id) else {
        return Err(format!("Aucun risque avec l'identifiant {id}."));
    };
    let mut changes = Vec::new();
    if args.has("title") {
        let title = args.s("title").trim().to_string();
        if title.is_empty() {
            return Err("Le titre ne peut pas être vide.".into());
        }
        risk.title = title;
        changes.push("titre");
    }
    if args.has("category") {
        let value = args.s("category");
        if categories.iter().any(|c| c == &value) {
            risk.category = value;
            changes.push("catégorie");
        }
    }
    if args.has("frequency") {
        risk.frequency = clamp(args.i("frequency"), 1, 5);
        changes.push("fréquence");
    }
    if args.has("social") {
        risk.social = clamp(args.i("social"), 0, 5);
        changes.push("impact social");
    }
    if args.has("economic") {
        risk.economic = clamp(args.i("economic"), 0, 5);
        changes.push("impact économique");
    }
    if args.has("environmental") {
        risk.environmental = clamp(args.i("environmental"), 0, 5);
        changes.push("impact environnemental");
    }
    if args.has("control") {
        risk.control = clamp(args.i("control"), 0, 5);
        changes.push("maîtrise");
    }
    if args.has("situation") {
        risk.situation = args.s("situation");
        changes.push("situation");
    }
    if args.has("scenario") {
        risk.scenario = args.s("scenario");
        changes.push("scénario");
    }
    if args.has("controls_text") {
        risk.controls_text = args.s("controls_text");
        changes.push("moyens de maîtrise");
    }
    if args.has("plan") {
        risk.plan = args.s("plan");
        changes.push("plan d'action");
    }
    if args.has("owner") {
        risk.owner = args.s("owner");
        changes.push("responsable");
    }
    if args.has("deadline") {
        risk.deadline = args.s("deadline");
        changes.push("échéance");
    }
    if changes.is_empty() {
        return Err("Aucun champ à modifier n'a été fourni.".into());
    }
    let g = model::risk_gravity(risk).unwrap_or(0);
    let c = model::risk_criticality(risk).unwrap_or(0);
    shared.revision += 1;
    shared.pending = Some(shared.ws.clone());
    Ok(format!(
        "Risque {id} modifié ({}) : gravité {g}, criticité {c}. L'application est mise à jour.",
        changes.join(", ")
    ))
}

fn add_action(shared: &mut Shared, args: &J) -> Result<String, String> {
    let text = args.s("text").trim().to_string();
    if text.is_empty() {
        return Err("Le texte de l'action est obligatoire.".into());
    }
    let statuses = shared.reference.action_statuses.clone();
    let progress = {
        let wanted = args.s_or("progress", "À faire");
        if statuses.iter().any(|s| s == &wanted) {
            wanted
        } else {
            "À faire".to_string()
        }
    };
    let question = {
        let code = args.s("question");
        if code.trim().is_empty() {
            None
        } else if shared
            .reference
            .questions
            .iter()
            .any(|q| q.code == code.trim())
        {
            Some(code.trim().to_string())
        } else {
            return Err(format!(
                "Question inconnue : {code}. Utilise riskplus_list_audit_gaps pour les codes."
            ));
        }
    };
    let st = state_mut(&mut shared.ws);
    let slot = st.actions.iter().position(|a| a.text.trim().is_empty());
    let action = Action {
        question,
        text: text.clone(),
        owner: args.s("owner"),
        deadline: args.s("deadline"),
        progress,
    };
    let where_text;
    if let Some(i) = slot {
        st.actions[i] = action;
        where_text = format!("emplacement {}", i + 1);
    } else if st.actions.len() < model::ACTION_SLOT_LIMIT {
        st.actions.push(action);
        where_text = format!("emplacement {}", st.actions.len());
    } else {
        return Err(format!(
            "Les {} emplacements du plan d'actions sont déjà remplis.",
            model::ACTION_SLOT_LIMIT
        ));
    }
    shared.revision += 1;
    shared.pending = Some(shared.ws.clone());
    Ok(format!("Action ajoutée ({where_text}) : {text}"))
}

fn update_audit(shared: &mut Shared, args: &J) -> Result<String, String> {
    let code = args.s("question_code").trim().to_string();
    if code.is_empty() {
        return Err("Le code de la question est obligatoire (par exemple Q01).".into());
    }
    let status = args.s("status");
    let finding = args.s("finding");
    if status.trim().is_empty() && !args.has("finding") {
        return Err("Fournis un statut et/ou un constat.".into());
    }
    let statuses = shared.reference.statuses.clone();
    if !status.trim().is_empty() && !statuses.iter().any(|s| s == &status) {
        return Err(format!(
            "Statut invalide « {status} ». Statuts autorisés : {}.",
            statuses.join(", ")
        ));
    }
    let Some(index) = shared
        .reference
        .questions
        .iter()
        .position(|q| q.code == code)
    else {
        return Err(format!("Question inconnue : {code}."));
    };
    let st = state_mut(&mut shared.ws);
    let Some(entry) = st.audit.get_mut(index) else {
        return Err(format!("La question {code} n'est pas dans ce diagnostic."));
    };
    if !status.trim().is_empty() {
        entry.status = status.clone();
    }
    if args.has("finding") {
        entry.finding = finding;
    }
    let summary = format!(
        "Question {code} mise à jour : statut {}, constat {}.",
        entry.status,
        if entry.finding.trim().is_empty() { "(vide)" } else { "(saisi)" }
    );
    shared.revision += 1;
    shared.pending = Some(shared.ws.clone());
    Ok(summary)
}

fn add_objective(shared: &mut Shared, args: &J) -> Result<String, String> {
    let title = args.s("title").trim().to_string();
    if title.is_empty() {
        return Err("Le titre de l'objectif est obligatoire.".into());
    }
    let st = state_mut(&mut shared.ws);
    let id = st.objectives.iter().map(|o| o.id).max().unwrap_or(0) + 1;
    let today = date::format_iso(date::today());
    let mut obj = Objective {
        id,
        title: title.clone(),
        created: date::today_fr(),
        owner: args.s("owner"),
        priority: "Moyenne".into(),
        status: "Brouillon".into(),
        manual_progress: 0,
        linked_risk: None,
        linked_action: None,
        notes: "Créé via la passerelle MCP".into(),
        ..Default::default()
    };
    obj.t.start = today;
    obj.t.deadline = args.s("deadline");
    obj.m.indicator = args.s("indicator");
    obj.m.baseline = args.s("baseline");
    obj.m.target = args.s("target");
    obj.r.resources = args.s("resources");
    obj.a.confidence = 3;
    obj.s.result = title.clone();
    let checks = model::objective_checks(&obj);
    st.objectives.push(obj);
    shared.revision += 1;
    shared.pending = Some(shared.ws.clone());
    Ok(format!(
        "Objectif créé : id {id}, « {title} ». Validation SMART : S {}, M {}, A {}, R {}, T {}. \
Complète les champs manquants dans Objectifs SMART.",
        if checks.s.valid { "ok" } else { "à compléter" },
        if checks.m.valid { "ok" } else { "à compléter" },
        if checks.a.valid { "ok" } else { "à compléter" },
        if checks.r.valid { "ok" } else { "à compléter" },
        if checks.t.valid { "ok" } else { "à compléter" },
    ))
}

/// Used by `--mcp-stdio`: when no window is open, the stdio process owns the
/// workspace and must persist writes itself.
pub fn take_pending(shared: &SharedRef) -> Option<Workspace> {
    shared.lock().ok().and_then(|mut s| s.pending.take())
}
