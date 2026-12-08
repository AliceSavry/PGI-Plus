//! Local persistence: one atomic text snapshot per dossier, immutable
//! content-addressed documents, backups with verification and exports.

use crate::platform_fs::VirtualPath;

use crate::model::*;
use crate::util::*;
use std::collections::BTreeMap;
use crate::platform_fs as fs;
use std::path::{Path, PathBuf};

pub const DB_FILE: &str = "dossier.db";
pub const DB_HEADER: &str = "#COMTAPLUS 1";

#[derive(Clone, Debug, Default)]
pub struct DossierRef {
    pub id: String,
    pub nom: String,
    pub type_dossier: String,
    pub exercice: String,
    pub updated: String,
    pub statut: String,
}

/// Journal local des paquets « dossier » reçus de Gestion Plus. Il est stocké
/// à la racine des données, hors d'un dossier, pour qu'un réimport du même
/// paquet soit reconnu même si le dossier a été renommé ou déplacé.
#[derive(Clone, Debug, Default)]
pub struct GpDossierImport {
    pub package_id: String,
    pub revision: i64,
    pub hash: String,
    pub dossier_id: String,
    pub nom: String,
    pub source: String,
    pub imported_at: String,
    pub contract: String,
}

#[derive(Clone, Debug)]
pub struct Store {
    pub root: PathBuf,
    pub registry: Vec<DossierRef>,
    pub settings: BTreeMap<String, String>,
}

fn s(row: &[String], i: usize) -> String {
    unescape_field(row.get(i).map(|x| x.as_str()).unwrap_or(""))
}
fn raw(row: &[String], i: usize) -> &str {
    row.get(i).map(|x| x.as_str()).unwrap_or("")
}
fn num(row: &[String], i: usize) -> i64 {
    raw(row, i).parse().unwrap_or(0)
}
fn date(row: &[String], i: usize) -> Date {
    Date::parse(raw(row, i)).unwrap_or_default()
}
fn date_opt(row: &[String], i: usize) -> Option<Date> {
    Date::parse(raw(row, i))
}
fn b(row: &[String], i: usize) -> bool {
    matches!(raw(row, i), "1" | "true" | "oui")
}
fn flag(v: bool) -> String {
    if v {
        "1".into()
    } else {
        "0".into()
    }
}
fn f(v: &str) -> String {
    escape_field(v)
}

fn fmt_vent(v: &[Ventilation]) -> String {
    v.iter()
        .map(|x| format!("{}={}={}", f(&x.axe), f(&x.section), x.montant))
        .collect::<Vec<_>>()
        .join("|")
}

fn parse_vent(s: &str) -> Vec<Ventilation> {
    if s.is_empty() {
        return Vec::new();
    }
    s.split('|')
        .filter_map(|part| {
            let mut it = part.split('=');
            let axe = unescape_field(it.next()?);
            let section = unescape_field(it.next()?);
            let montant = it.next()?.parse().ok()?;
            Some(Ventilation { axe, section, montant })
        })
        .collect()
}

impl Store {
    pub fn open(root: PathBuf) -> Self {
        let _ = ensure_dir(&root);
        let _ = ensure_dir(&root.join("dossiers"));
        let _ = ensure_dir(&root.join("exports"));
        let _ = ensure_dir(&root.join("backups"));
        let _ = ensure_dir(&root.join("imports"));
        let mut store = Self {
            root,
            registry: Vec::new(),
            settings: BTreeMap::new(),
        };
        store.load_registry();
        store.load_settings();
        store.ensure_gp_examples();
        store.ensure_gedon_examples();
        store
    }

    fn registry_path(&self) -> PathBuf {
        self.root.join("registry.tsv")
    }
    fn settings_path(&self) -> PathBuf {
        self.root.join("settings.tsv")
    }

    pub fn load_registry(&mut self) {
        self.registry.clear();
        if let Ok(text) = fs::read_to_string(self.registry_path()) {
            for line in text.lines() {
                let row: Vec<String> = line.split('\t').map(|x| x.to_string()).collect();
                if row.len() >= 6 {
                    self.registry.push(DossierRef {
                        id: s(&row, 0),
                        nom: s(&row, 1),
                        type_dossier: s(&row, 2),
                        exercice: s(&row, 3),
                        updated: s(&row, 4),
                        statut: s(&row, 5),
                    });
                }
            }
        }
    }

    pub fn save_registry(&self) -> std::io::Result<()> {
        let mut out = String::new();
        for r in &self.registry {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\n",
                f(&r.id),
                f(&r.nom),
                f(&r.type_dossier),
                f(&r.exercice),
                f(&r.updated),
                f(&r.statut)
            ));
        }
        write_atomic(&self.registry_path(), out.as_bytes())
    }

    pub fn load_settings(&mut self) {
        self.settings.clear();
        if let Ok(text) = fs::read_to_string(self.settings_path()) {
            for line in text.lines() {
                let mut it = line.splitn(2, '\t');
                if let (Some(k), Some(v)) = (it.next(), it.next()) {
                    self.settings.insert(unescape_field(k), unescape_field(v));
                }
            }
        }
    }

    pub fn save_settings(&self) {
        let mut out = String::new();
        for (k, v) in &self.settings {
            out.push_str(&format!("{}\t{}\n", f(k), f(v)));
        }
        let _ = write_atomic(&self.settings_path(), out.as_bytes());
    }

    pub fn get_setting(&self, key: &str) -> Option<&str> {
        self.settings.get(key).map(|s| s.as_str())
    }

    pub fn set_setting(&mut self, key: &str, value: &str) {
        self.settings.insert(key.into(), value.into());
        self.save_settings();
    }

    fn gp_dossiers_path(&self) -> PathBuf {
        self.root.join("gp-dossiers.tsv")
    }

    pub fn gp_dossier_imports(&self) -> Vec<GpDossierImport> {
        let mut out = Vec::new();
        if let Ok(text) = fs::read_to_string(self.gp_dossiers_path()) {
            for line in text.lines() {
                let row: Vec<String> = line.split('\t').map(|x| x.to_string()).collect();
                if row.len() >= 7 {
                    out.push(GpDossierImport {
                        package_id: s(&row, 0),
                        revision: num(&row, 1),
                        hash: s(&row, 2),
                        dossier_id: s(&row, 3),
                        nom: s(&row, 4),
                        source: s(&row, 5),
                        imported_at: s(&row, 6),
                        contract: if row.len() > 7 { s(&row, 7) } else { String::new() },
                    });
                }
            }
        }
        out
    }

    pub fn gp_dossier_import(&self, package_id: &str) -> Option<GpDossierImport> {
        self.gp_dossier_imports()
            .into_iter()
            .find(|x| x.package_id == package_id)
    }

    pub fn record_gp_dossier_import(&self, r: &GpDossierImport) -> std::io::Result<()> {
        let mut rows = self.gp_dossier_imports();
        rows.retain(|x| x.package_id != r.package_id);
        rows.push(r.clone());
        let mut out = String::new();
        for x in &rows {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                f(&x.package_id),
                x.revision,
                f(&x.hash),
                f(&x.dossier_id),
                f(&x.nom),
                f(&x.source),
                f(&x.imported_at),
                f(&x.contract)
            ));
        }
        write_atomic(&self.gp_dossiers_path(), out.as_bytes())
    }

    /// Écrit les deux paquets d'exemple à côté des autres fichiers d'import,
    /// sans jamais les charger dans un dossier. L'utilisateur peut les ouvrir
    /// depuis l'assistant d'import ; ils restent des fichiers locaux lisibles.
    pub fn ensure_gp_examples(&self) {
        let dir = self.root.join("imports").join("exemples");
        if ensure_dir(&dir).is_err() {
            return;
        }
        for (name, text) in [
            ("gestionplus-aes-2025.gpdossier", crate::gp_dossier::example_text(crate::gp_dossier::ExampleKind::Aes)),
            ("gestionplus-association-2025.gpdossier", crate::gp_dossier::example_text(crate::gp_dossier::ExampleKind::Association)),
        ] {
            let path = dir.join(name);
            if !path.file_exists() {
                let _ = write_atomic(&path, text.as_bytes());
            }
        }
    }

    /// Dépôt local GED&ON : le dossier synchronisé choisi dans les réglages, ou
    /// le dossier d'exemple à la racine des données. Aucun service n'est joint.
    pub fn gedon_depot(&self) -> PathBuf {
        self.get_setting("gedon.depot")
            .map(str::trim)
            .filter(|p| !p.is_empty())
            .map(PathBuf::from)
            .unwrap_or_else(|| self.root.join("gedon"))
    }

    /// Prépare un dépôt GED&ON fictif au premier démarrage, sans jamais écraser
    /// un dépôt configuré par la personne.
    pub fn ensure_gedon_examples(&self) {
        if self
            .get_setting("gedon.depot")
            .map(str::trim)
            .filter(|p| !p.is_empty())
            .is_some()
        {
            return;
        }
        crate::gedon::ensure_examples(&self.root.join("gedon"));
    }

    pub fn dossier_dir(&self, id: &str) -> PathBuf {
        self.root.join("dossiers").join(id)
    }
    pub fn documents_dir(&self, id: &str) -> PathBuf {
        self.dossier_dir(id).join("documents")
    }
    pub fn document_path(&self, id: &str, sha: &str, nom: &str) -> PathBuf {
        let ext = Path::new(nom)
            .extension()
            .map(|e| format!(".{}", e.to_string_lossy()))
            .unwrap_or_default();
        self.documents_dir(id).join(format!("{}{}", sha, ext))
    }
    pub fn exports_dir(&self, id: &str) -> PathBuf {
        self.root.join("exports").join(id)
    }

    pub fn load_dossier(&self, id: &str) -> Result<Dossier, String> {
        let path = self.dossier_dir(id).join(DB_FILE);
        load_dossier_file(&path)
    }

    pub fn save_dossier(&self, d: &Dossier) -> Result<(), String> {
        let dir = self.dossier_dir(&d.id);
        ensure_dir(&dir).map_err(|e| e.to_string())?;
        ensure_dir(&self.documents_dir(&d.id)).map_err(|e| e.to_string())?;
        save_dossier_file(&dir.join(DB_FILE), d)
    }

    pub fn touch_registry(&mut self, d: &Dossier) {
        let r = DossierRef {
            id: d.id.clone(),
            nom: d.nom.clone(),
            type_dossier: d.type_dossier.code().into(),
            exercice: d.exercice_courant.clone(),
            updated: now_iso(),
            statut: d
                .clotures
                .last()
                .map(|c| format!("{} clôturé", c.exercice))
                .unwrap_or_else(|| "En cours".into()),
        };
        if let Some(x) = self.registry.iter_mut().find(|x| x.id == d.id) {
            *x = r;
        } else {
            self.registry.push(r);
        }
        let _ = self.save_registry();
    }

    pub fn create_empty(&mut self, nom: &str, type_dossier: TypeDossier, exercice: &str) -> Result<Dossier, String> {
        let mut base = slugify(nom);
        if base.is_empty() {
            base = "dossier".into();
        }
        let mut id = base.clone();
        let mut n = 2;
        while self.registry.iter().any(|r| r.id == id) || self.dossier_dir(&id).file_exists() {
            id = format!("{}-{}", base, n);
            n += 1;
        }
        let mut d = Dossier::default();
        d.id = id;
        d.nom = nom.into();
        d.type_dossier = type_dossier;
        d.exercice_courant = exercice.into();
        d.exercices.push(Exercice {
            label: exercice.into(),
            debut: Date::new(exercice.parse().unwrap_or(2025), 1, 1),
            fin: Date::new(exercice.parse().unwrap_or(2025), 12, 31),
            statut: "ouvert".into(),
        });
        d.created_at = now_iso();
        d.updated_at = now_iso();
        crate::demo::plan_comptable(&mut d);
        crate::demo::journaux_standard(&mut d);
        self.save_dossier(&d)?;
        self.touch_registry(&d);
        Ok(d)
    }

    pub fn copy_document(&self, dossier: &str, nom: &str, bytes: &[u8]) -> Result<Piece, String> {
        let sha = sha256_hex(bytes);
        let dest = self.document_path(dossier, &sha, nom);
        ensure_dir(dest.parent().unwrap()).map_err(|e| e.to_string())?;
        if !dest.file_exists() {
            fs::write(&dest, bytes).map_err(|e| e.to_string())?;
        }
        Ok(Piece {
            id: String::new(),
            nom: nom.into(),
            sha,
            taille: bytes.len() as u64,
            mime: mime_of(nom).into(),
            statut: "a_classer".into(),
            date_import: now_iso(),
            source: "import local".into(),
            note: String::new(),
            ecritures: Vec::new(),
            composite: Vec::new(),
        })
    }

    pub fn read_document(&self, id: &str, p: &Piece) -> Option<Vec<u8>> {
        fs::read(self.document_path(id, &p.sha, &p.nom)).ok()
    }

    pub fn export_text(&self, dossier: &str, filename: &str, content: &str) -> Result<PathBuf, String> {
        let dir = self.exports_dir(dossier);
        ensure_dir(&dir).map_err(|e| e.to_string())?;
        let path = dir.join(filename);
        write_atomic(&path, content.as_bytes()).map_err(|e| e.to_string())?;
        Ok(path)
    }

    pub fn export_bytes(&self, dossier: &str, filename: &str, content: &[u8]) -> Result<PathBuf, String> {
        let dir = self.exports_dir(dossier);
        ensure_dir(&dir).map_err(|e| e.to_string())?;
        let path = dir.join(filename);
        write_atomic(&path, content).map_err(|e| e.to_string())?;
        Ok(path)
    }

    // ------------------------------------------------------------- backups

    pub fn backup(&mut self, d: &mut Dossier) -> Result<BackupReport, String> {
        self.save_dossier(d)?;
        let stamp = stamp_for_file();
        let name = format!("{}_{}", stamp, d.id);
        let dir = self.root.join("backups").join(&name);
        ensure_dir(&dir).map_err(|e| e.to_string())?;
        fs::copy(self.dossier_dir(&d.id).join(DB_FILE), dir.join(DB_FILE))
            .map_err(|e| format!("Sauvegarde impossible : {e}"))?;
        let docs_src = self.documents_dir(&d.id);
        if docs_src.file_exists() {
            copy_dir(&docs_src, &dir.join("documents")).map_err(|e| e.to_string())?;
        }
        let total_d: Cents = d
            .lignes
            .iter()
            .filter(|l| {
                d.ecriture(&l.ecriture)
                    .map(|e| e.statut == Statut::Validee)
                    .unwrap_or(false)
            })
            .map(|l| l.debit)
            .sum();
        let total_c: Cents = d
            .lignes
            .iter()
            .filter(|l| {
                d.ecriture(&l.ecriture)
                    .map(|e| e.statut == Statut::Validee)
                    .unwrap_or(false)
            })
            .map(|l| l.credit)
            .sum();
        let manifest = format!(
            "version\t1\nnom\t{}\ntype\t{}\nexercice\t{}\ncreated\t{}\necritures\t{}\nlignes\t{}\npieces\t{}\ndocuments\t{}\ndebit\t{}\ncredit\t{}\ndb_sha256\t{}\n",
            f(&d.nom),
            d.type_dossier.code(),
            d.exercice_courant,
            now_iso(),
            d.ecritures.len(),
            d.lignes.len(),
            d.pieces.len(),
            list_docs(&dir.join("documents")).len(),
            total_d,
            total_c,
            sha256_hex(&fs::read(dir.join(DB_FILE)).unwrap_or_default())
        );
        write_atomic(&dir.join("manifest.tsv"), manifest.as_bytes()).map_err(|e| e.to_string())?;
        // Automatic restore test on a fresh, in-memory copy.
        let verify = self.verify_backup_dir(&dir, d);
        write_atomic(&dir.join("verification.txt"), verify.detail.as_bytes()).map_err(|e| e.to_string())?;
        self.set_setting("last_backup", &dir.to_string_lossy());
        Ok(BackupReport {
            path: dir.to_string_lossy().to_string(),
            ok: verify.ok,
            detail: verify.detail,
            documents: list_docs(&self.documents_dir(&d.id)).len(),
            debit: total_d,
            credit: total_c,
        })
    }

    pub fn verify_backup_dir(&self, dir: &Path, original: &Dossier) -> VerifyReport {
        let loaded = match load_dossier_file(&dir.join(DB_FILE)) {
            Ok(x) => x,
            Err(e) => {
                return VerifyReport {
                    ok: false,
                    detail: format!("Échec de relecture de la sauvegarde : {e}"),
                }
            }
        };
        let mut issues = Vec::new();
        if loaded.ecritures.len() != original.ecritures.len() {
            issues.push("nombre d'écritures différent".to_string());
        }
        if loaded.lignes.len() != original.lignes.len() {
            issues.push("nombre de lignes différent".to_string());
        }
        let debit: Cents = loaded.lignes.iter().map(|l| l.debit).sum();
        let credit: Cents = loaded.lignes.iter().map(|l| l.credit).sum();
        if debit != credit {
            issues.push("écritures déséquilibrées après restauration".into());
        }
        let docs_db = list_docs(&dir.join("documents")).len();
        if docs_db != original.pieces.len() {
            issues.push(format!(
                "documents présents {} / pièces référencées {}",
                docs_db,
                original.pieces.len()
            ));
        }
        for p in &original.pieces {
            let rel = self.document_path(&original.id, &p.sha, &p.nom);
            let local = dir.join("documents").join(rel.file_name().unwrap_or_default());
            if !local.file_exists() {
                issues.push(format!("pièce manquante : {}", p.nom));
            }
        }
        VerifyReport {
            ok: issues.is_empty(),
            detail: if issues.is_empty() {
                format!(
                    "Restauration testée sur une destination neuve : {} écritures, {} lignes, {} pièces, débit {} = crédit {}. Aucune perte détectée.",
                    loaded.ecritures.len(),
                    loaded.lignes.len(),
                    docs_db,
                    fmt_money(debit),
                    fmt_money(credit)
                )
            } else {
                format!("Sauvegarde à vérifier : {}", issues.join(" ; "))
            },
        }
    }

    pub fn list_backups(&self) -> Vec<BackupInfo> {
        let mut out = Vec::new();
        for p in read_dir_sorted(&self.root.join("backups")) {
            if !p.file_is_dir() {
                continue;
            }
            let manifest = fs::read_to_string(p.join("manifest.tsv")).unwrap_or_default();
            let mut map: BTreeMap<String, String> = BTreeMap::new();
            for line in manifest.lines() {
                let mut it = line.splitn(2, '\t');
                if let (Some(k), Some(v)) = (it.next(), it.next()) {
                    map.insert(k.into(), v.into());
                }
            }
            let verification = fs::read_to_string(p.join("verification.txt")).unwrap_or_default();
            out.push(BackupInfo {
                path: p.to_string_lossy().to_string(),
                nom: map.get("nom").cloned().unwrap_or_default(),
                exercice: map.get("exercice").cloned().unwrap_or_default(),
                created: map.get("created").cloned().unwrap_or_default(),
                documents: map.get("documents").and_then(|x| x.parse().ok()).unwrap_or(0),
                debit: map.get("debit").and_then(|x| x.parse().ok()).unwrap_or(0),
                credit: map.get("credit").and_then(|x| x.parse().ok()).unwrap_or(0),
                verified: verification.starts_with("Restauration testée"),
                verification,
            });
        }
        out.reverse();
        out
    }

    pub fn restore_backup(&mut self, backup_path: &str, new_name: &str) -> Result<Dossier, String> {
        let src = Path::new(backup_path);
        let mut d = load_dossier_file(&src.join(DB_FILE))?;
        let old_id = d.id.clone();
        let base = slugify(if new_name.trim().is_empty() { &d.nom } else { new_name });
        let mut id = base.clone();
        let mut n = 2;
        while self.registry.iter().any(|r| r.id == id) || self.dossier_dir(&id).file_exists() {
            id = format!("{}-restaure-{}", base, n);
            n += 1;
        }
        d.id = id.clone();
        if !new_name.trim().is_empty() {
            d.nom = new_name.trim().to_string();
        }
        d.created_at = now_iso();
        d.updated_at = now_iso();
        d.audit(
            "restauration",
            backup_path,
            &format!("Restauration du dossier {} dans un nouveau dossier isolé {}", old_id, id),
        );
        let dir = self.dossier_dir(&id);
        ensure_dir(&dir).map_err(|e| e.to_string())?;
        if src.join("documents").file_exists() {
            copy_dir(&src.join("documents"), &self.documents_dir(&id)).map_err(|e| e.to_string())?;
        }
        self.save_dossier(&d)?;
        self.touch_registry(&d);
        Ok(d)
    }

    pub fn load_last(&mut self) -> Option<Dossier> {
        let id = self.get_setting("last_dossier")?.to_string();
        self.load_dossier(&id).ok()
    }
}

pub fn list_docs(dir: &Path) -> Vec<PathBuf> {
    read_dir_sorted(dir)
        .into_iter()
        .filter(|p| p.file_is_file())
        .collect()
}

pub fn mime_of(nom: &str) -> &'static str {
    let ext = Path::new(nom)
        .extension()
        .map(|e| e.to_string_lossy().to_lowercase())
        .unwrap_or_default();
    match ext.as_str() {
        "pdf" => "application/pdf",
        "png" => "image/png",
        "jpg" | "jpeg" => "image/jpeg",
        "txt" | "csv" => "text/plain",
        _ => "application/octet-stream",
    }
}

#[derive(Clone, Debug, Default)]
pub struct BackupReport {
    pub path: String,
    pub ok: bool,
    pub detail: String,
    pub documents: usize,
    pub debit: Cents,
    pub credit: Cents,
}

#[derive(Clone, Debug, Default)]
pub struct VerifyReport {
    pub ok: bool,
    pub detail: String,
}

#[derive(Clone, Debug, Default)]
pub struct BackupInfo {
    pub path: String,
    pub nom: String,
    pub exercice: String,
    pub created: String,
    pub documents: usize,
    pub debit: Cents,
    pub credit: Cents,
    pub verified: bool,
    pub verification: String,
}

// -------------------------------------------------------------- (de)serialize

pub fn save_dossier_file(path: &Path, d: &Dossier) -> Result<(), String> {
    let mut out = String::new();
    out.push_str(DB_HEADER);
    out.push('\n');
    out.push_str("[dossier]\n");
    let mut meta: Vec<(&str, String)> = vec![
        ("id", f(&d.id)),
        ("nom", f(&d.nom)),
        ("forme", f(&d.forme)),
        ("siren", f(&d.siren)),
        ("siret", f(&d.siret)),
        ("adresse", f(&d.adresse)),
        ("ville", f(&d.ville)),
        ("ape", f(&d.ape)),
        ("type", d.type_dossier.code().into()),
        ("devise", f(&d.devise)),
        ("exercice_courant", f(&d.exercice_courant)),
        ("regime_tva", d.regime_tva.code().into()),
        ("periodicite", d.periodicite.code().into()),
        ("plan_version", f(&d.plan_version)),
        ("verrou", d.verrou.map(|x| x.iso()).unwrap_or_default()),
        ("tva_regles_version", f(&d.tva_regles_version)),
        ("note", f(&d.note)),
        ("created_at", f(&d.created_at)),
        ("updated_at", f(&d.updated_at)),
        ("next_id", d.next_id.to_string()),
        ("current_user", f(&d.current_user)),
        ("an_generes", flag(d.an_generes)),
        ("modules", join_list(&d.modules)),
        ("gp_source", f(&d.gp_source)),
        ("gp_entity_id", f(&d.gp_entity_id)),
        ("gp_package_id", f(&d.gp_package_id)),
        ("gp_revision", d.gp_revision.to_string()),
        ("gp_contract", f(&d.gp_contract)),
        ("gp_imported_at", f(&d.gp_imported_at)),
        ("gp_import_hash", f(&d.gp_import_hash)),
    ];
    for (k, v) in meta.drain(..) {
        out.push_str(&format!("{}\t{}\n", k, v));
    }
    out.push_str("[exercices]\n");
    for x in &d.exercices {
        out.push_str(&format!("{}\t{}\t{}\t{}\n", f(&x.label), x.debut.iso(), x.fin.iso(), f(&x.statut)));
    }
    out.push_str("[users]\n");
    for u in &d.users {
        out.push_str(&format!("{}\t{}\t{}\n", f(&u.id), f(&u.nom), u.role.code()));
    }
    out.push_str("[journaux]\n");
    for j in &d.journaux {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&j.code),
            f(&j.libelle),
            j.type_journal.code(),
            flag(j.actif),
            f(&j.compte_contrepartie),
            j.numerotation.code()
        ));
    }
    out.push_str("[comptes]\n");
    for c in &d.comptes {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&c.num),
            f(&c.libelle),
            c.classe,
            flag(c.collectif),
            flag(c.lettrable),
            flag(c.analytique),
            flag(c.actif),
            f(&c.plan_version)
        ));
    }
    out.push_str("[tiers]\n");
    for t in &d.tiers {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&t.id),
            f(&t.code),
            f(&t.nom),
            f(&t.type_tiers),
            f(&t.compte),
            f(&t.email),
            flag(t.actif),
            f(&t.siret),
            f(&t.compte_charge),
            t.tva_rate.to_string()
        ));
    }
    out.push_str("[banques]\n");
    for b in &d.banques {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\n",
            f(&b.id),
            f(&b.nom),
            f(&b.iban),
            f(&b.compte),
            flag(b.actif)
        ));
    }
    out.push_str("[ecritures]\n");
    for e in &d.ecritures {
        let row = vec![
            f(&e.id),
            f(&e.numero),
            f(&e.journal),
            f(&e.exercice),
            e.date_op.iso(),
            e.date_piece.iso(),
            e.date_compta.iso(),
            e.date_validation.map(|x| x.iso()).unwrap_or_default(),
            f(&e.libelle),
            f(&e.reference),
            e.statut.code().into(),
            f(&e.origine),
            e.doc_type.code().into(),
            f(&e.doc_id),
            f(&e.parent),
            f(&e.source_key),
            e.source_rev.to_string(),
            f(&e.extourne_de),
            f(&e.extourne_par),
            f(&e.exoneration),
            f(&e.created_at),
            f(&e.validated_by),
            f(&e.note),
            f(&e.hash),
        ];
        out.push_str(&row.join("\t"));
        out.push('\n');
    }
    out.push_str("[lignes]\n");
    for l in &d.lignes {
        let row = vec![
            f(&l.id),
            f(&l.ecriture),
            l.ordre.to_string(),
            f(&l.compte),
            f(&l.tiers),
            f(&l.libelle),
            l.debit.to_string(),
            l.credit.to_string(),
            l.tva_kind.code().into(),
            l.tva_rate.to_string(),
            l.tva_base.to_string(),
            l.echeance.map(|x| x.iso()).unwrap_or_default(),
            fmt_vent(&l.analytique),
        ];
        out.push_str(&row.join("\t"));
        out.push('\n');
    }
    out.push_str("[pieces]\n");
    for p in &d.pieces {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&p.id),
            f(&p.nom),
            f(&p.sha),
            p.taille,
            f(&p.mime),
            f(&p.statut),
            f(&p.date_import),
            f(&p.source),
            f(&p.note),
            join_list(&p.ecritures),
            join_list(&p.composite)
        ));
    }
    out.push_str("[lettrages]\n");
    for l in &d.lettrages {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&l.id), f(&l.code), f(&l.tiers), f(&l.ligne), f(&l.ecriture), f(&l.date),
            l.montant, f(&l.action), f(&l.operateur), f(&l.note)
        ));
    }
    out.push_str("[allocations]\n");
    for a in &d.allocations {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&a.id), f(&a.facture), f(&a.reglement), a.montant, a.date.iso(), f(&a.kind), f(&a.code)
        ));
    }
    out.push_str("[releves]\n");
    for r in &d.releves {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&r.id), f(&r.compte), f(&r.iban), r.debut.iso(), r.fin.iso(), r.solde_initial,
            r.solde_final, f(&r.fichier), f(&r.sha), f(&r.importe_le), f(&r.origine)
        ));
    }
    out.push_str("[operations]\n");
    for o in &d.operations {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&o.id), f(&o.releve), o.date_op.iso(), o.date_valeur.iso(), f(&o.libelle),
            f(&o.reference), o.montant, f(&o.pointage_ligne), f(&o.rapproche), f(&o.kind)
        ));
    }
    out.push_str("[pointages]\n");
    for p in &d.pointages {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&p.id), f(&p.releve), f(&p.operation), f(&p.ligne), f(&p.date), f(&p.operateur), f(&p.action)
        ));
    }
    out.push_str("[rapprochements]\n");
    for r in &d.rapprochements {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&r.id), f(&r.releve), f(&r.date), f(&r.statut), r.ecart, f(&r.operateur), f(&r.detail)
        ));
    }
    out.push_str("[tva_snapshots]\n");
    for t in &d.snapshots {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&t.id), t.debut.iso(), t.fin.iso(), t.regime.code(), f(&t.date), f(&t.statut),
            t.collectee, t.deductible, t.autoliq_collectee, t.autoliq_deductible, t.credit_anterieur,
            t.due, t.credit, flag(t.coverage_ok), f(&t.hash), f(&t.operateur), f(&t.depot_date), f(&t.depot_reference)
        ));
    }
    out.push_str("[tva_details]\n");
    for t in &d.tva_details {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&t.snapshot), f(&t.case), f(&t.libelle), t.base, t.taux, t.taxe, f(&t.sources)
        ));
    }
    out.push_str("[clotures]\n");
    for c in &d.clotures {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&c.id), f(&c.date), f(&c.exercice), f(&c.statut), c.total_debit, c.total_credit,
            f(&c.backup), f(&c.operateur), f(&c.note)
        ));
    }
    out.push_str("[immos]\n");
    for i in &d.immos {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&i.id), f(&i.libelle), f(&i.compte), f(&i.compte_amort), i.date_service.iso(),
            i.base, i.duree, i.base_jours, f(&i.methode), i.cession_date.map(|x| x.iso()).unwrap_or_default(),
            i.cession_valeur, flag(i.actif)
        ));
    }
    out.push_str("[axes]\n");
    for a in &d.axes {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\n",
            f(&a.id), f(&a.libelle), flag(a.obligatoire), join_list(&a.comptes)
        ));
    }
    out.push_str("[sections]\n");
    for s in &d.sections {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\n",
            f(&s.axe),
            f(&s.id),
            f(&s.libelle),
            f(&s.projet),
            flag(s.actif)
        ));
    }
    out.push_str("[projets]\n");
    for p in &d.projets {
        out.push_str(&format!("{}\t{}\t{}\n", f(&p.code), f(&p.nom), f(&p.statut)));
    }
    out.push_str("[modeles_analytique]\n");
    for m in &d.modeles_analytique {
        let parts = m
            .parts
            .iter()
            .map(|p| format!("{}={}", p.section, p.poids))
            .collect::<Vec<_>>()
            .join("|");
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\n",
            f(&m.id), f(&m.nom), f(&m.axe), f(&parts)
        ));
    }
    out.push_str("[audit]\n");
    for a in &d.audit {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&a.id), f(&a.date), f(&a.utilisateur), f(&a.role), f(&a.action), f(&a.cible),
            f(&a.details), f(&a.hash_prev), f(&a.hash)
        ));
    }
    out.push_str("[imports]\n");
    for i in &d.imports {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
            f(&i.key), f(&i.source), f(&i.doc_type), f(&i.doc_id), i.revision, f(&i.hash),
            f(&i.ecriture), f(&i.statut), f(&i.imported_at), f(&i.message)
        ));
    }
    out.push_str("[locks]\n");
    for l in &d.locks {
        out.push_str(&format!(
            "{}\t{}\t{}\t{}\n",
            f(&l.exercice), l.fin.iso(), f(&l.operateur), f(&l.date)
        ));
    }
    write_atomic(path, out.as_bytes()).map_err(|e| format!("Enregistrement impossible : {e}"))
}

pub fn load_dossier_file(path: &Path) -> Result<Dossier, String> {
    let text = fs::read_to_string(path).map_err(|e| format!("Dossier illisible : {e}"))?;
    let mut d = Dossier::default();
    d.users.clear();
    let mut section = String::new();
    let mut meta: BTreeMap<String, String> = BTreeMap::new();
    for (lineno, line) in text.lines().enumerate() {
        if lineno == 0 {
            if !line.starts_with("#COMTAPLUS") {
                return Err("Format de dossier non reconnu.".into());
            }
            continue;
        }
        if line.starts_with('[') && line.ends_with(']') {
            section = line[1..line.len() - 1].to_string();
            continue;
        }
        if line.trim().is_empty() {
            continue;
        }
        let row: Vec<String> = line.split('\t').map(|x| x.to_string()).collect();
        match section.as_str() {
            "dossier" => {
                if row.len() >= 2 {
                    meta.insert(s(&row, 0), raw(&row, 1).to_string());
                }
            }
            "exercices" => d.exercices.push(Exercice {
                label: s(&row, 0),
                debut: date(&row, 1),
                fin: date(&row, 2),
                statut: s(&row, 3),
            }),
            "users" => d.users.push(User {
                id: s(&row, 0),
                nom: s(&row, 1),
                role: Role::from_code(raw(&row, 2)),
            }),
            "journaux" => {
                let type_journal = TypeJournal::from_code(raw(&row, 2));
                let numerotation = if row.len() > 5 {
                    NumerotationJournal::from_code(raw(&row, 5))
                } else if type_journal == TypeJournal::ANotaux {
                    // Fichiers antérieurs : les à-nouveaux étaient numérotés
                    // automatiquement ; EBP les tient en numérotation manuelle.
                    NumerotationJournal::Manuelle
                } else {
                    NumerotationJournal::Exercice
                };
                d.journaux.push(Journal {
                    code: s(&row, 0),
                    libelle: s(&row, 1),
                    type_journal,
                    actif: b(&row, 3),
                    compte_contrepartie: s(&row, 4),
                    numerotation,
                });
            }
            "comptes" => d.comptes.push(Compte {
                num: s(&row, 0),
                libelle: s(&row, 1),
                classe: num(&row, 2) as u8,
                collectif: b(&row, 3),
                lettrable: b(&row, 4),
                analytique: b(&row, 5),
                actif: b(&row, 6),
                plan_version: s(&row, 7),
            }),
            "tiers" => d.tiers.push(Tiers {
                id: s(&row, 0),
                code: s(&row, 1),
                nom: s(&row, 2),
                type_tiers: s(&row, 3),
                compte: s(&row, 4),
                email: s(&row, 5),
                actif: b(&row, 6),
                siret: s(&row, 7),
                compte_charge: s(&row, 8),
                tva_rate: num(&row, 9),
            }),
            "banques" => d.banques.push(Banque {
                id: s(&row, 0),
                nom: s(&row, 1),
                iban: s(&row, 2),
                compte: s(&row, 3),
                actif: b(&row, 4),
            }),
            "ecritures" => d.ecritures.push(Ecriture {
                id: s(&row, 0),
                numero: s(&row, 1),
                journal: s(&row, 2),
                exercice: s(&row, 3),
                date_op: date(&row, 4),
                date_piece: date(&row, 5),
                date_compta: date(&row, 6),
                date_validation: date_opt(&row, 7),
                libelle: s(&row, 8),
                reference: s(&row, 9),
                statut: Statut::from_code(raw(&row, 10)),
                origine: s(&row, 11),
                doc_type: DocType::from_code(raw(&row, 12)),
                doc_id: s(&row, 13),
                parent: s(&row, 14),
                source_key: s(&row, 15),
                source_rev: num(&row, 16),
                extourne_de: s(&row, 17),
                extourne_par: s(&row, 18),
                exoneration: s(&row, 19),
                created_at: s(&row, 20),
                validated_by: s(&row, 21),
                note: s(&row, 22),
                hash: s(&row, 23),
            }),
            "lignes" => d.lignes.push(Ligne {
                id: s(&row, 0),
                ecriture: s(&row, 1),
                ordre: num(&row, 2) as u32,
                compte: s(&row, 3),
                tiers: s(&row, 4),
                libelle: s(&row, 5),
                debit: num(&row, 6),
                credit: num(&row, 7),
                tva_kind: TvaKind::from_code(raw(&row, 8)),
                tva_rate: num(&row, 9),
                tva_base: num(&row, 10),
                echeance: date_opt(&row, 11),
                analytique: parse_vent(raw(&row, 12)),
            }),
            "pieces" => d.pieces.push(Piece {
                id: s(&row, 0),
                nom: s(&row, 1),
                sha: s(&row, 2),
                taille: num(&row, 3) as u64,
                mime: s(&row, 4),
                statut: s(&row, 5),
                date_import: s(&row, 6),
                source: s(&row, 7),
                note: s(&row, 8),
                ecritures: split_list(raw(&row, 9)),
                composite: split_list(raw(&row, 10)),
            }),
            "lettrages" => d.lettrages.push(Lettrage {
                id: s(&row, 0),
                code: s(&row, 1),
                tiers: s(&row, 2),
                ligne: s(&row, 3),
                ecriture: s(&row, 4),
                date: s(&row, 5),
                montant: num(&row, 6),
                action: s(&row, 7),
                operateur: s(&row, 8),
                note: s(&row, 9),
            }),
            "allocations" => d.allocations.push(Allocation {
                id: s(&row, 0),
                facture: s(&row, 1),
                reglement: s(&row, 2),
                montant: num(&row, 3),
                date: date(&row, 4),
                kind: s(&row, 5),
                code: s(&row, 6),
            }),
            "releves" => d.releves.push(Releve {
                id: s(&row, 0),
                compte: s(&row, 1),
                iban: s(&row, 2),
                debut: date(&row, 3),
                fin: date(&row, 4),
                solde_initial: num(&row, 5),
                solde_final: num(&row, 6),
                fichier: s(&row, 7),
                sha: s(&row, 8),
                importe_le: s(&row, 9),
                origine: s(&row, 10),
            }),
            "operations" => d.operations.push(Operation {
                id: s(&row, 0),
                releve: s(&row, 1),
                date_op: date(&row, 2),
                date_valeur: date(&row, 3),
                libelle: s(&row, 4),
                reference: s(&row, 5),
                montant: num(&row, 6),
                pointage_ligne: s(&row, 7),
                rapproche: s(&row, 8),
                kind: s(&row, 9),
            }),
            "pointages" => d.pointages.push(Pointage {
                id: s(&row, 0),
                releve: s(&row, 1),
                operation: s(&row, 2),
                ligne: s(&row, 3),
                date: s(&row, 4),
                operateur: s(&row, 5),
                action: s(&row, 6),
            }),
            "rapprochements" => d.rapprochements.push(Rapprochement {
                id: s(&row, 0),
                releve: s(&row, 1),
                date: s(&row, 2),
                statut: s(&row, 3),
                ecart: num(&row, 4),
                operateur: s(&row, 5),
                detail: s(&row, 6),
            }),
            "tva_snapshots" => d.snapshots.push(TvaSnapshot {
                id: s(&row, 0),
                debut: date(&row, 1),
                fin: date(&row, 2),
                regime: RegimeTva::from_code(raw(&row, 3)),
                date: s(&row, 4),
                statut: s(&row, 5),
                collectee: num(&row, 6),
                deductible: num(&row, 7),
                autoliq_collectee: num(&row, 8),
                autoliq_deductible: num(&row, 9),
                credit_anterieur: num(&row, 10),
                due: num(&row, 11),
                credit: num(&row, 12),
                coverage_ok: b(&row, 13),
                hash: s(&row, 14),
                operateur: s(&row, 15),
                depot_date: s(&row, 16),
                depot_reference: s(&row, 17),
            }),
            "tva_details" => d.tva_details.push(TvaDetail {
                snapshot: s(&row, 0),
                case: s(&row, 1),
                libelle: s(&row, 2),
                base: num(&row, 3),
                taux: num(&row, 4),
                taxe: num(&row, 5),
                sources: s(&row, 6),
            }),
            "clotures" => d.clotures.push(Cloture {
                id: s(&row, 0),
                date: s(&row, 1),
                exercice: s(&row, 2),
                statut: s(&row, 3),
                total_debit: num(&row, 4),
                total_credit: num(&row, 5),
                backup: s(&row, 6),
                operateur: s(&row, 7),
                note: s(&row, 8),
            }),
            "immos" => d.immos.push(Immo {
                id: s(&row, 0),
                libelle: s(&row, 1),
                compte: s(&row, 2),
                compte_amort: s(&row, 3),
                date_service: date(&row, 4),
                base: num(&row, 5),
                duree: num(&row, 6) as u32,
                base_jours: if row.len() > 11 { num(&row, 11) as u16 } else { 365 },
                methode: s(&row, 7),
                cession_date: date_opt(&row, 8),
                cession_valeur: num(&row, 9),
                actif: b(&row, 10),
            }),
            "axes" => d.axes.push(Axe {
                id: s(&row, 0),
                libelle: s(&row, 1),
                obligatoire: b(&row, 2),
                comptes: split_list(raw(&row, 3)),
            }),
            "sections" => d.sections.push(Section {
                axe: s(&row, 0),
                id: s(&row, 1),
                libelle: s(&row, 2),
                projet: s(&row, 3),
                actif: if row.len() > 4 { b(&row, 4) } else { true },
            }),
            "projets" => d.projets.push(Projet {
                code: s(&row, 0),
                nom: s(&row, 1),
                statut: if s(&row, 2).is_empty() { "actif".into() } else { s(&row, 2) },
            }),
            "modeles_analytique" => {
                let parts = s(&row, 3)
                    .split('|')
                    .filter(|p| !p.is_empty())
                    .filter_map(|p| {
                        let (section, poids) = p.rsplit_once('=')?;
                        Some(PartModeleVentilation {
                            section: section.to_string(),
                            poids: poids.trim().parse().ok()?,
                        })
                    })
                    .collect();
                d.modeles_analytique.push(ModeleVentilation {
                    id: s(&row, 0),
                    nom: s(&row, 1),
                    axe: s(&row, 2),
                    parts,
                });
            }
            "audit" => d.audit.push(AuditEvent {
                id: s(&row, 0),
                date: s(&row, 1),
                utilisateur: s(&row, 2),
                role: s(&row, 3),
                action: s(&row, 4),
                cible: s(&row, 5),
                details: s(&row, 6),
                hash_prev: s(&row, 7),
                hash: s(&row, 8),
            }),
            "imports" => d.imports.push(ImportBatch {
                key: s(&row, 0),
                source: s(&row, 1),
                doc_type: s(&row, 2),
                doc_id: s(&row, 3),
                revision: num(&row, 4),
                hash: s(&row, 5),
                ecriture: s(&row, 6),
                statut: s(&row, 7),
                imported_at: s(&row, 8),
                message: s(&row, 9),
            }),
            "locks" => d.locks.push(PeriodeLock {
                exercice: s(&row, 0),
                fin: date(&row, 1),
                operateur: s(&row, 2),
                date: s(&row, 3),
            }),
            _ => {}
        }
    }
    if let Some(id) = meta.get("id") {
        d.id = unescape_field(id);
    }
    if d.id.is_empty() {
        return Err("Dossier sans identifiant.".into());
    }
    d.nom = meta.get("nom").map(|x| unescape_field(x)).unwrap_or_else(|| "Dossier".into());
    d.forme = meta.get("forme").map(|x| unescape_field(x)).unwrap_or_default();
    d.siren = meta.get("siren").map(|x| unescape_field(x)).unwrap_or_default();
    d.siret = meta.get("siret").map(|x| unescape_field(x)).unwrap_or_default();
    d.adresse = meta.get("adresse").map(|x| unescape_field(x)).unwrap_or_default();
    d.ville = meta.get("ville").map(|x| unescape_field(x)).unwrap_or_default();
    d.ape = meta.get("ape").map(|x| unescape_field(x)).unwrap_or_default();
    d.type_dossier = TypeDossier::from_code(meta.get("type").map(|x| x.as_str()).unwrap_or("entreprise"));
    d.devise = meta.get("devise").map(|x| unescape_field(x)).unwrap_or_else(|| "EUR".into());
    d.exercice_courant = meta
        .get("exercice_courant")
        .map(|x| unescape_field(x))
        .unwrap_or_else(|| d.exercices.first().map(|e| e.label.clone()).unwrap_or_default());
    d.regime_tva = RegimeTva::from_code(meta.get("regime_tva").map(|x| x.as_str()).unwrap_or("encaissement"));
    d.periodicite = Periodicite::from_code(meta.get("periodicite").map(|x| x.as_str()).unwrap_or("mensuelle"));
    d.plan_version = meta.get("plan_version").map(|x| unescape_field(x)).unwrap_or_else(|| "PCG 2025".into());
    d.verrou = meta.get("verrou").and_then(|x| Date::parse(x));
    d.tva_regles_version = meta
        .get("tva_regles_version")
        .map(|x| unescape_field(x))
        .unwrap_or_else(|| "TVA-2026.1".into());
    d.note = meta.get("note").map(|x| unescape_field(x)).unwrap_or_default();
    d.created_at = meta.get("created_at").map(|x| unescape_field(x)).unwrap_or_default();
    d.updated_at = meta.get("updated_at").map(|x| unescape_field(x)).unwrap_or_default();
    d.next_id = meta.get("next_id").and_then(|x| x.parse().ok()).unwrap_or(1);
    d.current_user = meta.get("current_user").map(|x| unescape_field(x)).unwrap_or_else(|| "Camille".into());
    d.an_generes = meta.get("an_generes").map(|x| x == "1").unwrap_or(false);
    d.modules = meta.get("modules").map(|x| split_list(x)).unwrap_or_default();
    d.gp_source = meta.get("gp_source").map(|x| unescape_field(x)).unwrap_or_default();
    d.gp_entity_id = meta.get("gp_entity_id").map(|x| unescape_field(x)).unwrap_or_default();
    d.gp_package_id = meta.get("gp_package_id").map(|x| unescape_field(x)).unwrap_or_default();
    d.gp_revision = meta.get("gp_revision").and_then(|x| x.parse().ok()).unwrap_or(0);
    d.gp_contract = meta.get("gp_contract").map(|x| unescape_field(x)).unwrap_or_default();
    d.gp_imported_at = meta.get("gp_imported_at").map(|x| unescape_field(x)).unwrap_or_default();
    d.gp_import_hash = meta.get("gp_import_hash").map(|x| unescape_field(x)).unwrap_or_default();
    if d.users.is_empty() {
        d.users.push(User { id: "u1".into(), nom: "Camille".into(), role: Role::Admin });
    }
    if d.exercices.is_empty() {
        let y: i32 = d.exercice_courant.parse().unwrap_or(2025);
        d.exercices.push(Exercice {
            label: d.exercice_courant.clone(),
            debut: Date::new(y, 1, 1),
            fin: Date::new(y, 12, 31),
            statut: "ouvert".into(),
        });
    }
    Ok(d)
}
