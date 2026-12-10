use crate::platform_fs::VirtualPath;
use crate::model::{now_iso, seed_data, AppData, Document, OcrState, Version};
use serde::Serialize;
use crate::platform_fs::{self as fs, File};
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use uuid::Uuid;

pub const SCHEMA_VERSION: u32 = 1;
#[cfg(target_arch = "wasm32")]
pub const MAX_DOCUMENT_MIB: u64 = 32;
#[cfg(not(target_arch = "wasm32"))]
pub const MAX_DOCUMENT_MIB: u64 = 512;

pub struct Store {
    pub base: PathBuf,
    pub state_path: PathBuf,
    pub library_root: PathBuf,
    pub backup_root: PathBuf,
}

impl Store {
    pub fn open(base: PathBuf, preview: bool) -> Self {
        let state_path = base.join("etat-gedon.json");
        let library_root = base.join("bibliotheque");
        let backup_root = base.join("sauvegardes");
        let _ = fs::create_dir_all(&library_root);
        let _ = fs::create_dir_all(&backup_root);
        let store = Self {
            base,
            state_path,
            library_root,
            backup_root,
        };
        if preview {
            let _ = fs::remove_file(&store.state_path);
        }
        store
    }

    pub fn load_or_seed(&self, preview: bool) -> AppData {
        if let Ok(text) = fs::read_to_string(&self.state_path) {
            match serde_json::from_str::<AppData>(&text) {
                Ok(mut data) => {
                    if preview {
                        data.settings.onboarding_done = true;
                    }
                    if data.settings.storage_root.trim().is_empty() {
                        data.settings.storage_root = self.library_root.display().to_string();
                    }
                    if data.settings.backup_dir.trim().is_empty() {
                        data.settings.backup_dir = self.backup_root.display().to_string();
                    }
                    self.migrate(&mut data);
                    return data;
                }
                Err(err) => {
                    let corrupt = self.base.join(format!(
                        "etat-corrompu-{}.json",
                        chrono::Local::now().format("%Y%m%d-%H%M%S")
                    ));
                    let _ = fs::copy(&self.state_path, corrupt);
                    eprintln!("État GED&ON illisible, sauvegarde conservée : {err}");
                }
            }
        }
        let mut data = seed_data(
            self.library_root.display().to_string(),
            self.backup_root.display().to_string(),
        );
        data.settings.next_backup = Some(
            (chrono::Utc::now() + chrono::Duration::hours(7))
                .to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        );
        data.settings.onboarding_done = preview;
        let _ = self.save(&data);
        data
    }

    fn migrate(&self, data: &mut AppData) {
        if data.schema_version < SCHEMA_VERSION {
            // Reproducible, additive migration. No user-visible object changes.
            data.schema_version = SCHEMA_VERSION;
            let _ = self.save(data);
        }
    }

    pub fn save(&self, data: &AppData) -> std::io::Result<()> {
        let _ = fs::create_dir_all(&self.base);
        let tmp = self.state_path.with_extension("json.tmp");
        let json = serde_json::to_vec_pretty(data)
            .map_err(|e| std::io::Error::new(std::io::ErrorKind::Other, e))?;
        {
            let mut file = File::create(&tmp)?;
            file.write_all(&json)?;
            file.sync_all()?;
        }
        if self.state_path.file_exists() {
            let previous = self.state_path.with_extension("json.precedent");
            let _ = fs::copy(&self.state_path, previous);
        }
        fs::rename(tmp, &self.state_path)?;
        Ok(())
    }

    pub fn import_file(
        &self,
        source: &Path,
        doc: &Document,
        tree_levels: &[String],
    ) -> Result<IngestedFile, String> {
        let metadata = fs::metadata(source).map_err(|e| format!("Fichier inaccessible : {e}"))?;
        if !metadata.is_file() {
            return Err("La sélection n’est pas un fichier.".into());
        }
        if metadata.len() > MAX_DOCUMENT_MIB * 1024 * 1024 {
            return Err(format!("Fichier refusé : la limite de {MAX_DOCUMENT_MIB} Mo est dépassée."));
        }
        let original_name = source
            .file_name()
            .and_then(|n| n.to_str())
            .unwrap_or("document")
            .to_string();
        let mime = mime_for_name(&original_name);
        if !allowed_mime(&mime) {
            return Err(format!(
                "Type non pris en charge : {mime}. Formats acceptés : PDF, PNG, JPG, TXT, CSV, DOCX, XLSX, PPTX."
            ));
        }
        let hash_before = sha256_file(source)?;
        let size = metadata.len();
        let rel_parts = physical_segments(doc, tree_levels);
        let mut dir = self.library_root.clone();
        for part in &rel_parts {
            dir = dir.join(safe_segment(part));
        }
        fs::create_dir_all(&dir).map_err(|e| format!("Impossible de créer le rangement : {e}"))?;
        let short = doc.id.trim_start_matches("doc-");
        let short = &short[..short.len().min(18)];
        let (stem, ext) = split_name(&original_name);
        let stored_name = format!(
            "{}__{}.{}",
            safe_segment(&stem),
            safe_segment(short),
            safe_segment(&ext)
        );
        let dest = dir.join(&stored_name);
        let staging_dir = self.library_root.join(".staging");
        fs::create_dir_all(&staging_dir).map_err(|e| format!("Dossier temporaire : {e}"))?;
        let staging = staging_dir.join(format!("{}.part", Uuid::new_v4()));
        let mut src = File::open(source).map_err(|e| format!("Lecture impossible : {e}"))?;
        let mut dst = File::create(&staging).map_err(|e| format!("Écriture impossible : {e}"))?;
        std::io::copy(&mut src, &mut dst).map_err(|e| format!("Copie interrompue : {e}"))?;
        dst.sync_all()
            .map_err(|e| format!("Volume plein ou écriture incomplète : {e}"))?;
        drop(dst);
        let hash_after = sha256_file(&staging)?;
        if hash_after != hash_before {
            let _ = fs::remove_file(&staging);
            return Err("Contrôle d’empreinte échoué : le fichier n’a pas été publié.".into());
        }
        if dest.file_exists() {
            let _ = fs::remove_file(&staging);
            return Err("Collision de nom inattendue : aucun écrasement n’a été effectué.".into());
        }
        fs::rename(&staging, &dest).map_err(|e| {
            let _ = fs::remove_file(&staging);
            format!("Publication impossible : {e}")
        })?;
        let relative = dest
            .strip_prefix(&self.library_root)
            .unwrap_or(&dest)
            .display()
            .to_string();
        Ok(IngestedFile {
            original_name,
            stored_name,
            mime: mime.clone(),
            size,
            sha256: hash_before,
            relative_path: relative,
            absolute_path: dest,
            pages: estimate_pages(source, &mime),
            ocr_state: if mime == "application/pdf" {
                OcrState::EnAttente
            } else {
                OcrState::NonApplicable
            },
        })
    }

    pub fn backup(
        &self,
        data: &mut AppData,
        chosen_dir: Option<PathBuf>,
    ) -> Result<BackupReport, String> {
        let root = chosen_dir
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from(&data.settings.backup_dir));
        if root.as_os_str().is_empty() {
            return Err("Aucune destination de sauvegarde n’est configurée.".into());
        }
        let stamp = chrono::Local::now().format("%Y%m%d-%H%M%S").to_string();
        let folder = root.join(format!("GEDON_Plus_{stamp}"));
        fs::create_dir_all(&folder).map_err(|e| format!("Destination inaccessible : {e}"))?;
        let state_copy = folder.join("etat-gedon.json");
        let json = serde_json::to_vec_pretty(data).map_err(|e| e.to_string())?;
        fs::write(&state_copy, &json).map_err(|e| format!("Sauvegarde impossible : {e}"))?;
        let state_hash = sha256_bytes(&json);
        let file_copy_root = folder.join("fichiers");
        let mut copied_files = 0usize;
        let mut copied_bytes = 0u64;
        if self.library_root.file_exists() {
            copy_managed_tree(
                &self.library_root,
                &file_copy_root,
                &mut copied_files,
                &mut copied_bytes,
            )?;
        }
        let mut referenced = 0usize;
        for doc in &data.documents {
            if doc.provenance.contains("Référencé") {
                referenced += 1;
            }
        }
        let manifest = BackupManifest {
            schema_version: data.schema_version,
            emitter: "GED&ON Plus".into(),
            created_at: now_iso(),
            records: data.documents.len(),
            versions: data.documents.iter().map(|d| d.versions.len()).sum(),
            managed_files: copied_files,
            managed_bytes: copied_bytes,
            referenced_originals_excluded: referenced,
            state_sha256: state_hash.clone(),
            note: "Les originaux seulement référencés ne sont pas inclus dans cette sauvegarde."
                .into(),
        };
        let manifest_bytes = serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?;
        fs::write(folder.join("manifeste.json"), &manifest_bytes)
            .map_err(|e| format!("Manifeste impossible : {e}"))?;
        fs::write(
            folder.join("RESTAURATION.txt"),
            "Restauration GED&ON Plus\n=======================\n1. Vérifier manifeste.json et l’empreinte de etat-gedon.json.\n2. Restaurer dans un dossier de test distinct de la GED active.\n3. Comparer les empreintes des fichiers listés.\n4. Seules les personnes habilitées peuvent basculer la GED active.\n\nLes originaux seulement référencés ne figurent pas dans cette sauvegarde.\n",
        )
        .map_err(|e| format!("Notice impossible : {e}"))?;
        let now = now_iso();
        data.settings.last_backup = Some(now.clone());
        data.settings.next_backup = Some(
            (chrono::Utc::now() + chrono::Duration::hours(24))
                .to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        );
        let _ = self.save(data);
        Ok(BackupReport {
            folder: folder.display().to_string(),
            files: copied_files,
            records: data.documents.len(),
            state_sha256: state_hash,
            created_at: now,
        })
    }

    pub fn check_backup(&self, folder: &Path) -> Result<String, String> {
        let manifest_path = folder.join("manifeste.json");
        let manifest_text =
            fs::read_to_string(&manifest_path).map_err(|_| "Manifeste introuvable.".to_string())?;
        let manifest: serde_json::Value =
            serde_json::from_str(&manifest_text).map_err(|_| "Manifeste illisible.".to_string())?;
        let state_path = folder.join("etat-gedon.json");
        let bytes =
            fs::read(&state_path).map_err(|_| "État sauvegardé introuvable.".to_string())?;
        let actual = sha256_bytes(&bytes);
        let expected = manifest
            .get("state_sha256")
            .and_then(|v| v.as_str())
            .unwrap_or("");
        if actual == expected {
            Ok(format!(
                "Sauvegarde vérifiée · {} enregistrements · empreinte {}…",
                manifest
                    .get("records")
                    .and_then(|v| v.as_u64())
                    .unwrap_or(0),
                &actual[..12]
            ))
        } else {
            Err(
                "Contrôle d’intégrité échoué : la sauvegarde ne correspond pas à son manifeste."
                    .into(),
            )
        }
    }
}

#[derive(Clone, Debug)]
pub struct IngestedFile {
    pub original_name: String,
    pub stored_name: String,
    pub mime: String,
    pub size: u64,
    pub sha256: String,
    pub relative_path: String,
    pub absolute_path: PathBuf,
    pub pages: u32,
    pub ocr_state: OcrState,
}

impl IngestedFile {
    pub fn into_version(&self, id: String, number: u32, author: &str) -> Version {
        Version {
            id,
            number,
            original_name: self.original_name.clone(),
            stored_name: self.stored_name.clone(),
            mime: self.mime.clone(),
            size: self.size,
            sha256: self.sha256.clone(),
            author: author.to_string(),
            created_at: now_iso(),
            is_validated: false,
            pages: self.pages,
            relative_path: self.relative_path.clone(),
        }
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct BackupManifest {
    pub schema_version: u32,
    pub emitter: String,
    pub created_at: String,
    pub records: usize,
    pub versions: usize,
    pub managed_files: usize,
    pub managed_bytes: u64,
    pub referenced_originals_excluded: usize,
    pub state_sha256: String,
    pub note: String,
}

#[derive(Clone, Debug)]
pub struct BackupReport {
    pub folder: String,
    pub files: usize,
    pub records: usize,
    pub state_sha256: String,
    pub created_at: String,
}

pub fn physical_segments(doc: &Document, levels: &[String]) -> Vec<String> {
    let mut parts = Vec::new();
    for level in levels {
        let value = match level.as_str() {
            "Nom du client" => doc.client_name.clone(),
            "Code client" => doc.client_code.clone(),
            "Numéro de dossier" => doc.folder_id.clone(),
            "Année" => doc.year.to_string(),
            "Mois" => format!("{:02}", doc.month),
            "Type de document" => doc.doc_type.clone(),
            "Numéro de contrat" => doc.contract_ref.clone(),
            "Référence produit" => doc.product_ref.clone(),
            "Projet" => doc.activity.clone(),
            "Activité" => doc.activity.clone(),
            "Champ personnalisé" => String::new(),
            _ => String::new(),
        };
        if value.trim().is_empty() || value == "À classer" {
            parts.push("À préciser".to_string());
        } else {
            parts.push(value);
        }
    }
    if parts.is_empty() {
        parts.push("Documents".to_string());
    }
    parts
}

pub fn safe_segment(input: &str) -> String {
    let mut clean: String = input
        .chars()
        .map(|c| match c {
            '/' | '\\' | ':' | '*' | '?' | '"' | '<' | '>' | '|' | '\0' => '-',
            c if c.is_control() => '-',
            c => c,
        })
        .collect();
    clean = clean.trim_matches([' ', '.']).to_string();
    while clean.contains("  ") {
        clean = clean.replace("  ", " ");
    }
    if clean.is_empty() {
        clean = "Sans nom".to_string();
    }
    if clean.chars().count() > 72 {
        clean = clean.chars().take(72).collect();
    }
    let reserved = [
        "CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4", "LPT1", "LPT2", "LPT3",
    ];
    if reserved.iter().any(|r| clean.eq_ignore_ascii_case(r)) {
        clean.push('_');
    }
    clean
}

fn split_name(name: &str) -> (String, String) {
    let path = Path::new(name);
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("document")
        .to_string();
    let ext = path
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("bin")
        .to_lowercase();
    (stem, ext)
}

pub fn mime_for_name(name: &str) -> String {
    let ext = Path::new(name)
        .extension()
        .and_then(|s| s.to_str())
        .unwrap_or("")
        .to_lowercase();
    match ext.as_str() {
        "pdf" => "application/pdf",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "txt" => "text/plain",
        "csv" => "text/csv",
        "docx" => "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "xlsx" => "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "pptx" => "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "json" => "application/json",
        _ => "application/octet-stream",
    }
    .to_string()
}

pub fn allowed_mime(mime: &str) -> bool {
    mime.starts_with("application/pdf")
        || mime.starts_with("image/")
        || mime == "text/plain"
        || mime == "text/csv"
        || mime.contains("officedocument")
        || mime == "application/json"
}

pub fn estimate_pages(path: &Path, mime: &str) -> u32 {
    if mime != "application/pdf" {
        return 1;
    }
    let Ok(bytes) = read_prefix(path, 16 * 1024 * 1024) else {
        return 1;
    };
    let needle = b"/Type /Page";
    let count = bytes.windows(needle.len()).filter(|w| *w == needle).count();
    let alternate = bytes
        .windows(b"/Type/Page".len())
        .filter(|w| *w == b"/Type/Page")
        .count();
    (count.max(alternate)).max(1) as u32
}

pub fn extract_plain_text(path: &Path, mime: &str) -> (String, OcrState) {
    if mime == "text/plain" || mime == "text/csv" || mime == "application/json" {
        if let Ok(text) = fs::read_to_string(path) {
            let clipped: String = text.chars().take(30_000).collect();
            return (clipped, OcrState::Termine);
        }
        return (String::new(), OcrState::Echec);
    }
    if mime == "application/pdf" {
        let Ok(bytes) = read_prefix(path, 40 * 1024 * 1024) else {
            return (String::new(), OcrState::Echec);
        };
        let text = extract_pdf_literals(&bytes);
        if text.len() > 24 {
            return (text, OcrState::Termine);
        }
        return (String::new(), OcrState::Illisible);
    }
    (String::new(), OcrState::NonApplicable)
}

fn extract_pdf_literals(bytes: &[u8]) -> String {
    let mut out = String::new();
    let mut i = 0usize;
    while i + 3 < bytes.len() && out.len() < 15_000 {
        if bytes[i] == b'(' {
            let mut j = i + 1;
            let mut buf = Vec::new();
            let mut depth = 1;
            while j < bytes.len() && buf.len() < 500 {
                match bytes[j] {
                    b'\\' => {
                        j += 1;
                        if j < bytes.len() {
                            let escaped = match bytes[j] {
                                b'n' => b'\n',
                                b'r' => b'\r',
                                b't' => b'\t',
                                other => other,
                            };
                            buf.push(escaped);
                        }
                    }
                    b'(' => {
                        depth += 1;
                        buf.push(b'(');
                    }
                    b')' => {
                        depth -= 1;
                        if depth == 0 {
                            break;
                        }
                        buf.push(b')');
                    }
                    b => buf.push(b),
                }
                j += 1;
            }
            if depth == 0 && buf.iter().filter(|b| b.is_ascii_alphabetic()).count() > 4 {
                let candidate = String::from_utf8_lossy(&buf).trim().to_string();
                if !candidate.is_empty() && !candidate.starts_with('/') {
                    out.push_str(&candidate);
                    out.push(' ');
                }
            }
            i = j;
        }
        i += 1;
    }
    out.trim().to_string()
}

fn read_prefix(path: &Path, max: usize) -> std::io::Result<Vec<u8>> {
    let mut file = File::open(path)?;
    let mut buf = vec![0u8; max];
    let n = file.read(&mut buf)?;
    buf.truncate(n);
    Ok(buf)
}

pub fn sha256_file(path: &Path) -> Result<String, String> {
    let mut file = File::open(path).map_err(|e| format!("Lecture impossible : {e}"))?;
    let mut hasher = Sha256::new();
    let mut buf = [0u8; 64 * 1024];
    loop {
        let n = file
            .read(&mut buf)
            .map_err(|e| format!("Lecture impossible : {e}"))?;
        if n == 0 {
            break;
        }
        hasher.update(&buf[..n]);
    }
    Ok(hex(&hasher.finish()))
}

pub fn sha256_bytes(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    hex(&hasher.finish())
}

fn hex(bytes: &[u8]) -> String {
    const TABLE: &[u8] = b"0123456789abcdef";
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        out.push(TABLE[(b >> 4) as usize] as char);
        out.push(TABLE[(b & 0x0f) as usize] as char);
    }
    out
}

fn copy_managed_tree(
    source: &Path,
    dest: &Path,
    files: &mut usize,
    bytes: &mut u64,
) -> Result<(), String> {
    if !source.file_exists() {
        return Ok(());
    }
    fs::create_dir_all(dest).map_err(|e| e.to_string())?;
    for entry in fs::read_dir(source).map_err(|e| e.to_string())? {
        let entry = entry.map_err(|e| e.to_string())?;
        let path = entry.path();
        if path.file_name().and_then(|n| n.to_str()) == Some(".staging") {
            continue;
        }
        let target = dest.join(entry.file_name());
        if path.file_is_dir() {
            if entry.file_type().map(|t| t.is_symlink()).unwrap_or(false) {
                continue;
            }
            copy_managed_tree(&path, &target, files, bytes)?;
        } else if path.file_is_file() && !entry.file_type().map(|t| t.is_symlink()).unwrap_or(false) {
            fs::copy(&path, &target).map_err(|e| e.to_string())?;
            *files += 1;
            *bytes += fs::metadata(&path).map(|m| m.len()).unwrap_or(0);
        }
    }
    Ok(())
}

/// Turns an I/O failure into a message that says what happened and what to do.
pub fn explain_write_error(action: &str, path: &Path, err: &std::io::Error) -> String {
    let hint = match err.kind() {
        std::io::ErrorKind::PermissionDenied => {
            if cfg!(target_os = "windows") {
                "Le système protège cet emplacement (Bureau, Documents, OneDrive, « Accès contrôlé aux dossiers » ou stratégie d’entreprise). GED&ON ne contourne pas cette protection : utilisez le dossier recommandé, ou autorisez GED&ON dans Sécurité Windows → Protection contre les ransomwares."
            } else if cfg!(target_os = "macos") {
                "Le système protège cet emplacement (Bureau, Documents, Téléchargements ou dossier standard). GED&ON ne contourne pas cette protection : utilisez le dossier recommandé, ou autorisez GED&ON dans Réglages Système → Confidentialité et sécurité."
            } else {
                "Le système protège cet emplacement. GED&ON ne contourne pas cette protection : utilisez le dossier recommandé, ou accordez les droits d’écriture à votre compte."
            }
        }
        std::io::ErrorKind::NotFound => {
            "Le dossier parent est introuvable. Vérifiez le chemin ou choisissez un autre dossier."
        }
        std::io::ErrorKind::InvalidInput => {
            "Le chemin contient un caractère interdit. Choisissez un autre dossier."
        }
        std::io::ErrorKind::StorageFull => {
            "Le volume est plein. Libérez de l’espace ou choisissez un autre disque."
        }
        _ => "Vérifiez que le volume est disponible et qu’il reste de l’espace libre.",
    };
    format!(
        "Impossible de {action} « {} » : {err}. {hint}",
        path.display()
    )
}

/// Creates the folder if needed, writes a real temporary file, flushes it to
/// disk, then removes it. This is the only write check the interface relies
/// on: it proves the same rights the storage service will use.
pub fn probe_write(dir: &Path) -> Result<PathBuf, String> {
    #[cfg(target_arch = "wasm32")]
    if !dir.starts_with("/gedon") || dir.components().any(|part| matches!(part, std::path::Component::ParentDir)) {
        return Err("Cette édition enregistre les documents dans le stockage privé du navigateur.".into());
    }
    if dir.as_os_str().is_empty() {
        return Err("Indiquez un dossier de données, ou utilisez le dossier recommandé.".into());
    }
    let path = dir.to_path_buf();
    if path.file_exists() && !path.file_is_dir() {
        return Err(format!(
            "Un fichier porte déjà le nom « {} ». Choisissez un dossier, pas un fichier.",
            path.display()
        ));
    }
    if let Err(err) = fs::create_dir_all(&path) {
        return Err(explain_write_error("créer le dossier", &path, &err));
    }
    let probe = path.join(format!(
        ".gedon-ecriture-{}.tmp",
        Uuid::new_v4().simple()
    ));
    let result = (|| -> std::io::Result<()> {
        let mut file = File::create(&probe)?;
        file.write_all(b"GED&ON Plus - controle d'ecriture\n")?;
        file.sync_all()?;
        Ok(())
    })();
    let _ = fs::remove_file(&probe);
    result.map_err(|err| explain_write_error("écrire dans", &path, &err))?;
    Ok(path)
}

#[derive(Clone, Debug)]
pub struct DataRootInfo {
    pub path: PathBuf,
    pub fallback: bool,
    pub reason: Option<String>,
}

static DATA_ROOT: OnceLock<DataRootInfo> = OnceLock::new();

/// The standard per-user folder. It can be readable but protected (managed
/// computers, folder protection, confined sessions); that is why the app
/// probes it before deciding where to keep its data.
#[cfg(target_arch = "wasm32")]
pub fn preferred_data_root() -> PathBuf { PathBuf::from("/gedon") }

#[cfg(not(target_arch = "wasm32"))]
pub fn preferred_data_root() -> PathBuf {
    if let Ok(custom) = std::env::var("GEDON_DATA_DIR") {
        if !custom.trim().is_empty() {
            return PathBuf::from(custom.trim());
        }
    }
    #[cfg(target_os = "windows")]
    {
        // LocalAppData is the normal location for a per-user desktop
        // application. Unlike Desktop/Documents it is not protected by
        // Windows' controlled-folder access, and unlike Roaming it is not
        // synchronised to a domain profile.
        if let Ok(local) = std::env::var("LOCALAPPDATA") {
            if !local.trim().is_empty() {
                return PathBuf::from(local).join("GED&ON Plus");
            }
        }
        if let Ok(appdata) = std::env::var("APPDATA") {
            if !appdata.trim().is_empty() {
                return PathBuf::from(appdata).join("GED&ON Plus");
            }
        }
        if let Ok(profile) = std::env::var("USERPROFILE") {
            if !profile.trim().is_empty() {
                return PathBuf::from(profile).join("GED&ON Plus");
            }
        }
    }
    #[cfg(target_os = "macos")]
    {
        if let Ok(home) = std::env::var("HOME") {
            return PathBuf::from(home)
                .join("Library")
                .join("Application Support")
                .join("GED&ON Plus");
        }
    }
    if let Ok(home) = std::env::var("HOME") {
        return PathBuf::from(home)
            .join(".local")
            .join("share")
            .join("gedon-plus");
    }
    std::env::temp_dir().join("gedon-plus")
}

#[cfg(not(target_arch = "wasm32"))]
fn portable_candidates() -> Vec<PathBuf> {
    let mut out = Vec::new();
    if let Ok(exe) = std::env::current_exe() {
        if let Some(dir) = exe.parent() {
            let is_build = matches!(
                dir.file_name().and_then(|n| n.to_str()),
                Some("debug") | Some("release")
            );
            if is_build {
                if let Some(target) = dir.parent() {
                    if target.file_name().and_then(|n| n.to_str()) == Some("target") {
                        if let Some(project) = target.parent() {
                            out.push(project.join("donnees-gedon"));
                        }
                    }
                }
            }
            out.push(dir.join("donnees-gedon"));
        }
    }
    if let Ok(cwd) = std::env::current_dir() {
        out.push(cwd.join("donnees-gedon"));
    }
    out
}

#[cfg(target_arch = "wasm32")]
fn compute_data_root() -> DataRootInfo {
    DataRootInfo { path: preferred_data_root(), fallback: false, reason: None }
}

#[cfg(not(target_arch = "wasm32"))]
fn compute_data_root() -> DataRootInfo {
    let preferred = preferred_data_root();
    match probe_write(&preferred) {
        Ok(path) => {
            // Keep an existing portable install working: a person who already
            // used GED&ON from its program folder must not silently start with
            // an empty library after this version changes the default folder.
            if !path.join("etat-gedon.json").file_exists() {
                for candidate in portable_candidates() {
                    if candidate != path && candidate.join("etat-gedon.json").file_exists() {
                        if probe_write(&candidate).is_ok() {
                            return DataRootInfo {
                                path: candidate,
                                fallback: true,
                                reason: Some(
                                    "Des données GED&ON existantes ont été conservées dans leur dossier portable. Vous pouvez les déplacer depuis Paramètres → Stockage."
                                        .to_string(),
                                ),
                            };
                        }
                    }
                }
            }
            DataRootInfo {
                path,
                fallback: false,
                reason: None,
            }
        }
        Err(reason) => {
            for candidate in portable_candidates() {
                if candidate == preferred {
                    continue;
                }
                if let Ok(path) = probe_write(&candidate) {
                    return DataRootInfo {
                        path,
                        fallback: true,
                        reason: Some(reason),
                    };
                }
            }
            let temp = std::env::temp_dir().join("gedon-plus");
            let _ = probe_write(&temp);
            DataRootInfo {
                path: temp,
                fallback: true,
                reason: Some(reason),
            }
        }
    }
}

pub fn data_root_info() -> &'static DataRootInfo {
    DATA_ROOT.get_or_init(compute_data_root)
}

pub fn data_root() -> PathBuf {
    data_root_info().path.clone()
}

/// A folder this computer has just proved it can write to. Used for the
/// onboarding prefill and the one-click rescue when a chosen folder is
/// protected.
pub fn recommended_data_root() -> PathBuf {
    data_root_info().path.clone()
}

/// The library folder inside the recommended data folder. This is what the
/// onboarding field expects, so files, index and backups stay together.
pub fn recommended_library_root() -> PathBuf {
    data_root_info().path.join("bibliotheque")
}

#[cfg(target_arch = "wasm32")]
pub fn screenshot_root() -> PathBuf { crate::platform_fs::temp_dir() }

#[cfg(not(target_arch = "wasm32"))]
pub fn screenshot_root() -> PathBuf {
    std::env::temp_dir().join(format!("gedon-plus-shot-{}", std::process::id()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn sha256_matches_the_reference_vector() {
        assert_eq!(
            sha256_bytes(b"abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(
            sha256_bytes(b""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }

    #[test]
    fn path_segments_are_safe_and_readable() {
        assert_eq!(safe_segment("Horizon Médical"), "Horizon Médical");
        assert!(!safe_segment("../secret").contains(".."));
        assert!(!safe_segment("A/B\\C:D").contains('/'));
        assert_eq!(safe_segment("   "), "Sans nom");
        assert_eq!(safe_segment("CON"), "CON_");
    }

    #[test]
    fn import_is_atomic_and_does_not_overwrite() {
        let base = std::env::temp_dir().join(format!("gedon-import-test-{}", std::process::id()));
        let _ = crate::platform_fs::remove_dir_all(&base);
        let store = Store::open(base.clone(), false);
        let source = base.join("source.pdf");
        crate::platform_fs::write(&source, b"%PDF-1.4\n% test\n1 0 obj\n<<>>\nendobj\n%%EOF").unwrap();
        let mut doc =
            crate::model::seed_data(base.display().to_string(), base.display().to_string())
                .documents
                .remove(0);
        doc.id = "doc-import-test".into();
        let first = store.import_file(&source, &doc, &[]).unwrap();
        assert!(store.library_root.join(&first.relative_path).file_exists());
        let second = store.import_file(&source, &doc, &[]);
        assert!(second.is_err());
        let _ = crate::platform_fs::remove_dir_all(base);
    }

    #[test]
    fn write_probe_accepts_a_folder_and_removes_its_test_file() {
        let dir = std::env::temp_dir().join(format!(
            "gedon-ecriture-{}-{}",
            std::process::id(),
            Uuid::new_v4().simple()
        ));
        let checked = probe_write(&dir).expect("un dossier temporaire doit être inscriptible");
        assert_eq!(checked, dir);
        let leftovers: Vec<_> = crate::platform_fs::read_dir(&dir)
            .unwrap()
            .flatten()
            .filter(|e| {
                e.file_name()
                    .to_string_lossy()
                    .contains("gedon-ecriture")
            })
            .collect();
        assert!(leftovers.is_empty(), "le fichier de contrôle doit être supprimé");
        let _ = crate::platform_fs::remove_dir_all(dir);
    }

    #[test]
    fn write_probe_refuses_a_file_as_storage_folder() {
        let base = std::env::temp_dir().join(format!(
            "gedon-refus-{}-{}",
            std::process::id(),
            Uuid::new_v4().simple()
        ));
        crate::platform_fs::create_dir_all(&base).unwrap();
        let file = base.join("pas-un-dossier.txt");
        crate::platform_fs::write(&file, b"x").unwrap();
        let err = probe_write(&file).unwrap_err();
        assert!(err.contains("fichier"), "message clair attendu : {err}");
        let _ = crate::platform_fs::remove_dir_all(base);
    }
}

// ---------------------------------------------------------------------------
// Small, dependency-free SHA-256
// ---------------------------------------------------------------------------

struct Sha256 {
    state: [u32; 8],
    buffer: Vec<u8>,
    length: u64,
}

impl Sha256 {
    fn new() -> Self {
        Self {
            state: [
                0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
                0x5be0cd19,
            ],
            buffer: Vec::with_capacity(64),
            length: 0,
        }
    }

    fn update(&mut self, data: &[u8]) {
        self.length = self.length.wrapping_add(data.len() as u64);
        self.buffer.extend_from_slice(data);
        while self.buffer.len() >= 64 {
            let block: Vec<u8> = self.buffer.drain(..64).collect();
            self.compress(&block);
        }
    }

    fn compress(&mut self, block: &[u8]) {
        const K: [u32; 64] = [
            0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
            0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
            0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
            0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
            0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
            0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
            0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
            0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
            0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
            0xc67178f2,
        ];
        let mut w = [0u32; 64];
        for i in 0..16 {
            w[i] = u32::from_be_bytes([
                block[i * 4],
                block[i * 4 + 1],
                block[i * 4 + 2],
                block[i * 4 + 3],
            ]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let mut a = self.state[0];
        let mut b = self.state[1];
        let mut c = self.state[2];
        let mut d = self.state[3];
        let mut e = self.state[4];
        let mut f = self.state[5];
        let mut g = self.state[6];
        let mut h = self.state[7];
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let t1 = h
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let t2 = s0.wrapping_add(maj);
            h = g;
            g = f;
            f = e;
            e = d.wrapping_add(t1);
            d = c;
            c = b;
            b = a;
            a = t1.wrapping_add(t2);
        }
        self.state[0] = self.state[0].wrapping_add(a);
        self.state[1] = self.state[1].wrapping_add(b);
        self.state[2] = self.state[2].wrapping_add(c);
        self.state[3] = self.state[3].wrapping_add(d);
        self.state[4] = self.state[4].wrapping_add(e);
        self.state[5] = self.state[5].wrapping_add(f);
        self.state[6] = self.state[6].wrapping_add(g);
        self.state[7] = self.state[7].wrapping_add(h);
    }

    fn finish(mut self) -> [u8; 32] {
        let bit_len = self.length.wrapping_mul(8);
        self.buffer.push(0x80);
        while self.buffer.len() % 64 != 56 {
            self.buffer.push(0);
        }
        self.buffer.extend_from_slice(&bit_len.to_be_bytes());
        let blocks: Vec<Vec<u8>> = self.buffer.chunks(64).map(|chunk| chunk.to_vec()).collect();
        for block in &blocks {
            self.compress(block);
        }
        let mut out = [0u8; 32];
        for (i, word) in self.state.iter().enumerate() {
            out[i * 4..i * 4 + 4].copy_from_slice(&word.to_be_bytes());
        }
        out
    }
}
