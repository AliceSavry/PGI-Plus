use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{Btn, Confirm, ConfirmAction, ObjectiveForm, RiskApp};
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_objectives(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Objectifs SMART",
            "Chaque objectif est vérifié sur ses cinq lettres : spécifique, mesurable, atteignable, réaliste, temporel.",
            Page::Objectives,
        );
        let st = self.state().clone();
        let summary = model::compute_objectives(&st);
        let mut edit: Option<usize> = None;
        let mut delete: Option<i64> = None;

        ui.horizontal(|ui| {
            if button(ui, "Nouvel objectif", Btn::Primary).clicked() {
                self.new_objective();
            }
            if button(ui, "Suivi & échéances", Btn::Glass).clicked() {
                self.page = Page::Dashboard;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, &format!("{} actif(s)", summary.active), Tone::Violet);
                if summary.late > 0 {
                    pill(ui, &format!("{} en retard", summary.late), Tone::Rose);
                }
                if summary.risk > 0 {
                    pill(ui, &format!("{} à risque", summary.risk), Tone::Amber);
                }
                pill(ui, &format!("{} validé(s)", summary.active - summary.drafts.min(summary.active)), Tone::Green);
            });
        });
        ui.add_space(8.0);

        // Summary card.
        glass_frame(14, 16, 200).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("Avancement moyen").size(9.0).color(muted()));
                    ui.label(RichText::new(pct(summary.avg_progress)).size(24.0).color(primary_dark()));
                });
                ui.add_space(16.0);
                let mut cw = 50.0;
                for (letter, count) in summary.letters.iter() {
                    let (fg, bg) = if summary.active > 0 && *count == summary.active {
                        tone_colors(Tone::Green)
                    } else {
                        tone_colors(Tone::Neutral)
                    };
                    let (r, _) = ui.allocate_exact_size(Vec2::new(58.0, 40.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(9), bg);
                    ui.painter().text(
                        r.center() - Vec2::new(0.0, 7.0),
                        Align2::CENTER_CENTER,
                        letter.to_string(),
                        FontId::proportional(13.0),
                        fg,
                    );
                    ui.painter().text(
                        r.center() + Vec2::new(0.0, 10.0),
                        Align2::CENTER_CENTER,
                        format!("{count}/{}", summary.active),
                        FontId::proportional(7.8),
                        fg,
                    );
                    cw += 62.0;
                }
                let _ = cw;
                ui.add_space(10.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new(format!("{} objectif(s) au total · {} brouillon(s)", summary.total, summary.drafts)).size(10.0).color(ink_soft()));
                    progress_bar(ui, summary.avg_progress, primary(), 6.0);
                    ui.label(RichText::new("Un objectif abandonné n'entre pas dans la moyenne.").size(8.8).color(faint()));
                });
            });
        });
        ui.add_space(8.0);

        if st.objectives.is_empty() {
            glass_frame(18, 18, 200).show(ui, |ui| {
                ui.set_width(ui.available_width());
                empty_state(
                    ui,
                    "Aucun objectif pour ce diagnostic",
                    "Créez un objectif mesurable, avec une valeur de départ, une cible et une échéance.",
                );
                ui.vertical_centered(|ui| {
                    if button(ui, "Créer le premier objectif", Btn::Primary).clicked() {
                        self.new_objective();
                    }
                });
            });
        }

        for (idx, obj) in st.objectives.iter().enumerate() {
            let checks = model::objective_checks(obj);
            let valid = model::objective_is_valid(obj);
            let progress = model::objective_progress(obj);
            let (health, health_tone) = model::objective_health(obj);
            let (pfg, pbg) = tone_colors(match obj.priority.as_str() {
                "Critique" => Tone::Rose,
                "Haute" => Tone::Peach,
                "Basse" => Tone::Neutral,
                _ => Tone::Blue,
            });
            glass_frame(16, 16, 205).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&obj.title).size(15.0).color(ink()));
                            let (r, _) = ui.allocate_exact_size(Vec2::new(58.0, 20.0), Sense::hover());
                            ui.painter().rect_filled(r, CornerRadius::same(8), pbg);
                            ui.painter().text(r.center(), Align2::CENTER_CENTER, &obj.priority, FontId::proportional(8.8), pfg);
                            pill(ui, &obj.status, status_tone(&obj.status));
                            pill(ui, &health, health_tone);
                            if !valid {
                                pill(ui, "À compléter", Tone::Amber);
                            }
                        });
                        ui.label(
                            RichText::new(if obj.s.result.trim().is_empty() {
                                "Résultat attendu à préciser".to_string()
                            } else {
                                obj.s.result.clone()
                            })
                            .size(10.2)
                            .color(muted()),
                        );
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Supprimer", Btn::Ghost).clicked() {
                            delete = Some(obj.id);
                        }
                        if button(ui, "Ouvrir", Btn::Glass).clicked() {
                            edit = Some(idx);
                        }
                    });
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    let w = ui.available_width();
                    ui.allocate_ui_with_layout(
                        Vec2::new((w - 66.0).max(80.0), 20.0),
                        Layout::left_to_right(Align::Center),
                        |ui| progress_bar(ui, Some(progress), primary(), 7.0),
                    );
                    ui.label(RichText::new(pct(Some(progress))).size(11.5).color(primary_dark()));
                });
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    let indicator = if obj.m.indicator.trim().is_empty() { "indicateur à définir".to_string() } else { obj.m.indicator.clone() };
                    pill(ui, &format!("{} : {} → {} {}", indicator, obj.m.baseline, obj.m.target, obj.m.unit), Tone::Blue);
                    pill(ui, &format!("Échéance {}", if obj.t.deadline.is_empty() { "à définir".into() } else { obj.t.deadline.clone() }), Tone::Neutral);
                    if !obj.owner.trim().is_empty() {
                        pill(ui, &format!("Pilote {}", obj.owner), Tone::Violet);
                    }
                    if let Some(risk_id) = obj.linked_risk {
                        if st.risks.iter().any(|r| r.id == risk_id) {
                            pill(ui, "Lié à un risque", Tone::Peach);
                        }
                    }
                    if !obj.reviews.is_empty() {
                        pill(ui, &format!("{} revue(s)", obj.reviews.len()), Tone::Green);
                    }
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    for (letter, check) in [
                        ('S', &checks.s),
                        ('M', &checks.m),
                        ('A', &checks.a),
                        ('R', &checks.r),
                        ('T', &checks.t),
                    ] {
                        let (fg, bg) = tone_colors(if check.valid { Tone::Green } else { Tone::Neutral });
                        let (r, _) = ui.allocate_exact_size(Vec2::new(30.0, 22.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), bg);
                        ui.painter().text(r.center(), Align2::CENTER_CENTER, letter.to_string(), FontId::proportional(10.0), fg);
                        let _ = check.score;
                    }
                    ui.add_space(6.0);
                    let next = obj.a.milestones.iter().find(|m| {
                        crate::date::parse_date(&m.date)
                            .map(|d| d >= crate::date::today())
                            .unwrap_or(false)
                    });
                    if let Some(m) = next {
                        ui.label(RichText::new(format!("Prochain jalon : {} ({})", m.label, m.date)).size(9.2).color(muted()));
                    } else if !valid {
                        ui.label(RichText::new(checks.s.missing.first().cloned().unwrap_or_default()).size(9.0).color(tone_colors(Tone::Amber).0));
                    }
                });
            });
            ui.add_space(6.0);
        }

        if let Some(idx) = edit {
            let obj = st.objectives[idx].clone();
            self.objective_form = Some(ObjectiveForm { obj, is_new: false });
        }
        if let Some(id) = delete {
            self.confirm = Some(Confirm {
                title: "Supprimer cet objectif ?".into(),
                message: "L'objectif et ses revues seront supprimés. Les autres objectifs et le diagnostic ne changent pas.".into(),
                action: ConfirmAction::DeleteObjective(id),
            });
        }
    }
}

fn status_tone(status: &str) -> Tone {
    match status {
        "Atteint" => Tone::Green,
        "En cours" => Tone::Blue,
        "Partiel" => Tone::Amber,
        "Abandonné" => Tone::Neutral,
        _ => Tone::Violet,
    }
}
