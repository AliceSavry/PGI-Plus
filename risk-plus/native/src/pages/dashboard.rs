use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Layout, RichText, Sense, Stroke, Ui, Vec2,
};

use crate::app::{Btn, RiskApp};
use crate::theme;
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_dashboard(&mut self, ui: &mut Ui) {
        let st = self.state().clone();
        let m = model::compute_metrics(&st, &self.reference.questions, &self.reference.statuses);
        let dsum = model::compute_duerp(&st, &self.reference.legal);
        let osum = model::compute_objectives(&st);
        let qi = model::quality_index(&st, &self.reference.questions, &self.reference.statuses);
        let priorities = m.priority_indices.clone();
        let deadlines = model::all_deadlines(&st);
        let owner = if st.meta.etudiant.trim().is_empty() {
            "votre diagnostic".to_string()
        } else {
            st.meta.etudiant.clone()
        };

        ui.add_space(8.0);
        ui.horizontal(|ui| {
            monogram(ui, Page::Dashboard, 42.0, true);
            ui.add_space(2.0);
            ui.vertical(|ui| {
                ui.label(RichText::new("Tableau de bord").size(25.0).color(ink()));
                ui.label(
                    RichText::new(format!(
                        "Bonjour {owner} — qualité, risques et DUERP en un coup d'œil"
                    ))
                    .size(11.8)
                    .color(muted()),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Continuer le diagnostic", Btn::Primary).clicked() {
                    self.page = Page::Audit;
                }
                if button(ui, "Exporter", Btn::Glass).clicked() {
                    self.export_quality_report();
                }
                if button(ui, "Périmètre", Btn::Glass).clicked() {
                    self.page = Page::Audit;
                }
            });
        });
        ui.add_space(12.0);

        // KPI row.
        ui.columns(4, |cols| {
            stat_card_glyph(
                &mut cols[0],
                "↑",
                "Avancement global",
                &pct(m.progress),
                &format!("{} questions évaluées sur {}", m.evaluated, m.planned),
                Tone::Blue,
            );
            stat_card_glyph(
                &mut cols[1],
                "OK",
                "Points satisfaits",
                &pct(m.conformity),
                &format!("{} conformes · {} améliorations", m.conform, m.improvement),
                Tone::Green,
            );
            stat_card_glyph(
                &mut cols[2],
                "!",
                "Non-conformités",
                &format!("{}", model::nc_total(&m)),
                &format!("{} majeures · {} mineures", m.nc_major, m.nc_minor),
                Tone::Rose,
            );
            stat_card_glyph(
                &mut cols[3],
                "▲",
                "Risques prioritaires",
                &format!("{}", priorities.len()),
                &format!(
                    "{} critiques · {} majeurs",
                    m.risks_critique, m.risks_majeur
                ),
                Tone::Peach,
            );
        });

        ui.add_space(10.0);

        // DUERP + documents strip.
        ui.columns(2, |cols| {
            glass_frame(16, 16, 200).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    monogram(ui, Page::Duerp, 38.0, true);
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("DUERP — Document unique").size(14.5).color(ink()));
                            let (label, tone) = if dsum.high_count > 0 {
                                ("Priorité haute", Tone::Rose)
                            } else if !dsum.rows.is_empty() {
                                ("À jour", Tone::Green)
                            } else {
                                ("À compléter", Tone::Amber)
                            };
                            pill(ui, label, tone);
                        });
                        ui.label(
                            RichText::new(format!(
                                "{} unité(s) de travail · {} risque(s) · dernière mise à jour {}",
                                st.duerp.units.len(),
                                dsum.rows.len(),
                                if st.duerp.last_update.is_empty() {
                                    "non renseignée".to_string()
                                } else {
                                    st.duerp.last_update.clone()
                                }
                            ))
                            .size(10.5)
                            .color(muted()),
                        );
                    });
                });
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    kpi_mini(ui, "CRITICITÉ ÉLEVÉE", &format!("{}", dsum.high_count), Tone::Rose);
                    kpi_mini(ui, "CONFORMITÉ", &pct(Some(dsum.compliance)), Tone::Green);
                    kpi_mini(
                        ui,
                        "ACTIONS",
                        &format!("{}/{}", dsum.done_actions, st.duerp.actions.len()),
                        Tone::Blue,
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Ouvrir le DUERP", Btn::Soft(Tone::Green)).clicked() {
                            self.page = Page::Duerp;
                        }
                    });
                });
            });
            glass_frame(16, 16, 200).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    monogram(ui, Page::Documents, 38.0, true);
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Documents internes — Risques / Qualité").size(14.5).color(ink()));
                        ui.label(
                            RichText::new(
                                "Rapport d'étonnement et note d'opportunité, pré-remplis par le diagnostic.",
                            )
                            .size(10.5)
                            .color(muted()),
                        );
                    });
                });
                ui.add_space(8.0);
                let (rd, rt) = model::doc_completeness(
                    model::DocKind::Rapport,
                    &st.rapport,
                    &st,
                    &self.reference.questions,
                );
                let (nd, nt) = model::doc_completeness(
                    model::DocKind::Note,
                    &st.note,
                    &st,
                    &self.reference.questions,
                );
                ui.horizontal(|ui| {
                    doc_mini(ui, "Rapport d'étonnement", rd, rt, Tone::Violet);
                    doc_mini(ui, "Note d'opportunité", nd, nt, Tone::Rose);
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if button(ui, "Ouvrir les documents", Btn::Soft(Tone::Rose)).clicked() {
                        self.page = Page::Documents;
                    }
                    if button(ui, "Objectifs SMART", Btn::Ghost).clicked() {
                        self.page = Page::Objectives;
                    }
                });
            });
        });

        ui.add_space(10.0);

        // Quality index + theme table.
        ui.columns(2, |cols| {
            glass_frame(16, 16, 200).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Indice qualité").size(14.5).color(ink()));
                        ui.label(RichText::new("Quatre signaux, repondérés quand une donnée manque.").size(10.2).color(muted()));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(pct(Some(qi.index))).size(24.0).color(primary_dark()));
                    });
                });
                ui.add_space(6.0);
                for comp in &qi.components {
                    let tone = match comp.label.as_str() {
                        "Avancement du diagnostic" => Tone::Violet,
                        "Conformité des points évalués" => Tone::Green,
                        "Avancement des objectifs SMART" => Tone::Blue,
                        _ => Tone::Peach,
                    };
                    bar_row(
                        ui,
                        &comp.label,
                        comp.value,
                        tone,
                        &format!("{} %", (comp.weight * 100.0) as i64),
                    );
                }
                ui.add_space(4.0);
                ui.label(
                    RichText::new(format!(
                        "Objectifs : {} actifs · {} en retard · {} à risque",
                        osum.active, osum.late, osum.risk
                    ))
                    .size(9.8)
                    .color(muted()),
                );
            });
            glass_frame(16, 16, 200).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Avancement par thème").size(14.5).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Ouvrir le diagnostic", Btn::Ghost).clicked() {
                            self.page = Page::Audit;
                        }
                    });
                });
                ui.label(RichText::new("Les 25 questions communes sont comptées une seule fois.").size(10.2).color(muted()));
                ui.add_space(6.0);
                for t in &m.themes {
                    ui.horizontal(|ui| {
                        let (fg, bg) = tone_colors(t.lecture_tone);
                        ui.allocate_ui_with_layout(
                            Vec2::new(118.0, 20.0),
                            Layout::left_to_right(Align::Center),
                            |ui| {
                                ui.painter().circle_filled(ui.cursor().min + Vec2::new(5.0, 8.0), 3.2, fg);
                                ui.add_space(12.0);
                                ui.label(RichText::new(&t.theme).size(11.3).color(ink_soft()));
                            },
                        );
                        let (r, _) = ui.allocate_exact_size(Vec2::new(96.0, 20.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(9), bg);
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            &t.lecture,
                            FontId::proportional(9.0),
                            fg,
                        );
                        let w = ui.available_width();
                        ui.allocate_ui_with_layout(
                            Vec2::new((w - 52.0).max(40.0), 20.0),
                            Layout::left_to_right(Align::Center),
                            |ui| progress_bar(ui, t.progress, fg, 6.0),
                        );
                        ui.label(RichText::new(pct(t.progress)).size(10.0).color(fg));
                    });
                }
            });
        });

        ui.add_space(10.0);

        // Status donut + priorities.
        ui.columns(2, |cols| {
            glass_frame(16, 16, 200).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Répartition des statuts").size(14.5).color(ink()));
                ui.label(RichText::new("Sur les questions du périmètre choisi.").size(10.2).color(muted()));
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    let segs = vec![
                        (m.conform as f64, mint()),
                        (m.improvement as f64, sky()),
                        (m.nc_minor as f64, amber()),
                        (m.nc_major as f64, rose()),
                        (m.planned as f64
                            - (m.conform + m.improvement + m.nc_minor + m.nc_major + m.na) as f64,
                         theme::rgb(0xD8D5E4)),
                        (m.na as f64, violet()),
                    ];
                    donut(ui, 132.0, &segs, &pct(m.progress));
                    ui.add_space(14.0);
                    ui.vertical(|ui| {
                        for (label, count, tone) in [
                            ("Conforme", m.conform, Tone::Green),
                            ("Amélioration", m.improvement, Tone::Blue),
                            ("NC mineure", m.nc_minor, Tone::Amber),
                            ("NC majeure", m.nc_major, Tone::Rose),
                            (
                                "Non évalué",
                                m.planned
                                    - (m.conform + m.improvement + m.nc_minor + m.nc_major + m.na),
                                Tone::Neutral,
                            ),
                            ("Non applicable", m.na, Tone::Violet),
                        ] {
                            ui.horizontal(|ui| {
                                dot(ui, tone, 7.0);
                                ui.label(RichText::new(label).size(10.5).color(ink_soft()));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    ui.label(RichText::new(format!("{count}")).size(10.5).color(muted()));
                                });
                            });
                        }
                    });
                });
                ui.add_space(4.0);
                ui.label(
                    RichText::new("Un statut alimente la synthèse dès la saisie ; un constat est requis pour documenter la réponse.")
                        .size(9.2)
                        .color(faint()),
                );
            });
            glass_frame(16, 16, 200).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Risques prioritaires").size(14.5).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Tout voir", Btn::Ghost).clicked() {
                            self.page = Page::Priority;
                        }
                    });
                });
                ui.label(RichText::new("Maîtrise croissante, puis gravité décroissante.").size(10.2).color(muted()));
                ui.add_space(6.0);
                if priorities.is_empty() {
                    empty_state(ui, "Aucun risque prioritaire", "Complétez au moins un risque admissible.");
                }
                for (rank, idx) in priorities.iter().take(5).enumerate() {
                    let r = &st.risks[*idx];
                    let level = model::risk_level(model::risk_criticality(r));
                    let (fg, _bg) = tone_colors(level.tone);
                    let (rect, resp) = ui.allocate_exact_size(
                        Vec2::new(ui.available_width(), 38.0),
                        Sense::click(),
                    );
                    if resp.hovered() {
                        ui.painter().rect_filled(rect, CornerRadius::same(9), rgba(255, 255, 255, 130));
                    }
                    ui.painter().rect_filled(
                        egui::Rect::from_min_size(rect.min + Vec2::new(4.0, 7.0), Vec2::new(32.0, 24.0)),
                        CornerRadius::same(7),
                        violet_soft(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.left() + 20.0, rect.center().y),
                        Align2::CENTER_CENTER,
                        model::risk_ref(rank + 1),
                        FontId::proportional(9.5),
                        primary_dark(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.left() + 44.0, rect.center().y - 5.0),
                        Align2::LEFT_CENTER,
                        if r.title.is_empty() { "(sans titre)" } else { &r.title },
                        FontId::proportional(11.2),
                        ink(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.left() + 44.0, rect.center().y + 10.0),
                        Align2::LEFT_CENTER,
                        format!(
                            "{} · F{} · G{} · C{} · M{}",
                            r.category,
                            r.frequency,
                            model::risk_gravity(r).unwrap_or(0),
                            model::risk_criticality(r).unwrap_or(0),
                            r.control
                        ),
                        FontId::proportional(9.0),
                        muted(),
                    );
                    ui.painter().text(
                        egui::pos2(rect.right() - 8.0, rect.center().y),
                        Align2::RIGHT_CENTER,
                        pct(model::risk_priority(r)),
                        FontId::proportional(10.5),
                        fg,
                    );
                    if resp.clicked() {
                        self.selected_risk = Some(r.id);
                        self.page = Page::Risks;
                    }
                }
            });
        });

        ui.add_space(10.0);

        // Deadlines + bilan shortcut.
        ui.columns(2, |cols| {
            glass_frame(16, 16, 200).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Échéances proches").size(14.5).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new("120 jours · 30 jours de retard tolérés").size(9.5).color(faint()));
                    });
                });
                ui.add_space(4.0);
                if deadlines.is_empty() {
                    empty_state(ui, "Aucune échéance proche", "Les actions, objectifs et mesures DUERP datés apparaîtront ici.");
                }
                for (d, label, tone, kind) in deadlines.iter().take(5) {
                    ui.horizontal(|ui| {
                        let (fg, bg) = tone_colors(*tone);
                        let (r, _) = ui.allocate_exact_size(Vec2::new(74.0, 22.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), bg);
                        ui.painter().text(r.center(), Align2::CENTER_CENTER, d, FontId::proportional(9.4), fg);
                        ui.vertical(|ui| {
                            ui.label(RichText::new(if label.is_empty() { "(sans libellé)" } else { label }).size(10.8).color(ink_soft()));
                            ui.label(RichText::new(kind).size(8.8).color(faint()));
                        });
                    });
                }
            });
            glass_frame(16, 16, 200).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Mon bilan").size(14.5).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "Compléter", Btn::Ghost).clicked() {
                            self.page = Page::Bilan;
                        }
                    });
                });
                let filled = [
                    !st.bilan.works.trim().is_empty(),
                    !st.bilan.improve.trim().is_empty(),
                    !st.bilan.verify.trim().is_empty(),
                    !st.bilan.proposals.trim().is_empty(),
                ]
                .iter()
                .filter(|x| **x)
                .count();
                ui.label(
                    RichText::new(format!("{filled}/4 rubriques renseignées"))
                        .size(11.0)
                        .color(ink_soft()),
                );
                progress_bar(ui, Some(filled as f64 / 4.0), primary(), 6.0);
                ui.add_space(6.0);
                for (label, value) in [
                    ("Ce qui fonctionne bien", &st.bilan.works),
                    ("Ce qui peut être amélioré", &st.bilan.improve),
                    ("Ce qu'il me reste à vérifier", &st.bilan.verify),
                    ("Mes propositions prioritaires", &st.bilan.proposals),
                ] {
                    ui.horizontal(|ui| {
                        dot(ui, if value.trim().is_empty() { Tone::Neutral } else { Tone::Green }, 7.0);
                        ui.label(RichText::new(label).size(10.4).color(ink_soft()));
                    });
                }
            });
        });

        ui.add_space(10.0);
        glass_frame(16, 16, 200).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Points par référentiel").size(14.5).color(ink()));
                ui.label(RichText::new("Lecture du classeur : (améliorations + conformes) / questions évaluées.").size(9.8).color(muted()));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Voir le guide", Btn::Ghost).clicked() {
                        self.page = Page::Guide;
                    }
                });
            });
            ui.add_space(4.0);
            ui.columns(4, |cols| {
                for (i, f) in m.frameworks.iter().enumerate() {
                    let ui = &mut cols[i];
                    let tone = [Tone::Blue, Tone::Green, Tone::Amber, Tone::Violet][i];
                    let (fg, bg) = tone_colors(tone);
                    egui::Frame::new()
                        .fill(bg.gamma_multiply(0.75))
                        .corner_radius(CornerRadius::same(10))
                        .inner_margin(egui::Margin::same(10))
                        .show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(RichText::new(&f.scope).size(10.5).color(fg));
                            ui.label(RichText::new(pct(f.points)).size(19.0).color(fg));
                            progress_bar(ui, f.points, fg, 5.0);
                            ui.add_space(2.0);
                            ui.label(
                                RichText::new(format!(
                                    "{} prévues · {} évaluées",
                                    f.planned, f.evaluated
                                ))
                                .size(8.4)
                                .color(muted()),
                            );
                        });
                }
            });
        });
    }
}

fn kpi_mini(ui: &mut Ui, label: &str, value: &str, tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    glass_frame_flat(8, 9, 150).show(ui, |ui| {
        ui.vertical(|ui| {
            ui.label(RichText::new(label).size(7.8).color(muted()));
            ui.label(RichText::new(value).size(14.0).color(fg));
        });
        ui.painter().rect_filled(egui::Rect::from_min_size(ui.min_rect().left_bottom(), Vec2::new(12.0, 2.0)), 1, bg);
    });
}

fn doc_mini(ui: &mut Ui, label: &str, done: usize, total: usize, tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    glass_frame_flat(8, 9, 150).show(ui, |ui| {
        ui.set_width(150.0);
        ui.label(RichText::new(label).size(9.8).color(ink_soft()));
        ui.horizontal(|ui| {
            ui.label(RichText::new(format!("{done}/{total}")).size(11.0).color(fg));
            progress_bar(ui, Some(done as f64 / total.max(1) as f64), fg, 4.0);
        });
        let _ = bg;
    });
}

fn donut(ui: &mut Ui, size: f32, segments: &[(f64, Color32)], center: &str) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    let c = rect.center();
    let radius = size * 0.37;
    let thickness = size * 0.115;
    let total: f64 = segments.iter().map(|(v, _)| *v).sum();
    ui.painter()
        .circle_stroke(c, radius, Stroke::new(thickness, rgba(236, 233, 244, 255)));
    if total <= 0.0 {
        return;
    }
    let mut angle = -std::f64::consts::FRAC_PI_2;
    for (value, color) in segments {
        if *value <= 0.0 {
            continue;
        }
        let sweep = (*value / total) * std::f64::consts::TAU;
        let steps = (sweep * 40.0).max(3.0) as usize;
        let mut pts = Vec::with_capacity(steps + 1);
        for i in 0..=steps {
            let a = angle + sweep * (i as f64 / steps as f64);
            pts.push(egui::pos2(
                c.x + (radius as f64 * a.cos()) as f32,
                c.y + (radius as f64 * a.sin()) as f32,
            ));
        }
        ui.painter()
            .add(egui::Shape::line(pts, Stroke::new(thickness, *color)));
        angle += sweep;
    }
    ui.painter().text(
        c,
        Align2::CENTER_CENTER,
        center,
        FontId::proportional(18.0),
        ink(),
    );
    ui.painter().text(
        c + Vec2::new(0.0, 16.0),
        Align2::CENTER_CENTER,
        "avancement",
        FontId::proportional(8.5),
        muted(),
    );
}
