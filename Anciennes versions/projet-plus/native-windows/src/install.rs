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
//!
//! The 2026-12-06 pass added the bundle's four-part version (`1.0.0.0`, from
//! `UX\manifest.xml`) and its `VersionNT64` condition. `FUN_0040863c`
//! (0x40863c) resolves that variable with `IsWow64Process`; a 64-bit rebuild
//! asks `GetNativeSystemInfo` instead and refuses other machines with the
//! bundle's own message, « Projet Plus nécessite Windows 64 bits (x64). ».
//!
//! The 2026-12-07 pass read the engine's command-line parser
//! `FUN_004178e6` (0x4178e6): a switch may start with `/` or `-`, matching is
//! case-insensitive, `/package`/`/update` select install, `/repair` means
//! repair, `/uninstall` means uninstall, `/modify` opens the Manage mode and
//! `/layout` prepares a local copy; `/quiet` + `/passive` only reduce the UI.
//! The 2026-12-11 re-read corrected one claim: the parser has **no `install`
//! literal** — install is the default action (5), so `/install` works without
//! being compared, exactly as the theme's HelpText documents it. `modify` (6)
//! and `layout` (2) are compared and were missing from the rebuild; both are
//! now wired. `FUN_0042a919` (0x42a919) finds an existing bundle by
//! enumerating the `…\CurrentVersion\Uninstall` keys under HKCU or HKLM, so
//! the rebuild now treats *either* its Start Menu shortcut *or* its HKCU
//! registration as "installed", and offers the original's « Gérer Projet
//! Plus » page with **Réparer** (`thm.wxl` `ModifyRepairButton`).
//!
//! The 2026-12-10 pass read the MSI's `Upgrade` table and the engine's relation
//! classifier: an installed version above **1.0.0** is a **Downgrade**
//! (`FUN_0042566f` 0x42566f compares the packed versions; `FUN_00415fac`
//! 0x415fac names relation 1 "Downgrade"; the packing is `FUN_0040436c`
//! 0x40436c). The MSI's `LaunchCondition` `NOT WIX_DOWNGRADE_DETECTED` refuses
//! that case with « Une version plus récente de Projet Plus est déjà
//! installée. » `install()` and `repair()` now apply the same rule.

use std::cmp::Ordering;
use std::path::{Path, PathBuf};
use std::process::Command;

/// `ProgramMenuFolder` shortcut (native Burn variable table at 0x409322).
pub const SHORTCUT_NAME: &str = "Projet Plus";
/// `Ouvrir Projet Plus` (projet-plus.wxs MenuShortcut).
pub const SHORTCUT_DESCRIPTION: &str = "Ouvrir Projet Plus";
/// `FUN_00410ddd` (0x410ddd) builds this per-user key; the product id is ours.
pub const UNINSTALL_KEY: &str = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjetPlus";
/// Where the original 1.0.0 MSI installed (`LocalAppDataFolder` + `Projet Plus`).
#[allow(dead_code)]
pub const ORIGINAL_INSTALL_DIR: &str = r"%LOCALAPPDATA%\Projet Plus";

/// The bundle manifest (`UX\manifest.xml`) version, `1.0.0.0`. The MSI table says
/// `1.0.0`; Burn writes the four-part bundle version to `DisplayVersion`
/// (`FUN_00411c6d`, `0x411c6d`).
pub const BUNDLE_VERSION: &str = "1.0.0.0";

/// `Bundle/UpgradeCode` in `projet-plus-setup.wxs`, also the `RelatedBundle` id.
/// Recorded, **not** registered: sharing it would make Windows treat this
/// rebuild as an upgrade of the person's original Projet Plus installation.
#[allow(dead_code)]
pub const ORIGINAL_UPGRADE_CODE: &str = "{B2D31452-7CAD-531C-9634-5D960807D308}";

/// `Registration Id` and `ProviderKey` in `UX\manifest.xml`; the original's
/// uninstall key is `...\Uninstall\{2758917d-…}`.
#[allow(dead_code)]
pub const ORIGINAL_REGISTRATION_ID: &str = "{2758917d-121b-4f5c-a7de-8cd27799e81d}";

/// `MsiPackage/ProductCode` in `UX\manifest.xml` and the MSI `Product` table.
#[allow(dead_code)]
pub const ORIGINAL_MSI_PRODUCT_CODE: &str = "{9224A316-C037-4E6B-8440-C39082B6B0E1}";

/// MSI `UpgradeCode` (`projet-plus.wxs`).
#[allow(dead_code)]
pub const ORIGINAL_MSI_UPGRADE_CODE: &str = "{5043B9E4-769E-5BDA-A6AE-8574532C4B40}";

/// `InstallSize` of the chained MSI in the bundle manifest, in bytes.
#[allow(dead_code)]
pub const ORIGINAL_INSTALLED_SIZE: u64 = 32_812_869;

/// `Size` of the embedded MSI payload in the bundle manifest, in bytes.
#[allow(dead_code)]
pub const ORIGINAL_PAYLOAD_SIZE: u64 = 13_431_328;

/// `WixBalCondition` in `UX\BootstrapperApplicationData.xml` and
/// `projet-plus-setup.wxs:6`. The original evaluates `VersionNT64` before the
/// UI starts; `FUN_0040863c` (`0x40863c`) is the variable resolver that reads
/// it through `RtlGetVersion` + `IsWow64Process` (the bootstrapper is 32-bit).
pub const WINDOWS_64_ONLY_MESSAGE: &str = "Projet Plus nécessite Windows 64 bits (x64).";

/// The MSI `Upgrade` table's downgrade row (`VersionMin = 1.0.0`, no inclusive
/// bit) and its `LaunchCondition` `NOT WIX_DOWNGRADE_DETECTED`; this is that
/// condition's `Description` in `ProjetPlus-Windows-x64.msi`. Burn reaches the
/// same verdict as relation **1** (`Downgrade`) in `FUN_0042566f` (0x42566f),
/// named by `FUN_00415fac` (0x415fac).
pub const DOWNGRADE_MESSAGE: &str = "Une version plus récente de Projet Plus est déjà installée.";

/// French strings from `UX\thm.wxl` (`fr-fr`, language 1036), the file the
/// original passes as `LocalizationFile`.
pub const INSTALL_HEADER: &str = "Installer Projet Plus";
pub const INSTALL_MESSAGE: &str =
    "Cliquez sur Installer pour ajouter Projet Plus à votre menu Démarrer.";
pub const INSTALL_BUTTON: &str = "Installer";
pub const UNINSTALL_BUTTON: &str = "Désinstaller";
pub const SUCCESS_INSTALL_HEADER: &str = "Installation terminée";
pub const SUCCESS_UNINSTALL_HEADER: &str = "Désinstallation terminée";
/// `thm.wxl` `FailureInstallHeader`. The theme uses the typographic apostrophe
/// (U+2019), not the ASCII one; the string is shown verbatim in the error box.
pub const FAILURE_INSTALL_HEADER: &str = "L’installation a échoué";
pub const FAILURE_UNINSTALL_HEADER: &str = "La désinstallation a échoué";

/// The installed state shows the original's Manage page, not the Install page:
/// `thm.wxl` `ModifyHeader` = « Gérer Projet Plus ».
pub const MODIFY_HEADER: &str = "Gérer Projet Plus";
/// `thm.wxl` `ModifyRepairButton` = « &Réparer » (the accelerator is dropped).
pub const REPAIR_BUTTON: &str = "Réparer";
/// `thm.wxl` `SuccessRepairHeader` = « Réparation terminée ».
pub const SUCCESS_REPAIR_HEADER: &str = "Réparation terminée";
/// `thm.wxl` `FailureRepairHeader` = « La réparation a échoué ».
pub const FAILURE_REPAIR_HEADER: &str = "La réparation a échoué";

/// The installer action, using the same values as the engine's parser
/// `FUN_004178e6` (0x4178e6): install/update = 5, modify = 6, repair = 7,
/// uninstall = 3. `/layout` is action 2 and carries a folder instead of an
/// action on the installed bits, so it is handled separately
/// ([`is_layout_switch`], [`layout`]).
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Action {
    Install,
    Modify,
    Repair,
    Uninstall,
}

impl Action {
    /// `/package`/`/update` select install (5), `/modify` the Manage mode (6),
    /// `/repair` repair (7), `/uninstall` uninstall (3). `/install` also maps
    /// to install even though the native parser never compares that word:
    /// install is the default action, and the theme's HelpText documents it.
    /// Names are compared case-insensitively, as `CompareStringW(…, 1, …)` does.
    pub fn from_switch(name: &str) -> Option<Action> {
        if name.eq_ignore_ascii_case("install")
            || name.eq_ignore_ascii_case("package")
            || name.eq_ignore_ascii_case("update")
        {
            Some(Action::Install)
        } else if name.eq_ignore_ascii_case("modify") {
            Some(Action::Modify)
        } else if name.eq_ignore_ascii_case("repair") {
            Some(Action::Repair)
        } else if name.eq_ignore_ascii_case("uninstall") {
            Some(Action::Uninstall)
        } else {
            None
        }
    }
}

/// `FUN_004178e6` strips exactly one leading `/` or `-` before comparing a
/// switch (`CompareStringW` with `NORM_IGNORECASE`). The rebuild also keeps
/// its own `--switch` spelling, so `--install`, `-install` and `/install` are
/// the same switch.
pub fn switch_name(arg: &str) -> Option<&str> {
    let rest = arg
        .strip_prefix("--")
        .or_else(|| arg.strip_prefix('/'))
        .or_else(|| arg.strip_prefix('-'))?;
    (!rest.is_empty()).then_some(rest)
}

/// `/quiet` and `/passive` reduce or hide the installer UI in
/// `FUN_004178e6` (display state 2 and 3). The parser's display-2 branch
/// compares four strings, not just the long spelling: `q` (`0x458fa4`),
/// `quiet` (`0x458fa8`), `s` (`0x458fb4`) and `silent` (`0x458fb8`). The
/// rebuild's install is instantaneous, so all of them simply suppress the
/// blocking message box; the `/norestart`, `/forcerestart` and
/// `/promptrestart` states are irrelevant because the rebuild never restarts
/// Windows.
pub fn is_display_reducing_switch(name: &str) -> bool {
    name.eq_ignore_ascii_case("quiet")
        || name.eq_ignore_ascii_case("q")
        || name.eq_ignore_ascii_case("silent")
        || name.eq_ignore_ascii_case("s")
        || name.eq_ignore_ascii_case("passive")
}

/// Whether the switch is one of the restart states `FUN_004178e6` accepts.
pub fn is_restart_switch(name: &str) -> bool {
    name.eq_ignore_ascii_case("norestart")
        || name.eq_ignore_ascii_case("forcerestart")
        || name.eq_ignore_ascii_case("promptrestart")
}

/// What the two installation artefacts say about this machine. The original
/// engine considers a bundle installed when its registration exists
/// (`FUN_0042a919` enumerates `…\Uninstall` under HKCU/HKLM), independently of
/// the Start Menu shortcut.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct InstallState {
    pub shortcut: bool,
    pub registered: bool,
}

impl InstallState {
    pub fn is_installed(self) -> bool {
        self.shortcut || self.registered
    }

    /// Both artefacts are present, so the Manage page can say the installation
    /// is complete. Otherwise « Réparer » restores the missing one.
    pub fn is_complete(self) -> bool {
        self.shortcut && self.registered
    }
}

/// The outcome of a repair: the shortcut is always rewritten, the registration
/// always refreshed, and `shortcut_restored` records whether it had been lost.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct RepairReport {
    pub shortcut_restored: bool,
    pub registration_rewritten: bool,
}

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

/// Whether the Start Menu shortcut this app registers exists.
pub fn shortcut_present() -> bool {
    shortcut_path().map(|path| path.is_file()).unwrap_or(false)
}

#[cfg(target_os = "windows")]
static REGISTERED: std::sync::Mutex<Option<bool>> = std::sync::Mutex::new(None);

/// Whether the HKCU Apps & features entry exists. The lookup runs `reg query`
/// once and is cached until the next install/repair/uninstall, so the Settings
/// panel can ask on every frame. It is the same key the engine enumerates in
/// `FUN_0042a919` (0x42a919): `…\CurrentVersion\Uninstall` under HKCU.
pub fn registration_present() -> bool {
    #[cfg(not(target_os = "windows"))]
    {
        false
    }
    #[cfg(target_os = "windows")]
    {
        let mut cached = REGISTERED.lock().unwrap_or_else(|error| error.into_inner());
        if let Some(value) = *cached {
            return value;
        }
        let value = reg_key_exists();
        *cached = Some(value);
        value
    }
}

#[cfg(target_os = "windows")]
fn forget_registration() {
    *REGISTERED.lock().unwrap_or_else(|error| error.into_inner()) = None;
}

#[cfg(not(target_os = "windows"))]
fn forget_registration() {}

/// Both installation artefacts. A bundle counts as installed when its
/// registration exists, even if the Start Menu shortcut was deleted.
pub fn state() -> InstallState {
    InstallState {
        shortcut: shortcut_present(),
        registered: registration_present(),
    }
}

/// Whether either artefact of this installation is present.
pub fn is_installed() -> bool {
    state().is_installed()
}

#[cfg(target_os = "windows")]
fn reg_key_exists() -> bool {
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    use std::os::windows::process::CommandExt;
    use std::process::Stdio;
    let key = format!("HKCU\\{UNINSTALL_KEY}");
    Command::new("reg.exe")
        .args(["query", &key, "/v", "DisplayName"])
        .creation_flags(CREATE_NO_WINDOW)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|status| status.success())
        .unwrap_or(false)
}

pub fn current_exe() -> Result<PathBuf, String> {
    std::env::current_exe().map_err(|e| format!("Impossible de trouver l'exécutable : {e}"))
}

/// `/layout` (action 2 in `FUN_004178e6`, 0x4178e6). The theme documents it as
/// « /layout [dossier] prépare une copie locale » (`thm.wxl` `HelpText`). The
/// 1.0.0 bundle copies its package payload; the rebuild is one executable, so
/// its local copy is that executable.
pub fn is_layout_switch(name: &str) -> bool {
    name.eq_ignore_ascii_case("layout")
}

/// Copy `exe` into `folder` and return the written path. An existing file is
/// replaced, exactly as a repeated layout refreshes its copy. Copying a file
/// onto itself is a no-op that still reports the path.
pub fn layout_to(exe: &Path, folder: &Path) -> Result<PathBuf, String> {
    let name = exe
        .file_name()
        .ok_or_else(|| "Le nom de l'exécutable est introuvable.".to_string())?;
    std::fs::create_dir_all(folder)
        .map_err(|e| format!("Impossible de créer {} : {e}", folder.display()))?;
    let destination = folder.join(name);
    if destination.as_path() != exe {
        std::fs::copy(exe, &destination)
            .map_err(|e| format!("Impossible de copier vers {} : {e}", destination.display()))?;
    }
    Ok(destination)
}

/// `/layout <dossier>` for the running program.
pub fn layout(folder: &Path) -> Result<PathBuf, String> {
    layout_to(&current_exe()?, folder)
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

/// `EstimatedSize` in KiB, as `FUN_00411c6d` computes it. The body receives the
/// byte count split into two 32-bit words and evaluates
/// `param_7 >> 10 | param_8 << 0x16`; when `param_8 >> 10 != 0` the expression
/// would overflow a DWORD, so the writer saturates to `0xffffffff`. For
/// ordinary sizes this equals `bytes >> 10`; the boundary is 2^42 bytes.
pub fn estimated_size_kb(bytes: u64) -> u32 {
    let low = bytes as u32;
    let high = (bytes >> 32) as u32;
    if high >> 10 != 0 {
        u32::MAX
    } else {
        (low >> 10) | (high << 22)
    }
}

#[cfg(target_os = "windows")]
#[repr(C)]
struct SystemInfo {
    processor_architecture: u16,
    reserved: u16,
    page_size: u32,
    minimum_application_address: *mut core::ffi::c_void,
    maximum_application_address: *mut core::ffi::c_void,
    active_processor_mask: usize,
    number_of_processors: u32,
    processor_type: u32,
    allocation_granularity: u32,
    processor_level: u16,
    processor_revision: u16,
}

#[cfg(target_os = "windows")]
#[link(name = "kernel32")]
extern "system" {
    fn GetNativeSystemInfo(lp_system_information: *mut SystemInfo);
}

/// The original's launch condition is `VersionNT64` with the exact message in
/// `WINDOWS_64_ONLY_MESSAGE`. The 32-bit bootstrapper resolves it in
/// `FUN_0040863c` (`0x40863c`): `RtlGetVersion` for the version variables and
/// `IsWow64Process` for `VersionNT64` (id `2` in the variable table at
/// `0x409322`). A 64-bit rebuild cannot use `IsWow64Process` — that answers
/// "is this a 32-bit process on 64-bit Windows" — so it asks Windows for the
/// native architecture instead and accepts AMD64 (`9`), IA64 (`6`) and
/// ARM64 (`12`).
#[cfg(target_os = "windows")]
pub fn is_64_bit_windows() -> bool {
    // PROCESSOR_ARCHITECTURE_INTEL = 0, IA64 = 6, AMD64 = 9, ARM64 = 12.
    let mut info: SystemInfo = unsafe { std::mem::zeroed() };
    unsafe { GetNativeSystemInfo(&mut info) };
    matches!(info.processor_architecture, 6 | 9 | 12)
}

#[cfg(not(target_os = "windows"))]
pub fn is_64_bit_windows() -> bool {
    false
}

/// Parse a dotted version the way `FUN_0040436c` (0x40436c) does: an optional
/// leading `v`/`V`, one to four decimal parts, no empty part, each part a
/// 16-bit value, missing trailing parts filled with zero. The native body packs
/// the parts as `major << 48 | minor << 32 | build << 16 | revision` — its
/// shift is `0x30 - offset`, `0x10` per part — and compares that 64-bit value.
pub fn version_parts(text: &str) -> Option<[u16; 4]> {
    let text = text
        .strip_prefix('v')
        .or_else(|| text.strip_prefix('V'))
        .unwrap_or(text);
    let mut parts = [0u16; 4];
    let mut count = 0;
    for part in text.split('.') {
        if count == parts.len() || part.is_empty() || !part.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        parts[count] = part.parse().ok()?;
        count += 1;
    }
    if count == 0 {
        None
    } else {
        Some(parts)
    }
}

/// Numeric comparison of two dotted versions, equivalent to comparing the
/// packed 64-bit values in `FUN_0040436c` (0x40436c). `None` when either side
/// does not parse.
pub fn compare_versions(left: &str, right: &str) -> Option<Ordering> {
    Some(version_parts(left)?.cmp(&version_parts(right)?))
}

/// `true` when the registered version is newer than this build — the case
/// `FUN_0042566f` (0x42566f) reports as relation 1 (`Downgrade`).
pub fn is_downgrade(installed: &str) -> bool {
    compare_versions(installed, BUNDLE_VERSION) == Some(Ordering::Greater)
}

/// The MSI launch condition `NOT WIX_DOWNGRADE_DETECTED`, as a decision. The
/// `Upgrade` table's bounds are exclusive, so an equal version is neither an
/// upgrade nor a downgrade; an unreadable value is not silently called one.
pub fn check_downgrade(installed: Option<&str>) -> Result<(), String> {
    match installed {
        Some(version) if is_downgrade(version) => Err(DOWNGRADE_MESSAGE.to_string()),
        _ => Ok(()),
    }
}

/// `DisplayVersion` under the rebuild's uninstall key. The original reads the
/// registered product's `VersionString` in `FUN_0042566f` (0x42566f); this is
/// the same value through `reg.exe`. `None` when the key or value is absent.
#[cfg(target_os = "windows")]
pub fn installed_version() -> Option<String> {
    const CREATE_NO_WINDOW: u32 = 0x0800_0000;
    use std::os::windows::process::CommandExt;
    let key = format!("HKCU\\{UNINSTALL_KEY}");
    let output = Command::new("reg.exe")
        .args(["query", &key, "/v", "DisplayVersion"])
        .creation_flags(CREATE_NO_WINDOW)
        .output()
        .ok()?;
    if !output.status.success() {
        return None;
    }
    parse_display_version(&String::from_utf8_lossy(&output.stdout))
}

#[cfg(not(target_os = "windows"))]
pub fn installed_version() -> Option<String> {
    None
}

/// The `DisplayVersion` value of a `reg query <key> /v DisplayVersion` output:
/// `    DisplayVersion    REG_SZ    1.0.0.0`. `None` for another type or no
/// matching line.
pub fn parse_display_version(text: &str) -> Option<String> {
    text.lines().find_map(|line| {
        let mut fields = line.split_whitespace();
        if fields.next()? != "DisplayVersion" {
            return None;
        }
        if !fields.next()?.eq_ignore_ascii_case("REG_SZ") {
            return None;
        }
        fields.next().map(str::to_string)
    })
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
        if !is_64_bit_windows() {
            return Err(WINDOWS_64_ONLY_MESSAGE.to_string());
        }
        check_downgrade(installed_version().as_deref())?;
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
        forget_registration();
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
        forget_registration();
        Ok(())
    }
}

/// `/repair` (action 7 in `FUN_004178e6`, 0x4178e6): re-apply the
/// registration without uninstalling first. `FUN_0041457b` (0x41457b) plans
/// install/modify/repair with « keep registration » and only uninstall removes
/// it, so repair rewrites the same values instead of deleting and recreating
/// the bundle. A missing Start Menu shortcut is recreated here; a missing
/// registration is rewritten; both actions are idempotent.
pub fn repair() -> Result<RepairReport, String> {
    #[cfg(not(target_os = "windows"))]
    {
        Err("La réparation sur ce poste est disponible sous Windows uniquement.".to_string())
    }
    #[cfg(target_os = "windows")]
    {
        if !is_64_bit_windows() {
            return Err(WINDOWS_64_ONLY_MESSAGE.to_string());
        }
        check_downgrade(installed_version().as_deref())?;
        if !is_installed() {
            return Err(
                "Projet Plus n'est pas installé sur ce poste : il n'y a rien à réparer.".to_string(),
            );
        }
        let exe = current_exe()?;
        let lnk = shortcut_path()?;
        let report = RepairReport {
            shortcut_restored: !lnk.is_file(),
            registration_rewritten: true,
        };
        if let Some(parent) = lnk.parent() {
            std::fs::create_dir_all(parent)
                .map_err(|e| format!("Menu Démarrer inaccessible : {e}"))?;
        }
        create_shortcut(&exe, &lnk)?;
        register_uninstall(&exe)?;
        forget_registration();
        Ok(report)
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
    let size_kb = estimated_size_kb(std::fs::metadata(exe).map(|m| m.len()).unwrap_or(0));
    let mut values = vec![
        // FUN_00410e93 -> FUN_004106cb: the engine variable WixBundleName,
        // else the bundle's own fallback string. UX\manifest.xml names it
        // "Projet Plus".
        ("DisplayName", "REG_SZ", "Projet Plus".to_string()),
        // UX\manifest.xml: the bundle version is 1.0.0.0, not the MSI's 1.0.0.
        ("DisplayVersion", "REG_SZ", BUNDLE_VERSION.to_string()),
        // FUN_00411c6d -> FUN_00410663: the engine variable
        // WixBundleManufacturer, else the bundle's fallback string.
        ("Publisher", "REG_SZ", "Projet Plus".to_string()),
        // FUN_00411c6d writes DisplayIcon as "%s,0" of the cached executable.
        ("DisplayIcon", "REG_SZ", format!("{},0", exe.display())),
        ("UninstallString", "REG_SZ", uninstall_string(exe)),
        ("QuietUninstallString", "REG_SZ", quiet_uninstall_string(exe)),
        // ARPNOMODIFY=1 in the original MSI, and NoModify=1 in FUN_00411c6d.
        ("NoModify", "REG_DWORD", "1".to_string()),
    ];
    // FUN_00411c6d writes EstimatedSize only when the size flag is set and
    // (high >> 10) != 0 || computed != 0; a zero byte count writes nothing.
    // It never writes InstallLocation.
    if size_kb != 0 {
        values.push(("EstimatedSize", "REG_DWORD", size_kb.to_string()));
    }
    values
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
    fn shortcut_identity_matches_the_original_installer() {
        assert_eq!(SHORTCUT_NAME, "Projet Plus");
        assert_eq!(SHORTCUT_DESCRIPTION, "Ouvrir Projet Plus");
        assert_eq!(ORIGINAL_INSTALL_DIR, r"%LOCALAPPDATA%\Projet Plus");
    }

    #[test]
    fn uninstall_key_is_the_native_per_user_key() {
        assert_eq!(
            UNINSTALL_KEY,
            r"Software\Microsoft\Windows\CurrentVersion\Uninstall\ProjetPlus"
        );
    }

    #[cfg(target_os = "windows")]
    #[test]
    fn shortcut_lives_in_the_current_users_program_menu() {
        let path = shortcut_path().expect("APPDATA is set on Windows");
        assert!(path.ends_with("Start Menu/Programs/Projet Plus.lnk") || path.ends_with(r"Start Menu\Programs\Projet Plus.lnk"));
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
        // FUN_00411c6d: (low >> 10) | (high << 22), clamp when high >> 10 != 0.
        assert_eq!(estimated_size_kb(0), 0);
        assert_eq!(estimated_size_kb(1023), 0);
        assert_eq!(estimated_size_kb(1024), 1);
        assert_eq!(estimated_size_kb(7_467_520), 7_292);
        // Crossing into the high DWORD: 4 GiB is exactly 4 194 304 KiB.
        assert_eq!(estimated_size_kb(1 << 32), 1 << 22);
        // The last value below 2^42 fits a DWORD; 2^42 would be 2^32 and clamps.
        assert_eq!(estimated_size_kb((1 << 42) - 1), u32::MAX);
        assert_eq!(estimated_size_kb(1 << 42), u32::MAX);
        assert_eq!(estimated_size_kb(u64::MAX), u32::MAX);
    }

    #[test]
    fn version_packing_matches_the_native_parser() {
        // FUN_0040436c: optional v/V, one to four parts, 16 bits each, no
        // empty part; missing trailing parts are zero.
        assert_eq!(version_parts("1.0.0.0"), Some([1, 0, 0, 0]));
        assert_eq!(version_parts("v2.3"), Some([2, 3, 0, 0]));
        assert_eq!(version_parts("V10.20.30.40000"), Some([10, 20, 30, 40000]));
        assert_eq!(version_parts("7"), Some([7, 0, 0, 0]));
        assert_eq!(version_parts("1.0.0.0.0"), None);
        assert_eq!(version_parts("1..0"), None);
        assert_eq!(version_parts("1.0.0."), None);
        assert_eq!(version_parts("1.0.0.65536"), None);
        assert_eq!(version_parts("1.0.0.x"), None);
        assert_eq!(version_parts(""), None);
    }

    #[test]
    fn versions_compare_numerically_with_missing_parts_as_zero() {
        assert_eq!(compare_versions("1.0.0.1", "1.0.0.0"), Some(Ordering::Greater));
        assert_eq!(compare_versions("1.0.0", "1.0.0.0"), Some(Ordering::Equal));
        assert_eq!(compare_versions("2.0.0.0", "1.9.9.9"), Some(Ordering::Greater));
        assert_eq!(compare_versions("1.10.0.0", "1.9.9.9"), Some(Ordering::Greater));
        assert_eq!(compare_versions("1.0.0.0", "1.0.0.1"), Some(Ordering::Less));
        assert_eq!(compare_versions("garbage", "1.0.0.0"), None);
    }

    #[test]
    fn a_newer_registered_version_blocks_install_and_repair() {
        // MSI Upgrade: VersionMax/VersionMin are 1.0.0 with no inclusive bit,
        // so equal is neither; above it is WIX_DOWNGRADE_DETECTED, and the
        // LaunchCondition NOT WIX_DOWNGRADE_DETECTED refuses with this text.
        assert_eq!(
            DOWNGRADE_MESSAGE,
            "Une version plus récente de Projet Plus est déjà installée."
        );
        assert!(is_downgrade("1.0.0.1"));
        assert!(is_downgrade("1.1.0.0"));
        assert!(!is_downgrade("1.0.0.0"));
        assert!(!is_downgrade("0.9.9.9"));
        assert!(check_downgrade(Some("1.1.0.0")).is_err());
        assert_eq!(check_downgrade(Some("1.0.0.0")), Ok(()));
        assert_eq!(check_downgrade(Some("0.9.0.0")), Ok(()));
        assert_eq!(check_downgrade(None), Ok(()));
        // A corrupt DisplayVersion is not silently treated as a downgrade.
        assert_eq!(check_downgrade(Some("unknown")), Ok(()));
    }

    #[test]
    fn registered_display_version_is_read_from_the_reg_query_line() {
        let text = "\r\nHKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\ProjetPlus\r\n    DisplayVersion    REG_SZ    1.0.0.0\r\n";
        assert_eq!(parse_display_version(text), Some("1.0.0.0".to_string()));
        assert_eq!(parse_display_version(""), None);
        assert_eq!(parse_display_version("    DisplayVersion    REG_DWORD    1"), None);
        assert_eq!(
            parse_display_version("    DisplayName    REG_SZ    Projet Plus"),
            None
        );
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
        assert_eq!(get("DisplayName"), "Projet Plus");
        // UX\manifest.xml Registration Version/Arp DisplayVersion = 1.0.0.0.
        assert_eq!(get("DisplayVersion"), "1.0.0.0");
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
        // FUN_00411c6d writes no InstallLocation and omits a zero size.
        assert!(!values.iter().any(|(name, _, _)| *name == "InstallLocation"));
        assert!(!values.iter().any(|(name, _, _)| *name == "EstimatedSize"));
    }

    #[test]
    fn bundle_identity_and_launch_condition_match_the_original() {
        assert_eq!(BUNDLE_VERSION, "1.0.0.0");
        assert_eq!(ORIGINAL_UPGRADE_CODE, "{B2D31452-7CAD-531C-9634-5D960807D308}");
        assert_eq!(ORIGINAL_REGISTRATION_ID, "{2758917d-121b-4f5c-a7de-8cd27799e81d}");
        assert_eq!(ORIGINAL_MSI_PRODUCT_CODE, "{9224A316-C037-4E6B-8440-C39082B6B0E1}");
        assert_eq!(ORIGINAL_MSI_UPGRADE_CODE, "{5043B9E4-769E-5BDA-A6AE-8574532C4B40}");
        assert_eq!(ORIGINAL_INSTALLED_SIZE, 32_812_869);
        assert_eq!(ORIGINAL_PAYLOAD_SIZE, 13_431_328);
        assert_eq!(
            WINDOWS_64_ONLY_MESSAGE,
            "Projet Plus nécessite Windows 64 bits (x64)."
        );
        assert_eq!(INSTALL_HEADER, "Installer Projet Plus");
        assert_eq!(
            INSTALL_MESSAGE,
            "Cliquez sur Installer pour ajouter Projet Plus à votre menu Démarrer."
        );
        assert_eq!(INSTALL_BUTTON, "Installer");
        assert_eq!(UNINSTALL_BUTTON, "Désinstaller");
        assert_eq!(SUCCESS_INSTALL_HEADER, "Installation terminée");
        assert_eq!(SUCCESS_UNINSTALL_HEADER, "Désinstallation terminée");
        assert_eq!(FAILURE_INSTALL_HEADER, "L’installation a échoué");
        assert_eq!(FAILURE_UNINSTALL_HEADER, "La désinstallation a échoué");
        #[cfg(target_os = "windows")]
        assert!(is_64_bit_windows(), "the test host is 64-bit Windows");
    }

    #[test]
    fn burn_switches_accept_slash_and_dash_prefixes_case_insensitively() {
        // FUN_004178e6 compares the text after one leading '/' or '-'.
        assert_eq!(switch_name("/install"), Some("install"));
        assert_eq!(switch_name("-repair"), Some("repair"));
        assert_eq!(switch_name("--uninstall"), Some("uninstall"));
        assert_eq!(switch_name("/REPAIR"), Some("REPAIR"));
        assert_eq!(switch_name("install"), None);
        assert_eq!(switch_name("/"), None);
        assert_eq!(Action::from_switch("repair"), Some(Action::Repair));
        assert_eq!(Action::from_switch("Uninstall"), Some(Action::Uninstall));
        assert_eq!(Action::from_switch("package"), Some(Action::Install));
        assert_eq!(Action::from_switch("update"), Some(Action::Install));
        // Action 6: the Manage mode. `/layout` is action 2 and carries a folder,
        // so it is not an Action; it is recognized by is_layout_switch.
        assert_eq!(Action::from_switch("modify"), Some(Action::Modify));
        assert_eq!(Action::from_switch("MODIFY"), Some(Action::Modify));
        assert_eq!(Action::from_switch("layout"), None);
        assert!(is_layout_switch("layout"));
        assert!(is_layout_switch("LAYOUT"));
        assert!(is_display_reducing_switch("quiet"));
        // FUN_004178e6's display-2 branch also compares "q" (0x458fa4),
        // "s" (0x458fb4) and "silent" (0x458fb8).
        assert!(is_display_reducing_switch("q"));
        assert!(is_display_reducing_switch("Q"));
        assert!(is_display_reducing_switch("s"));
        assert!(is_display_reducing_switch("silent"));
        assert!(is_display_reducing_switch("PASSIVE"));
        assert!(!is_display_reducing_switch("pass"));
        assert!(is_restart_switch("norestart"));
        assert!(!is_restart_switch("log"));
    }

    #[test]
    fn a_bundle_is_installed_when_either_artefact_exists() {
        // FUN_0042a919 finds a bundle by its uninstall registration, so a
        // deleted shortcut must not make the bundle "not installed".
        assert!(!InstallState { shortcut: false, registered: false }.is_installed());
        assert!(InstallState { shortcut: true, registered: false }.is_installed());
        assert!(InstallState { shortcut: false, registered: true }.is_installed());
        assert!(InstallState { shortcut: true, registered: true }.is_installed());
        assert!(!InstallState { shortcut: true, registered: false }.is_complete());
        assert!(InstallState { shortcut: true, registered: true }.is_complete());
    }

    #[test]
    fn repair_wording_comes_from_the_french_theme() {
        // .build\exe-check\UX\thm.wxl, culture fr-fr: the Modify page and its
        // success/failure headers used by the rebuild.
        assert_eq!(MODIFY_HEADER, "Gérer Projet Plus");
        assert_eq!(REPAIR_BUTTON, "Réparer");
        assert_eq!(SUCCESS_REPAIR_HEADER, "Réparation terminée");
        assert_eq!(FAILURE_REPAIR_HEADER, "La réparation a échoué");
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

    #[test]
    fn layout_writes_a_local_copy_of_the_program() {
        // FUN_004178e6 action 2 and thm.wxl HelpText:
        // « /layout [dossier] prépare une copie locale ».
        let base = std::env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join("target")
            .join(format!("pplus-layout-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&base);
        std::fs::create_dir_all(&base).expect("temp root");
        let source = base.join("ProjetPlus.exe");
        std::fs::write(&source, b"programme").expect("write source");
        let folder = base.join("copie");
        let written = layout_to(&source, &folder).expect("layout");
        assert_eq!(written, folder.join("ProjetPlus.exe"));
        assert_eq!(std::fs::read(&written).expect("read copy"), b"programme");
        // A second layout refreshes the copy rather than failing.
        std::fs::write(&source, b"programme 2").expect("rewrite source");
        layout_to(&source, &folder).expect("second layout");
        assert_eq!(std::fs::read(&written).expect("read copy"), b"programme 2");
        let _ = std::fs::remove_dir_all(&base);
    }
}
