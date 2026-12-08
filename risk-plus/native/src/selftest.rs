//! `--selftest`: deterministic checks of the workbook rules, the local data
//! round-trip, and the ChatGPT / MCP extension. It prints a short report and
//! exits; no window is opened and no network is contacted.

use crate::data::{self, Workspace};
use crate::json;
use crate::model;
use crate::{ai, mcp, mcp_server};
use std::sync::{Arc, Mutex};

pub fn run() -> bool {
    let reference = data::load_reference();
    let questions = &reference.questions;
    let statuses = &reference.statuses;
    let mut ok = 0usize;
    let mut fail = 0usize;
    let mut check = |name: &str, cond: bool, detail: String| {
        if cond {
            ok += 1;
            println!(
                "[ok] {name}{}",
                if detail.is_empty() {
                    String::new()
                } else {
                    format!(" — {detail}")
                }
            );
        } else {
            fail += 1;
            println!(
                "[ÉCHEC] {name}{}",
                if detail.is_empty() {
                    String::new()
                } else {
                    format!(" — {detail}")
                }
            );
        }
    };

    println!("Risk Plus 3.2 — autotest");
    println!("Référence : {} questions", questions.len());
    check(
        "125 questions",
        questions.len() == 125,
        format!("{}", questions.len()),
    );
    check(
        "5 thèmes × 25 questions",
        model::THEMES
            .iter()
            .all(|t| questions.iter().filter(|q| q.theme == *t).count() == 25),
        String::new(),
    );
    check(
        "6 statuts du classeur",
        statuses.len() == 6,
        statuses.join(" · "),
    );
    check(
        "3 statuts d'action",
        reference.action_statuses.len() == 3,
        reference.action_statuses.join(" · "),
    );

    let ws: Workspace = data::demo_workspace(questions, model::ACTION_SLOT_LIMIT);
    let idx = model::active_index(&ws);
    let st = ws.dossiers[idx].state.clone();
    let m = model::compute_metrics(&st, questions, statuses);
    check(
        "démo : 125 prévues",
        m.planned == 125,
        format!("{}", m.planned),
    );
    check(
        "démo : 25 évaluées",
        m.evaluated == 25,
        format!("{}", m.evaluated),
    );
    check(
        "démo : 20 % d'avancement",
        (m.progress.unwrap_or(0.0) * 100.0).round() == 20.0,
        model::pct(m.progress),
    );
    check(
        "démo : 92 % de points satisfaits",
        (m.conformity.unwrap_or(0.0) * 100.0).round() == 92.0,
        model::pct(m.conformity),
    );
    check(
        "démo : 2 non-conformités mineures",
        model::nc_total(&m) == 2,
        format!("{}", model::nc_total(&m)),
    );
    check(
        "démo : 2 risques prioritaires",
        m.priority_indices.len() == 2,
        format!("{}", m.priority_indices.len()),
    );

    // Scope rule: one framework = 25 common + 25 specific.
    let mut single = st.clone();
    single.meta.scopes = 1;
    let m1 = model::compute_metrics(&single, questions, statuses);
    check(
        "1 référentiel = 50 questions prévues",
        m1.planned == 50,
        format!("{}", m1.planned),
    );

    // Risk rules from the workbook.
    if st.risks.len() >= 2 {
        let ex1 = st.risks.iter().find(|r| r.title.starts_with("EX1")).cloned();
        let ex2 = st.risks.iter().find(|r| r.title.starts_with("EX2")).cloned();
        if let Some(r) = &ex1 {
            check(
                "EX1 : gravité 4",
                model::risk_gravity(r) == Some(4),
                format!("{:?}", model::risk_gravity(r)),
            );
            check(
                "EX1 : criticité 20",
                model::risk_criticality(r) == Some(20),
                format!("{:?}", model::risk_criticality(r)),
            );
            check(
                "EX1 : priorité 80 %",
                (model::risk_priority(r).unwrap_or(0.0) * 100.0).round() == 80.0,
                model::pct(model::risk_priority(r)),
            );
            check("EX1 : admissible", model::risk_admissible(r, true), String::new());
        } else {
            check("EX1 présent", false, "risque exemple absent".into());
        }
        if let Some(r) = &ex2 {
            check(
                "EX2 : gravité 5",
                model::risk_gravity(r) == Some(5),
                format!("{:?}", model::risk_gravity(r)),
            );
            check(
                "EX2 : criticité 25",
                model::risk_criticality(r) == Some(25),
                format!("{:?}", model::risk_criticality(r)),
            );
            check(
                "EX2 : priorité 100 %",
                (model::risk_priority(r).unwrap_or(0.0) * 100.0).round() == 100.0,
                model::pct(model::risk_priority(r)),
            );
        }
        let order: Vec<i64> = m.priority_indices.iter().map(|i| st.risks[*i].id).collect();
        let expected: Vec<i64> = if let (Some(a), Some(b)) = (&ex1, &ex2) {
            if model::risk_priority_sort_key(a) <= model::risk_priority_sort_key(b) {
                vec![a.id, b.id]
            } else {
                vec![b.id, a.id]
            }
        } else {
            vec![]
        };
        check("classement 6×M+5−G", order == expected, format!("{:?}", order));
    }

    let bands = [
        (25, "Critique"),
        (20, "Majeur"),
        (12, "Important"),
        (6, "Faible"),
        (1, "Mineur"),
        (0, "Non coté"),
    ];
    for (value, label) in bands {
        check(
            &format!("bande {value} = {label}"),
            model::risk_level(Some(value)).label == label,
            model::risk_level(Some(value)).label,
        );
    }

    // Action rules.
    let action = crate::data::Action {
        question: Some("Q01".into()),
        text: "Action".into(),
        owner: "Pilote".into(),
        deadline: "6 mois".into(),
        progress: "À faire".into(),
    };
    let (label, _) = model::action_check(
        &st,
        questions,
        &action,
        statuses,
        crate::date::today(),
    );
    check(
        "échéance libre refusée",
        label.starts_with("Compléter"),
        label.clone(),
    );
    let mut done = action.clone();
    done.deadline = crate::date::format_fr(crate::date::today().add_days(30));
    done.progress = "Réalisée".into();
    let (label, _) = model::action_check(&st, questions, &done, statuses, crate::date::today());
    check("action réalisée", label == "Réalisée", label);

    // DUERP summary of the sample.
    let d = model::compute_duerp(&st, &reference.legal);
    check(
        "DUERP : 8 risques",
        d.rows.len() == 8,
        format!("{}", d.rows.len()),
    );
    check(
        "DUERP : 4 unités",
        st.duerp.units.len() == 4,
        format!("{}", st.duerp.units.len()),
    );
    check(
        "DUERP : 8 risques à criticité élevée",
        d.high_count == 8,
        format!("{}", d.high_count),
    );
    check(
        "DUERP : 10/12 preuves suivies",
        d.compliance_done == 10 && d.compliance_count == 12,
        format!("{}/{}", d.compliance_done, d.compliance_count),
    );

    // Objectives.
    if let Some(o) = st.objectives.first() {
        let checks = model::objective_checks(o);
        check("objectif 1 : S", checks.s.valid, String::new());
        check("objectif 1 : M", checks.m.valid, String::new());
        check("objectif 1 : A", checks.a.valid, String::new());
        check("objectif 1 : R", checks.r.valid, String::new());
        check("objectif 1 : T", checks.t.valid, String::new());
        check(
            "objectif 1 : avancement 50 %",
            (model::objective_progress(o) * 100.0).round() == 50.0,
            model::pct(Some(model::objective_progress(o))),
        );
    } else {
        check(
            "objectifs de démonstration",
            false,
            "aucun objectif".into(),
        );
    }

    // JSON round-trip of the whole workspace.
    let text = json::write(&data::workspace_to_json(&ws), true);
    let parsed = json::parse(&text);
    match parsed {
        Ok(root) => {
            let ws2 = data::workspace_from_json(&root, questions, model::ACTION_SLOT_LIMIT);
            let restored = &ws2.dossiers[model::active_index(&ws2)].state;
            check(
                "aller-retour JSON : dossiers",
                ws2.dossiers.len() == ws.dossiers.len(),
                format!("{}", ws2.dossiers.len()),
            );
            check(
                "aller-retour JSON : questions",
                restored.audit.len() == 125,
                format!("{}", restored.audit.len()),
            );
            check(
                "aller-retour JSON : risques",
                restored.risks.len() == st.risks.len(),
                format!("{}", restored.risks.len()),
            );
            check(
                "aller-retour JSON : DUERP",
                restored.duerp.risks.len() == st.duerp.risks.len(),
                format!("{}", restored.duerp.risks.len()),
            );
            check(
                "aller-retour JSON : objectifs",
                restored.objectives.len() == st.objectives.len(),
                format!("{}", restored.objectives.len()),
            );
        }
        Err(e) => check("relecture JSON", false, e),
    }

    // Document exports.
    let quality = model::export_quality_html(&st, questions, statuses);
    check(
        "export synthèse HTML",
        quality.contains("Synthèse du diagnostic qualité") && quality.len() > 2000,
        format!("{} octets", quality.len()),
    );
    let rapport =
        model::export_doc_html(model::DocKind::Rapport, &st.rapport, &st, questions, statuses);
    check(
        "export rapport HTML",
        rapport.contains("Rapport d'étonnement") && rapport.len() > 500,
        format!("{} octets", rapport.len()),
    );
    let duerp_html = model::duerp_html(&st, &reference.legal, &d);
    check(
        "export DUERP HTML",
        duerp_html.contains("Document unique") && duerp_html.len() > 2000,
        format!("{} octets", duerp_html.len()),
    );

    // The KiB rule read in the reference installer at 0x411c6d: shift right by
    // 10, omit a zero result (under 1 KiB), saturate at 0xFFFFFFFF.
    check(
        "taille locale : octets >> 10 (règle 0x411c6d)",
        data::kib_from_bytes(0).is_none()
            && data::kib_from_bytes(1023).is_none()
            && data::kib_from_bytes(1024) == Some(1)
            && data::kib_from_bytes(3 * 1024 * 1024 * 1024) == Some(3 * 1024 * 1024)
            && data::kib_from_bytes(u64::MAX) == Some(u32::MAX),
        String::new(),
    );
    // The same rule with Burn's two 32-bit words: (lo >> 10) | (hi << 22),
    // omitted while zero, saturated when the high word crosses ten bits.
    check(
        "taille estimée : mots 32 bits (règle 0x411c6d)",
        data::estimated_size_kib(0, 0).is_none()
            && data::estimated_size_kib(1023, 0).is_none()
            && data::estimated_size_kib(1024, 0) == Some(1)
            && data::estimated_size_kib(0, 1) == Some(1 << 22)
            && data::estimated_size_kib(0, 1023) == Some(1023 << 22)
            && data::estimated_size_kib(0, 1024) == Some(u32::MAX),
        String::new(),
    );
    // BundleVersion is %hu.%hu.%hu.%hu with high/low of the first dword, then
    // high/low of the second (0x411c6d).
    check(
        "version à quatre nombres (règle 0x411c6d)",
        data::bundle_version(0x0003_0002, 0) == "3.2.0.0"
            && data::bundle_version(0x1234_5678, 0x9abc_def0)
                == "4660.22136.39612.57072",
        data::bundle_version(0x0003_0002, 0),
    );
    // Cache is no/yes/always only (0x40fc13); the execution modes are the nine
    // names of 0x4159c4 and everything else is Invalid.
    check(
        "cache et modes d'exécution (règles 0x40fc13, 0x4159c4)",
        data::cache_mode("no") == Some(0)
            && data::cache_mode("YES") == Some(1)
            && data::cache_mode(" always ") == Some(2)
            && data::cache_mode("parfois").is_none()
            && data::action_mode_label(0) == "None"
            && data::action_mode_label(4) == "Modify"
            && data::action_mode_label(8) == "Patch"
            && data::action_mode_label(9) == "Invalid",
        format!("{} modes · 65 variables", data::ACTION_MODES.len()),
    );

    // ------------------------------------------------ ChatGPT and MCP link
    let context = ai::context_pack(&ws, questions, statuses, &reference.legal);
    check(
        "contexte ChatGPT : dossier et risques",
        context.contains(&st.meta.entreprise) && context.contains("## Risques"),
        format!("{} caractères", context.chars().count()),
    );
    check(
        "contexte ChatGPT : plafond 12 000",
        context.chars().count() <= ai::MAX_CONTEXT_CHARS + 40,
        format!("{}", context.chars().count()),
    );
    let body = ai::request_body(ai::DEFAULT_MODEL, "Consignes", "Bonjour");
    let body_ok = json::parse(&body)
        .map(|root| {
            root.s("model") == ai::DEFAULT_MODEL
                && !root.b_or("store", true)
                && root.s("input") == "Bonjour"
        })
        .unwrap_or(false);
    check(
        "requête ChatGPT : modèle, entrée, sans stockage",
        body_ok,
        String::new(),
    );
    check(
        "adresse OpenAI https",
        ai::parse_url(ai::DEFAULT_ENDPOINT)
            .map(|u| u.tls && u.host == "api.openai.com" && u.path == "/v1/responses")
            .unwrap_or(false),
        String::new(),
    );
    check(
        "adresse locale http",
        ai::parse_url("http://127.0.0.1:1234/v1/responses")
            .map(|u| !u.tls && u.port == 1234)
            .unwrap_or(false),
        String::new(),
    );
    check(
        "clé API masquée",
        !ai::redact("Erreur sk-secret-123", "sk-secret-123").contains("sk-secret-123"),
        String::new(),
    );
    let sample = json::parse(
        r#"{"output":[{"type":"reasoning"},{"type":"message","content":[{"type":"output_text","text":"Bonjour"}]}]}"#,
    )
    .unwrap();
    check(
        "réponse ChatGPT lue",
        ai::extract_output(&sample).as_deref() == Some("Bonjour"),
        String::new(),
    );
    let err = json::parse(r#"{"error":{"message":"Clé invalide"}}"#).unwrap();
    check(
        "erreur ChatGPT lue",
        ai::extract_error(&err, 401).contains("invalide"),
        String::new(),
    );
    check(
        "contexte plafonné",
        ai::cap_context("a".repeat(20_000)).chars().count() <= ai::MAX_CONTEXT_CHARS + 40,
        String::new(),
    );

    let token = "0123456789abcdef0123456789abcdef".to_string();
    let mcp_shared = Arc::new(Mutex::new(mcp::Shared::new(
        ws.clone(),
        reference.clone(),
        token.clone(),
        true,
    )));
    check(
        "MCP : 14 outils",
        mcp::TOOLS.len() == 14,
        format!("{}", mcp::TOOLS.len()),
    );
    let init_req = json::parse(
        r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}"#,
    )
    .unwrap();
    let init = mcp::handle(&mcp_shared, &init_req);
    check(
        "MCP : initialize",
        init.get("result").get("serverInfo").s("name") == "risk-plus",
        init.get("result").s("protocolVersion"),
    );
    let list_req = json::parse(r#"{"jsonrpc":"2.0","id":2,"method":"tools/list"}"#).unwrap();
    let list = mcp::handle(&mcp_shared, &list_req);
    check(
        "MCP : tools/list complet",
        list.get("result").arr("tools").len() == mcp::TOOLS.len()
            && list
                .get("result")
                .arr("tools")
                .iter()
                .all(|t| t.has("inputSchema")),
        format!("{}", list.get("result").arr("tools").len()),
    );
    let before = mcp_shared
        .lock()
        .map(|s| s.ws.dossiers[model::active_index(&s.ws)].state.risks.len())
        .unwrap_or(0);
    let add_req = json::parse(
        r#"{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"riskplus_add_risk","arguments":{"title":"Test MCP","frequency":4,"social":4,"economic":3,"environmental":2,"control":2}}}"#,
    )
    .unwrap();
    let added = mcp::handle(&mcp_shared, &add_req);
    let after = mcp_shared
        .lock()
        .map(|s| s.ws.dossiers[model::active_index(&s.ws)].state.risks.len())
        .unwrap_or(0);
    check(
        "MCP : écriture appliquée",
        !added.get("result").get("isError").as_bool() && after == before + 1,
        format!("{before} → {after}"),
    );
    let unknown_req = json::parse(
        r#"{"jsonrpc":"2.0","id":4,"method":"tools/call","params":{"name":"inexistant","arguments":{}}}"#,
    )
    .unwrap();
    let unknown = mcp::handle(&mcp_shared, &unknown_req);
    check(
        "MCP : outil inconnu signalé",
        unknown.get("result").get("isError").as_bool(),
        String::new(),
    );
    check(
        "MCP : jeton Bearer",
        mcp::check_bearer(&format!("Bearer {token}"), &token)
            && !mcp::check_bearer("Bearer faux", &token),
        String::new(),
    );

    let http_shared = Arc::new(Mutex::new(mcp::Shared::new(
        ws.clone(),
        reference.clone(),
        "test-token-0123456789abcdef".into(),
        true,
    )));
    match mcp_server::start(http_shared, 0) {
        Ok(server) => {
            let body = r#"{"jsonrpc":"2.0","id":9,"method":"initialize","params":{"protocolVersion":"2025-06-18"}}"#;
            let authorised = format!(
                "POST /mcp HTTP/1.1\r\nHost: 127.0.0.1\r\nAuthorization: Bearer test-token-0123456789abcdef\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                body.len(),
                body
            );
            let response =
                mcp_server::http_roundtrip(server.port, &authorised).unwrap_or_default();
            check(
                "MCP HTTP : initialize",
                response.starts_with("HTTP/1.1 200") && response.contains("\"name\":\"risk-plus\""),
                format!("{} octets", response.len()),
            );
            let refused = format!(
                "POST /mcp HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                body.len(),
                body
            );
            let response =
                mcp_server::http_roundtrip(server.port, &refused).unwrap_or_default();
            check(
                "MCP HTTP : jeton exigé",
                response.starts_with("HTTP/1.1 401"),
                String::new(),
            );
            let health = mcp_server::http_roundtrip(
                server.port,
                "GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n",
            )
            .unwrap_or_default();
            check(
                "MCP HTTP : /health",
                health.starts_with("HTTP/1.1 200") && health.contains("\"ok\":true"),
                String::new(),
            );
        }
        Err(e) => check("MCP HTTP : démarrage", false, e),
    }

    // A real file write/read of the workspace, beside the program (the place
    // where the application actually saves; the OS temp folder may be locked).
    let base = std::env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .or_else(|| std::env::current_dir().ok())
        .unwrap_or_else(std::env::temp_dir);
    let path = base.join("risk-plus-selftest.json");
    if std::fs::write(&path, &text).is_ok() {
        let read = std::fs::read_to_string(&path).unwrap_or_default();
        check(
            "écriture/lecture disque",
            read.len() > 10_000,
            format!("{} octets", read.len()),
        );
        let _ = std::fs::remove_file(&path);
    } else {
        check("écriture/lecture disque", false, "écriture impossible".into());
    }

    println!();
    println!("RÉSULTAT : {ok} contrôle(s) réussi(s), {fail} échec(s)");
    fail == 0
}
