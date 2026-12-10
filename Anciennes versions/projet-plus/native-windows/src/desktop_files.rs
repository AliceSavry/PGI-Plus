use std::{io::Read, path::Path, process::Command};

pub fn read_backup(path: &Path) -> Result<String, String> {
    let source = std::fs::File::open(path).map_err(|error| error.to_string())?;
    let mut text = String::new();
    source.take(64 * 1024 * 1024 + 1).read_to_string(&mut text).map_err(|error| error.to_string())?;
    if text.len() > 64 * 1024 * 1024 { return Err("Le fichier dépasse 64 Mo.".into()); }
    Ok(text)
}

pub fn choose_backup() -> Result<Option<String>, String> {
    #[cfg(target_os = "windows")]
    let output = {
        use std::os::windows::process::CommandExt;
        const PICKER: &str = r#"
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.OpenFileDialog
$dialog.Title = 'Ouvrir une sauvegarde Projet Plus'
$dialog.Filter = 'Sauvegardes Projet Plus (*.json;*.ppplus)|*.json;*.ppplus|Documents (*.pdf;*.txt;*.md)|*.pdf;*.txt;*.md|Tous les fichiers (*.*)|*.*'
if ($dialog.ShowDialog() -eq 'OK') { Write-Output $dialog.FileName }
$dialog.Dispose()
"#;
        Command::new("powershell.exe").creation_flags(0x0800_0000)
            .args(["-NoProfile", "-STA", "-Command", PICKER]).output()
    };
    #[cfg(target_os = "macos")]
    let output = Command::new("/usr/bin/osascript").args(["-e",
        "try\nPOSIX path of (choose file with prompt \"Ouvrir une sauvegarde Projet Plus\")\non error number -128\nreturn \"\"\nend try"]).output();
    #[cfg(all(not(target_arch = "wasm32"), not(any(target_os = "windows",target_os = "macos"))))]
    let output = Command::new("zenity").args(["--file-selection", "--title=Ouvrir une sauvegarde Projet Plus",
        "--file-filter=Sauvegardes Projet Plus | *.json *.ppplus", "--file-filter=Documents | *.pdf *.txt *.md",
        "--file-filter=Tous les fichiers | *"]).output();

    let output = output.map_err(|error| error.to_string())?;
    if !output.status.success() && !(cfg!(target_os = "linux") && output.status.code() == Some(1)) {
        return Err("Le sélecteur de fichiers est indisponible.".into());
    }
    let path = String::from_utf8_lossy(&output.stdout).trim_end_matches(['\r','\n']).to_string();
    Ok((!path.is_empty()).then_some(path))
}
