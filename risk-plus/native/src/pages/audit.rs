use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{Btn, RiskApp};
use crate::model::{self, Page, Tone, THEMES};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_audit(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Diagnostic qualité",
            "Les 125 questions du classeur, avec le statut, le constat et la lecture exacte de la synthèse.",
            Page::Audit,
        );
        ui.horizontal(|ui| {
            if button(ui, "Guide & échelles", Btn::Glass).clicked() {
                self.page = Page::Guide;
            }
            if button(ui, "Documents", Btn::Glass).clicked() {
                self.page = Page::Documents;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let m = model::compute_metrics(
                    self.state(),
                    &self.reference.questions,
                    &self.reference.statuses,
                );
                pill(ui, &format!("{} évaluées / {} planifiées", m.evaluated, m.planned), Tone::Violet);
                pill(ui, &format!("{} constats", m.documented), Tone::Green);
                if m.nc_major + m.nc_minor > 0 {
                    pill(ui, &format!("{} non-conformités", model::nc_total(&m)), Tone::Rose);
                }
            });
        });
        ui.add_space(8.0);

        // Scope card — workbook Consignes!B10:B13.
        glass_frame(14, 16, 200).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("Périmètre du diagnostic").size(13.0).color(ink()));
                    ui.label(
                        RichText::new("Un référentiel seul prévoit 50 questions : 25 communes et 25 spécifiques.")
                            .size(10.0)
                            .color(muted()),
                    );
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    let planned = model::compute_metrics(
                        self.state(),
                        &self.reference.questions,
                        &self.reference.statuses,
                    )
                    .planned;
                    pill(ui, &format!("{planned} questions prévues"), Tone::Violet);
                });
            });
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                let mut all_on = true;
                for (i, scope) in model::SCOPES.iter().enumerate() {
                    let mut on = self.state().meta.scopes & scope.bit != 0;
                    all_on &= on;
                    let count = model::question_count_for_scope(&self.reference.questions, scope.key);
                    let label = format!("{} · {}", scope.key, count);
                    if toggle_chip(
                        ui,
                        &label,
                        &mut on,
                        [Tone::Blue, Tone::Green, Tone::Amber, Tone::Violet][i],
                    )
                    .clicked()
                    {
                        if on {
                            self.state_mut().meta.scopes |= scope.bit;
                        } else {
                            self.state_mut().meta.scopes &= !scope.bit;
                        }
                        self.mark_dirty();
                    }
                }
                ui.add_space(6.0);
                if button(ui, if all_on { "Tout décocher" } else { "Tout sélectionner" }, Btn::Ghost).clicked() {
                    self.state_mut().meta.scopes = if all_on { 0 } else { 15 };
                    self.mark_dirty();
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Un seul référentiel", Btn::Ghost).clicked() {
                        self.state_mut().meta.scopes = 1;
                        self.mark_dirty();
                    }
                });
            });
        });

        ui.add_space(8.0);

        // Filters.
        glass_frame(12, 14, 180).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal_wrapped(|ui| {
                field_label(ui, "Thème");
                let current = self
                    .audit_filter
                    .theme
                    .map(|i| THEMES[i].to_string())
                    .unwrap_or_else(|| "Tous les thèmes".into());
                egui::ComboBox::from_id_salt("audit_theme")
                    .selected_text(current)
                    .width(170.0)
                    .show_ui(ui, |ui| {
                        if ui.selectable_label(self.audit_filter.theme.is_none(), "Tous les thèmes").clicked() {
                            self.audit_filter.theme = None;
                        }
                        for (i, t) in THEMES.iter().enumerate() {
                            if ui.selectable_label(self.audit_filter.theme == Some(i), *t).clicked() {
                                self.audit_filter.theme = Some(i);
                            }
                        }
                    });
                ui.add_space(6.0);
                field_label(ui, "Statut");
                let statuses = self.reference.statuses.clone();
                let mut current_status = self.audit_filter.status.clone();
                if current_status.is_empty() {
                    current_status = "Tous les statuts".into();
                }
                egui::ComboBox::from_id_salt("audit_status")
                    .selected_text(current_status)
                    .width(150.0)
                    .show_ui(ui, |ui| {
                        if ui.selectable_label(self.audit_filter.status.is_empty(), "Tous les statuts").clicked() {
                            self.audit_filter.status.clear();
                        }
                        for s in &statuses {
                            if ui.selectable_label(self.audit_filter.status == *s, s).clicked() {
                                self.audit_filter.status = s.clone();
                            }
                        }
                    });
                ui.add_space(10.0);
                let mut todo = self.audit_filter.todo_only;
                if toggle_chip(ui, "À compléter seulement", &mut todo, Tone::Amber).clicked() {
                    self.audit_filter.todo_only = todo;
                }
                ui.add_space(8.0);
                ui.add_sized(
                    [240.0, 26.0],
                    egui::TextEdit::singleline(&mut self.audit_filter.query)
                        .hint_text("Filtrer les questions…")
                        .frame(true),
                );
                if button(ui, "Réinitialiser", Btn::Ghost).clicked() {
                    self.audit_filter = Default::default();
                }
            });
        });

        ui.add_space(8.0);

        // Filtered indices.
        let query = self.audit_filter.query.to_lowercase();
        let indices: Vec<usize> = self
            .reference
            .questions
            .iter()
            .enumerate()
            .filter(|(i, q)| {
                let Some(entry) = self.state().audit.get(*i) else { return false };
                if !model::is_active(self.state(), q) {
                    return false;
                }
                if let Some(t) = self.audit_filter.theme {
                    if q.theme != THEMES[t] {
                        return false;
                    }
                }
                if !self.audit_filter.status.is_empty() && entry.status != self.audit_filter.status {
                    return false;
                }
                if self.audit_filter.todo_only {
                    let (state, _) = model::doc_state(entry, &self.reference.statuses);
                    if state == "Documenté" || entry.status == "Non applicable" {
                        return false;
                    }
                }
                if !query.is_empty()
                    && !q.question.to_lowercase().contains(&query)
                    && !q.code.to_lowercase().contains(&query)
                    && !q.tip.to_lowercase().contains(&query)
                {
                    return false;
                }
                true
            })
            .map(|(i, _)| i)
            .collect();

        if !indices.contains(&self.selected_question) {
            if let Some(first) = indices.first() {
                self.selected_question = *first;
            }
        }
        let selected = self.selected_question;
        let mut clicked: Option<usize> = None;

        let list_width = 384.0;
        ui.horizontal_top(|ui| {
            // List
            glass_frame(10, 14, 190).show(ui, |ui| {
                ui.set_width(list_width);
                ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("{} questions", indices.len())).size(12.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(format!("{} au total", self.reference.questions.len())).size(9.5).color(faint()));
                    });
                });
                ui.add_space(4.0);
                egui::ScrollArea::vertical()
                    .id_salt("audit_list_scroll")
                    .max_height(556.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        for i in &indices {
                            let q = &self.reference.questions[*i];
                            let entry = &self.state().audit[*i];
                            let tone = model::status_info(&entry.status).1;
                            let (fg, _bg) = tone_colors(tone);
                            let doc = model::doc_state(entry, &self.reference.statuses);
                            let (rect, resp) = ui.allocate_exact_size(
                                Vec2::new(ui.available_width(), 54.0),
                                Sense::click(),
                            );
                            if selected == *i {
                                ui.painter().rect_filled(rect, CornerRadius::same(10), primary_soft());
                            } else if resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(10), rgba(255, 255, 255, 150));
                            }
                            ui.painter().circle_filled(
                                egui::pos2(rect.left() + 14.0, rect.top() + 18.0),
                                3.6,
                                fg,
                            );
                            ui.painter().text(
                                egui::pos2(rect.left() + 24.0, rect.top() + 18.0),
                                Align2::LEFT_CENTER,
                                &q.code,
                                FontId::proportional(9.2),
                                fg,
                            );
                            ui.painter().text(
                                egui::pos2(rect.left() + 56.0, rect.top() + 18.0),
                                Align2::LEFT_CENTER,
                                trunc(&model::question_body(&q.question), 58),
                                FontId::proportional(10.4),
                                ink(),
                            );
                            ui.painter().text(
                                egui::pos2(rect.left() + 24.0, rect.top() + 39.0),
                                Align2::LEFT_CENTER,
                                &q.theme,
                                FontId::proportional(8.8),
                                muted(),
                            );
                            ui.painter().text(
                                egui::pos2(rect.right() - 8.0, rect.top() + 39.0),
                                Align2::RIGHT_CENTER,
                                &doc.0,
                                FontId::proportional(8.8),
                                tone_colors(doc.1).0,
                            );
                            let _ = tone;
                            if resp.clicked() {
                                clicked = Some(*i);
                            }
                        }
                    });
                });
            });
            ui.add_space(8.0);
            // Detail
            glass_frame(16, 16, 210).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                let q = self.reference.questions[selected].clone();
                let has_action = model::question_has_action(self.state(), &q.code);
                let mut status = self.state().audit[selected].status.clone();
                let mut finding = self.state().audit[selected].finding.clone();
                let mut changed = false;
                // Theme metrics are read before any edit is written back.
                let mut theme_planned = 0;
                let mut theme_eval = 0;
                for (i, qq) in self.reference.questions.iter().enumerate() {
                    if qq.theme == q.theme && model::is_active(self.state(), qq) {
                        theme_planned += 1;
                        if model::evaluated(&self.state().audit[i], &self.reference.statuses) {
                            theme_eval += 1;
                        }
                    }
                }
                ui.horizontal(|ui| {
                    let (_, tone_bg) = model::status_info(&status);
                    let bg = tone_colors(tone_bg).1;
                    let (r, _) = ui.allocate_exact_size(Vec2::new(44.0, 26.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                    ui.painter().text(r.center(), Align2::CENTER_CENTER, &q.code, FontId::proportional(10.0), ink_soft());
                    pill(ui, &q.theme, theme_tone(&q.theme));
                    if has_action {
                        pill(ui, "Action liée", Tone::Blue);
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Suivante →", Btn::Ghost).clicked() {
                            if let Some(pos) = indices.iter().position(|x| *x == selected) {
                                if pos + 1 < indices.len() {
                                    clicked = Some(indices[pos + 1]);
                                }
                            }
                        }
                        if button(ui, "← Précédente", Btn::Ghost).clicked() {
                            if let Some(pos) = indices.iter().position(|x| *x == selected) {
                                if pos > 0 {
                                    clicked = Some(indices[pos - 1]);
                                }
                            }
                        }
                    });
                });
                ui.add_space(4.0);
                ui.label(RichText::new(model::question_body(&q.question)).size(16.0).color(ink()));
                ui.add_space(2.0);
                ui.label(
                    RichText::new(format!("Référentiels : {}", q.frameworks))
                        .size(9.8)
                        .color(muted()),
                );
                ui.add_space(6.0);
                glass_frame_flat(10, 10, 150).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(RichText::new("PISTE D'OBSERVATION").size(8.2).color(muted()));
                    ui.label(RichText::new(&q.tip).size(10.4).color(ink_soft()));
                });
                ui.add_space(8.0);
                ui.label(RichText::new("Statut de la réponse").size(10.2).color(muted()));
                let statuses = self.reference.statuses.clone();
                ui.horizontal_wrapped(|ui| {
                    for s in &statuses {
                        let active = status == *s;
                        let tone = model::status_info(s).1;
                        let label = s.clone();
                        let resp = button(ui, &label, if active { Btn::Soft(tone) } else { Btn::Glass });
                        if resp.clicked() {
                            status = s.clone();
                            changed = true;
                        }
                    }
                });
                ui.add_space(8.0);
                let tmp_entry = crate::data::AuditEntry {
                    status: status.clone(),
                    finding: finding.clone(),
                };
                let (doc_label, doc_tone) = model::doc_state(&tmp_entry, &self.reference.statuses);
                ui.horizontal(|ui| {
                    pill(ui, &doc_label, doc_tone);
                    ui.label(RichText::new("Un constat est requis pour documenter la réponse ; une exclusion doit être justifiée.").size(9.2).color(muted()));
                });
                ui.add_space(4.0);
                field_label(
                    ui,
                    if status == "Non applicable" {
                        "Justification de l'exclusion *"
                    } else {
                        "Constat du diagnostic"
                    },
                );
                let area = ui.add_sized(
                    [ui.available_width(), 110.0],
                    egui::TextEdit::multiline(&mut finding)
                        .hint_text("Observez une situation, interrogez une personne ou consultez un document. Notez un exemple précis."),
                );
                if area.changed() {
                    changed = true;
                }
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    pill(ui, &format!("{} / {}", theme_eval, theme_planned), Tone::Violet);
                    ui.label(RichText::new(format!("Thème {}", q.theme)).size(9.5).color(muted()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(format!("Question {} sur 125", selected + 1)).size(9.2).color(faint()));
                    });
                });
                if changed {
                    let st = self.state_mut();
                    st.audit[selected].status = status;
                    st.audit[selected].finding = finding;
                    self.mark_dirty();
                }
                });
            });
        });

        if let Some(i) = clicked {
            self.selected_question = i;
        }
    }
}

fn trunc(text: &str, n: usize) -> String {
    if text.chars().count() <= n {
        text.to_string()
    } else {
        let s: String = text.chars().take(n.saturating_sub(1)).collect();
        format!("{s}…")
    }
}

fn theme_tone(theme: &str) -> Tone {
    match theme {
        "Qualité" => Tone::Blue,
        "Environnement" => Tone::Green,
        "Santé et sécurité" => Tone::Amber,
        "Organisation SSE" => Tone::Violet,
        _ => Tone::Neutral,
    }
}
