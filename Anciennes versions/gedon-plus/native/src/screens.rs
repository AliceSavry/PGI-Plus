use crate::platform_fs::VirtualPath;
use crate::app::*;
use crate::model::*;
use crate::store::{physical_segments, sha256_bytes};
use crate::theme::{
    self, bold, card, mono, primary_button, secondary_button, ui_text, Palette, FONT_BOLD,
};
use chrono::{Datelike, Local};
use eframe::egui::{self, Align, Color32, FontFamily, FontId, Layout, RichText, Stroke};
use std::collections::{BTreeMap, HashSet};
use std::path::PathBuf;
use std::sync::Arc;

// ---------------------------------------------------------------------------
// Painting helpers
// ---------------------------------------------------------------------------

fn truncate_chars(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        s.to_string()
    } else {
        let mut out: String = s.chars().take(max.saturating_sub(1)).collect();
        out.push('…');
        out
    }
}

fn paint_text(
    ui: &egui::Ui,
    pos: egui::Pos2,
    text: &str,
    size: f32,
    color: Color32,
    bold_font: bool,
) {
    ui.painter().text(
        pos,
        egui::Align2::LEFT_CENTER,
        text,
        FontId::new(
            size,
            if bold_font {
                FontFamily::Name(Arc::from(FONT_BOLD))
            } else {
                FontFamily::Proportional
            },
        ),
        color,
    );
}

fn paint_right_text(
    ui: &egui::Ui,
    pos: egui::Pos2,
    text: &str,
    size: f32,
    color: Color32,
    bold_font: bool,
) {
    ui.painter().text(
        pos,
        egui::Align2::RIGHT_CENTER,
        text,
        FontId::new(
            size,
            if bold_font {
                FontFamily::Name(Arc::from(FONT_BOLD))
            } else {
                FontFamily::Proportional
            },
        ),
        color,
    );
}

fn paint_chip(ui: &egui::Ui, center_y: f32, x: f32, text: &str, fg: Color32, bg: Color32) -> f32 {
    let galley = ui.painter().layout_no_wrap(
        text.to_string(),
        FontId::new(9.4, FontFamily::Name(Arc::from(FONT_BOLD))),
        fg,
    );
    let w = galley.size().x + 13.0;
    let rect = egui::Rect::from_min_size(egui::pos2(x, center_y - 9.0), egui::vec2(w, 18.0));
    ui.painter()
        .rect_filled(rect, egui::CornerRadius::same(9), bg);
    ui.painter()
        .galley(egui::pos2(rect.left() + 6.5, rect.top() + 3.0), galley, fg);
    w
}

fn paint_status(ui: &egui::Ui, p: &Palette, status: DocStatus, x: f32, center_y: f32) -> f32 {
    let fg = if p.dark {
        match status {
            DocStatus::AClasser => p.warning,
            DocStatus::AValider => p.info,
            DocStatus::Valide => p.success,
            _ => p.muted,
        }
    } else {
        status.color()
    };
    let bg = if p.dark {
        match status {
            DocStatus::AClasser => p.warning_bg,
            DocStatus::AValider => p.info_bg,
            DocStatus::Valide => p.success_bg,
            _ => p.surface_alt,
        }
    } else {
        status.tint()
    };
    paint_chip(
        ui,
        center_y,
        x,
        &format!("{}  {}", status.glyph(), status.label()),
        fg,
        bg,
    )
}

fn dashed_rect(painter: &egui::Painter, rect: egui::Rect, color: Color32, radius: f32) {
    painter.rect_filled(rect, egui::CornerRadius::same(radius as u8), color);
    let step = 8.0;
    let mut x = rect.left() + 14.0;
    while x < rect.right() - 10.0 {
        let x2 = (x + 5.0).min(rect.right() - 10.0);
        painter.line_segment(
            [egui::pos2(x, rect.top()), egui::pos2(x2, rect.top())],
            Stroke::new(1.0_f32, Color32::from_rgb(198, 183, 239)),
        );
        painter.line_segment(
            [egui::pos2(x, rect.bottom()), egui::pos2(x2, rect.bottom())],
            Stroke::new(1.0_f32, Color32::from_rgb(198, 183, 239)),
        );
        x += step;
    }
    let mut y = rect.top() + 14.0;
    while y < rect.bottom() - 10.0 {
        let y2 = (y + 5.0).min(rect.bottom() - 10.0);
        painter.line_segment(
            [egui::pos2(rect.left(), y), egui::pos2(rect.left(), y2)],
            Stroke::new(1.0_f32, Color32::from_rgb(198, 183, 239)),
        );
        painter.line_segment(
            [egui::pos2(rect.right(), y), egui::pos2(rect.right(), y2)],
            Stroke::new(1.0_f32, Color32::from_rgb(198, 183, 239)),
        );
        y += step;
    }
}

fn fr_today() -> String {
    const DAYS: [&str; 7] = [
        "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche",
    ];
    const MONTHS: [&str; 12] = [
        "janvier",
        "février",
        "mars",
        "avril",
        "mai",
        "juin",
        "juillet",
        "août",
        "septembre",
        "octobre",
        "novembre",
        "décembre",
    ];
    let now = Local::now();
    format!(
        "{} {} {} {}",
        DAYS[now.weekday().num_days_from_monday() as usize],
        now.day(),
        MONTHS[(now.month() as usize).saturating_sub(1)],
        now.year()
    )
}

fn field_label(ui: &mut egui::Ui, p: &Palette, label: &str, help: Option<&str>) {
    ui.horizontal(|ui| {
        ui.label(bold(&label.to_uppercase(), 9.3, p.faint));
        if let Some(help) = help {
            ui.label(ui_text(help, 9.2, p.faint));
        }
    });
}

fn text_input(ui: &mut egui::Ui, value: &mut String, hint: &str) {
    ui.add(
        egui::TextEdit::singleline(value)
            .hint_text(hint)
            .desired_width(ui.available_width())
            .margin(egui::Margin::symmetric(10, 8)),
    );
}

fn split_columns(
    ui: &mut egui::Ui,
    left_ratio: f32,
    gap: f32,
    left: impl FnOnce(&mut egui::Ui),
    right: impl FnOnce(&mut egui::Ui),
) {
    let total = ui.available_width();
    let left_w = total * left_ratio - gap * left_ratio;
    let right_w = total - left_w - gap;
    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 10.0), Layout::top_down(Align::Min), left);
        ui.add_space(gap);
        ui.allocate_ui_with_layout(
            egui::vec2(right_w, 10.0),
            Layout::top_down(Align::Min),
            right,
        );
    });
}

// ---------------------------------------------------------------------------
// Screens
// ---------------------------------------------------------------------------

impl App {
    pub fn filtered_documents(&self, status_override: Option<DocStatus>) -> Vec<Document> {
        let mut docs: Vec<Document> = self
            .visible_docs()
            .into_iter()
            .filter(|d| {
                if let Some(status) = status_override {
                    if d.status != status {
                        return false;
                    }
                } else if let Some(status) = self.filters.status {
                    if d.status != status {
                        return false;
                    }
                }
                if !self.filters.include_replaced
                    && !d.is_open_for_results()
                    && status_override.is_none()
                {
                    return false;
                }
                if let Some(t) = &self.filters.doc_type {
                    if &d.doc_type != t {
                        return false;
                    }
                }
                if let Some(c) = &self.filters.client {
                    if &d.client_name != c && &d.client_code != c {
                        return false;
                    }
                }
                if let Some(k) = &self.filters.keyword {
                    if !d.keywords.iter().any(|x| x == k) {
                        return false;
                    }
                }
                if self.filters.without_keyword && !d.keywords.is_empty() {
                    return false;
                }
                if self.filters.mine_only && d.owner != self.user().name {
                    return false;
                }
                true
            })
            .cloned()
            .collect();
        if !self.library_search.trim().is_empty() {
            let hits = search_documents(
                &self.data,
                self.user(),
                &self.library_search,
                self.filters.include_replaced,
            );
            let allowed: HashSet<String> = hits.into_iter().map(|h| h.doc_id).collect();
            docs.retain(|d| allowed.contains(&d.id));
        }
        match self.sort {
            SortKey::Updated => docs.sort_by(|a, b| b.updated_at.cmp(&a.updated_at)),
            SortKey::Title => {
                docs.sort_by(|a, b| a.title.to_lowercase().cmp(&b.title.to_lowercase()))
            }
            SortKey::Deadline => docs.sort_by(|a, b| a.deadline.cmp(&b.deadline)),
            SortKey::Client => docs.sort_by(|a, b| a.client_name.cmp(&b.client_name)),
            SortKey::Type => docs.sort_by(|a, b| a.doc_type.cmp(&b.doc_type)),
        }
        if self.sort_asc {
            docs.reverse();
        }
        docs
    }

    pub fn home_screen(&mut self, ui: &mut egui::Ui, _ctx: &egui::Context) {
        let p = self.palette;
        let user = self.user().clone();
        let counts = counters(&self.data, self.user());
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(ui_text(&fr_today(), 10.8, p.faint));
                ui.add_space(1.0);
                ui.label(bold(
                    &format!(
                        "Bonjour {},",
                        user.name.split_whitespace().next().unwrap_or("vous")
                    ),
                    25.0,
                    p.text,
                ));
                ui.label(ui_text(
                    "Retrouvez la bonne pièce, où qu’elle soit utilisée.",
                    13.0,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "+  Déposer").clicked() {
                    self.set_screen(Screen::Deposit);
                }
                ui.add_space(4.0);
                ui.menu_button("Nouveau  ⌄", |ui| {
                    ui.set_min_width(250.0);
                    ui.label(bold("CRÉER", 9.5, p.faint));
                    for kind in ["WordCraft", "Gridcraft", "Deckcraft", "PDFCraft"] {
                        if ui.button(format!("{} · Nouveau document", kind)).clicked() {
                            self.new_document = Some(NewDocumentDialog {
                                kind: kind.to_string(),
                                title: String::new(),
                                client: String::new(),
                                create_in_workshop: true,
                            });
                            ui.close_menu();
                        }
                    }
                    ui.separator();
                    if ui.button("Nouveau dépôt de fichier…").clicked() {
                        self.set_screen(Screen::Deposit);
                        ui.close_menu();
                    }
                });
                ui.add_space(5.0);
                if theme::icon_button(ui, &p, "↻", "Actualiser les compteurs").clicked() {
                    self.toast(
                        "Vue actualisée",
                        "Les compteurs respectent votre périmètre d’accès.",
                        true,
                    );
                }
            });
        });
        ui.add_space(17.0);
        let total_w = ui.available_width();
        let gap = 12.0;
        let cw = ((total_w - gap * 3.0) / 4.0).floor();
        ui.horizontal(|ui| {
            let cards = [
                (
                    "À classer",
                    counts.to_classify,
                    "Pièces à qualifier",
                    "◇",
                    p.lavender,
                    p.lavender_text,
                    Screen::ToClassify,
                ),
                (
                    "À valider",
                    counts.to_validate,
                    "Décisions en attente",
                    "◷",
                    p.blue,
                    p.info,
                    Screen::ToValidate,
                ),
                (
                    "Échéances proches",
                    counts.due_soon + counts.overdue,
                    if counts.overdue > 0 {
                        "dont échues"
                    } else {
                        "Sous 7 jours"
                    },
                    "◴",
                    p.peach,
                    p.warning,
                    Screen::Deadlines,
                ),
                (
                    "Échecs de lecture",
                    counts.failures,
                    "OCR local uniquement",
                    "!",
                    p.coral,
                    p.danger,
                    Screen::Home,
                ),
            ];
            for (i, (label, value, sub, glyph, bg, fg, screen)) in cards.into_iter().enumerate() {
                if i > 0 {
                    ui.add_space(gap - 8.0);
                }
                if kpi_card(ui, &p, cw, label, value, sub, glyph, bg, fg).clicked()
                    && screen != Screen::Home
                {
                    self.set_screen(screen);
                }
            }
        });
        ui.add_space(18.0);
        let total_w = ui.available_width();
        let left_w = total_w * 0.665 - 10.0;
        let right_w = total_w - left_w - 16.0;
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                egui::vec2(left_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| self.home_recent_card(ui),
            );
            ui.add_space(16.0);
            ui.allocate_ui_with_layout(
                egui::vec2(right_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| self.home_aside(ui, &counts),
            );
        });
        ui.add_space(14.0);
        // A compact "raccourcis" strip keeps the dashboard usable without
        // filling it with oversized cards.
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::symmetric(14, 10))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("Accès rapide", 10.5, p.faint));
                    if ui
                        .link(ui_text("Recherche avancée", 10.5, p.accent))
                        .clicked()
                    {
                        self.command_open = true;
                        self.command_focus = true;
                    }
                    ui.label(ui_text("·", 10.5, p.faint));
                    if ui
                        .link(ui_text("Ateliers embarqués", 10.5, p.accent))
                        .clicked()
                    {
                        self.set_screen(Screen::Workshops);
                    }
                    ui.label(ui_text("·", 10.5, p.faint));
                    if ui
                        .link(ui_text("Partages actifs", 10.5, p.accent))
                        .clicked()
                    {
                        self.set_screen(Screen::Shares);
                    }
                    ui.label(ui_text("·", 10.5, p.faint));
                    if ui.link(ui_text("Sauvegarde", 10.5, p.accent)).clicked() {
                        self.set_screen(Screen::Settings);
                        self.settings_tab = 2;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(ui_text(
                            "Données fictives de démonstration · aucune donnée réelle",
                            9.5,
                            p.faint,
                        ));
                    });
                });
            });
    }

    fn home_recent_card(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let docs: Vec<Document> = self
            .visible_docs()
            .into_iter()
            .filter(|d| d.is_open_for_results())
            .take(6)
            .cloned()
            .collect();
        card(&p)
            .inner_margin(egui::Margin::same(16))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("Derniers documents", 13.5, p.text));
                        ui.label(ui_text("Mis à jour dans votre périmètre", 10.2, p.faint));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("Tout voir  →", 10.6, p.accent))
                                    .frame(false),
                            )
                            .clicked()
                        {
                            self.set_screen(Screen::Library);
                        }
                    });
                });
                ui.add_space(9.0);
                table_header(
                    ui,
                    &p,
                    &[
                        ("DOCUMENT", 0.0),
                        ("TYPE", 0.42),
                        ("TIERS · DOSSIER", 0.57),
                        ("MISE À JOUR", 0.76),
                        ("STATUT", 0.88),
                    ],
                );
                ui.add_space(2.0);
                for doc in docs {
                    if home_doc_row(ui, &p, &doc).clicked() {
                        self.open_doc(&doc.id);
                    }
                }
                if self.visible_docs().is_empty() {
                    empty_state(
                        ui,
                        &p,
                        "Aucune pièce visible",
                        "Déposez un fichier pour commencer.",
                    );
                }
            });
    }

    fn home_aside(&mut self, ui: &mut egui::Ui, counts: &Counters) {
        let p = self.palette;
        let deadline_docs: Vec<Document> = self
            .visible_docs()
            .into_iter()
            .filter(|d| d.deadline.is_some() && d.is_open_for_results())
            .cloned()
            .collect();
        let mut sorted = deadline_docs;
        sorted.sort_by(|a, b| a.deadline.cmp(&b.deadline));
        card(&p)
            .inner_margin(egui::Margin::same(15))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("À traiter", 13.0, p.text));
                    theme::pill(
                        ui,
                        &p,
                        &format!(
                            "{}",
                            counts.to_classify + counts.to_validate + counts.overdue
                        ),
                        p.warning,
                        p.warning_bg,
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(egui::Button::new(ui_text("Voir  →", 10.0, p.accent)).frame(false))
                            .clicked()
                        {
                            self.set_screen(Screen::Deadlines);
                        }
                    });
                });
                ui.add_space(7.0);
                for doc in sorted.iter().take(3) {
                    let (label, fg, bg) = deadline_state(&doc.deadline);
                    let resp = ui
                        .push_id(("due", &doc.id), |ui| {
                            egui::Frame::new()
                                .fill(Color32::TRANSPARENT)
                                .corner_radius(egui::CornerRadius::same(9))
                                .inner_margin(egui::Margin::symmetric(4, 6))
                                .show(ui, |ui| {
                                    ui.horizontal(|ui| {
                                        let (r, _) = ui.allocate_exact_size(
                                            egui::vec2(34.0, 34.0),
                                            egui::Sense::hover(),
                                        );
                                        ui.painter().rect_filled(
                                            r,
                                            egui::CornerRadius::same(8),
                                            type_color(&doc.doc_type, &p),
                                        );
                                        ui.painter().text(
                                            r.center(),
                                            egui::Align2::CENTER_CENTER,
                                            doc.type_glyph(),
                                            FontId::new(15.0, FontFamily::Proportional),
                                            p.text,
                                        );
                                        ui.vertical(|ui| {
                                            ui.add(
                                                egui::Label::new(bold(
                                                    &truncate_chars(&doc.title, 30),
                                                    10.8,
                                                    p.text,
                                                ))
                                                .truncate(),
                                            );
                                            ui.label(ui_text(
                                                &format!("{} · {}", doc.doc_type, label),
                                                9.4,
                                                fg,
                                            ));
                                        });
                                    });
                                });
                        })
                        .response
                        .interact(egui::Sense::click());
                    if resp.clicked() {
                        self.open_doc(&doc.id);
                    }
                    let _ = bg;
                }
                if sorted.is_empty() {
                    ui.label(ui_text("Aucune échéance dans les 7 jours.", 10.5, p.faint));
                }
                ui.add_space(4.0);
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(bold("Activité récente", 12.0, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(egui::Button::new(ui_text("Journal", 9.8, p.accent)).frame(false))
                            .clicked()
                        {
                            self.set_screen(Screen::Admin);
                            self.admin_tab = 3;
                        }
                    });
                });
                ui.add_space(3.0);
                for event in self.data.audit.iter().take(3).collect::<Vec<_>>() {
                    ui.horizontal(|ui| {
                        let (r, _) =
                            ui.allocate_exact_size(egui::vec2(20.0, 20.0), egui::Sense::hover());
                        ui.painter()
                            .circle_filled(r.center(), 4.0, p.lavender_strong);
                        ui.vertical(|ui| {
                            ui.label(ui_text(&event.action, 9.9, p.text));
                            ui.label(ui_text(
                                &format!("{} · {}", event.actor, short_date(&event.at)),
                                9.0,
                                p.faint,
                            ));
                        });
                    });
                }
            });
        ui.add_space(12.0);
        egui::Frame::new()
            .fill(if p.dark {
                Color32::from_rgb(45, 41, 72)
            } else {
                Color32::from_rgb(46, 42, 75)
            })
            .corner_radius(egui::CornerRadius::same(16))
            .inner_margin(egui::Margin::same(15))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("✦", 16.0, Color32::from_rgb(229, 218, 255)));
                    ui.label(bold("GEDéON sait aussi chercher", 11.5, Color32::WHITE));
                });
                ui.label(ui_text(
                    "Un numéro de contrat suffit. Les références exactes remontent avant les variantes.",
                    9.8,
                    Color32::from_rgb(207, 203, 225),
                ));
                if ui
                    .add(
                        egui::Button::new(ui_text("Essayer ⌘K  →", 10.2, Color32::WHITE))
                            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 26))
                            .stroke(Stroke::new(
                                1.0,
                                Color32::from_rgba_unmultiplied(255, 255, 255, 60),
                            ))
                            .corner_radius(egui::CornerRadius::same(8)),
                    )
                    .clicked()
                {
                    self.command_open = true;
                    self.command_focus = true;
                }
            });
    }

    pub fn library_screen(
        &mut self,
        ui: &mut egui::Ui,
        status_override: Option<DocStatus>,
        forced_title: Option<&str>,
    ) {
        let p = self.palette;
        let docs = self.filtered_documents(status_override);
        let title = forced_title.unwrap_or("Bibliothèque");
        let subtitle = match status_override {
            Some(DocStatus::AClasser) => format!(
                "{} pièce{} à qualifier · aucun classement définitif sans validation",
                docs.len(),
                if docs.len() > 1 { "s" } else { "" }
            ),
            Some(DocStatus::AValider) => format!(
                "{} version{} soumise{} à une décision",
                docs.len(),
                if docs.len() > 1 { "s" } else { "" },
                if docs.len() > 1 { "s" } else { "" }
            ),
            _ => format!(
                "{} pièces accessibles · vos vues personnelles ne modifient ni le rangement ni les droits",
                docs.len()
            ),
        };
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold(title, 23.0, p.text));
                ui.label(ui_text(&subtitle, 11.5, p.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "+  Déposer").clicked() {
                    self.set_screen(Screen::Deposit);
                }
                if ui
                    .add(
                        egui::Button::new(ui_text("⌕  Chercher partout", 10.8, p.muted))
                            .fill(p.surface_alt)
                            .stroke(Stroke::new(1.0_f32, p.border))
                            .corner_radius(egui::CornerRadius::same(10)),
                    )
                    .clicked()
                {
                    self.command_query = self.library_search.clone();
                    self.command_open = true;
                    self.command_focus = true;
                }
                ui.menu_button("Colonnes  ⌄", |ui| {
                    ui.label(ui_text("Colonnes affichées", 10.5, p.faint));
                    let mut show_type = true;
                    let mut show_client = true;
                    ui.checkbox(&mut show_type, "Type");
                    ui.checkbox(&mut show_client, "Tiers · dossier");
                    ui.separator();
                    ui.label(ui_text(
                        "Les préférences de colonnes seront mémorisées par vue.",
                        9.5,
                        p.faint,
                    ));
                });
            });
        });
        ui.add_space(12.0);

        // Filter bar
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::symmetric(10, 8))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    let search_w = (ui.available_width() * 0.33).clamp(210.0, 330.0);
                    let mut search = self.library_search.clone();
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut search)
                            .hint_text("⌕  Rechercher dans cette vue…")
                            .desired_width(search_w)
                            .margin(egui::Margin::symmetric(9, 6)),
                    );
                    self.library_search = search;
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        self.command_query = self.library_search.clone();
                    }
                    ui.add_space(3.0);
                    ui.menu_button("Type  ⌄", |ui| {
                        ui.set_min_width(180.0);
                        if ui.selectable_label(self.filters.doc_type.is_none(), "Tous les types").clicked() {
                            self.filters.doc_type = None;
                            ui.close_menu();
                        }
                        for kind in unique_types(&self.data, self.user()) {
                            if ui
                                .selectable_label(self.filters.doc_type.as_deref() == Some(&kind), &kind)
                                .clicked()
                            {
                                self.filters.doc_type = Some(kind.clone());
                                ui.close_menu();
                            }
                        }
                    });
                    ui.menu_button("Statut  ⌄", |ui| {
                        ui.set_min_width(170.0);
                        if ui.selectable_label(self.filters.status.is_none(), "Tous les statuts").clicked() {
                            self.filters.status = None;
                            ui.close_menu();
                        }
                        for status in [DocStatus::AClasser, DocStatus::AValider, DocStatus::Valide, DocStatus::Remplace] {
                            if ui
                                .selectable_label(self.filters.status == Some(status), status.label())
                                .clicked()
                            {
                                self.filters.status = Some(status);
                                ui.close_menu();
                            }
                        }
                    });
                    ui.menu_button("Trier  ⌄", |ui| {
                        ui.set_min_width(180.0);
                        for (key, label) in [
                            (SortKey::Updated, "Mise à jour"),
                            (SortKey::Title, "Titre"),
                            (SortKey::Deadline, "Échéance"),
                            (SortKey::Client, "Client"),
                            (SortKey::Type, "Type"),
                        ] {
                            if ui.selectable_label(self.sort == key, label).clicked() {
                                self.sort = key;
                                ui.close_menu();
                            }
                        }
                        ui.separator();
                        ui.checkbox(&mut self.sort_asc, "Ordre croissant");
                    });
                    ui.menu_button("Plus de filtres  ⌄", |ui| {
                        ui.set_min_width(220.0);
                        ui.checkbox(&mut self.filters.mine_only, "Seulement mes pièces");
                        ui.checkbox(&mut self.filters.without_keyword, "Sans mot-clé");
                        ui.checkbox(&mut self.filters.include_replaced, "Inclure les documents remplacés");
                        if !self.filters.include_replaced {
                            ui.label(ui_text(
                                "Les archives et pièces remplacées sont exclues des résultats ordinaires.",
                                9.5,
                                p.faint,
                            ));
                        }
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("+ Nouvelle vue", 10.4, p.accent))
                                    .frame(false),
                            )
                            .clicked()
                        {
                            let name = format!(
                                "Ma vue {}",
                                self.data
                                    .views
                                    .iter()
                                    .filter(|v| v.user_id == self.current_user)
                                    .count()
                                    + 1
                            );
                            self.save_view(&name);
                        }
                        ui.menu_button("Vue  ⌄", |ui| {
                            ui.set_min_width(230.0);
                            let views: Vec<SavedView> = self
                                .data
                                .views
                                .iter()
                                .filter(|v| {
                                    v.user_id == self.current_user
                                        && v.tenant_id == self.current_tenant
                                })
                                .cloned()
                                .collect();
                            for view in views {
                                if ui
                                    .selectable_label(view.id == self.current_view, &view.name)
                                    .clicked()
                                {
                                    self.current_view = view.id.clone();
                                    self.group_levels = view.levels.clone();
                                    self.save();
                                    ui.close_menu();
                                }
                            }
                            ui.separator();
                            if ui.button("Personnaliser les niveaux…").clicked() {
                                self.show_grouping = true;
                                ui.close_menu();
                            }
                            if ui.button("Revenir au modèle commun").clicked() {
                                self.group_levels = vec![
                                    "Nom du client".into(),
                                    "Numéro de dossier".into(),
                                    "Année".into(),
                                ];
                                self.save();
                                ui.close_menu();
                            }
                        });
                    });
                });
            });
        ui.add_space(7.0);
        let mut active_chips: Vec<(String, String)> = Vec::new();
        if let Some(t) = &self.filters.doc_type {
            active_chips.push(("type".into(), t.clone()));
        }
        if let Some(s) = self.filters.status {
            active_chips.push(("statut".into(), s.label().to_string()));
        }
        if let Some(c) = &self.filters.client {
            active_chips.push(("client".into(), c.clone()));
        }
        if let Some(k) = &self.filters.keyword {
            active_chips.push(("mot-clé".into(), k.clone()));
        }
        if self.filters.include_replaced {
            active_chips.push(("remplacés".into(), "inclus".into()));
        }
        if !active_chips.is_empty() {
            ui.horizontal_wrapped(|ui| {
                ui.label(ui_text("Filtres actifs", 9.5, p.faint));
                for (key, value) in active_chips {
                    let label = format!("{} : {}  ×", key, value);
                    if theme::pill(ui, &p, &label, p.lavender_text, p.lavender).clicked() {
                        match key.as_str() {
                            "type" => self.filters.doc_type = None,
                            "statut" => self.filters.status = None,
                            "client" => self.filters.client = None,
                            "mot-clé" => self.filters.keyword = None,
                            "remplacés" => self.filters.include_replaced = false,
                            _ => {}
                        }
                    }
                }
                if ui
                    .add(egui::Button::new(ui_text("Tout effacer", 9.5, p.accent)).frame(false))
                    .clicked()
                {
                    self.filters = LibraryFilters {
                        include_replaced: false,
                        ..Default::default()
                    };
                    self.library_search.clear();
                }
            });
            ui.add_space(5.0);
        }
        ui.add_space(2.0);

        // Split: personal tree + result list
        let total = ui.available_width();
        let tree_w = (total * 0.27).clamp(190.0, 250.0);
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                egui::vec2(tree_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| {
                    self.personal_tree(ui, &docs);
                },
            );
            ui.add_space(10.0);
            let list_w = ui.available_width();
            ui.allocate_ui_with_layout(
                egui::vec2(list_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| {
                    self.library_list(ui, &docs, status_override);
                },
            );
        });
    }

    fn personal_tree(&mut self, ui: &mut egui::Ui, docs: &[Document]) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Ma vue", 11.8, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.menu_button(RichText::new("⋯").size(15.0).color(p.muted), |ui| {
                            if ui.button("Réinitialiser les niveaux").clicked() {
                                self.set_group_levels(vec![
                                    "Nom du client".into(),
                                    "Numéro de dossier".into(),
                                    "Année".into(),
                                ]);
                                ui.close_menu();
                            }
                            if ui.button("Personnaliser…").clicked() {
                                self.show_grouping = true;
                                ui.close_menu();
                            }
                        });
                    });
                });
                ui.label(ui_text(
                    &format!(
                        "{} · {}",
                        self.data
                            .views
                            .iter()
                            .find(|v| v.id == self.current_view)
                            .map(|v| v.name.clone())
                            .unwrap_or_else(|| "Vue personnelle".into()),
                        self.group_levels.join(" → ")
                    ),
                    9.0,
                    p.faint,
                ));
                ui.add_space(6.0);
                let levels = self.group_levels.clone();
                if self.show_grouping {
                    ui.horizontal_wrapped(|ui| {
                        for (i, level) in levels.iter().enumerate() {
                            theme::pill(
                                ui,
                                &p,
                                &format!("{}. {}", i + 1, level),
                                p.text,
                                p.surface,
                            );
                        }
                    });
                    ui.horizontal(|ui| {
                        if levels.len() > 1
                            && ui
                                .add(egui::Button::new(ui_text("−", 11.0, p.muted)).frame(false))
                                .on_hover_text("Retirer le dernier niveau")
                                .clicked()
                        {
                            let mut new_levels = levels.clone();
                            new_levels.pop();
                            self.set_group_levels(new_levels);
                        }
                        if ui
                            .add(egui::Button::new(ui_text("+", 11.0, p.muted)).frame(false))
                            .on_hover_text("Ajouter un niveau")
                            .clicked()
                        {
                            self.show_grouping = true;
                        }
                        if ui
                            .add(egui::Button::new(ui_text("Replier", 9.5, p.accent)).frame(false))
                            .clicked()
                        {
                            self.show_grouping = false;
                        }
                    });
                } else {
                    ui.horizontal(|ui| {
                        ui.label(ui_text(
                            &format!("{} niveaux · {}", levels.len(), levels.join(" → ")),
                            8.8,
                            p.faint,
                        ));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ui
                                .add(
                                    egui::Button::new(ui_text("Modifier", 9.0, p.accent))
                                        .frame(false),
                                )
                                .clicked()
                            {
                                self.show_grouping = true;
                            }
                        });
                    });
                }
                ui.add_space(5.0);
                let all_count = docs.len();
                let active = self.filters.client.is_none()
                    && self.filters.doc_type.is_none()
                    && self.filters.keyword.is_none();
                let resp = tree_row(ui, &p, "Toutes les pièces", "▦", all_count, active, 0.0);
                if resp.clicked() {
                    self.filters.client = None;
                    self.filters.doc_type = None;
                    self.filters.keyword = None;
                }
                let groups = group_first_level(docs, &self.group_levels);
                for (value, count) in groups {
                    let is_active = match self.group_levels.first().map(String::as_str) {
                        Some("Nom du client") | Some("Code client") => {
                            self.filters.client.as_deref() == Some(value.as_str())
                        }
                        Some("Type de document") => {
                            self.filters.doc_type.as_deref() == Some(value.as_str())
                        }
                        _ => false,
                    };
                    let glyph = match self.group_levels.first().map(String::as_str) {
                        Some("Type de document") => "▤",
                        Some("Année") => "◴",
                        _ => "▸",
                    };
                    let resp = tree_row(
                        ui,
                        &p,
                        &truncate_chars(&value, 24),
                        glyph,
                        count,
                        is_active,
                        0.0,
                    );
                    if resp.clicked() {
                        match self.group_levels.first().map(String::as_str) {
                            Some("Nom du client") | Some("Code client") => {
                                self.filters.client = Some(value.clone());
                            }
                            Some("Type de document") => {
                                self.filters.doc_type = Some(value.clone());
                            }
                            Some("Année") => {
                                self.library_search = value.clone();
                            }
                            _ => {
                                self.filters.client = Some(value.clone());
                            }
                        }
                    }
                    if is_active {
                        // Show the next level inside the selected branch.
                        if let Some(second) = self.group_levels.get(1) {
                            let subset: Vec<&Document> = docs
                                .iter()
                                .filter(|d| match self.group_levels.first().map(String::as_str) {
                                    Some("Nom du client") | Some("Code client") => {
                                        d.client_name == value
                                    }
                                    Some("Type de document") => d.doc_type == value,
                                    _ => true,
                                })
                                .collect();
                            for (sub, sub_count) in group_value(&subset, second) {
                                let _ = ui.add(
                                    egui::Button::new(
                                        RichText::new(format!(
                                            "      {}      {}",
                                            truncate_chars(&sub, 20),
                                            sub_count
                                        ))
                                        .font(FontId::new(9.5, FontFamily::Proportional))
                                        .color(p.muted),
                                    )
                                    .fill(Color32::TRANSPARENT)
                                    .stroke(Stroke::NONE)
                                    .min_size(egui::vec2(ui.available_width(), 22.0)),
                                );
                            }
                        }
                    }
                }
                ui.add_space(6.0);
                if ui
                    .add(
                        egui::Button::new(ui_text("+ Ajouter un niveau", 9.8, p.accent))
                            .frame(false),
                    )
                    .clicked()
                {
                    let mut levels = self.group_levels.clone();
                    for candidate in [
                        "Nom du client",
                        "Numéro de dossier",
                        "Année",
                        "Mois",
                        "Type de document",
                        "Référence produit",
                    ] {
                        if !levels.iter().any(|l| l == candidate) {
                            levels.push(candidate.to_string());
                            break;
                        }
                    }
                    self.set_group_levels(levels);
                }
                ui.add_space(4.0);
                ui.label(ui_text(
                    "Le classement visuel n’accorde aucun droit supplémentaire.",
                    9.0,
                    p.faint,
                ));
            });
    }

    fn library_list(
        &mut self,
        ui: &mut egui::Ui,
        docs: &[Document],
        status_override: Option<DocStatus>,
    ) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(14))
            .inner_margin(egui::Margin::same(0))
            .show(ui, |ui| {
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    ui.add_space(12.0);
                    ui.label(bold(
                        &format!(
                            "{} PIÈCE{}",
                            docs.len(),
                            if docs.len() > 1 { "S" } else { "" }
                        ),
                        9.4,
                        p.faint,
                    ));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.add_space(12.0);
                        ui.menu_button(
                            RichText::new("⋯").size(16.0).color(p.muted),
                            |ui| {
                                if ui.button("Exporter la sélection visible").clicked() {
                                    self.export_manifest();
                                    ui.close_menu();
                                }
                                if ui.button("Réindexer le texte").clicked() {
                                    self.toast(
                                        "Réindexation locale",
                                        "Le texte extrait et les liens autorisés sont relus sans ressaisie.",
                                        true,
                                    );
                                    ui.close_menu();
                                }
                            },
                        );
                        let _ = status_override;
                    });
                });
                ui.add_space(6.0);
                table_header(
                    ui,
                    &p,
                    &[
                        ("DOCUMENT", 0.0),
                        ("TYPE", 0.43),
                        ("TIERS · DOSSIER", 0.56),
                        ("MISE À JOUR", 0.76),
                        ("STATUT", 0.87),
                    ],
                );
                let mut clicked = None;
                if docs.is_empty() {
                    empty_state(
                        ui,
                        &p,
                        "Cette vue est vide",
                        "Ajustez les filtres ou déposez une nouvelle pièce. Aucun compteur d’un espace interdit n’est affiché.",
                    );
                }
                for doc in docs {
                    let selected = self.selected_doc.as_deref() == Some(doc.id.as_str());
                    let response = library_doc_row(ui, &p, doc, selected);
                    if response.clicked() {
                        clicked = Some(doc.id.clone());
                    }
                    response.context_menu(|ui| {
                        if ui.button("Ouvrir la fiche").clicked() {
                            clicked = Some(doc.id.clone());
                            ui.close_menu();
                        }
                        if ui.button("Partager…").clicked() {
                            self.open_share_dialog(doc);
                            ui.close_menu();
                        }
                        if ui.button("Nouvelle version…").clicked() {
                            self.open_file_picker(PickerPurpose::NewVersion(doc.id.clone()));
                            ui.close_menu();
                        }
                        if ui.button("Relier à une écriture").clicked() {
                            self.open_link_dialog(doc);
                            ui.close_menu();
                        }
                        if ui.button("Sélectionner pour un lot").clicked() {
                            ui.close_menu();
                        }
                    });
                }
                if let Some(id) = clicked {
                    self.open_doc(&id);
                }
            });
    }

    pub fn deadlines_screen(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let mut docs: Vec<Document> = self
            .visible_docs()
            .into_iter()
            .filter(|d| d.deadline.is_some() && d.is_open_for_results())
            .cloned()
            .collect();
        docs.sort_by(|a, b| a.deadline.cmp(&b.deadline));
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Échéances", 23.0, p.text));
                ui.label(ui_text(
                    "Une échéance reste visible même lorsque la pièce est approuvée. Fenêtre par défaut : 7 jours.",
                    11.5,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui
                    .add(
                        egui::Button::new(ui_text("7 jours  ⌄", 10.5, p.muted))
                            .fill(p.surface_alt)
                            .stroke(Stroke::new(1.0_f32, p.border))
                            .corner_radius(egui::CornerRadius::same(9)),
                    )
                    .clicked()
                {
                    self.toast(
                        "Fenêtre d’échéance",
                        "Le seuil de 7 jours est le réglage par défaut de cette vue.",
                        true,
                    );
                }
            });
        });
        ui.add_space(12.0);
        let today = Local::now().date_naive();
        let overdue: Vec<&Document> = docs
            .iter()
            .filter(|d| {
                d.deadline
                    .as_deref()
                    .and_then(|x| chrono::NaiveDate::parse_from_str(x, "%Y-%m-%d").ok())
                    .map(|d| d < today)
                    .unwrap_or(false)
            })
            .collect();
        let soon: Vec<&Document> = docs
            .iter()
            .filter(|d| {
                d.deadline
                    .as_deref()
                    .and_then(|x| chrono::NaiveDate::parse_from_str(x, "%Y-%m-%d").ok())
                    .map(|date| {
                        let days = (date - today).num_days();
                        (0..=7).contains(&days)
                    })
                    .unwrap_or(false)
            })
            .collect();
        let later = docs.len().saturating_sub(overdue.len() + soon.len());
        let total_w = ui.available_width();
        ui.horizontal(|ui| {
            mini_summary(
                ui,
                &p,
                "Dépassées",
                overdue.len(),
                p.danger_bg,
                p.danger,
                (total_w - 24.0) / 3.0,
            );
            ui.add_space(10.0);
            mini_summary(
                ui,
                &p,
                "Sous 7 jours",
                soon.len(),
                p.warning_bg,
                p.warning,
                (total_w - 24.0) / 3.0,
            );
            ui.add_space(10.0);
            mini_summary(
                ui,
                &p,
                "À venir",
                later,
                p.surface_alt,
                p.muted,
                (total_w - 24.0) / 3.0,
            );
        });
        ui.add_space(14.0);
        card(&p).show(ui, |ui| {
            ui.label(bold("Calendrier des pièces", 13.5, p.text));
            ui.label(ui_text(
                "Les documents remplacés et archivés sont exclus de cette vue.",
                10.2,
                p.faint,
            ));
            ui.add_space(8.0);
            table_header(
                ui,
                &p,
                &[
                    ("ÉCHÉANCE", 0.0),
                    ("DOCUMENT", 0.18),
                    ("CLIENT", 0.58),
                    ("TYPE", 0.74),
                    ("STATUT", 0.86),
                ],
            );
            let width = ui.available_width();
            for doc in &docs {
                let (label, fg, bg) = deadline_state(&doc.deadline);
                let (rect, response) =
                    ui.allocate_exact_size(egui::vec2(width, 50.0), egui::Sense::click());
                if response.hovered() {
                    ui.painter()
                        .rect_filled(rect, egui::CornerRadius::same(8), p.surface_alt);
                }
                let chip_w = 158.0;
                ui.painter().rect_filled(
                    egui::Rect::from_min_size(
                        egui::pos2(rect.left() + 4.0, rect.center().y - 10.0),
                        egui::vec2(chip_w, 20.0),
                    ),
                    egui::CornerRadius::same(9),
                    bg,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + 12.0, rect.center().y),
                    &truncate_chars(&label, 23),
                    8.8,
                    fg,
                    true,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.18, rect.center().y),
                    &truncate_chars(&doc.title, 43),
                    10.8,
                    p.text,
                    true,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.58, rect.center().y),
                    &truncate_chars(&doc.client_name, 22),
                    10.3,
                    p.muted,
                    false,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.74, rect.center().y),
                    &doc.doc_type,
                    10.3,
                    p.muted,
                    false,
                );
                paint_status(
                    ui,
                    &p,
                    doc.status,
                    rect.left() + rect.width() * 0.86,
                    rect.center().y,
                );
                if response.clicked() {
                    let id = doc.id.clone();
                    self.open_doc(&id);
                }
                ui.painter().line_segment(
                    [
                        egui::pos2(rect.left() + 4.0, rect.bottom()),
                        egui::pos2(rect.right() - 4.0, rect.bottom()),
                    ],
                    Stroke::new(1.0_f32, p.border),
                );
            }
            if docs.is_empty() {
                empty_state(
                    ui,
                    &p,
                    "Aucune échéance",
                    "Les pièces sans échéance ne sont pas listées.",
                );
            }
        });
    }

    pub fn shares_screen(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let mut rows: Vec<(Document, Share)> = Vec::new();
        for doc in self
            .data
            .documents
            .iter()
            .filter(|d| can_view(d, self.user()))
        {
            for share in &doc.shares {
                rows.push((doc.clone(), share.clone()));
            }
        }
        rows.sort_by(|a, b| b.1.created_at.cmp(&a.1.created_at));
        let active = rows
            .iter()
            .filter(|(_, s)| !s.revoked && !is_expired(&s.expires_at))
            .count();
        let expiring = rows
            .iter()
            .filter(|(_, s)| {
                !s.revoked
                    && !is_expired(&s.expires_at)
                    && DateTime::parse_from_rfc3339(&s.expires_at)
                        .map(|d| d < chrono::Utc::now() + chrono::Duration::hours(48))
                        .unwrap_or(false)
            })
            .count();
        let closed = rows.len().saturating_sub(active);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Partages", 23.0, p.text));
                ui.label(ui_text(
                    "Liens nominatifs, temporaires et révocables. Une version précise, jamais le dossier parent.",
                    11.5,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "Vérifier un lien").clicked() {
                    self.verify_share = Some(VerifyShare {
                        token: String::new(),
                        code: String::new(),
                        error: None,
                        opened: false,
                    });
                }
            });
        });
        ui.add_space(12.0);
        let total_w = ui.available_width();
        ui.horizontal(|ui| {
            mini_summary(
                ui,
                &p,
                "Liens actifs",
                active,
                p.success_bg,
                p.success,
                (total_w - 24.0) / 3.0,
            );
            ui.add_space(10.0);
            mini_summary(
                ui,
                &p,
                "Expirent sous 48 h",
                expiring,
                p.warning_bg,
                p.warning,
                (total_w - 24.0) / 3.0,
            );
            ui.add_space(10.0);
            mini_summary(
                ui,
                &p,
                "Expirés ou révoqués",
                closed,
                p.surface_alt,
                p.muted,
                (total_w - 24.0) / 3.0,
            );
        });
        ui.add_space(12.0);
        egui::Frame::new()
            .fill(p.info_bg)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::symmetric(13, 9))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("ⓘ", 14.0, p.info));
                    ui.vertical(|ui| {
                        ui.label(bold("Mode Copie temporaire non configuré", 10.8, p.info));
                        ui.label(ui_text(
                            "Le partage local reste disponible. Aucun service d’hébergement externe n’est simulé. L’administrateur peut configurer un service HTTPS dédié ; sinon, l’export manuel reste le repli.",
                            10.0,
                            p.muted,
                        ));
                    });
                });
            });
        ui.add_space(12.0);
        card(&p).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(bold("Liens émis", 13.0, p.text));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.menu_button("Filtrer  ⌄", |ui| {
                        ui.label(ui_text("Les liens expirés et révoqués restent visibles.", 9.2, p.faint));
                    });
                });
            });
            ui.add_space(7.0);
            table_header(
                ui,
                &p,
                &[
                    ("PIÈCE / VERSION", 0.0),
                    ("DESTINATAIRE", 0.38),
                    ("CRÉÉ", 0.66),
                    ("EXPIRE", 0.78),
                    ("ÉTAT", 0.90),
                ],
            );
            let width = ui.available_width();
            let mut revoke: Option<(String, String)> = None;
            let mut verify_token: Option<String> = None;
            for (doc, share) in &rows {
                let (rect, response) =
                    ui.allocate_exact_size(egui::vec2(width, 56.0), egui::Sense::click());
                if response.hovered() {
                    ui.painter().rect_filled(rect, egui::CornerRadius::same(8), p.surface_alt);
                }
                paint_text(
                    ui,
                    egui::pos2(rect.left() + 5.0, rect.center().y - 9.0),
                    &truncate_chars(&doc.title, 36),
                    10.7,
                    p.text,
                    true,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + 5.0, rect.center().y + 9.0),
                    &format!(
                        "v{} · {} · {}",
                        doc.version_by_id(&share.version_id).map(|v| v.number).unwrap_or(0),
                        share.mode.label(),
                        share.token
                    ),
                    9.0,
                    p.faint,
                    false,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.38, rect.center().y),
                    &truncate_chars(&share.email, 28),
                    10.2,
                    p.muted,
                    false,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.66, rect.center().y),
                    &short_date(&share.created_at),
                    9.8,
                    p.muted,
                    false,
                );
                paint_text(
                    ui,
                    egui::pos2(rect.left() + rect.width() * 0.78, rect.center().y),
                    &short_date(&share.expires_at),
                    9.8,
                    if is_expired(&share.expires_at) { p.danger } else { p.text },
                    false,
                );
                let (state, fg, bg) = if share.revoked {
                    ("Révoqué", p.muted, p.surface_alt)
                } else if is_expired(&share.expires_at) {
                    ("Expiré", p.danger, p.danger_bg)
                } else {
                    ("Actif", p.success, p.success_bg)
                };
                paint_chip(
                    ui,
                    rect.center().y,
                    rect.left() + rect.width() * 0.90,
                    state,
                    fg,
                    bg,
                );
                response.context_menu(|ui| {
                    if ui.button("Vérifier / ouvrir").clicked() {
                        verify_token = Some(share.token.clone());
                        ui.close_menu();
                    }
                    if !share.revoked
                        && !is_expired(&share.expires_at)
                        && ui.button("Révoquer le lien").clicked()
                    {
                        revoke = Some((doc.id.clone(), share.id.clone()));
                        ui.close_menu();
                    }
                });
                if response.clicked() {
                    verify_token = Some(share.token.clone());
                }
            }
            if rows.is_empty() {
                empty_state(ui, &p, "Aucun lien émis", "Ouvrez une pièce autorisée puis cliquez sur Partager.");
            }
            if let Some((doc_id, share_id)) = revoke {
                if let Some(doc) = self.doc_mut(&doc_id) {
                    if let Some(share) = doc.shares.iter_mut().find(|s| s.id == share_id) {
                        share.revoked = true;
                    }
                }
                self.audit("Révocation de partage", &format!("Lien {share_id} révoqué."), "Sensible");
                self.save();
                self.toast(
                    "Lien révoqué",
                    "Les accès futurs sont coupés. Une copie déjà téléchargée ne peut pas être retirée.",
                    true,
                );
            }
            if let Some(token) = verify_token {
                self.verify_share = Some(VerifyShare {
                    token,
                    code: String::new(),
                    error: None,
                    opened: false,
                });
            }
        });
    }

    pub fn deposit_screen(&mut self, ui: &mut egui::Ui, _ctx: &egui::Context) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Nouveau dépôt", 23.0, p.text));
                ui.label(ui_text(
                    "Le fichier est contrôlé, copié dans votre bibliothèque et reste dans À classer jusqu’à validation.",
                    11.5,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(ui, &p, "Dépôt local · hors ligne", p.success, p.success_bg);
            });
        });
        ui.add_space(12.0);
        steps_strip(ui, &p, &self.deposit.files);
        ui.add_space(13.0);
        let total_w = ui.available_width();
        let left_w = total_w * 0.64 - 12.0;
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(
                egui::vec2(left_w, 10.0),
                Layout::top_down(Align::Min),
                |ui| {
                // Drop zone / files
                let has_files = !self.deposit.files.is_empty();
                if !has_files {
                    let (rect, response) = ui.allocate_exact_size(
                        egui::vec2(ui.available_width(), 160.0),
                        egui::Sense::click(),
                    );
                    let fill = if response.hovered() { p.accent_soft } else { p.surface_alt };
                    dashed_rect(ui.painter(), rect, fill, 14.0);
                    ui.painter().circle_filled(
                        egui::pos2(rect.center().x, rect.top() + 47.0),
                        22.0,
                        p.lavender,
                    );
                    ui.painter().text(
                        egui::pos2(rect.center().x, rect.top() + 47.0),
                        egui::Align2::CENTER_CENTER,
                        "⇧",
                        FontId::new(22.0, FontFamily::Proportional),
                        p.lavender_text,
                    );
                    ui.painter().text(
                        egui::pos2(rect.center().x, rect.top() + 84.0),
                        egui::Align2::CENTER_CENTER,
                        "Glissez vos fichiers ici",
                        FontId::new(14.0, FontFamily::Name(Arc::from(FONT_BOLD))),
                        p.text,
                    );
                    ui.painter().text(
                        egui::pos2(rect.center().x, rect.top() + 104.0),
                        egui::Align2::CENTER_CENTER,
                        "PDF, PNG, JPG, TXT, CSV · formats bureautiques pris en charge dans les ateliers",
                        FontId::new(9.8, FontFamily::Proportional),
                        p.muted,
                    );
                    let btn_rect = egui::Rect::from_center_size(
                        egui::pos2(rect.center().x, rect.top() + 131.0),
                        egui::vec2(125.0, 26.0),
                    );
                    ui.painter().rect_filled(btn_rect, egui::CornerRadius::same(8), p.surface);
                    ui.painter().rect_stroke(
                        btn_rect,
                        egui::CornerRadius::same(8),
                        Stroke::new(1.0_f32, p.border_strong),
                        egui::StrokeKind::Inside,
                    );
                    ui.painter().text(
                        btn_rect.center(),
                        egui::Align2::CENTER_CENTER,
                        "Parcourir les fichiers",
                        FontId::new(10.0, FontFamily::Name(Arc::from(FONT_BOLD))),
                        p.text,
                    );
                    if response.clicked() {
                        self.open_file_picker(PickerPurpose::Deposit);
                    }
                } else {
                    ui.horizontal(|ui| {
                        ui.label(bold("Fichiers du lot", 12.5, p.text));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ui
                                .add(
                                    egui::Button::new(ui_text("+ Ajouter", 10.2, p.accent))
                                        .frame(false),
                                )
                                .clicked()
                            {
                                self.open_file_picker(PickerPurpose::Deposit);
                            }
                        });
                    });
                    let files = self.deposit.files.clone();
                    let mut remove_idx = None;
                    let mut open_existing = None;
                    let mut accept_duplicate = None;
                    for (idx, file) in files.iter().enumerate() {
                        egui::Frame::new()
                            .fill(p.surface_alt)
                            .stroke(Stroke::new(1.0_f32, p.border))
                            .corner_radius(egui::CornerRadius::same(11))
                            .inner_margin(egui::Margin::same(10))
                            .show(ui, |ui| {
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(
                                        egui::vec2(34.0, 38.0),
                                        egui::Sense::hover(),
                                    );
                                    ui.painter().rect_filled(r, egui::CornerRadius::same(8), p.lavender);
                                    ui.painter().text(
                                        r.center(),
                                        egui::Align2::CENTER_CENTER,
                                        "PDF",
                                        FontId::new(8.5, FontFamily::Name(Arc::from(FONT_BOLD))),
                                        p.lavender_text,
                                    );
                                    ui.vertical(|ui| {
                                        ui.label(bold(&file.name, 11.2, p.text));
                                        ui.label(ui_text(
                                            &format!(
                                                "{} · {} · empreinte {}…",
                                                human_size(file.size),
                                                file.mime,
                                                &file.sha256[..file.sha256.len().min(12)]
                                            ),
                                            9.0,
                                            p.faint,
                                        ));
                                    });
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        if theme::icon_button(ui, &p, "×", "Retirer du lot").clicked() {
                                            remove_idx = Some(idx);
                                        }
                                    });
                                });
                                if let Some(dup) = &file.duplicate_of {
                                    ui.add_space(4.0);
                                    egui::Frame::new()
                                        .fill(p.warning_bg)
                                        .corner_radius(egui::CornerRadius::same(8))
                                        .inner_margin(egui::Margin::symmetric(8, 6))
                                        .show(ui, |ui| {
                                            ui.horizontal_wrapped(|ui| {
                                                ui.label(ui_text(
                                                    "Fichier identique déjà présent dans votre périmètre. Rien n’a été fusionné.",
                                                    9.4,
                                                    p.warning,
                                                ));
                                                if ui.link(ui_text("Ouvrir la fiche existante", 9.4, p.warning)).clicked() {
                                                    open_existing = Some(dup.clone());
                                                }
                                                if ui.link(ui_text("Créer une pièce distincte", 9.4, p.warning)).clicked() {
                                                    accept_duplicate = Some(idx);
                                                }
                                            });
                                        });
                                }
                            });
                        ui.add_space(5.0);
                    }
                    if let Some(idx) = remove_idx {
                        self.deposit.files.remove(idx);
                    }
                    if let Some(dup) = open_existing {
                        self.open_doc(&dup);
                    }
                    if let Some(idx) = accept_duplicate {
                        if let Some(file) = self.deposit.files.get_mut(idx) {
                            file.duplicate_of = None;
                        }
                        self.toast(
                            "Pièce distincte autorisée",
                            "Le doublon d’empreinte a été explicitement accepté.",
                            true,
                        );
                    }
                }
                ui.add_space(14.0);
                ui.label(bold("Classement de la pièce", 13.0, p.text));
                ui.label(ui_text(
                    "Les champs proposés restent modifiables. Une fiche incomplète reste à classer.",
                    10.2,
                    p.muted,
                ));
                ui.add_space(8.0);
                let mut draft = self.deposit.clone();
                field_label(ui, &p, "Titre", Some("obligatoire"));
                text_input(ui, &mut draft.title, "Ex. Contrat de maintenance — Horizon Médical");
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 10.0) * 0.55);
                        field_label(ui, &p, "Type de document", None);
                        egui::ComboBox::from_id_salt("deposit-type")
                            .width(ui.available_width())
                            .selected_text(&draft.doc_type)
                            .show_ui(ui, |ui| {
                                for kind in DOC_TYPES {
                                    ui.selectable_value(&mut draft.doc_type, kind.to_string(), *kind);
                                }
                            });
                    });
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Confidentialité", None);
                        egui::ComboBox::from_id_salt("deposit-conf")
                            .width(ui.available_width())
                            .selected_text(draft.confidentiality.label())
                            .show_ui(ui, |ui| {
                                for (value, label) in [
                                    (Confidentiality::Standard, "Standard"),
                                    (Confidentiality::Confidentiel, "Confidentiel"),
                                    (Confidentiality::Restreint, "Restreint"),
                                    (Confidentiality::RH, "RH — cloisonné"),
                                ] {
                                    ui.selectable_value(
                                        &mut draft.confidentiality,
                                        value,
                                        label,
                                    );
                                }
                            });
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 10.0) * 0.6);
                        field_label(ui, &p, "Client / adhérent", Some("à confirmer"));
                        text_input(ui, &mut draft.client_name, "Nom du tiers");
                    });
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Code client", None);
                        text_input(ui, &mut draft.client_code, "CL-042");
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 10.0) * 0.52);
                        field_label(ui, &p, "N° de dossier", Some("ne pas inventer"));
                        text_input(ui, &mut draft.folder_id, "À confirmer");
                    });
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Activité", None);
                        text_input(ui, &mut draft.activity, "Maintenance, partenariats…");
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 12.0) / 3.0);
                        field_label(ui, &p, "Année", None);
                        ui.add(egui::DragValue::new(&mut draft.year).range(2000..=2100));
                    });
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 12.0) / 2.0);
                        field_label(ui, &p, "Mois", None);
                        egui::ComboBox::from_id_salt("deposit-month")
                            .width(100.0)
                            .selected_text(format!("{:02}", draft.month))
                            .show_ui(ui, |ui| {
                                for m in 1..=12 {
                                    ui.selectable_value(&mut draft.month, m, format!("{:02}", m));
                                }
                            });
                    });
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Date du document", None);
                        text_input(ui, &mut draft.doc_date, "2027-03-01");
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 10.0) / 2.0);
                        field_label(ui, &p, "N° de contrat", None);
                        text_input(ui, &mut draft.contract_ref, "CTR-2027-014");
                    });
                    ui.add_space(8.0);
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Référence produit", None);
                        text_input(ui, &mut draft.product_ref, "AX-104");
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width((ui.available_width() - 10.0) / 2.0);
                        field_label(ui, &p, "Échéance", Some("optionnelle"));
                        text_input(ui, &mut draft.deadline, "2026-12-18");
                    });
                    ui.vertical(|ui| {
                        ui.add_space(15.0);
                        #[cfg(not(target_arch = "wasm32"))]
                        ui.checkbox(&mut draft.source_reference, "Référencer sur place (sans copie durable)");
                    });
                });
                ui.add_space(9.0);
                field_label(ui, &p, "Mots-clés", Some("Entrée pour ajouter"));
                ui.horizontal_wrapped(|ui| {
                    let keywords = draft.keywords.clone();
                    for kw in &keywords {
                        let label = format!("{}  ×", kw);
                        if theme::pill(ui, &p, &label, p.lavender_text, p.lavender).clicked() {
                            draft.keywords.retain(|k| k != kw);
                        }
                    }
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut draft.keyword_input)
                            .hint_text("Ajouter un mot-clé…")
                            .desired_width(150.0)
                            .margin(egui::Margin::symmetric(8, 5)),
                    );
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        let value = draft.keyword_input.trim().to_string();
                        if !value.is_empty()
                            && !draft.keywords.iter().any(|k| fold(k) == fold(&value))
                        {
                            draft.keywords.push(value);
                            draft.keyword_input.clear();
                        }
                    }
                });
                ui.add_space(8.0);
                ui.horizontal_wrapped(|ui| {
                    ui.checkbox(&mut draft.links_client, "Lien client (CRM)");
                    ui.checkbox(&mut draft.links_contract, "Lien contrat");
                    ui.checkbox(&mut draft.links_product, "Lien produit");
                });
                if let Some(err) = &draft.error {
                    ui.add_space(4.0);
                    ui.label(ui_text(err, 10.5, p.danger));
                }
                self.deposit = draft;
                },
            );
            ui.add_space(18.0);
            ui.allocate_ui_with_layout(
                egui::vec2(ui.available_width(), 10.0),
                Layout::top_down(Align::Min),
                |ui| self.deposit_summary(ui),
            );
        });
    }

    fn deposit_summary(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(15))
            .inner_margin(egui::Margin::same(14))
            .show(ui, |ui| {
                ui.label(bold("Aperçu du classement", 12.0, p.text));
                ui.label(ui_text(
                    "Le chemin physique est calculé à partir de vos niveaux partagés.",
                    9.5,
                    p.faint,
                ));
                ui.add_space(8.0);
                let segments = self.preview_segments();
                for (i, seg) in segments.iter().enumerate() {
                    ui.horizontal(|ui| {
                        ui.add_space((i as f32) * 8.0);
                        ui.label(ui_text(if i == 0 { "▸" } else { "└" }, 9.0, p.faint));
                        ui.label(ui_text(seg, 10.1, p.text));
                    });
                }
                if segments.is_empty() {
                    ui.label(ui_text("Documents", 10.1, p.text));
                }
                ui.add_space(7.0);
                ui.label(ui_text(
                    "Valeur manquante → groupe « À préciser », sans bloquer le dépôt.",
                    9.2,
                    p.muted,
                ));
                ui.separator();
                ui.label(bold("Sécurité", 10.5, p.text));
                for line in [
                    "Contrôle taille, type et SHA-256",
                    "Publication atomique après contrôle",
                    "Aucun écrasement de fichier existant",
                    "Droits vérifiés à chaque aperçu",
                ] {
                    ui.horizontal(|ui| {
                        ui.label(ui_text("✓", 10.0, p.success));
                        ui.label(ui_text(line, 9.4, p.muted));
                    });
                }
            });
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(15))
            .inner_margin(egui::Margin::same(14))
            .show(ui, |ui| {
                ui.label(bold("Après publication", 11.5, p.text));
                ui.add_space(5.0);
                ui.label(ui_text(
                    "La pièce rejoint « À classer ». Vous pourrez la soumettre à validation, l’enrichir de liens et créer un partage nominatif.",
                    10.0,
                    p.muted,
                ));
                ui.add_space(9.0);
                let duplicates = self
                    .deposit
                    .files
                    .iter()
                    .filter(|f| f.duplicate_of.is_some())
                    .count();
                if duplicates > 0 {
                    ui.label(ui_text(
                        &format!("{} fichier(s) identique(s) à arbitrer avant publication.", duplicates),
                        9.8,
                        p.warning,
                    ));
                    ui.add_space(5.0);
                }
                let can_submit = !self.deposit.files.is_empty() && duplicates == 0;
                if ui
                    .add_enabled(
                        can_submit,
                        egui::Button::new(bold(
                            if self.deposit.files.is_empty() {
                                "Ajoutez un fichier"
                            } else {
                                "Publier le dépôt"
                            },
                            12.5,
                            p.lavender_text,
                        ))
                        .fill(p.lavender)
                        .stroke(Stroke::new(1.0_f32, p.lavender_strong))
                        .corner_radius(egui::CornerRadius::same(10))
                        .min_size(egui::vec2(ui.available_width(), 38.0)),
                    )
                    .clicked()
                {
                    self.submit_deposit();
                }
                ui.add_space(4.0);
                if ui
                    .add(
                        egui::Button::new(ui_text("Annuler et revenir", 10.0, p.muted))
                            .frame(false),
                    )
                    .clicked()
                {
                    self.deposit = DepositDraft::default();
                    self.set_screen(Screen::Library);
                }
            });
    }

    fn preview_segments(&self) -> Vec<String> {
        let mut segments = Vec::new();
        for level in &self.data.settings.tree_levels {
            let value = match level.as_str() {
                "Nom du client" => self.deposit.client_name.clone(),
                "Code client" => self.deposit.client_code.clone(),
                "Numéro de dossier" => self.deposit.folder_id.clone(),
                "Année" => self.deposit.year.to_string(),
                "Mois" => format!("{:02}", self.deposit.month),
                "Type de document" => self.deposit.doc_type.clone(),
                "Numéro de contrat" => self.deposit.contract_ref.clone(),
                "Référence produit" => self.deposit.product_ref.clone(),
                "Projet" | "Activité" => self.deposit.activity.clone(),
                _ => String::new(),
            };
            if value.trim().is_empty() || value == "À classer" {
                segments.push("À préciser".into());
            } else {
                segments.push(value);
            }
        }
        segments
    }

    pub fn submit_deposit(&mut self) {
        let draft = self.deposit.clone();
        if draft.files.is_empty() {
            return;
        }
        if draft.files.iter().any(|f| f.duplicate_of.is_some()) {
            self.toast(
                "Arbitrage requis",
                "Un fichier identique existe déjà. Ouvrez la fiche ou choisissez explicitement une pièce distincte.",
                false,
            );
            return;
        }
        let user_name = self.user().name.clone();
        let tenant_id = self.current_tenant.clone();
        let mut created_ids = Vec::new();
        let mut errors = Vec::new();
        let tree_levels = self.data.settings.tree_levels.clone();
        for (idx, file) in draft.files.iter().enumerate() {
            let id = format!("doc-{}", &uuid::Uuid::new_v4().to_string()[..12]);
            let title = if draft.files.len() == 1 || !draft.title.trim().is_empty() {
                if draft.files.len() == 1 {
                    draft.title.trim().to_string()
                } else {
                    format!("{} · {}", draft.title.trim(), pretty_title(&file.name))
                }
            } else {
                pretty_title(&file.name)
            };
            let missing_classification = draft.client_name.trim().is_empty()
                || draft.folder_id.trim().is_empty()
                || draft.folder_id == "À confirmer";
            let mut doc = Document {
                id: id.clone(),
                tenant_id: tenant_id.clone(),
                title: if title.is_empty() {
                    pretty_title(&file.name)
                } else {
                    title
                },
                doc_type: draft.doc_type.clone(),
                status: DocStatus::AClasser,
                confidentiality: draft.confidentiality,
                space: if draft.confidentiality == Confidentiality::RH {
                    "RH".into()
                } else {
                    "Commercial".into()
                },
                client_code: draft.client_code.clone(),
                client_name: draft.client_name.clone(),
                folder_id: if draft.folder_id.trim().is_empty() {
                    "À classer".into()
                } else {
                    draft.folder_id.clone()
                },
                contract_ref: draft.contract_ref.clone(),
                product_ref: draft.product_ref.clone(),
                invoice_ref: String::new(),
                activity: draft.activity.clone(),
                exercise: draft.year,
                year: draft.year,
                month: draft.month,
                doc_date: draft.doc_date.clone(),
                received_at: now_iso(),
                deadline: parse_deadline(&draft.deadline),
                owner: user_name.clone(),
                keywords: draft.keywords.clone(),
                summary: if missing_classification {
                    "Pièce déposée. Classement incomplet : elle reste dans À classer.".into()
                } else {
                    "Pièce déposée et classée. Elle attend une validation.".into()
                },
                extracted_text: String::new(),
                versions: Vec::new(),
                links: Vec::new(),
                shares: Vec::new(),
                replaced_by: None,
                validated_version: None,
                ocr_state: if file.mime == "application/pdf" {
                    OcrState::EnAttente
                } else {
                    OcrState::NonApplicable
                },
                provenance: if draft.source_reference {
                    "Référencé sur place".into()
                } else {
                    "Dépôt GED&ON".into()
                },
                source_path: if draft.source_reference {
                    file.path.display().to_string()
                } else {
                    String::new()
                },
                allowed_user_ids: Vec::new(),
                pages: file.pages,
                created_at: now_iso(),
                updated_at: now_iso(),
            };
            if draft.source_reference {
                let relative = format!("Référencé/{}", file.name);
                doc.versions.push(Version {
                    id: format!("ver-{}-1", &id[4..]),
                    number: 1,
                    original_name: file.name.clone(),
                    stored_name: file.name.clone(),
                    mime: file.mime.clone(),
                    size: file.size,
                    sha256: file.sha256.clone(),
                    author: user_name.clone(),
                    created_at: now_iso(),
                    is_validated: false,
                    pages: file.pages,
                    relative_path: relative,
                });
                doc.ocr_state = OcrState::NonApplicable;
                created_ids.push(doc.id.clone());
                self.data.documents.push(doc);
                continue;
            }
            match self.store.import_file(&file.path, &doc, &tree_levels) {
                Ok(ingested) => {
                    let (extracted, ocr_state) =
                        crate::store::extract_plain_text(&ingested.absolute_path, &ingested.mime);
                    doc.extracted_text = extracted;
                    doc.ocr_state = ocr_state;
                    let version =
                        ingested.into_version(format!("ver-{}-1", &id[4..]), 1, &user_name);
                    doc.versions.push(version);
                    if draft.links_client && !doc.client_name.is_empty() {
                        doc.links.push(BusinessLink {
                            id: format!("lnk-{}", &uuid::Uuid::new_v4().to_string()[..8]),
                            module: "CRM Plus".into(),
                            entity_type: "organisation".into(),
                            entity_id: if doc.client_code.is_empty() {
                                format!("org-{}", doc.client_name.to_lowercase().replace(' ', "-"))
                            } else {
                                doc.client_code.clone()
                            },
                            label: doc.client_name.clone(),
                            role: "Client de la pièce".into(),
                            version_id: None,
                        });
                    }
                    if draft.links_contract && !doc.contract_ref.is_empty() {
                        doc.links.push(BusinessLink {
                            id: format!("lnk-{}", &uuid::Uuid::new_v4().to_string()[..8]),
                            module: "Gestion Plus".into(),
                            entity_type: "contrat".into(),
                            entity_id: doc.contract_ref.clone(),
                            label: doc.contract_ref.clone(),
                            role: "Contrat lié".into(),
                            version_id: None,
                        });
                    }
                    if draft.links_product && !doc.product_ref.is_empty() {
                        doc.links.push(BusinessLink {
                            id: format!("lnk-{}", &uuid::Uuid::new_v4().to_string()[..8]),
                            module: "Gestion Plus".into(),
                            entity_type: "article".into(),
                            entity_id: doc.product_ref.clone(),
                            label: doc.product_ref.clone(),
                            role: "Produit concerné".into(),
                            version_id: None,
                        });
                    }
                    created_ids.push(doc.id.clone());
                    self.data.documents.push(doc);
                }
                Err(err) => errors.push(format!("{} : {err}", file.name)),
            }
            let _ = idx;
        }
        if !created_ids.is_empty() {
            self.audit(
                "Dépôt",
                &format!(
                    "{} pièce(s) déposée(s), statut À classer, empreinte contrôlée.",
                    created_ids.len()
                ),
                "Normal",
            );
            self.save();
            self.toast(
                "Dépôt publié",
                "La ou les pièces sont dans À classer. Aucun original n’a été écrasé.",
                true,
            );
            self.deposit = DepositDraft::default();
            self.open_doc(&created_ids[0]);
            self.set_screen(Screen::Library);
        }
        if !errors.is_empty() {
            self.toast(
                "Certains fichiers ont été refusés",
                &errors.join(" · "),
                false,
            );
        }
    }

    pub fn add_new_version(&mut self, doc_id: String, path: PathBuf) {
        let Some(doc) = self.doc(&doc_id).cloned() else {
            return;
        };
        let next = doc.versions.iter().map(|v| v.number).max().unwrap_or(0) + 1;
        let tree_levels = self.data.settings.tree_levels.clone();
        let mut temp = doc.clone();
        temp.id = format!("{}", doc.id);
        match self.store.import_file(&path, &temp, &tree_levels) {
            Ok(ingested) => {
                let (extracted, ocr_state) =
                    crate::store::extract_plain_text(&ingested.absolute_path, &ingested.mime);
                let version = ingested.into_version(
                    format!("ver-{}-{}", &doc.id[4..], next),
                    next,
                    &self.user().name,
                );
                let name = ingested.original_name.clone();
                if let Some(doc) = self.doc_mut(&doc_id) {
                    doc.versions.push(version);
                    doc.extracted_text = extracted;
                    doc.ocr_state = ocr_state;
                    doc.status = DocStatus::AValider;
                    doc.updated_at = now_iso();
                }
                self.audit(
                    "Nouvelle version",
                    &format!("{} : version {next} déposée ({name}). L’approbation précédente n’est pas reportée.", doc.title),
                    "Normal",
                );
                self.save();
                self.toast(
                    "Nouvelle version enregistrée",
                    "La version soumise précédemment reste consultable ; cette version doit être validée séparément.",
                    true,
                );
            }
            Err(err) => self.toast("Version refusée", &err, false),
        }
    }

    pub fn add_new_version_from_existing(&mut self, doc_id: &str, source: PathBuf) {
        self.add_new_version(doc_id.to_string(), source);
    }

    // ---------------------------------------------------------------------
    // Settings
    // ---------------------------------------------------------------------

    pub fn settings_screen(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Paramètres", 23.0, p.text));
                ui.label(ui_text(
                    "Installation, stockage, sauvegarde, apparence, données et confiance du système. Les réglages partagés sont réservés aux profils habilités.",
                    11.5,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(ui, &p, "Monoposte", p.muted, p.surface_alt);
            });
        });
        ui.add_space(12.0);
        ui.horizontal(|ui| {
            for (i, label) in [
                "Installation",
                "Stockage",
                "Sauvegarde",
                "Apparence",
                "Données & accès",
                "Confiance système",
            ]
            .iter()
            .enumerate()
            {
                let active = self.settings_tab == i;
                if ui
                    .add(
                        egui::Button::new(ui_text(
                            *label,
                            11.0,
                            if active { p.lavender_text } else { p.muted },
                        ))
                        .fill(if active {
                            p.lavender
                        } else {
                            Color32::TRANSPARENT
                        })
                        .stroke(Stroke::NONE)
                        .corner_radius(egui::CornerRadius::same(8)),
                    )
                    .clicked()
                {
                    self.settings_tab = i;
                }
            }
        });
        ui.add_space(8.0);
        ui.separator();
        ui.add_space(10.0);
        match self.settings_tab {
            0 => self.settings_installation(ui),
            1 => self.settings_storage(ui),
            2 => self.settings_backup(ui),
            3 => self.settings_appearance(ui, ctx),
            4 => self.settings_data(ui),
            _ => self.settings_trust(ui),
        }
    }

    fn settings_installation(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        egui::Frame::new()
            .fill(p.info_bg)
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("ⓘ", 14.0, p.info));
                    ui.vertical(|ui| {
                        ui.label(bold("Trois modes, un même code métier", 11.0, p.info));
                        ui.label(ui_text(
                            "Les modes partagent les règles, l’API et le format de sauvegarde. Aucun compte cloud ni exposition publique par défaut.",
                            10.0,
                            p.muted,
                        ));
                    });
                });
            });
        ui.add_space(10.0);
        ui.label(bold("MODE D’INSTALLATION", 9.5, p.faint));
        ui.add_space(4.0);
        let mut chosen = self.data.settings.install_mode;
        let mode_card_w = ((ui.available_width() - 20.0) / 3.0).max(160.0);
        ui.horizontal(|ui| {
            for (mode, title, desc) in [
                (
                    InstallMode::Monoposte,
                    "Monoposte",
                    "Client + serveur sur ce poste. Boucle locale, SQLite locale prévue, fonctionnement hors ligne.",
                ),
                (
                    InstallMode::ClientSeul,
                    "Client seul",
                    "Interface macOS / Windows. Saisie de l’adresse du serveur, contrôle de connexion, compte nominatif.",
                ),
                (
                    InstallMode::ServeurSeul,
                    "Serveur seul",
                    "Service autonome sur réseau privé, TLS en production, base PostgreSQL transactionnelle.",
                ),
            ] {
                let selected = chosen == mode;
                let resp = ui.add_sized(
                    egui::vec2(mode_card_w, 104.0),
                    egui::Button::new(
                        RichText::new(format!("{}\n\n{}", title, desc))
                            .font(FontId::new(10.2, FontFamily::Proportional))
                            .color(if selected { p.lavender_text } else { p.text }),
                    )
                    .fill(if selected { p.lavender } else { p.surface_alt })
                    .stroke(Stroke::new(
                        1.0,
                        if selected { p.lavender_strong } else { p.border },
                    ))
                    .corner_radius(egui::CornerRadius::same(12))
                    .wrap(),
                );
                if resp.clicked() {
                    chosen = mode;
                }
            }
        });
        if chosen != self.data.settings.install_mode {
            self.data.settings.install_mode = chosen;
            self.save();
            self.toast(
                "Mode d’installation sélectionné",
                "Le service et les chemins seront vérifiés au prochain démarrage.",
                true,
            );
        }
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(13))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("●", 10.0, p.success));
                    ui.vertical(|ui| {
                        ui.label(bold("Service local actif", 11.5, p.text));
                        ui.label(ui_text(
                            "Écoute exclusivement en boucle locale · http://127.0.0.1:8787",
                            9.8,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if secondary_button(ui, &p, "Tester l’écriture").clicked() {
                            let path = PathBuf::from(&self.data.settings.storage_root);
                            match crate::store::probe_write(&path) {
                                Ok(_) => self.toast(
                                    "Service et volume accessibles",
                                    "Droits d’écriture vérifiés dans le répertoire de données.",
                                    true,
                                ),
                                Err(e) => {
                                    self.toast("Dossier protégé par le système", &e, false)
                                }
                            }
                        }
                        if secondary_button(ui, &p, "Gérer dans Stockage").clicked() {
                            self.settings_tab = 1;
                        }
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.label(ui_text("Dossier de données :", 9.4, p.faint));
                    ui.label(mono(
                        &self.data.settings.storage_root,
                        9.0,
                        p.muted,
                    ));
                });
                ui.add_space(4.0);
                ui.label(bold("ADRESSE DU SERVEUR (CLIENT SEUL)", 9.0, p.faint));
                ui.add(
                    egui::TextEdit::singleline(&mut self.data.settings.server_url)
                        .desired_width(360.0)
                        .font(FontId::new(10.5, FontFamily::Monospace))
                        .margin(egui::Margin::symmetric(9, 6)),
                );
            });
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(13))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("Accès HTTPS externe", 12.0, p.text));
                        ui.label(ui_text(
                            "Non configuré. Aucune ouverture du réseau ni exposition publique n’est effectuée par défaut.",
                            10.0,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        theme::pill(ui, &p, "Non configuré", p.warning, p.warning_bg);
                    });
                });
            });
        ui.add_space(8.0);
        if secondary_button(ui, &p, "Relancer l’assistant de premier lancement").clicked() {
            self.onboarding = Some(Onboarding {
                mode: self.data.settings.install_mode,
                storage_root: self.data.settings.storage_root.clone(),
                server_url: self.data.settings.server_url.clone(),
                write_test: None,
                connection_test: None,
            });
        }
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if secondary_button(ui, &p, "Confiance et signature de l’application").clicked() {
                self.settings_tab = 5;
            }
            ui.label(ui_text(
                "Empreinte SHA-256, signature, manifeste Windows et démarches d’autorisation.",
                9.6,
                p.faint,
            ));
        });
    }

    #[cfg(target_arch = "wasm32")]
    fn settings_storage(&mut self, ui: &mut egui::Ui) {
        ui.label(bold("Bibliothèque sur cet appareil", 13.0, self.palette.text));
        ui.label(ui_text("Cette édition conserve la bibliothèque dans le navigateur ou l’application Android.", 11.5, self.palette.muted));
    }

    #[cfg(not(target_arch = "wasm32"))]
    fn settings_storage(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        ui.label(bold("Racine de la bibliothèque", 13.0, p.text));
        ui.label(ui_text(
            "Le stockage n’est jamais lié au dossier d’installation. GED&ON teste les droits réels avant d’accepter un dossier ; certains emplacements (Bureau, Documents, disque système) peuvent être protégés par l’ordinateur.",
            10.2,
            p.muted,
        ));
        ui.add_space(5.0);
        let mut path = self.storage_edit.clone();
        ui.horizontal(|ui| {
            ui.add(
                egui::TextEdit::singleline(&mut path)
                    .desired_width(ui.available_width() - 330.0)
                    .font(FontId::new(10.2, FontFamily::Monospace))
                    .margin(egui::Margin::symmetric(9, 7)),
            );
            if secondary_button(ui, &p, "Parcourir…").clicked() {
                self.storage_test = None;
                self.open_file_picker(PickerPurpose::StorageRoot);
            }
            if secondary_button(ui, &p, "Tester").clicked() {
                self.storage_test = Some(match crate::store::probe_write(
                    std::path::Path::new(path.trim()),
                ) {
                    Ok(_) => "Droits vérifiés : le service peut écrire dans ce dossier.".into(),
                    Err(e) => format!("Dossier protégé : {e}"),
                });
                if let Some(test) = self.storage_test.clone() {
                    let ok = test.starts_with("Droits vérifiés");
                    self.toast(
                        if ok {
                            "Emplacement accessible"
                        } else {
                            "Dossier protégé par le système"
                        },
                        &test,
                        ok,
                    );
                }
            }
            if primary_button(ui, &p, "Appliquer").clicked() {
                if path.trim() != self.data.settings.storage_root {
                    match crate::store::probe_write(std::path::Path::new(path.trim())) {
                        Ok(_) => {
                            self.confirm = Some(ConfirmState {
                                title: "Changer la racine de stockage ?".into(),
                                body: "Les fichiers gérés seront copiés vers la nouvelle racine, contrôlés par empreinte, puis la bascule sera appliquée. L’ancienne racine est conservée jusqu’à validation. Les identifiants, liens, versions et droits restent inchangés ; aucun écrasement n’est effectué.".to_string(),
                                confirm_label: "Changer la racine".into(),
                                danger: false,
                                action: ConfirmAction::MoveStorage { new_root: path.clone() },
                            });
                        }
                        Err(e) => {
                            self.storage_test = Some(format!("Dossier protégé : {e}"));
                            self.toast("Dossier protégé par le système", &e, false);
                        }
                    }
                }
            }
        });
        self.storage_edit = path;
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            if ui
                .add(
                    egui::Button::new(ui_text(
                        "Utiliser le dossier recommandé sur cet ordinateur",
                        9.8,
                        p.accent,
                    ))
                    .frame(false),
                )
                .clicked()
            {
                let recommended = crate::store::recommended_library_root();
                self.storage_edit = recommended.display().to_string();
                self.storage_test = Some(match crate::store::probe_write(&recommended) {
                    Ok(_) => "Droits vérifiés : le service peut écrire dans ce dossier.".into(),
                    Err(e) => format!("Dossier protégé : {e}"),
                });
            }
            if let Some(test) = &self.storage_test {
                ui.label(ui_text(
                    test,
                    9.8,
                    if test.starts_with("Droits vérifiés") {
                        p.success
                    } else {
                        p.warning
                    },
                ));
            }
        });
        if let Some(test) = self.storage_test.clone() {
            if !test.starts_with("Droits vérifiés") {
                ui.add_space(5.0);
                egui::Frame::new()
                    .fill(p.warning_bg)
                    .stroke(Stroke::new(1.0_f32, p.warning))
                    .corner_radius(egui::CornerRadius::same(10))
                    .inner_margin(egui::Margin::same(10))
                    .show(ui, |ui| {
                        ui.label(bold(
                            "Le système protège cet emplacement — GED&ON ne le contourne pas",
                            10.4,
                            p.text,
                        ));
                        ui.label(ui_text(
                            "Deux solutions : garder le dossier recommandé dans votre profil, ou autoriser GED&ON dans les réglages de sécurité du système. Un dossier protégé n’est pas un dossier perdu : rien n’est déplacé sans votre validation.",
                            9.6,
                            p.muted,
                        ));
                        ui.horizontal(|ui| {
                            if primary_button(ui, &p, "Utiliser le dossier recommandé").clicked() {
                                let recommended = crate::store::recommended_library_root();
                                self.storage_edit = recommended.display().to_string();
                                self.storage_test = Some(match crate::store::probe_write(&recommended)
                                {
                                    Ok(_) => {
                                        "Droits vérifiés : le service peut écrire dans ce dossier."
                                            .into()
                                    }
                                    Err(e) => format!("Dossier protégé : {e}"),
                                });
                            }
                            if secondary_button(ui, &p, "Confiance système").clicked() {
                                self.settings_tab = 5;
                            }
                            #[cfg(target_os = "windows")]
                            if secondary_button(ui, &p, "Sécurité Windows").clicked() {
                                match crate::trust::open_windows_security() {
                                    Ok(()) => self.toast(
                                        "Sécurité Windows ouverte",
                                        "Autorisez gedon-plus.exe dans « Accès contrôlé aux dossiers », puis revenez tester.",
                                        true,
                                    ),
                                    Err(err) => self.toast("Ouverture impossible", &err, false),
                                }
                            }
                        });
                    });
            }
        }
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            ui.label(ui_text("Bibliothèque active :", 9.8, p.faint));
            ui.label(mono(&self.data.settings.storage_root, 9.2, p.muted));
        });
        ui.horizontal(|ui| {
            ui.label(ui_text("Données de l’application :", 9.8, p.faint));
            ui.label(mono(&self.store.base.display().to_string(), 9.2, p.muted));
        });
        if let Some(note) = &self.data_root_note {
            ui.add_space(4.0);
            ui.label(ui_text(note, 9.6, p.warning));
        }
        ui.add_space(12.0);
        ui.separator();
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Arborescence physique partagée", 13.0, p.text));
                ui.label(ui_text(
                    "Un réglage partagé pour les nouveaux fichiers. Chaque personne garde sa propre vue de classement.",
                    10.2,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui
                    .add(
                        egui::Button::new(ui_text("Aperçu sur plusieurs pièces", 10.2, p.accent))
                            .frame(false),
                    )
                    .clicked()
                {
                    self.tree_preview_open = !self.tree_preview_open;
                }
            });
        });
        ui.add_space(8.0);
        let levels = self.data.settings.tree_levels.clone();
        for (idx, level) in levels.iter().enumerate() {
            ui.horizontal(|ui| {
                ui.label(ui_text(&format!("{}", idx + 1), 9.5, p.faint));
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(9))
                    .inner_margin(egui::Margin::symmetric(10, 6))
                    .show(ui, |ui| {
                        ui.set_width(390.0);
                        ui.label(ui_text(level, 10.5, p.text));
                    });
                if ui.add(egui::Button::new("↑").frame(false)).clicked() && idx > 0 {
                    let mut new_levels = levels.clone();
                    new_levels.swap(idx, idx - 1);
                    self.data.settings.tree_levels = new_levels;
                    self.save();
                }
                if ui.add(egui::Button::new("↓").frame(false)).clicked() && idx + 1 < levels.len()
                {
                    let mut new_levels = levels.clone();
                    new_levels.swap(idx, idx + 1);
                    self.data.settings.tree_levels = new_levels;
                    self.save();
                }
                if ui.add(egui::Button::new("×").frame(false)).clicked() {
                    let mut new_levels = levels.clone();
                    new_levels.remove(idx);
                    self.data.settings.tree_levels = new_levels;
                    self.save();
                }
            });
        }
        ui.horizontal(|ui| {
            egui::ComboBox::from_id_salt("tree-add")
                .width(220.0)
                .selected_text(&self.tree_add_level)
                .show_ui(ui, |ui| {
                    for level in TREE_LEVELS {
                        ui.selectable_value(&mut self.tree_add_level, level.to_string(), *level);
                    }
                });
            if secondary_button(ui, &p, "+ Ajouter un niveau").clicked()
                && !self
                    .data
                    .settings
                    .tree_levels
                    .iter()
                    .any(|l| l == &self.tree_add_level)
            {
                self.data
                    .settings
                    .tree_levels
                    .push(self.tree_add_level.clone());
                self.save();
            }
            if ui
                .add(egui::Button::new(ui_text("Aucun niveau", 10.0, p.muted)).frame(false))
                .clicked()
            {
                self.data.settings.tree_levels.clear();
                self.save();
            }
        });
        ui.add_space(5.0);
        ui.label(ui_text(
            "Année et mois utilisent la date du document. Les mois sont numérotés 01 à 12. Un libellé saisi n’est jamais utilisé comme chemin brut.",
            9.4,
            p.faint,
        ));
        if self.tree_preview_open {
            ui.add_space(8.0);
            let docs: Vec<Document> = self.visible_docs().into_iter().take(4).cloned().collect();
            egui::Frame::new()
                .fill(p.surface_alt)
                .corner_radius(egui::CornerRadius::same(12))
                .inner_margin(egui::Margin::same(10))
                .show(ui, |ui| {
                    ui.label(bold("Simulation — aucun fichier n’est déplacé", 10.5, p.warning));
                    for doc in docs {
                        let segs = physical_segments(&doc, &self.data.settings.tree_levels);
                        ui.horizontal(|ui| {
                            ui.label(ui_text(&truncate_chars(&doc.title, 34), 9.8, p.text));
                            ui.label(ui_text("→", 9.5, p.faint));
                            ui.label(mono(&segs.join(" / "), 9.0, p.muted));
                        });
                    }
                    if ui.button("Confirmer et appliquer aux futurs dépôts").clicked() {
                        self.save();
                        self.toast(
                            "Arborescence enregistrée",
                            "La règle s’applique aux nouveaux fichiers. Aucun original n’a été déplacé.",
                            true,
                        );
                    }
                });
        }
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Volumes gérés", 11.0, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let count: usize = self.data.documents.iter().map(|d| d.versions.len()).sum();
                        let bytes: u64 = self
                            .data
                            .documents
                            .iter()
                            .flat_map(|d| d.versions.iter())
                            .map(|v| v.size)
                            .sum();
                        ui.label(ui_text(&format!("{count} versions · {}", human_size(bytes)), 10.0, p.muted));
                    });
                });
                ui.label(ui_text(
                    "Les originaux seulement référencés ne sont pas comptés dans le stockage GED&ON et ne sont pas sauvegardés.",
                    9.3,
                    p.faint,
                ));
            });
    }

    #[cfg(target_arch = "wasm32")]
    fn settings_backup(&mut self, ui: &mut egui::Ui) {
        ui.label(bold("Sauvegarde et restauration", 13.0, self.palette.text));
        ui.label(ui_text("Utilisez Enregistrer une copie et Ouvrir une sauvegarde dans la barre supérieure pour gérer les copies ZIP de la bibliothèque.", 11.5, self.palette.muted));
    }

    #[cfg(not(target_arch = "wasm32"))]
    fn settings_backup(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Sauvegarde et restauration", 13.0, p.text));
                ui.label(ui_text(
                    "Une sauvegarde de sécurité est obligatoire avant mise à jour ou réorganisation.",
                    10.2,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "Sauvegarder maintenant").clicked() {
                    let result = self.store.backup(&mut self.data, None);
                    match result {
                        Ok(report) => {
                            self.audit(
                                "Sauvegarde",
                                &format!(
                                    "{} enregistrements, {} fichiers, empreinte {}",
                                    report.records, report.files, report.state_sha256
                                ),
                                "Normal",
                            );
                            self.save();
                            self.toast(
                                "Sauvegarde terminée",
                                &format!(
                                    "{} · {} fichiers · manifeste vérifiable",
                                    report.folder, report.files
                                ),
                                true,
                            );
                        }
                        Err(err) => self.toast("Sauvegarde échouée", &err, false),
                    }
                }
            });
        });
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.set_width((ui.available_width() - 20.0) * 0.58);
                field_label(ui, &p, "Destination distincte du dossier de données", None);
                text_input(
                    ui,
                    &mut self.data.settings.backup_dir,
                    "Dossier de sauvegarde",
                );
            });
            ui.add_space(8.0);
            ui.vertical(|ui| {
                ui.set_width(ui.available_width());
                field_label(ui, &p, "Fréquence", None);
                egui::ComboBox::from_id_salt("backup-freq")
                    .width(ui.available_width())
                    .selected_text(&self.data.settings.backup_frequency)
                    .show_ui(ui, |ui| {
                        for freq in ["Chaque jour", "Chaque semaine", "Manuelle uniquement"] {
                            ui.selectable_value(
                                &mut self.data.settings.backup_frequency,
                                freq.to_string(),
                                freq,
                            );
                        }
                    });
            });
        });
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            ui.label(ui_text("Heure de passage", 10.0, p.muted));
            ui.add(
                egui::TextEdit::singleline(&mut self.data.settings.backup_hour)
                    .desired_width(70.0)
                    .font(FontId::new(10.5, FontFamily::Monospace)),
            );
            if secondary_button(ui, &p, "Enregistrer la fréquence").clicked() {
                self.save();
                self.toast(
                    "Fréquence enregistrée",
                    "La prochaine sauvegarde est calculée à partir de l’heure choisie.",
                    true,
                );
            }
        });
        ui.add_space(8.0);
        let total_w = ui.available_width();
        ui.horizontal(|ui| {
            stat_block(
                ui,
                &p,
                "Dernière sauvegarde",
                &self
                    .data
                    .settings
                    .last_backup
                    .as_deref()
                    .map(short_date)
                    .unwrap_or_else(|| "Jamais".into()),
                p.success_bg,
                p.success,
                (total_w - 20.0) / 3.0,
            );
            ui.add_space(10.0);
            stat_block(
                ui,
                &p,
                "Prochain passage",
                &self
                    .data
                    .settings
                    .next_backup
                    .as_deref()
                    .map(local_date)
                    .unwrap_or_else(|| "À planifier".into()),
                p.info_bg,
                p.info,
                (total_w - 20.0) / 3.0,
            );
            ui.add_space(10.0);
            stat_block(
                ui,
                &p,
                "Dernier contrôle",
                &self
                    .data
                    .settings
                    .last_backup
                    .as_deref()
                    .map(|_| "Manifeste lisible".to_string())
                    .unwrap_or_else(|| "À effectuer".to_string()),
                p.surface_alt,
                p.muted,
                (total_w - 20.0) / 3.0,
            );
        });
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.label(bold("Contenu et limites", 11.0, p.text));
                for line in [
                    "La sauvegarde contient métadonnées, versions, liens, droits et journal.",
                    "Elle contient les fichiers gérés et leur empreinte SHA-256.",
                    "Les originaux seulement référencés ne sont pas inclus : conservez leur source.",
                    "La restauration se fait d’abord dans un dossier isolé ; la GED active n’est pas écrasée sans validation.",
                ] {
                    ui.horizontal(|ui| {
                        ui.label(ui_text("·", 10.0, p.accent));
                        ui.label(ui_text(line, 9.8, p.muted));
                    });
                }
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    if secondary_button(ui, &p, "Vérifier la dernière sauvegarde").clicked() {
                        {
                            let dir = self.data.settings.backup_dir.clone();
                            let candidates = crate::platform_fs::read_dir(&dir)
                                .ok()
                                .and_then(|entries| {
                                    entries
                                        .flatten()
                                        .filter(|e| e.path().file_is_dir())
                                        .map(|e| e.path())
                                        .max()
                                });
                            match candidates {
                                Some(folder) => match self.store.check_backup(&folder) {
                                    Ok(msg) => self.toast("Sauvegarde vérifiée", &msg, true),
                                    Err(err) => self.toast("Contrôle échoué", &err, false),
                                },
                                None => self.toast(
                                    "Aucune sauvegarde",
                                    "Lancez d’abord une sauvegarde manuelle.",
                                    false,
                                ),
                            }
                        }
                    }
                    if secondary_button(ui, &p, "Restaurer dans un dossier de test").clicked() {
                        let result = self.restore_to_test_folder();
                        match result {
                            Ok(msg) => self.toast("Restauration de test", &msg, true),
                            Err(err) => self.toast("Restauration impossible", &err, false),
                        }
                    }
                });
            });
    }

    fn restore_to_test_folder(&mut self) -> Result<String, String> {
        let candidates = crate::platform_fs::read_dir(&self.data.settings.backup_dir)
            .map_err(|e| format!("Destination de sauvegarde illisible : {e}"))?
            .flatten()
            .filter(|e| e.path().file_is_dir())
            .map(|e| e.path())
            .max()
            .ok_or_else(|| "Aucune sauvegarde disponible.".to_string())?;
        self.store.check_backup(&candidates)?;
        let test_dir = self.store.base.join(format!(
            "restauration-test-{}",
            Local::now().format("%Y%m%d-%H%M%S")
        ));
        crate::platform_fs::create_dir_all(&test_dir).map_err(|e| e.to_string())?;
        crate::platform_fs::copy(
            candidates.join("etat-gedon.json"),
            test_dir.join("etat-gedon.json"),
        )
        .map_err(|e| e.to_string())?;
        let text =
            crate::platform_fs::read_to_string(test_dir.join("etat-gedon.json")).map_err(|e| e.to_string())?;
        let parsed: AppData = serde_json::from_str(&text).map_err(|e| e.to_string())?;
        Ok(format!(
            "{} enregistrements restaurés et relus dans un dossier isolé. La GED active n’a pas été modifiée.",
            parsed.documents.len()
        ))
    }

    fn settings_appearance(&mut self, ui: &mut egui::Ui, ctx: &egui::Context) {
        let p = self.palette;
        ui.label(bold("Apparence et accessibilité", 13.0, p.text));
        ui.label(ui_text(
            "Les préférences sont propres à ce compte. Le contraste renforcé et le mode opaque restent utilisables au clavier.",
            10.2,
            p.muted,
        ));
        ui.add_space(8.0);
        let mut changed = false;
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(13))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width() * 0.48);
                        if ui
                            .checkbox(
                                &mut self.data.settings.preferences.dark_mode,
                                "Affichage sombre",
                            )
                            .changed()
                        {
                            changed = true;
                        }
                        if ui
                            .checkbox(
                                &mut self.data.settings.preferences.high_contrast,
                                "Contraste renforcé",
                            )
                            .changed()
                        {
                            changed = true;
                        }
                        if ui
                            .checkbox(
                                &mut self.data.settings.preferences.reduce_transparency,
                                "Réduire la transparence (mode opaque)",
                            )
                            .changed()
                        {
                            changed = true;
                        }
                        if ui
                            .checkbox(
                                &mut self.data.settings.preferences.reduce_motion,
                                "Réduire les animations",
                            )
                            .changed()
                        {
                            changed = true;
                        }
                    });
                    ui.vertical(|ui| {
                        ui.set_width(ui.available_width());
                        field_label(ui, &p, "Page d’ouverture", None);
                        egui::ComboBox::from_id_salt("launch-screen")
                            .width(200.0)
                            .selected_text(&self.data.settings.preferences.launch_screen)
                            .show_ui(ui, |ui| {
                                for screen in ["Tableau de bord", "À classer", "Bibliothèque"] {
                                    ui.selectable_value(
                                        &mut self.data.settings.preferences.launch_screen,
                                        screen.to_string(),
                                        screen,
                                    );
                                }
                            });
                        ui.add_space(5.0);
                        field_label(ui, &p, "Densité des tables", None);
                        egui::ComboBox::from_id_salt("density")
                            .width(200.0)
                            .selected_text(&self.data.settings.preferences.density)
                            .show_ui(ui, |ui| {
                                for mode in ["Confortable", "Compacte"] {
                                    ui.selectable_value(
                                        &mut self.data.settings.preferences.density,
                                        mode.to_string(),
                                        mode,
                                    );
                                }
                            });
                    });
                });
            });
        if changed {
            self.refresh_palette(ctx);
            self.save();
        }
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if primary_button(ui, &p, "Enregistrer mes préférences").clicked() {
                self.refresh_palette(ctx);
                self.save();
                self.toast(
                    "Préférences enregistrées",
                    "La page d’ouverture et l’apparence seront appliquées à votre prochaine connexion.",
                    true,
                );
            }
            ui.label(ui_text(
                "Chaque compte garde ses propres préférences, sans changer celles des autres.",
                9.4,
                p.faint,
            ));
        });
        ui.add_space(10.0);
        ui.label(bold("PALETTE DES MODULES", 9.5, p.faint));
        ui.horizontal(|ui| {
            for (name, color) in [
                ("GEDéON", p.lavender),
                ("CRM", p.coral),
                ("Learning", p.blue),
                ("Budget", p.mint),
                ("RH", p.peach),
            ] {
                egui::Frame::new()
                    .fill(color)
                    .corner_radius(egui::CornerRadius::same(11))
                    .inner_margin(egui::Margin::symmetric(13, 9))
                    .show(ui, |ui| {
                        ui.label(bold(name, 10.5, Color32::from_rgb(29, 40, 65)));
                    });
            }
        });
        ui.add_space(5.0);
        ui.label(ui_text(
            "Les accents identifient un module mais ne signalent jamais seuls un état : chaque statut porte un libellé et une icône.",
            9.5,
            p.faint,
        ));
        ui.add_space(8.0);
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.label(bold("Aperçu des composants", 10.5, p.text));
                ui.horizontal(|ui| {
                    theme::status_chip(ui, &p, DocStatus::AClasser);
                    theme::status_chip(ui, &p, DocStatus::AValider);
                    theme::status_chip(ui, &p, DocStatus::Valide);
                    ui.label(ui_text("✓ Réussite", 10.0, p.success));
                    ui.label(ui_text("! Attention", 10.0, p.warning));
                    ui.label(ui_text("× Erreur", 10.0, p.danger));
                });
            });
    }

    fn settings_data(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Données, échanges et limites", 13.0, p.text));
                ui.label(ui_text(
                    "Format d’échange versionné, dictionnaire et écarts honnêtes de cette version.",
                    10.2,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, &p, "Exporter le manifeste JSONL").clicked() {
                    match self.export_events() {
                        Ok(msg) => self.toast("Export prêt", &msg, true),
                        Err(err) => self.toast("Export impossible", &err, false),
                    }
                }
            });
        });
        ui.add_space(8.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Contrat d’échange", 10.8, p.text));
                    theme::pill(ui, &p, "schema_version 1", p.muted, p.surface);
                    theme::pill(ui, &p, "UTF-8 · JSONL + manifeste", p.muted, p.surface);
                });
                ui.label(ui_text(
                    "Clé de correspondance : tenant_id + source_module + entity_type + entity_id. Un second import du même lot ajoute zéro objet et zéro mouvement.",
                    9.6,
                    p.muted,
                ));
            });
        ui.add_space(10.0);
        ui.horizontal_top(|ui| {
            ui.vertical(|ui| {
                ui.set_width(ui.available_width() * 0.48);
                ui.label(bold("DICTIONNAIRE DES DONNÉES", 9.5, p.faint));
                data_dictionary(ui, &p);
            });
            ui.add_space(14.0);
            ui.vertical(|ui| {
                ui.set_width(ui.available_width());
                ui.label(bold("ÉCARTS ET LIMITES DE CETTE VERSION", 9.5, p.faint));
                for (title, body) in [
                    ("Stockage local", "L’état métier est conservé dans un fichier versionné atomiquement. La base SQLite du cahier des charges n’est pas embarquée dans ce build ; le format de sauvegarde reste stable et vérifiable."),
                    ("Serveur partagé", "Les trois modes sont proposés et testés à l’écran. Le service PostgreSQL/TLS et le client réseau ne sont pas packagés ici : aucun connecteur fictif n’est affiché comme prêt."),
                    ("OCR", "La lecture locale exploite la couche texte des PDF. La reconnaissance d’images sans texte est signalée « illisible » et la pièce reste trouvable par ses métadonnées."),
                    ("Copie temporaire", "Le partage HTTPS de copie temporaire n’est pas configuré. Le partage local nominatif, l’expiration et la révocation sont opérationnels dans l’application."),
                    ("Notion / Solution Plus", "Les écrans de reprise sont des simulations explicites ; aucun import réel n’est déclaré connecté."),
                ] {
                    egui::Frame::new()
                        .fill(p.surface)
                        .stroke(Stroke::new(1.0_f32, p.border))
                        .corner_radius(egui::CornerRadius::same(10))
                        .inner_margin(egui::Margin::same(9))
                        .show(ui, |ui| {
                            ui.label(bold(title, 10.4, p.text));
                            ui.label(ui_text(body, 9.3, p.muted));
                        });
                    ui.add_space(4.0);
                }
            });
        });
    }

    // ---------------------------------------------------------------------
    // Confiance du système
    // ---------------------------------------------------------------------

    fn settings_trust(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        if self.trust_snapshot.is_none() {
            self.trust_snapshot = Some(crate::trust::snapshot());
        }
        let snapshot = match self.trust_snapshot.clone() {
            Some(snapshot) => snapshot,
            None => return,
        };
        let signed = matches!(
            &snapshot.signature,
            crate::trust::SignatureState::Embedded
        );
        let status_color = if signed { p.success } else { p.warning };
        let status_bg = if signed { p.success_bg } else { p.warning_bg };

        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Confiance du système", 13.0, p.text));
                ui.label(ui_text(
                    "Ce que GED&ON montre à Windows ou à macOS, et ce qu’il refuse de faire. Aucune signature n’est inventée.",
                    10.2,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(
                    ui,
                    &p,
                    if signed { "Signature présente" } else { "Non signé" },
                    status_color,
                    status_bg,
                );
            });
        });
        ui.add_space(10.0);

        egui::Frame::new()
            .fill(status_bg)
            .stroke(Stroke::new(1.0_f32, status_color))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::same(14))
            .show(ui, |ui| {
                ui.horizontal_top(|ui| {
                    ui.label(ui_text(if signed { "✓" } else { "!" }, 22.0, status_color));
                    ui.vertical(|ui| {
                        ui.label(bold(
                            if signed {
                                "L’éditeur est identifié par une signature"
                            } else {
                                "Exécutable non signé : le système peut le signaler"
                            },
                            13.0,
                            p.text,
                        ));
                        ui.label(ui_text(
                            if signed {
                                "Le système peut vérifier l’éditeur de ce build. La validité finale dépend du certificat et de la chaîne de confiance de l’ordinateur."
                            } else {
                                "Ce build de test n’embarque pas de certificat d’éditeur. SmartScreen ou Gatekeeper peut donc afficher un avertissement au premier lancement, et la protection des dossiers peut refuser un emplacement protégé. GED&ON ne contourne pas ces protections : il les explique et propose un dossier autorisé."
                            },
                            10.2,
                            p.text,
                        ));
                        ui.add_space(3.0);
                        ui.label(ui_text(
                            "Un exécutable non signé n’est pas dangereux en soi ; il est simplement impossible à authentifier par le système. Pour une diffusion large, faites-le signer par un certificat reconnu.",
                            9.6,
                            p.muted,
                        ));
                    });
                });
            });
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if secondary_button(ui, &p, "Revérifier").clicked() {
                self.trust_snapshot = Some(crate::trust::snapshot());
                self.toast(
                    "Vérification terminée",
                    "Empreinte et signature de l’exécutable relues.",
                    true,
                );
            }
            if secondary_button(ui, &p, "Copier l’empreinte SHA-256").clicked() {
                ui.ctx().copy_text(snapshot.sha256.clone());
                self.toast(
                    "Empreinte copiée",
                    "Collez-la dans votre dossier de diffusion ou votre outil de signature.",
                    true,
                );
            }
            if secondary_button(ui, &p, "Ouvrir l’emplacement").clicked() {
                match crate::trust::open_exe_folder() {
                    Ok(()) => {}
                    Err(err) => self.toast("Ouverture impossible", &err, false),
                }
            }
            #[cfg(target_os = "windows")]
            if secondary_button(ui, &p, "Sécurité Windows").clicked() {
                match crate::trust::open_windows_security() {
                    Ok(()) => self.toast(
                        "Sécurité Windows ouverte",
                        "Vous seul pouvez autoriser GED&ON dans « Accès contrôlé aux dossiers ».",
                        true,
                    ),
                    Err(err) => self.toast("Ouverture impossible", &err, false),
                }
            }
            if secondary_button(ui, &p, "Tester le dossier de données").clicked() {
                let test = match crate::store::probe_write(&snapshot.data_root) {
                    Ok(_) => "Droits vérifiés : le service peut écrire dans le dossier de données.".to_string(),
                    Err(err) => format!("Dossier protégé : {err}"),
                };
                let ok = test.starts_with("Droits vérifiés");
                self.storage_test = Some(test.clone());
                self.toast(
                    if ok { "Dossier accessible" } else { "Dossier protégé" },
                    &test,
                    ok,
                );
            }
        });
        ui.add_space(10.0);

        ui.label(bold("IDENTITÉ DE L’EXÉCUTABLE", 9.5, p.faint));
        ui.add_space(4.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::same(12))
            .show(ui, |ui| {
                egui::Grid::new("trust-identity-grid")
                    .num_columns(2)
                    .spacing([16.0, 6.0])
                    .show(ui, |ui| {
                        trust_row(ui, &p, "Fichier", &snapshot.exe.display().to_string(), true);
                        trust_row(
                            ui,
                            &p,
                            "Version",
                            &format!(
                                "{} · {} ({})",
                                snapshot.version,
                                snapshot.os_label(),
                                snapshot.arch
                            ),
                            false,
                        );
                        trust_row(ui, &p, "Taille", &snapshot.size_label(), false);
                        trust_row(
                            ui,
                            &p,
                            "SHA-256",
                            if snapshot.sha256.is_empty() {
                                "Illisible — vérifiez les droits de lecture du fichier."
                            } else {
                                &snapshot.sha256
                            },
                            true,
                        );
                        trust_row(
                            ui,
                            &p,
                            "Signature",
                            match &snapshot.signature {
                                crate::trust::SignatureState::Unsigned => {
                                    if cfg!(target_os = "windows") {
                                        "Aucun bloc de signature Authenticode"
                                    } else if cfg!(target_os = "macos") {
                                        "Aucune signature Mach-O (codesign)"
                                    } else {
                                        "Aucune signature de code vérifiée"
                                    }
                                }
                                crate::trust::SignatureState::Embedded => {
                                    "Bloc présent (validité contrôlée par le système)"
                                }
                                crate::trust::SignatureState::Unreadable(err) => err,
                            },
                            false,
                        );
                        trust_row(
                            ui,
                            &p,
                            "Marque « téléchargé »",
                            if snapshot.downloaded_mark {
                                "Oui — Windows peut afficher SmartScreen"
                            } else {
                                "Non"
                            },
                            false,
                        );
                        if cfg!(target_os = "windows") {
                            trust_row(
                                ui,
                                &p,
                                "Manifeste et version",
                                if snapshot.windows_identity_embedded {
                                    "Embarqués · asInvoker · Windows 10/11 · DPI par moniteur · chemins longs · UTF-8"
                                } else {
                                    "Non embarqués (rc.exe absent lors du build) — voir la note de build"
                                },
                                false,
                            );
                        }
                        trust_row(
                            ui,
                            &p,
                            "Dossier de données",
                            &snapshot.data_root.display().to_string(),
                            true,
                        );
                        trust_row(
                            ui,
                            &p,
                            "Bibliothèque",
                            &snapshot.library_root.display().to_string(),
                            true,
                        );
                        trust_row(ui, &p, "Dernière vérification", &snapshot.checked_at, false);
                    });
            });
        ui.add_space(12.0);

        ui.horizontal_top(|ui| {
            ui.vertical(|ui| {
                ui.set_width((ui.available_width() * 0.47).max(260.0));
                ui.label(bold("CE QUE GED&ON DEMANDE", 9.5, p.faint));
                ui.add_space(4.0);
                for principle in crate::trust::trust_principles() {
                    ui.horizontal_top(|ui| {
                        ui.label(ui_text("✓", 10.5, p.success));
                        ui.label(ui_text(principle, 9.8, p.text));
                    });
                    ui.add_space(3.0);
                }
            });
            ui.add_space(16.0);
            ui.vertical(|ui| {
                ui.label(bold("SI LE SYSTÈME AFFICHE UN AVERTISSEMENT", 9.5, p.faint));
                ui.add_space(4.0);
                for (title, body) in trust_help_steps() {
                    egui::Frame::new()
                        .fill(p.surface)
                        .stroke(Stroke::new(1.0_f32, p.border))
                        .corner_radius(egui::CornerRadius::same(10))
                        .inner_margin(egui::Margin::same(9))
                        .show(ui, |ui| {
                            ui.label(bold(title, 10.4, p.text));
                            ui.label(ui_text(body, 9.4, p.muted));
                        });
                    ui.add_space(4.0);
                }
            });
        });
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.info_bg)
            .corner_radius(egui::CornerRadius::same(10))
            .inner_margin(egui::Margin::same(10))
            .show(ui, |ui| {
                ui.label(ui_text(
                    "Ce que GED&ON ne fera jamais : demander les droits administrateur pour écrire dans un dossier protégé, retirer silencieusement une marque de sécurité, installer un certificat à votre insu, ni envoyer l’exécutable ou vos documents à un service de réputation. La décision d’autoriser l’application vous appartient, ou à votre administrateur.",
                    9.6,
                    p.muted,
                ));
            });
    }

    // ---------------------------------------------------------------------
    // Admin
    // ---------------------------------------------------------------------

    pub fn admin_screen(&mut self, ui: &mut egui::Ui, _ctx: &egui::Context) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Gestion", 23.0, p.text));
                ui.label(ui_text(
                    "Droits, reprise, corbeille et journal. L’administrateur technique n’a pas d’accès implicite aux pièces confidentielles.",
                    11.5,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                theme::pill(ui, &p, "Journal actif", p.success, p.success_bg);
            });
        });
        ui.add_space(10.0);
        ui.horizontal(|ui| {
            for (i, label) in ["Vue d’ensemble", "Imports", "Corbeille", "Journal"]
                .iter()
                .enumerate()
            {
                let active = self.admin_tab == i;
                if ui
                    .add(
                        egui::Button::new(ui_text(
                            *label,
                            11.0,
                            if active { p.lavender_text } else { p.muted },
                        ))
                        .fill(if active {
                            p.lavender
                        } else {
                            Color32::TRANSPARENT
                        })
                        .stroke(Stroke::NONE)
                        .corner_radius(egui::CornerRadius::same(8)),
                    )
                    .clicked()
                {
                    self.admin_tab = i;
                }
            }
        });
        ui.add_space(9.0);
        match self.admin_tab {
            0 => self.admin_overview(ui),
            1 => self.admin_imports(ui),
            2 => self.admin_trash(ui),
            _ => self.admin_journal(ui),
        }
    }

    fn admin_overview(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let total_w = ui.available_width();
        ui.horizontal(|ui| {
            stat_block(
                ui,
                &p,
                "Structures",
                &format!("{}", self.data.tenants.len()),
                p.lavender,
                p.lavender_text,
                (total_w - 20.0) / 3.0,
            );
            ui.add_space(10.0);
            stat_block(
                ui,
                &p,
                "Comptes",
                &format!("{}", self.data.users.len()),
                p.blue,
                p.info,
                (total_w - 20.0) / 3.0,
            );
            ui.add_space(10.0);
            stat_block(
                ui,
                &p,
                "Pièces visibles",
                &format!("{}", self.visible_docs().len()),
                p.mint,
                p.success,
                (total_w - 20.0) / 3.0,
            );
        });
        ui.add_space(10.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(13))
            .show(ui, |ui| {
                ui.label(bold("Matrice des autorisations", 12.0, p.text));
                ui.label(ui_text(
                    "Le rôle donne un cadre ; toute restriction nominative ou institutionnelle reste prioritaire.",
                    9.5,
                    p.muted,
                ));
                ui.add_space(5.0);
                let roles = ["Lecteur", "Contributeur", "Valideur", "Administrateur d’espace"];
                let perms = ["Lire", "Déposer", "Valider", "Partager", "Gérer les droits"];
                let width = ui.available_width();
                let col = width / 6.0;
                ui.allocate_ui(egui::vec2(width, 24.0), |ui| {
                    let (rect, _) = ui.allocate_exact_size(egui::vec2(width, 24.0), egui::Sense::hover());
                    paint_text(ui, egui::pos2(rect.left(), rect.center().y), "RÔLE", 8.8, p.faint, true);
                    for (i, perm) in perms.iter().enumerate() {
                        paint_text(
                            ui,
                            egui::pos2(rect.left() + col * (i as f32 + 1.0), rect.center().y),
                            perm,
                            8.5,
                            p.faint,
                            true,
                        );
                    }
                });
                let values = [
                    [true, false, false, false, false],
                    [true, true, false, false, false],
                    [true, true, true, true, false],
                    [true, true, true, true, true],
                ];
                for (ri, role) in roles.iter().enumerate() {
                    ui.horizontal(|ui| {
                        let (rect, _) = ui.allocate_exact_size(egui::vec2(width, 24.0), egui::Sense::hover());
                        paint_text(ui, egui::pos2(rect.left(), rect.center().y), role, 9.5, p.text, false);
                        for (ci, enabled) in values[ri].iter().enumerate() {
                            let color = if *enabled { p.success } else { p.faint };
                            ui.painter().text(
                                egui::pos2(rect.left() + col * (ci as f32 + 1.0), rect.center().y),
                                egui::Align2::LEFT_CENTER,
                                if *enabled { "✓" } else { "—" },
                                FontId::new(10.5, FontFamily::Proportional),
                                color,
                            );
                        }
                    });
                }
            });
        ui.add_space(10.0);
        split_columns(
            ui,
            0.5,
            14.0,
            |ui| {
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(12))
                    .show(ui, |ui| {
                        ui.label(bold("Passerelles Solution Plus", 11.5, p.text));
                        ui.label(ui_text(
                            "Aucun connecteur natif n’est déclaré prêt sans interface vérifiée.",
                            9.3,
                            p.faint,
                        ));
                        ui.add_space(4.0);
                        for (module, status, ok) in [
                            ("CRM Plus", "Import / export manuel", false),
                            ("Gestion Plus", "Non connecté", false),
                            ("Compta Plus", "Import / export manuel", false),
                            ("RH Plus", "Non connecté · cloisonné", false),
                            ("Projet Plus", "Liens seuls", true),
                            ("Budget Plus", "Totaux autorisés seulement", true),
                            ("Learning Plus", "Non connecté", false),
                        ] {
                            ui.horizontal(|ui| {
                                ui.label(ui_text("●", 9.0, if ok { p.info } else { p.faint }));
                                ui.label(ui_text(module, 9.8, p.text));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(ui_text(
                                        status,
                                        9.0,
                                        if ok { p.info } else { p.faint },
                                    ));
                                });
                            });
                        }
                    });
            },
            |ui| {
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(12))
                    .show(ui, |ui| {
                        ui.label(bold("Récupération tracée", 11.5, p.text));
                        ui.label(ui_text(
                            "Les administrateurs techniques n’accèdent pas implicitement aux dossiers confidentiels. Une procédure distincte, motif et journal sont requis.",
                            9.5,
                            p.muted,
                        ));
                        ui.add_space(6.0);
                        if secondary_button(ui, &p, "Ouvrir une procédure de récupération").clicked() {
                            self.toast(
                                "Procédure de récupération",
                                "Une demande motivée doit être validée par deux profils habilités et reste journalisée.",
                                true,
                            );
                        }
                        ui.add_space(5.0);
                        ui.label(ui_text(
                            "Aucune conformité de principe n’est annoncée : les obligations restent à évaluer avec votre conseil.",
                            8.8,
                            p.faint,
                        ));
                    });
            },
        );
    }

    fn admin_imports(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        ui.label(bold("Reprise et échanges", 13.0, p.text));
        ui.label(ui_text(
            "Simulation obligatoire avant import. Les originaux ne sont ni déplacés ni renommés. Aucun connecteur fictif.",
            10.2,
            p.muted,
        ));
        ui.add_space(8.0);
        ui.horizontal_top(|ui| {
            ui.vertical(|ui| {
                ui.set_width(ui.available_width() * 0.55);
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(13))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(bold("Reprise GEDéon 2.0 / Notion", 11.8, p.text));
                                theme::pill(ui, &p, "Simulation · données fictives", p.warning, p.warning_bg);
                            });
                        });
                        ui.label(ui_text(
                            "Un export Notion et ses fichiers disponibles, identifiants source conservés, liens orphelins signalés.",
                            9.5,
                            p.muted,
                        ));
                        ui.add_space(7.0);
                        for (label, value) in [
                            ("Pages", "128"),
                            ("Fichiers locaux", "41"),
                            ("Fichiers à récupérer", "7"),
                            ("Liens orphelins", "3"),
                            ("Doublons d’empreinte", "2"),
                        ] {
                            ui.horizontal(|ui| {
                                ui.label(ui_text(label, 9.8, p.muted));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(bold(value, 9.8, p.text));
                                });
                            });
                        }
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            if primary_button(ui, &p, "Simuler l’import").clicked() {
                                self.toast(
                                    "Simulation terminée",
                                    "Aucune écriture : 128 fiches proposées, 7 références sans fichier local, 3 liens à arbitrer.",
                                    true,
                                );
                            }
                            if secondary_button(ui, &p, "Voir la correspondance").clicked() {
                                self.toast(
                                    "Registre de correspondance",
                                    "Les champs d’origine restent en provenance ; aucun renommage automatique.",
                                    true,
                                );
                            }
                        });
                        ui.add_space(4.0);
                        ui.label(ui_text(
                            "Le champ manuel « Version » de Notion reste indicatif et ne reconstitue pas un historique.",
                            8.8,
                            p.faint,
                        ));
                    });
                ui.add_space(8.0);
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(13))
                    .show(ui, |ui| {
                        ui.label(bold("Import JSONL / CSV d’un module Solution Plus", 11.8, p.text));
                        ui.label(ui_text(
                            "Manifeste : schema_version, émetteur, structure, périmètre, horodatage, nombre d’enregistrements et SHA-256.",
                            9.5,
                            p.muted,
                        ));
                        ui.add_space(6.0);
                        egui::Frame::new()
                            .fill(p.surface_alt)
                            .corner_radius(egui::CornerRadius::same(9))
                            .inner_margin(egui::Margin::same(8))
                            .show(ui, |ui| {
                                ui.label(mono("module: CRM Plus  ·  42 événements  ·  SHA-256 9f2c…a71d", 9.0, p.muted));
                                ui.label(mono("Clé : tenant-nova + CRM Plus + adhesion + AD-2027-018", 9.0, p.muted));
                            });
                        ui.horizontal(|ui| {
                            if secondary_button(ui, &p, "Importer un lot fictif").clicked() {
                                self.toast(
                                    "Lot simulé",
                                    "42 événements reconnus. Un second import du même lot ajouterait zéro objet et zéro mouvement.",
                                    true,
                                );
                            }
                            if ui
                                .add(
                                    egui::Button::new(ui_text("Journal des rapprochements", 9.8, p.accent))
                                        .frame(false),
                                )
                                .clicked()
                            {
                                self.admin_tab = 3;
                            }
                        });
                    });
            });
            ui.add_space(12.0);
            ui.vertical(|ui| {
                ui.set_width(ui.available_width());
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(12))
                    .show(ui, |ui| {
                        ui.label(bold("Règles de reprise", 11.0, p.text));
                        for line in [
                            "Choisir dossier par dossier : Référencer sur place ou Copier.",
                            "Ne pas suivre les liens symboliques ni sortir des racines autorisées.",
                            "Les chemins source restent visibles des seuls profils habilités.",
                            "Une référence n’est pas une archive : elle n’est pas incluse dans la sauvegarde GED.",
                            "Un fichier référencé ne peut pas soutenir une écriture avant import explicite.",
                        ] {
                            ui.horizontal(|ui| {
                                ui.label(ui_text("·", 10.0, p.accent));
                                ui.label(ui_text(line, 9.3, p.muted));
                            });
                        }
                    });
            });
        });
    }

    fn admin_trash(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        let archived: Vec<Document> = self
            .data
            .documents
            .iter()
            .filter(|d| d.status == DocStatus::Archive && d.tenant_id == self.current_tenant)
            .cloned()
            .collect();
        ui.label(bold("Corbeille réversible", 13.0, p.text));
        ui.label(ui_text(
            "Aucune purge automatique. Une preuve figée liée à une écriture ne peut pas être purgée.",
            10.2,
            p.muted,
        ));
        ui.add_space(8.0);
        if archived.is_empty() {
            egui::Frame::new()
                .fill(p.surface_alt)
                .stroke(Stroke::new(1.0_f32, p.border))
                .corner_radius(egui::CornerRadius::same(13))
                .inner_margin(egui::Margin::same(18))
                .show(ui, |ui| {
                    empty_state(
                        ui,
                        &p,
                        "Corbeille vide",
                        "Les pièces archivées apparaîtront ici et resteront réversibles.",
                    );
                });
        } else {
            for doc in archived {
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(11))
                    .inner_margin(egui::Margin::same(10))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            ui.label(bold(&doc.title, 10.8, p.text));
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if secondary_button(ui, &p, "Restaurer").clicked() {
                                    if let Some(target) = self.doc_mut(&doc.id) {
                                        target.status = DocStatus::AClasser;
                                    }
                                    self.audit("Restauration", &format!("{} restaurée depuis la corbeille.", doc.title), "Normal");
                                    self.save();
                                }
                                if ui
                                    .add(egui::Button::new(ui_text("Purger", 9.5, p.danger)).frame(false))
                                    .clicked()
                                {
                                    if doc.links.iter().any(|l| l.module == "Compta Plus") {
                                        self.toast(
                                            "Purge impossible",
                                            "Un lien comptable figé protège cette pièce.",
                                            false,
                                        );
                                    } else {
                                        self.toast(
                                            "Purge soumise à revue",
                                            "Les règles de conservation et les liens de preuve doivent être contrôlés avant toute suppression.",
                                            false,
                                        );
                                    }
                                }
                            });
                        });
                    });
                ui.add_space(5.0);
            }
        }
    }

    fn admin_journal(&mut self, ui: &mut egui::Ui) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Journal des actions sensibles", 13.0, p.text));
                ui.label(ui_text(
                    "Les changements et accès sensibles sont tracés sans recopier le contenu des documents.",
                    10.2,
                    p.muted,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if secondary_button(ui, &p, "Exporter le journal").clicked() {
                    match self.export_events() {
                        Ok(msg) => self.toast("Journal exporté", &msg, true),
                        Err(err) => self.toast("Export impossible", &err, false),
                    }
                }
            });
        });
        ui.add_space(8.0);
        let events: Vec<AuditEvent> = self
            .data
            .audit
            .iter()
            .filter(|e| e.tenant_id == self.current_tenant)
            .cloned()
            .collect();
        egui::Frame::new()
            .fill(p.surface)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(13))
            .inner_margin(egui::Margin::same(0))
            .show(ui, |ui| {
                table_header(
                    ui,
                    &p,
                    &[
                        ("QUAND", 0.0),
                        ("ACTEUR", 0.20),
                        ("ACTION", 0.38),
                        ("DÉTAIL", 0.56),
                        ("SENSIBILITÉ", 0.88),
                    ],
                );
                let width = ui.available_width();
                for event in &events {
                    let (rect, _) =
                        ui.allocate_exact_size(egui::vec2(width, 42.0), egui::Sense::hover());
                    paint_text(
                        ui,
                        egui::pos2(rect.left() + 10.0, rect.center().y),
                        &local_date(&event.at),
                        8.8,
                        p.muted,
                        false,
                    );
                    paint_text(
                        ui,
                        egui::pos2(rect.left() + rect.width() * 0.20, rect.center().y),
                        &truncate_chars(&event.actor, 18),
                        9.3,
                        p.text,
                        false,
                    );
                    paint_text(
                        ui,
                        egui::pos2(rect.left() + rect.width() * 0.38, rect.center().y),
                        &event.action,
                        9.3,
                        p.text,
                        true,
                    );
                    paint_text(
                        ui,
                        egui::pos2(rect.left() + rect.width() * 0.56, rect.center().y),
                        &truncate_chars(&event.detail, 48),
                        8.8,
                        p.muted,
                        false,
                    );
                    paint_chip(
                        ui,
                        rect.center().y,
                        rect.left() + rect.width() * 0.88,
                        &event.sensitivity,
                        if event.sensitivity == "Confidentiel" {
                            p.danger
                        } else {
                            p.muted
                        },
                        if event.sensitivity == "Confidentiel" {
                            p.danger_bg
                        } else {
                            p.surface_alt
                        },
                    );
                    ui.painter().line_segment(
                        [
                            egui::pos2(rect.left() + 8.0, rect.bottom()),
                            egui::pos2(rect.right() - 8.0, rect.bottom()),
                        ],
                        Stroke::new(1.0_f32, p.border),
                    );
                }
            });
    }

    // ---------------------------------------------------------------------
    // Export helpers
    // ---------------------------------------------------------------------

    pub fn export_events(&mut self) -> Result<String, String> {
        let stamp = Local::now().format("%Y%m%d-%H%M%S").to_string();
        let folder = self
            .store
            .base
            .join("exports")
            .join(format!("export-{stamp}"));
        crate::platform_fs::create_dir_all(&folder).map_err(|e| e.to_string())?;
        let mut lines = Vec::new();
        for doc in self
            .data
            .documents
            .iter()
            .filter(|d| can_view(d, self.user()))
        {
            let version = doc
                .latest_version()
                .map(|v| v.id.clone())
                .unwrap_or_default();
            let event = serde_json::json!({
                "event_id": format!("evt-{}-{stamp}", doc.id),
                "tenant_id": doc.tenant_id,
                "source_module": "GED&ON Plus",
                "entity_type": "document",
                "entity_id": doc.id,
                "entity_version": version,
                "occurred_at": now_iso(),
                "action": "export_metadata",
                "fields": {
                    "title": doc.title,
                    "doc_type": doc.doc_type,
                    "status": doc.status.label(),
                    "client_code": doc.client_code,
                    "client_name": doc.client_name,
                    "folder_id": doc.folder_id,
                    "contract_ref": doc.contract_ref,
                    "product_ref": doc.product_ref,
                    "doc_date": doc.doc_date,
                    "keywords": doc.keywords,
                }
            });
            lines.push(serde_json::to_string(&event).map_err(|e| e.to_string())?);
        }
        let body = lines.join("\n") + "\n";
        crate::platform_fs::write(folder.join("evenements.jsonl"), body.as_bytes())
            .map_err(|e| e.to_string())?;
        let manifest = serde_json::json!({
            "schema_version": 1,
            "emitter": "GED&ON Plus",
            "tenant_scope": self.current_tenant,
            "scope": "documents visibles par le compte",
            "generated_at": now_iso(),
            "record_count": lines.len(),
            "sha256": sha256_bytes(body.as_bytes()),
        });
        crate::platform_fs::write(
            folder.join("manifeste.json"),
            serde_json::to_vec_pretty(&manifest).map_err(|e| e.to_string())?,
        )
        .map_err(|e| e.to_string())?;
        self.audit(
            "Export de métadonnées",
            &format!(
                "{} enregistrements exportés dans {}.",
                lines.len(),
                folder.display()
            ),
            "Normal",
        );
        self.save();
        Ok(format!(
            "{} enregistrements · manifeste et empreinte dans {}",
            lines.len(),
            folder.display()
        ))
    }

    pub fn export_manifest(&mut self) {
        match self.export_events() {
            Ok(msg) => self.toast("Export terminé", &msg, true),
            Err(err) => self.toast("Export impossible", &err, false),
        }
    }
}

// ---------------------------------------------------------------------------
// Generic widgets
// ---------------------------------------------------------------------------

const DOC_TYPES: &[&str] = &[
    "Bulletin d’adhésion",
    "Facture",
    "Contrat",
    "Correspondance",
    "Procédure",
    "Formulaire",
    "Réunion",
    "Juridique",
    "Communication",
    "RH",
    "Opérationnel",
    "Attestation",
    "Note de frais",
    "Budget",
    "Informatique",
    "Banque",
    "Devis",
    "Convention",
    "Avenant",
];

const TREE_LEVELS: &[&str] = &[
    "Nom du client",
    "Code client",
    "Numéro de dossier",
    "Année",
    "Mois",
    "Type de document",
    "Numéro de contrat",
    "Référence produit",
    "Projet",
    "Activité",
    "Champ personnalisé",
];

fn kpi_card(
    ui: &mut egui::Ui,
    p: &Palette,
    width: f32,
    label: &str,
    value: usize,
    sub: &str,
    glyph: &str,
    bg: Color32,
    fg: Color32,
) -> egui::Response {
    let (rect, response) = ui.allocate_exact_size(egui::vec2(width, 92.0), egui::Sense::click());
    let fill = if response.hovered() {
        p.surface_alt
    } else {
        p.surface
    };
    ui.painter()
        .rect_filled(rect, egui::CornerRadius::same(16), fill);
    ui.painter().rect_stroke(
        rect,
        egui::CornerRadius::same(16),
        Stroke::new(
            1.0_f32,
            if response.hovered() {
                p.border_strong
            } else {
                p.border
            },
        ),
        egui::StrokeKind::Inside,
    );
    let icon_rect = egui::Rect::from_min_size(
        egui::pos2(rect.left() + 13.0, rect.top() + 13.0),
        egui::vec2(28.0, 28.0),
    );
    ui.painter()
        .rect_filled(icon_rect, egui::CornerRadius::same(8), bg);
    ui.painter().text(
        icon_rect.center(),
        egui::Align2::CENTER_CENTER,
        glyph,
        FontId::new(14.0, FontFamily::Proportional),
        fg,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 50.0, rect.top() + 28.0),
        label,
        10.6,
        p.muted,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 13.0, rect.top() + 60.0),
        &value.to_string(),
        25.0,
        p.text,
        true,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 42.0, rect.top() + 65.0),
        sub,
        9.2,
        p.faint,
        false,
    );
    paint_right_text(
        ui,
        egui::pos2(rect.right() - 13.0, rect.top() + 27.0),
        "↗",
        12.0,
        p.faint,
        false,
    );
    response
}

fn mini_summary(
    ui: &mut egui::Ui,
    p: &Palette,
    label: &str,
    value: usize,
    bg: Color32,
    fg: Color32,
    width: f32,
) {
    egui::Frame::new()
        .fill(bg)
        .corner_radius(egui::CornerRadius::same(12))
        .inner_margin(egui::Margin::symmetric(12, 9))
        .show(ui, |ui| {
            ui.set_width(width - 24.0);
            ui.horizontal(|ui| {
                ui.label(ui_text(label, 10.2, fg));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(bold(&value.to_string(), 18.0, fg));
                });
            });
        });
}

fn stat_block(
    ui: &mut egui::Ui,
    p: &Palette,
    label: &str,
    value: &str,
    bg: Color32,
    fg: Color32,
    width: f32,
) {
    egui::Frame::new()
        .fill(p.surface)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(12))
        .inner_margin(egui::Margin::same(11))
        .show(ui, |ui| {
            ui.set_width(width - 22.0);
            ui.label(ui_text(label, 9.4, p.faint));
            ui.add_space(1.0);
            ui.label(bold(value, 13.0, fg));
            let _ = bg;
        });
}

fn table_header(ui: &mut egui::Ui, p: &Palette, cols: &[(&str, f32)]) {
    let width = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(egui::vec2(width, 22.0), egui::Sense::hover());
    for (label, x) in cols {
        if *x == 0.0 {
            paint_text(
                ui,
                egui::pos2(rect.left() + 10.0, rect.center().y),
                label,
                8.6,
                p.faint,
                true,
            );
        } else {
            paint_text(
                ui,
                egui::pos2(rect.left() + rect.width() * x, rect.center().y),
                label,
                8.6,
                p.faint,
                true,
            );
        }
    }
}

fn empty_state(ui: &mut egui::Ui, p: &Palette, title: &str, body: &str) {
    ui.add_space(16.0);
    ui.vertical_centered(|ui| {
        ui.label(ui_text("▤", 24.0, p.faint));
        ui.label(bold(title, 12.5, p.text));
        ui.label(ui_text(body, 10.2, p.muted));
    });
    ui.add_space(12.0);
}

fn home_doc_row(ui: &mut egui::Ui, p: &Palette, doc: &Document) -> egui::Response {
    let width = ui.available_width();
    let (rect, response) = ui.allocate_exact_size(egui::vec2(width, 46.0), egui::Sense::click());
    if response.hovered() {
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(8), p.surface_alt);
    }
    let accent = type_color(&doc.doc_type, p);
    let icon = egui::Rect::from_min_size(
        egui::pos2(rect.left() + 8.0, rect.center().y - 13.0),
        egui::vec2(26.0, 26.0),
    );
    ui.painter()
        .rect_filled(icon, egui::CornerRadius::same(7), accent);
    ui.painter().text(
        icon.center(),
        egui::Align2::CENTER_CENTER,
        doc.type_glyph(),
        FontId::new(12.0, FontFamily::Proportional),
        p.text,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 42.0, rect.center().y - 6.0),
        &truncate_chars(&doc.title, 47),
        10.6,
        p.text,
        true,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 42.0, rect.center().y + 8.0),
        &format!(
            "v{} · {}",
            doc.latest_version().map(|v| v.number).unwrap_or(0),
            doc.id
        ),
        8.4,
        p.faint,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.42, rect.center().y),
        &truncate_chars(&doc.doc_type, 16),
        9.6,
        p.muted,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.57, rect.center().y),
        &truncate_chars(&doc.primary_link_label(), 25),
        9.4,
        p.muted,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.76, rect.center().y),
        &short_date(&doc.updated_at),
        8.9,
        p.faint,
        false,
    );
    paint_status(
        ui,
        p,
        doc.status,
        rect.left() + rect.width() * 0.88,
        rect.center().y,
    );
    ui.painter().line_segment(
        [
            egui::pos2(rect.left() + 6.0, rect.bottom()),
            egui::pos2(rect.right() - 6.0, rect.bottom()),
        ],
        Stroke::new(1.0_f32, p.border),
    );
    response
}

fn library_doc_row(
    ui: &mut egui::Ui,
    p: &Palette,
    doc: &Document,
    selected: bool,
) -> egui::Response {
    let width = ui.available_width();
    let (rect, response) = ui.allocate_exact_size(egui::vec2(width, 58.0), egui::Sense::click());
    if selected {
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(0), p.accent_soft);
        ui.painter().rect_filled(
            egui::Rect::from_min_size(rect.min, egui::vec2(3.0, rect.height())),
            egui::CornerRadius::same(2),
            p.accent,
        );
    } else if response.hovered() {
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(0), p.surface_alt);
    }
    let accent = type_color(&doc.doc_type, p);
    let icon = egui::Rect::from_min_size(
        egui::pos2(rect.left() + 12.0, rect.center().y - 14.0),
        egui::vec2(28.0, 28.0),
    );
    ui.painter()
        .rect_filled(icon, egui::CornerRadius::same(7), accent);
    ui.painter().text(
        icon.center(),
        egui::Align2::CENTER_CENTER,
        doc.type_glyph(),
        FontId::new(12.0, FontFamily::Proportional),
        p.text,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 49.0, rect.center().y - 7.0),
        &truncate_chars(&doc.title, 46),
        10.6,
        p.text,
        true,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 49.0, rect.center().y + 8.0),
        &truncate_chars(
            &format!(
                "{} · v{} · {}",
                doc.ref_code(),
                doc.latest_version().map(|v| v.number).unwrap_or(0),
                doc.owner
            ),
            30,
        ),
        8.3,
        p.faint,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.43, rect.center().y),
        &truncate_chars(&doc.doc_type, 12),
        9.6,
        p.muted,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.56, rect.center().y - 6.0),
        &truncate_chars(&doc.client_name, 24),
        9.6,
        p.text,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.56, rect.center().y + 8.0),
        &truncate_chars(&format!("{} · {}", doc.folder_id, doc.product_ref), 25),
        8.2,
        p.faint,
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + rect.width() * 0.76, rect.center().y),
        &short_date(&doc.updated_at),
        8.8,
        p.faint,
        false,
    );
    paint_status(
        ui,
        p,
        doc.status,
        rect.left() + rect.width() * 0.87,
        rect.center().y,
    );
    ui.painter().line_segment(
        [
            egui::pos2(rect.left() + 8.0, rect.bottom()),
            egui::pos2(rect.right() - 8.0, rect.bottom()),
        ],
        Stroke::new(1.0_f32, p.border),
    );
    response
}

fn tree_row(
    ui: &mut egui::Ui,
    p: &Palette,
    label: &str,
    glyph: &str,
    count: usize,
    active: bool,
    indent: f32,
) -> egui::Response {
    let (rect, response) =
        ui.allocate_exact_size(egui::vec2(ui.available_width(), 27.0), egui::Sense::click());
    if active {
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(7), p.lavender);
    } else if response.hovered() {
        ui.painter()
            .rect_filled(rect, egui::CornerRadius::same(7), p.surface);
    }
    paint_text(
        ui,
        egui::pos2(rect.left() + 4.0 + indent, rect.center().y),
        glyph,
        9.0,
        if active { p.lavender_text } else { p.faint },
        false,
    );
    paint_text(
        ui,
        egui::pos2(rect.left() + 20.0 + indent, rect.center().y),
        &truncate_chars(label, 24),
        9.7,
        if active { p.lavender_text } else { p.text },
        active,
    );
    paint_right_text(
        ui,
        egui::pos2(rect.right() - 5.0, rect.center().y),
        &count.to_string(),
        8.8,
        if active { p.lavender_text } else { p.faint },
        false,
    );
    response
}

fn group_first_level(docs: &[Document], levels: &[String]) -> Vec<(String, usize)> {
    let Some(level) = levels.first() else {
        return Vec::new();
    };
    let mut map: BTreeMap<String, usize> = BTreeMap::new();
    for doc in docs {
        let value = match level.as_str() {
            "Nom du client" => doc.client_name.clone(),
            "Code client" => doc.client_code.clone(),
            "Type de document" => doc.doc_type.clone(),
            "Année" => doc.year.to_string(),
            "Mois" => format!("{:02}", doc.month),
            "Numéro de dossier" => doc.folder_id.clone(),
            "Référence produit" => doc.product_ref.clone(),
            "Numéro de contrat" => doc.contract_ref.clone(),
            _ => "À préciser".to_string(),
        };
        let value = if value.trim().is_empty() || value == "À classer" {
            "À préciser".to_string()
        } else {
            value
        };
        *map.entry(value).or_insert(0) += 1;
    }
    map.into_iter().collect()
}

fn group_value(docs: &[&Document], level: &str) -> Vec<(String, usize)> {
    let mut map: BTreeMap<String, usize> = BTreeMap::new();
    for doc in docs {
        let value = level_value(doc, level);
        *map.entry(value).or_insert(0) += 1;
    }
    map.into_iter().collect()
}

fn unique_types(data: &AppData, user: &User) -> Vec<String> {
    let mut set: HashSet<String> = HashSet::new();
    for doc in visible_documents(data, user) {
        set.insert(doc.doc_type.clone());
    }
    let mut v: Vec<String> = set.into_iter().collect();
    v.sort();
    v
}

fn steps_strip(ui: &mut egui::Ui, p: &Palette, files: &[DepositFile]) {
    let steps = [
        (1, "Fichier", !files.is_empty()),
        (2, "Classement", !files.is_empty()),
        (3, "Publication", false),
    ];
    ui.horizontal(|ui| {
        for (i, (num, label, done)) in steps.iter().enumerate() {
            let active = *num == 1 && files.is_empty() || *num == 2 && !files.is_empty();
            let fill = if *done {
                p.success_bg
            } else if active {
                p.lavender
            } else {
                p.surface_alt
            };
            let fg = if *done {
                p.success
            } else if active {
                p.lavender_text
            } else {
                p.faint
            };
            egui::Frame::new()
                .fill(fill)
                .corner_radius(egui::CornerRadius::same(9))
                .inner_margin(egui::Margin::symmetric(10, 5))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        ui.label(bold(
                            if *done {
                                "✓".to_string()
                            } else {
                                format!("{}", num)
                            },
                            9.5,
                            fg,
                        ));
                        ui.label(ui_text(*label, 9.8, fg));
                    });
                });
            if i < 2 {
                ui.label(ui_text("──", 9.0, p.faint));
            }
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(ui_text(
                &format!("Glisser-déposer · {} Mo max · contrôle SHA-256", crate::store::MAX_DOCUMENT_MIB),
                9.2,
                p.faint,
            ));
        });
    });
}

fn data_dictionary(ui: &mut egui::Ui, p: &Palette) {
    egui::Frame::new()
        .fill(p.surface)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(11))
        .inner_margin(egui::Margin::same(10))
        .show(ui, |ui| {
            for (name, desc) in [
                (
                    "Document",
                    "Titre, type, métadonnées, déposant, statut, confidentialité.",
                ),
                (
                    "Version",
                    "Numéro immuable, MIME détecté, taille, SHA-256, auteur, date.",
                ),
                (
                    "Lien métier",
                    "Module, type et ID d’objet, rôle, version figée facultative.",
                ),
                (
                    "Décision",
                    "Auteur, version visée, motif, horodatage ISO avec fuseau.",
                ),
                (
                    "Partage",
                    "Destinataire, version, expiration, droit, mode, révocation.",
                ),
                (
                    "Vue",
                    "Utilisateur, structure, niveaux, filtres et page d’ouverture.",
                ),
            ] {
                ui.label(bold(name, 9.8, p.text));
                ui.label(ui_text(desc, 9.0, p.muted));
                ui.add_space(2.0);
            }
        });
}

// Re-export DateTime parse in this module for expiring shares.
use chrono::DateTime;


fn trust_row(ui: &mut egui::Ui, p: &Palette, label: &str, value: &str, monospace: bool) {
    ui.label(ui_text(label, 9.6, p.faint));
    let text = if monospace {
        mono(value, 9.4, p.text)
    } else {
        ui_text(value, 9.6, p.text)
    };
    ui.add(egui::Label::new(text).wrap());
    ui.end_row();
}

fn trust_help_steps() -> Vec<(&'static str, &'static str)> {
    if cfg!(target_os = "windows") {
        vec![
            (
                "Premier lancement : SmartScreen",
                "Vérifiez que l’empreinte SHA-256 ci-dessus correspond à celle fournie avec le build. Si oui, cliquez sur « Informations complémentaires » puis « Exécuter quand même ». Ne le faites jamais pour un fichier reçu sans vérification.",
            ),
            (
                "Dossier protégé : Bureau, Documents, OneDrive",
                "Windows peut refuser l’écriture via « Accès contrôlé aux dossiers ». Choisissez le dossier recommandé dans votre profil, ou ouvrez Sécurité Windows → Protection contre les ransomwares → Gérer l’accès contrôlé aux dossiers → Autoriser une application, puis sélectionnez gedon-plus.exe.",
            ),
            (
                "Antivirus ou stratégie d’entreprise",
                "Si votre organisation gère cet ordinateur, seul son administrateur peut autoriser l’application. GED&ON n’essaie pas de passer outre cette décision.",
            ),
            (
                "Diffuser sans avertissement",
                "Faites signer l’exécutable avec un certificat de signature de code reconnu (Authenticode). Le certificat et sa clé privée ne sont jamais dans le dépôt ni dans l’application.",
            ),
        ]
    } else if cfg!(target_os = "macos") {
        vec![
            (
                "Premier lancement : Gatekeeper",
                "macOS peut demander une confirmation pour une application non notariée. Vérifiez l’empreinte SHA-256, puis ouvrez Réglages Système → Confidentialité et sécurité pour autoriser ce build précis.",
            ),
            (
                "Dossier protégé : Bureau, Documents, Téléchargements",
                "macOS demande l’autorisation d’accéder à certains dossiers. Refusez si vous ne souhaitez pas donner ce droit ; choisissez alors le dossier recommandé dans Application Support.",
            ),
            (
                "Diffuser sans avertissement",
                "Faites signer l’application avec un certificat Developer ID, puis notarisez-la auprès d’Apple. Aucun certificat n’est embarqué dans ce build de test.",
            ),
        ]
    } else {
        vec![
            (
                "Droits du fichier",
                "Lancez GED&ON avec un compte qui possède le droit d’écriture sur le dossier de données, ou choisissez le dossier recommandé dans votre dossier personnel.",
            ),
            (
                "Diffuser sans avertissement",
                "Signez l’exécutable avec une clé reconnue par votre distribution. Aucune clé n’est embarquée dans ce build de test.",
            ),
        ]
    }
}
