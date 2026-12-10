use crate::app::*;
use crate::model::*;
use crate::office;
use crate::store;
use crate::theme::{
    self, bold, mono, primary_button, secondary_button, ui_text, Palette, FONT_BOLD,
};
use chrono::{Datelike, Local};
use eframe::egui::{self, Align, Color32, FontFamily, FontId, Layout, RichText, Stroke};
use std::collections::{BTreeMap, HashSet};
use std::path::PathBuf;
use std::sync::Arc;

#[derive(Clone, Debug)]
pub struct Sheet {
    pub name: String,
    pub cells: BTreeMap<String, String>,
}

#[derive(Clone, Debug)]
pub struct Slide {
    pub title: String,
    pub body: String,
    pub notes: String,
    pub theme: usize,
}

#[derive(Clone, Debug)]
pub struct PdfPage {
    pub source_page: u32,
    pub label: String,
    pub lines: Vec<String>,
    pub rotation: i32,
    pub annotation: String,
    pub selected: bool,
}

pub struct Workshops {
    pub active: usize,
    pub source_doc: Option<String>,
    pub loaded_version_count: usize,
    pub title: String,
    pub client: String,
    pub folder: String,
    pub doc_type: String,
    pub confidentiality: Confidentiality,
    pub keyword_input: String,
    pub keywords: Vec<String>,
    pub word_text: String,
    pub word_header: String,
    pub word_footer: String,
    pub word_preview: bool,
    pub merge_show: bool,
    pub sheets: Vec<Sheet>,
    pub active_sheet: usize,
    pub selected_cell: String,
    pub formula_bar: String,
    pub slides: Vec<Slide>,
    pub active_slide: usize,
    pub slideshow: bool,
    pub new_slide_bullet: String,
    pub pdf_pages: Vec<PdfPage>,
    pub active_pdf: usize,
    pub pdf_split_after: u32,
    pub pdf_note: String,
    pub pdf_merge_selected: HashSet<String>,
    pub pdf_show_original: bool,
    pub dirty: bool,
    pub last_autosave: Option<web_time::Instant>,
    pub last_save_note: String,
    pub error: Option<String>,
}

impl Default for Workshops {
    fn default() -> Self {
        let mut sheet = BTreeMap::new();
        for (cell, value) in [
            ("A1", "Poste"),
            ("B1", "Janvier"),
            ("C1", "Février"),
            ("D1", "Total"),
            ("A2", "Logiciels"),
            ("B2", "420"),
            ("C2", "420"),
            ("D2", "=SUM(B2:C2)"),
            ("A3", "Prestations"),
            ("B3", "1850"),
            ("C3", "2100"),
            ("D3", "=SUM(B3:C3)"),
            ("A4", "Déplacements"),
            ("B4", "260"),
            ("C4", "310"),
            ("D4", "=SUM(B4:C4)"),
            ("A5", "Total"),
            ("B5", "=SUM(B2:B4)"),
            ("C5", "=SUM(C2:C4)"),
            ("D5", "=SUM(D2:D4)"),
            ("A7", "TVA 20 %"),
            ("B7", "=B5*0.2"),
            ("C7", "=C5*0.2"),
            ("D7", "=D5*0.2"),
            ("A8", "Total TTC"),
            ("B8", "=B5+B7"),
            ("C8", "=C5+C7"),
            ("D8", "=D5+D7"),
        ] {
            sheet.insert(cell.to_string(), value.to_string());
        }
        let mut synth = BTreeMap::new();
        synth.insert("A1".into(), "Synthèse annuelle".into());
        synth.insert("A3".into(), "Budget total HT".into());
        synth.insert("B3".into(), "='Budget 2027'!D5".into());
        synth.insert("A4".into(), "TVA".into());
        synth.insert("B4".into(), "='Budget 2027'!D7".into());
        synth.insert("A5".into(), "Budget TTC".into());
        synth.insert("B5".into(), "=B3+B4".into());
        WorkshopDefault::workshops(sheet, synth)
    }
}

struct WorkshopDefault;

impl WorkshopDefault {
    fn workshops(sheet: BTreeMap<String, String>, synth: BTreeMap<String, String>) -> Workshops {
        Workshops {
            active: 0,
            source_doc: None,
            loaded_version_count: 0,
            title: "Courrier d’accompagnement 2027".into(),
            client: "Horizon Médical".into(),
            folder: "DOS-2027-014".into(),
            doc_type: "Correspondance".into(),
            confidentiality: Confidentiality::Standard,
            keyword_input: String::new(),
            keywords: vec!["Courrier".into(), "Contrat".into()],
            word_text: "# Courrier d’accompagnement\n\nBonjour,\n\nVeuillez trouver ci-joint le contrat de maintenance **CTR-2027-014** pour le produit AX-104.\n\n- Version signée le 28 novembre 2026\n- Échéance de revue : 18 décembre 2026\n\n| Élément | Valeur |\n|---|---|\n| Client | Horizon Médical |\n| Référence | CTR-2027-014 |\n\n> Les conditions restent celles de l’avenant tarifaire en vigueur.\n\nBien cordialement,\nCamille Martin".into(),
            word_header: "GED&ON Plus · Atelier Nova".into(),
            word_footer: "Document de travail · page".into(),
            word_preview: false,
            merge_show: false,
            sheets: vec![
                Sheet { name: "Budget 2027".into(), cells: sheet },
                Sheet { name: "Synthèse".into(), cells: synth },
            ],
            active_sheet: 0,
            selected_cell: "D5".into(),
            formula_bar: "=SUM(D2:D4)".into(),
            slides: vec![
                Slide {
                    title: "Maintenance AX-104".into(),
                    body: "Un contrat, une équipe\nUn suivi continu\nUne échéance maîtrisée".into(),
                    notes: "Rappeler que le contrat signé remplace l’avenant initial.".into(),
                    theme: 0,
                },
                Slide {
                    title: "Ce qui change en 2027".into(),
                    body: "Nouveau périmètre de garantie\nRevue trimestrielle\nCanal unique de support".into(),
                    notes: "Insister sur la continuité de service.".into(),
                    theme: 1,
                },
                Slide {
                    title: "Prochaines étapes".into(),
                    body: "Valider la version 2\nRelier la facture à l’écriture\nPlanifier la revue de mars".into(),
                    notes: String::new(),
                    theme: 2,
                },
            ],
            active_slide: 0,
            slideshow: false,
            new_slide_bullet: String::new(),
            pdf_pages: vec![
                PdfPage {
                    source_page: 1,
                    label: "Facture — page 1".into(),
                    lines: vec![
                        "FACTURE F-2026-118".into(),
                        "Horizon Médical · CL-042".into(),
                        "Maintenance applicative AX-104".into(),
                        "Montant HT : 1 250,00 €".into(),
                        "TVA 20 % : 250,00 €".into(),
                        "Total TTC : 1 500,00 €".into(),
                        "Échéance : 12/12/2026".into(),
                    ],
                    rotation: 0,
                    annotation: String::new(),
                    selected: false,
                },
                PdfPage {
                    source_page: 2,
                    label: "Facture — page 2".into(),
                    lines: vec![
                        "DÉTAIL DES PRESTATIONS".into(),
                        "Assistance niveau 2 · 12 mois".into(),
                        "Supervision · 12 mois".into(),
                        "Total HT : 1 250,00 €".into(),
                    ],
                    rotation: 0,
                    annotation: String::new(),
                    selected: false,
                },
                PdfPage {
                    source_page: 3,
                    label: "Contrat — page 1".into(),
                    lines: vec![
                        "CONTRAT DE MAINTENANCE".into(),
                        "CTR-2027-014".into(),
                        "Entre Atelier Nova et Horizon Médical".into(),
                        "Produit AX-104".into(),
                        "Début : 01/01/2027".into(),
                        "Échéance : 31/12/2027".into(),
                    ],
                    rotation: 0,
                    annotation: String::new(),
                    selected: false,
                },
                PdfPage {
                    source_page: 4,
                    label: "Contrat — page 2".into(),
                    lines: vec![
                        "ARTICLE 3 — NIVEAUX DE SERVICE".into(),
                        "Disponibilité cible : 99,5 %".into(),
                        "Fenêtre de maintenance : dimanche".into(),
                        "Revue trimestrielle conjointe".into(),
                    ],
                    rotation: 0,
                    annotation: String::new(),
                    selected: false,
                },
                PdfPage {
                    source_page: 5,
                    label: "Contrat — page 3".into(),
                    lines: vec![
                        "ARTICLE 8 — CONFIDENTIALITÉ".into(),
                        "Les pièces liées restent soumises aux droits GED&ON.".into(),
                        "Signature des parties".into(),
                        "Aucune altération de l’original signé.".into(),
                    ],
                    rotation: 0,
                    annotation: String::new(),
                    selected: false,
                },
            ],
            active_pdf: 0,
            pdf_split_after: 2,
            pdf_note: String::new(),
            pdf_merge_selected: HashSet::new(),
            pdf_show_original: true,
            dirty: false,
            last_autosave: None,
            last_save_note: String::new(),
            error: None,
        }
    }
}

impl Workshops {
    pub fn new_draft(&mut self, kind: &str, title: &str, client: &str) {
        self.active = match kind {
            "Gridcraft" => 1,
            "Deckcraft" => 2,
            "PDFCraft" => 3,
            _ => 0,
        };
        self.source_doc = None;
        self.loaded_version_count = 0;
        self.title = title.to_string();
        self.client = client.to_string();
        self.folder.clear();
        self.dirty = true;
        match self.active {
            0 => {
                self.doc_type = "Correspondance".into();
                self.word_text = format!("# {title}\n\n");
            }
            1 => {
                self.doc_type = "Budget".into();
                self.sheets = vec![Sheet {
                    name: "Feuille 1".into(),
                    cells: BTreeMap::new(),
                }];
                self.active_sheet = 0;
            }
            2 => {
                self.doc_type = "Présentation".into();
                self.slides = vec![Slide {
                    title: title.to_string(),
                    body: "Première idée".into(),
                    notes: String::new(),
                    theme: 0,
                }];
                self.active_slide = 0;
            }
            _ => {
                self.doc_type = "Courrier".into();
                self.pdf_pages.clear();
            }
        }
    }

    pub fn load_from_document(&mut self, doc: &Document) {
        self.source_doc = Some(doc.id.clone());
        self.loaded_version_count = doc.versions.len();
        self.title = doc.title.clone();
        self.client = doc.client_name.clone();
        self.folder = doc.folder_id.clone();
        self.doc_type = doc.doc_type.clone();
        self.confidentiality = doc.confidentiality;
        self.keywords = doc.keywords.clone();
        self.active = match doc.doc_type.as_str() {
            "Budget" => 1,
            "Présentation" => 2,
            "Facture" | "Contrat" | "Attestation" | "Avenant" | "Convention" => 3,
            _ => {
                let mime = doc.latest_version().map(|v| v.mime.as_str()).unwrap_or("");
                if mime.contains("sheet") {
                    1
                } else if mime.contains("presentation") {
                    2
                } else if mime == "application/pdf" {
                    3
                } else {
                    0
                }
            }
        };
        self.word_text = format!(
            "# {}\n\n{}\n\nRéférence : {}\nClient : {}\n\n- Pièce liée dans GED&ON\n- Les droits de l’espace restent appliqués\n",
            doc.title, doc.summary, doc.ref_code(), doc.client_name
        );
        self.dirty = false;
        self.last_save_note = "Ouvert depuis la GED".into();
    }

    fn current_kind(&self) -> &'static str {
        match self.active {
            0 => "WordCraft",
            1 => "Gridcraft",
            2 => "Deckcraft",
            _ => "PDFCraft",
        }
    }

    fn ext_and_mime(&self) -> (&'static str, &'static str) {
        match self.active {
            0 => (
                "docx",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            ),
            1 => (
                "xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            ),
            2 => (
                "pptx",
                "application/vnd.openxmlformats-officedocument.presentationml.presentation",
            ),
            _ => ("pdf", "application/pdf"),
        }
    }

    fn generated_bytes(&self) -> Result<Vec<u8>, String> {
        match self.active {
            0 => office::docx_bytes(
                &self.title,
                &self.word_text,
                &self.word_header,
                &self.word_footer,
                &[
                    ("client".into(), self.client.clone()),
                    ("dossier".into(), self.folder.clone()),
                    ("date".into(), Local::now().format("%d/%m/%Y").to_string()),
                ],
            ),
            1 => {
                let mut sheets = Vec::new();
                for (si, sheet) in self.sheets.iter().enumerate() {
                    let mut cells = Vec::new();
                    for (reference, raw) in &sheet.cells {
                        if raw.trim().is_empty() {
                            continue;
                        }
                        let display = self.cell_display(si, reference);
                        let formula = if raw.trim_start().starts_with('=') {
                            Some(raw.clone())
                        } else {
                            None
                        };
                        cells.push(office::CellExport {
                            reference: reference.clone(),
                            display,
                            formula,
                        });
                    }
                    sheets.push(office::SheetExport {
                        name: sheet.name.clone(),
                        cells,
                    });
                }
                office::xlsx_bytes(&sheets)
            }
            2 => {
                let slides: Vec<(String, Vec<String>, String)> = self
                    .slides
                    .iter()
                    .map(|s| {
                        (
                            s.title.clone(),
                            s.body.lines().map(|l| l.to_string()).collect(),
                            s.notes.clone(),
                        )
                    })
                    .collect();
                office::pptx_bytes(&self.title, &slides)
            }
            _ => {
                let pages: Vec<Vec<String>> = self
                    .pdf_pages
                    .iter()
                    .map(|p| {
                        let mut lines = p.lines.clone();
                        if !p.annotation.trim().is_empty() {
                            lines.push(format!("Annotation (non caviardage) : {}", p.annotation));
                        }
                        lines
                    })
                    .collect();
                Ok(office::pdf_bytes(&self.title, &pages))
            }
        }
    }

    fn autosave(&mut self, base: &std::path::Path) {
        let now = web_time::Instant::now();
        if let Some(last) = self.last_autosave {
            if now.duration_since(last).as_secs() < 5 {
                return;
            }
        }
        let dir = base.join("brouillons");
        let _ = crate::platform_fs::create_dir_all(&dir);
        let safe = self
            .title
            .chars()
            .map(|c| if c.is_alphanumeric() { c } else { '-' })
            .collect::<String>();
        let path = dir.join(format!("{}.json", safe.trim_matches('-')));
        let payload = serde_json::json!({
            "atelier": self.current_kind(),
            "titre": self.title,
            "client": self.client,
            "dossier": self.folder,
            "document_source": self.source_doc,
            "modifie_le": now_iso(),
            "word_text": self.word_text,
            "sheets": self.sheets.iter().map(|s| (&s.name, &s.cells)).collect::<Vec<_>>(),
            "slides": self.slides.iter().map(|s| (&s.title, &s.body, &s.notes)).collect::<Vec<_>>(),
            "pdf_pages": self.pdf_pages.iter().map(|p| (&p.source_page, &p.annotation, p.rotation)).collect::<Vec<_>>(),
        });
        if let Ok(text) = serde_json::to_string_pretty(&payload) {
            if crate::platform_fs::write(&path, text).is_ok() {
                self.last_autosave = Some(now);
                self.last_save_note = format!(
                    "Brouillon autosauvegardé à {}",
                    Local::now().format("%H:%M:%S")
                );
                self.dirty = false;
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Screen
// ---------------------------------------------------------------------------

impl App {
    pub fn workshops_screen(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        if self.workshops.slideshow && self.workshops.active == 2 {
            self.slideshow_view(ui);
            return;
        }
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Ateliers embarqués", 23.0, p.text));
                let subtitle = if let Some(id) = &self.workshops.source_doc {
                    format!(
                        "{} · pièce liée {} · les droits GED et l’historique sont appliqués",
                        self.workshops.current_kind(),
                        id
                    )
                } else {
                    "WordCraft · Gridcraft · Deckcraft · PDFCraft — création locale, aucun service distant"
                        .to_string()
                };
                ui.label(ui_text(&subtitle, 11.2, p.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "Enregistrer dans la GED").clicked() {
                    self.save_workshop_version();
                }
                if secondary_button(ui, &p, "Exporter une copie").clicked() {
                    self.export_workshop_native();
                }
                theme::pill(ui, &p, "Hors ligne", p.success, p.success_bg);
            });
        });
        ui.add_space(10.0);
        // Atelier switcher
        ui.horizontal(|ui| {
            let tabs = [
                ("WordCraft", "Documents", "W", p.lavender),
                ("Gridcraft", "Tableurs", "G", p.mint),
                ("Deckcraft", "Présentations", "D", p.peach),
                ("PDFCraft", "PDF", "P", p.blue),
            ];
            for (i, (name, desc, glyph, bg)) in tabs.into_iter().enumerate() {
                let active = self.workshops.active == i;
                let resp = ui.add(
                    egui::Button::new(
                        RichText::new(format!("{}  {}\n{}", glyph, name, desc))
                            .font(FontId::new(10.0, FontFamily::Proportional))
                            .color(if active { p.lavender_text } else { p.muted }),
                    )
                    .fill(if active { bg } else { p.surface_alt })
                    .stroke(Stroke::new(
                        1.0,
                        if active { p.lavender_strong } else { p.border },
                    ))
                    .corner_radius(egui::CornerRadius::same(10))
                    .min_size(egui::vec2(ui.available_width() / 4.0 - 7.0, 48.0)),
                );
                if resp.clicked() && self.workshops.active != i {
                    if self.workshops.dirty {
                        self.workshops.autosave(&self.store.base);
                    }
                    self.workshops.active = i;
                    self.workshops.error = None;
                }
            }
        });
        ui.add_space(10.0);
        let total = ui.available_width();
        let main_w = total * 0.73;
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                egui::vec2(main_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| match self.workshops.active {
                    0 => self.word_workshop(ui),
                    1 => self.grid_workshop(ui),
                    2 => self.deck_workshop(ui),
                    _ => self.pdf_workshop(ui),
                },
            );
            ui.add_space(12.0);
            ui.allocate_ui_with_layout(
                egui::vec2(ui.available_width(), 10.0),
                Layout::top_down(Align::Min),
                |ui| self.workshop_inspector(ui),
            );
        });
        if self.workshops.dirty {
            let base = self.store.base.clone();
            self.workshops.autosave(&base);
        }
    }

    fn workshop_inspector(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let mut dirty = false;
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(13))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Classement GED", 12.0, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        theme::pill(ui, &p, "Brouillon", p.warning, p.warning_bg);
                    });
                });
                ui.label(ui_text(
                    "Le brouillon autosauvegardé est distinct d’une version enregistrée.",
                    9.3,
                    p.faint,
                ));
                ui.add_space(8.0);
                ui.label(bold("TITRE", 8.8, p.faint));
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut self.workshops.title)
                            .desired_width(ui.available_width())
                            .margin(egui::Margin::symmetric(8, 7)),
                    )
                    .changed()
                {
                    dirty = true;
                }
                ui.add_space(4.0);
                ui.label(bold("CLIENT / ADHÉRENT", 8.8, p.faint));
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut self.workshops.client)
                            .desired_width(ui.available_width())
                            .margin(egui::Margin::symmetric(8, 7)),
                    )
                    .changed()
                {
                    dirty = true;
                }
                ui.add_space(4.0);
                ui.label(bold("N° DE DOSSIER", 8.8, p.faint));
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut self.workshops.folder)
                            .desired_width(ui.available_width())
                            .margin(egui::Margin::symmetric(8, 7)),
                    )
                    .changed()
                {
                    dirty = true;
                }
                ui.add_space(4.0);
                ui.label(bold("TYPE DE DOCUMENT", 8.8, p.faint));
                egui::ComboBox::from_id_salt("workshop-type")
                    .width(ui.available_width())
                    .selected_text(&self.workshops.doc_type)
                    .show_ui(ui, |ui| {
                        for t in [
                            "Correspondance",
                            "Contrat",
                            "Procédure",
                            "Budget",
                            "Présentation",
                            "Courrier",
                            "Note de frais",
                        ] {
                            if ui
                                .selectable_value(&mut self.workshops.doc_type, t.to_string(), t)
                                .clicked()
                            {
                                dirty = true;
                            }
                        }
                    });
                ui.add_space(4.0);
                ui.label(bold("MOTS-CLÉS", 8.8, p.faint));
                ui.horizontal_wrapped(|ui| {
                    let keywords = self.workshops.keywords.clone();
                    let mut remove = None;
                    for kw in &keywords {
                        if theme::pill(ui, &p, &format!("{}  ×", kw), p.lavender_text, p.lavender)
                            .clicked()
                        {
                            remove = Some(kw.clone());
                        }
                    }
                    if let Some(kw) = remove {
                        self.workshops.keywords.retain(|k| k != &kw);
                        dirty = true;
                    }
                });
                let resp = ui.add(
                    egui::TextEdit::singleline(&mut self.workshops.keyword_input)
                        .hint_text("Ajouter…")
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(7, 5)),
                );
                if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                    let value = self.workshops.keyword_input.trim().to_string();
                    if !value.is_empty()
                        && !self
                            .workshops
                            .keywords
                            .iter()
                            .any(|k| fold(k) == fold(&value))
                    {
                        self.workshops.keywords.push(value);
                        self.workshops.keyword_input.clear();
                        dirty = true;
                    }
                }
                ui.add_space(5.0);
                ui.label(bold("DROITS", 8.8, p.faint));
                ui.label(ui_text(
                    "Hérités de l’espace. L’atelier ne crée aucun accès supplémentaire.",
                    9.0,
                    p.muted,
                ));
                ui.add_space(7.0);
                ui.separator();
                if let Some(source) = self.workshops.source_doc.clone() {
                    ui.horizontal(|ui| {
                        ui.label(ui_text("Pièce liée", 9.0, p.faint));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ui
                                .add(
                                    egui::Button::new(ui_text("Ouvrir  →", 9.0, p.accent))
                                        .frame(false),
                                )
                                .clicked()
                            {
                                self.open_doc(&source);
                            }
                        });
                    });
                }
                ui.label(ui_text(&self.workshops.last_save_note, 8.8, p.faint));
                ui.add_space(5.0);
                if primary_button(ui, &p, "Enregistrer une version").clicked() {
                    self.save_workshop_version();
                }
                if secondary_button(ui, &p, "Exporter le format natif").clicked() {
                    self.export_workshop_native();
                }
                ui.add_space(3.0);
                if self.workshops.active == 0 {
                    if secondary_button(ui, &p, "Exporter en PDF").clicked() {
                        self.export_workshop_pdf();
                    }
                }
                if self.workshops.active == 1 {
                    if secondary_button(ui, &p, "Exporter en CSV").clicked() {
                        self.export_workshop_csv();
                    }
                }
                if self.workshops.active == 2 {
                    if secondary_button(ui, &p, "Mode diaporama").clicked() {
                        self.workshops.slideshow = true;
                    }
                    if secondary_button(ui, &p, "Exporter en PDF").clicked() {
                        self.export_slides_pdf();
                    }
                }
                if let Some(err) = &self.workshops.error {
                    ui.add_space(4.0);
                    ui.label(ui_text(err, 9.0, p.danger));
                }
            });
        ui.add_space(9.0);
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::same(11))
            .show(ui, |ui| {
                ui.label(bold("Dans cet atelier", 10.0, p.text));
                for line in self.atelier_help() {
                    ui.horizontal(|ui| {
                        ui.label(ui_text("·", 9.0, p.accent));
                        ui.label(ui_text(line, 8.7, p.muted));
                    });
                }
                ui.add_space(3.0);
                ui.label(ui_text(
                    "Les originaux importés ne sont jamais modifiés. Un export crée une copie explicite.",
                    8.4,
                    p.faint,
                ));
            });
        if dirty {
            self.workshops.dirty = true;
        }
    }

    fn atelier_help(&self) -> Vec<&'static str> {
        match self.workshops.active {
            0 => vec![
                "Styles, listes et tableaux markdown lisibles à l’export DOCX.",
                "En-tête, pied de page et pagination pris en charge.",
                "PDF exporté depuis le contenu de travail.",
            ],
            1 => vec![
                "Formules SUM, AVERAGE et références inter-feuilles.",
                "Erreurs de calcul explicites et import/export CSV.",
                "Aucune macro n’est exécutée.",
            ],
            2 => vec![
                "Diapositives, thèmes, notes et réorganisation.",
                "Mode diaporama local et export PDF.",
                "PPTX exporté dans le périmètre documenté.",
            ],
            _ => vec![
                "Lecture, recherche et annotation de pages.",
                "Séparation et assemblage produisent de nouveaux documents.",
                "Un original signé ou figé n’est jamais altéré.",
            ],
        }
    }

    // ---------------------------------------------------------------------
    // WordCraft
    // ---------------------------------------------------------------------

    fn word_workshop(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(bold("WordCraft", 11.5, p.text));
                    ui.separator();
                    for (label, tip) in [
                        ("B", "Gras — encadrez le texte de **…**"),
                        ("I", "Italique — encadrez le texte de *…*"),
                        ("H1", "Titre de niveau 1"),
                        ("H2", "Titre de niveau 2"),
                        ("Liste", "Liste à puces"),
                        ("Tableau", "Insérer un tableau"),
                        ("En-tête", "Modifier l’en-tête"),
                        ("Pied", "Modifier le pied de page"),
                    ] {
                        if ui
                            .add(
                                egui::Button::new(ui_text(label, 10.0, p.muted))
                                    .fill(p.surface_alt)
                                    .stroke(Stroke::new(1.0_f32, p.border))
                                    .corner_radius(egui::CornerRadius::same(6)),
                            )
                            .on_hover_text(tip)
                            .clicked()
                        {
                            match label {
                                "B" => self.workshops.word_text.push_str("**gras**"),
                                "I" => self.workshops.word_text.push_str("*italique*"),
                                "H1" => self.workshops.word_text.push_str("\n# Titre\n"),
                                "H2" => self.workshops.word_text.push_str("\n## Sous-titre\n"),
                                "Liste" => {
                                    self.workshops.word_text.push_str("\n- Nouvel élément\n")
                                }
                                "Tableau" => self.workshops.word_text.push_str(
                                    "\n| Colonne 1 | Colonne 2 |\n|---|---|\n| Valeur | Valeur |\n",
                                ),
                                "En-tête" => {
                                    self.workshops.merge_show = !self.workshops.merge_show;
                                }
                                "Pied" => {
                                    self.workshops.word_footer =
                                        "Document de travail · page".into();
                                }
                                _ => {}
                            }
                            self.workshops.dirty = true;
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text(
                                    if self.workshops.word_preview {
                                        "Éditer"
                                    } else {
                                        "Aperçu paginé"
                                    },
                                    9.8,
                                    p.accent,
                                ))
                                .frame(false),
                            )
                            .clicked()
                        {
                            self.workshops.word_preview = !self.workshops.word_preview;
                        }
                    });
                });
                if self.workshops.merge_show {
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        ui.label(ui_text("En-tête", 9.0, p.faint));
                        if ui
                            .add(
                                egui::TextEdit::singleline(&mut self.workshops.word_header)
                                    .desired_width(220.0)
                                    .margin(egui::Margin::symmetric(7, 4)),
                            )
                            .changed()
                        {
                            self.workshops.dirty = true;
                        }
                        ui.label(ui_text("Pied", 9.0, p.faint));
                        if ui
                            .add(
                                egui::TextEdit::singleline(&mut self.workshops.word_footer)
                                    .desired_width(190.0)
                                    .margin(egui::Margin::symmetric(7, 4)),
                            )
                            .changed()
                        {
                            self.workshops.dirty = true;
                        }
                    });
                }
                ui.add_space(6.0);
                egui::Frame::new()
                    .fill(if p.dark {
                        Color32::from_rgb(38, 42, 58)
                    } else {
                        Color32::from_rgb(250, 251, 254)
                    })
                    .corner_radius(egui::CornerRadius::same(10))
                    .inner_margin(egui::Margin::same(10))
                    .show(ui, |ui| {
                        if self.workshops.word_preview {
                            egui::ScrollArea::vertical()
                                .id_salt("word-preview")
                                .max_height(470.0)
                                .show(ui, |ui| {
                                    let page = egui::Rect::from_min_size(
                                        ui.cursor().min + egui::vec2(20.0, 6.0),
                                        egui::vec2(ui.available_width() - 40.0, 560.0),
                                    );
                                    ui.allocate_space(page.size() + egui::vec2(40.0, 16.0));
                                    ui.painter().rect_filled(
                                        page,
                                        egui::CornerRadius::same(3),
                                        Color32::WHITE,
                                    );
                                    ui.painter().rect_stroke(
                                        page,
                                        egui::CornerRadius::same(3),
                                        Stroke::new(1.0_f32, Color32::from_rgb(222, 227, 235)),
                                        egui::StrokeKind::Inside,
                                    );
                                    let mut y = page.top() + 24.0;
                                    ui.painter().text(
                                        egui::pos2(page.left() + 30.0, y),
                                        egui::Align2::LEFT_TOP,
                                        &self.workshops.word_header,
                                        FontId::new(7.5, FontFamily::Proportional),
                                        Color32::from_rgb(154, 162, 175),
                                    );
                                    y += 24.0;
                                    for line in self.workshops.word_text.lines() {
                                        let (text, size, color, bold_run) =
                                            if let Some(t) = line.strip_prefix("# ") {
                                                (
                                                    t.to_string(),
                                                    17.0,
                                                    Color32::from_rgb(62, 47, 105),
                                                    true,
                                                )
                                            } else if let Some(t) = line.strip_prefix("## ") {
                                                (
                                                    t.to_string(),
                                                    13.0,
                                                    Color32::from_rgb(29, 40, 65),
                                                    true,
                                                )
                                            } else if let Some(t) = line.strip_prefix("- ") {
                                                (
                                                    format!("•  {t}"),
                                                    9.5,
                                                    Color32::from_rgb(61, 76, 101),
                                                    false,
                                                )
                                            } else if let Some(t) = line.strip_prefix("> ") {
                                                (
                                                    t.to_string(),
                                                    9.3,
                                                    Color32::from_rgb(101, 113, 135),
                                                    false,
                                                )
                                            } else {
                                                (
                                                    line.to_string(),
                                                    9.5,
                                                    Color32::from_rgb(61, 76, 101),
                                                    false,
                                                )
                                            };
                                        let clean = text.replace("**", "").replace('*', "");
                                        ui.painter().text(
                                            egui::pos2(page.left() + 30.0, y),
                                            egui::Align2::LEFT_TOP,
                                            &clean,
                                            FontId::new(
                                                size,
                                                if bold_run {
                                                    FontFamily::Name(Arc::from(FONT_BOLD))
                                                } else {
                                                    FontFamily::Proportional
                                                },
                                            ),
                                            color,
                                        );
                                        y += size + 5.0;
                                        if y > page.bottom() - 30.0 {
                                            break;
                                        }
                                    }
                                    ui.painter().text(
                                        egui::pos2(page.left() + 30.0, page.bottom() - 18.0),
                                        egui::Align2::LEFT_TOP,
                                        &format!("{} · page 1", self.workshops.word_footer),
                                        FontId::new(7.0, FontFamily::Proportional),
                                        Color32::from_rgb(168, 174, 185),
                                    );
                                });
                        } else {
                            let resp = ui.add(
                                egui::TextEdit::multiline(&mut self.workshops.word_text)
                                    .desired_width(ui.available_width())
                                    .desired_rows(26)
                                    .font(FontId::new(12.0, FontFamily::Proportional))
                                    .margin(egui::Margin::same(18))
                                    .frame(false),
                            );
                            if resp.changed() {
                                self.workshops.dirty = true;
                            }
                        }
                    });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label(ui_text(
                        &format!(
                            "{} mots · {} paragraphes · DOCX, PDF",
                            self.workshops.word_text.split_whitespace().count(),
                            self.workshops.word_text.lines().count()
                        ),
                        9.0,
                        p.faint,
                    ));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("Champs de fusion", 9.0, p.accent))
                                    .frame(false),
                            )
                            .clicked()
                        {
                            self.workshops.word_text.push_str("{{client}}");
                            self.workshops.dirty = true;
                        }
                        ui.label(ui_text(
                            "Champs : {{client}}, {{dossier}}, {{date}}",
                            8.9,
                            p.faint,
                        ));
                    });
                });
            });
    }

    // ---------------------------------------------------------------------
    // Gridcraft
    // ---------------------------------------------------------------------

    fn grid_workshop(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(bold("Gridcraft", 11.5, p.text));
                    ui.separator();
                    ui.label(ui_text("Cellule", 9.0, p.faint));
                    let mut reference = self.workshops.selected_cell.clone();
                    ui.add(
                        egui::TextEdit::singleline(&mut reference)
                            .desired_width(50.0)
                            .font(FontId::new(9.5, FontFamily::Monospace)),
                    );
                    self.workshops.selected_cell = reference;
                    ui.label(ui_text("=", 11.0, p.faint));
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut self.workshops.formula_bar)
                            .desired_width(ui.available_width() - 240.0)
                            .font(FontId::new(10.0, FontFamily::Monospace))
                            .margin(egui::Margin::symmetric(7, 5)),
                    );
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        let sheet_idx = self.workshops.active_sheet;
                        let cell = self.workshops.selected_cell.clone();
                        if let Some(sheet) = self.workshops.sheets.get_mut(sheet_idx) {
                            sheet.cells.insert(cell, self.workshops.formula_bar.clone());
                        }
                        self.workshops.dirty = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("+ Feuille", 9.2, p.accent)).frame(false),
                            )
                            .clicked()
                        {
                            let name = format!("Feuille {}", self.workshops.sheets.len() + 1);
                            self.workshops.sheets.push(Sheet {
                                name,
                                cells: BTreeMap::new(),
                            });
                            self.workshops.active_sheet = self.workshops.sheets.len() - 1;
                            self.workshops.dirty = true;
                        }
                    });
                });
                ui.add_space(5.0);
                let sheet_idx = self.workshops.active_sheet;
                let rows = 13;
                let cols = 8;
                let width = ui.available_width();
                let row_header = 30.0;
                let cell_w = ((width - row_header) / cols as f32).floor();
                let cell_h = 25.0;
                ui.horizontal(|ui| {
                    let (r, _) = ui
                        .allocate_exact_size(egui::vec2(row_header, cell_h), egui::Sense::hover());
                    ui.painter().rect_filled(r, 0.0, p.surface_alt);
                    for c in 0..cols {
                        let (rect, _) = ui
                            .allocate_exact_size(egui::vec2(cell_w, cell_h), egui::Sense::hover());
                        ui.painter().rect_filled(rect, 0.0, p.surface_alt);
                        ui.painter().rect_stroke(
                            rect,
                            0.0,
                            Stroke::new(1.0_f32, p.border),
                            egui::StrokeKind::Inside,
                        );
                        ui.painter().text(
                            rect.center(),
                            egui::Align2::CENTER_CENTER,
                            column_name(c),
                            FontId::new(8.5, FontFamily::Name(Arc::from(FONT_BOLD))),
                            p.faint,
                        );
                    }
                });
                let mut clicked_cell: Option<String> = None;
                for row in 1..=rows {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(
                            egui::vec2(row_header, cell_h),
                            egui::Sense::hover(),
                        );
                        ui.painter().rect_filled(r, 0.0, p.surface_alt);
                        ui.painter().rect_stroke(
                            r,
                            0.0,
                            Stroke::new(1.0_f32, p.border),
                            egui::StrokeKind::Inside,
                        );
                        ui.painter().text(
                            r.center(),
                            egui::Align2::CENTER_CENTER,
                            row.to_string(),
                            FontId::new(8.3, FontFamily::Proportional),
                            p.faint,
                        );
                        for c in 0..cols {
                            let reference = format!("{}{}", column_name(c), row);
                            let selected = self.workshops.selected_cell == reference;
                            let (rect, resp) = ui.allocate_exact_size(
                                egui::vec2(cell_w, cell_h),
                                egui::Sense::click(),
                            );
                            let fill = if selected {
                                p.accent_soft
                            } else if resp.hovered() {
                                p.surface_alt
                            } else {
                                p.surface
                            };
                            ui.painter().rect_filled(rect, 0.0, fill);
                            ui.painter().rect_stroke(
                                rect,
                                0.0,
                                Stroke::new(
                                    if selected { 1.2 } else { 0.7 },
                                    if selected { p.accent } else { p.border },
                                ),
                                egui::StrokeKind::Inside,
                            );
                            let display = self.workshops.cell_display(sheet_idx, &reference);
                            let is_number = display.parse::<f64>().is_ok();
                            let fg = if display.starts_with('#') {
                                p.danger
                            } else if is_number {
                                p.text
                            } else {
                                p.muted
                            };
                            ui.painter().text(
                                if is_number {
                                    egui::pos2(rect.right() - 5.0, rect.center().y)
                                } else {
                                    egui::pos2(rect.left() + 5.0, rect.center().y)
                                },
                                if is_number {
                                    egui::Align2::RIGHT_CENTER
                                } else {
                                    egui::Align2::LEFT_CENTER
                                },
                                truncate(&display, (cell_w / 6.3) as usize),
                                FontId::new(8.9, FontFamily::Proportional),
                                fg,
                            );
                            if resp.clicked() {
                                clicked_cell = Some(reference.clone());
                            }
                        }
                    });
                }
                if let Some(cell) = clicked_cell {
                    self.workshops.selected_cell = cell;
                    self.workshops.formula_bar = self
                        .workshops
                        .raw_cell(sheet_idx, &self.workshops.selected_cell);
                }
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    let mut switch = None;
                    for (i, sheet) in self.workshops.sheets.iter().enumerate() {
                        let active = i == sheet_idx;
                        if ui
                            .add(
                                egui::Button::new(ui_text(
                                    &sheet.name,
                                    9.5,
                                    if active { p.lavender_text } else { p.muted },
                                ))
                                .fill(if active { p.lavender } else { p.surface_alt })
                                .stroke(Stroke::new(1.0_f32, p.border))
                                .corner_radius(egui::CornerRadius::same(7)),
                            )
                            .clicked()
                        {
                            switch = Some(i);
                        }
                    }
                    if let Some(i) = switch {
                        self.workshops.active_sheet = i;
                        self.workshops.formula_bar =
                            self.workshops.raw_cell(i, &self.workshops.selected_cell);
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(ui_text(
                            "Les formules sont évaluées localement. Aucune macro n’est exécutée.",
                            8.6,
                            p.faint,
                        ));
                    });
                });
            });
    }

    // ---------------------------------------------------------------------
    // Deckcraft
    // ---------------------------------------------------------------------

    fn deck_workshop(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Deckcraft", 11.5, p.text));
                    ui.separator();
                    if ui
                        .add(
                            egui::Button::new(ui_text("+ Diapositive", 9.4, p.accent)).frame(false),
                        )
                        .clicked()
                    {
                        self.workshops.slides.push(Slide {
                            title: "Nouvelle diapositive".into(),
                            body: "Point clé".into(),
                            notes: String::new(),
                            theme: self.workshops.slides.len() % 4,
                        });
                        self.workshops.active_slide = self.workshops.slides.len() - 1;
                        self.workshops.dirty = true;
                    }
                    if ui
                        .add(egui::Button::new(ui_text("Dupliquer", 9.4, p.muted)).frame(false))
                        .clicked()
                    {
                        if let Some(slide) = self
                            .workshops
                            .slides
                            .get(self.workshops.active_slide)
                            .cloned()
                        {
                            self.workshops
                                .slides
                                .insert(self.workshops.active_slide + 1, slide);
                            self.workshops.active_slide += 1;
                            self.workshops.dirty = true;
                        }
                    }
                    if ui
                        .add(egui::Button::new(ui_text("Supprimer", 9.4, p.danger)).frame(false))
                        .clicked()
                        && self.workshops.slides.len() > 1
                    {
                        self.workshops.slides.remove(self.workshops.active_slide);
                        self.workshops.active_slide = self
                            .workshops
                            .active_slide
                            .min(self.workshops.slides.len() - 1);
                        self.workshops.dirty = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if secondary_button(ui, &p, "Diaporama").clicked() {
                            self.workshops.slideshow = true;
                        }
                        ui.label(ui_text(
                            &format!("{} diapositives", self.workshops.slides.len()),
                            9.0,
                            p.faint,
                        ));
                    });
                });
                ui.add_space(7.0);
                ui.horizontal_top(|ui| {
                    ui.allocate_ui_with_layout(
                        egui::vec2(118.0, 10.0),
                        Layout::top_down(Align::Min),
                        |ui| {
                            for (i, slide) in self.workshops.slides.iter().enumerate() {
                                let active = i == self.workshops.active_slide;
                                let resp = ui.add(
                                    egui::Button::new(
                                        RichText::new(format!(
                                            "{}\n{}",
                                            i + 1,
                                            truncate(&slide.title, 16)
                                        ))
                                        .font(FontId::new(8.0, FontFamily::Proportional))
                                        .color(if active { p.lavender_text } else { p.muted }),
                                    )
                                    .fill(if active { p.lavender } else { p.surface_alt })
                                    .stroke(Stroke::new(1.0_f32, p.border))
                                    .corner_radius(egui::CornerRadius::same(8))
                                    .min_size(egui::vec2(112.0, 48.0)),
                                );
                                if resp.clicked() {
                                    self.workshops.active_slide = i;
                                }
                            }
                        },
                    );
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        if let Some(slide) = self
                            .workshops
                            .slides
                            .get(self.workshops.active_slide)
                            .cloned()
                        {
                            let canvas_w = ui.available_width();
                            let canvas_h = canvas_w * 0.5625;
                            let (rect, _) = ui.allocate_exact_size(
                                egui::vec2(canvas_w, canvas_h.min(330.0)),
                                egui::Sense::hover(),
                            );
                            draw_slide(ui, &p, rect, &slide);
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                ui.label(ui_text("Titre", 9.0, p.faint));
                                let mut title = slide.title.clone();
                                if ui
                                    .add(
                                        egui::TextEdit::singleline(&mut title)
                                            .desired_width(ui.available_width())
                                            .margin(egui::Margin::symmetric(7, 5)),
                                    )
                                    .changed()
                                {
                                    if let Some(s) =
                                        self.workshops.slides.get_mut(self.workshops.active_slide)
                                    {
                                        s.title = title;
                                    }
                                    self.workshops.dirty = true;
                                }
                            });
                            ui.horizontal_top(|ui| {
                                ui.vertical(|ui| {
                                    ui.set_width(ui.available_width() * 0.56);
                                    ui.label(ui_text("Contenu · une puce par ligne", 9.0, p.faint));
                                    let mut body = slide.body.clone();
                                    if ui
                                        .add(
                                            egui::TextEdit::multiline(&mut body)
                                                .desired_rows(4)
                                                .desired_width(ui.available_width())
                                                .margin(egui::Margin::symmetric(7, 5)),
                                        )
                                        .changed()
                                    {
                                        if let Some(s) = self
                                            .workshops
                                            .slides
                                            .get_mut(self.workshops.active_slide)
                                        {
                                            s.body = body;
                                        }
                                        self.workshops.dirty = true;
                                    }
                                });
                                ui.add_space(6.0);
                                ui.vertical(|ui| {
                                    ui.label(ui_text("Notes du présentateur", 9.0, p.faint));
                                    let mut notes = slide.notes.clone();
                                    if ui
                                        .add(
                                            egui::TextEdit::multiline(&mut notes)
                                                .desired_rows(4)
                                                .desired_width(ui.available_width())
                                                .margin(egui::Margin::symmetric(7, 5)),
                                        )
                                        .changed()
                                    {
                                        if let Some(s) = self
                                            .workshops
                                            .slides
                                            .get_mut(self.workshops.active_slide)
                                        {
                                            s.notes = notes;
                                        }
                                        self.workshops.dirty = true;
                                    }
                                });
                            });
                            ui.horizontal(|ui| {
                                ui.label(ui_text("Thème", 9.0, p.faint));
                                for i in 0..4 {
                                    let selected = slide.theme == i;
                                    if ui
                                        .add(
                                            egui::Button::new(ui_text(
                                                &format!("{}", i + 1),
                                                9.0,
                                                if selected { p.lavender_text } else { p.muted },
                                            ))
                                            .fill(if selected { p.lavender } else { p.surface_alt })
                                            .stroke(Stroke::new(1.0_f32, p.border))
                                            .corner_radius(egui::CornerRadius::same(6)),
                                        )
                                        .clicked()
                                    {
                                        if let Some(s) = self
                                            .workshops
                                            .slides
                                            .get_mut(self.workshops.active_slide)
                                        {
                                            s.theme = i;
                                        }
                                        self.workshops.dirty = true;
                                    }
                                }
                            });
                        }
                    });
                });
            });
    }

    fn slideshow_view(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let dark = Color32::from_rgb(17, 18, 30);
        let rect = ui.available_rect_before_wrap();
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(14), dark);
        let slide = self
            .workshops
            .slides
            .get(self.workshops.active_slide)
            .cloned();
        if let Some(slide) = slide {
            let max_w = rect.width() - 80.0;
            let max_h = rect.height() - 110.0;
            let w = max_w.min(max_h * 16.0 / 9.0);
            let h = w * 9.0 / 16.0;
            let canvas = egui::Rect::from_center_size(
                rect.center() - egui::vec2(0.0, 18.0),
                egui::vec2(w, h),
            );
            draw_slide(ui, &p, canvas, &slide);
            ui.painter().text(
                egui::pos2(rect.center().x, rect.bottom() - 58.0),
                egui::Align2::CENTER_CENTER,
                &format!(
                    "{}  ·  {} / {}",
                    slide.title,
                    self.workshops.active_slide + 1,
                    self.workshops.slides.len()
                ),
                FontId::new(10.0, FontFamily::Proportional),
                Color32::from_rgb(214, 211, 230),
            );
            let mut close = false;
            ui.horizontal(|ui| {
                ui.add_space(30.0);
                if secondary_button(ui, &p, "×  Quitter").clicked() {
                    close = true;
                }
                if secondary_button(ui, &p, "◀  Précédent").clicked() {
                    self.workshops.active_slide = self.workshops.active_slide.saturating_sub(1);
                }
                if secondary_button(ui, &p, "Suivant  ▶").clicked() {
                    self.workshops.active_slide = (self.workshops.active_slide + 1)
                        .min(self.workshops.slides.len().saturating_sub(1));
                }
                if let Some(note) = &self
                    .workshops
                    .slides
                    .get(self.workshops.active_slide)
                    .map(|s| s.notes.clone())
                {
                    if !note.trim().is_empty() {
                        ui.label(ui_text(
                            &format!("Notes : {}", truncate(note, 100)),
                            9.0,
                            Color32::from_rgb(178, 176, 196),
                        ));
                    }
                }
            });
            if close {
                self.workshops.slideshow = false;
            }
        } else {
            self.workshops.slideshow = false;
        }
    }

    // ---------------------------------------------------------------------
    // PDFCraft
    // ---------------------------------------------------------------------

    fn pdf_workshop(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(bold("PDFCraft", 11.5, p.text));
                    ui.separator();
                    if ui
                        .add(egui::Button::new(ui_text("◧  Faire pivoter", 9.4, p.muted)).frame(false))
                        .clicked()
                    {
                        if let Some(page) = self.workshops.pdf_pages.get_mut(self.workshops.active_pdf) {
                            page.rotation = (page.rotation + 90) % 360;
                        }
                        self.workshops.dirty = true;
                    }
                    if ui
                        .add(egui::Button::new(ui_text("+  Sélectionner", 9.4, p.muted)).frame(false))
                        .clicked()
                    {
                        if let Some(page) = self.workshops.pdf_pages.get_mut(self.workshops.active_pdf) {
                            page.selected = !page.selected;
                        }
                    }
                    if ui
                        .add(egui::Button::new(ui_text("⧉  Assembler la sélection", 9.4, p.accent)).frame(false))
                        .clicked()
                    {
                        self.assemble_pdf_selection();
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(ui_text(
                            "Original non modifié · produire une nouvelle version",
                            8.8,
                            p.faint,
                        ));
                    });
                });
                ui.add_space(6.0);
                // Page strip
                egui::ScrollArea::horizontal()
                    .id_salt("pdf-pages")
                    .max_height(80.0)
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            for (i, page) in self.workshops.pdf_pages.iter().enumerate() {
                                let active = i == self.workshops.active_pdf;
                                let resp = ui.add(
                                    egui::Button::new(
                                        RichText::new(format!(
                                            "{}\n{}\n{}",
                                            page.source_page,
                                            if page.selected { "sélectionnée" } else { "page" },
                                            if page.rotation != 0 {
                                                format!("{}°", page.rotation)
                                            } else {
                                                String::new()
                                            }
                                        ))
                                        .font(FontId::new(8.3, FontFamily::Proportional))
                                        .color(if active { p.lavender_text } else { p.muted }),
                                    )
                                    .fill(if active { p.lavender } else { p.surface_alt })
                                    .stroke(Stroke::new(1.0_f32, p.border))
                                    .corner_radius(egui::CornerRadius::same(8))
                                    .min_size(egui::vec2(78.0, 60.0)),
                                );
                                if resp.clicked() {
                                    self.workshops.active_pdf = i;
                                }
                            }
                            if self.workshops.pdf_pages.is_empty() {
                                ui.label(ui_text("Aucune page. Les pages sont créées à l’ouverture d’un PDF.", 9.0, p.faint));
                            }
                        });
                    });
                ui.add_space(6.0);
                if let Some(page) = self.workshops.pdf_pages.get(self.workshops.active_pdf).cloned() {
                    let available = ui.available_width();
                    let page_w = (available * 0.56).min(430.0);
                    let page_h = page_w * 1.35;
                    ui.horizontal_top(|ui| {
                        let (rect, _) = ui.allocate_exact_size(
                            egui::vec2(page_w, page_h),
                            egui::Sense::hover(),
                        );
                        ui.painter().rect_filled(rect, egui::CornerRadius::same(4), Color32::WHITE);
                        ui.painter().rect_stroke(
                            rect,
                            egui::CornerRadius::same(4),
                            Stroke::new(1.0_f32, Color32::from_rgb(219, 227, 238)),
                            egui::StrokeKind::Inside,
                        );
                        let mut y = rect.top() + 26.0;
                        ui.painter().text(
                            egui::pos2(rect.left() + 26.0, y),
                            egui::Align2::LEFT_TOP,
                            &page.label,
                            FontId::new(12.0, FontFamily::Name(Arc::from(FONT_BOLD))),
                            Color32::from_rgb(29, 40, 65),
                        );
                        y += 30.0;
                        for line in page.lines.iter().take(14) {
                            ui.painter().text(
                                egui::pos2(rect.left() + 26.0, y),
                                egui::Align2::LEFT_TOP,
                                truncate(line, 52),
                                FontId::new(8.5, FontFamily::Proportional),
                                Color32::from_rgb(80, 91, 110),
                            );
                            y += 17.0;
                        }
                        if !page.annotation.trim().is_empty() {
                            ui.painter().rect_filled(
                                egui::Rect::from_min_size(
                                    egui::pos2(rect.left() + 20.0, rect.bottom() - 50.0),
                                    egui::vec2(rect.width() - 40.0, 30.0),
                                ),
                                egui::CornerRadius::same(3),
                                Color32::from_rgb(255, 247, 216),
                            );
                            ui.painter().text(
                                egui::pos2(rect.left() + 26.0, rect.bottom() - 40.0),
                                egui::Align2::LEFT_TOP,
                                truncate(&page.annotation, 70),
                                FontId::new(7.8, FontFamily::Proportional),
                                Color32::from_rgb(133, 102, 37),
                            );
                        }
                        ui.painter().text(
                            egui::pos2(rect.center().x, rect.bottom() - 13.0),
                            egui::Align2::CENTER_BOTTOM,
                            format!("{} / {}", page.source_page, self.workshops.pdf_pages.len()),
                            FontId::new(7.5, FontFamily::Proportional),
                            Color32::from_rgb(160, 166, 177),
                        );
                        ui.add_space(12.0);
                        ui.vertical(|ui| {
                            ui.label(bold("Outils", 11.0, p.text));
                            ui.label(ui_text("Séparer après la page", 9.0, p.faint));
                            ui.add(egui::DragValue::new(&mut self.workshops.pdf_split_after).range(1..=self.workshops.pdf_pages.len().max(1) as u32));
                            if secondary_button(ui, &p, "Séparer le PDF").clicked() {
                                self.split_pdf_document();
                            }
                            ui.add_space(6.0);
                            ui.label(ui_text("Annotation (non caviardage)", 9.0, p.faint));
                            ui.add(
                                egui::TextEdit::multiline(&mut self.workshops.pdf_note)
                                    .desired_rows(3)
                                    .desired_width(ui.available_width())
                                    .margin(egui::Margin::symmetric(7, 5)),
                            );
                            if secondary_button(ui, &p, "Ajouter l’annotation").clicked() {
                                if !self.workshops.pdf_note.trim().is_empty() {
                                    if let Some(target) = self.workshops.pdf_pages.get_mut(self.workshops.active_pdf) {
                                        target.annotation = self.workshops.pdf_note.clone();
                                    }
                                    self.workshops.pdf_note.clear();
                                    self.workshops.dirty = true;
                                    self.toast(
                                        "Annotation ajoutée",
                                        "Un surlignage n’est pas un caviardage : le texte reste lisible.",
                                        true,
                                    );
                                }
                            }
                            ui.add_space(7.0);
                            ui.label(ui_text("Assemblage", 9.0, p.faint));
                            ui.label(ui_text(
                                "Sélectionnez des pages puis assemblez-les. Le nouvel assemblage est une copie dérivée signalée.",
                                8.7,
                                p.muted,
                            ));
                            ui.checkbox(&mut self.workshops.pdf_show_original, "Conserver l’original visible");
                            if secondary_button(ui, &p, "Nouveau PDF assemblé").clicked() {
                                self.assemble_pdf_selection();
                            }
                        });
                    });
                }
            });
    }

    // ---------------------------------------------------------------------
    // Actions
    // ---------------------------------------------------------------------

    fn workshop_text_content(&self) -> String {
        match self.workshops.active {
            0 => self.workshops.word_text.clone(),
            1 => self
                .workshops
                .sheets
                .iter()
                .flat_map(|s| {
                    let mut cells: Vec<String> = s.cells.values().cloned().collect();
                    cells.sort();
                    cells
                })
                .collect::<Vec<_>>()
                .join(" "),
            2 => self
                .workshops
                .slides
                .iter()
                .map(|s| format!("{} {}", s.title, s.body))
                .collect::<Vec<_>>()
                .join(" "),
            _ => self
                .workshops
                .pdf_pages
                .iter()
                .flat_map(|p| p.lines.iter().cloned())
                .collect::<Vec<_>>()
                .join(" "),
        }
    }

    pub fn save_workshop_version(&mut self) {
        let bytes = match self.workshops.generated_bytes() {
            Ok(b) => b,
            Err(err) => {
                self.workshops.error = Some(err.clone());
                self.toast("Enregistrement impossible", &err, false);
                return;
            }
        };
        let (ext, _mime) = self.workshops.ext_and_mime();
        let safe_title = self
            .workshops
            .title
            .chars()
            .map(|c| if c.is_alphanumeric() { c } else { '-' })
            .collect::<String>()
            .trim_matches('-')
            .to_string();
        let filename = format!("{safe_title}.{ext}");
        let temp = match office::write_temp(&filename, &bytes) {
            Ok(path) => path,
            Err(err) => {
                self.toast("Fichier temporaire impossible", &err, false);
                return;
            }
        };
        if let Some(doc_id) = self.workshops.source_doc.clone() {
            let current_count = self.doc(&doc_id).map(|d| d.versions.len()).unwrap_or(0);
            if current_count != self.workshops.loaded_version_count {
                self.toast(
                    "Conflit de versions",
                    "Une autre version a été enregistrée pendant votre travail. Aucun écrasement. Rouvrez la pièce pour arbitrer.",
                    false,
                );
                self.workshops.error =
                    Some("Conflit : nouvelle version détectée. Aucune écriture effectuée.".into());
                let _ = crate::platform_fs::remove_file(&temp);
                return;
            }
            let tree = self.data.settings.tree_levels.clone();
            let Some(doc) = self.doc(&doc_id).cloned() else {
                return;
            };
            match self.store.import_file(&temp, &doc, &tree) {
                Ok(ingested) => {
                    let number = doc.versions.len() as u32 + 1;
                    let version = ingested.into_version(
                        format!("ver-{}-{}", &doc.id[4..], number),
                        number,
                        &self.user().name,
                    );
                    if let Some(target) = self.doc_mut(&doc_id) {
                        target.versions.push(version);
                        target.status = DocStatus::AValider;
                        target.updated_at = now_iso();
                        self.workshops.loaded_version_count = target.versions.len();
                    }
                    self.audit(
                        "Version depuis un atelier",
                        &format!(
                            "{} · version {number} générée en {} et soumise à validation.",
                            doc.title,
                            self.workshops.current_kind()
                        ),
                        "Normal",
                    );
                    self.save();
                    self.workshops.dirty = false;
                    self.workshops.last_save_note = format!("Version {number} enregistrée");
                    self.toast(
                        "Version enregistrée",
                        "Le brouillon est devenu une version immuable. La validation reste distincte.",
                        true,
                    );
                }
                Err(err) => {
                    self.workshops.error = Some(err.clone());
                    self.toast("Enregistrement refusé", &err, false);
                }
            }
        } else {
            let doc_id = format!("doc-{}", &uuid::Uuid::new_v4().to_string()[..12]);
            let mut doc = Document {
                id: doc_id.clone(),
                tenant_id: self.current_tenant.clone(),
                title: self.workshops.title.clone(),
                doc_type: self.workshops.doc_type.clone(),
                status: DocStatus::AClasser,
                confidentiality: self.workshops.confidentiality,
                space: "Commercial".into(),
                client_code: String::new(),
                client_name: self.workshops.client.clone(),
                folder_id: if self.workshops.folder.trim().is_empty() {
                    "À classer".into()
                } else {
                    self.workshops.folder.clone()
                },
                contract_ref: String::new(),
                product_ref: String::new(),
                invoice_ref: String::new(),
                activity: String::new(),
                exercise: Local::now().year(),
                year: Local::now().year(),
                month: Local::now().month(),
                doc_date: Local::now().format("%Y-%m-%d").to_string(),
                received_at: now_iso(),
                deadline: None,
                owner: self.user().name.clone(),
                keywords: self.workshops.keywords.clone(),
                summary: format!(
                    "Créé dans {} et enregistré comme brouillon puis version GED.",
                    self.workshops.current_kind()
                ),
                extracted_text: self.workshop_text_content(),
                versions: Vec::new(),
                links: Vec::new(),
                shares: Vec::new(),
                replaced_by: None,
                validated_version: None,
                ocr_state: if ext == "pdf" {
                    OcrState::EnAttente
                } else {
                    OcrState::NonApplicable
                },
                provenance: "Créé dans un atelier GED&ON".into(),
                source_path: String::new(),
                allowed_user_ids: Vec::new(),
                pages: if ext == "pdf" {
                    self.workshops.pdf_pages.len() as u32
                } else {
                    1
                },
                created_at: now_iso(),
                updated_at: now_iso(),
            };
            let tree = self.data.settings.tree_levels.clone();
            match self.store.import_file(&temp, &doc, &tree) {
                Ok(ingested) => {
                    let version = ingested.into_version(
                        format!("ver-{}-1", &doc_id[4..]),
                        1,
                        &self.user().name,
                    );
                    doc.versions.push(version);
                    self.data.documents.push(doc);
                    self.audit(
                        "Création dans un atelier",
                        &format!(
                            "{} · {} version 1 créée et laissée dans À classer.",
                            self.workshops.title,
                            self.workshops.current_kind()
                        ),
                        "Normal",
                    );
                    self.save();
                    self.workshops.source_doc = Some(doc_id.clone());
                    self.workshops.loaded_version_count = 1;
                    self.workshops.dirty = false;
                    self.workshops.last_save_note = "Version 1 enregistrée".into();
                    self.open_doc(&doc_id);
                    self.toast(
                        "Pièce créée",
                        "La version 1 est enregistrée. La fiche reste dans À classer jusqu’à validation.",
                        true,
                    );
                }
                Err(err) => {
                    self.workshops.error = Some(err.clone());
                    self.toast("Création impossible", &err, false);
                }
            }
        }
        let _ = crate::platform_fs::remove_file(temp);
    }

    fn download_generated(&mut self, bytes: &[u8], ext: &str, label: &str) {
        let safe = self
            .workshops
            .title
            .chars()
            .map(|c| if c.is_alphanumeric() { c } else { '-' })
            .collect::<String>();
        let name = format!("{}-{}.{}", safe.trim_matches('-'), label, ext);
        #[cfg(target_arch = "wasm32")]
        crate::browser::download_bytes(&name, bytes);
        #[cfg(not(target_arch = "wasm32"))]
        {
        let downloads = std::env::var("USERPROFILE")
            .ok()
            .map(|h| PathBuf::from(h).join("Downloads"))
            .or_else(|| {
                std::env::var("HOME")
                    .ok()
                    .map(|h| PathBuf::from(h).join("Downloads"))
            })
            .unwrap_or_else(|| self.store.base.clone());
        let _ = crate::platform_fs::create_dir_all(&downloads);
        let path = downloads.join(name);
        match crate::platform_fs::write(&path, bytes) {
            Ok(_) => self.toast(
                "Export terminé",
                &format!("Copie explicite enregistrée : {}", path.display()),
                true,
            ),
            Err(err) => self.toast("Export impossible", &err.to_string(), false),
        }
        }
    }

    pub fn export_workshop_native(&mut self) {
        match self.workshops.generated_bytes() {
            Ok(bytes) => {
                let (ext, _) = self.workshops.ext_and_mime();
                self.download_generated(&bytes, ext, "export");
            }
            Err(err) => self.toast("Export impossible", &err, false),
        }
    }

    pub fn export_workshop_pdf(&mut self) {
        let bytes = office::pdf_bytes(
            &self.workshops.title,
            &[self
                .workshops
                .word_text
                .lines()
                .map(|l| l.to_string())
                .collect()],
        );
        self.download_generated(&bytes, "pdf", "export");
    }

    pub fn export_slides_pdf(&mut self) {
        let pages: Vec<Vec<String>> = self
            .workshops
            .slides
            .iter()
            .map(|s| {
                let mut lines = vec![s.title.clone(), String::new()];
                lines.extend(s.body.lines().map(|l| l.to_string()));
                if !s.notes.trim().is_empty() {
                    lines.push(String::new());
                    lines.push(format!("Notes : {}", s.notes));
                }
                lines
            })
            .collect();
        let bytes = office::pdf_bytes(&self.workshops.title, &pages);
        self.download_generated(&bytes, "pdf", "presentation");
    }

    pub fn export_workshop_csv(&mut self) {
        let sheet = self.workshops.sheets.get(self.workshops.active_sheet);
        let Some(sheet) = sheet else { return };
        let mut cells: Vec<(&String, &String)> = sheet.cells.iter().collect();
        cells.sort_by(|a, b| {
            let row = |r: &str| {
                r.chars()
                    .filter(|c| c.is_ascii_digit())
                    .collect::<String>()
                    .parse::<u32>()
                    .unwrap_or(0)
            };
            (row(a.0), a.0.as_str()).cmp(&(row(b.0), b.0.as_str()))
        });
        let mut body = String::from("Cellule;Valeur\n");
        for (reference, _) in cells {
            let display = self
                .workshops
                .cell_display(self.workshops.active_sheet, reference);
            body.push_str(&format!("{};{}\n", reference, display.replace(';', ",")));
        }
        self.download_generated(body.as_bytes(), "csv", "classeur");
    }

    pub fn split_pdf_document(&mut self) {
        let split = self.workshops.pdf_split_after as usize;
        if split == 0 || split >= self.workshops.pdf_pages.len() {
            self.toast(
                "Séparation impossible",
                "La coupure doit laisser au moins une page de chaque côté.",
                false,
            );
            return;
        }
        let pages_a: Vec<Vec<String>> = self.workshops.pdf_pages[..split]
            .iter()
            .map(|p| p.lines.clone())
            .collect();
        let pages_b: Vec<Vec<String>> = self.workshops.pdf_pages[split..]
            .iter()
            .map(|p| p.lines.clone())
            .collect();
        let base_title = self.workshops.title.clone();
        let bytes_a = office::pdf_bytes(&format!("{base_title} — partie 1"), &pages_a);
        let bytes_b = office::pdf_bytes(&format!("{base_title} — partie 2"), &pages_b);
        let one = self.create_derived_pdf(
            &format!("{base_title} — pages 1 à {split}"),
            &bytes_a,
            "Séparation · partie 1",
            Some((1, split as u32)),
        );
        let two = self.create_derived_pdf(
            &format!(
                "{base_title} — pages {} à {}",
                split + 1,
                self.workshops.pdf_pages.len()
            ),
            &bytes_b,
            "Séparation · partie 2",
            Some((split as u32 + 1, self.workshops.pdf_pages.len() as u32)),
        );
        match (one, two) {
            (Ok(_), Ok(_)) => {
                self.toast(
                    "Séparation créée",
                    "Deux nouveaux PDF dérivés sont enregistrés. L’original reste intact et sa visibilité n’a pas changé.",
                    true,
                );
            }
            (Err(err), _) | (_, Err(err)) => self.toast("Séparation impossible", &err, false),
        }
    }

    pub fn assemble_pdf_selection(&mut self) {
        let selected: Vec<PdfPage> = self
            .workshops
            .pdf_pages
            .iter()
            .filter(|p| p.selected)
            .cloned()
            .collect();
        let pages: Vec<PdfPage> = if selected.is_empty() {
            self.workshops.pdf_pages.clone()
        } else {
            selected
        };
        if pages.is_empty() {
            self.toast(
                "Aucune page",
                "Ouvrez un PDF ou sélectionnez des pages.",
                false,
            );
            return;
        }
        let lines: Vec<Vec<String>> = pages
            .iter()
            .map(|p| {
                let mut l = p.lines.clone();
                if !p.annotation.trim().is_empty() {
                    l.push(format!("Annotation : {}", p.annotation));
                }
                l
            })
            .collect();
        let title = format!("{} — assemblage", self.workshops.title);
        let bytes = office::pdf_bytes(&title, &lines);
        match self.create_derived_pdf(&title, &bytes, "Assemblage PDF", None) {
            Ok(_) => self.toast(
                "Assemblage créé",
                "Une copie dérivée signalée a été enregistrée. Aucun original n’a été altéré.",
                true,
            ),
            Err(err) => self.toast("Assemblage impossible", &err, false),
        }
    }

    fn create_derived_pdf(
        &mut self,
        title: &str,
        bytes: &[u8],
        role: &str,
        range: Option<(u32, u32)>,
    ) -> Result<String, String> {
        let doc_id = format!("doc-{}", &uuid::Uuid::new_v4().to_string()[..12]);
        let filename = format!(
            "{}.pdf",
            title
                .chars()
                .map(|c| if c.is_alphanumeric() { c } else { '-' })
                .collect::<String>()
                .trim_matches('-')
        );
        let temp = office::write_temp(&filename, bytes)?;
        let mut doc = Document {
            id: doc_id.clone(),
            tenant_id: self.current_tenant.clone(),
            title: title.to_string(),
            doc_type: "PDF dérivé".into(),
            status: DocStatus::AClasser,
            confidentiality: self.workshops.confidentiality,
            space: "Commercial".into(),
            client_code: String::new(),
            client_name: self.workshops.client.clone(),
            folder_id: if self.workshops.folder.trim().is_empty() {
                "À classer".into()
            } else {
                self.workshops.folder.clone()
            },
            contract_ref: String::new(),
            product_ref: String::new(),
            invoice_ref: String::new(),
            activity: String::new(),
            exercise: Local::now().year(),
            year: Local::now().year(),
            month: Local::now().month(),
            doc_date: Local::now().format("%Y-%m-%d").to_string(),
            received_at: now_iso(),
            deadline: None,
            owner: self.user().name.clone(),
            keywords: self.workshops.keywords.clone(),
            summary: format!(
                "{role}{} généré dans PDFCraft depuis une copie autorisée. L’original n’est pas altéré.",
                range
                    .map(|(a, b)| format!(" · pages {a} à {b}"))
                    .unwrap_or_default()
            ),
            extracted_text: self
                .workshops
                .pdf_pages
                .iter()
                .flat_map(|p| p.lines.iter().cloned())
                .collect::<Vec<_>>()
                .join(" "),
            versions: Vec::new(),
            links: Vec::new(),
            shares: Vec::new(),
            replaced_by: None,
            validated_version: None,
            ocr_state: OcrState::EnAttente,
            provenance: "PDFCraft · copie dérivée".into(),
            source_path: String::new(),
            allowed_user_ids: Vec::new(),
            pages: range.map(|(a, b)| b - a + 1).unwrap_or(1),
            created_at: now_iso(),
            updated_at: now_iso(),
        };
        if let Some(src) = &self.workshops.source_doc {
            doc.links.push(BusinessLink {
                id: format!("lnk-{}", &uuid::Uuid::new_v4().to_string()[..8]),
                module: "GED&ON Plus".into(),
                entity_type: "document".into(),
                entity_id: src.clone(),
                label: "Document source".into(),
                role: "Provenance".into(),
                version_id: self
                    .doc(src)
                    .and_then(|d| d.latest_version())
                    .map(|v| v.id.clone()),
            });
        }
        let tree = self.data.settings.tree_levels.clone();
        let ingested = self.store.import_file(&temp, &doc, &tree)?;
        let version =
            ingested.into_version(format!("ver-{}-1", &doc_id[4..]), 1, &self.user().name);
        doc.versions.push(version);
        self.data.documents.push(doc);
        self.audit("PDF dérivé", &format!("{title} · {role}"), "Normal");
        self.save();
        let _ = crate::platform_fs::remove_file(temp);
        Ok(doc_id)
    }
}

// ---------------------------------------------------------------------------
// Grid evaluation and drawing
// ---------------------------------------------------------------------------

impl Workshops {
    pub fn raw_cell(&self, sheet: usize, reference: &str) -> String {
        self.sheets
            .get(sheet)
            .and_then(|s| s.cells.get(reference))
            .cloned()
            .unwrap_or_default()
    }

    pub fn cell_display(&self, sheet: usize, reference: &str) -> String {
        let raw = self.raw_cell(sheet, reference);
        if raw.trim_start().starts_with('=') {
            let mut visiting = HashSet::new();
            match self.eval_formula(sheet, &raw, &mut visiting) {
                Ok(value) => format_number(value),
                Err(err) => err,
            }
        } else {
            raw
        }
    }

    fn eval_formula(
        &self,
        sheet: usize,
        raw: &str,
        visiting: &mut HashSet<(usize, String)>,
    ) -> Result<f64, String> {
        let mut expr = raw.trim().trim_start_matches('=').to_string();
        if expr.is_empty() {
            return Err("#VALEUR!".into());
        }
        // Expand simple functions (innermost).
        for _ in 0..8 {
            let upper = expr.to_uppercase();
            let found = ["SUM", "AVERAGE", "MIN", "MAX", "COUNT"]
                .iter()
                .find_map(|name| {
                    upper
                        .find(&format!("{name}("))
                        .map(|pos| (name.to_string(), pos))
                });
            let Some((name, pos)) = found else {
                break;
            };
            let open = pos + name.len();
            let Some(close) = expr[open..].find(')').map(|i| open + i) else {
                return Err("#VALEUR!".into());
            };
            let args = &expr[open + 1..close];
            let values = self.range_values(sheet, args, visiting)?;
            let value = match name.as_str() {
                "SUM" => values.iter().sum(),
                "AVERAGE" if !values.is_empty() => values.iter().sum::<f64>() / values.len() as f64,
                "AVERAGE" => 0.0,
                "MIN" => values.iter().cloned().fold(f64::INFINITY, f64::min),
                "MAX" => values.iter().cloned().fold(f64::NEG_INFINITY, f64::max),
                "COUNT" => values.len() as f64,
                _ => values.iter().sum(),
            };
            let value = if name == "MIN" && values.is_empty() {
                0.0
            } else if name == "MAX" && values.is_empty() {
                0.0
            } else {
                value
            };
            expr.replace_range(pos..=close, &value.to_string());
        }
        let expr = self.replace_refs(sheet, &expr, visiting)?;
        eval_arithmetic(&expr)
    }

    fn range_values(
        &self,
        sheet: usize,
        args: &str,
        visiting: &mut HashSet<(usize, String)>,
    ) -> Result<Vec<f64>, String> {
        let mut values = Vec::new();
        for part in args.split(';').flat_map(|p| p.split(',')) {
            let part = part.trim();
            if part.is_empty() {
                continue;
            }
            if let Some((start, end)) = part.split_once(':') {
                let (s_sheet, start) = self.resolve_reference(sheet, start);
                let (_, end) = self.resolve_reference(sheet, end);
                let sc = cell_coords(&start)?;
                let ec = cell_coords(&end)?;
                for row in sc.0.min(ec.0)..=sc.0.max(ec.0) {
                    for col in sc.1.min(ec.1)..=sc.1.max(ec.1) {
                        let reference = format!("{}{}", column_name(col as usize), row);
                        if let Ok(value) = self.numeric_cell(s_sheet, &reference, visiting) {
                            values.push(value);
                        }
                    }
                }
            } else {
                let (s, r) = self.resolve_reference(sheet, part);
                if let Ok(value) = self.numeric_cell(s, &r, visiting) {
                    values.push(value);
                }
            }
        }
        Ok(values)
    }

    fn replace_refs(
        &self,
        sheet: usize,
        expr: &str,
        visiting: &mut HashSet<(usize, String)>,
    ) -> Result<String, String> {
        let chars: Vec<char> = expr.chars().collect();
        let mut out = String::new();
        let mut i = 0;
        while i < chars.len() {
            let c = chars[i];
            if c == '\'' {
                // Quoted sheet name: 'Feuille 2'!A1
                if let Some(end_quote) = chars[i + 1..].iter().position(|c| *c == '\'') {
                    let end_quote = i + 1 + end_quote;
                    if end_quote + 2 < chars.len() && chars[end_quote + 1] == '!' {
                        let sheet_name: String = chars[i + 1..end_quote].iter().collect();
                        let mut j = end_quote + 2;
                        let start = j;
                        while j < chars.len() && chars[j].is_ascii_alphanumeric() {
                            j += 1;
                        }
                        let reference: String = chars[start..j].iter().collect();
                        if let Some(target) = self.sheets.iter().position(|s| s.name == sheet_name)
                        {
                            let value = self.numeric_cell(target, &reference, visiting)?;
                            out.push_str(&value.to_string());
                            i = j;
                            continue;
                        }
                    }
                }
            }
            if c.is_ascii_alphabetic() {
                let mut j = i;
                while j < chars.len() && chars[j].is_ascii_alphabetic() {
                    j += 1;
                }
                let letters: String = chars[i..j].iter().collect();
                if j < chars.len() && chars[j] == '!' {
                    let mut k = j + 1;
                    let start = k;
                    while k < chars.len() && chars[k].is_ascii_alphanumeric() {
                        k += 1;
                    }
                    let reference: String = chars[start..k].iter().collect();
                    if let Some(target) = self.sheets.iter().position(|s| s.name == letters) {
                        let value = self.numeric_cell(target, &reference, visiting)?;
                        out.push_str(&value.to_string());
                        i = k;
                        continue;
                    }
                }
                let mut k = j;
                let digits_start = k;
                while k < chars.len() && chars[k].is_ascii_digit() {
                    k += 1;
                }
                if k > digits_start {
                    let reference: String = chars[i..k].iter().collect();
                    if reference.len() <= 4 && !reference.is_empty() {
                        let value = self.numeric_cell(sheet, &reference, visiting)?;
                        out.push_str(&value.to_string());
                        i = k;
                        continue;
                    }
                }
            }
            out.push(c);
            i += 1;
        }
        Ok(out)
    }

    fn resolve_reference(&self, default_sheet: usize, reference: &str) -> (usize, String) {
        if let Some((name, r)) = reference.split_once('!') {
            let name = name.trim_matches('\'');
            if let Some(idx) = self.sheets.iter().position(|s| s.name == name) {
                return (idx, r.trim().to_string());
            }
        }
        (default_sheet, reference.trim().to_string())
    }

    fn numeric_cell(
        &self,
        sheet: usize,
        reference: &str,
        visiting: &mut HashSet<(usize, String)>,
    ) -> Result<f64, String> {
        let key = (sheet, reference.to_uppercase());
        if visiting.contains(&key) {
            return Err("#CIRC!".into());
        }
        visiting.insert(key.clone());
        let raw = self
            .sheets
            .get(sheet)
            .and_then(|s| s.cells.get(&key.1))
            .cloned()
            .unwrap_or_default();
        let result = if raw.trim_start().starts_with('=') {
            self.eval_formula(sheet, &raw, visiting)
        } else if raw.trim().is_empty() {
            Ok(0.0)
        } else {
            raw.trim()
                .replace(' ', "")
                .replace(',', ".")
                .parse::<f64>()
                .map_err(|_| "#VALEUR!".to_string())
        };
        visiting.remove(&key);
        result
    }
}

fn eval_arithmetic(expr: &str) -> Result<f64, String> {
    let chars: Vec<char> = expr.chars().filter(|c| !c.is_whitespace()).collect();
    let mut pos = 0usize;
    fn parse_expr(chars: &[char], pos: &mut usize) -> Result<f64, String> {
        let mut value = parse_term(chars, pos)?;
        while *pos < chars.len() {
            match chars[*pos] {
                '+' => {
                    *pos += 1;
                    value += parse_term(chars, pos)?;
                }
                '-' => {
                    *pos += 1;
                    value -= parse_term(chars, pos)?;
                }
                _ => break,
            }
        }
        Ok(value)
    }
    fn parse_term(chars: &[char], pos: &mut usize) -> Result<f64, String> {
        let mut value = parse_factor(chars, pos)?;
        while *pos < chars.len() {
            match chars[*pos] {
                '*' => {
                    *pos += 1;
                    value *= parse_factor(chars, pos)?;
                }
                '/' => {
                    *pos += 1;
                    let divisor = parse_factor(chars, pos)?;
                    if divisor == 0.0 {
                        return Err("#DIV/0!".into());
                    }
                    value /= divisor;
                }
                _ => break,
            }
        }
        Ok(value)
    }
    fn parse_factor(chars: &[char], pos: &mut usize) -> Result<f64, String> {
        if *pos >= chars.len() {
            return Err("#VALEUR!".into());
        }
        if chars[*pos] == '(' {
            *pos += 1;
            let value = parse_expr(chars, pos)?;
            if *pos < chars.len() && chars[*pos] == ')' {
                *pos += 1;
            }
            return Ok(value);
        }
        if chars[*pos] == '-' {
            *pos += 1;
            return Ok(-parse_factor(chars, pos)?);
        }
        let start = *pos;
        while *pos < chars.len()
            && (chars[*pos].is_ascii_digit() || chars[*pos] == '.' || chars[*pos] == ',')
        {
            *pos += 1;
        }
        let token: String = chars[start..*pos].iter().collect();
        if token.is_empty() {
            return Err("#VALEUR!".into());
        }
        token
            .replace(',', ".")
            .parse::<f64>()
            .map_err(|_| "#VALEUR!".into())
    }
    let value = parse_expr(&chars, &mut pos)?;
    if pos < chars.len() {
        return Err("#VALEUR!".into());
    }
    Ok(value)
}

fn cell_coords(reference: &str) -> Result<(u32, u32), String> {
    let letters: String = reference
        .chars()
        .filter(|c| c.is_ascii_alphabetic())
        .collect();
    let digits: String = reference.chars().filter(|c| c.is_ascii_digit()).collect();
    if letters.is_empty() || digits.is_empty() {
        return Err("#REF!".into());
    }
    let mut col = 0u32;
    for c in letters.chars() {
        col = col * 26 + (c.to_ascii_uppercase() as u32 - 'A' as u32 + 1);
    }
    let row = digits.parse::<u32>().map_err(|_| "#REF!".to_string())?;
    Ok((row, col - 1))
}

fn column_name(col: usize) -> String {
    let mut n = col + 1;
    let mut out = String::new();
    while n > 0 {
        let rem = ((n - 1) % 26) as u8;
        out.insert(0, (b'A' + rem) as char);
        n = (n - 1) / 26;
    }
    out
}

fn format_number(v: f64) -> String {
    if !v.is_finite() {
        return "#VALEUR!".into();
    }
    if (v.fract()).abs() < 0.000001 {
        format!("{}", v as i64)
    } else {
        let s = format!("{:.2}", v);
        s.trim_end_matches('0').trim_end_matches('.').to_string()
    }
}

fn truncate(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        s.to_string()
    } else {
        format!(
            "{}…",
            s.chars().take(max.saturating_sub(1)).collect::<String>()
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn formulas_and_cross_sheet_references_are_evaluated_locally() {
        let w = Workshops::default();
        assert_eq!(w.cell_display(0, "D5"), "5360");
        assert_eq!(w.cell_display(0, "B8"), "3036");
        assert_eq!(w.cell_display(1, "B3"), "5360");
        assert_eq!(w.cell_display(1, "B5"), "6432");
    }

    #[test]
    fn office_exports_are_real_packages() {
        let w = Workshops::default();
        let docx =
            office::docx_bytes("Titre", "# Contenu\n\n- point", "En-tête", "Pied", &[]).unwrap();
        assert!(docx.starts_with(b"PK"));
        let pdf = office::pdf_bytes("Titre", &[vec!["Bonjour".into()]]);
        assert!(pdf.starts_with(b"%PDF"));
        assert!(String::from_utf8_lossy(&pdf).contains("%%EOF"));
    }

    #[test]
    fn formula_errors_are_explicit() {
        assert_eq!(eval_arithmetic("1/0"), Err("#DIV/0!".to_string()));
        assert_eq!(eval_arithmetic("1+"), Err("#VALEUR!".to_string()));
    }
}

fn draw_slide(ui: &egui::Ui, p: &Palette, rect: egui::Rect, slide: &Slide) {
    let themes = [
        (
            Color32::from_rgb(250, 248, 255),
            Color32::from_rgb(62, 47, 105),
            Color32::from_rgb(101, 86, 150),
        ),
        (
            Color32::from_rgb(241, 250, 247),
            Color32::from_rgb(25, 88, 70),
            Color32::from_rgb(74, 119, 102),
        ),
        (
            Color32::from_rgb(255, 248, 242),
            Color32::from_rgb(107, 63, 41),
            Color32::from_rgb(150, 101, 75),
        ),
        (
            Color32::from_rgb(242, 247, 255),
            Color32::from_rgb(44, 66, 101),
            Color32::from_rgb(88, 112, 150),
        ),
    ];
    let (bg, title_color, body_color) = themes[slide.theme % themes.len()];
    ui.painter()
        .rect_filled(rect, egui::CornerRadius::same(6), bg);
    ui.painter().rect_stroke(
        rect,
        egui::CornerRadius::same(6),
        Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(0, 0, 0, 20)),
        egui::StrokeKind::Inside,
    );
    ui.painter().circle_filled(
        egui::pos2(rect.right() - 35.0, rect.top() + 30.0),
        20.0,
        Color32::from_rgba_unmultiplied(180, 160, 230, 50),
    );
    ui.painter().text(
        egui::pos2(rect.left() + 30.0, rect.top() + 34.0),
        egui::Align2::LEFT_TOP,
        &slide.title,
        FontId::new(22.0, FontFamily::Name(Arc::from(FONT_BOLD))),
        title_color,
    );
    let mut y = rect.top() + 78.0;
    for line in slide.body.lines().take(6) {
        ui.painter()
            .circle_filled(egui::pos2(rect.left() + 34.0, y + 6.0), 2.2, body_color);
        ui.painter().text(
            egui::pos2(rect.left() + 44.0, y),
            egui::Align2::LEFT_TOP,
            truncate(line, 62),
            FontId::new(11.0, FontFamily::Proportional),
            body_color,
        );
        y += 22.0;
    }
    ui.painter().text(
        egui::pos2(rect.right() - 20.0, rect.bottom() - 14.0),
        egui::Align2::RIGHT_BOTTOM,
        "GED&ON Plus · Deckcraft",
        FontId::new(6.5, FontFamily::Proportional),
        Color32::from_rgba_unmultiplied(70, 70, 90, 100),
    );
    let _ = p;
}
