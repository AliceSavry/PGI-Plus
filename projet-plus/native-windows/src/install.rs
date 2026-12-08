//! Per-user installation, following the original installer's native rules.
//!
//! The 1.0.0 bootstrapper (`ProjetPlus-Windows-Setup (2).exe`) writes HKCU
//! uninstall values in `FUN_00411c6d` (0x411c6d) under the key built by
//! `FUN_00410ddd` (0x410ddd): `SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\<id>`.
//! Its MSI (`projet-plus.wxs`) puts a shortcut named `Projet Plus` in
//! `ProgramMenuFolder` with the description `Ouvrir Projet Plus`, and installs
//! per user under `LocalAppDataFolder` — no administrator rights.
//!
//! The rebuild stays a single portable executable, so this module registers it
//! the same per-user way instead of copying files: a Start Menu shortcut and a
//! matching Apps & features entry. The commands written on 2026-12-05 are the
//! original's own shapes, `"<exe>" /uninstall` and `"<exe>" /uninstall /quiet`
//! (`FUN_00411c6d`, 0x411c6d); `main()` accepts both these and the old
//! `--uninstall` spelling.

use std::path::{Path, PathBuf};
use std::process::Command;

/// `ProgramMenuFolder` shortcut (native Burn variable table at 0x409322).
pub const SHORTCUT_NAME: &str = "Projet Plus - Aperçu natif";
/// `Ouvrir Projet Plus` (projet-plus.wxs MenuShortcut).
pub const SHORTCUT_DESCRIPTION: &str = "Ouvrir Projet Plus - Aperçu natif";
/// `FUN_00410ddd` (0x410ddd) builds this per-user key; the product id is ours.
pub const UNINSTALL_KEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjetPlusApercuNatif";
/// Where the original 1.0.0 MSI installed (`LocalAppDataFolder` + `Projet Plus`).
#[allow(dead_code)]
pub const ORIGINAL_INSTALL_DIR: &str = r"%LOCALAPPDATA%\Projet Plus";

/// The Start Menu `Programs` folder of the current user.
pub fn program_menu_folder() -> Option<PathBuf> {
    std::env::var_os("APPDATA").map(|appdata| {
        PathBuf::from(appdata)
            .join("Microsoft")
            .join("Windows")
            .join("Start Menu")
            .join("Programs")
    })
}

/// `…\Start Menu\Programs\Projet Plus.lnk`.
pub fn shortcut_path() -> Result<PathBuf, String> {
    program_menu_folder()
        .map(|dir| dir.join(format!("{SHORTCUT_NAME}.lnk")))
        .ok_or_else(|| "Le dossier du menu Démarrer est introuvable (APPDATA).".to_string())
}

/// Whether the shortcut this app registers exists.
pub fn is_installed() -> bool {
    shortcut_path().map(|path| path.is_file()).unwrap_or(false)
}

pub fn current_exe() -> Result<PathBuf, String> {
    std::env::current_exe().map_err(|e| format!("Impossible de trouver l'exécutable : {e}"))
}

/// `"C:\…\ProjetPlus.exe" /uninstall` — the exact format written by
/// `FUN_00411c6d` (0x411c6d): `"\"%ls\" %ls"` with the switch `" /uninstall"`.
pub fn uninstall_string(exe: &Path) -> String {
    format!("\"{}\" /uninstall", exe.display())
}

/// `"C:\…\ProjetPlus.exe" /uninstall /quiet` — `FUN_00411c6d` writes
/// `"\"%ls\" /uninstall /quiet"` for `QuietUninstallString`.
pub fn quiet_uninstall_string(exe: &Path) -> String {
    format!("\"{}\" /uninstall /quiet", exe.display())
}

/// `EstimatedSize` in KiB, as `FUN_00411c6d` computes it: the byte count is
/// shifted right by 10 (`param_8 >> 10 | param_7 << 0x16`) and the result is
/// saturated to a DWORD (`0xffffffff` on overflow).
pub fn estimated_size_kb(bytes: u64) -> u32 {
    (bytes >> 10).min(u32::MAX as u64) as u32
}

/// Register the running executable for the current user: create the Start Menu
/// shortcut, then the Apps & features entry. No elevation, no copied files.
pub fn install() -> Result<PathBuf, String> {
    #[cfg(not(target_os = "windows"))]
    {
        Err("L'installation sur ce poste est disponible sous Windows uniquement.".to_string())
    }
    #[cfg(target_os = "windows")]
    {
        let exe = current_exe()?;
        let lnk = shortcut_path()?;
        if let Some(parent) = lnk.parent() {
            std::fs::create_dir_all(parent).map_err(|e| format!("Menu Démarrer inaccessible : {e}"))?;
        }
        create_shortcut(&exe, &lnk)?;
        if let Err(error) = register_uninstall(&exe) {
            // Never leave half an installation behind: the Start Menu entry
            // and the Apps & features entry are created together or not at all.
            let _ = std::fs::remove_file(&lnk);
            return Err(error);
        }
        Ok(lnk)
    }
}

/// Remove the shortcut and the Apps & features entry. Project data and the
/// executable are deliberately left alone.
pub fn uninstall() -> Result<(), String> {
    #[cfg(not(target_os = "windows"))]
    {
        Err("La désinstallation sur ce poste est disponible sous Windows uniquement.".to_string())
    }
    #[cfg(target_os = "windows")]
    {
        let lnk = shortcut_path()?;
        if lnk.exists() {
            std::fs::remove_file(&lnk).map_err(|e| format!("Raccourci impossible à retirer : {e}"))?;
        }
        let key = format!("HKCU\\{UNINSTALL_KEY}");
        // Absent is fine: --uninstall is also used for a clean reinstall.
        let _ = run("reg.exe", &["delete".into(), key, "/f".into()]);
        Ok(())
    }
}

#[cfg(target_os = "windows")]
fn create_shortcut(exe: &Path, lnk: &Path) -> Result<(), String> {
    let dir = exe.parent().unwrap_or_else(|| Path::new("."));
    let script = format!(
        "$ErrorActionPreference='Stop';$s=(New-Object -ComObject WScript.Shell).CreateShortcut({});\
         $s.TargetPath={};$s.WorkingDirectory={};$s.Description={};$s.IconLocation={};$s.Save()",
        ps_quote(&lnk.to_string_lossy()),
        ps_quote(&exe.to_string_lossy()),
        ps_quote(&dir.to_string_lossy()),
        ps_quote(SHORTCUT_DESCRIPTION),
        ps_quote(&format!("{},0", exe.to_string_lossy())),
    );
    let encoded = encode_powershell(&script);
    run(
        "powershell.exe",
        &[
            "-NoProfile".into(),
            "-NonInteractive".into(),
            "-ExecutionPolicy".into(),
            "Bypass".into(),
            "-EncodedCommand".into(),
            encoded,
        ],
    )?;
    if !lnk.is_file() {
        return Err("Windows n'a pas créé le raccourci.".to_string());
    }
    Ok(())
}

#[cfg(target_os = "windows")]
/// The values `FUN_00411c6d` (0x411c6d) writes under the uninstall key.
#[cfg(target_os = "windows")]
fn uninstall_values(exe: &Path) -> Vec<(&'static str, &'static str, String)> {
    let install_dir = exe.parent().map(|p| p.display().to_string()).unwrap_or_default();
    let size_kb = estimated_size_kb(std::fs::metadata(exe).map(|m| m.len()).unwrap_or(0)).to_string();
    vec![
        ("DisplayName", "REG_SZ", SHORTCUT_NAME.to_string()),
        ("DisplayVersion", "REG_SZ", env!("CARGO_PKG_VERSION").to_string()),
        ("Publisher", "REG_SZ", "Projet Plus".to_string()),
        (
            "Comments",
            "REG_SZ",
            "Espace de gestion de projet hors connexion".to_string(),
        ),
        ("InstallLocation", "REG_SZ", install_dir),
        ("DisplayIcon", "REG_SZ", format!("{},0", exe.display())),
        ("UninstallString", "REG_SZ", uninstall_string(exe)),
        ("QuietUninstallString", "REG_SZ", quiet_uninstall_string(exe)),
        ("EstimatedSize", "REG_DWORD", size_kb),
        // ARPNOMODIFY=1 in the original MSI, and NoModify=1 in FUN_00411c6d.
        ("NoModify", "REG_DWORD", "1".to_string()),
    ]
}

#[cfg(target_os = "windows")]
fn register_uninstall(exe: &Path) -> Result<(), String> {
    let key = format!("HKCU\\{UNINSTALL_KEY}");
    for (name, kind, value) in uninstall_values(exe) {
        run(
            "reg.exe",
            &[
                "add".into(),
                key.clone(),
                "/v".into(),
                name.into(),
                "/t".into(),
                kind.into(),
                "/d".into(),
                value,
                "/f".into(),
            ],
        )?;
    }
    Ok(())
}

#[cfg(target_os = "windows")]
fn ps_quote(value: &str) -> String {
    format!("'{}'", value.replace('\'', "''"))
}

#[cfg(target_os = "windows")]
fn run(program: &str, args: &[String]) -> Result<(), String> {
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    use std::os::windows::process::CommandExt;
    let output = Command::new(program)
        .args(args)
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .map_err(|e| format!("{program} : {e}"))?;
    if output.status.success() {
        return Ok(());
    }
    let stderr = String::from_utf8_lossy(&output.stderr).trim().to_string();
    let stdout = String::from_utf8_lossy(&output.stdout).trim().to_string();
    let detail = if !stderr.is_empty() { stderr } else { stdout };
    Err(if detail.is_empty() {
        format!("{program} a échoué (code {})", output.status.code().unwrap_or(-1))
    } else {
        detail
    })
}

/// PowerShell `-EncodedCommand` takes base64 of UTF-16LE source, which keeps
/// the French accent in `Ouvrir` intact whatever the console code page is.
#[cfg(target_os = "windows")]
fn encode_powershell(script: &str) -> String {
    let mut bytes = Vec::with_capacity(script.len() * 2);
    for unit in script.encode_utf16() {
        bytes.extend_from_slice(&unit.to_le_bytes());
    }
    base64(&bytes)
}

fn base64(bytes: &[u8]) -> String {
    const TABLE: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    let mut out = String::with_capacity((bytes.len() + 2) / 3 * 4);
    for chunk in bytes.chunks(3) {
        let b0 = chunk[0];
        let b1 = *chunk.get(1).unwrap_or(&0);
        let b2 = *chunk.get(2).unwrap_or(&0);
        out.push(TABLE[(b0 >> 2) as usize] as char);
        out.push(TABLE[(((b0 & 0x03) << 4) | (b1 >> 4)) as usize] as char);
        out.push(if chunk.len() > 1 {
            TABLE[(((b1 & 0x0f) << 2) | (b2 >> 6)) as usize] as char
        } else {
            '='
        });
        out.push(if chunk.len() > 2 {
            TABLE[(b2 & 0x3f) as usize] as char
        } else {
            '='
        });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn preview_has_its_own_shortcut() {
        assert_eq!(SHORTCUT_NAME, "Projet Plus - Aperçu natif");
        assert_eq!(SHORTCUT_DESCRIPTION, "Ouvrir Projet Plus - Aperçu natif");
        assert_eq!(ORIGINAL_INSTALL_DIR, r"%LOCALAPPDATA%\Projet Plus");
    }

    #[test]
    fn uninstall_key_is_the_native_per_user_key() {
        assert_eq!(
            UNINSTALL_KEY,
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjetPlusApercuNatif"
        );
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn shortcut_lives_in_the_current_users_program_menu() {
        let path = shortcut_path().expect("APPDATA is set on Windows");
        assert!(path.ends_with("Start Menu/Programs/Projet Plus - Aperçu natif.lnk"));
    }

    #[test]
    fn uninstall_commands_use_the_native_burn_switches() {
        let exe = Path::new(r"C:\Program Files\Projet Plus\ProjetPlus.exe");
        assert_eq!(
            uninstall_string(exe),
            r#""C:\Program Files\Projet Plus\ProjetPlus.exe" /uninstall"#
        );
        assert_eq!(
            quiet_uninstall_string(exe),
            r#""C:\Program Files\Projet Plus\ProjetPlus.exe" /uninstall /quiet"#
        );
    }

    #[test]
    fn estimated_size_is_kilobytes_and_saturates() {
        // FUN_00411c6d: bytes >> 10, then a DWORD clamp.
        assert_eq!(estimated_size_kb(0), 0);
        assert_eq!(estimated_size_kb(1023), 0);
        assert_eq!(estimated_size_kb(1024), 1);
        assert_eq!(estimated_size_kb(7_467_520), 7_292);
        assert_eq!(estimated_size_kb(u64::MAX), u32::MAX);
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn uninstall_values_match_the_native_shape() {
        let exe = Path::new(r"C:\App\ProjetPlus.exe");
        let values = uninstall_values(exe);
        let get = |name: &str| {
            values
                .iter()
                .find(|(n, _, _)| *n == name)
                .map(|(_, _, v)| v.as_str())
                .expect("value present")
        };
        assert_eq!(get("DisplayName"), "Projet Plus - Aperçu natif");
        assert_eq!(get("Publisher"), "Projet Plus");
        assert_eq!(get("NoModify"), "1");
        assert_eq!(get("UninstallString"), r#""C:\App\ProjetPlus.exe" /uninstall"#);
        assert_eq!(
            get("QuietUninstallString"),
            r#""C:\App\ProjetPlus.exe" /uninstall /quiet"#
        );
        assert!(values
            .iter()
            .any(|(name, kind, _)| *name == "DisplayIcon" && *kind == "REG_SZ"));
    }

    #[test]
    fn powershell_encoding_is_utf16le_base64() {
        assert_eq!(base64(b"abc"), "YWJj");
        assert_eq!(base64(b"ab"), "YWI=");
        #[cfg(target_os = "windows")]
        {
            assert_eq!(encode_powershell("a"), "YQA=");
            assert_eq!(encode_powershell("é"), "6QA=");
        }
    }
}
