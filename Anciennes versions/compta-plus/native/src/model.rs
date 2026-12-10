//! Compta Plus domain model: dossiers, double-entry engine, VAT, lettering,
//! bank reconciliation, closing and FEC. All amounts are integer cents.

use crate::util::*;
use std::collections::{BTreeMap, BTreeSet};

// ------------------------------------------------------------------- enums

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TypeDossier {
    Entreprise,
    Association,
    Education,
}

impl Default for TypeDossier {
    fn default() -> Self {
        Self::Entreprise
    }
}

impl TypeDossier {
    pub fn code(self) -> &'static str {
        match self {
            Self::Entreprise => "entreprise",
            Self::Association => "association",
            Self::Education => "education",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Entreprise => "Entreprise",
            Self::Association => "Association",
            Self::Education => "Éducation (simulation)",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "association" => Self::Association,
            "education" => Self::Education,
            _ => Self::Entreprise,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RegimeTva {
    Encaissement,
    Debits,
    Franchise,
    Exonere,
}

impl Default for RegimeTva {
    fn default() -> Self {
        Self::Encaissement
    }
}

impl RegimeTva {
    pub fn code(self) -> &'static str {
        match self {
            Self::Encaissement => "encaissement",
            Self::Debits => "debits",
            Self::Franchise => "franchise",
            Self::Exonere => "exonere",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Encaissement => "TVA sur les encaissements",
            Self::Debits => "TVA sur les débits",
            Self::Franchise => "Franchise en base de TVA",
            Self::Exonere => "Exonéré de TVA",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "debits" => Self::Debits,
            "franchise" => Self::Franchise,
            "exonere" => Self::Exonere,
            _ => Self::Encaissement,
        }
    }
    pub fn assujetti(self) -> bool {
        matches!(self, Self::Encaissement | Self::Debits)
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Periodicite {
    Mensuelle,
    Trimestrielle,
    Annuelle,
}

impl Default for Periodicite {
    fn default() -> Self {
        Self::Mensuelle
    }
}

impl Periodicite {
    pub fn code(self) -> &'static str {
        match self {
            Self::Mensuelle => "mensuelle",
            Self::Trimestrielle => "trimestrielle",
            Self::Annuelle => "annuelle",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Mensuelle => "Mensuelle",
            Self::Trimestrielle => "Trimestrielle",
            Self::Annuelle => "Annuelle",
        }
    }    pub fn from_code(s: &str) -> Self {
        match s {
            "trimestrielle" => Self::Trimestrielle,
            "annuelle" => Self::Annuelle,
            _ => Self::Mensuelle,
        }
    }
    pub fn monthly(self) -> bool {
        matches!(self, Self::Mensuelle)
    }
    pub fn bounds(self, d: Date) -> (Date, Date) {
        match self {
            Self::Mensuelle => (d.first_of_month(), d.last_of_month()),
            Self::Trimestrielle => {
                let q = (d.m - 1) / 3;
                let st = Date::new(d.y, q * 3 + 1, 1);
                (st, st.add_months(3).add_days(-1))
            }
            Self::Annuelle => (Date::new(d.y, 1, 1), Date::new(d.y, 12, 31)),
        }
    }
}

/// Formulaire de TVA correspondant à la périodicité du dossier. Une périodicité
/// annuelle relève de la CA12 (exercice civil) ou de la CA12E (exercice décalé) ;
/// les périodicités mensuelle et trimestrielle relèvent de la CA3.
pub fn formulaire_tva(periodicite: Periodicite) -> &'static str {
    match periodicite {
        Periodicite::Annuelle => "CA12 / CA12E",
        _ => "CA3",
    }
}

/// Nom court du formulaire, pour les noms de fichiers d'export.
pub fn formulaire_tva_fichier(periodicite: Periodicite) -> &'static str {
    match periodicite {
        Periodicite::Annuelle => "CA12",
        _ => "CA3",
    }
}

/// Depuis le 1er janvier 2027, le régime simplifié de droit commun est remplacé
/// par le réel normal : une périodicité annuelle n'est plus compatible hors RSA
/// agricole. On avertit sans changer le paramètre du dossier.
pub fn periodicite_annuelle_incompatible_2027(periodicite: Periodicite, fin: Date) -> bool {
    periodicite == Periodicite::Annuelle && fin.y >= 2027
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Statut {
    #[default]
    Brouillon,
    Validee,
}

impl Statut {
    pub fn code(self) -> &'static str {
        match self {
            Self::Brouillon => "brouillon",
            Self::Validee => "validee",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Brouillon => "Brouillon",
            Self::Validee => "Validée",
        }
    }
    pub fn from_code(s: &str) -> Self {
        if s == "validee" {
            Self::Validee
        } else {
            Self::Brouillon
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum DocType {
    Facture,
    Avoir,
    Reglement,
    Achat,
    Frais,
    Virement,
    Ouverture,
    #[default]
    Autre,
}

impl DocType {
    pub fn code(self) -> &'static str {
        match self {
            Self::Facture => "facture",
            Self::Avoir => "avoir",
            Self::Reglement => "reglement",
            Self::Achat => "achat",
            Self::Frais => "frais",
            Self::Virement => "virement",
            Self::Ouverture => "ouverture",
            Self::Autre => "autre",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Facture => "Facture de vente",
            Self::Avoir => "Avoir",
            Self::Reglement => "Règlement",
            Self::Achat => "Facture d'achat",
            Self::Frais => "Frais bancaires",
            Self::Virement => "Virement interne",
            Self::Ouverture => "À-nouveaux",
            Self::Autre => "Écriture diverse",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "avoir" => Self::Avoir,
            "reglement" => Self::Reglement,
            "achat" => Self::Achat,
            "frais" => Self::Frais,
            "virement" => Self::Virement,
            "ouverture" => Self::Ouverture,
            "autre" => Self::Autre,
            _ => Self::Facture,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum TvaKind {
    #[default]
    Aucune,
    Collectee,
    Deductible,
    Autoliquidee,
    Exoneree,
    Franchise,
    HorsChamp,
}

impl TvaKind {
    pub fn code(self) -> &'static str {
        match self {
            Self::Aucune => "",
            Self::Collectee => "collectee",
            Self::Deductible => "deductible",
            Self::Autoliquidee => "autoliq",
            Self::Exoneree => "exoneree",
            Self::Franchise => "franchise",
            Self::HorsChamp => "hors_champ",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Aucune => "Non taxée",
            Self::Collectee => "TVA collectée",
            Self::Deductible => "TVA déductible",
            Self::Autoliquidee => "TVA autoliquidée",
            Self::Exoneree => "Exonérée",
            Self::Franchise => "Franchise",
            Self::HorsChamp => "Hors champ",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "collectee" => Self::Collectee,
            "deductible" => Self::Deductible,
            "autoliq" => Self::Autoliquidee,
            "exoneree" => Self::Exoneree,
            "franchise" => Self::Franchise,
            "hors_champ" => Self::HorsChamp,
            _ => Self::Aucune,
        }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum TypeJournal {
    Vente,
    Achat,
    Banque,
    Caisse,
    Od,
    ANotaux,
}

impl TypeJournal {
    pub fn code(self) -> &'static str {
        match self {
            Self::Vente => "vente",
            Self::Achat => "achat",
            Self::Banque => "banque",
            Self::Caisse => "caisse",
            Self::Od => "od",
            Self::ANotaux => "an",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Vente => "Ventes",
            Self::Achat => "Achats",
            Self::Banque => "Banque",
            Self::Caisse => "Caisse",
            Self::Od => "Opérations diverses",
            Self::ANotaux => "À Nouveaux",
        }
    }
    /// Groupe de journal EBP : 0 achats, 1 ventes, 2 trésorerie, 3 à-nouveaux,
    /// 4 opérations diverses (`JournalEntity.ImpactFromJournalTypeModification`,
    /// token 0x06007007, RVA 0x17f950).
    pub fn ebp_id(self) -> i16 {
        match self {
            Self::Achat => 0,
            Self::Vente => 1,
            Self::Banque | Self::Caisse => 2,
            Self::ANotaux => 3,
            Self::Od => 4,
        }
    }
    /// Codes historiques lus dans `EBP.Accounting.Module.Resources.Journal` :
    /// `JournalTypeSales` = « VE;VENTES », `JournalTypeTreasury` =
    /// « TR;TRÉSORERIE;TRESORERIE », etc.
    pub fn tokens(self) -> &'static str {
        match self {
            Self::Achat => "AC;ACHATS",
            Self::Vente => "VE;VENTES",
            Self::Banque | Self::Caisse => "TR;TRÉSORERIE;TRESORERIE",
            Self::Od => "OD;OPÉRATIONS DIVERSES;OPERATIONS DIVERSES",
            Self::ANotaux => "AN;ÀN;À NOUVEAUX;A NOUVEAUX",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "achat" => Self::Achat,
            "banque" => Self::Banque,
            "caisse" => Self::Caisse,
            "od" => Self::Od,
            "an" => Self::ANotaux,
            // Fichiers ou imports qui portent le code de groupe EBP (TR, VENTES…).
            _ => Self::from_tokens(s).unwrap_or(Self::Vente),
        }
    }
    /// Reconnaît un code de type EBP (« VENTES », « TRÉSORERIE »…). Le groupe
    /// trésorerie est rendu comme banque ; l'appelant précise caisse avec 530.
    pub fn from_tokens(s: &str) -> Option<Self> {
        let up = s.trim().to_uppercase();
        let up = up.as_str();
        match up {
            "AC" | "ACHATS" => Some(Self::Achat),
            "VE" | "VENTES" => Some(Self::Vente),
            "TR" | "TRÉSORERIE" | "TRESORERIE" => Some(Self::Banque),
            "OD" | "OPÉRATIONS DIVERSES" | "OPERATIONS DIVERSES" => Some(Self::Od),
            "AN" | "ÀN" | "À NOUVEAUX" | "A NOUVEAUX" => Some(Self::ANotaux),
            _ => None,
        }
    }
}

/// Mode de numérotation d'un journal, lu dans
/// `EBP.Accounting.Module.Common.Enums.JournalEnums/VoucherNumberingTypes`
/// (None = 0, Continuous = 1, Periodical = 2). Les libellés sont ceux de
/// `Resources.Enums` : « Manuelle », « Continue sur l'exercice »,
/// « Continue sur la période ».
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum NumerotationJournal {
    Manuelle,
    #[default]
    Exercice,
    Periode,
}

/// Mode de rapprochement bancaire, lu dans
/// `EBP.Accounting.Module.Common.Enums.GlobalEnums/ReconciliationMode` :
/// `None = 0` (« Aucun »), `Account = 1` (« Par compte »),
/// `Journal = 2` (« Par journal »). Les libellés viennent de
/// `Resources.Enums` (`GlobalEnums_ReconciliationMode_*`).
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum ModeRapprochement {
    #[default]
    ParCompte,
    ParJournal,
}

impl ModeRapprochement {
    pub fn code(self) -> &'static str {
        match self {
            Self::ParCompte => "compte",
            Self::ParJournal => "journal",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::ParCompte => "Par compte",
            Self::ParJournal => "Par journal",
        }
    }
    /// Valeur numérique du membre `GlobalEnums/ReconciliationMode`.
    pub fn ebp_id(self) -> i32 {
        match self {
            Self::ParCompte => 1,
            Self::ParJournal => 2,
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "journal" => Self::ParJournal,
            _ => Self::ParCompte,
        }
    }
}

impl NumerotationJournal {
    pub fn code(self) -> &'static str {
        match self {
            Self::Manuelle => "manuelle",
            Self::Exercice => "exercice",
            Self::Periode => "periode",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Manuelle => "Manuelle",
            Self::Exercice => "Continue sur l'exercice",
            Self::Periode => "Continue sur la période",
        }
    }
    /// Valeur numérique du membre `JournalEntity.VoucherNumbering`.
    pub fn ebp_id(self) -> i16 {
        match self {
            Self::Manuelle => 0,
            Self::Exercice => 1,
            Self::Periode => 2,
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "manuelle" => Self::Manuelle,
            "periode" => Self::Periode,
            _ => Self::Exercice,
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Role {
    #[default]
    Admin,
    Saisie,
    Validation,
    Lecture,
}

impl Role {
    pub fn code(self) -> &'static str {
        match self {
            Self::Admin => "admin",
            Self::Saisie => "saisie",
            Self::Validation => "validation",
            Self::Lecture => "lecture",
        }
    }
    pub fn label(self) -> &'static str {
        match self {
            Self::Admin => "Administrateur",
            Self::Saisie => "Saisie",
            Self::Validation => "Validation",
            Self::Lecture => "Lecture / comptable",
        }
    }
    pub fn from_code(s: &str) -> Self {
        match s {
            "saisie" => Self::Saisie,
            "validation" => Self::Validation,
            "lecture" => Self::Lecture,
            _ => Self::Admin,
        }
    }
    pub fn can_edit(self) -> bool {
        matches!(self, Self::Admin | Self::Saisie | Self::Validation)
    }
    pub fn can_validate(self) -> bool {
        matches!(self, Self::Admin | Self::Validation)
    }
    pub fn can_admin(self) -> bool {
        matches!(self, Self::Admin)
    }
}

// ----------------------------------------------------------------- records

#[derive(Clone, Debug, Default)]
pub struct Journal {
    pub code: String,
    pub libelle: String,
    pub type_journal: TypeJournal,
    pub actif: bool,
    /// Compte de contrepartie proposé par ce journal (ex. 512 pour la banque).
    /// Les saisies guidées et la saisie au km l'utilisent sans jamais l'imposer.
    pub compte_contrepartie: String,
    /// Mode de numérotation des écritures du journal. EBP le fixe par défaut à
    /// 1 (continue sur l'exercice) pour achats, ventes, trésorerie et OD, et à
    /// 0 (manuelle) pour les à-nouveaux.
    pub numerotation: NumerotationJournal,
}

impl Default for TypeJournal {
    fn default() -> Self {
        Self::Od
    }
}

#[derive(Clone, Debug, Default)]
pub struct Compte {
    pub num: String,
    pub libelle: String,
    pub classe: u8,
    pub collectif: bool,
    pub lettrable: bool,
    pub analytique: bool,
    pub actif: bool,
    pub plan_version: String,
}

#[derive(Clone, Debug, Default)]
pub struct Tiers {
    pub id: String,
    pub code: String,
    pub nom: String,
    pub type_tiers: String, // client / fournisseur / autre
    pub compte: String,
    pub email: String,
    pub actif: bool,
    pub siret: String,
    /// Compte de charge proposé automatiquement pour ce fournisseur
    /// (appris à la première saisie OCR et réutilisé ensuite).
    pub compte_charge: String,
    /// Taux de TVA habituel de ce fournisseur, en points de base (2000 = 20 %).
    pub tva_rate: i64,
}

#[derive(Clone, Debug, Default)]
pub struct Banque {
    pub id: String,
    pub nom: String,
    pub iban: String,
    pub compte: String,
    pub actif: bool,
}

#[derive(Clone, Debug)]
pub struct Ecriture {
    pub id: String,
    pub numero: String,
    pub journal: String,
    pub exercice: String,
    pub date_op: Date,
    pub date_piece: Date,
    pub date_compta: Date,
    pub date_validation: Option<Date>,
    pub libelle: String,
    pub reference: String,
    pub statut: Statut,
    pub origine: String,
    pub doc_type: DocType,
    pub doc_id: String,
    pub parent: String,
    pub source_key: String,
    pub source_rev: i64,
    pub extourne_de: String,
    pub extourne_par: String,
    pub exoneration: String,
    pub created_at: String,
    pub validated_by: String,
    pub note: String,
    pub hash: String,
}

impl Default for Ecriture {
    fn default() -> Self {
        Self {
            id: String::new(),
            numero: String::new(),
            journal: "OD".into(),
            exercice: String::new(),
            date_op: Date::new(2025, 1, 1),
            date_piece: Date::new(2025, 1, 1),
            date_compta: Date::new(2025, 1, 1),
            date_validation: None,
            libelle: String::new(),
            reference: String::new(),
            statut: Statut::Brouillon,
            origine: "saisie".into(),
            doc_type: DocType::Autre,
            doc_id: String::new(),
            parent: String::new(),
            source_key: String::new(),
            source_rev: 0,
            extourne_de: String::new(),
            extourne_par: String::new(),
            exoneration: String::new(),
            created_at: String::new(),
            validated_by: String::new(),
            note: String::new(),
            hash: String::new(),
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct Ventilation {
    pub axe: String,
    pub section: String,
    pub montant: Cents,
}

#[derive(Clone, Debug)]
pub struct Ligne {
    pub id: String,
    pub ecriture: String,
    pub ordre: u32,
    pub compte: String,
    pub tiers: String,
    pub libelle: String,
    pub debit: Cents,
    pub credit: Cents,
    pub tva_kind: TvaKind,
    pub tva_rate: i64,
    pub tva_base: Cents,
    pub echeance: Option<Date>,
    pub analytique: Vec<Ventilation>,
}

impl Default for Ligne {
    fn default() -> Self {
        Self {
            id: String::new(),
            ecriture: String::new(),
            ordre: 0,
            compte: String::new(),
            tiers: String::new(),
            libelle: String::new(),
            debit: 0,
            credit: 0,
            tva_kind: TvaKind::Aucune,
            tva_rate: 0,
            tva_base: 0,
            echeance: None,
            analytique: Vec::new(),
        }
    }
}

impl Ligne {
    pub fn montant(&self) -> Cents {
        self.debit - self.credit
    }
}

#[derive(Clone, Debug, Default)]
pub struct Piece {
    pub id: String,
    pub nom: String,
    pub sha: String,
    pub taille: u64,
    pub mime: String,
    pub statut: String, // a_classer / classee / manquante
    pub date_import: String,
    pub source: String,
    pub note: String,
    pub ecritures: Vec<String>,
    pub composite: Vec<String>, // piece ids assembled as pages
}

#[derive(Clone, Debug, Default)]
pub struct Lettrage {
    pub id: String,
    pub code: String,
    pub tiers: String,
    pub ligne: String,
    pub ecriture: String,
    pub date: String,
    pub montant: Cents,
    pub action: String, // lettrer / delettrer
    pub operateur: String,
    pub note: String,
}

#[derive(Clone, Debug, Default)]
pub struct Allocation {
    pub id: String,
    pub facture: String,
    pub reglement: String,
    pub montant: Cents,
    pub date: Date,
    pub kind: String, // paiement / avoir
    pub code: String,
}

#[derive(Clone, Debug, Default)]
pub struct Releve {
    pub id: String,
    pub compte: String,
    pub iban: String,
    pub debut: Date,
    pub fin: Date,
    pub solde_initial: Cents,
    pub solde_final: Cents,
    pub fichier: String,
    pub sha: String,
    pub importe_le: String,
    pub origine: String,
}

#[derive(Clone, Debug, Default)]
pub struct Operation {
    pub id: String,
    pub releve: String,
    pub date_op: Date,
    pub date_valeur: Date,
    pub libelle: String,
    pub reference: String,
    pub montant: Cents,
    pub pointage_ligne: String,
    pub rapproche: String,
    pub kind: String,
}

#[derive(Clone, Debug, Default)]
pub struct Pointage {
    pub id: String,
    pub releve: String,
    pub operation: String,
    pub ligne: String,
    pub date: String,
    pub operateur: String,
    pub action: String,
}

#[derive(Clone, Debug, Default)]
pub struct Rapprochement {
    pub id: String,
    pub releve: String,
    pub date: String,
    pub statut: String,
    pub ecart: Cents,
    pub operateur: String,
    pub detail: String,
}

#[derive(Clone, Debug)]
pub struct TvaSnapshot {
    pub id: String,
    pub debut: Date,
    pub fin: Date,
    pub regime: RegimeTva,
    pub date: String,
    pub statut: String, // brouillon / depose / accepte
    pub collectee: Cents,
    pub deductible: Cents,
    pub autoliq_collectee: Cents,
    pub autoliq_deductible: Cents,
    pub credit_anterieur: Cents,
    pub due: Cents,
    pub credit: Cents,
    pub coverage_ok: bool,
    pub hash: String,
    pub operateur: String,
    pub depot_date: String,
    pub depot_reference: String,
}

impl Default for TvaSnapshot {
    fn default() -> Self {
        Self {
            id: String::new(),
            debut: Date::new(2025, 1, 1),
            fin: Date::new(2025, 1, 31),
            regime: RegimeTva::Encaissement,
            date: String::new(),
            statut: "brouillon".into(),
            collectee: 0,
            deductible: 0,
            autoliq_collectee: 0,
            autoliq_deductible: 0,
            credit_anterieur: 0,
            due: 0,
            credit: 0,
            coverage_ok: false,
            hash: String::new(),
            operateur: String::new(),
            depot_date: String::new(),
            depot_reference: String::new(),
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct TvaDetail {
    pub snapshot: String,
    pub case: String,
    pub libelle: String,
    pub base: Cents,
    pub taux: i64,
    pub taxe: Cents,
    pub sources: String,
}

#[derive(Clone, Debug, Default)]
pub struct Cloture {
    pub id: String,
    pub date: String,
    pub exercice: String,
    pub statut: String,
    pub total_debit: Cents,
    pub total_credit: Cents,
    pub backup: String,
    pub operateur: String,
    pub note: String,
}

#[derive(Clone, Debug, Default)]
pub struct Immo {
    pub id: String,
    pub libelle: String,
    pub compte: String,
    pub compte_amort: String,
    pub date_service: Date,
    pub base: Cents,
    pub duree: u32,
    /// Base du prorata temporis : 360 ou 365 jours (défaut 365).
    pub base_jours: u16,
    pub methode: String,
    pub cession_date: Option<Date>,
    pub cession_valeur: Cents,
    pub actif: bool,
}

#[derive(Clone, Debug, Default)]
pub struct Axe {
    pub id: String,
    pub libelle: String,
    pub obligatoire: bool,
    pub comptes: Vec<String>,
}

#[derive(Clone, Debug, Default)]
pub struct Section {
    pub axe: String,
    pub id: String,
    pub libelle: String,
    /// Code du projet Projet Plus associé (facultatif), pour rattacher la
    /// ventilation analytique au suivi de projet de la suite PGI Plus.
    pub projet: String,
    pub actif: bool,
}

impl Section {
    pub fn new(axe: &str, id: &str, libelle: &str) -> Self {
        Self {
            axe: axe.into(),
            id: id.into(),
            libelle: libelle.into(),
            projet: String::new(),
            actif: true,
        }
    }
}

/// Une part d'un modèle de ventilation : une section et son poids relatif.
/// Les poids sont des parts librement choisies (60 / 40, 1 / 1 / 1...) ;
/// la répartition au centime est faite par `util::allocate`.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct PartModeleVentilation {
    pub section: String,
    pub poids: i64,
}

/// Un modèle de ventilation réutilisable sur un axe analytique, propre au
/// dossier. Il ne remplace jamais une ventilation saisie : il la propose et
/// l'utilisateur l'applique explicitement.
#[derive(Clone, Debug, Default)]
pub struct ModeleVentilation {
    pub id: String,
    pub nom: String,
    pub axe: String,
    pub parts: Vec<PartModeleVentilation>,
}

impl ModeleVentilation {
    pub fn total_poids(&self) -> i64 {
        self.parts.iter().map(|p| p.poids.max(0)).sum()
    }

    /// Répartit un montant au centime selon les poids, sans perdre de centime.
    /// Le plus fort reste reçoit les centimes restants (méthode du plus fort
    /// reste), donc la somme des parts égale toujours exactement `montant`.
    pub fn repartir(&self, montant: Cents) -> Vec<(String, Cents)> {
        let kept: Vec<&PartModeleVentilation> = self.parts.iter().filter(|p| p.poids > 0).collect();
        let weights: Vec<i64> = kept.iter().map(|p| p.poids).collect();
        let shares = crate::util::allocate(montant, &weights);
        kept.iter()
            .zip(shares)
            .map(|(p, m)| (p.section.clone(), m))
            .collect()
    }
}

/// Un projet de la suite Projet Plus, référencé par les sections analytiques.
#[derive(Clone, Debug, Default)]
pub struct Projet {
    pub code: String,
    pub nom: String,
    pub statut: String, // actif / clos
}

#[derive(Clone, Debug, Default)]
pub struct AuditEvent {
    pub id: String,
    pub date: String,
    pub utilisateur: String,
    pub role: String,
    pub action: String,
    pub cible: String,
    pub details: String,
    pub hash_prev: String,
    pub hash: String,
}

#[derive(Clone, Debug, Default)]
pub struct ImportBatch {
    pub key: String,
    pub source: String,
    pub doc_type: String,
    pub doc_id: String,
    pub revision: i64,
    pub hash: String,
    pub ecriture: String,
    pub statut: String,
    pub imported_at: String,
    pub message: String,
}

#[derive(Clone, Debug, Default)]
pub struct User {
    pub id: String,
    pub nom: String,
    pub role: Role,
}

#[derive(Clone, Debug, Default)]
pub struct Exercice {
    pub label: String,
    pub debut: Date,
    pub fin: Date,
    pub statut: String, // ouvert / clos
}

#[derive(Clone, Debug, Default)]
pub struct PeriodeLock {
    pub exercice: String,
    pub fin: Date,
    pub operateur: String,
    pub date: String,
}

/// EBP's `StringOperations.GetNextTextValue` (RVA 0x310aa4, token 0x0600c406).
/// The alphabet is A–Z and 0–9 only; punctuation between '9' and 'A' is
/// skipped exactly as EBP does ('9'+1 → '0' with a carry).
pub fn increment_applying_code(code: &str, upper: bool) -> String {
    let mut chars: Vec<char> = code.to_uppercase().chars().collect();
    if chars.is_empty() {
        return if upper { "AAA".into() } else { "aaa".into() };
    }
    let mut carry = true;
    let mut i = chars.len();
    while i > 0 && carry {
        i -= 1;
        let next = chars[i] as u32 + 1;
        if next > 'Z' as u32 {
            chars[i] = 'A';
        } else if next > '9' as u32 && next < 'A' as u32 {
            chars[i] = '0';
        } else if let Some(c) = char::from_u32(next) {
            chars[i] = c;
            carry = false;
        }
    }
    let out: String = chars.into_iter().collect();
    if upper {
        out
    } else {
        out.to_lowercase()
    }
}

/// Montant signé d'une ligne de relevé, comme
/// `BankReportLineEntity.GetBankLineAmount` (token `0x0600c024`,
/// RVA `0x3001e0`) : un crédit non nul est positif ; sinon un débit non nul
/// est négatif ; si les deux sont renseignés et non nuls, le résultat est 0.
///
/// Compta Plus stocke déjà `débit - crédit` sur ses lignes de banque ; ce
/// helper documente la convention EBP (crédit positif) et sert aux tests,
/// il ne doit pas servir à inverser les montants du dossier.
pub fn ebp_bank_line_amount(debit: Cents, credit: Cents) -> Cents {
    if credit != 0 && debit != 0 {
        0
    } else if credit != 0 {
        credit
    } else if debit != 0 {
        -debit
    } else {
        0
    }
}

/// Règle exacte de `BankReconciliationEntity.IsAmountReconciliable`
/// (token `0x06007bd8`, RVA `0x1c6e90`) : en mode « Par compte » (1) les deux
/// montants signés sont égaux au centime ; en mode « Par journal » (2) ils
/// sont opposés. Aucune tolérance : EBP compare des `decimal` exacts.
pub fn ebp_is_amount_reconciliable(mode: ModeRapprochement, bank: Cents, entry: Cents) -> bool {
    match mode {
        ModeRapprochement::ParCompte => bank == entry,
        ModeRapprochement::ParJournal => bank == -entry,
    }
}

/// Longueur minimale d'un compte pour être « de détail » :
/// `AccountEntity.MINIMUM_SIZE_TO_BE_DETAILED` (champ `0x040024e8`, initialisé
/// à 3 par le `.cctor` token `0x0600ad6b`, RVA `0x2a12ab`).
pub const EBP_MINIMUM_ACCOUNT_SIZE_TO_BE_DETAILED: usize = 3;

/// Caractères que `AccountHelper.AccountNumberContaintLetter` (token
/// `0x0600d230`, RVA `0x37bcd1`) traite comme « lettre » dans un numéro :
/// `A`–`Z`, souligné, arobase et tiret.
pub const EBP_ACCOUNT_LETTER_CHARS: &str = "ABCDEFGHIJKLMNOPQRSTUVWXYZ_@-";

/// `AccountHelper.CheckAccountTwoDigitBeforeText` (token `0x0600d254`,
/// RVA `0x37e2a0`) : les **deux premiers** caractères d'un compte général
/// doivent être numériques. La méthode d'origine rend `true` dès qu'un des
/// deux premiers caractères n'est pas un chiffre.
pub fn ebp_two_first_chars_are_digits(num: &str) -> bool {
    num.chars().take(2).all(|c| c.is_ascii_digit())
}

/// `AccountEntity.CheckRootAccountNumber` (token `0x0600ad57`,
/// RVA `0x2a0ce0`) : un compte racine doit être exclusivement numérique.
pub fn ebp_root_account_number_is_numeric(num: &str) -> bool {
    !num.is_empty() && num.chars().all(|c| c.is_ascii_digit())
}

/// Table de correspondance et messages de contrôle d'un numéro de compte.
#[derive(Clone, Debug, Default)]
pub struct AccountNumberCheck {
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
}

/// Contrôles réels sur un numéro de compte général, lus dans
/// `AccountEntity.CheckGeneralAccountNumber` (token `0x0600ad58`,
/// RVA `0x2a0d38`) et dans les ressources `Resources.Errors` :
/// - `Account_GeneralAccountNumberTwoDigits` : les 2 premiers caractères
///   doivent être numériques (bloquant) ;
/// - `Account_MinimalNumberSizeRequired_Content` : au moins 3 caractères pour
///   être un compte de détail (avertissement) ;
/// - `Account_IsNotL47AccountNumber` : l'article L. 47 A du LPF recommande
///   trois caractères numériques au début ; sinon le FEC convertit le code.
pub fn ebp_check_general_account_number(num: &str) -> AccountNumberCheck {
    let mut check = AccountNumberCheck::default();
    let num = num.trim();
    if num.is_empty() {
        check.errors.push("Le numéro de compte doit être renseigné.".into());
        return check;
    }
    if !ebp_two_first_chars_are_digits(num) {
        check
            .errors
            .push("Les 2 premiers caractères d'un numéro de compte doivent être numériques.".into());
    }
    if num.chars().count() < EBP_MINIMUM_ACCOUNT_SIZE_TO_BE_DETAILED {
        check.warnings.push(format!(
            "Le compte {num} doit avoir une longueur supérieure ou égale à {EBP_MINIMUM_ACCOUNT_SIZE_TO_BE_DETAILED} caractères pour pouvoir être de détail."
        ));
    }
    if let Some(third) = num.chars().nth(2) {
        if !third.is_ascii_digit() {
            check.warnings.push(
                "D'après l'article L. 47 A du livre des procédures fiscales, un numéro de compte doit commencer par trois caractères numériques. Le FEC insérera un chiffre en 3e position et générera la table de correspondance."
                    .into(),
            );
        }
    }
    check
}

/// `AccountHelper.GetAccountNumberL47AFormat` (token `0x0600d21c`,
/// RVA `0x37aad0`) : si le 3e caractère du compte n'est pas un chiffre, insère
/// un `0` en 3e position, puis ajoute le plus petit suffixe (`""`, `1`, `2`…)
/// qui donne un compte encore libre dans le plan. Un compte de moins de trois
/// caractères, ou dont le 3e caractère est déjà un chiffre, est rendu tel quel.
pub fn ebp_l47a_account_number(num: &str, exists: impl Fn(&str) -> bool) -> String {
    let chars: Vec<char> = num.chars().collect();
    if chars.len() < 3 || chars[2].is_ascii_digit() {
        return num.to_string();
    }
    let mut base: String = chars[..2].iter().collect();
    base.push('0');
    base.extend(chars[2..].iter());
    let mut suffix = String::new();
    let mut counter: u64 = 0;
    loop {
        let candidate = format!("{base}{suffix}");
        if !exists(&candidate) {
            return candidate;
        }
        counter += 1;
        suffix = counter.to_string();
    }
}

/// Score de `AutoReconciliationItem.FillMatchCountValue`
/// (token `0x0600ed5c`, RVA `0x411194`) : +2 si la référence du relevé égale
/// le numéro de pièce de l'écriture (`VoucherNumber`), +1 si elle égale le
/// numéro de document (`DocumentNumber`). Une chaîne vide ne marque jamais.
pub fn ebp_document_note(reference: &str, voucher_number: &str, document_number: &str) -> i32 {
    let mut note = 0;
    if !reference.is_empty() && !voucher_number.is_empty() && reference == voucher_number {
        note += 2;
    }
    if !reference.is_empty() && !document_number.is_empty() && reference == document_number {
        note += 1;
    }
    note
}

// ------------------------------------------------- prorata temporis (EBP)
//
// Valeurs lues dans `EBP.Accounting.Module.Common.Helpers.ProrataTemporisHelper`
// (type `0x02000d21`, assembly 24.5.12212.0) :
//   - `ProrataTemporis`               token 0x0600cbfd, RVA 0x32a1c4
//   - `ExtendProrataTemporis`         token 0x0600cbff, RVA 0x32a270
//   - `ProrataTemporisOn365DaysMethod` token 0x0600cc00, RVA 0x32a29f
//   - `ProrataTemporisOn360DaysMethod` token 0x0600cc01, RVA 0x32a2c0
//   - `GetDays360`                    token 0x0600cc02, RVA 0x32a2e4
//   - `GetDays365`                    token 0x0600cc03, RVA 0x32a4a8
//
// `ProrataTemporis` lit `RegularisationDefaultOption.CalculType`
// (`CapitalAssetEnums/CalculType`) : 0 = 360 jours, 1 = 365 jours, autre = 0.
// La méthode 360 rend `GetDays360 / 360.0`, la méthode 365 `GetDays365 / 365.0`.

/// Nombre de mois calendaires entre deux dates (peut être négatif), comme
/// `DateOperations.GetMonthsBetween`.
fn months_between(a: Date, b: Date) -> i64 {
    (b.y as i64 - a.y as i64) * 12 + (b.m as i64 - a.m as i64)
}

/// `GetDays360(start, end)` : décompte 30/360 de l'original, avec ses cas
/// particuliers (mois de février, fin de mois, même jour). Le résultat n'est
/// jamais négatif pour deux dates croissantes.
pub fn ebp_get_days_360(start: Date, end: Date) -> i64 {
    let first_next_month = start.first_of_month().add_months(1);
    let end_first_month = end.first_of_month();
    let leap = is_leap(end.y);

    // Même jour : 1, plus le rattrapage de février de l'IL.
    if start == end {
        let mut r = 1;
        if !leap && end.m == 2 && end.d == 28 {
            r += 2;
        }
        if leap && end.m == 2 && end.d == 29 {
            r += 1;
        }
        return r;
    }

    // Même mois : jours inclusifs, bornés à 30, avec les mêmes rattrapages.
    if start.y == end.y && start.m == end.m {
        let mut r = 1 + (end.days() - start.days());
        if end.d == 31 {
            r -= 1;
        }
        if !leap && end.m == 2 && end.d == 28 {
            r += 2;
        }
        if leap && end.m == 2 && end.d == 29 {
            r += 1;
        }
        return r.min(30);
    }

    // Mois différents : jour de départ ramené sur une base 30, jour d'arrivée
    // ramené à 30 quand le lendemain est le 1er du mois.
    let s = if start.d == 1 {
        30
    } else if start.d == 30 || start.d == 31 {
        1
    } else {
        31 - start.d as i64
    };
    let e = if end.add_days(1).d == 1 { 30 } else { end.d as i64 };

    if months_between(first_next_month, end) > 0 {
        let span = months_between(first_next_month, end_first_month.add_days(-1));
        30 * (1 + span) + e + s
    } else {
        s + e
    }
}

/// `GetDays365(start, end)` : jours inclusifs, moins chaque 29 février
/// strictement postérieur au départ et jusqu'à l'arrivée incluse. Une année
/// civile complète rend donc 365, même bissextile.
pub fn ebp_get_days_365(start: Date, end: Date) -> i64 {
    let inclusive = (end.add_days(1).days() - start.days()) as i64;
    let mut leap_days = 0;
    for y in start.y..=end.y {
        if is_leap(y) {
            let feb29 = Date::new(y, 2, 29);
            if feb29 > start && feb29 <= end {
                leap_days += 1;
            }
        }
    }
    inclusive - leap_days
}

/// Décompte de jours selon la base choisie, comme `GetDays` : 360 ou 365, et
/// `1` pour tout autre `CalculType` (branche `IL_0042` de `GetDays`).
pub fn ebp_prorata_days(start: Date, end: Date, base_jours: u16) -> i64 {
    match base_jours {
        360 => ebp_get_days_360(start, end),
        365 => ebp_get_days_365(start, end),
        _ => 1,
    }
}

// ------------------------------------------------------------------ dossier

#[derive(Clone, Debug)]
pub struct Dossier {
    pub id: String,
    pub nom: String,
    pub forme: String,
    pub siren: String,
    pub siret: String,
    pub adresse: String,
    pub ville: String,
    pub ape: String,
    pub type_dossier: TypeDossier,
    pub devise: String,
    pub exercices: Vec<Exercice>,
    pub exercice_courant: String,
    pub regime_tva: RegimeTva,
    pub periodicite: Periodicite,
    pub plan_version: String,
    pub verrou: Option<Date>,
    pub tva_regles_version: String,
    pub note: String,
    pub created_at: String,
    pub updated_at: String,
    pub next_id: u32,
    pub current_user: String,
    pub users: Vec<User>,
    pub journaux: Vec<Journal>,
    pub comptes: Vec<Compte>,
    pub tiers: Vec<Tiers>,
    pub banques: Vec<Banque>,
    pub ecritures: Vec<Ecriture>,
    pub lignes: Vec<Ligne>,
    pub pieces: Vec<Piece>,
    pub lettrages: Vec<Lettrage>,
    pub allocations: Vec<Allocation>,
    pub releves: Vec<Releve>,
    pub operations: Vec<Operation>,
    pub pointages: Vec<Pointage>,
    pub rapprochements: Vec<Rapprochement>,
    pub snapshots: Vec<TvaSnapshot>,
    pub tva_details: Vec<TvaDetail>,
    pub clotures: Vec<Cloture>,
    pub immos: Vec<Immo>,
    pub axes: Vec<Axe>,
    pub sections: Vec<Section>,
    pub projets: Vec<Projet>,
    /// Modèles de ventilation réutilisables, propres au dossier.
    pub modeles_analytique: Vec<ModeleVentilation>,
    pub audit: Vec<AuditEvent>,
    pub imports: Vec<ImportBatch>,
    pub locks: Vec<PeriodeLock>,
    pub an_generes: bool,
    /// Modules PGI Plus reliés à ce dossier, tels que repris de Gestion Plus.
    /// Un module absent ou inactif reste visible, jamais activé en silence.
    pub modules: Vec<String>,
    /// Lien technique vers le dossier d'origine Gestion Plus. Il ne remplace
    /// jamais l'identité propre du dossier Compta Plus.
    pub gp_source: String,
    pub gp_entity_id: String,
    pub gp_package_id: String,
    pub gp_revision: i64,
    pub gp_contract: String,
    pub gp_imported_at: String,
    pub gp_import_hash: String,
}

impl Default for Dossier {
    fn default() -> Self {
        Self {
            id: String::new(),
            nom: String::new(),
            forme: String::new(),
            siren: String::new(),
            siret: String::new(),
            adresse: String::new(),
            ville: String::new(),
            ape: String::new(),
            type_dossier: TypeDossier::Entreprise,
            devise: "EUR".into(),
            exercices: Vec::new(),
            exercice_courant: String::new(),
            regime_tva: RegimeTva::Encaissement,
            periodicite: Periodicite::Mensuelle,
            plan_version: "PCG 2025".into(),
            verrou: None,
            tva_regles_version: "TVA-2026.1".into(),
            note: String::new(),
            created_at: now_iso(),
            updated_at: now_iso(),
            next_id: 1,
            current_user: "Camille".into(),
            users: vec![User {
                id: "u1".into(),
                nom: "Camille".into(),
                role: Role::Admin,
            }],
            journaux: Vec::new(),
            comptes: Vec::new(),
            tiers: Vec::new(),
            banques: Vec::new(),
            ecritures: Vec::new(),
            lignes: Vec::new(),
            pieces: Vec::new(),
            lettrages: Vec::new(),
            allocations: Vec::new(),
            releves: Vec::new(),
            operations: Vec::new(),
            pointages: Vec::new(),
            rapprochements: Vec::new(),
            snapshots: Vec::new(),
            tva_details: Vec::new(),
            clotures: Vec::new(),
            immos: Vec::new(),
            axes: Vec::new(),
            sections: Vec::new(),
            projets: Vec::new(),
            modeles_analytique: Vec::new(),
            audit: Vec::new(),
            imports: Vec::new(),
            locks: Vec::new(),
            an_generes: false,
            modules: Vec::new(),
            gp_source: String::new(),
            gp_entity_id: String::new(),
            gp_package_id: String::new(),
            gp_revision: 0,
            gp_contract: String::new(),
            gp_imported_at: String::new(),
            gp_import_hash: String::new(),
        }
    }
}

// ------------------------------------------------------------------ helpers

impl Dossier {
    pub fn next_id(&mut self, prefix: &str) -> String {
        let id = format!("{}{:06}", prefix, self.next_id);
        self.next_id += 1;
        id
    }

    pub fn exercice(&self, label: &str) -> Option<&Exercice> {
        self.exercices.iter().find(|e| e.label == label)
    }

    pub fn exercice_courant_ref(&self) -> Option<&Exercice> {
        self.exercice(&self.exercice_courant)
    }

    pub fn current_user(&self) -> User {
        self.users
            .iter()
            .find(|u| u.nom == self.current_user)
            .cloned()
            .unwrap_or(User {
                id: "u1".into(),
                nom: self.current_user.clone(),
                role: Role::Admin,
            })
    }

    pub fn role(&self) -> Role {
        self.current_user().role
    }

    pub fn compte(&self, num: &str) -> Option<&Compte> {
        self.comptes.iter().find(|c| c.num == num)
    }

    pub fn tiers_by_id(&self, id: &str) -> Option<&Tiers> {
        self.tiers.iter().find(|t| t.id == id)
    }

    pub fn tiers_by_code(&self, code: &str) -> Option<&Tiers> {
        self.tiers.iter().find(|t| t.code == code)
    }

    pub fn journal(&self, code: &str) -> Option<&Journal> {
        self.journaux.iter().find(|j| j.code == code)
    }

    pub fn section(&self, axe: &str, id: &str) -> Option<&Section> {
        self.sections.iter().find(|s| s.axe == axe && s.id == id)
    }

    pub fn projet(&self, code: &str) -> Option<&Projet> {
        self.projets.iter().find(|p| p.code == code)
    }

    /// Compte de contrepartie du journal, ou `defaut` si le journal n'en fixe
    /// pas. C'est ce qui rend un journal personnalisé réellement utile.
    pub fn contrepartie(&self, journal: &str, defaut: &str) -> String {
        self.journal(journal)
            .map(|j| j.compte_contrepartie.clone())
            .filter(|c| !c.is_empty())
            .unwrap_or_else(|| defaut.into())
    }

    /// Nombre d'écritures qui utilisent un journal (pour interdire une
    /// suppression silencieuse).
    pub fn journal_usage(&self, code: &str) -> usize {
        self.ecritures.iter().filter(|e| e.journal == code).count()
    }

    /// Nombre de lignes qui utilisent un compte.
    pub fn compte_usage(&self, num: &str) -> usize {
        self.lignes.iter().filter(|l| l.compte == num).count()
    }

    /// Nombre de lignes ventilées sur une section.
    pub fn section_usage(&self, axe: &str, id: &str) -> usize {
        self.lignes
            .iter()
            .flat_map(|l| l.analytique.iter())
            .filter(|v| v.axe == axe && v.section == id)
            .count()
    }

    /// Applique un modèle de ventilation à un montant de ligne. Le modèle
    /// doit appartenir à un axe du dossier, et toutes ses sections doivent
    /// exister, être actives et appartenir au même axe. La somme des parts
    /// égale exactement le montant (aucun centime perdu).
    pub fn appliquer_modele_ventilation(
        &self,
        modele_id: &str,
        montant: Cents,
    ) -> Result<Vec<Ventilation>, String> {
        let modele = self
            .modeles_analytique
            .iter()
            .find(|m| m.id == modele_id)
            .ok_or_else(|| "Modèle de ventilation introuvable.".to_string())?;
        if self.axes.iter().all(|a| a.id != modele.axe) {
            return Err(format!("L'axe « {} » du modèle n'existe plus dans ce dossier.", modele.axe));
        }
        if modele.parts.is_empty() || modele.total_poids() <= 0 {
            return Err("Ce modèle n'a aucune part positive : renseignez au moins une section.".into());
        }
        for part in &modele.parts {
            let section = self
                .sections
                .iter()
                .find(|s| s.axe == modele.axe && s.id == part.section)
                .ok_or_else(|| {
                    format!(
                        "La section « {} » du modèle n'existe pas sur l'axe « {} ».",
                        part.section, modele.axe
                    )
                })?;
            if !section.actif {
                return Err(format!(
                    "La section « {} » du modèle est inactive : réactivez-la ou corrigez le modèle.",
                    part.section
                ));
            }
            if part.poids < 0 {
                return Err("Un poids de modèle ne peut pas être négatif.".into());
            }
        }
        Ok(modele
            .repartir(montant)
            .into_iter()
            .map(|(section, montant)| Ventilation {
                axe: modele.axe.clone(),
                section,
                montant,
            })
            .collect())
    }

    pub fn ecriture(&self, id: &str) -> Option<&Ecriture> {
        self.ecritures.iter().find(|e| e.id == id)
    }

    pub fn ecriture_mut(&mut self, id: &str) -> Option<&mut Ecriture> {
        self.ecritures.iter_mut().find(|e| e.id == id)
    }

    pub fn lignes_of(&self, ecriture: &str) -> Vec<&Ligne> {
        let mut v: Vec<&Ligne> = self.lignes.iter().filter(|l| l.ecriture == ecriture).collect();
        v.sort_by_key(|l| l.ordre);
        v
    }

    pub fn lignes_of_mut(&mut self, ecriture: &str) -> Vec<&mut Ligne> {
        let mut v: Vec<&mut Ligne> = self
            .lignes
            .iter_mut()
            .filter(|l| l.ecriture == ecriture)
            .collect();
        v.sort_by_key(|l| l.ordre);
        v
    }

    pub fn entry_totals(&self, ecriture: &str) -> (Cents, Cents) {
        self.lignes
            .iter()
            .filter(|l| l.ecriture == ecriture)
            .fold((0, 0), |(d, c), l| (d + l.debit, c + l.credit))
    }

    pub fn entry_ttc(&self, ecriture: &str) -> Cents {
        let (d, c) = self.entry_totals(ecriture);
        d.max(c)
    }

    pub fn entry_vat(&self, ecriture: &str) -> Cents {
        self.lignes
            .iter()
            .filter(|l| l.ecriture == ecriture && l.tva_kind == TvaKind::Collectee)
            .map(|l| l.credit - l.debit)
            .sum()
    }

    pub fn entry_tiers(&self, ecriture: &str) -> String {
        self.lignes
            .iter()
            .find(|l| l.ecriture == ecriture && !l.tiers.is_empty())
            .map(|l| l.tiers.clone())
            .unwrap_or_default()
    }

    pub fn current_exercice(&self) -> Exercice {
        self.exercice_courant_ref().cloned().unwrap_or(Exercice {
            label: "2025".into(),
            debut: Date::new(2025, 1, 1),
            fin: Date::new(2025, 12, 31),
            statut: "ouvert".into(),
        })
    }

    pub fn entries_for(&self, exo: &str) -> Vec<&Ecriture> {
        self.ecritures.iter().filter(|e| e.exercice == exo).collect()
    }

    pub fn validated_for(&self, exo: &str) -> Vec<&Ecriture> {
        self.ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee)
            .collect()
    }

    pub fn period_locked(&self, d: Date) -> bool {
        self.verrou.map(|v| d <= v).unwrap_or(false)
            || self.locks.iter().any(|l| d <= l.fin)
    }

    /// A simulation dossier can never be used for a real fiscal or payment act.
    pub fn peut_transmettre(&self) -> bool {
        self.type_dossier != TypeDossier::Education
    }

    pub fn is_closed(&self, label: &str) -> bool {
        self.exercice(label)
            .map(|e| e.statut == "clos")
            .unwrap_or(false)
    }

    pub fn numero_used(&self, journal: &str, numero: &str) -> bool {
        self.ecritures
            .iter()
            .any(|e| e.journal == journal && e.statut == Statut::Validee && e.numero == numero)
    }

    /// Numéro suivant selon le mode du journal (EBP `VoucherNumberingTypes`).
    /// - Manuelle : reprend la référence de pièce si elle est libre ; sinon repli
    ///   sur l'exercice, pour ne jamais bloquer une saisie sans référence.
    /// - Continue sur l'exercice : `VE2025-0001`, `VE2025-0002`…
    /// - Continue sur la période : `VE202501-0001`, remise à zéro chaque mois.
    pub fn next_numero(&self, journal: &str, exo: &str, date: Date, reference: &str) -> String {
        let mode = self
            .journal(journal)
            .map(|j| j.numerotation)
            .unwrap_or(NumerotationJournal::Exercice);
        let exo_compact = exo.replace('-', "");
        if mode == NumerotationJournal::Manuelle {
            let r = reference.trim();
            if !r.is_empty() {
                return r.to_string();
            }
        }
        let prefix = match mode {
            NumerotationJournal::Periode => {
                format!("{}{}{:02}", journal, exo_compact, date.m)
            }
            _ => format!("{}{}", journal, exo_compact),
        };
        let mut max = 0u32;
        for e in &self.ecritures {
            if e.journal == journal && e.exercice == exo && e.statut == Statut::Validee {
                if let Some(suffix) = e.numero.strip_prefix(&format!("{}-", prefix)) {
                    if let Ok(v) = suffix.parse::<u32>() {
                        max = max.max(v);
                    }
                }
            }
        }
        let mut n = max + 1;
        loop {
            let candidate = format!("{}-{:04}", prefix, n);
            if !self.numero_used(journal, &candidate) {
                return candidate;
            }
            n += 1;
        }
    }

    pub fn audit(&mut self, action: &str, cible: &str, details: &str) {
        let prev = self.audit.last().map(|a| a.hash.clone()).unwrap_or_default();
        let id = format!("A{}", self.audit.len() + 1);
        let date = now_iso();
        let user = self.current_user.clone();
        let role = self.role().code().to_string();
        let payload = format!("{}|{}|{}|{}|{}|{}|{}", prev, date, user, role, action, cible, details);
        let hash = sha256_hex(payload.as_bytes());
        self.audit.push(AuditEvent {
            id,
            date,
            utilisateur: user,
            role,
            action: action.into(),
            cible: cible.into(),
            details: details.into(),
            hash_prev: prev,
            hash,
        });
    }

    pub fn log(&mut self, action: &str, cible: &str, details: &str) {
        self.audit(action, cible, details);
        self.updated_at = now_iso();
    }

    // ------------------------------------------------------------ validation

    pub fn check_ecriture(&self, id: &str) -> Validation {
        let mut v = Validation::default();
        let e = match self.ecriture(id) {
            Some(e) => e,
            None => {
                v.errors.push("Écriture introuvable.".into());
                return v;
            }
        };
        let lines: Vec<&Ligne> = self.lignes.iter().filter(|l| l.ecriture == id).collect();
        if lines.len() < 2 {
            v.errors.push("Une écriture doit comporter au moins deux lignes.".into());
        }
        let mut debit = 0;
        let mut credit = 0;
        for l in &lines {
            if l.debit < 0 || l.credit < 0 {
                v.errors.push(format!("Ligne {} : les montants doivent être positifs.", l.ordre + 1));
            }
            if l.debit > 0 && l.credit > 0 {
                v.errors.push(format!("Ligne {} : débiter ou créditer, pas les deux.", l.ordre + 1));
            }
            if l.debit == 0 && l.credit == 0 {
                v.errors.push(format!("Ligne {} : montant nul.", l.ordre + 1));
            }
            debit += l.debit;
            credit += l.credit;
            match self.compte(&l.compte) {
                // Message exact de EBP (Resources.Errors, DXDataErrorInfo_Account_NotExist).
                None => v.errors.push(format!("Le compte {} n'existe pas", l.compte)),
                Some(c) => {
                    if !c.actif {
                        v.errors.push(format!("Compte {} inactif.", l.compte));
                    }
                    if (c.num.starts_with("401") || c.num.starts_with("411")) && l.tiers.is_empty() {
                        v.errors.push(format!("Compte {} : auxiliaire obligatoire.", c.num));
                    }
                    if c.analytique {
                        for axe in self.axes.iter().filter(|a| a.obligatoire) {
                            let total: Cents = l
                                .analytique
                                .iter()
                                .filter(|a| a.axe == axe.id)
                                .map(|a| a.montant)
                                .sum();
                            if total != l.debit.abs().max(l.credit.abs()) {
                                v.errors.push(format!(
                                    "Ligne {} : ventilation « {} » incomplète ({} / {}).",
                                    l.ordre + 1,
                                    axe.libelle,
                                    fmt_money(total),
                                    fmt_money(l.debit.max(l.credit))
                                ));
                            }
                        }
                    }
                }
            }
        }
        if debit != credit {
            // Message EBP (Resources.Errors, EntryLineContainer_EntryIsNotBalanced),
            // complété par les montants pour rendre l'écart réparable.
            let ident = if e.numero.trim().is_empty() {
                if e.reference.trim().is_empty() {
                    "brouillon".to_string()
                } else {
                    e.reference.clone()
                }
            } else {
                e.numero.clone()
            };
            v.errors.push(format!(
                "L'écriture {} du {} n'est pas équilibrée (débit {}, crédit {}, écart {}).",
                ident,
                e.date_compta.fr(),
                fmt_money(debit),
                fmt_money(credit),
                fmt_money(debit - credit)
            ));
        }
        if debit == 0 && credit == 0 {
            v.errors.push("Écriture sans montant.".into());
        }
        let exo = self.exercice(&e.exercice);
        if let Some(x) = exo {
            if e.date_compta < x.debut || e.date_compta > x.fin {
                v.errors.push(format!(
                    "Date de comptabilisation hors de l'exercice {} ({} au {}).",
                    x.label,
                    x.debut.fr(),
                    x.fin.fr()
                ));
            }
        } else {
            v.errors.push("Exercice inconnu.".into());
        }
        if self.is_closed(&e.exercice) {
            v.errors.push(format!("Exercice {} clôturé : aucune validation possible.", e.exercice));
        }
        if self.period_locked(e.date_compta) {
            v.errors.push(format!(
                "Période verrouillée jusqu'au {} : validation refusée.",
                self.verrou.map(|d| d.fr()).unwrap_or_default()
            ));
        }
        if e.journal.is_empty() || self.journal(&e.journal).is_none() {
            // Resources.Errors, ComExpert_JournalNotExist.
            v.errors.push(format!("Le journal {} n'existe pas", e.journal));
        }
        if e.exoneration.is_empty() {
            let entry_has_tax = lines.iter().any(|l| {
                matches!(
                    l.tva_kind,
                    TvaKind::Collectee | TvaKind::Deductible | TvaKind::Autoliquidee
                )
            });
            for l in &lines {
                if (l.compte.starts_with('6') || l.compte.starts_with('7'))
                    && l.tva_kind == TvaKind::Aucune
                    && !entry_has_tax
                {
                    v.warnings.push(format!(
                        "Ligne {} (compte {}) sans qualification TVA : le brouillon de TVA sera incomplet.",
                        l.ordre + 1, l.compte
                    ));
                }
                if matches!(l.tva_kind, TvaKind::Collectee | TvaKind::Deductible | TvaKind::Autoliquidee) {
                    if l.tva_base <= 0 {
                        v.errors.push(format!("Ligne {} : base de TVA absente.", l.ordre + 1));
                    }
                    if l.tva_rate <= 0 {
                        v.errors.push(format!("Ligne {} : taux de TVA absent.", l.ordre + 1));
                    }
                }
            }
        }
        if statut_duplicate(&self.ecritures, e) {
            v.errors.push("Numéro d'écriture déjà utilisé.".into());
        }
        v
    }

    pub fn validate_ecriture(&mut self, id: &str) -> Result<String, Vec<String>> {
        let role = self.role();
        if !role.can_validate() {
            return Err(vec!["Votre rôle ne permet pas de valider une écriture.".into()]);
        }
        let check = self.check_ecriture(id);
        if !check.errors.is_empty() {
            return Err(check.errors);
        }
        let (journal, exo, date_compta, reference) = match self.ecriture(id) {
            Some(e) => (
                e.journal.clone(),
                e.exercice.clone(),
                e.date_compta,
                e.reference.clone(),
            ),
            None => return Err(vec!["Écriture introuvable.".into()]),
        };
        let numero = self.next_numero(&journal, &exo, date_compta, &reference);
        if self.numero_used(&journal, &numero) {
            return Err(vec![
                "Numéro d'écriture déjà utilisé : choisissez une autre référence ou laissez la numérotation automatique.".into(),
            ]);
        }
        let user = self.current_user.clone();
        let exo_ref = self.exercice(&exo).cloned();
        let today = today_approx();
        let val_date = if let Some(x) = &exo_ref {
            if today < x.debut || today > x.fin {
                self.ecriture(id).map(|e| e.date_compta).unwrap_or(today)
            } else {
                today
            }
        } else {
            today
        };
        {
            let e = self.ecriture_mut(id).unwrap();
            e.statut = Statut::Validee;
            e.numero = numero.clone();
            e.date_validation = Some(val_date);
            e.validated_by = user.clone();
        }
        let hash = self.compute_entry_hash(id);
        if let Some(e) = self.ecriture_mut(id) {
            e.hash = hash;
        }
        let libelle = self.ecriture(id).map(|e| e.libelle.clone()).unwrap_or_default();
        self.audit(
            "validation",
            &format!("{} {}", numero, libelle),
            &format!("Écriture {} validée par {}", id, user),
        );
        self.updated_at = now_iso();
        Ok(numero)
    }

    pub fn compute_entry_hash(&self, id: &str) -> String {
        let mut s = String::new();
        if let Some(e) = self.ecriture(id) {
            s.push_str(&format!(
                "{}|{}|{}|{}|{}|{}|{}",
                e.id, e.numero, e.journal, e.date_op.iso(), e.date_compta.iso(), e.libelle, e.reference
            ));
        }
        for l in self.lignes_of(id) {
            s.push_str(&format!(
                "|{}:{}:{}:{}:{}:{}",
                l.compte, l.tiers, l.debit, l.credit, l.tva_kind.code(), l.tva_rate
            ));
        }
        sha256_hex(s.as_bytes())
    }

    pub fn extourner(&mut self, id: &str, date: Date) -> Result<String, Vec<String>> {
        if !self.role().can_validate() {
            return Err(vec!["Rôle insuffisant pour extourner.".into()]);
        }
        let orig = match self.ecriture(id) {
            Some(e) if e.statut == Statut::Validee => e.clone(),
            _ => return Err(vec!["Seule une écriture validée peut être extournée.".into()]),
        };
        if !orig.extourne_par.is_empty() {
            return Err(vec!["Cette écriture a déjà été extournée.".into()]);
        }
        let new_id = self.next_id("E");
        let mut e = Ecriture {
            id: new_id.clone(),
            numero: String::new(),
            journal: orig.journal.clone(),
            exercice: orig.exercice.clone(),
            date_op: date,
            date_piece: date,
            date_compta: date,
            date_validation: None,
            libelle: format!("Extourne — {}", orig.libelle),
            reference: format!("EXT-{}", orig.numero),
            statut: Statut::Brouillon,
            origine: "extourne".into(),
            doc_type: orig.doc_type,
            doc_id: orig.doc_id.clone(),
            parent: orig.id.clone(),
            source_key: String::new(),
            source_rev: 0,
            extourne_de: orig.id.clone(),
            extourne_par: String::new(),
            exoneration: orig.exoneration.clone(),
            created_at: now_iso(),
            validated_by: String::new(),
            note: format!("Extourne de l'écriture {}", orig.numero),
            hash: String::new(),
        };
        e.numero = String::new();
        self.ecritures.push(e);
        let orig_lines = self.lignes_of(&orig.id).iter().map(|l| (*l).clone()).collect::<Vec<_>>();
        for (i, l) in orig_lines.iter().enumerate() {
            let nl = Ligne {
                id: self.next_id("L"),
                ecriture: new_id.clone(),
                ordre: i as u32,
                compte: l.compte.clone(),
                tiers: l.tiers.clone(),
                libelle: format!("Extourne — {}", l.libelle),
                debit: l.credit,
                credit: l.debit,
                tva_kind: l.tva_kind,
                tva_rate: l.tva_rate,
                tva_base: l.tva_base,
                echeance: l.echeance,
                analytique: l.analytique.clone(),
            };
            self.lignes.push(nl);
        }
        if let Some(o) = self.ecriture_mut(&orig.id) {
            o.extourne_par = new_id.clone();
        }
        self.audit(
            "extourne",
            &format!("{} → {}", orig.numero, new_id),
            "L'écriture d'origine est conservée ; l'extourne est un brouillon à valider.",
        );
        self.updated_at = now_iso();
        Ok(new_id)
    }

    pub fn duplicate_draft(&mut self, id: &str) -> Option<String> {
        let e = self.ecriture(id)?.clone();
        let new_id = self.next_id("E");
        let mut n = e.clone();
        n.id = new_id.clone();
        n.numero.clear();
        n.statut = Statut::Brouillon;
        n.date_validation = None;
        n.validated_by.clear();
        n.origine = "duplication".into();
        n.parent = e.id.clone();
        n.extourne_de.clear();
        n.extourne_par.clear();
        n.created_at = now_iso();
        n.hash.clear();
        self.ecritures.push(n);
        let lines: Vec<Ligne> = self.lignes_of(&e.id).iter().map(|l| (*l).clone()).collect();
        for l in lines {
            let mut nl = l;
            nl.id = self.next_id("L");
            nl.ecriture = new_id.clone();
            self.lignes.push(nl);
        }
        Some(new_id)
    }

    pub fn delete_draft(&mut self, id: &str) -> Result<(), String> {
        let e = self.ecriture(id).ok_or("Écriture introuvable")?.clone();
        if e.statut != Statut::Brouillon {
            return Err("Une écriture validée ne peut pas être supprimée ; utilisez une extourne.".into());
        }
        self.ecritures.retain(|x| x.id != id);
        self.lignes.retain(|l| l.ecriture != id);
        for p in &mut self.pieces {
            p.ecritures.retain(|x| x != id);
        }
        self.audit("suppression_brouillon", &e.numero, &e.libelle);
        Ok(())
    }

    // --------------------------------------------------------------- ledgers

    pub fn account_balance(&self, exo: &str, compte: &str, from: Date, to: Date) -> (Cents, Cents) {
        let mut d = 0;
        let mut c = 0;
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| {
                e.exercice == exo
                    && e.statut == Statut::Validee
                    && e.date_compta >= from
                    && e.date_compta <= to
            })
            .map(|e| e.id.as_str())
            .collect();
        for l in &self.lignes {
            if ids.contains(l.ecriture.as_str()) && (compte.is_empty() || l.compte == compte) {
                d += l.debit;
                c += l.credit;
            }
        }
        (d, c)
    }

    pub fn balances_by_account(&self, exo: &str, to: Date) -> BTreeMap<String, (Cents, Cents)> {
        let mut map: BTreeMap<String, (Cents, Cents)> = BTreeMap::new();
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee && e.date_compta <= to)
            .map(|e| e.id.as_str())
            .collect();
        for l in &self.lignes {
            if ids.contains(l.ecriture.as_str()) {
                let ent = map.entry(l.compte.clone()).or_insert((0, 0));
                ent.0 += l.debit;
                ent.1 += l.credit;
            }
        }
        map
    }

    /// Balance auxiliaire : même périmètre que `balances_by_account`, mais
    /// détaillée par compte **et** par tiers. Les lignes sans auxiliaire sont
    /// exclues : elles restent visibles dans la balance générale.
    pub fn balances_by_tiers(
        &self,
        exo: &str,
        to: Date,
    ) -> BTreeMap<(String, String), (Cents, Cents)> {
        let mut map: BTreeMap<(String, String), (Cents, Cents)> = BTreeMap::new();
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee && e.date_compta <= to)
            .map(|e| e.id.as_str())
            .collect();
        for l in &self.lignes {
            if ids.contains(l.ecriture.as_str()) && !l.tiers.is_empty() {
                let ent = map.entry((l.compte.clone(), l.tiers.clone())).or_insert((0, 0));
                ent.0 += l.debit;
                ent.1 += l.credit;
            }
        }
        map
    }

    pub fn tiers_balance(&self, exo: &str, tiers: &str) -> (Cents, Cents) {
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee)
            .map(|e| e.id.as_str())
            .collect();
        let mut d = 0;
        let mut c = 0;
        for l in &self.lignes {
            if ids.contains(l.ecriture.as_str()) && l.tiers == tiers {
                d += l.debit;
                c += l.credit;
            }
        }
        (d, c)
    }

    pub fn journal_entries(&self, exo: &str, journal: &str) -> Vec<&Ecriture> {
        let mut v: Vec<&Ecriture> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && (journal.is_empty() || e.journal == journal))
            .collect();
        v.sort_by(|a, b| {
            b.date_compta
                .cmp(&a.date_compta)
                .then_with(|| b.numero.cmp(&a.numero))
        });
        v
    }

    // ------------------------------------------------------------- lettrage

    pub fn letter_code(&self, ligne: &str) -> String {
        let mut code = String::new();
        for ev in self.lettrages.iter().filter(|l| l.ligne == ligne) {
            if ev.action == "delettrer" {
                if ev.code == code {
                    code.clear();
                }
            } else {
                code = ev.code.clone();
            }
        }
        code
    }

    pub fn allocated_to_invoice(&self, facture: &str, through: Option<Date>, kind: Option<&str>) -> Cents {
        self.allocations
            .iter()
            .filter(|a| a.facture == facture)
            .filter(|a| through.map(|t| a.date <= t).unwrap_or(true))
            .filter(|a| kind.map(|k| a.kind == k).unwrap_or(true))
            .map(|a| a.montant)
            .sum()
    }

    pub fn collective_amount(&self, entry: &str, prefix: &str) -> Cents {
        self.lignes
            .iter()
            .filter(|l| l.ecriture == entry && l.compte.starts_with(prefix))
            .map(|l| l.debit - l.credit)
            .sum()
    }

    pub fn remaining_due(&self, facture: &str) -> Cents {
        let e = match self.ecriture(facture) {
            Some(e) => e,
            None => return 0,
        };
        if e.doc_type == DocType::Avoir {
            return 0;
        }
        let ttc = if self.collective_amount(facture, "411") != 0 {
            self.collective_amount(facture, "411")
        } else {
            -self.collective_amount(facture, "401")
        };
        let paid = self.allocated_to_invoice(facture, None, Some("paiement"));
        let avoirs = self.allocated_to_invoice(facture, None, Some("avoir"));
        (ttc - paid - avoirs).max(0)
    }

    pub fn open_items(&self, exo: &str, tiers: &str) -> Vec<OpenItem> {
        let mut out = Vec::new();
        for e in &self.ecritures {
            if e.exercice != exo || e.statut != Statut::Validee {
                continue;
            }
            if !matches!(e.doc_type, DocType::Facture | DocType::Achat | DocType::Avoir | DocType::Ouverture | DocType::Reglement) {
                continue;
            }
            let lines = self.lignes_of(&e.id);
            let mut by_key: BTreeMap<(String, String, Date), Cents> = BTreeMap::new();
            for l in &lines {
                let prefix = if l.compte.starts_with("411") {
                    "411"
                } else if l.compte.starts_with("401") {
                    "401"
                } else {
                    continue;
                };
                if l.tiers.is_empty() {
                    continue;
                }
                if !tiers.is_empty() && l.tiers != tiers {
                    continue;
                }
                let amount = if prefix == "411" {
                    l.debit - l.credit
                } else {
                    l.credit - l.debit
                };
                if amount == 0 {
                    continue;
                }
                let ech = l.echeance.unwrap_or_else(|| e.date_op.add_days(30));
                *by_key
                    .entry((l.tiers.clone(), prefix.into(), ech))
                    .or_insert(0) += amount;
            }
            for ((tiers_id, prefix, echeance), amount) in by_key {
                let reste = if amount < 0 {
                    // A payment or a credit note disappears from the open items
                    // as allocations consume it.
                    let used: Cents = self
                        .allocations
                        .iter()
                        .filter(|a| a.reglement == e.id)
                        .map(|a| a.montant)
                        .sum();
                    amount + used
                } else {
                    let used: Cents = self
                        .allocations
                        .iter()
                        .filter(|a| a.facture == e.id)
                        .map(|a| a.montant)
                        .sum();
                    amount - used
                };
                if reste == 0 {
                    continue;
                }
                let debit = if reste > 0 { reste } else { 0 };
                let credit = if reste < 0 { -reste } else { 0 };
                let line_found = lines
                    .iter()
                    .find(|l| l.tiers == tiers_id && l.compte.starts_with(&prefix));
                let code_line = line_found.map(|l| l.id.as_str()).unwrap_or("");
                out.push(OpenItem {
                    ecriture: e.id.clone(),
                    ligne: code_line.to_string(),
                    compte: prefix.clone(),
                    numero: e.numero.clone(),
                    date: e.date_op,
                    echeance,
                    libelle: e.libelle.clone(),
                    doc_type: e.doc_type,
                    tiers: tiers_id,
                    debit,
                    credit,
                    reste,
                    code: self.letter_code(code_line),
                });
            }
        }
        out.sort_by_key(|i| i.date);
        out
    }

    /// EBP's lettering-code increment, copied from
    /// `StringOperations.GetNextTextValue` (RVA 0x310aa4, token 0x0600c406):
    /// fixed length, A→B…Z with carry, digits 0→9 with carry, and a full
    /// Z/9 wrap back to the start (AAA…ZZZ→AAA). `upper` mirrors EBP's
    /// `upperCase` argument (true for lettering, false for partial codes).
    pub fn next_applying_code(&self, compte: &str) -> String {
        let mut best: Option<&str> = None;
        for event in &self.lettrages {
            if event.action != "lettrer" {
                continue;
            }
            let Some(line) = self.lignes.iter().find(|l| l.id == event.ligne) else {
                continue;
            };
            if line.compte != compte {
                continue;
            }
            if best.map(|b| event.code.as_str() > b).unwrap_or(true) {
                best = Some(&event.code);
            }
        }
        match best {
            Some(code) if !code.is_empty() => increment_applying_code(code, true),
            _ => "AAA".into(),
        }
    }

    pub fn letter(&mut self, ligne_ids: &[String], note: &str) -> Result<String, Vec<String>> {
        if !self.role().can_edit() {
            return Err(vec!["Rôle insuffisant.".into()]);
        }
        if ligne_ids.len() < 2 {
            return Err(vec!["Sélectionnez au moins deux lignes.".into()]);
        }
        let lines: Vec<Ligne> = ligne_ids
            .iter()
            .filter_map(|id| self.lignes.iter().find(|l| &l.id == id).cloned())
            .collect();
        if lines.len() != ligne_ids.len() {
            return Err(vec!["Ligne introuvable.".into()]);
        }
        let mut codes = BTreeSet::new();
        let mut tiers = BTreeSet::new();
        for l in &lines {
            codes.insert(l.compte.clone());
            if !l.tiers.is_empty() {
                tiers.insert(l.tiers.clone());
            }
        }
        if codes.len() > 1 {
            return Err(vec!["Toutes les lignes doivent être sur le même compte.".into()]);
        }
        if tiers.len() > 1 {
            return Err(vec![
                "Deux tiers différents ne peuvent pas être lettrés sans justification.".into(),
            ]);
        }
        let mut debit = 0;
        let mut credit = 0;
        for l in &lines {
            debit += l.debit;
            credit += l.credit;
        }
        let code = self.next_applying_code(&lines[0].compte);
        let date = now_iso();
        let user = self.current_user.clone();
        // Create payment/credit allocations against the invoices in the selection.
        let invoices: Vec<(String, Cents)> = lines
            .iter()
            .filter(|l| l.debit > 0)
            .map(|l| (l.ecriture.clone(), l.debit))
            .collect();
        let credits: Vec<(String, Cents)> = lines
            .iter()
            .filter(|l| l.credit > 0)
            .map(|l| (l.ecriture.clone(), l.credit))
            .collect();
        for (credit_entry, credit_amount) in &credits {
            let (doc_type, entry_date) = match self.ecriture(credit_entry) {
                Some(e) => (e.doc_type, e.date_op),
                None => continue,
            };
            if !matches!(doc_type, DocType::Reglement | DocType::Avoir) {
                continue;
            }
            let kind = if doc_type == DocType::Avoir { "avoir" } else { "paiement" };
            let mut remaining = *credit_amount;
            for (invoice, _) in &invoices {
                if remaining <= 0 {
                    break;
                }
                let due = self.remaining_due(invoice);
                if due <= 0 {
                    continue;
                }
                let amount = remaining.min(due);
                let id = self.next_id("AL");
                self.allocations.push(Allocation {
                    id,
                    facture: invoice.clone(),
                    reglement: credit_entry.clone(),
                    montant: amount,
                    date: entry_date,
                    kind: kind.into(),
                    code: code.clone(),
                });
                remaining -= amount;
            }
        }
        for l in &lines {
            let id = self.next_id("LT");
            self.lettrages.push(Lettrage {
                id,
                code: code.clone(),
                tiers: l.tiers.clone(),
                ligne: l.id.clone(),
                ecriture: l.ecriture.clone(),
                date: date.clone(),
                montant: l.debit.max(l.credit),
                action: "lettrer".into(),
                operateur: user.clone(),
                note: note.into(),
            });
        }
        self.audit(
            "lettrage",
            &code,
            &format!(
                "{} lignes lettrées, débit {} / crédit {}",
                lines.len(),
                fmt_money(debit),
                fmt_money(credit)
            ),
        );
        Ok(code)
    }

    pub fn unletter(&mut self, code: &str, motif: &str) -> Result<(), Vec<String>> {
        if !self.role().can_edit() {
            return Err(vec!["Rôle insuffisant.".into()]);
        }
        let evs: Vec<Lettrage> = self
            .lettrages
            .iter()
            .filter(|l| l.code == code && l.action == "lettrer")
            .cloned()
            .collect();
        if evs.is_empty() {
            return Err(vec!["Lettrage introuvable.".into()]);
        }
        let user = self.current_user.clone();
        let date = now_iso();
        for ev in &evs {
            let id = self.next_id("LT");
            self.lettrages.push(Lettrage {
                id,
                code: code.into(),
                tiers: ev.tiers.clone(),
                ligne: ev.ligne.clone(),
                ecriture: ev.ecriture.clone(),
                date: date.clone(),
                montant: ev.montant,
                action: "delettrer".into(),
                operateur: user.clone(),
                note: motif.into(),
            });
        }
        self.allocations.retain(|a| a.code != code);
        self.audit("delettrage", code, motif);
        Ok(())
    }

    // ------------------------------------------------------------------ VAT

    pub fn tva_brouillon(&self, debut: Date, fin: Date, regime: Option<RegimeTva>) -> TvaBrouillon {
        let regime = regime.unwrap_or(self.regime_tva);
        let mut out = TvaBrouillon {
            debut,
            fin,
            regime,
            ..Default::default()
        };
        let exo = self.exercice_courant.clone();
        if !regime.assujetti() {
            out.coverage_ok = true;
            out.note = "Dossier non assujetti : aucun brouillon de TVA à déposer.".into();
            return out;
        }
        let entries: Vec<&Ecriture> = self
            .ecritures
            .iter()
            .filter(|e| {
                e.exercice == exo
                    && e.statut == Statut::Validee
                    && e.date_compta >= debut
                    && e.date_compta <= fin
            })
            .collect();

        // Deductible VAT and autoliquidation, straight from tax lines.
        for e in &entries {
            for l in self.lignes_of(&e.id) {
                match l.tva_kind {
                    TvaKind::Deductible => {
                        let tax = l.debit - l.credit;
                        out.deductible += tax;
                        out.add_detail(
                            "09",
                            "TVA déductible sur achats",
                            l.tva_base,
                            l.tva_rate,
                            tax,
                            &e.numero,
                        );
                    }
                    TvaKind::Autoliquidee => {
                        let tax = l.credit - l.debit;
                        if tax > 0 {
                            out.autoliq_collectee += tax;
                            out.add_detail("01", "Autoliquidation — TVA collectée", l.tva_base, l.tva_rate, tax, &e.numero);
                        } else if tax < 0 {
                            out.autoliq_deductible += -tax;
                            out.add_detail("09", "Autoliquidation — TVA déductible", l.tva_base, l.tva_rate, -tax, &e.numero);
                        }
                    }
                    TvaKind::Collectee => {
                        if regime == RegimeTva::Debits {
                            let tax = l.credit - l.debit;
                            out.collectee += tax;
                            out.add_detail("01", "TVA collectée sur ventes", l.tva_base, l.tva_rate, tax, &e.numero);
                        }
                    }
                    _ => {}
                }
            }
            // Classification coverage: revenue/expense without any VAT tag.
            if e.exoneration.is_empty() {
                let has_tax = self.lignes_of(&e.id).iter().any(|l| {
                    matches!(
                        l.tva_kind,
                        TvaKind::Collectee | TvaKind::Deductible | TvaKind::Autoliquidee
                    )
                }) || self.lignes_of(&e.id).iter().any(|l| {
                    matches!(l.tva_kind, TvaKind::Exoneree | TvaKind::Franchise | TvaKind::HorsChamp)
                });
                if !has_tax {
                    let concerned = self.lignes_of(&e.id).iter().any(|l| {
                        l.compte.starts_with('6') || l.compte.starts_with('7')
                    });
                    if concerned {
                        out.unclassified.push(format!("{} — {}", e.numero, e.libelle));
                    }
                }
            }
        }

        // Collected VAT on sales for cash accounting: recognised as cash is allocated.
        if regime == RegimeTva::Encaissement {
            for e in &self.ecritures {
                if e.exercice != exo || e.statut != Statut::Validee {
                    continue;
                }
                if !matches!(e.doc_type, DocType::Facture | DocType::Avoir) {
                    continue;
                }
                let has_revenue = self
                    .lignes_of(&e.id)
                    .iter()
                    .any(|l| l.compte.starts_with('7'));
                if !has_revenue {
                    continue;
                }
                let ttc = self.entry_ttc(&e.id);
                if ttc <= 0 {
                    continue;
                }
                let tax_lines: Vec<&Ligne> = self
                    .lignes_of(&e.id)
                    .into_iter()
                    .filter(|l| l.tva_kind == TvaKind::Collectee)
                    .collect();
                if e.doc_type == DocType::Avoir {
                    if e.date_compta >= debut && e.date_compta <= fin {
                        for l in tax_lines {
                            let tax = l.credit - l.debit;
                            out.collectee += tax;
                            out.add_detail("01", "Avoir — TVA collectée", -l.tva_base, l.tva_rate, tax, &e.numero);
                        }
                    }
                    continue;
                }
                let paid_start = self.allocated_to_invoice(&e.id, Some(debut.add_days(-1)), Some("paiement"));
                let paid_end = self.allocated_to_invoice(&e.id, Some(fin), Some("paiement"));
                let paid_start = paid_start.min(ttc);
                let paid_end = paid_end.min(ttc);
                if paid_end == paid_start {
                    continue;
                }
                for l in tax_lines {
                    let full_tax = l.credit - l.debit;
                    let base = l.tva_base;
                    let tax_start = if paid_start >= ttc {
                        full_tax
                    } else {
                        (full_tax * paid_start + ttc / 2) / ttc
                    };
                    let tax_end = if paid_end >= ttc {
                        full_tax
                    } else {
                        (full_tax * paid_end + ttc / 2) / ttc
                    };
                    let tax = tax_end - tax_start;
                    if tax != 0 {
                        let base_part = if paid_end >= ttc {
                            base
                        } else {
                            (base * paid_end + ttc / 2) / ttc
                        } - if paid_start >= ttc {
                            base
                        } else {
                            (base * paid_start + ttc / 2) / ttc
                        };
                        out.collectee += tax;
                        out.add_detail(
                            "01",
                            "TVA collectée sur encaissements",
                            base_part,
                            l.tva_rate,
                            tax,
                            &e.numero,
                        );
                    }
                }
            }
        }
        // Credit carried from the previous closed snapshot.
        let mut prev: Option<&TvaSnapshot> = None;
        for s in &self.snapshots {
            if s.fin < debut && (prev.is_none() || s.fin > prev.unwrap().fin) {
                prev = Some(s);
            }
        }
        if let Some(p) = prev {
            if p.credit > 0 {
                out.credit_anterieur = p.credit;
            }
        }
        out.compute();
        out.coverage_ok = out.unclassified.is_empty();
        out.hash = out.fingerprint();
        out
    }

    pub fn save_tva_snapshot(&mut self, mut b: TvaBrouillon) -> String {
        let id = self.next_id("T");
        b.id = id.clone();
        let snap = TvaSnapshot {
            id: id.clone(),
            debut: b.debut,
            fin: b.fin,
            regime: b.regime,
            date: now_iso(),
            statut: if b.coverage_ok { "brouillon".into() } else { "incomplet".into() },
            collectee: b.collectee,
            deductible: b.deductible,
            autoliq_collectee: b.autoliq_collectee,
            autoliq_deductible: b.autoliq_deductible,
            credit_anterieur: b.credit_anterieur,
            due: b.due,
            credit: b.credit,
            coverage_ok: b.coverage_ok,
            hash: b.hash.clone(),
            operateur: self.current_user.clone(),
            depot_date: String::new(),
            depot_reference: String::new(),
        };
        self.snapshots.push(snap);
        for d in &b.details {
            self.tva_details.push(TvaDetail {
                snapshot: id.clone(),
                case: d.case.clone(),
                libelle: d.libelle.clone(),
                base: d.base,
                taux: d.taux,
                taxe: d.taxe,
                sources: d.sources.clone(),
            });
        }
        self.audit(
            "snapshot_tva",
            &id,
            &format!("Brouillon TVA {} au {} — {}{}", b.debut.fr(), b.fin.fr(), fmt_money(b.due), if b.coverage_ok { "" } else { " (couverture incomplète)" }),
        );
        id
    }

    // ----------------------------------------------------- bank reconciliation

    /// Rapprochement automatique « un pour un » reproduisant
    /// `AutoReconciliationOneOne.ReconcilyByAmount` (token `0x0600ecfe`,
    /// RVA `0x40fb64`) et `AutoReconciliationItem.FillMatchCountValue`
    /// (token `0x0600ed5c`, RVA `0x411194`) :
    /// - seules les paires non pointées dont les montants satisfont
    ///   `IsAmountReconciliable` sont candidates ;
    /// - chaque paire reçoit une note de document (+2 numéro de pièce,
    ///   +1 numéro de document) ; l'option « uniquement si pièce ou document
    ///   correspond » ne garde que les notes ≥ 1 ;
    /// - les candidates sont triées par note décroissante, puis date
    ///   d'écriture, puis date d'opération ;
    /// - une opération et une ligne ne servent qu'une fois (glouton).
    /// Le dossier est modifié (pointage + historique) et le nombre de
    /// pointages créés est renvoyé.
    pub fn suggest_rapprochements(
        &mut self,
        releve_id: &str,
        mode: ModeRapprochement,
        only_if_document_matches: bool,
    ) -> usize {
        let Some(releve) = self.releves.iter().find(|r| r.id == releve_id).cloned() else {
            return 0;
        };
        let exo = self.exercice_courant.clone();

        // Lignes d'écriture disponibles : compte du relevé, exercice courant,
        // validées, dans la période, non déjà pointées sur ce relevé.
        let mut lines: Vec<(String, Cents, Date, String, String)> = Vec::new();
        for l in &self.lignes {
            if l.compte != releve.compte {
                continue;
            }
            let Some(e) = self.ecritures.iter().find(|e| e.id == l.ecriture) else {
                continue;
            };
            if e.exercice != exo || e.statut != Statut::Validee {
                continue;
            }
            if e.date_compta < releve.debut || e.date_compta > releve.fin {
                continue;
            }
            if self
                .operations
                .iter()
                .any(|o| o.releve == releve.id && o.pointage_ligne == l.id)
            {
                continue;
            }
            lines.push((
                l.id.clone(),
                l.debit - l.credit,
                e.date_compta,
                e.numero.clone(),
                e.reference.clone(),
            ));
        }

        // Toutes les paires possibles, avec la note de document d'EBP.
        let mut candidates: Vec<(i32, Date, Date, usize, String)> = Vec::new();
        for (op_index, o) in self.operations.iter().enumerate() {
            if o.releve != releve.id || !o.pointage_ligne.is_empty() {
                continue;
            }
            for (line_id, line_amount, entry_date, voucher, document) in &lines {
                if !ebp_is_amount_reconciliable(mode, o.montant, *line_amount) {
                    continue;
                }
                let note = ebp_document_note(&o.reference, voucher, document);
                if only_if_document_matches && note < 1 {
                    continue;
                }
                candidates.push((
                    note,
                    *entry_date,
                    o.date_op,
                    op_index,
                    line_id.clone(),
                ));
            }
        }
        // OrderByDescending(DocumentNote).ThenBy(entry date).ThenBy(operation date)
        candidates.sort_by(|a, b| {
            b.0.cmp(&a.0)
                .then(a.1.cmp(&b.1))
                .then(a.2.cmp(&b.2))
        });

        // Un seul pointage par opération et par ligne.
        let mut used_ops: BTreeSet<String> = BTreeSet::new();
        let mut used_lines: BTreeSet<String> = BTreeSet::new();
        let mut picks: Vec<(String, String)> = Vec::new();
        for (_, _, _, op_index, line_id) in candidates {
            let op_id = self.operations[op_index].id.clone();
            if used_ops.contains(&op_id) || used_lines.contains(&line_id) {
                continue;
            }
            used_ops.insert(op_id.clone());
            used_lines.insert(line_id.clone());
            picks.push((op_id, line_id));
        }

        let count = picks.len();
        for (op_id, line_id) in picks {
            if let Some(o) = self.operations.iter_mut().find(|o| o.id == op_id) {
                o.pointage_ligne = line_id.clone();
                o.rapproche = releve.id.clone();
            }
            let pointage_id = self.next_id("PT");
            self.pointages.push(Pointage {
                id: pointage_id,
                releve: releve.id.clone(),
                operation: op_id,
                ligne: line_id,
                date: now_iso(),
                operateur: self.current_user.clone(),
                action: "pointer".into(),
            });
        }
        self.audit(
            "suggestion_rapprochement",
            &releve.id,
            &format!(
                "{count} opération(s) pointée(s) selon la règle EBP « {} »{}.",
                mode.label(),
                if only_if_document_matches {
                    ", référence ou pièce correspondante exigée"
                } else {
                    ""
                }
            ),
        );
        count
    }

    // --------------------------------------------------------------- closing

    pub fn closing_checks(&self) -> Vec<ClosingCheck> {
        let exo = &self.exercice_courant;
        let x = match self.exercice(exo) {
            Some(x) => x.clone(),
            None => return Vec::new(),
        };
        let mut checks = Vec::new();
        let drafts = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == *exo && e.statut == Statut::Brouillon)
            .count();
        checks.push(ClosingCheck {
            label: "Toutes les écritures sont validées".into(),
            ok: drafts == 0,
            detail: if drafts == 0 {
                "Aucun brouillon en attente.".into()
            } else {
                format!("{} brouillon(s) à traiter.", drafts)
            },
            action: "saisie".into(),
        });
        let balance = self.account_balance(exo, "", x.debut, x.fin);
        checks.push(ClosingCheck {
            label: "Balance équilibrée".into(),
            ok: balance.0 == balance.1,
            detail: format!("Débit {} / Crédit {}", fmt_money(balance.0), fmt_money(balance.1)),
            action: "etats".into(),
        });
        let unreconciled = self
            .releves
            .iter()
            .filter(|r| r.fin >= x.debut && r.debut <= x.fin)
            .filter(|r| {
                !self.rapprochements.iter().any(|p| {
                    p.releve == r.id
                        && p.statut == "cloture"
                        && p.ecart == 0
                })
            })
            .count();
        checks.push(ClosingCheck {
            label: "Rapprochements bancaires clôturés".into(),
            ok: unreconciled == 0,
            detail: format!("{} relevé(s) non clôturé(s).", unreconciled),
            action: "banque".into(),
        });
        let pieces_a_classer = self.pieces.iter().filter(|p| p.statut == "a_classer").count();
        checks.push(ClosingCheck {
            label: "Justificatifs classés".into(),
            ok: pieces_a_classer == 0,
            detail: format!("{} pièce(s) à classer.", pieces_a_classer),
            action: "pieces".into(),
        });
        let tva_snap = self
            .snapshots
            .iter()
            .any(|s| s.fin >= x.debut && s.fin <= x.fin);
        checks.push(ClosingCheck {
            label: "Contrôle TVA enregistré".into(),
            ok: tva_snap || !self.regime_tva.assujetti(),
            detail: if tva_snap {
                "Un instantané de TVA existe sur l'exercice.".into()
            } else {
                "Aucun instantané de TVA daté.".into()
            },
            action: "tva".into(),
        });
        let immo_dot = self
            .immos
            .iter()
            .filter(|i| i.actif)
            .map(|i| self.dotation_annuelle(i, x.fin))
            .sum::<Cents>();
        checks.push(ClosingCheck {
            label: "Registre des immobilisations".into(),
            ok: self.immos.iter().all(|i| i.base > 0 && i.duree > 0),
            detail: format!(
                "{} immobilisation(s), dotation linéaire de l'exercice {}.",
                self.immos.len(),
                fmt_money(immo_dot)
            ),
            action: "cloture".into(),
        });
        checks
    }

    pub fn amortissement_cumule(&self, immo: &Immo, fin: Date) -> Cents {
        if immo.duree == 0 || immo.base <= 0 {
            return 0;
        }
        let base_jours = if immo.base_jours == 360 { 360i64 } else { 365i64 };
        let total_days = (immo.duree as i64) * base_jours;
        let elapsed = ebp_prorata_days(immo.date_service, fin, base_jours as u16).clamp(0, total_days);
        div_round_away(immo.base as i128 * elapsed as i128, total_days as i128).clamp(0, immo.base)
    }

    pub fn dotation_annuelle(&self, immo: &Immo, fin: Date) -> Cents {
        if immo.duree == 0 || !immo.actif {
            return 0;
        }
        let start = immo.date_service.max(
            self.exercice_courant_ref()
                .map(|e| e.debut)
                .unwrap_or(immo.date_service),
        );
        if start > fin {
            return 0;
        }
        let base_jours = if immo.base_jours == 360 { 360i64 } else { 365i64 };
        let total_days = (immo.duree as i64) * base_jours;
        let days = ebp_prorata_days(start, fin, base_jours as u16).clamp(0, total_days);
        div_round_away(immo.base as i128 * days as i128, total_days as i128)
    }

    pub fn generer_a_nouveaux(&mut self) -> Result<String, Vec<String>> {
        let x = self.current_exercice();
        if self.is_closed(&x.label) {
            return Err(vec!["Exercice déjà clôturé.".into()]);
        }
        let drafts = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == x.label && e.statut == Statut::Brouillon)
            .count();
        if drafts > 0 {
            return Err(vec![format!("{} brouillon(s) restent à traiter.", drafts)]);
        }
        let next_exo = (x.label.parse::<i32>().unwrap_or(2025) + 1).to_string();
        if self.exercices.iter().any(|e| e.label == next_exo)
            && self.ecritures.iter().any(|e| e.exercice == next_exo && e.doc_type == DocType::Ouverture)
        {
            return Err(vec!["Les à-nouveaux existent déjà : aucune duplication.".into()]);
        }
        let balances = self.balances_by_account(&x.label, x.fin);
        let next_start = Date::new(
            next_exo.parse().unwrap_or(2026),
            1,
            1,
        );
        let mut lines: Vec<Ligne> = Vec::new();
        // Carry balance-sheet accounts only, detailed by auxiliaire for 401/411.
        for (compte, (d, c)) in &balances {
            let cls = compte.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0) as u8;
            if cls == 0 || cls >= 6 {
                continue;
            }
            let solde = d - c;
            if solde == 0 {
                continue;
            }
            if compte.starts_with("401") || compte.starts_with("411") {
                let mut by_tiers: BTreeMap<String, Cents> = BTreeMap::new();
                for l in &self.lignes {
                    if l.compte == *compte {
                        if let Some(e) = self.ecriture(&l.ecriture) {
                            if e.exercice == x.label && e.statut == Statut::Validee {
                                *by_tiers.entry(l.tiers.clone()).or_insert(0) += l.debit - l.credit;
                            }
                        }
                    }
                }
                for (t, amount) in by_tiers {
                    if amount == 0 {
                        continue;
                    }
                    lines.push(Ligne {
                        id: format!("L{}", self.next_id + lines.len() as u32 + 1),
                        ecriture: String::new(),
                        ordre: 0,
                        compte: compte.clone(),
                        tiers: t,
                        libelle: format!("À-nouveaux {}", compte),
                        debit: amount.max(0),
                        credit: (-amount).max(0),
                        tva_kind: TvaKind::Aucune,
                        tva_rate: 0,
                        tva_base: 0,
                        echeance: Some(next_start.add_days(30)),
                        analytique: Vec::new(),
                    });
                }
            } else {
                lines.push(Ligne {
                    id: String::new(),
                    ecriture: String::new(),
                    ordre: 0,
                    compte: compte.clone(),
                    tiers: String::new(),
                    libelle: format!("À-nouveaux {}", compte),
                    debit: solde.max(0),
                    credit: (-solde).max(0),
                    tva_kind: TvaKind::Aucune,
                    tva_rate: 0,
                    tva_base: 0,
                    echeance: None,
                    analytique: Vec::new(),
                });
            }
        }
        if lines.is_empty() {
            return Err(vec!["Aucun solde de bilan à reporter.".into()]);
        }
        // The profit or loss of the closed year is carried to retained earnings
        // so the new opening balance sheet balances without carrying class 6/7.
        let produits: Cents = balances
            .iter()
            .filter(|(c, _)| c.starts_with('7'))
            .map(|(_, (d, cr))| cr - d)
            .sum();
        let charges: Cents = balances
            .iter()
            .filter(|(c, _)| c.starts_with('6'))
            .map(|(_, (d, cr))| d - cr)
            .sum();
        let resultat = produits - charges;
        if resultat != 0 {
            lines.push(Ligne {
                id: String::new(),
                ecriture: String::new(),
                ordre: 0,
                compte: "120".into(),
                tiers: String::new(),
                libelle: "Résultat de l'exercice clôturé".into(),
                debit: if resultat < 0 { -resultat } else { 0 },
                credit: if resultat > 0 { resultat } else { 0 },
                tva_kind: TvaKind::Aucune,
                tva_rate: 0,
                tva_base: 0,
                echeance: None,
                analytique: Vec::new(),
            });
        }
        let total_d: Cents = lines.iter().map(|l| l.debit).sum();
        let total_c: Cents = lines.iter().map(|l| l.credit).sum();
        if total_d != total_c {
            return Err(vec![format!(
                "À-nouveaux déséquilibrés : {} / {}",
                fmt_money(total_d),
                fmt_money(total_c)
            )]);
        }
        let id = self.next_id("E");
        let journal = self
            .journaux
            .iter()
            .find(|j| j.type_journal == TypeJournal::ANotaux)
            .map(|j| j.code.clone())
            .unwrap_or_else(|| "AN".into());
        let numero = format!("{}{}-0001", journal, next_exo);
        let mut e = Ecriture {
            id: id.clone(),
            numero,
            journal,
            exercice: next_exo.clone(),
            date_op: next_start,
            date_piece: next_start,
            date_compta: next_start,
            date_validation: Some(today_approx()),
            libelle: format!("À-nouveaux {next_exo}"),
            reference: "AN".into(),
            statut: Statut::Validee,
            origine: "cloture".into(),
            doc_type: DocType::Ouverture,
            doc_id: String::new(),
            parent: String::new(),
            source_key: String::new(),
            source_rev: 0,
            extourne_de: String::new(),
            extourne_par: String::new(),
            exoneration: String::new(),
            created_at: now_iso(),
            validated_by: self.current_user.clone(),
            note: "Généré une seule fois par la clôture.".into(),
            hash: String::new(),
        };
        e.hash = sha256_hex(format!("{}|{}|{}", id, next_exo, total_d).as_bytes());
        self.ecritures.push(e);
        for (i, l) in lines.iter_mut().enumerate() {
            l.id = self.next_id("L");
            l.ecriture = id.clone();
            l.ordre = i as u32;
            self.lignes.push(l.clone());
        }
        if !self.exercices.iter().any(|e| e.label == next_exo) {
            self.exercices.push(Exercice {
                label: next_exo.clone(),
                debut: next_start,
                fin: Date::new(next_exo.parse().unwrap_or(2026), 12, 31),
                statut: "ouvert".into(),
            });
        }
        self.an_generes = true;
        self.audit("a_nouveaux", &next_exo, &format!("{} lignes, {} au débit", lines.len(), fmt_money(total_d)));
        Ok(id)
    }

    pub fn close_exercice(&mut self, closing_date: Date, backup: &str) -> Result<Cloture, Vec<String>> {
        if !self.role().can_validate() {
            return Err(vec!["Rôle habilité requis pour clôturer.".into()]);
        }
        let x = self.current_exercice();
        let checks = self.closing_checks();
        let failed: Vec<String> = checks
            .iter()
            .filter(|c| !c.ok)
            .map(|c| c.detail.clone())
            .collect();
        if !failed.is_empty() {
            return Err(failed);
        }
        if self.is_closed(&x.label) {
            return Err(vec!["Exercice déjà clôturé.".into()]);
        }
        let bal = self.account_balance(&x.label, "", x.debut, x.fin);
        if bal.0 != bal.1 {
            return Err(vec!["Balance déséquilibrée : clôture refusée.".into()]);
        }
        // Generate the opening while the year is still open, then lock and close it.
        self.generer_a_nouveaux()?;
        for ex in &mut self.exercices {
            if ex.label == x.label {
                ex.statut = "clos".into();
            }
        }
        self.verrou = Some(x.fin);
        let next = (x.label.parse::<i32>().unwrap_or(2025) + 1).to_string();
        self.exercice_courant = next.clone();
        self.an_generes = true;
        let c = Cloture {
            id: self.next_id("C"),
            date: closing_date.iso(),
            exercice: x.label.clone(),
            statut: "cloture".into(),
            total_debit: bal.0,
            total_credit: bal.1,
            backup: backup.into(),
            operateur: self.current_user.clone(),
            note: format!("Clôture définitive de l'exercice {} ; à-nouveaux {} générés.", x.label, next),
        };
        self.clotures.push(c.clone());
        self.audit(
            "cloture",
            &x.label,
            &format!("Clôture {}, sauvegarde {} ; à-nouveaux {}", x.label, backup, next),
        );
        Ok(c)
    }

    // ------------------------------------------------------------------- FEC

    pub fn build_fec(&self, exo: &str) -> Result<FecResult, String> {
        let x = self.exercice(exo).ok_or("Exercice inconnu")?;
        let mut rows: Vec<String> = Vec::new();
        let header = [
            "JournalCode",
            "JournalLib",
            "EcritureNum",
            "EcritureDate",
            "CompteNum",
            "CompteLib",
            "CompAuxNum",
            "CompAuxLib",
            "PieceRef",
            "PieceDate",
            "EcritureLib",
            "Debit",
            "Credit",
            "EcritureLet",
            "DateLet",
            "ValidDate",
            "Montantdevise",
            "Idevise",
        ]
        .join("\t");
        rows.push(header);
        let mut entries: Vec<&Ecriture> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee)
            .collect();
        entries.sort_by(|a, b| {
            a.journal
                .cmp(&b.journal)
                .then_with(|| a.date_validation.cmp(&b.date_validation))
                .then_with(|| a.numero.cmp(&b.numero))
        });
        let mut debit = 0;
        let mut credit = 0;
        let mut seen_num: BTreeSet<String> = BTreeSet::new();
        let mut errors: Vec<String> = Vec::new();
        // L. 47 A : les comptes dont le 3e caractère n'est pas un chiffre sont
        // réécrits dans le FEC, et une table de correspondance est produite
        // (AccountHelper.GetAccountNumberL47AFormat, token 0x0600d21c).
        let mut used_accounts: BTreeSet<String> = BTreeSet::new();
        for e in &entries {
            for l in self.lignes_of(&e.id) {
                used_accounts.insert(l.compte.clone());
            }
        }
        let mut l47a_rows: Vec<(String, String)> = Vec::new();
        let mut l47a_map: BTreeMap<String, String> = BTreeMap::new();
        let mut assigned: BTreeSet<String> = BTreeSet::new();
        for num in &used_accounts {
            let converted = ebp_l47a_account_number(num, |candidate| {
                self.compte(candidate).is_some() || assigned.contains(candidate)
            });
            if &converted != num {
                assigned.insert(converted.clone());
                l47a_map.insert(num.clone(), converted.clone());
                l47a_rows.push((num.clone(), converted));
            }
        }
        for e in entries {
            if !seen_num.insert(format!("{}-{}", e.journal, e.numero)) {
                errors.push(format!("Numéro en doublon : {}", e.numero));
            }
            let jlib = self
                .journal(&e.journal)
                .map(|j| j.libelle.clone())
                .unwrap_or_default();
            let lines = self.lignes_of(&e.id);
            if lines.is_empty() {
                errors.push(format!("Écriture sans ligne : {}", e.numero));
            }
            let mut ld = 0;
            let mut lc = 0;
            for l in &lines {
                ld += l.debit;
                lc += l.credit;
                let c = self.compte(&l.compte);
                let clib = c.map(|c| c.libelle.clone()).unwrap_or_default();
                if c.is_none() {
                    errors.push(format!("Compte inconnu {} (écriture {})", l.compte, e.numero));
                }
                let t = self.tiers_by_id(&l.tiers);
                let aux_num = t.map(|t| t.code.clone()).unwrap_or_default();
                let aux_lib = t.map(|t| t.nom.clone()).unwrap_or_default();
                let lettre = self.letter_code(&l.id);
                let date_let = if lettre.is_empty() {
                    String::new()
                } else {
                    self.lettrages
                        .iter()
                        .find(|x| x.code == lettre && x.action == "lettrer")
                        .map(|x| x.date[..10].replace('-', ""))
                        .unwrap_or_default()
                };
                let valid = e
                    .date_validation
                    .map(|d| d.compact())
                    .unwrap_or_else(|| e.date_compta.compact());
                let fields = vec![
                    e.journal.clone(),
                    jlib.clone(),
                    e.numero.clone(),
                    e.date_compta.compact(),
                    l47a_map.get(&l.compte).cloned().unwrap_or_else(|| l.compte.clone()),
                    clib,
                    aux_num,
                    aux_lib,
                    e.reference.clone(),
                    e.date_piece.compact(),
                    if l.libelle.is_empty() { e.libelle.clone() } else { l.libelle.clone() },
                    if l.debit == 0 { "0,00".into() } else { fmt_money_plain(l.debit).replace([' ', '\u{202f}', '\u{00a0}'], "") },
                    if l.credit == 0 { "0,00".into() } else { fmt_money_plain(l.credit).replace([' ', '\u{202f}', '\u{00a0}'], "") },
                    lettre,
                    date_let,
                    valid,
                    String::new(),
                    self.devise.clone(),
                ];
                rows.push(fields.join("\t"));
            }
            if ld != lc {
                errors.push(format!("Écriture déséquilibrée : {}", e.numero));
            }
            debit += ld;
            credit += lc;
        }
        if debit != credit {
            errors.push("Total débit ≠ total crédit.".into());
        }
        let filename = format!("{}FEC{}.txt", self.siren, x.fin.compact());
        let mut warnings = Vec::new();
        let mut l47a_filename = String::new();
        let mut l47a_content = String::new();
        if !l47a_rows.is_empty() {
            // Message exact de Resources.Errors.ExportL47ExistNotL47AAccountNumber.
            warnings.push("Il existe dans cet exercice des comptes avec une lettre en 3ème position. L'article L. 47 A du livre des procédures fiscales n’autorise pas ce type de compte. Les comptes concernés ont été modifiés dans le fichier des écritures, en ajoutant un caractère numérique en 3ème position ; la table de correspondance est générée séparément.".into());
            l47a_filename = format!(
                "ExportL47A_table_de_correspondance{}FEC{}.txt",
                self.siren,
                x.fin.compact()
            );
            l47a_content.push_str("N° de compte dans le dossier de Comptabilité\tN° de compte dans le fichier d’écritures\r\n");
            for (original, converted) in &l47a_rows {
                l47a_content.push_str(&format!("{original}\t{converted}\r\n"));
            }
        }
        if self.siren.len() != 9 {
            warnings.push("Le SIREN ne comporte pas 9 chiffres : le nom du fichier est à contrôler.".into());
        }
        if self.type_dossier == TypeDossier::Education {
            warnings.push("Dossier Éducation : simulation, ne pas déposer.".into());
        }
        Ok(FecResult {
            filename,
            content: rows.join("\r\n") + "\r\n",
            debit,
            credit,
            lines: rows.len() - 1,
            entries: seen_num.len(),
            errors,
            warnings,
            l47a_filename,
            l47a_content,
            l47a_rows,
        })
    }
}

fn statut_duplicate(entries: &[Ecriture], e: &Ecriture) -> bool {
    !e.numero.is_empty()
        && entries
            .iter()
            .filter(|x| x.id != e.id && x.statut == Statut::Validee)
            .any(|x| x.numero == e.numero && x.journal == e.journal)
}

fn today_approx() -> Date {
    let s = now_secs();
    Date::from_days((s / 86_400) as i64)
}

#[derive(Clone, Debug, Default)]
pub struct Validation {
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
}

#[derive(Clone, Debug, Default)]
pub struct OpenItem {
    pub ecriture: String,
    pub ligne: String,
    pub compte: String,
    pub numero: String,
    pub date: Date,
    pub echeance: Date,
    pub libelle: String,
    pub doc_type: DocType,
    pub tiers: String,
    pub debit: Cents,
    pub credit: Cents,
    pub reste: Cents,
    pub code: String,
}

#[derive(Clone, Debug, Default)]
pub struct ClosingCheck {
    pub label: String,
    pub ok: bool,
    pub detail: String,
    pub action: String,
}

#[derive(Clone, Debug, Default)]
pub struct FecResult {
    pub filename: String,
    pub content: String,
    pub debit: Cents,
    pub credit: Cents,
    pub lines: usize,
    pub entries: usize,
    pub errors: Vec<String>,
    pub warnings: Vec<String>,
    /// Table L. 47 A : `(numéro du dossier, numéro écrit dans le FEC)`.
    pub l47a_rows: Vec<(String, String)>,
    pub l47a_filename: String,
    pub l47a_content: String,
}

#[derive(Clone, Debug, Default)]
pub struct TvaLine {
    pub case: String,
    pub libelle: String,
    pub base: Cents,
    pub taux: i64,
    pub taxe: Cents,
    pub sources: String,
}

/// Bas de formulaire CA3 (formulaire `13310CA3`) tel que le calcule
/// `VATDeclarationEntity` dans EBP.Accounting.Module 24.5.12212.0.
///
/// * `KE` = « TVA à payer » : `KB + NC + ND` pour les millésimes 2024+
///   (`ComputeSpecificTotalsCA32024`, token `0x060077cb`, RVA `0x1a94d8`),
///   `KB + KA` avant (`ComputeSpecificTotalsCA3`, token `0x060077c9`,
///   RVA `0x1a9044`). Si le total est ≤ 0, la cellule est vidée : un crédit
///   ne s'écrit jamais en négatif dans `KE`.
/// * `HD` = crédit antérieur reporté (`GetReportedCredit`, token
///   `0x0600785e`, RVA `0x1b7e14`) et `JC` = crédit de TVA à reporter
///   (`GetCreditToReport`, token `0x06007861`, RVA `0x1b82c4`).
/// * Depuis le 01/01/2014, `ApplyCA3Changes` (token `0x060077e9`,
///   RVA `0x1ad5f4`) force `KE = « 0 »` quand le solde à payer est nul :
///   le bas de CA3 n'est jamais laissé vide.
#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Ca3BasDePage {
    /// `KB` : total de TVA collectée (y compris autoliquidation collectée).
    pub kb: Cents,
    /// `NC` : TVA déductible, portée en négatif dans la somme EBP.
    pub nc: Cents,
    /// `ND` : crédit antérieur, porté en négatif dans la somme EBP.
    pub nd: Cents,
    /// `KE` : TVA à payer, nulle si le total est négatif ou nul.
    pub ke: Cents,
    /// `HD` : crédit antérieur reporté.
    pub hd: Cents,
    /// `JC` : crédit de TVA à reporter sur la période suivante.
    pub jc: Cents,
    /// Vrai quand `ApplyCA3Changes` impose un « 0 » explicite dans `KE`.
    pub zero_explicite: bool,
}

#[derive(Clone, Debug, Default)]
pub struct TvaBrouillon {
    pub id: String,
    pub debut: Date,
    pub fin: Date,
    pub regime: RegimeTva,
    pub collectee: Cents,
    pub deductible: Cents,
    pub autoliq_collectee: Cents,
    pub autoliq_deductible: Cents,
    pub credit_anterieur: Cents,
    pub due: Cents,
    pub credit: Cents,
    pub details: Vec<TvaLine>,
    pub unclassified: Vec<String>,
    pub coverage_ok: bool,
    pub hash: String,
    pub note: String,
}

impl TvaBrouillon {
    pub fn add_detail(&mut self, case: &str, libelle: &str, base: Cents, taux: i64, taxe: Cents, source: &str) {
        if let Some(d) = self.details.iter_mut().find(|d| d.case == case && d.taux == taux) {
            d.base += base;
            d.taxe += taxe;
            if !d.sources.contains(source) {
                d.sources.push_str(if d.sources.is_empty() { "" } else { ", " });
                d.sources.push_str(source);
            }
        } else {
            self.details.push(TvaLine {
                case: case.into(),
                libelle: libelle.into(),
                base,
                taux,
                taxe,
                sources: source.into(),
            });
        }
    }

    pub fn compute(&mut self) {
        let collectee = self.collectee + self.autoliq_collectee;
        let deductible = self.deductible + self.autoliq_deductible;
        let solde = collectee - deductible - self.credit_anterieur;
        if solde >= 0 {
            self.due = solde;
            self.credit = 0;
        } else {
            self.due = 0;
            self.credit = -solde;
        }
    }

    /// Reproduit le bas de CA3 d'EBP à partir des composantes du brouillon.
    /// `KB` est la TVA collectée (y compris autoliquidation), `NC` la TVA
    /// déductible en négatif et `ND` le crédit antérieur en négatif, de sorte
    /// que `KB + NC + ND` égale le solde calculé par [`Self::compute`].
    pub fn ca3_bas_de_page(&self) -> Ca3BasDePage {
        let kb = self.collectee + self.autoliq_collectee;
        let nc = -(self.deductible + self.autoliq_deductible);
        let nd = -self.credit_anterieur;
        let total = kb + nc + nd;
        let ke = if total > 0 { total } else { 0 };
        Ca3BasDePage {
            kb,
            nc,
            nd,
            ke,
            hd: self.credit_anterieur,
            jc: self.credit,
            // ApplyCA3Changes : date de fin >= 2014-01-01 et solde nul.
            zero_explicite: self.fin >= Date::new(2014, 1, 1) && ke == 0,
        }
    }

    pub fn fingerprint(&self) -> String {
        let mut s = format!(
            "{}|{}|{}|{}|{}|{}|{}",
            self.debut.iso(),
            self.fin.iso(),
            self.regime.code(),
            self.collectee,
            self.deductible,
            self.due,
            self.credit
        );
        for d in &self.details {
            s.push_str(&format!("|{}:{}:{}", d.case, d.base, d.taxe));
        }
        sha256_hex(s.as_bytes())
    }
}

// ----------------------------------------------------------- analytic reports

#[derive(Clone, Debug, Default)]
pub struct AxeReport {
    pub axe: String,
    pub libelle: String,
    pub sections: Vec<(String, Cents, Cents)>, // section, charges, produits
    pub total_charges: Cents,
    pub total_produits: Cents,
}

impl Dossier {
    pub fn analyse_par_axe(&self, exo: &str) -> Vec<AxeReport> {
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee)
            .map(|e| e.id.as_str())
            .collect();
        let mut reports: Vec<AxeReport> = self
            .axes
            .iter()
            .map(|a| AxeReport {
                axe: a.id.clone(),
                libelle: a.libelle.clone(),
                sections: self
                    .sections
                    .iter()
                    .filter(|s| s.axe == a.id)
                    .map(|s| (s.id.clone(), 0, 0))
                    .collect(),
                total_charges: 0,
                total_produits: 0,
            })
            .collect();
        for l in &self.lignes {
            if !ids.contains(l.ecriture.as_str()) {
                continue;
            }
            let is_charge = l.compte.starts_with('6');
            let is_produit = l.compte.starts_with('7');
            if !is_charge && !is_produit {
                continue;
            }
            for v in &l.analytique {
                let montant = v.montant;
                if let Some(r) = reports.iter_mut().find(|r| r.axe == v.axe) {
                    if let Some(sec) = r.sections.iter_mut().find(|(name, _, _)| *name == v.section) {
                        if is_charge {
                            sec.1 += montant;
                            r.total_charges += montant;
                        } else {
                            sec.2 += montant;
                            r.total_produits += montant;
                        }
                    }
                }
            }
        }
        reports
    }

    pub fn unallocated_lines(&self, exo: &str) -> Vec<(String, String, Cents)> {
        let ids: BTreeSet<&str> = self
            .ecritures
            .iter()
            .filter(|e| e.exercice == exo && e.statut == Statut::Validee)
            .map(|e| e.id.as_str())
            .collect();
        self.lignes
            .iter()
            .filter(|l| ids.contains(l.ecriture.as_str()))
            .filter(|l| (l.compte.starts_with('6') || l.compte.starts_with('7')))
            .filter(|l| l.analytique.is_empty())
            .map(|l| (l.id.clone(), l.compte.clone(), l.debit.max(l.credit)))
            .collect()
    }

    pub fn balance_agee(&self, exo: &str, tiers: &str) -> BTreeMap<String, Vec<OpenItem>> {
        let today = self.current_exercice().fin;
        let mut map: BTreeMap<String, Vec<OpenItem>> = BTreeMap::new();
        for item in self.open_items(exo, tiers) {
            let days = (today.days() - item.echeance.days()).max(0);
            let bucket = if item.reste <= 0 {
                "Avoir"
            } else if days == 0 {
                "Non échu"
            } else if days <= 30 {
                "0 à 30 jours"
            } else if days <= 60 {
                "31 à 60 jours"
            } else if days <= 90 {
                "61 à 90 jours"
            } else {
                "Plus de 90 jours"
            };
            map.entry(bucket.to_string()).or_default().push(item);
        }
        map
    }
}
