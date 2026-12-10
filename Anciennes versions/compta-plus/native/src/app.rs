//! Compta Plus application shell: navigation, dossier selection, actions.

use crate::platform_fs::VirtualPath;

use crate::demo::{self, DemoKind};
use crate::file_picker::{FilePickTarget, FilePicker, PickSource};
use crate::gedon::{self, GedonCatalogue};
use crate::gp_dossier::{self, GpDossierPackage, GpDossierPreview, GpImportChoices};
use crate::imports::{self, BankImportReport, BankMapping, ImportReport};
use crate::model::*;
use crate::screens;
use crate::store::Store;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText, Stroke};
use std::collections::BTreeSet;
use std::path::PathBuf;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Screen {
    #[default]
    Accueil,
    Saisie,
    SaisieKm,
    Pieces,
    Tiers,
    Banque,
    Tva,
    Etats,
    Cloture,
    Reglages,
}

impl Screen {
    pub fn label(self) -> &'static str {
        match self {
            Self::Accueil => "Accueil",
            Self::Saisie => "Saisie",
            Self::SaisieKm => "Saisie au km",
            Self::Pieces => "Pièces",
            Self::Tiers => "Tiers",
            Self::Banque => "Banque",
            Self::Tva => "TVA",
            Self::Etats => "États",
            Self::Cloture => "Clôture",
            Self::Reglages => "Réglages",
        }
    }
    pub fn all() -> [Screen; 10] {
        [
            Self::Accueil,
            Self::Saisie,
            Self::SaisieKm,
            Self::Pieces,
            Self::Tiers,
            Self::Banque,
            Self::Tva,
            Self::Etats,
            Self::Cloture,
            Self::Reglages,
        ]
    }
}

#[derive(Clone, Debug)]
pub struct Toast {
    text: String,
    tone: Tone,
    born: f64,
}

#[derive(Clone, Debug)]
pub struct Shot {
    pub path: PathBuf,
    pub requested: bool,
    pub saved: bool,
}

#[derive(Clone, Debug, Default)]
pub struct GpForm {
    pub path: String,
    pub text: String,
    pub preview: Option<ImportReport>,
    pub report: Option<ImportReport>,
    pub error: String,
    pub validate_after: bool,
}

/// Assistant d'import d'un dossier complet depuis Gestion Plus. Le paquet
/// n'est jamais appliqué avant un aperçu section par section ; la copie
/// isolée reste une confirmation explicite.
#[derive(Clone, Debug)]
pub struct GpDossierForm {
    pub path: String,
    pub text: String,
    pub file_name: String,
    pub package: Option<GpDossierPackage>,
    pub preview: Option<GpDossierPreview>,
    pub choices: GpImportChoices,
    pub allow_copy: bool,
    pub error: String,
}

impl Default for GpDossierForm {
    fn default() -> Self {
        Self {
            path: String::new(),
            text: String::new(),
            file_name: "dossier-gestionplus.gpdossier".into(),
            package: None,
            preview: None,
            choices: GpImportChoices::default(),
            allow_copy: false,
            error: String::new(),
        }
    }
}

#[derive(Clone, Debug)]
pub struct BankForm {
    pub path: String,
    pub text: String,
    pub mapping: BankMapping,
    pub solde_initial: String,
    pub solde_final: String,
    pub debut: String,
    pub fin: String,
    pub report: Option<BankImportReport>,
    pub error: String,
}

impl Default for BankForm {
    fn default() -> Self {
        Self {
            path: String::new(),
            text: String::new(),
            mapping: BankMapping::default(),
            solde_initial: String::new(),
            solde_final: String::new(),
            debut: String::new(),
            fin: String::new(),
            report: None,
            error: String::new(),
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct NewDossierForm {
    pub nom: String,
    pub type_idx: usize,
    pub exercice: String,
    pub regime_idx: usize,
    pub siren: String,
    pub ville: String,
    pub debut: String,
    pub fin: String,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub enum QuickKind {
    Vente,
    Achat,
    Avoir,
    Encaissement,
    Paiement,
    Frais,
    Virement,
    Caisse,
    Od,
}

impl QuickKind {
    pub fn label(&self) -> &'static str {
        match self {
            Self::Vente => "Facture de vente",
            Self::Achat => "Facture d'achat",
            Self::Avoir => "Avoir client",
            Self::Encaissement => "Encaissement client",
            Self::Paiement => "Paiement fournisseur",
            Self::Frais => "Frais bancaires",
            Self::Virement => "Virement interne",
            Self::Caisse => "Mouvement de caisse",
            Self::Od => "Écriture diverse",
        }
    }
    pub fn needs_tiers(&self) -> bool {
        matches!(self, Self::Vente | Self::Avoir | Self::Achat | Self::Encaissement | Self::Paiement)
    }
}

#[derive(Clone, Debug)]
pub struct QuickForm {
    pub kind: QuickKind,
    pub date: String,
    pub amount: String,
    pub label: String,
    pub reference: String,
    pub tiers: String,
    pub rate: usize,
    pub parent: String,
    pub validate: bool,
    pub vat: bool,
    /// EBP rule: a 411/401 amount is tax-inclusive, so the HT base and the
    /// VAT are extracted from the typed amount instead of added to it.
    pub ttc: bool,
}

impl Default for QuickForm {
    fn default() -> Self {
        Self {
            kind: QuickKind::Vente,
            date: String::new(),
            amount: String::new(),
            label: String::new(),
            reference: String::new(),
            tiers: String::new(),
            rate: 1,
            parent: String::new(),
            validate: true,
            vat: true,
            ttc: false,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct EditLine {
    pub id: String,
    pub compte: String,
    pub tiers: String,
    pub libelle: String,
    pub debit: String,
    pub credit: String,
    pub tva_kind: TvaKind,
    pub rate: String,
    pub base: String,
    pub analytique: Vec<VentEdit>,
    pub show_analytique: bool,
}

/// Une ventilation en cours d'édition : le montant reste une chaîne pour que
/// la frappe « 1 000,00 » ne soit pas réinterprétée à chaque caractère.
#[derive(Clone, Debug, Default)]
pub struct VentEdit {
    pub axe: String,
    pub section: String,
    pub montant: String,
}

/// Une ligne de la grille « saisie au km ».
#[derive(Clone, Debug, Default)]
pub struct KmRow {
    pub id: String,
    pub compte: String,
    pub tiers: String,
    pub libelle: String,
    pub debit: String,
    pub credit: String,
}

#[derive(Default)]
pub struct KmState {
    pub journal: String,
    pub date: String,
    pub libelle: String,
    pub reference: String,
    pub rows: Vec<KmRow>,
    pub next_row: u32,
    pub auto_create_accounts: bool,
    pub msg: String,
    pub validate: bool,
}

/// Formulaire OCR : tout est modifiable avant création de l'écriture.
#[derive(Clone, Debug, Default)]
pub struct OcrForm {
    pub path: String,
    pub text: String,
    pub source: String,
    pub note: String,
    pub error: String,
    pub parsed: Option<crate::ocr::OcrInvoice>,
    pub show_text: bool,
    pub fournisseur: String,
    pub tiers: String,
    pub compte: String,
    pub reference: String,
    pub libelle: String,
    pub date: String,
    pub echeance: String,
    pub ttc: String,
    pub ht: String,
    pub tva: String,
    pub rate_idx: usize,
    pub attach_piece: bool,
    pub analytique: Vec<(String, String)>,
    pub piece_id: String,
}

#[derive(Clone, Debug)]
pub struct EntryEditor {
    pub id: String,
    pub is_new: bool,
    pub journal: String,
    pub date: String,
    pub date_piece: String,
    pub libelle: String,
    pub reference: String,
    pub exoneration: String,
    pub lines: Vec<EditLine>,
    pub dirty: bool,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
}

#[derive(Default)]
pub struct SaisieState {
    pub search: String,
    pub journal: String,
    pub statut: String,
    pub selected: Option<String>,
    pub editor: Option<EntryEditor>,
    pub show_audit: bool,
    pub bulk_confirm: bool,
    pub attach_path: String,
}

#[derive(Default)]
pub struct HomeState {
    pub recent_limit: usize,
}

#[derive(Default)]
pub struct PiecesState {
    pub search: String,
    pub filter: String,
    pub selected: Option<String>,
    pub path: String,
    pub link_entry: String,
    pub note: String,
    pub texture: Option<(String, egui::TextureHandle)>,
    pub pdf: Option<crate::pdf::PdfText>,
    pub pdf_sha: String,
}

#[derive(Default)]
pub struct TiersState {
    pub tab: usize,
    pub search: String,
    pub selected: String,
    pub letter_lines: BTreeSet<String>,
    pub note: String,
    pub aging_tiers: String,
    pub new_code: String,
    pub new_nom: String,
    pub new_type: usize,
    pub new_compte: String,
    pub add_open: bool,
}

#[derive(Default)]
pub struct BanqueState {
    pub selected_releve: String,
    pub selected_op: String,
    pub bank_account: String,
    pub form_open: bool,
    pub msg: String,
    /// Mode EBP `ReconciliationMode` : Par compte (1) ou Par journal (2).
    pub mode: ModeRapprochement,
    /// Option EBP `OnlyIfVoucherOrDocumentMatches` (note de document ≥ 1).
    pub only_doc: bool,
}

#[derive(Default)]
pub struct TvaState {
    pub period_index: usize,
    pub initialized: bool,
    pub compare_debits: bool,
    pub selected_snapshot: String,
    pub deposit_date: String,
    pub deposit_ref: String,
    pub show_deposit: bool,
    pub show_history: bool,
}

#[derive(Default)]
pub struct EtatsState {
    pub tab: usize,
    pub search: String,
    pub journal: String,
    pub tiers: String,
    pub from: String,
    pub to: String,
    pub compare: bool,
    /// Balance générale (false) ou balance auxiliaire par tiers (true).
    pub balance_aux: bool,
    pub fec: Option<FecResult>,
    pub export_msg: String,
}

#[derive(Default)]
pub struct ClotureState {
    pub close_date: String,
    pub backup_ready: bool,
    pub backup_path: String,
    pub backup_report: String,
    pub confirm: bool,
    pub result: String,
    pub reg_kind: usize,
    pub reg_amount: String,
    pub reg_label: String,
    pub reg_date: String,
    pub immo_libelle: String,
    pub immo_base: String,
    pub immo_duree: String,
    /// Base du prorata temporis choisie pour la prochaine immobilisation :
    /// 360 ou 365 jours (365 par défaut, comme `CalculType = 1`).
    pub immo_base_jours: u16,
    pub immo_date: String,
    pub immo_compte: String,
    pub immo_amort: String,
    pub show_immo: bool,
}

#[derive(Default)]
pub struct ReglagesState {
    pub tab: usize,
    pub search: String,
    pub new_journal_code: String,
    pub new_journal_lib: String,
    pub new_journal_type: usize,
    pub new_account_num: String,
    pub new_account_lib: String,
    pub new_axis_id: String,
    pub new_axis_lib: String,
    pub new_section_axe: String,
    pub new_section_id: String,
    pub new_section_lib: String,
    pub new_section_projet: String,
    pub new_project_code: String,
    pub new_project_nom: String,
    /// Brouillon de modèle de ventilation : sections de l'axe choisi,
    /// poids et case d'inclusion. Reconstruit quand l'axe change.
    pub new_model_nom: String,
    pub new_model_axe: String,
    pub new_model_parts: Vec<(String, i64, bool)>,
    pub plan_class: String,
    pub plan_show_inactive: bool,
    pub new_user_nom: String,
    pub new_user_role: usize,
    /// Dossier du dépôt GED&ON en cours de saisie dans Réglages → Connecteurs.
    pub gedon_depot: String,
    /// Fichier CSV du plan analytique à analyser avant import.
    pub plan_analytique_path: String,
    /// Aperçu non destructif du dernier fichier analysé.
    pub plan_analytique_preview: Option<crate::plan_analytique::PlanAnalytiqueImport>,
    pub backup_report: String,
    pub restore_path: String,
    pub restore_name: String,
    pub restore_report: String,
    pub connecteur: usize,
}

pub struct App {
    #[cfg(not(target_arch = "wasm32"))]
    updates: crate::updates::UpdateCheck,
    pub store: Store,
    pub dossier: Option<Dossier>,
    pub screen: Screen,
    pub exo: String,
    pub frame: u64,
    pub shot: Option<Shot>,
    toasts: Vec<Toast>,
    pub nav_collapsed: bool,
    pub boot_error: Option<String>,
    pub last_saved: String,
    pub dirty: bool,
    pub data_root: String,
    pub home: HomeState,
    pub saisie: SaisieState,
    pub km: KmState,
    pub ocr: OcrForm,
    pub pieces: PiecesState,
    pub tiers: TiersState,
    pub banque: BanqueState,
    pub tva: TvaState,
    pub etats: EtatsState,
    pub cloture: ClotureState,
    pub reglages: ReglagesState,
    pub new_dossier: NewDossierForm,
    pub gp: GpForm,
    pub gp_dossier: GpDossierForm,
    pub bank: BankForm,
    pub quick: QuickForm,
    pub file_picker: FilePicker,
    /// Dernier état lu du dépôt GED&ON (statut des réglages et onglet du
    /// sélecteur). Rechargé à l'ouverture du sélecteur ou après un changement.
    pub gedon: GedonCatalogue,
    pub modal_new_dossier: bool,
    pub modal_gp: bool,
    pub modal_gp_dossier: bool,
    pub modal_bank: bool,
    pub modal_quick: bool,
    pub modal_ocr: bool,
    pub confirm: Option<ConfirmState>,
    pub show_help: bool,
    pub show_history: bool,
}

#[derive(Clone, Debug)]
pub struct ConfirmState {
    pub title: String,
    pub message: String,
    pub action: ConfirmAction,
    pub confirm_label: String,
    pub danger: bool,
}

#[derive(Clone, Debug)]
pub enum ConfirmAction {
    Extourner(String),
    DeleteDraft(String),
    Unletter(String),
    BulkValidate(Vec<String>),
    CloseExercice,
    BankCreateFees(String),
    BankSuspense(String),
    CloseRapprochement(String),
    Restore,
    Deposit(String),
    CreateBackup,
    LoadDemo(DemoKind),
}

impl App {
    pub fn new(mut store: Store, shot: Option<Shot>) -> Self {
        let mut boot_error = None;
        let mut dossier = None;
        let mut screen = Screen::Accueil;
        let empty_start = std::env::var("COMPTA_START_EMPTY").map(|v| v == "1").unwrap_or(false);
        if shot.is_some() && !empty_start {
            let demo_kind = match std::env::var("COMPTA_DEMO").as_deref() {
                Ok("association") => DemoKind::Association,
                Ok("education") => DemoKind::Education,
                Ok("recette-tva") => DemoKind::RecetteTva,
                Ok("recette-banque") => DemoKind::RecetteBanque,
                _ => DemoKind::Aes,
            };
            match demo::load_demo(&mut store, demo_kind) {
                Ok(d) => {
                    let _ = store.set_setting("last_dossier", &d.id);
                    dossier = Some(d);
                }
                Err(e) => boot_error = Some(e),
            }
        } else if !empty_start {
            if let Some(d) = store.load_last() {
                dossier = Some(d);
            }
        }
        if shot.is_some() {
            if let Ok(s) = std::env::var("COMPTA_START_SCREEN") {
                screen = match s.as_str() {
                    "saisie" => Screen::Saisie,
                    "saisie_km" => Screen::SaisieKm,
                    "pieces" => Screen::Pieces,
                    "tiers" => Screen::Tiers,
                    "banque" => Screen::Banque,
                    "tva" => Screen::Tva,
                    "etats" => Screen::Etats,
                    "cloture" => Screen::Cloture,
                    "reglages" => Screen::Reglages,
                    _ => Screen::Accueil,
                };
            }
        }
        let exo = dossier
            .as_ref()
            .map(|d| d.exercice_courant.clone())
            .unwrap_or_else(|| "2025".into());
        let data_root = store.root.to_string_lossy().to_string();
        let gedon = gedon::load_depot(&store.gedon_depot());
        let is_shot = shot.is_some();
        let km_date = dossier
            .as_ref()
            .and_then(|d| d.exercice(&exo))
            .map(|e| e.debut.iso())
            .unwrap_or_else(|| "2025-01-01".into());
        let km_journal = dossier
            .as_ref()
            .and_then(|d| d.journaux.iter().find(|j| j.actif && j.code == "OD").map(|j| j.code.clone()))
            .unwrap_or_else(|| "OD".into());
        let mut app = Self {
            #[cfg(not(target_arch = "wasm32"))]
            updates: crate::updates::UpdateCheck::new(crate::updates::Channel {
                product: "Compta Plus",
                prefix: "compta-plus-v",
                asset: if cfg!(windows) { "ComptaPlus-Windows-Setup.exe" }
                    else if cfg!(target_os = "macos") { "ComptaPlus-macOS.dmg" }
                    else if cfg!(target_arch = "aarch64") { "ComptaPlus-Chromebook-arm64.deb" }
                    else { "ComptaPlus-Chromebook-amd64.deb" },
                download: "https://alicesavry.github.io/PGI-Plus/#compta-plus",
            }, store.root.join("derniere-version-signalee.txt")),
            store,
            dossier,
            screen,
            exo,
            frame: 0,
            shot,
            toasts: Vec::new(),
            nav_collapsed: false,
            boot_error,
            last_saved: "—".into(),
            dirty: false,
            data_root,
            home: HomeState { recent_limit: 7 },
            saisie: SaisieState::default(),
            km: KmState {
                journal: km_journal,
                date: km_date,
                ..Default::default()
            },
            ocr: OcrForm::default(),
            pieces: PiecesState::default(),
            tiers: TiersState::default(),
            banque: BanqueState::default(),
            tva: TvaState::default(),
            etats: EtatsState::default(),
            cloture: ClotureState { immo_base_jours: 365, ..Default::default() },
            reglages: ReglagesState::default(),
            new_dossier: NewDossierForm { exercice: "2025".into(), ..Default::default() },
            gp: GpForm::default(),
            gp_dossier: GpDossierForm::default(),
            bank: BankForm::default(),
            quick: QuickForm { date: "2025-01-01".into(), ..Default::default() },
            file_picker: FilePicker::default(),
            gedon,
            modal_new_dossier: false,
            modal_gp: false,
            modal_gp_dossier: false,
            modal_bank: false,
            modal_quick: false,
            modal_ocr: false,
            confirm: None,
            show_help: false,
            show_history: false,
        };
        app.reglages.gedon_depot = app.store.gedon_depot().to_string_lossy().to_string();
        if is_shot {
            if let Ok(t) = std::env::var("COMPTA_ETATS_TAB") {
                if let Ok(n) = t.parse::<usize>() {
                    app.screen = Screen::Etats;
                    app.etats.tab = n.min(6);
                }
            }
            if std::env::var("COMPTA_FEC_GENERATE").as_deref() == Ok("1") {
                let generated = app
                    .dossier
                    .as_ref()
                    .and_then(|d| d.build_fec(&app.exo).ok());
                app.etats.fec = generated;
            }
            if let Ok(t) = std::env::var("COMPTA_REGLAGES_TAB") {
                if let Ok(n) = t.parse::<usize>() {
                    app.screen = Screen::Reglages;
                    app.reglages.tab = n.min(9);
                }
            }
            // QA only: montrer la balance auxiliaire et l'aperçu d'un plan
            // analytique dans les captures, sans charger de données réelles.
            if std::env::var("COMPTA_BALANCE_AUX").as_deref() == Ok("1") {
                app.screen = Screen::Etats;
                app.etats.tab = 1;
                app.etats.balance_aux = true;
            }
            if let Ok(path) = std::env::var("COMPTA_PLAN_ANALYTIQUE") {
                let p = PathBuf::from(&path);
                if let (Ok(bytes), Some(d)) = (crate::platform_fs::read(&p), app.dossier.as_ref()) {
                    let name = p
                        .file_name()
                        .map(|x| x.to_string_lossy().to_string())
                        .unwrap_or_else(|| "plan.csv".into());
                    app.reglages.plan_analytique_path = path;
                    app.reglages.plan_analytique_preview =
                        Some(crate::plan_analytique::preview_bytes(&bytes, &name, d));
                }
                app.screen = Screen::Reglages;
                app.reglages.tab = 4;
            }
            // QA only: ouvrir le formulaire d'immobilisation pour vérifier la
            // disposition du sélecteur de base 360/365 dans une capture.
            if std::env::var("COMPTA_OPEN_IMMO").as_deref() == Ok("1") {
                app.cloture.show_immo = true;
            }
            match std::env::var("COMPTA_OPEN_MODAL").as_deref() {
                Ok("gp") => app.open_gp_import(),
                Ok("gp_dossier") => app.open_gp_dossier_import(),
                Ok("bank") => app.modal_bank = true,
                Ok("quick") => app.open_quick(QuickKind::Encaissement, None),
                Ok("editor") => {
                    // QA only: import the Gestion Plus lot and open the credit note so
                    // the entry grid (three lines, two without a supplier) can be shot.
                    app.open_gp_import();
                    app.apply_gp_import();
                    let mut opened = None;
                    if let Some(d) = app.dossier.as_mut() {
                        if let Some(id) = d
                            .ecritures
                            .iter()
                            .find(|e| e.reference == "GP-AV-2025-001")
                            .map(|e| e.id.clone())
                        {
                            opened = Some((id.clone(), crate::screens::saisie::editor_from(d, &id)));
                        }
                    }
                    if let Some((id, ed)) = opened {
                        app.saisie.selected = Some(id);
                        app.saisie.editor = Some(ed);
                    }
                    app.modal_gp = false;
                }
                Ok("new") => app.modal_new_dossier = true,
                Ok("file_picker") => {
                    app.open_document_picker(FilePickTarget::PieceImport);
                    if std::env::var("COMPTA_PICKER_SOURCE").as_deref() == Ok("gedon") {
                        app.file_picker.source = PickSource::Gedon;
                        let wanted = std::env::var("COMPTA_PICKER_GEDON_SELECT").unwrap_or_default();
                        if !wanted.is_empty() {
                            if let Some(doc) = app
                                .file_picker
                                .gedon
                                .docs
                                .iter()
                                .find(|d| d.id == wanted || d.nom.contains(&wanted))
                            {
                                app.file_picker.gedon_selected = Some(doc.id.clone());
                            }
                        }
                    }
                    if let Ok(sel) = std::env::var("COMPTA_PICKER_SELECT") {
                        let sel = PathBuf::from(sel);
                        if sel.file_is_file() {
                            app.file_picker.selected = Some(sel);
                        }
                    }
                }
                Ok("ocr") => {
                    app.open_ocr();
                    app.ocr_load_sample();
                }
                Ok("km") => {
                    app.screen = Screen::SaisieKm;
                    app.km_fill_defaults();
                }
                Ok("analytic") => {
                    app.screen = Screen::Reglages;
                    app.reglages.tab = 4;
                }
                _ => {}
            }
            if let Ok(reference) = std::env::var("COMPTA_OPEN_ENTRY") {
                if let Some(d) = app.dossier.as_ref() {
                    if let Some(id) = d
                        .ecritures
                        .iter()
                        .find(|e| e.reference == reference || e.numero == reference)
                        .map(|e| e.id.clone())
                    {
                        app.saisie.selected = Some(id.clone());
                        app.saisie.editor = Some(crate::screens::saisie::editor_from(d, &id));
                        app.screen = Screen::Saisie;
                    }
                }
            }
        }
        app
    }

    pub fn role(&self) -> Role {
        self.dossier.as_ref().map(|d| d.role()).unwrap_or(Role::Lecture)
    }
    pub fn can_edit(&self) -> bool {
        self.role().can_edit()
    }
    pub fn can_validate(&self) -> bool {
        self.role().can_validate()
    }
    pub fn is_education(&self) -> bool {
        self.dossier
            .as_ref()
            .map(|d| d.type_dossier == TypeDossier::Education)
            .unwrap_or(false)
    }
    pub fn ejercicio_bounds(&self) -> (Date, Date) {
        self.dossier
            .as_ref()
            .and_then(|d| d.exercice(&self.exo).cloned())
            .map(|e| (e.debut, e.fin))
            .unwrap_or((Date::new(2025, 1, 1), Date::new(2025, 12, 31)))
    }
    pub fn default_quick_date(&self) -> String {
        let (deb, fin) = self.ejercicio_bounds();
        let today = now_iso()[..10].to_string();
        if let Some(d) = Date::parse(&today) {
            if d >= deb && d <= fin {
                return d.iso();
            }
        }
        fin.iso()
    }

    pub fn toast(&mut self, text: impl Into<String>, tone: Tone) {
        let now = self.frame as f64;
        self.toasts.push(Toast { text: text.into(), tone, born: now });
        if self.toasts.len() > 4 {
            self.toasts.remove(0);
        }
    }

    pub fn save(&mut self) {
        let Some(d) = self.dossier.as_mut() else { return };
        d.updated_at = now_iso();
        match self.store.save_dossier(d) {
            Ok(()) => {
                self.last_saved = format!("{:02}:{:02}", (now_secs() % 86400) / 3600, (now_secs() % 3600) / 60);
                self.dirty = false;
            }
            Err(e) => {
                self.toast(format!("Enregistrement impossible : {e}"), Tone::Red);
                return;
            }
        }
        if let Some(d) = self.dossier.as_ref() {
            self.store.touch_registry(d);
        }
    }

    pub fn load_dossier(&mut self, id: &str) {
        match self.store.load_dossier(id) {
            Ok(d) => {
                self.exo = d.exercice_courant.clone();
                self.dossier = Some(d);
                self.reset_workspace();
                self.store.set_setting("last_dossier", id);
                self.last_saved = "chargé".into();
                self.toast("Dossier chargé — données strictement isolées.", Tone::Green);
            }
            Err(e) => self.toast(format!("Chargement impossible : {e}"), Tone::Red),
        }
    }

    pub fn load_demo(&mut self, kind: DemoKind) {
        match demo::load_demo(&mut self.store, kind) {
            Ok(d) => {
                self.exo = d.exercice_courant.clone();
                self.dossier = Some(d);
                self.reset_workspace();
                self.store.set_setting("last_dossier", kind.id());
                self.screen = Screen::Accueil;
                self.toast(format!("{} chargé dans un dossier isolé.", kind.label()), Tone::Green);
            }
            Err(e) => self.toast(format!("Chargement impossible : {e}"), Tone::Red),
        }
    }

    pub fn reset_workspace(&mut self) {
        self.saisie = SaisieState::default();
        let date = self
            .dossier
            .as_ref()
            .and_then(|d| d.exercice(&self.exo))
            .map(|e| e.debut.iso())
            .unwrap_or_else(|| "2025-01-01".into());
        let journal = self
            .dossier
            .as_ref()
            .and_then(|d| d.journaux.iter().find(|j| j.actif).map(|j| j.code.clone()))
            .unwrap_or_else(|| "OD".into());
        self.km = KmState {
            journal,
            date,
            ..Default::default()
        };
        self.ocr = OcrForm::default();
        self.pieces = PiecesState::default();
        self.tiers = TiersState::default();
        self.banque = BanqueState::default();
        self.tva = TvaState::default();
        self.etats = EtatsState::default();
        self.cloture = ClotureState::default();
        self.reglages = ReglagesState::default();
        self.gp = GpForm::default();
        self.bank = BankForm::default();
        self.confirm = None;
    }

    pub fn open_quick(&mut self, kind: QuickKind, invoice: Option<&str>) {
        self.quick = QuickForm {
            kind,
            date: self.default_quick_date(),
            amount: String::new(),
            label: String::new(),
            reference: String::new(),
            tiers: String::new(),
            rate: 1,
            parent: invoice.unwrap_or("").into(),
            validate: true,
            vat: true,
            ttc: false,
        };
        if let Some(d) = &self.dossier {
            if let Some(inv) = invoice {
                self.quick.tiers = d.entry_tiers(inv);
            } else if let Some(t) = d.tiers.iter().find(|t| t.type_tiers == "client") {
                self.quick.tiers = t.id.clone();
            }
        }
        self.modal_quick = true;
    }

    pub fn quick_create(&mut self) {
        if !self.can_edit() {
            self.toast("Votre rôle ne permet pas de saisir.", Tone::Red);
            return;
        }
        let date = Date::parse(&self.quick.date)
            .unwrap_or_else(|| Date::parse(&self.default_quick_date()).unwrap_or(Date::new(2025, 1, 1)));
        let amount = match parse_money(&self.quick.amount) {
            Some(v) if v > 0 => v,
            _ => {
                self.toast("Montant invalide.", Tone::Red);
                return;
            }
        };
        let rate = [0, 2000, 1000, 550, 210][self.quick.rate.min(4)];
        let label = if self.quick.label.trim().is_empty() {
            self.quick.kind.label().to_string()
        } else {
            self.quick.label.trim().to_string()
        };
        let reference = self.quick.reference.trim().to_string();
        let tiers = self.quick.tiers.clone();
        let parent = self.quick.parent.clone();
        let kind = self.quick.kind.clone();
        let use_vat = self.quick.vat;
        let validate = self.quick.validate;
        let Some(d) = self.dossier.as_mut() else { return };
        let exo = d.exercice_courant.clone();
        // Journaux personnalisés : la contrepartie bancaire ou de caisse vient
        // du journal du dossier, avec 512 / 530 comme valeur de repli.
        let banque = d.contrepartie("BQ", "512");
        let caisse = d.contrepartie("CA", "530");
        // EBP (EntryLineVatManager, RVA 0x46b810): a 411/401 balance-sheet
        // line is tax-inclusive; VAT = round(ttc × rate / (100 + rate), 2,
        // away from zero). Charge/revenue accounts stay on the HT path.
        let on_ttc = self.quick.ttc
            && matches!(kind, QuickKind::Vente | QuickKind::Achat | QuickKind::Avoir);
        let (base, vat, ttc) = if use_vat {
            if on_ttc {
                let vat = tax_from_ttc(amount, rate);
                (amount - vat, vat, amount)
            } else {
                let vat = tax_of(amount, rate);
                (amount, vat, amount + vat)
            }
        } else {
            (amount, 0, amount)
        };
        let mut id = String::new();
        match kind {
            QuickKind::Vente => {
                id = qe(d, "VE", date, &label, &reference, DocType::Facture, &parent, &exo);
                ql(d, &id, 0, "411", &tiers, &label, ttc, 0, TvaKind::Aucune, 0, 0, Some(date.add_days(30)));
                ql(d, &id, 1, "706", "", &label, 0, base, TvaKind::Aucune, 0, 0, None);
                if vat > 0 {
                    ql(d, &id, 2, "44571", "", "TVA collectée", 0, vat, TvaKind::Collectee, rate, base, None);
                }
            }
            QuickKind::Avoir => {
                id = qe(d, "VE", date, &label, &reference, DocType::Avoir, &parent, &exo);
                ql(d, &id, 0, "706", "", &label, base, 0, TvaKind::Aucune, 0, 0, None);
                if vat > 0 {
                    ql(d, &id, 1, "44571", "", "TVA sur avoir", vat, 0, TvaKind::Collectee, rate, base, None);
                }
                ql(d, &id, 2, "411", &tiers, &label, 0, ttc, TvaKind::Aucune, 0, 0, Some(date.add_days(30)));
            }
            QuickKind::Achat => {
                id = qe(d, "AC", date, &label, &reference, DocType::Achat, &parent, &exo);
                ql(d, &id, 0, "607", &tiers, &label, base, 0, TvaKind::Aucune, 0, 0, None);
                if vat > 0 {
                    ql(d, &id, 1, "44566", "", "TVA déductible", vat, 0, TvaKind::Deductible, rate, base, None);
                }
                ql(d, &id, 2, "401", &tiers, &label, 0, ttc, TvaKind::Aucune, 0, 0, Some(date.add_days(30)));
            }
            QuickKind::Encaissement => {
                id = qe(d, "BQ", date, &label, &reference, DocType::Reglement, &parent, &exo);
                ql(d, &id, 0, &banque, "", &label, amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, "411", &tiers, &label, 0, amount, TvaKind::Aucune, 0, 0, None);
            }
            QuickKind::Paiement => {
                id = qe(d, "BQ", date, &label, &reference, DocType::Reglement, &parent, &exo);
                ql(d, &id, 0, "401", &tiers, &label, amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, &banque, "", &label, 0, amount, TvaKind::Aucune, 0, 0, None);
            }
            QuickKind::Frais => {
                id = qe(d, "BQ", date, &label, &reference, DocType::Frais, "", &exo);
                ql(d, &id, 0, "627", "", &label, amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, &banque, "", &label, 0, amount, TvaKind::Aucune, 0, 0, None);
            }
            QuickKind::Virement => {
                id = qe(d, "BQ", date, &label, &reference, DocType::Virement, "", &exo);
                ql(d, &id, 0, &banque, "", "Virement interne — entrée", amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, &banque, "", "Virement interne — sortie", 0, amount, TvaKind::Aucune, 0, 0, None);
            }
            QuickKind::Caisse => {
                id = qe(d, "CA", date, &label, &reference, DocType::Autre, "", &exo);
                ql(d, &id, 0, &caisse, "", &label, amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, &banque, "", &label, 0, amount, TvaKind::Aucune, 0, 0, None);
            }
            QuickKind::Od => {
                id = qe(d, "OD", date, &label, &reference, DocType::Autre, "", &exo);
                ql(d, &id, 0, "471", "", &label, amount, 0, TvaKind::Aucune, 0, 0, None);
                ql(d, &id, 1, &banque, "", &label, 0, amount, TvaKind::Aucune, 0, 0, None);
            }
        }
        let validation = if validate { Some(d.validate_ecriture(&id)) } else { None };
        let _ = d;
        match validation {
            Some(Ok(num)) => {
                self.toast(format!("Écriture {num} créée et validée."), Tone::Green);
            }
            Some(Err(errs)) => {
                self.toast(format!("Brouillon créé, validation refusée : {}", errs.join(" ")), Tone::Gold);
            }
            None => {
                self.toast("Brouillon créé.", Tone::Accent);
            }
        }
        self.modal_quick = false;
        self.saisie.selected = Some(id);
        self.dirty = true;
        self.save();
    }

    // --------------------------------------------------------------- OCR

    pub fn open_ocr(&mut self) {
        self.ocr = OcrForm {
            date: self.default_quick_date(),
            echeance: Date::parse(&self.default_quick_date())
                .map(|d| d.add_days(30).iso())
                .unwrap_or_default(),
            attach_piece: true,
            ..Default::default()
        };
        if let Some(d) = &self.dossier {
            if let Some(t) = d.tiers.iter().find(|t| t.type_tiers == "fournisseur" && t.actif) {
                self.ocr.tiers = t.id.clone();
                self.ocr.fournisseur = t.nom.clone();
                self.ocr.compte = t.compte_charge.clone();
                self.ocr.rate_idx = rate_index(t.tva_rate);
            }
            if let Some(c) = d.comptes.iter().find(|c| c.actif && c.classe == 6) {
                if self.ocr.compte.is_empty() {
                    self.ocr.compte = c.num.clone();
                }
            }
            for axe in d.axes.iter().filter(|a| a.obligatoire) {
                if let Some(s) = d.sections.iter().find(|s| s.axe == axe.id && s.actif) {
                    self.ocr.analytique.push((axe.id.clone(), s.id.clone()));
                }
            }
        }
        self.modal_ocr = true;
    }

    pub fn ocr_load_sample(&mut self) {
        let Some(d) = self.dossier.as_ref() else { return };
        let bytes = crate::ocr::sample_invoice_pdf(d);
        let dir = self.store.dossier_dir(&d.id).join("imports");
        let _ = ensure_dir(&dir);
        let path = dir.join("facture-fournisseur-ocr.pdf");
        if let Err(e) = crate::platform_fs::write(&path, &bytes) {
            self.ocr.error = format!("Exemple non écrit : {e}");
            return;
        }
        self.ocr.path = path.to_string_lossy().to_string();
        self.ocr.parsed = None;
        self.ocr.text.clear();
        self.analyze_ocr();
    }

    pub fn analyze_ocr(&mut self) {
        self.ocr.error.clear();
        let Some(d) = self.dossier.clone() else { return };
        let text = if !self.ocr.text.trim().is_empty() {
            self.ocr.text.clone()
        } else if !self.ocr.path.trim().is_empty() {
            match crate::ocr::extract_text(std::path::Path::new(&self.ocr.path)) {
                Ok(x) => {
                    self.ocr.source = x.source;
                    self.ocr.note = x.note;
                    self.ocr.text = x.text.clone();
                    x.text
                }
                Err(e) => {
                    self.ocr.error = e;
                    return;
                }
            }
        } else {
            self.ocr.error = "Indiquez un fichier ou collez le texte de la facture.".into();
            return;
        };
        let inv = crate::ocr::analyze(&text, &d);
        self.ocr.fournisseur = inv.fournisseur.clone();
        self.ocr.tiers = inv.tiers_id.clone();
        self.ocr.compte = inv.compte_charge.clone();
        self.ocr.reference = inv.numero.clone();
        self.ocr.libelle = inv.libelle.clone();
        self.ocr.date = inv.date.map(|x| x.iso()).unwrap_or_else(|| self.default_quick_date());
        self.ocr.echeance = inv.echeance.map(|x| x.iso()).unwrap_or_default();
        self.ocr.ttc = if inv.total_ttc > 0 { fmt_money_plain(inv.total_ttc) } else { String::new() };
        self.ocr.ht = if inv.total_ht > 0 { fmt_money_plain(inv.total_ht) } else { String::new() };
        self.ocr.tva = if inv.tva > 0 { fmt_money_plain(inv.tva) } else { String::new() };
        self.ocr.rate_idx = rate_index(inv.taux_bp);
        if self.ocr.analytique.is_empty() {
            for axe in d.axes.iter().filter(|a| a.obligatoire) {
                if let Some(s) = d.sections.iter().find(|s| s.axe == axe.id && s.actif) {
                    self.ocr.analytique.push((axe.id.clone(), s.id.clone()));
                }
            }
        }
        if self.ocr.compte.is_empty() {
            if let Some(c) = d.comptes.iter().find(|c| c.actif && c.classe == 6) {
                self.ocr.compte = c.num.clone();
            }
        }
        self.ocr.parsed = Some(inv);
    }

    pub fn ocr_rate_bp(&self) -> i64 {
        [0, 2000, 1000, 550, 210][self.ocr.rate_idx.min(4)]
    }

    pub fn ocr_select_tiers(&mut self, tiers_id: &str) {
        self.ocr.tiers = tiers_id.to_string();
        if let Some(d) = &self.dossier {
            if let Some(t) = d.tiers_by_id(tiers_id) {
                self.ocr.fournisseur = t.nom.clone();
                if !t.compte_charge.is_empty() {
                    self.ocr.compte = t.compte_charge.clone();
                }
                if t.tva_rate > 0 {
                    self.ocr.rate_idx = rate_index(t.tva_rate);
                }
            }
        }
    }

    pub fn ocr_create_fournisseur(&mut self) {
        let nom = self.ocr.fournisseur.trim().to_string();
        if nom.is_empty() {
            self.ocr.error = "Le nom du fournisseur est vide.".into();
            return;
        }
        let rate = self.ocr_rate_bp();
        let Some(d) = self.dossier.as_mut() else { return };
        if d.tiers.iter().any(|t| t.nom.eq_ignore_ascii_case(&nom)) {
            self.ocr.error = "Un tiers porte déjà ce nom.".into();
            return;
        }
        let id = d.next_id("T");
        let n = d.tiers.len() + 1;
        let code = format!("FOU{:03}", n);
        let compte_charge = if self.ocr.compte.is_empty() { "606".into() } else { self.ocr.compte.clone() };
        d.tiers.push(Tiers {
            id: id.clone(),
            code: code.clone(),
            nom: nom.clone(),
            type_tiers: "fournisseur".into(),
            compte: "401".into(),
            email: String::new(),
            actif: true,
            siret: String::new(),
            compte_charge,
            tva_rate: rate,
        });
        d.audit("creation_tiers_ocr", &code, &format!("Fournisseur reconnu par OCR : {nom}."));
        self.ocr.tiers = id;
        self.dirty = true;
        self.save();
    }

    pub fn apply_ocr(&mut self, validate: bool) {
        let Some(date) = Date::parse(&self.ocr.date) else {
            self.ocr.error = "Date invalide (AAAA-MM-JJ).".into();
            return;
        };
        let rate = self.ocr_rate_bp();
        let mut ttc = parse_money(&self.ocr.ttc).unwrap_or(0);
        let mut ht = parse_money(&self.ocr.ht).unwrap_or(0);
        let mut tva = parse_money(&self.ocr.tva).unwrap_or(0);
        if ht <= 0 && ttc > 0 {
            tva = if tva > 0 { tva } else { tax_from_ttc(ttc, rate) };
            ht = (ttc - tva).max(0);
        }
        if tva <= 0 && ht > 0 && rate > 0 {
            tva = tax_of(ht, rate);
        }
        if ttc <= 0 {
            ttc = ht + tva;
        }
        if ttc != ht + tva {
            if ttc > ht {
                tva = ttc - ht;
            } else {
                ttc = ht + tva;
            }
        }
        let input = crate::ocr::PurchaseInput {
            tiers: self.ocr.tiers.clone(),
            compte: self.ocr.compte.clone(),
            date,
            echeance: Date::parse(&self.ocr.echeance),
            reference: self.ocr.reference.clone(),
            libelle: if self.ocr.libelle.trim().is_empty() {
                "Facture fournisseur (OCR)".into()
            } else {
                self.ocr.libelle.trim().to_string()
            },
            ttc,
            ht,
            tva,
            taux_bp: rate,
            analytique: self.ocr.analytique.clone(),
        };
        let Some(d) = self.dossier.as_mut() else { return };
        match crate::ocr::create_purchase_draft(d, &input) {
            Ok(id) => {
                let mut attached = String::new();
                if !self.ocr.piece_id.is_empty() {
                    let pid = self.ocr.piece_id.clone();
                    if let Some(p) = d.pieces.iter_mut().find(|p| p.id == pid) {
                        if !p.ecritures.contains(&id) {
                            p.ecritures.push(id.clone());
                        }
                        p.statut = "classee".into();
                        p.note = format!("{} · rapprochée par OCR", p.note.trim());
                    }
                    if let Some(e) = d.ecriture_mut(&id) {
                        e.doc_id = pid.clone();
                    }
                    attached = pid.clone();
                    d.audit("liaison_piece", &pid, "Pièce existante liée à l'écriture proposée par OCR.");
                } else if self.ocr.attach_piece && !self.ocr.path.trim().is_empty() {
                    if let Ok(bytes) = crate::platform_fs::read(&self.ocr.path) {
                        let name = std::path::Path::new(&self.ocr.path)
                            .file_name()
                            .map(|x| x.to_string_lossy().to_string())
                            .unwrap_or_else(|| "facture-fournisseur.pdf".into());
                        if let Ok(mut p) = self.store.copy_document(&d.id, &name, &bytes) {
                            p.id = d.next_id("P");
                            p.source = "OCR — facture fournisseur".into();
                            p.statut = "classee".into();
                            p.ecritures = vec![id.clone()];
                            p.note = format!("Proposition OCR ({}) ; à contrôler.", self.ocr.source);
                            attached = p.id.clone();
                            d.pieces.push(p);
                            if let Some(e) = d.ecriture_mut(&id) {
                                e.doc_id = attached.clone();
                            }
                            d.audit("piece_ocr", &attached, "Document joint automatiquement à l'écriture proposée.");
                        }
                    }
                }
                let mut message = format!(
                    "Brouillon d'achat créé ({}) : {} HT + {} TVA = {} TTC.",
                    self.ocr.reference,
                    fmt_money(ht),
                    fmt_money(tva),
                    fmt_money(ttc)
                );
                let mut tone = Tone::Green;
                if validate {
                    match d.validate_ecriture(&id) {
                        Ok(num) => message = format!("Écriture {num} créée et validée depuis l'OCR (contrôle humain effectué)."),
                        Err(errs) => {
                            message = format!("Brouillon créé, validation refusée : {}", errs.join(" "));
                            tone = Tone::Gold;
                        }
                    }
                }
                d.audit("controle_ocr", &id, if validate { "Validation demandée après relecture." } else { "Brouillon conservé pour relecture." });
                let _ = attached;
                self.modal_ocr = false;
                self.saisie.selected = Some(id);
                self.screen = Screen::Saisie;
                self.dirty = true;
                self.save();
                self.toast(message, tone);
            }
            Err(errs) => self.ocr.error = errs.join(" "),
        }
    }

    /// Ouvre le sélecteur local de documents pour l'un des trois usages
    /// (boîte À classer, justificatif d'écriture, OCR). Le sélecteur ne fait que
    /// proposer un chemin : la copie contrôlée par empreinte est faite ensuite.
    pub fn open_document_picker(&mut self, target: FilePickTarget) {
        self.refresh_gedon();
        let raw = match target {
            FilePickTarget::PieceImport => self.pieces.path.clone(),
            FilePickTarget::EntryAttach => self.saisie.attach_path.clone(),
            FilePickTarget::Ocr => self.ocr.path.clone(),
            FilePickTarget::PlanAnalytique => self.reglages.plan_analytique_path.clone(),
        };
        let typed = std::path::Path::new(raw.trim().trim_matches('"'));
        let mut start = if typed.file_is_dir() {
            Some(typed.to_path_buf())
        } else {
            typed
                .parent()
                .filter(|p| p.file_is_dir())
                .map(|p| p.to_path_buf())
        };
        if let Some(dir) = std::env::var_os("COMPTA_PICKER_DIR") {
            let dir = PathBuf::from(dir);
            if dir.file_is_dir() {
                start = Some(dir);
            }
        }
        self.file_picker.open_for(target, start);
        let cat = self.gedon.clone();
        self.file_picker.set_gedon(cat);
    }

    /// Ouvre le sélecteur directement sur GED&ON (la future GED de la suite).
    /// Le dépôt est relu à cet instant : un document déposé entre-temps apparaît.
    pub fn open_gedon_picker(&mut self, target: FilePickTarget) {
        self.refresh_gedon();
        self.file_picker.open_gedon_for(target, self.gedon.clone());
    }

    /// Ouvre le sélecteur sur GED&ON pour une écriture précise, y compris depuis
    /// le volet de consultation où l'éditeur n'est pas ouvert.
    pub fn open_gedon_picker_for_entry(&mut self, entry_id: &str, target: FilePickTarget) {
        self.open_gedon_picker(target);
        self.file_picker.entry_id = entry_id.to_string();
    }

    /// Relit le dépôt GED&ON configuré (dossier synchronisé, aucun réseau).
    pub fn refresh_gedon(&mut self) {
        self.gedon = gedon::load_depot(&self.store.gedon_depot());
    }

    /// Relie un dépôt GED&ON : valide le dossier et son index, mémorise le
    /// chemin et conserve la trace de l'opération.
    pub fn connect_gedon(&mut self, raw: &str) -> bool {
        let path = crate::file_picker::expand_user_path(raw.trim().trim_matches('"'));
        let cat = gedon::load_depot(&path);
        self.gedon = cat;
        if !self.gedon.error.is_empty() {
            self.toast(self.gedon.error.clone(), Tone::Red);
            return false;
        }
        let count = self.gedon.docs.len();
        self.store.set_setting("gedon.depot", &path.to_string_lossy());
        self.reglages.gedon_depot = path.to_string_lossy().to_string();
        if let Some(d) = self.dossier.as_mut() {
            d.audit(
                "gedon_depot",
                "GED&ON",
                &format!("Dépôt GED&ON relié : {} · {count} document(s) indexé(s).", path.display()),
            );
        }
        self.dirty = true;
        self.save();
        self.toast(
            &format!("Dépôt GED&ON relié : {count} document(s) disponible(s) pour les pièces."),
            Tone::Green,
        );
        true
    }

    /// Recrée le dépôt GED&ON fictif livré avec Compta Plus et le relie.
    pub fn create_gedon_example(&mut self) {
        let depot = self.store.root.join("gedon");
        gedon::ensure_examples(&depot);
        let _ = self.connect_gedon(&depot.to_string_lossy());
    }

    /// Ouvre le sélecteur pour une écriture précise, y compris depuis le volet
    /// de consultation où l'éditeur n'est pas ouvert.
    pub fn open_document_picker_for_entry(&mut self, entry_id: &str, target: FilePickTarget) {
        self.open_document_picker(target);
        self.file_picker.entry_id = entry_id.to_string();
    }

    /// Applique le document choisi : copie dans le dossier, empreinte SHA-256,
    /// puis rattachement à la boîte À classer ou à l'écriture ouverte. La
    /// provenance GED&ON, quand elle existe, est conservée sur la pièce.
    pub fn pick_document(&mut self, path: PathBuf) {
        let target = self.file_picker.target;
        let picked_for = self.file_picker.entry_id.clone();
        let gedon_doc = match self.file_picker.source {
            PickSource::Gedon => self.file_picker.selected_gedon().cloned(),
            PickSource::Computer => None,
        };
        let gedon_origin = gedon_doc.as_ref().map(|d| d.label());
        self.file_picker.close();
        let mut name = path
            .file_name()
            .map(|x| x.to_string_lossy().to_string())
            .unwrap_or_else(|| "document".into());
        // GED&ON porte un titre métier : on le conserve sur la pièce, en
        // gardant l'extension du fichier pour la reconnaissance du format.
        if let Some(doc) = &gedon_doc {
            let title = doc.nom.trim();
            if !title.is_empty() {
                name = title.to_string();
                if std::path::Path::new(&name).extension().is_none() {
                    if let Some(ext) = path.extension() {
                        name.push('.');
                        name.push_str(&ext.to_string_lossy());
                    }
                }
            }
        }
        match target {
            FilePickTarget::PieceImport => {
                let bytes = match crate::platform_fs::read(&path) {
                    Ok(bytes) => bytes,
                    Err(e) => {
                        self.toast(format!("Document illisible : {e}"), Tone::Red);
                        return;
                    }
                };
                let source = match &gedon_origin {
                    Some(label) => format!("choisi dans {label}"),
                    None => "choisi depuis l'ordinateur".to_string(),
                };
                if crate::screens::pieces::import_bytes(
                    self,
                    &bytes,
                    &name,
                    &source,
                ) {
                    self.pieces.path = path.to_string_lossy().to_string();
                    self.screen = Screen::Pieces;
                    self.toast(
                        if gedon_origin.is_some() {
                            "Pièce importée depuis GED&ON dans la boîte « À classer ». L'original reste dans GED&ON."
                        } else {
                            "Document importé dans la boîte « À classer ». Vous pouvez le lier à son écriture."
                        },
                        Tone::Green,
                    );
                }
            }
            FilePickTarget::EntryAttach => {
                let id = if !picked_for.is_empty() {
                    Some(picked_for)
                } else {
                    self.saisie.editor.as_ref().map(|e| e.id.clone())
                };
                let Some(id) = id else {
                    self.toast(
                        "Ouvrez d'abord une écriture pour lui joindre un document.",
                        Tone::Gold,
                    );
                    return;
                };
                if self.attach_document_from(
                    &id,
                    &path.to_string_lossy(),
                    Some(&name),
                    gedon_origin.as_deref(),
                ) {
                    self.screen = Screen::Saisie;
                }
            }
            FilePickTarget::Ocr => {
                self.ocr.path = path.to_string_lossy().to_string();
                self.ocr.error.clear();
                self.modal_ocr = true;
                self.toast(
                    "Document choisi. Cliquez « Lire et analyser » : la proposition restera à contrôler.",
                    Tone::Accent,
                );
            }
            FilePickTarget::PlanAnalytique => {
                let path_txt = path.to_string_lossy().to_string();
                self.reglages.plan_analytique_path = path_txt.clone();
                let name = path
                    .file_name()
                    .map(|x| x.to_string_lossy().to_string())
                    .unwrap_or_else(|| "plan.csv".into());
                match crate::platform_fs::read(&path) {
                    Ok(bytes) => {
                        if let Some(d) = self.dossier.as_ref() {
                            let plan = crate::plan_analytique::preview_bytes(&bytes, &name, d);
                            let resume = if !plan.errors.is_empty() {
                                format!("{} erreur(s) à corriger avant import.", plan.errors.len())
                            } else if plan.is_already_complete() {
                                "Toutes les sections sont déjà présentes : aucun doublon ne sera créé."
                                    .to_string()
                            } else {
                                format!(
                                    "{} section(s) à créer, {} déjà présente(s).",
                                    plan.sections_nouvelles(),
                                    plan.deja_presentes()
                                )
                            };
                            self.reglages.plan_analytique_preview = Some(plan);
                            self.screen = Screen::Reglages;
                            self.reglages.tab = 4;
                            self.toast(format!("Plan analytique analysé : {resume}"), Tone::Accent);
                        }
                    }
                    Err(e) => self.toast(format!("Fichier illisible : {e}"), Tone::Red),
                }
            }
        }
    }

    /// Copie un fichier dans `documents/` et le rattache à une écriture.
    pub fn attach_document(&mut self, entry_id: &str, path: &str) -> bool {
        self.attach_document_from(entry_id, path, None, None)
    }

    /// Même copie, en conservant le titre métier GED&ON et sa provenance.
    pub fn attach_document_from(
        &mut self,
        entry_id: &str,
        path: &str,
        display_name: Option<&str>,
        gedon_origin: Option<&str>,
    ) -> bool {
        if path.trim().is_empty() {
            self.toast("Indiquez le chemin du document à joindre.", Tone::Gold);
            return false;
        }
        let bytes = match crate::platform_fs::read(path) {
            Ok(b) => b,
            Err(e) => {
                self.toast(format!("Document illisible : {e}"), Tone::Red);
                return false;
            }
        };
        let name = display_name
            .map(str::to_string)
            .or_else(|| {
                std::path::Path::new(path)
                    .file_name()
                    .map(|x| x.to_string_lossy().to_string())
            })
            .unwrap_or_else(|| "document".into());
        let Some(d) = self.dossier.as_mut() else { return false };
        let mut p = match self.store.copy_document(&d.id, &name, &bytes) {
            Ok(p) => p,
            Err(e) => {
                self.toast(format!("Copie impossible : {e}"), Tone::Red);
                return false;
            }
        };
        p.id = d.next_id("P");
        p.source = match gedon_origin {
            Some(label) => format!("pièce jointe depuis {label}"),
            None => "pièce jointe à la saisie".into(),
        };
        p.statut = "classee".into();
        p.ecritures = vec![entry_id.to_string()];
        if let Some(nom) = d.pieces.iter().find(|x| x.sha == p.sha).map(|x| x.nom.clone()) {
            p.note = format!("doublon possible de {nom} — contenu identique, pièce distincte conservée");
        }
        let pid = p.id.clone();
        let source_note = p.source.clone();
        d.pieces.push(p);
        if let Some(e) = d.ecriture_mut(entry_id) {
            if e.doc_id.is_empty() {
                e.doc_id = pid.clone();
            }
        }
        d.audit(
            "liaison_piece",
            &pid,
            &format!("Document {name} joint directement à l'écriture {entry_id} ({source_note})."),
        );
        self.saisie.attach_path.clear();
        self.dirty = true;
        self.save();
        self.toast("Document joint et conservé par empreinte SHA-256.", Tone::Green);
        true
    }

    // ---------------------------------------------------------- saisie au km

    pub fn km_fill_defaults(&mut self) {
        if self.km.rows.len() >= 2 {
            return;
        }
        while self.km.rows.len() < 2 {
            self.km.next_row += 1;
            self.km.rows.push(KmRow {
                id: format!("K{}", self.km.next_row),
                ..Default::default()
            });
        }
        if self.km.date.is_empty() {
            self.km.date = self.default_quick_date();
        }
        if self.km.journal.is_empty() {
            self.km.journal = self
                .dossier
                .as_ref()
                .and_then(|d| d.journaux.iter().find(|j| j.actif).map(|j| j.code.clone()))
                .unwrap_or_else(|| "OD".into());
        }
    }

    pub fn km_add_row(&mut self) {
        self.km.next_row += 1;
        self.km.rows.push(KmRow {
            id: format!("K{}", self.km.next_row),
            ..Default::default()
        });
    }

    pub fn km_create(&mut self) -> Option<String> {
        if !self.can_edit() {
            self.toast("Votre rôle ne permet pas de saisir.", Tone::Red);
            return None;
        }
        let date = Date::parse(&self.km.date).unwrap_or_else(|| Date::parse(&self.default_quick_date()).unwrap_or_default());
        let journal = if self.km.journal.is_empty() { "OD".into() } else { self.km.journal.clone() };
        let libelle = if self.km.libelle.trim().is_empty() {
            "Saisie au km".to_string()
        } else {
            self.km.libelle.trim().to_string()
        };
        let Some(d) = self.dossier.as_mut() else { return None };
        let mut rows: Vec<(String, String, String, Cents, Cents)> = Vec::new();
        for row in &self.km.rows {
            let compte = row.compte.trim().to_string();
            if compte.is_empty() {
                continue;
            }
            let debit = parse_money(&row.debit).unwrap_or(0);
            let credit = parse_money(&row.credit).unwrap_or(0);
            if debit == 0 && credit == 0 {
                continue;
            }
            if d.compte(&compte).is_none() {
                if self.km.auto_create_accounts && compte.len() >= 2 && compte.chars().all(|c| c.is_ascii_digit()) {
                    let classe = compte.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0) as u8;
                    d.comptes.push(Compte {
                        num: compte.clone(),
                        libelle: if row.libelle.trim().is_empty() {
                            format!("Compte {compte} (créé en saisie au km)")
                        } else {
                            row.libelle.trim().to_string()
                        },
                        classe,
                        collectif: compte.starts_with("401") || compte.starts_with("411"),
                        lettrable: compte.starts_with("401") || compte.starts_with("411"),
                        analytique: classe == 6 || classe == 7,
                        actif: true,
                        plan_version: d.plan_version.clone(),
                    });
                    d.audit("creation_compte", &compte, "Compte ajouté automatiquement depuis la saisie au km.");
                } else {
                    let msg = format!("Compte {compte} inconnu. Cochez la création automatique ou ajoutez-le au plan.");
                    self.km.msg = msg.clone();
                    self.toast(msg, Tone::Red);
                    return None;
                }
            }
            let tiers = if row.tiers.trim().is_empty() {
                String::new()
            } else {
                d.tiers
                    .iter()
                    .find(|t| t.code.eq_ignore_ascii_case(row.tiers.trim()) || t.id == row.tiers.trim())
                    .map(|t| t.id.clone())
                    .unwrap_or_default()
            };
            rows.push((compte, tiers, row.libelle.trim().to_string(), debit, credit));
        }
        if rows.len() < 2 {
            let msg = "Saisissez au moins deux lignes avec un compte et un montant.".to_string();
            self.km.msg = msg.clone();
            self.toast(msg, Tone::Gold);
            return None;
        }
        let id = d.next_id("E");
        d.ecritures.push(Ecriture {
            id: id.clone(),
            journal: journal.clone(),
            exercice: d.exercice_courant.clone(),
            date_op: date,
            date_piece: date,
            date_compta: date,
            libelle: libelle.clone(),
            reference: self.km.reference.trim().to_string(),
            statut: Statut::Brouillon,
            origine: "saisie_km".into(),
            doc_type: DocType::Autre,
            created_at: now_iso(),
            ..Default::default()
        });
        for (i, (compte, tiers, row_lib, debit, credit)) in rows.iter().enumerate() {
            let lid = d.next_id("L");
            d.lignes.push(Ligne {
                id: lid,
                ecriture: id.clone(),
                ordre: i as u32,
                compte: compte.clone(),
                tiers: tiers.clone(),
                libelle: if row_lib.is_empty() { libelle.clone() } else { row_lib.clone() },
                debit: *debit,
                credit: *credit,
                ..Default::default()
            });
        }
        d.audit("saisie_km", &id, &format!("{} ligne(s) créée(s) en saisie au km.", rows.len()));
        let res = if self.km.validate { Some(d.validate_ecriture(&id)) } else { None };
        let mut message = format!("Brouillon {} créé en saisie au km.", id);
        let mut tone = Tone::Accent;
        match res {
            Some(Ok(num)) => {
                message = format!("Écriture {num} validée depuis la saisie au km.");
                tone = Tone::Green;
            }
            Some(Err(errs)) => {
                message = format!("Brouillon créé, validation refusée : {}", errs.join(" "));
                tone = Tone::Gold;
            }
            None => {}
        }
        self.km.rows.clear();
        self.km.next_row = 0;
        self.km.libelle.clear();
        self.km.reference.clear();
        self.km.msg = message.clone();
        self.saisie.selected = Some(id.clone());
        self.dirty = true;
        self.save();
        self.toast(message, tone);
        Some(id)
    }

    pub fn validate_entry(&mut self, id: &str) {
        let Some(d) = self.dossier.as_mut() else { return };
        match d.validate_ecriture(id) {
            Ok(num) => {
                self.toast(format!("Écriture {num} validée."), Tone::Green);
                self.dirty = true;
                self.save();
            }
            Err(errs) => self.toast(format!("Validation refusée : {}", errs.join(" ")), Tone::Red),
        }
    }

    pub fn open_gp_import(&mut self) {
        self.modal_gp = true;
        self.gp = GpForm::default();
        if let Some(d) = self.dossier.as_ref() {
            let path = self.store.dossier_dir(&d.id).join("imports").join("aes-gestionplus-2025.csv");
            if path.file_exists() {
                self.gp.path = path.to_string_lossy().to_string();
                if let Ok(bytes) = crate::platform_fs::read(&path) {
                    self.gp.text = decode_text(&bytes);
                    self.gp.preview = Some(imports::preview_gp(&self.gp.text, d));
                }
            }
        }
    }

    pub fn apply_gp_import(&mut self) {
        let text = self.gp.text.clone();
        let path = PathBuf::from(&self.gp.path);
        let validate_after = self.gp.validate_after;
        if text.trim().is_empty() {
            self.gp.error = "Aucun contenu à importer.".into();
            return;
        }
        let Some(d) = self.dossier.as_mut() else { return };
        match imports::apply_gp(&self.store, d, &text, &path) {
            Ok(rep) => {
                if validate_after {
                    for row in &rep.rows {
                        if row.status == "importé" && !row.entry.is_empty() {
                            let _ = d.validate_ecriture(&row.entry);
                        }
                    }
                }
                self.gp.report = Some(rep.clone());
                self.gp.preview = Some(rep.clone());
                self.toast(
                    format!(
                        "{} nouvelle(s) écriture(s), {} doublon(s), {} conflit(s), {} rejet(s), {} exclu(s).",
                        rep.new_entries, rep.duplicates, rep.conflicts, rep.rejected, rep.excluded
                    ),
                    if rep.rejected > 0 || rep.conflicts > 0 { Tone::Gold } else { Tone::Green },
                );
                self.dirty = true;
                self.save();
            }
            Err(e) => self.gp.error = e,
        }
    }

    pub fn open_gp_dossier_import(&mut self) {
        self.modal_gp_dossier = true;
        self.gp_dossier = GpDossierForm::default();
        self.load_gp_example(gp_dossier::ExampleKind::Aes);
    }

    pub fn load_gp_example(&mut self, kind: gp_dossier::ExampleKind) {
        self.gp_dossier.file_name = kind.file_name().into();
        self.gp_dossier.text = gp_dossier::example_text(kind);
        self.gp_dossier.path = self
            .store
            .root
            .join("imports")
            .join("exemples")
            .join(kind.file_name())
            .to_string_lossy()
            .to_string();
        self.gp_dossier.error.clear();
        self.analyse_gp_dossier();
    }

    pub fn load_gp_dossier_file(&mut self) {
        let path = PathBuf::from(&self.gp_dossier.path);
        match crate::platform_fs::read(&path) {
            Ok(bytes) => {
                self.gp_dossier.text = decode_text(&bytes);
                self.gp_dossier.file_name = path
                    .file_name()
                    .and_then(|x| x.to_str())
                    .unwrap_or("dossier-gestionplus.gpdossier")
                    .to_string();
                self.gp_dossier.error.clear();
                self.analyse_gp_dossier();
                if self.gp_dossier.error.is_empty() {
                    self.toast("Paquet Gestion Plus lu et analysé.", Tone::Accent);
                }
            }
            Err(e) => self.gp_dossier.error = format!("Lecture impossible : {e}"),
        }
    }

    pub fn analyse_gp_dossier(&mut self) {
        let name = self.gp_dossier.file_name.clone();
        match gp_dossier::parse_gp_dossier(&self.gp_dossier.text, &name) {
            Ok(pkg) => {
                let preview = gp_dossier::analyse(
                    &self.store,
                    &pkg,
                    &self.gp_dossier.choices,
                    self.gp_dossier.allow_copy,
                );
                self.gp_dossier.package = Some(pkg);
                self.gp_dossier.preview = Some(preview);
                self.gp_dossier.error.clear();
            }
            Err(e) => {
                self.gp_dossier.package = None;
                self.gp_dossier.preview = None;
                self.gp_dossier.error = e;
            }
        }
    }

    pub fn apply_gp_dossier_import(&mut self) {
        let Some(pkg) = self.gp_dossier.package.clone() else {
            self.gp_dossier.error = "Aucun paquet analysé : lisez d'abord le fichier.".into();
            return;
        };
        let choices = self.gp_dossier.choices.clone();
        let allow_copy = self.gp_dossier.allow_copy;
        match gp_dossier::import_gp_dossier(&mut self.store, &pkg, &choices, allow_copy) {
            Ok(out) => {
                self.modal_gp_dossier = false;
                let summary = out.message.clone();
                self.load_dossier(&out.dossier_id);
                self.screen = Screen::Accueil;
                self.toast(summary, Tone::Green);
            }
            Err(e) => {
                self.gp_dossier.error = e.clone();
                self.toast(format!("Import du dossier impossible : {e}"), Tone::Red);
                self.analyse_gp_dossier();
            }
        }
    }

    pub fn import_bank(&mut self) {
        let text = self.bank.text.clone();
        let path = self.bank.path.clone();
        let initial = parse_money(&self.bank.solde_initial).unwrap_or(0);
        let final_ = parse_money(&self.bank.solde_final).unwrap_or(0);
        let debut = Date::parse(&self.bank.debut).unwrap_or_else(|| self.ejercicio_bounds().0);
        let fin = Date::parse(&self.bank.fin).unwrap_or_else(|| self.ejercicio_bounds().1);
        let mapping = self.bank.mapping.clone();
        let Some(d) = self.dossier.as_mut() else { return };
        let compte = d.banques.first().map(|b| b.compte.clone()).unwrap_or_else(|| "512".into());
        let iban = d.banques.first().map(|b| b.iban.clone()).unwrap_or_default();
        let file_name = PathBuf::from(&path)
            .file_name()
            .and_then(|x| x.to_str())
            .unwrap_or("releve.csv")
            .to_string();
        let rep = imports::import_bank_csv(&self.store, d, &compte, &iban, &text, &file_name, &mapping, initial, final_, debut, fin);
        if rep.imported > 0 {
            self.toast(format!("{} opération(s) importée(s).", rep.imported), Tone::Green);
            self.dirty = true;
            self.save();
        } else {
            self.toast(rep.errors.first().cloned().unwrap_or_else(|| "Aucune opération importée.".into()), Tone::Gold);
        }
        self.bank.report = Some(rep);
    }

    pub fn do_backup(&mut self) -> Option<crate::store::BackupReport> {
        let Some(d) = self.dossier.as_mut() else { return None };
        match self.store.backup(d) {
            Ok(r) => {
                self.cloture.backup_ready = r.ok;
                self.cloture.backup_path = r.path.clone();
                self.cloture.backup_report = r.detail.clone();
                let ok = r.ok;
                let detail = r.detail.clone();
                self.toast(if ok { "Sauvegarde vérifiée par restauration." } else { "Sauvegarde à vérifier." }, if ok { Tone::Green } else { Tone::Gold });
                if !detail.is_empty() {
                    self.cloture.backup_report = detail;
                }
                Some(r)
            }
            Err(e) => {
                self.toast(format!("Sauvegarde impossible : {e}"), Tone::Red);
                None
            }
        }
    }

    pub fn export_text(&mut self, filename: &str, content: &str) {
        if self.is_education() {
            self.toast("Dossier Éducation : export de simulation, aucune transmission.", Tone::Gold);
        }
        let Some(d) = self.dossier.as_ref() else { return };
        match self.store.export_text(&d.id, filename, content) {
            Ok(p) => {
                self.etats.export_msg = p.to_string_lossy().to_string();
                self.toast(format!("Export créé : {}", p.file_name().unwrap_or_default().to_string_lossy()), Tone::Green);
            }
            Err(e) => self.toast(format!("Export impossible : {e}"), Tone::Red),
        }
    }

    #[cfg(target_arch = "wasm32")]
    pub fn open_external(&mut self, url: &str) {
        if let Err(error) = crate::browser::open_external(url) {
            self.toast(error, Tone::Red);
        }
    }

    #[cfg(not(target_arch = "wasm32"))]
    pub fn open_external(&mut self, url: &str) {
        #[cfg(target_os = "windows")]
        let res = std::process::Command::new("explorer.exe").arg(url).spawn();
        #[cfg(target_os = "macos")]
        let res = std::process::Command::new("open").arg(url).spawn();
        #[cfg(all(unix, not(target_os = "macos")))]
        let res = std::process::Command::new("xdg-open").arg(url).spawn();
        match res {
            Ok(_) => self.toast("Ouvert dans votre navigateur ou votre lecteur.", Tone::Accent),
            Err(e) => self.toast(format!("Impossible d'ouvrir : {e}"), Tone::Red),
        }
    }

    pub fn confirm_action(&mut self) {
        let Some(c) = self.confirm.clone() else { return };
        let mut message: Option<(String, Tone)> = None;
        let mut saved = false;
        match c.action {
            ConfirmAction::Extourner(id) => {
                let date = Date::parse(&self.default_quick_date()).unwrap_or_else(|| self.ejercicio_bounds().1);
                let res = self.dossier.as_mut().map(|d| d.extourner(&id, date));
                match res {
                    Some(Ok(new_id)) => {
                        self.saisie.selected = Some(new_id);
                        message = Some(("Extourne créée en brouillon ; l'original est conservé.".into(), Tone::Green));
                        saved = true;
                    }
                    Some(Err(e)) => message = Some((e.join(" "), Tone::Red)),
                    None => {}
                }
            }
            ConfirmAction::DeleteDraft(id) => {
                let res = self.dossier.as_mut().map(|d| d.delete_draft(&id));
                match res {
                    Some(Ok(())) => {
                        self.saisie.editor = None;
                        self.saisie.selected = None;
                        message = Some(("Brouillon supprimé (audit conservé).".into(), Tone::Accent));
                        saved = true;
                    }
                    Some(Err(e)) => message = Some((e, Tone::Red)),
                    None => {}
                }
            }
            ConfirmAction::Unletter(code) => {
                let res = self.dossier.as_mut().map(|d| d.unletter(&code, "Délettrage demandé depuis l'écran Tiers"));
                match res {
                    Some(Ok(())) => {
                        self.tiers.letter_lines.clear();
                        message = Some(("Lettrage annulé ; opération tracée.".into(), Tone::Gold));
                        saved = true;
                    }
                    Some(Err(e)) => message = Some((e.join(" "), Tone::Red)),
                    None => {}
                }
            }
            ConfirmAction::BulkValidate(ids) => {
                let mut ok = 0;
                let mut errs = Vec::new();
                if let Some(d) = self.dossier.as_mut() {
                    for id in &ids {
                        match d.validate_ecriture(id) {
                            Ok(_) => ok += 1,
                            Err(e) => errs.push(e.join(" ")),
                        }
                    }
                }
                message = Some((
                    format!(
                        "{ok} écriture(s) validée(s). {}",
                        if errs.is_empty() { String::new() } else { format!("{} refus(s).", errs.len()) }
                    ),
                    if errs.is_empty() { Tone::Green } else { Tone::Gold },
                ));
                saved = true;
            }
            ConfirmAction::CloseExercice => {
                let date = Date::parse(&self.cloture.close_date).unwrap_or_else(|| self.ejercicio_bounds().1);
                let backup = self.cloture.backup_path.clone();
                if !self.cloture.backup_ready {
                    message = Some(("Créez et vérifiez une sauvegarde avant de clôturer.".into(), Tone::Red));
                } else {
                    let res = self.dossier.as_mut().map(|d| d.close_exercice(date, &backup));
                    match res {
                        Some(Ok(c)) => {
                            let next = self.dossier.as_ref().map(|d| d.exercice_courant.clone()).unwrap_or_default();
                            self.cloture.result = format!(
                                "Exercice {} clôturé. À-nouveaux générés pour {}. Sauvegarde : {}",
                                c.exercice, next, if c.backup.is_empty() { "—" } else { &c.backup }
                            );
                            self.exo = next;
                            message = Some(("Clôture effectuée, à-nouveaux générés une seule fois.".into(), Tone::Green));
                            saved = true;
                        }
                        Some(Err(e)) => message = Some((e.join(" "), Tone::Red)),
                        None => {}
                    }
                }
            }
            ConfirmAction::BankCreateFees(releve_id) => {
                if let Some(d) = self.dossier.as_mut() {
                    if !d.role().can_validate() {
                        message = Some(("Rôle validation requis pour comptabiliser les frais.".into(), Tone::Red));
                    } else if let Some(r) = d.releves.iter().find(|r| r.id == releve_id).cloned() {
                        let pending: Vec<Operation> = d
                            .operations
                            .iter()
                            .filter(|o| o.releve == r.id && o.pointage_ligne.is_empty() && o.montant < 0)
                            .cloned()
                            .collect();
                        let mut count = 0;
                        let exo = d.exercice_courant.clone();
                        for o in pending {
                            let eid = d.next_id("E");
                            d.ecritures.push(Ecriture {
                                id: eid.clone(),
                                journal: "BQ".into(),
                                exercice: exo.clone(),
                                date_op: o.date_op,
                                date_piece: o.date_op,
                                date_compta: o.date_op,
                                libelle: format!("Frais bancaires — {}", o.libelle),
                                reference: o.reference.clone(),
                                doc_type: DocType::Frais,
                                origine: "rapprochement".into(),
                                exoneration: "HORS_CHAMP".into(),
                                created_at: now_iso(),
                                ..Default::default()
                            });
                            let l1 = d.next_id("L");
                            d.lignes.push(Ligne {
                                id: l1,
                                ecriture: eid.clone(),
                                ordre: 0,
                                compte: "627".into(),
                                libelle: o.libelle.clone(),
                                debit: -o.montant,
                                ..Default::default()
                            });
                            let l2 = d.next_id("L");
                            d.lignes.push(Ligne {
                                id: l2.clone(),
                                ecriture: eid.clone(),
                                ordre: 1,
                                compte: r.compte.clone(),
                                libelle: o.libelle.clone(),
                                credit: -o.montant,
                                ..Default::default()
                            });
                            if d.validate_ecriture(&eid).is_ok() {
                                if let Some(om) = d.operations.iter_mut().find(|x| x.id == o.id) {
                                    om.pointage_ligne = l2.clone();
                                    om.rapproche = r.id.clone();
                                }
                                let pid = d.next_id("PT");
                                d.pointages.push(Pointage {
                                    id: pid,
                                    releve: r.id.clone(),
                                    operation: o.id.clone(),
                                    ligne: l2,
                                    date: now_iso(),
                                    operateur: d.current_user.clone(),
                                    action: "pointer".into(),
                                });
                                count += 1;
                            }
                        }
                        d.audit("frais_rapprochement", &r.id, &format!("{count} écriture(s) de frais créée(s) et pointée(s)."));
                        message = Some((format!("{count} frais comptabilisé(s) et pointé(s)."), Tone::Green));
                        saved = true;
                    }
                }
            }
            ConfirmAction::BankSuspense(releve_id) => {
                if let Some(d) = self.dossier.as_mut() {
                    if !d.role().can_validate() {
                        message = Some(("Rôle validation requis pour créer les suspens.".into(), Tone::Red));
                    } else if let Some(r) = d.releves.iter().find(|r| r.id == releve_id).cloned() {
                        let pending: Vec<Operation> = d
                            .operations
                            .iter()
                            .filter(|o| o.releve == r.id && o.pointage_ligne.is_empty() && o.montant > 0)
                            .cloned()
                            .collect();
                        let mut count = 0;
                        let exo = d.exercice_courant.clone();
                        for o in pending {
                            let eid = d.next_id("E");
                            d.ecritures.push(Ecriture {
                                id: eid.clone(),
                                journal: "BQ".into(),
                                exercice: exo.clone(),
                                date_op: o.date_op,
                                date_piece: o.date_op,
                                date_compta: o.date_op,
                                libelle: format!("Encaissement à identifier — {}", o.libelle),
                                reference: o.reference.clone(),
                                doc_type: DocType::Autre,
                                origine: "rapprochement_suspens".into(),
                                exoneration: "HORS_CHAMP".into(),
                                created_at: now_iso(),
                                ..Default::default()
                            });
                            let debit_line = d.next_id("L");
                            d.lignes.push(Ligne {
                                id: debit_line.clone(),
                                ecriture: eid.clone(),
                                ordre: 0,
                                compte: r.compte.clone(),
                                libelle: o.libelle.clone(),
                                debit: o.montant,
                                ..Default::default()
                            });
                            let credit_line = d.next_id("L");
                            d.lignes.push(Ligne {
                                id: credit_line,
                                ecriture: eid.clone(),
                                ordre: 1,
                                compte: "471".into(),
                                libelle: format!("Suspens — {}", o.libelle),
                                credit: o.montant,
                                ..Default::default()
                            });
                            if d.validate_ecriture(&eid).is_ok() {
                                if let Some(om) = d.operations.iter_mut().find(|x| x.id == o.id) {
                                    om.pointage_ligne = debit_line.clone();
                                    om.rapproche = r.id.clone();
                                }
                                let pid = d.next_id("PT");
                                d.pointages.push(Pointage {
                                    id: pid,
                                    releve: r.id.clone(),
                                    operation: o.id.clone(),
                                    ligne: debit_line.clone(),
                                    date: now_iso(),
                                    operateur: d.current_user.clone(),
                                    action: "pointer".into(),
                                });
                                count += 1;
                            }
                        }
                        d.audit("suspens_rapprochement", &r.id, &format!("{count} encaissement(s) porté(s) en compte d'attente 471."));
                        message = Some((format!("{count} suspens créé(s) en 471 et pointé(s). Aucun produit constaté."), Tone::Green));
                        saved = true;
                    }
                }
            }
            ConfirmAction::CloseRapprochement(releve_id) => {
                if let Some(d) = self.dossier.as_mut() {
                    if let Some(r) = d.releves.iter().find(|r| r.id == releve_id).cloned() {
                        let bal = d.account_balance(&self.exo, &r.compte, d.exercice(&self.exo).map(|e| e.debut).unwrap_or(r.debut), r.fin);
                        let bank = bal.0 - bal.1;
                        let total: Cents = d.operations.iter().filter(|o| o.releve == r.id).map(|o| o.montant).sum();
                        let gap = bank - r.solde_final;
                        let stmt_gap = r.solde_initial + total - r.solde_final;
                        if gap != 0 || stmt_gap != 0 {
                            message = Some((format!("Clôture refusée : écart comptable {} / écart relevé {}.", fmt_money(gap), fmt_money(stmt_gap)), Tone::Red));
                        } else {
                            let id = d.next_id("RP");
                            d.rapprochements.push(Rapprochement {
                                id: id.clone(),
                                releve: r.id.clone(),
                                date: now_iso(),
                                statut: "cloture".into(),
                                ecart: gap,
                                operateur: d.current_user.clone(),
                                detail: format!(
                                    "Solde initial {}, final {}, comptable {} ; {} opération(s), {} pointée(s).",
                                    fmt_money(r.solde_initial),
                                    fmt_money(r.solde_final),
                                    fmt_money(bank),
                                    d.operations.iter().filter(|o| o.releve == r.id).count(),
                                    d.operations.iter().filter(|o| o.releve == r.id && !o.pointage_ligne.is_empty()).count()
                                ),
                            });
                            d.audit("cloture_rapprochement", &id, "Rapprochement clôturé, écart nul, état daté enregistré.");
                            message = Some(("Rapprochement clôturé et daté. L'état est reproductible depuis l'historique.".into(), Tone::Green));
                            saved = true;
                        }
                    }
                }
            }
            ConfirmAction::Restore => {
                let path = self.reglages.restore_path.clone();
                let name = self.reglages.restore_name.clone();
                match self.store.restore_backup(&path, &name) {
                    Ok(d) => {
                        self.reglages.restore_report = format!(
                            "Dossier restauré sous l'identifiant {} : {} écritures, {} documents. Aucun écrasement.",
                            d.id, d.ecritures.len(), d.pieces.len()
                        );
                        self.exo = d.exercice_courant.clone();
                        self.dossier = Some(d);
                        self.reset_workspace();
                        self.screen = Screen::Accueil;
                        message = Some(("Restauration vérifiée dans un nouveau dossier isolé.".into(), Tone::Green));
                    }
                    Err(e) => self.reglages.restore_report = format!("Restauration impossible : {e}"),
                }
            }
            ConfirmAction::Deposit(id) => {
                let date = self.tva.deposit_date.clone();
                let reference = self.tva.deposit_ref.clone();
                if let Some(d) = self.dossier.as_mut() {
                    if let Some(s) = d.snapshots.iter_mut().find(|s| s.id == id) {
                        s.depot_date = date;
                        s.depot_reference = reference;
                        s.statut = "déposé (suivi manuel)".into();
                    }
                    d.audit("depot_tva_manuel", &id, "Dépôt effectué manuellement par la personne, suivi saisi dans Compta Plus.");
                }
                message = Some(("Suivi du dépôt enregistré. Aucune transmission automatique.".into(), Tone::Green));
                saved = true;
            }
            ConfirmAction::CreateBackup => {
                let _ = self.do_backup();
            }
            ConfirmAction::LoadDemo(kind) => self.load_demo(kind),
        }
        if let Some((text, tone)) = message {
            self.toast(text, tone);
        }
        if saved {
            self.dirty = true;
            self.save();
        }
        self.confirm = None;
    }

    pub fn handle_shortcuts(&mut self, ctx: &egui::Context) {
        if ctx.input(|i| i.key_pressed(egui::Key::F1)) {
            self.show_help = true;
        }
        if !self.modal_open() && !ctx.wants_keyboard_input() {
            if ctx.input(|i| i.modifiers.command && i.key_pressed(egui::Key::S)) {
                self.save();
                self.toast("Dossier enregistré.", Tone::Green);
            }
            if ctx.input(|i| i.modifiers.command && i.key_pressed(egui::Key::N)) {
                self.open_quick(QuickKind::Od, None);
            }
            if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
                self.saisie.editor = None;
            }
        }
    }

    pub fn modal_open(&self) -> bool {
        self.modal_new_dossier || self.modal_gp || self.modal_gp_dossier || self.modal_bank || self.modal_quick || self.modal_ocr || self.file_picker.open || self.confirm.is_some() || self.show_help
    }
}

pub fn rate_index(bp: i64) -> usize {
    [0, 2000, 1000, 550, 210]
        .iter()
        .enumerate()
        .min_by_key(|(_, r)| (**r - bp).abs())
        .map(|(i, _)| i)
        .unwrap_or(0)
}

fn qe(d: &mut Dossier, journal: &str, date: Date, lib: &str, reference: &str, doc: DocType, parent: &str, exo: &str) -> String {
    let id = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: id.clone(),
        journal: journal.into(),
        exercice: exo.into(),
        date_op: date,
        date_piece: date,
        date_compta: date,
        libelle: lib.into(),
        reference: reference.into(),
        doc_type: doc,
        parent: parent.into(),
        origine: "saisie_guidee".into(),
        created_at: now_iso(),
        ..Default::default()
    });
    id
}

#[allow(clippy::too_many_arguments)]
fn ql(d: &mut Dossier, entry: &str, ordre: u32, compte: &str, tiers: &str, lib: &str, debit: Cents, credit: Cents, kind: TvaKind, rate: i64, base: Cents, echeance: Option<Date>) {
    let id = d.next_id("L");
    d.lignes.push(Ligne {
        id,
        ecriture: entry.into(),
        ordre,
        compte: compte.into(),
        tiers: tiers.into(),
        libelle: lib.into(),
        debit,
        credit,
        tva_kind: kind,
        tva_rate: rate,
        tva_base: base,
        echeance,
        analytique: vec![],
    });
}

impl eframe::App for App {
    #[cfg(target_arch = "wasm32")]
    fn as_any_mut(&mut self) -> Option<&mut dyn std::any::Any> { Some(self) }

    fn update(&mut self, ctx: &egui::Context, _frame: &mut eframe::Frame) {
        self.frame += 1;
        self.handle_shortcuts(ctx);
        if self.shot.is_some() {
            ctx.request_repaint();
        }
        if !self.toasts.is_empty() {
            ctx.request_repaint();
            let f = self.frame as f64;
            self.toasts.retain(|t| f - t.born < 330.0);
        }
        if let Some(d) = &self.dossier {
            if !d.exercices.iter().any(|e| e.label == self.exo) {
                self.exo = d.exercice_courant.clone();
            }
        }
        ui::paint_backdrop(ctx);
        self.draw_top(ctx);
        self.draw_sidebar(ctx);
        self.draw_status(ctx);
        egui::CentralPanel::default()
            .frame(egui::Frame::new().fill(Color32::TRANSPARENT).inner_margin(egui::Margin::symmetric(22, 16)))
            .show(ctx, |ui| {
                let mut scroll = egui::ScrollArea::vertical().auto_shrink([false, false]);
                if self.shot.is_some() {
                    if let Ok(v) = std::env::var("COMPTA_SCROLL") {
                        if let Ok(y) = v.parse::<f32>() {
                            scroll = scroll.vertical_scroll_offset(y);
                        }
                    }
                }
                scroll
                    .show(ui, |ui| {
                        let content_w = (ui.available_width() - 22.0).max(320.0);
                        ui.set_max_width(content_w);
                        ui.set_width(content_w);
                        screens::show(self, ui);
                    });
                if self.is_education() {
                    let rect = ui.max_rect();
                    let text = "SIMULATION";
                    let galley = ui.painter().layout_no_wrap(
                        text.to_string(),
                        egui::FontId::proportional(72.0),
                        Color32::from_rgba_unmultiplied(112, 92, 236, 34),
                    );
                    ui.painter().galley(
                        rect.center() - galley.size() * 0.5,
                        galley,
                        Color32::from_rgba_unmultiplied(112, 92, 236, 34),
                    );
                }
            });
        self.toasts(ctx);
        screens::modals::show(self, ctx);
        self.screenshot_tick(ctx);
        #[cfg(not(target_arch = "wasm32"))]
        if self.shot.is_none() {
            self.updates.render(ctx);
        }
        #[cfg(target_arch = "wasm32")]
        crate::browser::persist();
        if self.dirty && !self.modal_open() && self.frame % 240 == 0 {
            self.save();
        }
    }
}

impl App {
    fn draw_top(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::top("topbar")
            .exact_height(64.0)
            .frame(
                egui::Frame::new()
                    .fill(GLASS_BAR)
                    .inner_margin(egui::Margin::symmetric(16, 10))
                    .stroke(Stroke::new(1.0, LINE)),
            )
            .show(ctx, |ui| {
                let mut switch: Option<String> = None;
                let mut switch_demo: Option<DemoKind> = None;
                let mut switch_exo: Option<String> = None;
                let mut switch_user: Option<String> = None;
                let mut new_dossier = false;
                let mut import_gp_dossier = false;
                let mut search_go = false;
                ui.horizontal(|ui| {
                    ui::draw_logo(ui, 32.0);
                    ui.vertical(|ui| {
                        ui.add_space(1.0);
                        ui.label(RichText::new("Compta Plus").size(16.5).strong().color(INK));
                        ui.label(RichText::new("PGI Plus · comptabilité générale & analytique").size(8.6).color(MUTED));
                    });
                    #[cfg(not(target_arch = "wasm32"))]
                    if ui.button("↻").on_hover_text("Vérifier la mise à jour").clicked() {
                        self.updates.request_manual();
                    }
                    ui.add_space(8.0);
                    ui.separator();
                    let current = self
                        .dossier
                        .as_ref()
                        .map(|d| {
                            if d.nom.chars().count() > 34 {
                                format!("{}…", d.nom.chars().take(34).collect::<String>())
                            } else {
                                d.nom.clone()
                            }
                        })
                        .unwrap_or_else(|| "Aucun dossier".into());
                    egui::ComboBox::from_id_salt("dossier_pick")
                        .width(238.0)
                        .selected_text(RichText::new(current).size(12.4).color(INK))
                        .show_ui(ui, |ui| {
                            if self.dossier.is_some() {
                                ui.label(RichText::new("DOSSIER ACTIF").size(8.6).color(MUTED));
                                if let Some(d) = &self.dossier {
                                    ui.label(RichText::new(&d.nom).size(11.5).strong());
                                }
                                ui.separator();
                            }
                            for r in &self.store.registry {
                                let active = self.dossier.as_ref().map(|d| d.id == r.id).unwrap_or(false);
                                let label = format!("{}  ·  {}", r.nom, r.exercice);
                                if ui.selectable_label(active, RichText::new(label).size(11.5)).clicked() {
                                    switch = Some(r.id.clone());
                                    ui.close_menu();
                                }
                            }
                            ui.separator();
                            ui.label(RichText::new("DÉMONSTRATIONS FICTIVES").size(8.6).color(MUTED));
                            for kind in [DemoKind::Aes, DemoKind::Association, DemoKind::Education, DemoKind::RecetteTva, DemoKind::RecetteBanque] {
                                if ui.button(RichText::new(kind.label()).size(11.2)).clicked() {
                                    switch_demo = Some(kind);
                                    ui.close_menu();
                                }
                            }
                            ui.separator();
                            if ui.button(RichText::new("Nouveau dossier…").size(11.5)).clicked() {
                                new_dossier = true;
                                ui.close_menu();
                            }
                            if ui
                                .button(RichText::new("Importer un dossier Gestion Plus…").size(11.5))
                                .on_hover_text("Reprend l'identité, l'exercice, les journaux, le plan, les tiers, la TVA, les banques et l'analytique dans un dossier isolé.")
                                .clicked()
                            {
                                import_gp_dossier = true;
                                ui.close_menu();
                            }
                        });
                    if let Some(d) = &self.dossier {
                        badge(ui, d.type_dossier.label(), if d.type_dossier == TypeDossier::Education { Tone::Blue } else { Tone::Accent });
                    }
                    ui.add_space(5.0);
                    if let Some(d) = &self.dossier {
                        let exo_label = d
                            .exercices
                            .iter()
                            .find(|e| e.label == self.exo)
                            .map(|e| format!("Exercice {} · {}", e.label, e.fin.fr()))
                            .unwrap_or_else(|| format!("Exercice {}", self.exo));
                        egui::ComboBox::from_id_salt("exo_pick")
                            .width(168.0)
                            .selected_text(RichText::new(exo_label).size(11.4).color(INK))
                            .show_ui(ui, |ui| {
                                for e in &d.exercices {
                                    let label = format!("{} · {} – {}", e.label, e.debut.fr(), e.fin.fr());
                                    if ui.selectable_label(e.label == self.exo, label).clicked() {
                                        switch_exo = Some(e.label.clone());
                                        ui.close_menu();
                                    }
                                }
                            });
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(RichText::new("?").size(13.0).strong().color(MUTED))
                                    .fill(CARD)
                                    .stroke(Stroke::new(1.0, LINE))
                                    .corner_radius(egui::CornerRadius::same(15))
                                    .min_size(egui::vec2(28.0, 28.0)),
                            )
                            .clicked()
                        {
                            self.show_help = true;
                        }
                        if ui::ghost_button(ui, "Enregistrer").clicked() {
                            self.save();
                            self.toast("Dossier enregistré.", Tone::Green);
                        }
                        if let Some(d) = &self.dossier {
                            let label = format!("{} · {}", d.current_user, d.role().label());
                            ui.menu_button(RichText::new(label).size(11.4).color(INK), |ui| {
                                ui.label(RichText::new("UTILISATEUR / RÔLE").size(8.6).color(MUTED));
                                for u in &d.users {
                                    if ui.selectable_label(u.nom == d.current_user, format!("{} — {}", u.nom, u.role.label())).clicked() {
                                        switch_user = Some(u.nom.clone());
                                    }
                                }
                                ui.separator();
                                ui.label(RichText::new("Le rôle conditionne la saisie, la validation et la clôture.").size(9.5).color(MUTED));
                            });
                        }
                        let search = ui.add(
                            egui::TextEdit::singleline(&mut self.saisie.search)
                                .hint_text(RichText::new("Rechercher…").size(10.8).color(FAINT))
                                .desired_width(170.0)
                                .margin(egui::Margin::symmetric(8, 5)),
                        );
                        if search.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                            search_go = true;
                        }
                    });
                });
                if let Some(id) = switch {
                    self.load_dossier(&id);
                }
                if let Some(kind) = switch_demo {
                    self.load_demo(kind);
                }
                if let Some(exo) = switch_exo {
                    self.km.date = self
                        .dossier
                        .as_ref()
                        .and_then(|d| d.exercice(&exo))
                        .map(|e| e.debut.iso())
                        .unwrap_or_else(|| format!("{exo}-01-01"));
                    self.exo = exo;
                    self.tva.period_index = 0;
                }
                if let Some(user) = switch_user {
                    if let Some(d) = self.dossier.as_mut() {
                        d.current_user = user.clone();
                        d.audit("connexion", &user, "Changement d'utilisateur et de rôle dans l'application locale.");
                    }
                    self.dirty = true;
                    self.save();
                    self.toast(format!("Utilisateur actif : {user}"), Tone::Accent);
                }
                if new_dossier {
                    self.modal_new_dossier = true;
                }
                if import_gp_dossier {
                    self.open_gp_dossier_import();
                }
                if search_go {
                    self.screen = Screen::Saisie;
                    self.saisie.selected = None;
                }
            });
    }

    fn draw_sidebar(&mut self, ctx: &egui::Context) {
        let width = if self.nav_collapsed { 64.0 } else { 224.0 };
        egui::SidePanel::left("nav")
            .exact_width(width)
            .resizable(false)
            .frame(
                egui::Frame::new()
                    .fill(GLASS_NAV)
                    .inner_margin(egui::Margin::symmetric(if self.nav_collapsed { 8 } else { 12 }, 12)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    if !self.nav_collapsed {
                        ui::section_label(ui, "Espace de travail");
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui
                            .add(egui::Button::new(RichText::new(if self.nav_collapsed { "»" } else { "«" }).size(13.0).color(MUTED)).frame(false))
                            .clicked()
                        {
                            self.nav_collapsed = !self.nav_collapsed;
                        }
                    });
                });
                ui.add_space(5.0);
                let drafts = self
                    .dossier
                    .as_ref()
                    .map(|d| d.ecritures.iter().filter(|e| e.exercice == self.exo && e.statut == Statut::Brouillon).count())
                    .unwrap_or(0);
                let pieces = self
                    .dossier
                    .as_ref()
                    .map(|d| d.pieces.iter().filter(|p| p.statut == "a_classer").count())
                    .unwrap_or(0);
                for s in Screen::all() {
                    let n = match s {
                        Screen::Saisie => drafts,
                        Screen::Pieces => pieces,
                        _ => 0,
                    };
                    if self.nav_item(ui, s, n) {
                        self.screen = s;
                    }
                }
                let spacer = (ui.available_height() - 122.0).max(0.0);
                ui.add_space(spacer);
                ui.add_space(6.0);
                if self.nav_collapsed {
                    if ui::text_button(ui, "⋯").on_hover_text("Aide").clicked() {
                        self.show_help = true;
                    }
                } else {
                    egui::Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
                        .stroke(Stroke::new(1.0, RIM))
                        .corner_radius(egui::CornerRadius::same(12))
                        .inner_margin(egui::Margin::symmetric(11, 9))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("●").size(8.0).color(GREEN));
                                ui.label(RichText::new("Données locales").size(10.5).strong().color(INK));
                            });
                            ui.label(RichText::new("Hors ligne · dossier isolé").size(9.2).color(MUTED));
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                if ui::text_button(ui, "Sauvegarder").clicked() {
                                    self.save();
                                    self.toast("Dossier enregistré.", Tone::Green);
                                }
                                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                    if ui::text_button(ui, "Aide").clicked() {
                                        self.show_help = true;
                                    }
                                });
                            });
                        });
                    ui.add_space(6.0);
                    ui.label(RichText::new("Compta Plus 1.0 · PGI Plus").size(8.4).color(FAINT));
                }
                let r = ui.max_rect();
                ui.painter().vline(r.right(), r.y_range(), Stroke::new(1.0, LINE));
            });
    }

    fn nav_item(&self, ui: &mut egui::Ui, s: Screen, count: usize) -> bool {
        let active = self.screen == s;
        let width = ui.available_width();
        let (rect, resp) = ui.allocate_exact_size(egui::vec2(width, 39.0), egui::Sense::click());
        if active {
            ui.painter().rect_filled(rect, egui::CornerRadius::same(11), ACCENT_SOFT);
            ui.painter().rect_stroke(
                rect,
                egui::CornerRadius::same(11),
                Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 190)),
                egui::StrokeKind::Inside,
            );
            let bar = egui::Rect::from_min_size(rect.min + egui::vec2(0.0, 8.0), egui::vec2(3.0, rect.height() - 16.0));
            ui.painter().rect_filled(bar, egui::CornerRadius::same(2), ACCENT);
        } else if resp.hovered() {
            ui.painter().rect_filled(rect, egui::CornerRadius::same(11), Color32::from_rgba_unmultiplied(255, 255, 255, 160));
        }
        let icon_rect = egui::Rect::from_min_size(rect.min + egui::vec2(14.0, 9.5), egui::vec2(20.0, 20.0));
        let mut icon_ui = ui.new_child(egui::UiBuilder::new().max_rect(icon_rect));
        ui::nav_icon(&mut icon_ui, s, active);
        if !self.nav_collapsed {
            ui.painter().text(
                egui::pos2(rect.left() + 43.0, rect.center().y),
                egui::Align2::LEFT_CENTER,
                s.label(),
                egui::FontId::proportional(12.4),
                if active { ACCENT_DARK } else { INK },
            );
            if count > 0 {
                let pos = egui::pos2(rect.right() - 14.0, rect.center().y);
                ui.painter().circle_filled(pos, 8.5, if active { ACCENT } else { Color32::from_rgba_unmultiplied(124, 134, 190, 70) });
                ui.painter().text(
                    pos,
                    egui::Align2::CENTER_CENTER,
                    format!("{}", count.min(99)),
                    egui::FontId::proportional(9.2),
                    if active { Color32::WHITE } else { ACCENT_DARK },
                );
            }
        }
        resp.on_hover_text(s.label()).clicked()
    }

    fn draw_status(&mut self, ctx: &egui::Context) {
        egui::TopBottomPanel::bottom("status")
            .exact_height(25.0)
            .frame(
                egui::Frame::new()
                    .fill(GLASS_BAR)
                    .inner_margin(egui::Margin::symmetric(16, 5))
                    .stroke(Stroke::new(1.0, LINE)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("●").size(7.0).color(GREEN));
                    ui.label(RichText::new("Hors ligne — aucune connexion externe").size(9.4).color(MUTED));
                    ui.add_space(10.0);
                    if let Some(d) = &self.dossier {
                        ui.label(RichText::new(format!("Dossier isolé : {}", d.id)).size(9.4).color(MUTED));
                        ui.add_space(8.0);
                        ui.label(RichText::new(format!("Exercice {}", self.exo)).size(9.4).color(MUTED));
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(format!("Dernière sauvegarde : {} · v1.0", self.last_saved)).size(9.4).color(MUTED));
                        ui.add_space(8.0);
                        if self.can_validate() {
                            ui.label(RichText::new("Rôle validation").size(9.2).color(ACCENT_DARK));
                        } else {
                            ui.label(RichText::new(format!("Rôle {}", self.role().label())).size(9.2).color(GOLD));
                        }
                    });
                });
            });
    }

    fn toasts(&mut self, ctx: &egui::Context) {
        if self.toasts.is_empty() {
            return;
        }
        egui::Area::new(egui::Id::new("toasts"))
            .anchor(egui::Align2::RIGHT_BOTTOM, egui::vec2(-18.0, -38.0))
            .order(egui::Order::Foreground)
            .interactable(false)
            .show(ctx, |ui| {
                for t in &self.toasts {
                    let (fg, bg, border) = match t.tone {
                        Tone::Green => (GREEN, Color32::from_rgba_unmultiplied(235, 252, 246, 245), Color32::from_rgba_unmultiplied(47, 140, 116, 80)),
                        Tone::Red => (RED, Color32::from_rgba_unmultiplied(255, 240, 244, 245), Color32::from_rgba_unmultiplied(190, 74, 100, 80)),
                        Tone::Gold => (Color32::from_rgb(146, 99, 34), Color32::from_rgba_unmultiplied(255, 248, 236, 245), Color32::from_rgba_unmultiplied(186, 135, 60, 80)),
                        _ => (ACCENT_DARK, Color32::from_rgba_unmultiplied(243, 240, 255, 245), Color32::from_rgba_unmultiplied(112, 92, 236, 90)),
                    };
                    egui::Frame::new()
                        .fill(bg)
                        .stroke(Stroke::new(1.0, border))
                        .corner_radius(egui::CornerRadius::same(12))
                        .inner_margin(egui::Margin::symmetric(15, 10))
                        .shadow(egui::epaint::Shadow {
                            offset: [0, 8],
                            blur: 24,
                            spread: 0,
                            color: Color32::from_rgba_unmultiplied(74, 76, 145, 34),
                        })
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("●").size(7.0).color(fg));
                                ui.label(RichText::new(&t.text).size(11.4).color(fg));
                            });
                        });
                    ui.add_space(5.0);
                }
            });
    }

    fn screenshot_tick(&mut self, ctx: &egui::Context) {
        let Some(shot) = self.shot.as_mut() else { return };
        if self.frame >= 90 && !shot.requested {
            ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(egui::UserData::default()));
            shot.requested = true;
        }
        let mut image = None;
        ctx.input(|i| {
            for ev in &i.events {
                if let egui::Event::Screenshot { image: img, .. } = ev {
                    image = Some(img.clone());
                }
            }
        });
        if let Some(img) = image {
            if !shot.saved {
                if let Some(parent) = shot.path.parent() {
                    let _ = crate::platform_fs::create_dir_all(parent);
                }
                let w = img.size[0] as u32;
                let h = img.size[1] as u32;
                let mut rgba = Vec::with_capacity((w * h * 4) as usize);
                for px in &img.pixels {
                    rgba.push(px.r());
                    rgba.push(px.g());
                    rgba.push(px.b());
                    rgba.push(px.a());
                }
                let _ = image::save_buffer(&shot.path, &rgba, w, h, image::ColorType::Rgba8);
                shot.saved = true;
            }
        }
        if shot.saved && self.frame >= 100 {
            // Une sortie immédiate évite un démontage OpenGL fragile en build
            // release sous Windows après la fermeture demandée par `--screenshot`.
            std::process::exit(0);
        }
        if self.frame > 170 {
            // Ne jamais laisser une vérification attendre indéfiniment une image
            // qui n'arrive pas : le code de sortie signale l'échec.
            std::process::exit(1);
        }
    }
}
