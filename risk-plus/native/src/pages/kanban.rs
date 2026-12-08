//! Kanban board of the action plan. The three column titles are editable in
//! place (one click on the name); the underlying action statuses stay the
//! workbook's "À faire", "En cours" and "Réalisée" so every rule and count
//! keeps working.

use eframe::egui::{
    self, Align, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{Btn, RiskApp};
use crate::model::{self, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_kanban(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Tableau Kanban",
            "Les actions du plan, colonne par colonne. Cliquez sur le nom d'une catégorie pour le renommer.",
            Page::Kanban,
        );

        let actions = self.state().actions.clone();
        let labels = [
            self.ws.kanban.label(0).to_string(),
            self.ws.kanban.label(1).to_string(),
            self.ws.kanban.label(2).to_string(),
        ];
        let counts = [
            actions
                .iter()
                .filter(|a| !a.text.trim().is_empty() && model::kanban_column(&a.progress) == 0)
                .count(),
            actions
                .iter()
                .filter(|a| !a.text.trim().is_empty() && model::kanban_column(&a.progress) == 1)
                .count(),
            actions
                .iter()
                .filter(|a| !a.text.trim().is_empty() && model::kanban_column(&a.progress) == 2)
                .count(),
        ];
        let total: usize = counts.iter().sum();

        let mut open_actions = false;
        let mut reset_labels = false;
        let mut start_rename: Option<usize> = None;
        let mut move_action: Option<(usize, &'static str)> = None;
        let mut commit_rename = false;
        let mut cancel_rename = false;

        ui.horizontal(|ui| {
            pill(ui, &format!("{total} action(s) sur le tableau"), Tone::Violet);
            pill(ui, &format!("{} · {}", labels[0], counts[0]), Tone::Amber);
            pill(ui, &format!("{} · {}", labels[1], counts[1]), Tone::Blue);
            pill(ui, &format!("{} · {}", labels[2], counts[2]), Tone::Green);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Ouvrir le plan d'actions", Btn::Glass).clicked() {
                    open_actions = true;
                }
                if button(ui, "Noms d'origine", Btn::Ghost).clicked() {
                    reset_labels = true;
                }
            });
        });
        ui.add_space(6.0);
        glass_frame_flat(10, 10, 160).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("Astuce")
                        .size(8.8)
                        .color(primary_dark())
                        .strong(),
                );
                ui.label(
                    RichText::new(
                        "Cliquez sur le titre d'une colonne pour le renommer (Entrée pour valider, Échap pour annuler). Les statuts du classeur ne changent pas : seule l'étiquette du tableau est personnalisée.",
                    )
                    .size(9.4)
                    .color(muted()),
                );
            });
        });
        ui.add_space(8.0);

        let tones = [Tone::Amber, Tone::Blue, Tone::Green];
        ui.columns(3, |cols| {
            for (column, ui) in cols.iter_mut().enumerate() {
                let (fg, _bg) = tone_colors(tones[column]);
                glass_frame(14, 14, if counts[column] > 0 { 205 } else { 175 }).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    // A thin colour strip keeps the three columns distinct.
                    let strip = egui::Rect::from_min_size(
                        ui.cursor().left_top(),
                        Vec2::new(ui.available_width(), 4.0),
                    );
                    ui.painter().rect_filled(strip, CornerRadius::same(2), fg);
                    ui.add_space(5.0);

                    ui.horizontal(|ui| {
                        if self.kanban_rename == Some(column) {
                            let resp = ui.add_sized(
                                Vec2::new((ui.available_width() - 54.0).max(160.0), 26.0),
                                egui::TextEdit::singleline(&mut self.kanban_draft)
                                    .font(FontId::proportional(13.5))
                                    .text_color(ink())
                                    .hint_text("Nom de la catégorie"),
                            );
                            if self.kanban_focus {
                                resp.request_focus();
                                self.kanban_focus = false;
                            }
                            if resp.has_focus() {
                                if ui.input(|i| i.key_pressed(egui::Key::Escape)) {
                                    cancel_rename = true;
                                } else if ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                                    commit_rename = true;
                                }
                            }
                            if resp.lost_focus() && !cancel_rename {
                                commit_rename = true;
                            }
                        } else {
                            let title = ui.add(
                                egui::Label::new(
                                    RichText::new(&labels[column])
                                        .size(14.5)
                                        .color(ink())
                                        .strong(),
                                )
                                .sense(Sense::click()),
                            );
                            if title.hovered() {
                                ui.painter().line_segment(
                                    [title.rect.left_bottom(), title.rect.right_bottom()],
                                    egui::Stroke::new(1.0_f32, fg),
                                );
                            }
                            if title.clicked() {
                                start_rename = Some(column);
                            }
                            title.on_hover_text("Cliquer pour renommer cette catégorie");
                        }
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            pill(ui, &format!("{}", counts[column]), tones[column]);
                        });
                    });
                    ui.add_space(3.0);
                    ui.label(
                        RichText::new(if counts[column] == 0 {
                            "Colonne vide"
                        } else {
                            "Cliquez sur ← ou → pour déplacer une action"
                        })
                        .size(8.2)
                        .color(faint()),
                    );
                    ui.add_space(5.0);

                    let cards: Vec<(usize, &crate::data::Action)> = actions
                        .iter()
                        .enumerate()
                        .filter(|(_, a)| {
                            !a.text.trim().is_empty() && model::kanban_column(&a.progress) == column
                        })
                        .collect();
                    if cards.is_empty() {
                        glass_frame_flat(10, 10, 120).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(
                                RichText::new("Aucune action dans cette colonne.")
                                    .size(9.2)
                                    .color(faint()),
                            );
                        });
                    }
                    for (index, action) in cards {
                        ui.push_id(("kanban_card", index), |ui| {
                            glass_frame_flat(11, 11, 240).show(ui, |ui| {
                                ui.set_width(ui.available_width());
                                ui.horizontal(|ui| {
                                    if let Some(code) = &action.question {
                                        pill(ui, code, Tone::Violet);
                                    } else {
                                        pill(ui, "Sans question", Tone::Neutral);
                                    }
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        if let Some(next) = model::kanban_next(column) {
                                            if ui
                                                .add(
                                                    egui::Button::new(
                                                        RichText::new("→").size(12.0).color(fg),
                                                    )
                                                    .frame(false),
                                                )
                                                .on_hover_text(format!("Déplacer vers {next}"))
                                                .clicked()
                                            {
                                                move_action = Some((index, next));
                                            }
                                        }
                                        if let Some(previous) = model::kanban_previous(column) {
                                            if ui
                                                .add(
                                                    egui::Button::new(
                                                        RichText::new("←").size(12.0).color(fg),
                                                    )
                                                    .frame(false),
                                                )
                                                .on_hover_text(format!(
                                                    "Déplacer vers {previous}"
                                                ))
                                                .clicked()
                                            {
                                                move_action = Some((index, previous));
                                            }
                                        }
                                    });
                                });
                                ui.add_space(1.0);
                                ui.label(
                                    RichText::new(&action.text).size(10.4).color(ink()),
                                );
                                let mut meta = Vec::new();
                                if !action.owner.trim().is_empty() {
                                    meta.push(action.owner.clone());
                                }
                                if !action.deadline.trim().is_empty() {
                                    meta.push(format!("échéance {}", action.deadline));
                                }
                                if !meta.is_empty() {
                                    ui.label(
                                        RichText::new(meta.join(" · "))
                                            .size(8.9)
                                            .color(muted()),
                                    );
                                }
                                ui.add_space(2.0);
                                ui.horizontal(|ui| {
                                    if ui
                                        .add(
                                            egui::Button::new(
                                                RichText::new("Modifier dans le plan")
                                                    .size(8.8)
                                                    .color(fg),
                                            )
                                            .frame(false),
                                        )
                                        .clicked()
                                    {
                                        open_actions = true;
                                    }
                                    ui.with_layout(
                                        Layout::right_to_left(Align::Center),
                                        |ui| {
                                            ui.label(
                                                RichText::new(&action.progress)
                                                    .size(8.4)
                                                    .color(faint()),
                                            );
                                        },
                                    );
                                });
                            });
                        });
                        ui.add_space(6.0);
                    }
                });
            }
        });

        // Apply the deferred edits once the three columns are drawn.
        if let Some((index, status)) = move_action {
            if let Some(action) = self.state_mut().actions.get_mut(index) {
                action.progress = status.to_string();
            }
            self.mark_dirty();
            self.now_save();
            self.toast(format!("Action déplacée vers « {status} »"));
        }
        if cancel_rename {
            self.kanban_rename = None;
            self.kanban_draft.clear();
            self.kanban_focus = false;
        } else if commit_rename {
            if let Some(column) = self.kanban_rename {
                let draft = self.kanban_draft.trim().to_string();
                if !draft.is_empty() && self.ws.kanban.label(column) != draft.as_str() {
                    self.ws.kanban.set_label(column, &draft);
                    self.mark_dirty();
                    self.now_save();
                    self.toast("Catégorie du Kanban renommée");
                }
            }
            self.kanban_rename = None;
            self.kanban_draft.clear();
            self.kanban_focus = false;
        } else if let Some(column) = start_rename {
            self.kanban_rename = Some(column);
            self.kanban_draft = labels[column].clone();
            self.kanban_focus = true;
        }
        if reset_labels {
            self.ws.kanban.reset();
            self.kanban_rename = None;
            self.mark_dirty();
            self.now_save();
            self.toast("Noms d'origine rétablis");
        }
        if open_actions {
            self.page = Page::Actions;
        }

        ui.add_space(2.0);
        ui.label(
            RichText::new(
                "Le tableau affiche les actions renseignées du plan (Actions qualité!A7:F16). Les colonnes correspondent aux statuts du classeur ; renommer une colonne ne modifie ni le statut des actions, ni les compteurs du diagnostic.",
            )
            .size(8.9)
            .color(faint()),
        );
    }
}
