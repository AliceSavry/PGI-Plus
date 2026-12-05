//! WordCraft: a document page with the ArtCraft ribbon, a live Styles gallery,
//! a Navigation pane and an A4 print layout. The document body stays Markdown
//! so it round-trips through the project file; the page renders it with real
//! typography. Reference: <https://github.com/storytold/wordcraft>.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Id, Layout, Pos2, Rect, RichText, ScrollArea, Sense, Stroke,
    StrokeKind, TextEdit, Ui, Vec2,
};
use egui::text::{LayoutJob, TextFormat};

use crate::theme::{regular, semibold, Theme};
use crate::{App, WordTab};

const PAGE_W: f32 = 794.0;
const PAGE_H: f32 = 1123.0;
const TABS: [(WordTab, &str); 5] = [
    (WordTab::Home, "Accueil"),
    (WordTab::Insert, "Insertion"),
    (WordTab::Layout, "Disposition"),
    (WordTab::Review, "Révision"),
    (WordTab::View, "Affichage"),
];

fn tool(ui: &mut Ui, t: &Theme, label: &str, active: bool, tip: &str) -> bool {
    ui.add(
        egui::Button::new(RichText::new(label).font(semibold(10.0)).color(if active { t.accent.ink } else { t.ink }))
            .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 230) } else { Color32::TRANSPARENT })
            .stroke(Stroke::new(1.0, if active { t.accent.deep.gamma_multiply(0.5) } else { Color32::TRANSPARENT }))
            .corner_radius(CornerRadius::same(7))
            .min_size(Vec2::new(27.0, 26.0)),
    )
    .on_hover_text(tip)
    .clicked()
}

fn text_tool(ui: &mut Ui, t: &Theme, label: &str, tip: &str) -> bool {
    ui.add(
        egui::Button::new(RichText::new(label).font(regular(9.4)).color(t.ink))
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 120))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(6))
            .min_size(Vec2::new(24.0, 24.0)),
    )
    .on_hover_text(tip)
    .clicked()
}

fn sep(ui: &mut Ui, t: &Theme) {
    let (r, _) = ui.allocate_exact_size(Vec2::new(1.0, 32.0), Sense::hover());
    ui.painter().line_segment([r.center_top(), r.center_bottom()], Stroke::new(1.0, t.line));
    ui.add_space(5.0);
}

fn label_group(ui: &mut Ui, t: &Theme, text: &str) {
    ui.label(RichText::new(text).font(regular(7.4)).color(t.faint));
}

fn words(body: &str) -> usize {
    body.split_whitespace().filter(|w| !w.chars().all(|c| "#>-|*`".contains(c))).count()
}

fn headings(body: &str) -> Vec<(u8, String)> {
    body.lines()
        .filter_map(|l| {
            let t = l.trim_start();
            if let Some(rest) = t.strip_prefix("### ") {
                Some((3, strip_marks(rest)))
            } else if let Some(rest) = t.strip_prefix("## ") {
                Some((2, strip_marks(rest)))
            } else if let Some(rest) = t.strip_prefix("# ") {
                Some((1, strip_marks(rest)))
            } else {
                None
            }
        })
        .collect()
}

fn strip_marks(s: &str) -> String {
    s.replace("**", "").replace("__", "").replace('*', "").replace("~~", "")
}

fn inline_job(s: &str, size: f32, t: &Theme, base_color: Color32) -> LayoutJob {
    let mut job = LayoutJob::default();
    let fmt = TextFormat {
        font_id: regular(size),
        color: base_color,
        ..Default::default()
    };
    append_inline(&mut job, s, fmt, size, t);
    job
}

fn append_inline(job: &mut LayoutJob, s: &str, fmt: TextFormat, size: f32, t: &Theme) {
    let mut i = 0;
    let bytes = s.as_bytes();
    let mut plain = String::new();
    while i < s.len() {
        let rest = &s[i..];
        let marker = if rest.starts_with("**") {
            Some(("**", 2u8))
        } else if rest.starts_with("__") {
            Some(("__", 3u8))
        } else if rest.starts_with("~~") {
            Some(("~~", 4u8))
        } else if rest.starts_with("==") {
            Some(("==", 5u8))
        } else if rest.starts_with('*') {
            Some(("*", 1u8))
        } else if rest.starts_with('`') {
            Some(("`", 6u8))
        } else {
            None
        };
        if let Some((m, kind)) = marker {
            if let Some(end_rel) = rest[m.len()..].find(m) {
                if end_rel > 0 {
                    if !plain.is_empty() {
                        job.append(&plain, 0.0, fmt.clone());
                        plain.clear();
                    }
                    let inner = &rest[m.len()..m.len() + end_rel];
                    let mut f = fmt.clone();
                    match kind {
                        1 => f.italics = true,
                        2 => f.italics = true,
                        3 => f.underline = Stroke::new(1.0, f.color),
                        4 => f.strikethrough = Stroke::new(1.0, f.color),
                        5 => f.background = Color32::from_rgb(253, 240, 196),
                        6 => {
                            f.font_id = FontId::monospace(size * 0.9);
                            f.background = Color32::from_rgb(244, 242, 250);
                        }
                        _ => {}
                    }
                    append_inline(job, inner, f, size, t);
                    i += m.len() + end_rel + m.len();
                    continue;
                }
            }
        }
        if rest.starts_with('[') {
            if let Some(close) = rest.find("](") {
                if let Some(end) = rest[close + 2..].find(')') {
                    let label = &rest[1..close];
                    if !plain.is_empty() {
                        job.append(&plain, 0.0, fmt.clone());
                        plain.clear();
                    }
                    let mut f = fmt.clone();
                    f.color = t.accent.ink;
                    f.underline = Stroke::new(1.0, f.color);
                    job.append(label, 0.0, f);
                    i += close + 2 + end + 1;
                    continue;
                }
            }
        }
        let ch = rest.chars().next().unwrap();
        plain.push(ch);
        i += ch.len_utf8();
    }
    if !plain.is_empty() {
        job.append(&plain, 0.0, fmt);
    }
}

fn draw_galley(ui: &mut Ui, job: LayoutJob, width: f32, align: Align, fallback: Color32) {
    let galley = ui.fonts(|f| f.layout_job(job));
    let h = galley.size().y.max(4.0);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, h), Sense::hover());
    let x = match align {
        Align::Center => rect.left() + ((width - galley.size().x) * 0.5).max(0.0),
        Align::Max => rect.left() + (width - galley.size().x).max(0.0),
        _ => rect.left(),
    };
    ui.painter().galley(Pos2::new(x, rect.top()), galley, fallback);
}

fn draw_document(ui: &mut Ui, t: &Theme, body: &str, width: f32, scale: f32, watermark: bool) {
    if watermark {
        let galley = ui.fonts(|f| {
            let mut job = LayoutJob::default();
            job.append(
                "BROUILLON",
                0.0,
                TextFormat { font_id: semibold(74.0 * scale), color: Color32::from_rgba_unmultiplied(140, 150, 180, 38), ..Default::default() },
            );
            f.layout_job(job)
        });
        ui.painter().galley(
            Pos2::new(ui.min_rect().left() + (width - galley.size().x) * 0.5, ui.min_rect().top() + 320.0 * scale),
            galley,
            Color32::TRANSPARENT,
        );
    }
    let ink = Color32::from_rgb(52, 55, 71);
    let muted = Color32::from_rgb(86, 91, 112);
    let lines: Vec<&str> = body.lines().collect();
    let mut i = 0;
    while i < lines.len() {
        let raw = lines[i];
        let line = raw.trim_end();
        let align = if line.trim_start().starts_with(":::center ") {
            Align::Center
        } else if line.trim_start().starts_with(":::right ") {
            Align::Max
        } else {
            Align::Min
        };
        let line = if let Some(rest) = line.strip_prefix(":::center ") {
            rest
        } else if let Some(rest) = line.strip_prefix(":::right ") {
            rest
        } else {
            line
        };
        if line.trim().is_empty() {
            ui.add_space(7.0 * scale);
            i += 1;
            continue;
        }
        if line.trim() == "---" {
            let (r, _) = ui.allocate_exact_size(Vec2::new(width, 13.0 * scale), Sense::hover());
            ui.painter().line_segment(
                [Pos2::new(r.left() + width * 0.18, r.center().y), Pos2::new(r.right() - width * 0.18, r.center().y)],
                Stroke::new(1.0, t.line),
            );
            i += 1;
            continue;
        }
        if line.trim_start().starts_with("```") {
            i += 1;
            let mut code = String::new();
            while i < lines.len() && !lines[i].trim_start().starts_with("```") {
                code.push_str(lines[i]);
                code.push('\n');
                i += 1;
            }
            i += 1;
            let mut job = LayoutJob::default();
            job.append(
                &code,
                0.0,
                TextFormat { font_id: FontId::monospace(9.4 * scale), color: Color32::from_rgb(60, 62, 80), background: Color32::from_rgb(244, 242, 250), ..Default::default() },
            );
            draw_galley(ui, job, width, Align::Min, ink);
            ui.add_space(6.0 * scale);
            continue;
        }
        if line.trim_start().starts_with('|') {
            let mut block = Vec::new();
            while i < lines.len() && lines[i].trim_start().starts_with('|') {
                block.push(lines[i]);
                i += 1;
            }
            let rows: Vec<Vec<String>> = block.iter().map(|r| table_cells(r)).collect();
            let has_header = rows.len() >= 2 && rows[1].iter().all(|c| c.chars().all(|ch| ch == '-' || ch == ':' || ch == ' '));
            egui::Frame::new()
                .fill(Color32::from_rgb(249, 250, 253))
                .stroke(Stroke::new(1.0, Color32::from_rgb(226, 231, 242)))
                .corner_radius(CornerRadius::same(8))
                .inner_margin(egui::Margin::symmetric(10, 7))
                .show(ui, |ui| {
                    ui.set_width(width);
                    egui::Grid::new(("wc_table", i)).striped(true).spacing([18.0 * scale, 6.0 * scale]).show(ui, |ui| {
                        for (ri, row) in rows.iter().enumerate() {
                            if has_header && ri == 1 {
                                continue;
                            }
                            for cell in row {
                                let job = inline_job(&strip_marks(cell), 9.6 * scale, t, if has_header && ri == 0 { ink } else { muted });
                                ui.label(job);
                            }
                            ui.end_row();
                        }
                    });
                });
            ui.add_space(7.0 * scale);
            continue;
        }
        let trimmed = line.trim_start();
        if let Some(rest) = trimmed.strip_prefix("# ") {
            let job = inline_job(rest, 24.0 * scale, t, Color32::from_rgb(38, 42, 62));
            draw_galley(ui, job, width, align, ink);
            ui.add_space(7.0 * scale);
        } else if let Some(rest) = trimmed.strip_prefix("## ") {
            let job = inline_job(rest, 16.5 * scale, t, Color32::from_rgb(40, 46, 70));
            draw_galley(ui, job, width, align, ink);
            ui.add_space(5.0 * scale);
        } else if let Some(rest) = trimmed.strip_prefix("### ") {
            draw_galley(ui, inline_job(rest, 13.0 * scale, t, Color32::from_rgb(52, 58, 82)), width, align, ink);
            ui.add_space(4.0 * scale);
        } else if let Some(rest) = trimmed.strip_prefix("> ") {
            let inner_w = width - 18.0 * scale;
            let job = inline_job(rest, 10.6 * scale, t, Color32::from_rgb(63, 83, 120));
            let galley = ui.fonts(|f| f.layout_job(job));
            let h = galley.size().y + 16.0 * scale;
            let (r, _) = ui.allocate_exact_size(Vec2::new(width, h), Sense::hover());
            ui.painter().rect_filled(r, CornerRadius::same(6), Color32::from_rgb(238, 244, 255));
            ui.painter().rect_filled(Rect::from_min_size(r.min, Vec2::new(3.0, r.height())), CornerRadius::same(2), t.accent.deep);
            ui.painter().galley(Pos2::new(r.left() + 13.0 * scale, r.top() + 8.0 * scale), galley, ink);
            let _ = inner_w;
            ui.add_space(6.0 * scale);
        } else if let Some(rest) = trimmed.strip_prefix("- [x] ").or_else(|| trimmed.strip_prefix("- [X] ")) {
            draw_check(ui, t, rest, width, scale, true, ink);
        } else if let Some(rest) = trimmed.strip_prefix("- [ ] ") {
            draw_check(ui, t, rest, width, scale, false, ink);
        } else if let Some(rest) = trimmed.strip_prefix("- ").or_else(|| trimmed.strip_prefix("* ")) {
            draw_bullet(ui, t, rest, width, scale, ink, muted, None);
        } else if trimmed.chars().next().map(|c| c.is_ascii_digit()).unwrap_or(false) && trimmed.contains(". ") {
            let n = trimmed.split('.').next().unwrap_or("1").to_string();
            let rest = trimmed.split_once(". ").map(|x| x.1).unwrap_or(trimmed);
            draw_bullet(ui, t, rest, width, scale, ink, muted, Some(&n));
        } else if trimmed.starts_with("|") {
            draw_galley(ui, inline_job(trimmed, 10.5 * scale, t, muted), width, align, ink);
            ui.add_space(5.0 * scale);
        } else {
            draw_galley(ui, inline_job(trimmed, 10.8 * scale, t, muted), width, align, ink);
            ui.add_space(5.0 * scale);
        }
        i += 1;
    }
}

fn draw_bullet(ui: &mut Ui, t: &Theme, rest: &str, width: f32, scale: f32, ink: Color32, muted: Color32, number: Option<&str>) {
    let job = inline_job(rest, 10.8 * scale, t, muted);
    let galley = ui.fonts(|f| f.layout_job(job));
    let h = galley.size().y.max(14.0 * scale);
    let (r, _) = ui.allocate_exact_size(Vec2::new(width, h), Sense::hover());
    if let Some(n) = number {
        ui.painter().text(Pos2::new(r.left() + 3.0, r.top() + 1.0), Align2::LEFT_TOP, format!("{n}."), regular(10.0 * scale), t.accent.ink);
    } else {
        ui.painter().circle_filled(Pos2::new(r.left() + 5.0, r.top() + 7.0 * scale), 2.6 * scale, t.accent.deep);
    }
    ui.painter().galley(Pos2::new(r.left() + 19.0 * scale, r.top()), galley, ink);
    ui.add_space(3.5 * scale);
}

fn draw_check(ui: &mut Ui, t: &Theme, rest: &str, width: f32, scale: f32, checked: bool, ink: Color32) {
    let job = inline_job(rest, 10.8 * scale, t, if checked { Color32::from_rgb(120, 124, 142) } else { Color32::from_rgb(70, 75, 96) });
    let galley = ui.fonts(|f| f.layout_job(job));
    let h = galley.size().y.max(15.0 * scale);
    let (r, _) = ui.allocate_exact_size(Vec2::new(width, h), Sense::hover());
    let box_r = Rect::from_min_size(Pos2::new(r.left() + 1.0, r.top() + 1.5 * scale), Vec2::splat(11.0 * scale));
    if checked {
        ui.painter().rect_filled(box_r, CornerRadius::same(3), t.accent.deep);
        ui.painter().text(box_r.center(), Align2::CENTER_CENTER, "✓", semibold(7.5 * scale), Color32::from_rgb(45, 50, 70));
    } else {
        ui.painter().rect_stroke(box_r, CornerRadius::same(3), Stroke::new(1.1, t.faint), StrokeKind::Inside);
    }
    ui.painter().galley(Pos2::new(r.left() + 19.0 * scale, r.top()), galley, ink);
    ui.add_space(3.5 * scale);
}

fn table_cells(line: &str) -> Vec<String> {
    let mut v: Vec<String> = line.split('|').map(|c| c.trim().to_string()).collect();
    if v.first().map(|s| s.is_empty()).unwrap_or(false) {
        v.remove(0);
    }
    if v.last().map(|s| s.is_empty()).unwrap_or(false) {
        v.pop();
    }
    v
}

impl App {
    pub fn wordcraft_view(&mut self, ui: &mut Ui, t: &Theme) {
        if self.ws.pages.is_empty() {
            self.new_page();
        }
        if !self.ws.pages.iter().any(|p| p.id == self.ws.selected_page_id) {
            self.ws.selected_page_id = self.ws.pages[0].id.clone();
        }
        let Some(page) = self.ws.page(&self.ws.selected_page_id).cloned() else { return };
        let manager = self.people.iter().find(|p| p.id == self.ws.manager_id).map(|p| p.name.clone()).unwrap_or_default();
        let word_count = words(&page.body);
        let char_count = page.body.chars().count();
        let heading_list = headings(&page.body);

        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Wordcraft").font(semibold(23.0)).color(t.ink));
                ui.label(
                    RichText::new("Traitement de texte · page A4, styles, sommaire et mise en page, dans l'esprit d'ArtCraft WordCraft.")
                        .font(regular(10.0))
                        .color(t.muted),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if text_tool(ui, t, "Exporter .md", "Enregistrer le document en Markdown dans exports/") {
                    self.export_doc(&page);
                }
                if text_tool(ui, t, if self.docs.editing { "Aperçu" } else { "Modifier" }, "Basculer entre la page imprimée et l'édition") {
                    self.toggle_doc_edit(&page);
                }
                if text_tool(ui, t, "Modèles", "Partir d'un modèle de document") {
                    self.templates_kind = crate::TemplateKind::Doc;
                    self.modal = crate::ModalKind::Templates;
                }
                if text_tool(ui, t, "Nouveau", "Créer un document vierge") {
                    self.new_page();
                }
            });
        });
        ui.add_space(5.0);

        // ribbon
        let ribbon = Rect::from_min_size(ui.cursor().min, Vec2::new(ui.available_width(), 96.0));
        ui.painter().rect_filled(ribbon, CornerRadius::same(14), Color32::from_rgba_unmultiplied(255, 255, 255, 168));
        ui.painter().rect_stroke(ribbon, CornerRadius::same(14), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(ribbon.shrink2(Vec2::new(10.0, 6.0)), |ui| {
            ui.horizontal(|ui| {
                for (tab, label) in TABS {
                    let active = self.word.tab == tab;
                    let resp = ui.add(
                        egui::Button::new(
                            RichText::new(label)
                                .font(if active { semibold(10.0) } else { regular(10.0) })
                                .color(if active { t.accent.ink } else { t.muted }),
                        )
                        .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 220) } else { Color32::TRANSPARENT })
                        .stroke(Stroke::new(1.0, Color32::TRANSPARENT))
                        .corner_radius(CornerRadius::same(7))
                        .min_size(Vec2::new(70.0, 22.0)),
                    );
                    if resp.clicked() {
                        self.word.tab = tab;
                    }
                    if active {
                        let r = resp.rect;
                        ui.painter().line_segment(
                            [Pos2::new(r.left() + 13.0, r.bottom() + 3.0), Pos2::new(r.right() - 13.0, r.bottom() + 3.0)],
                            Stroke::new(2.0, t.accent.deep),
                        );
                    }
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(RichText::new(format!("{word_count} mots")).font(regular(8.5)).color(t.faint));
                });
            });
            ui.add_space(2.0);
            ui.horizontal(|ui| match self.word.tab {
                WordTab::Home => self.word_ribbon_home(ui, t, &page),
                WordTab::Insert => self.word_ribbon_insert(ui, t, &page),
                WordTab::Layout => self.word_ribbon_layout(ui, t),
                WordTab::Review => self.word_ribbon_review(ui, t, &page),
                WordTab::View => self.word_ribbon_view(ui, t),
            });
        });

        if self.word.show_find {
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("Rechercher").font(regular(9.0)).color(t.muted));
                ui.add(TextEdit::singleline(&mut self.word.find).desired_width(150.0));
                ui.label(RichText::new("Remplacer").font(regular(9.0)).color(t.muted));
                ui.add(TextEdit::singleline(&mut self.word.replace).desired_width(150.0));
                if text_tool(ui, t, "Remplacer tout", "Remplacer toutes les occurrences") {
                    self.doc_replace_all(&page);
                }
                if text_tool(ui, t, "Fermer", "Fermer la recherche") {
                    self.word.show_find = false;
                }
            });
        }
        ui.add_space(7.0);

        let bottom = 44.0;
        let body_h = (ui.available_height() - bottom).max(180.0);
        let nav_w = if self.word.nav { 196.0 } else { 0.0 };
        ui.horizontal_top(|ui| {
            if self.word.nav {
                ui.allocate_ui_with_layout(Vec2::new(nav_w, body_h), Layout::top_down(Align::Min), |ui| {
                    self.word_nav(ui, t, &page, &heading_list, body_h);
                });
                ui.add_space(10.0);
            }
            let page_area = ui.available_width();
            ui.allocate_ui_with_layout(Vec2::new(page_area, body_h), Layout::top_down(Align::Min), |ui| {
                self.word_page(ui, t, &page, &manager, body_h);
            });
        });

        ui.add_space(4.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("● Prêt", ).font(regular(8.2)).color(t.faint));
            ui.add_space(6.0);
            ui.label(RichText::new(format!("{} mots · {} caractères", word_count, char_count)).font(regular(8.2)).color(t.faint));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new("Français (France) · Enregistré automatiquement").font(regular(8.2)).color(t.faint));
                ui.add_space(8.0);
                if ui.add(egui::Button::new(RichText::new("+").color(t.muted)).frame(false).min_size(Vec2::splat(16.0))).clicked() {
                    self.word.zoom = (self.word.zoom + 0.05).clamp(0.5, 1.4);
                }
                ui.label(RichText::new(format!("{:.0} %", self.word.zoom * 100.0)).font(regular(8.2)).color(t.muted));
                if ui.add(egui::Button::new(RichText::new("−").color(t.muted)).frame(false).min_size(Vec2::splat(16.0))).clicked() {
                    self.word.zoom = (self.word.zoom - 0.05).clamp(0.5, 1.4);
                }
            });
        });
    }

    // -------------------------------------------------------------- ribbons

    fn word_ribbon_home(&mut self, ui: &mut Ui, t: &Theme, page: &crate::model::Page) {
        label_group(ui, t, "Styles");
        ui.add_space(2.0);
        let styles = [("Normal", ""), ("Titre 1", "# "), ("Titre 2", "## "), ("Titre 3", "### "), ("Citation", "> ")];
        for (name, prefix) in styles {
            let active = self.selection_lines_start_with(page, prefix);
            let (rect, resp) = ui.allocate_exact_size(Vec2::new(if name == "Normal" { 52.0 } else { 54.0 }, 34.0), Sense::click());
            let hover = resp.hovered();
            ui.painter().rect_filled(rect, CornerRadius::same(6), if active { Color32::from_rgba_unmultiplied(255, 255, 255, 235) } else if hover { Color32::from_rgba_unmultiplied(255, 255, 255, 150) } else { Color32::TRANSPARENT });
            let (size, weight) = match prefix {
                "# " => (12.5, true),
                "## " => (10.5, true),
                "### " => (9.2, true),
                "> " => (8.6, false),
                _ => (9.0, false),
            };
            ui.painter().text(rect.center(), Align2::CENTER_CENTER, name, if weight { semibold(size) } else { regular(size) }, if prefix == "> " { t.muted } else { t.ink });
            if resp.clicked() {
                self.doc_apply_block(prefix);
            }
        }
        sep(ui, t);
        label_group(ui, t, "Police");
        ui.add_space(2.0);
        if tool(ui, t, "B", self.selection_wrapped(page, "**"), "Gras (Ctrl+B)") {
            self.doc_wrap_inline("**");
        }
        if tool(ui, t, "I", self.selection_wrapped(page, "*"), "Italique (Ctrl+I)") {
            self.doc_wrap_inline("*");
        }
        if tool(ui, t, "U", self.selection_wrapped(page, "__"), "Souligné") {
            self.doc_wrap_inline("__");
        }
        if tool(ui, t, "S", self.selection_wrapped(page, "~~"), "Barré") {
            self.doc_wrap_inline("~~");
        }
        if tool(ui, t, "🖍", self.selection_wrapped(page, "=="), "Surligner") {
            self.doc_wrap_inline("==");
        }
        sep(ui, t);
        label_group(ui, t, "Paragraphe");
        ui.add_space(2.0);
        for (label, prefix, tip) in [("⯐", "", "Aligner à gauche"), ("≡", ":::center ", "Centrer"), ("⯑", ":::right ", "Aligner à droite")] {
            if tool(ui, t, label, self.selection_lines_start_with(page, prefix) && !prefix.is_empty(), tip) {
                self.doc_apply_block(prefix);
            }
        }
        if text_tool(ui, t, "• Liste", "Puces") {
            self.doc_toggle_prefix("- ");
        }
        if text_tool(ui, t, "1. Liste", "Numérotation") {
            self.doc_toggle_prefix("1. ");
        }
        if text_tool(ui, t, "⌫ Format", "Effacer la mise en forme") {
            self.doc_apply_block("");
        }
    }

    fn word_ribbon_insert(&mut self, ui: &mut Ui, t: &Theme, page: &crate::model::Page) {
        label_group(ui, t, "Insérer");
        ui.add_space(2.0);
        if text_tool(ui, t, "Tableau", "Insérer un tableau 3 × 3") {
            self.doc_insert(page, "\n| Colonne 1 | Colonne 2 | Colonne 3 |\n|---|---|---|\n|  |  |  |\n|  |  |  |\n");
        }
        if text_tool(ui, t, "Lien", "Insérer un lien") {
            self.doc_insert(page, "[texte du lien](https://exemple.fr)");
        }
        if text_tool(ui, t, "Image", "Insérer un emplacement d'image") {
            self.doc_insert(page, "\n![Illustration](image.png)\n");
        }
        if text_tool(ui, t, "Saut de page", "Insérer un saut de page") {
            self.doc_insert(page, "\n---\n");
        }
        if text_tool(ui, t, "Encadré", "Insérer une citation encadrée") {
            self.doc_insert(page, "\n> Votre citation ici.\n");
        }
        if text_tool(ui, t, "Liste de tâches", "Insérer une liste de tâches") {
            self.doc_insert(page, "\n- [ ] Première action\n- [ ] Deuxième action\n");
        }
        sep(ui, t);
        label_group(ui, t, "Modèles");
        ui.add_space(2.0);
        if text_tool(ui, t, "Parcourir les modèles", "Ouvrir la galerie de modèles Wordcraft") {
            self.templates_kind = crate::TemplateKind::Doc;
            self.modal = crate::ModalKind::Templates;
        }
        if text_tool(ui, t, "Page vierge", "Nouveau document") {
            self.new_page();
        }
    }

    fn word_ribbon_layout(&mut self, ui: &mut Ui, t: &Theme) {
        label_group(ui, t, "Mise en page");
        ui.add_space(2.0);
        for (label, margin, tip) in [("Normale", 1.0, "Marges normales"), ("Étroite", 0.7, "Marges étroites"), ("Large", 1.35, "Marges larges")] {
            if text_tool(ui, t, label, tip) {
                self.word.margin = margin;
            }
        }
        if text_tool(ui, t, "Paysage", "Basculer en orientation paysage") {
            self.word.landscape = !self.word.landscape;
        }
        if text_tool(ui, t, "Filigrane", "Afficher un filigrane BROUILLON") {
            self.word.watermark = !self.word.watermark;
        }
        sep(ui, t);
        label_group(ui, t, "Affichage");
        ui.add_space(2.0);
        if tool(ui, t, "Règle", self.word.ruler, "Afficher la règle") {
            self.word.ruler = !self.word.ruler;
        }
        if tool(ui, t, "Volet", self.word.nav, "Afficher le volet de navigation") {
            self.word.nav = !self.word.nav;
        }
        if tool(ui, t, "Web", self.word.web, "Mode page web") {
            self.word.web = !self.word.web;
        }
        if tool(ui, t, "Brouillon", self.word.draft_mode, "Mode brouillon") {
            self.word.draft_mode = !self.word.draft_mode;
        }
        sep(ui, t);
        for z in [0.7f32, 0.85, 1.0, 1.2] {
            if text_tool(ui, t, &format!("{:.0} %", z * 100.0), "Choisir le zoom") {
                self.word.zoom = z;
            }
        }
    }

    fn word_ribbon_review(&mut self, ui: &mut Ui, t: &Theme, page: &crate::model::Page) {
        label_group(ui, t, "Statistiques");
        ui.add_space(2.0);
        let w = words(&page.body);
        let c = page.body.chars().count();
        let reading = (w as f32 / 200.0).max(1.0).round() as i64;
        ui.label(RichText::new(format!("{} mots", w)).font(semibold(11.0)).color(t.ink));
        ui.label(RichText::new(format!("{} caractères", c)).font(regular(9.0)).color(t.muted));
        ui.label(RichText::new(format!("~{} min de lecture", reading)).font(regular(9.0)).color(t.muted));
        sep(ui, t);
        label_group(ui, t, "Vérifier");
        ui.add_space(2.0);
        if text_tool(ui, t, "Rechercher", "Rechercher et remplacer") {
            self.word.show_find = !self.word.show_find;
        }
        if text_tool(ui, t, "Orthographe", "Vérifier les répétitions et doubles espaces") {
            let issues = simple_spelling(&page.body);
            let msg = if issues == 0 { "Aucune répétition évidente.".to_string() } else { format!("{} point(s) à relire : mots répétés ou doubles espaces.", issues) };
            self.toast(&msg);
        }
        if text_tool(ui, t, "Statistiques", "Afficher les statistiques du document") {
            let pages = ((page.body.lines().count() as f32) / 42.0).ceil().max(1.0) as i64;
            let msg = format!("{} mots · {} caractères · ~{} page(s).", w, c, pages);
            self.toast(&msg);
        }
        if text_tool(ui, t, "Tout sélectionner", "Sélectionner le document") {
            self.word.sel = (0, page.body.chars().count());
        }
    }

    fn word_ribbon_view(&mut self, ui: &mut Ui, t: &Theme) {
        label_group(ui, t, "Affichage");
        ui.add_space(2.0);
        if tool(ui, t, "Page", !self.word.web && !self.word.draft_mode, "Mode page imprimée") {
            self.word.web = false;
            self.word.draft_mode = false;
        }
        if tool(ui, t, "Web", self.word.web, "Mode page web") {
            self.word.web = true;
            self.word.draft_mode = false;
        }
        if tool(ui, t, "Brouillon", self.word.draft_mode, "Mode brouillon") {
            self.word.draft_mode = true;
            self.word.web = false;
        }
        sep(ui, t);
        label_group(ui, t, "Aides");
        ui.add_space(2.0);
        if tool(ui, t, "Volet", self.word.nav, "Volet de navigation") {
            self.word.nav = !self.word.nav;
        }
        if tool(ui, t, "Règle", self.word.ruler, "Règle horizontale") {
            self.word.ruler = !self.word.ruler;
        }
        if tool(ui, t, "Filigrane", self.word.watermark, "Filigrane BROUILLON") {
            self.word.watermark = !self.word.watermark;
        }
        sep(ui, t);
        label_group(ui, t, "Zoom");
        ui.add_space(2.0);
        if text_tool(ui, t, "−", "Réduire") {
            self.word.zoom = (self.word.zoom - 0.1).clamp(0.5, 1.4);
        }
        ui.label(RichText::new(format!("{:.0} %", self.word.zoom * 100.0)).font(regular(9.0)).color(t.muted));
        if text_tool(ui, t, "+", "Agrandir") {
            self.word.zoom = (self.word.zoom + 0.1).clamp(0.5, 1.4);
        }
        if text_tool(ui, t, "Ajuster", "Ajuster à la largeur") {
            self.word.zoom = 1.0;
        }
    }

    // ------------------------------------------------------------- nav pane

    fn word_nav(&mut self, ui: &mut Ui, t: &Theme, page: &crate::model::Page, heading_list: &[(u8, String)], height: f32) {
        let rect = Rect::from_min_size(ui.cursor().min, Vec2::new(ui.available_width(), height));
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 160));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        let inner = rect.shrink(9.0);
        ui.allocate_ui_at_rect(inner, |ui| {
            ui.set_clip_rect(ui.clip_rect().intersect(inner));
            ui.label(RichText::new("Documents").font(semibold(10.0)).color(t.muted));
            ui.add_space(3.0);
            let mut switch_to = None;
            ScrollArea::vertical().id_salt("wc_pages").max_height(150.0).auto_shrink([false, false]).show(ui, |ui| {
                for p in &self.ws.pages {
                    let active = p.id == page.id;
                    let (r, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 25.0), Sense::click());
                    if active {
                        ui.painter().rect_filled(r, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 220));
                    } else if resp.hovered() {
                        ui.painter().rect_filled(r, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 110));
                    }
                    ui.painter().text(Pos2::new(r.left() + 5.0, r.center().y), Align2::LEFT_CENTER, &p.emoji, regular(9.5), t.ink);
                    ui.painter().text(Pos2::new(r.left() + 23.0, r.center().y), Align2::LEFT_CENTER, truncate(&p.title, 22), regular(8.8), if active { t.accent.ink } else { t.ink });
                    if resp.clicked() {
                        switch_to = Some(p.id.clone());
                    }
                }
            });
            if let Some(id) = switch_to {
                self.ws.selected_page_id = id;
                self.docs.editing = false;
            }
            ui.add_space(4.0);
            if text_tool(ui, t, "+ Nouveau document", "Créer un document vierge") {
                self.new_page();
            }
            ui.add_space(6.0);
            ui.separator();
            ui.label(RichText::new("Navigation").font(semibold(10.0)).color(t.muted));
            ui.add_space(2.0);
            ScrollArea::vertical().id_salt("wc_headings").max_height((height - 330.0).max(70.0)).auto_shrink([false, false]).show(ui, |ui| {
                if heading_list.is_empty() {
                    ui.label(RichText::new("Aucun titre. Utilisez Titre 1 ou Titre 2.").font(regular(8.0)).color(t.faint));
                }
                for (level, text) in heading_list {
                    let indent = (*level as f32 - 1.0) * 9.0;
                    ui.horizontal(|ui| {
                        ui.add_space(indent);
                        let color = if *level == 1 { t.ink } else { t.muted };
                        ui.label(RichText::new(truncate(text, 24)).font(if *level == 1 { semibold(8.6) } else { regular(8.2) }).color(color));
                    });
                }
            });
            ui.add_space(6.0);
            ui.separator();
            let w = words(&page.body);
            ui.label(RichText::new(format!("{} mots · ~{} pages", w, ((w as f32 / 380.0).ceil() as i64).max(1))).font(regular(8.0)).color(t.faint));
            ui.add_space(3.0);
            ui.label(RichText::new("Mise en page").font(semibold(9.0)).color(t.muted));
            ui.label(RichText::new("A4 · portrait · marges normales").font(regular(7.8)).color(t.faint));
        });
    }

    // -------------------------------------------------------------- page

    fn word_page(&mut self, ui: &mut Ui, t: &Theme, page: &crate::model::Page, manager: &str, height: f32) {
        let portrait_w = PAGE_W;
        let portrait_h = PAGE_H;
        let (base_w, base_h) = if self.word.landscape { (portrait_h, portrait_w) } else { (portrait_w, portrait_h) };
        let area = ui.available_width();
        let fit = ((area - 26.0) / base_w).clamp(0.42, 1.05);
        let scale = fit * self.word.zoom;
        let page_w = base_w * scale;
        let page_h = base_h * scale;
        let margin = 64.0 * scale * self.word.margin;

        // rough content height so a long document grows instead of being clipped
        let chars_per_line = ((page_w - 2.0 * margin) / (5.6 * scale)).max(24.0);
        let mut est_lines = 0.0;
        for l in page.body.lines() {
            let len = l.chars().count() as f32;
            est_lines += (len / chars_per_line).ceil().max(1.0) + 0.35;
        }
        let content_h = est_lines * 16.0 * scale + margin * 2.0 + 40.0;
        let sheet_h = content_h.max(page_h);

        ScrollArea::vertical()
            .id_salt("wc_page_scroll")
            .auto_shrink([false, false])
            .max_height(height)
            .show(ui, |ui| {
                ui.set_width(area);
                if self.word.ruler && !self.word.web && !self.word.draft_mode {
                    let (r, _) = ui.allocate_exact_size(Vec2::new(area, 20.0), Sense::hover());
                    let left = r.left() + (area - page_w) * 0.5;
                    ui.painter().rect_filled(Rect::from_min_size(Pos2::new(left, r.top()), Vec2::new(page_w, 20.0)), CornerRadius::same(4), Color32::from_rgba_unmultiplied(255, 255, 255, 190));
                    for k in 0..=(page_w / (26.0 * scale)).floor() as i32 {
                        let x = left + k as f32 * 26.0 * scale;
                        let tall = k % 4 == 0;
                        ui.painter().line_segment([Pos2::new(x, r.bottom() - if tall { 9.0 } else { 5.0 }), Pos2::new(x, r.bottom() - 1.0)], Stroke::new(1.0, t.faint));
                        if tall {
                            ui.painter().text(Pos2::new(x + 2.0, r.top() + 2.0), Align2::LEFT_TOP, format!("{}", k / 4 + 1), regular(6.0), t.faint);
                        }
                    }
                    ui.add_space(4.0);
                }
                ui.horizontal(|ui| {
                    let side = ((area - page_w) * 0.5).max(0.0);
                    ui.add_space(side);
                    let (sheet, resp) = ui.allocate_exact_size(Vec2::new(page_w, sheet_h), Sense::click());
                    // shadow and paper
                    ui.painter().rect_filled(sheet.translate(Vec2::new(3.0, 5.0)), CornerRadius::same(3), Color32::from_rgba_unmultiplied(90, 100, 130, 22));
                    ui.painter().rect_filled(sheet, CornerRadius::same(2), Color32::from_rgb(255, 254, 253));
                    ui.painter().rect_stroke(sheet, CornerRadius::same(2), Stroke::new(1.0, Color32::from_rgb(231, 231, 238)), StrokeKind::Inside);
                    if self.word.watermark {
                        let galley = ui.fonts(|f| {
                            let mut job = LayoutJob::default();
                            job.append("BROUILLON", 0.0, TextFormat { font_id: semibold(80.0 * scale), color: Color32::from_rgba_unmultiplied(120, 130, 170, 34), ..Default::default() });
                            f.layout_job(job)
                        });
                        ui.painter().galley(Pos2::new(sheet.center().x - galley.size().x * 0.5, sheet.top() + sheet.height() * 0.42), galley, Color32::TRANSPARENT);
                    }
                    let inner = sheet.shrink2(Vec2::new(margin, margin * 0.82));
                    if self.word.web || self.word.draft_mode {
                        // A continuous web/draft column: no shadow, wider text.
                        ui.painter().rect_filled(sheet, CornerRadius::same(8), Color32::TRANSPARENT);
                    }
                    if self.docs.editing {
                        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)));
                        child.set_clip_rect(inner);
                        let mut draft = self.docs.draft.clone();
                        let out = TextEdit::multiline(&mut draft)
                            .id(Id::new("wc_editor"))
                            .frame(false)
                            .desired_width(inner.width())
                            .desired_rows(30)
                            .font(regular(10.6 * scale))
                            .text_color(Color32::from_rgb(52, 55, 71))
                            .margin(Vec2::ZERO)
                            .show(&mut child);
                        if out.response.changed() {
                            self.docs.draft = draft.clone();
                            if let Some(p) = self.ws.pages.iter_mut().find(|p| p.id == page.id) {
                                p.body = draft.clone();
                                p.updated_at = crate::model::now_ms();
                            }
                            self.mark_changed();
                        }
                        if let Some(range) = out.cursor_range {
                            let a = range.primary.ccursor.index.min(range.secondary.ccursor.index);
                            let b = range.primary.ccursor.index.max(range.secondary.ccursor.index);
                            self.word.sel = (a, b);
                        }
                        // page number + word count at the foot of the paper
                        if sheet_h > page_h + 2.0 {
                            draw_page_breaks(ui, t, sheet, page_h, scale);
                        }
                    } else {
                        let mut child = ui.new_child(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)));
                        child.set_clip_rect(inner);
                        draw_document(&mut child, t, &page.body, inner.width(), scale, self.word.watermark);
                        let pages = (sheet_h / page_h).ceil().max(1.0) as i32;
                        for k in 1..pages {
                            let y = sheet.top() + k as f32 * page_h;
                            if y < sheet.bottom() - 2.0 {
                                ui.painter().line_segment(
                                    [Pos2::new(sheet.left() + 12.0, y), Pos2::new(sheet.right() - 12.0, y)],
                                    Stroke::new(1.0, Color32::from_rgb(236, 236, 243)),
                                );
                            }
                        }
                        ui.painter().text(
                            Pos2::new(sheet.center().x, sheet.bottom() - margin * 0.35),
                            Align2::CENTER_CENTER,
                            "Projet Plus · Wordcraft",
                            regular(7.0 * scale),
                            Color32::from_rgb(170, 173, 190),
                        );
                    }
                    if resp.double_clicked() {
                        self.toggle_doc_edit(page);
                    }
                });
                ui.add_space(10.0);
            });
        let _ = manager;
    }

    // ------------------------------------------------------------- commands

    fn toggle_doc_edit(&mut self, page: &crate::model::Page) {
        if self.docs.editing {
            // commit draft now
            let draft = self.docs.draft.clone();
            if let Some(p) = self.ws.pages.iter_mut().find(|p| p.id == page.id) {
                p.body = draft;
                p.updated_at = crate::model::now_ms();
            }
            self.docs.editing = false;
            self.mark_changed();
        } else {
            self.docs.draft = page.body.clone();
            self.docs.editing = true;
            self.word.sel = (0, 0);
        }
    }

    fn doc_text(&self, page: &crate::model::Page) -> String {
        if self.docs.editing {
            self.docs.draft.clone()
        } else {
            page.body.clone()
        }
    }

    fn set_doc_text(&mut self, page: &crate::model::Page, body: String) {
        if self.docs.editing {
            self.docs.draft = body.clone();
        }
        if let Some(p) = self.ws.pages.iter_mut().find(|p| p.id == page.id) {
            p.body = body;
            p.updated_at = crate::model::now_ms();
        }
        self.mark_changed();
    }

    fn doc_insert(&mut self, page: &crate::model::Page, text: &str) {
        if !self.docs.editing && self.word.sel.0 == self.word.sel.1 {
            self.docs.draft = page.body.clone();
            self.docs.editing = true;
            self.toast("Passez en modification, placez le curseur, puis insérez.");
            return;
        }
        let mut body = self.doc_text(page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        let start = char_to_byte(&body, a);
        let end = char_to_byte(&body, b);
        body.replace_range(start..end, text);
        self.word.sel = (a + text.chars().count(), a + text.chars().count());
        self.docs.editing = true;
        self.docs.draft = body.clone();
        self.set_doc_text(page, body);
    }

    fn doc_wrap_inline(&mut self, marker: &str) {
        let Some(page) = self.ws.page(&self.ws.selected_page_id).cloned() else { return };
        if !self.docs.editing && self.word.sel.0 == self.word.sel.1 {
            self.docs.draft = page.body.clone();
            self.docs.editing = true;
            self.toast("Sélectionnez le texte à mettre en forme dans la page.");
            return;
        }
        let mut body = self.doc_text(&page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        let start = char_to_byte(&body, a);
        let end = char_to_byte(&body, b);
        let selected = body[start..end].to_string();
        if selected.starts_with(marker) && selected.ends_with(marker) && selected.chars().count() >= marker.chars().count() * 2 {
            let inner = &selected[marker.len()..selected.len() - marker.len()];
            body.replace_range(start..end, inner);
            self.word.sel = (a, b - marker.chars().count() * 2);
        } else {
            let wrapped = format!("{marker}{selected}{marker}");
            body.replace_range(start..end, &wrapped);
            if selected.is_empty() {
                let m = marker.chars().count();
                self.word.sel = (a + m, a + m);
            } else {
                self.word.sel = (a, b + marker.chars().count() * 2);
            }
        }
        self.docs.editing = true;
        self.docs.draft = body.clone();
        self.set_doc_text(&page, body);
    }

    fn doc_apply_block(&mut self, prefix: &str) {
        let Some(page) = self.ws.page(&self.ws.selected_page_id).cloned() else { return };
        if !self.docs.editing && self.word.sel.0 == self.word.sel.1 {
            self.docs.draft = page.body.clone();
            self.docs.editing = true;
            self.toast("Sélectionnez un paragraphe dans la page pour appliquer un style.");
            return;
        }
        let mut body = self.doc_text(&page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        let (line_start, line_end) = line_bounds(&body, a, b);
        let block: String = body[line_start..line_end].to_string();
        let mut out = Vec::new();
        for line in block.lines() {
            let mut l = line.trim_start().to_string();
            for p in ["# ", "## ", "### ", "> ", "- ", "1. ", ":::center ", ":::right "] {
                if l.starts_with(p) {
                    l = l[p.len()..].to_string();
                }
            }
            if !prefix.is_empty() {
                l = format!("{prefix}{l}");
            }
            out.push(l);
        }
        let mut replacement = out.join("\n");
        if block.ends_with('\n') {
            replacement.push('\n');
        }
        body.replace_range(line_start..line_end, &replacement);
        self.docs.editing = true;
        self.docs.draft = body.clone();
        self.set_doc_text(&page, body);
    }

    fn doc_toggle_prefix(&mut self, prefix: &str) {
        let Some(page) = self.ws.page(&self.ws.selected_page_id).cloned() else { return };
        if !self.docs.editing && self.word.sel.0 == self.word.sel.1 {
            self.docs.draft = page.body.clone();
            self.docs.editing = true;
            self.toast("Sélectionnez les lignes à transformer en liste.");
            return;
        }
        let mut body = self.doc_text(&page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        let (line_start, line_end) = line_bounds(&body, a, b);
        let block: String = body[line_start..line_end].to_string();
        let all = block.lines().filter(|l| !l.trim().is_empty()).all(|l| l.trim_start().starts_with(prefix));
        let mut out = Vec::new();
        for line in block.lines() {
            if line.trim().is_empty() {
                out.push(line.to_string());
                continue;
            }
            if all {
                let l = line.trim_start();
                out.push(l[prefix.len().min(l.len())..].to_string());
            } else {
                out.push(format!("{prefix}{}", line.trim_start()));
            }
        }
        let mut replacement = out.join("\n");
        if block.ends_with('\n') {
            replacement.push('\n');
        }
        body.replace_range(line_start..line_end, &replacement);
        self.docs.editing = true;
        self.docs.draft = body.clone();
        self.set_doc_text(&page, body);
    }

    fn doc_replace_all(&mut self, page: &crate::model::Page) {
        let find = self.word.find.clone();
        if find.is_empty() {
            return;
        }
        let mut body = self.doc_text(page);
        let count = body.matches(&find).count();
        body = body.replace(&find, &self.word.replace);
        self.docs.editing = true;
        self.docs.draft = body.clone();
        self.set_doc_text(page, body);
        self.toast(&format!("{} remplacement(s).", count));
    }

    fn export_doc(&mut self, page: &crate::model::Page) {
        let dir = std::path::Path::new("exports");
        let _ = std::fs::create_dir_all(dir);
        let slug: String = page
            .title
            .chars()
            .map(|c| if c.is_alphanumeric() { c.to_ascii_lowercase() } else { '-' })
            .collect();
        let path = dir.join(format!("{}.md", slug.trim_matches('-')));
        match std::fs::write(&path, &page.body) {
            Ok(_) => self.toast(&format!("Document exporté : {}.", path.display())),
            Err(e) => self.toast(&format!("Export impossible : {e}")),
        }
    }

    fn selection_wrapped(&self, page: &crate::model::Page, marker: &str) -> bool {
        let body = self.doc_text(page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        if a == b {
            return false;
        }
        let start = char_to_byte(&body, a);
        let end = char_to_byte(&body, b);
        body[start..end].starts_with(marker) && body[start..end].ends_with(marker)
    }

    fn selection_lines_start_with(&self, page: &crate::model::Page, prefix: &str) -> bool {
        let body = self.doc_text(page);
        let (a, b) = clamp_sel(&body, self.word.sel);
        let (s, e) = line_bounds(&body, a, b);
        let block = &body[s..e];
        if prefix.is_empty() {
            return block.lines().all(|l| !["# ", "## ", "### ", "> "].iter().any(|p| l.trim_start().starts_with(p)));
        }
        block.lines().filter(|l| !l.trim().is_empty()).all(|l| l.trim_start().starts_with(prefix))
    }
}

fn clamp_sel(body: &str, sel: (usize, usize)) -> (usize, usize) {
    let n = body.chars().count();
    (sel.0.min(n), sel.1.min(n))
}

fn char_to_byte(s: &str, chars: usize) -> usize {
    s.char_indices().nth(chars).map(|(i, _)| i).unwrap_or(s.len())
}

fn line_bounds(body: &str, a: usize, b: usize) -> (usize, usize) {
    let start = body[..char_to_byte(body, a)].rfind('\n').map(|i| i + 1).unwrap_or(0);
    let end_char = if b == a { a } else { b };
    let end_byte = char_to_byte(body, end_char);
    let end = body[end_byte..].find('\n').map(|i| end_byte + i).unwrap_or(body.len());
    (start, end)
}

fn draw_page_breaks(ui: &mut Ui, _t: &Theme, sheet: Rect, page_h: f32, _scale: f32) {
    let mut y = sheet.top() + page_h;
    while y < sheet.bottom() - 2.0 {
        ui.painter().line_segment(
            [Pos2::new(sheet.left() + 12.0, y), Pos2::new(sheet.right() - 12.0, y)],
            Stroke::new(1.0, Color32::from_rgb(236, 236, 243)),
        );
        y += page_h;
    }
}

fn simple_spelling(body: &str) -> usize {
    let mut issues = 0;
    for line in body.lines() {
        if line.contains("  ") {
            issues += 1;
        }
        let ws: Vec<String> = line.split_whitespace().map(|w| w.to_lowercase()).collect();
        for w in ws.windows(2) {
            if w[0].len() > 3 && w[0] == w[1] {
                issues += 1;
            }
        }
    }
    issues
}

fn truncate(s: &str, n: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    if chars.len() <= n {
        s.to_string()
    } else {
        format!("{}…", chars[..n].iter().collect::<String>())
    }
}
