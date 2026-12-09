//! What GED&ON presents to the operating system, and what it refuses to do.
//!
//! This module is deliberately read-only and honest: it reports the executable
//! path, its SHA-256, whether an Authenticode signature block is embedded, and
//! whether Windows marked the file as downloaded. It never modifies the
//! executable, never removes a security mark, and never installs a certificate.
//! Those operations belong to the person or to their administrator.

use crate::store;
use chrono::Local;
use std::path::{Path, PathBuf};
use std::process::Command;

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum SignatureState {
    /// No Authenticode certificate table in the PE header.
    Unsigned,
    /// A signature block is present. Windows still performs the trust check.
    Embedded,
    Unreadable(String),
}

#[derive(Clone, Debug)]
pub struct TrustSnapshot {
    pub exe: PathBuf,
    pub version: String,
    pub os: &'static str,
    pub arch: &'static str,
    pub size_bytes: u64,
    pub sha256: String,
    pub signature: SignatureState,
    pub downloaded_mark: bool,
    /// True only when build.rs proved that rc.exe embedded the manifest and
    /// version resource. Never assumed from the platform alone.
    pub windows_identity_embedded: bool,
    pub data_root: PathBuf,
    pub library_root: PathBuf,
    pub checked_at: String,
}

impl TrustSnapshot {
    pub fn signature_label(&self) -> &'static str {
        match self.signature {
            SignatureState::Unsigned => "Non signée",
            SignatureState::Embedded => "Signature embarquée",
            SignatureState::Unreadable(_) => "Signature illisible",
        }
    }

    pub fn os_label(&self) -> &'static str {
        match self.os {
            "windows" => "Windows",
            "macos" => "macOS",
            "linux" => "Linux",
            other => other,
        }
    }

    pub fn size_label(&self) -> String {
        let mb = self.size_bytes as f64 / (1024.0 * 1024.0);
        format!("{mb:.1} Mo")
    }
}

/// Collects the current facts once. Reading the executable is bounded and does
/// not modify it.
pub fn snapshot() -> TrustSnapshot {
    let exe = std::env::current_exe().unwrap_or_else(|_| PathBuf::from("gedon-plus"));
    let bytes = std::fs::read(&exe);
    let (size_bytes, sha256, signature) = match bytes {
        Ok(bytes) => {
            let signature = if cfg!(target_os = "windows") {
                if has_pe_signature(&bytes) {
                    SignatureState::Embedded
                } else {
                    SignatureState::Unsigned
                }
            } else if cfg!(target_os = "macos") {
                if has_macho_signature(&bytes) {
                    SignatureState::Embedded
                } else {
                    SignatureState::Unsigned
                }
            } else if has_pe_signature(&bytes) || has_macho_signature(&bytes) {
                SignatureState::Embedded
            } else {
                SignatureState::Unsigned
            };
            (
                bytes.len() as u64,
                store::sha256_bytes(&bytes),
                signature,
            )
        }
        Err(err) => (
            std::fs::metadata(&exe).map(|m| m.len()).unwrap_or(0),
            String::new(),
            SignatureState::Unreadable(err.to_string()),
        ),
    };
    TrustSnapshot {
        exe: exe.clone(),
        version: env!("CARGO_PKG_VERSION").to_string(),
        os: std::env::consts::OS,
        arch: std::env::consts::ARCH,
        size_bytes,
        sha256,
        signature,
        downloaded_mark: has_downloaded_mark(&exe),
        windows_identity_embedded: cfg!(target_os = "windows")
            && option_env!("GEDON_WINDOWS_IDENTITY").is_some(),
        data_root: store::data_root(),
        library_root: store::recommended_library_root(),
        checked_at: Local::now().format("%d/%m/%Y %H:%M:%S").to_string(),
    }
}

/// Reads the PE optional header and looks for the certificate table
/// (data directory index 4). It cannot validate the certificate chain; only
/// Windows can do that. It answers the simpler question the panel asks: is a
/// signature block there at all?
fn has_pe_signature(bytes: &[u8]) -> bool {
    if bytes.len() < 0x40 || &bytes[0..2] != b"MZ" {
        return false;
    }
    let pe = match u32_at(bytes, 0x3c) {
        Some(v) => v as usize,
        None => return false,
    };
    if pe.checked_add(24).map(|end| end > bytes.len()).unwrap_or(true) {
        return false;
    }
    if &bytes[pe..pe + 4] != b"PE\0\0" {
        return false;
    }
    let coff = pe + 4;
    let opt = coff + 20;
    let magic = match u16_at(bytes, opt) {
        Some(v) => v,
        None => return false,
    };
    let (number_of_dirs_offset, dirs_offset) = match magic {
        0x10b => (opt + 92, opt + 96),  // PE32
        0x20b => (opt + 108, opt + 112), // PE32+
        _ => return false,
    };
    let dirs = match u32_at(bytes, number_of_dirs_offset) {
        Some(v) => v,
        None => return false,
    };
    if dirs <= 4 {
        return false;
    }
    let security = dirs_offset + 4 * 8;
    match u32_at(bytes, security + 4) {
        Some(size) => size > 0,
        None => false,
    }
}

fn u16_at(bytes: &[u8], offset: usize) -> Option<u16> {
    bytes
        .get(offset..offset + 2)
        .map(|s| u16::from_le_bytes([s[0], s[1]]))
}

fn u32_at(bytes: &[u8], offset: usize) -> Option<u32> {
    bytes
        .get(offset..offset + 4)
        .map(|s| u32::from_le_bytes([s[0], s[1], s[2], s[3]]))
}

fn u32_be_at(bytes: &[u8], offset: usize) -> Option<u32> {
    bytes
        .get(offset..offset + 4)
        .map(|s| u32::from_be_bytes([s[0], s[1], s[2], s[3]]))
}

fn u64_be_at(bytes: &[u8], offset: usize) -> Option<u64> {
    bytes.get(offset..offset + 8).map(|s| {
        u64::from_be_bytes([s[0], s[1], s[2], s[3], s[4], s[5], s[6], s[7]])
    })
}

/// A Mach-O code signature is the `LC_CODE_SIGNATURE` load command. This is
/// what `codesign` adds; whether the certificate is trusted is decided by
/// macOS, not by this check.
fn has_macho_signature(bytes: &[u8]) -> bool {
    let magic = match u32_be_at(bytes, 0) {
        Some(v) => v,
        None => return false,
    };
    // Universal ("fat") binaries, 32- and 64-bit offsets.
    if magic == 0xCAFE_BABE || magic == 0xCAFE_BABF {
        let count = match u32_be_at(bytes, 4) {
            Some(v) => v as usize,
            None => return false,
        };
        let stride = if magic == 0xCAFE_BABE { 20 } else { 32 };
        for i in 0..count.min(64) {
            let base = 8 + i * stride;
            let offset = if magic == 0xCAFE_BABE {
                u32_be_at(bytes, base + 8).map(|v| v as usize)
            } else {
                u64_be_at(bytes, base + 8).map(|v| v as usize)
            };
            if let Some(offset) = offset {
                if let Some(slice) = bytes.get(offset..) {
                    if macho_thin_has_signature(slice) {
                        return true;
                    }
                }
            }
        }
        return false;
    }
    macho_thin_has_signature(bytes)
}

fn macho_thin_has_signature(bytes: &[u8]) -> bool {
    let magic_le = u32_at(bytes, 0);
    let (is_64, little) = match magic_le {
        Some(0xFEED_FACE) => (false, true),
        Some(0xFEED_FACF) => (true, true),
        Some(0xCEFA_EDFE) => (false, false),
        Some(0xCFFA_EDFE) => (true, false),
        _ => return false,
    };
    let read = |offset: usize| -> Option<u32> {
        if little {
            u32_at(bytes, offset)
        } else {
            u32_be_at(bytes, offset)
        }
    };
    let header_size = if is_64 { 32 } else { 28 };
    let ncmds = match read(16) {
        Some(v) => v as usize,
        None => return false,
    };
    let mut offset = header_size;
    for _ in 0..ncmds.min(4096) {
        let cmd = match read(offset) {
            Some(v) => v,
            None => return false,
        };
        let size = match read(offset + 4) {
            Some(v) => v as usize,
            None => return false,
        };
        if size < 8 {
            return false;
        }
        if cmd == 0x1d {
            return true;
        }
        offset = match offset.checked_add(size) {
            Some(v) if v <= bytes.len() => v,
            _ => return false,
        };
    }
    false
}

/// Windows marks files that came from the internet with an alternate data
/// stream. GED&ON only reports it, so the person understands why SmartScreen
/// may speak up before they trust the file.
fn has_downloaded_mark(exe: &Path) -> bool {
    #[cfg(target_os = "windows")]
    {
        let stream = format!("{}:Zone.Identifier", exe.display());
        return std::path::Path::new(&stream).exists();
    }
    #[cfg(not(target_os = "windows"))]
    {
        let _ = exe;
        false
    }
}

pub fn open_exe_folder() -> Result<(), String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    #[cfg(target_os = "windows")]
    {
        let arg = format!("/select,{}", exe.display());
        Command::new("explorer.exe")
            .arg(arg)
            .spawn()
            .map(|_| ())
            .map_err(|e| format!("Impossible d’ouvrir l’Explorateur : {e}"))
    }
    #[cfg(target_os = "macos")]
    {
        Command::new("open")
            .arg("-R")
            .arg(&exe)
            .spawn()
            .map(|_| ())
            .map_err(|e| format!("Impossible d’ouvrir le Finder : {e}"))
    }
    #[cfg(all(not(target_os = "windows"), not(target_os = "macos")))]
    {
        let folder = exe.parent().unwrap_or(Path::new("."));
        Command::new("xdg-open")
            .arg(folder)
            .spawn()
            .map(|_| ())
            .map_err(|e| format!("Impossible d’ouvrir le dossier : {e}"))
    }
}

/// Opens Windows Security so the person (not the application) can allow the
/// executable through controlled-folder access. The app itself never edits
/// that allow-list and never asks for elevation.
pub fn open_windows_security() -> Result<(), String> {
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        Command::new("cmd.exe")
            .args(["/C", "start", "", "windowsdefender:"])
            .creation_flags(CREATE_NO_WINDOW)
            .spawn()
            .map(|_| ())
            .map_err(|e| format!("Impossible d’ouvrir Sécurité Windows : {e}"))
    }
    #[cfg(not(target_os = "windows"))]
    {
        Err("Sécurité Windows n’existe pas sur ce système. Utilisez les réglages de confidentialité et de sécurité du système.".into())
    }
}

/// Text form used by `--trust-info` and by the check scripts.
pub fn report() -> String {
    let s = snapshot();
    let mut out = String::new();
    out.push_str("GED&ON Plus — confiance du système\n");
    out.push_str(&format!("Version : {}\n", s.version));
    out.push_str(&format!("Système : {} ({})\n", s.os_label(), s.arch));
    out.push_str(&format!("Exécutable : {}\n", s.exe.display()));
    out.push_str(&format!("Taille : {}\n", s.size_label()));
    out.push_str(&format!("SHA-256 : {}\n", s.sha256));
    out.push_str(&format!("Signature : {}\n", s.signature_label()));
    if let SignatureState::Unreadable(err) = &s.signature {
        out.push_str(&format!("Détail signature : {err}\n"));
    }
    out.push_str(&format!(
        "Marque « téléchargé » : {}\n",
        if s.downloaded_mark { "oui" } else { "non" }
    ));
    if cfg!(target_os = "windows") {
        out.push_str(&format!(
            "Manifeste et version Windows : {}\n",
            if s.windows_identity_embedded {
                "embarqués (asInvoker, Windows 10/11, DPI par moniteur, chemins longs, UTF-8)"
            } else {
                "non embarqués (rc.exe absent lors du build)"
            }
        ));
    } else if cfg!(target_os = "macos") {
        out.push_str("Signature macOS : Mach-O / codesign (validité contrôlée par Gatekeeper)\n");
    } else {
        out.push_str("Signature de code : pas de format Authenticode sur ce système\n");
    }
    out.push_str(&format!("Dossier de données : {}\n", s.data_root.display()));
    out.push_str(&format!("Bibliothèque : {}\n", s.library_root.display()));
    out.push_str(&format!("Vérifié le : {}\n", s.checked_at));
    out
}

/// The user-facing promise printed in the panel. Kept as a function so a test
/// can pin the wording that matters.
pub fn trust_principles() -> [&'static str; 5] {
    [
        "Aucun droit administrateur n’est demandé pour installer ou utiliser GED&ON.",
        "Un seul dossier de données, choisi et affiché ; les fichiers restent locaux.",
        "Aucun réseau, aucun compte cloud et aucune télémétrie par défaut.",
        "Aucun contournement silencieux des protections de Windows ou de macOS.",
        "Aucun certificat, mot de passe ou secret n’est inventé ou embarqué.",
    ]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_plain_text_file_has_no_pe_signature() {
        assert!(!has_pe_signature(b"not a windows program"));
        assert!(!has_pe_signature(b"MZ"));
    }

    #[test]
    fn a_macho_code_signature_command_is_recognised() {
        let mut signed = vec![0u8; 48];
        signed[0..4].copy_from_slice(&0xFEED_FACFu32.to_le_bytes());
        signed[16..20].copy_from_slice(&1u32.to_le_bytes()); // ncmds
        signed[20..24].copy_from_slice(&16u32.to_le_bytes()); // sizeofcmds
        signed[32..36].copy_from_slice(&0x1du32.to_le_bytes()); // LC_CODE_SIGNATURE
        signed[36..40].copy_from_slice(&16u32.to_le_bytes());
        assert!(has_macho_signature(&signed));

        signed[32..36].copy_from_slice(&0x19u32.to_le_bytes()); // LC_SEGMENT_64
        assert!(!has_macho_signature(&signed));
    }

    #[test]
    fn a_running_exe_reports_a_hash_and_a_signature_state() {
        let s = snapshot();
        assert_eq!(s.sha256.len(), 64);
        assert!(matches!(
            s.signature,
            SignatureState::Unsigned | SignatureState::Embedded | SignatureState::Unreadable(_)
        ));
        assert!(s.version.starts_with("1."));
    }

    #[test]
    fn the_promise_is_explicit() {
        let text = trust_principles().join(" ");
        assert!(text.contains("Aucun droit administrateur"));
        assert!(text.contains("Aucun contournement"));
    }
}
