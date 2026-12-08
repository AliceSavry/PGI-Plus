//! The PGI Plus screen: suite overview, module links, shared-folder contract
//! and the objects Risk Plus publishes to the other modules.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Layout, RichText, Sense, Ui, Vec2,
};

use crate::app::{text_field, Btn, PgiSetupForm, RiskApp};
use crate::ecosystem::{self, ModuleDef};
use crate::model::{Page, Tone};
use crate::theme::*;
use crate::widgets::*;

impl RiskApp {
    pub fn page_ecosystem(&mut self, ui: &mut Ui) {
        self.page_header(
            ui,
            "Espace PGI Plus",
            "Un dossier, sept métiers, un référentiel partagé",
            Page::Ecosystem,
        );

        let connected = ecosystem::connected_count(&self.pgi);
        let c = ecosystem::counts(&self.ws, &self.reference);
        let published = self.pgi.publish.len();

        // Toolbar -----------------------------------------------------------
        ui.horizontal(|ui| {
            if button(ui, "Publier le dossier", Btn::Primary).clicked() {
                self.publish_pgi();
            }
            if button(ui, "Relire le partage", Btn::Glass).clicked() {
                self.reload_pgi();
            }
            if button(ui, "Dossier partagé…", Btn::Ghost).clicked() {
                self.pgi_shared_form = Some(self.pgi.shared_dir.clone());
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                pill(ui, ecosystem::SCHEMA, Tone::Violet);
                ui.add_space(4.0);
                let (status, tone) = if connected > 1 {
                    (format!("{connected} modules actifs"), Tone::Green)
                } else {
                    ("Risk Plus est le premier module".to_string(), Tone::Amber)
                };
                pill(ui, &status, tone);
            });
        });
        ui.add_space(10.0);

        // Hero --------------------------------------------------------------
        egui::Frame::new()
            .fill(primary_dark())
            .corner_radius(CornerRadius::same(16))
            .inner_margin(egui::Margin::symmetric(22, 18))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (mark, _) = ui.allocate_exact_size(Vec2::new(58.0, 58.0), Sense::hover());
                    ui.painter().rect_filled(mark, CornerRadius::same(14), rgba(255, 255, 255, 22));
                    for (i, c) in [primary(), rgb(0x5B8DEF), rgb(0x4CBFA4), rgb(0xC7A2F5)]
                        .iter()
                        .enumerate()
                    {
                        let x = mark.left() + 15.0 + (i as f32 % 2.0) * 16.0;
                        let y = mark.top() + 15.0 + (i as f32 / 2.0) * 16.0;
                        ui.painter().rect_filled(
                            egui::Rect::from_min_size(egui::pos2(x, y), Vec2::splat(11.0)),
                            CornerRadius::same(3),
                            *c,
                        );
                    }
                    ui.add_space(12.0);
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new("PGI Plus").size(25.0).color(Color32::WHITE));
                            let (r, _) = ui.allocate_exact_size(Vec2::new(112.0, 20.0), Sense::hover());
                            ui.painter().rect_filled(
                                r,
                                CornerRadius::same(10),
                                rgba(255, 255, 255, 24),
                            );
                            ui.painter().text(
                                r.center(),
                                Align2::CENTER_CENTER,
                                "ESPACE PARTAGÉ",
                                FontId::proportional(8.4),
                                rgb(0xFFD3A6),
                            );
                        });
                        let org = if self.dossier().entity_name.trim().is_empty() {
                            self.state().meta.entreprise.clone()
                        } else {
                            self.dossier().entity_name.clone()
                        };
                        let heading = if org.trim().is_empty() || org == self.dossier().name {
                            format!("{} · {}", self.dossier().name, self.dossier().diagnostic_label)
                        } else {
                            format!("{} · {}", self.dossier().name, org)
                        };
                        ui.label(
                            RichText::new(heading)
                                .size(11.2)
                                .color(rgb(0xC9D8E8)),
                        );
                        ui.label(
                            RichText::new(
                                "Compta Plus, Gestion Plus, Projet Plus, Risk Plus, RH Plus, Learning Plus et GED&ON Plus travaillent sur le même dossier."
                            )
                            .size(9.8)
                            .color(rgb(0x9FB4C9)),
                        );
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        hero_stat(ui, "Reçus", &format!("{}", self.pgi_imported.len()), "modules");
                        hero_stat(ui, "Partagés", &format!("{}", published), "familles");
                        hero_stat(
                            ui,
                            "Connectés",
                            &format!("{connected}/7"),
                            "modules",
                        );
                    });
                });
                ui.add_space(12.0);
                let (line, _) = ui.allocate_exact_size(
                    Vec2::new(ui.available_width(), 1.0),
                    Sense::hover(),
                );
                ui.painter()
                    .rect_filled(line, 0, rgba(255, 255, 255, 30));
                ui.add_space(8.0);
                ui.horizontal(|ui| {
                    ui.label(
                        RichText::new(format!(
                            "Dossier partagé : {}",
                            ecosystem::expanded(&self.pgi.shared_dir).display()
                        ))
                        .size(9.4)
                        .color(rgb(0xC9D8E8)),
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let last = self
                            .pgi
                            .journal
                            .first()
                            .map(|e| e.at.clone())
                            .unwrap_or_else(|| "aucune publication".to_string());
                        ui.label(
                            RichText::new(format!("Dernier échange · {last}"))
                                .size(9.2)
                                .color(rgb(0x9FB4C9)),
                        );
                    });
                });
            });

        ui.add_space(12.0);

        // Module cards ------------------------------------------------------
        ui.horizontal(|ui| {
            section_title(
                ui,
                "Les modules de la suite",
                Some("Chaque module garde ses données ; le dossier partagé transporte l'identité et les objets utiles."),
            );
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if button(ui, "Copier le contrat d'échange", Btn::Ghost).clicked() {
                    let contract = ecosystem::contract_lines()
                        .iter()
                        .map(|(k, v)| format!("{k} : {v}"))
                        .collect::<Vec<_>>()
                        .join("\n");
                    let text = format!(
                        "{}\n\nUn fichier JSON par module dans le dossier « {} ».\nRisk Plus publie {} et lit pgi_plus_*.json.\nLancement d'un module : --pgi-dossier <id> --pgi-shared <dossier>.",
                        contract,
                        ecosystem::SHARED_FOLDER,
                        ecosystem::RISK_FILE
                    );
                    ui.ctx().copy_text(text);
                    self.toast("Contrat PGI Plus copié dans le presse-papiers");
                }
            });
        });
        ui.add_space(7.0);
        let all_modules = ecosystem::MODULES;
        let cards: Vec<&ModuleDef> = all_modules.iter().collect();
        for chunk in cards.chunks(4) {
            ui.columns(chunk.len(), |cols| {
                for (i, def) in chunk.iter().enumerate() {
                    self.module_card(&mut cols[i], def, &c);
                }
            });
            ui.add_space(6.0);
        }
        ui.add_space(4.0);

        // Share / receive ---------------------------------------------------
        ui.columns(2, |cols| {
            glass_frame(16, 17, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    monogram(ui, Page::Ecosystem, 36.0, true);
                    ui.vertical(|ui| {
                        ui.label(
                            RichText::new("Ce que Risk Plus partage").size(14.0).color(ink()),
                        );
                        ui.label(
                            RichText::new(
                                "Cochez ce que les autres modules pourront lire. Le fichier reste local.",
                            )
                            .size(9.8)
                            .color(muted()),
                        );
                    });
                });
                ui.add_space(8.0);
                for key in ecosystem::OBJECT_KEYS {
                    let mut on = self.pgi.publishes(key);
                    let mut changed = false;
                    ui.horizontal(|ui| {
                        let (fg, bg) = tone_colors(ecosystem::object_tone(key));
                        let (r, _) = ui.allocate_exact_size(Vec2::new(26.0, 26.0), Sense::hover());
                        ui.painter().rect_filled(r, CornerRadius::same(7), bg);
                        ui.painter().text(
                            r.center(),
                            Align2::CENTER_CENTER,
                            ecosystem::object_monogram(key),
                            FontId::proportional(8.4),
                            fg,
                        );
                        ui.vertical(|ui| {
                            ui.label(
                                RichText::new(ecosystem::object_label(key))
                                    .size(11.2)
                                    .color(ink_soft()),
                            );
                            ui.label(
                                RichText::new(object_count_text(&c, key))
                                    .size(9.0)
                                    .color(muted()),
                            );
                        });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            let label = if on { "Publié" } else { "Masqué" };
                            let tone = if on {
                                ecosystem::object_tone(key)
                            } else {
                                Tone::Neutral
                            };
                            if toggle_chip(ui, label, &mut on, tone).clicked() {
                                changed = true;
                            }
                        });
                    });
                    if changed {
                        self.pgi.toggle(key);
                        self.save_pgi();
                    }
                    ui.add_space(2.0);
                }
                ui.add_space(4.0);
                hline(ui);
                ui.add_space(5.0);
                let mut auto = self.pgi.auto_publish;
                if ui
                    .checkbox(
                        &mut auto,
                        RichText::new("Publier après chaque sauvegarde")
                            .size(10.0)
                            .color(muted()),
                    )
                    .changed()
                {
                    self.pgi.auto_publish = auto;
                    self.save_pgi();
                }
                ui.horizontal(|ui| {
                    if button(ui, "Publier maintenant", Btn::Primary).clicked() {
                        self.publish_pgi();
                    }
                    ui.label(
                        RichText::new(format!(
                            "{} objet(s) dans {}",
                            c.risks + c.actions + c.objectives + c.duerp_risks,
                            ecosystem::RISK_FILE
                        ))
                        .size(8.8)
                        .color(faint()),
                    );
                });
            });

            glass_frame(16, 17, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(36.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(9), mint_soft());
                    ui.painter().text(
                        r.center(),
                        Align2::CENTER_CENTER,
                        "↙",
                        FontId::proportional(16.0),
                        rgb(0x1B7A65),
                    );
                    ui.vertical(|ui| {
                        ui.label(
                            RichText::new("Ce que les autres modules partagent")
                                .size(14.0)
                                .color(ink()),
                        );
                        ui.label(
                            RichText::new(
                                "Compta, Projet, RH, Learning ou GED&ON déposent leur fiche dans le même dossier.",
                            )
                            .size(9.8)
                            .color(muted()),
                        );
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        pill(
                            ui,
                            &format!("{} reçu(s)", self.pgi_imported.len()),
                            if self.pgi_imported.is_empty() {
                                Tone::Neutral
                            } else {
                                Tone::Green
                            },
                        );
                    });
                });
                ui.add_space(8.0);
                if self.pgi_imported.is_empty() {
                    ui.label(
                        RichText::new("Aucun fichier d'un autre module pour l'instant.")
                            .size(11.0)
                            .color(ink_soft()),
                    );
                    ui.label(
                        RichText::new(format!(
                            "Déposez pgi_plus_projet.json, pgi_plus_rh.json… dans {}.",
                            ecosystem::expanded(&self.pgi.shared_dir).display()
                        ))
                        .size(9.4)
                        .color(muted()),
                    );
                    ui.add_space(8.0);
                    if button(ui, "Ouvrir le dossier partagé", Btn::Glass).clicked() {
                        match ecosystem::open_folder(&self.pgi.shared_dir) {
                            Ok(()) => {}
                            Err(e) => self.toast(e),
                        }
                    }
                } else {
                    for item in self.pgi_imported.clone() {
                        let def = ecosystem::module(&item.key);
                        let (fg, bg) = tone_colors(def.map(|d| d.tone).unwrap_or(Tone::Blue));
                        ui.horizontal(|ui| {
                            let (r, _) =
                                ui.allocate_exact_size(Vec2::new(30.0, 30.0), Sense::hover());
                            ui.painter().rect_filled(r, CornerRadius::same(8), bg);
                            ui.painter().text(
                                r.center(),
                                Align2::CENTER_CENTER,
                                def.map(|d| d.monogram).unwrap_or("PG"),
                                FontId::proportional(8.8),
                                fg,
                            );
                            ui.vertical(|ui| {
                                ui.label(RichText::new(&item.name).size(11.5).color(ink()));
                                let counts = item
                                    .counts
                                    .iter()
                                    .take(4)
                                    .map(|(k, v)| format!("{v} {k}"))
                                    .collect::<Vec<_>>()
                                    .join(" · ");
                                ui.label(
                                    RichText::new(if counts.is_empty() {
                                        format!(
                                            "{} · {}",
                                            item.organization, item.generated_at
                                        )
                                    } else {
                                        counts
                                    })
                                    .size(9.0)
                                    .color(muted()),
                                );
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                pill(ui, "Lu", Tone::Green);
                            });
                        });
                        ui.add_space(3.0);
                    }
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        if button(ui, "Relire", Btn::Glass).clicked() {
                            self.reload_pgi();
                        }
                        if button(ui, "Ouvrir le dossier", Btn::Ghost).clicked() {
                            match ecosystem::open_folder(&self.pgi.shared_dir) {
                                Ok(()) => {}
                                Err(e) => self.toast(e),
                            }
                        }
                    });
                }
            });
        });

        ui.add_space(10.0);

        // Flow map and journal ---------------------------------------------
        ui.columns(2, |cols| {
            glass_frame(16, 17, 205).show(&mut cols[0], |ui| {
                ui.set_width(ui.available_width());
                ui.label(
                    RichText::new("Qui donne quoi").size(14.0).color(ink()),
                );
                ui.label(
                    RichText::new(
                        "Chaque module reste maître de ses données ; il expose seulement les objets listés.",
                    )
                    .size(9.8)
                    .color(muted()),
                );
                ui.add_space(6.0);
                for def in ecosystem::MODULES.iter() {
                    let (fg, bg) = tone_colors(def.tone);
                    let (hovered, _) =
                        ui.allocate_exact_size(Vec2::new(ui.available_width(), 34.0), Sense::hover());
                    ui.painter().rect_filled(hovered, CornerRadius::same(7), bg.gamma_multiply(0.5));
                    ui.painter().text(
                        hovered.left_top() + Vec2::new(7.0, 6.0),
                        Align2::LEFT_TOP,
                        def.name,
                        FontId::proportional(10.4),
                        if def.own { fg } else { ink_soft() },
                    );
                    let provide = def.provides.join(", ");
                    let consume = def.consumes.join(", ");
                    ui.painter().text(
                        hovered.left_top() + Vec2::new(112.0, 6.0),
                        Align2::LEFT_TOP,
                        format!("fournit {provide}"),
                        FontId::proportional(8.8),
                        muted(),
                    );
                    ui.painter().text(
                        hovered.left_top() + Vec2::new(112.0, 18.0),
                        Align2::LEFT_TOP,
                        format!("reçoit {consume}"),
                        FontId::proportional(8.2),
                        faint(),
                    );
                    ui.add_space(2.0);
                }
            });

            glass_frame(16, 17, 205).show(&mut cols[1], |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Journal des échanges").size(14.0).color(ink()));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        pill(ui, &format!("{} max", ecosystem::JOURNAL_LIMIT), Tone::Neutral);
                    });
                });
                ui.label(
                    RichText::new(
                        "Les huit derniers gestes de partage, conservés avec la sauvegarde du dossier.",
                    )
                    .size(9.8)
                    .color(muted()),
                );
                ui.add_space(6.0);
                if self.pgi.journal.is_empty() {
                    ui.add_space(12.0);
                    ui.vertical_centered(|ui| {
                        ui.label(
                            RichText::new("Aucun échange pour le moment.")
                                .size(11.5)
                                .color(ink_soft()),
                        );
                        ui.label(
                            RichText::new(
                                "Publiez le dossier : les autres modules le verront dans le dossier partagé.",
                            )
                            .size(9.4)
                            .color(muted()),
                        );
                    });
                } else {
                    for entry in &self.pgi.journal {
                        ui.horizontal(|ui| {
                            let dot_tone = if entry.action.contains("Publication") {
                                Tone::Green
                            } else {
                                Tone::Blue
                            };
                            dot(ui, dot_tone, 7.0);
                            ui.vertical(|ui| {
                                ui.label(
                                    RichText::new(&entry.action).size(10.8).color(ink_soft()),
                                );
                                ui.label(
                                    RichText::new(format!("{} · {}", entry.at, entry.detail))
                                        .size(8.8)
                                        .color(muted()),
                                );
                            });
                        });
                        ui.add_space(2.0);
                    }
                }
            });
        });

        ui.add_space(10.0);

        // Contract ----------------------------------------------------------
        glass_frame_flat(16, 14, 190).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new("Contrat d'échange PGI Plus")
                        .size(13.5)
                        .color(ink()),
                );
                pill(ui, ecosystem::SCHEMA, Tone::Violet);
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if button(ui, "Voir le dossier", Btn::Ghost).clicked() {
                        match ecosystem::open_folder(&self.pgi.shared_dir) {
                            Ok(()) => {}
                            Err(e) => self.toast(e),
                        }
                    }
                });
            });
            ui.label(
                RichText::new(
                    "Un fichier JSON par module, un dossier commun, aucun serveur. Les échanges restent sur le poste ou dans le dossier d'entreprise choisi.",
                )
                .size(9.8)
                .color(muted()),
            );
            ui.add_space(5.0);
            ui.columns(3, |cols| {
                for (i, (key, value)) in ecosystem::contract_lines().iter().enumerate() {
                    let col = &mut cols[i % 3];
                    col.horizontal(|ui| {
                        ui.label(RichText::new(*key).size(9.0).color(muted()));
                        ui.label(RichText::new(*value).size(9.2).color(ink_soft()));
                    });
                }
            });
        });
    }

    fn module_card(&mut self, ui: &mut Ui, def: &ModuleDef, c: &ecosystem::Counts) {
        let (status, tone) = ecosystem::status(&self.pgi, def);
        let path = ecosystem::module_path(&self.pgi, def);
        let (fg, bg) = tone_colors(def.tone);
        glass_frame(15, 13, 200).show(ui, |ui| {
            ui.set_width(ui.available_width());
            ui.set_min_height(178.0);
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::new(38.0, 38.0), Sense::hover());
                ui.painter().rect_filled(r, CornerRadius::same(10), bg);
                ui.painter().text(
                    r.center(),
                    Align2::CENTER_CENTER,
                    def.monogram,
                    FontId::proportional(if def.monogram.len() > 2 { 10.0 } else { 12.0 }),
                    fg,
                );
                ui.vertical(|ui| {
                    // Reserve the status pill's width so a long role never
                    // runs underneath it.
                    ui.set_max_width((ui.available_width() - 82.0).max(96.0));
                    ui.label(RichText::new(def.name).size(14.0).color(ink()));
                    ui.add(
                        egui::Label::new(RichText::new(def.role).size(9.2).color(muted()))
                            .wrap(),
                    );
                });
                ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                    pill(ui, &status, tone);
                });
            });
            ui.add_space(6.0);
            ui.label(
                RichText::new(format!("Fournit · {}", def.provides.join(" · ")))
                    .size(8.8)
                    .color(ink_soft()),
            );
            ui.label(
                RichText::new(format!("Reçoit · {}", def.consumes.join(" · ")))
                    .size(8.8)
                    .color(muted()),
            );
            if def.own {
                ui.add_space(2.0);
                ui.label(
                    RichText::new(format!(
                        "{} risques · {} actions · {} questions évaluées",
                        c.risks, c.actions, c.evaluated
                    ))
                    .size(8.6)
                    .color(faint()),
                );
            } else if let Some(p) = &path {
                ui.add_space(2.0);
                ui.label(
                    RichText::new(
                        p.file_name()
                            .map(|n| n.to_string_lossy().to_string())
                            .unwrap_or_default(),
                    )
                    .size(8.4)
                    .color(faint()),
                );
            } else {
                ui.add_space(2.0);
                ui.label(
                    RichText::new("Programme non détecté sur ce poste")
                        .size(8.4)
                        .color(faint()),
                );
            }
            ui.add_space(5.0);
            ui.horizontal(|ui| {
                if def.own {
                    if button(ui, "Publier", Btn::Primary).clicked() {
                        self.publish_pgi();
                    }
                    if button(ui, "Partager…", Btn::Ghost).clicked() {
                        self.pgi_shared_form = Some(self.pgi.shared_dir.clone());
                    }
                } else if path.is_some() {
                    if button(ui, "Ouvrir", Btn::Primary).clicked() {
                        match ecosystem::launch(&self.pgi, def, &self.dossier().id) {
                            Ok(()) => self.toast(format!("Ouverture de {}…", def.name)),
                            Err(e) => self.toast(e),
                        }
                    }
                    if button(ui, "Lier…", Btn::Ghost).clicked() {
                        self.pgi_setup = Some(PgiSetupForm {
                            key: def.key.to_string(),
                            path: self.pgi.link(def.key).unwrap_or("").to_string(),
                        });
                    }
                } else {
                    if button(ui, "Connecter", Btn::Primary).clicked() {
                        self.pgi_setup = Some(PgiSetupForm {
                            key: def.key.to_string(),
                            path: self.pgi.link(def.key).unwrap_or("").to_string(),
                        });
                    }
                    if button(ui, "Dossier…", Btn::Ghost).clicked() {
                        self.pgi_shared_form = Some(self.pgi.shared_dir.clone());
                    }
                }
            });
        });
    }

    // -------------------------------------------------------------- dialogs

    pub fn pgi_setup_dialog(&mut self, ctx: &egui::Context) {
        let Some(mut form) = self.pgi_setup.clone() else {
            return;
        };
        let Some(def) = ecosystem::module(&form.key).copied() else {
            self.pgi_setup = None;
            return;
        };
        let mut open = true;
        let mut save = false;
        let mut remove = false;
        let mut detect = false;
        egui::Window::new(format!("Connecter {}", def.name))
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 252).into())
            .show(ctx, |ui| {
                ui.set_width(460.0);
                ui.horizontal(|ui| {
                    let (fg, bg) = tone_colors(def.tone);
                    let (r, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
                    ui.painter().rect_filled(r, CornerRadius::same(10), bg);
                    ui.painter().text(
                        r.center(),
                        Align2::CENTER_CENTER,
                        def.monogram,
                        FontId::proportional(10.5),
                        fg,
                    );
                    ui.vertical(|ui| {
                        ui.label(RichText::new(def.name).size(16.0).color(ink()));
                        ui.label(RichText::new(def.role).size(10.0).color(muted()));
                    });
                });
                ui.add_space(8.0);
                ui.label(
                    RichText::new(format!(
                        "Indiquez le programme de {} sur ce poste (le fichier .exe ou son dossier). Risk Plus l'ouvrira avec le dossier actif et le dossier partagé.",
                        def.name
                    ))
                    .size(10.5)
                    .color(ink_soft()),
                );
                ui.add_space(6.0);
                text_field(ui, "Programme", &mut form.path, 430.0);
                ui.horizontal(|ui| {
                    if button(ui, "Détecter", Btn::Glass).clicked() {
                        detect = true;
                    }
                    if button(ui, "Ouvrir le dossier partagé", Btn::Ghost).clicked() {
                        match ecosystem::open_folder(&self.pgi.shared_dir) {
                            Ok(()) => {}
                            Err(e) => self.toast(e),
                        }
                    }
                });
                ui.add_space(4.0);
                ui.label(
                    RichText::new(format!(
                        "Reçoit de Risk Plus : {}. Fournit à Risk Plus : {}.",
                        def.consumes.join(", "),
                        def.provides.join(", ")
                    ))
                    .size(9.2)
                    .color(muted()),
                );
                ui.add_space(8.0);
                hline(ui);
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    if button(ui, "Enregistrer la connexion", Btn::Primary).clicked() {
                        save = true;
                    }
                    if !self.pgi.link(def.key).unwrap_or("").is_empty() {
                        if button(ui, "Retirer la connexion", Btn::Danger).clicked() {
                            remove = true;
                        }
                    }
                });
                ui.add_space(3.0);
                ui.label(
                    RichText::new(
                        "Aucun mot de passe n'est demandé : le partage repose sur un dossier de fichiers.",
                    )
                    .size(8.6)
                    .color(faint()),
                );
            });
        if detect {
            match ecosystem::module_path(&self.pgi, &def) {
                Some(path) => {
                    form.path = path.display().to_string();
                    self.toast(format!("{} détecté", def.name));
                }
                None => self.toast(format!(
                    "Aucun programme {} trouvé : indiquez son emplacement.",
                    def.name
                )),
            }
        }
        if save {
            self.pgi.set_link(def.key, &form.path);
            self.save_pgi();
            self.pgi_imported = ecosystem::incoming(&self.pgi);
            if form.path.trim().is_empty() {
                self.toast(format!("{} déconnecté", def.name));
            } else {
                self.toast(format!("{} connecté au dossier PGI Plus", def.name));
            }
            self.pgi_setup = None;
        } else if remove {
            self.pgi.set_link(def.key, "");
            self.save_pgi();
            self.pgi_imported = ecosystem::incoming(&self.pgi);
            self.toast(format!("{} déconnecté", def.name));
            self.pgi_setup = None;
        } else if open {
            self.pgi_setup = Some(form);
        } else {
            self.pgi_setup = None;
        }
    }

    pub fn pgi_shared_dialog(&mut self, ctx: &egui::Context) {
        let Some(mut dir) = self.pgi_shared_form.clone() else {
            return;
        };
        let mut open = true;
        let mut save = false;
        let mut publish = false;
        egui::Window::new("Dossier partagé PGI Plus")
            .open(&mut open)
            .collapsible(false)
            .resizable(false)
            .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
            .frame(glass_frame(20, 18, 252).into())
            .show(ctx, |ui| {
                ui.set_width(500.0);
                ui.label(
                    RichText::new("Le point de rendez-vous des modules")
                        .size(16.0)
                        .color(ink()),
                );
                ui.label(
                    RichText::new(
                        "Choisissez un dossier accessible à tous les modules : un dossier d'entreprise, un lecteur réseau ou ce poste. Risk Plus y écrit un fichier et lit ceux des autres.",
                    )
                    .size(10.2)
                    .color(muted()),
                );
                ui.add_space(8.0);
                text_field(ui, "Dossier partagé", &mut dir, 470.0);
                ui.horizontal(|ui| {
                    ui.label(
                        RichText::new(format!("Espace de travail · {}", self.pgi.workspace_id))
                            .size(9.0)
                            .color(muted()),
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        pill(ui, ecosystem::SCHEMA, Tone::Violet);
                    });
                });
                ui.add_space(7.0);
                hline(ui);
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    if button(ui, "Enregistrer", Btn::Glass).clicked() {
                        save = true;
                    }
                    if button(ui, "Enregistrer et publier", Btn::Primary).clicked() {
                        publish = true;
                    }
                });
                ui.add_space(3.0);
                ui.label(
                    RichText::new(
                        "Le dossier est créé s'il n'existe pas. Rien n'est envoyé sur Internet.",
                    )
                    .size(8.8)
                    .color(faint()),
                );
            });
        if save || publish {
            if dir.trim().is_empty() {
                self.toast("Choisissez un dossier partagé.");
                self.pgi_shared_form = Some(dir);
                return;
            }
            self.pgi.shared_dir = dir;
            self.save_pgi();
            self.pgi_imported = ecosystem::incoming(&self.pgi);
            if publish {
                self.publish_pgi();
            } else {
                self.toast("Dossier partagé PGI Plus enregistré");
            }
            self.pgi_shared_form = None;
        } else if open {
            self.pgi_shared_form = Some(dir);
        } else {
            self.pgi_shared_form = None;
        }
    }
}

fn hero_stat(ui: &mut Ui, label: &str, value: &str, unit: &str) {
    ui.allocate_ui_with_layout(
        Vec2::new(88.0, 44.0),
        Layout::top_down(Align::RIGHT),
        |ui| {
            ui.add_space(2.0);
            ui.label(RichText::new(label).size(8.4).color(rgb(0x9FB4C9)));
            ui.horizontal(|ui| {
                ui.label(RichText::new(unit).size(8.2).color(rgb(0x9FB4C9)));
                ui.label(RichText::new(value).size(19.0).color(Color32::WHITE));
            });
        },
    );
    let (r, _) = ui.allocate_exact_size(Vec2::new(1.0, 34.0), Sense::hover());
    ui.painter().rect_filled(r, 0, rgba(255, 255, 255, 28));
    ui.add_space(9.0);
}

fn object_count_text(c: &ecosystem::Counts, key: &str) -> String {
    match key {
        "diagnostic" => format!(
            "{} questions évaluées sur {}",
            c.evaluated, c.planned
        ),
        "risks" => format!(
            "{} risques · {} prioritaires",
            c.risks, c.priority_risks
        ),
        "actions" => format!("{} actions · {} ouvertes", c.actions, c.open_actions),
        "objectives" => format!("{} objectifs SMART", c.objectives),
        "documents" => format!("{} document(s) prêt(s)", c.documents),
        "duerp" => format!(
            "{} risques · {} unités de travail",
            c.duerp_risks, c.duerp_units
        ),
        _ => String::new(),
    }
}
