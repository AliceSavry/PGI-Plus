//! Import d'un dossier complet depuis Gestion Plus.
//!
//! Le paquet est un fichier texte versionné, lisible et local : une entête
//! `#GESTIONPLUS-DOSSIER 1`, puis des sections `[meta]`, `[entite]`,
//! `[journaux]`, `[comptes]`, `[tiers]`, `[banques]`, `[axes]`, `[sections]`,
//! `[projets]`, `[modules]`, `[utilisateurs]` et, en option, `[soldes]`.
//!
//! L'import crée toujours un dossier Compta Plus **techniquement distinct**.
//! Il ne fusionne jamais deux organismes ou deux exercices. Un même paquet
//! n'est importé qu'une fois ; toute révision différente est signalée et une
//! copie isolée supplémentaire exige une confirmation explicite.

use crate::platform_fs::VirtualPath;

use crate::model::*;
use crate::store::{GpDossierImport, Store};
use crate::util::*;
use std::collections::{BTreeMap, BTreeSet};
use crate::platform_fs as fs;
use std::path::Path;

pub const GP_DOSSIER_CONTRACT: &str = "GESTIONPLUS-COMPTA-DOSSIER-V1";
pub const GP_DOSSIER_HEADER: &str = "#GESTIONPLUS-DOSSIER 1";

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ExampleKind {
    Aes,
    Association,
}

impl ExampleKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::Aes => "AES — dossier entreprise",
            Self::Association => "Association Culture & Solidarité",
        }
    }
    pub fn file_name(self) -> &'static str {
        match self {
            Self::Aes => "gestionplus-aes-2025.gpdossier",
            Self::Association => "gestionplus-association-2025.gpdossier",
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct GpModule {
    pub code: String,
    pub libelle: String,
    pub actif: bool,
}

#[derive(Clone, Debug, Default)]
pub struct GpSolde {
    pub compte: String,
    pub tiers_code: String,
    pub libelle: String,
    pub debit: Cents,
    pub credit: Cents,
    pub echeance: Option<Date>,
}

#[derive(Clone, Debug, Default)]
pub struct GpDossierMeta {
    pub contract: String,
    pub package_id: String,
    pub revision: i64,
    pub generated_at: String,
    pub source: String,
    pub mode: String,
}

#[derive(Clone, Debug, Default)]
pub struct GpDossierEntity {
    pub nom: String,
    pub forme: String,
    pub siren: String,
    pub siret: String,
    pub adresse: String,
    pub ville: String,
    pub ape: String,
    pub profil: TypeDossier,
    pub profil_code: String,
    pub devise: String,
    pub exercice: String,
    pub debut: Option<Date>,
    pub fin: Option<Date>,
    pub regime_tva: RegimeTva,
    pub periodicite: Periodicite,
    pub plan_version: String,
    pub tva_regles_version: String,
    pub note: String,
}

#[derive(Clone, Debug)]
pub struct GpDossierPackage {
    pub meta: GpDossierMeta,
    pub entity: GpDossierEntity,
    pub modules: Vec<GpModule>,
    pub users: Vec<User>,
    pub journaux: Vec<Journal>,
    pub comptes: Vec<Compte>,
    pub tiers: Vec<Tiers>,
    pub banques: Vec<Banque>,
    pub axes: Vec<Axe>,
    pub sections: Vec<Section>,
    pub projets: Vec<Projet>,
    pub soldes: Vec<GpSolde>,
    pub file_name: String,
    pub hash: String,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
}

impl Default for GpDossierPackage {
    fn default() -> Self {
        Self {
            meta: GpDossierMeta::default(),
            entity: GpDossierEntity {
                devise: "EUR".into(),
                profil_code: "entreprise".into(),
                plan_version: "PCG 2025".into(),
                tva_regles_version: "TVA-2026.1".into(),
                ..Default::default()
            },
            modules: Vec::new(),
            users: Vec::new(),
            journaux: Vec::new(),
            comptes: Vec::new(),
            tiers: Vec::new(),
            banques: Vec::new(),
            axes: Vec::new(),
            sections: Vec::new(),
            projets: Vec::new(),
            soldes: Vec::new(),
            file_name: String::new(),
            hash: String::new(),
            errors: Vec::new(),
            warnings: Vec::new(),
        }
    }
}

impl GpDossierPackage {
    pub fn total_debit(&self) -> Cents {
        self.soldes.iter().map(|x| x.debit).sum()
    }
    pub fn total_credit(&self) -> Cents {
        self.soldes.iter().map(|x| x.credit).sum()
    }
    pub fn identity_key(&self) -> String {
        format!(
            "{}|{}|{}",
            digits(&self.entity.siren),
            self.entity.exercice.trim(),
            self.entity.profil.code()
        )
    }
    pub fn active_modules(&self) -> usize {
        self.modules.iter().filter(|m| m.actif).count()
    }
}

// ------------------------------------------------------------------ choices

#[derive(Clone, Debug)]
pub struct GpImportChoices {
    pub identite: bool,
    pub journaux: bool,
    pub comptes: bool,
    pub tiers: bool,
    pub banques: bool,
    /// Le régime, la périodicité et la version des règles de TVA font partie
    /// de l'identité du dossier : ils sont toujours repris, jamais décochés.
    pub tva: bool,
    pub analytique: bool,
    pub utilisateurs: bool,
    pub modules: bool,
    pub soldes: bool,
}

impl Default for GpImportChoices {
    fn default() -> Self {
        Self {
            identite: true,
            journaux: true,
            comptes: true,
            tiers: true,
            banques: true,
            tva: true,
            analytique: true,
            utilisateurs: true,
            modules: true,
            soldes: true,
        }
    }
}

impl GpImportChoices {
    pub fn labels(&self) -> Vec<&'static str> {
        let mut out = Vec::new();
        if self.identite {
            out.push("identité");
        }
        if self.journaux {
            out.push("journaux");
        }
        if self.comptes {
            out.push("plan comptable");
        }
        if self.tiers {
            out.push("tiers");
        }
        if self.banques {
            out.push("banques");
        }
        if self.tva {
            out.push("TVA");
        }
        if self.analytique {
            out.push("analytique");
        }
        if self.utilisateurs {
            out.push("utilisateurs");
        }
        if self.modules {
            out.push("modules");
        }
        if self.soldes {
            out.push("soldes d'ouverture");
        }
        out
    }
}

#[derive(Clone, Debug, Default)]
pub struct GpCheck {
    pub label: String,
    pub ok: bool,
    pub detail: String,
    pub blocking: bool,
}

#[derive(Clone, Debug, Default)]
pub struct GpDossierPreview {
    pub status: String,
    pub message: String,
    pub existing_dossier: String,
    pub same_identity_dossier: String,
    pub package_id: String,
    pub revision: i64,
    pub entity_name: String,
    pub exercise: String,
    pub period: String,
    pub profile: String,
    pub currency: String,
    pub vat: String,
    pub generated_at: String,
    pub source: String,
    pub counts: Vec<(String, usize)>,
    pub modules: Vec<String>,
    pub checks: Vec<GpCheck>,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
    pub solde_debit: Cents,
    pub solde_credit: Cents,
    pub balance_ok: bool,
    pub can_import: bool,
    pub needs_copy: bool,
    pub already_imported: bool,
    pub revision_conflict: bool,
}

#[derive(Clone, Debug, Default)]
pub struct GpImportOutcome {
    pub dossier_id: String,
    pub nom: String,
    pub entry: String,
    pub counts: Vec<(String, usize)>,
    pub message: String,
}

// ------------------------------------------------------------------- parsing

#[derive(Clone, Debug, Default)]
struct RawSection {
    headers: Vec<String>,
    rows: Vec<Vec<String>>,
}

fn clean_text(s: &str) -> String {
    s.replace("\r\n", "\n").replace('\r', "\n").trim_start_matches('\u{feff}').to_string()
}

fn section_separator(first: &str) -> char {
    let tabs = first.matches('\t').count();
    let semis = first.matches(';').count();
    if tabs >= semis {
        '\t'
    } else {
        ';'
    }
}

fn parse_sections(text: &str) -> Result<BTreeMap<String, RawSection>, String> {
    let text = clean_text(text);
    let first = text.lines().next().unwrap_or("").trim();
    if !first.starts_with("#GESTIONPLUS-DOSSIER") {
        return Err(format!(
            "Format non reconnu : le fichier doit commencer par « {GP_DOSSIER_HEADER} »."
        ));
    }
    let mut sections: BTreeMap<String, RawSection> = BTreeMap::new();
    let mut current: Option<String> = None;
    let mut pending: Vec<String> = Vec::new();
    let flush = |name: &str, lines: &mut Vec<String>, sections: &mut BTreeMap<String, RawSection>| {
        if lines.is_empty() {
            sections.entry(name.to_string()).or_default();
            return;
        }
        let sep = section_separator(&lines[0]);
        let headers = parse_csv(&lines[0], sep).into_iter().next().unwrap_or_default();
        let mut rows = Vec::new();
        for line in lines.iter().skip(1) {
            if line.trim().is_empty() || line.trim_start().starts_with('#') {
                continue;
            }
            let mut row = parse_csv(line, sep).into_iter().next().unwrap_or_default();
            while row.len() < headers.len() {
                row.push(String::new());
            }
            row.truncate(headers.len());
            rows.push(row);
        }
        sections.insert(name.to_string(), RawSection { headers, rows });
    };
    for line in text.lines().skip(1) {
        let t = line.trim();
        if t.is_empty() || t.starts_with('#') {
            continue;
        }
        if t.starts_with('[') && t.ends_with(']') {
            if let Some(name) = current.take() {
                flush(&name, &mut pending, &mut sections);
                pending.clear();
            }
            current = Some(t[1..t.len() - 1].trim().to_lowercase());
        } else if current.is_some() {
            pending.push(line.to_string());
        }
    }
    if let Some(name) = current.take() {
        flush(&name, &mut pending, &mut sections);
    }
    Ok(sections)
}

fn field<'a>(sec: &'a RawSection, row: &'a [String], name: &str) -> &'a str {
    sec.headers
        .iter()
        .position(|h| h.trim().eq_ignore_ascii_case(name))
        .and_then(|i| row.get(i))
        .map(|x| x.as_str())
        .unwrap_or("")
        .trim()
}

fn has_header(sec: &RawSection, name: &str) -> bool {
    sec.headers.iter().any(|h| h.trim().eq_ignore_ascii_case(name))
}

fn require_headers(sec: &RawSection, section: &str, names: &[&str], errors: &mut Vec<String>) {
    for n in names {
        if !has_header(sec, n) {
            errors.push(format!("Section [{section}] : colonne obligatoire « {n} » absente."));
        }
    }
}

fn kv_map(sec: &RawSection) -> BTreeMap<String, String> {
    let mut out = BTreeMap::new();
    for row in &sec.rows {
        if row.len() >= 2 && !row[0].trim().is_empty() {
            out.insert(row[0].trim().to_lowercase(), row[1].trim().to_string());
        }
    }
    out
}

fn num_field(sec: &RawSection, row: &[String], name: &str) -> i64 {
    field(sec, row, name).parse().unwrap_or(0)
}

fn bool_field(sec: &RawSection, row: &[String], name: &str) -> bool {
    matches!(
        field(sec, row, name).to_lowercase().as_str(),
        "1" | "true" | "oui" | "yes" | "actif" | "active"
    )
}

fn required_kv(map: &BTreeMap<String, String>, key: &str, label: &str, errors: &mut Vec<String>) -> String {
    let v = map.get(key).cloned().unwrap_or_default();
    if v.trim().is_empty() {
        errors.push(format!("Identité : « {label} » est obligatoire."));
    }
    v
}

/// Lit un paquet de dossier Gestion Plus. Les erreurs de structure sont
/// renvoyées dans `errors` pour que l'aperçu les montre toutes, au lieu de
/// s'arrêter à la première ligne fautive.
pub fn parse_gp_dossier(text: &str, file_name: &str) -> Result<GpDossierPackage, String> {
    let sections = parse_sections(text)?;
    let mut p = GpDossierPackage::default();
    p.file_name = file_name.into();

    if let Some(meta) = sections.get("meta") {
        let m = kv_map(meta);
        p.meta.contract = m.get("contract").or_else(|| m.get("contrat")).cloned().unwrap_or_default();
        p.meta.package_id = m
            .get("package_id")
            .or_else(|| m.get("identifiant_paquet"))
            .or_else(|| m.get("dossier_id"))
            .cloned()
            .unwrap_or_default();
        p.meta.revision = m
            .get("revision")
            .and_then(|x| x.parse().ok())
            .unwrap_or(0);
        p.meta.generated_at = m.get("generated_at").or_else(|| m.get("genere_le")).cloned().unwrap_or_default();
        p.meta.source = m.get("source").cloned().unwrap_or_else(|| "Gestion Plus".into());
        p.meta.mode = m.get("mode").cloned().unwrap_or_else(|| "creation".into());
    } else {
        p.errors.push("Section [meta] absente.".into());
    }

    if let Some(entite) = sections.get("entite") {
        let m = kv_map(entite);
        p.entity.nom = required_kv(&m, "raison_sociale", "raison sociale", &mut p.errors);
        p.entity.forme = m.get("forme").cloned().unwrap_or_default();
        p.entity.siren = digits(m.get("siren").map(|x| x.as_str()).unwrap_or(""));
        p.entity.siret = digits(m.get("siret").map(|x| x.as_str()).unwrap_or(""));
        p.entity.adresse = m.get("adresse").cloned().unwrap_or_default();
        p.entity.ville = m.get("ville").cloned().unwrap_or_default();
        p.entity.ape = m.get("ape").cloned().unwrap_or_default();
        p.entity.profil_code = m.get("profil").cloned().unwrap_or_else(|| "entreprise".into()).to_lowercase();
        p.entity.profil = TypeDossier::from_code(&p.entity.profil_code);
        p.entity.devise = m.get("devise").cloned().unwrap_or_else(|| "EUR".into()).to_uppercase();
        p.entity.exercice = required_kv(&m, "exercice", "libellé d'exercice", &mut p.errors);
        p.entity.debut = Date::parse(&required_kv(&m, "debut", "date de début", &mut p.errors));
        p.entity.fin = Date::parse(&required_kv(&m, "fin", "date de fin", &mut p.errors));
        p.entity.regime_tva = RegimeTva::from_code(&m.get("regime_tva").cloned().unwrap_or_else(|| "encaissement".into()));
        p.entity.periodicite = Periodicite::from_code(&m.get("periodicite").cloned().unwrap_or_else(|| "mensuelle".into()));
        p.entity.plan_version = m.get("plan_version").cloned().unwrap_or_else(|| {
            if p.entity.profil == TypeDossier::Association {
                "ANC 2018-06".into()
            } else {
                "PCG 2025".into()
            }
        });
        p.entity.tva_regles_version = m
            .get("tva_regles_version")
            .cloned()
            .unwrap_or_else(|| "TVA-2026.1".into());
        p.entity.note = m.get("note").cloned().unwrap_or_default();
    } else {
        p.errors.push("Section [entite] absente : impossible de créer un dossier sans identité.".into());
    }

    if let Some(sec) = sections.get("modules") {
        if !sec.rows.is_empty() {
            require_headers(sec, "modules", &["code", "libelle", "actif"], &mut p.errors);
        }
        for (i, row) in sec.rows.iter().enumerate() {
            let code = field(sec, row, "code").to_string();
            if code.is_empty() {
                p.errors.push(format!("Modules ligne {} : code vide.", i + 1));
                continue;
            }
            p.modules.push(GpModule {
                code,
                libelle: field(sec, row, "libelle").to_string(),
                actif: bool_field(sec, row, "actif"),
            });
        }
    }

    if let Some(sec) = sections.get("utilisateurs") {
        require_headers(sec, "utilisateurs", &["nom", "role"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let nom = field(sec, row, "nom").to_string();
            if nom.is_empty() {
                p.errors.push(format!("Utilisateurs ligne {} : nom vide.", i + 1));
                continue;
            }
            let role_raw = field(sec, row, "role").to_lowercase();
            if !["admin", "saisie", "validation", "lecture"].contains(&role_raw.as_str()) {
                p.errors.push(format!("Utilisateurs ligne {} : rôle « {} » inconnu.", i + 1, field(sec, row, "role")));
            }
            p.users.push(User {
                id: format!("u{}", i + 1),
                nom,
                role: Role::from_code(&role_raw),
            });
        }
    }

    if let Some(sec) = sections.get("journaux") {
        require_headers(
            sec,
            "journaux",
            &["code", "libelle", "type", "actif", "contrepartie", "numerotation"],
            &mut p.errors,
        );
        for (i, row) in sec.rows.iter().enumerate() {
            let code = field(sec, row, "code").to_string();
            let type_raw = field(sec, row, "type").to_lowercase();
            if code.is_empty() {
                p.errors.push(format!("Journaux ligne {} : code vide.", i + 1));
                continue;
            }
            if !["vente", "achat", "banque", "caisse", "od", "an"].contains(&type_raw.as_str()) {
                p.errors.push(format!(
                    "Journaux ligne {} : type « {} » inconnu (vente, achat, banque, caisse, od, an).",
                    i + 1,
                    field(sec, row, "type")
                ));
                continue;
            }
            p.journaux.push(Journal {
                code,
                libelle: field(sec, row, "libelle").to_string(),
                type_journal: TypeJournal::from_code(&type_raw),
                actif: bool_field(sec, row, "actif"),
                compte_contrepartie: digits_account(field(sec, row, "contrepartie")),
                numerotation: NumerotationJournal::from_code(&field(sec, row, "numerotation").to_lowercase()),
            });
        }
    }

    if let Some(sec) = sections.get("comptes") {
        require_headers(
            sec,
            "comptes",
            &["num", "libelle", "classe", "collectif", "lettrable", "analytique", "actif"],
            &mut p.errors,
        );
        for (i, row) in sec.rows.iter().enumerate() {
            let num = digits_account(field(sec, row, "num"));
            if num.is_empty() {
                p.errors.push(format!("Comptes ligne {} : numéro vide.", i + 1));
                continue;
            }
            let classe = num_field(sec, row, "classe");
            let classe = if (1..=9).contains(&classe) {
                classe as u8
            } else {
                num.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0) as u8
            };
            if !(1..=9).contains(&classe) {
                p.errors.push(format!("Comptes ligne {} : classe invalide.", i + 1));
            }
            p.comptes.push(Compte {
                num,
                libelle: field(sec, row, "libelle").to_string(),
                classe,
                collectif: bool_field(sec, row, "collectif"),
                lettrable: bool_field(sec, row, "lettrable"),
                analytique: bool_field(sec, row, "analytique"),
                actif: bool_field(sec, row, "actif"),
                plan_version: {
                    let v = field(sec, row, "plan_version");
                    if v.is_empty() {
                        p.entity.plan_version.clone()
                    } else {
                        v.to_string()
                    }
                },
            });
        }
    }

    if let Some(sec) = sections.get("tiers") {
        require_headers(sec, "tiers", &["id", "code", "nom", "type", "compte", "actif"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let id = field(sec, row, "id").to_string();
            let code = field(sec, row, "code").to_string();
            if id.is_empty() || code.is_empty() {
                p.errors.push(format!("Tiers ligne {} : identifiant ou code vide.", i + 1));
                continue;
            }
            p.tiers.push(Tiers {
                id,
                code,
                nom: field(sec, row, "nom").to_string(),
                type_tiers: field(sec, row, "type").to_lowercase(),
                compte: digits_account(field(sec, row, "compte")),
                email: field(sec, row, "email").to_string(),
                actif: bool_field(sec, row, "actif"),
                siret: digits(field(sec, row, "siret")),
                compte_charge: digits_account(field(sec, row, "compte_charge")),
                tva_rate: field(sec, row, "tva_rate").parse().unwrap_or(0),
            });
        }
    }

    if let Some(sec) = sections.get("banques") {
        require_headers(sec, "banques", &["id", "nom", "iban", "compte", "actif"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let id = field(sec, row, "id").to_string();
            if id.is_empty() {
                p.errors.push(format!("Banques ligne {} : identifiant vide.", i + 1));
                continue;
            }
            p.banques.push(Banque {
                id,
                nom: field(sec, row, "nom").to_string(),
                iban: field(sec, row, "iban").to_string(),
                compte: digits_account(field(sec, row, "compte")),
                actif: bool_field(sec, row, "actif"),
            });
        }
    }

    if let Some(sec) = sections.get("axes") {
        require_headers(sec, "axes", &["id", "libelle", "obligatoire", "comptes"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let id = field(sec, row, "id").to_string();
            if id.is_empty() {
                p.errors.push(format!("Axes ligne {} : identifiant vide.", i + 1));
                continue;
            }
            p.axes.push(Axe {
                id,
                libelle: field(sec, row, "libelle").to_string(),
                obligatoire: bool_field(sec, row, "obligatoire"),
                comptes: field(sec, row, "comptes")
                    .split(';')
                    .map(|x| x.trim().to_string())
                    .filter(|x| !x.is_empty())
                    .collect(),
            });
        }
    }

    if let Some(sec) = sections.get("sections") {
        require_headers(sec, "sections", &["axe", "id", "libelle", "projet", "actif"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let axe = field(sec, row, "axe").to_string();
            let id = field(sec, row, "id").to_string();
            if axe.is_empty() || id.is_empty() {
                p.errors.push(format!("Sections ligne {} : axe ou identifiant vide.", i + 1));
                continue;
            }
            p.sections.push(Section {
                axe,
                id,
                libelle: field(sec, row, "libelle").to_string(),
                projet: field(sec, row, "projet").to_string(),
                actif: bool_field(sec, row, "actif"),
            });
        }
    }

    if let Some(sec) = sections.get("projets") {
        require_headers(sec, "projets", &["code", "nom", "statut"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let code = field(sec, row, "code").to_string();
            if code.is_empty() {
                p.errors.push(format!("Projets ligne {} : code vide.", i + 1));
                continue;
            }
            p.projets.push(Projet {
                code,
                nom: field(sec, row, "nom").to_string(),
                statut: {
                    let v = field(sec, row, "statut");
                    if v.is_empty() { "actif".into() } else { v.to_lowercase() }
                },
            });
        }
    }

    if let Some(sec) = sections.get("soldes") {
        require_headers(sec, "soldes", &["compte", "tiers", "libelle", "debit", "credit", "echeance"], &mut p.errors);
        for (i, row) in sec.rows.iter().enumerate() {
            let compte = digits_account(field(sec, row, "compte"));
            if compte.is_empty() {
                p.errors.push(format!("Soldes ligne {} : compte vide.", i + 1));
                continue;
            }
            let debit = parse_money(field(sec, row, "debit"));
            let credit = parse_money(field(sec, row, "credit"));
            if debit.is_none() && !field(sec, row, "debit").trim().is_empty() {
                p.errors.push(format!("Soldes ligne {} : débit « {} » invalide.", i + 1, field(sec, row, "debit")));
            }
            if credit.is_none() && !field(sec, row, "credit").trim().is_empty() {
                p.errors.push(format!("Soldes ligne {} : crédit « {} » invalide.", i + 1, field(sec, row, "credit")));
            }
            p.soldes.push(GpSolde {
                compte,
                tiers_code: field(sec, row, "tiers").to_string(),
                libelle: field(sec, row, "libelle").to_string(),
                debit: debit.unwrap_or(0),
                credit: credit.unwrap_or(0),
                echeance: Date::parse(field(sec, row, "echeance")),
            });
        }
    }

    p.hash = sha256_hex(clean_text(text).trim_end().as_bytes());
    validate_structure(&mut p);
    Ok(p)
}

fn validate_structure(p: &mut GpDossierPackage) {
    if p.meta.contract.is_empty() {
        p.errors.push("Contrat d'échange absent de [meta].".into());
    } else if p.meta.contract != GP_DOSSIER_CONTRACT {
        p.errors.push(format!(
            "Contrat « {} » non pris en charge ; cette version lit {GP_DOSSIER_CONTRACT}.",
            p.meta.contract
        ));
    }
    if p.meta.package_id.trim().is_empty() {
        p.errors.push("Identifiant de paquet (package_id) obligatoire.".into());
    }
    if p.meta.revision <= 0 {
        p.errors.push("Révision absente ou invalide : elle doit être un entier positif.".into());
    }
    if p.meta.mode != "creation" && !p.meta.mode.is_empty() {
        p.errors.push(format!(
            "Mode « {} » non pris en charge : exportez un dossier complet en mode creation ; aucune mise à jour en place.",
            p.meta.mode
        ));
    }
    if !["entreprise", "association", "education"].contains(&p.entity.profil_code.as_str()) {
        p.errors.push(format!("Profil « {} » inconnu (entreprise, association, education).", p.entity.profil_code));
    }
    if p.entity.devise != "EUR" {
        p.errors.push(format!("Devise « {} » non prise en charge en V1 : la tenue est en EUR.", p.entity.devise));
    }
    if let (Some(a), Some(b)) = (p.entity.debut, p.entity.fin) {
        if a > b {
            p.errors.push("Dates d'exercice incohérentes : le début est après la fin.".into());
        }
    } else if !p.entity.exercice.is_empty() {
        p.errors.push("Dates d'exercice illisibles : utilisez AAAA-MM-JJ.".into());
    }
    if !p.entity.siren.is_empty() && p.entity.siren.len() != 9 {
        p.errors.push(format!("SIREN « {} » : 9 chiffres attendus.", p.entity.siren));
    }
    if !p.entity.siret.is_empty() && p.entity.siret.len() != 14 {
        p.warnings.push(format!("SIRET « {} » : 14 chiffres attendus, valeur conservée pour contrôle.", p.entity.siret));
    }
    let mut jset = BTreeSet::new();
    for j in &p.journaux {
        if !jset.insert(j.code.to_uppercase()) {
            p.errors.push(format!("Journal {} en double dans le paquet.", j.code));
        }
    }
    let mut cset = BTreeSet::new();
    for c in &p.comptes {
        if !cset.insert(c.num.clone()) {
            p.errors.push(format!("Compte {} en double dans le plan.", c.num));
        }
        // Contrôles EBP du numéro de compte général (AccountEntity.CheckGeneralAccountNumber).
        let check = ebp_check_general_account_number(&c.num);
        for e in check.errors {
            p.errors.push(format!("Compte {} : {e}", c.num));
        }
        for w in check.warnings {
            p.warnings.push(format!("Compte {} : {w}", c.num));
        }
    }
    let mut tset = BTreeSet::new();
    let mut tcodes = BTreeSet::new();
    for t in &p.tiers {
        if !tset.insert(t.id.clone()) {
            p.errors.push(format!("Identifiant de tiers {} en double.", t.id));
        }
        if !tcodes.insert(t.code.to_uppercase()) {
            p.errors.push(format!("Code de tiers {} en double.", t.code));
        }
    }
    let mut bset = BTreeSet::new();
    for b in &p.banques {
        if !bset.insert(b.id.clone()) {
            p.errors.push(format!("Identifiant de banque {} en double.", b.id));
        }
    }
    let axe_ids: BTreeSet<String> = p.axes.iter().map(|a| a.id.clone()).collect();
    let mut sec_ids = BTreeSet::new();
    for s in &p.sections {
        if !axe_ids.contains(&s.axe) {
            p.errors.push(format!("Section {} : axe {} inconnu.", s.id, s.axe));
        }
        if !sec_ids.insert((s.axe.clone(), s.id.clone())) {
            p.errors.push(format!("Section {}/{} en double.", s.axe, s.id));
        }
    }
    let projets: BTreeSet<String> = p.projets.iter().map(|p| p.code.clone()).collect();
    for s in &p.sections {
        if !s.projet.is_empty() && !projets.contains(&s.projet) {
            p.warnings.push(format!("Section {} : projet {} absent de la liste (à rattacher ensuite).", s.id, s.projet));
        }
    }
}

fn digits(s: &str) -> String {
    s.chars().filter(|c| c.is_ascii_digit()).collect()
}

fn digits_account(s: &str) -> String {
    s.trim()
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect::<String>()
        .to_uppercase()
}

// ---------------------------------------------------------------- analysis

fn plan_for_choices(p: &GpDossierPackage, choices: &GpImportChoices) -> Vec<Compte> {
    if choices.comptes && !p.comptes.is_empty() {
        return p.comptes.clone();
    }
    let mut tmp = Dossier::default();
    tmp.type_dossier = p.entity.profil;
    tmp.plan_version = p.entity.plan_version.clone();
    crate::demo::plan_comptable(&mut tmp);
    tmp.comptes
}

fn journals_for_choices(p: &GpDossierPackage, choices: &GpImportChoices) -> Vec<Journal> {
    if choices.journaux && !p.journaux.is_empty() {
        return p.journaux.clone();
    }
    let mut tmp = Dossier::default();
    tmp.type_dossier = p.entity.profil;
    crate::demo::journaux_standard(&mut tmp);
    tmp.journaux
}

fn check_sirens(store: &Store, p: &GpDossierPackage) -> Option<String> {
    let siren = digits(&p.entity.siren);
    if siren.is_empty() {
        return None;
    }
    for r in &store.registry {
        if let Ok(d) = store.load_dossier(&r.id) {
            if !digits(&d.siren).is_empty() && digits(&d.siren) == siren && d.exercice_courant == p.entity.exercice {
                return Some(d.id);
            }
        }
    }
    None
}

pub fn analyse(
    store: &Store,
    p: &GpDossierPackage,
    choices: &GpImportChoices,
    allow_copy: bool,
) -> GpDossierPreview {
    let mut out = GpDossierPreview {
        package_id: p.meta.package_id.clone(),
        revision: p.meta.revision,
        entity_name: p.entity.nom.clone(),
        exercise: p.entity.exercice.clone(),
        period: match (p.entity.debut, p.entity.fin) {
            (Some(a), Some(b)) => format!("{} → {}", a.fr(), b.fr()),
            _ => "dates à corriger".into(),
        },
        profile: p.entity.profil.label().into(),
        currency: p.entity.devise.clone(),
        vat: format!("{} · {}", p.entity.regime_tva.label(), p.entity.periodicite.label()),
        generated_at: p.meta.generated_at.clone(),
        source: p.meta.source.clone(),
        solde_debit: p.total_debit(),
        solde_credit: p.total_credit(),
        balance_ok: p.total_debit() == p.total_credit(),
        errors: p.errors.clone(),
        warnings: p.warnings.clone(),
        ..Default::default()
    };
    out.counts = vec![
        ("Journaux".into(), p.journaux.len()),
        ("Comptes".into(), p.comptes.len()),
        ("Tiers".into(), p.tiers.len()),
        ("Banques".into(), p.banques.len()),
        ("Axes".into(), p.axes.len()),
        ("Sections".into(), p.sections.len()),
        ("Projets".into(), p.projets.len()),
        ("Utilisateurs".into(), p.users.len()),
        ("Modules".into(), p.modules.len()),
        ("Lignes de soldes".into(), p.soldes.len()),
    ];
    out.modules = p.modules.iter().map(|m| format!("{} ({})", m.libelle, if m.actif { "actif" } else { "inactif" })).collect();

    let existing = store.gp_dossier_import(&p.meta.package_id);
    if let Some(e) = &existing {
        let exists = store.dossier_dir(&e.dossier_id).file_exists();
        if e.hash == p.hash && e.revision == p.meta.revision && exists {
            out.already_imported = true;
            out.existing_dossier = e.dossier_id.clone();
            out.status = "déjà importé".into();
            out.message = format!(
                "Ce paquet (révision {}) a déjà été importé dans « {} » le {}. Aucune nouvelle écriture ne sera créée.",
                p.meta.revision,
                e.nom,
                &e.imported_at[..16.min(e.imported_at.len())]
            );
        } else {
            out.revision_conflict = true;
            out.existing_dossier = e.dossier_id.clone();
            out.status = "révision différente".into();
            out.message = if exists {
                format!(
                    "Le paquet {} existe déjà en révision {} (empreinte {}). La révision {} reçue n'écrase rien : choisissez une copie isolée ou analysez l'écart.",
                    p.meta.package_id,
                    e.revision,
                    &e.hash[..12.min(e.hash.len())],
                    p.meta.revision
                )
            } else {
                format!(
                    "Le journal d'import connaît ce paquet (révision {}) mais son dossier {} est absent. Une copie isolée peut être recréée explicitement.",
                    e.revision, e.dossier_id
                )
            };
        }
    }
    if out.existing_dossier.is_empty() {
        if let Some(id) = check_sirens(store, p) {
            out.same_identity_dossier = id.clone();
            if out.status.is_empty() {
                out.status = "dossier déjà présent".into();
                out.message = format!(
                    "Un dossier du même organisme (SIREN {}) et du même exercice {} existe déjà : {}. L'import ne fusionnera rien ; une copie technique isolée exige une confirmation.",
                    p.entity.siren, p.entity.exercice, id
                );
            }
            out.warnings.push(format!(
                "Dossier de même identité/exercice déjà présent : {}. Aucune fusion, aucune écriture ajoutée à ce dossier.",
                id
            ));
        }
    }

    // Contrôles structurels et de mapping.
    let plan = plan_for_choices(p, choices);
    let journals = journals_for_choices(p, choices);
    let account_nums: BTreeSet<String> = plan.iter().map(|c| c.num.clone()).collect();

    out.checks.push(GpCheck {
        label: "Contrat versionné".into(),
        ok: p.meta.contract == GP_DOSSIER_CONTRACT,
        detail: if p.meta.contract.is_empty() {
            "contrat absent".into()
        } else {
            p.meta.contract.clone()
        },
        blocking: true,
    });
    out.checks.push(GpCheck {
        label: "Identité et exercice verrouillés".into(),
        ok: !p.entity.nom.trim().is_empty()
            && !p.entity.exercice.trim().is_empty()
            && p.entity.debut.is_some()
            && p.entity.fin.is_some()
            && p.entity.debut <= p.entity.fin,
        detail: format!("{} · exercice {} · {}", p.entity.nom, p.entity.exercice, out.period),
        blocking: true,
    });
    out.checks.push(GpCheck {
        label: "Devise de tenue".into(),
        ok: p.entity.devise == "EUR",
        detail: p.entity.devise.clone(),
        blocking: true,
    });
    out.checks.push(GpCheck {
        label: "Profil pris en charge".into(),
        ok: ["entreprise", "association", "education"].contains(&p.entity.profil_code.as_str()),
        detail: p.entity.profil.label().into(),
        blocking: true,
    });
    out.checks.push(GpCheck {
        label: "Journaux repris".into(),
        ok: !journals.is_empty() && journals.iter().any(|j| j.actif),
        detail: format!("{} journal(aux), codes uniques", journals.len()),
        blocking: choices.journaux,
    });
    out.checks.push(GpCheck {
        label: "Plan de comptes repris".into(),
        ok: !plan.is_empty(),
        detail: format!("{} compte(s)", plan.len()),
        blocking: choices.comptes,
    });

    if choices.journaux {
        if p.journaux.is_empty() {
            out.errors.push("Aucun journal dans le paquet alors que la section Journaux est demandée.".into());
        }
        for j in &p.journaux {
            if !j.compte_contrepartie.is_empty() && !account_nums.contains(&j.compte_contrepartie) {
                out.errors.push(format!(
                    "Journal {} : compte de contrepartie {} absent du plan retenu.",
                    j.code, j.compte_contrepartie
                ));
            }
        }
    }
    if choices.comptes && p.comptes.is_empty() {
        out.errors.push("Aucun compte dans le paquet alors que le plan comptable est demandé.".into());
    }
    if choices.tiers {
        for t in &p.tiers {
            if !t.compte.is_empty() && !account_nums.contains(&t.compte) {
                out.errors.push(format!("Tiers {} : compte {} absent du plan retenu.", t.code, t.compte));
            }
            if !["client", "fournisseur", "autre"].contains(&t.type_tiers.as_str()) {
                out.warnings.push(format!("Tiers {} : type « {} » inhabituel.", t.code, t.type_tiers));
            }
        }
    }
    if choices.banques {
        for b in &p.banques {
            if !account_nums.contains(&b.compte) {
                out.errors.push(format!("Banque {} : compte {} absent du plan retenu.", b.nom, b.compte));
            }
            if !b.iban.trim().is_empty() && !iban_checksum_ok(&b.iban) {
                out.warnings.push(format!(
                    "Banque {} : IBAN non vérifié par la clé modulo 97 ; valeur conservée pour contrôle.",
                    b.nom
                ));
            }
        }
    }
    if choices.analytique {
        for s in &p.sections {
            if !p.axes.iter().any(|a| a.id == s.axe) {
                out.errors.push(format!("Section {} : axe {} inconnu.", s.id, s.axe));
            }
        }
    }
    if choices.soldes {
        if p.soldes.is_empty() {
            out.warnings.push("Aucune ligne de soldes d'ouverture : le dossier sera créé sans à-nouveaux.".into());
        }
        if p.total_debit() != p.total_credit() {
            out.errors.push(format!(
                "Soldes d'ouverture déséquilibrés : débit {} / crédit {}.",
                fmt_money(p.total_debit()),
                fmt_money(p.total_credit())
            ));
        }
        let mut seen = BTreeSet::new();
        for s in &p.soldes {
            if !account_nums.contains(&s.compte) {
                out.errors.push(format!("Solde : compte {} absent du plan retenu.", s.compte));
            }
            if !s.tiers_code.is_empty() && !p.tiers.iter().any(|t| t.code.eq_ignore_ascii_case(&s.tiers_code)) {
                out.errors.push(format!("Solde : tiers {} absent de la liste importée.", s.tiers_code));
            }
            if !seen.insert((s.compte.clone(), s.tiers_code.to_uppercase())) {
                out.errors.push(format!(
                    "Solde en double pour le compte {} / tiers {} : une seule ligne d'ouverture par auxiliaire.",
                    s.compte, s.tiers_code
                ));
            }
            if s.debit < 0 || s.credit < 0 {
                out.errors.push(format!("Solde {} : les montants doivent être positifs (débit ou crédit).", s.compte));
            }
        }
        out.checks.push(GpCheck {
            label: "Soldes d'ouverture équilibrés".into(),
            ok: out.balance_ok,
            detail: format!("{} / {} · {} ligne(s)", fmt_money(out.solde_debit), fmt_money(out.solde_credit), p.soldes.len()),
            blocking: true,
        });
    } else {
        out.checks.push(GpCheck {
            label: "Soldes d'ouverture".into(),
            ok: true,
            detail: "non repris (section décochée)".into(),
            blocking: false,
        });
    }
    if p.meta.mode != "creation" {
        out.errors.push("Seul le mode creation est accepté : pas de mise à jour en place d'un dossier existant.".into());
    }
    if p.errors.iter().any(|e| e.contains("double")) {
        out.errors.push("Identifiants en double : corrigez le paquet avant import.".into());
    }
    if out.already_imported {
        out.errors.push("Paquet déjà importé : aucune écriture ne sera recréée.".into());
    }
    if out.revision_conflict && !allow_copy {
        out.errors.push("Révision différente : cochez la copie isolée après analyse, ou ouvrez le dossier existant.".into());
    }
    if !out.same_identity_dossier.is_empty() && !allow_copy {
        out.errors.push(format!(
            "Un dossier {} / exercice {} existe déjà ({}). Cochez « créer une copie isolée » pour continuer sans fusion.",
            p.entity.nom, p.entity.exercice, out.same_identity_dossier
        ));
    }
    if out.errors.is_empty() {
        out.checks.push(GpCheck {
            label: "Aucune fusion, aucun écrasement".into(),
            ok: true,
            detail: "le dossier sera créé dans un répertoire technique neuf".into(),
            blocking: false,
        });
    }
    out.needs_copy = out.revision_conflict || !out.same_identity_dossier.is_empty();
    out.can_import = out.errors.is_empty() && !out.already_imported && (!out.needs_copy || allow_copy);
    if out.status.is_empty() {
        out.status = if out.can_import { "prêt à créer".into() } else { "à corriger".into() };
    }
    if out.message.is_empty() {
        out.message = if out.can_import {
            "Le dossier sera créé isolé, avec ses paramètres, puis audité.".into()
        } else if out.errors.is_empty() {
            "Vérifiez l'aperçu avant création.".into()
        } else {
            out.errors.first().cloned().unwrap_or_else(|| "Import impossible.".into())
        };
    }
    out
}

fn iban_checksum_ok(iban: &str) -> bool {
    let compact: String = iban.chars().filter(|c| c.is_ascii_alphanumeric()).collect::<String>().to_uppercase();
    if compact.len() < 5 || compact.len() > 34 {
        return false;
    }
    let rearranged = format!("{}{}", &compact[4..], &compact[..4]);
    let mut rem: u32 = 0;
    for c in rearranged.chars() {
        if let Some(d) = c.to_digit(10) {
            rem = (rem * 10 + d) % 97;
        } else if c.is_ascii_uppercase() {
            let v = c as u32 - 'A' as u32 + 10;
            rem = (rem * 100 + v) % 97;
        } else {
            return false;
        }
    }
    rem == 1
}

// ------------------------------------------------------------------- import

fn technical_id(store: &Store, p: &GpDossierPackage) -> String {
    let mut base = format!(
        "gp-{}-{}-r{}",
        slugify(&p.entity.nom),
        slugify(&p.entity.exercice),
        p.meta.revision.max(1)
    );
    if base.len() > 72 {
        base.truncate(72);
    }
    if base.is_empty() {
        base = "gp-dossier".into();
    }
    let mut id = base.clone();
    let mut n = 2;
    while store.registry.iter().any(|r| r.id == id) || store.dossier_dir(&id).file_exists() {
        id = format!("{base}-{n}");
        n += 1;
    }
    id
}

pub fn import_gp_dossier(
    store: &mut Store,
    p: &GpDossierPackage,
    choices: &GpImportChoices,
    allow_copy: bool,
) -> Result<GpImportOutcome, String> {
    let preview = analyse(store, p, choices, allow_copy);
    if !preview.can_import {
        return Err(preview
            .errors
            .first()
            .cloned()
            .unwrap_or_else(|| preview.message.clone()));
    }
    let mut d = Dossier::default();
    d.id = technical_id(store, p);
    d.nom = p.entity.nom.clone();
    d.forme = p.entity.forme.clone();
    d.siren = p.entity.siren.clone();
    d.siret = p.entity.siret.clone();
    d.adresse = p.entity.adresse.clone();
    d.ville = p.entity.ville.clone();
    d.ape = p.entity.ape.clone();
    d.type_dossier = p.entity.profil;
    d.devise = p.entity.devise.clone();
    d.regime_tva = p.entity.regime_tva;
    d.periodicite = p.entity.periodicite;
    d.plan_version = p.entity.plan_version.clone();
    d.tva_regles_version = p.entity.tva_regles_version.clone();
    d.note = if p.entity.note.trim().is_empty() {
        format!(
            "Dossier importé de Gestion Plus ({}), révision {}. Copie technique isolée : aucune fusion avec un dossier existant.",
            p.meta.package_id, p.meta.revision
        )
    } else {
        format!(
            "{}\n\nImporté de Gestion Plus ({}), révision {}. Copie technique isolée, à contrôler avant validation.",
            p.entity.note, p.meta.package_id, p.meta.revision
        )
    };
    d.exercice_courant = p.entity.exercice.clone();
    d.exercices = vec![Exercice {
        label: p.entity.exercice.clone(),
        debut: p.entity.debut.unwrap_or_else(|| Date::new(2025, 1, 1)),
        fin: p.entity.fin.unwrap_or_else(|| Date::new(2025, 12, 31)),
        statut: "ouvert".into(),
    }];
    d.created_at = now_iso();
    d.updated_at = now_iso();
    d.an_generes = false;
    d.modules = if choices.modules {
        p.modules.iter().map(|m| format!("{}|{}|{}", m.code, m.libelle, if m.actif { "1" } else { "0" })).collect()
    } else {
        Vec::new()
    };
    d.gp_source = p.meta.source.clone();
    d.gp_entity_id = p.entity.siren.clone();
    d.gp_package_id = p.meta.package_id.clone();
    d.gp_revision = p.meta.revision;
    d.gp_contract = p.meta.contract.clone();
    d.gp_imported_at = now_iso();
    d.gp_import_hash = p.hash.clone();

    d.users = if choices.utilisateurs && !p.users.is_empty() {
        p.users.clone()
    } else {
        vec![User { id: "u1".into(), nom: "Camille".into(), role: Role::Admin }]
    };
    d.current_user = d
        .users
        .iter()
        .find(|u| u.role == Role::Admin)
        .or_else(|| d.users.first())
        .map(|u| u.nom.clone())
        .unwrap_or_else(|| "Camille".into());

    d.comptes = plan_for_choices(p, choices);
    d.journaux = journals_for_choices(p, choices);
    d.tiers = if choices.tiers { p.tiers.clone() } else { Vec::new() };
    d.banques = if choices.banques { p.banques.clone() } else { Vec::new() };
    if choices.analytique {
        d.axes = p.axes.clone();
        d.sections = p.sections.clone();
        d.projets = p.projets.clone();
    }

    let mut entry_id = String::new();
    if choices.soldes && !p.soldes.is_empty() {
        let journal_code = d
            .journaux
            .iter()
            .find(|j| j.type_journal == TypeJournal::ANotaux && j.actif)
            .map(|j| j.code.clone())
            .unwrap_or_else(|| {
                if d.journaux.iter().any(|j| j.code == "AN") {
                    "AN".into()
                } else {
                    d.journaux.push(Journal {
                        code: "AN".into(),
                        libelle: "À-nouveaux".into(),
                        type_journal: TypeJournal::ANotaux,
                        actif: true,
                        compte_contrepartie: String::new(),
                        numerotation: NumerotationJournal::Manuelle,
                    });
                    "AN".into()
                }
            });
        let date = p.entity.debut.unwrap_or_else(|| Date::new(2025, 1, 1));
        entry_id = d.next_id("E");
        d.ecritures.push(Ecriture {
            id: entry_id.clone(),
            numero: String::new(),
            journal: journal_code,
            exercice: d.exercice_courant.clone(),
            date_op: date,
            date_piece: date,
            date_compta: date,
            date_validation: None,
            libelle: format!("Reprise des soldes Gestion Plus — exercice {}", d.exercice_courant),
            reference: format!("AN-{}", d.exercice_courant),
            statut: Statut::Brouillon,
            origine: "gestion_plus_dossier".into(),
            doc_type: DocType::Ouverture,
            doc_id: p.meta.package_id.clone(),
            parent: String::new(),
            source_key: format!(
                "GP-DOSSIER|{}|{}|{}|soldes",
                p.meta.source, p.meta.package_id, p.meta.revision
            ),
            source_rev: p.meta.revision,
            extourne_de: String::new(),
            extourne_par: String::new(),
            exoneration: String::new(),
            created_at: now_iso(),
            validated_by: String::new(),
            note: format!(
                "Brouillon d'à-nouveaux importé de Gestion Plus — {} lignes, révision {}. À contrôler puis valider.",
                p.soldes.len(),
                p.meta.revision
            ),
            hash: String::new(),
        });
        for (i, s) in p.soldes.iter().enumerate() {
            let tiers_id = d
                .tiers
                .iter()
                .find(|t| t.code.eq_ignore_ascii_case(&s.tiers_code))
                .map(|t| t.id.clone())
                .unwrap_or_default();
            let line_id = d.next_id("L");
            d.lignes.push(Ligne {
                id: line_id,
                ecriture: entry_id.clone(),
                ordre: i as u32,
                compte: s.compte.clone(),
                tiers: tiers_id,
                libelle: if s.libelle.is_empty() { "Solde d'ouverture".into() } else { s.libelle.clone() },
                debit: s.debit,
                credit: s.credit,
                tva_kind: TvaKind::Aucune,
                tva_rate: 0,
                tva_base: 0,
                echeance: s.echeance,
                analytique: Vec::new(),
            });
        }
        d.imports.push(ImportBatch {
            key: format!("GP-DOSSIER|{}|{}|soldes", p.meta.package_id, p.meta.revision),
            source: p.meta.source.clone(),
            doc_type: "DOSSIER".into(),
            doc_id: p.meta.package_id.clone(),
            revision: p.meta.revision,
            hash: p.hash.clone(),
            ecriture: entry_id.clone(),
            statut: "importe".into(),
            imported_at: now_iso(),
            message: "Soldes d'ouverture en brouillon ; validation par un rôle habilité requise.".into(),
        });
    }

    d.audit(
        "import_dossier_gestion_plus",
        &p.meta.package_id,
        &format!(
            "Révision {} ; sections {} ; {} compte(s), {} journal(aux), {} tiers, {} banque(s), {} axe(s) ; dossier technique {} ; aucune fusion.",
            p.meta.revision,
            choices.labels().join(", "),
            d.comptes.len(),
            d.journaux.len(),
            d.tiers.len(),
            d.banques.len(),
            d.axes.len(),
            d.id
        ),
    );
    if !entry_id.is_empty() {
        d.audit(
            "import_soldes_ouverture",
            &entry_id,
            &format!(
                "Brouillon d'à-nouveaux équilibré : {} / {}.",
                fmt_money(p.total_debit()),
                fmt_money(p.total_credit())
            ),
        );
    }
    if preview.needs_copy {
        d.audit(
            "import_copie_isolee",
            &p.meta.package_id,
            "Copie technique isolée confirmée : aucun dossier existant n'a été modifié.",
        );
    }
    store.save_dossier(&d)?;
    store.touch_registry(&d);
    if let Err(e) = store.record_gp_dossier_import(&GpDossierImport {
        package_id: p.meta.package_id.clone(),
        revision: p.meta.revision,
        hash: p.hash.clone(),
        dossier_id: d.id.clone(),
        nom: d.nom.clone(),
        source: p.meta.source.clone(),
        imported_at: now_iso(),
        contract: p.meta.contract.clone(),
    }) {
        // Ne pas laisser un dossier orphelin que le journal d'import ne
        // reconnaîtrait pas : on annule la création avant de rendre l'erreur.
        let _ = fs::remove_dir_all(store.dossier_dir(&d.id));
        store.registry.retain(|r| r.id != d.id);
        let _ = store.save_registry();
        return Err(format!(
            "Journal d'import non enregistré : {e}. La création du dossier a été annulée ; aucun état partiel n'est conservé."
        ));
    }
    let counts = vec![
        ("Journaux".into(), d.journaux.len()),
        ("Comptes".into(), d.comptes.len()),
        ("Tiers".into(), d.tiers.len()),
        ("Banques".into(), d.banques.len()),
        ("Axes".into(), d.axes.len()),
        ("Sections".into(), d.sections.len()),
        ("Projets".into(), d.projets.len()),
        ("Lignes de soldes".into(), p.soldes.len()),
    ];
    Ok(GpImportOutcome {
        dossier_id: d.id.clone(),
        nom: d.nom.clone(),
        entry: entry_id,
        counts,
        message: format!(
            "Dossier « {} » créé isolément depuis Gestion Plus, révision {}. Aucun dossier existant n'a été modifié.",
            d.nom, p.meta.revision
        ),
    })
}

pub fn read_gp_dossier_file(path: &Path) -> Result<GpDossierPackage, String> {
    let bytes = fs::read(path).map_err(|e| format!("Lecture impossible : {e}"))?;
    let text = decode_text(&bytes);
    let name = path.file_name().and_then(|x| x.to_str()).unwrap_or("paquet.gpdossier");
    parse_gp_dossier(&text, name)
}

// ------------------------------------------------------------------ examples

pub fn example_text(kind: ExampleKind) -> String {
    example_package(kind).to_text()
}

pub fn example_package(kind: ExampleKind) -> GpDossierPackage {
    let (mut tmp, nom, forme, siren, siret, adresse, ville, ape, profil, exercice, debut, fin, regime, periodicite) = match kind {
        ExampleKind::Aes => {
            let mut d = Dossier::default();
            d.type_dossier = TypeDossier::Entreprise;
            d.plan_version = "PCG 2025".into();
            (
                d,
                "AES — Atelier Électrique & Services",
                "SAS",
                "812345678",
                "81234567800021",
                "14 rue des Artisans",
                "69003 Lyon",
                "4321A — Installation électrique",
                TypeDossier::Entreprise,
                "2025",
                Date::new(2025, 1, 1),
                Date::new(2025, 12, 31),
                RegimeTva::Encaissement,
                Periodicite::Mensuelle,
            )
        }
        ExampleKind::Association => {
            let mut d = Dossier::default();
            d.type_dossier = TypeDossier::Association;
            d.plan_version = "ANC 2018-06".into();
            (
                d,
                "Association Culture & Solidarité",
                "Association loi 1901",
                "902345678",
                "90234567800017",
                "3 place des Tilleuls",
                "69001 Lyon",
                "8552Z — Enseignement culturel",
                TypeDossier::Association,
                "2025",
                Date::new(2025, 1, 1),
                Date::new(2025, 12, 31),
                RegimeTva::Franchise,
                Periodicite::Annuelle,
            )
        }
    };
    crate::demo::plan_comptable(&mut tmp);
    crate::demo::journaux_standard(&mut tmp);
    let mut p = GpDossierPackage::default();
    p.meta = GpDossierMeta {
        contract: GP_DOSSIER_CONTRACT.into(),
        package_id: match kind {
            ExampleKind::Aes => "GP-DOSSIER-AES-2025".into(),
            ExampleKind::Association => "GP-DOSSIER-ASSOC-2025".into(),
        },
        revision: match kind {
            ExampleKind::Aes => 3,
            ExampleKind::Association => 2,
        },
        generated_at: "2026-12-08T09:00:00Z".into(),
        source: "Gestion Plus — suite PGI Plus".into(),
        mode: "creation".into(),
    };
    p.entity = GpDossierEntity {
        nom: nom.into(),
        forme: forme.into(),
        siren: siren.into(),
        siret: siret.into(),
        adresse: adresse.into(),
        ville: ville.into(),
        ape: ape.into(),
        profil,
        profil_code: profil.code().into(),
        devise: "EUR".into(),
        exercice: exercice.into(),
        debut: Some(debut),
        fin: Some(fin),
        regime_tva: regime,
        periodicite,
        plan_version: tmp.plan_version.clone(),
        tva_regles_version: "TVA-2026.1".into(),
        note: match kind {
            ExampleKind::Aes => "Dossier fictif de démonstration. Paramètres repris de Gestion Plus : identité, exercice 2025, journaux, plan PCG, tiers, banque, TVA à l'encaissement mensuelle et analytique par activité/projet. À confirmer avec le conseil fiscal.".into(),
            ExampleKind::Association => "Dossier fictif de démonstration. Profil association ANC 2018-06, franchise en base choisie dans le paramétrage, deux axes obligatoires (activité et projet) et un axe financeur facultatif. Le régime fiscal n'est jamais déduit de la forme.".into(),
        },
    };
    p.modules = vec![
        GpModule { code: "comptabilite".into(), libelle: "Comptabilité générale".into(), actif: true },
        GpModule { code: "gestion_plus".into(), libelle: "Gestion Plus — factures et règlements".into(), actif: true },
        GpModule { code: "banque".into(), libelle: "Rapprochement bancaire".into(), actif: true },
        GpModule { code: "tva".into(), libelle: "TVA — brouillon CA3".into(), actif: true },
        GpModule { code: "projet_plus".into(), libelle: "Projet Plus — analytique".into(), actif: true },
        GpModule { code: "ged_on".into(), libelle: "GED&ON Plus — pièces".into(), actif: false },
    ];
    p.users = match kind {
        ExampleKind::Aes => vec![
            User { id: "u1".into(), nom: "Camille".into(), role: Role::Admin },
            User { id: "u2".into(), nom: "Nadia".into(), role: Role::Validation },
            User { id: "u3".into(), nom: "Léo".into(), role: Role::Saisie },
            User { id: "u4".into(), nom: "Anne".into(), role: Role::Lecture },
        ],
        ExampleKind::Association => vec![
            User { id: "u1".into(), nom: "Sacha".into(), role: Role::Admin },
            User { id: "u2".into(), nom: "Myriam".into(), role: Role::Validation },
            User { id: "u3".into(), nom: "Noé".into(), role: Role::Saisie },
        ],
    };
    p.journaux = tmp.journaux.clone();
    p.comptes = tmp.comptes.clone();
    p.tiers = match kind {
        ExampleKind::Aes => vec![
            Tiers { id: "T1".into(), code: "CLI001".into(), nom: "Clinique des Tilleuls".into(), type_tiers: "client".into(), compte: "411".into(), email: "compta@clinique-tilleuls.example".into(), actif: true, siret: "50234567800013".into(), compte_charge: String::new(), tva_rate: 2000 },
            Tiers { id: "T2".into(), code: "CLI002".into(), nom: "Mairie de Valmont".into(), type_tiers: "client".into(), compte: "411".into(), email: "facturation@valmont.example".into(), actif: true, siret: "21590123400011".into(), compte_charge: String::new(), tva_rate: 2000 },
            Tiers { id: "T3".into(), code: "FOU001".into(), nom: "Matériel Électro Pro".into(), type_tiers: "fournisseur".into(), compte: "401".into(), email: "compta@electro-pro.example".into(), actif: true, siret: "73456789000019".into(), compte_charge: "606".into(), tva_rate: 2000 },
            Tiers { id: "T4".into(), code: "FOU002".into(), nom: "BTP Rhône Services".into(), type_tiers: "fournisseur".into(), compte: "401".into(), email: "factures@btp-rhone.example".into(), actif: true, siret: "74567890100018".into(), compte_charge: "615".into(), tva_rate: 2000 },
        ],
        ExampleKind::Association => vec![
            Tiers { id: "T1".into(), code: "ADH001".into(), nom: "Adhérent·e — prélèvement".into(), type_tiers: "autre".into(), compte: "411".into(), email: "adherents@culture-solidarite.example".into(), actif: true, siret: String::new(), compte_charge: String::new(), tva_rate: 0 },
            Tiers { id: "T2".into(), code: "FOU010".into(), nom: "Fournisseur Ateliers & Cie".into(), type_tiers: "fournisseur".into(), compte: "401".into(), email: "contact@ateliers-cie.example".into(), actif: true, siret: "75012345600022".into(), compte_charge: "606".into(), tva_rate: 0 },
            Tiers { id: "T3".into(), code: "FIN001".into(), nom: "Ville de Lyon".into(), type_tiers: "autre".into(), compte: "411".into(), email: "subventions@lyon.example".into(), actif: true, siret: "21690123400015".into(), compte_charge: String::new(), tva_rate: 0 },
        ],
    };
    p.banques = match kind {
        ExampleKind::Aes => vec![Banque {
            id: "BQ1".into(),
            nom: "Banque Populaire — compte professionnel".into(),
            iban: "FR76 3000 6000 0112 3456 7890 189".into(),
            compte: "512".into(),
            actif: true,
        }],
        ExampleKind::Association => vec![Banque {
            id: "BQ1".into(),
            nom: "Crédit Coopératif — compte association".into(),
            iban: "FR14 2004 1010 0505 0001 3M02 606".into(),
            compte: "512".into(),
            actif: true,
        }],
    };
    match kind {
        ExampleKind::Aes => {
            p.axes = vec![
                Axe { id: "activite".into(), libelle: "Activité".into(), obligatoire: false, comptes: vec!["6".into(), "7".into()] },
                Axe { id: "projet".into(), libelle: "Projet".into(), obligatoire: false, comptes: vec!["6".into(), "7".into()] },
            ];
            p.sections = vec![
                Section::new("activite", "installation", "Installation"),
                Section::new("activite", "maintenance", "Maintenance"),
                Section { projet: "PRJ-SHOWROOM-25".into(), ..Section::new("projet", "showroom", "Showroom 2025") },
                Section { projet: "PRJ-BTP-25".into(), ..Section::new("projet", "btp", "Chantiers BTP 2025") },
            ];
            p.projets = vec![
                Projet { code: "PRJ-SHOWROOM-25".into(), nom: "Rénovation showroom".into(), statut: "actif".into() },
                Projet { code: "PRJ-BTP-25".into(), nom: "Chantiers BTP".into(), statut: "actif".into() },
            ];
            p.soldes = vec![
                solde("2135", "", "Installations électriques", 6000000, 0, None),
                solde("2181", "", "Agencements", 1384000, 0, None),
                solde("2182", "", "Matériel de transport", 3200000, 0, None),
                solde("2183", "", "Matériel de bureau", 800000, 0, None),
                solde("3700", "", "Stock de marchandises", 3907650, 0, None),
                solde("411", "CLI001", "Créance Clinique des Tilleuls", 1860000, 0, Some(Date::new(2025, 2, 28))),
                solde("512", "", "Banque — solde de reprise", 2997000, 0, None),
                solde("44566", "", "TVA déductible à reporter", 120000, 0, None),
                solde("486", "", "Charges constatées d'avance", 150000, 0, None),
                solde("101", "", "Capital social", 0, 8000000, None),
                solde("106", "", "Réserves", 0, 2418650, None),
                solde("120", "", "Résultat reporté", 0, 4000000, None),
                solde("164", "", "Emprunt bancaire", 0, 4254000, None),
                solde("401", "FOU001", "Dette Matériel Électro Pro", 0, 1746000, Some(Date::new(2025, 2, 28))),
            ];
        }
        ExampleKind::Association => {
            p.axes = vec![
                Axe { id: "activite".into(), libelle: "Activité".into(), obligatoire: true, comptes: vec!["6".into(), "7".into()] },
                Axe { id: "projet".into(), libelle: "Projet".into(), obligatoire: true, comptes: vec!["6".into(), "7".into()] },
                Axe { id: "financeur".into(), libelle: "Financeur (facultatif)".into(), obligatoire: false, comptes: vec!["7".into()] },
            ];
            p.sections = vec![
                Section::new("activite", "ateliers", "Ateliers"),
                Section::new("activite", "accueil", "Accueil"),
                Section::new("activite", "formation", "Formation"),
                Section { projet: "PRJ-PRINTEMPS-25".into(), ..Section::new("projet", "printemps", "Printemps 2025") },
                Section { projet: "PRJ-ETE-25".into(), ..Section::new("projet", "ete", "Été 2025") },
                Section::new("financeur", "ville", "Ville de Lyon"),
                Section::new("financeur", "mecenat", "Mécénat"),
            ];
            p.projets = vec![
                Projet { code: "PRJ-PRINTEMPS-25".into(), nom: "Saison culturelle — printemps 2025".into(), statut: "actif".into() },
                Projet { code: "PRJ-ETE-25".into(), nom: "Saison culturelle — été 2025".into(), statut: "actif".into() },
            ];
            p.soldes = vec![
                solde("512", "", "Fonds associatif disponible", 1200000, 0, None),
                solde("102", "", "Fonds associatif sans droit de reprise", 0, 1200000, None),
            ];
        }
    }
    p.hash = sha256_hex(p.to_text().as_bytes());
    p
}

fn solde(compte: &str, tiers: &str, libelle: &str, debit: Cents, credit: Cents, echeance: Option<Date>) -> GpSolde {
    GpSolde {
        compte: compte.into(),
        tiers_code: tiers.into(),
        libelle: libelle.into(),
        debit,
        credit,
        echeance,
    }
}

impl GpDossierPackage {
    pub fn to_text(&self) -> String {
        let mut out = String::new();
        out.push_str(GP_DOSSIER_HEADER);
        out.push('\n');
        out.push_str("[meta]\ncle\tvaleur\n");
        let revision = self.meta.revision.to_string();
        for (k, v) in [
            ("contract", self.meta.contract.as_str()),
            ("package_id", self.meta.package_id.as_str()),
            ("revision", revision.as_str()),
            ("generated_at", self.meta.generated_at.as_str()),
            ("source", self.meta.source.as_str()),
            ("mode", self.meta.mode.as_str()),
        ] {
            out.push_str(&format!("{}\t{}\n", cell(k), cell(v)));
        }
        out.push_str("[entite]\ncle\tvaleur\n");
        let debut = self.entity.debut.map(|d| d.iso()).unwrap_or_default();
        let fin = self.entity.fin.map(|d| d.iso()).unwrap_or_default();
        for (k, v) in [
            ("raison_sociale", self.entity.nom.as_str()),
            ("forme", self.entity.forme.as_str()),
            ("siren", self.entity.siren.as_str()),
            ("siret", self.entity.siret.as_str()),
            ("adresse", self.entity.adresse.as_str()),
            ("ville", self.entity.ville.as_str()),
            ("ape", self.entity.ape.as_str()),
            ("profil", self.entity.profil_code.as_str()),
            ("devise", self.entity.devise.as_str()),
            ("exercice", self.entity.exercice.as_str()),
            ("debut", debut.as_str()),
            ("fin", fin.as_str()),
            ("regime_tva", self.entity.regime_tva.code()),
            ("periodicite", self.entity.periodicite.code()),
            ("plan_version", self.entity.plan_version.as_str()),
            ("tva_regles_version", self.entity.tva_regles_version.as_str()),
            ("note", self.entity.note.as_str()),
        ] {
            out.push_str(&format!("{}\t{}\n", cell(k), cell(v)));
        }
        out.push_str("[modules]\ncode\tlibelle\tactif\n");
        for m in &self.modules {
            out.push_str(&format!("{}\t{}\t{}\n", cell(&m.code), cell(&m.libelle), if m.actif { 1 } else { 0 }));
        }
        out.push_str("[utilisateurs]\nnom\trole\n");
        for u in &self.users {
            out.push_str(&format!("{}\t{}\n", cell(&u.nom), u.role.code()));
        }
        out.push_str("[journaux]\ncode\tlibelle\ttype\tactif\tcontrepartie\tnumerotation\n");
        for j in &self.journaux {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\n",
                cell(&j.code),
                cell(&j.libelle),
                j.type_journal.code(),
                if j.actif { 1 } else { 0 },
                cell(&j.compte_contrepartie),
                j.numerotation.code()
            ));
        }
        out.push_str("[comptes]\nnum\tlibelle\tclasse\tcollectif\tlettrable\tanalytique\tactif\tplan_version\n");
        for c in &self.comptes {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                cell(&c.num),
                cell(&c.libelle),
                c.classe,
                if c.collectif { 1 } else { 0 },
                if c.lettrable { 1 } else { 0 },
                if c.analytique { 1 } else { 0 },
                if c.actif { 1 } else { 0 },
                cell(&c.plan_version)
            ));
        }
        out.push_str("[tiers]\nid\tcode\tnom\ttype\tcompte\temail\tactif\tsiret\tcompte_charge\ttva_rate\n");
        for t in &self.tiers {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\t{}\n",
                cell(&t.id),
                cell(&t.code),
                cell(&t.nom),
                cell(&t.type_tiers),
                cell(&t.compte),
                cell(&t.email),
                if t.actif { 1 } else { 0 },
                cell(&t.siret),
                cell(&t.compte_charge),
                t.tva_rate
            ));
        }
        out.push_str("[banques]\nid\tnom\tiban\tcompte\tactif\n");
        for b in &self.banques {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\n",
                cell(&b.id),
                cell(&b.nom),
                cell(&b.iban),
                cell(&b.compte),
                if b.actif { 1 } else { 0 }
            ));
        }
        out.push_str("[axes]\nid\tlibelle\tobligatoire\tcomptes\n");
        for a in &self.axes {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\n",
                cell(&a.id),
                cell(&a.libelle),
                if a.obligatoire { 1 } else { 0 },
                cell(&a.comptes.join(";"))
            ));
        }
        out.push_str("[sections]\naxe\tid\tlibelle\tprojet\tactif\n");
        for s in &self.sections {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\n",
                cell(&s.axe),
                cell(&s.id),
                cell(&s.libelle),
                cell(&s.projet),
                if s.actif { 1 } else { 0 }
            ));
        }
        out.push_str("[projets]\ncode\tnom\tstatut\n");
        for p in &self.projets {
            out.push_str(&format!("{}\t{}\t{}\n", cell(&p.code), cell(&p.nom), cell(&p.statut)));
        }
        out.push_str("[soldes]\ncompte\ttiers\tlibelle\tdebit\tcredit\techeance\n");
        for s in &self.soldes {
            out.push_str(&format!(
                "{}\t{}\t{}\t{}\t{}\t{}\n",
                cell(&s.compte),
                cell(&s.tiers_code),
                cell(&s.libelle),
                fmt_money_no_symbol(s.debit),
                fmt_money_no_symbol(s.credit),
                s.echeance.map(|d| d.iso()).unwrap_or_default()
            ));
        }
        out
    }
}

fn cell(s: &str) -> String {
    s.chars()
        .map(|c| if c == '\t' || c == '\n' || c == '\r' { ' ' } else { c })
        .collect::<String>()
        .trim()
        .to_string()
}
