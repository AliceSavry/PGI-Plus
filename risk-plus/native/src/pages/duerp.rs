use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{combo_string, text_area, text_field, Btn, Confirm, ConfirmAction, RiskApp};
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_duerp(&mut self, ui: &mut Ui) {
        let st = self.state().clone();
        let summary = model::compute_duerp(&st, &self.reference.legal);
        self.page_header(
            ui,
            "DUERP — Document unique",
            "Évaluation des risques professionnels par unité de travail, plan de prévention et preuves de conformité.",
            Page::Duerp,
        );
        ui.horizontal(|ui| {
            let mut tab = self.duerp_tab;
            tab_bar(
                ui,
                &["Vue d'ensemble", "Évaluation des risques", "Prévention", "Conformité & preuves"],
                &mut tab,
            );
            self.duerp_tab = tab;
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Exporter le DUERP", Btn::Glass).clicked() {
                    let html = model::duerp_html(&st, &self.reference.legal, &summary);
                    let mut target = std::path::PathBuf::from(&self.save_path);
                    target.pop();
                    target.push("documents");
                    let _ = std::fs::create_dir_all(&target);
                    let path = target.join(format!("duerp-{}.html", model::doc_slug(&crate::date::today_fr())));
                    match std::fs::write(&path, html) {
                        Ok(()) => self.toast(format!("DUERP exporté : {}", path.display())),
                        Err(e) => self.toast(format!("Écriture impossible : {e}")),
                    }
                }
                if button(ui, "Nouveau risque", Btn::Primary).clicked() {
                    self.new_duerp_risk();
                }
            });
        });
        ui.add_space(8.0);
        match self.duerp_tab {
            0 => self.duerp_overview(ui, &st, &summary),
            1 => self.duerp_evaluation(ui, &st, &summary),
            2 => self.duerp_prevention(ui, &st, &summary),
            _ => self.duerp_compliance(ui, &st, &summary),
        }
    }

    fn duerp_overview(&mut self, ui: &mut Ui, st: &crate::data::State, s: &model::DuerpSummary) {
        ui.columns(4, |cols| {
            stat_card_glyph(&mut cols[0], "R", "Risques évalués", &format!("{}", s.rows.len()), &format!("{} unité(s) de travail", st.duerp.units.len()), Tone::Blue);
            stat_card_glyph(&mut cols[1], "!", "Criticité élevée", &format!("{}", s.high_count), "score ≥ 10 sur 25", Tone::Rose);
            stat_card_glyph(&mut cols[2], "%", "Conformité suivie", &pct(Some(s.compliance)), &format!("{}/{} points documentés", s.compliance_done, s.compliance_count), Tone::Green);
            stat_card_glyph(&mut cols[3], "→", "Actions", &format!("{}", st.duerp.actions.len()), &format!("{} ouverte(s) · {} en retard", s.open_actions, s.late_count), Tone::Peach);
        });
        ui.add_space(8.0);
        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Répartition par gravité").size(14.0).color(ink()));
                ui.label(RichText::new("Fréquence × gravité, bandes 1–4 / 5–9 / 10–14 / 15–25.").size(9.8).color(muted()));
                ui.add_space(4.0);
                for (label, count) in &s.counts {
                    let tone = match label.as_str() {
                        "Faible" => Tone::Green,
                        "Modéré" => Tone::Amber,
                        "Élevé" => Tone::Peach,
                        _ => Tone::Rose,
                    };
                    let (fg, _bg) = tone_colors(tone);
                    ui.horizontal(|ui| {
                        ui.allocate_ui_with_layout(Vec2::new(90.0, 20.0), Layout::left_to_right(Align::Center), |ui| {
                            ui.painter().circle_filled(ui.cursor().min + Vec2::new(5.0, 8.0), 3.2, fg);
                            ui.add_space(12.0);
                            ui.label(RichText::new(label).size(10.5).color(ink_soft()));
                        });
                        let total = s.rows.len().max(1) as f64;
                        let bar_w = (ui.available_width() - 42.0).max(60.0);
                        ui.allocate_ui_with_layout(
                            Vec2::new(bar_w, 18.0),
                            Layout::left_to_right(Align::Center),
                            |ui| progress_bar(ui, Some(*count as f64 / total), fg, 6.0),
                        );
                        ui.label(RichText::new(format!("{count}")).size(10.5).color(fg));
                    });
                }
                ui.add_space(4.0);
                if s.unscored > 0 {
                    pill(ui, &format!("{} risque(s) non coté(s)", s.unscored), Tone::Amber);
                }
                ui.label(RichText::new("Méthode").size(10.0).color(ink()));
                ui.label(RichText::new(&st.duerp.method).size(9.2).color(muted()));
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Risques les plus élevés").size(14.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Tout voir", Btn::Ghost).clicked() {
                            self.duerp_tab = 1;
                        }
                    });
                });
                ui.add_space(4.0);
                if s.rows.is_empty() {
                    empty_state(ui, "Aucun risque professionnel", "Créez une unité de travail puis évaluez ses risques.");
                }
                for row in s.rows.iter().take(5) {
                    let r = &st.duerp.risks[row.risk_index];
                    let (label, tone) = model::duerp_level(row.score, &self.reference.legal);
                    let (fg, _bg) = tone_colors(tone);
                    ui.horizontal(|ui| {
                        pill(ui, &label, tone);
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width() - 74.0, 30.0), Sense::click());
                        ui.painter().text(
                            rect.left_center(),
                            Align2::LEFT_CENTER,
                            truncate(&r.title, 46),
                            FontId::proportional(10.2),
                            ink_soft(),
                        );
                        ui.painter().text(
                            rect.right_center(),
                            Align2::RIGHT_CENTER,
                            format!("{}", row.score.unwrap_or(0)),
                            FontId::proportional(11.0),
                            fg,
                        );
                        if resp.clicked() {
                            self.selected_duerp = Some(r.id);
                            self.duerp_tab = 1;
                        }
                    });
                }
            });
        });
        ui.add_space(8.0);
        glass_frame(14, 16, 195).show(ui, |ui| {
            let row_w = (ui.available_width() - 80.0).max(400.0);
            ui.allocate_ui_with_layout(
                Vec2::new(row_w, 46.0),
                Layout::left_to_right(Align::Center),
                |ui| {
                    monogram(ui, Page::Duerp, 32.0, true);
                    ui.add_space(2.0);
                    let text_w = (row_w - 32.0 - 12.0 - 150.0).max(120.0);
                    ui.allocate_ui_with_layout(
                        Vec2::new(text_w, 44.0),
                        Layout::top_down(Align::Min),
                        |ui| {
                            ui.label(RichText::new("Obligations à garder en tête").size(12.5).color(ink()));
                            ui.add(
                                egui::Label::new(
                                    RichText::new(format!(
                                        "DUERP dès le 1er salarié · CSE dès {} · mise à jour annuelle dès {} · programme dès {} · conservation {} ans.",
                                        self.reference.legal.cse,
                                        self.reference.legal.annual_update,
                                        self.reference.legal.pap,
                                        self.reference.legal.retention_years
                                    ))
                                    .size(9.2)
                                    .color(muted()),
                                )
                                .wrap(),
                            );
                        },
                    );
                    ui.add_space(4.0);
                    if button(ui, "Conformité", Btn::Soft(Tone::Green)).clicked() {
                        self.duerp_tab = 3;
                    }
                },
            );
        });
        ui.add_space(6.0);
        ui.label(RichText::new(&self.reference.legal.disclaimer).size(8.8).color(faint()));
    }

    fn duerp_evaluation(&mut self, ui: &mut Ui, st: &crate::data::State, s: &model::DuerpSummary) {
        // Units
        let mut units = st.duerp.units.clone();
        let units_original = units.clone();
        glass_frame(12, 14, 185).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Unités de travail").size(12.0).color(ink()));
                if button(ui, "+ Unité", Btn::Soft(Tone::Green)).clicked() {
                    let id = st.duerp.next_unit_id.max(1);
                    self.state_mut().duerp.next_unit_id = id + 1;
                    self.state_mut().duerp.units.push(crate::data::DuerpUnit {
                        id,
                        name: format!("Unité {id}"),
                        ..Default::default()
                    });
                    self.mark_dirty();
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(RichText::new(format!("{}/{} couvertes", s.units_covered, units.len())).size(9.5).color(muted()));
                });
            });
            ui.horizontal_wrapped(|ui| {
                let mut all = self.duerp_unit.is_none();
                if toggle_chip(ui, "Toutes", &mut all, Tone::Violet).clicked() {
                    self.duerp_unit = None;
                }
                for u in &units {
                    let mut on = self.duerp_unit == Some(u.id);
                    if toggle_chip(ui, &format!("{} · {}", u.name, u.effectif), &mut on, Tone::Green).clicked() {
                        self.duerp_unit = if on { Some(u.id) } else { None };
                    }
                }
            });
            egui::CollapsingHeader::new(RichText::new("Modifier les unités").size(10.0).color(muted()))
                .show(ui, |ui| {
                    for u in units.iter_mut() {
                        ui.horizontal(|ui| {
                            ui.add_sized([200.0, 24.0], egui::TextEdit::singleline(&mut u.name));
                            ui.add(egui::DragValue::new(&mut u.effectif).range(0..=10000).prefix("effectif "));
                            ui.add_sized([340.0, 24.0], egui::TextEdit::singleline(&mut u.activities).hint_text("Activités"));
                        });
                    }
                });
        });
        if units != units_original {
            self.state_mut().duerp.units = units;
            self.mark_dirty();
        }
        ui.add_space(6.0);

        let list_width = 340.0;
        if self.selected_duerp.is_none() {
            self.selected_duerp = st.duerp.risks.first().map(|r| r.id);
        }
        let selected = self.selected_duerp;
        let filter = self.duerp_filter.to_lowercase();
        let level_filter = self.duerp_level.clone();
        let mut clicked: Option<i64> = None;
        ui.horizontal_top(|ui| {
            glass_frame(10, 14, 190).show(ui, |ui| {
                ui.set_width(list_width);
                ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Registre DUERP").size(12.5).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(format!("{}", st.duerp.risks.len())).size(9.5).color(muted()));
                    });
                });
                ui.add_sized(
                    [ui.available_width(), 26.0],
                    egui::TextEdit::singleline(&mut self.duerp_filter).hint_text("Filtrer les risques…"),
                );
                ui.horizontal(|ui| {
                    let mut level = if self.duerp_level.is_empty() { "Tous les niveaux".to_string() } else { self.duerp_level.clone() };
                    egui::ComboBox::from_id_salt("duerp_level_filter")
                        .selected_text(level.clone())
                        .width(150.0)
                        .show_ui(ui, |ui| {
                            if ui.selectable_label(self.duerp_level.is_empty(), "Tous les niveaux").clicked() {
                                self.duerp_level.clear();
                            }
                            for l in ["Critique", "Élevé", "Modéré", "Faible", "Non coté"] {
                                if ui.selectable_label(self.duerp_level == l, l).clicked() {
                                    self.duerp_level = l.to_string();
                                }
                            }
                        });
                });
                ui.add_space(2.0);
                egui::ScrollArea::vertical().id_salt("duerp_list_scroll").max_height(520.0).auto_shrink([false, false]).show(ui, |ui| {
                    for r in &st.duerp.risks {
                        if let Some(unit) = self.duerp_unit {
                            if r.unit_id != unit {
                                continue;
                            }
                        }
                        if !filter.is_empty()
                            && !r.title.to_lowercase().contains(&filter)
                            && !r.family.to_lowercase().contains(&filter)
                        {
                            continue;
                        }
                        let score = model::duerp_risk_score(r);
                        let (label, tone) = model::duerp_level(score, &self.reference.legal);
                        if !level_filter.is_empty() && level_filter != label {
                            continue;
                        }
                        let (fg, bg) = tone_colors(tone);
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 62.0), Sense::click());
                        if selected == Some(r.id) {
                            ui.painter().rect_filled(rect, CornerRadius::same(10), primary_soft());
                        } else if resp.hovered() {
                            ui.painter().rect_filled(rect, CornerRadius::same(10), rgba(255, 255, 255, 150));
                        }
                        let (rr, _) = ui.allocate_exact_size(Vec2::ZERO, Sense::hover());
                        let _ = rr;
                        ui.painter().rect_filled(
                            egui::Rect::from_min_size(rect.min + Vec2::new(7.0, 8.0), Vec2::new(40.0, 20.0)),
                            CornerRadius::same(7),
                            bg,
                        );
                        ui.painter().text(
                            rect.min + Vec2::new(27.0, 18.0),
                            Align2::CENTER_CENTER,
                            format!("{}", score.unwrap_or(0)),
                            FontId::proportional(9.5),
                            fg,
                        );
                        ui.painter().text(
                            egui::pos2(rect.left() + 54.0, rect.top() + 18.0),
                            Align2::LEFT_CENTER,
                            truncate(&r.title, 42),
                            FontId::proportional(10.2),
                            ink(),
                        );
                        ui.painter().text(
                            egui::pos2(rect.left() + 54.0, rect.top() + 35.0),
                            Align2::LEFT_CENTER,
                            format!("{} · {}", r.family, model::duerp_unit_name(st, r.unit_id)),
                            FontId::proportional(8.4),
                            muted(),
                        );
                        ui.painter().text(
                            egui::pos2(rect.left() + 8.0, rect.top() + 50.0),
                            Align2::LEFT_CENTER,
                            &r.status,
                            FontId::proportional(8.6),
                            tone_colors(Tone::Neutral).0,
                        );
                        ui.painter().text(
                            egui::pos2(rect.right() - 8.0, rect.top() + 50.0),
                            Align2::RIGHT_CENTER,
                            &label,
                            FontId::proportional(8.8),
                            fg,
                        );
                        if resp.clicked() {
                            clicked = Some(r.id);
                        }
                    }
                });
                });
            });
            ui.add_space(8.0);
            glass_frame(16, 16, 210).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                let Some(id) = selected else {
                    empty_state(ui, "Aucun risque sélectionné", "Choisissez un risque ou créez-en un.");
                    return;
                };
                let Some(index) = st.duerp.risks.iter().position(|r| r.id == id) else {
                    return;
                };
                let mut risk = st.duerp.risks[index].clone();
                let original = risk.clone();
                let mut delete = false;
                let units = st.duerp.units.clone();
                let score = model::duerp_risk_score(&risk);
                let (label, tone) = model::duerp_level(score, &self.reference.legal);
                let residual = model::duerp_residual(&risk);
                let (rlabel, rtone) = model::duerp_level(residual, &self.reference.legal);
                ui.horizontal(|ui| {
                    let (fg, bg) = tone_colors(tone);
                    let (r, _) = ui.allocate_exact_size(Vec2::new(46.0, 24.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                    ui.painter().text(r.center(), Align2::CENTER_CENTER, format!("{}", score.unwrap_or(0)), FontId::proportional(10.0), fg);
                    pill(ui, &label, tone);
                    pill(ui, &risk.status, Tone::Neutral);
                    if risk.c2p {
                        pill(ui, "C2P", Tone::Amber);
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Supprimer", Btn::Ghost).clicked() {
                            delete = true;
                        }
                        if button(ui, "Fiche prévention", Btn::Ghost).clicked() {
                            self.duerp_tab = 2;
                        }
                    });
                });
                ui.add_space(4.0);
                egui::ScrollArea::vertical().id_salt("duerp_detail_scroll").max_height(500.0).auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal(|ui| {
                        field_label(ui, "Unité de travail");
                        let uname = units.iter().find(|u| u.id == risk.unit_id).map(|u| u.name.clone()).unwrap_or_else(|| "Non renseignée".into());
                        egui::ComboBox::from_id_salt("duerp_unit_combo").selected_text(uname).width(200.0).show_ui(ui, |ui| {
                            for u in &units {
                                if ui.selectable_label(risk.unit_id == u.id, &u.name).clicked() {
                                    risk.unit_id = u.id;
                                }
                            }
                        });
                        field_label(ui, "Famille");
                        let mut family = risk.family.clone();
                        combo_string(ui, &mut family, &model::DUERP_FAMILIES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 250.0);
                        risk.family = family;
                    });
                    text_field(ui, "Titre du risque *", &mut risk.title, 640.0);
                    text_area(ui, "Situation de travail et exposition", &mut risk.situation, 2);
                    ui.horizontal(|ui| {
                        int_combo(ui, "Fréquence", &mut risk.frequency, 1, 5);
                        int_combo(ui, "Gravité", &mut risk.gravity, 1, 5);
                        field_label(ui, "Impact différencié");
                        let mut sex = risk.sex_impact.clone();
                        combo_string(ui, &mut sex, &model::DUERP_SEX_VALUES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 170.0);
                        risk.sex_impact = sex;
                    });
                    ui.add_space(4.0);
                    let cw = ui.available_width();
                    if cw > 180.0 && cw.is_finite() {
                        ui.columns(3, |cols| {
                            score_box(&mut cols[0], "Criticité F × G", &format!("{}", score.unwrap_or(0)), &label, tone);
                            score_box(&mut cols[1], "Après mesures", &format!("{}", residual.unwrap_or(0)), &rlabel, rtone);
                            score_box(&mut cols[2], "Statut", &risk.status, "du risque", Tone::Neutral);
                        });
                    } else {
                        ui.horizontal_wrapped(|ui| {
                            pill(ui, &format!("Criticité {} · {}", score.unwrap_or(0), label), tone);
                            pill(ui, &format!("Après mesures {} · {}", residual.unwrap_or(0), rlabel), rtone);
                        });
                    }
                    ui.add_space(4.0);
                    text_area(ui, "Mesures de prévention existantes", &mut risk.existing, 2);
                    text_area(ui, "Prévention et protection à mettre en place", &mut risk.prevention, 3);
                    ui.horizontal(|ui| {
                        int_combo(ui, "Fréquence résiduelle", &mut risk.residual_frequency, 1, 5);
                        int_combo(ui, "Gravité résiduelle", &mut risk.residual_gravity, 1, 5);
                    });
                    ui.horizontal(|ui| {
                        text_field(ui, "Responsable", &mut risk.owner, 220.0);
                        text_field(ui, "Échéance", &mut risk.deadline, 120.0);
                        field_label(ui, "Statut");
                        let mut status = risk.status.clone();
                        combo_string(ui, &mut status, &model::DUERP_RISK_STATUSES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 150.0);
                        risk.status = status;
                    });
                    ui.checkbox(&mut risk.c2p, "Exposition aux facteurs de risques professionnels (C2P)");
                });
                if risk != original {
                    let st = self.state_mut();
                    if let Some(r) = st.duerp.risks.iter_mut().find(|r| r.id == id) {
                        *r = risk;
                    }
                    self.mark_dirty();
                }
                if delete {
                    self.confirm = Some(Confirm {
                        title: "Supprimer ce risque professionnel ?".into(),
                        message: "Le risque et les mesures qui lui sont liées seront supprimés du DUERP.".into(),
                        action: ConfirmAction::DeleteDuerpRisk(id),
                    });
                }
                });
            });
        });
        if let Some(id) = clicked {
            self.selected_duerp = Some(id);
        }
        let _ = s;
    }

    fn duerp_prevention(&mut self, ui: &mut Ui, st: &crate::data::State, s: &model::DuerpSummary) {
        ui.horizontal(|ui| {
            pill(ui, &format!("{} action(s)", st.duerp.actions.len()), Tone::Violet);
            pill(ui, &format!("{} ouverte(s)", s.open_actions), Tone::Blue);
            if s.late_count > 0 {
                pill(ui, &format!("{} en retard", s.late_count), Tone::Rose);
            }
            pill(ui, &format!("{:.0} € estimés", s.budget_total), Tone::Neutral);
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Générer les actions manquantes", Btn::Soft(Tone::Green)).clicked() {
                    let created = model::duerp_ensure_actions(self.state_mut());
                    self.mark_dirty();
                    self.now_save();
                    self.toast(format!("{created} action(s) créée(s)"));
                }
                if button(ui, "+ Action", Btn::Primary).clicked() {
                    let risk_default = self
                        .selected_duerp
                        .or_else(|| self.state().duerp.risks.first().map(|r| r.id))
                        .unwrap_or(0);
                    let st = self.state_mut();
                    let id = st.duerp.next_action_id.max(1);
                    st.duerp.next_action_id = id + 1;
                    st.duerp.actions.push(crate::data::DuerpAction {
                        id,
                        risk_id: risk_default,
                        kind: "Prévention".into(),
                        status: "À faire".into(),
                        ..Default::default()
                    });
                    self.mark_dirty();
                }
            });
        });
        ui.add_space(6.0);
        if st.duerp.actions.is_empty() {
            glass_frame(18, 18, 190).show(ui, |ui| {
                empty_state(ui, "Aucune mesure de prévention", "Ajoutez une action ou générez-les depuis les risques qui décrivent déjà une prévention.");
            });
        }
        let mut actions = st.duerp.actions.clone();
        let original = actions.clone();
        let today = crate::date::today();
        let mut remove: Option<i64> = None;
        for action in actions.iter_mut() {
            let (check, tone) = duerp_action_check(action, today);
            let risk_name = st
                .duerp
                .risks
                .iter()
                .find(|r| r.id == action.risk_id)
                .map(|r| r.title.clone())
                .unwrap_or_else(|| "Risque non renseigné".into());
            ui.push_id(("duerp_action", action.id), |ui| {
                glass_frame(14, 14, 200).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal(|ui| {
                        pill(ui, &check, tone);
                        ui.label(RichText::new(truncate(&risk_name, 78)).size(10.2).color(muted()));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if button(ui, "Retirer", Btn::Ghost).clicked() {
                                remove = Some(action.id);
                            }
                            let mut status = action.status.clone();
                            combo_string(ui, &mut status, &model::DUERP_ACTION_STATUSES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 120.0);
                            action.status = status;
                        });
                    });
                    text_area(ui, "Mesure de prévention *", &mut action.measure, 2);
                    ui.horizontal(|ui| {
                        field_label(ui, "Type");
                        let mut kind = action.kind.clone();
                        combo_string(ui, &mut kind, &model::DUERP_ACTION_TYPES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 120.0);
                        action.kind = kind;
                        text_field(ui, "Responsable", &mut action.owner, 190.0);
                        text_field(ui, "Échéance", &mut action.deadline, 110.0);
                        text_field(ui, "Budget", &mut action.budget, 90.0);
                    });
                    ui.horizontal(|ui| {
                        text_field(ui, "Indicateur de résultat", &mut action.indicator, 270.0);
                        text_field(ui, "Conditions d'exécution", &mut action.conditions, 230.0);
                    });
                    text_field(ui, "Ressources", &mut action.resources, 500.0);
                });
            });
            ui.add_space(4.0);
        }
        if actions != original {
            self.state_mut().duerp.actions = actions;
            self.mark_dirty();
        }
        if let Some(id) = remove {
            self.state_mut().duerp.actions.retain(|a| a.id != id);
            self.mark_dirty();
        }
        ui.add_space(4.0);
        ui.label(RichText::new("Sous 50 salariés, les actions de prévention et de protection sont consignées dans le DUERP. À partir de 50, un programme annuel détaillé est requis.").size(9.0).color(faint()));
    }

    fn duerp_compliance(&mut self, ui: &mut Ui, st: &crate::data::State, s: &model::DuerpSummary) {
        glass_frame(14, 16, 200).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("Applicabilité").size(12.0).color(ink()));
                    ui.label(
                        RichText::new(format!(
                            "Effectif {} · CSE {} · programme annuel {} · conservation {} ans",
                            s.effectif,
                            if s.cse_required { "obligatoire" } else { "non obligatoire" },
                            if s.pap_required { "obligatoire" } else { "non obligatoire" },
                            self.reference.legal.retention_years
                        ))
                        .size(10.0)
                        .color(muted()),
                    );
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    pill(ui, &format!("{}/{} points documentés", s.compliance_done, s.compliance_count), if s.compliance >= 0.8 { Tone::Green } else { Tone::Amber });
                    if s.watch_count > 0 {
                        pill(ui, &format!("{} en veille", s.watch_count), Tone::Violet);
                    }
                });
            });
        });
        ui.add_space(6.0);

        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Preuves de conformité").size(14.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| progress_bar(ui, Some(s.compliance), mint(), 6.0));
                });
                ui.add_space(2.0);
                for item in &s.items {
                    let (label, tone) = check_info(item.status);
                    ui.horizontal_top(|ui| {
                        pill(ui, label, tone);
                        ui.vertical(|ui| {
                            ui.label(RichText::new(&item.label).size(10.0).color(ink()));
                            ui.label(RichText::new(&item.detail).size(8.8).color(muted()));
                            ui.label(RichText::new(&item.source).size(7.6).color(faint()));
                        });
                    });
                    ui.add_space(1.0);
                }
                });
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                ui.label(RichText::new("Participation, consultation, accès").size(14.0).color(ink()));
                ui.add_space(2.0);
                let mut participation = st.duerp.participation.clone();
                let p0 = participation.clone();
                ui.checkbox(&mut participation.workers_done, "Les travailleurs ont participé à l'élaboration");
                ui.horizontal(|ui| {
                    text_field(ui, "Date", &mut participation.workers_date, 100.0);
                    text_field(ui, "Méthode", &mut participation.workers_method, 230.0);
                });
                text_field(ui, "Personnes / unités associées", &mut participation.workers_people, 400.0);
                if participation != p0 {
                    self.state_mut().duerp.participation = participation;
                    self.mark_dirty();
                }
                ui.add_space(3.0);
                let mut cse = st.duerp.cse.clone();
                let c0 = cse.clone();
                ui.horizontal(|ui| {
                    ui.checkbox(&mut cse.exists, "CSE existant");
                    ui.checkbox(&mut cse.consulted, "Consulté");
                    text_field(ui, "Date", &mut cse.date, 100.0);
                });
                text_field(ui, "Remarques du CSE", &mut cse.notes, 400.0);
                if cse != c0 {
                    self.state_mut().duerp.cse = cse;
                    self.mark_dirty();
                }
                ui.add_space(3.0);
                let mut spst = st.duerp.spst.clone();
                let s0 = spst.clone();
                ui.horizontal(|ui| {
                    ui.checkbox(&mut spst.transmitted, "Transmis au SPST");
                    text_field(ui, "Date", &mut spst.date, 100.0);
                    text_field(ui, "Service", &mut spst.name, 190.0);
                });
                if spst != s0 {
                    self.state_mut().duerp.spst = spst;
                    self.mark_dirty();
                }
                ui.add_space(3.0);
                let mut access = st.duerp.access.clone();
                let a0 = access.clone();
                ui.horizontal(|ui| {
                    ui.checkbox(&mut access.poster, "Avis d'accès affiché");
                    ui.checkbox(&mut access.digital, "Copie numérique interne");
                });
                text_field(ui, "Lieu de consultation", &mut access.location, 400.0);
                if access != a0 {
                    self.state_mut().duerp.access = access;
                    self.mark_dirty();
                }
                ui.add_space(3.0);
                let mut c2p = st.duerp.c2p.clone();
                let c20 = c2p.clone();
                ui.horizontal(|ui| {
                    field_label(ui, "C2P — salariés exposés");
                    ui.add(egui::DragValue::new(&mut c2p.exposed).range(0..=10000));
                    text_field(ui, "Proportion", &mut c2p.proportion, 160.0);
                });
                if c2p != c20 {
                    self.state_mut().duerp.c2p = c2p;
                    self.mark_dirty();
                }
                let mut sex_method = st.duerp.sex_method.clone();
                field_label(ui, "Impact différencié selon le sexe — méthode");
                ui.add_sized([ui.available_width(), 46.0], egui::TextEdit::multiline(&mut sex_method));
                if sex_method != st.duerp.sex_method {
                    self.state_mut().duerp.sex_method = sex_method;
                    self.mark_dirty();
                }
                });
            });
        });
        ui.add_space(8.0);
        // Nine principles.
        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Les neuf principes généraux de prévention (L4121-2)").size(14.0).color(ink()));
            ui.add_space(2.0);
            let mut principles = st.duerp.principles.clone();
            let p0 = principles.clone();
            ui.columns(3, |cols| {
                for (i, principle) in principles.iter_mut().enumerate() {
                    let legal = self.reference.legal.principles.iter().find(|p| p.key == principle.key).cloned();
                    let ui = &mut cols[i % 3];
                    glass_frame_flat(10, 10, 150).show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.label(
                            RichText::new(format!(
                                "{} · {}",
                                legal.as_ref().map(|p| p.number.clone()).unwrap_or_default(),
                                legal.as_ref().map(|p| p.label.clone()).unwrap_or_default()
                            ))
                            .size(9.4)
                            .color(ink()),
                        );
                        if let Some(l) = &legal {
                            ui.label(RichText::new(&l.hint).size(8.0).color(muted()));
                        }
                        let mut status = principle.status.clone();
                        combo_string(ui, &mut status, &model::DUERP_PRINCIPLE_STATUSES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 140.0);
                        principle.status = status;
                        ui.add_sized([ui.available_width(), 22.0], egui::TextEdit::singleline(&mut principle.note).hint_text("Note"));
                    });
                    ui.add_space(3.0);
                }
            });
            if principles != p0 {
                self.state_mut().duerp.principles = principles;
                self.mark_dirty();
            }
        });
        ui.add_space(8.0);
        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Versions et dépôt").size(13.0).color(ink()));
                for v in &st.duerp.versions {
                    ui.horizontal(|ui| {
                        pill(ui, &v.label, Tone::Violet);
                        ui.label(RichText::new(format!("{} · {}", v.date, v.reason)).size(9.4).color(muted()));
                    });
                }
                if button(ui, "Enregistrer une version", Btn::Glass).clicked() {
                    let st = self.state_mut();
                    let label = format!("Version {}", st.duerp.versions.len() + 1);
                    st.duerp.versions.push(crate::data::Version {
                        label,
                        date: crate::date::today_fr(),
                        reason: "Enregistrement manuel".into(),
                        author: st.meta.etudiant.clone(),
                        file: String::new(),
                    });
                    self.mark_dirty();
                    self.now_save();
                    self.toast("Version enregistrée");
                }
                let mut deposit = st.duerp.deposit.clone();
                let d0 = deposit.clone();
                field_label(ui, "Dépôt numérique");
                let mut status = deposit.status.clone();
                combo_string(ui, &mut status, &model::DUERP_DEPOSIT_STATUSES.iter().map(|s| s.to_string()).collect::<Vec<_>>(), 180.0);
                deposit.status = status;
                ui.horizontal(|ui| {
                    text_field(ui, "Date", &mut deposit.date, 90.0);
                    text_field(ui, "Référence", &mut deposit.reference, 160.0);
                });
                if deposit != d0 {
                    self.state_mut().duerp.deposit = deposit;
                    self.mark_dirty();
                }
                ui.label(RichText::new("Le portail numérique est prévu par la loi ; l'application ne le présente pas comme ouvert et conserve une copie interne.").size(8.6).color(faint()));
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Sources et limites").size(13.0).color(ink()));
                egui::ScrollArea::vertical().max_height(180.0).show(ui, |ui| {
                    for source in &self.reference.legal.sources {
                        egui::CollapsingHeader::new(RichText::new(format!("{} — {}", source.article, source.label)).size(9.4).color(ink_soft()))
                            .id_salt(&source.id)
                            .show(ui, |ui| {
                                ui.label(RichText::new(&source.summary).size(8.8).color(muted()));
                            });
                    }
                });
                ui.add_space(4.0);
                ui.label(RichText::new(&self.reference.legal.disclaimer).size(8.6).color(faint()));
                ui.label(RichText::new(format!("Sources vérifiées le {}.", self.reference.legal.checked_on)).size(8.2).color(faint()));
            });
        });
    }
}

fn int_combo(ui: &mut Ui, label: &str, value: &mut i64, min: i64, max: i64) {
    ui.vertical(|ui| {
        field_label(ui, label);
        egui::ComboBox::from_id_salt(format!("int_{label}"))
            .selected_text(format!("{value}"))
            .width(70.0)
            .show_ui(ui, |ui| {
                for i in min..=max {
                    if ui.selectable_label(*value == i, format!("{i}")).clicked() {
                        *value = i;
                    }
                }
            });
    });
}

fn duerp_action_check(action: &crate::data::DuerpAction, today: crate::date::Date) -> (String, Tone) {
    if action.measure.trim().is_empty() {
        return ("À compléter".into(), Tone::Amber);
    }
    if action.status == "Réalisée" {
        return ("Réalisée".into(), Tone::Green);
    }
    if action.status == "Abandonnée" {
        return ("Abandonnée".into(), Tone::Neutral);
    }
    if let Some(due) = crate::date::parse_date(&action.deadline) {
        if due < today {
            return ("Échéance dépassée".into(), Tone::Rose);
        }
    }
    if action.status == "En cours" {
        return ("En cours".into(), Tone::Blue);
    }
    ("À faire".into(), Tone::Amber)
}

fn check_info(status: model::CheckStatus) -> (&'static str, Tone) {
    match status {
        model::CheckStatus::Done => ("Documenté", Tone::Green),
        model::CheckStatus::Todo => ("À compléter", Tone::Amber),
        model::CheckStatus::Na => ("Non applicable", Tone::Neutral),
        model::CheckStatus::Watch => ("En veille", Tone::Violet),
    }
}

fn score_box(ui: &mut Ui, label: &str, value: &str, sub: &str, tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    egui::Frame::new()
        .fill(bg)
        .corner_radius(CornerRadius::same(10))
        .inner_margin(egui::Margin::same(9))
        .show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new(label).size(8.2).color(muted()));
            ui.label(RichText::new(value).size(17.0).color(fg));
            ui.label(RichText::new(sub).size(8.2).color(fg));
        });
}

fn truncate(text: &str, n: usize) -> String {
    if text.chars().count() <= n {
        text.to_string()
    } else {
        let s: String = text.chars().take(n.saturating_sub(1)).collect();
        format!("{s}…")
    }
}
