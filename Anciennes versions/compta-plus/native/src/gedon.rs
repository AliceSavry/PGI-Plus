//! Connecteur GED&ON — la future GED de la suite de logiciels.
//!
//! GED&ON n'est pas encore commercialisé : Compta Plus lit donc un **dépôt
//! local synchronisé** (un dossier de l'ordinateur), jamais le réseau. Le dépôt
//! porte un index `index.tsv` au format documenté dans `CONTRAT_GEDON.md`
//! (identifiant, chemin, nom, classement, référence, date, tiers). Sans index,
//! l'arborescence est parcourue et chaque fichier lisible devient un document.
//!
//! Le choix d'une pièce dans GED&ON ne déplace jamais l'original : les octets
//! sont copiés dans le dossier de comptabilité et adressés par leur SHA-256,
//! exactement comme un fichier choisi sur l'ordinateur. GED&ON reste la source.

use crate::platform_fs::VirtualPath;

use crate::file_picker::is_supported_document;
use crate::store::mime_of;
use crate::util::write_atomic;
use std::path::{Component, Path, PathBuf};

pub const GEDON_INDEX: &str = "index.tsv";
pub const GEDON_HEADER: &str = "#GEDON 1";

/// Un document tel que GED&ON le présente : son classement, sa référence et
/// ses métadonnées de gestion, en plus du fichier local.
#[derive(Clone, Debug, Default)]
pub struct GedonDoc {
    pub id: String,
    pub path: PathBuf,
    pub nom: String,
    pub classement: String,
    pub reference: String,
    pub date: String,
    pub tiers: String,
    pub taille: u64,
    pub mime: String,
}

impl GedonDoc {
    /// Libellé de provenance conservé sur la pièce Compta Plus.
    pub fn label(&self) -> String {
        let classement = if self.classement.trim().is_empty() {
            "Sans classement".to_string()
        } else {
            self.classement.trim().to_string()
        };
        if self.reference.trim().is_empty() {
            format!("GED&ON — {classement}")
        } else {
            format!("GED&ON — {classement} · réf. {}", self.reference.trim())
        }
    }

    pub fn date_fr(&self) -> String {
        crate::util::Date::parse(&self.date)
            .map(|d| d.fr())
            .unwrap_or_else(|| self.date.clone())
    }

    pub fn kind(&self) -> &'static str {
        crate::file_picker::kind_label(&self.path.to_string_lossy(), false)
    }
}

/// Ce que le sélecteur affiche quand il interroge le dépôt GED&ON.
#[derive(Clone, Debug, Default)]
pub struct GedonCatalogue {
    pub depot: PathBuf,
    pub docs: Vec<GedonDoc>,
    /// Renseigné quand le dépôt est absent, illisible ou vide : l'écran explique
    /// alors quoi faire au lieu de laisser une liste muette.
    pub error: String,
    pub from_index: bool,
}

impl GedonCatalogue {
    pub fn is_connected(&self) -> bool {
        self.error.is_empty()
    }

    /// Recherche libre sur le nom, le classement, la référence et le tiers.
    pub fn search(&self, q: &str) -> Vec<GedonDoc> {
        let q = q.trim().to_lowercase();
        let mut rows: Vec<GedonDoc> = self
            .docs
            .iter()
            .filter(|d| {
                q.is_empty()
                    || d.nom.to_lowercase().contains(&q)
                    || d.classement.to_lowercase().contains(&q)
                    || d.reference.to_lowercase().contains(&q)
                    || d.tiers.to_lowercase().contains(&q)
                    || d.date.contains(&q)
            })
            .cloned()
            .collect();
        rows.sort_by(|a, b| {
            a.classement
                .to_lowercase()
                .cmp(&b.classement.to_lowercase())
                .then_with(|| a.nom.to_lowercase().cmp(&b.nom.to_lowercase()))
        });
        rows
    }

    pub fn doc_by_id(&self, id: &str) -> Option<&GedonDoc> {
        self.docs.iter().find(|d| d.id == id)
    }
}

/// Lit un dépôt GED&ON. Ne suit aucun lien hors du dossier, n'ouvre aucun
/// fichier non documentaire et ne supprime jamais rien.
pub fn load_depot(depot: &Path) -> GedonCatalogue {
    let mut cat = GedonCatalogue {
        depot: depot.to_path_buf(),
        ..Default::default()
    };
    if !depot.file_is_dir() {
        cat.error = format!(
            "Le dépôt GED&ON est introuvable : {}. Indiquez le dossier synchronisé de GED&ON dans Réglages → Connecteurs.",
            depot.display()
        );
        return cat;
    }
    let index = depot.join(GEDON_INDEX);
    if index.file_is_file() {
        match parse_index(depot, &index) {
            Ok(docs) => {
                cat.from_index = true;
                cat.docs = docs;
            }
            Err(e) => {
                cat.error = format!("L'index GED&ON est illisible : {e}");
                return cat;
            }
        }
    } else {
        cat.docs = scan_depot(depot);
    }
    if cat.docs.is_empty() && cat.error.is_empty() {
        cat.error = if cat.from_index {
            "L'index GED&ON ne référence aucun fichier lisible. Vérifiez les chemins du dépôt.".into()
        } else {
            "Ce dépôt GED&ON ne contient aucun document PDF, image ou texte. Déposez-y une pièce ou reliez le bon dossier.".into()
        };
    }
    cat.docs.sort_by(|a, b| {
        a.classement
            .to_lowercase()
            .cmp(&b.classement.to_lowercase())
            .then_with(|| a.nom.to_lowercase().cmp(&b.nom.to_lowercase()))
    });
    cat
}

fn parse_index(depot: &Path, index: &Path) -> Result<Vec<GedonDoc>, String> {
    let text = crate::platform_fs::read_to_string(index).map_err(|e| e.to_string())?;
    let mut seen = std::collections::BTreeSet::new();
    let mut docs = Vec::new();
    let mut ignored = 0usize;
    for (n, line) in text.lines().enumerate() {
        let line = line.trim_end_matches('\r');
        if line.trim().is_empty() || line.starts_with('#') {
            continue;
        }
        let row: Vec<&str> = line.split('\t').collect();
        if row.len() < 5 {
            ignored += 1;
            let _ = n;
            continue;
        }
        let Some(path) = join_relative(depot, row[1]) else {
            ignored += 1;
            continue;
        };
        if !path.file_is_file() || !is_supported_document(&path.to_string_lossy()) {
            ignored += 1;
            continue;
        }
        let Some(meta) = crate::platform_fs::metadata(&path).ok() else {
            ignored += 1;
            continue;
        };
        let key = path.to_string_lossy().to_lowercase();
        if !seen.insert(key) {
            continue;
        }
        let nom = if row[2].trim().is_empty() {
            path.file_name()
                .map(|x| x.to_string_lossy().to_string())
                .unwrap_or_else(|| "document".into())
        } else {
            row[2].trim().to_string()
        };
        docs.push(GedonDoc {
            id: if row[0].trim().is_empty() {
                format!("GED-{}", docs.len() + 1)
            } else {
                row[0].trim().to_string()
            },
            path: path.clone(),
            nom,
            classement: row[3].trim().to_string(),
            reference: row[4].trim().to_string(),
            date: row.get(5).map(|x| x.trim().to_string()).unwrap_or_default(),
            tiers: row.get(6).map(|x| x.trim().to_string()).unwrap_or_default(),
            taille: meta.len(),
            mime: mime_of(&path.to_string_lossy()).into(),
        });
    }
    if docs.is_empty() && ignored > 0 {
        return Err(format!(
            "{ignored} ligne(s) mais aucun fichier présent et lisible — vérifiez que les chemins sont relatifs au dépôt."
        ));
    }
    Ok(docs)
}

/// Parcours de secours quand le dépôt n'a pas d'index : au plus quatre niveaux
/// et 4 000 entrées, pour ne jamais bloquer l'interface sur une arborescence
/// géante.
fn scan_depot(depot: &Path) -> Vec<GedonDoc> {
    let mut stack = vec![(depot.to_path_buf(), 0usize)];
    let mut docs = Vec::new();
    let mut visited = 0usize;
    while let Some((dir, depth)) = stack.pop() {
        if depth > 4 || visited > 4000 {
            break;
        }
        let Ok(read) = crate::platform_fs::read_dir(&dir) else { continue };
        for item in read.flatten() {
            visited += 1;
            if visited > 4000 {
                break;
            }
            let Ok(meta) = item.metadata() else { continue };
            let name = item.file_name().to_string_lossy().to_string();
            if name.starts_with('.') {
                continue;
            }
            let path = item.path();
            if meta.is_dir() {
                stack.push((path, depth + 1));
                continue;
            }
            if !meta.is_file() || !is_supported_document(&name) {
                continue;
            }
            let rel = path.strip_prefix(depot).unwrap_or(&path);
            let classement = rel
                .parent()
                .map(|p| {
                    p.components()
                        .filter_map(|c| match c {
                            Component::Normal(x) => Some(x.to_string_lossy().to_string()),
                            _ => None,
                        })
                        .collect::<Vec<_>>()
                        .join(" / ")
                })
                .unwrap_or_default();
            docs.push(GedonDoc {
                id: rel.to_string_lossy().to_string(),
                path: path.clone(),
                nom: name.clone(),
                classement: if classement.is_empty() {
                    "Dépôt GED&ON".into()
                } else {
                    classement
                },
                reference: String::new(),
                date: String::new(),
                tiers: String::new(),
                taille: meta.len(),
                mime: mime_of(&name).into(),
            });
        }
    }
    docs
}

/// Chemin relatif sûr : refuse un chemin absolu, une remontée `..` ou un
/// préfixe de lecteur. Le dépôt est la seule racine autorisée.
fn join_relative(depot: &Path, raw: &str) -> Option<PathBuf> {
    let normalized = raw.trim().replace('\\', "/");
    if normalized.is_empty() || normalized.contains(':') {
        return None;
    }
    let rel = Path::new(&normalized);
    if rel.is_absolute() {
        return None;
    }
    if rel
        .components()
        .any(|c| !matches!(c, Component::Normal(_)))
    {
        return None;
    }
    let candidate = depot.join(rel);
    #[cfg(not(target_arch = "wasm32"))]
    {
        let root = depot.canonicalize().ok()?;
        let file = candidate.canonicalize().ok()?;
        if !file.starts_with(root) { return None; }
    }
    Some(candidate)
}

/// Crée un dépôt GED&ON d'exemple, entièrement fictif, pour que le parcours
/// soit utilisable sans attendre la commercialisation de GED&ON. N'écrase
/// jamais un dépôt existant et ne touche pas à un index déjà présent.
pub fn ensure_examples(depot: &Path) -> bool {
    let index = depot.join(GEDON_INDEX);
    if index.file_exists() {
        return false;
    }
    if crate::platform_fs::create_dir_all(depot.join("achats")).is_err() {
        return false;
    }
    let _ = crate::platform_fs::create_dir_all(depot.join("ventes"));
    let _ = crate::platform_fs::create_dir_all(depot.join("banque"));
    let _ = crate::platform_fs::create_dir_all(depot.join("notes-de-frais"));

    let achat = depot.join("achats").join("facture-fournisseur-F2025-0312.pdf");
    if !achat.file_exists() {
        let pdf = crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
            title: "FACTURE".into(),
            number: "F2025-0312".into(),
            date: "12/03/2025".into(),
            due: "11/04/2025".into(),
            seller: "Bureau Vallée Démo".into(),
            seller_details: vec![
                "18 avenue des Ateliers, 69007 Lyon".into(),
                "SIRET 812 345 678 00021".into(),
            ],
            buyer: "Atelier des Sens".into(),
            buyer_details: vec!["Lyon".into()],
            lines: vec![(
                "Fournitures de bureau".into(),
                "1".into(),
                "450,00 €".into(),
                "20 %".into(),
                "450,00 €".into(),
            )],
            total_ht: "450,00 €".into(),
            total_tva: "90,00 €".into(),
            total_ttc: "540,00 €".into(),
            vat_detail: "TVA 20 % — document fictif GED&ON.".into(),
            note: "Exemple fictif du dépôt GED&ON, sans valeur comptable.".into(),
        });
        let _ = write_atomic(&achat, &pdf);
    }
    let vente = depot.join("ventes").join("facture-client-V2025-0087.pdf");
    if !vente.file_exists() {
        let pdf = crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
            title: "FACTURE".into(),
            number: "V2025-0087".into(),
            date: "28/03/2025".into(),
            due: "27/04/2025".into(),
            seller: "Atelier des Sens".into(),
            seller_details: vec!["3 rue des Fleurs, 69002 Lyon".into()],
            buyer: "Mairie de Démo".into(),
            buyer_details: vec!["Place de la Mairie, 69100 Démo".into()],
            lines: vec![(
                "Prestation de conseil".into(),
                "1".into(),
                "1 200,00 €".into(),
                "20 %".into(),
                "1 200,00 €".into(),
            )],
            total_ht: "1 200,00 €".into(),
            total_tva: "240,00 €".into(),
            total_ttc: "1 440,00 €".into(),
            vat_detail: "TVA 20 % — document fictif GED&ON.".into(),
            note: "Exemple fictif du dépôt GED&ON, sans valeur comptable.".into(),
        });
        let _ = write_atomic(&vente, &pdf);
    }
    let releve = depot.join("banque").join("releve-bancaire-2025-03.csv");
    if !releve.file_exists() {
        let csv = "date;libelle;debit;credit\n2025-03-04;VIR FOURNISSEUR DEMO;540,00;\n2025-03-12;VIR CLIENT DEMO;;1440,00\n2025-03-28;FRAIS TENUE DE COMPTE;12,50;\n";
        let _ = write_atomic(&releve, csv.as_bytes());
    }
    let note = depot.join("notes-de-frais").join("note-frais-deplacement.pdf");
    if !note.file_exists() {
        let pdf = crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
            title: "NOTE DE FRAIS".into(),
            number: "NF-2025-004".into(),
            date: "31/03/2025".into(),
            due: "30/04/2025".into(),
            seller: "Atelier des Sens".into(),
            seller_details: vec!["3 rue des Fleurs, 69002 Lyon".into()],
            buyer: "Atelier des Sens".into(),
            buyer_details: vec!["Frais internes".into()],
            lines: vec![(
                "Déplacement Lyon — Paris".into(),
                "1".into(),
                "186,00 €".into(),
                "0 %".into(),
                "186,00 €".into(),
            )],
            total_ht: "186,00 €".into(),
            total_tva: "0,00 €".into(),
            total_ttc: "186,00 €".into(),
            vat_detail: "Sans TVA — document fictif GED&ON.".into(),
            note: "Exemple fictif du dépôt GED&ON, sans valeur comptable.".into(),
        });
        let _ = write_atomic(&note, &pdf);
    }

    let index_text = format!(
        "{GEDON_HEADER}\n\
         #identifiant\tchemin\tnom\tclassement\treference\tdate\ttiers\n\
         GED-2025-0042\tachats/facture-fournisseur-F2025-0312.pdf\tFacture fournisseur F2025-0312.pdf\tAchats / Fournisseurs\tGED-2025-0042\t2025-03-12\tBureau Vallée Démo\n\
         GED-2025-0087\tventes/facture-client-V2025-0087.pdf\tFacture client V2025-0087.pdf\tVentes / Clients\tGED-2025-0087\t2025-03-28\tMairie de Démo\n\
         GED-2025-0104\tbanque/releve-bancaire-2025-03.csv\tRelevé bancaire mars 2025.csv\tBanque / Relevés\tGED-2025-0104\t2025-03-31\tBanque de Démo\n\
         GED-2025-0111\tnotes-de-frais/note-frais-deplacement.pdf\tNote de frais déplacement.pdf\tNotes de frais\tGED-2025-0111\t2025-03-31\tAtelier des Sens\n"
    );
    let _ = write_atomic(&index, index_text.as_bytes());
    let _ = write_atomic(
        &depot.join("LISEZ-MOI.md"),
        b"# Depot GED&ON d'exemple\n\nCes documents sont entierement fictifs. Ils montrent ce que Compta Plus lit dans un depot GED&ON synchronise : un dossier local et un index index.tsv au format #GEDON 1. Le connecteur ne contacte aucun service et ne deplace jamais l'original.\n",
    );
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    fn depot(name: &str) -> PathBuf {
        let root = std::env::current_dir()
            .unwrap()
            .join("target")
            .join("test-data")
            .join(format!("gedon-{name}-{}", std::process::id()));
        let _ = crate::platform_fs::remove_dir_all(&root);
        root
    }

    #[test]
    fn index_is_read_with_classement_reference_and_tiers() {
        let root = depot("index");
        assert!(ensure_examples(&root));
        let cat = load_depot(&root);
        assert!(cat.error.is_empty(), "{}", cat.error);
        assert!(cat.from_index);
        assert_eq!(cat.docs.len(), 4);
        let doc = cat.docs.iter().find(|d| d.reference == "GED-2025-0042").unwrap();
        assert_eq!(doc.classement, "Achats / Fournisseurs");
        assert_eq!(doc.tiers, "Bureau Vallée Démo");
        assert!(doc.path.file_is_file());
        assert!(doc.label().contains("GED&ON"));
        assert_eq!(cat.search("fournisseur").len(), 1);
        assert_eq!(cat.search("relevé").len(), 1);
        let _ = crate::platform_fs::remove_dir_all(root);
    }

    #[test]
    fn a_depot_without_index_is_scanned_and_unsafe_paths_are_refused() {
        let root = depot("scan");
        crate::platform_fs::create_dir_all(root.join("Achats")).unwrap();
        crate::platform_fs::write(root.join("Achats").join("facture.pdf"), b"%PDF-1.4").unwrap();
        crate::platform_fs::write(root.join("Achats").join("archive.zip"), b"zip").unwrap();
        let cat = load_depot(&root);
        assert!(cat.error.is_empty());
        assert_eq!(cat.docs.len(), 1);
        assert_eq!(cat.docs[0].classement, "Achats");
        assert!(join_relative(&root, "..\\secret.pdf").is_none());
        assert!(join_relative(&root, "C:\\Windows\\win.ini").is_none());
        assert!(join_relative(&root, "Achats/facture.pdf").is_some());
        let _ = crate::platform_fs::remove_dir_all(root);
    }

    #[test]
    fn a_missing_depot_says_what_to_configure() {
        let cat = load_depot(Path::new("Z:\\depot-gedon-inexistant"));
        assert!(!cat.is_connected());
        assert!(cat.error.contains("Connecteurs"));
        assert!(cat.docs.is_empty());
    }

    #[test]
    fn an_index_title_without_extension_still_points_at_a_readable_file() {
        let root = depot("titre-sans-extension");
        crate::platform_fs::create_dir_all(root.join("achats")).unwrap();
        crate::platform_fs::write(root.join("achats").join("f.pdf"), b"%PDF-1.4").unwrap();
        crate::platform_fs::write(
            root.join(GEDON_INDEX),
            "#GEDON 1\nG1\tachats/f.pdf\tFacture fournisseur\tAchats\tG1\t2025-01-01\tFournisseur Démo\n",
        )
        .unwrap();
        let cat = load_depot(&root);
        assert!(cat.error.is_empty(), "{}", cat.error);
        assert_eq!(cat.docs.len(), 1);
        assert_eq!(cat.docs[0].nom, "Facture fournisseur");
        assert_eq!(cat.docs[0].kind(), "PDF");
        assert_eq!(cat.docs[0].mime, "application/pdf");
        assert!(cat.docs[0].path.file_is_file());
        let _ = crate::platform_fs::remove_dir_all(root);
    }
}
