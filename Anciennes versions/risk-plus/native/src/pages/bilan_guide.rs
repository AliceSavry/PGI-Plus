use eframe::egui::{
    self, Align, Align2, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{text_field, Btn, RiskApp};
use crate::data;
use crate::model::{self, pct, Page, Tone};
use crate::model::THEMES;
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_bilan(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Mon bilan",
            "Quatre rubriques pour conclure le diagnostic et préparer vos deux ou trois propositions prioritaires.",
            Page::Bilan,
        );
        let m = model::compute_metrics(
            self.state(),
            &self.reference.questions,
            &self.reference.statuses,
        );
        let mut bilan = self.state().bilan.clone();
        let original = bilan.clone();
        let mut meta = self.state().meta.clone();
        let original_meta = meta.clone();
        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Ce que dit le diagnostic").size(14.0).color(ink()));
                ui.label(RichText::new("Ces repères aident à écrire, ils ne remplacent pas votre jugement.").size(10.0).color(muted()));
                ui.add_space(6.0);
                for (label, value, tone) in [
                    ("Avancement", pct(m.progress), Tone::Violet),
                    ("Points satisfaits", pct(m.conformity), Tone::Green),
                    ("Questions documentées", format!("{} / {}", m.documented, m.planned), Tone::Blue),
                    ("Non-conformités", format!("{}", model::nc_total(&m)), Tone::Rose),
                    ("Risques prioritaires", format!("{}", m.priority_indices.len()), Tone::Peach),
                ] {
                    let (fg, bg) = tone_colors(tone);
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::new(170.0, 24.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), bg);
                        ui.painter().text(
                            r.left_center() + Vec2::new(8.0, 0.0),
                            Align2::LEFT_CENTER,
                            label,
                            FontId::proportional(9.5),
                            fg,
                        );
                        ui.label(RichText::new(value).size(12.0).color(ink_soft()));
                    });
                }
                ui.add_space(6.0);
                hline(ui);
                ui.add_space(6.0);
                ui.label(RichText::new("Points à examiner en priorité").size(11.0).color(ink_soft()));
                for st in m.themes.iter().filter(|t| t.planned > 0 && t.evaluated < t.planned) {
                    ui.horizontal(|ui| {
                        dot(ui, st.lecture_tone, 7.0);
                        ui.label(RichText::new(&st.theme).size(10.0).color(ink_soft()));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(&st.lecture).size(9.2).color(tone_colors(st.lecture_tone).0));
                        });
                    });
                }
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Identité du diagnostic").size(14.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        pill(ui, &format!("{} %", (bilan_filled(&bilan) as f64 / 4.0 * 100.0) as i64), Tone::Violet);
                    });
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    text_field(ui, "Entreprise", &mut meta.entreprise, 190.0);
                    text_field(ui, "Activité", &mut meta.activite, 170.0);
                });
                ui.horizontal(|ui| {
                    text_field(ui, "Étudiant / auteur", &mut meta.etudiant, 190.0);
                    text_field(ui, "Site", &mut meta.site, 150.0);
                });
                ui.horizontal(|ui| {
                    text_field(ui, "Date", &mut meta.date, 110.0);
                    ui.vertical(|ui| {
                        field_label(ui, "Effectif");
                        ui.add(egui::DragValue::new(&mut meta.effectif).range(0..=10000));
                    });
                    ui.vertical(|ui| {
                        field_label(ui, "Périmètre");
                        ui.label(
                            RichText::new(model::scope_summary(self.state()))
                                .size(10.0)
                                .color(muted()),
                        );
                    });
                });
            });
        });
        ui.add_space(10.0);

        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(RichText::new("Votre bilan").size(14.0).color(ink()));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    progress_bar(ui, Some(bilan_filled(&bilan) as f64 / 4.0), primary(), 6.0);
                });
            });
            ui.add_space(4.0);
            for (label, hint, value) in [
                (
                    "Ce qui fonctionne bien",
                    "Pratiques, preuves ou points conformes que vous avez réellement observés.",
                    &mut bilan.works,
                ),
                (
                    "Ce qui peut être amélioré",
                    "Écarts, non-conformités et marges de progrès, avec un exemple concret.",
                    &mut bilan.improve,
                ),
                (
                    "Ce qu'il me reste à vérifier",
                    "Questions non évaluées, informations manquantes ou personnes à interroger.",
                    &mut bilan.verify,
                ),
                (
                    "Mes deux ou trois propositions prioritaires",
                    "Actions réalistes, responsable et échéance : elles alimentent le plan d'actions.",
                    &mut bilan.proposals,
                ),
            ] {
                field_label(ui, label);
                let resp = ui.add_sized(
                    [ui.available_width(), 76.0],
                    egui::TextEdit::multiline(value).hint_text(hint),
                );
                let _ = resp;
                ui.add_space(6.0);
            }
        });

        ui.add_space(10.0);
        ui.horizontal(|ui| {
            if button(ui, "Ouvrir le plan d'actions", Btn::Soft(Tone::Green)).clicked() {
                self.page = Page::Actions;
            }
            if button(ui, "Préparer un document", Btn::Soft(Tone::Rose)).clicked() {
                self.page = Page::Documents;
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(
                    RichText::new("Votre diagnostic porte sur les questions et situations étudiées ; il ne vaut pas certification.")
                        .size(9.2)
                        .color(faint()),
                );
            });
        });

        if bilan != original {
            self.state_mut().bilan = bilan;
            self.mark_dirty();
        }
        if meta != original_meta {
            self.state_mut().meta = meta;
            self.mark_dirty();
        }
    }

    pub fn page_guide(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Guide & échelles",
            "Les cinq étapes du classeur, les échelles exactes et les raccourcis de l'application.",
            Page::Guide,
        );
        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Mode d'emploi").size(14.0).color(ink()));
                for (i, step) in crate::model::CONSIGNES_STEPS.iter().enumerate() {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::hover());
                        ui.painter().circle_filled(r.center(), 11.0, primary_soft());
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            format!("{}", i + 1),
                            FontId::proportional(10.0),
                            primary_dark(),
                        );
                        ui.add(
                            egui::Label::new(RichText::new(*step).size(10.2).color(ink_soft()))
                                .wrap(),
                        );
                    });
                    ui.add_space(3.0);
                }
                ui.add_space(4.0);
                hline(ui);
                ui.add_space(4.0);
                ui.label(RichText::new("Chercher une preuve").size(11.5).color(ink()));
                for tip in crate::model::EVIDENCE_TIPS {
                    ui.horizontal(|ui| {
                        dot(ui, Tone::Violet, 6.0);
                        ui.add(
                            egui::Label::new(RichText::new(tip).size(9.6).color(muted())).wrap(),
                        );
                    });
                }
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Échelles de cotation").size(14.0).color(ink()));
                ui.label(RichText::new("Copiées mot pour mot du classeur (Echèles de cotation).").size(9.8).color(muted()));
                ui.add_space(4.0);
                scale_block(ui, "Fréquence (F) · A5:C9", &self.reference.scales.frequencies, Tone::Blue);
                scale_block(ui, "Gravité globale (G) · A13:C17", &self.reference.scales.gravities, Tone::Amber);
            });
        });
        ui.add_space(10.0);
        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Dimensions de la gravité et maîtrise").size(14.0).color(ink()));
            ui.add_space(4.0);
            ui.columns(2, |cols| {
                scale_block(&mut cols[0], "Social · A24:C29", &self.reference.scales.social, Tone::Peach);
                scale_block(&mut cols[1], "Économique · A34:C39", &self.reference.scales.economic, Tone::Rose);
            });
            ui.add_space(4.0);
            ui.columns(2, |cols| {
                scale_block(&mut cols[0], "Environnemental · A52:C57", &self.reference.scales.environmental, Tone::Green);
                scale_block(&mut cols[1], "Maîtrise (M) · A60:C65", &self.reference.scales.control, Tone::Violet);
            });
        });
        ui.add_space(10.0);
        glass_frame(16, 16, 205).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Objectifs de l'activité 2.3 — feuille cachée Feuil8").size(14.0).color(ink()));
            ui.label(RichText::new("Le classeur les conserve hors de la vue principale ; ils cadrent la mission.").size(9.8).color(muted()));
            ui.add_space(4.0);
            for (num, label) in [
                ("T.2.3.1", "Identification des risques"),
                ("T.2.3.2", "Conduite d'une veille relative à la réglementation et à la certification"),
                ("T.2.3.3", "Identification des obligations légales"),
                ("T.2.3.4", "Analyse, évaluation des risques et alertes éventuelles des dirigeants de la PME"),
                ("T.2.3.5", "Proposition d'actions correctrices"),
                ("T.2.3.6", "Mise en œuvre, diffusion et suivi des actions validées"),
            ] {
                ui.horizontal(|ui| {
                    pill(ui, num, Tone::Violet);
                    ui.label(RichText::new(label).size(10.4).color(ink_soft()));
                });
            }
            ui.add_space(4.0);
            ui.label(RichText::new("Nature des risques — 'Nature des risques'!A1:A9").size(10.5).color(ink()));
            ui.horizontal_wrapped(|ui| {
                for c in &self.reference.scales.categories {
                    pill(ui, c, Tone::Peach);
                }
            });
        });
        ui.add_space(10.0);
        glass_frame(14, 14, 190).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.label(RichText::new("Traçabilité des règles").size(12.0).color(ink()));
            ui.label(
                RichText::new(
                    "Chaque règle vient d'une adresse du classeur : Synthèse!B6:B12 (indicateurs), Audit qualité!G7/N7 (documenté, évalué), Matrice des risques!J4/L4/O4 (gravité, criticité, priorité), Risques Prioritaires!L4/Q4/E5 (admissibilité, tri, plafond 12), Matrice de criticité!C29:E33 (bandes), Actions qualité!B7/G7 (constat, à vérifier). Le classeur n'a pas de code natif : l'application n'invente donc aucune fonction machine.",
                )
                .size(9.0)
                .color(muted()),
            );
        });
        ui.add_space(10.0);
        installer_reference(ui, self.workspace_bytes);
        ui.add_space(10.0);
        ui.columns(2, |cols| {
            glass_frame(16, 16, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Criticité et priorités").size(14.0).color(ink()));
                ui.add_space(2.0);
                for band in &self.reference.scales.bands {
                    ui.horizontal(|ui| {
                        pill(ui, &format!("{} – {}", band.min, band.max), Tone::Amber);
                        ui.label(RichText::new(&band.label).size(10.5).color(ink_soft()));
                    });
                }
                ui.add_space(4.0);
                ui.label(RichText::new(model::GRAVITY_RULE).size(9.5).color(muted()));
                ui.label(RichText::new(model::PRIORITY_RULE).size(9.5).color(muted()));
                ui.add_space(4.0);
                ui.label(RichText::new("Seuils financiers (exemple à adapter, A44:B48)").size(10.0).color(ink()));
                for (level, text) in &self.reference.scales.financial {
                    ui.horizontal(|ui| {
                        pill(ui, &format!("{level}"), Tone::Neutral);
                        ui.label(RichText::new(text).size(9.4).color(muted()));
                    });
                }
            });
            glass_frame(16, 16, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new("Raccourcis et références").size(14.0).color(ink()));
                ui.add_space(2.0);
                for (key, label) in [
                    ("Ctrl + S", "Enregistrer"),
                    ("Ctrl + F", "Rechercher"),
                    ("F1", "Ce guide"),
                    ("Échap", "Fermer un panneau"),
                    ("Tab", "Champ suivant"),
                ] {
                    ui.horizontal(|ui| {
                        pill(ui, key, Tone::Violet);
                        ui.label(RichText::new(label).size(10.5).color(ink_soft()));
                    });
                }
                ui.add_space(6.0);
                ui.label(RichText::new("Les cinq thèmes").size(10.5).color(ink()));
                for theme in THEMES {
                    ui.horizontal(|ui| {
                        dot(ui, theme_tone(theme), 7.0);
                        ui.label(RichText::new(theme).size(10.0).color(muted()));
                    });
                }
                ui.add_space(6.0);
                ui.label(RichText::new("Le classeur contient 125 questions, 10 405 formules et 10 feuilles. Risk Plus reprend leurs règles et garde une trace locale de vos réponses.").size(9.2).color(faint()));
                if button(ui, "Voir mon bilan", Btn::Ghost).clicked() {
                    self.page = Page::Bilan;
                }
            });
        });
    }
}

fn installer_reference(ui: &mut Ui, workspace_bytes: u64) {
    glass_frame(14, 14, 190).show(ui, |ui| {
        ui.set_width(ui.available_width());
        ui.label(
            RichText::new("Référence technique de l'installeur d'origine")
                .size(12.0)
                .color(ink()),
        );
        ui.label(
            RichText::new(
                "Valeurs relues dans le programme Projet Plus (Deep). Ce ne sont pas des formules du classeur : elles servent de contrôle, pas de règle métier.",
            )
            .size(9.0)
            .color(muted()),
        );
        ui.add_space(4.0);
        let cache = data::CACHE_POLICIES
            .iter()
            .map(|(name, value)| format!("{name}={value}"))
            .collect::<Vec<_>>()
            .join(" · ");
        let size = match data::kib_from_bytes(workspace_bytes) {
            Some(k) => format!("{k} Ko"),
            None => "moins de 1 Ko".to_string(),
        };
        for (addr, text) in [
            (
                "0x411c6d",
                format!(
                    "Taille estimée : (lo >> 10) | (hi << 22), omise sous 1 Ko, plafonnée à 0xFFFFFFFF — votre sauvegarde : {size}."
                ),
            ),
            (
                "0x409322",
                format!(
                    "{} variables intégrées (boucle < 0x41), dont LocalAppDataFolder ; installation par utilisateur.",
                    data::INSTALLER_VARIABLE_COUNT
                ),
            ),
            (
                "0x40fc13",
                format!(
                    "Paquet de 0x{:X} octets ; cache {cache} ; types 1=Exe, 2=Msi, 3=Msp, 4=Msu.",
                    data::INSTALLER_PACKAGE_STRIDE
                ),
            ),
            (
                "0x4159c4",
                format!(
                    "Modes d'exécution : {} … {} ; toute autre valeur donne Invalid.",
                    data::action_mode_label(0),
                    data::action_mode_label(8)
                ),
            ),
            (
                "0x411c6d",
                format!(
                    "Version au format du bundle : {} (moteur de référence {}).",
                    data::bundle_version(0x0003_0002, 0),
                    data::INSTALLER_ENGINE_VERSION
                ),
            ),
            (
                "0x411c6d",
                format!(
                    "Désinstallation : {} · {} (mode bouton) ; le suffixe /uninstall apporte son propre espace, d'où deux espaces.",
                    data::uninstall_string("Risk Plus.exe", 0),
                    data::uninstall_string("Risk Plus.exe", 2)
                ),
            ),
            (
                "0x411c6d",
                format!(
                    "Silencieuse : {} · modification : {}.",
                    data::quiet_uninstall_string("Risk Plus.exe"),
                    data::modify_path("Risk Plus.exe")
                ),
            ),
        ] {
            ui.horizontal_wrapped(|ui| {
                pill(ui, addr, Tone::Neutral);
                ui.label(RichText::new(text).size(9.0).color(muted()));
            });
        }
    });
}

fn bilan_filled(b: &crate::data::Bilan) -> usize {
    [
        !b.works.trim().is_empty(),
        !b.improve.trim().is_empty(),
        !b.verify.trim().is_empty(),
        !b.proposals.trim().is_empty(),
    ]
    .iter()
    .filter(|x| **x)
    .count()
}

fn scale_block(ui: &mut Ui, title: &str, rows: &[crate::data::ScaleRow], tone: Tone) {
    let (fg, bg) = tone_colors(tone);
    ui.add_space(4.0);
    ui.label(RichText::new(title).size(10.0).color(fg));
    ui.add_space(2.0);
    for row in rows {
        egui::Frame::new()
            .fill(rgba(255, 255, 255, 125))
            .corner_radius(CornerRadius::same(8))
            .inner_margin(egui::Margin::symmetric(8, 5))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::new(22.0, 20.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(6), bg);
                    ui.painter().text(
                        r.center(),
                        Align2::CENTER_CENTER,
                        format!("{}", row.level),
                        FontId::proportional(9.5),
                        fg,
                    );
                    ui.vertical(|ui| {
                        ui.label(RichText::new(&row.label).size(9.8).color(ink()));
                        ui.label(RichText::new(&row.definition).size(8.7).color(muted()));
                    });
                });
            });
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
