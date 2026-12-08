//! Petit serveur / client HTTP pour le mode « poste serveur » et « poste client ».
//!
//! Aucune dépendance : un serveur TCP minimal, sur le réseau local. Il sert le
//! fichier de travail (`workspace.ppplus`) et accepte une nouvelle version par
//! `POST /api/workspace`. Le client fait la même chose en sens inverse depuis
//! l'écran Installation.

use std::fs;
use std::io::{Read, Write};
use std::net::{TcpListener, TcpStream, ToSocketAddrs};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::Duration;

use crate::model::{deserialize_workspace, InstallMode};

#[derive(Clone, Debug)]
pub struct ServerStatus {
    pub running: bool,
    pub message: String,
    pub bind: String,
    pub port: u16,
    pub connections: u64,
    pub started_at: i64,
    pub last_request: String,
}

impl Default for ServerStatus {
    fn default() -> Self {
        ServerStatus { running: false, message: "Serveur arrêté".into(), bind: "127.0.0.1".into(), port: 0, connections: 0, started_at: 0, last_request: String::new() }
    }
}

pub struct ServerHandle {
    stop: Arc<AtomicBool>,
    pub port: u16,
    pub bind: String,
    pub status: Arc<Mutex<ServerStatus>>,
}

impl ServerHandle {
    pub fn stop(&self) {
        self.stop.store(true, Ordering::SeqCst);
        if let Ok(mut s) = self.status.lock() {
            s.running = false;
            s.message = "Serveur arrêté".into();
        }
    }

    pub fn status(&self) -> ServerStatus {
        self.status.lock().map(|s| s.clone()).unwrap_or_default()
    }

    pub fn restart(&self) {
        // Rien à faire : l'appelant recrée un handle.
    }
}

impl Drop for ServerHandle {
    fn drop(&mut self) {
        self.stop();
    }
}

fn now_ms() -> i64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as i64)
        .unwrap_or(0)
}

fn workspace_file(dir: &Path) -> PathBuf {
    dir.join("workspace.ppplus")
}

/// Démarre le serveur sur le port demandé. `mode` décide de l'interface :
/// 0.0.0.0 en poste serveur, 127.0.0.1 en poste local.
pub fn start_server(mode: InstallMode, port: u16, data_dir: PathBuf) -> ServerHandle {
    let _ = fs::create_dir_all(&data_dir);
    let bind = if mode == InstallMode::Server { "0.0.0.0" } else { "127.0.0.1" }.to_string();
    let status = Arc::new(Mutex::new(ServerStatus { port, bind: bind.clone(), message: "Démarrage…".into(), ..Default::default() }));
    let stop = Arc::new(AtomicBool::new(false));
    let handle = ServerHandle { stop: stop.clone(), port, bind: bind.clone(), status: status.clone() };
    let addr = format!("{bind}:{port}");
    let listener = match TcpListener::bind(&addr) {
        Ok(l) => l,
        Err(e) => {
            if let Ok(mut s) = status.lock() {
                s.running = false;
                s.message = format!("Port {port} indisponible : {e}");
            }
            return handle;
        }
    };
    let _ = listener.set_nonblocking(true);
    if let Ok(mut s) = status.lock() {
        s.running = true;
        s.port = port;
        s.started_at = now_ms();
        s.message = format!("Serveur actif sur {addr}");
    }
    thread::spawn(move || {
        while !stop.load(Ordering::SeqCst) {
            match listener.accept() {
                Ok((stream, _)) => {
                    if let Ok(mut st) = status.lock() {
                        st.connections += 1;
                    }
                    let _ = handle_connection(stream, &data_dir, &status);
                }
                Err(ref e) if e.kind() == std::io::ErrorKind::WouldBlock => {
                    thread::sleep(Duration::from_millis(80));
                }
                Err(_) => thread::sleep(Duration::from_millis(180)),
            }
        }
        if let Ok(mut s) = status.lock() {
            s.running = false;
            s.message = "Serveur arrêté".into();
        }
    });
    handle
}

struct HttpRequest {
    method: String,
    path: String,
    body: Vec<u8>,
}

fn read_request(stream: &mut TcpStream) -> Result<HttpRequest, String> {
    stream.set_read_timeout(Some(Duration::from_secs(4))).ok();
    let mut raw: Vec<u8> = Vec::new();
    let mut buf = [0u8; 4096];
    let header_end = loop {
        let n = stream.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            return Err("Connexion fermée".into());
        }
        raw.extend_from_slice(&buf[..n]);
        if let Some(p) = find_bytes(&raw, b"\r\n\r\n") {
            break p + 4;
        }
        if raw.len() > 128 * 1024 {
            return Err("Entête trop gros".into());
        }
    };
    let head = String::from_utf8_lossy(&raw[..header_end]).to_string();
    let mut lines = head.split("\r\n");
    let first = lines.next().unwrap_or("");
    let mut parts = first.split_whitespace();
    let method = parts.next().unwrap_or("").to_string();
    let path = parts.next().unwrap_or("/").to_string();
    let mut content_length = 0usize;
    for line in lines {
        if let Some((k, v)) = line.split_once(':') {
            if k.trim().eq_ignore_ascii_case("content-length") {
                content_length = v.trim().parse().unwrap_or(0);
            }
        }
    }
    let mut body = raw[header_end..].to_vec();
    while body.len() < content_length {
        let n = stream.read(&mut buf).map_err(|e| e.to_string())?;
        if n == 0 {
            break;
        }
        body.extend_from_slice(&buf[..n]);
    }
    body.truncate(content_length);
    Ok(HttpRequest { method, path, body })
}

fn find_bytes(hay: &[u8], needle: &[u8]) -> Option<usize> {
    if needle.is_empty() || hay.len() < needle.len() {
        return None;
    }
    hay.windows(needle.len()).position(|w| w == needle)
}

/// The original 1.0.0 launcher (`application/main.py`, `WorkspaceHandler.end_headers`)
/// sends `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`,
/// `Referrer-Policy: no-referrer` and `X-Frame-Options: DENY` on every response.
/// The rebuild's TCP server keeps the same four headers.
fn response_head(code: u16, kind: &str, length: usize) -> String {
    let reason = match code {
        200 => "OK",
        400 => "Bad Request",
        404 => "Not Found",
        500 => "Internal Server Error",
        _ => "OK",
    };
    format!(
        "HTTP/1.1 {code} {reason}\r\nContent-Type: {kind}\r\nContent-Length: {length}\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\nReferrer-Policy: no-referrer\r\nX-Frame-Options: DENY\r\nConnection: close\r\n\r\n"
    )
}

fn respond(stream: &mut TcpStream, code: u16, kind: &str, body: &[u8]) -> std::io::Result<()> {
    stream.write_all(response_head(code, kind, body.len()).as_bytes())?;
    stream.write_all(body)?;
    stream.flush()
}

fn handle_connection(mut stream: TcpStream, data_dir: &Path, status: &Arc<Mutex<ServerStatus>>) -> Result<(), String> {
    let req = read_request(&mut stream)?;
    let path = req.path.split('?').next().unwrap_or("/").to_string();
    if let Ok(mut s) = status.lock() {
        s.last_request = format!("{} {}", req.method, path);
    }
    match (req.method.as_str(), path.as_str()) {
        ("GET", "/api/health") => {
            let body = r#"{"app":"Projet Plus","service":"workspace","version":"1.2","protocol":1}"#;
            let _ = respond(&mut stream, 200, "application/json; charset=utf-8", body.as_bytes());
        }
        ("GET", "/api/workspace") => {
            let file = workspace_file(data_dir);
            match fs::read(&file) {
                Ok(bytes) if !bytes.is_empty() => {
                    let _ = respond(&mut stream, 200, "text/plain; charset=utf-8", &bytes);
                }
                _ => {
                    let body = "Aucune base partagée pour le moment. Envoyez d'abord un projet depuis le poste client.".as_bytes();
                    let _ = respond(&mut stream, 404, "text/plain; charset=utf-8", body);
                }
            }
        }
        ("POST", "/api/workspace") => {
            let text = String::from_utf8_lossy(&req.body).to_string();
            if text.trim().is_empty() || deserialize_workspace(&text).is_none() {
                let body = "La base envoyée est illisible ou vide.".as_bytes();
                let _ = respond(&mut stream, 400, "text/plain; charset=utf-8", body);
            } else {
                if let Err(e) = fs::create_dir_all(data_dir) {
                    let _ = respond(&mut stream, 500, "text/plain; charset=utf-8", format!("Dossier inaccessible : {e}").as_bytes());
                    return Ok(());
                }
                let file = workspace_file(data_dir);
                let backup = data_dir.join("workspace.client-avant-sync.ppplus");
                if file.exists() {
                    let _ = fs::copy(&file, &backup);
                }
                match fs::write(&file, text.as_bytes()) {
                    Ok(()) => {
                        if let Ok(mut s) = status.lock() {
                            s.last_request = "Réception d'une base depuis un poste client".into();
                        }
                        let _ = respond(&mut stream, 200, "text/plain; charset=utf-8", b"OK");
                    }
                    Err(e) => {
                        let _ = respond(&mut stream, 500, "text/plain; charset=utf-8", format!("Écriture impossible : {e}").as_bytes());
                    }
                }
            }
        }
        ("GET", "/") | ("GET", "/index.html") => {
            let host = status.lock().map(|s| s.port).unwrap_or(0);
            let html = format!(
                "<!doctype html><html lang=fr><meta charset=utf-8><title>Projet Plus — serveur</title>\
                 <style>body{{font-family:system-ui;background:#eef4ff;color:#2b293c;display:grid;place-items:center;height:100vh;margin:0}}\
                 main{{background:rgba(255,255,255,.75);padding:32px 38px;border-radius:18px;box-shadow:0 18px 50px #6b5a9633;max-width:620px}}\
                 h1{{margin:0 0 6px;font-size:22px}}p{{color:#6c6780;line-height:1.55}}code{{background:#f3efff;padding:2px 6px;border-radius:6px}}</style>\
                 <main><h1>Projet Plus — poste serveur</h1>\
                 <p>Le serveur fonctionne sur le port <code>{host}</code>. Il partage la base du projet avec les postes clients du réseau local.</p>\
                 <p><b>État :</b> prêt · <b>API :</b> <code>/api/health</code> · <code>/api/workspace</code></p>\
                 <p>Laissez cette fenêtre ouverte sur le poste serveur, ou lancez l'application avec <code>--headless</code>.</p></main></html>"
            );
            let _ = respond(&mut stream, 200, "text/html; charset=utf-8", html.as_bytes());
        }
        _ => {
            let _ = respond(&mut stream, 404, "text/plain; charset=utf-8", b"Route inconnue");
        }
    }
    Ok(())
}

fn split_host(host: &str, fallback_port: u16) -> Result<(String, u16), String> {
    let mut h = host.trim().trim_end_matches('/').to_string();
    if let Some(rest) = h.strip_prefix("http://") {
        h = rest.to_string();
    } else if h.starts_with("https://") {
        return Err("Le serveur local est en http:// (sans TLS). Indiquez par exemple 192.168.1.20 et le port 8749.".into());
    }
    let (name, port) = if let Some((n, p)) = h.rsplit_once(':') {
        if !n.contains(':') && !p.is_empty() && p.chars().all(|c| c.is_ascii_digit()) {
            (n.to_string(), p.parse::<u16>().map_err(|_| "Port invalide".to_string())?)
        } else {
            (h.clone(), fallback_port)
        }
    } else {
        (h, fallback_port)
    };
    if name.trim().is_empty() {
        return Err("Adresse du serveur vide.".into());
    }
    Ok((name, port))
}

fn request(host: &str, port: u16, method: &str, path: &str, body: &[u8]) -> Result<(u16, String), String> {
    let (name, port) = split_host(host, port)?;
    let addr = format!("{name}:{port}");
    let mut addrs = addr.to_socket_addrs().map_err(|e| format!("Adresse {addr} introuvable : {e}"))?;
    let target = addrs.next().ok_or_else(|| format!("Adresse {addr} introuvable."))?;
    let mut stream = TcpStream::connect_timeout(&target, Duration::from_millis(2500))
        .map_err(|e| format!("Connexion à {addr} impossible : {e}"))?;
    stream.set_read_timeout(Some(Duration::from_secs(6))).ok();
    stream.set_write_timeout(Some(Duration::from_secs(6))).ok();
    let head = format!(
        "{method} {path} HTTP/1.1\r\nHost: {name}:{port}\r\nUser-Agent: ProjetPlus/1.2\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Length: {}\r\nConnection: close\r\n\r\n",
        body.len()
    );
    stream.write_all(head.as_bytes()).map_err(|e| e.to_string())?;
    if !body.is_empty() {
        stream.write_all(body).map_err(|e| e.to_string())?;
    }
    stream.flush().ok();
    let mut raw = Vec::new();
    stream.read_to_end(&mut raw).map_err(|e| e.to_string())?;
    let pos = find_bytes(&raw, b"\r\n\r\n").ok_or_else(|| "Réponse HTTP illisible.".to_string())?;
    let head = String::from_utf8_lossy(&raw[..pos]).to_string();
    let status = head
        .lines()
        .next()
        .and_then(|l| l.split_whitespace().nth(1))
        .and_then(|v| v.parse::<u16>().ok())
        .ok_or_else(|| "Statut HTTP illisible.".to_string())?;
    let body_text = String::from_utf8_lossy(&raw[pos + 4..]).to_string();
    Ok((status, body_text))
}

pub fn health(host: &str, port: u16) -> Result<String, String> {
    let (code, body) = request(host, port, "GET", "/api/health", b"")?;
    if code == 200 {
        Ok(body)
    } else {
        Err(format!("Le serveur a répondu {code}."))
    }
}

pub fn fetch_workspace(host: &str, port: u16) -> Result<String, String> {
    let (code, body) = request(host, port, "GET", "/api/workspace", b"")?;
    if code != 200 {
        return Err(format!("Le serveur a répondu {code} : {}", body.trim()));
    }
    deserialize_workspace(&body).ok_or_else(|| "La base reçue n'est pas un projet Projet Plus valide.".to_string())?;
    Ok(body)
}

pub fn push_workspace(host: &str, port: u16, text: &str) -> Result<String, String> {
    let (code, body) = request(host, port, "POST", "/api/workspace", text.as_bytes())?;
    if code == 200 {
        Ok(body)
    } else {
        Err(format!("Le serveur a répondu {code} : {}", body.trim()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::model::{seed_workspace, serialize_workspace};

    #[test]
    fn responses_carry_the_original_launcher_headers() {
        let head = response_head(200, "text/plain; charset=utf-8", 2);
        assert!(head.starts_with("HTTP/1.1 200 OK\r\n"), "{head}");
        assert!(head.contains("Content-Length: 2\r\n"), "{head}");
        for expected in [
            "Cache-Control: no-store\r\n",
            "X-Content-Type-Options: nosniff\r\n",
            "Referrer-Policy: no-referrer\r\n",
            "X-Frame-Options: DENY\r\n",
        ] {
            assert!(head.contains(expected), "missing {expected:?} in {head}");
        }
    }

    #[test]
    fn server_round_trip() {
        let dir = std::env::current_dir().unwrap_or_else(|_| std::env::temp_dir()).join(format!("tests-tmp-sync-{}", now_ms()));
        let _ = fs::create_dir_all(&dir);
        let probe = TcpListener::bind("127.0.0.1:0").expect("port");
        let port = probe.local_addr().expect("addr").port();
        drop(probe);
        let handle = start_server(InstallMode::Local, port, dir.clone());
        std::thread::sleep(Duration::from_millis(220));
        assert!(health("127.0.0.1", port).is_ok(), "health: {}", handle.status().message);
        let mut text = serialize_workspace(&seed_workspace());
        text.push_str(&crate::model::serialize_gestion_records(&crate::model::GestionDb::seed()));
        let pushed = push_workspace("127.0.0.1", port, &text);
        assert!(pushed.is_ok(), "push: {:?} / état: {:?}", pushed, handle.status());
        let got = fetch_workspace("127.0.0.1", port).expect("fetch");
        assert!(got.starts_with("PPLUS8"));
        assert!(got.contains("Lancement Projet Plus"));
        assert!(got.contains("INVOICE\tinv1"), "the shared ledger travels with the project");
        handle.stop();
        let _ = fs::remove_dir_all(&dir);
    }
}

/// Mode sans interface pour un vrai poste serveur : bloque indéfiniment.
pub fn run_headless(port: u16, data_dir: PathBuf) -> ! {
    let display = data_dir.display().to_string();
    let handle = start_server(InstallMode::Server, port, data_dir);
    println!("Projet Plus — serveur de travail");
    println!("Écoute sur 0.0.0.0:{port}");
    println!("Données : {display}");
    println!("État : {}", handle.status().message);
    println!("Ctrl+C pour arrêter.");
    loop {
        thread::sleep(Duration::from_secs(3600));
    }
}
