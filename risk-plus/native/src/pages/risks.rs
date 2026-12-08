use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{text_area, text_field, Btn, Confirm, ConfirmAction, RiskApp};
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_risks(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Analyse des risques",
            "Identifier, coter et maîtriser les risques de la PME. La gravité et la priorité suivent les formules du classeur.",
            Page::Risks,
        );
        let m = model::compute_metrics(
            self.state(),
            &self.reference.questions,
            &self.reference.statuses,
        );
        ui.horizontal(|ui| {
            if button(ui, "Nouveau risque", Btn::Primary).clicked() {
                self.new_risk();
            }
            if button(ui, "Matrice de criticité", Btn::Glass).clicked() {
                self.page = Page::Matrix;
            }
            if button(ui, "Risques prioritaires", Btn::Glass).clicked() {
                self.page = Page::Priority;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let mut include = self.state().meta.include_examples;
                if toggle_chip(ui, "Inclure les exemples", &mut include, Tone::Violet).clicked() {
                    self.state_mut().meta.include_examples = include;
                    self.mark_dirty();
                }
                pill(ui, &format!("{} admissibles", m.admissible_count), Tone::Blue);
                pill(ui, &format!("{} insuffisamment maîtrisés", m.risks_insufficient), Tone::Rose);
            });
        });
        ui.add_space(8.0);

        let list_width = 380.0;
        let selected = self.selected_risk.or_else(|| self.state().risks.first().map(|r| r.id));
        let mut clicked: Option<i64> = None;
        let mut delete: Option<i64> = None;
        let mut changed = false;
        let filter = self.risk_filter.to_lowercase();
        ui.horizontal_top(|ui| {
            glass_frame(10, 14, 190).show(ui, |ui| {
                ui.set_width(list_width);
                ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Registre des risques").size(13.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(format!("{}", self.state().risks.len())).size(10.0).color(muted()));
                    });
                });
                ui.add_sized(
                    [ui.available_width(), 26.0],
                    egui::TextEdit::singleline(&mut self.risk_filter)
                        .hint_text("Filtrer par titre, catégorie, situation…"),
                );
                ui.add_space(4.0);
                egui::ScrollArea::vertical()
                    .id_salt("risk_list_scroll")
                    .max_height(600.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        let priorities = model::priority_indices(self.state());
                        for r in &self.state().risks {
                            if !filter.is_empty()
                                && !r.title.to_lowercase().contains(&filter)
                                && !r.category.to_lowercase().contains(&filter)
                                && !r.situation.to_lowercase().contains(&filter)
                            {
                                continue;
                            }
                            let level = model::risk_level(model::risk_criticality(r));
                            let (fg, bg) = tone_colors(level.tone);
                            let rank = priorities.iter().position(|i| {
                                self.state().risks.get(*i).map(|x| x.id == r.id).unwrap_or(false)
                            });
                            let (rect, resp) = ui.allocate_exact_size(
                                Vec2::new(ui.available_width(), 88.0),
                                Sense::click(),
                            );
                            let active = selected == Some(r.id);
                            if active {
                                ui.painter().rect_filled(rect, CornerRadius::same(11), primary_soft());
                            } else if resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(11), rgba(255, 255, 255, 160));
                            }
                            // Rank pill
                            let rank_text = rank
                                .map(|x| model::risk_ref(x + 1))
                                .unwrap_or_else(|| "—".into());
                            let (rr, _) = (
                                egui::Rect::from_min_size(rect.min + Vec2::new(7.0, 8.0), Vec2::new(32.0, 22.0)),
                                (),
                            );
                            ui.painter().rect_filled(rr, CornerRadius::same(7), bg);
                            ui.painter().text(rr.center(), Align2::CENTER_CENTER, rank_text, FontId::proportional(9.0), fg);
                            ui.painter().text(
                                egui::pos2(rect.left() + 46.0, rect.top() + 18.0),
                                Align2::LEFT_CENTER,
                                if r.title.is_empty() { "(sans titre)" } else { &r.title },
                                FontId::proportional(11.2),
                                ink(),
                            );
                            ui.painter().text(
                                egui::pos2(rect.left() + 8.0, rect.top() + 38.0),
                                Align2::LEFT_CENTER,
                                &r.category,
                                FontId::proportional(9.0),
                                muted(),
                            );
                            let mut bx = rect.left() + 8.0;
                            for (label, tone) in [
                                (format!("F{}", r.frequency), Tone::Neutral),
                                (format!("G{}", model::risk_gravity(r).unwrap_or(0)), Tone::Neutral),
                                (format!("C{}", model::risk_criticality(r).unwrap_or(0)), Tone::Neutral),
                                (format!("M{}", r.control), Tone::Neutral),
                            ] {
                                let font = FontId::proportional(8.6);
                                let galley = ui.painter().layout_no_wrap(label.clone(), font.clone(), ink_soft());
                                let w = galley.size().x + 12.0;
                                let br = egui::Rect::from_min_size(
                                    egui::pos2(bx, rect.top() + 50.0),
                                    Vec2::new(w, 18.0),
                                );
                                let (_, bgc) = tone_colors(tone);
                                ui.painter().rect_filled(br, CornerRadius::same(7), rgba(245, 243, 250, 230));
                                ui.painter().text(br.center(), Align2::CENTER_CENTER, label, font, ink_soft());
                                let _ = bgc;
                                bx += w + 3.0;
                            }
                            let font = FontId::proportional(8.8);
                            let galley = ui.painter().layout_no_wrap(level.label.clone(), font.clone(), fg);
                            let br = egui::Rect::from_min_size(
                                egui::pos2(rect.right() - galley.size().x - 18.0, rect.top() + 50.0),
                                Vec2::new(galley.size().x + 12.0, 18.0),
                            );
                            ui.painter().rect_filled(br, CornerRadius::same(7), bg);
                            ui.painter().text(br.center(), Align2::CENTER_CENTER, level.label, font, fg);
                            ui.painter().text(
                                egui::pos2(rect.right() - 8.0, rect.top() + 18.0),
                                Align2::RIGHT_CENTER,
                                pct(model::risk_priority(r)),
                                FontId::proportional(10.0),
                                fg,
                            );
                            if resp.clicked() {
                                clicked = Some(r.id);
                            }
                        }
                        if self.state().risks.is_empty() {
                            empty_state(ui, "Aucun risque", "Créez votre premier risque avec le bouton ci-dessus.");
                        }
                    });
                });
            });
            ui.add_space(8.0);
            glass_frame(16, 16, 210).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                let Some(id) = selected else {
                    empty_state(ui, "Sélectionnez un risque", "Le détail, la cotation et les moyens de maîtrise s'affichent ici.");
                    return;
                };
                let Some(index) = self.state().risks.iter().position(|r| r.id == id) else {
                    return;
                };
                let categories = self.reference.scales.categories.clone();
                let freq = self.reference.scales.frequencies.clone();
                let social = self.reference.scales.social.clone();
                let eco = self.reference.scales.economic.clone();
                let env = self.reference.scales.environmental.clone();
                let control = self.reference.scales.control.clone();
                let gravities = self.reference.scales.gravities.clone();
                let statuses = self.reference.statuses.clone();
                let mut del = false;
                let include = self.state().meta.include_examples;
                let rank = model::priority_indices(self.state())
                    .iter()
                    .position(|i| self.state().risks.get(*i).map(|x| x.id == id).unwrap_or(false));
                let st = self.state_mut();
                let r = &mut st.risks[index];
                let level = model::risk_level(model::risk_criticality(r));
                let gravity = model::risk_gravity(r);
                let criticality = model::risk_criticality(r);
                let priority = model::risk_priority(r);
                let text_f = model::scale_text(&freq, Some(r.frequency));
                let text_g = model::scale_text(&gravities, gravity);
                let text_m = model::scale_text(&control, Some(r.control));
                let admissible = model::risk_admissible(r, include);

                ui.horizontal(|ui| {
                    let (fg, bg) = tone_colors(level.tone);
                    let (rr, _) = ui.allocate_exact_size(Vec2::new(52.0, 26.0), Sense::hover());
                    ui.painter().rect_filled(rr, CornerRadius::same(8), bg);
                    ui.painter().text(rr.center(), Align2::CENTER_CENTER, model::risk_ref(rank.map(|x| x + 1).unwrap_or(0)), FontId::proportional(9.5), fg);
                    pill(ui, &level.label, level.tone);
                    if model::risk_is_example(r) {
                        pill(ui, "Exemple", Tone::Violet);
                    }
                    if admissible {
                        pill(ui, "Admissible", Tone::Green);
                    } else {
                        pill(ui, "Non admissible", Tone::Amber);
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Supprimer", Btn::Ghost).clicked() {
                            del = true;
                        }
                    });
                });
                ui.add_space(4.0);
                ui.label(RichText::new("Complétez la description, la cotation puis les moyens de maîtrise.").size(10.2).color(muted()));
                ui.add_space(6.0);
                egui::ScrollArea::vertical()
                    .id_salt("risk_detail_scroll")
                    .max_height(540.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            field_label(ui, "Catégorie de risque");
                            egui::ComboBox::from_id_salt("risk_category")
                                .selected_text(if r.category.is_empty() { "Choisir…" } else { &r.category })
                                .width(300.0)
                                .show_ui(ui, |ui| {
                                    for c in &categories {
                                        if ui.selectable_label(r.category == *c, c).clicked() {
                                            r.category = c.clone();
                                            changed = true;
                                        }
                                    }
                                });
                        });
                        text_field(ui, "Titre du risque *", &mut r.title, 680.0);
                        text_area(ui, "Description de la situation", &mut r.situation, 2);
                        text_area(ui, "Scénario critique", &mut r.scenario, 2);
                        ui.add_space(8.0);
                        glass_frame_flat(12, 12, 160).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(RichText::new("Cotation du risque").size(12.5).color(ink()));
                            ui.label(RichText::new("Fréquence, gravité sociale, économique et environnementale, puis maîtrise.").size(9.5).color(muted()));
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                level_combo(ui, "Fréquence (F)", &mut r.frequency, 1, &freq, 180.0, &mut changed);
                                level_combo(ui, "Maîtrise (M)", &mut r.control, 0, &control, 190.0, &mut changed);
                            });
                            ui.horizontal(|ui| {
                                level_combo(ui, "Social", &mut r.social, 0, &social, 170.0, &mut changed);
                                level_combo(ui, "Économique", &mut r.economic, 0, &eco, 170.0, &mut changed);
                                level_combo(ui, "Environnemental", &mut r.environmental, 0, &env, 175.0, &mut changed);
                            });
                            ui.add_space(4.0);
                            let cw = ui.available_width();
                            if cw > 120.0 && cw.is_finite() {
                                ui.columns(4, |cols| {
                                    score_box(&mut cols[0], "Gravité globale (G)", &format!("{}", gravity.unwrap_or(0)), &format!("{} / 5", gravity.unwrap_or(0)), Tone::Amber);
                                    score_box(&mut cols[1], "Criticité (F × G)", &format!("{}", criticality.unwrap_or(0)), &level.label, level.tone);
                                    score_box(&mut cols[2], "Priorité pondérée", &pct(priority), "pondérée par la maîtrise", Tone::Violet);
                                    score_box(&mut cols[3], "Niveau de maîtrise (M)", &format!("{}", r.control), model::scale_label(&control, Some(r.control)).as_str(), Tone::Green);
                                });
                            } else {
                                ui.horizontal_wrapped(|ui| {
                                    pill(ui, &format!("G {}", gravity.unwrap_or(0)), Tone::Amber);
                                    pill(ui, &format!("Criticité {}", criticality.unwrap_or(0)), level.tone);
                                    pill(ui, &format!("Priorité {}", pct(priority)), Tone::Violet);
                                    pill(ui, &format!("Maîtrise {}", r.control), Tone::Green);
                                });
                            }
                            ui.add_space(4.0);
                            ui.label(RichText::new(format!("Gravité : {text_g}")).size(9.2).color(muted()));
                            ui.label(RichText::new(format!("Fréquence : {text_f}")).size(9.2).color(muted()));
                            ui.label(RichText::new(format!("Maîtrise : {text_m}")).size(9.2).color(muted()));
                        });
                        ui.add_space(8.0);
                        text_area(ui, "Moyens de maîtrise déjà en place", &mut r.controls_text, 2);
                        text_area(ui, "Plan d'action prévu", &mut r.plan, 3);
                        ui.horizontal(|ui| {
                            text_field(ui, "Responsable", &mut r.owner, 240.0);
                            text_field(ui, "Échéance", &mut r.deadline, 140.0);
                        });
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("La gravité globale applique la co-gravité du classeur : maximum des trois dimensions, +1 si au moins deux atteignent 3 et que le maximum est inférieur à 5, plafonné à 5.").size(9.0).color(faint()));
                        });
                    });
                    let _ = &statuses;
                    if del {
                        delete = Some(id);
                    }
                });
            });
            if changed {
                self.mark_dirty();
            }
        });

        if let Some(id) = clicked {
            self.selected_risk = Some(id);
        }
        if let Some(id) = delete {
            self.confirm = Some(Confirm {
                title: "Supprimer ce risque ?".into(),
                message: "Le risque et ses cotes seront retirés du registre. Le classement des priorités sera recalculé.".into(),
                action: ConfirmAction::DeleteRisk(id),
            });
        }
    }
}

fn level_combo(
    ui: &mut Ui,
    label: &str,
    value: &mut i64,
    min: i64,
    rows: &[crate::data::ScaleRow],
    width: f32,
    changed: &mut bool,
) {
    ui.vertical(|ui| {
        field_label(ui, label);
        let text = rows
            .iter()
            .find(|r| r.level == *value)
            .map(|r| format!("{} · {}", r.level, r.label))
            .unwrap_or_else(|| format!("{value}"));
        egui::ComboBox::from_id_salt(format!("level_{label}"))
            .selected_text(text)
            .width(width)
            .show_ui(ui, |ui| {
                for row in rows {
                    let label = format!("{} · {}", row.level, row.label);
                    if ui.selectable_label(*value == row.level, label).clicked() {
                        *value = row.level.max(min);
                        *changed = true;
                    }
                }
            });
    });
}

fn score_box(ui: &mut Ui, label: &str, value: &str, sub: &str, tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    egui::Frame::new()
        .fill(bg)
        .corner_radius(CornerRadius::same(10))
        .inner_margin(egui::Margin::same(10))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new(label).size(8.6).color(muted()));
            ui.label(RichText::new(value).size(19.0).color(fg));
            ui.label(RichText::new(sub).size(8.8).color(fg));
        });
}
