use crate::demo::{self, DemoKind};
use crate::imports;
use crate::model::*;
use crate::store::Store;
use crate::util::*;
use std::fs;
use std::path::PathBuf;

/// Tests write inside the project (target/test-data), which is guaranteed
/// writable for the build; the OS temp folder is not under every sandbox.
fn test_root() -> PathBuf {
    let base = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("target").join("test-data");
    let _ = fs::create_dir_all(&base);
    base
}

fn temp_store(name: &str) -> Store {
    let p = test_root().join(format!("comptaplus-test-{}-{}-{}", name, std::process::id(), now_secs()));
    let _ = fs::remove_dir_all(&p);
    Store::open(p)
}

fn eur(s: &str) -> Cents {
    parse_money(s).unwrap()
}

#[allow(clippy::too_many_arguments)]
fn add_line(d: &mut Dossier, entry: &str, ordre: u32, compte: &str, tiers: &str, debit: Cents, credit: Cents) -> String {
    let id = d.next_id("L");
    d.lignes.push(Ligne {
        id: id.clone(),
        ecriture: entry.into(),
        ordre,
        compte: compte.into(),
        tiers: tiers.into(),
        libelle: "Test".into(),
        debit,
        credit,
        tva_kind: TvaKind::Aucune,
        tva_rate: 0,
        tva_base: 0,
        echeance: None,
        analytique: vec![],
    });
    id
}

fn make_payment(d: &mut Dossier, invoice: &str, amount: Cents, date: Date) -> String {
    let id = d.next_id("E");
    let tiers = d.entry_tiers(invoice);
    d.ecritures.push(Ecriture {
        id: id.clone(),
        numero: String::new(),
        journal: "BQ".into(),
        exercice: d.exercice_courant.clone(),
        date_op: date,
        date_piece: date,
        date_compta: date,
        date_validation: None,
        libelle: format!("Règlement facture {}", invoice),
        reference: format!("PAY-{}", invoice),
        statut: Statut::Brouillon,
        origine: "test".into(),
        doc_type: DocType::Reglement,
        doc_id: "PAY".into(),
        parent: invoice.into(),
        source_key: String::new(),
        source_rev: 0,
        extourne_de: String::new(),
        extourne_par: String::new(),
        exoneration: String::new(),
        created_at: now_iso(),
        validated_by: String::new(),
        note: String::new(),
        hash: String::new(),
    });
    add_line(d, &id, 0, "512", "", amount, 0);
    add_line(d, &id, 1, "411", &tiers, 0, amount);
    d.validate_ecriture(&id).expect("payment validates");
    id
}

fn import_aes(store: &Store, d: &mut Dossier) -> imports::ImportReport {
    let path = store.dossier_dir(&d.id).join("imports").join("aes-gestionplus-2025.csv");
    let text = fs::read_to_string(&path).unwrap();
    imports::apply_gp(store, d, &text, &path).unwrap()
}

#[test]
fn aes_opening_balances_and_reprise() {
    let mut store = temp_store("aesopening");
    let d = demo::seed_aes(&mut store).unwrap();
    let opening = d
        .ecritures
        .iter()
        .find(|e| e.doc_type == DocType::Ouverture)
        .expect("ouverture");
    let (deb, cred) = d.entry_totals(&opening.id);
    assert_eq!(deb, eur("204 186,50"));
    assert_eq!(cred, eur("204 186,50"));
    assert_eq!(d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("29 970,00"));
    assert_eq!(d.account_balance("2025", "3700", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("39 076,50"));
    assert_eq!(d.account_balance("2025", "411", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("18 600,00"));
    assert_eq!(d.account_balance("2025", "401", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).1, eur("17 460,00"));
    // The reprise is not counted twice if reloaded.
    let loaded = store.load_dossier(&d.id).unwrap();
    assert_eq!(loaded.ecritures.len(), d.ecritures.len());
    assert_eq!(loaded.open_items("2025", "T3").len(), 1);
}

#[test]
fn gestion_plus_import_is_idempotent_and_revision_is_a_conflict() {
    let mut store = temp_store("importgp");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let rep = import_aes(&store, &mut d);
    assert_eq!(rep.new_entries, 2, "invoice + credit note, devis/provisoire excluded");
    assert_eq!(rep.excluded, 2);
    assert_eq!(rep.duplicates, 0);
    let entries: Vec<String> = d
        .ecritures
        .iter()
        .filter(|e| e.origine == "gestion_plus")
        .map(|e| e.id.clone())
        .collect();
    assert_eq!(entries.len(), 2);
    for id in &entries {
        d.validate_ecriture(id).expect("import draft validates");
    }
    let invoice = d
        .ecritures
        .iter()
        .find(|e| e.doc_type == DocType::Facture && e.origine == "gestion_plus")
        .unwrap()
        .id
        .clone();
    let avoir = d
        .ecritures
        .iter()
        .find(|e| e.doc_type == DocType::Avoir)
        .unwrap()
        .id
        .clone();
    // 1 200 invoice - 120 credit note = 1 080 due before payment.
    assert_eq!(d.remaining_due(&invoice), eur("1 200,00"));
    let payment = make_payment(&mut d, &invoice, eur("700,00"), Date::new(2025, 2, 10));
    let lines: Vec<String> = d
        .lignes
        .iter()
        .filter(|l| l.ecriture == invoice || l.ecriture == payment || l.ecriture == avoir)
        .filter(|l| l.compte == "411")
        .map(|l| l.id.clone())
        .collect();
    assert_eq!(lines.len(), 3);
    let code = d.letter(&lines, "Règlement et avoir").unwrap();
    assert_eq!(d.remaining_due(&invoice), eur("380,00"));
    assert_eq!(code, "AAA", "premier code de lettrage EBP");
    d.unletter(&code, "Contrôle de recette").unwrap();
    assert_eq!(d.remaining_due(&invoice), eur("1 200,00"));
    // Re-letter for the reimport test.
    let code2 = d.letter(&lines, "Règlement et avoir, second contrôle").unwrap();
    assert_eq!(code2, "AAB", "le code suivant est incrémenté, pas réutilisé");
    assert_eq!(d.remaining_due(&invoice), eur("380,00"));

    let rep2 = import_aes(&store, &mut d);
    assert_eq!(rep2.new_entries, 0);
    assert_eq!(rep2.duplicates, 2);
    assert_eq!(
        d.ecritures.iter().filter(|e| e.origine == "gestion_plus").count(),
        2
    );

    // A changed revision must not replace the validated entry.
    let path = store.dossier_dir(&d.id).join("imports").join("aes-gestionplus-2025.csv");
    let mut text = fs::read_to_string(&path).unwrap();
    text = text.replace("GP-2025-0042;1;", "GP-2025-0042;2;");
    let rep3 = imports::apply_gp(&store, &mut d, &text, &path).unwrap();
    assert_eq!(rep3.new_entries, 0);
    assert!(rep3.conflicts >= 1);
    assert_eq!(
        d.ecritures.iter().filter(|e| e.origine == "gestion_plus").count(),
        2
    );
    assert!(d.audit.iter().any(|a| a.action == "import_conflit"));
}

#[test]
fn vat_form_label_follows_periodicity_and_2027_rule() {
    assert_eq!(formulaire_tva(Periodicite::Mensuelle), "CA3");
    assert_eq!(formulaire_tva(Periodicite::Trimestrielle), "CA3");
    assert_eq!(formulaire_tva(Periodicite::Annuelle), "CA12 / CA12E");
    assert_eq!(formulaire_tva_fichier(Periodicite::Annuelle), "CA12");
    assert_eq!(formulaire_tva_fichier(Periodicite::Mensuelle), "CA3");
    assert!(!periodicite_annuelle_incompatible_2027(
        Periodicite::Annuelle,
        Date::new(2026, 12, 31)
    ));
    assert!(periodicite_annuelle_incompatible_2027(
        Periodicite::Annuelle,
        Date::new(2027, 12, 31)
    ));
    assert!(!periodicite_annuelle_incompatible_2027(
        Periodicite::Mensuelle,
        Date::new(2027, 12, 31)
    ));
}

#[test]
fn vat_cash_vs_debit_and_btp_autoliquidation() {
    let mut store = temp_store("vat");
    let d = demo::seed_recette_tva(&mut store).unwrap();
    let jan = d.tva_brouillon(Date::new(2025, 1, 1), Date::new(2025, 1, 31), None);
    assert_eq!(jan.collectee, eur("100,00"));
    assert_eq!(jan.due, eur("100,00"));
    assert!(jan.coverage_ok, "unclassified: {:?}", jan.unclassified);
    let feb = d.tva_brouillon(Date::new(2025, 2, 1), Date::new(2025, 2, 28), None);
    assert_eq!(feb.collectee, eur("100,00"));
    assert_eq!(feb.due, eur("100,00"));
    let debits_jan = d.tva_brouillon(Date::new(2025, 1, 1), Date::new(2025, 1, 31), Some(RegimeTva::Debits));
    assert_eq!(debits_jan.collectee, eur("200,00"));
    let debits_feb = d.tva_brouillon(Date::new(2025, 2, 1), Date::new(2025, 2, 28), Some(RegimeTva::Debits));
    assert_eq!(debits_feb.collectee, 0);
    // No double VAT on the deposit: total over both periods equals the invoice VAT.
    assert_eq!(jan.collectee + feb.collectee, eur("200,00"));

    let aes = demo::seed_aes(&mut store).unwrap();
    let btp = aes.tva_brouillon(Date::new(2025, 1, 1), Date::new(2025, 1, 31), None);
    assert_eq!(btp.autoliq_collectee, eur("90,00"));
    assert_eq!(btp.autoliq_deductible, eur("90,00"));
    assert_eq!(btp.due, btp.collectee + btp.autoliq_collectee - btp.deductible - btp.autoliq_deductible - btp.credit_anterieur);
}

#[test]
fn ebp_ca3_bottom_line_matches_module_rules() {
    // KE = KB + NC + ND, HD = crédit antérieur, JC = crédit à reporter.
    let mut due = TvaBrouillon {
        fin: Date::new(2026, 3, 31),
        collectee: eur("1 000,00"),
        deductible: eur("400,00"),
        credit_anterieur: eur("100,00"),
        ..Default::default()
    };
    due.compute();
    let bas = due.ca3_bas_de_page();
    assert_eq!(bas.kb, eur("1 000,00"));
    assert_eq!(bas.nc, -eur("400,00"));
    assert_eq!(bas.nd, -eur("100,00"));
    assert_eq!(bas.ke, eur("500,00"));
    assert_eq!(bas.hd, eur("100,00"));
    assert_eq!(bas.jc, 0);
    assert!(!bas.zero_explicite);

    // Un crédit vide KE et part en JC ; depuis 2014 le zéro est explicite.
    let mut credit = TvaBrouillon {
        fin: Date::new(2026, 3, 31),
        collectee: eur("100,00"),
        deductible: eur("400,00"),
        ..Default::default()
    };
    credit.compute();
    let bas = credit.ca3_bas_de_page();
    assert_eq!(bas.ke, 0);
    assert_eq!(bas.jc, eur("300,00"));
    assert!(bas.zero_explicite);

    // Avant le 01/01/2014, ApplyCA3Changes ne force pas le zéro.
    let mut before = TvaBrouillon {
        fin: Date::new(2013, 12, 31),
        collectee: eur("100,00"),
        deductible: eur("400,00"),
        ..Default::default()
    };
    before.compute();
    assert!(!before.ca3_bas_de_page().zero_explicite);
}

#[test]
fn bank_case_1000_700_20_and_duplicate_statement() {
    let mut store = temp_store("banque");
    let mut d = demo::seed_recette_banque(&mut store).unwrap();
    let (deb, cred) = d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 1, 31));
    let ledger = deb - cred;
    assert_eq!(ledger, eur("1 700,00"));
    let releve = d.releves[0].clone();
    let ops_total: Cents = d.operations.iter().filter(|o| o.releve == releve.id).map(|o| o.montant).sum();
    assert_eq!(releve.solde_initial + ops_total, eur("1 680,00"));
    assert_eq!(ledger - (releve.solde_initial + ops_total), eur("20,00"), "frais non comptabilisés");
    // Import the same file: fingerprint duplicate, no new operations.
    let path = store.dossier_dir(&d.id).join("imports").join("releve-banque-2025-01.csv");
    let text = fs::read_to_string(&path).unwrap();
    let map = imports::BankMapping::auto(&text);
    let rep = imports::import_bank_csv(
        &store,
        &mut d,
        "512",
        &releve.iban,
        &text,
        "releve-banque-2025-01.csv",
        &map,
        eur("1 000,00"),
        eur("1 680,00"),
        Date::new(2025, 1, 1),
        Date::new(2025, 1, 31),
    );
    assert_eq!(rep.imported, 0, "same statement reused");
    assert!(rep.duplicates >= 2);
    // Post the bank fee, point it, and the gap disappears.
    let fee = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: fee.clone(),
        numero: String::new(),
        journal: "BQ".into(),
        exercice: "2025".into(),
        date_op: Date::new(2025, 1, 31),
        date_piece: Date::new(2025, 1, 31),
        date_compta: Date::new(2025, 1, 31),
        date_validation: None,
        libelle: "Frais de tenue de compte".into(),
        reference: "FRAIS0125".into(),
        statut: Statut::Brouillon,
        origine: "saisie".into(),
        doc_type: DocType::Frais,
        doc_id: "FRAIS0125".into(),
        parent: String::new(),
        source_key: String::new(),
        source_rev: 0,
        extourne_de: String::new(),
        extourne_par: String::new(),
        exoneration: "HORS_CHAMP".into(),
        created_at: now_iso(),
        validated_by: String::new(),
        note: String::new(),
        hash: String::new(),
    });
    add_line(&mut d, &fee, 0, "627", "", 2000, 0);
    let fee_line = add_line(&mut d, &fee, 1, "512", "", 0, 2000);
    d.validate_ecriture(&fee).unwrap();
    let (deb, cred) = d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 1, 31));
    assert_eq!(deb - cred, eur("1 680,00"));
    assert!(!fee_line.is_empty());
}

#[test]
fn ebp_bank_reconciliation_rules_are_exact() {
    // BankReportLineEntity.GetBankLineAmount (token 0x0600c024).
    assert_eq!(ebp_bank_line_amount(0, 70_000), 70_000);
    assert_eq!(ebp_bank_line_amount(2_000, 0), -2_000);
    assert_eq!(ebp_bank_line_amount(2_000, 70_000), 0);
    assert_eq!(ebp_bank_line_amount(0, 0), 0);

    // BankReconciliationEntity.IsAmountReconciliable (token 0x06007bd8).
    assert!(ebp_is_amount_reconciliable(ModeRapprochement::ParCompte, 70_000, 70_000));
    assert!(!ebp_is_amount_reconciliable(ModeRapprochement::ParCompte, 70_000, -70_000));
    assert!(ebp_is_amount_reconciliable(ModeRapprochement::ParJournal, 70_000, -70_000));
    assert!(!ebp_is_amount_reconciliable(ModeRapprochement::ParJournal, 70_000, 70_001));

    // AutoReconciliationItem.FillMatchCountValue (token 0x0600ed5c).
    assert_eq!(ebp_document_note("VIR-1", "BQ2025-0001", "VIR-1"), 1);
    assert_eq!(ebp_document_note("VIR-1", "VIR-1", "VIR-1"), 3);
    assert_eq!(ebp_document_note("", "VIR-1", "VIR-1"), 0);
    assert_eq!(ebp_document_note("VIR-1", "", ""), 0);

    let mut store = temp_store("recon-ebp");
    let mut d = demo::seed_recette_banque(&mut store).unwrap();
    let releve = d.releves[0].clone();
    let clear = |d: &mut Dossier| {
        for o in d.operations.iter_mut() {
            o.pointage_ligne.clear();
            o.rapproche.clear();
        }
        d.pointages.clear();
    };

    // Par compte: +700,00 on the statement matches the +700,00 bank line.
    clear(&mut d);
    assert_eq!(d.suggest_rapprochements(&releve.id, ModeRapprochement::ParCompte, false), 1);
    let op = d.operations.iter().find(|o| o.montant == 70_000).unwrap();
    let line = d.lignes.iter().find(|l| l.id == op.pointage_ligne).unwrap();
    assert_eq!(line.debit - line.credit, 70_000);

    // Only-if-document option rejects a pair whose reference matches neither
    // the voucher number nor the document number.
    clear(&mut d);
    if let Some(o) = d.operations.iter_mut().find(|o| o.montant == 70_000) {
        o.reference = "INCONNU".into();
    }
    assert_eq!(d.suggest_rapprochements(&releve.id, ModeRapprochement::ParCompte, true), 0);

    // Par journal: the same line is found from an opposite-signed operation.
    clear(&mut d);
    if let Some(o) = d.operations.iter_mut().find(|o| o.montant == 70_000) {
        o.montant = -70_000;
        o.reference = "VIR-BQ-001".into();
    }
    assert_eq!(d.suggest_rapprochements(&releve.id, ModeRapprochement::ParJournal, false), 1);
    let op = d.operations.iter().find(|o| o.montant == -70_000).unwrap();
    let line = d.lignes.iter().find(|l| l.id == op.pointage_ligne).unwrap();
    assert_eq!(line.debit - line.credit, 70_000);
}

#[test]
fn fec_and_opening_generation_are_balanced_and_idempotent() {
    let mut store = temp_store("fec");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let fec = d.build_fec("2025").unwrap();
    assert_eq!(fec.debit, fec.credit);
    assert!(fec.errors.is_empty(), "{:?}", fec.errors);
    assert!(fec.filename.starts_with("812345678FEC20251231"));
    assert!(fec.content.starts_with("JournalCode\tJournalLib\tEcritureNum"));
    assert!(fec.content.contains("EcritureDate"));
    // Generate the opening of 2026, once only.
    let an = d.generer_a_nouveaux().unwrap();
    let (deb, cred) = d.entry_totals(&an);
    assert_eq!(deb, cred);
    assert!(deb >= eur("204 186,50"));
    let bank = d.account_balance("2026", "512", Date::new(2026, 1, 1), Date::new(2026, 1, 1));
    assert_eq!(bank.0 - bank.1, eur("29 970,00"));
    let stock = d.account_balance("2026", "3700", Date::new(2026, 1, 1), Date::new(2026, 1, 1));
    assert_eq!(stock.0 - stock.1, eur("39 076,50"));
    assert!(d.generer_a_nouveaux().is_err(), "no double opening");
    assert_eq!(
        d.ecritures
            .iter()
            .filter(|e| e.exercice == "2026" && e.doc_type == DocType::Ouverture)
            .count(),
        1
    );
}

#[test]
fn ebp_account_number_rules_and_l47a_fec_are_exact() {
    // AccountHelper.CheckAccountTwoDigitBeforeText (0x0600d254).
    assert!(ebp_two_first_chars_are_digits("401"));
    assert!(ebp_two_first_chars_are_digits("40"));
    assert!(!ebp_two_first_chars_are_digits("4A1"));
    assert!(!ebp_two_first_chars_are_digits("A01"));

    // AccountEntity.CheckRootAccountNumber (0x0600ad57).
    assert!(ebp_root_account_number_is_numeric("401"));
    assert!(!ebp_root_account_number_is_numeric("40A"));

    // Messages Account_GeneralAccountNumberTwoDigits / Account_MinimalNumberSizeRequired.
    let bad = ebp_check_general_account_number("4A1");
    assert!(bad.errors.iter().any(|e| e.contains("2 premiers caractères")), "{:?}", bad.errors);
    let short = ebp_check_general_account_number("40");
    assert!(short.errors.is_empty());
    assert!(short.warnings.iter().any(|w| w.contains("supérieure ou égale à 3")), "{:?}", short.warnings);
    let l47 = ebp_check_general_account_number("40A");
    assert!(l47.errors.is_empty());
    assert!(l47.warnings.iter().any(|w| w.contains("L. 47 A")), "{:?}", l47.warnings);

    // AccountHelper.GetAccountNumberL47AFormat (0x0600d21c).
    assert_eq!(ebp_l47a_account_number("401", |_| false), "401");
    assert_eq!(ebp_l47a_account_number("12", |_| false), "12");
    assert_eq!(ebp_l47a_account_number("40A", |_| false), "400A");
    assert_eq!(ebp_l47a_account_number("40A", |n| n == "400A"), "400A1");
    assert_eq!(ebp_l47a_account_number("40A", |n| n == "400A" || n == "400A1"), "400A2");

    // The FEC uses the L. 47 A number and produces the correspondence table.
    let mut store = temp_store("l47a");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let target = d
        .lignes
        .iter()
        .find(|l| {
            l.compte == "401"
                && d.ecriture(&l.ecriture)
                    .map(|e| e.exercice == "2025" && e.statut == Statut::Validee)
                    .unwrap_or(false)
        })
        .map(|l| (l.id.clone(), l.ecriture.clone()))
        .expect("une ligne fournisseur validée");
    d.comptes.push(Compte {
        num: "40A".into(),
        libelle: "Fournisseur — code historique".into(),
        classe: 4,
        collectif: false,
        lettrable: false,
        analytique: false,
        actif: true,
        plan_version: d.plan_version.clone(),
    });
    let line = d.lignes.iter_mut().find(|l| l.id == target.0).unwrap();
    line.compte = "40A".into();
    let e = d.ecritures.iter_mut().find(|e| e.id == target.1).unwrap();
    assert_eq!(e.statut, Statut::Validee);

    let fec = d.build_fec("2025").unwrap();
    assert_eq!(fec.debit, fec.credit);
    assert!(fec.errors.is_empty(), "{:?}", fec.errors);
    assert!(fec.l47a_rows.iter().any(|(a, b)| a == "40A" && b == "400A"), "{:?}", fec.l47a_rows);
    assert!(fec.content.lines().any(|l| l.contains("\t400A\t")), "CompteNum converti attendu");
    assert!(fec.l47a_filename.starts_with("ExportL47A_table_de_correspondance812345678FEC20251231"));
    assert!(fec.l47a_content.contains("N° de compte dans le dossier de Comptabilité"));
    assert!(fec.l47a_content.contains("40A\t400A"));
    assert!(fec.warnings.iter().any(|w| w.contains("L. 47 A")));
}

#[test]
fn gp_import_applies_ebp_account_number_checks() {
    use crate::gp_dossier::{self, ExampleKind};
    let mut pkg = gp_dossier::example_package(ExampleKind::Aes);
    pkg.comptes[0].num = "40A".into();
    let parsed = gp_dossier::parse_gp_dossier(&pkg.to_text(), "l47a.gpdossier").unwrap();
    assert!(
        parsed.warnings.iter().any(|w| w.contains("Compte 40A") && w.contains("L. 47 A")),
        "{:?}",
        parsed.warnings
    );

    pkg.comptes[0].num = "4A1".into();
    let parsed = gp_dossier::parse_gp_dossier(&pkg.to_text(), "bad-account.gpdossier").unwrap();
    assert!(
        parsed.errors.iter().any(|e| e.contains("Compte 4A1") && e.contains("2 premiers caractères")),
        "{:?}",
        parsed.errors
    );
}

#[test]
fn association_two_axes_balance_and_tiers_without_analysis() {
    let mut store = temp_store("assoc");
    let d = demo::seed_association(&mut store).unwrap();
    assert!(d.unallocated_lines("2025").is_empty());
    let reports = d.analyse_par_axe("2025");
    let charges: Cents = d
        .lignes
        .iter()
        .filter(|l| l.compte.starts_with('6'))
        .map(|l| l.debit - l.credit)
        .sum();
    let produits: Cents = d
        .lignes
        .iter()
        .filter(|l| l.compte.starts_with('7'))
        .map(|l| l.credit - l.debit)
        .sum();
    let act = reports.iter().find(|r| r.axe == "activite").unwrap();
    let proj = reports.iter().find(|r| r.axe == "projet").unwrap();
    assert_eq!(act.total_charges, charges);
    assert_eq!(proj.total_charges, charges);
    assert_eq!(act.total_produits, produits);
    assert_eq!(proj.total_produits, produits);
    // The supplier collective line carries no analytic split and the entry still validates.
    let tiers_line = d
        .lignes
        .iter()
        .find(|l| l.compte == "401")
        .expect("401 line");
    assert!(tiers_line.analytique.is_empty());
    let supplier_entry = &tiers_line.ecriture;
    assert!(d.ecriture(supplier_entry).unwrap().statut == Statut::Validee);
}

#[test]
fn analytic_models_split_exactly_and_survive_reopen() {
    let mut store = temp_store("modeles_analytique");
    let mut d = demo::seed_association(&mut store).unwrap();
    assert_eq!(d.modeles_analytique.len(), 1, "le dossier association livre un modèle");
    let parts = d.appliquer_modele_ventilation("MV-000001", 820_000).unwrap();
    assert_eq!(parts.len(), 2);
    assert_eq!(parts.iter().map(|v| v.montant).sum::<Cents>(), 820_000);
    assert_eq!(parts[0].section, "ateliers");
    assert_eq!(parts[0].montant, 492_000);
    assert_eq!(parts[1].section, "accueil");
    assert_eq!(parts[1].montant, 328_000);
    assert_eq!(parts[0].axe, "activite");

    // Trois parts égales : 10 000,00 se répartissent 3 333,33 / 3 333,33 / 3 333,34.
    d.sections.push(Section::new("activite", "boutique", "Boutique"));
    d.modeles_analytique.push(ModeleVentilation {
        id: "MV-TIERS".into(),
        nom: "Trois tiers".into(),
        axe: "activite".into(),
        parts: vec![
            PartModeleVentilation { section: "ateliers".into(), poids: 1 },
            PartModeleVentilation { section: "accueil".into(), poids: 1 },
            PartModeleVentilation { section: "boutique".into(), poids: 1 },
        ],
    });
    let mut tiers = d
        .appliquer_modele_ventilation("MV-TIERS", 10_000)
        .unwrap()
        .into_iter()
        .map(|v| v.montant)
        .collect::<Vec<_>>();
    tiers.sort();
    assert_eq!(tiers, vec![3333, 3333, 3334]);
    assert_eq!(tiers.iter().sum::<Cents>(), 10_000);

    // Un second axe reste indépendant : sa ventilation ne double pas le total.
    d.modeles_analytique.push(ModeleVentilation {
        id: "MV-PROJET".into(),
        nom: "Projet — printemps / été".into(),
        axe: "projet".into(),
        parts: vec![
            PartModeleVentilation { section: "printemps".into(), poids: 70 },
            PartModeleVentilation { section: "ete".into(), poids: 30 },
        ],
    });
    let proj = d.appliquer_modele_ventilation("MV-PROJET", 10_000).unwrap();
    assert_eq!(proj.iter().map(|v| v.montant).sum::<Cents>(), 10_000);
    assert_eq!(proj.iter().find(|v| v.section == "printemps").unwrap().montant, 7_000);

    // Une section devenue inactive bloque l'application, avec un message clair.
    d.sections.iter_mut().find(|s| s.axe == "activite" && s.id == "boutique").unwrap().actif = false;
    let err = d.appliquer_modele_ventilation("MV-TIERS", 100).unwrap_err();
    assert!(err.contains("inactive"), "{err}");

    // Le modèle est persisté avec ses parts et reste propre au dossier.
    store.save_dossier(&d).unwrap();
    let reloaded = store.load_dossier(&d.id).unwrap();
    assert_eq!(reloaded.modeles_analytique.len(), 3);
    let mv = reloaded.modeles_analytique.iter().find(|m| m.id == "MV-000001").unwrap();
    assert_eq!(mv.nom, "Activité — ateliers 60 / accueil 40");
    assert_eq!(mv.total_poids(), 100);
    assert_eq!(reloaded.appliquer_modele_ventilation("MV-000001", 1000).unwrap()[0].montant, 600);
}

#[test]
fn backup_restore_and_isolation() {
    let mut store = temp_store("backup");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let report = store.backup(&mut d).unwrap();
    assert!(report.ok, "{}", report.detail);
    let backups = store.list_backups();
    assert_eq!(backups.len(), 1);
    let restored = store.restore_backup(&report.path, "AES restauré").unwrap();
    assert_ne!(restored.id, d.id);
    assert_eq!(restored.ecritures.len(), d.ecritures.len());
    assert_eq!(restored.lignes.len(), d.lignes.len());
    assert_eq!(restored.pieces.len(), d.pieces.len());
    // Documents are readable from the restored dossier.
    for p in &restored.pieces {
        let bytes = store.read_document(&restored.id, p).expect("document copy");
        assert_eq!(sha256_hex(&bytes), p.sha);
    }
    // Two different dossiers never share data.
    let other = demo::seed_association(&mut store).unwrap();
    assert_ne!(other.id, restored.id);
    let other_loaded = store.load_dossier(&other.id).unwrap();
    assert_ne!(other_loaded.ecritures.len(), d.ecritures.len());
    assert_ne!(other_loaded.entry_totals(&other_loaded.ecritures[0].id), d.entry_totals(&d.ecritures[0].id));
}

#[test]
fn extourne_preserves_original_and_validation_refuses_out_of_period() {
    let mut store = temp_store("extourne");
    let mut d = demo::seed_recette_tva(&mut store).unwrap();
    let inv = d
        .ecritures
        .iter()
        .find(|e| e.doc_type == DocType::Facture)
        .unwrap()
        .clone();
    let before = d.entry_totals(&inv.id);
    let ext = d.extourner(&inv.id, Date::new(2025, 3, 1)).unwrap();
    assert_eq!(d.entry_totals(&inv.id), before);
    assert_eq!(d.ecriture(&inv.id).unwrap().extourne_par, ext);
    assert_eq!(d.ecriture(&ext).unwrap().statut, Statut::Brouillon);
    d.validate_ecriture(&ext).unwrap();
    let (ed, ec) = d.entry_totals(&ext);
    assert_eq!(ed, before.1);
    assert_eq!(ec, before.0);

    let id = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: id.clone(),
        journal: "OD".into(),
        exercice: "2025".into(),
        date_op: Date::new(2026, 1, 2),
        date_piece: Date::new(2026, 1, 2),
        date_compta: Date::new(2026, 1, 2),
        libelle: "Hors période".into(),
        ..Default::default()
    });
    add_line(&mut d, &id, 0, "606", "", 1000, 0);
    add_line(&mut d, &id, 1, "512", "", 0, 1000);
    let check = d.check_ecriture(&id);
    assert!(check.errors.iter().any(|e| e.contains("hors de l'exercice")));

    // Two quick validations get distinct numbers.
    let mut nums = Vec::new();
    for _ in 0..2 {
        let nid = d.next_id("E");
        d.ecritures.push(Ecriture {
            id: nid.clone(),
            journal: "OD".into(),
            exercice: "2025".into(),
            date_op: Date::new(2025, 4, 1),
            date_piece: Date::new(2025, 4, 1),
            date_compta: Date::new(2025, 4, 1),
            libelle: "Contrôle numéro".into(),
            ..Default::default()
        });
        add_line(&mut d, &nid, 0, "606", "", 100, 0);
        add_line(&mut d, &nid, 1, "512", "", 0, 100);
        nums.push(d.validate_ecriture(&nid).unwrap());
    }
    assert_ne!(nums[0], nums[1]);
    // Unbalanced entry is refused by the engine.
    let uid = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: uid.clone(),
        journal: "OD".into(),
        exercice: "2025".into(),
        date_op: Date::new(2025, 4, 2),
        date_piece: Date::new(2025, 4, 2),
        date_compta: Date::new(2025, 4, 2),
        libelle: "Déséquilibre".into(),
        ..Default::default()
    });
    add_line(&mut d, &uid, 0, "606", "", 1000, 0);
    add_line(&mut d, &uid, 1, "512", "", 0, 900);
    assert!(d.validate_ecriture(&uid).is_err());
}

#[test]
fn demo_creation_is_on_demand_and_persistent() {
    let mut store = temp_store("demand");
    assert!(store.registry.is_empty());
    let d = demo::load_demo(&mut store, DemoKind::Aes).unwrap();
    assert_eq!(d.id, "aes-demo");
    assert_eq!(store.registry.len(), 1);
    let again = demo::load_demo(&mut store, DemoKind::Aes).unwrap();
    assert_eq!(again.ecritures.len(), d.ecritures.len());
    let other = demo::load_demo(&mut store, DemoKind::Education).unwrap();
    assert_eq!(other.type_dossier, TypeDossier::Education);
    assert!(store.dossier_dir(&other.id).exists());
}

#[test]
fn pdf_generation_has_a_text_layer() {
    let bytes = crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
        title: "FACTURE".into(),
        number: "TEST-1".into(),
        date: "01/01/2025".into(),
        due: "31/01/2025".into(),
        seller: "Vendeur Fictif".into(),
        seller_details: vec!["Lyon".into()],
        buyer: "Client Fictif".into(),
        buyer_details: vec!["Villeurbanne".into()],
        lines: vec![("Prestation".into(), "1".into(), "100,00 €".into(), "20 %".into(), "100,00 €".into())],
        total_ht: "100,00 €".into(),
        total_tva: "20,00 €".into(),
        total_ttc: "120,00 €".into(),
        vat_detail: "TVA 20 %".into(),
        note: "Document fictif".into(),
    });
    assert!(bytes.starts_with(b"%PDF-1.4"));
    let text = crate::pdf::pdf_text(&bytes);
    assert_eq!(text.pages, 1);
    assert!(text.lines.iter().any(|l| l.contains("TEST-1")));
    assert!(text.lines.iter().any(|l| l.contains("Client Fictif")));
}

#[test]
fn acceptance_first_path_invoice_payment_bank_vat_and_closing() {
    let mut store = temp_store("firstpath");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let rep = import_aes(&store, &mut d);
    assert_eq!(rep.new_entries, 2);
    for id in d
        .ecritures
        .iter()
        .filter(|e| e.origine == "gestion_plus")
        .map(|e| e.id.clone())
        .collect::<Vec<_>>()
    {
        d.validate_ecriture(&id).unwrap();
    }
    let invoice = d
        .ecritures
        .iter()
        .find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Facture)
        .unwrap()
        .id
        .clone();
    let avoir = d
        .ecritures
        .iter()
        .find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Avoir)
        .unwrap()
        .id
        .clone();
    // The invoice and its PDF are linked.
    let doc = d.pieces.iter().find(|p| p.ecritures.contains(&invoice)).expect("invoice PDF linked");
    assert!(doc.nom.ends_with(".pdf"));
    let doc_bytes = store.read_document(&d.id, doc).unwrap();
    assert!(doc_bytes.starts_with(b"%PDF-1.4"));

    let payment = make_payment(&mut d, &invoice, eur("700,00"), Date::new(2025, 2, 10));
    let lines: Vec<String> = d
        .lignes
        .iter()
        .filter(|l| (l.ecriture == invoice || l.ecriture == payment || l.ecriture == avoir) && l.compte == "411")
        .map(|l| l.id.clone())
        .collect();
    d.letter(&lines, "Facture, avoir et règlement").unwrap();
    assert_eq!(d.remaining_due(&invoice), eur("380,00"), "1 200 - 700 - 120");

    let releve = d.releves.first().cloned().expect("statement");
    let payment_line = d
        .lignes
        .iter()
        .find(|l| l.ecriture == payment && l.compte == "512")
        .unwrap()
        .id
        .clone();
    for o in d.operations.iter_mut().filter(|o| o.releve == releve.id && o.montant > 0) {
        o.pointage_ligne = payment_line.clone();
    }
    // Post the 20 € bank fee and point it.
    let fee = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: fee.clone(),
        journal: "BQ".into(),
        exercice: "2025".into(),
        date_op: Date::new(2025, 2, 28),
        date_piece: Date::new(2025, 2, 28),
        date_compta: Date::new(2025, 2, 28),
        libelle: "Frais de tenue de compte".into(),
        reference: "FRAIS0225".into(),
        doc_type: DocType::Frais,
        exoneration: "HORS_CHAMP".into(),
        created_at: now_iso(),
        ..Default::default()
    });
    add_line(&mut d, &fee, 0, "627", "", 2000, 0);
    let fee_bank_line = add_line(&mut d, &fee, 1, "512", "", 0, 2000);
    d.validate_ecriture(&fee).unwrap();
    for o in d.operations.iter_mut().filter(|o| o.releve == releve.id && o.montant < 0) {
        o.pointage_ligne = fee_bank_line.clone();
    }
    let (bd, bc) = d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 2, 28));
    assert_eq!(bd - bc, eur("30 650,00"), "29 970 + 700 - 20");
    let total: Cents = d.operations.iter().filter(|o| o.releve == releve.id).map(|o| o.montant).sum();
    assert_eq!(releve.solde_initial + total, eur("30 650,00"));
    d.rapprochements.push(Rapprochement {
        id: "RP-TEST".into(),
        releve: releve.id.clone(),
        date: now_iso(),
        statut: "cloture".into(),
        ecart: 0,
        operateur: "Camille".into(),
        detail: "Écart nul".into(),
    });
    for p in &mut d.pieces {
        p.statut = "classee".into();
    }
    let vat = d.tva_brouillon(Date::new(2025, 2, 1), Date::new(2025, 2, 28), None);
    assert!(vat.coverage_ok, "{:?}", vat.unclassified);
    assert_eq!(vat.collectee, eur("96,67"), "TVA sur 700 € TTC encaissés, moins l'avoir de 20 €");
    d.save_tva_snapshot(vat);
    let fec = d.build_fec("2025").unwrap();
    assert_eq!(fec.debit, fec.credit);
    assert!(fec.errors.is_empty());

    let backup = store.backup(&mut d).unwrap();
    assert!(backup.ok, "{}", backup.detail);
    let closed = d.close_exercice(Date::new(2025, 12, 31), &backup.path).unwrap();
    assert_eq!(closed.total_debit, closed.total_credit);
    assert_eq!(d.exercice_courant, "2026");
    let an = d
        .ecritures
        .iter()
        .find(|e| e.exercice == "2026" && e.doc_type == DocType::Ouverture)
        .expect("opening 2026");
    let (ad, ac) = d.entry_totals(&an.id);
    assert_eq!(ad, ac);
    d.exercice_courant = "2025".into();
    assert!(d.close_exercice(Date::new(2025, 12, 31), &backup.path).is_err(), "closing twice is refused");
    d.exercice_courant = "2026".into();
    assert_eq!(d.ecritures.iter().filter(|e| e.exercice == "2026" && e.doc_type == DocType::Ouverture).count(), 1);
}

#[test]
fn ui_actions_drive_import_and_guided_payment_then_lettering() {
    use crate::app::{App, QuickKind};
    let mut store = temp_store("ui-actions");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    assert!(app.dossier.is_some());
    app.open_gp_import();
    assert!(app.gp.preview.as_ref().map(|p| p.rows.len()).unwrap_or(0) >= 2);
    app.gp.validate_after = true;
    app.apply_gp_import();
    let d = app.dossier.as_ref().unwrap();
    let invoice = d
        .ecritures
        .iter()
        .find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Facture)
        .expect("invoice imported by the UI action")
        .id
        .clone();
    assert_eq!(d.ecriture(&invoice).unwrap().statut, Statut::Validee);
    app.open_quick(QuickKind::Encaissement, Some(&invoice));
    app.quick.amount = "700,00".into();
    app.quick.label = "Règlement facture GP-2025-0042".into();
    app.quick.date = "2025-02-10".into();
    app.quick_create();
    let d = app.dossier.as_ref().unwrap();
    let payment = d
        .ecritures
        .iter()
        .find(|e| e.origine == "saisie_guidee" && e.doc_type == DocType::Reglement && e.parent == invoice)
        .expect("guided payment")
        .id
        .clone();
    assert_eq!(d.ecriture(&payment).unwrap().statut, Statut::Validee);
    let lines: Vec<String> = d
        .lignes
        .iter()
        .filter(|l| (l.ecriture == invoice || l.ecriture == payment) && l.compte == "411")
        .map(|l| l.id.clone())
        .collect();
    let mut d = app.dossier.take().unwrap();
    d.letter(&lines, "Parcours UI").unwrap();
    assert_eq!(d.remaining_due(&invoice), eur("500,00"), "1 200 - 700 sans avoir");
    app.dossier = Some(d);
}

#[test]
fn guided_entry_can_take_a_ttc_amount_like_ebp() {
    use crate::app::{App, QuickKind};
    let mut store = temp_store("ui-ttc");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    app.open_quick(QuickKind::Vente, None);
    app.quick.amount = "1 200,00".into();
    app.quick.label = "Prestation TTC".into();
    app.quick.date = "2025-03-05".into();
    app.quick.ttc = true;
    app.quick_create();
    let d = app.dossier.as_ref().unwrap();
    let entry = d
        .ecritures
        .iter()
        .find(|e| e.libelle == "Prestation TTC")
        .expect("TTC guided entry");
    let lines: Vec<&Ligne> = d.lignes.iter().filter(|l| l.ecriture == entry.id).collect();
    let debit: Cents = lines.iter().map(|l| l.debit).sum();
    let credit: Cents = lines.iter().map(|l| l.credit).sum();
    assert_eq!(debit, credit);
    assert_eq!(debit, eur("1 200,00"));
    assert_eq!(entry.statut, Statut::Validee);
    assert_eq!(lines.iter().find(|l| l.compte == "411").unwrap().debit, eur("1 200,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "706").unwrap().credit, eur("1 000,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "44571").unwrap().credit, eur("200,00"));
}

#[test]
fn ebp_vat_and_lettering_rules_are_exact() {
    // EBP EntryLineVatManager.CalculateVatAmount (RVA 0x46b810, token 0x0600fe78).
    assert_eq!(tax_of(eur("1 000,00"), 2000), eur("200,00"));
    // IsVATCalulationOnTTC: a 411/401 line is tax-inclusive.
    assert_eq!(tax_from_ttc(eur("1 200,00"), 2000), eur("200,00"));
    assert_eq!(tax_from_ttc(eur("1 000,00"), 2000), eur("166,67"));
    // subjection × redevability / 10000, as EBP multiplies the two options.
    assert_eq!(tax_of_regulated(eur("1 000,00"), 2000, 50, 100), eur("100,00"));
    // Math.Round(..., 2, MidpointRounding.AwayFromZero), not banker's rounding.
    assert_eq!(div_round_away(5, 10), 1);
    assert_eq!(div_round_away(-5, 10), -1);
    // EBP StringOperations.GetNextTextValue (RVA 0x310aa4, token 0x0600c406).
    assert_eq!(increment_applying_code("AAA", true), "AAB");
    assert_eq!(increment_applying_code("AAZ", true), "ABA");
    assert_eq!(increment_applying_code("AZZ", true), "BAA");
    assert_eq!(increment_applying_code("ZZZ", true), "AAA");
    assert_eq!(increment_applying_code("A9", true), "B0");
    assert_eq!(increment_applying_code("aaa", false), "aab");
    // EBP PCGHelper.GetAccountColor (RVA 0x3b2b78, token 0x0600d4b4).
    assert_eq!(account_rgb("411"), (105, 195, 50));
    assert_eq!(account_rgb("512"), (95, 121, 226));
}

#[test]
fn education_simulation_cannot_transmit_and_fec_is_flagged() {
    let mut store = temp_store("education");
    let d = demo::seed_education(&mut store).unwrap();
    assert!(!d.peut_transmettre());
    let fec = d.build_fec("2025").unwrap();
    assert!(fec.warnings.iter().any(|w| w.contains("Éducation") || w.contains("simulation")));
    let tva = d.tva_brouillon(Date::new(2025, 1, 1), Date::new(2025, 12, 31), None);
    assert!(!d.regime_tva.assujetti());
    assert_eq!(tva.due, 0);
}

#[test]
fn money_always_prints_two_decimal_places() {
    assert_eq!(fmt_money(eur("120,00")), "120,00 €");
    assert_eq!(fmt_money(eur("120,05")), "120,05 €");
    assert_eq!(fmt_money(eur("0,50")), "0,50 €");
    assert_eq!(fmt_money(eur("-12,30")), "-12,30 €");
    assert_eq!(fmt_money_plain(eur("100,00")), "100,00");
    assert_eq!(fmt_money_plain(eur("0,05")), "0,05");
    assert_eq!(fmt_money_plain(eur("1 000,00")), "1\u{202f}000,00");
}

#[test]
fn entry_rows_never_share_a_dropdown_id() {
    // The picture sent by the person showed egui's red "First use of widget ID"
    // overlay over the entry grid: account/supplier dropdowns were keyed by
    // their selected value, so two empty supplier cells collided.
    use crate::screens::saisie::tiers_combo;
    use eframe::egui;

    fn texts(ctx: &egui::Context, d: &Dossier, same_row: bool) -> Vec<String> {
        let raw = egui::RawInput {
            screen_rect: Some(egui::Rect::from_min_size(egui::Pos2::ZERO, egui::vec2(1200.0, 800.0))),
            ..Default::default()
        };
        let mut first = String::new();
        let mut second = String::new();
        let out = ctx.run(raw, |ctx| {
            egui::CentralPanel::default().show(ctx, |ui| {
                ui.horizontal(|ui| {
                    tiers_combo(ui, d, &mut first, 150.0, (0usize, "L1"));
                });
                ui.horizontal(|ui| {
                    let salt = if same_row { (0usize, "L1") } else { (1usize, "L2") };
                    tiers_combo(ui, d, &mut second, 150.0, salt);
                });
            });
        });
        out.shapes
            .iter()
            .filter_map(|cs| match &cs.shape {
                egui::epaint::Shape::Text(t) => Some(t.galley.text().to_string()),
                _ => None,
            })
            .collect()
    }

    let d = Dossier::default();
    let ctx = egui::Context::default();
    // The warning is off by default in release builds; the test needs it on.
    ctx.options_mut(|o| o.warn_on_id_clash = true);
    let warned = texts(&ctx, &d, true);
    assert!(
        warned.iter().any(|t| t.contains("First use of widget")),
        "the test must be able to see egui's clash warning, saw: {warned:?}"
    );

    let ctx = egui::Context::default();
    ctx.options_mut(|o| o.warn_on_id_clash = true);
    let clean = texts(&ctx, &d, false);
    assert!(
        !clean.iter().any(|t| t.contains("use of widget")),
        "two rows showing the same value must keep two distinct widget ids, saw: {clean:?}"
    );
}

#[test]
fn settings_journal_grid_shows_the_real_numbering_modes_without_widget_clashes() {
    use crate::app::App;
    use eframe::egui;

    let mut store = temp_store("settings-journaux");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    app.reglages.tab = 1;
    let ctx = egui::Context::default();
    ctx.options_mut(|o| o.warn_on_id_clash = true);
    let raw = egui::RawInput {
        screen_rect: Some(egui::Rect::from_min_size(egui::Pos2::ZERO, egui::vec2(1480.0, 940.0))),
        ..Default::default()
    };
    let out = ctx.run(raw, |ctx| {
        egui::CentralPanel::default().show(ctx, |ui| {
            crate::screens::reglages::show(&mut app, ui);
        });
    });
    let texts: Vec<String> = out
        .shapes
        .iter()
        .filter_map(|cs| match &cs.shape {
            egui::epaint::Shape::Text(t) => Some(t.galley.text().to_string()),
            _ => None,
        })
        .collect();
    assert!(
        texts.iter().any(|t| t.contains("Numérotation")),
        "la colonne Numérotation doit être visible : {texts:?}"
    );
    assert!(
        texts.iter().any(|t| t.contains("Continue sur l'exercice")),
        "le mode réel d'EBP doit être proposé : {texts:?}"
    );
    assert!(
        !texts.iter().any(|t| t.contains("use of widget")),
        "la grille des journaux ne doit pas partager d'identifiant egui : {texts:?}"
    );
}

#[test]
fn customized_journals_accounts_and_projet_plus_survive_reopen() {
    let mut store = temp_store("custom");
    let mut d = store.create_empty("Dossier personnalisé", TypeDossier::Entreprise, "2025").unwrap();
    // Journal personnalisé : libellé, contrepartie, ajout, désactivation.
    if let Some(bq) = d.journaux.iter_mut().find(|j| j.code == "BQ") {
        bq.libelle = "Banque Crédit Alpine".into();
        bq.compte_contrepartie = "5121".into();
    }
    d.journaux.push(Journal {
        code: "VE2".into(),
        libelle: "Ventes en ligne".into(),
        type_journal: TypeJournal::Vente,
        actif: true,
        compte_contrepartie: "580".into(),
        numerotation: NumerotationJournal::Periode,
    });
    d.journaux.retain(|j| j.code != "CA");
    // Plan personnalisé.
    d.comptes.push(Compte {
        num: "5121".into(),
        libelle: "Banque Crédit Alpine".into(),
        classe: 5,
        collectif: false,
        lettrable: false,
        analytique: false,
        actif: true,
        plan_version: d.plan_version.clone(),
    });
    if let Some(c) = d.comptes.iter_mut().find(|c| c.num == "627") {
        c.libelle = "Services bancaires personnalisés".into();
        c.analytique = false;
    }
    // Analytique et Projet Plus.
    d.axes.push(Axe {
        id: "projet".into(),
        libelle: "Projet".into(),
        obligatoire: true,
        comptes: vec!["6".into(), "7".into()],
    });
    d.projets.push(Projet {
        code: "PRJ-2025-001".into(),
        nom: "Nouveau projet".into(),
        statut: "actif".into(),
    });
    d.sections.push(Section {
        axe: "projet".into(),
        id: "p1".into(),
        libelle: "Phase 1".into(),
        projet: "PRJ-2025-001".into(),
        actif: true,
    });
    let did = d.id.clone();
    d.audit("personnalisation", &did, "Journaux, plan et analytique modifiés.");
    store.save_dossier(&d).unwrap();
    let loaded = store.load_dossier(&d.id).unwrap();
    let bq = loaded.journal("BQ").unwrap();
    assert_eq!(bq.libelle, "Banque Crédit Alpine");
    assert_eq!(loaded.contrepartie("BQ", "512"), "5121");
    assert!(loaded.journal("VE2").is_some());
    assert_eq!(loaded.compte("5121").unwrap().libelle, "Banque Crédit Alpine");
    assert_eq!(loaded.compte("627").unwrap().libelle, "Services bancaires personnalisés");
    let s = loaded.section("projet", "p1").unwrap();
    assert_eq!(s.projet, "PRJ-2025-001");
    assert!(s.actif);
    assert_eq!(loaded.projet("PRJ-2025-001").unwrap().nom, "Nouveau projet");
    assert_eq!(loaded.journal("VE2").unwrap().numerotation, NumerotationJournal::Periode);
}

fn simple_entry(d: &mut Dossier, journal: &str, date: Date, reference: &str) -> String {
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
        libelle: "Test numérotation".into(),
        reference: reference.into(),
        statut: Statut::Brouillon,
        origine: "test".into(),
        doc_type: DocType::Autre,
        doc_id: String::new(),
        parent: String::new(),
        source_key: String::new(),
        source_rev: 0,
        extourne_de: String::new(),
        extourne_par: String::new(),
        exoneration: String::new(),
        created_at: now_iso(),
        validated_by: String::new(),
        note: String::new(),
        hash: String::new(),
    });
    add_line(d, &id, 0, "512", "", 10_000, 0);
    add_line(d, &id, 1, "706", "", 0, 10_000);
    id
}

#[test]
fn journal_numbering_modes_follow_the_extracted_ebp_settings() {
    // Groupes EBP lus dans JournalHelper.get_JournalTypeValues (0x0600d2a4) et
    // JournalEntity.ImpactFromJournalTypeModification (0x06007007).
    assert_eq!(TypeJournal::Achat.ebp_id(), 0);
    assert_eq!(TypeJournal::Vente.ebp_id(), 1);
    assert_eq!(TypeJournal::Banque.ebp_id(), 2);
    assert_eq!(TypeJournal::Caisse.ebp_id(), 2);
    assert_eq!(TypeJournal::ANotaux.ebp_id(), 3);
    assert_eq!(TypeJournal::Od.ebp_id(), 4);
    assert_eq!(TypeJournal::from_tokens("TRÉSORERIE"), Some(TypeJournal::Banque));
    assert_eq!(TypeJournal::from_tokens("OPÉRATIONS DIVERSES"), Some(TypeJournal::Od));
    assert_eq!(TypeJournal::from_tokens("À NOUVEAUX"), Some(TypeJournal::ANotaux));

    let mut store = temp_store("numbering");
    let mut d = store
        .create_empty("Numérotation", TypeDossier::Entreprise, "2025")
        .unwrap();
    assert_eq!(
        d.journal("AN").unwrap().numerotation,
        NumerotationJournal::Manuelle,
        "EBP met les à-nouveaux en numérotation manuelle (VoucherNumbering = 0)"
    );
    assert_eq!(
        d.journal("VE").unwrap().numerotation,
        NumerotationJournal::Exercice,
        "EBP met ventes, achats, trésorerie et OD en continue sur l'exercice (VoucherNumbering = 1)"
    );

    // Continue sur l'exercice : ne se remet pas à zéro au changement de mois.
    let a = simple_entry(&mut d, "VE", Date::new(2025, 1, 5), "");
    let b = simple_entry(&mut d, "VE", Date::new(2025, 2, 5), "");
    assert_eq!(d.validate_ecriture(&a).unwrap(), "VE2025-0001");
    assert_eq!(d.validate_ecriture(&b).unwrap(), "VE2025-0002");

    // Continue sur la période : remise à zéro chaque mois.
    d.journaux
        .iter_mut()
        .find(|j| j.code == "VE")
        .unwrap()
        .numerotation = NumerotationJournal::Periode;
    let c = simple_entry(&mut d, "VE", Date::new(2025, 1, 10), "");
    let e = simple_entry(&mut d, "VE", Date::new(2025, 1, 11), "");
    let f = simple_entry(&mut d, "VE", Date::new(2025, 2, 1), "");
    assert_eq!(d.validate_ecriture(&c).unwrap(), "VE202501-0001");
    assert_eq!(d.validate_ecriture(&e).unwrap(), "VE202501-0002");
    assert_eq!(d.validate_ecriture(&f).unwrap(), "VE202502-0001");

    // Manuelle : le numéro est la référence de pièce ; un doublon est refusé.
    let g = simple_entry(&mut d, "AN", Date::new(2025, 1, 1), "AN-2025");
    assert_eq!(d.validate_ecriture(&g).unwrap(), "AN-2025");
    let h = simple_entry(&mut d, "AN", Date::new(2025, 1, 2), "AN-2025");
    let err = d.validate_ecriture(&h).unwrap_err();
    assert!(
        err.iter().any(|m| m.contains("déjà utilisé")),
        "un numéro manuel en doublon doit être refusé : {err:?}"
    );
    // Sans référence, la numérotation manuelle retombe sur l'exercice.
    let i = simple_entry(&mut d, "AN", Date::new(2025, 1, 3), "");
    assert_eq!(d.validate_ecriture(&i).unwrap(), "AN2025-0001");
}

#[test]
fn ocr_sample_pdf_is_read_and_creates_a_balanced_purchase_draft() {
    let mut store = temp_store("ocr");
    let mut d = demo::seed_aes(&mut store).unwrap();
    let bytes = crate::ocr::sample_invoice_pdf(&d);
    let pdf = crate::pdf::pdf_text(&bytes);
    assert!(pdf.lines.iter().any(|l| l.contains("FA-2025-018")));
    let inv = crate::ocr::analyze(&pdf.lines.join("\n"), &d);
    assert_eq!(inv.tiers_id, "T3", "le fournisseur Matériel Électro Pro est reconnu");
    assert_eq!(inv.numero, "FA-2025-018");
    assert_eq!(inv.total_ht, eur("450,00"));
    assert_eq!(inv.tva, eur("90,00"));
    assert_eq!(inv.total_ttc, eur("540,00"));
    assert_eq!(inv.compte_charge, "606");
    let id = crate::ocr::create_purchase_draft(
        &mut d,
        &crate::ocr::PurchaseInput {
            tiers: inv.tiers_id.clone(),
            compte: inv.compte_charge.clone(),
            date: Date::new(2025, 3, 12),
            echeance: Some(Date::new(2025, 4, 11)),
            reference: inv.numero.clone(),
            libelle: inv.libelle.clone(),
            ttc: inv.total_ttc,
            ht: inv.total_ht,
            tva: inv.tva,
            taux_bp: inv.taux_bp,
            analytique: Vec::new(),
        },
    )
    .unwrap();
    let lines: Vec<Ligne> = d.lignes.iter().filter(|l| l.ecriture == id).cloned().collect();
    assert_eq!(lines.len(), 3);
    assert_eq!(lines.iter().map(|l| l.debit).sum::<Cents>(), eur("540,00"));
    assert_eq!(lines.iter().map(|l| l.credit).sum::<Cents>(), eur("540,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "606").unwrap().debit, eur("450,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "44566").unwrap().debit, eur("90,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "401").unwrap().credit, eur("540,00"));
    let num = d.validate_ecriture(&id).unwrap();
    assert!(!num.is_empty());
    // La TVA n'est comptée qu'une fois : la charge n'est pas marquée déductible.
    let vat = d.tva_brouillon(Date::new(2025, 3, 1), Date::new(2025, 3, 31), None);
    assert_eq!(vat.deductible, eur("90,00"));
    assert_eq!(d.tiers_by_id("T3").unwrap().compte_charge, "606");
    assert_eq!(d.tiers_by_id("T3").unwrap().tva_rate, 2000);
}

#[test]
fn saisie_au_km_creates_and_validates_a_keyboard_entry() {
    use crate::app::{App, KmRow};
    let mut store = temp_store("km");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    app.km.journal = "AC".into();
    app.km.date = "2025-05-05".into();
    app.km.libelle = "Achat saisi au km".into();
    app.km.reference = "KM-001".into();
    app.km.rows = vec![
        KmRow {
            id: "K1".into(),
            compte: "606".into(),
            tiers: "FOU001".into(),
            libelle: "Fournitures".into(),
            debit: "100,00".into(),
            credit: String::new(),
        },
        KmRow {
            id: "K2".into(),
            compte: "401".into(),
            tiers: "FOU001".into(),
            libelle: "Fournisseur".into(),
            debit: String::new(),
            credit: "100,00".into(),
        },
    ];
    app.km.validate = true;
    let id = app.km_create().expect("entry created");
    let d = app.dossier.as_ref().unwrap();
    let e = d.ecriture(&id).unwrap();
    assert_eq!(e.statut, Statut::Validee);
    assert_eq!(e.origine, "saisie_km");
    let lines: Vec<&Ligne> = d.lignes.iter().filter(|l| l.ecriture == id).collect();
    assert_eq!(lines.len(), 2);
    assert_eq!(lines.iter().map(|l| l.debit).sum::<Cents>(), eur("100,00"));
    assert_eq!(lines.iter().map(|l| l.credit).sum::<Cents>(), eur("100,00"));
    assert_eq!(lines.iter().find(|l| l.compte == "401").unwrap().tiers, "T3");
}

#[test]
fn a_document_can_be_attached_directly_to_an_entry() {
    use crate::app::App;
    let mut store = temp_store("attach");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    let entry = app.dossier.as_ref().unwrap().ecritures[0].id.clone();
    let path = test_root().join(format!("facture-attachee-{}.pdf", std::process::id()));
    fs::write(&path, b"%PDF-1.4\nfacture de test\n%%EOF").unwrap();
    assert!(app.attach_document(&entry, &path.to_string_lossy()));
    let d = app.dossier.as_ref().unwrap();
    let piece = d
        .pieces
        .iter()
        .find(|p| p.ecritures.contains(&entry))
        .expect("piece linked to entry");
    assert!(piece.sha.len() == 64);
    assert_eq!(piece.statut, "classee");
    assert!(piece.ecritures.contains(&entry));
    let bytes = app.store.read_document(&d.id, piece).expect("document copied");
    assert_eq!(sha256_hex(&bytes), piece.sha);
    let _ = fs::remove_file(&path);
}

#[test]
fn choosing_a_document_from_the_computer_copies_it_into_the_dossier() {
    use crate::app::App;
    use crate::file_picker::FilePickTarget;
    let mut store = temp_store("choix-document");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    let entry = app.dossier.as_ref().unwrap().ecritures[0].id.clone();

    let entry_doc = test_root().join(format!("piece-choisie-{}.pdf", std::process::id()));
    fs::write(&entry_doc, b"%PDF-1.4\npiece choisie depuis l'ordinateur\n%%EOF").unwrap();
    app.open_document_picker_for_entry(&entry, FilePickTarget::EntryAttach);
    assert!(app.file_picker.open, "le sélecteur doit être ouvert");
    assert_eq!(app.file_picker.entry_id, entry);
    app.pick_document(entry_doc.clone());
    assert!(!app.file_picker.open, "le sélecteur se referme après le choix");
    let d = app.dossier.as_ref().unwrap();
    let attached = d
        .pieces
        .iter()
        .find(|p| p.ecritures.contains(&entry) && p.source == "pièce jointe à la saisie")
        .expect("la pièce choisie est rattachée à l'écriture");
    assert_eq!(attached.sha.len(), 64);
    assert_eq!(sha256_hex(&fs::read(&entry_doc).unwrap()), attached.sha);

    let box_doc = test_root().join(format!("a-classer-{}.png", std::process::id()));
    fs::write(&box_doc, b"not-a-real-png-but-a-local-file").unwrap();
    app.open_document_picker(FilePickTarget::PieceImport);
    app.pick_document(box_doc.clone());
    let d = app.dossier.as_ref().unwrap();
    assert!(d
        .pieces
        .iter()
        .any(|p| p.source == "choisi depuis l'ordinateur" && p.ecritures.is_empty()));
    let _ = fs::remove_file(entry_doc);
    let _ = fs::remove_file(box_doc);
}

#[test]
fn choosing_a_piece_from_gedon_copies_it_and_keeps_its_provenance() {
    use crate::app::App;
    use crate::file_picker::{FilePickTarget, PickSource};
    let mut store = temp_store("choix-gedon");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let mut app = App::new(store, None);
    assert!(app.gedon.is_connected(), "{}", app.gedon.error);
    assert_eq!(app.gedon.docs.len(), 4, "dépôt GED&ON d'exemple indexé");

    let doc = app
        .gedon
        .docs
        .iter()
        .find(|d| d.reference == "GED-2025-0042")
        .cloned()
        .expect("facture fournisseur indexée dans GED&ON");
    let bytes = fs::read(&doc.path).unwrap();

    app.open_gedon_picker(FilePickTarget::PieceImport);
    assert_eq!(app.file_picker.source, PickSource::Gedon);
    assert_eq!(app.file_picker.gedon.docs.len(), 4);
    app.file_picker.gedon_selected = Some(doc.id.clone());
    app.pick_document(doc.path.clone());

    let sha = sha256_hex(&bytes);
    {
        let d = app.dossier.as_ref().unwrap();
        let piece = d
            .pieces
            .iter()
            .find(|p| p.sha == sha)
            .expect("la pièce GED&ON est copiée dans le dossier");
        assert!(piece.source.starts_with("choisi dans GED&ON"), "{}", piece.source);
        assert!(piece.source.contains("Achats / Fournisseurs"), "{}", piece.source);
        assert!(piece.source.contains("GED-2025-0042"), "{}", piece.source);
        assert_eq!(app.store.read_document(&d.id, piece).unwrap(), bytes);
    }

    // Le même document peut être joint directement à une écriture, en gardant
    // la référence GED&ON sur la pièce.
    let entry = app.dossier.as_ref().unwrap().ecritures[0].id.clone();
    let sale = app
        .gedon
        .docs
        .iter()
        .find(|d| d.reference == "GED-2025-0087")
        .cloned()
        .unwrap();
    app.open_gedon_picker_for_entry(&entry, FilePickTarget::EntryAttach);
    assert_eq!(app.file_picker.entry_id, entry);
    app.file_picker.gedon_selected = Some(sale.id.clone());
    app.pick_document(sale.path.clone());
    let d = app.dossier.as_ref().unwrap();
    let attached = d
        .pieces
        .iter()
        .find(|p| p.ecritures.contains(&entry) && p.nom == sale.nom)
        .expect("la pièce GED&ON est rattachée à l'écriture");
    assert!(attached.source.starts_with("pièce jointe depuis GED&ON"), "{}", attached.source);
    assert!(attached.source.contains("Ventes / Clients"), "{}", attached.source);
}

#[test]
fn a_gedon_depot_can_be_linked_from_its_folder() {
    use crate::app::App;
    let mut store = temp_store("gedon-link");
    let demo = demo::seed_aes(&mut store).unwrap();
    store.set_setting("last_dossier", &demo.id);
    let depot = test_root().join(format!("gedon-perso-{}", std::process::id()));
    let _ = fs::remove_dir_all(&depot);
    assert!(crate::gedon::ensure_examples(&depot));
    fs::write(depot.join("achats").join("extra.txt"), b"facture texte").unwrap();
    let mut index = fs::read_to_string(depot.join("index.tsv")).unwrap();
    index.push_str("GED-2025-0999\tachats/extra.txt\tNote fournisseur.txt\tAchats / Fournisseurs\tGED-2025-0999\t2025-04-02\tFournisseur Démo\n");
    fs::write(depot.join("index.tsv"), index).unwrap();
    let mut app = App::new(store, None);
    assert!(app.connect_gedon(&depot.to_string_lossy()));
    assert_eq!(app.store.gedon_depot(), depot);
    assert!(app.store.get_setting("gedon.depot").is_some());
    assert!(app.gedon.is_connected());
    assert!(app.gedon.docs.iter().any(|d| d.nom == "Note fournisseur.txt"));
    let audit = app
        .dossier
        .as_ref()
        .unwrap()
        .audit
        .iter()
        .any(|a| a.action == "gedon_depot");
    assert!(audit, "la liaison d'un dépôt GED&ON est auditée");
    assert!(!app.connect_gedon("Z:\\depot-gedon-inexistant"));
    let _ = fs::remove_dir_all(depot);
}

#[test]
fn settings_and_registry_survive_reopen() {
    let root: PathBuf = test_root().join(format!("comptaplus-test-reopen-{}-{}", std::process::id(), now_secs()));
    let _ = fs::remove_dir_all(&root);
    {
        let mut s = Store::open(root.clone());
        demo::load_demo(&mut s, DemoKind::RecetteTva).unwrap();
        s.set_setting("last_dossier", "recette-tva-demo");
        s.save_settings();
    }
    let mut s = Store::open(root);
    assert_eq!(s.registry.len(), 1);
    assert_eq!(s.get_setting("last_dossier"), Some("recette-tva-demo"));
    assert!(s.load_last().is_some());
}

#[test]
fn gp_dossier_import_brings_identity_exercise_and_all_parameters() {
    use crate::gp_dossier::{self, GpImportChoices, ExampleKind};
    let mut store = temp_store("gpdossier-params");
    let text = gp_dossier::example_text(ExampleKind::Aes);
    let pkg = gp_dossier::parse_gp_dossier(&text, "aes.gpdossier").expect("paquet lisible");
    assert!(pkg.errors.is_empty(), "{:?}", pkg.errors);
    assert_eq!(pkg.entity.siren, "812345678");
    assert_eq!(pkg.entity.exercice, "2025");
    assert_eq!(pkg.entity.debut, Some(Date::new(2025, 1, 1)));
    assert_eq!(pkg.entity.fin, Some(Date::new(2025, 12, 31)));
    assert_eq!(pkg.entity.regime_tva, RegimeTva::Encaissement);
    assert_eq!(pkg.entity.periodicite, Periodicite::Mensuelle);
    assert_eq!(pkg.total_debit(), pkg.total_credit());
    assert_eq!(pkg.total_debit(), eur("204 186,50"));

    let choices = GpImportChoices::default();
    let preview = gp_dossier::analyse(&store, &pkg, &choices, false);
    assert!(preview.can_import, "{:?}", preview.errors);
    let out = gp_dossier::import_gp_dossier(&mut store, &pkg, &choices, false).expect("import");
    assert_eq!(out.counts.iter().find(|(l, _)| l == "Comptes").unwrap().1, pkg.comptes.len());
    assert_eq!(out.counts.iter().find(|(l, _)| l == "Tiers").unwrap().1, 4);

    let mut d = store.load_dossier(&out.dossier_id).unwrap();
    assert_eq!(d.nom, "AES — Atelier Électrique & Services");    assert_eq!(d.forme, "SAS");
    assert_eq!(d.siren, "812345678");
    assert_eq!(d.siret, "81234567800021");
    assert_eq!(d.ville, "69003 Lyon");
    assert_eq!(d.devise, "EUR");
    assert_eq!(d.type_dossier, TypeDossier::Entreprise);
    assert_eq!(d.regime_tva, RegimeTva::Encaissement);
    assert_eq!(d.periodicite, Periodicite::Mensuelle);
    assert_eq!(d.plan_version, "PCG 2025");
    assert_eq!(d.exercices[0].debut, Date::new(2025, 1, 1));
    assert_eq!(d.exercices[0].fin, Date::new(2025, 12, 31));
    assert_eq!(d.gp_package_id, "GP-DOSSIER-AES-2025");
    assert_eq!(d.gp_revision, 3);
    assert_eq!(d.gp_entity_id, "812345678");
    assert!(d.gp_imported_at.starts_with("20"));
    assert_eq!(d.modules.len(), 6);
    assert_eq!(d.comptes.len(), pkg.comptes.len());
    assert_eq!(d.journaux.len(), pkg.journaux.len());
    assert_eq!(d.tiers.len(), 4);
    assert_eq!(d.banques.len(), 1);
    assert_eq!(d.axes.len(), 2);
    assert_eq!(d.sections.len(), 4);
    assert_eq!(d.projets.len(), 2);
    assert_eq!(d.ecritures.len(), 1, "one opening draft, no other entry");
    let opening_id = d.ecritures[0].id.clone();
    {
        let opening = &d.ecritures[0];
        assert_eq!(opening.statut, Statut::Brouillon);
        assert_eq!(opening.origine, "gestion_plus_dossier");
        assert_eq!(opening.journal, "AN");
        assert_eq!(opening.doc_type, DocType::Ouverture);
        let (deb, cred) = d.entry_totals(&opening.id);
        assert_eq!(deb, eur("204 186,50"));
        assert_eq!(cred, eur("204 186,50"));
        assert!(d.imports.iter().any(|i| i.doc_type == "DOSSIER" && i.ecriture == opening.id));
    }
    // Le brouillon d'à-nouveaux ne pèse pas dans la balance avant validation.
    assert_eq!(d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, 0);
    d.validate_ecriture(&opening_id).expect("le brouillon équilibré se valide");
    assert_eq!(d.account_balance("2025", "512", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("29 970,00"));
    assert_eq!(d.account_balance("2025", "3700", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("39 076,50"));
    assert_eq!(d.account_balance("2025", "411", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).0, eur("18 600,00"));
    assert_eq!(d.account_balance("2025", "401", Date::new(2025, 1, 1), Date::new(2025, 1, 1)).1, eur("17 460,00"));

    // Persistance du lien Gestion Plus et des modules.
    store.save_dossier(&d).unwrap();
    let reloaded = store.load_dossier(&d.id).unwrap();
    assert_eq!(reloaded.gp_package_id, "GP-DOSSIER-AES-2025");
    assert_eq!(reloaded.gp_revision, 3);
    assert_eq!(reloaded.modules, d.modules);
}

#[test]
fn gp_dossier_same_package_is_idempotent_and_revision_needs_isolation() {
    use crate::gp_dossier::{self, GpImportChoices, ExampleKind};
    let mut store = temp_store("gpdossier-idem");
    let text = gp_dossier::example_text(ExampleKind::Aes);
    let pkg = gp_dossier::parse_gp_dossier(&text, "aes.gpdossier").unwrap();
    let choices = GpImportChoices::default();
    let first = gp_dossier::import_gp_dossier(&mut store, &pkg, &choices, false).unwrap();
    assert_eq!(store.registry.len(), 1);

    // Réimport strictement identique : aucun nouveau dossier, aucune écriture.
    let again = gp_dossier::parse_gp_dossier(&text, "aes.gpdossier").unwrap();
    let preview = gp_dossier::analyse(&store, &again, &choices, false);
    assert!(preview.already_imported);
    assert!(!preview.can_import);
    let err = gp_dossier::import_gp_dossier(&mut store, &again, &choices, false).unwrap_err();
    assert!(err.contains("déjà importé"));
    assert_eq!(store.registry.len(), 1);
    let unchanged = store.load_dossier(&first.dossier_id).unwrap();
    assert_eq!(unchanged.ecritures.len(), 1);

    // Même paquet, révision différente : conflit, puis copie isolée confirmée.
    let mut revised = again.clone();
    revised.meta.revision = 4;
    revised.entity.ville = "69003 Lyon — révision 4".into();
    revised.hash = sha256_hex(revised.to_text().as_bytes());
    let blocked = gp_dossier::analyse(&store, &revised, &choices, false);
    assert!(blocked.revision_conflict);
    assert!(!blocked.can_import);
    let open = gp_dossier::analyse(&store, &revised, &choices, true);
    assert!(open.can_import, "{:?}", open.errors);
    let second = gp_dossier::import_gp_dossier(&mut store, &revised, &choices, true).unwrap();
    assert_ne!(second.dossier_id, first.dossier_id);
    assert_eq!(store.registry.len(), 2);
    let original = store.load_dossier(&first.dossier_id).unwrap();
    assert_eq!(original.ville, "69003 Lyon", "la révision n'écrase jamais l'original");
    assert_eq!(original.gp_revision, 3);
    let copy = store.load_dossier(&second.dossier_id).unwrap();
    assert_eq!(copy.gp_revision, 4);
    assert!(copy.audit.iter().any(|a| a.action == "import_copie_isolee"));
}

#[test]
fn gp_dossier_same_entity_exercise_is_not_mixed() {
    use crate::gp_dossier::{self, GpImportChoices, ExampleKind};
    let mut store = temp_store("gpdossier-isolation");
    let aes = gp_dossier::example_text(ExampleKind::Aes);
    let pkg = gp_dossier::parse_gp_dossier(&aes, "aes.gpdossier").unwrap();
    let choices = GpImportChoices::default();
    gp_dossier::import_gp_dossier(&mut store, &pkg, &choices, false).unwrap();
    let first_id = store.registry[0].id.clone();

    // Un autre paquet, même SIREN et même exercice : jamais fusionné.
    let mut other = pkg.clone();
    other.meta.package_id = "GP-DOSSIER-AES-2025-B".into();
    other.meta.revision = 1;
    other.hash = sha256_hex(other.to_text().as_bytes());
    let blocked = gp_dossier::analyse(&store, &other, &choices, false);
    assert_eq!(blocked.same_identity_dossier, first_id);
    assert!(!blocked.can_import);
    assert!(blocked.errors.iter().any(|e| e.contains("existe déjà")));
    let confirmed = gp_dossier::analyse(&store, &other, &choices, true);
    assert!(confirmed.can_import, "{:?}", confirmed.errors);
    let second = gp_dossier::import_gp_dossier(&mut store, &other, &choices, true).unwrap();
    assert_ne!(second.dossier_id, first_id);
    let first = store.load_dossier(&first_id).unwrap();
    assert_eq!(first.ecritures.len(), 1, "le premier dossier reste intact");
    let copy = store.load_dossier(&second.dossier_id).unwrap();
    assert_eq!(copy.gp_package_id, "GP-DOSSIER-AES-2025-B");

    // Un dossier association du même exercice reste totalement séparé.
    let assoc = gp_dossier::parse_gp_dossier(&gp_dossier::example_text(ExampleKind::Association), "assoc.gpdossier").unwrap();
    let third = gp_dossier::import_gp_dossier(&mut store, &assoc, &choices, false).unwrap();
    assert_eq!(store.registry.len(), 3);
    let a = store.load_dossier(&third.dossier_id).unwrap();
    assert_eq!(a.type_dossier, TypeDossier::Association);
    assert_eq!(a.axes.len(), 3);
    assert_ne!(a.id, first.id);
    assert!(a.tiers.iter().all(|t| t.code != "CLI001"));
}

#[test]
fn gp_dossier_rejects_unbalanced_or_duplicate_data() {
    use crate::gp_dossier::{self, GpImportChoices, ExampleKind};
    let store = temp_store("gpdossier-invalid");
    let choices = GpImportChoices::default();
    let text = gp_dossier::example_text(ExampleKind::Aes);
    let unbalanced = text.replace("39\u{202f}076,50", "39\u{202f}000,00");
    let pkg = gp_dossier::parse_gp_dossier(&unbalanced, "aes.gpdossier").unwrap();
    let preview = gp_dossier::analyse(&store, &pkg, &choices, false);
    assert!(!preview.can_import);
    assert!(preview.errors.iter().any(|e| e.contains("déséquilibrés")), "{:?}", preview.errors);

    let duplicate = text.replace(
        "[comptes]\nnum\tlibelle\tclasse\tcollectif\tlettrable\tanalytique\tactif\tplan_version\n",
        "[comptes]\nnum\tlibelle\tclasse\tcollectif\tlettrable\tanalytique\tactif\tplan_version\n512\tDoublon\t5\t0\t0\t0\t1\tPCG 2025\n",
    );
    let pkg2 = gp_dossier::parse_gp_dossier(&duplicate, "aes.gpdossier").unwrap();
    assert!(pkg2.errors.iter().any(|e| e.contains("Compte 512 en double")), "{:?}", pkg2.errors);
    let preview2 = gp_dossier::analyse(&store, &pkg2, &choices, false);
    assert!(!preview2.can_import);
}

#[test]
fn gp_dossier_can_skip_opening_balances() {
    use crate::gp_dossier::{self, GpImportChoices, ExampleKind};
    let mut store = temp_store("gpdossier-nobalance");
    let pkg = gp_dossier::parse_gp_dossier(&gp_dossier::example_text(ExampleKind::Aes), "aes.gpdossier").unwrap();
    let mut choices = GpImportChoices::default();
    choices.soldes = false;
    let out = gp_dossier::import_gp_dossier(&mut store, &pkg, &choices, false).unwrap();
    let d = store.load_dossier(&out.dossier_id).unwrap();
    assert!(d.ecritures.is_empty());
    assert!(d.lignes.is_empty());
    assert_eq!(d.comptes.len(), pkg.comptes.len());
    assert_eq!(d.tiers.len(), 4);
}

#[test]
fn gp_dossier_ui_wiring_creates_then_blocks_the_same_package() {
    use crate::app::{App, Screen};
    let store = temp_store("gpdossier-ui");
    let mut app = App::new(store, None);
    assert!(app.dossier.is_none(), "l'assistant part d'un poste sans dossier");
    app.open_gp_dossier_import();
    let preview = app.gp_dossier.preview.as_ref().expect("aperçu chargé");
    assert!(preview.can_import, "{:?}", preview.errors);
    assert_eq!(preview.entity_name, "AES — Atelier Électrique & Services");
    app.apply_gp_dossier_import();
    let d = app.dossier.as_ref().expect("dossier importé et ouvert");
    assert_eq!(d.nom, "AES — Atelier Électrique & Services");
    assert_eq!(app.screen, Screen::Accueil);
    assert!(!app.modal_gp_dossier);
    assert_eq!(app.store.registry.len(), 1);
    let first_id = d.id.clone();

    // Rouvrir le même exemple : l'aperçu signale « déjà importé », et
    // l'action d'import ne crée aucun second dossier.
    app.open_gp_dossier_import();
    let again = app.gp_dossier.preview.as_ref().expect("second aperçu");
    assert!(again.already_imported);
    assert!(!again.can_import);
    app.apply_gp_dossier_import();
    assert_eq!(app.store.registry.len(), 1);
    assert_eq!(app.dossier.as_ref().unwrap().id, first_id);
}

#[test]
fn ebp_prorata_temporis_360_365_and_asset_dotation_are_exact() {
    let d = |s: &str| Date::parse(s).unwrap();

    // Table relevée en exécutant les deux méthodes statiques de l'assembly
    // d'origine (ProrataTemporisHelper, tokens 0x0600cc02 / 0x0600cc03).
    let cases_365: &[(&str, &str, i64)] = &[
        ("2025-01-01", "2025-12-31", 365),
        ("2024-01-01", "2024-12-31", 365),
        ("2024-02-29", "2024-12-31", 307),
        ("2025-07-01", "2025-12-31", 184),
        ("2025-01-15", "2025-02-15", 32),
        ("2025-01-31", "2025-02-28", 29),
        ("2025-01-01", "2025-01-31", 31),
        ("2025-02-01", "2025-02-28", 28),
        ("2025-02-28", "2025-02-28", 1),
        ("2024-02-28", "2024-02-29", 1),
        ("2025-01-31", "2025-02-01", 2),
        ("2025-12-15", "2026-01-15", 32),
    ];
    for (a, b, expected) in cases_365 {
        assert_eq!(ebp_get_days_365(d(a), d(b)), *expected, "365 {a}..{b}");
    }

    let cases_360: &[(&str, &str, i64)] = &[
        ("2025-01-01", "2025-12-31", 360),
        ("2024-01-01", "2024-12-31", 360),
        ("2024-02-29", "2024-12-31", 302),
        ("2025-01-15", "2025-02-15", 31),
        ("2025-01-31", "2025-02-28", 31),
        ("2025-02-01", "2025-02-28", 30),
        ("2025-03-15", "2025-03-15", 1),
        ("2025-02-28", "2025-02-28", 3),
        ("2024-02-28", "2024-02-28", 1),
        ("2024-02-29", "2024-02-29", 2),
        ("2024-02-28", "2024-02-29", 3),
        ("2025-01-30", "2025-03-01", 32),
        ("2025-01-31", "2025-02-01", 2),
        ("2025-04-30", "2025-05-31", 31),
        ("2025-01-01", "2026-01-01", 361),
        ("2025-12-15", "2026-01-15", 31),
    ];
    for (a, b, expected) in cases_360 {
        assert_eq!(ebp_get_days_360(d(a), d(b)), *expected, "360 {a}..{b}");
    }

    // 1 000,00 € sur 1 an, mis en service le 01/07/2025 :
    // 365 jours -> 184/365 = 504,11 € ; 360 jours -> 180/360 = 500,00 €.
    let mut dossier = Dossier::default();
    dossier.exercices.push(Exercice {
        label: "2025".into(),
        debut: Date::new(2025, 1, 1),
        fin: Date::new(2025, 12, 31),
        statut: "ouvert".into(),
    });
    dossier.exercice_courant = "2025".into();
    let base_immo = Immo {
        id: "IM-T".into(),
        libelle: "Test prorata".into(),
        compte: "2183".into(),
        compte_amort: "28183".into(),
        date_service: Date::new(2025, 7, 1),
        base: 100_000,
        duree: 1,
        base_jours: 365,
        methode: "linéaire".into(),
        cession_date: None,
        cession_valeur: 0,
        actif: true,
    };
    let fin = Date::new(2025, 12, 31);
    assert_eq!(dossier.dotation_annuelle(&base_immo, fin), 50_411);
    assert_eq!(dossier.amortissement_cumule(&base_immo, fin), 50_411);
    let immo_360 = Immo { base_jours: 360, ..base_immo.clone() };
    assert_eq!(dossier.dotation_annuelle(&immo_360, fin), 50_000);
    assert_eq!(dossier.amortissement_cumule(&immo_360, fin), 50_000);
}

#[test]
fn analytic_plan_import_is_previewed_idempotent_and_refuses_invention() {
    use crate::plan_analytique;
    let mut store = temp_store("plan-analytique");
    let mut d = demo::seed_association(&mut store).unwrap();
    d.projets.push(Projet { code: "PRJ-NEW".into(), nom: "Nouveau projet fictif".into(), statut: "actif".into() });
    let csv = concat!(
        "axe;libelle_axe;section;libelle_section;projet\n",
        "test-axe;Axe de test;alpha;Section Alpha;\n",
        "test-axe;Axe de test;beta;Section Beta;PRJ-NEW\n",
        "test-fin;Financeur de test;gamma;Section Gamma;\n",
    );
    let preview = plan_analytique::preview_text(csv, "plan.csv", &d);
    assert!(preview.errors.is_empty(), "{:?}", preview.errors);
    assert_eq!(preview.sections_nouvelles(), 3);
    assert_eq!(preview.axes_nouveaux(), 2);
    assert!(preview.is_applicable());
    let before = d.sections.len();
    let (axes, sections) = plan_analytique::apply_plan_analytique(&preview, &mut d).unwrap();
    assert_eq!(axes, 2);
    assert_eq!(sections, 3);
    assert_eq!(d.sections.len(), before + 3);
    assert!(d.audit.iter().any(|a| a.action == "import_plan_analytique"));
    let beta = d.sections.iter().find(|s| s.axe == "test-axe" && s.id == "beta").unwrap();
    assert_eq!(beta.projet, "PRJ-NEW");
    assert!(d.axes.iter().any(|a| a.id == "test-fin" && a.libelle == "Financeur de test"));

    // Réimport à l'identique : rien de nouveau, aucun doublon.
    let again = plan_analytique::preview_text(csv, "plan.csv", &d);
    assert!(again.errors.is_empty(), "{:?}", again.errors);
    assert!(again.is_already_complete());
    assert_eq!(again.sections_nouvelles(), 0);
    let before = d.sections.len();
    let (_, s2) = plan_analytique::apply_plan_analytique(&again, &mut d).unwrap();
    assert_eq!(s2, 0);
    assert_eq!(d.sections.len(), before);

    // Un libellé différent sur une section existante est un conflit, pas un écrasement.
    let conflict = concat!(
        "axe;libelle_axe;section;libelle_section;projet\n",
        "test-axe;Axe de test;alpha;Autre libellé;\n",
    );
    let c = plan_analytique::preview_text(conflict, "conflit.csv", &d);
    assert_eq!(c.conflits(), 1);
    assert!(!c.errors.is_empty());
    let before = d.sections.len();
    assert!(plan_analytique::apply_plan_analytique(&c, &mut d).is_err());
    assert_eq!(d.sections.len(), before);

    // Un projet inconnu n'est jamais créé implicitement.
    let orphan = concat!(
        "axe;libelle_axe;section;libelle_section;projet\n",
        "test-axe;Axe de test;delta;Section Delta;PROJET-QUI-N-EXISTE-PAS\n",
    );
    let o = plan_analytique::preview_text(orphan, "orphelin.csv", &d);
    assert!(!o.errors.is_empty());
    assert!(plan_analytique::apply_plan_analytique(&o, &mut d).is_err());
}

#[test]
fn auxiliary_balance_breaks_the_general_balance_down_by_tiers() {
    let mut store = temp_store("balance-auxiliaire");
    let d = demo::seed_aes(&mut store).unwrap();
    let to = Date::new(2025, 12, 31);
    let general = d.balances_by_account("2025", to);
    let aux = d.balances_by_tiers("2025", to);
    assert!(!aux.is_empty(), "le dossier AES doit avoir des lignes auxiliaires");

    let (g401_d, g401_c) = general.get("401").copied().unwrap_or((0, 0));
    let (g411_d, g411_c) = general.get("411").copied().unwrap_or((0, 0));
    let (mut a401_d, mut a401_c, mut a411_d, mut a411_c) = (0, 0, 0, 0);
    for ((compte, tiers), (dd, cc)) in &aux {
        assert!(!tiers.is_empty(), "aucune ligne auxiliaire sans identifiant de tiers");
        assert!(d.tiers_by_id(tiers).is_some(), "chaque identifiant se résout en fiche tiers");
        if compte == "401" {
            a401_d += *dd;
            a401_c += *cc;
        } else if compte == "411" {
            a411_d += *dd;
            a411_c += *cc;
        }
    }
    assert_eq!((a401_d, a401_c), (g401_d, g401_c));
    assert_eq!((a411_d, a411_c), (g411_d, g411_c));

    // Les lignes sans tiers complètent la balance générale sans être inventées
    // dans la balance auxiliaire.
    let (mut ad, mut ac) = (0, 0);
    for (_, (dd, cc)) in &aux {
        ad += *dd;
        ac += *cc;
    }
    let (mut nd, mut nc) = (0, 0);
    for e in &d.ecritures {
        if e.exercice != "2025" || e.statut != Statut::Validee {
            continue;
        }
        for l in d.lignes_of(&e.id) {
            if l.tiers.is_empty() {
                nd += l.debit;
                nc += l.credit;
            }
        }
    }
    let total_general: (Cents, Cents) = general.values().fold((0, 0), |acc, (x, y)| (acc.0 + x, acc.1 + y));
    assert_eq!((ad + nd, ac + nc), total_general);
}
