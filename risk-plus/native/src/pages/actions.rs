use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{combo_string, text_area, text_field, Btn, RiskApp};
use crate::model::{self, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_actions(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Plan d'actions",
            "Dix propositions d'amélioration, reliées à une question du diagnostic, avec constat automatique et échéance vérifiée.",
            Page::Actions,
        );
        let questions = self.reference.questions.clone();
        let statuses = self.reference.statuses.clone();
        let slots = self.state().actions.len();
        let done = self
            .state()
            .actions
            .iter()
            .filter(|a| a.progress == "Réalisée")
            .count();
        let proposed = self
            .state()
            .actions
            .iter()
            .filter(|a| !a.text.trim().is_empty())
            .count();
        ui.horizontal(|ui| {
            pill(ui, &format!("{proposed} action(s) proposée(s)"), Tone::Violet);
            pill(ui, &format!("{done} réalisée(s)"), Tone::Green);
            pill(ui, "10 emplacements", Tone::Neutral);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Voir les non-conformités", Btn::Glass).clicked() {
                    self.page = Page::Audit;
                }
            });
        });
        ui.add_space(8.0);
        glass_frame(12, 14, 175).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                let (fg, bg) = tone_colors(Tone::Blue);
                let (r, _) = ui.allocate_exact_size(Vec2::new(158.0, 24.0), Sense::hover());
                ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                ui.painter().text(r.center(), Align2::CENTER_CENTER, "Constat automatique · B7", FontId::proportional(9.0), fg);
                ui.label(RichText::new("Le constat reprend le constat saisi sur la question liée. « À vérifier » applique l'ordre du classeur : question inconnue, dossier incomplet, réalisée, échéance dépassée, à suivre.").size(9.8).color(muted()));
            });
        });
        ui.add_space(8.0);

        let today = crate::date::today();
        let mut changed_any = false;
        for i in 0..slots {
            let mut action = self.state().actions[i].clone();
            let original = action.clone();
            let constat = if let Some(code) = &action.question {
                if let Some(q) = questions.iter().position(|q| &q.code == code) {
                    self.state()
                        .audit
                        .get(q)
                        .map(|e| e.finding.clone())
                        .unwrap_or_default()
                } else {
                    "Question inconnue".into()
                }
            } else {
                String::new()
            };
            let (check, tone) =
                model::action_check(self.state(), &questions, &action, &statuses, today);
            let mut changed = false;
            ui.push_id(("action", i), |ui| {
                glass_frame(14, 14, 200).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::new(66.0, 22.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), primary_soft());
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            format!("Action {}", i + 1),
                            FontId::proportional(8.8),
                            primary_dark(),
                        );
                        pill(ui, &check, tone);
                        if !action.text.trim().is_empty() {
                            pill(ui, "Renseignée", Tone::Green);
                        }
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if button(ui, "Vider", Btn::Ghost).clicked() {
                                action.question = None;
                                action.text.clear();
                                action.owner.clear();
                                action.deadline.clear();
                                action.progress = "À faire".into();
                                changed = true;
                            }
                        });
                    });
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            field_label(ui, "Question concernée");
                            let current = action
                                .question
                                .as_ref()
                                .map(|c| {
                                    questions
                                        .iter()
                                        .find(|q| &q.code == c)
                                        .map(|q| format!("{} · {}", q.code, truncate(&model::question_body(&q.question), 68)))
                                        .unwrap_or_else(|| format!("{c} · question inconnue"))
                                })
                                .unwrap_or_else(|| "Aucune question liée".into());
                            egui::ComboBox::from_id_salt(("action_q", i))
                                .selected_text(current)
                                .width(430.0)
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(action.question.is_none(), "Aucune question liée").clicked() {
                                        action.question = None;
                                        changed = true;
                                    }
                                    for q in &questions {
                                        let label = format!("{} · {}", q.code, truncate(&model::question_body(&q.question), 72));
                                        if ui
                                            .selectable_label(action.question.as_deref() == Some(q.code.as_str()), label)
                                            .clicked()
                                        {
                                            action.question = Some(q.code.clone());
                                            changed = true;
                                        }
                                    }
                                });
                        });
                        ui.add_space(8.0);
                        ui.vertical(|ui| {
                            field_label(ui, "Avancement");
                            let options = vec!["À faire".to_string(), "En cours".to_string(), "Réalisée".to_string()];
                            let mut progress = action.progress.clone();
                            combo_string(ui, &mut progress, &options, 120.0);
                            if progress != action.progress {
                                action.progress = progress;
                                changed = true;
                            }
                        });
                    });
                    if !constat.is_empty() {
                        ui.add_space(2.0);
                        glass_frame_flat(8, 8, 145).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("CONSTAT").size(7.8).color(muted()));
                                ui.label(RichText::new(&constat).size(9.5).color(ink_soft()));
                            });
                        });
                    }
                    ui.add_space(4.0);
                    text_area(ui, "Action proposée *", &mut action.text, 2);
                    ui.horizontal(|ui| {
                        text_field(ui, "Responsable proposé *", &mut action.owner, 240.0);
                        text_field(ui, "Échéance proposée *", &mut action.deadline, 140.0);
                        if ui
                            .add(egui::Button::new(RichText::new("Aujourd'hui").size(9.5)).frame(false))
                            .clicked()
                        {
                            action.deadline = crate::date::add_days_fr(&crate::date::today_fr(), 90);
                            changed = true;
                        }
                    });
                });
            });
            if action != original {
                self.state_mut().actions[i] = action;
                changed_any = true;
            }
        }
        if changed_any {
            self.mark_dirty();
        }
        ui.add_space(6.0);
        ui.label(RichText::new("Le classeur limite le plan à dix lignes (Actions qualité!A7:F16). Les échéances acceptent JJ/MM/AAAA, JJ-MM-AAAA, AAAA-MM-JJ ou JJ.MM.AAAA.").size(9.0).color(faint()));
    }
}

fn truncate(text: &str, n: usize) -> String {
    if text.chars().count() <= n {
        text.to_string()
    } else {
        let s: String = text.chars().take(n.saturating_sub(1)).collect();
        format!("{s}…")
    }
}
