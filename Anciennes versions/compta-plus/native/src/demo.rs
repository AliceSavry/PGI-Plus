//! Synthetic demonstration dossiers and reference data. Everything here is
//! fictional; no real accounting data is used.

use crate::platform_fs::VirtualPath;

use crate::model::*;
use crate::pdf::{invoice_pdf, InvoiceData};
use crate::store::{DB_FILE, Store};
use crate::util::*;
use crate::platform_fs as fs;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum DemoKind {
    Aes,
    Association,
    Education,
    RecetteTva,
    RecetteBanque,
}

impl DemoKind {
    pub fn id(self) -> &'static str {
        match self {
            Self::Aes => "aes-demo",
            Self::Association => "association-culture-demo",
            Self::Education => "education-simulation-demo",
            Self::RecetteTva => "recette-tva-demo",
            Self::RecetteBanque => "recette-banque-demo",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Aes => "AES — Atelier Électrique & Services",
            Self::Association => "Association Culture & Solidarité",
            Self::Education => "Éducation — atelier pédagogique",
            Self::RecetteTva => "Recette TVA — acompte et solde",
            Self::RecetteBanque => "Recette banque — relevé et frais",
        }
    }
    pub fn subtitle(self) -> &'static str {
        match self {
            Self::Aes => "Entreprise, reprise, facture, règlement, lettrage, banque",
            Self::Association => "Deux axes analytiques, subvention, cotisations, contributions",
            Self::Education => "Jeu fictif, filigrane, aucune transmission",
            Self::RecetteTva => "1 000 € HT, acompte 600 € TTC, TVA à l'encaissement",
            Self::RecetteBanque => "1 000 € + 700 € − 20 € = 1 680 €",
        }
    }
}

// --------------------------------------------------------- reference data

pub fn plan_comptable(d: &mut Dossier) {
    d.comptes.clear();
    let v = if d.type_dossier == TypeDossier::Association {
        "ANC 2018-06"
    } else {
        "PCG 2025"
    };
    let mut add = |num: &str, lib: &str, collectif: bool, lettrable: bool, analytique: bool| {
        let classe = num.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0) as u8;
        d.comptes.push(Compte {
            num: num.into(),
            libelle: lib.into(),
            classe,
            collectif,
            lettrable,
            analytique,
            actif: true,
            plan_version: v.into(),
        });
    };
    add("101", "Capital social", false, false, false);
    add("102", "Fonds associatif sans droit de reprise", false, false, false);
    add("106", "Réserves", false, false, false);
    add("110", "Report à nouveau", false, false, false);
    add("120", "Résultat de l'exercice", false, false, false);
    add("164", "Emprunts auprès des établissements de crédit", false, false, false);
    add("194", "Fonds dédiés", false, false, false);
    add("2135", "Installations générales, agencements", false, false, false);
    add("2181", "Installations générales, aménagements divers", false, false, false);
    add("2182", "Matériel de transport", false, false, false);
    add("2183", "Matériel de bureau et informatique", false, false, false);
    add("2815", "Amortissements des installations", false, false, false);
    add("28182", "Amortissements du matériel de transport", false, false, false);
    add("28183", "Amortissements du matériel de bureau", false, false, false);
    add("3700", "Stocks de marchandises", false, false, false);
    add("401", "Fournisseurs", true, true, false);
    add("408", "Fournisseurs — factures non parvenues", false, false, false);
    add("411", "Clients", true, true, false);
    add("416", "Clients douteux", false, true, false);
    add("4181", "Clients — factures à établir", false, false, false);
    add("421", "Personnel — rémunérations dues", false, true, false);
    add("431", "Sécurité sociale", false, true, false);
    add("44551", "TVA à décaisser", false, false, false);
    add("44566", "TVA déductible sur autres biens et services", false, false, false);
    add("44567", "Crédit de TVA à reporter", false, false, false);
    add("44571", "TVA collectée", false, false, false);
    add("447", "Autres impôts, taxes et versements assimilés", false, false, false);
    add("471", "Comptes d'attente", false, false, false);
    add("486", "Charges constatées d'avance", false, false, false);
    add("487", "Produits constatés d'avance", false, false, false);
    add("512", "Banque", false, false, false);
    add("530", "Caisse", false, false, false);
    add("580", "Virements internes", false, false, false);
    add("606", "Achats non stockés de matières et fournitures", false, false, true);
    add("607", "Achats de marchandises", false, false, true);
    add("613", "Locations", false, false, true);
    add("615", "Entretien et réparations", false, false, true);
    add("616", "Assurances", false, false, true);
    add("622", "Rémunérations d'intermédiaires et honoraires", false, false, true);
    add("625", "Déplacements, missions", false, false, true);
    add("626", "Frais postaux et télécommunications", false, false, true);
    add("627", "Services bancaires", false, false, true);
    add("641", "Rémunérations du personnel", false, false, true);
    add("645", "Charges de sécurité sociale", false, false, true);
    add("661", "Charges d'intérêts", false, false, true);
    add("6811", "Dotations aux amortissements", false, false, true);
    add("6815", "Dotations aux provisions d'exploitation", false, false, true);
    add("1511", "Provisions pour litiges", false, false, false);
    add("6037", "Variation des stocks de marchandises", false, false, true);
    add("706", "Prestations de services", false, false, true);
    add("707", "Ventes de marchandises", false, false, true);
    add("708", "Produits des activités annexes", false, false, true);
    add("713", "Variation des stocks", false, false, true);
    add("74", "Subventions d'exploitation", false, false, true);
    add("75", "Autres produits", false, false, true);
    add("7542", "Contributions volontaires en nature et en numéraire", false, false, true);
    add("756", "Cotisations", false, false, true);
    add("758", "Produits divers de gestion courante", false, false, true);
}

pub fn journaux_standard(d: &mut Dossier) {
    d.journaux.clear();
    let mut add = |code: &str, lib: &str, t: TypeJournal| {
        let contrepartie = match t {
            TypeJournal::Banque => "512",
            TypeJournal::Caisse => "530",
            _ => "",
        };
        d.journaux.push(Journal {
            code: code.into(),
            libelle: lib.into(),
            type_journal: t,
            actif: true,
            compte_contrepartie: contrepartie.into(),
            // EBP : numérotation continue sur l'exercice pour ventes, achats,
            // trésorerie et OD ; manuelle pour les à-nouveaux.
            numerotation: if t == TypeJournal::ANotaux {
                NumerotationJournal::Manuelle
            } else {
                NumerotationJournal::Exercice
            },
        });
    };
    add("VE", "Journal des ventes", TypeJournal::Vente);
    add("AC", "Journal des achats", TypeJournal::Achat);
    add("BQ", "Journal de banque", TypeJournal::Banque);
    add("CA", "Journal de caisse", TypeJournal::Caisse);
    add("OD", "Opérations diverses", TypeJournal::Od);
    add("AN", "À-nouveaux", TypeJournal::ANotaux);
}

fn base(id: &str, nom: &str, t: TypeDossier, exo: &str, regime: RegimeTva, per: Periodicite) -> Dossier {
    let mut d = Dossier::default();
    d.id = id.into();
    d.nom = nom.into();
    d.type_dossier = t;
    d.exercice_courant = exo.into();
    d.regime_tva = regime;
    d.periodicite = per;
    d.exercices.push(Exercice {
        label: exo.into(),
        debut: Date::new(exo.parse().unwrap_or(2025), 1, 1),
        fin: Date::new(exo.parse().unwrap_or(2025), 12, 31),
        statut: "ouvert".into(),
    });
    d.users = vec![
        User { id: "u1".into(), nom: "Camille".into(), role: Role::Admin },
        User { id: "u2".into(), nom: "Nadia".into(), role: Role::Validation },
        User { id: "u3".into(), nom: "Léo".into(), role: Role::Saisie },
        User { id: "u4".into(), nom: "Anne".into(), role: Role::Lecture },
    ];
    plan_comptable(&mut d);
    journaux_standard(&mut d);
    d.audit("creation", id, "Dossier de démonstration fictif chargé sur demande.");
    d
}

fn add_tiers(d: &mut Dossier, id: &str, code: &str, nom: &str, typ: &str, compte: &str) {
    d.tiers.push(Tiers {
        id: id.into(),
        code: code.into(),
        nom: nom.into(),
        type_tiers: typ.into(),
        compte: compte.into(),
        email: format!("{}@exemple.test", code.to_lowercase().replace(' ', "")),
        actif: true,
        siret: String::new(),
        compte_charge: if typ == "fournisseur" { "606".into() } else { String::new() },
        tva_rate: if typ == "fournisseur" { 2000 } else { 0 },
    });
}

fn begin(
    d: &mut Dossier,
    journal: &str,
    date: Date,
    libelle: &str,
    reference: &str,
    doc: DocType,
    parent: &str,
    exoneration: &str,
) -> String {
    let id = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: id.clone(),
        numero: String::new(),
        journal: journal.into(),
        exercice: d.exercice_courant.clone(),
        date_op: date,
        date_piece: date,
        date_compta: date,
        date_validation: None,
        libelle: libelle.into(),
        reference: reference.into(),
        statut: Statut::Brouillon,
        origine: "demonstration".into(),
        doc_type: doc,
        doc_id: reference.into(),
        parent: parent.into(),
        source_key: String::new(),
        source_rev: 0,
        extourne_de: String::new(),
        extourne_par: String::new(),
        exoneration: exoneration.into(),
        created_at: now_iso(),
        validated_by: String::new(),
        note: String::new(),
        hash: String::new(),
    });
    id
}

#[allow(clippy::too_many_arguments)]
fn line(
    d: &mut Dossier,
    entry: &str,
    compte: &str,
    tiers: &str,
    libelle: &str,
    debit: Cents,
    credit: Cents,
    kind: TvaKind,
    rate: i64,
    base: Cents,
    echeance: Option<Date>,
    analytique: Vec<Ventilation>,
) -> String {
    let id = d.next_id("L");
    let ordre = d.lignes.iter().filter(|l| l.ecriture == entry).count() as u32;
    d.lignes.push(Ligne {
        id: id.clone(),
        ecriture: entry.into(),
        ordre,
        compte: compte.into(),
        tiers: tiers.into(),
        libelle: libelle.into(),
        debit,
        credit,
        tva_kind: kind,
        tva_rate: rate,
        tva_base: base,
        echeance,
        analytique,
    });
    id
}

fn val(d: &mut Dossier, id: &str) -> Result<(), String> {
    d.validate_ecriture(id)
        .map(|_| ())
        .map_err(|e| e.join(" ; "))
}

fn vent(axe: &str, section: &str, montant: Cents) -> Ventilation {
    Ventilation { axe: axe.into(), section: section.into(), montant }
}

fn attach(store: &Store, d: &mut Dossier, entry: &str, nom: &str, bytes: &[u8], statut: &str) -> Result<(), String> {
    let mut p = store.copy_document(&d.id, nom, bytes)?;
    p.id = d.next_id("P");
    p.statut = statut.into();
    p.source = "démonstration".into();
    if !entry.is_empty() {
        p.ecritures.push(entry.into());
    }
    d.pieces.push(p);
    Ok(())
}

fn write_import_file(store: &Store, d: &Dossier, name: &str, content: &str) -> Result<(), String> {
    let dir = store.dossier_dir(&d.id).join("imports");
    ensure_dir(&dir).map_err(|e| e.to_string())?;
    fs::write(dir.join(name), content).map_err(|e| e.to_string())
}

// --------------------------------------------------------------- AES

pub fn seed_aes(store: &mut Store) -> Result<Dossier, String> {
    let mut d = base(
        "aes-demo",
        "AES — Atelier Électrique & Services",
        TypeDossier::Entreprise,
        "2025",
        RegimeTva::Encaissement,
        Periodicite::Mensuelle,
    );
    d.forme = "SAS".into();
    d.siren = "812345678".into();
    d.siret = "81234567800021".into();
    d.adresse = "14 rue des Artisans".into();
    d.ville = "69003 Lyon".into();
    d.ape = "4321A — Installation électrique".into();
    d.note = "Dossier fictif de démonstration. TVA à l'encaissement mensuelle, à confirmer avec le conseil fiscal.".into();
    d.banques.push(Banque {
        id: "BQ1".into(),
        nom: "Banque Populaire — compte professionnel".into(),
        iban: "FR76 3000 4000 0300 0000 1234 567".into(),
        compte: "512".into(),
        actif: true,
    });
    add_tiers(&mut d, "T1", "CLI001", "Clinique des Tilleuls", "client", "411");
    add_tiers(&mut d, "T2", "CLI002", "Mairie de Valmont", "client", "411");
    add_tiers(&mut d, "T3", "FOU001", "Matériel Électro Pro", "fournisseur", "401");
    add_tiers(&mut d, "T4", "FOU002", "BTP Rhône Services", "fournisseur", "401");
    d.immos = vec![
        Immo { id: "IM1".into(), libelle: "Installations électriques de l'atelier".into(), compte: "2135".into(), compte_amort: "2815".into(), date_service: Date::new(2022, 1, 1), base: 6000000, duree: 10, base_jours: 365, methode: "linéaire".into(), cession_date: None, cession_valeur: 0, actif: true },
        Immo { id: "IM2".into(), libelle: "Agencements du showroom".into(), compte: "2181".into(), compte_amort: "2815".into(), date_service: Date::new(2021, 7, 1), base: 1384000, duree: 8, base_jours: 365, methode: "linéaire".into(), cession_date: None, cession_valeur: 0, actif: true },
        Immo { id: "IM3".into(), libelle: "Camionnette d'intervention".into(), compte: "2182".into(), compte_amort: "28182".into(), date_service: Date::new(2023, 3, 1), base: 3200000, duree: 5, base_jours: 365, methode: "linéaire".into(), cession_date: None, cession_valeur: 0, actif: true },
        Immo { id: "IM4".into(), libelle: "Informatique et outillage de bureau".into(), compte: "2183".into(), compte_amort: "28183".into(), date_service: Date::new(2024, 1, 1), base: 800000, duree: 3, base_jours: 365, methode: "linéaire".into(), cession_date: None, cession_valeur: 0, actif: true },
    ];

    // Reprise équilibrée : 204 186,50 € de chaque côté, banque 29 970 €.
    let e = begin(&mut d, "AN", Date::new(2025, 1, 1), "Reprise des soldes au 01/01/2025", "AN-2025", DocType::Ouverture, "", "");
    line(&mut d, &e, "2135", "", "Installations électriques", 6000000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "2181", "", "Agencements", 1384000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "2182", "", "Matériel de transport", 3200000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "2183", "", "Matériel de bureau", 800000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "3700", "", "Stock de marchandises", 3907650, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "411", "T1", "Créance Clinique des Tilleuls", 1860000, 0, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 2, 28)), vec![]);
    line(&mut d, &e, "512", "", "Banque — solde de reprise", 2997000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "44566", "", "TVA déductible à reporter", 120000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "486", "", "Charges constatées d'avance", 150000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "101", "", "Capital social", 0, 8000000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "106", "", "Réserves", 0, 2418650, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "120", "", "Résultat reporté", 0, 4000000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "164", "", "Emprunt bancaire", 0, 4254000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "401", "T3", "Dette Matériel Électro Pro", 0, 1746000, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 2, 28)), vec![]);
    val(&mut d, &e)?;

    // Achat BTP 450 € HT, autoliquidation 20 % (90 € dus / 90 € déductibles).
    let e = begin(&mut d, "AC", Date::new(2025, 1, 20), "Travaux BTP — autoliquidation", "F-BTP-2025-011", DocType::Achat, "", "AUTOLIQ");
    line(&mut d, &e, "615", "T4", "Remise aux normes du tableau", 45000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "44566", "", "TVA autoliquidée déductible", 9000, 0, TvaKind::Autoliquidee, 2000, 45000, None, vec![]);
    line(&mut d, &e, "401", "T4", "BTP Rhône Services", 0, 45000, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 2, 19)), vec![]);
    line(&mut d, &e, "44551", "", "TVA autoliquidée collectée", 0, 9000, TvaKind::Autoliquidee, 2000, 45000, None, vec![]);
    val(&mut d, &e)?;
    let btp_pdf = invoice_pdf(&InvoiceData {
        title: "FACTURE".into(),
        number: "F-BTP-2025-011".into(),
        date: "20/01/2025".into(),
        due: "19/02/2025".into(),
        seller: "BTP Rhône Services".into(),
        seller_details: vec!["SARL au capital de 30 000 €".into(), "9 avenue des Travaux, 69007 Lyon".into(), "SIRET 734 567 890 00019".into(), "TVA FR 73 734567890".into()],
        buyer: "AES — Atelier Électrique & Services".into(),
        buyer_details: vec!["14 rue des Artisans, 69003 Lyon".into(), "SIRET 812 345 678 00021".into()],
        lines: vec![("Remise aux normes du tableau électrique".into(), "1".into(), "450,00 €".into(), "20 %".into(), "450,00 €".into())],
        total_ht: "450,00 €".into(),
        total_tva: "90,00 €".into(),
        total_ttc: "540,00 €".into(),
        vat_detail: "TVA 20 % : 450,00 × 20 % = 90,00 € — autoliquidation par le preneur (art. 283-2 CGI).".into(),
        note: "Facture fictive de démonstration. Le fournisseur n'a pas facturé la TVA ; elle est autoliquidée par AES.".into(),
    });
    attach(store, &mut d, &e, "facture-btp-2025-011.pdf", &btp_pdf, "classee")?;

    // Vente BTP à 20 %, distincte de la franchise et du taux nul.
    let e = begin(&mut d, "VE", Date::new(2025, 3, 5), "Prestation BTP — TVA 20 %", "F-BTP-2025-014", DocType::Facture, "", "BTP");
    line(&mut d, &e, "411", "T2", "Mairie de Valmont", 120000, 0, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 4, 4)), vec![]);
    line(&mut d, &e, "706", "", "Prestation BTP", 0, 100000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "44571", "", "TVA collectée 20 %", 0, 20000, TvaKind::Collectee, 2000, 100000, None, vec![]);
    val(&mut d, &e)?;

    // Relevé bancaire de février, avec le règlement à venir et des frais.
    let releve_id = d.next_id("R");
    d.releves.push(Releve {
        id: releve_id.clone(),
        compte: "512".into(),
        iban: "FR76 3000 4000 0300 0000 1234 567".into(),
        debut: Date::new(2025, 2, 1),
        fin: Date::new(2025, 2, 28),
        solde_initial: 2997000,
        solde_final: 3065000,
        fichier: "releve-aes-2025-02.csv".into(),
        sha: String::new(),
        importe_le: now_iso(),
        origine: "démonstration".into(),
    });
    let op1 = d.next_id("O");
    d.operations.push(Operation {
        id: op1,
        releve: releve_id.clone(),
        date_op: Date::new(2025, 2, 5),
        date_valeur: Date::new(2025, 2, 5),
        libelle: "VIR CLINIQUE DES TILLEULS".into(),
        reference: "VIR-GP0042".into(),
        montant: 70000,
        pointage_ligne: String::new(),
        rapproche: String::new(),
        kind: "normal".into(),
    });
    let op2 = d.next_id("O");
    d.operations.push(Operation {
        id: op2,
        releve: releve_id.clone(),
        date_op: Date::new(2025, 2, 28),
        date_valeur: Date::new(2025, 2, 28),
        libelle: "FRAIS DE TENUE DE COMPTE".into(),
        reference: "FRAIS0225".into(),
        montant: -2000,
        pointage_ligne: String::new(),
        rapproche: String::new(),
        kind: "frais".into(),
    });
    let csv = format!(
        "date;valeur;libelle;reference;debit;credit\n{};{};VIR CLINIQUE DES TILLEULS;VIR-GP0042;;700,00\n{};{};FRAIS DE TENUE DE COMPTE;FRAIS0225;20,00;\n",
        "05/02/2025", "05/02/2025", "28/02/2025", "28/02/2025"
    );
    if let Some(r) = d.releves.iter_mut().find(|r| r.id == releve_id) {
        r.sha = sha256_hex(csv.as_bytes());
    }
    write_import_file(store, &d, "releve-aes-2025-02.csv", &csv)?;

    // Facture Gestion Plus à importer (avec un devis et une provisoire à exclure).
    let invoice_pdf = invoice_pdf(&InvoiceData {
        title: "FACTURE".into(),
        number: "GP-2025-0042".into(),
        date: "15/01/2025".into(),
        due: "14/02/2025".into(),
        seller: "AES — Atelier Électrique & Services".into(),
        seller_details: vec!["SAS au capital de 80 000 €".into(), "14 rue des Artisans, 69003 Lyon".into(), "SIRET 812 345 678 00021".into(), "TVA FR 12 812345678".into()],
        buyer: "Clinique des Tilleuls".into(),
        buyer_details: vec!["25 avenue de la Santé, 69006 Lyon".into(), "SIRET 502 345 678 00013".into(), "Service technique".into()],
        lines: vec![
            ("Installation électrique — bâtiment B".into(), "1".into(), "1 000,00 €".into(), "20 %".into(), "1 000,00 €".into()),
        ],
        total_ht: "1 000,00 €".into(),
        total_tva: "200,00 €".into(),
        total_ttc: "1 200,00 €".into(),
        vat_detail: "TVA 20 % : 1 000,00 × 20 % = 200,00 €.".into(),
        note: "Facture validée dans Gestion Plus, transférée à Compta Plus avec son justificatif PDF. Document fictif.".into(),
    });
    let dir = store.dossier_dir(&d.id).join("imports");
    ensure_dir(&dir).map_err(|e| e.to_string())?;
    fs::write(dir.join("facture-GP-2025-0042.pdf"), &invoice_pdf).map_err(|e| e.to_string())?;

    let header = "doc_type;doc_id;revision;doc_date;due_date;third_party_code;third_party_name;journal;reference;label;piece_file;line_account;line_third_party;line_label;debit;credit;vat_rate;vat_kind;analytic_activity;analytic_project;source;entity_id";
    let mut rows = vec![header.to_string()];
    let mut push = |f: [&str; 22]| rows.push(f.join(";"));
    push(["FACTURE", "GP-2025-0042", "1", "2025-01-15", "2025-02-14", "CLI001", "Clinique des Tilleuls", "VE", "GP-2025-0042", "Installation électrique bâtiment B", "facture-GP-2025-0042.pdf", "411", "CLI001", "Facture GP-2025-0042", "1200,00", "0", "", "", "", "", "GESTIONPLUS", "812345678"]);
    push(["FACTURE", "GP-2025-0042", "1", "2025-01-15", "2025-02-14", "CLI001", "Clinique des Tilleuls", "VE", "GP-2025-0042", "Installation électrique bâtiment B", "facture-GP-2025-0042.pdf", "706", "", "Prestation d'installation", "0", "1000,00", "20", "", "", "", "GESTIONPLUS", "812345678"]);
    push(["FACTURE", "GP-2025-0042", "1", "2025-01-15", "2025-02-14", "CLI001", "Clinique des Tilleuls", "VE", "GP-2025-0042", "Installation électrique bâtiment B", "facture-GP-2025-0042.pdf", "44571", "", "TVA collectée 20 %", "0", "200,00", "20", "collectee", "", "", "GESTIONPLUS", "812345678"]);
    push(["AVOIR", "GP-AV-2025-001", "1", "2025-02-20", "", "CLI001", "Clinique des Tilleuls", "VE", "GP-AV-2025-001", "Geste commercial sur GP-2025-0042", "", "411", "CLI001", "Avoir GP-AV-2025-001", "0", "120,00", "", "", "", "", "GESTIONPLUS", "812345678"]);
    push(["AVOIR", "GP-AV-2025-001", "1", "2025-02-20", "", "CLI001", "Clinique des Tilleuls", "VE", "GP-AV-2025-001", "Geste commercial sur GP-2025-0042", "", "706", "", "Geste commercial", "100,00", "0", "20", "", "", "", "GESTIONPLUS", "812345678"]);
    push(["AVOIR", "GP-AV-2025-001", "1", "2025-02-20", "", "CLI001", "Clinique des Tilleuls", "VE", "GP-AV-2025-001", "Geste commercial sur GP-2025-0042", "", "44571", "", "TVA sur avoir", "20,00", "0", "20", "collectee", "", "", "GESTIONPLUS", "812345678"]);
    push(["DEVIS", "GP-DEV-0099", "1", "2025-01-10", "", "CLI002", "Mairie de Valmont", "VE", "GP-DEV-0099", "Devis — ne doit pas être importé", "", "706", "", "Devis", "0", "5000,00", "20", "collectee", "", "", "GESTIONPLUS", "812345678"]);
    push(["FACTURE_PROVISOIRE", "GP-PROV-0007", "1", "2025-01-12", "", "CLI002", "Mairie de Valmont", "VE", "GP-PROV-0007", "Facture provisoire — exclue", "", "706", "", "Provisoire", "0", "900,00", "20", "collectee", "", "", "GESTIONPLUS", "812345678"]);
    write_import_file(store, &d, "aes-gestionplus-2025.csv", &rows.join("\r\n"))?;

    let mut note = invoice_pdf.clone();
    note.extend_from_slice(b"\n% note de frais a classer\n");
    attach(store, &mut d, "", "note-frais-deplacement.pdf", &note, "a_classer")?;

    store.save_dossier(&d)?;
    store.touch_registry(&d);
    Ok(d)
}

// --------------------------------------------------------- association

pub fn seed_association(store: &mut Store) -> Result<Dossier, String> {
    let mut d = base(
        "association-culture-demo",
        "Association Culture & Solidarité",
        TypeDossier::Association,
        "2025",
        RegimeTva::Franchise,
        Periodicite::Annuelle,
    );
    d.forme = "Association loi 1901".into();
    d.siren = "902345678".into();
    d.siret = "90234567800017".into();
    d.adresse = "3 place des Tilleuls".into();
    d.ville = "69001 Lyon".into();
    d.ape = "8552Z — Enseignement culturel".into();
    d.note = "Fictif. Franchise en base choisie dans le paramétrage, à confirmer ; elle n'est jamais déduite de la forme associative. Deux axes obligatoires : activité et projet.".into();
    d.plan_version = "ANC 2018-06".into();
    add_tiers(&mut d, "T1", "ADH001", "Adhérent·e — prélèvement", "autre", "411");
    add_tiers(&mut d, "T2", "FOU010", "Fournisseur Ateliers & Cie", "fournisseur", "401");
    add_tiers(&mut d, "T3", "FIN001", "Ville de Lyon", "autre", "411");
    d.banques.push(Banque {
        id: "BQ1".into(),
        nom: "Crédit Coopératif — compte association".into(),
        iban: "FR76 1027 8000 0100 0000 9876 543".into(),
        compte: "512".into(),
        actif: true,
    });
    d.axes = vec![
        Axe { id: "activite".into(), libelle: "Activité".into(), obligatoire: true, comptes: vec!["6".into(), "7".into()] },
        Axe { id: "projet".into(), libelle: "Projet".into(), obligatoire: true, comptes: vec!["6".into(), "7".into()] },
        Axe { id: "financeur".into(), libelle: "Financeur (facultatif)".into(), obligatoire: false, comptes: vec!["7".into()] },
    ];
    d.projets = vec![
        Projet { code: "PRJ-PRINTEMPS-25".into(), nom: "Saison culturelle — printemps 2025".into(), statut: "actif".into() },
        Projet { code: "PRJ-ETE-25".into(), nom: "Saison culturelle — été 2025".into(), statut: "actif".into() },
    ];
    d.sections = vec![
        Section::new("activite", "ateliers", "Ateliers"),
        Section::new("activite", "accueil", "Accueil"),
        Section::new("activite", "formation", "Formation"),
        Section { projet: "PRJ-PRINTEMPS-25".into(), ..Section::new("projet", "printemps", "Printemps 2025") },
        Section { projet: "PRJ-ETE-25".into(), ..Section::new("projet", "ete", "Été 2025") },
        Section::new("financeur", "ville", "Ville de Lyon"),
        Section::new("financeur", "mecenat", "Mécénat"),
    ];
    d.modeles_analytique = vec![ModeleVentilation {
        id: "MV-000001".into(),
        nom: "Activité — ateliers 60 / accueil 40".into(),
        axe: "activite".into(),
        parts: vec![
            PartModeleVentilation { section: "ateliers".into(), poids: 60 },
            PartModeleVentilation { section: "accueil".into(), poids: 40 },
        ],
    }];

    let e = begin(&mut d, "AN", Date::new(2025, 1, 1), "Reprise du fonds associatif", "AN-2025", DocType::Ouverture, "", "");
    line(&mut d, &e, "512", "", "Fonds associatif disponible", 1200000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "102", "", "Fonds associatif sans droit de reprise", 0, 1200000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "VE", Date::new(2025, 1, 15), "Subvention de fonctionnement 2025", "SUB-2025-01", DocType::Autre, "", "SUBVENTION");
    line(&mut d, &e, "512", "", "Subvention reçue", 800000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "74", "", "Subvention Ville de Lyon", 0, 800000, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "accueil", 500000),
        vent("activite", "ateliers", 300000),
        vent("projet", "printemps", 500000),
        vent("projet", "ete", 300000),
        vent("financeur", "ville", 800000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "VE", Date::new(2025, 2, 5), "Cotisations des adhérents", "COT-2025", DocType::Autre, "", "COTISATION");
    line(&mut d, &e, "512", "", "Cotisations encaissées", 120000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "756", "", "Cotisations", 0, 120000, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "ateliers", 120000),
        vent("projet", "printemps", 120000),
        vent("financeur", "mecenat", 120000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "VE", Date::new(2025, 3, 10), "Contribution volontaire en numéraire", "CV-2025-01", DocType::Autre, "", "CONTRIBUTION_VOLONTAIRE");
    line(&mut d, &e, "512", "", "Don encaissé", 60000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "7542", "", "Contribution volontaire — accord écrit du donateur", 0, 60000, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "accueil", 60000),
        vent("projet", "ete", 60000),
        vent("financeur", "mecenat", 60000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "AC", Date::new(2025, 4, 3), "Fournitures pour les ateliers", "F-ATL-2025-04", DocType::Achat, "", "FRANCHISE");
    line(&mut d, &e, "512", "", "Paiement fournitures", 0, 250000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "606", "T2", "Achats pour ateliers", 250000, 0, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "ateliers", 250000),
        vent("projet", "printemps", 250000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "AC", Date::new(2025, 5, 15), "Loyer et charges du local", "F-LOY-2025-05", DocType::Achat, "", "FRANCHISE");
    line(&mut d, &e, "512", "", "Loyer payé", 0, 300000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "615", "T2", "Loyer du local associatif", 300000, 0, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "accueil", 180000),
        vent("activite", "ateliers", 120000),
        vent("projet", "printemps", 150000),
        vent("projet", "ete", 150000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "AC", Date::new(2025, 6, 2), "Assurance responsabilité civile", "F-ASS-2025-06", DocType::Achat, "", "FRANCHISE");
    line(&mut d, &e, "401", "T2", "Assurance à payer", 0, 90000, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 6, 30)), vec![]);
    line(&mut d, &e, "616", "T2", "Assurance association", 90000, 0, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "accueil", 90000),
        vent("projet", "printemps", 90000),
    ]);
    val(&mut d, &e)?;

    let e = begin(&mut d, "AC", Date::new(2025, 9, 12), "Honoraires formation", "F-FORM-2025-09", DocType::Achat, "", "FRANCHISE");
    line(&mut d, &e, "401", "T2", "Formateur à payer", 0, 180000, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 10, 12)), vec![]);
    line(&mut d, &e, "622", "T2", "Intervenant formation", 180000, 0, TvaKind::Aucune, 0, 0, None, vec![
        vent("activite", "formation", 180000),
        vent("projet", "ete", 180000),
    ]);
    val(&mut d, &e)?;

    store.save_dossier(&d)?;
    store.touch_registry(&d);
    Ok(d)
}

// ----------------------------------------------------------- education

pub fn seed_education(store: &mut Store) -> Result<Dossier, String> {
    let mut d = base(
        "education-simulation-demo",
        "Lycée Jean-Moulin — atelier pédagogique",
        TypeDossier::Education,
        "2025",
        RegimeTva::Exonere,
        Periodicite::Annuelle,
    );
    d.forme = "Établissement public — simulation".into();
    d.siren = "199000001".into();
    d.siret = "19900000100011".into();
    d.ville = "Ville-École".into();
    d.note = "Dossier strictement pédagogique et fictif. Aucune émission, aucun paiement réel, aucun dépôt fiscal ou social ne peut être effectué depuis ce dossier.".into();
    add_tiers(&mut d, "T1", "FOUEDU", "Fournitures pédagogiques fictives", "fournisseur", "401");
    d.banques.push(Banque {
        id: "BQ1".into(),
        nom: "Banque pédagogique (simulation)".into(),
        iban: "FR00 0000 0000 0000 0000 0000 000".into(),
        compte: "512".into(),
        actif: true,
    });
    let e = begin(&mut d, "AN", Date::new(2025, 1, 1), "Dotation pédagogique fictive", "AN-SIMU", DocType::Ouverture, "", "");
    line(&mut d, &e, "512", "", "Trésorerie simulée", 100000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "102", "", "Fonds de simulation", 0, 100000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &e)?;
    let e = begin(&mut d, "AC", Date::new(2025, 2, 12), "Achat de fournitures — simulation", "SIMU-ACH-001", DocType::Achat, "", "HORS_CHAMP");
    line(&mut d, &e, "606", "T1", "Fournitures pédagogiques", 25000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "401", "T1", "Fournisseur fictif", 0, 25000, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 3, 14)), vec![]);
    val(&mut d, &e)?;
    store.save_dossier(&d)?;
    store.touch_registry(&d);
    Ok(d)
}

// ----------------------------------------------------------- VAT demo

pub fn seed_recette_tva(store: &mut Store) -> Result<Dossier, String> {
    let mut d = base(
        "recette-tva-demo",
        "Jeu de recette — TVA à l'encaissement",
        TypeDossier::Entreprise,
        "2025",
        RegimeTva::Encaissement,
        Periodicite::Mensuelle,
    );
    d.forme = "SARL de démonstration".into();
    d.siren = "823456789".into();
    d.siret = "82345678900015".into();
    d.ville = "Lyon".into();
    d.note = "Scénario de recette : prestation 1 000 € HT, TVA 20 %, acompte 600 € TTC, solde 600 € TTC. Attendu : 100 € de TVA en janvier, 100 € en février. Le régime des débits est simulable sans modifier les écritures.".into();
    add_tiers(&mut d, "T1", "CLI010", "Atelier Bellevue", "client", "411");
    d.banques.push(Banque { id: "BQ1".into(), nom: "Banque de recette".into(), iban: "FR76 0000 0000 0000 0000 0000 001".into(), compte: "512".into(), actif: true });
    let e = begin(&mut d, "AN", Date::new(2025, 1, 1), "Trésorerie de départ", "AN-RECETTE", DocType::Ouverture, "", "");
    line(&mut d, &e, "512", "", "Banque", 100000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "101", "", "Capital", 0, 100000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &e)?;

    let inv = begin(&mut d, "VE", Date::new(2025, 1, 10), "Prestation de conseil", "F-2025-001", DocType::Facture, "", "");
    line(&mut d, &inv, "411", "T1", "Atelier Bellevue", 120000, 0, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 2, 9)), vec![]);
    line(&mut d, &inv, "706", "", "Prestation de conseil", 0, 100000, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &inv, "44571", "", "TVA collectée 20 %", 0, 20000, TvaKind::Collectee, 2000, 100000, None, vec![]);
    val(&mut d, &inv)?;

    let inv_line = d.lignes.iter().find(|l| l.ecriture == inv && l.compte == "411").unwrap().id.clone();
    let pay1 = begin(&mut d, "BQ", Date::new(2025, 1, 20), "Acompte sur facture F-2025-001", "VIR-ACOMPTE", DocType::Reglement, &inv, "");
    line(&mut d, &pay1, "512", "", "Acompte reçu", 60000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    let pay1_line = line(&mut d, &pay1, "411", "T1", "Acompte Atelier Bellevue", 0, 60000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &pay1)?;

    let pay2 = begin(&mut d, "BQ", Date::new(2025, 2, 15), "Solde facture F-2025-001", "VIR-SOLDE", DocType::Reglement, &inv, "");
    line(&mut d, &pay2, "512", "", "Solde reçu", 60000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    let pay2_line = line(&mut d, &pay2, "411", "T1", "Solde Atelier Bellevue", 0, 60000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &pay2)?;
    d.letter(&[inv_line, pay1_line, pay2_line], "Acompte et solde de 600 € chacun")
        .map_err(|e| e.join(" ; "))?;

    store.save_dossier(&d)?;
    store.touch_registry(&d);
    Ok(d)
}

// ----------------------------------------------------------- bank demo

pub fn seed_recette_banque(store: &mut Store) -> Result<Dossier, String> {
    let mut d = base(
        "recette-banque-demo",
        "Jeu de recette — rapprochement bancaire",
        TypeDossier::Entreprise,
        "2025",
        RegimeTva::Debits,
        Periodicite::Mensuelle,
    );
    d.forme = "EURL de démonstration".into();
    d.siren = "834567890".into();
    d.siret = "83456789000018".into();
    d.ville = "Lyon".into();
    d.note = "Scénario : relevé 1 000 € au départ, encaissement 700 € pointé sur le règlement existant, frais 20 € à comptabiliser, solde final 1 680 €. Un écart de solde bloque la clôture du rapprochement.".into();
    add_tiers(&mut d, "T1", "CLI020", "Client Banque Démo", "client", "411");
    d.banques.push(Banque { id: "BQ1".into(), nom: "Banque de recette".into(), iban: "FR76 0000 0000 0000 0000 0000 002".into(), compte: "512".into(), actif: true });
    let e = begin(&mut d, "AN", Date::new(2025, 1, 1), "Solde bancaire de départ", "AN-BANQUE", DocType::Ouverture, "", "");
    line(&mut d, &e, "512", "", "Banque", 100000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &e, "101", "", "Capital", 0, 100000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &e)?;

    let inv = begin(&mut d, "VE", Date::new(2025, 1, 5), "Prestation facturée 700 € TTC", "F-BQ-001", DocType::Facture, "", "");
    line(&mut d, &inv, "411", "T1", "Client Banque Démo", 70000, 0, TvaKind::Aucune, 0, 0, Some(Date::new(2025, 1, 31)), vec![]);
    line(&mut d, &inv, "706", "", "Prestation", 0, 58333, TvaKind::Aucune, 0, 0, None, vec![]);
    line(&mut d, &inv, "44571", "", "TVA collectée 20 %", 0, 11667, TvaKind::Collectee, 2000, 58333, None, vec![]);
    val(&mut d, &inv)?;
    let inv_line = d.lignes.iter().find(|l| l.ecriture == inv && l.compte == "411").unwrap().id.clone();
    let pay = begin(&mut d, "BQ", Date::new(2025, 1, 15), "Encaissement client", "VIR-BQ-001", DocType::Reglement, &inv, "");
    let bank_line = line(&mut d, &pay, "512", "", "Encaissement", 70000, 0, TvaKind::Aucune, 0, 0, None, vec![]);
    let pay_line = line(&mut d, &pay, "411", "T1", "Règlement client", 0, 70000, TvaKind::Aucune, 0, 0, None, vec![]);
    val(&mut d, &pay)?;
    d.letter(&[inv_line, pay_line.clone()], "Règlement total")
        .map_err(|e| e.join(" ; "))?;

    let releve_id = d.next_id("R");
    d.releves.push(Releve {
        id: releve_id.clone(),
        compte: "512".into(),
        iban: "FR76 0000 0000 0000 0000 0000 002".into(),
        debut: Date::new(2025, 1, 1),
        fin: Date::new(2025, 1, 31),
        solde_initial: 100000,
        solde_final: 168000,
        fichier: "releve-banque-2025-01.csv".into(),
        sha: String::new(),
        importe_le: now_iso(),
        origine: "démonstration".into(),
    });
    let op1 = d.next_id("O");
    d.operations.push(Operation {
        id: op1.clone(),
        releve: releve_id.clone(),
        date_op: Date::new(2025, 1, 15),
        date_valeur: Date::new(2025, 1, 15),
        libelle: "VIR CLIENT BANQUE DEMO".into(),
        reference: "VIR-BQ-001".into(),
        montant: 70000,
        pointage_ligne: bank_line.clone(),
        rapproche: String::new(),
        kind: "normal".into(),
    });
    let op2 = d.next_id("O");
    d.operations.push(Operation {
        id: op2,
        releve: releve_id.clone(),
        date_op: Date::new(2025, 1, 31),
        date_valeur: Date::new(2025, 1, 31),
        libelle: "FRAIS DE TENUE DE COMPTE".into(),
        reference: "FRAIS0125".into(),
        montant: -2000,
        pointage_ligne: String::new(),
        rapproche: String::new(),
        kind: "frais".into(),
    });
    let pointage_id = d.next_id("PT");
    d.pointages.push(Pointage {
        id: pointage_id,
        releve: releve_id.clone(),
        operation: op1,
        ligne: bank_line,
        date: now_iso(),
        operateur: "Camille".into(),
        action: "pointer".into(),
    });
    let csv = "date;valeur;libelle;reference;debit;credit\n15/01/2025;15/01/2025;VIR CLIENT BANQUE DEMO;VIR-BQ-001;;700,00\n31/01/2025;31/01/2025;FRAIS DE TENUE DE COMPTE;FRAIS0125;20,00;\n";
    if let Some(r) = d.releves.iter_mut().find(|r| r.id == releve_id) {
        r.sha = sha256_hex(csv.as_bytes());
    }
    write_import_file(store, &d, "releve-banque-2025-01.csv", csv)?;

    store.save_dossier(&d)?;
    store.touch_registry(&d);
    Ok(d)
}

// ---------------------------------------------------------------- loading

pub fn load_demo(store: &mut Store, kind: DemoKind) -> Result<Dossier, String> {
    if store.dossier_dir(kind.id()).join(DB_FILE).file_exists() {
        return store.load_dossier(kind.id());
    }
    match kind {
        DemoKind::Aes => seed_aes(store),
        DemoKind::Association => seed_association(store),
        DemoKind::Education => seed_education(store),
        DemoKind::RecetteTva => seed_recette_tva(store),
        DemoKind::RecetteBanque => seed_recette_banque(store),
    }
}

pub fn demo_exists(store: &Store, kind: DemoKind) -> bool {
    store.dossier_dir(kind.id()).join(DB_FILE).file_exists()
}
