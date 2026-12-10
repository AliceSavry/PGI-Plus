use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Layout, RichText, Sense, Stroke, Ui, Vec2,
};

use crate::app::{Btn, RiskApp};
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_priority(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Risques prioritaires",
            "Le classement exact du classeur : maîtrise croissante (6 × M + 5 − G), puis gravité décroissante. Douze risques au maximum.",
            Page::Priority,
        );
        let st = self.state().clone();
        let priorities = model::priority_indices(&st);
        let mut open: Option<i64> = None;
        ui.horizontal(|ui| {
            if button(ui, "Nouveau risque", Btn::Primary).clicked() {
                self.new_risk();
            }
            if button(ui, "Voir la matrice", Btn::Glass).clicked() {
                self.page = Page::Matrix;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, &format!("{} retenus / 12", priorities.len()), Tone::Rose);
                pill(ui, &format!("{} risques au registre", st.risks.len()), Tone::Neutral);
            });
        });
        ui.add_space(8.0);

        glass_frame(14, 14, 190).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                let (fg, bg) = tone_colors(Tone::Violet);
                let (r, _) = ui.allocate_exact_size(Vec2::new(120.0, 26.0), Sense::hover());
                ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                ui.painter().text(r.center(), Align2::CENTER_CENTER, "Clé de tri · 6×M+5−G", FontId::proportional(9.2), fg);
                ui.label(RichText::new("Un risque dont la maîtrise est faible remonte ; à maîtrise égale, la gravité la plus forte passe devant. Les exemples peuvent être exclus dans Analyse des risques.").size(10.0).color(muted()));
            });
        });
        ui.add_space(8.0);

        for slot in 0..12 {
            if let Some(idx) = priorities.get(slot) {
                let r = &st.risks[*idx];
                let level = model::risk_level(model::risk_criticality(r));
                let (fg, bg) = tone_colors(level.tone);
                let (rect, resp) = ui.allocate_exact_size(
                    Vec2::new(ui.available_width(), 58.0),
                    Sense::click(),
                );
                paint_glass(
                    ui,
                    rect,
                    CornerRadius::same(13),
                    if resp.hovered() { rgba(255, 255, 255, 238) } else { rgba(255, 255, 255, 200) },
                    border(),
                    resp.hovered(),
                    0.0,
                );
                // Rank
                ui.painter().rect_filled(
                    egui::Rect::from_min_size(rect.min + Vec2::new(12.0, 14.0), Vec2::new(44.0, 30.0)),
                    CornerRadius::same(9),
                    bg,
                );
                ui.painter().text(
                    rect.min + Vec2::new(34.0, 29.0),
                    Align2::CENTER_CENTER,
                    model::risk_ref(slot + 1),
                    FontId::proportional(10.5),
                    fg,
                );
                ui.painter().text(
                    egui::pos2(rect.left() + 70.0, rect.top() + 19.0),
                    Align2::LEFT_CENTER,
                    if r.title.is_empty() { "(sans titre)" } else { &r.title },
                    FontId::proportional(12.2),
                    ink(),
                );
                ui.painter().text(
                    egui::pos2(rect.left() + 70.0, rect.top() + 38.0),
                    Align2::LEFT_CENTER,
                    format!(
                        "{} · fréquence {} · gravité {} · criticité {} · maîtrise {}",
                        r.category,
                        r.frequency,
                        model::risk_gravity(r).unwrap_or(0),
                        model::risk_criticality(r).unwrap_or(0),
                        r.control
                    ),
                    FontId::proportional(9.2),
                    muted(),
                );
                ui.painter().text(
                    egui::pos2(rect.left() + 70.0, rect.top() + 49.0),
                    Align2::LEFT_CENTER,
                    &level.label,
                    FontId::proportional(8.6),
                    fg,
                );
                // right meter
                let pw = 210.0;
                let p = model::risk_priority(r).unwrap_or(0.0) as f32;
                let bar = egui::Rect::from_min_size(
                    egui::pos2(rect.right() - pw - 66.0, rect.center().y - 3.0),
                    Vec2::new(pw, 6.0),
                );
                ui.painter().rect_filled(bar, CornerRadius::same(3), rgba(236, 233, 244, 255));
                ui.painter().rect_filled(
                    egui::Rect::from_min_size(bar.min, Vec2::new(pw * p, 6.0)),
                    CornerRadius::same(3),
                    fg,
                );
                ui.painter().text(
                    egui::pos2(rect.right() - 14.0, rect.center().y),
                    Align2::RIGHT_CENTER,
                    pct(model::risk_priority(r)),
                    FontId::proportional(13.0),
                    fg,
                );
                if resp.clicked() {
                    open = Some(r.id);
                }
            } else {
                // Empty rank slot
                let (rect, _) = ui.allocate_exact_size(
                    Vec2::new(ui.available_width(), 44.0),
                    Sense::hover(),
                );
                ui.painter().rect_filled(rect, CornerRadius::same(11), rgba(255, 255, 255, 80));
                ui.painter().rect_stroke(
                    rect,
                    CornerRadius::same(11),
                    Stroke::new(1.0, rgba(160, 150, 200, 25)),
                    egui::StrokeKind::Inside,
                );
                ui.painter().text(
                    egui::pos2(rect.left() + 16.0, rect.center().y),
                    Align2::LEFT_CENTER,
                    model::risk_ref(slot + 1),
                    FontId::proportional(10.0),
                    faint(),
                );
                ui.painter().text(
                    egui::pos2(rect.left() + 66.0, rect.center().y),
                    Align2::LEFT_CENTER,
                    "Emplacement libre",
                    FontId::proportional(10.0),
                    faint(),
                );
            }
            ui.add_space(4.0);
        }

        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if button(ui, "Créer un risque admissible", Btn::Soft(Tone::Peach)).clicked() {
                self.new_risk();
            }
            ui.label(RichText::new("Un risque est admissible lorsqu'il a un titre et des cotes entières : F 1–5, M 0–5, gravité 1–5.").size(9.5).color(muted()));
        });

        if let Some(id) = open {
            self.selected_risk = Some(id);
            self.page = Page::Risks;
        }
    }
}

fn pill_at(ui: &Ui, pos: egui::Pos2, text: &str, tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    let font = FontId::proportional(9.0);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font.clone(), fg);
    let rect = egui::Rect::from_min_size(pos, Vec2::new(galley.size().x + 14.0, 18.0));
    ui.painter().rect_filled(rect, CornerRadius::same(7), bg);
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, text, font, fg);
}

impl RiskApp {
    pub fn page_matrix(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Matrice de criticité",
            "Fréquence × gravité. Les pastilles R01…R12 sont des rangs, pas des identifiants de registre.",
            Page::Matrix,
        );
        let st = self.state().clone();
        let priorities = model::priority_indices(&st);
        let mut open: Option<i64> = None;
        ui.horizontal(|ui| {
            let mut all = self.matrix_all;
            if toggle_chip(ui, "Tous les risques cotés", &mut all, Tone::Violet).clicked() {
                self.matrix_all = all;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, "Fréquence × gravité", Tone::Neutral);
                pill(ui, &format!("{} retenus", priorities.len()), Tone::Rose);
            });
        });
        ui.add_space(8.0);

        // Build placement: (f, g) -> vec<(rank_opt, risk_index)>
        let mut placements: Vec<Vec<(Option<usize>, usize)>> = vec![Vec::new(); 25];
        let entries: Vec<(Option<usize>, usize)> = if self.matrix_all {
            st.risks
                .iter()
                .enumerate()
                .filter(|(_, r)| model::risk_criticality(r).is_some())
                .map(|(i, _)| (None, i))
                .collect()
        } else {
            priorities
                .iter()
                .enumerate()
                .map(|(rank, idx)| (Some(rank + 1), *idx))
                .collect()
        };
        for (rank, idx) in &entries {
            let r = &st.risks[*idx];
            if let Some(g) = model::risk_gravity(r) {
                let f = r.frequency.clamp(1, 5) as usize;
                let g = g.clamp(0, 5) as usize;
                if g >= 1 {
                    placements[(g - 1) * 5 + (f - 1)].push((*rank, *idx));
                }
            }
        }

        glass_frame(16, 16, 210).show(ui, |ui| {
            ui.set_width(ui.available_width());
            let grid_w = (ui.available_width() - 60.0).min(680.0);
            let cell_w = grid_w / 5.0;
            let cell_h = 72.0;
            let total_w = cell_w * 5.0;
            let left_pad = ((ui.available_width() - total_w - 52.0) / 2.0).max(0.0);
            let (rect, _) = ui.allocate_exact_size(
                Vec2::new(ui.available_width(), cell_h * 5.0 + 34.0),
                Sense::hover(),
            );
            let origin = rect.min + Vec2::new(52.0 + left_pad, 26.0);
            // Column headers
            for f in 1..=5 {
                ui.painter().text(
                    origin + Vec2::new(cell_w * (f as f32 - 0.5), -14.0),
                    Align2::CENTER_CENTER,
                    format!("F{f}"),
                    FontId::proportional(10.0),
                    muted(),
                );
            }
            for g in (1..=5).rev() {                let row = 5 - g;
                let y = origin.y + cell_h * row as f32;
                ui.painter().text(
                    egui::pos2(origin.x - 14.0, y + cell_h * 0.5),
                    Align2::RIGHT_CENTER,
                    format!("G{g}"),
                    FontId::proportional(10.0),
                    muted(),
                );
                for f in 1..=5 {
                    let x = origin.x + cell_w * (f - 1) as f32;
                    let cell = egui::Rect::from_min_size(egui::pos2(x, y), Vec2::new(cell_w - 3.0, cell_h - 3.0));
                    let crit = f * g;
                    let level = model::risk_level(Some(crit));
                    let (_, bg) = tone_colors(level.tone);
                    let items = &placements[((g - 1) * 5 + (f - 1)) as usize];
                    let hovered = ui.rect_contains_pointer(cell);
                    ui.painter().rect_filled(cell, CornerRadius::same(12), bg.gamma_multiply(if items.is_empty() { 0.45 } else { 0.9 }));
                    ui.painter().rect_stroke(
                        cell,
                        CornerRadius::same(12),
                        Stroke::new(if hovered { 1.6 } else { 1.0 }, if hovered { level.tone_color() } else { rgba(255, 255, 255, 190) }),
                        egui::StrokeKind::Inside,
                    );
                    ui.painter().text(
                        cell.left_top() + Vec2::new(8.0, 8.0),
                        Align2::LEFT_TOP,
                        format!("{crit}"),
                        FontId::proportional(8.5),
                        rgba(43, 42, 61, 90),
                    );
                    if items.is_empty() {
                        continue;
                    }
                    let first = &st.risks[items[0].1];
                    let label = items
                        .iter()
                        .filter_map(|(rank, _)| rank.map(|r| model::risk_ref(r)))
                        .collect::<Vec<_>>()
                        .join(" · ");
                    ui.painter().text(
                        cell.center() - Vec2::new(0.0, 10.0),
                        Align2::CENTER_CENTER,
                        if label.is_empty() { format!("{} risque(s)", items.len()) } else { label.clone() },
                        FontId::proportional(10.2),
                        level.tone_color(),
                    );
                    let title = if first.title.is_empty() { "(sans titre)" } else { &first.title };
                    let short: String = title.chars().take(30).collect();
                    ui.painter().text(
                        cell.center() + Vec2::new(0.0, 8.0),
                        Align2::CENTER_CENTER,
                        short,
                        FontId::proportional(8.6),
                        ink_soft(),
                    );
                    if items.len() > 1 {
                        ui.painter().text(
                            cell.right_bottom() - Vec2::new(8.0, 8.0),
                            Align2::RIGHT_BOTTOM,
                            format!("+{}", items.len() - 1),
                            FontId::proportional(8.6),
                            rgba(43, 42, 61, 130),
                        );
                    }
                    if hovered {
                        // Hover line under the grid with the full titles.
                        ui.painter().text(
                            egui::pos2(origin.x, origin.y + cell_h * 5.0 + 12.0),
                            Align2::LEFT_CENTER,
                            format!(
                                "F{f} × G{g} = {crit} · {} : {}",
                                level.label,
                                items
                                    .iter()
                                    .map(|(_, i)| st.risks[*i].title.clone())
                                    .take(3)
                                    .collect::<Vec<_>>()
                                    .join(" | ")
                            ),
                            FontId::proportional(9.0),
                            ink_soft(),
                        );
                    }
                }
            }
        });

        ui.add_space(8.0);
        // Legend and ranked list.
        ui.columns(2, |cols| {
            glass_frame(14, 14, 190).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Bandes de criticité").size(13.0).color(ink()));
                for band in &self.reference.scales.bands {
                    let tone = match band.label.as_str() {
                        "Critique" => Tone::Red,
                        "Majeur" => Tone::Peach,
                        "Important" => Tone::Amber,
                        "Faible" => Tone::Green,
                        _ => Tone::Blue,
                    };
                    let (fg, bg) = tone_colors(tone);
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::new(106.0, 22.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), bg);
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            format!("{} – {}", band.min, band.max),
                            FontId::proportional(9.0),
                            fg,
                        );
                        ui.label(RichText::new(&band.label).size(10.5).color(ink_soft()));
                    });
                }
                ui.add_space(4.0);
                ui.label(RichText::new("Les produits 7, 13–14 et 21–24 sont absents du classeur car F×G ne peut pas les produire.").size(8.8).color(faint()));
            });
            glass_frame(14, 14, 190).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Placement des risques retenus").size(13.0).color(ink()));
                ui.add_space(2.0);
                for (rank, idx) in priorities.iter().enumerate() {
                    let r = &st.risks[*idx];
                    let f = r.frequency;
                    let g = model::risk_gravity(r).unwrap_or(0);
                    let c = model::risk_criticality(r).unwrap_or(0);
                    let level = model::risk_level(Some(c));
                    let (fg, bg) = tone_colors(level.tone);
                    let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 30.0), Sense::click());
                    if resp.hovered() {
                        ui.painter().rect_filled(rect, CornerRadius::same(8), rgba(255, 255, 255, 140));
                    }
                    ui.painter().rect_filled(
                        egui::Rect::from_min_size(rect.min + Vec2::new(2.0, 5.0), Vec2::new(34.0, 20.0)),
                        CornerRadius::same(6),
                        violet_soft(),
                    );
                    ui.painter().text(
                        rect.min + Vec2::new(19.0, 15.0),
                        Align2::CENTER_CENTER,
                        model::risk_ref(rank + 1),
                        FontId::proportional(8.6),
                        primary_dark(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.left() + 42.0, rect.center().y),
                        Align2::LEFT_CENTER,
                        if r.title.is_empty() { "(sans titre)" } else { &r.title },
                        FontId::proportional(10.0),
                        ink_soft(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.right() - 8.0, rect.center().y),
                        Align2::RIGHT_CENTER,
                        format!("F{f}·G{g}={c}"),
                        FontId::proportional(9.0),
                        fg,
                    );
                    let _ = bg;
                    if resp.clicked() {
                        open = Some(r.id);
                    }
                }
            });
        });

        if let Some(id) = open {
            self.selected_risk = Some(id);
            self.page = Page::Risks;
        }
    }
}

trait ToneColor {
    fn tone_color(&self) -> Color32;
}
impl ToneColor for model::RiskLevel {
    fn tone_color(&self) -> Color32 {
        tone_colors(self.tone).0
    }
}
