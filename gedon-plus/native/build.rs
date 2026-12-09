//! Gives the Windows executable a clear identity: an application manifest
//! (asInvoker, DPI, long paths, UTF-8) and version information (product name,
//! description, version). This is the "identity card" Windows shows in the
//! file properties and in security dialogs.
//!
//! It is best effort on purpose: on Windows without the SDK resource compiler
//! the application still builds, and the in-app trust panel states plainly
//! that the executable is unsigned. Signing is never done here.

use std::path::{Path, PathBuf};
use std::process::Command;

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rerun-if-changed=resources/app.manifest");
    println!("cargo:rerun-if-changed=resources/version.rc");
    println!("cargo:rerun-if-changed=assets/gedonplus.ico");

    let target_os = std::env::var("CARGO_CFG_TARGET_OS").unwrap_or_default();
    let target_env = std::env::var("CARGO_CFG_TARGET_ENV").unwrap_or_default();
    if target_os != "windows" || target_env != "msvc" {
        return;
    }

    let rc = match find_rc() {
        Some(rc) => rc,
        None => {
            println!(
                "cargo:warning=rc.exe introuvable : le manifeste et les informations de version Windows ne seront pas embarqués."
            );
            return;
        }
    };
    let out_dir = PathBuf::from(std::env::var("OUT_DIR").expect("OUT_DIR"));
    let res = out_dir.join("gedon-identity.res");
    let resources = Path::new("resources");
    let status = Command::new(&rc)
        .current_dir(resources)
        .arg("/nologo")
        .arg("/fo")
        .arg(&res)
        .arg("version.rc")
        .status();
    match status {
        Ok(status) if status.success() => {
            // MSVC's link.exe accepts a compiled .res as an additional input.
            // The manifest and VERSIONINFO then live in the executable itself.
            println!("cargo:rustc-link-arg-bins={}", res.display());
            println!("cargo:rustc-env=GEDON_WINDOWS_IDENTITY=1");
        }
        Ok(status) => println!(
            "cargo:warning=rc.exe a échoué ({status}) : identité Windows non embarquée."
        ),
        Err(err) => println!(
            "cargo:warning=impossible d’exécuter rc.exe ({err}) : identité Windows non embarquée."
        ),
    }
}

fn find_rc() -> Option<PathBuf> {
    if let Ok(path) = std::env::var("GEDON_RC") {
        let path = PathBuf::from(path);
        if path.is_file() {
            return Some(path);
        }
    }
    if let Some(path) = which("rc.exe") {
        return Some(path);
    }
    let kits = Path::new(r"C:\Program Files (x86)\Windows Kits\10\bin");
    let mut versions: Vec<PathBuf> = std::fs::read_dir(kits)
        .ok()?
        .flatten()
        .map(|entry| entry.path())
        .filter(|path| path.is_dir())
        .collect();
    versions.sort();
    versions.reverse();
    for version in versions {
        let candidate = version.join("x64").join("rc.exe");
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

fn which(name: &str) -> Option<PathBuf> {
    let path = std::env::var_os("PATH")?;
    for folder in std::env::split_paths(&path) {
        let candidate = folder.join(name);
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}
