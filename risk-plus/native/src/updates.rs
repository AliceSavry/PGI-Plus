use eframe::egui;
use std::{fs, path::PathBuf, process::Command};
use std::sync::mpsc::{self, Receiver, TryRecvError};
use std::time::{Duration, Instant};

const API: &str = "https://api.github.com/repos/AliceSavry/PGI-Plus/releases?per_page=30";
const INTERVAL: Duration = Duration::from_secs(30 * 60);
type Version = (u32, u32, u32);

#[derive(Clone, Copy)]
pub struct Channel {
    pub product: &'static str,
    pub prefix: &'static str,
    pub asset: &'static str,
    pub download: &'static str,
}

fn version(text: &str) -> Option<Version> {
    let mut parts = text.split('.');
    let result = (parts.next()?.parse().ok()?, parts.next()?.parse().ok()?, parts.next()?.parse().ok()?);
    parts.next().is_none().then_some(result)
}

fn release_version(body: &str, channel: Channel) -> Option<Version> {
    let data = crate::json::parse(body).ok()?;
    data.as_arr().iter().filter_map(|release| {
        if release.b_or("draft", true) || !release.arr("assets").iter().any(|asset| {
            asset.s("state") == "uploaded" && asset.i("size") > 0
                && asset.s("name") == channel.asset
        }) {
            return None;
        }
        version(release.get("tag_name").as_str().strip_prefix(channel.prefix)?)
    }).max()
}

fn lookup(channel: Channel) -> CheckResult {
    if let Some(data) = fetch_releases() {
        CheckResult::Available(release_version(&data, channel))
    } else {
        CheckResult::Unavailable
    }
}

enum CheckResult {
    Available(Option<Version>),
    Unavailable,
}

fn fetch_releases() -> Option<String> {
    let mut command = Command::new(if cfg!(windows) { "curl.exe" } else { "curl" });
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000); // CREATE_NO_WINDOW
    }
    let response = command.args([
        "--disable", "--fail", "--silent", "--max-time", "8", "--max-filesize", "1048576",
        "--proto", "=https", "--user-agent", "PGI-Plus-update-check", API,
    ]).output().ok()?;
    if !response.status.success() || response.stdout.len() > 1048576 {
        return None;
    }
    String::from_utf8(response.stdout).ok()
}

pub struct UpdateCheck {
    next: Instant,
    pending: Option<Receiver<CheckResult>>,
    channel: Channel,
    current: Version,
    last_offered: Version,
    receipt_path: PathBuf,
    offered: Option<Version>,
    manual: bool,
    message: Option<&'static str>,
}

impl UpdateCheck {
    pub fn new(channel: Channel, receipt_path: PathBuf) -> Self {
        let current = version(env!("CARGO_PKG_VERSION")).expect("package version");
        let last_offered = fs::read_to_string(&receipt_path).ok()
            .and_then(|text| version(text.trim())).unwrap_or(current).max(current);
        Self { next: Instant::now() + Duration::from_secs(2), pending: None,
            channel, current, last_offered, receipt_path, offered: None, manual: false, message: None }
    }

    pub fn request_manual(&mut self) {
        self.manual = true;
        if self.pending.is_none() {
            self.next = Instant::now();
        }
    }

    pub fn check_now(&mut self, ctx: &egui::Context) {
        self.request_manual();
        ctx.request_repaint();
    }

    pub fn render(&mut self, ctx: &egui::Context) {
        let now = Instant::now();
        if self.pending.is_none() && now >= self.next {
            self.next = now + INTERVAL;
            let (send, receive) = mpsc::channel();
            let context = ctx.clone();
            let channel = self.channel;
            std::thread::spawn(move || {
                let _ = send.send(lookup(channel));
                context.request_repaint();
            });
            self.pending = Some(receive);
        }
        if let Some(receive) = &self.pending {
            match receive.try_recv() {
                Ok(result) => {
                    self.pending = None;
                    let requested = std::mem::take(&mut self.manual);
                    let threshold = if requested { self.current } else { self.last_offered };
                    match result {
                        CheckResult::Available(Some(value)) if value > threshold => {
                            if value > self.last_offered {
                                self.last_offered = value;
                                let (major, minor, patch) = value;
                                if let Some(dir) = self.receipt_path.parent() {
                                    let _ = fs::create_dir_all(dir)
                                        .and_then(|()| fs::write(&self.receipt_path, format!("{major}.{minor}.{patch}")));
                                }
                            }
                            self.offered = Some(value);
                        }
                        CheckResult::Available(_) if requested => self.message = Some("L’application est à jour."),
                        CheckResult::Unavailable if requested => self.message = Some("La vérification est indisponible. Réessayez avec une connexion."),
                        _ => {}
                    }
                }
                Err(TryRecvError::Disconnected) => self.pending = None,
                Err(TryRecvError::Empty) => {}
            }
        }
        if self.pending.is_none() {
            ctx.request_repaint_after(self.next.saturating_duration_since(now));
        }
        if let Some((major, minor, patch)) = self.offered {
            egui::Modal::new(egui::Id::new("pgi-plus-update")).show(ctx, |ui| {
                ui.heading(format!("Mise à jour de {}", self.channel.product));
                ui.label(format!("{} {major}.{minor}.{patch} est disponible.", self.channel.product));
                ui.horizontal(|ui| {
                    if ui.button("Plus tard").clicked() { self.offered = None; }
                    if ui.button("Ouvrir les téléchargements").clicked() {
                        ctx.open_url(egui::OpenUrl::new_tab(self.channel.download));
                        self.offered = None;
                    }
                });
            });
        } else if let Some(message) = self.message {
            egui::Modal::new(egui::Id::new("pgi-plus-update-result")).show(ctx, |ui| {
                ui.heading("Vérifier la mise à jour");
                ui.label(message);
                if ui.button("Fermer").clicked() { self.message = None; }
            });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn matches_only_published_native_windows_assets() {
        let body = r#"[
            {"tag_name":"risk-plus-v90.0.0","draft":false},
            {"tag_name":"risk-plus-natif-v3.11.0","draft":false,"assets":[{"name":"RiskPlus-Natif-Windows.exe","state":"uploaded","size":37}]},
            {"tag_name":"risk-plus-natif-v3.2.0","draft":false,"assets":[{"name":"RiskPlus-Natif-Windows.exe","state":"uploaded","size":37}]},
            {"tag_name":"risk-plus-natif-v3.16.0","draft":true},
            {"tag_name":"risk-plus-natif-v3.14.0","draft":false,"assets":[]}
        ]"#;
        let channel = Channel { product: "Risk Plus", prefix: "risk-plus-natif-v",
            asset: "RiskPlus-Natif-Windows.exe", download: "https://example.test/" };
        assert_eq!(release_version(body, channel), Some((3, 11, 0)));
        assert_eq!(release_version("offline", channel), None);
    }
}
