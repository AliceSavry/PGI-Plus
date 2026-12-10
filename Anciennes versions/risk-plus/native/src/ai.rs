//! Native ChatGPT link: a Responses API client with no external HTTP crate.
//!
//! On Windows the system WinHTTP stack is called directly, so HTTPS and the
//! machine's proxy settings work without adding a dependency to the offline
//! build. Plain-HTTP OpenAI-compatible endpoints (a local gateway, for
//! example) use a small TCP client on every platform. The module also builds
//! the compact French context that is sent to ChatGPT and exposed through MCP.
//!
//! This is an application extension: the workbook has no native code and no
//! ChatGPT logic. MECHANICS.md §23 records the constants below.

use crate::data::{Legal, Question, Workspace};
use crate::json::{self, J};
use std::fmt::Write as _;
use std::io::{Read, Write};
use std::path::PathBuf;
use std::time::Duration;

pub const DEFAULT_ENDPOINT: &str = "https://api.openai.com/v1/responses";
/// Default model shown to the person. Accounts differ; the field stays editable.
pub const DEFAULT_MODEL: &str = "gpt-6.2-sol";
/// The context pack is capped so a long diagnostic never blows the request.
pub const MAX_CONTEXT_CHARS: usize = 12_000;
pub const MAX_RESPONSE_BYTES: usize = 4 * 1024 * 1024;
pub const DEFAULT_PORT: u16 = 8787;
pub const CONFIG_FILE: &str = "risk_plus_chatgpt.json";

/// Standing rules sent as the Responses API `instructions` field.
pub const INSTRUCTIONS: &str = "Tu es un consultant qualité, risques et santé-sécurité qui aide une PME française. \
Réponds toujours en français, de façon concrète et concise. Appuie chaque conseil sur le contexte Risk Plus fourni \
(diagnostic, risques, actions, DUERP, objectifs). Ne prétends jamais avoir modifié l'application : tu proposes, \
la personne décide. Quand une donnée manque, dis-le au lieu de l'inventer. Tu n'es ni un certificateur ni un \
conseil juridique.";

#[derive(Clone, Debug)]
pub struct ChatGptConfig {
    pub api_key: String,
    pub model: String,
    pub endpoint: String,
    pub port: u16,
    pub token: String,
    pub require_token: bool,
    pub auto_start: bool,
}

impl Default for ChatGptConfig {
    fn default() -> Self {
        ChatGptConfig {
            api_key: String::new(),
            model: DEFAULT_MODEL.into(),
            endpoint: DEFAULT_ENDPOINT.into(),
            port: DEFAULT_PORT,
            token: new_token(),
            require_token: true,
            auto_start: false,
        }
    }
}

/// The ChatGPT panel's session state. The API key lives only in `config`; it is
/// never written into the workspace JSON nor into MECHANICS.md.
pub struct AiState {
    pub config: ChatGptConfig,
    pub prompt: String,
    pub answer: String,
    pub error: String,
    pub pending: Option<std::sync::mpsc::Receiver<Result<String, String>>>,
    pub show_key: bool,
    pub show_context: bool,
    pub context_chars: usize,
    pub last_model: String,
}

impl AiState {
    pub fn load(save_path: &str) -> Self {
        let config = load_config(save_path);
        let context_chars = 0;
        AiState {
            config,
            prompt: String::new(),
            answer: String::new(),
            error: String::new(),
            pending: None,
            show_key: false,
            show_context: false,
            context_chars,
            last_model: String::new(),
        }
    }

    pub fn busy(&self) -> bool {
        self.pending.is_some()
    }
}

// ------------------------------------------------------------------ config

pub fn config_path(save_path: &str) -> PathBuf {
    let p = PathBuf::from(save_path);
    let dir = p
        .parent()
        .filter(|d| !d.as_os_str().is_empty())
        .map(|d| d.to_path_buf())
        .unwrap_or_else(|| std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")));
    dir.join(CONFIG_FILE)
}

pub fn load_config(save_path: &str) -> ChatGptConfig {
    let mut cfg = ChatGptConfig::default();
    let path = config_path(save_path);
    let Ok(text) = std::fs::read_to_string(&path) else {
        return cfg;
    };
    let Ok(root) = json::parse(&text) else {
        return cfg;
    };
    if !root.s("model").trim().is_empty() {
        cfg.model = root.s("model");
    }
    if !root.s("endpoint").trim().is_empty() {
        cfg.endpoint = root.s("endpoint");
    }
    let port = root.i("port");
    if (1024..=65535).contains(&port) {
        cfg.port = port as u16;
    }
    let token = root.s("token");
    if token.len() == 32 && token.chars().all(|ch| ch.is_ascii_hexdigit()) {
        cfg.token = token;
    }
    cfg.auto_start = root.b_or("auto_start", false);
    cfg
}

pub fn save_config(save_path: &str, cfg: &ChatGptConfig) -> Result<(), String> {
    let mut root = J::Obj(Vec::new());
    root.set("model", J::str(cfg.model.clone()));
    root.set("endpoint", J::str(cfg.endpoint.clone()));
    root.set("port", J::num(cfg.port as u32));
    root.set("token", J::str(cfg.token.clone()));
    root.set("auto_start", J::Bool(cfg.auto_start));
    let path = config_path(save_path);
    std::fs::write(&path, json::write(&root, true))
        .map_err(|e| format!("Écriture de {} impossible : {e}", path.display()))
}

/// A 128-bit secret for the local bridge.
pub fn new_token() -> String {
    let mut bytes = [0; 16];
    getrandom::fill(&mut bytes).expect("secure random source unavailable");
    bytes.iter().map(|byte| format!("{byte:02x}")).collect()
}

// ------------------------------------------------------------------ context

fn clip(text: &str, max: usize) -> String {
    let text = text.trim().replace(['\r', '\n'], " ");
    if text.chars().count() <= max {
        text
    } else {
        let kept: String = text.chars().take(max.saturating_sub(1)).collect();
        format!("{kept}…")
    }
}

pub fn cap_context(mut text: String) -> String {
    if text.chars().count() <= MAX_CONTEXT_CHARS {
        return text;
    }
    let kept: String = text.chars().take(MAX_CONTEXT_CHARS - 30).collect();
    text = kept;
    text.push_str("\n\n[contexte tronqué par Risk Plus]");
    text
}

/// A compact, readable context for ChatGPT. It carries the active dossier only,
/// never the API key and never another dossier's data.
pub fn context_pack(
    ws: &Workspace,
    questions: &[Question],
    statuses: &[String],
    legal: &Legal,
) -> String {
    let idx = crate::model::active_index(ws);
    let Some(d) = ws.dossiers.get(idx) else {
        return "# Risk Plus\nAucun dossier ouvert.".to_string();
    };
    let st = &d.state;
    let m = crate::model::compute_metrics(st, questions, statuses);
    let duerp = crate::model::compute_duerp(st, legal);
    let objectives = crate::model::compute_objectives(st);
    let qi = crate::model::quality_index(st, questions, statuses);
    let mut s = String::new();
    s.push_str("# Risk Plus — contexte du dossier actif\n\n");
    let _ = writeln!(s, "## Identité");
    let _ = writeln!(s, "- Entreprise : {}", if st.meta.entreprise.trim().is_empty() { "(non renseignée)" } else { st.meta.entreprise.trim() });
    let _ = writeln!(s, "- Site : {}", if st.meta.site.trim().is_empty() { "(non renseigné)" } else { st.meta.site.trim() });
    let _ = writeln!(s, "- Activité : {}", if st.meta.activite.trim().is_empty() { "(non renseignée)" } else { st.meta.activite.trim() });
    let _ = writeln!(s, "- Effectif : {}", st.meta.effectif);
    let _ = writeln!(s, "- Diagnostic : {} ({})", d.diagnostic_label, d.diagnostic_date);
    let _ = writeln!(s, "- Périmètre : {}", crate::model::scope_summary(st));
    let _ = writeln!(s, "- Dossier : {}", d.name);
    s.push_str("\n## Synthèse\n");
    let _ = writeln!(s, "- Questions prévues : {} · évaluées : {} · documentées : {}", m.planned, m.evaluated, m.documented);
    let _ = writeln!(s, "- Avancement : {} · points satisfaits : {}", crate::model::pct(m.progress), crate::model::pct(m.conformity));
    let _ = writeln!(s, "- Non-conformités : {} majeure(s), {} mineure(s)", m.nc_major, m.nc_minor);
    let _ = writeln!(s, "- Indice qualité : {:.0}/100", qi.index);
    let _ = writeln!(s, "- Risques : {} · prioritaires retenus : {} · critiques : {}", m.risks_total, m.priority_indices.len(), m.risks_critique);
    let _ = writeln!(s, "- DUERP : {} risque(s) professionnel(s), {} à criticité élevée, {} unité(s)", duerp.rows.len(), duerp.high_count, st.duerp.units.len());
    let _ = writeln!(s, "- Objectifs SMART : {} actif(s), avancement moyen {}", objectives.active, crate::model::pct(objectives.avg_progress));
    s.push_str("\n## Risques (les plus prioritaires d'abord)\n");
    let mut order: Vec<usize> = (0..st.risks.len()).collect();
    order.sort_by_key(|i| crate::model::risk_priority_sort_key(&st.risks[*i]));
    for (rank, i) in order.iter().take(20).enumerate() {
        let r = &st.risks[*i];
        let g = crate::model::risk_gravity(r).unwrap_or(0);
        let c = crate::model::risk_criticality(r).unwrap_or(0);
        let level = crate::model::risk_level(crate::model::risk_criticality(r));
        let pr = crate::model::risk_priority(r).map(|v| (v * 100.0).round() as i64).unwrap_or(0);
        let _ = writeln!(
            s,
            "- {} {} : F{} × G{} = {} ({}), priorité {} %, maîtrise {}/5, responsable {}, échéance {}, titre « {} »",
            crate::model::risk_ref(rank + 1),
            clip(&r.category, 40),
            r.frequency,
            g,
            c,
            level.label,
            pr,
            r.control,
            if r.owner.trim().is_empty() { "(à définir)" } else { r.owner.trim() },
            if r.deadline.trim().is_empty() { "(à définir)" } else { r.deadline.trim() },
            clip(&r.title, 120),
        );
        if !r.plan.trim().is_empty() {
            let _ = writeln!(s, "  plan : {}", clip(&r.plan, 160));
        }
    }
    if st.risks.len() > 20 {
        let _ = writeln!(s, "- … et {} autre(s) risque(s).", st.risks.len() - 20);
    }
    s.push_str("\n## Plan d'actions\n");
    let mut shown = 0;
    for (i, a) in st.actions.iter().enumerate() {
        if a.text.trim().is_empty() {
            continue;
        }
        shown += 1;
        let _ = writeln!(
            s,
            "- Action {} : {} · responsable {} · échéance {} · avancement {}{}",
            i + 1,
            clip(&a.text, 130),
            if a.owner.trim().is_empty() { "(à définir)" } else { a.owner.trim() },
            if a.deadline.trim().is_empty() { "(à définir)" } else { a.deadline.trim() },
            a.progress,
            a.question.as_ref().map(|q| format!(" · question {q}")).unwrap_or_default(),
        );
    }
    if shown == 0 {
        s.push_str("- Aucune action renseignée.\n");
    }
    s.push_str("\n## Points à vérifier (non-conformités et améliorations)\n");
    let mut gaps = 0;
    for (i, q) in questions.iter().enumerate() {
        if !crate::model::is_active(st, q) {
            continue;
        }
        let Some(entry) = st.audit.get(i) else { continue };
        if entry.status == "NC majeure" || entry.status == "NC mineure" || entry.status == "Amélioration" {
            gaps += 1;
            if gaps > 20 {
                continue;
            }
            let _ = writeln!(
                s,
                "- {} [{}] {} — constat : {}",
                q.code,
                entry.status,
                clip(&crate::model::question_body(&q.question), 110),
                if entry.finding.trim().is_empty() { "(aucun constat saisi)".to_string() } else { clip(&entry.finding, 150) },
            );
        }
    }
    if gaps == 0 {
        s.push_str("- Aucun écart saisi.\n");
    } else if gaps > 20 {
        let _ = writeln!(s, "- … et {} autre(s) écart(s).", gaps - 20);
    }
    s.push_str("\n## Objectifs SMART\n");
    for o in st.objectives.iter().take(10) {
        let c = crate::model::objective_checks(o);
        let letters: String = ['S', 'M', 'A', 'R', 'T']
            .iter()
            .map(|l| if crate::model::objective_letter(&c, *l) { *l } else { '·' })
            .collect();
        let _ = writeln!(
            s,
            "- {} · {} · responsable {} · échéance {} · avancement {} % · lettres {}",
            clip(&o.title, 120),
            o.status,
            if o.owner.trim().is_empty() { "(à définir)" } else { o.owner.trim() },
            if o.t.deadline.trim().is_empty() { "(à définir)" } else { o.t.deadline.trim() },
            (crate::model::objective_progress(o) * 100.0).round() as i64,
            letters,
        );
        if !o.m.indicator.trim().is_empty() {
            let _ = writeln!(s, "  indicateur : {} · cible {}", clip(&o.m.indicator, 80), clip(&o.m.target, 60));
        }
    }
    if st.objectives.is_empty() {
        s.push_str("- Aucun objectif.\n");
    }
    s.push_str("\n## DUERP — unités et risques\n");
    for u in st.duerp.units.iter().take(8) {
        let count = st.duerp.risks.iter().filter(|r| r.unit_id == u.id).count();
        let _ = writeln!(s, "- Unité {} : {} risque(s), effectif {}", clip(&u.name, 70), count, u.effectif);
    }
    for r in st.duerp.risks.iter().take(15) {
        let score = if r.frequency > 0 && r.gravity > 0 { Some(r.frequency * r.gravity) } else { None };
        let _ = writeln!(
            s,
            "- {} · F{} × G{} = {} · statut {} · prévention : {}",
            clip(&r.title, 100),
            r.frequency,
            r.gravity,
            score.map(|v| v.to_string()).unwrap_or_else(|| "non coté".into()),
            r.status,
            if r.prevention.trim().is_empty() { "(à compléter)".to_string() } else { clip(&r.prevention, 120) },
        );
    }
    s.push_str("\n## Consigne de travail\n");
    s.push_str("Utilise uniquement ces données. Signale les informations manquantes. \
Propose des formulations prêtes à relire, adaptées à une PME, sans jargon inutile. \
Les propositions ne sont pas appliquées automatiquement dans Risk Plus.");
    cap_context(s)
}

/// The text sent as `input`: the context plus the person's question.
pub fn prompt_input(context: &str, prompt: &str) -> String {
    format!("{context}\n\n## Demande de la personne\n{}", prompt.trim())
}

// ------------------------------------------------------------------ request

pub fn request_body(model: &str, instructions: &str, input: &str) -> String {
    let mut root = J::Obj(Vec::new());
    root.set("model", J::str(model));
    root.set("instructions", J::str(instructions));
    root.set("input", J::str(input));
    // The diagnostic is private: do not ask OpenAI to store the response.
    root.set("store", J::Bool(false));
    json::write(&root, false)
}

pub fn extract_output(root: &J) -> Option<String> {
    let direct = root.s("output_text");
    if !direct.trim().is_empty() {
        return Some(direct);
    }
    let mut text = String::new();
    for item in root.arr("output") {
        if item.s("type") != "message" {
            continue;
        }
        for part in item.arr("content") {
            if part.s("type") == "output_text" || part.s("type") == "text" {
                let t = part.s("text");
                if !t.is_empty() {
                    if !text.is_empty() {
                        text.push_str("\n\n");
                    }
                    text.push_str(&t);
                }
            }
        }
    }
    if text.trim().is_empty() {
        None
    } else {
        Some(text)
    }
}

pub fn extract_error(root: &J, status: u16) -> String {
    let message = root.get("error").s("message");
    if !message.trim().is_empty() {
        return message;
    }
    let detail = root.s("message");
    if !detail.trim().is_empty() {
        return detail;
    }
    format!("le service a répondu {status} sans message exploitable")
}

/// Removes a secret from anything shown or logged. The API key must never be
/// echoed by an error message, a screenshot or the MCP journal.
pub fn redact(text: &str, secret: &str) -> String {
    let mut out = text.to_string();
    if !secret.trim().is_empty() {
        out = out.replace(secret.trim(), "sk-••••");
    }
    out
}

#[derive(Clone, Debug)]
pub struct Url {
    pub tls: bool,
    pub host: String,
    pub port: u16,
    pub path: String,
}

pub fn parse_url(url: &str) -> Result<Url, String> {
    let (scheme, rest) = url
        .split_once("://")
        .ok_or_else(|| "Adresse invalide : elle doit commencer par https:// ou http://".to_string())?;
    let tls = match scheme.to_ascii_lowercase().as_str() {
        "https" => true,
        "http" => false,
        other => return Err(format!("Schéma « {other} » non pris en charge (https ou http)")),
    };
    let (authority, path) = match rest.find('/') {
        Some(i) => (&rest[..i], &rest[i..]),
        None => (rest, "/"),
    };
    if authority.trim().is_empty() {
        return Err("Adresse invalide : nom d'hôte manquant".into());
    }
    let (host, port) = match authority.rsplit_once(':') {
        Some((h, p)) if !h.is_empty() && !h.ends_with(']') => match p.parse::<u16>() {
            Ok(port) => (h.to_string(), port),
            Err(_) => (authority.to_string(), if tls { 443 } else { 80 }),
        },
        _ => (authority.to_string(), if tls { 443 } else { 80 }),
    };
    let path = if path.starts_with('/') {
        path.to_string()
    } else {
        format!("/{path}")
    };
    Ok(Url { tls, host, port, path })
}

pub struct ChatRequest {
    pub endpoint: String,
    pub api_key: String,
    pub model: String,
    pub instructions: String,
    pub input: String,
}

/// Sends the request on a background thread and returns a receiver the UI polls,
/// so the window keeps drawing while ChatGPT answers.
pub fn start(req: ChatRequest) -> std::sync::mpsc::Receiver<Result<String, String>> {
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(send_blocking(&req));
    });
    rx
}

pub fn send_blocking(req: &ChatRequest) -> Result<String, String> {
    if req.api_key.trim().is_empty() {
        return Err("Ajoutez d'abord votre clé API OpenAI.".into());
    }
    let url = parse_url(&req.endpoint)?;
    let body = request_body(&req.model, &req.instructions, &req.input);
    let (status, raw) = post_json(&url, req.api_key.trim(), &body)?;
    let root = json::parse(&raw).unwrap_or(J::Null);
    if !(200..300).contains(&status) {
        return Err(redact(
            &format!("Erreur HTTP {status} : {}", extract_error(&root, status)),
            &req.api_key,
        ));
    }
    match extract_output(&root) {
        Some(text) => Ok(text),
        None => {
            let raw = raw.trim();
            if raw.is_empty() {
                Err("ChatGPT a renvoyé une réponse vide.".into())
            } else if raw.len() > 600 {
                Err(format!(
                    "Réponse non reconnue ({} octets). Vérifiez le modèle et l'adresse.",
                    raw.len()
                ))
            } else {
                Ok(raw.to_string())
            }
        }
    }
}

fn post_json(url: &Url, key: &str, body: &str) -> Result<(u16, String), String> {
    #[cfg(target_os = "windows")]
    {
        winhttp::post(url, key, body)
    }
    #[cfg(not(target_os = "windows"))]
    {
        if url.tls {
            return Err(
                "HTTPS n'est pas disponible dans cette compilation (Windows seulement). \
Utilisez une adresse http:// locale ou le build Windows."
                    .into(),
            );
        }
        http_post_plain(url, key, body)
    }
}

fn http_post_plain(url: &Url, key: &str, body: &str) -> Result<(u16, String), String> {
    use std::net::TcpStream;
    let mut stream = TcpStream::connect((url.host.as_str(), url.port))
        .map_err(|e| format!("Connexion à {}:{} impossible : {e}", url.host, url.port))?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(120)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(30)));
    let request = format!(
        "POST {} HTTP/1.1\r\nHost: {}\r\nContent-Type: application/json\r\nAuthorization: Bearer {}\r\nAccept: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
        url.path,
        url.host,
        key,
        body.as_bytes().len(),
        body
    );
    stream
        .write_all(request.as_bytes())
        .map_err(|e| format!("Envoi impossible : {e}"))?;
    let _ = stream.flush();
    let mut raw = Vec::new();
    stream
        .read_to_end(&mut raw)
        .map_err(|e| format!("Lecture de la réponse impossible : {e}"))?;
    parse_http_response(&raw)
}

fn parse_http_response(raw: &[u8]) -> Result<(u16, String), String> {
    let split = raw
        .windows(4)
        .position(|w| w == b"\r\n\r\n")
        .ok_or_else(|| "Réponse HTTP illisible.".to_string())?;
    let head = String::from_utf8_lossy(&raw[..split]);
    let mut lines = head.split("\r\n");
    let status_line = lines.next().unwrap_or("");
    let status = status_line
        .split_whitespace()
        .nth(1)
        .and_then(|v| v.parse::<u16>().ok())
        .ok_or_else(|| "Statut HTTP illisible.".to_string())?;
    let chunked = head
        .to_ascii_lowercase()
        .lines()
        .any(|l| l.starts_with("transfer-encoding:") && l.contains("chunked"));
    let mut body = raw[split + 4..].to_vec();
    if chunked {
        body = dechunk(&body);
    }
    if body.len() > MAX_RESPONSE_BYTES {
        return Err("Réponse trop volumineuse.".into());
    }
    Ok((status, String::from_utf8_lossy(&body).to_string()))
}

fn dechunk(mut data: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    loop {
        let Some(pos) = data.windows(2).position(|w| w == b"\r\n") else {
            break;
        };
        let size_text = String::from_utf8_lossy(&data[..pos]);
        let size = usize::from_str_radix(size_text.trim().split(';').next().unwrap_or("0"), 16)
            .unwrap_or(0);
        data = &data[pos + 2..];
        if size == 0 || data.len() < size {
            break;
        }
        out.extend_from_slice(&data[..size]);
        data = &data[size..];
        if data.starts_with(b"\r\n") {
            data = &data[2..];
        }
        if out.len() > MAX_RESPONSE_BYTES {
            break;
        }
    }
    out
}

/// Opens a URL in the person's browser. No shell quoting is involved: the
/// arguments are fixed and the URL is one of the constants used by the UI.
pub fn open_url(url: &str) {
    #[cfg(target_os = "windows")]
    {
        let _ = std::process::Command::new("cmd")
            .args(["/C", "start", "", url])
            .spawn();
    }
    #[cfg(target_os = "macos")]
    {
        let _ = std::process::Command::new("open").arg(url).spawn();
    }
    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        let _ = std::process::Command::new("xdg-open").arg(url).spawn();
    }
}

// ------------------------------------------------------------------ WinHTTP

#[cfg(target_os = "windows")]
mod winhttp {
    use super::{Url, MAX_RESPONSE_BYTES};
    use std::ffi::c_void;
    use std::ptr::null;

    type Handle = *mut c_void;

    const WINHTTP_QUERY_STATUS_CODE: u32 = 19;
    const WINHTTP_QUERY_FLAG_NUMBER: u32 = 0x2000_0000;
    const WINHTTP_FLAG_SECURE: u32 = 0x0080_0000;

    #[link(name = "winhttp")]
    extern "system" {
        fn WinHttpOpen(
            agent: *const u16,
            access_type: u32,
            proxy: *const u16,
            proxy_bypass: *const u16,
            flags: u32,
        ) -> Handle;
        fn WinHttpConnect(session: Handle, server: *const u16, port: u16, reserved: u32) -> Handle;
        fn WinHttpOpenRequest(
            connect: Handle,
            verb: *const u16,
            object: *const u16,
            version: *const u16,
            referrer: *const u16,
            accept_types: *const *const u16,
            flags: u32,
        ) -> Handle;
        fn WinHttpSendRequest(
            request: Handle,
            headers: *const u16,
            headers_len: u32,
            optional: *const c_void,
            optional_len: u32,
            total_len: u32,
            context: usize,
        ) -> i32;
        fn WinHttpReceiveResponse(request: Handle, reserved: *mut c_void) -> i32;
        fn WinHttpQueryHeaders(
            request: Handle,
            info_level: u32,
            name: *const u16,
            buffer: *mut c_void,
            buffer_len: *mut u32,
            index: *mut u32,
        ) -> i32;
        fn WinHttpReadData(
            request: Handle,
            buffer: *mut c_void,
            to_read: u32,
            read: *mut u32,
        ) -> i32;
        fn WinHttpSetTimeouts(
            session: Handle,
            resolve: i32,
            connect: i32,
            send: i32,
            receive: i32,
        ) -> i32;
        fn WinHttpCloseHandle(handle: Handle) -> i32;
    }

    struct Guard(Handle);
    impl Drop for Guard {
        fn drop(&mut self) {
            if !self.0.is_null() {
                unsafe {
                    WinHttpCloseHandle(self.0);
                }
            }
        }
    }

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain(std::iter::once(0)).collect()
    }

    fn last_error(step: &str) -> String {
        format!("{step} a échoué (code {})", std::io::Error::last_os_error().raw_os_error().unwrap_or(0))
    }

    pub fn post(url: &Url, key: &str, body: &str) -> Result<(u16, String), String> {
        let agent = wide("Risk Plus/3.2");
        let session = unsafe { WinHttpOpen(agent.as_ptr(), 0, null(), null(), 0) };
        if session.is_null() {
            return Err(last_error("WinHTTP"));
        }
        let session = Guard(session);
        unsafe {
            // Resolve, connect, send, receive: generous but bounded.
            WinHttpSetTimeouts(session.0, 10_000, 15_000, 30_000, 120_000);
        }
        let host = wide(&url.host);
        let connect = unsafe { WinHttpConnect(session.0, host.as_ptr(), url.port, 0) };
        if connect.is_null() {
            return Err(last_error("Connexion WinHTTP"));
        }
        let connect = Guard(connect);
        let verb = wide("POST");
        let object = wide(&url.path);
        let flags = if url.tls { WINHTTP_FLAG_SECURE } else { 0 };
        let request = unsafe {
            WinHttpOpenRequest(
                connect.0,
                verb.as_ptr(),
                object.as_ptr(),
                null(),
                null(),
                null(),
                flags,
            )
        };
        if request.is_null() {
            return Err(last_error("Requête WinHTTP"));
        }
        let request = Guard(request);

        let headers = format!(
            "Content-Type: application/json\r\nAuthorization: Bearer {key}\r\nAccept: application/json\r\n"
        );
        let headers_wide = wide(&headers);
        let header_chars = headers_wide.len().saturating_sub(1) as u32;
        let sent = unsafe {
            WinHttpSendRequest(
                request.0,
                headers_wide.as_ptr(),
                header_chars,
                body.as_ptr() as *const c_void,
                body.len() as u32,
                body.len() as u32,
                0,
            )
        };
        if sent == 0 {
            return Err(last_error("Envoi WinHTTP"));
        }
        if unsafe { WinHttpReceiveResponse(request.0, null_mut()) } == 0 {
            return Err(last_error("Réponse WinHTTP"));
        }
        let mut status: u32 = 0;
        let mut len = std::mem::size_of::<u32>() as u32;
        let ok = unsafe {
            WinHttpQueryHeaders(
                request.0,
                WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                null(),
                &mut status as *mut u32 as *mut c_void,
                &mut len,
                std::ptr::null_mut(),
            )
        };
        if ok == 0 {
            return Err(last_error("Statut WinHTTP"));
        }
        let mut out = Vec::new();
        loop {
            let mut buf = [0u8; 16 * 1024];
            let mut read: u32 = 0;
            let ok = unsafe {
                WinHttpReadData(
                    request.0,
                    buf.as_mut_ptr() as *mut c_void,
                    buf.len() as u32,
                    &mut read,
                )
            };
            if ok == 0 {
                return Err(last_error("Lecture WinHTTP"));
            }
            if read == 0 {
                break;
            }
            out.extend_from_slice(&buf[..read as usize]);
            if out.len() > MAX_RESPONSE_BYTES {
                return Err("Réponse trop volumineuse.".into());
            }
        }
        Ok((status as u16, String::from_utf8_lossy(&out).to_string()))
    }

    fn null_mut() -> *mut c_void {
        std::ptr::null_mut()
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::{Read, Write};
    use std::net::TcpListener;

    #[test]
    fn decodes_chunked_response() {
        let raw = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n5\r\nHello\r\n6\r\n monde\r\n0\r\n\r\n";
        let (status, body) = parse_http_response(raw).unwrap();
        assert_eq!(status, 200);
        assert_eq!(body, "Hello monde");
    }

    #[test]
    fn reads_the_output_items() {
        let root = json::parse(
            r#"{"output":[{"type":"reasoning"},{"type":"message","content":[{"type":"output_text","text":"Bonjour"}]}]}"#,
        )
        .unwrap();
        assert_eq!(extract_output(&root).as_deref(), Some("Bonjour"));
    }

    #[test]
    fn sends_to_a_local_openai_compatible_endpoint() {
        let listener = TcpListener::bind(("127.0.0.1", 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        let server = std::thread::spawn(move || {
            let (mut stream, _) = listener.accept().unwrap();
            let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
            let mut request = Vec::new();
            let mut chunk = [0u8; 4096];
            loop {
                match stream.read(&mut chunk) {
                    Ok(0) => break,
                    Ok(n) => {
                        request.extend_from_slice(&chunk[..n]);
                        if let Some(head_end) = request.windows(4).position(|w| w == b"\r\n\r\n") {
                            let head = String::from_utf8_lossy(&request[..head_end]).to_lowercase();
                            let length = head
                                .lines()
                                .find_map(|line| line.strip_prefix("content-length:"))
                                .and_then(|v| v.trim().parse::<usize>().ok())
                                .unwrap_or(0);
                            if request.len() >= head_end + 4 + length {
                                break;
                            }
                        }
                    }
                    Err(_) => break,
                }
            }
            let body = r#"{"output":[{"type":"message","content":[{"type":"output_text","text":"Bonjour"}]}]}"#;
            let response = format!(
                "HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: {}\r\nConnection: close\r\n\r\n{}",
                body.len(),
                body
            );
            let _ = stream.write_all(response.as_bytes());
            let _ = stream.flush();
        });
        let request = ChatRequest {
            endpoint: format!("http://127.0.0.1:{port}/v1/responses"),
            api_key: "test-key".into(),
            model: "test-model".into(),
            instructions: "Consignes".into(),
            input: "Bonjour".into(),
        };
        let answer = send_blocking(&request).expect("local endpoint should answer");
        assert_eq!(answer, "Bonjour");
        server.join().unwrap();
    }
}
