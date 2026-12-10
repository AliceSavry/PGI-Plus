use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{text_field, Btn, Confirm, ConfirmAction, RiskApp};
use crate::data::Dossier;
use crate::model::{self, pct, Page, Tone};
use crate::theme::*;
use crate::widgets::*;

enum DossierAction {
    Select(String),
    NewDiagnostic(usize),
    Duplicate(usize),
    Delete(String),
    Archive(String, bool),
}

impl RiskApp {
    pub fn page_dossiers(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Dossiers & entités",
            "Une entreprise peut avoir plusieurs diagnostics datés. Chaque dossier garde ses réponses, ses risques, ses actions et son DUERP.",
            Page::Dossiers,
        );
        let active = self.dossier().clone();
        let active_idx = model::active_index(&self.ws);
        let mut action: Option<DossierAction> = None;
        let mut search = self.search.clone();
        let _ = &mut search;

        ui.horizontal(|ui| {
            if button(ui, "Nouveau dossier", Btn::Primary).clicked() {
                self.dossier_form = Some(crate::app::DossierForm {
                    name: String::new(),
                    kind: "entreprise".into(),
                    site: String::new(),
                    sector: String::new(),
                    effectif: 0,
                    owner: String::new(),
                });
            }
            if button(ui, "Nouveau diagnostic daté", Btn::Glass).clicked() {
                self.open_diagnostic_form();
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let active_count = self.ws.dossiers.iter().filter(|d| !d.archived).count();
                pill(ui, &format!("{} dossier(s) actifs", active_count), Tone::Violet);
                pill(ui, &format!("{} entité(s)", model::entity_groups(&self.ws).len()), Tone::Blue);
            });
        });
        ui.add_space(8.0);

        // Make the "no export needed" promise explicit: every dossier lives
        // in the same autosaved workspace.
        glass_frame_flat(10, 10, 170).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal_wrapped(|ui| {
                ui.label(
                    RichText::new("Bascule instantanée")
                        .size(9.8)
                        .color(primary_dark())
                        .strong(),
                );
                ui.label(
                    RichText::new(
                        "Tous les dossiers restent dans la même sauvegarde automatique : en choisir un autre ne demande aucun export et ne ferme rien. Le sélecteur du bandeau supérieur reste disponible depuis tous les écrans.",
                    )
                    .size(9.3)
                    .color(muted()),
                );
            });
        });
        ui.add_space(8.0);

        // Active dossier summary + comparison.
        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                monogram(ui, Page::Dossiers, 42.0, true);
                ui.vertical(|ui| {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(&active.name).size(17.0).color(ink()));
                        pill(ui, active.kind_label(), Tone::Peach);
                        if active.sample {
                            pill(ui, "Démo", Tone::Neutral);
                        }
                        if active.archived {
                            pill(ui, "Archivé", Tone::Neutral);
                        }
                        pill(ui, &active.diagnostic_label, Tone::Violet);
                    });
                    let addr = [active.site.clone(), active.sector.clone()]
                        .into_iter()
                        .filter(|s| !s.trim().is_empty())
                        .collect::<Vec<_>>()
                        .join(" · ");
                    ui.label(
                        RichText::new(if addr.is_empty() {
                            "Renseignez le site et le secteur dans Mon bilan.".to_string()
                        } else {
                            addr
                        })
                        .size(10.2)
                        .color(muted()),
                    );
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Archiver", Btn::Glass).clicked() {
                        action = Some(DossierAction::Archive(active.id.clone(), !active.archived));
                    }
                    if button(ui, "Dupliquer", Btn::Glass).clicked() {
                        action = Some(DossierAction::Duplicate(active_idx));
                    }
                    if self.ws.dossiers.len() > 1 && button(ui, "Supprimer", Btn::Ghost).clicked() {
                        self.confirm = Some(Confirm {
                            title: "Supprimer ce dossier ?".into(),
                            message: format!("Le dossier « {} » et son diagnostic seront supprimés. Les autres dossiers restent intacts.", active.name),
                            action: ConfirmAction::DeleteDossier(active.id.clone()),
                        });
                    }
                });
            });
            ui.add_space(6.0);
            let m = model::compute_metrics(
                &active.state,
                &self.reference.questions,
                &self.reference.statuses,
            );
            ui.horizontal(|ui| {
                mini_stat(ui, "Avancement", &pct(m.progress), Tone::Violet);
                mini_stat(ui, "Évaluées", &format!("{} / {}", m.evaluated, m.planned), Tone::Blue);
                mini_stat(ui, "Risques", &format!("{}", m.risks_total), Tone::Peach);
                mini_stat(ui, "Prioritaires", &format!("{}", m.priority_indices.len()), Tone::Rose);
                mini_stat(ui, "DUERP", &format!("{} risques", active.state.duerp.risks.len()), Tone::Green);
                mini_stat(ui, "Objectifs", &format!("{}", active.state.objectives.len()), Tone::Violet);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Ouvrir le tableau de bord", Btn::Primary).clicked() {
                        self.page = Page::Dashboard;
                    }
                });
            });
            if let Some(delta) = model::diagnostic_delta(
                &self.ws,
                &active,
                &self.reference.questions,
                &self.reference.statuses,
            ) {
                ui.add_space(4.0);
                glass_frame_flat(10, 10, 150).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal_wrapped(|ui| {
                        ui.label(RichText::new(format!("Comparaison avec « {} »", delta.previous_label)).size(9.6).color(muted()));
                        let items = [
                            ("Avancement", delta.progress.map(|v| format!("{:+.1} pts", v * 100.0))),
                            ("Évaluées", Some(format!("{:+}", delta.evaluated))),
                            ("Risques", Some(format!("{:+}", delta.risks))),
                            ("Actions", Some(format!("{:+}", delta.actions))),
                            ("Objectifs", Some(format!("{:+}", delta.objectives))),
                        ];
                        for (label, value) in items {
                            if let Some(v) = value {
                                pill(ui, &format!("{label} {v}"), Tone::Blue);
                            }
                        }
                    });
                });
            }
        });
        ui.add_space(8.0);

        // Entity groups.
        let groups = model::entity_groups(&self.ws);
        let active_entity = active.entity_id.clone();
        let mut new_diag_source: Option<usize> = None;
        for group in &groups {
            let first = &self.ws.dossiers[group.diags[0]];
            let is_active_group = first.entity_id == active_entity;
            glass_frame(14, 14, if is_active_group { 205 } else { 175 }).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
                    let (fg, bg) = tone_colors(if group.kind == "formation" { Tone::Amber } else { Tone::Peach });
                    ui.painter().rect_filled(r, CornerRadius::same(9), bg);
                    ui.painter().text(
                        r.center(),
                        Align2::CENTER_CENTER,
                        group.name.chars().next().unwrap_or('D').to_uppercase().to_string(),
                        FontId::proportional(12.0),
                        fg,
                    );
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&group.name).size(13.0).color(ink()));
                            pill(ui, first.kind_label(), Tone::Peach);
                            if group.diags.len() > 1 {
                                pill(ui, &format!("{} diagnostics", group.diags.len()), Tone::Violet);
                            }
                        });
                        let sub = [first.site.clone(), first.sector.clone(), format!("{} salarié(s)", first.effectif)]
                            .into_iter()
                            .filter(|s| !s.trim().is_empty() && s != "0 salarié(s)")
                            .collect::<Vec<_>>()
                            .join(" · ");
                        if !sub.is_empty() {
                            ui.label(RichText::new(sub).size(9.4).color(muted()));
                        }
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if button(ui, "+ Diagnostic daté", Btn::Ghost).clicked() {
                            new_diag_source = Some(group.diags[0]);
                        }
                    });
                });
                ui.add_space(4.0);
                ui.horizontal_wrapped(|ui| {
                    for idx in &group.diags {
                        let d = &self.ws.dossiers[*idx];
                        let selected = d.id == self.ws.active;
                        let label = format!("{} · {}", d.diagnostic_label, d.diagnostic_date);
                        let resp = button(ui, &label, if selected { Btn::Primary } else { Btn::Glass });
                        if resp.clicked() {
                            action = Some(DossierAction::Select(d.id.clone()));
                        }
                    }
                });
            });
            ui.add_space(6.0);
        }

        if let Some(src) = new_diag_source {
            let label = format!("Diagnostic {}", crate::date::today().y);
            self.diagnostic_form = Some(crate::app::DiagnosticForm {
                source: src,
                label,
                date_text: crate::date::format_iso(crate::date::today()),
                copy_risks: true,
                copy_actions: true,
            });
        }

        // Metadata for the active dossier.
        ui.add_space(4.0);
        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Identité du dossier actif").size(14.0).color(ink()));
            ui.label(RichText::new("Ces informations servent aux documents et au DUERP (effectif, CSE, programme annuel).").size(9.8).color(muted()));
            ui.add_space(4.0);
            let mut d = self.ws.dossiers[active_idx].clone();
            let original = d.clone();
            ui.horizontal(|ui| {
                text_field(ui, "Nom", &mut d.name, 230.0);
                text_field(ui, "Client", &mut d.client, 200.0);
                text_field(ui, "Entité", &mut d.entity, 160.0);
            });
            ui.horizontal(|ui| {
                text_field(ui, "Site", &mut d.site, 160.0);
                text_field(ui, "Secteur", &mut d.sector, 190.0);
                text_field(ui, "Responsable", &mut d.owner, 180.0);
                ui.vertical(|ui| {
                    field_label(ui, "Effectif");
                    ui.add(egui::DragValue::new(&mut d.effectif).range(0..=10000));
                });
            });
            ui.horizontal(|ui| {
                text_field(ui, "Code dossier", &mut d.code, 130.0);
                text_field(ui, "Libellé du diagnostic", &mut d.diagnostic_label, 190.0);
                text_field(ui, "Date (AAAA-MM-JJ)", &mut d.diagnostic_date, 130.0);
            });
            // Keep the identity live so switching dossier never loses a field
            // typed just before. The autosave in the main loop persists it.
            let identity_changed = d.name != original.name
                || d.client != original.client
                || d.entity != original.entity
                || d.site != original.site
                || d.sector != original.sector
                || d.owner != original.owner
                || d.effectif != original.effectif
                || d.code != original.code
                || d.diagnostic_label != original.diagnostic_label
                || d.diagnostic_date != original.diagnostic_date;
            if identity_changed {
                sync_identity(&mut d);
                self.ws.dossiers[active_idx] = d.clone();
                self.mark_dirty();
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if button(ui, "Enregistrer maintenant", Btn::Primary).clicked() {
                    sync_identity(&mut d);
                    self.ws.dossiers[active_idx] = d.clone();
                    self.mark_dirty();
                    self.now_save();
                    self.toast("Dossier enregistré");
                }
                if button(ui, "Voir la fiche de suivi", Btn::Glass).clicked() {
                    self.page = Page::Objectives;
                }
                ui.label(RichText::new(format!("Créé le {} · mis à jour le {}", original.created, original.updated)).size(9.0).color(faint()));
            });
        });

        ui.add_space(8.0);
        // Entity history table.
        let entity_id = active.entity_id.clone();
        if !entity_id.is_empty() {
            let trend = model::entity_quality_trend(
                &self.ws,
                &entity_id,
                &self.reference.questions,
                &self.reference.statuses,
            );
            glass_frame(16, 16, 200).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Historique de l'entité").size(13.5).color(ink()));
                ui.label(RichText::new("Avancement du diagnostic, du plus ancien au plus récent.").size(9.8).color(muted()));
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    for (label, value) in &trend {
                        ui.vertical(|ui| {
                            let h = 70.0;
                            let (rect, _) = ui.allocate_exact_size(Vec2::new(110.0, h), Sense::hover());
                            let v = value.unwrap_or(0.0) as f32;
                            let bar = egui::Rect::from_min_size(
                                egui::pos2(rect.center().x - 14.0, rect.bottom() - 16.0 - (h - 24.0) * v),
                                Vec2::new(28.0, (h - 24.0) * v),
                            );
                            ui.painter().rect_filled(bar, CornerRadius::same(6), primary());
                            ui.painter().text(
                                egui::pos2(rect.center().x, rect.top() + 4.0),
                                Align2::CENTER_TOP,
                                pct(*value),
                                FontId::proportional(9.5),
                                primary_dark(),
                            );
                            ui.painter().text(
                                egui::pos2(rect.center().x, rect.bottom() - 2.0),
                                Align2::CENTER_BOTTOM,
                                truncate(label, 16),
                                FontId::proportional(8.2),
                                muted(),
                            );
                        });
                    }
                });
            });
        }

        // Apply deferred actions.
        match action {
            Some(DossierAction::Select(id)) => {
                self.select_dossier(&id);
                self.now_save();
            }
            Some(DossierAction::Archive(id, archived)) => {
                if let Some(d) = self.ws.dossiers.iter_mut().find(|d| d.id == id) {
                    d.archived = archived;
                }
                self.mark_dirty();
                self.now_save();
                self.toast(if archived { "Dossier archivé" } else { "Dossier restauré" });
            }
            Some(DossierAction::Duplicate(idx)) => {
                let mut copy = self.ws.dossiers[idx].clone();
                copy.id = format!("dos-{}", crate::data::js_random_id());
                copy.name = format!("{} (copie)", copy.name);
                copy.diagnostic_label = format!("{} · copie", copy.diagnostic_label);
                copy.created = crate::date::today_fr();
                copy.updated = copy.created.clone();
                copy.previous_id = Some(self.ws.dossiers[idx].id.clone());
                copy.sample = false;
                copy.archived = false;
                self.ws.active = copy.id.clone();
                self.ws.dossiers.push(copy);
                self.mark_dirty();
                self.now_save();
                self.toast("Dossier dupliqué");
            }
            Some(DossierAction::NewDiagnostic(src)) => {
                let label = format!("Diagnostic {}", crate::date::today().y);
                self.diagnostic_form = Some(crate::app::DiagnosticForm {
                    source: src,
                    label,
                    date_text: crate::date::format_iso(crate::date::today()),
                    copy_risks: true,
                    copy_actions: true,
                });
            }
            Some(DossierAction::Delete(_)) | None => {}
        }
    }
}

fn mini_stat(ui: &mut Ui, label: &str, value: &str, tone: Tone) {
    let (fg, _bg) = tone_colors(tone);
    ui.vertical(|ui| {
        ui.label(RichText::new(label).size(8.4).color(muted()));
        ui.label(RichText::new(value).size(12.5).color(fg));
    });
    ui.add_space(8.0);
}

fn sync_identity(d: &mut Dossier) {
    d.updated = crate::date::today_fr();
    d.entity_name = d.name.clone();
    d.state.meta.entreprise = d.name.clone();
    d.state.meta.client = d.client.clone();
    d.state.meta.site = d.site.clone();
    d.state.meta.activite = d.sector.clone();
    d.state.meta.etudiant = d.owner.clone();
    d.state.meta.effectif = d.effectif;
}

fn truncate(text: &str, n: usize) -> String {
    if text.chars().count() <= n {
        text.to_string()
    } else {
        let s: String = text.chars().take(n.saturating_sub(1)).collect();
        format!("{s}…")
    }
}
