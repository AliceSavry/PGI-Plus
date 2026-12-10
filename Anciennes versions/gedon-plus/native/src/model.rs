use chrono::{DateTime, Local, NaiveDate, TimeZone, Utc};
use eframe::egui;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap, HashMap, HashSet};

// ---------------------------------------------------------------------------
// Core vocabulary
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum TenantKind {
    Entreprise,
    Independant,
    Association,
    Education,
}

impl TenantKind {
    pub fn label(self) -> &'static str {
        match self {
            Self::Entreprise => "Entreprise",
            Self::Independant => "Indépendant",
            Self::Association => "Association",
            Self::Education => "Éducation",
        }
    }
    pub fn glyph(self) -> &'static str {
        match self {
            Self::Entreprise => "◆",
            Self::Independant => "◇",
            Self::Association => "◉",
            Self::Education => "▤",
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum InstallMode {
    Monoposte,
    ClientSeul,
    ServeurSeul,
}

impl InstallMode {
    pub fn label(self) -> &'static str {
        match self {
            Self::Monoposte => "Monoposte",
            Self::ClientSeul => "Client seul",
            Self::ServeurSeul => "Serveur seul",
        }
    }
    pub fn detail(self) -> &'static str {
        match self {
            Self::Monoposte => "Interface et service local sur ce poste",
            Self::ClientSeul => "Interface connectée à un serveur GED&ON",
            Self::ServeurSeul => "Service partagé sur le réseau privé",
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum DocStatus {
    AClasser,
    AValider,
    Valide,
    Remplace,
    Archive,
}

impl DocStatus {
    pub fn label(self) -> &'static str {
        match self {
            Self::AClasser => "À classer",
            Self::AValider => "À valider",
            Self::Valide => "Validé",
            Self::Remplace => "Remplacé",
            Self::Archive => "Archivé",
        }
    }
    pub fn color(self) -> egui::Color32 {
        match self {
            Self::AClasser => egui::Color32::from_rgb(151, 94, 12),
            Self::AValider => egui::Color32::from_rgb(47, 86, 174),
            Self::Valide => egui::Color32::from_rgb(23, 112, 82),
            Self::Remplace => egui::Color32::from_rgb(103, 111, 128),
            Self::Archive => egui::Color32::from_rgb(103, 111, 128),
        }
    }
    pub fn tint(self) -> egui::Color32 {
        match self {
            Self::AClasser => egui::Color32::from_rgb(255, 244, 219),
            Self::AValider => egui::Color32::from_rgb(230, 239, 255),
            Self::Valide => egui::Color32::from_rgb(224, 246, 236),
            Self::Remplace => egui::Color32::from_rgb(238, 241, 246),
            Self::Archive => egui::Color32::from_rgb(238, 241, 246),
        }
    }
    pub fn glyph(self) -> &'static str {
        match self {
            Self::AClasser => "◇",
            Self::AValider => "◷",
            Self::Valide => "✓",
            Self::Remplace => "↻",
            Self::Archive => "▣",
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum Confidentiality {
    Standard,
    Confidentiel,
    Restreint,
    RH,
}

impl Confidentiality {
    pub fn label(self) -> &'static str {
        match self {
            Self::Standard => "Standard",
            Self::Confidentiel => "Confidentiel",
            Self::Restreint => "Restreint",
            Self::RH => "RH — cloisonné",
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum ShareMode {
    Local,
    CopieTemporaire,
}

impl ShareMode {
    pub fn label(self) -> &'static str {
        match self {
            Self::Local => "Lien local",
            Self::CopieTemporaire => "Copie temporaire",
        }
    }
}

#[derive(Clone, Copy, Debug, Serialize, Deserialize, PartialEq, Eq)]
pub enum OcrState {
    NonApplicable,
    EnAttente,
    EnCours,
    Termine,
    Echec,
    Illisible,
}

impl OcrState {
    pub fn label(self) -> &'static str {
        match self {
            Self::NonApplicable => "Sans lecture OCR",
            Self::EnAttente => "Lecture en attente",
            Self::EnCours => "Lecture locale en cours",
            Self::Termine => "Texte extrait localement",
            Self::Echec => "Lecture interrompue",
            Self::Illisible => "Scan illisible — métadonnées seules",
        }
    }
}

// ---------------------------------------------------------------------------
// Entities
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Tenant {
    pub id: String,
    pub name: String,
    pub kind: TenantKind,
    pub code: String,
    pub city: String,
    pub accent: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct User {
    pub id: String,
    pub tenant_id: String,
    pub name: String,
    pub role: String,
    pub initials: String,
    pub color: String,
}

impl User {
    pub fn can_validate(&self) -> bool {
        matches!(
            self.role.as_str(),
            "Responsable GED" | "Valideur" | "Administrateur d'espace" | "RH" | "Administratrice"
        )
    }
    pub fn can_share(&self) -> bool {
        !matches!(self.role.as_str(), "Lecteur")
    }
    pub fn can_manage_storage(&self) -> bool {
        matches!(
            self.role.as_str(),
            "Responsable GED" | "Administrateur d'espace" | "Administratrice"
        )
    }
    pub fn is_rh(&self) -> bool {
        self.role == "RH"
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Version {
    pub id: String,
    pub number: u32,
    pub original_name: String,
    pub stored_name: String,
    pub mime: String,
    pub size: u64,
    pub sha256: String,
    pub author: String,
    pub created_at: String,
    pub is_validated: bool,
    pub pages: u32,
    pub relative_path: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct BusinessLink {
    pub id: String,
    pub module: String,
    pub entity_type: String,
    pub entity_id: String,
    pub label: String,
    pub role: String,
    pub version_id: Option<String>,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Share {
    pub id: String,
    pub token: String,
    pub version_id: String,
    pub email: String,
    pub created_at: String,
    pub expires_at: String,
    pub download_allowed: bool,
    pub mode: ShareMode,
    pub revoked: bool,
    pub verification_code: String,
    pub opened_count: u32,
    pub downloaded_count: u32,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Document {
    pub id: String,
    pub tenant_id: String,
    pub title: String,
    pub doc_type: String,
    pub status: DocStatus,
    pub confidentiality: Confidentiality,
    pub space: String,
    pub client_code: String,
    pub client_name: String,
    pub folder_id: String,
    pub contract_ref: String,
    pub product_ref: String,
    pub invoice_ref: String,
    pub activity: String,
    pub exercise: i32,
    pub year: i32,
    pub month: u32,
    pub doc_date: String,
    pub received_at: String,
    pub deadline: Option<String>,
    pub owner: String,
    pub keywords: Vec<String>,
    pub summary: String,
    #[serde(default)]
    pub extracted_text: String,
    pub versions: Vec<Version>,
    pub links: Vec<BusinessLink>,
    pub shares: Vec<Share>,
    pub replaced_by: Option<String>,
    pub validated_version: Option<String>,
    pub ocr_state: OcrState,
    pub provenance: String,
    pub source_path: String,
    pub allowed_user_ids: Vec<String>,
    pub pages: u32,
    pub created_at: String,
    pub updated_at: String,
}

impl Document {
    pub fn latest_version(&self) -> Option<&Version> {
        self.versions.iter().max_by_key(|v| v.number)
    }
    pub fn validated_version(&self) -> Option<&Version> {
        let id = self.validated_version.as_ref()?;
        self.versions.iter().find(|v| &v.id == id)
    }
    pub fn version_by_id(&self, id: &str) -> Option<&Version> {
        self.versions.iter().find(|v| v.id == id)
    }
    pub fn ref_code(&self) -> String {
        if !self.contract_ref.is_empty() {
            self.contract_ref.clone()
        } else if !self.invoice_ref.is_empty() {
            self.invoice_ref.clone()
        } else if !self.folder_id.is_empty() && self.folder_id != "À classer" {
            self.folder_id.clone()
        } else {
            self.id.clone()
        }
    }
    pub fn is_open_for_results(&self) -> bool {
        !matches!(self.status, DocStatus::Remplace | DocStatus::Archive)
    }
    pub fn primary_link_label(&self) -> String {
        let mut parts = Vec::new();
        if !self.client_name.is_empty() && self.client_name != "Interne" {
            parts.push(self.client_name.clone());
        }
        if !self.folder_id.is_empty() && self.folder_id != "À classer" {
            parts.push(self.folder_id.clone());
        }
        if !self.product_ref.is_empty() {
            parts.push(self.product_ref.clone());
        }
        if parts.is_empty() {
            "Sans rattachement".to_string()
        } else {
            parts.join(" · ")
        }
    }
    pub fn type_glyph(&self) -> &'static str {
        match self.doc_type.as_str() {
            "Facture" => "▤",
            "Contrat" | "Convention" | "Avenant" => "▧",
            "Devis" => "◫",
            "Procédure" | "Formulaire" => "☰",
            "Note de frais" | "Budget" => "◈",
            "Réunion" => "◉",
            "RH" => "◍",
            "Correspondance" => "✉",
            "Attestation" => "◈",
            "Opérationnel" => "⬡",
            _ => "▤",
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct SavedView {
    pub id: String,
    pub user_id: String,
    pub tenant_id: String,
    pub name: String,
    pub levels: Vec<String>,
    pub is_default: bool,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AuditEvent {
    pub id: String,
    pub at: String,
    pub tenant_id: String,
    pub actor: String,
    pub action: String,
    pub detail: String,
    pub sensitivity: String,
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Preferences {
    pub launch_screen: String,
    pub dark_mode: bool,
    pub high_contrast: bool,
    pub reduce_transparency: bool,
    pub reduce_motion: bool,
    pub density: String,
    pub include_replaced: bool,
    pub last_search_scope: String,
}

impl Default for Preferences {
    fn default() -> Self {
        Self {
            launch_screen: "Tableau de bord".to_string(),
            dark_mode: false,
            high_contrast: false,
            reduce_transparency: false,
            reduce_motion: false,
            density: "Confortable".to_string(),
            include_replaced: false,
            last_search_scope: "Tous mes espaces".to_string(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Settings {
    pub install_mode: InstallMode,
    pub server_url: String,
    pub storage_root: String,
    pub tree_levels: Vec<String>,
    pub backup_dir: String,
    pub backup_frequency: String,
    pub backup_hour: String,
    pub last_backup: Option<String>,
    pub next_backup: Option<String>,
    pub onboarding_done: bool,
    pub temp_share_configured: bool,
    pub external_https_configured: bool,
    pub default_share_hours: u32,
    pub retention_years: u32,
    pub auto_purge: bool,
    pub service_loopback_only: bool,
    pub seed_version: u32,
    pub preferences: Preferences,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            install_mode: InstallMode::Monoposte,
            server_url: "http://127.0.0.1:8787".to_string(),
            storage_root: String::new(),
            tree_levels: vec![
                "Nom du client".to_string(),
                "Numéro de dossier".to_string(),
                "Année".to_string(),
                "Mois".to_string(),
            ],
            backup_dir: String::new(),
            backup_frequency: "Chaque jour".to_string(),
            backup_hour: "19:00".to_string(),
            last_backup: None,
            next_backup: None,
            onboarding_done: false,
            temp_share_configured: false,
            external_https_configured: false,
            default_share_hours: 24,
            retention_years: 10,
            auto_purge: false,
            service_loopback_only: true,
            seed_version: 1,
            preferences: Preferences::default(),
        }
    }
}

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct AppData {
    pub schema_version: u32,
    pub tenants: Vec<Tenant>,
    pub users: Vec<User>,
    pub documents: Vec<Document>,
    pub views: Vec<SavedView>,
    pub audit: Vec<AuditEvent>,
    pub settings: Settings,
    pub sequences: u64,
}

// ---------------------------------------------------------------------------
// Permissions
// ---------------------------------------------------------------------------

pub fn can_view(doc: &Document, user: &User) -> bool {
    if doc.tenant_id != user.tenant_id {
        return false;
    }
    if doc.confidentiality == Confidentiality::RH && !user.is_rh() {
        return false;
    }
    if doc.confidentiality == Confidentiality::Restreint
        && !doc.allowed_user_ids.is_empty()
        && !doc.allowed_user_ids.iter().any(|id| id == &user.id)
    {
        return false;
    }
    if doc.status == DocStatus::Archive && !user.can_validate() {
        return false;
    }
    true
}

pub fn visible_documents<'a>(data: &'a AppData, user: &User) -> Vec<&'a Document> {
    let mut docs: Vec<&Document> = data
        .documents
        .iter()
        .filter(|d| can_view(d, user))
        .collect();
    docs.sort_by(|a, b| b.updated_at.cmp(&a.updated_at));
    docs
}

pub fn counters(data: &AppData, user: &User) -> Counters {
    let docs = visible_documents(data, user);
    let today = Local::now().date_naive();
    let mut c = Counters::default();
    for d in docs {
        match d.status {
            DocStatus::AClasser => c.to_classify += 1,
            DocStatus::AValider => c.to_validate += 1,
            _ => {}
        }
        if let Some(deadline) = &d.deadline {
            if let Ok(date) = NaiveDate::parse_from_str(deadline, "%Y-%m-%d") {
                let days = (date - today).num_days();
                if days < 0 {
                    c.overdue += 1;
                } else if days <= 7 {
                    c.due_soon += 1;
                }
            }
        }
        if matches!(d.ocr_state, OcrState::Echec) {
            c.failures += 1;
        }
    }
    c
}

#[derive(Default, Clone, Debug)]
pub struct Counters {
    pub to_classify: usize,
    pub to_validate: usize,
    pub due_soon: usize,
    pub overdue: usize,
    pub failures: usize,
}

// ---------------------------------------------------------------------------
// Search
// ---------------------------------------------------------------------------

pub fn fold(input: &str) -> String {
    let mut out = String::with_capacity(input.len());
    for ch in input.chars() {
        let mapped = match ch {
            'à' | 'á' | 'â' | 'ä' | 'ã' | 'å' => 'a',
            'ç' => 'c',
            'è' | 'é' | 'ê' | 'ë' => 'e',
            'ì' | 'í' | 'î' | 'ï' => 'i',
            'ñ' => 'n',
            'ò' | 'ó' | 'ô' | 'ö' | 'õ' => 'o',
            'ù' | 'ú' | 'û' | 'ü' => 'u',
            'ý' | 'ÿ' => 'y',
            'œ' => 'o',
            'æ' => 'a',
            'À' | 'Á' | 'Â' | 'Ä' | 'Ã' | 'Å' => 'A',
            'Ç' => 'C',
            'È' | 'É' | 'Ê' | 'Ë' => 'E',
            'Ì' | 'Í' | 'Î' | 'Ï' => 'I',
            'Ñ' => 'N',
            'Ò' | 'Ó' | 'Ô' | 'Ö' | 'Õ' => 'O',
            'Ù' | 'Ú' | 'Û' | 'Ü' => 'U',
            'Œ' => 'O',
            other => other,
        };
        for lower in mapped.to_lowercase() {
            out.push(lower);
        }
    }
    out.split_whitespace().collect::<Vec<_>>().join(" ")
}

pub fn normalize_ref(input: &str) -> String {
    fold(input)
        .chars()
        .filter(|c| c.is_ascii_alphanumeric())
        .collect()
}

#[derive(Clone, Debug)]
pub struct SearchHit {
    pub doc_id: String,
    pub score: i32,
    pub reason: String,
}

pub fn search_documents(
    data: &AppData,
    user: &User,
    query: &str,
    include_replaced: bool,
) -> Vec<SearchHit> {
    let q = fold(query.trim());
    if q.is_empty() {
        return Vec::new();
    }
    let q_norm = normalize_ref(query);
    let tokens: Vec<&str> = q.split_whitespace().filter(|t| t.len() > 1).collect();
    let mut hits = Vec::new();
    for doc in data.documents.iter().filter(|d| can_view(d, user)) {
        if !include_replaced && !doc.is_open_for_results() {
            continue;
        }
        let title = fold(&doc.title);
        let client = fold(&doc.client_name);
        let code = fold(&doc.client_code);
        let folder = fold(&doc.folder_id);
        let contract = fold(&doc.contract_ref);
        let product = fold(&doc.product_ref);
        let invoice = fold(&doc.invoice_ref);
        let dtype = fold(&doc.doc_type);
        let keywords = fold(&doc.keywords.join(" "));
        let summary = fold(&format!("{} {}", doc.summary, doc.extracted_text));
        let activity = fold(&doc.activity);
        let mut score = 0;
        let mut reasons: Vec<String> = Vec::new();
        let mut exact_reference = false;

        if !q_norm.is_empty() {
            let refs = [
                ("référence contrat", &doc.contract_ref),
                ("code client", &doc.client_code),
                ("n° de dossier", &doc.folder_id),
                ("référence produit", &doc.product_ref),
                ("référence facture", &doc.invoice_ref),
            ];
            for (label, value) in refs {
                if value.is_empty() || value == "À classer" {
                    continue;
                }
                let value_norm = normalize_ref(value);
                if value_norm == q_norm {
                    score += 420;
                    exact_reference = true;
                    reasons.push(format!("{label} exacte"));
                } else if value_norm.starts_with(&q_norm) && q_norm.len() >= 3 {
                    score += 105;
                    reasons.push(format!("{label} commençant par la saisie"));
                } else if value_norm.contains(&q_norm) && q_norm.len() >= 3 {
                    score += 60;
                    reasons.push(format!("{label} correspondant"));
                }
            }
        }
        if exact_reference {
            // A precise reference must outrank a longer reference that only
            // happens to contain the same prefix, plus matching title text.
            score += 220;
        }

        if title == q {
            score += 175;
            reasons.push("titre exact".to_string());
        } else if title.contains(&q) {
            score += 70;
            reasons.push("titre".to_string());
        }
        if keywords.contains(&q) {
            score += 65;
            reasons.push("mot-clé".to_string());
        }
        if client.contains(&q) {
            score += 60;
            reasons.push("client / adhérent".to_string());
        }
        if dtype.contains(&q) {
            score += 28;
            reasons.push("type de document".to_string());
        }
        if summary.contains(&q) {
            score += 22;
            reasons.push("texte de la pièce".to_string());
        }
        if activity.contains(&q) {
            score += 18;
            reasons.push("activité".to_string());
        }

        if !tokens.is_empty() {
            let all_text = format!(
                "{} {} {} {} {} {} {} {} {} {} {} {}",
                title,
                client,
                code,
                folder,
                contract,
                product,
                invoice,
                dtype,
                keywords,
                summary,
                activity,
                doc.year
            );
            let mut missing = false;
            for token in &tokens {
                let token_norm = normalize_ref(token);
                let found = all_text.contains(token)
                    || (!token_norm.is_empty() && normalize_ref(&all_text).contains(&token_norm));
                if found {
                    score += 9;
                } else {
                    missing = true;
                }
            }
            if missing {
                score = 0;
            }
        }

        if score > 0 {
            reasons.dedup();
            let reason = if reasons.is_empty() {
                "correspondance métadonnées".to_string()
            } else {
                reasons.join(" · ")
            };
            hits.push(SearchHit {
                doc_id: doc.id.clone(),
                score,
                reason,
            });
        }
    }
    hits.sort_by(|a, b| b.score.cmp(&a.score).then_with(|| a.doc_id.cmp(&b.doc_id)));
    hits
}

pub fn keyword_counts(data: &AppData, user: &User) -> Vec<(String, usize)> {
    let mut map: HashMap<String, usize> = HashMap::new();
    for doc in data.documents.iter().filter(|d| can_view(d, user)) {
        if !doc.is_open_for_results() {
            continue;
        }
        for k in &doc.keywords {
            *map.entry(k.clone()).or_insert(0) += 1;
        }
    }
    let mut v: Vec<_> = map.into_iter().collect();
    v.sort_by(|a, b| b.1.cmp(&a.1).then_with(|| a.0.cmp(&b.0)));
    v
}

pub fn build_tree(docs: &[&Document], levels: &[String]) -> BTreeMap<String, Vec<String>> {
    let mut tree: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for doc in docs {
        let mut parts = Vec::new();
        for level in levels {
            parts.push(level_value(doc, level));
        }
        let key = if parts.is_empty() {
            "Tous les documents".to_string()
        } else {
            parts.join(" / ")
        };
        tree.entry(key).or_default().push(doc.title.clone());
    }
    tree
}

pub fn level_value(doc: &Document, level: &str) -> String {
    let v = match level {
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
    if v.trim().is_empty() || v == "À classer" {
        "À préciser".to_string()
    } else {
        v
    }
}

// ---------------------------------------------------------------------------
// Formatting helpers
// ---------------------------------------------------------------------------

pub fn now_iso() -> String {
    Utc::now().to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
}

pub fn local_date(iso: &str) -> String {
    if let Ok(dt) = DateTime::parse_from_rfc3339(iso) {
        return dt
            .with_timezone(&Local)
            .format("%d/%m/%Y · %H:%M")
            .to_string();
    }
    if let Ok(d) = NaiveDate::parse_from_str(iso, "%Y-%m-%d") {
        return d.format("%d/%m/%Y").to_string();
    }
    iso.to_string()
}

pub fn short_date(iso: &str) -> String {
    if let Ok(dt) = DateTime::parse_from_rfc3339(iso) {
        return dt.with_timezone(&Local).format("%d/%m/%Y").to_string();
    }
    if let Ok(d) = NaiveDate::parse_from_str(iso, "%Y-%m-%d") {
        return d.format("%d/%m/%Y").to_string();
    }
    iso.to_string()
}

pub fn fr_datetime_local(iso: &str) -> String {
    if let Ok(dt) = DateTime::parse_from_rfc3339(iso) {
        let local = dt.with_timezone(&Local);
        return format!(
            "{} ({})",
            local.format("%d/%m/%Y à %H:%M"),
            local.format("%:z")
        );
    }
    iso.to_string()
}

pub fn deadline_state(deadline: &Option<String>) -> (String, egui::Color32, egui::Color32) {
    let Some(raw) = deadline else {
        return (
            "Sans échéance".into(),
            egui::Color32::GRAY,
            egui::Color32::TRANSPARENT,
        );
    };
    let Ok(date) = NaiveDate::parse_from_str(raw, "%Y-%m-%d") else {
        return (raw.clone(), egui::Color32::GRAY, egui::Color32::TRANSPARENT);
    };
    let today = Local::now().date_naive();
    let days = (date - today).num_days();
    if days < 0 {
        (
            format!("Dépassée · {}", date.format("%d/%m/%Y")),
            egui::Color32::from_rgb(171, 45, 45),
            egui::Color32::from_rgb(255, 231, 231),
        )
    } else if days <= 7 {
        (
            format!("Dans {} j · {}", days, date.format("%d/%m/%Y")),
            egui::Color32::from_rgb(151, 94, 12),
            egui::Color32::from_rgb(255, 244, 219),
        )
    } else {
        (
            date.format("%d/%m/%Y").to_string(),
            egui::Color32::from_rgb(61, 76, 101),
            egui::Color32::from_rgb(241, 244, 249),
        )
    }
}

pub fn human_size(bytes: u64) -> String {
    if bytes >= 1_048_576 {
        format!("{:.1} Mo", bytes as f64 / 1_048_576.0)
    } else if bytes >= 1024 {
        format!("{:.0} Ko", bytes as f64 / 1024.0)
    } else {
        format!("{} o", bytes)
    }
}

pub fn parse_deadline(s: &str) -> Option<String> {
    NaiveDate::parse_from_str(s, "%Y-%m-%d")
        .ok()
        .map(|d| d.format("%Y-%m-%d").to_string())
}

pub fn add_hours_iso(hours: i64) -> String {
    (Utc::now() + chrono::Duration::hours(hours)).to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
}

pub fn is_expired(iso: &str) -> bool {
    DateTime::parse_from_rfc3339(iso)
        .map(|d| d.with_timezone(&Utc) < Utc::now())
        .unwrap_or(false)
}

pub fn local_iso_from_parts(date: &str, time: &str) -> Option<String> {
    let date = NaiveDate::parse_from_str(date, "%Y-%m-%d")
        .or_else(|_| NaiveDate::parse_from_str(date, "%d/%m/%Y"))
        .ok()?;
    let time = chrono::NaiveTime::parse_from_str(time, "%H:%M").ok()?;
    let naive = date.and_time(time);
    let local = Local.from_local_datetime(&naive).single()?;
    Some(
        local
            .with_timezone(&Utc)
            .to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
    )
}

pub fn timezone_label() -> String {
    Local::now().format("%Z").to_string()
}

pub fn status_rank(status: DocStatus) -> u8 {
    match status {
        DocStatus::AClasser => 0,
        DocStatus::AValider => 1,
        DocStatus::Valide => 2,
        DocStatus::Remplace => 3,
        DocStatus::Archive => 4,
    }
}

// ---------------------------------------------------------------------------
// Demo data
// ---------------------------------------------------------------------------

fn v(
    id: &str,
    number: u32,
    name: &str,
    stored: &str,
    size: u64,
    hash: &str,
    author: &str,
    at: &str,
    validated: bool,
    pages: u32,
) -> Version {
    Version {
        id: id.to_string(),
        number,
        original_name: name.to_string(),
        stored_name: stored.to_string(),
        mime: if name.ends_with(".csv") {
            "text/csv"
        } else if name.ends_with(".png") {
            "image/png"
        } else {
            "application/pdf"
        }
        .to_string(),
        size,
        sha256: hash.to_string(),
        author: author.to_string(),
        created_at: at.to_string(),
        is_validated: validated,
        pages,
        relative_path: format!("Documentation/{}", stored),
    }
}

fn link(
    id: &str,
    module: &str,
    entity_type: &str,
    entity_id: &str,
    label: &str,
    role: &str,
    version_id: Option<&str>,
) -> BusinessLink {
    BusinessLink {
        id: id.to_string(),
        module: module.to_string(),
        entity_type: entity_type.to_string(),
        entity_id: entity_id.to_string(),
        label: label.to_string(),
        role: role.to_string(),
        version_id: version_id.map(str::to_string),
    }
}

fn demo_doc(
    id: &str,
    tenant_id: &str,
    title: &str,
    doc_type: &str,
    status: DocStatus,
    confidentiality: Confidentiality,
    space: &str,
    client_code: &str,
    client_name: &str,
    folder: &str,
    contract: &str,
    product: &str,
    invoice: &str,
    activity: &str,
    year: i32,
    month: u32,
    doc_date: &str,
    received_at: &str,
    deadline: Option<&str>,
    owner: &str,
    keywords: &[&str],
    summary: &str,
    pages: u32,
    versions: Vec<Version>,
    links: Vec<BusinessLink>,
    ocr_state: OcrState,
) -> Document {
    let validated_version = versions
        .iter()
        .find(|v| v.is_validated)
        .map(|v| v.id.clone());
    Document {
        id: id.to_string(),
        tenant_id: tenant_id.to_string(),
        title: title.to_string(),
        doc_type: doc_type.to_string(),
        status,
        confidentiality,
        space: space.to_string(),
        client_code: client_code.to_string(),
        client_name: client_name.to_string(),
        folder_id: folder.to_string(),
        contract_ref: contract.to_string(),
        product_ref: product.to_string(),
        invoice_ref: invoice.to_string(),
        activity: activity.to_string(),
        exercise: year,
        year,
        month,
        doc_date: doc_date.to_string(),
        received_at: received_at.to_string(),
        deadline: deadline.map(str::to_string),
        owner: owner.to_string(),
        keywords: keywords.iter().map(|s| s.to_string()).collect(),
        summary: summary.to_string(),
        extracted_text: summary.to_string(),
        versions,
        links,
        shares: Vec::new(),
        replaced_by: None,
        validated_version,
        ocr_state,
        provenance: "Dépôt GED&ON".to_string(),
        source_path: String::new(),
        allowed_user_ids: Vec::new(),
        pages,
        created_at: received_at.to_string(),
        updated_at: received_at.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn demo() -> AppData {
        seed_data("/tmp/gedon-test".into(), "/tmp/gedon-backups".into())
    }

    #[test]
    fn rh_space_is_closed_to_non_rh_profiles() {
        let data = demo();
        let camille = data.users.iter().find(|u| u.id == "u-camille").unwrap();
        let sofia = data.users.iter().find(|u| u.id == "u-sofia").unwrap();
        let rh = data
            .documents
            .iter()
            .find(|d| d.id == "doc-rh-avenant")
            .unwrap();
        assert!(!can_view(rh, camille));
        assert!(can_view(rh, sofia));
        assert!(search_documents(&data, camille, "avenant RH", false).is_empty());
        assert!(!search_documents(&data, sofia, "avenant RH", false).is_empty());
    }

    #[test]
    fn exact_reference_ranks_before_prefix_variant() {
        let data = demo();
        let camille = data.users.iter().find(|u| u.id == "u-camille").unwrap();
        let hits = search_documents(&data, camille, "AX-104", false);
        assert!(!hits.is_empty());
        assert_eq!(hits[0].doc_id, "doc-ctr-2027-014");
    }

    #[test]
    fn business_filters_combine() {
        let data = demo();
        let camille = data.users.iter().find(|u| u.id == "u-camille").unwrap();
        let hits = search_documents(&data, camille, "CL-042 Contrat", false);
        assert_eq!(
            hits.first().map(|h| h.doc_id.as_str()),
            Some("doc-ctr-2027-014")
        );
        let hits = search_documents(&data, camille, "AX-1040", false);
        assert!(hits.iter().any(|h| h.doc_id == "doc-bl-ax1040"));
    }

    #[test]
    fn replaced_documents_are_hidden_without_the_explicit_filter() {
        let data = demo();
        let camille = data.users.iter().find(|u| u.id == "u-camille").unwrap();
        assert!(data
            .documents
            .iter()
            .any(|d| d.id == "doc-avenant-tarifaire" && d.status == DocStatus::Remplace));
        let ordinary = search_documents(&data, camille, "avenant tarifaire", false);
        assert!(!ordinary.iter().any(|h| h.doc_id == "doc-avenant-tarifaire"));
        let widened = search_documents(&data, camille, "avenant tarifaire", true);
        assert!(widened.iter().any(|h| h.doc_id == "doc-avenant-tarifaire"));
    }

    #[test]
    fn keyword_counters_only_use_visible_documents() {
        let data = demo();
        let camille = data.users.iter().find(|u| u.id == "u-camille").unwrap();
        let words = keyword_counts(&data, camille);
        assert!(!words.iter().any(|(w, _)| fold(w) == "teletravail"));
    }

    #[test]
    fn money_and_dates_keep_explicit_formats() {
        assert_eq!(short_date("2026-12-09"), "09/12/2026");
        assert!(parse_deadline("2026-12-09").is_some());
        assert!(parse_deadline("09/12/2026").is_none());
    }
}

pub fn seed_data(storage_root: String, backup_dir: String) -> AppData {
    let tenants = vec![
        Tenant {
            id: "tenant-nova".into(),
            name: "Atelier Nova".into(),
            kind: TenantKind::Entreprise,
            code: "NOVA".into(),
            city: "Lyon".into(),
            accent: "#E5DAFF".into(),
        },
        Tenant {
            id: "tenant-lumen".into(),
            name: "Maison Lumen".into(),
            kind: TenantKind::Association,
            code: "LUMEN".into(),
            city: "Nantes".into(),
            accent: "#D5F2E6".into(),
        },
        Tenant {
            id: "tenant-orme".into(),
            name: "Studio Orme".into(),
            kind: TenantKind::Independant,
            code: "ORME".into(),
            city: "Bordeaux".into(),
            accent: "#FFD9D2".into(),
        },
        Tenant {
            id: "tenant-tilleuls".into(),
            name: "Lycée des Tilleuls".into(),
            kind: TenantKind::Education,
            code: "TILLEULS".into(),
            city: "Lille".into(),
            accent: "#D8E9FF".into(),
        },
    ];
    let users = vec![
        User {
            id: "u-camille".into(),
            tenant_id: "tenant-nova".into(),
            name: "Camille Martin".into(),
            role: "Responsable GED".into(),
            initials: "CM".into(),
            color: "#6C5CE7".into(),
        },
        User {
            id: "u-sofia".into(),
            tenant_id: "tenant-nova".into(),
            name: "Sofia Benali".into(),
            role: "RH".into(),
            initials: "SB".into(),
            color: "#D97757".into(),
        },
        User {
            id: "u-yanis".into(),
            tenant_id: "tenant-nova".into(),
            name: "Yanis Léger".into(),
            role: "Administrateur d'espace".into(),
            initials: "YL".into(),
            color: "#2F7C6C".into(),
        },
        User {
            id: "u-claire".into(),
            tenant_id: "tenant-lumen".into(),
            name: "Claire Vidal".into(),
            role: "Responsable GED".into(),
            initials: "CV".into(),
            color: "#2F6B9A".into(),
        },
        User {
            id: "u-nadia".into(),
            tenant_id: "tenant-lumen".into(),
            name: "Nadia Roux".into(),
            role: "Administratrice".into(),
            initials: "NR".into(),
            color: "#8C5C9C".into(),
        },
        User {
            id: "u-leo".into(),
            tenant_id: "tenant-orme".into(),
            name: "Léo Marchand".into(),
            role: "Responsable GED".into(),
            initials: "LM".into(),
            color: "#A65D44".into(),
        },
        User {
            id: "u-nadiaf".into(),
            tenant_id: "tenant-tilleuls".into(),
            name: "Nadia Fournier".into(),
            role: "Administratrice".into(),
            initials: "NF".into(),
            color: "#4169A8".into(),
        },
    ];

    let mut docs = Vec::new();

    let contract_versions = vec![
        v(
            "ver-ctr-1",
            1,
            "Contrat_Horizon_Medical_v1.pdf",
            "CTR-2027-014_v1.pdf",
            824_113,
            "a3f41c0e8d27b9157a6b5c2d9270e9f8bce4f9a8d8a3e8b8a7c1d3e5f7a9b2c4",
            "Camille Martin",
            "2026-11-12T09:14:00+00:00",
            false,
            12,
        ),
        v(
            "ver-ctr-2",
            2,
            "Contrat_Horizon_Medical_signe.pdf",
            "CTR-2027-014_v2.pdf",
            915_204,
            "9d7c12aa48e015c9f5e89b4d17b20a3a0f76ce4d1b148b9a2f91e731fc8d2a68",
            "Camille Martin",
            "2026-11-28T16:42:00+00:00",
            true,
            14,
        ),
    ];
    docs.push(demo_doc(
        "doc-ctr-2027-014",
        "tenant-nova",
        "Contrat de maintenance — Horizon Médical",
        "Contrat",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Commercial",
        "CL-042",
        "Horizon Médical",
        "DOS-2027-014",
        "CTR-2027-014",
        "AX-104",
        "",
        "Maintenance applicative",
        2027,
        3,
        "2026-11-28",
        "2026-11-28T16:42:00+00:00",
        Some("2026-12-18"),
        "Camille Martin",
        &["Contrat", "Maintenance", "Horizon"],
        "Contrat de maintenance applicative AX-104 pour le compte d’Horizon Médical. La version 2 signée remplace la version de travail.",
        14,
        contract_versions,
        vec![
            link(
                "lnk-ctr-crm",
                "CRM Plus",
                "organisation",
                "org-horizon",
                "Horizon Médical · CL-042",
                "Client du contrat",
                None,
            ),
            link(
                "lnk-ctr-produit",
                "Gestion Plus",
                "article",
                "art-ax-104",
                "AX-104 · Maintenance applicative",
                "Produit concerné",
                None,
            ),
            link(
                "lnk-ctr-projet",
                "Projet Plus",
                "projet",
                "prj-nova-refonte",
                "Refonte du portail Horizon",
                "Pièce contractuelle",
                None,
            ),
        ],
        OcrState::Termine,
    ));

    let invoice_versions = vec![
        v(
            "ver-fac-1",
            1,
            "F-2026-118.pdf",
            "F-2026-118_v1.pdf",
            342_118,
            "0ae18c2b57e025a3f2d8415e6c90b7713eaef6c9d1e0d8c8ef8793f58cc3f9c1",
            "Camille Martin",
            "2026-12-02T10:22:00+00:00",
            true,
            2,
        ),
        v(
            "ver-fac-2",
            2,
            "F-2026-118_corrigee.pdf",
            "F-2026-118_v2.pdf",
            344_760,
            "ce7f90e0e40f32a7e9042aee1c70a2229f0c9aa7aa25a10fe75dc8d2b317b7a4",
            "Camille Martin",
            "2026-12-06T14:05:00+00:00",
            false,
            2,
        ),
    ];
    docs.push(demo_doc(
        "doc-fac-2026-118",
        "tenant-nova",
        "Facture F-2026-118 — Horizon Médical",
        "Facture",
        DocStatus::AValider,
        Confidentiality::Standard,
        "Commercial",
        "CL-042",
        "Horizon Médical",
        "DOS-2027-014",
        "CTR-2027-014",
        "AX-104",
        "F-2026-118",
        "Maintenance applicative",
        2026,
        12,
        "2026-12-02",
        "2026-12-06T14:05:00+00:00",
        Some("2026-12-12"),
        "Camille Martin",
        &["Facture", "Maintenance"],
        "Facture de maintenance de décembre. La version 1 est figée pour l’écriture ECR-2026-0042 ; la version 2 corrigée attend une validation distincte.",
        2,
        invoice_versions,
        vec![
            link(
                "lnk-fac-compta",
                "Compta Plus",
                "ecriture",
                "ECR-2026-0042",
                "Écriture ECR-2026-0042",
                "Justificatif comptable",
                Some("ver-fac-1"),
            ),
            link(
                "lnk-fac-crm",
                "CRM Plus",
                "organisation",
                "org-horizon",
                "Horizon Médical · CL-042",
                "Client facturé",
                None,
            ),
        ],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-rh-avenant",
        "tenant-nova",
        "Avenant RH — Accord télétravail",
        "RH",
        DocStatus::AValider,
        Confidentiality::RH,
        "RH",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Ressources humaines",
        2026,
        12,
        "2026-12-04",
        "2026-12-04T08:40:00+00:00",
        Some("2026-12-20"),
        "Sofia Benali",
        &["RH", "Avenant", "Télétravail"],
        "Avenant au règlement télétravail. Espace cloisonné, accessible uniquement au rôle RH.",
        3,
        vec![v(
            "ver-rh-1",
            1,
            "Avenant_teletravail.pdf",
            "Avenant_teletravail_v1.pdf",
            221_943,
            "8c1bb46f78f6c2a3e8e42d62a6f7e9b3a4cfe03a7b6e82d6f56d1b8a5a9f0c1d",
            "Sofia Benali",
            "2026-12-04T08:40:00+00:00",
            false,
            3,
        )],
        vec![link(
            "lnk-rh",
            "RH Plus",
            "salarie",
            "salarie-104",
            "Dossier collectif · télétravail",
            "Avenant confidentiel",
            None,
        )],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-bl-ax1040",
        "tenant-nova",
        "Bon de livraison AX-1040",
        "Opérationnel",
        DocStatus::AClasser,
        Confidentiality::Standard,
        "Commercial",
        "",
        "Atelier du Nord",
        "À classer",
        "",
        "AX-1040",
        "",
        "Logistique",
        2026,
        12,
        "2026-12-08",
        "2026-12-08T11:10:00+00:00",
        None,
        "Camille Martin",
        &[],
        "Bon de livraison reçu par e-mail. Aucun dossier client certain : la pièce reste dans À classer.",
        1,
        vec![v(
            "ver-bl-1",
            1,
            "BL_AX-1040.pdf",
            "BL_AX-1040_v1.pdf",
            96_552,
            "17c8d52e7e1a4bca04f4e2bfe3a1e8c9d422f4e88a3e7d9f0f74f2a1a5e9d8c2",
            "Camille Martin",
            "2026-12-08T11:10:00+00:00",
            false,
            1,
        )],
        vec![link(
            "lnk-bl-produit",
            "Gestion Plus",
            "article",
            "art-ax-1040",
            "AX-1040 · Module réseau",
            "Produit livré",
            None,
        )],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-scan-assurance",
        "tenant-nova",
        "Scan assurance 2026 — Horizon Médical",
        "Correspondance",
        DocStatus::AClasser,
        Confidentiality::Standard,
        "Commercial",
        "CL-042",
        "Horizon Médical",
        "DOS-2027-014",
        "CTR-2027-014",
        "",
        "",
        "Assurance",
        2026,
        11,
        "2026-11-30",
        "2026-11-30T09:18:00+00:00",
        Some("2026-12-16"),
        "Camille Martin",
        &["Assurance"],
        "Scan de cinq pages sans couche texte. La lecture locale est proposée en arrière-plan ; la pièce reste trouvable par ses métadonnées.",
        5,
        vec![v(
            "ver-scan-1",
            1,
            "Assurance_2026_scan.pdf",
            "Assurance_2026_scan_v1.pdf",
            1_734_992,
            "e9b73c59a0bca456f9ee8a1b1f7f47e1c6e9a2b5d448e02a3c7a91f8b0c6d3a2",
            "Camille Martin",
            "2026-11-30T09:18:00+00:00",
            false,
            5,
        )],
        vec![link(
            "lnk-scan-crm",
            "CRM Plus",
            "organisation",
            "org-horizon",
            "Horizon Médical · CL-042",
            "Correspondance reçue",
            None,
        )],
        OcrState::Illisible,
    ));

    docs.push(demo_doc(
        "doc-proc-qualite",
        "tenant-nova",
        "Procédure qualité — Gestion des pièces",
        "Procédure",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Général",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Qualité",
        2026,
        11,
        "2026-11-15",
        "2026-11-15T15:00:00+00:00",
        None,
        "Yanis Léger",
        &["Qualité", "Procédure", "GED"],
        "Procédure interne de dépôt, de validation et de conservation des pièces documentaires.",
        8,
        vec![v(
            "ver-proc-1",
            1,
            "Procedure_qualite_GED.pdf",
            "Procedure_qualite_GED_v1.pdf",
            512_009,
            "bb6d8f2a3f0c2e4b6d1a7c9e5f3b8d0a2c4e6f8a1b3d5c7e9f0a2b4c6d8e0f1a",
            "Yanis Léger",
            "2026-11-15T15:00:00+00:00",
            true,
            8,
        )],
        vec![],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-attestation-vigilance",
        "tenant-nova",
        "Attestation de vigilance 2026",
        "Attestation",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Général",
        "CL-089",
        "BTP Léman",
        "DOS-2026-031",
        "CTR-2026-031",
        "CH-220",
        "",
        "Conformité fournisseurs",
        2026,
        10,
        "2026-10-02",
        "2026-10-02T09:30:00+00:00",
        Some("2026-12-08"),
        "Camille Martin",
        &["Conformité", "Fournisseur"],
        "Attestation de vigilance URSSAF pour le fournisseur BTP Léman. L’échéance reste visible après validation.",
        1,
        vec![v(
            "ver-att-1",
            1,
            "Attestation_vigilance_BTP_Leman.pdf",
            "Attestation_vigilance_BTP_Leman.pdf",
            184_301,
            "cc7e9a1b3d5f2a4c6e8b0d1f3a5c7e9b2d4f6a8c0e1b3d5f7a9c2e4b6d8f0a1c",
            "Camille Martin",
            "2026-10-02T09:30:00+00:00",
            true,
            1,
        )],
        vec![link(
            "lnk-att-fournisseur",
            "Gestion Plus",
            "fournisseur",
            "frn-btp-leman",
            "BTP Léman · CL-089",
            "Conformité fournisseur",
            None,
        )],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-devis-dev-2026-054",
        "tenant-nova",
        "Devis DEV-2026-054 — Rénovation du hall",
        "Devis",
        DocStatus::AClasser,
        Confidentiality::Standard,
        "Commercial",
        "CL-113",
        "Mairie de Vannes",
        "DOS-2026-088",
        "",
        "AX-104",
        "",
        "Rénovation",
        2026,
        12,
        "2026-12-05",
        "2026-12-05T17:26:00+00:00",
        Some("2026-12-15"),
        "Camille Martin",
        &["Devis", "Rénovation"],
        "Devis transmis pour la rénovation du hall d’accueil. En attente du rattachement au dossier de consultation.",
        6,
        vec![v(
            "ver-dev-1",
            1,
            "DEV-2026-054.pdf",
            "DEV-2026-054_v1.pdf",
            401_277,
            "dd8f0a2b4c6e8f1a3b5d7c9e0f2a4b6c8d0e1f3a5b7c9d0e2f4a6b8c0d1e3f5a",
            "Camille Martin",
            "2026-12-05T17:26:00+00:00",
            false,
            6,
        )],
        vec![link(
            "lnk-dev-client",
            "CRM Plus",
            "organisation",
            "org-vannes",
            "Mairie de Vannes · CL-113",
            "Prospect",
            None,
        )],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-note-frais",
        "tenant-nova",
        "Note de frais — déplacement Lyon",
        "Note de frais",
        DocStatus::AValider,
        Confidentiality::Confidentiel,
        "Général",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Déplacements",
        2026,
        12,
        "2026-12-03",
        "2026-12-03T18:40:00+00:00",
        Some("2026-12-10"),
        "Camille Martin",
        &["Note de frais", "Déplacement"],
        "Justificatifs du déplacement professionnel à Lyon. Visible par la responsable GED et la validation.",
        4,
        vec![v(
            "ver-nf-1",
            1,
            "Note_frais_Lyon_decembre.pdf",
            "Note_frais_Lyon_decembre.pdf",
            622_514,
            "ee9a1b3c5d7f0a2c4e6b8d1f3a5c7e9b0d2f4a6c8e1b3d5f7a9c0e2b4d6f8a1b",
            "Camille Martin",
            "2026-12-03T18:40:00+00:00",
            false,
            4,
        )],
        vec![],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-ctr-rennes",
        "tenant-nova",
        "Contrat cadre — Mobilité douce",
        "Contrat",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Commercial",
        "CL-076",
        "Ville de Rennes",
        "DOS-2027-007",
        "CTR-2027-021",
        "FL-300",
        "",
        "Mobilité",
        2027,
        1,
        "2026-12-01",
        "2026-12-01T10:12:00+00:00",
        Some("2026-12-22"),
        "Camille Martin",
        &["Contrat", "Mobilité", "Collectivité"],
        "Contrat cadre pour le programme de mobilité douce de la Ville de Rennes.",
        22,
        vec![v(
            "ver-rennes-1",
            1,
            "Contrat_cadre_Rennes.pdf",
            "Contrat_cadre_Rennes_v1.pdf",
            2_102_334,
            "ff1b3d5f7a9c0e2b4d6f8a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4a6c8e1b",
            "Camille Martin",
            "2026-12-01T10:12:00+00:00",
            true,
            22,
        )],
        vec![link(
            "lnk-rennes-crm",
            "CRM Plus",
            "organisation",
            "org-rennes",
            "Ville de Rennes · CL-076",
            "Client du contrat",
            None,
        )],
        OcrState::Termine,
    ));

    docs.push(demo_doc(
        "doc-fac-2026-121",
        "tenant-nova",
        "Facture F-2026-121 — Ville de Rennes",
        "Facture",
        DocStatus::AClasser,
        Confidentiality::Standard,
        "Commercial",
        "CL-076",
        "Ville de Rennes",
        "DOS-2027-007",
        "CTR-2027-021",
        "FL-300",
        "F-2026-121",
        "Mobilité",
        2026,
        12,
        "2026-12-07",
        "2026-12-07T08:55:00+00:00",
        Some("2026-12-19"),
        "Camille Martin",
        &["Facture"],
        "Facture à classer, numéro de dossier à confirmer avant rattachement comptable.",
        2,
        vec![v(
            "ver-fac121-1",
            1,
            "F-2026-121.pdf",
            "F-2026-121_v1.pdf",
            313_108,
            "a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4a6c8e1b3d5f7a9c0e2b4d6f8a1c3",
            "Camille Martin",
            "2026-12-07T08:55:00+00:00",
            false,
            2,
        )],
        vec![],
        OcrState::EnCours,
    ));

    docs.push(demo_doc(
        "doc-avenant-tarifaire",
        "tenant-nova",
        "Avenant tarifaire AX-104 — version initiale",
        "Avenant",
        DocStatus::Remplace,
        Confidentiality::Standard,
        "Commercial",
        "CL-042",
        "Horizon Médical",
        "DOS-2027-014",
        "CTR-2027-014",
        "AX-104",
        "",
        "Maintenance applicative",
        2027,
        3,
        "2026-10-18",
        "2026-10-18T09:00:00+00:00",
        None,
        "Camille Martin",
        &["Avenant tarifaire", "Contrat"],
        "Version initiale de l’avenant tarifaire, remplacée par le contrat signé. Conservée pour les liens historiques.",
        4,
        vec![v(
            "ver-avt-1",
            1,
            "Avenant_tarifaire_AX104.pdf",
            "Avenant_tarifaire_AX104.pdf",
            288_511,
            "b2d4f6a8c0e1b3d5f7a9c2e4b6d8f0a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2",
            "Camille Martin",
            "2026-10-18T09:00:00+00:00",
            true,
            4,
        )],
        vec![link(
            "lnk-avt-compta",
            "Compta Plus",
            "ecriture",
            "ECR-2026-0031",
            "Écriture ECR-2026-0031",
            "Justificatif historique",
            Some("ver-avt-1"),
        )],
        OcrState::Termine,
    ));
    // Mark the replacement relationship and an active historic external share.
    if let Some(avt) = docs.iter_mut().find(|d| d.id == "doc-avenant-tarifaire") {
        avt.replaced_by = Some("doc-ctr-2027-014".to_string());
        avt.shares.push(Share {
            id: "shr-hist-1".into(),
            token: "ged-7H2K-9XQ4".into(),
            version_id: "ver-avt-1".into(),
            email: "claire.durand@horizon-exemple.fr".into(),
            created_at: "2026-12-06T10:15:00+00:00".into(),
            expires_at: "2026-12-10T10:15:00+00:00".into(),
            download_allowed: true,
            mode: ShareMode::Local,
            revoked: false,
            verification_code: "408217".into(),
            opened_count: 1,
            downloaded_count: 0,
        });
    }

    // Association data
    docs.push(demo_doc(
        "doc-lumen-convention",
        "tenant-lumen",
        "Convention de partenariat 2027 — Ville de Nantes",
        "Convention",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Général",
        "AD-012",
        "Ville de Nantes",
        "DOS-2027-003",
        "CONV-2027-003",
        "",
        "",
        "Partenariats",
        2027,
        2,
        "2026-11-25",
        "2026-11-25T14:30:00+00:00",
        Some("2026-12-21"),
        "Claire Vidal",
        &["Partenariat", "Convention", "Collectivité"],
        "Convention pluriannuelle de partenariat avec la Ville de Nantes pour l’année 2027.",
        16,
        vec![v(
            "ver-lum-1",
            1,
            "Convention_Nantes_2027.pdf",
            "Convention_Nantes_2027.pdf",
            1_291_300,
            "c2e4a6b8d0f1a3c5e7b9d2f4a6c8e0b1d3f5a7c9e1b4d6f8a0c2e4b6d8f1a3c5e",
            "Claire Vidal",
            "2026-11-25T14:30:00+00:00",
            true,
            16,
        )],
        vec![link(
            "lnk-lum-crm",
            "CRM Plus",
            "organisation",
            "org-nantes",
            "Ville de Nantes · AD-012",
            "Partenaire",
            None,
        )],
        OcrState::Termine,
    ));
    docs.push(demo_doc(
        "doc-lumen-budget",
        "tenant-lumen",
        "Budget prévisionnel 2027",
        "Budget",
        DocStatus::AValider,
        Confidentiality::Confidentiel,
        "Général",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Finances",
        2027,
        1,
        "2026-12-04",
        "2026-12-04T16:10:00+00:00",
        Some("2026-12-14"),
        "Claire Vidal",
        &["Budget", "Prévisionnel"],
        "Budget prévisionnel associatif 2027. Visible uniquement dans la structure Maison Lumen.",
        9,
        vec![v(
            "ver-bud-1",
            1,
            "Budget_previsionnel_2027.pdf",
            "Budget_previsionnel_2027.pdf",
            488_220,
            "d4f6a8c0e1b3d5f7a9c2e4b6d8f0a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4",
            "Claire Vidal",
            "2026-12-04T16:10:00+00:00",
            false,
            9,
        )],
        vec![],
        OcrState::Termine,
    ));
    docs.push(demo_doc(
        "doc-lumen-ag",
        "tenant-lumen",
        "Compte rendu AG — novembre 2026",
        "Réunion",
        DocStatus::AClasser,
        Confidentiality::Standard,
        "Général",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Gouvernance",
        2026,
        11,
        "2026-11-20",
        "2026-11-20T18:00:00+00:00",
        None,
        "Nadia Roux",
        &["AG", "Gouvernance"],
        "Compte rendu de l’assemblée générale de novembre, adopté et à classer.",
        7,
        vec![v(
            "ver-ag-1",
            1,
            "CR_AG_novembre_2026.pdf",
            "CR_AG_novembre_2026.pdf",
            276_800,
            "e6a8c0e1b3d5f7a9c2e4b6d8f0a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4a6",
            "Nadia Roux",
            "2026-11-20T18:00:00+00:00",
            true,
            7,
        )],
        vec![],
        OcrState::Termine,
    ));

    // Independent and education structures
    docs.push(demo_doc(
        "doc-orme-contrat",
        "tenant-orme",
        "Contrat de prestation — marque Alba",
        "Contrat",
        DocStatus::AValider,
        Confidentiality::Standard,
        "Général",
        "SO-004",
        "Maison Alba",
        "DOS-2026-012",
        "CTR-2026-OR-012",
        "",
        "",
        "Création de marque",
        2026,
        12,
        "2026-12-02",
        "2026-12-02T13:20:00+00:00",
        Some("2026-12-16"),
        "Léo Marchand",
        &["Contrat", "Marque"],
        "Contrat de prestation de création de marque pour Maison Alba.",
        6,
        vec![v(
            "ver-orme-1",
            1,
            "Contrat_Maison_Alba.pdf",
            "Contrat_Maison_Alba.pdf",
            354_110,
            "f7a9c2e4b6d8f0a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4a6c8e1b3d5f7a9",
            "Léo Marchand",
            "2026-12-02T13:20:00+00:00",
            false,
            6,
        )],
        vec![],
        OcrState::Termine,
    ));
    docs.push(demo_doc(
        "doc-tilleuls-reglement",
        "tenant-tilleuls",
        "Règlement intérieur 2027",
        "Procédure",
        DocStatus::Valide,
        Confidentiality::Standard,
        "Général",
        "",
        "Interne",
        "",
        "",
        "",
        "",
        "Vie scolaire",
        2027,
        1,
        "2026-11-18",
        "2026-11-18T11:00:00+00:00",
        None,
        "Nadia Fournier",
        &["Règlement", "Établissement"],
        "Règlement intérieur du lycée pour l’année scolaire 2027, validé par le conseil d’administration.",
        11,
        vec![v(
            "ver-til-1",
            1,
            "Reglement_interieur_2027.pdf",
            "Reglement_interieur_2027.pdf",
            733_890,
            "a8c0e1b3d5f7a9c2e4b6d8f0a1c3e5b7d9f0a2c4e6b8d1f3a5c7e9b0d2f4a6c8",
            "Nadia Fournier",
            "2026-11-18T11:00:00+00:00",
            true,
            11,
        )],
        vec![],
        OcrState::Termine,
    ));

    let mut views = Vec::new();
    for (user_id, tenant_id) in [
        ("u-camille", "tenant-nova"),
        ("u-sofia", "tenant-nova"),
        ("u-claire", "tenant-lumen"),
    ] {
        views.push(SavedView {
            id: format!("view-{user_id}-client"),
            user_id: user_id.to_string(),
            tenant_id: tenant_id.to_string(),
            name: "Par client".to_string(),
            levels: vec![
                "Nom du client".to_string(),
                "Numéro de dossier".to_string(),
                "Année".to_string(),
            ],
            is_default: true,
        });
        views.push(SavedView {
            id: format!("view-{user_id}-exercice"),
            user_id: user_id.to_string(),
            tenant_id: tenant_id.to_string(),
            name: "Par exercice".to_string(),
            levels: vec![
                "Année".to_string(),
                "Type de document".to_string(),
                "Mois".to_string(),
            ],
            is_default: false,
        });
    }

    let audit = vec![
        AuditEvent {
            id: "aud-1".into(),
            at: "2026-12-08T11:12:00+00:00".into(),
            tenant_id: "tenant-nova".into(),
            actor: "Camille Martin".into(),
            action: "Dépôt".into(),
            detail: "Bon de livraison AX-1040 déposé et laissé dans À classer.".into(),
            sensitivity: "Normal".into(),
        },
        AuditEvent {
            id: "aud-2".into(),
            at: "2026-12-06T14:06:00+00:00".into(),
            tenant_id: "tenant-nova".into(),
            actor: "Camille Martin".into(),
            action: "Nouvelle version".into(),
            detail: "Facture F-2026-118 : version 2 déposée, validation distincte requise.".into(),
            sensitivity: "Normal".into(),
        },
        AuditEvent {
            id: "aud-3".into(),
            at: "2026-12-06T10:16:00+00:00".into(),
            tenant_id: "tenant-nova".into(),
            actor: "Camille Martin".into(),
            action: "Partage externe".into(),
            detail: "Lien nominatif créé pour claire.durand@horizon-exemple.fr, 96 heures.".into(),
            sensitivity: "Sensible".into(),
        },
        AuditEvent {
            id: "aud-4".into(),
            at: "2026-12-04T08:41:00+00:00".into(),
            tenant_id: "tenant-nova".into(),
            actor: "Sofia Benali".into(),
            action: "Dépôt confidentiel".into(),
            detail: "Avenant RH — Accord télétravail déposé dans l’espace RH.".into(),
            sensitivity: "Confidentiel".into(),
        },
    ];

    let settings = Settings {
        storage_root,
        backup_dir,
        onboarding_done: false,
        next_backup: Some(
            (Utc::now() + chrono::Duration::hours(7))
                .to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        ),
        ..Settings::default()
    };

    AppData {
        schema_version: 1,
        tenants,
        users,
        documents: docs,
        views,
        audit,
        settings,
        sequences: 1000,
    }
}
