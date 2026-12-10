//! PDFCraft: the dossier's local PDF workspace.
//!
//! The original workspace has a PDF import entry (`pp:import` → `eR`, chunk
//! offset 0x1a535) that turns a PDF into a document. The person asked for a
//! richer, page-by-page import based on PDFCraft, so this module reads the real
//! pages with `pdf::extract` and shows them in a dedicated view. It is a
//! clean-room reader: text only, no OCR and no password decryption.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, Frame, Id, Layout, Margin, Modal, Pos2, Rect, RichText, ScrollArea, Sense, Stroke,
    StrokeKind, TextEdit, Ui, Vec2,
};
use std::path::{Path, PathBuf};

use crate::model::*;
use crate::theme::*;
use crate::{parse_hex, truncate, App, ModalKind, PdfFileEntry, View};

pub fn default_pdf_dir() -> PathBuf {
    let home = std::env::var_os("USERPROFILE")
        .or_else(|| std::env::var_os("HOME"))
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("."));
    for name in ["Downloads", "Téléchargements", "Documents", "Desktop", "Bureau"] {
        let p = home.join(name);
        if p.is_dir() {
            return p;
        }
    }
    home
}

fn human_size(bytes: u64) -> String {
    if bytes >= 1_048_576 {
        format!("{:.1} Mo", bytes as f64 / 1_048_576.0).replace('.', ",")
    } else if bytes >= 1024 {
        format!("{} Ko", (bytes as f64 / 1024.0).round() as u64)
    } else {
        format!("{bytes} o")
    }
}

/// Demo PDF used by `--screenshot` only, so a capture of PDFCraft shows the
/// page-by-page layout without touching the person's files.
pub fn demo_pdf() -> PdfDoc {
    PdfDoc {
        id: "pdf-demo".into(),
        title: "Note de cadrage — exemple".into(),
        file_name: "note-de-cadrage-exemple.pdf".into(),
        path: "C:\\Exemples\\note-de-cadrage-exemple.pdf".into(),
        imported_at: now_ms() - 3_600_000,
        bytes: 184_320,
        note: "Exemple de démonstration : le texte est repris page par page, sans mise en page ni images.".into(),
        pages: vec![
            crate::pdf::PdfPage {
                number: 1,
                text: "NOTE DE CADRAGE\n\nLe projet vise à ouvrir Projet Plus à trois équipes pilotes avant la fin de l'année. Le périmètre couvre le cadrage, la planification, l'exécution et le bilan.\n\nLe tableau Kanban reste la vue de travail quotidienne. Le Gantt porte les échéances et les antériorités, sans dupliquer les informations.".into(),
            },
            crate::pdf::PdfPage {
                number: 2,
                text: "PÉRIMÈTRE DU PILOTE\n\n• Définir les profils et les rôles dès la première semaine.\n• Préparer la migration des données avec l'équipe support.\n• Former les référents de chaque équipe.\n• Mettre en place le suivi hebdomadaire et un point de revue le vendredi.\n\nLes documents importés restent liés au dossier : ils ne sont jamais envoyés sur Internet.".into(),
            },
            crate::pdf::PdfPage {
                number: 3,
                text: "INDICATEURS DE RÉUSSITE\n\nDouze projets créés sur le trimestre. Soixante-dix pour cent des tâches terminées. Une satisfaction supérieure à huit sur dix.\n\nRISQUES IDENTIFIÉS\n\nLa migration peut être plus longue que prévu sur les gros volumes. L'adoption peut être inégale entre les équipes. La charge de l'équipe support sera plus forte la première semaine.".into(),
            },
        ],
    }
}

impl App {
    fn browser_refresh(&mut self) {
        self.pdf.entries.clear();
        self.pdf.error = None;
        let dir = self.pdf.browser_dir.clone();
        let read = std::fs::read_dir(&dir);
        let Ok(read) = read else {
            self.pdf.error = Some(format!("Dossier illisible : {}", dir.display()));
            return;
        };
        let mut dirs = Vec::new();
        let mut files = Vec::new();
        for entry in read.flatten().take(2000) {
            let name = entry.file_name().to_string_lossy().to_string();
            if name.starts_with('.') {
                continue;
            }
            let path = entry.path();
            let Ok(meta) = entry.metadata() else { continue };
            if meta.is_dir() {
                dirs.push(PdfFileEntry { name, path, is_dir: true, size: 0 });
            } else if meta.is_file() && path.extension().map(|e| e.eq_ignore_ascii_case("pdf")).unwrap_or(false) {
                files.push(PdfFileEntry { name, path, is_dir: false, size: meta.len() });
            }
        }
        dirs.sort_by_key(|e| e.name.to_lowercase());
        files.sort_by_key(|e| e.name.to_lowercase());
        // In a PDF import, the files come first: that is what the person came
        // for. Folders stay below to navigate.
        self.pdf.entries = files.into_iter().chain(dirs).take(500).collect();
    }

    #[cfg(target_arch = "wasm32")]
    pub fn open_pdf_import(&mut self) {
        crate::browser::choose_file(true);
    }

    #[cfg(not(target_arch = "wasm32"))]
    pub fn open_pdf_import(&mut self) {
        if self.pdf.browser_dir.as_os_str().is_empty() || !self.pdf.browser_dir.is_dir() {
            self.pdf.browser_dir = default_pdf_dir();
        }
        self.pdf.browser_path.clear();
        self.browser_refresh();
        self.modal = ModalKind::PdfImport;
    }

    pub(crate) fn pdf_import_path(&mut self, path: &Path) {
        if path.extension().map(|e| !e.eq_ignore_ascii_case("pdf")).unwrap_or(true) {
            self.pdf.error = Some("Choisissez un fichier .pdf.".into());
            return;
        }
        let extracted = match crate::pdf::extract(path) {
            Ok(doc) => doc,
            Err(e) => {
                self.pdf.error = Some(e);
                return;
            }
        };
        self.add_pdf(path, extracted);
    }

    pub(crate) fn add_pdf(&mut self, path: &Path, extracted: crate::pdf::ExtractedPdf) {
        self.snapshot();
        let path_string = path.to_string_lossy().to_string();
        let warnings = extracted.warnings.clone();
        let page_count = extracted.pages.len();
        let chars = extracted.character_count();
        let new_id = if let Some(existing) = self.ws.pdfs.iter_mut().find(|p| p.path.eq_ignore_ascii_case(&path_string)) {
            let id = existing.id.clone();
            let mut copy = PdfDoc::from_extracted(path, extracted);
            copy.id = id.clone();
            *existing = copy;
            id
        } else {
            let doc = PdfDoc::from_extracted(path, extracted);
            let id = doc.id.clone();
            self.ws.pdfs.insert(0, doc);
            id
        };
        self.ws.selected_pdf_id = new_id;
        self.pdf.selected_page = 0;
        self.view = View::Pdf;
        self.modal = ModalKind::None;
        self.mark_changed();
        let mut message = format!("PDF importé : {page_count} page(s), {chars} caractère(s).");
        if !warnings.is_empty() {
            message.push_str(&format!(" {}", warnings.join(" ")));
        }
        self.toast(message);
    }

    fn pdf_create_document(&mut self, id: &str) {
        let Some(doc) = self.ws.pdf(id).cloned() else { return };
        let body = pdf_document_body(&doc);
        if body.lines().count() <= 3 {
            self.toast("Ce PDF n'a pas de texte à transformer en document.");
            return;
        }
        self.snapshot();
        let page = Page {
            id: new_id("p"),
            title: truncate(&doc.title, 70),
            emoji: "📄".into(),
            updated_at: now_ms(),
            body,
        };
        self.ws.selected_page_id = page.id.clone();
        self.ws.pages.insert(0, page);
        self.go(View::Docs);
        self.mark_changed();
        self.toast("Document Wordcraft créé depuis le PDF.");
    }

    fn pdf_remove(&mut self, id: &str) {
        let title = self.ws.pdf(id).map(|p| p.title.clone()).unwrap_or_default();
        self.snapshot();
        self.ws.pdfs.retain(|p| p.id != id);
        self.ws.selected_pdf_id = self.ws.pdfs.first().map(|p| p.id.clone()).unwrap_or_default();
        self.pdf.selected_page = 0;
        self.mark_changed();
        self.toast(format!("« {} » retiré de PDFCraft. Le fichier d'origine n'a pas été supprimé.", truncate(&title, 48)));
    }

    #[allow(dead_code)]
    pub fn pdfcraft_view_old(&mut self, ui: &mut Ui, t: &Theme) {
        if !self.ws.pdfs.iter().any(|p| p.id == self.ws.selected_pdf_id) {
            self.ws.selected_pdf_id = self.ws.pdfs.first().map(|p| p.id.clone()).unwrap_or_default();
            self.pdf.selected_page = 0;
        }
        let selected = self.ws.pdf(&self.ws.selected_pdf_id).cloned();
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("PDFCraft").font(semibold(24.0)).color(t.ink));
                ui.label(
                    RichText::new("L'atelier PDF local : importez, lisez page par page, transformez en document.")
                        .font(regular(11.0))
                        .color(t.muted),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Importer un PDF", Some(Icon::Upload)).clicked() {
                    self.open_pdf_import();
                }
                if let Some(doc) = &selected {
                    if ghost_button(ui, t, "Créer un document", Some(Icon::Doc)).clicked() {
                        let id = doc.id.clone();
                        self.pdf_create_document(&id);
                    }
                }
            });
        });
        ui.add_space(6.0);
        // liquid-glass strip that states what the reader does and does not do
        let strip_h = 42.0;
        let (strip, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), strip_h), Sense::hover());
        let accent = parse_hex("#B9A6F0");
        ui.painter().rect_filled(strip, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 118));
        ui.painter().rect_stroke(strip, CornerRadius::same(12), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(255, 255, 255, 210)), StrokeKind::Inside);
        let badge = Rect::from_min_size(Pos2::new(strip.left() + 10.0, strip.top() + 9.0), Vec2::new(86.0, 24.0));
        ui.painter().rect_filled(badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 70));
        paint_icon(ui.painter(), Pos2::new(badge.left() + 14.0, badge.center().y), 7.0, Icon::Pdf, t.accent.ink);
        ui.painter().text(Pos2::new(badge.left() + 26.0, badge.center().y), Align2::LEFT_CENTER, "PDFCraft", semibold(9.0), t.accent.ink);
        ui.painter().text(
            Pos2::new(strip.left() + 108.0, strip.center().y),
            Align2::LEFT_CENTER,
            "Lecture locale, page par page · le fichier d'origine n'est jamais modifié · un PDF scanné demande un OCR.",
            regular(9.4),
            t.muted,
        );

        if self.ws.pdfs.is_empty() {
            ui.add_space(8.0);
            let h = ui.available_height().max(360.0);
            let (empty, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
            glass_panel(ui.painter(), empty, t, 18, true);
            let c = empty.center();
            let halo = Rect::from_center_size(Pos2::new(c.x, c.y - 90.0), Vec2::splat(104.0));
            ui.painter().circle_filled(halo.center(), 52.0, Color32::from_rgba_unmultiplied(185, 166, 240, 48));
            paint_icon(ui.painter(), halo.center(), 27.0, Icon::Pdf, t.accent.ink);
            ui.painter().text(Pos2::new(c.x, c.y - 6.0), Align2::CENTER_CENTER, "Votre atelier PDF est vide", semibold(18.0), t.ink);
            ui.painter().text(
                Pos2::new(c.x, c.y + 20.0),
                Align2::CENTER_CENTER,
                "Importez un PDF : PDFCraft lit son texte page par page, puis vous pouvez en faire un document Wordcraft.",
                regular(10.5),
                t.muted,
            );
            let btn = Rect::from_center_size(Pos2::new(c.x, c.y + 62.0), Vec2::new(190.0, 34.0));
            let resp = ui.interact(btn, Id::new("pdf_empty_import"), Sense::click());
            ui.painter().rect_filled(btn, CornerRadius::same(10), t.accent.soft);
            ui.painter().rect_stroke(btn, CornerRadius::same(10), Stroke::new(1.0_f32, t.accent.color), StrokeKind::Inside);
            paint_icon(ui.painter(), Pos2::new(btn.left() + 30.0, btn.center().y), 8.0, Icon::Upload, t.accent.ink);
            ui.painter().text(Pos2::new(btn.left() + 45.0, btn.center().y), Align2::LEFT_CENTER, "Importer un PDF", semibold(10.5), t.accent.ink);
            if resp.clicked() {
                self.open_pdf_import();
            }
            ui.painter().text(
                Pos2::new(c.x, c.y + 110.0),
                Align2::CENTER_CENTER,
                "Exemples : une note de cadrage, un contrat, un compte-rendu de réunion.",
                regular(9.0),
                t.faint,
            );
            return;
        }

        ui.add_space(8.0);
        let body_h = ui.available_height().max(300.0);
        let left_w = 286.0f32;
        ui.horizontal_top(|ui| {
            // ---------------------------------------------------- PDF list
            let (list_rect, _) = ui.allocate_exact_size(Vec2::new(left_w, body_h), Sense::hover());
            glass_panel(ui.painter(), list_rect, t, 16, true);
            let inner = list_rect.shrink2(Vec2::new(10.0, 10.0));
            ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
                ui.set_clip_rect(ui.clip_rect().intersect(inner));
                ui.set_width(inner.width());
                ui.set_max_width(inner.width());
                ui.set_height(inner.height());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Documents PDF").font(semibold(12.5)).color(t.ink));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(self.ws.pdfs.len().to_string()).font(semibold(9.5)).color(t.faint));
                    });
                });
                ui.label(RichText::new("Un clic ouvre le PDF dans la page de lecture.").font(regular(8.8)).color(t.faint));
                ui.add_space(6.0);
                let mut choose: Option<String> = None;
                ScrollArea::vertical()
                    .id_salt("pdf_docs")
                    .auto_shrink([false, false])
                    .max_height(body_h - 92.0)
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        for doc in &self.ws.pdfs {
                            let active = doc.id == self.ws.selected_pdf_id;
                            let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 66.0), Sense::click());
                            if active || resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(11), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 150) });
                            }
                            if active {
                                ui.painter().rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 1.0, rect.top() + 12.0), Vec2::new(3.0, 42.0)), CornerRadius::same(2), t.accent.deep);
                            }
                            let badge = Rect::from_min_size(Pos2::new(rect.left() + 12.0, rect.top() + 11.0), Vec2::splat(30.0));
                            ui.painter().rect_filled(badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(185, 166, 240, 52));
                            paint_icon(ui.painter(), badge.center(), 9.0, Icon::Pdf, t.accent.ink);
                            ui.painter().text(Pos2::new(rect.left() + 51.0, rect.top() + 18.0), Align2::LEFT_CENTER, truncate(&doc.title, 25), semibold(10.2), t.ink);
                            ui.painter().text(
                                Pos2::new(rect.left() + 51.0, rect.top() + 34.0),
                                Align2::LEFT_CENTER,
                                format!("{} page(s) · {}", doc.pages.len(), human_size(doc.bytes as u64)),
                                regular(8.4),
                                t.faint,
                            );
                            let pages_done = doc.pages.iter().filter(|p| !p.text.trim().is_empty()).count();
                            ui.painter().text(
                                Pos2::new(rect.left() + 51.0, rect.top() + 49.0),
                                Align2::LEFT_CENTER,
                                format!("{pages_done} page(s) avec du texte"),
                                regular(8.2),
                                t.muted,
                            );
                            if resp.clicked() {
                                choose = Some(doc.id.clone());
                            }
                            ui.add_space(3.0);
                        }
                    });
                if let Some(id) = choose {
                    self.ws.selected_pdf_id = id;
                    self.pdf.selected_page = 0;
                }
                if ghost_button(ui, t, "Importer un PDF", Some(Icon::Upload)).clicked() {
                    self.open_pdf_import();
                }
            });

            ui.add_space(10.0);

            // ---------------------------------------------------- reader
            let right_w = (ui.available_width()).max(420.0);
            let (right_rect, _) = ui.allocate_exact_size(Vec2::new(right_w, body_h), Sense::hover());
            glass_panel(ui.painter(), right_rect, t, 16, true);
            let inner = right_rect.shrink2(Vec2::new(12.0, 10.0));
            ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
                ui.set_clip_rect(ui.clip_rect().intersect(inner));
                ui.set_width(inner.width());
                ui.set_max_width(inner.width());
                ui.set_height(inner.height());
                let Some(doc) = self.ws.pdf(&self.ws.selected_pdf_id).cloned() else {
                    ui.label(RichText::new("Aucun PDF sélectionné.").font(regular(11.0)).color(t.muted));
                    return;
                };
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new(truncate(&doc.title, 64)).font(semibold(16.0)).color(t.ink));
                        let file_line = format!("{} · {} · {} page(s) · {}", doc.file_name, human_size(doc.bytes as u64), doc.pages.len(), format!("{} caractère(s)", doc.character_count()));
                        ui.label(RichText::new(file_line).font(regular(9.2)).color(t.faint)).on_hover_text(&doc.path);
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, "Retirer", Some(Icon::Trash)).clicked() {
                            let id = doc.id.clone();
                            self.pdf_remove(&id);
                        }
                        if ghost_button(ui, t, "Copier la page", Some(Icon::Copy)).clicked() {
                            if let Some(page) = doc.pages.get(self.pdf.selected_page.min(doc.pages.len().saturating_sub(1))) {
                                ui.ctx().copy_text(page.text.clone());
                                self.toast("Texte de la page copié.");
                            }
                        }
                        if ghost_button(ui, t, "Créer un document", Some(Icon::Doc)).clicked() {
                            let id = doc.id.clone();
                            self.pdf_create_document(&id);
                        }
                    });
                });
                if !doc.note.trim().is_empty() {
                    ui.add_space(3.0);
                    ui.label(RichText::new(truncate(&doc.note, 180)).font(regular(8.8)).color(Color32::from_rgb(156, 110, 66)));
                }
                ui.add_space(6.0);
                let avail_h = ui.available_height().max(240.0);
                let pages_w = 154.0f32;
                let mut page_pick: Option<usize> = None;
                ui.horizontal_top(|ui| {
                    // page thumbnails
                    let (pl, _) = ui.allocate_exact_size(Vec2::new(pages_w, avail_h), Sense::hover());
                    ui.painter().rect_filled(pl, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 92));
                    ui.painter().rect_stroke(pl, CornerRadius::same(12), Stroke::new(1.0_f32, t.line), StrokeKind::Inside);
                    let pin = pl.shrink2(Vec2::new(8.0, 8.0));
                    ui.scope_builder(egui::UiBuilder::new().max_rect(pin), |ui| {
                        ui.set_clip_rect(ui.clip_rect().intersect(pin));
                        ui.set_width(pin.width());
                        ui.set_max_width(pin.width());
                        ui.set_height(pin.height());
                        ui.label(RichText::new("Pages").font(semibold(9.5)).color(t.muted));
                        ui.add_space(2.0);
                        ScrollArea::vertical().id_salt("pdf_pages").auto_shrink([false, false]).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            for (idx, page) in doc.pages.iter().enumerate() {
                                let active = idx == self.pdf.selected_page;
                                let (r, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 52.0), Sense::click());
                                if active || resp.hovered() {
                                    ui.painter().rect_filled(r, CornerRadius::same(9), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 150) });
                                }
                                let minipage = Rect::from_min_size(Pos2::new(r.left() + 7.0, r.top() + 8.0), Vec2::new(24.0, 34.0));
                                ui.painter().rect_filled(minipage, CornerRadius::same(3), Color32::WHITE);
                                ui.painter().rect_stroke(minipage, CornerRadius::same(3), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(150, 140, 175, 60)), StrokeKind::Inside);
                                for k in 0..3 {
                                    let y = minipage.top() + 9.0 + k as f32 * 7.0;
                                    ui.painter().line_segment(
                                        [Pos2::new(minipage.left() + 4.0, y), Pos2::new(minipage.right() - 4.0, y)],
                                        Stroke::new(1.2_f32, Color32::from_rgba_unmultiplied(130, 120, 155, 90)),
                                    );
                                }
                                ui.painter().text(Pos2::new(r.left() + 39.0, r.top() + 17.0), Align2::LEFT_CENTER, format!("Page {}", page.number), semibold(9.0), t.ink);
                                ui.painter().text(
                                    Pos2::new(r.left() + 39.0, r.top() + 31.0),
                                    Align2::LEFT_CENTER,
                                    truncate(&page.text.split_whitespace().collect::<Vec<_>>().join(" "), 22),
                                    regular(7.8),
                                    t.faint,
                                );
                                if page.text.trim().is_empty() {
                                    ui.painter().text(Pos2::new(r.right() - 8.0, r.top() + 17.0), Align2::RIGHT_CENTER, "sans texte", regular(7.2), Color32::from_rgb(170, 120, 120));
                                }
                                if resp.clicked() {
                                    page_pick = Some(idx);
                                }
                                ui.add_space(2.0);
                            }
                        });
                    });
                    if let Some(idx) = page_pick {
                        self.pdf.selected_page = idx;
                    }
                    ui.add_space(8.0);
                    // page text on a white sheet
                    let sheet_w = (ui.available_width()).max(240.0);
                    let (sheet_rect, _) = ui.allocate_exact_size(Vec2::new(sheet_w, avail_h), Sense::hover());
                    ui.painter().rect_filled(sheet_rect.translate(Vec2::new(0.0, 2.0)), CornerRadius::same(12), Color32::from_rgba_unmultiplied(60, 50, 95, 18));
                    ui.painter().rect_filled(sheet_rect, CornerRadius::same(12), Color32::from_rgb(255, 254, 255));
                    ui.painter().rect_stroke(sheet_rect, CornerRadius::same(12), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(185, 166, 240, 70)), StrokeKind::Inside);
                    let sin = sheet_rect.shrink2(Vec2::new(18.0, 14.0));
                    ui.scope_builder(egui::UiBuilder::new().max_rect(sin), |ui| {
                        ui.set_clip_rect(ui.clip_rect().intersect(sin));
                        ui.set_width(sin.width());
                        ui.set_max_width(sin.width());
                        ui.set_height(sin.height());
                        let page = doc.pages.get(self.pdf.selected_page).cloned();
                        if let Some(page) = page {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(format!("Page {}", page.number)).font(regular(8.8)).color(t.faint));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(RichText::new(format!("{} caractère(s)", page.text.chars().count())).font(regular(8.5)).color(t.faint));
                                });
                            });
                            ui.add_space(2.0);
                            ScrollArea::vertical().id_salt(("pdf_text", doc.id.clone())).auto_shrink([false, false]).max_height(sin.height() - 24.0).show(ui, |ui| {
                                ui.set_width(ui.available_width());
                                if page.text.trim().is_empty() {
                                    ui.add_space(24.0);
                                    ui.vertical_centered(|ui| {
                                        ui.label(RichText::new("Cette page n'a pas de couche de texte.").font(semibold(11.0)).color(t.muted));
                                        ui.label(RichText::new("Les pages scannées (images) demandent un OCR avant l'import.").font(regular(9.0)).color(t.faint));
                                    });
                                } else {
                                    for (idx, para) in page.text.split("\n\n").enumerate() {
                                        let para = para.trim();
                                        if para.is_empty() {
                                            continue;
                                        }
                                        let is_heading = idx == 0 && para.chars().count() <= 90 && !para.ends_with('.');
                                        ui.label(
                                            RichText::new(para)
                                                .font(if is_heading { semibold(13.0) } else { regular(10.6) })
                                                .color(if is_heading { t.ink } else { Color32::from_rgb(62, 56, 78) }),
                                        );
                                        ui.add_space(7.0);
                                    }
                                }
                            });
                        } else {
                            ui.vertical_centered(|ui| {
                                ui.add_space(40.0);
                                ui.label(RichText::new("Aucune page.").font(regular(11.0)).color(t.faint));
                            });
                        }
                    });
                });
            });
        });
    }

    pub fn pdfcraft_view(&mut self, ui: &mut Ui, t: &Theme) {
        if !self.ws.pdfs.iter().any(|p| p.id == self.ws.selected_pdf_id) {
            self.ws.selected_pdf_id = self.ws.pdfs.first().map(|p| p.id.clone()).unwrap_or_default();
            self.pdf.selected_page = 0;
        }
        let selected = self.ws.pdf(&self.ws.selected_pdf_id).cloned();
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("PDFCraft").font(semibold(24.0)).color(t.ink));
                ui.label(
                    RichText::new("L'atelier PDF local : importez, lisez page par page, transformez en document.")
                        .font(regular(11.0))
                        .color(t.muted),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Importer un PDF", Some(Icon::Upload)).clicked() {
                    self.open_pdf_import();
                }
                if let Some(doc) = &selected {
                    if ghost_button(ui, t, "Créer un document", Some(Icon::Doc)).clicked() {
                        let id = doc.id.clone();
                        self.pdf_create_document(&id);
                    }
                }
            });
        });
        ui.add_space(6.0);
        let strip_h = 42.0;
        let (strip, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), strip_h), Sense::hover());
        let accent = parse_hex("#B9A6F0");
        ui.painter().rect_filled(strip, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 118));
        ui.painter().rect_stroke(strip, CornerRadius::same(12), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(255, 255, 255, 210)), StrokeKind::Inside);
        let badge = Rect::from_min_size(Pos2::new(strip.left() + 10.0, strip.top() + 9.0), Vec2::new(86.0, 24.0));
        ui.painter().rect_filled(badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 70));
        paint_icon(ui.painter(), Pos2::new(badge.left() + 14.0, badge.center().y), 7.0, Icon::Pdf, t.accent.ink);
        ui.painter().text(Pos2::new(badge.left() + 26.0, badge.center().y), Align2::LEFT_CENTER, "PDFCraft", semibold(9.0), t.accent.ink);
        ui.painter().text(
            Pos2::new(strip.left() + 108.0, strip.center().y),
            Align2::LEFT_CENTER,
            "Lecture locale, page par page · le fichier d'origine n'est jamais modifié · un PDF scanné demande un OCR.",
            regular(9.4),
            t.muted,
        );

        if self.ws.pdfs.is_empty() {
            ui.add_space(8.0);
            let h = ui.available_height().max(340.0);
            let (empty, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), h), Sense::hover());
            ui.painter().rect_filled(empty, CornerRadius::same(18), Color32::from_rgba_unmultiplied(255, 255, 255, 170));
            let c = empty.center();
            ui.painter().circle_filled(Pos2::new(c.x, c.y - 90.0), 52.0, Color32::from_rgba_unmultiplied(185, 166, 240, 48));
            paint_icon(ui.painter(), Pos2::new(c.x, c.y - 90.0), 27.0, Icon::Pdf, t.accent.ink);
            ui.painter().text(Pos2::new(c.x, c.y - 6.0), Align2::CENTER_CENTER, "Votre atelier PDF est vide", semibold(18.0), t.ink);
            ui.painter().text(
                Pos2::new(c.x, c.y + 20.0),
                Align2::CENTER_CENTER,
                "Importez un PDF : PDFCraft lit son texte page par page, puis vous pouvez en faire un document Wordcraft.",
                regular(10.5),
                t.muted,
            );
            let btn = Rect::from_center_size(Pos2::new(c.x, c.y + 62.0), Vec2::new(190.0, 34.0));
            let resp = ui.interact(btn, Id::new("pdf_empty_import"), Sense::click());
            ui.painter().rect_filled(btn, CornerRadius::same(10), t.accent.soft);
            ui.painter().rect_stroke(btn, CornerRadius::same(10), Stroke::new(1.0_f32, t.accent.color), StrokeKind::Inside);
            paint_icon(ui.painter(), Pos2::new(btn.left() + 30.0, btn.center().y), 8.0, Icon::Upload, t.accent.ink);
            ui.painter().text(Pos2::new(btn.left() + 45.0, btn.center().y), Align2::LEFT_CENTER, "Importer un PDF", semibold(10.5), t.accent.ink);
            if resp.clicked() {
                self.open_pdf_import();
            }
            return;
        }

        ui.add_space(8.0);
        let body_h = (ui.available_height() - 2.0).max(300.0);
        let left_w = 286.0f32;
        let total_w = ui.available_width();
        let right_w = (total_w - left_w - 10.0).max(380.0);
        let mut choose: Option<String> = None;
        let mut open_import = false;
        let mut remove: Option<String> = None;
        let mut copy_page = false;
        let mut page_pick: Option<usize> = None;
        ui.horizontal_top(|ui| {
            // ------------------------------------------------------- PDF list
            ui.allocate_ui_with_layout(Vec2::new(left_w, body_h), Layout::top_down(Align::Min), |ui| {
                ui.set_min_size(Vec2::new(left_w, body_h));
                ui.set_max_width(left_w);
                let card = Rect::from_min_size(ui.min_rect().min, Vec2::new(left_w, body_h));
                glass_panel(ui.painter(), card, t, 16, true);
                ui.painter().rect_filled(card.shrink(2.0), CornerRadius::same(14), Color32::from_rgba_unmultiplied(245, 241, 252, 90));
                let inner = card.shrink2(Vec2::new(10.0, 10.0));
                ui.allocate_ui_at_rect(inner, |ui| {
                    ui.set_width(inner.width());
                    ui.set_max_width(inner.width());
                    ui.set_height(inner.height());
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Documents PDF").font(semibold(12.5)).color(t.ink));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(self.ws.pdfs.len().to_string()).font(semibold(9.5)).color(t.faint));
                        });
                    });
                    ui.label(RichText::new("Cliquez un PDF pour le lire page par page.").font(regular(8.8)).color(t.faint));
                    ui.add_space(4.0);
                    let list_h = (inner.height() - 92.0).max(140.0);
                    ScrollArea::vertical().id_salt("pdf_docs").auto_shrink([false, false]).max_height(list_h).show(ui, |ui| {
                        ui.set_width(inner.width());
                        for doc in &self.ws.pdfs {
                            let active = doc.id == self.ws.selected_pdf_id;
                            let row_w = inner.width() - 2.0;
                            let (rect, resp) = ui.allocate_exact_size(Vec2::new(row_w, 64.0), Sense::click());
                            if active || resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(10), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 170) });
                            }
                            if active {
                                ui.painter().rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 1.0, rect.top() + 12.0), Vec2::new(3.0, 40.0)), CornerRadius::same(2), t.accent.deep);
                            }
                            let badge = Rect::from_min_size(Pos2::new(rect.left() + 11.0, rect.top() + 10.0), Vec2::splat(29.0));
                            ui.painter().rect_filled(badge, CornerRadius::same(8), Color32::from_rgba_unmultiplied(185, 166, 240, 52));
                            paint_icon(ui.painter(), badge.center(), 9.0, Icon::Pdf, t.accent.ink);
                            ui.painter().text(Pos2::new(rect.left() + 49.0, rect.top() + 17.0), Align2::LEFT_CENTER, truncate(&doc.title, 24), semibold(10.0), t.ink);
                            ui.painter().text(
                                Pos2::new(rect.left() + 49.0, rect.top() + 33.0),
                                Align2::LEFT_CENTER,
                                format!("{} page(s) · {}", doc.pages.len(), human_size(doc.bytes as u64)),
                                regular(8.4),
                                t.faint,
                            );
                            let pages_done = doc.pages.iter().filter(|p| !p.text.trim().is_empty()).count();
                            ui.painter().text(
                                Pos2::new(rect.left() + 49.0, rect.top() + 47.0),
                                Align2::LEFT_CENTER,
                                format!("{pages_done} page(s) avec du texte"),
                                regular(8.1),
                                t.muted,
                            );
                            if resp.clicked() {
                                choose = Some(doc.id.clone());
                            }
                            ui.add_space(3.0);
                        }
                    });
                    let footer = Rect::from_min_size(Pos2::new(inner.left(), inner.bottom() - 32.0), Vec2::new(inner.width(), 30.0));
                    ui.allocate_ui_at_rect(footer, |ui| {
                        ui.set_width(footer.width());
                        if ghost_button(ui, t, "Importer un PDF", Some(Icon::Upload)).clicked() {
                            open_import = true;
                        }
                    });
                });
            });
            ui.add_space(10.0);
            // ---------------------------------------------------------- reader
            ui.allocate_ui_with_layout(Vec2::new(right_w, body_h), Layout::top_down(Align::Min), |ui| {
                ui.set_min_size(Vec2::new(right_w, body_h));
                ui.set_max_width(right_w);
                let card = Rect::from_min_size(ui.min_rect().min, Vec2::new(right_w, body_h));
                glass_panel(ui.painter(), card, t, 16, true);
                ui.painter().rect_filled(card.shrink(2.0), CornerRadius::same(14), Color32::from_rgba_unmultiplied(245, 241, 252, 90));
                let inner = card.shrink2(Vec2::new(12.0, 10.0));
                ui.allocate_ui_at_rect(inner, |ui| {
                    ui.set_width(inner.width());
                    ui.set_max_width(inner.width());
                    ui.set_height(inner.height());
                    let Some(doc) = self.ws.pdf(&self.ws.selected_pdf_id).cloned() else {
                        ui.label(RichText::new("Aucun PDF sélectionné.").font(regular(11.0)).color(t.muted));
                        return;
                    };
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(RichText::new(truncate(&doc.title, 44)).font(semibold(15.0)).color(t.ink));
                            ui.label(
                                RichText::new(format!("{} · {} page(s) · {} caractère(s)", human_size(doc.bytes as u64), doc.pages.len(), doc.character_count()))
                                    .font(regular(9.0))
                                    .color(t.faint),
                            )
                            .on_hover_text(&doc.path);
                        });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ghost_button(ui, t, "Retirer", Some(Icon::Trash)).clicked() {
                                remove = Some(doc.id.clone());
                            }
                            if ghost_button(ui, t, "Copier la page", Some(Icon::Copy)).clicked() {
                                copy_page = true;
                            }
                        });
                    });
                    if !doc.note.trim().is_empty() {
                        ui.label(RichText::new(truncate(&doc.note, 160)).font(regular(8.8)).color(Color32::from_rgb(156, 110, 66)));
                    }
                    ui.add_space(6.0);
                    let reader_h = (inner.height() - 58.0).max(200.0);
                    let pages_w = 154.0f32;
                    let sheet_w = (inner.width() - pages_w - 8.0).max(240.0);
                    ui.horizontal_top(|ui| {
                        // page thumbnails
                        ui.allocate_ui_with_layout(Vec2::new(pages_w, reader_h), Layout::top_down(Align::Min), |ui| {
                            ui.set_min_size(Vec2::new(pages_w, reader_h));
                            let pl = Rect::from_min_size(ui.min_rect().min, Vec2::new(pages_w, reader_h));
                            ui.painter().rect_filled(pl, CornerRadius::same(12), Color32::from_rgb(246, 242, 252));
                            ui.painter().rect_stroke(pl, CornerRadius::same(12), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(150, 136, 190, 90)), StrokeKind::Inside);
                            let pin = pl.shrink2(Vec2::new(8.0, 8.0));
                            ui.allocate_ui_at_rect(pin, |ui| {
                                ui.set_width(pin.width());
                                ui.set_max_width(pin.width());
                                ui.set_height(pin.height());
                                ui.label(RichText::new("Pages").font(semibold(9.5)).color(t.muted));
                                ui.add_space(2.0);
                                ScrollArea::vertical().id_salt("pdf_pages").auto_shrink([false, false]).show(ui, |ui| {
                                    ui.set_width(pin.width());
                                    for (idx, page) in doc.pages.iter().enumerate() {
                                        let active = idx == self.pdf.selected_page;
                                        let (r, resp) = ui.allocate_exact_size(Vec2::new(pin.width(), 52.0), Sense::click());
                                        if active || resp.hovered() {
                                            ui.painter().rect_filled(r, CornerRadius::same(9), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 170) });
                                        }
                                        let minipage = Rect::from_min_size(Pos2::new(r.left() + 6.0, r.top() + 8.0), Vec2::new(24.0, 34.0));
                                        ui.painter().rect_filled(minipage, CornerRadius::same(3), Color32::WHITE);
                                        ui.painter().rect_stroke(minipage, CornerRadius::same(3), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(150, 140, 175, 60)), StrokeKind::Inside);
                                        for k in 0..3 {
                                            let y = minipage.top() + 9.0 + k as f32 * 7.0;
                                            ui.painter().line_segment(
                                                [Pos2::new(minipage.left() + 4.0, y), Pos2::new(minipage.right() - 4.0, y)],
                                                Stroke::new(1.2_f32, Color32::from_rgba_unmultiplied(130, 120, 155, 90)),
                                            );
                                        }
                                        ui.painter().text(Pos2::new(r.left() + 37.0, r.top() + 17.0), Align2::LEFT_CENTER, format!("Page {}", page.number), semibold(8.8), t.ink);
                                        ui.painter().text(
                                            Pos2::new(r.left() + 37.0, r.top() + 31.0),
                                            Align2::LEFT_CENTER,
                                            truncate(&page.text.split_whitespace().collect::<Vec<_>>().join(" "), 18),
                                            regular(7.5),
                                            t.faint,
                                        );
                                        if page.text.trim().is_empty() {
                                            ui.painter().text(Pos2::new(r.right() - 6.0, r.top() + 16.0), Align2::RIGHT_CENTER, "vide", regular(7.0), Color32::from_rgb(170, 120, 120));
                                        }
                                        if resp.clicked() {
                                            page_pick = Some(idx);
                                        }
                                        ui.add_space(2.0);
                                    }
                                });
                            });
                        });
                        ui.add_space(8.0);
                        // white sheet
                        ui.allocate_ui_with_layout(Vec2::new(sheet_w, reader_h), Layout::top_down(Align::Min), |ui| {
                            ui.set_min_size(Vec2::new(sheet_w, reader_h));
                            let sheet_rect = Rect::from_min_size(ui.min_rect().min, Vec2::new(sheet_w, reader_h));
                            ui.painter().rect_filled(sheet_rect.translate(Vec2::new(0.0, 2.0)), CornerRadius::same(12), Color32::from_rgba_unmultiplied(60, 50, 95, 18));
                            ui.painter().rect_filled(sheet_rect, CornerRadius::same(12), Color32::from_rgb(255, 254, 255));
                            ui.painter().rect_stroke(sheet_rect, CornerRadius::same(12), Stroke::new(1.2_f32, Color32::from_rgba_unmultiplied(150, 136, 190, 100)), StrokeKind::Inside);
                            let sin = sheet_rect.shrink2(Vec2::new(18.0, 14.0));
                            ui.allocate_ui_at_rect(sin, |ui| {
                                ui.set_width(sin.width());
                                ui.set_max_width(sin.width());
                                ui.set_height(sin.height());
                                let page = doc.pages.get(self.pdf.selected_page).cloned();
                                if let Some(page) = page {
                                    ui.horizontal(|ui| {
                                        ui.label(RichText::new(format!("Page {}", page.number)).font(regular(8.8)).color(t.faint));
                                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                            ui.label(RichText::new(format!("{} caractère(s)", page.text.chars().count())).font(regular(8.5)).color(t.faint));
                                        });
                                    });
                                    ui.add_space(2.0);
                                    ScrollArea::vertical().id_salt(("pdf_text", doc.id.clone())).auto_shrink([false, false]).max_height(sin.height() - 22.0).show(ui, |ui| {
                                        ui.set_width(sin.width() - 2.0);
                                        if page.text.trim().is_empty() {
                                            ui.add_space(24.0);
                                            ui.vertical_centered(|ui| {
                                                ui.label(RichText::new("Cette page n'a pas de couche de texte.").font(semibold(11.0)).color(t.muted));
                                                ui.label(RichText::new("Les pages scannées (images) demandent un OCR avant l'import.").font(regular(9.0)).color(t.faint));
                                            });
                                        } else {
                                            for (idx, para) in page.text.split("\n\n").enumerate() {
                                                let para = para.trim();
                                                if para.is_empty() {
                                                    continue;
                                                }
                                                let is_heading = idx == 0 && para.chars().count() <= 90 && !para.ends_with('.');
                                                ui.label(
                                                    RichText::new(para)
                                                        .font(if is_heading { semibold(13.0) } else { regular(10.6) })
                                                        .color(if is_heading { t.ink } else { Color32::from_rgb(62, 56, 78) }),
                                                );
                                                ui.add_space(7.0);
                                            }
                                        }
                                    });
                                }
                            });
                        });
                    });
                });
            });
        });
        if let Some(id) = choose {
            self.ws.selected_pdf_id = id;
            self.pdf.selected_page = 0;
        }
        if open_import {
            self.open_pdf_import();
        }
        if copy_page {
            if let Some(doc) = self.ws.pdf(&self.ws.selected_pdf_id) {
                if let Some(page) = doc.pages.get(self.pdf.selected_page.min(doc.pages.len().saturating_sub(1))) {
                    ui.ctx().copy_text(page.text.clone());
                    self.toast("Texte de la page copié.");
                }
            }
        }
        if let Some(idx) = page_pick {
            self.pdf.selected_page = idx;
        }
        if let Some(id) = remove {
            self.pdf_remove(&id);
        }
    }

    pub fn pdf_import_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let mut close = false;
        let mut import = false;
        let mut refresh = false;
        let mut navigate: Option<PathBuf> = None;
        let mut choose: Option<PathBuf> = None;
        let entries = self.pdf.entries.clone();
        let current_dir = self.pdf.browser_dir.clone();
        Modal::new(Id::new("pdf_import_modal"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(
                Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(250, 248, 255, 252))
                    .corner_radius(CornerRadius::same(20))
                    .inner_margin(Margin::same(22))
                    .stroke(Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(255, 255, 255, 255)))
                    .shadow(egui::epaint::Shadow { offset: [0, 18], blur: 48, spread: 0, color: Color32::from_rgba_unmultiplied(60, 50, 95, 55) }),
            )
            .show(ctx, |ui| {
                ui.set_width(680.0);
                ui.horizontal(|ui| {
                    let halo = Rect::from_min_size(ui.cursor().min, Vec2::splat(44.0));
                    ui.allocate_exact_size(Vec2::splat(44.0), Sense::hover());
                    ui.painter().rect_filled(halo, CornerRadius::same(12), Color32::from_rgba_unmultiplied(185, 166, 240, 64));
                    paint_icon(ui.painter(), halo.center(), 13.0, Icon::Pdf, t.accent.ink);
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Importer un PDF").font(semibold(20.0)).color(t.ink));
                        ui.label(RichText::new("Le fichier reste sur cet ordinateur. PDFCraft en lit le texte page par page.").font(regular(10.0)).color(t.muted));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                // quick folders
                ui.horizontal(|ui| {
                    let home = std::env::var_os("USERPROFILE").or_else(|| std::env::var_os("HOME")).map(PathBuf::from).unwrap_or_else(|| PathBuf::from("."));
                    for (label, name) in [("Téléchargements", "Downloads"), ("Documents", "Documents"), ("Bureau", "Desktop")] {
                        let p = home.join(name);
                        if p.is_dir() && small_pdf_button(ui, t, label).clicked() {
                            navigate = Some(p);
                        }
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if small_pdf_button(ui, t, "Dossier parent").clicked() {
                            if let Some(parent) = current_dir.parent() {
                                navigate = Some(parent.to_path_buf());
                            }
                        }
                    });
                });
                ui.add_space(6.0);
                ui.label(RichText::new(truncate(&current_dir.display().to_string(), 92)).font(regular(9.0)).color(t.faint)).on_hover_text(current_dir.display().to_string());
                let (list_rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 264.0), Sense::hover());
                ui.painter().rect_filled(list_rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
                ui.painter().rect_stroke(list_rect, CornerRadius::same(12), Stroke::new(1.0_f32, t.line), StrokeKind::Inside);
                let inner = list_rect.shrink2(Vec2::new(8.0, 8.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
                    ui.set_clip_rect(ui.clip_rect().intersect(inner));
                    ScrollArea::vertical().id_salt("pdf_browser").auto_shrink([false, false]).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        if entries.is_empty() {
                            ui.add_space(16.0);
                            ui.label(RichText::new("Aucun sous-dossier ni PDF ici. Utilisez le dossier parent ou collez un chemin ci-dessous.").font(regular(10.0)).color(t.faint));
                        }
                        for e in &entries {
                            let active = !e.is_dir && e.path.to_string_lossy() == self.pdf.browser_path;
                            let (r, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 36.0), Sense::click());
                            if active || resp.hovered() {
                                ui.painter().rect_filled(r, CornerRadius::same(8), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 170) });
                            }
                            if e.is_dir {
                                paint_icon(ui.painter(), Pos2::new(r.left() + 16.0, r.center().y), 8.0, Icon::Portfolio, t.accent.ink);
                            } else {
                                paint_icon(ui.painter(), Pos2::new(r.left() + 16.0, r.center().y), 8.0, Icon::Pdf, t.accent.ink);
                            }
                            ui.painter().text(Pos2::new(r.left() + 32.0, r.center().y), Align2::LEFT_CENTER, truncate(&e.name, 56), regular(10.2), t.ink);
                            if !e.is_dir {
                                ui.painter().text(Pos2::new(r.right() - 12.0, r.center().y), Align2::RIGHT_CENTER, human_size(e.size), regular(8.8), t.faint);
                            } else {
                                ui.painter().text(Pos2::new(r.right() - 12.0, r.center().y), Align2::RIGHT_CENTER, "dossier", regular(8.4), t.faint);
                            }
                            if resp.clicked() {
                                if e.is_dir {
                                    navigate = Some(e.path.clone());
                                } else {
                                    choose = Some(e.path.clone());
                                }
                            }
                        }
                    });
                });
                ui.add_space(8.0);
                form_label_local(ui, t, "Chemin du PDF");
                ui.horizontal(|ui| {
                    let resp = ui.add(
                        TextEdit::singleline(&mut self.pdf.browser_path)
                            .desired_width(ui.available_width() - 100.0)
                            .hint_text("C:\\Users\\…\\document.pdf"),
                    );
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        import = true;
                    }
                    if ghost_button(ui, t, "Lister", Some(Icon::Search)).clicked() {
                        refresh = true;
                    }
                });
                if let Some(err) = &self.pdf.error {
                    ui.add_space(4.0);
                    ui.label(RichText::new(err).font(regular(9.2)).color(Color32::from_rgb(184, 91, 96)));
                }
                ui.add_space(4.0);
                ui.label(
                    RichText::new("Formats : .pdf avec couche de texte. Les PDF scannés, les images et les fichiers protégés par mot de passe ne sont pas lus.")
                        .font(regular(8.8))
                        .color(t.faint),
                );
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Importer", Some(Icon::Upload)).clicked() {
                            import = true;
                        }
                    });
                });
            });
        if let Some(dir) = navigate {
            self.pdf.browser_dir = dir;
            self.pdf.error = None;
            self.browser_refresh();
        }
        if let Some(path) = choose {
            self.pdf.browser_path = path.to_string_lossy().to_string();
        }
        if refresh {
            let typed = self.pdf.browser_path.trim().trim_matches('"').to_string();
            let p = PathBuf::from(&typed);
            if p.is_dir() {
                self.pdf.browser_dir = p;
                self.pdf.error = None;
                self.browser_refresh();
            } else {
                self.pdf.error = Some("Ce chemin n'est pas un dossier. Choisissez un PDF dans la liste ou collez son chemin complet.".into());
            }
        }
        if close {
            self.modal = ModalKind::None;
        }
        if import {
            let typed = self.pdf.browser_path.trim().trim_matches('"').to_string();
            if typed.is_empty() {
                self.pdf.error = Some("Choisissez un PDF dans la liste ou collez son chemin complet.".into());
            } else {
                self.pdf_import_path(Path::new(&typed));
            }
        }
    }
}

fn form_label_local(ui: &mut Ui, t: &Theme, label: &str) {
    ui.label(RichText::new(label.to_uppercase()).font(semibold(8.4)).color(t.faint));
}

/// Turn the imported page text into one Wordcraft document. Kept separate so
/// the transformation is covered by a test without a window.
pub(crate) fn pdf_document_body(doc: &PdfDoc) -> String {
    let mut body = format!(
        "# {}\n\n> Importé avec PDFCraft depuis « {} » — {} page(s). Le texte est repris ; la mise en page, les colonnes et les images ne le sont pas.\n\n",
        doc.title,
        doc.file_name,
        doc.pages.len()
    );
    for page in &doc.pages {
        if page.text.trim().is_empty() {
            continue;
        }
        body.push_str(&format!("## Page {}\n\n{}\n\n", page.number, page.text.trim()));
    }
    body
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pdf_pages_become_wordcraft_sections() {
        let doc = PdfDoc {
            id: "d".into(),
            title: "Note".into(),
            file_name: "note.pdf".into(),
            path: String::new(),
            imported_at: 0,
            bytes: 100,
            note: String::new(),
            pages: vec![
                crate::pdf::PdfPage { number: 1, text: "Titre\n\nPremier paragraphe.".into() },
                crate::pdf::PdfPage { number: 2, text: String::new() },
                crate::pdf::PdfPage { number: 3, text: "Troisième page.".into() },
            ],
        };
        let body = pdf_document_body(&doc);
        assert!(body.starts_with("# Note"));
        assert!(body.contains("## Page 1"));
        assert!(body.contains("Premier paragraphe."));
        assert!(body.contains("## Page 3"));
        assert!(!body.contains("## Page 2"));
    }
}

fn small_pdf_button(ui: &mut Ui, t: &Theme, label: &str) -> egui::Response {
    let galley = ui.painter().layout_no_wrap(label.to_string(), regular(9.4), t.muted);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 20.0, 26.0), Sense::click());
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 190));
    }
    ui.painter().rect_stroke(rect, CornerRadius::same(8), Stroke::new(1.0_f32, t.line), StrokeKind::Inside);
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, t.muted);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}
