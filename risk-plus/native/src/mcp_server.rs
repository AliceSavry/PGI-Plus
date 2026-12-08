//! Transports for the MCP gateway: Streamable HTTP on loopback, and the stdio
//! mode used by local MCP clients and OpenAI's Secure MCP Tunnel.
//!
//! The HTTP listener binds 127.0.0.1 only. Every request needs the bearer token
//! when `require_token` is set, so another local program cannot read or change
//! the diagnostic by accident. No outbound connection is made here.

use crate::ai;
use crate::data;
use crate::json::{self, J};
use crate::mcp;
use std::io::{BufRead, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Arc;
use std::time::Duration;

const HEAD_LIMIT: usize = 64 * 1024;

pub struct ServerHandle {
    pub shared: mcp::SharedRef,
    pub port: u16,
    stop: Arc<AtomicBool>,
    join: Option<std::thread::JoinHandle<()>>,
}

impl Drop for ServerHandle {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::SeqCst);
        // Wake the accept loop immediately instead of waiting for its tick.
        let _ = TcpStream::connect(("127.0.0.1", self.port));
        // Give the loop a tick to close its listener, then detach. Joining here
        // could freeze the UI behind a stalled client.
        std::thread::sleep(Duration::from_millis(60));
        self.join.take();
    }
}

pub fn start(shared: mcp::SharedRef, port: u16) -> Result<ServerHandle, String> {
    // A quick stop/start may race the previous accept loop by a few
    // milliseconds; retry before telling the person the port is taken.
    let mut last_error = String::new();
    let mut listener = None;
    for _ in 0..12 {
        match TcpListener::bind(("127.0.0.1", port)) {
            Ok(value) => {
                listener = Some(value);
                break;
            }
            Err(e) => {
                last_error = format!("Impossible d'ouvrir 127.0.0.1:{port} : {e}");
                std::thread::sleep(Duration::from_millis(60));
            }
        }
    }
    let listener = listener.ok_or(last_error)?;
    let actual_port = listener
        .local_addr()
        .map_err(|e| format!("Adresse du port impossible : {e}"))?
        .port();
    listener
        .set_nonblocking(true)
        .map_err(|e| format!("Réglage du port impossible : {e}"))?;
    let stop = Arc::new(AtomicBool::new(false));
    let stop_thread = stop.clone();
    let shared_thread = shared.clone();
    let join = std::thread::Builder::new()
        .name("risk-plus-mcp".into())
        .spawn(move || {
            while !stop_thread.load(Ordering::SeqCst) {
                match listener.accept() {
                    Ok((stream, _)) => {
                        let _ = handle_conn(stream, &shared_thread);
                    }
                    Err(e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                        std::thread::sleep(Duration::from_millis(40));
                    }
                    Err(_) => break,
                }
            }
        })
        .map_err(|e| format!("Démarrage du serveur impossible : {e}"))?;
    Ok(ServerHandle {
        shared,
        port: actual_port,
        stop,
        join: Some(join),
    })
}

/// Sends one raw HTTP request to the loopback gateway and returns the whole
/// response as text. Used by `--selftest` so the transport is exercised without
/// opening a window or reaching the network.
pub fn http_roundtrip(port: u16, request: &str) -> Result<String, String> {
    let mut stream = TcpStream::connect(("127.0.0.1", port))
        .map_err(|e| format!("Connexion au test HTTP impossible : {e}"))?;
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    stream
        .write_all(request.as_bytes())
        .map_err(|e| format!("Envoi du test HTTP impossible : {e}"))?;
    let _ = stream.flush();
    let mut raw = Vec::new();
    stream
        .read_to_end(&mut raw)
        .map_err(|e| format!("Lecture du test HTTP impossible : {e}"))?;
    Ok(String::from_utf8_lossy(&raw).to_string())
}

struct Request {
    method: String,
    path: String,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
}

impl Request {
    fn header(&self, name: &str) -> &str {
        let name = name.to_ascii_lowercase();
        self.headers
            .iter()
            .find(|(k, _)| k == &name)
            .map(|(_, v)| v.as_str())
            .unwrap_or("")
    }
}

struct Response {
    status: u16,
    reason: &'static str,
    headers: Vec<(String, String)>,
    body: Vec<u8>,
}

impl Response {
    fn json(status: u16, reason: &'static str, value: &J) -> Self {
        Response {
            status,
            reason,
            headers: Vec::new(),
            body: json::write(value, false).into_bytes(),
        }
    }
    fn text(status: u16, reason: &'static str, body: impl Into<Vec<u8>>) -> Self {
        Response {
            status,
            reason,
            headers: Vec::new(),
            body: body.into(),
        }
    }
    fn with(mut self, key: &str, value: impl Into<String>) -> Self {
        self.headers.push((key.to_string(), value.into()));
        self
    }
}

fn handle_conn(mut stream: TcpStream, shared: &mcp::SharedRef) -> Result<(), String> {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(15)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(15)));
    let request = match read_request(&mut stream) {
        Ok(req) => req,
        Err(message) => {
            let mut root = J::Obj(Vec::new());
            root.set("error", J::str(message));
            let resp = Response::json(400, "Bad Request", &root);
            let _ = write_response(&mut stream, resp);
            return Ok(());
        }
    };
    let response = route(&request, shared);
    let _ = write_response(&mut stream, response);
    Ok(())
}

fn read_request(stream: &mut TcpStream) -> Result<Request, String> {
    let mut buf = Vec::new();
    let mut head_end = None;
    let mut chunk = [0u8; 4096];
    while head_end.is_none() {
        let n = stream
            .read(&mut chunk)
            .map_err(|e| format!("Lecture de la requête impossible : {e}"))?;
        if n == 0 {
            return Err("Requête vide.".into());
        }
        buf.extend_from_slice(&chunk[..n]);
        if buf.len() > HEAD_LIMIT {
            return Err("En-têtes HTTP trop volumineux.".into());
        }
        head_end = buf.windows(4).position(|w| w == b"\r\n\r\n");
    }
    let end = head_end.unwrap();
    let head = String::from_utf8_lossy(&buf[..end]).to_string();
    let mut lines = head.split("\r\n");
    let request_line = lines.next().unwrap_or("");
    let mut parts = request_line.split_whitespace();
    let method = parts.next().unwrap_or("").to_ascii_uppercase();
    let path = parts
        .next()
        .unwrap_or("/")
        .split('?')
        .next()
        .unwrap_or("/")
        .to_string();
    if method.is_empty() {
        return Err("Ligne de requête invalide.".into());
    }
    let mut headers = Vec::new();
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            headers.push((k.trim().to_ascii_lowercase(), v.trim().to_string()));
        }
    }
    let mut request = Request {
        method,
        path,
        headers,
        body: Vec::new(),
    };
    if request
        .header("expect")
        .to_ascii_lowercase()
        .contains("100-continue")
    {
        let _ = stream.write_all(b"HTTP/1.1 100 Continue\r\n\r\n");
        let _ = stream.flush();
    }
    if request
        .header("transfer-encoding")
        .to_ascii_lowercase()
        .contains("chunked")
    {
        return Err("Corps chunked non pris en charge : envoyez Content-Length.".into());
    }
    let length: usize = request
        .header("content-length")
        .parse()
        .unwrap_or(0);
    if length > mcp::BODY_LIMIT {
        return Err(format!(
            "Corps trop volumineux ({} octets, plafond {}).",
            length,
            mcp::BODY_LIMIT
        ));
    }
    let mut body = buf[end + 4..].to_vec();
    while body.len() < length {
        let n = stream
            .read(&mut chunk)
            .map_err(|e| format!("Lecture du corps impossible : {e}"))?;
        if n == 0 {
            break;
        }
        body.extend_from_slice(&chunk[..n]);
        if body.len() > mcp::BODY_LIMIT {
            return Err("Corps trop volumineux.".into());
        }
    }
    body.truncate(length);
    request.body = body;
    Ok(request)
}

fn route(request: &Request, shared: &mcp::SharedRef) -> Response {
    let host = request.header("host").split(':').next().unwrap_or("");
    if !matches!(host, "127.0.0.1" | "localhost")
        || !request.header("origin").is_empty() || request.method == "OPTIONS"
    {
        return Response::text(403, "Forbidden", Vec::new());
    }
    let cors = |response| response;
    match (request.method.as_str(), request.path.as_str()) {
        ("GET", "/health") => {
            let (tools, require, protocol) = match shared.lock() {
                Ok(s) => (
                    mcp::TOOLS.len(),
                    s.require_token,
                    s.protocol_version.clone(),
                ),
                Err(_) => (
                    mcp::TOOLS.len(),
                    true,
                    mcp::PROTOCOL_VERSION.to_string(),
                ),
            };
            let mut root = J::Obj(Vec::new());
            root.set("ok", J::Bool(true));
            root.set("server", J::str(mcp::SERVER_NAME));
            root.set("version", J::str(mcp::SERVER_VERSION));
            root.set("protocol", J::str(protocol));
            root.set("tools", J::num(tools));
            root.set("require_token", J::Bool(require));
            cors(Response::json(200, "OK", &root).with("Content-Type", "application/json; charset=utf-8"))
        }
        ("GET", "/") => {
            let mut root = J::Obj(Vec::new());
            root.set("name", J::str("Risk Plus MCP gateway"));
            root.set("endpoint", J::str("/mcp"));
            root.set("health", J::str("/health"));
            root.set("tools", J::num(mcp::TOOLS.len()));
            root.set("transport", J::str("MCP Streamable HTTP"));
            root.set("protocol", J::str(mcp::PROTOCOL_VERSION));
            cors(Response::json(200, "OK", &root).with("Content-Type", "application/json; charset=utf-8"))
        }
        ("GET", "/mcp") => {
            // No server-initiated stream: the spec allows 405 here.
            let mut root = J::Obj(Vec::new());
            root.set("error", J::str("Utilisez POST /mcp pour le protocole MCP."));
            cors(Response::json(405, "Method Not Allowed", &root).with("Allow", "POST, DELETE, OPTIONS"))
        }
        ("DELETE", "/mcp") => cors(Response::text(200, "OK", Vec::new())),
        ("POST", "/mcp") => post_mcp(request, shared, cors),
        _ => {
            let mut root = J::Obj(Vec::new());
            root.set("error", J::str("Route inconnue"));
            cors(Response::json(404, "Not Found", &root))
        }
    }
}

fn post_mcp(request: &Request, shared: &mcp::SharedRef, cors: impl Fn(Response) -> Response) -> Response {
    let (require, token) = shared
        .lock()
        .map(|s| (s.require_token, s.token.clone()))
        .unwrap_or((true, String::new()));
    if require {
        let bearer = request.header("authorization");
        let alt = request.header("x-risk-plus-token");
        if token.is_empty() || (!mcp::check_bearer(bearer, &token) && alt.trim() != token.trim()) {
            let mut root = J::Obj(Vec::new());
            root.set("error", J::str("Jeton Risk Plus manquant ou invalide."));
            return cors(
                Response::json(401, "Unauthorized", &root)
                    .with("WWW-Authenticate", "Bearer realm=\"Risk Plus\"")
                    .with("Content-Type", "application/json; charset=utf-8"),
            );
        }
    }
    let body = match std::str::from_utf8(&request.body) {
        Ok(text) => text,
        Err(_) => {
            let mut root = J::Obj(Vec::new());
            root.set("error", J::str("Corps non UTF-8."));
            return cors(Response::json(400, "Bad Request", &root));
        }
    };
    let message = match json::parse(body) {
        Ok(value) => value,
        Err(_) => {
            let mut err = J::Obj(Vec::new());
            err.set("code", J::num(-32700));
            err.set("message", J::str("JSON illisible"));
            let mut root = J::Obj(Vec::new());
            root.set("jsonrpc", J::str("2.0"));
            root.set("id", J::Null);
            root.set("error", err);
            return cors(Response::json(200, "OK", &root).with("Content-Type", "application/json; charset=utf-8"));
        }
    };
    let method = message.s("method");
    if method.starts_with("notifications/") {
        return cors(Response::text(202, "Accepted", Vec::new()));
    }
    let response = mcp::handle(shared, &message);
    let mut resp = cors(
        Response::json(200, "OK", &response)
            .with("Content-Type", "application/json; charset=utf-8")
            .with("MCP-Protocol-Version", mcp::PROTOCOL_VERSION),
    );
    if method == "initialize" {
        resp.headers
            .push(("Mcp-Session-Id".into(), ai::new_token()));
    }
    resp
}

fn write_response(stream: &mut TcpStream, resp: Response) -> std::io::Result<()> {
    let mut head = format!(
        "HTTP/1.1 {} {}\r\nContent-Length: {}\r\nConnection: close\r\nCache-Control: no-store\r\n",
        resp.status,
        resp.reason,
        resp.body.len()
    );
    for (k, v) in &resp.headers {
        head.push_str(&format!("{k}: {v}\r\n"));
    }
    head.push_str("\r\n");
    stream.write_all(head.as_bytes())?;
    stream.write_all(&resp.body)?;
    stream.flush()
}

/// In-process check used by the screen's "Tester la passerelle" button and by
/// `--selftest`. It never opens a socket.
pub fn self_test(shared: &mcp::SharedRef) -> (bool, String) {
    let init = json::parse(
        r#"{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-06-18","capabilities":{},"clientInfo":{"name":"risk-plus-test","version":"1"}}}"#,
    )
    .unwrap_or(J::Null);
    let init = mcp::handle(shared, &init);
    if init.get("result").get("serverInfo").s("name") != mcp::SERVER_NAME {
        return (false, "La passerelle n'a pas répondu à l'initialisation.".into());
    }
    let list = json::parse(r#"{"jsonrpc":"2.0","id":2,"method":"tools/list"}"#).unwrap_or(J::Null);
    let list = mcp::handle(shared, &list);
    let count = list.get("result").arr("tools").len();
    if count != mcp::TOOLS.len() {
        return (
            false,
            format!("{} outil(s) annoncé(s) au lieu de {}.", count, mcp::TOOLS.len()),
        );
    }
    let overview = json::parse(
        r#"{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"riskplus_overview","arguments":{}}}"#,
    )
    .unwrap_or(J::Null);
    let overview = mcp::handle(shared, &overview);
    let text = overview.get("result").arr("content");
    let first = text.first().map(|p| p.s("text")).unwrap_or_default();
    if first.trim().is_empty() {
        return (false, "L'outil de vue d'ensemble n'a rien renvoyé.".into());
    }
    let dossier = shared
        .lock()
        .map(|s| {
            let i = crate::model::active_index(&s.ws);
            s.ws.dossiers[i].name.clone()
        })
        .unwrap_or_default();
    (
        true,
        format!(
            "Passerelle prête · {} outils · protocole {} · dossier « {} »",
            count,
            mcp::PROTOCOL_VERSION,
            dossier
        ),
    )
}

/// `--mcp-stdio`: a newline-delimited JSON-RPC MCP server on stdin/stdout. It
/// owns the workspace directly, so it also works when no window is open — which
/// is what `tunnel-client --mcp-command "risk-plus.exe --mcp-stdio"` uses.
pub fn run_stdio() -> Result<(), String> {
    let reference = data::load_reference();
    let (ws, path) = data::load_workspace(&reference.questions, crate::model::ACTION_SLOT_LIMIT);
    let save_path = path.unwrap_or_else(|| "risk_plus_workspace.json".into());
    let shared = Arc::new(std::sync::Mutex::new(mcp::Shared::new(
        ws,
        reference,
        String::new(),
        false,
    )));
    eprintln!(
        "Risk Plus MCP (stdio) · {} outils · sauvegarde : {}",
        mcp::TOOLS.len(),
        save_path
    );
    let stdin = std::io::stdin();
    let mut stdout = std::io::stdout();
    for line in stdin.lock().lines() {
        let line = line.map_err(|e| format!("Lecture stdin impossible : {e}"))?;
        if line.trim().is_empty() {
            continue;
        }
        let message = match json::parse(&line) {
            Ok(value) => value,
            Err(e) => {
                eprintln!("JSON illisible : {e}");
                continue;
            }
        };
        let method = message.s("method");
        let response = mcp::handle(&shared, &message);
        if !method.starts_with("notifications/") {
            let out = json::write(&response, false);
            stdout
                .write_all(out.as_bytes())
                .and_then(|_| stdout.write_all(b"\n"))
                .and_then(|_| stdout.flush())
                .map_err(|e| format!("Écriture stdout impossible : {e}"))?;
        }
        if let Some(ws) = mcp::take_pending(&shared) {
            if let Err(e) = data::save_workspace(&ws) {
                eprintln!("Sauvegarde impossible : {e}");
            }
        }
    }
    Ok(())
}
