//! Versioned Gestion Plus exchange, bank statement import and CSV helpers.

use crate::model::*;
use crate::store::Store;
use crate::util::*;
use std::collections::BTreeMap;
use crate::platform_fs as fs;
use std::path::Path;

pub const GP_CONTRACT_VERSION: &str = "GESTIONPLUS-COMPTA-V1";
pub const GP_COLUMNS: &[&str] = &[
    "doc_type", "doc_id", "revision", "doc_date", "due_date", "third_party_code",
    "third_party_name", "journal", "reference", "label", "piece_file", "line_account",
    "line_third_party", "line_label", "debit", "credit", "vat_rate", "vat_kind",
    "analytic_activity", "analytic_project", "source", "entity_id",
];

#[derive(Clone, Debug, Default)]
pub struct GpLine {
    pub compte: String,
    pub tiers_code: String,
    pub libelle: String,
    pub debit: Cents,
    pub credit: Cents,
    pub rate: i64,
    pub kind: TvaKind,
    pub activity: String,
    pub project: String,
}

#[derive(Clone, Debug, Default)]
pub struct GpDoc {
    pub doc_type: String,
    pub doc_id: String,
    pub revision: i64,
    pub date: Option<Date>,
    pub due: Option<Date>,
    pub tiers_code: String,
    pub tiers_name: String,
    pub journal: String,
    pub reference: String,
    pub label: String,
    pub piece_file: String,
    pub lines: Vec<GpLine>,
    pub source: String,
    pub entity: String,
    pub hash: String,
    pub errors: Vec<String>,
}

impl GpDoc {
    pub fn key(&self) -> String {
        format!("{}|{}|{}|{}", self.source, self.entity, self.doc_type, self.doc_id)
    }
    pub fn total_debit(&self) -> Cents {
        self.lines.iter().map(|l| l.debit).sum()
    }
    pub fn total_credit(&self) -> Cents {
        self.lines.iter().map(|l| l.credit).sum()
    }
}

#[derive(Clone, Debug, Default)]
pub struct ImportRow {
    pub doc_type: String,
    pub doc_id: String,
    pub label: String,
    pub date: String,
    pub total: Cents,
    pub status: String,
    pub message: String,
    pub entry: String,
}

#[derive(Clone, Debug, Default)]
pub struct ImportReport {
    pub rows: Vec<ImportRow>,
    pub new_entries: usize,
    pub duplicates: usize,
    pub conflicts: usize,
    pub rejected: usize,
    pub excluded: usize,
    pub debit: Cents,
    pub credit: Cents,
    pub messages: Vec<String>,
}

fn col_index(header: &[String], name: &str) -> Option<usize> {
    header.iter().position(|h| h.trim().eq_ignore_ascii_case(name))
}

pub fn parse_gp_csv(text: &str) -> Result<Vec<GpDoc>, String> {
    let first_line = text.lines().next().unwrap_or("");
    let sep = if first_line.contains('\t') {
        '\t'
    } else if first_line.contains(';') {
        ';'
    } else {
        ','
    };
    let rows = parse_csv(text, sep);
    if rows.len() < 2 {
        return Err("Fichier vide ou sans ligne de données.".into());
    }
    let header = &rows[0];
    let idx: Vec<Option<usize>> = GP_COLUMNS.iter().map(|c| col_index(header, c)).collect();
    let required = ["doc_type", "doc_id", "line_account", "debit", "credit"];
    for r in required {
        if col_index(header, r).is_none() {
            return Err(format!("Colonne obligatoire absente : {}.", r));
        }
    }
    let get = |row: &[String], i: usize| -> String {
        idx.get(i).and_then(|x| *x).and_then(|k| row.get(k)).cloned().unwrap_or_default()
    };
    if col_index(header, "doc_type").is_none() {
        return Err("En-tête Gestion Plus non reconnu.".into());
    }
    let mut docs: Vec<GpDoc> = Vec::new();
    for row in rows.iter().skip(1) {
        if row.iter().all(|x| x.trim().is_empty()) {
            continue;
        }
        let doc_type = get(row, 0).to_uppercase();
        let doc_id = get(row, 1);
        if doc_id.is_empty() {
            continue;
        }
        let pos = docs
            .iter()
            .position(|d| d.doc_type == doc_type && d.doc_id == doc_id && d.source == get(row, 20));
        let line = GpLine {
            compte: get(row, 11),
            tiers_code: get(row, 12),
            libelle: get(row, 13),
            debit: parse_money(&get(row, 14)).unwrap_or(0),
            credit: parse_money(&get(row, 15)).unwrap_or(0),
            rate: parse_rate(&get(row, 16)).unwrap_or(0),
            kind: TvaKind::from_code(&get(row, 17)),
            activity: get(row, 18),
            project: get(row, 19),
        };
        if let Some(i) = pos {
            docs[i].lines.push(line);
        } else {
            docs.push(GpDoc {
                doc_type,
                doc_id,
                revision: get(row, 2).parse().unwrap_or(0),
                date: Date::parse(&get(row, 3)),
                due: Date::parse(&get(row, 4)),
                tiers_code: get(row, 5),
                tiers_name: get(row, 6),
                journal: get(row, 7),
                reference: get(row, 8),
                label: get(row, 9),
                piece_file: get(row, 10),
                lines: vec![line],
                source: if get(row, 20).is_empty() { "GESTIONPLUS".into() } else { get(row, 20) },
                entity: get(row, 21),
                hash: String::new(),
                errors: Vec::new(),
            });
        }
    }
    for d in &mut docs {
        let mut canon = format!("{}|{}|{}|{}|{}", d.doc_type, d.doc_id, d.revision, d.source, d.entity);
        for l in &d.lines {
            canon.push_str(&format!(
                "|{}:{}:{}:{}:{}:{}:{}:{}",
                l.compte, l.tiers_code, l.debit, l.credit, l.rate, l.kind.code(), l.debit + l.credit, l.libelle
            ));
        }
        d.hash = sha256_hex(canon.as_bytes());
        if d.revision <= 0 {
            d.errors.push("Révision absente ou invalide.".into());
        }
        if d.date.is_none() {
            d.errors.push("Date de document invalide.".into());
        }
        if d.journal.is_empty() {
            d.errors.push("Journal absent.".into());
        }
        if d.total_debit() != d.total_credit() {
            d.errors.push(format!(
                "Document déséquilibré : débit {} / crédit {}.",
                fmt_money(d.total_debit()),
                fmt_money(d.total_credit())
            ));
        }
        if d.lines.is_empty() {
            d.errors.push("Aucune ligne.".into());
        }
    }
    Ok(docs)
}

pub fn is_excluded_doc(doc_type: &str) -> bool {
    matches!(
        doc_type,
        "DEVIS" | "FACTURE_PROVISOIRE" | "PROVISOIRE" | "BROUILLON" | "COMMANDE"
    )
}

pub fn preview_gp(text: &str, dossier: &Dossier) -> ImportReport {
    let mut rep = ImportReport::default();
    let docs = match parse_gp_csv(text) {
        Ok(d) => d,
        Err(e) => {
            rep.messages.push(e);
            return rep;
        }
    };
    for d in docs {
        let mut status = "à importer";
        let mut msg = String::new();
        if is_excluded_doc(&d.doc_type) {
            status = "exclu";
            msg = "Document provisoire ou devis : jamais importé.".into();
        } else if !d.errors.is_empty() {
            status = "rejeté";
            msg = d.errors.join(" ");
        } else if !d.entity.is_empty()
            && d.entity != dossier.siren
            && d.entity != dossier.id
            && d.entity != slugify(&dossier.nom)
        {
            status = "rejeté";
            msg = format!("Entité {} différente du dossier {} : mélange interdit.", d.entity, dossier.siren);
        } else if dossier.journal(&d.journal).is_none() {
            status = "rejeté";
            msg = format!("Journal {} inconnu.", d.journal);
        } else {
            for l in &d.lines {
                if dossier.compte(&l.compte).is_none() {
                    status = "rejeté";
                    msg = format!("Compte {} inconnu du plan.", l.compte);
                    break;
                }
                if !l.tiers_code.is_empty()
                    && dossier.tiers_by_code(&l.tiers_code).is_none()
                    && (l.compte.starts_with("401") || l.compte.starts_with("411"))
                {
                    status = "rejeté";
                    msg = format!("Tiers {} inconnu : mapping à faire avant import.", l.tiers_code);
                    break;
                }
            }
        }
        if status != "exclu" && status != "rejeté" {
            rep.debit += d.total_debit();
            rep.credit += d.total_credit();
        }
        rep.rows.push(ImportRow {
            doc_type: d.doc_type.clone(),
            doc_id: d.doc_id.clone(),
            label: d.label.clone(),
            date: d.date.map(|x| x.fr()).unwrap_or_default(),
            total: d.total_debit(),
            status: status.into(),
            message: msg,
            entry: String::new(),
        });
    }
    rep
}

pub fn apply_gp(
    store: &Store,
    d: &mut Dossier,
    text: &str,
    csv_path: &Path,
) -> Result<ImportReport, String> {
    let docs = parse_gp_csv(text)?;
    let mut rep = ImportReport::default();
    for doc in docs {
        if is_excluded_doc(&doc.doc_type) {
            rep.excluded += 1;
            rep.rows.push(ImportRow {
                doc_type: doc.doc_type.clone(),
                doc_id: doc.doc_id.clone(),
                label: doc.label.clone(),
                date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                total: doc.total_debit(),
                status: "exclu".into(),
                message: "Devis ou facture provisoire : exclu du transfert.".into(),
                entry: String::new(),
            });
            continue;
        }
        if !doc.errors.is_empty() {
            rep.rejected += 1;
            rep.rows.push(ImportRow {
                doc_type: doc.doc_type.clone(),
                doc_id: doc.doc_id.clone(),
                label: doc.label.clone(),
                date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                total: doc.total_debit(),
                status: "rejeté".into(),
                message: doc.errors.join(" "),
                entry: String::new(),
            });
            continue;
        }
        if !doc.entity.is_empty()
            && doc.entity != d.siren
            && doc.entity != d.id
            && doc.entity != slugify(&d.nom)
        {
            rep.rejected += 1;
            rep.rows.push(ImportRow {
                doc_type: doc.doc_type.clone(),
                doc_id: doc.doc_id.clone(),
                label: doc.label.clone(),
                date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                total: doc.total_debit(),
                status: "rejeté".into(),
                message: format!("Entité {} ≠ dossier {} : transaction refusée.", doc.entity, d.siren),
                entry: String::new(),
            });
            continue;
        }
        let key = doc.key();
        let previous: Option<(String, i64, String)> = d
            .imports
            .iter()
            .find(|i| i.key == key)
            .map(|i| (i.hash.clone(), i.revision, i.ecriture.clone()));
        if let Some((prev_hash, prev_rev, prev_entry)) = previous {
            if prev_hash == doc.hash && prev_rev == doc.revision {
                rep.duplicates += 1;
                rep.rows.push(ImportRow {
                    doc_type: doc.doc_type.clone(),
                    doc_id: doc.doc_id.clone(),
                    label: doc.label.clone(),
                    date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                    total: doc.total_debit(),
                    status: "déjà traité".into(),
                    message: format!("Révision {} déjà importée : aucune nouvelle écriture.", doc.revision),
                    entry: prev_entry,
                });
            } else {
                rep.conflicts += 1;
                d.imports.push(ImportBatch {
                    key: key.clone(),
                    source: doc.source.clone(),
                    doc_type: doc.doc_type.clone(),
                    doc_id: doc.doc_id.clone(),
                    revision: doc.revision,
                    hash: doc.hash.clone(),
                    ecriture: prev_entry.clone(),
                    statut: "conflit".into(),
                    imported_at: now_iso(),
                    message: format!(
                        "Nouvelle révision {} ou contenu différent de la révision {} : analyse requise, aucun remplacement automatique.",
                        doc.revision, prev_rev
                    ),
                });
                d.audit("import_conflit", &format!("{} {}", doc.doc_type, doc.doc_id), "Révision différente : aucune écriture remplacée.");
                rep.rows.push(ImportRow {
                    doc_type: doc.doc_type.clone(),
                    doc_id: doc.doc_id.clone(),
                    label: doc.label.clone(),
                    date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                    total: doc.total_debit(),
                    status: "conflit de révision".into(),
                    message: format!("Déjà importé en révision {} ; révision {} reçue. Aucune écriture automatique.", prev_rev, doc.revision),
                    entry: prev_entry,
                });
            }
            continue;
        }
        // Validation syntaxique + mappings.
        let journal = match d.journal(&doc.journal) {
            Some(j) if j.actif => j.clone(),
            _ => {
                rep.rejected += 1;
                rep.rows.push(ImportRow {
                    doc_type: doc.doc_type.clone(),
                    doc_id: doc.doc_id.clone(),
                    label: doc.label.clone(),
                    date: doc.date.map(|x| x.fr()).unwrap_or_default(),
                    total: doc.total_debit(),
                    status: "rejeté".into(),
                    message: format!("Journal {} absent ou inactif.", doc.journal),
                    entry: String::new(),
                });
                continue;
            }
        };
        let mut errors = Vec::new();
        let exo = d.exercice_courant_ref().cloned();
        let date = doc.date.unwrap_or_else(|| exo.as_ref().map(|x| x.debut).unwrap_or_default());
        if let Some(x) = &exo {
            if date < x.debut || date > x.fin {
                errors.push("Date hors de l'exercice courant.".into());
            }
        }
        for l in &doc.lines {
            if d.compte(&l.compte).is_none() {
                errors.push(format!("Compte {} inconnu.", l.compte));
            }
            if !l.tiers_code.is_empty() && d.tiers_by_code(&l.tiers_code).is_none() {
                errors.push(format!("Tiers {} inconnu.", l.tiers_code));
            }
        }
        if !errors.is_empty() {
            rep.rejected += 1;
            rep.rows.push(ImportRow {
                doc_type: doc.doc_type.clone(),
                doc_id: doc.doc_id.clone(),
                label: doc.label.clone(),
                date: date.fr(),
                total: doc.total_debit(),
                status: "rejeté".into(),
                message: errors.join(" "),
                entry: String::new(),
            });
            continue;
        }

        // Build a balanced draft, never a validated entry.
        let entry_id = d.next_id("E");
        let doc_type = match doc.doc_type.as_str() {
            "FACTURE" => DocType::Facture,
            "AVOIR" => DocType::Avoir,
            "REGLEMENT" => DocType::Reglement,
            "ACHAT" => DocType::Achat,
            _ => DocType::Autre,
        };
        d.ecritures.push(Ecriture {
            id: entry_id.clone(),
            numero: String::new(),
            journal: journal.code.clone(),
            exercice: d.exercice_courant.clone(),
            date_op: date,
            date_piece: date,
            date_compta: date,
            date_validation: None,
            libelle: if doc.label.is_empty() { format!("{} {}", doc.doc_type, doc.doc_id) } else { doc.label.clone() },
            reference: doc.reference.clone(),
            statut: Statut::Brouillon,
            origine: "gestion_plus".into(),
            doc_type,
            doc_id: doc.doc_id.clone(),
            parent: String::new(),
            source_key: key.clone(),
            source_rev: doc.revision,
            extourne_de: String::new(),
            extourne_par: String::new(),
            exoneration: String::new(),
            created_at: now_iso(),
            validated_by: String::new(),
            note: format!("Import {} — révision {}", GP_CONTRACT_VERSION, doc.revision),
            hash: String::new(),
        });
        let txt_rev: Cents = doc
            .lines
            .iter()
            .filter(|l| l.compte.starts_with("70") || l.compte.starts_with("71"))
            .map(|l| l.credit - l.debit)
            .sum();
        let txt_ach: Cents = doc
            .lines
            .iter()
            .filter(|l| l.compte.starts_with("60") || l.compte.starts_with("61") || l.compte.starts_with("62"))
            .map(|l| l.debit - l.credit)
            .sum();
        for (i, l) in doc.lines.iter().enumerate() {
            let kind = l.kind;
            let mut base = 0;
            if matches!(kind, TvaKind::Collectee | TvaKind::Autoliquidee) && l.rate > 0 {
                base = if txt_rev > 0 { txt_rev } else { l.debit.max(l.credit) * 10_000 / l.rate.max(1) };
            } else if kind == TvaKind::Deductible && l.rate > 0 {
                base = if txt_ach > 0 { txt_ach } else { l.debit.max(l.credit) * 10_000 / l.rate.max(1) };
            }
            let echeance = if l.compte.starts_with("401") || l.compte.starts_with("411") {
                doc.due
            } else {
                None
            };
            let line_id = d.next_id("L");
            d.lignes.push(Ligne {
                id: line_id,
                ecriture: entry_id.clone(),
                ordre: i as u32,
                compte: l.compte.clone(),
                tiers: if !l.tiers_code.is_empty() {
                    d.tiers_by_code(&l.tiers_code).map(|t| t.id.clone()).unwrap_or_default()
                } else {
                    String::new()
                },
                libelle: l.libelle.clone(),
                debit: l.debit,
                credit: l.credit,
                tva_kind: kind,
                tva_rate: l.rate,
                tva_base: base,
                echeance,
                analytique: Vec::new(),
            });
        }
        // Attach the original structured invoice / PDF, without copying twice.
        if !doc.piece_file.is_empty() {
            let rel = Path::new(&doc.piece_file);
            if rel.is_absolute() || doc.piece_file.contains("..") {
                d.audit("import_piece_refusee", &doc.doc_id, "Chemin de pièce non autorisé.");
            } else {
                let path = csv_path.parent().unwrap_or(Path::new(".")).join(rel);
                if let Ok(bytes) = fs::read(&path) {
                    if let Ok(mut p) = store.copy_document(&d.id, &doc.piece_file, &bytes) {
                        p.id = d.next_id("P");
                        p.statut = "classee".into();
                        p.source = format!("Gestion Plus {}", doc.doc_id);
                        p.ecritures.push(entry_id.clone());
                        d.pieces.push(p);
                    }
                }
            }
        }
        d.imports.push(ImportBatch {
            key: key.clone(),
            source: doc.source.clone(),
            doc_type: doc.doc_type.clone(),
            doc_id: doc.doc_id.clone(),
            revision: doc.revision,
            hash: doc.hash.clone(),
            ecriture: entry_id.clone(),
            statut: "importe".into(),
            imported_at: now_iso(),
            message: "Brouillon créé ; validation par un rôle habilité requise.".into(),
        });
        d.audit(
            "import_gestion_plus",
            &format!("{} {}", doc.doc_type, doc.doc_id),
            &format!("Révision {} importée en brouillon ({})", doc.revision, fmt_money(doc.total_debit())),
        );
        rep.new_entries += 1;
        rep.rows.push(ImportRow {
            doc_type: doc.doc_type.clone(),
            doc_id: doc.doc_id.clone(),
            label: doc.label.clone(),
            date: date.fr(),
            total: doc.total_debit(),
            status: "importé".into(),
            message: "Brouillon à contrôler puis valider.".into(),
            entry: entry_id,
        });
    }
    rep.debit = rep.rows.iter().filter(|r| r.status == "importé").map(|r| r.total).sum();
    rep.credit = rep.debit;
    Ok(rep)
}

// ------------------------------------------------------------- bank import

#[derive(Clone, Debug)]
pub struct BankMapping {
    pub sep: char,
    pub has_header: bool,
    pub date_col: usize,
    pub label_col: usize,
    pub ref_col: Option<usize>,
    pub debit_col: Option<usize>,
    pub credit_col: Option<usize>,
    pub amount_col: Option<usize>,
}

impl Default for BankMapping {
    fn default() -> Self {
        Self {
            sep: ';',
            has_header: true,
            date_col: 0,
            label_col: 2,
            ref_col: Some(3),
            debit_col: Some(4),
            credit_col: Some(5),
            amount_col: None,
        }
    }
}

impl BankMapping {
    pub fn auto(text: &str) -> Self {
        let first = text.lines().next().unwrap_or("");
        let sep = if first.contains(';') {
            ';'
        } else if first.contains('\t') {
            '\t'
        } else {
            ','
        };
        let rows = parse_csv(text, sep);
        let mut m = Self {
            sep,
            has_header: false,
            ..Default::default()
        };
        if let Some(h) = rows.first() {
            let lower: Vec<String> = h.iter().map(|x| x.to_lowercase()).collect();
            let find = |names: &[&str]| lower.iter().position(|x| names.iter().any(|n| x.contains(n)));
            if find(&["date"]).is_some()
                || find(&["libell", "libellé", "label", "description"]).is_some()
                || find(&["montant", "amount", "débit", "debit", "crédit", "credit"]).is_some()
            {
                m.has_header = true;
                m.date_col = find(&["date"]).unwrap_or(0);
                m.label_col = find(&["libell", "libellé", "label", "description"]).unwrap_or(2);
                m.ref_col = find(&["ref", "réf", "reference"]);
                m.debit_col = find(&["débit", "debit"]);
                m.credit_col = find(&["crédit", "credit"]);
                m.amount_col = find(&["montant", "amount"]);
            }
        }
        m
    }
}

#[derive(Clone, Debug, Default)]
pub struct BankImportReport {
    pub releve: String,
    pub imported: usize,
    pub duplicates: usize,
    pub rejected: usize,
    pub errors: Vec<String>,
    pub solde_calcule: Cents,
    pub solde_final: Cents,
    pub ecart: Cents,
}

pub fn import_bank_csv(
    store: &Store,
    d: &mut Dossier,
    compte: &str,
    iban: &str,
    text: &str,
    file_name: &str,
    mapping: &BankMapping,
    solde_initial: Cents,
    solde_final: Cents,
    debut: Date,
    fin: Date,
) -> BankImportReport {
    let mut rep = BankImportReport {
        solde_final,
        ..Default::default()
    };
    let rows = parse_csv(text, mapping.sep);
    if rows.is_empty() {
        rep.errors.push("Relevé vide.".into());
        return rep;
    }
    let sha = sha256_hex(text.as_bytes());
    if d.releves.iter().any(|r| r.sha == sha) {
        rep.duplicates = rows.len().saturating_sub(if mapping.has_header { 1 } else { 0 });
        rep.errors.push("Ce relevé a déjà été importé (empreinte identique) : aucun doublon créé.".into());
        return rep;
    }
    let _ = store.copy_document(&d.id, file_name, text.as_bytes());
    let releve_id = d.next_id("R");
    let mut ops: Vec<Operation> = Vec::new();
    let data: Vec<&Vec<String>> = if mapping.has_header {
        rows.iter().skip(1).collect()
    } else {
        rows.iter().collect()
    };
    let mut seen: BTreeMap<String, usize> = BTreeMap::new();
    for row in data {
        let date = Date::parse(row.get(mapping.date_col).map(|x| x.as_str()).unwrap_or(""));
        let date = match date {
            Some(x) => x,
            None => {
                rep.rejected += 1;
                rep.errors.push(format!("Ligne ignorée, date illisible : {}", row.join(" | ")));
                continue;
            }
        };
        let label = row.get(mapping.label_col).cloned().unwrap_or_default();
        let reference = mapping
            .ref_col
            .and_then(|c| row.get(c))
            .cloned()
            .unwrap_or_default();
        let montant = if let Some(c) = mapping.amount_col {
            parse_money(row.get(c).map(|x| x.as_str()).unwrap_or("")).unwrap_or(0)
        } else {
            let debit = mapping
                .debit_col
                .and_then(|c| row.get(c))
                .and_then(|x| parse_money(x))
                .unwrap_or(0)
                .abs();
            let credit = mapping
                .credit_col
                .and_then(|c| row.get(c))
                .and_then(|x| parse_money(x))
                .unwrap_or(0)
                .abs();
            credit - debit
        };
        if montant == 0 {
            rep.rejected += 1;
            rep.errors.push(format!("Ligne ignorée, montant nul : {label}"));
            continue;
        }
        let sig = format!("{}|{}|{}|{}", date.iso(), montant, label.trim(), reference.trim());
        let occurrence = seen.entry(sig.clone()).or_insert(0);
        *occurrence += 1;
        let existing = d
            .operations
            .iter()
            .filter(|o| o.date_op == date && o.montant == montant && o.libelle.trim() == label.trim() && o.reference.trim() == reference.trim())
            .count();
        if existing >= *occurrence {
            rep.duplicates += 1;
            continue;
        }
        ops.push(Operation {
            id: d.next_id("O"),
            releve: releve_id.clone(),
            date_op: date,
            date_valeur: date,
            libelle: label,
            reference,
            montant,
            pointage_ligne: String::new(),
            rapproche: String::new(),
            kind: if montant < 0 { "frais" } else { "normal" }.into(),
        });
    }
    if ops.is_empty() {
        rep.errors.push("Aucune opération nouvelle à importer.".into());
        return rep;
    }
    rep.solde_calcule = solde_initial + ops.iter().map(|o| o.montant).sum::<Cents>();
    rep.ecart = rep.solde_calcule - solde_final;
    rep.imported = ops.len();
    d.releves.push(Releve {
        id: releve_id.clone(),
        compte: compte.into(),
        iban: iban.into(),
        debut,
        fin,
        solde_initial,
        solde_final,
        fichier: file_name.into(),
        sha,
        importe_le: now_iso(),
        origine: "import CSV".into(),
    });
    d.operations.extend(ops);
    d.audit(
        "import_releve",
        &releve_id,
        &format!("{} opération(s) importée(s), {} doublon(s) écarté(s), écart {}", rep.imported, rep.duplicates, fmt_money(rep.ecart)),
    );
    rep.releve = releve_id;
    rep
}

pub fn bank_csv_template() -> String {
    "date;valeur;libelle;reference;debit;credit\n05/02/2025;05/02/2025;VIR CLINIQUE DES TILLEULS;VIR-GP0042;;700,00\n28/02/2025;28/02/2025;FRAIS DE TENUE DE COMPTE;FRAIS0225;20,00;\n".into()
}
