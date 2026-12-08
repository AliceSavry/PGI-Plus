//! Local "choose a document from my computer" picker.
//!
//! The picker is drawn inside Compta Plus (no native dialog, no network), so it
//! stays usable in the screenshot harness and never blocks the event loop. It
//! only lends a path: the chosen file is still copied into the dossier by
//! `App::pick_document` and addressed by its SHA-256, never by its origin path.

use crate::platform_fs::VirtualPath;

use crate::gedon::{GedonCatalogue, GedonDoc};
use std::path::{Path, PathBuf};

/// D'où vient le document choisi. Les deux sources aboutissent à la même
/// copie contrôlée par empreinte ; seule la provenance enregistrée diffère.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum PickSource {
    #[default]
    Computer,
    /// Dépôt local GED&ON, la future GED de la suite.
    Gedon,
}

impl PickSource {
    pub fn is_gedon(self) -> bool {
        matches!(self, Self::Gedon)
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum FilePickTarget {
    /// Boîte « À classer » on the Pièces screen.
    #[default]
    PieceImport,
    /// Justificatif block of the open entry editor.
    EntryAttach,
    /// Path field of the local OCR dialog.
    Ocr,
    /// Fichier CSV du plan analytique (Réglages → Analytique).
    PlanAnalytique,
}

impl FilePickTarget {
    pub fn hint(self) -> &'static str {
        match self {
            Self::PieceImport => "Ce document rejoindra la boîte « À classer » du dossier.",
            Self::EntryAttach => "Ce document sera joint à l'écriture ouverte.",
            Self::Ocr => "Ce document sera lu localement par l'OCR, sans envoi externe.",
            Self::PlanAnalytique => {
                "Ce fichier CSV sera analysé, puis importé seulement après votre confirmation."
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct PickerEntry {
    pub path: PathBuf,
    pub name: String,
    pub is_dir: bool,
    pub size: u64,
}

#[derive(Clone, Debug)]
pub struct FilePicker {
    pub open: bool,
    pub target: FilePickTarget,
    pub source: PickSource,
    pub dir: PathBuf,
    pub entries: Vec<PickerEntry>,
    pub selected: Option<PathBuf>,
    pub go_path: String,
    pub search: String,
    pub show_all: bool,
    pub error: String,
    /// Écriture ciblée quand le sélecteur est ouvert depuis le détail d'une
    /// écriture (où l'éditeur n'est pas ouvert).
    pub entry_id: String,
    /// Dépôt GED&ON chargé à l'ouverture du sélecteur.
    pub gedon: GedonCatalogue,
    pub gedon_search: String,
    /// Identifiant GED&ON du document sélectionné (stable même si le nom
    /// affiché change à la prochaine synchronisation).
    pub gedon_selected: Option<String>,
}

impl Default for FilePicker {
    fn default() -> Self {
        let dir = documents_dir();
        Self {
            open: false,
            target: FilePickTarget::default(),
            source: PickSource::default(),
            go_path: dir.to_string_lossy().to_string(),
            dir,
            entries: Vec::new(),
            selected: None,
            search: String::new(),
            show_all: false,
            error: String::new(),
            entry_id: String::new(),
            gedon: GedonCatalogue::default(),
            gedon_search: String::new(),
            gedon_selected: None,
        }
    }
}

impl FilePicker {
    /// Open the chooser for a target, keeping the last visited folder when it
    /// still exists. `start` is used when the caller knows a better place (for
    /// example the folder of a path already typed by the person).
    pub fn open_for(&mut self, target: FilePickTarget, start: Option<PathBuf>) {
        if let Some(dir) = start {
            if dir.file_is_dir() {
                self.dir = dir;
            } else if let Some(parent) = dir.parent() {
                if parent.file_is_dir() {
                    self.dir = parent.to_path_buf();
                }
            }
        }
        if !self.dir.file_is_dir() {
            self.dir = documents_dir();
        }
        self.open = true;
        self.target = target;
        self.source = PickSource::Computer;
        self.entry_id.clear();
        self.selected = None;
        self.search.clear();
        self.show_all = false;
        self.error.clear();
        self.refresh();
    }

    /// Ouvre directement sur GED&ON avec l'instantané du dépôt déjà lu par
    /// l'application (aucune lecture disque supplémentaire).
    pub fn open_gedon_for(&mut self, target: FilePickTarget, gedon: GedonCatalogue) {
        self.open = true;
        self.target = target;
        self.source = PickSource::Gedon;
        self.entry_id.clear();
        self.selected = None;
        self.search.clear();
        self.show_all = false;
        self.error.clear();
        self.gedon_search.clear();
        self.gedon_selected = None;
        self.gedon = gedon;
        if self.gedon_selected.is_none() {
            self.gedon_selected = self
                .gedon
                .search("")
                .first()
                .map(|d| d.id.clone());
        }
    }

    pub fn set_gedon(&mut self, gedon: GedonCatalogue) {
        self.gedon = gedon;
        if let Some(id) = &self.gedon_selected {
            if self.gedon.doc_by_id(id).is_none() {
                self.gedon_selected = None;
            }
        }
    }

    pub fn selected_gedon(&self) -> Option<&GedonDoc> {
        self.gedon_selected
            .as_deref()
            .and_then(|id| self.gedon.doc_by_id(id))
    }

    /// Documents GED&ON filtrés par la recherche libre de l'écran.
    pub fn gedon_docs(&self) -> Vec<GedonDoc> {
        self.gedon.search(&self.gedon_search)
    }

    /// Chemin retenu, quelle que soit la source. `None` si rien n'est choisi.
    pub fn picked_path(&self) -> Option<PathBuf> {
        match self.source {
            PickSource::Computer => self.selected.clone().filter(|p| p.file_is_file()),
            PickSource::Gedon => self
                .selected_gedon()
                .map(|d| d.path.clone())
                .filter(|p| p.file_is_file()),
        }
    }

    pub fn close(&mut self) {
        self.open = false;
        self.selected = None;
    }

    pub fn refresh(&mut self) {
        self.entries.clear();
        self.error.clear();
        self.go_path = self.dir.to_string_lossy().to_string();
        let read = match crate::platform_fs::read_dir(&self.dir) {
            Ok(read) => read,
            Err(e) => {
                self.error = format!("Ce dossier ne peut pas être ouvert : {e}");
                return;
            }
        };
        for item in read.flatten() {
            let path = item.path();
            let name = item.file_name().to_string_lossy().to_string();
            if name.starts_with('.') {
                continue;
            }
            let Ok(meta) = item.metadata() else { continue };
            let is_dir = meta.is_dir();
            if !is_dir && !is_supported_document(&name) && !self.show_all {
                continue;
            }
            self.entries.push(PickerEntry {
                path,
                name,
                is_dir,
                size: if is_dir { 0 } else { meta.len() },
            });
        }
        self.entries.sort_by(|a, b| {
            b.is_dir
                .cmp(&a.is_dir)
                .then_with(|| a.name.to_lowercase().cmp(&b.name.to_lowercase()))
        });
    }

    pub fn navigate(&mut self, path: PathBuf) {
        if path.file_is_dir() {
            self.dir = path;
            self.selected = None;
            self.search.clear();
            self.refresh();
        } else if path.file_is_file() {
            self.selected = Some(path);
        } else {
            self.error = format!("Ce dossier ou fichier n'existe pas : {}", path.display());
        }
    }

    /// Resolve what was typed in the "Aller à" field. A folder opens; a file is
    /// selected (and can then be attached with the primary button).
    pub fn go_typed(&mut self) {
        let raw = self.go_path.trim().trim_matches('"').trim();
        if raw.is_empty() {
            return;
        }
        let expanded = expand_user_path(raw);
        if expanded.file_is_dir() {
            self.navigate(expanded);
        } else if expanded.file_is_file() {
            self.dir = expanded
                .parent()
                .map(Path::to_path_buf)
                .unwrap_or_else(documents_dir);
            self.refresh();
            self.selected = Some(expanded);
        } else {
            self.error = format!("Chemin introuvable : {raw}");
        }
    }

    /// Files offered by default: what Compta Plus can preview or reasonably
    /// keep as a justificatif. The "Afficher tous les fichiers" box widens it.
    pub fn filtered_entries(&self) -> Vec<PickerEntry> {
        let q = self.search.trim().to_lowercase();
        self.entries
            .iter()
            .filter(|e| q.is_empty() || e.name.to_lowercase().contains(&q))
            .cloned()
            .collect()
    }

}

pub fn is_supported_document(name: &str) -> bool {
    let ext = Path::new(name)
        .extension()
        .map(|e| e.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    matches!(
        ext.as_str(),
        "pdf" | "png" | "jpg" | "jpeg" | "txt" | "csv"
    )
}

#[cfg(target_arch = "wasm32")]
pub fn documents_dir() -> PathBuf { PathBuf::from("/compta/imports") }

#[cfg(not(target_arch = "wasm32"))]
pub fn documents_dir() -> PathBuf {
    let home = home_dir();
    for candidate in [
        home.join("Documents"),
        home.join("OneDrive").join("Documents"),
        home.join("Bureau"),
        home.join("Desktop"),
    ] {
        if candidate.file_is_dir() {
            return candidate;
        }
    }
    home
}

#[cfg(target_arch = "wasm32")]
pub fn home_dir() -> PathBuf { PathBuf::from("/compta") }

#[cfg(not(target_arch = "wasm32"))]
pub fn home_dir() -> PathBuf {
    std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(PathBuf::from)
        .filter(|p| p.file_is_dir())
        .unwrap_or_else(|| std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")))
}

pub fn quick_locations() -> Vec<(String, PathBuf)> {
    let home = home_dir();
    let mut rows: Vec<(String, PathBuf)> = Vec::new();
    let mut push = |label: &str, path: PathBuf| {
        if path.file_is_dir() && !rows.iter().any(|(_, p)| p == &path) {
            rows.push((label.to_string(), path));
        }
    };
    push("Mes documents", documents_dir());
    push("Bureau", home.join("Desktop"));
    push("Bureau", home.join("Bureau"));
    push("Téléchargements", home.join("Downloads"));
    push("Téléchargements", home.join("Téléchargements"));
    push("Mon dossier", home);
    #[cfg(target_os = "windows")]
    {
        for letter in ['C', 'D', 'E'] {
            let root = PathBuf::from(format!("{letter}:\\"));
            push(&format!("Disque {letter} :"), root);
        }
    }
    #[cfg(not(target_os = "windows"))]
    {
        push("Racine", PathBuf::from("/"));
    }
    rows
}

pub fn expand_user_path(raw: &str) -> PathBuf {
    let path = if let Some(rest) = raw.strip_prefix("~/").or_else(|| raw.strip_prefix("~\\")) {
        home_dir().join(rest)
    } else {
        PathBuf::from(raw)
    };
    if path.is_absolute() {
        path
    } else {
        std::env::current_dir()
            .unwrap_or_else(|_| PathBuf::from("."))
            .join(path)
    }
}

pub fn format_size(bytes: u64) -> String {
    if bytes >= 1024 * 1024 * 1024 {
        format!("{:.1} Go", bytes as f64 / (1024.0 * 1024.0 * 1024.0))
    } else if bytes >= 1024 * 1024 {
        format!("{:.1} Mo", bytes as f64 / (1024.0 * 1024.0))
    } else if bytes >= 1024 {
        format!("{:.0} Ko", bytes as f64 / 1024.0)
    } else {
        format!("{bytes} o")
    }
}

pub fn kind_label(name: &str, is_dir: bool) -> &'static str {
    if is_dir {
        return "Dossier";
    }
    let ext = Path::new(name)
        .extension()
        .map(|e| e.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    match ext.as_str() {
        "pdf" => "PDF",
        "png" => "Image",
        "jpg" | "jpeg" => "Photo",
        "txt" => "Texte",
        "csv" => "CSV",
        _ => "Fichier",
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Tests write inside the project (target/test-data), which is guaranteed
    /// writable for the build; the OS temp folder is not under every sandbox.
    fn test_root(name: &str) -> PathBuf {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
            .join("target")
            .join("test-data")
            .join(format!("comptaplus-picker-{name}-{}", std::process::id()));
        let _ = crate::platform_fs::remove_dir_all(&root);
        let _ = crate::platform_fs::create_dir_all(&root);
        root
    }

    #[test]
    fn supported_documents_are_pdf_images_and_text() {
        for name in ["facture.pdf", "photo.JPG", "scan.jpeg", "note.txt", "releve.csv", "plan.PNG"] {
            assert!(is_supported_document(name), "{name}");
        }
        for name in ["archive.zip", "tableur.xlsx", "sans_extension"] {
            assert!(!is_supported_document(name), "{name}");
        }
    }

    #[test]
    fn picker_lists_folders_and_supported_files_only_by_default() {
        let root = test_root("liste");
        let nested = root.join("Sous-dossier");
        crate::platform_fs::create_dir_all(&nested).unwrap();
        crate::platform_fs::write(root.join("facture.pdf"), b"%PDF-1.4").unwrap();
        crate::platform_fs::write(root.join("archive.zip"), b"zip").unwrap();
        let mut picker = FilePicker {
            dir: root.clone(),
            ..Default::default()
        };
        picker.refresh();
        let names: Vec<String> = picker.entries.iter().map(|e| e.name.clone()).collect();
        assert_eq!(names, vec!["Sous-dossier", "facture.pdf"]);
        assert!(picker.entries[0].is_dir);
        picker.show_all = true;
        picker.refresh();
        assert!(picker.entries.iter().any(|e| e.name == "archive.zip"));
        let _ = crate::platform_fs::remove_dir_all(root);
    }

    #[test]
    fn typed_path_opens_a_folder_and_selects_a_file() {
        let root = test_root("go");
        let file = root.join("justificatif.pdf");
        crate::platform_fs::write(&file, b"%PDF-1.4").unwrap();
        let mut picker = FilePicker::default();
        picker.go_path = root.to_string_lossy().to_string();
        picker.go_typed();
        assert_eq!(picker.dir, root);
        picker.go_path = file.to_string_lossy().to_string();
        picker.go_typed();
        assert_eq!(picker.selected.as_deref(), Some(file.as_path()));
        let _ = crate::platform_fs::remove_dir_all(root);
    }

    #[test]
    fn sizes_are_human_readable() {
        assert_eq!(format_size(900), "900 o");
        assert_eq!(format_size(2048), "2 Ko");
        assert_eq!(format_size(1024 * 1024), "1.0 Mo");
    }
}
