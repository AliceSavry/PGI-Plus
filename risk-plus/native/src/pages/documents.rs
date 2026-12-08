use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{combo_string, text_area, text_field, Btn, RiskApp};
use crate::model::{self, pct, DocKind, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_documents(&mut self, ui: &mut Ui) {
        let st = self.state().clone();
        let kind = self.doc_kind;
        let doc = match kind {
            DocKind::Rapport => st.rapport.clone(),
            DocKind::Note => st.note.clone(),
        };
        let original = doc.clone();
        let criteria = model::doc_criteria(kind, &doc, &st, &self.reference.questions);
        let done = criteria.iter().filter(|c| c.ok).count();
        let total = criteria.len();
        let mut doc = doc;

        self.page_header(
            ui,
            "Documents",
            "Deux livrables structurés, pré-remplis par le diagnostic et exportables en HTML imprimable (A4).",
            Page::Documents,
        );
        ui.horizontal(|ui| {
            for (k, label) in [
                (DocKind::Rapport, "Rapport d'étonnement"),
                (DocKind::Note, "Note d'opportunité"),
            ] {
                let active = self.doc_kind == k;
                if button(
                    ui,
                    label,
                    if active { Btn::Primary } else { Btn::Glass },
                )
                .clicked()
                {
                    self.doc_kind = k;
                }
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, &format!("{done}/{total} critères"), if done == total { Tone::Green } else { Tone::Amber });
                if button(ui, "Générer le HTML", Btn::Primary).clicked() {
                    let html = model::export_doc_html(
                        kind,
                        &doc,
                        &st,
                        &self.reference.questions,
                        &self.reference.statuses,
                    );
                    let mut target = std::path::PathBuf::from(&self.save_path);
                    target.pop();
                    target.push("documents");
                    let _ = std::fs::create_dir_all(&target);
                    let slug = model::doc_slug(&format!(
                        "{}-{}-{}",
                        if kind == DocKind::Rapport { "rapport-etonnement" } else { "note-opportunite" },
                        if st.meta.entreprise.is_empty() { "diagnostic" } else { &st.meta.entreprise },
                        crate::date::today_fr()
                    ));
                    let path = target.join(format!("{slug}.html"));
                    match std::fs::write(&path, &html) {
                        Ok(()) => {
                            doc.generated_html = path.display().to_string();
                            self.toast(format!("Document généré : {}", path.display()));
                        }
                        Err(e) => self.toast(format!("Écriture impossible : {e}")),
                    }
                }
                if button(ui, "Pré-remplir", Btn::Glass).clicked() {
                    prefill(kind, &mut doc, &st, &self.reference.questions, &self.reference.statuses);
                    self.toast("Champs pré-remplis depuis le diagnostic");
                }
            });
        });
        ui.add_space(8.0);

        // Completeness strip.
        glass_frame(12, 14, 185).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Complétude").size(11.0).color(ink()));
                progress_bar(ui, Some(done as f64 / total.max(1) as f64), if done == total { mint() } else { amber() }, 6.0);
                ui.label(RichText::new(format!("{done}/{total}")).size(10.0).color(muted()));
            });
            ui.horizontal_wrapped(|ui| {
                for c in &criteria {
                    let tone = if c.ok { Tone::Green } else { Tone::Neutral };
                    let (fg, bg) = tone_colors(tone);
                    let (r, _) = ui.allocate_exact_size(Vec2::new(c.label.chars().count() as f32 * 5.2 + 24.0, 20.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                    ui.painter().text(
                        r.left_center() + Vec2::new(8.0, 0.0),
                        Align2::LEFT_CENTER,
                        format!("{} {}", if c.ok { "✓" } else { "○" }, c.label),
                        FontId::proportional(8.8),
                        if c.ok { fg } else { muted() },
                    );
                }
            });
        });
        ui.add_space(8.0);

        ui.horizontal_top(|ui| {
            glass_frame(16, 16, 210).show(ui, |ui| {
                ui.set_width(660.0);
                ui.vertical(|ui| {
                egui::ScrollArea::vertical()
                    .id_salt("doc_form_scroll")
                    .max_height(640.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        identification(ui, &mut doc);
                        ui.add_space(4.0);
                        match kind {
                            DocKind::Rapport => rapport_form(ui, &mut doc),
                            DocKind::Note => note_form(ui, &mut doc, &self.reference.scales.categories.clone()),
                        }
                    });
                });
            });
            ui.add_space(8.0);
            glass_frame(16, 16, 215).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Aperçu A4").size(13.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        pill(ui, &format!("~{} mots", model::doc_word_count(&doc, kind)), Tone::Neutral);
                    });
                });
                ui.add_space(4.0);
                egui::ScrollArea::vertical()
                    .id_salt("doc_preview_scroll")
                    .max_height(600.0)
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        egui::Frame::new()
                            .fill(rgba(255, 255, 255, 245))
                            .stroke(egui::Stroke::new(1.0, border()))
                            .corner_radius(CornerRadius::same(4))
                            .inner_margin(egui::Margin::same(18))
                            .show(ui, |ui| {
                                ui.set_width(ui.available_width());
                                preview(ui, kind, &doc, &st);
                            });
                    });
                });
            });
        });

        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if !doc.generated_html.is_empty() {
                glass_frame_flat(8, 8, 150).show(ui, |ui| {
                    ui.label(
                        RichText::new(format!("Dernier fichier : {}", doc.generated_html))
                            .size(9.0)
                            .color(muted()),
                    );
                });
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new("Le HTML s'ouvre dans un navigateur et s'imprime en PDF (Ctrl+P). L'application ne prétend pas certifier le document.").size(9.0).color(faint()));
            });
        });

        if doc != original {
            match kind {
                DocKind::Rapport => self.state_mut().rapport = doc,
                DocKind::Note => self.state_mut().note = doc,
            }
            self.mark_dirty();
        }
    }
}

fn identification(ui: &mut Ui, doc: &mut crate::data::Doc) {
    ui.label(RichText::new("Identification").size(12.5).color(ink()));
    ui.horizontal(|ui| {
        text_field(ui, "Émetteur", &mut doc.emitter, 190.0);
        text_field(ui, "Destinataire", &mut doc.recipient, 190.0);
        text_field(ui, "Date", &mut doc.date, 100.0);
    });
    text_field(ui, "Objet", &mut doc.object, 620.0);
    ui.horizontal(|ui| {
        text_field(ui, "Lieu", &mut doc.place, 190.0);
        text_field(ui, "Période d'observation", &mut doc.period, 190.0);
    });
    text_area(ui, "Entourage / personnes rencontrées", &mut doc.entourage, 2);
}

fn rapport_form(ui: &mut Ui, doc: &mut crate::data::Doc) {
    ui.add_space(4.0);
    text_area(ui, "Introduction et environnement", &mut doc.intro, 3);
    text_area(ui, "Points positifs observés", &mut doc.positives, 3);
    text_area(ui, "Points d'étonnement", &mut doc.surprises, 3);
    ui.add_space(4.0);
    glass_frame_flat(12, 12, 160).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.horizontal(|ui| {
            ui.label(RichText::new("Méthode F.A.I.T.").size(12.0).color(ink()));
            field_label(ui, "Nature");
            combo_string(ui, &mut doc.risk_kind, &["Risque".into(), "Qualité".into()], 100.0);
        });
        text_area(ui, "F — Fait observé", &mut doc.fait, 2);
        text_area(ui, "A — Analyse", &mut doc.analyse, 2);
        text_area(ui, "I — Impact", &mut doc.impact, 2);
        text_area(ui, "T — Tendance", &mut doc.tendance, 2);
    });
    ui.add_space(4.0);
    text_area(ui, "Conclusion et ouverture", &mut doc.conclusion, 3);
    text_area(ui, "Relecture (orthographe, ton)", &mut doc.advice, 2);
}

fn note_form(ui: &mut Ui, doc: &mut crate::data::Doc, _categories: &[String]) {
    ui.add_space(4.0);
    text_area(ui, "Constat et priorité — les faits et chiffres", &mut doc.constat, 3);
    text_area(ui, "Priorité retenue", &mut doc.priority, 2);
    ui.add_space(4.0);
    ui.label(RichText::new("Enjeux").size(12.0).color(ink()));
    for (label, value) in doc.stakes.iter_mut() {
        field_label(ui, label);
        ui.add_sized([ui.available_width(), 40.0], egui::TextEdit::multiline(value));
    }
    ui.add_space(4.0);
    ui.label(RichText::new("Causes").size(12.0).color(ink()));
    let mut remove = None;
    for (i, cause) in doc.causes.iter_mut().enumerate() {
        ui.horizontal(|ui| {
            ui.label(RichText::new(format!("{}", i + 1)).size(9.5).color(muted()));
            ui.add_sized([ui.available_width() - 70.0, 24.0], egui::TextEdit::singleline(cause));
            if button(ui, "Retirer", Btn::Ghost).clicked() {
                remove = Some(i);
            }
        });
    }
    if let Some(i) = remove {
        doc.causes.remove(i);
    }
    if button(ui, "+ Cause", Btn::Soft(Tone::Blue)).clicked() {
        doc.causes.push(String::new());
    }
    ui.add_space(4.0);
    text_area(ui, "Conséquences de l'inaction", &mut doc.inaction, 3);
    ui.add_space(4.0);
    ui.label(RichText::new("Préconisations").size(12.0).color(ink()));
    let mut remove_p = None;
    for (i, p) in doc.preconisations.iter_mut().enumerate() {
        glass_frame_flat(8, 8, 150).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new(format!("Action {}", i + 1)).size(9.5).color(primary_dark()));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Retirer", Btn::Ghost).clicked() {
                        remove_p = Some(i);
                    }
                });
            });
            text_area(ui, "Action", &mut p.action, 1);
            text_area(ui, "Cause(s)", &mut p.cause, 1);
            text_area(ui, "Bénéfices", &mut p.benefit, 1);
            text_area(ui, "Contraintes", &mut p.constraint, 1);
            text_area(ui, "Coût / délai", &mut p.cost, 1);
        });
        ui.add_space(2.0);
    }
    if let Some(i) = remove_p {
        doc.preconisations.remove(i);
    }
    if button(ui, "+ Préconisation", Btn::Soft(Tone::Green)).clicked() {
        doc.preconisations.push(crate::data::Preconisation::default());
    }
    ui.add_space(4.0);
    text_area(ui, "Recommandation argumentée", &mut doc.advice, 3);
    ui.horizontal(|ui| {
        field_label(ui, "Arbitrage");
        combo_string(
            ui,
            &mut doc.arbitrage,
            &["GO".into(), "À modifier".into(), "Pas de suite".into()],
            140.0,
        );
    });
}

pub fn prefill(
    kind: DocKind,
    doc: &mut crate::data::Doc,
    st: &crate::data::State,
    questions: &[crate::data::Question],
    statuses: &[String],
) {
    let m = model::compute_metrics(st, questions, statuses);
    doc.emitter = st.meta.etudiant.clone();
    doc.recipient = st.meta.site.clone();
    doc.date = crate::date::today_fr();
    doc.place = st.meta.site.clone();
    if st.meta.entreprise.is_empty() {
        doc.object = if kind == DocKind::Rapport {
            "Rapport d'étonnement — diagnostic qualité".into()
        } else {
            "Note d'opportunité — diagnostic qualité".into()
        };
    } else {
        doc.object = format!(
            "{} — {}",
            if kind == DocKind::Rapport { "Rapport d'étonnement" } else { "Note d'opportunité" },
            st.meta.entreprise
        );
    }
    doc.period = format!("Diagnostic {}", st.meta.date);
    let nc: Vec<String> = questions
        .iter()
        .enumerate()
        .filter(|(i, _)| {
            st.audit
                .get(*i)
                .map(|e| e.status == "NC majeure" || e.status == "NC mineure")
                .unwrap_or(false)
        })
        .map(|(_, q)| format!("{} — {}", q.code, model::question_body(&q.question)))
        .collect();
    let summary = format!(
        "Avancement du diagnostic : {} ; points satisfaits : {} ; non-conformités : {}.",
        pct(m.progress),
        pct(m.conformity),
        model::nc_total(&m)
    );
    let priorities = model::priority_indices(st);
    let first_risk = priorities.first().map(|i| &st.risks[*i]);
    match kind {
        DocKind::Rapport => {
            if doc.intro.trim().is_empty() {
                doc.intro = format!(
                    "Le diagnostic a porté sur {} questions du périmètre, dans {} thèmes. Il s'inscrit dans une démarche d'analyse initiale des risques et de la qualité de la PME. {}",
                    m.planned,
                    m.themes.len(),
                    summary
                );
            }
            if doc.positives.trim().is_empty() {
                doc.positives = format!(
                    "Les points conformes et les améliorations déjà engagées représentent {} des points évalués. L'entreprise dispose donc de pratiques à capitaliser.",
                    pct(m.conformity)
                );
            }
            if doc.surprises.trim().is_empty() {
                doc.surprises = if nc.is_empty() {
                    "Aucune non-conformité n'a été cotée sur le périmètre étudié ; les points restant à évaluer sont listés dans le diagnostic.".into()
                } else {
                    format!("Les non-conformités relevées sont : {}.", nc.join(" ; "))
                };
            }
            if doc.fait.trim().is_empty() {
                doc.fait = nc
                    .first()
                    .cloned()
                    .unwrap_or_else(|| "Observation à préciser sur le terrain.".into());
            }
            if doc.analyse.trim().is_empty() {
                doc.analyse = "À relier aux causes organisationnelles, aux moyens disponibles et aux pratiques observées.".into();
            }
            if doc.impact.trim().is_empty() {
                doc.impact = "Impact à qualifier sur la qualité du service, les personnes et les ressources.".into();
            }
            if doc.tendance.trim().is_empty() {
                doc.tendance = "À confirmer par une seconde observation ou un indicateur de suivi.".into();
            }
            if doc.conclusion.trim().is_empty() {
                doc.conclusion = "Le diagnostic fournit une base de travail. Les priorités retenues sont à confirmer avec la direction et à traduire en actions datées.".into();
            }
        }
        DocKind::Note => {
            doc.constat = format!(
                "Le diagnostic relève {} non-conformité(s) et {} risque(s) au registre. {}",
                model::nc_total(&m),
                m.risks_total,
                summary
            );
            if let Some(r) = first_risk {
                let level = model::risk_level(model::risk_criticality(r));
                doc.priority = format!(
                    "{} — criticité {} ({}), maîtrise {}, priorité {}.",
                    r.title,
                    model::risk_criticality(r).unwrap_or(0),
                    level.label,
                    r.control,
                    pct(model::risk_priority(r))
                );
            } else {
                doc.priority = "Priorité à définir à partir du registre des risques.".into();
            }
            if doc.inaction.trim().is_empty() {
                doc.inaction = "Sans action, les écarts identifiés se répètent, les non-conformités reviennent et la maîtrise du risque reste insuffisante.".into();
            }
            if doc.causes.iter().all(|c| c.trim().is_empty()) {
                let mut causes = Vec::new();
                for q in nc.iter().take(3) {
                    causes.push(format!("Non-conformité constatée : {q}"));
                }
                if causes.is_empty() {
                    causes.push("Cause à documenter avec l'équipe.".into());
                }
                if causes.len() < 2 {
                    causes.push("Organisation ou moyens à préciser.".into());
                }
                doc.causes = causes;
            }
        }
    }
}

fn preview(ui: &mut Ui, kind: DocKind, doc: &crate::data::Doc, st: &crate::data::State) {
    ui.label(RichText::new(&doc.title).size(20.0).color(ink()));
    ui.label(
        RichText::new(format!(
            "{} · {} → {}",
            doc.date, doc.emitter, doc.recipient
        ))
        .size(8.8)
        .color(muted()),
    );
    if !doc.object.trim().is_empty() {
        ui.label(RichText::new(format!("Objet : {}", doc.object)).size(9.2).color(ink_soft()));
    }
    ui.add_space(6.0);
    let heading = |ui: &mut Ui, t: &str| {
        ui.add_space(4.0);
        ui.label(RichText::new(t).size(10.5).color(primary_dark()));
    };
    let para = |ui: &mut Ui, t: &str| {
        if !t.trim().is_empty() {
            ui.label(RichText::new(t).size(8.8).color(ink_soft()));
        }
    };
    match kind {
        DocKind::Rapport => {
            heading(ui, "Introduction et environnement");
            para(ui, &doc.intro);
            heading(ui, "Points positifs");
            para(ui, &doc.positives);
            heading(ui, "Points d'étonnement");
            para(ui, &doc.surprises);
            heading(ui, &format!("F.A.I.T. — {}", doc.risk_kind));
            para(ui, &format!("Fait : {}", doc.fait));
            para(ui, &format!("Analyse : {}", doc.analyse));
            para(ui, &format!("Impact : {}", doc.impact));
            para(ui, &format!("Tendance : {}", doc.tendance));
            heading(ui, "Conclusion et ouverture");
            para(ui, &doc.conclusion);
        }
        DocKind::Note => {
            heading(ui, "Constat et priorité");
            para(ui, &doc.constat);
            para(ui, &doc.priority);
            heading(ui, "Enjeux");
            for (label, value) in &doc.stakes {
                if !value.trim().is_empty() {
                    para(ui, &format!("{label} — {value}"));
                }
            }
            heading(ui, "Causes");
            for c in &doc.causes {
                if !c.trim().is_empty() {
                    para(ui, &format!("• {c}"));
                }
            }
            heading(ui, "Conséquences de l'inaction");
            para(ui, &doc.inaction);
            heading(ui, "Préconisations");
            for p in &doc.preconisations {
                if !p.action.trim().is_empty() {
                    para(ui, &format!("• {} — coût/délai : {}", p.action, p.cost));
                }
            }
            heading(ui, "Recommandation");
            para(ui, &doc.advice);
            heading(ui, "Arbitrage");
            para(ui, &doc.arbitrage);
        }
    }
    ui.add_space(8.0);
    ui.label(
        RichText::new(format!("{} · généré par Risk Plus", st.meta.entreprise))
            .size(7.8)
            .color(faint()),
    );
}
