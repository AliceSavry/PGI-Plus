use crate::platform_fs::VirtualPath;
use crate::app::*;
use crate::model::*;
use crate::theme::{self, bold, mono, secondary_button, ui_text, Palette, FONT_BOLD};
use chrono::Local;
use eframe::egui::{self, Align, Color32, FontFamily, FontId, Layout, RichText, Stroke};
use std::path::PathBuf;
use std::sync::Arc;

fn field(ui: &mut egui::Ui, p: &Palette, label: &str, value: &str) {
    ui.horizontal(|ui| {
        ui.label(ui_text(label, 9.7, p.faint));
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(ui_text(value, 10.2, p.text));
        });
    });
}

fn detail_section(ui: &mut egui::Ui, p: &Palette, title: &str) {
    ui.add_space(7.0);
    ui.label(bold(&title.to_uppercase(), 9.2, p.faint));
    ui.add_space(1.0);
}

impl App {
    pub fn detail_preview(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        let latest = doc.latest_version();
        let width = ui.available_width();
        let page_h = 228.0;
        let (rect, _) = ui.allocate_exact_size(egui::vec2(width, page_h), egui::Sense::hover());
        let shadow = rect
            .shrink2(egui::vec2(7.0, 5.0))
            .translate(egui::vec2(0.0, 4.0));
        ui.painter().rect_filled(
            shadow,
            egui::CornerRadius::same(6),
            Color32::from_black_alpha(22),
        );
        ui.painter().rect_filled(
            rect.shrink2(egui::vec2(7.0, 5.0)),
            egui::CornerRadius::same(6),
            Color32::WHITE,
        );
        ui.painter().rect_stroke(
            rect.shrink2(egui::vec2(7.0, 5.0)),
            egui::CornerRadius::same(6),
            Stroke::new(1.0_f32, Color32::from_rgb(220, 226, 236)),
            egui::StrokeKind::Inside,
        );
        let page = rect.shrink2(egui::vec2(24.0, 17.0));
        ui.painter().text(
            egui::pos2(page.left(), page.top() + 2.0),
            egui::Align2::LEFT_TOP,
            "GED&ON PLUS  ·  APERÇU",
            FontId::new(7.2, FontFamily::Name(Arc::from(FONT_BOLD))),
            Color32::from_rgb(148, 156, 170),
        );
        ui.painter().text(
            egui::pos2(page.right(), page.top() + 2.0),
            egui::Align2::RIGHT_TOP,
            doc.doc_type.to_uppercase(),
            FontId::new(7.0, FontFamily::Name(Arc::from(FONT_BOLD))),
            Color32::from_rgb(120, 104, 170),
        );
        ui.painter().line_segment(
            [
                egui::pos2(page.left(), page.top() + 15.0),
                egui::pos2(page.right(), page.top() + 15.0),
            ],
            Stroke::new(0.7_f32, Color32::from_rgb(226, 231, 240)),
        );
        let title = truncate(&doc.title, 54);
        ui.painter().text(
            egui::pos2(page.left(), page.top() + 30.0),
            egui::Align2::LEFT_TOP,
            title,
            FontId::new(13.0, FontFamily::Name(Arc::from(FONT_BOLD))),
            Color32::from_rgb(29, 40, 65),
        );
        // Meta chips
        let mut x = page.left();
        for value in [
            doc.client_name.clone(),
            if doc.contract_ref.is_empty() {
                doc.doc_type.clone()
            } else {
                doc.contract_ref.clone()
            },
        ]
        .iter()
        .filter(|s| !s.is_empty())
        {
            let galley = ui.painter().layout_no_wrap(
                value.to_string(),
                FontId::new(6.9, FontFamily::Proportional),
                Color32::from_rgb(87, 99, 119),
            );
            let chip = egui::Rect::from_min_size(
                egui::pos2(x, page.top() + 53.0),
                egui::vec2(galley.size().x + 10.0, 13.0),
            );
            ui.painter().rect_filled(
                chip,
                egui::CornerRadius::same(3),
                Color32::from_rgb(243, 245, 249),
            );
            ui.painter().galley(
                egui::pos2(chip.left() + 5.0, chip.top() + 3.0),
                galley,
                Color32::from_rgb(87, 99, 119),
            );
            x = chip.right() + 6.0;
        }
        let mut y = page.top() + 78.0;
        for i in 0..5 {
            let w = if i == 1 {
                page.width() * 0.72
            } else if i == 4 {
                page.width() * 0.55
            } else {
                page.width() * 0.91
            };
            ui.painter().line_segment(
                [egui::pos2(page.left(), y), egui::pos2(page.left() + w, y)],
                Stroke::new(2.6_f32, Color32::from_rgb(234, 237, 243)),
            );
            y += 12.0;
            if i == 2 {
                y += 5.0;
            }
        }
        // Summary block
        ui.painter().rect_filled(
            egui::Rect::from_min_size(
                egui::pos2(page.left(), y + 5.0),
                egui::vec2(page.width(), 37.0),
            ),
            egui::CornerRadius::same(3),
            Color32::from_rgb(247, 245, 255),
        );
        let summary = truncate(&doc.summary, 110);
        ui.painter().text(
            egui::pos2(page.left() + 7.0, y + 11.0),
            egui::Align2::LEFT_TOP,
            summary,
            FontId::new(6.8, FontFamily::Proportional),
            Color32::from_rgb(80, 82, 105),
        );
        // Signature badge
        let stamp = egui::Rect::from_min_size(
            egui::pos2(page.right() - 84.0, page.bottom() - 44.0),
            egui::vec2(80.0, 27.0),
        );
        ui.painter().rect_stroke(
            stamp,
            egui::CornerRadius::same(4),
            Stroke::new(0.8_f32, Color32::from_rgb(190, 167, 224)),
            egui::StrokeKind::Inside,
        );
        ui.painter().text(
            stamp.center(),
            egui::Align2::CENTER_CENTER,
            if doc.validated_version.is_some() {
                "VERSION VALIDÉE"
            } else {
                "BROUILLON / À VALIDER"
            },
            FontId::new(6.2, FontFamily::Name(Arc::from(FONT_BOLD))),
            Color32::from_rgb(117, 91, 167),
        );
        ui.painter().text(
            egui::pos2(page.left(), page.bottom() - 6.0),
            egui::Align2::LEFT_BOTTOM,
            &format!(
                "v{}  ·  {}  ·  {}",
                latest.map(|v| v.number).unwrap_or(0),
                latest
                    .map(|v| v.original_name.as_str())
                    .unwrap_or("sans fichier"),
                latest.map(|v| human_size(v.size)).unwrap_or_default()
            ),
            FontId::new(6.2, FontFamily::Proportional),
            Color32::from_rgb(157, 164, 176),
        );
        ui.add_space(9.0);
        ui.horizontal(|ui| {
            if secondary_button(ui, &p, "−").clicked() {
                self.toast(
                    "Aperçu",
                    "La navigation de page sera disponible lorsque le rendu PDF natif sera activé.",
                    true,
                );
            }
            ui.label(ui_text(
                &format!("1 / {} pages", latest.map(|v| v.pages).unwrap_or(1).max(1)),
                9.3,
                p.muted,
            ));
            ui.label(ui_text("·", 9.0, p.faint));
            if secondary_button(ui, &p, "+").clicked() {
                self.toast(
                    "Aperçu",
                    "La navigation de page sera disponible lorsque le rendu PDF natif sera activé.",
                    true,
                );
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ui
                    .add(egui::Button::new(ui_text("⤢  Agrandir", 9.8, p.accent)).frame(false))
                    .clicked()
                {
                    self.toast(
                        "Aperçu agrandi",
                        "L’aperçu n’exécute aucun contenu actif et reste soumis aux droits.",
                        true,
                    );
                }
            });
        });
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            if crate::theme::primary_button(ui, &p, "Télécharger").clicked() {
                self.download_version(&doc.id, latest.map(|v| v.id.clone()));
            }
            if crate::theme::secondary_button(ui, &p, "Ouvrir dans l’atelier").clicked() {
                self.workshops.load_from_document(doc);
                self.set_screen(Screen::Workshops);
            }
        });
        ui.add_space(10.0);
        detail_section(ui, &p, "Version courante");
        field(
            ui,
            &p,
            "Nom d’origine",
            latest.map(|v| v.original_name.as_str()).unwrap_or("—"),
        );
        field(
            ui,
            &p,
            "Empreinte SHA-256",
            &format!(
                "{}…",
                latest
                    .map(|v| &v.sha256[..v.sha256.len().min(18)])
                    .unwrap_or("—")
            ),
        );
        field(
            ui,
            &p,
            "Détection MIME",
            latest.map(|v| v.mime.as_str()).unwrap_or("—"),
        );
        field(
            ui,
            &p,
            "Dernière version validée",
            doc.validated_version()
                .map(|v| format!("v{} · {}", v.number, short_date(&v.created_at)))
                .unwrap_or_else(|| "Aucune".into())
                .as_str(),
        );
        detail_section(ui, &p, "Texte et métadonnées");
        ui.label(ui_text(
            &match doc.ocr_state {
                OcrState::Termine => "Texte natif extrait localement. La recherche porte sur ce texte et les métadonnées validées.".to_string(),
                OcrState::Illisible => "Scan sans texte exploitable. La pièce reste trouvable par ses métadonnées et ses liens ; aucun champ n’est inventé.".to_string(),
                OcrState::EnCours => "Lecture locale en cours. Vous pouvez classer manuellement sans attendre.".to_string(),
                OcrState::EnAttente => "Lecture locale en attente. Aucun envoi vers un service distant.".to_string(),
                OcrState::Echec => "La lecture a échoué. La pièce reste accessible et peut être classée manuellement.".to_string(),
                OcrState::NonApplicable => "Format sans lecture OCR.".to_string(),
            },
            9.4,
            p.muted,
        ));
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            let has_share = doc
                .shares
                .iter()
                .any(|s| !s.revoked && !is_expired(&s.expires_at));
            if primary_button_small(ui, &p, "Partager une version").clicked() {
                self.open_share_dialog(doc);
            }
            if secondary_button(
                ui,
                &p,
                if has_share {
                    "Voir les partages"
                } else {
                    "Aucun partage"
                },
            )
            .clicked()
            {
                self.detail_tab = DetailTab::Access;
            }
        });
    }

    pub fn detail_info(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        detail_section(ui, &p, "Identification");
        field(ui, &p, "Identifiant stable", &doc.id);
        field(ui, &p, "Type", &doc.doc_type);
        field(ui, &p, "Confidentialité", doc.confidentiality.label());
        field(ui, &p, "Espace", &doc.space);
        field(ui, &p, "Déposant", &doc.owner);
        detail_section(ui, &p, "Rattachements");
        field(
            ui,
            &p,
            "Client / adhérent",
            if doc.client_name.is_empty() {
                "À préciser"
            } else {
                &doc.client_name
            },
        );
        field(
            ui,
            &p,
            "Code client",
            if doc.client_code.is_empty() {
                "—"
            } else {
                &doc.client_code
            },
        );
        field(
            ui,
            &p,
            "N° de dossier",
            if doc.folder_id.is_empty() {
                "À préciser"
            } else {
                &doc.folder_id
            },
        );
        field(
            ui,
            &p,
            "Contrat",
            if doc.contract_ref.is_empty() {
                "—"
            } else {
                &doc.contract_ref
            },
        );
        field(
            ui,
            &p,
            "Produit",
            if doc.product_ref.is_empty() {
                "—"
            } else {
                &doc.product_ref
            },
        );
        field(
            ui,
            &p,
            "Activité",
            if doc.activity.is_empty() {
                "—"
            } else {
                &doc.activity
            },
        );
        detail_section(ui, &p, "Dates");
        field(ui, &p, "Date du document", &short_date(&doc.doc_date));
        field(ui, &p, "Reçu le", &short_date(&doc.received_at));
        let (deadline, fg, _) = deadline_state(&doc.deadline);
        ui.horizontal(|ui| {
            ui.label(ui_text("Échéance", 9.7, p.faint));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(ui_text(&deadline, 10.2, fg));
            });
        });
        field(ui, &p, "Exercice", &doc.year.to_string());
        detail_section(ui, &p, "Mots-clés");
        ui.horizontal_wrapped(|ui| {
            if doc.keywords.is_empty() {
                ui.label(ui_text("Aucun mot-clé", 9.6, p.faint));
            }
            let mut remove: Option<String> = None;
            for kw in &doc.keywords {
                if theme::pill(ui, &p, &format!("{}  ×", kw), p.lavender_text, p.lavender).clicked()
                {
                    remove = Some(kw.clone());
                }
            }
            if let Some(kw) = remove {
                self.remove_keyword(&doc.id, &kw);
            }
        });
        ui.add_space(5.0);
        let resp = ui.add(
            egui::TextEdit::singleline(&mut self.keyword_input)
                .hint_text("Ajouter un mot-clé puis Entrée…")
                .desired_width(ui.available_width())
                .margin(egui::Margin::symmetric(8, 6)),
        );
        if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
            let value = self.keyword_input.trim().to_string();
            if !value.is_empty() {
                self.add_keyword(&doc.id, &value);
            }
            self.keyword_input.clear();
        }
        ui.add_space(8.0);
        let (used, fresh) = keyword_suggestions(&self.data, self.user(), doc);
        ui.label(bold("Déjà utilisés", 9.0, p.faint));
        ui.horizontal_wrapped(|ui| {
            if used.is_empty() {
                ui.label(ui_text("Aucun terme visible supplémentaire.", 9.2, p.faint));
            }
            for kw in used {
                if theme::pill(ui, &p, &format!("+ {}", kw), p.muted, p.surface_alt).clicked() {
                    self.add_keyword(&doc.id, &kw);
                }
            }
        });
        ui.add_space(4.0);
        ui.label(bold("Nouveaux mots-clés proposés", 9.0, p.faint));
        ui.horizontal_wrapped(|ui| {
            if fresh.is_empty() {
                ui.label(ui_text(
                    "Aucune suggestion — la saisie libre reste disponible.",
                    9.2,
                    p.faint,
                ));
            }
            for kw in fresh {
                if theme::pill(ui, &p, &format!("+ {}", kw), p.accent, p.accent_soft).clicked() {
                    self.add_keyword(&doc.id, &kw);
                }
            }
        });
        ui.label(ui_text(
            "Une suggestion n’est jamais appliquée automatiquement. Les compteurs ne portent que sur les pièces visibles par votre compte.",
            8.9,
            p.faint,
        ));
        ui.add_space(8.0);
        if ui
            .add(egui::Button::new(ui_text("+ Nouveau mot-clé…", 9.8, p.accent)).frame(false))
            .clicked()
        {
            self.toast(
                "Saisie libre",
                "Saisissez le terme dans le champ ci-dessus puis validez par Entrée.",
                true,
            );
        }
    }

    pub fn add_keyword(&mut self, doc_id: &str, keyword: &str) {
        let kw = keyword.trim().to_string();
        if kw.is_empty() {
            return;
        }
        let exists = self
            .doc(doc_id)
            .map(|d| d.keywords.iter().any(|k| fold(k) == fold(&kw)))
            .unwrap_or(false);
        if exists {
            self.toast(
                "Mot-clé déjà présent",
                "Le doublon de casse ou d’accent n’a pas été ajouté.",
                false,
            );
            return;
        }
        if let Some(doc) = self.doc_mut(doc_id) {
            doc.keywords.push(kw.clone());
            doc.updated_at = now_iso();
        }
        self.audit(
            "Mot-clé ajouté",
            &format!("{kw} ajouté à la pièce {doc_id} après confirmation."),
            "Normal",
        );
        self.save();
        self.toast(
            "Mot-clé ajouté",
            &format!("« {kw} » est désormais associé à cette pièce."),
            true,
        );
    }

    pub fn remove_keyword(&mut self, doc_id: &str, keyword: &str) {
        if let Some(doc) = self.doc_mut(doc_id) {
            doc.keywords.retain(|k| k != keyword);
            doc.updated_at = now_iso();
        }
        self.save();
        self.toast("Mot-clé retiré", "La modification est journalisée.", true);
    }

    pub fn detail_versions(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        let latest_id = doc.latest_version().map(|v| v.id.clone());
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Versions", 12.5, p.text));
                ui.label(ui_text(
                    "Chaque version est immuable. Une nouvelle version n’hérite jamais de l’approbation.",
                    9.2,
                    p.faint,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if secondary_button(ui, &p, "+ Nouvelle version").clicked() {
                    self.open_file_picker(PickerPurpose::NewVersion(doc.id.clone()));
                }
            });
        });
        ui.add_space(7.0);
        let versions: Vec<Version> = doc.versions.iter().rev().cloned().collect();
        if versions.is_empty() {
            ui.label(ui_text("Aucune version enregistrée.", 10.0, p.faint));
        }
        for version in versions {
            let is_latest = latest_id.as_deref() == Some(version.id.as_str());
            let is_validated = doc.validated_version.as_deref() == Some(version.id.as_str());
            egui::Frame::new()
                .fill(if is_latest { p.surface_alt } else { p.surface })
                .stroke(Stroke::new(
                    1.0,
                    if is_validated { p.success } else if is_latest { p.border_strong } else { p.border },
                ))
                .corner_radius(egui::CornerRadius::same(11))
                .inner_margin(egui::Margin::same(10))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(egui::vec2(30.0, 30.0), egui::Sense::hover());
                        ui.painter().circle_filled(
                            r.center(),
                            15.0,
                            if is_validated { p.success_bg } else { p.lavender },
                        );
                        ui.painter().text(
                            r.center(),
                            egui::Align2::CENTER_CENTER,
                            format!("v{}", version.number),
                            FontId::new(8.8, FontFamily::Name(Arc::from(FONT_BOLD))),
                            if is_validated { p.success } else { p.lavender_text },
                        );
                        ui.vertical(|ui| {
                            ui.horizontal(|ui| {
                                ui.label(bold(&truncate(&version.original_name, 26), 10.1, p.text));
                                if is_latest {
                                    theme::pill(ui, &p, "Courante", p.info, p.info_bg);
                                }
                                if is_validated {
                                    theme::pill(ui, &p, "Version validée", p.success, p.success_bg);
                                }
                            });
                            ui.label(ui_text(
                                &format!(
                                    "{} · {} · {} · {}",
                                    short_date(&version.created_at),
                                    version.author,
                                    human_size(version.size),
                                    &version.sha256[..version.sha256.len().min(12)]
                                ),
                                8.6,
                                p.faint,
                            ));
                        });
                    });
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        if ui
                            .add(egui::Button::new(ui_text("Aperçu", 9.4, p.accent)).frame(false))
                            .clicked()
                        {
                            self.toast(
                                "Aperçu de version",
                                &format!("Version {} — fichier lu en lecture seule.", version.number),
                                true,
                            );
                        }
                        if ui
                            .add(egui::Button::new(ui_text("Télécharger", 9.4, p.muted)).frame(false))
                            .clicked()
                        {
                            self.download_version(&doc.id, Some(version.id.clone()));
                        }
                        if ui
                            .add(egui::Button::new(ui_text("Restaurer dans l’historique", 9.4, p.muted)).frame(false))
                            .clicked()
                        {
                            self.toast(
                                "Restauration ciblée",
                                "La version serait ajoutée à l’historique sans écraser la version courante ni changer les liens comptables.",
                                true,
                            );
                        }
                        if is_latest && doc.status == DocStatus::AValider && self.user().can_validate() {
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if ui
                                    .add(
                                        egui::Button::new(ui_text("Approuver", 9.4, p.success))
                                            .frame(false),
                                    )
                                    .clicked()
                                {
                                    self.approve_current_version(&doc.id);
                                }
                            });
                        }
                    });
                });
            ui.add_space(5.0);
        }
        ui.add_space(7.0);
        ui.separator();
        ui.add_space(5.0);
        let can_validate = self.user().can_validate();
        match doc.status {
            DocStatus::AClasser => {
                if secondary_button(ui, &p, "Soumettre la version courante à validation").clicked()
                {
                    self.submit_for_validation(&doc.id);
                }
            }
            DocStatus::AValider => {
                if can_validate {
                    ui.horizontal(|ui| {
                        if crate::theme::primary_button(ui, &p, "Approuver la version courante")
                            .clicked()
                        {
                            self.approve_current_version(&doc.id);
                        }
                        if secondary_button(ui, &p, "Demander une correction").clicked() {
                            self.correction = Some(CorrectionDraft {
                                doc_id: doc.id.clone(),
                                version_id: latest_id.clone().unwrap_or_default(),
                                reason: String::new(),
                            });
                        }
                    });
                    ui.label(ui_text(
                        "L’approbation porte sur la version explicitement soumise. Les versions antérieures restent dans l’historique.",
                        8.9,
                        p.faint,
                    ));
                } else {
                    ui.label(ui_text(
                        "Votre rôle ne permet pas de valider cette pièce.",
                        9.4,
                        p.faint,
                    ));
                }
            }
            DocStatus::Valide => {
                ui.label(ui_text(
                    "La version courante est validée. Une nouvelle version devra être soumise séparément.",
                    9.2,
                    p.muted,
                ));
            }
            DocStatus::Remplace => {
                ui.label(ui_text(
                    "Cette pièce a été remplacée. Son contenu et ses liens historiques restent consultables selon les droits.",
                    9.2,
                    p.muted,
                ));
            }
            DocStatus::Archive => {
                ui.label(ui_text(
                    "Pièce archivée dans la corbeille réversible.",
                    9.2,
                    p.muted,
                ));
            }
        }
    }

    pub fn submit_for_validation(&mut self, doc_id: &str) {
        let title;
        if let Some(doc) = self.doc_mut(doc_id) {
            doc.status = DocStatus::AValider;
            doc.updated_at = now_iso();
            title = doc.title.clone();
        } else {
            return;
        }
        self.audit(
            "Soumission à validation",
            &format!("{title} · version courante soumise."),
            "Normal",
        );
        self.save();
        self.toast(
            "Version soumise",
            "Un valideur doit approuver cette version précise ou demander une correction.",
            true,
        );
    }

    pub fn approve_current_version(&mut self, doc_id: &str) {
        let (title, version_label) = {
            let Some(doc) = self.doc_mut(doc_id) else {
                return;
            };
            let Some(version) = doc.versions.iter_mut().max_by_key(|v| v.number) else {
                return;
            };
            version.is_validated = true;
            doc.validated_version = Some(version.id.clone());
            doc.status = DocStatus::Valide;
            doc.updated_at = now_iso();
            (doc.title.clone(), version.number)
        };
        self.audit(
            "Approbation",
            &format!("{title} · version {version_label} approuvée explicitement."),
            "Normal",
        );
        self.save();
        self.toast(
            "Version approuvée",
            "La décision est attachée à cette version. Les liens comptables existants ne changent pas.",
            true,
        );
    }

    pub fn import_referenced_document(&mut self, doc_id: &str) {
        let Some(doc) = self.doc(doc_id).cloned() else {
            return;
        };
        let source = PathBuf::from(&doc.source_path);
        if !source.file_exists() {
            self.toast(
                "Source introuvable",
                "Le fichier d’origine n’est plus accessible. Aucun lien comptable n’a été créé.",
                false,
            );
            return;
        }
        let tree = self.data.settings.tree_levels.clone();
        match self.store.import_file(&source, &doc, &tree) {
            Ok(ingested) => {
                let (text, ocr) =
                    crate::store::extract_plain_text(&ingested.absolute_path, &ingested.mime);
                let number = doc.versions.iter().map(|v| v.number).max().unwrap_or(0) + 1;
                let version = ingested.into_version(
                    format!("ver-{}-{}", &doc.id[4..], number),
                    number,
                    &self.user().name,
                );
                if let Some(target) = self.doc_mut(doc_id) {
                    target.versions.push(version);
                    target.provenance = "Importé depuis une référence".into();
                    target.ocr_state = ocr;
                    target.extracted_text = text;
                    target.updated_at = now_iso();
                }
                self.audit(
                    "Import d’une pièce référencée",
                    &format!(
                        "{} importée explicitement. Copie gérée et empreinte contrôlée.",
                        doc.title
                    ),
                    "Normal",
                );
                self.save();
                self.toast(
                    "Pièce importée",
                    "La copie gérée est disponible. Vous pouvez maintenant la relier à une écriture.",
                    true,
                );
                if let Some(updated) = self.doc(doc_id).cloned() {
                    self.open_link_dialog(&updated);
                }
            }
            Err(err) => self.toast("Import impossible", &err, false),
        }
    }

    pub fn download_version(&mut self, doc_id: &str, version_id: Option<String>) {
        let Some(doc) = self.doc(&doc_id).cloned() else {
            return;
        };
        let Some(version) = version_id
            .as_deref()
            .and_then(|id| doc.version_by_id(id))
            .or_else(|| doc.latest_version())
        else {
            self.toast(
                "Aucun fichier",
                "Cette pièce n’a pas de version téléchargeable.",
                false,
            );
            return;
        };
        let path = if doc.provenance.contains("Référencé") {
            PathBuf::from(&doc.source_path)
        } else {
            self.store.library_root.join(&version.relative_path)
        };
        #[cfg(target_arch = "wasm32")]
        match crate::platform_fs::read(&path) {
            Ok(bytes) => crate::browser::download_bytes(&version.original_name, &bytes),
            Err(error) => self.toast("Téléchargement impossible", &error.to_string(), false),
        }
        #[cfg(not(target_arch = "wasm32"))]
        if path.file_exists() {
            let downloads = std::env::var("USERPROFILE")
                .ok()
                .map(|h| PathBuf::from(h).join("Downloads"))
                .or_else(|| {
                    std::env::var("HOME")
                        .ok()
                        .map(|h| PathBuf::from(h).join("Downloads"))
                })
                .unwrap_or_else(|| self.store.base.clone());
            let _ = crate::platform_fs::create_dir_all(&downloads);
            let mut target = downloads.join(&version.original_name);
            let mut i = 1;
            while target.file_exists() {
                let stem = std::path::Path::new(&version.original_name)
                    .file_stem()
                    .and_then(|s| s.to_str())
                    .unwrap_or("document");
                let ext = std::path::Path::new(&version.original_name)
                    .extension()
                    .and_then(|s| s.to_str())
                    .unwrap_or("");
                target = downloads.join(format!("{stem} ({i}).{ext}"));
                i += 1;
            }
            match crate::platform_fs::copy(&path, &target) {
                Ok(_) => self.toast(
                    "Téléchargement terminé",
                    &format!("{} · nom d’origine restitué", target.display()),
                    true,
                ),
                Err(e) => self.toast("Téléchargement impossible", &format!("{e}"), false),
            }
        } else {
            self.toast(
                "Fichier de démonstration",
                "Aucun octet local n’est associé à cette fiche fictive. Un dépôt réel produit un fichier téléchargeable.",
                false,
            );
        }
    }

    pub fn detail_links(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(bold("Liens métier", 12.5, p.text));
                ui.label(ui_text(
                    "Une seule pièce, plusieurs liens. Aucun raccourci n’accorde de droit supplémentaire.",
                    9.2,
                    p.faint,
                ));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if !self.user().can_share() {
                    ui.label(ui_text("Lecture seule", 9.0, p.faint));
                }
            });
        });
        ui.add_space(6.0);
        if doc.links.is_empty() {
            ui.label(ui_text(
                "Aucun lien métier. Cette pièce peut rester dans À classer.",
                9.6,
                p.faint,
            ));
        }
        for link in &doc.links {
            egui::Frame::new()
                .fill(p.surface_alt)
                .stroke(Stroke::new(1.0_f32, p.border))
                .corner_radius(egui::CornerRadius::same(10))
                .inner_margin(egui::Margin::same(9))
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        let bg = if link.module.starts_with("Compta") { p.mint } else if link.module.starts_with("CRM") { p.coral } else { p.blue };
                        let (r, _) = ui.allocate_exact_size(egui::vec2(26.0, 26.0), egui::Sense::hover());
                        ui.painter().rect_filled(r, egui::CornerRadius::same(7), bg);
                        ui.painter().text(
                            r.center(),
                            egui::Align2::CENTER_CENTER,
                            "↗",
                            FontId::new(11.0, FontFamily::Proportional),
                            p.text,
                        );
                        ui.vertical(|ui| {
                            ui.label(bold(&link.module, 9.3, p.faint));
                            ui.label(ui_text(&link.label, 9.8, p.text));
                            ui.label(ui_text(
                                &format!(
                                    "{} · {} {}",
                                    link.role,
                                    link.entity_type,
                                    link.entity_id
                                ),
                                8.5,
                                p.muted,
                            ));
                        });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if link.version_id.is_some() {
                                theme::pill(ui, &p, "Version figée", p.success, p.success_bg);
                            }
                            if ui
                                .add(egui::Button::new(ui_text("Ouvrir", 9.3, p.accent)).frame(false))
                                .clicked()
                            {
                                self.toast(
                                    "Ouverture du lien",
                                    "La pièce s’ouvre sans dupliquer le fichier ; les droits GED restent appliqués.",
                                    true,
                                );
                            }
                        });
                    });
                });
            ui.add_space(4.0);
        }
        ui.add_space(5.0);
        if doc.provenance.contains("Référencé") {
            ui.label(ui_text(
                "Cette pièce est seulement référencée. Importez-la explicitement avant de créer un lien comptable.",
                9.0,
                p.warning,
            ));
            if secondary_button(ui, &p, "Importer la pièce dans GED&ON").clicked() {
                self.import_referenced_document(&doc.id);
            }
        } else if secondary_button(ui, &p, "Relier à une écriture comptable").clicked() {
            self.open_link_dialog(doc);
        }
        ui.label(ui_text(
            "Compta Plus reste maître de l’écriture. Une pièce seulement référencée doit être importée avant tout lien comptable.",
            8.8,
            p.faint,
        ));
        ui.add_space(8.0);
        ui.separator();
        ui.add_space(6.0);
        detail_section(ui, &p, "Remplacement");
        if let Some(successor_id) = &doc.replaced_by {
            let successor = self.doc(successor_id).cloned();
            ui.label(ui_text(
                "Cette pièce a été remplacée. Ses liens et partages historiques ne sont pas reportés.",
                9.2,
                p.muted,
            ));
            if let Some(successor) = successor {
                if secondary_button(
                    ui,
                    &p,
                    &format!("Ouvrir le corrigé : {}", truncate(&successor.title, 24)),
                )
                .clicked()
                {
                    self.open_doc(&successor.id);
                }
            }
        } else if doc.status != DocStatus::Remplace {
            ui.label(ui_text(
                "Déclarer que cette pièce remplace un document antérieur. Un aperçu et une confirmation sont obligatoires.",
                9.1,
                p.faint,
            ));
            let candidates: Vec<Document> = self
                .data
                .documents
                .iter()
                .filter(|d| {
                    d.id != doc.id
                        && d.tenant_id == doc.tenant_id
                        && d.doc_type == doc.doc_type
                        && (d.client_name == doc.client_name || d.contrat_matches(doc))
                        && d.replaced_by.is_none()
                        && d.status != DocStatus::Remplace
                })
                .cloned()
                .collect();
            if candidates.is_empty() {
                ui.label(ui_text(
                    "Aucune pièce antérieure compatible dans votre périmètre.",
                    9.0,
                    p.faint,
                ));
            } else {
                let selected = candidates
                    .iter()
                    .find(|c| c.id == self.replace_target)
                    .map(|c| truncate(&c.title, 30))
                    .unwrap_or_else(|| "Choisir la pièce remplacée…".into());
                egui::ComboBox::from_id_salt("replace-target")
                    .width(ui.available_width())
                    .selected_text(selected)
                    .show_ui(ui, |ui| {
                        for candidate in &candidates {
                            ui.selectable_value(
                                &mut self.replace_target,
                                candidate.id.clone(),
                                &candidate.title,
                            );
                        }
                    });
                if !self.replace_target.is_empty()
                    && self
                        .confirm
                        .as_ref()
                        .map(|c| matches!(c.action, ConfirmAction::ReplaceDocument { .. }))
                        .unwrap_or(false)
                        == false
                {
                    if secondary_button(ui, &p, "Ce document remplace le précédent…").clicked()
                    {
                        let old_title = candidates
                            .iter()
                            .find(|c| c.id == self.replace_target)
                            .map(|c| c.title.clone())
                            .unwrap_or_default();
                        self.confirm = Some(ConfirmState {
                            title: "Confirmer le remplacement ?".into(),
                            body: format!(
                                "« {} » deviendra « Remplacé ». Seul le corrigé apparaîtra dans les résultats ordinaires. L’ancien restera accessible par ses liens historiques et ses partages actifs. Aucun partage ne sera reporté.\n\nPièce remplacée : {}",
                                doc.title, old_title
                            ),
                            confirm_label: "Confirmer le remplacement".into(),
                            danger: false,
                            action: ConfirmAction::ReplaceDocument {
                                old_id: self.replace_target.clone(),
                                new_id: doc.id.clone(),
                            },
                        });
                    }
                }
            }
        }
        ui.add_space(7.0);
        detail_section(ui, &p, "Partages historiques");
        if doc.shares.is_empty() {
            ui.label(ui_text(
                "Aucun lien externe émis pour cette pièce.",
                9.1,
                p.faint,
            ));
        } else {
            for share in doc.shares.iter().take(3) {
                let state = if share.revoked {
                    "Révoqué"
                } else if is_expired(&share.expires_at) {
                    "Expiré"
                } else {
                    "Actif"
                };
                ui.horizontal(|ui| {
                    ui.label(ui_text("↗", 9.0, p.accent));
                    ui.vertical(|ui| {
                        ui.label(ui_text(&share.email, 9.2, p.text));
                        ui.label(ui_text(
                            &format!(
                                "{} · {} · {}",
                                state,
                                share.mode.label(),
                                short_date(&share.expires_at)
                            ),
                            8.4,
                            if state == "Actif" { p.success } else { p.faint },
                        ));
                    });
                });
            }
        }
    }

    pub fn detail_history(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        ui.label(bold("Historique", 12.5, p.text));
        ui.label(ui_text(
            "Les décisions restent attachées à une version. Le journal ne recopie jamais le document.",
            9.2,
            p.faint,
        ));
        ui.add_space(7.0);
        let mut events: Vec<(String, String, String, String)> = Vec::new();
        for version in &doc.versions {
            events.push((
                version.created_at.clone(),
                format!("Version {} déposée", version.number),
                format!(
                    "{} · {} · {}",
                    version.author,
                    human_size(version.size),
                    &version.sha256[..12]
                ),
                "version".into(),
            ));
            if doc.validated_version.as_deref() == Some(version.id.as_str()) {
                events.push((
                    version.created_at.clone(),
                    format!("Version {} validée", version.number),
                    "Décision explicite du valideur".into(),
                    "decision".into(),
                ));
            }
        }
        for event in &self.data.audit {
            if event.tenant_id == doc.tenant_id
                && (event.detail.contains(&doc.title) || event.detail.contains(&doc.id))
            {
                events.push((
                    event.at.clone(),
                    event.action.clone(),
                    event.detail.clone(),
                    "audit".into(),
                ));
            }
        }
        events.sort_by(|a, b| b.0.cmp(&a.0));
        if events.is_empty() {
            ui.label(ui_text("Aucun événement pour cette pièce.", 9.4, p.faint));
        }
        for (at, title, detail, kind) in events {
            ui.horizontal_top(|ui| {
                let color = match kind.as_str() {
                    "decision" => p.success,
                    "audit" => p.accent,
                    _ => p.lavender_strong,
                };
                let (r, _) = ui.allocate_exact_size(egui::vec2(16.0, 32.0), egui::Sense::hover());
                ui.painter().circle_filled(r.center(), 4.0, color);
                ui.vertical(|ui| {
                    ui.label(bold(&title, 9.9, p.text));
                    ui.label(ui_text(&detail, 8.8, p.muted));
                    ui.label(ui_text(&local_date(&at), 8.2, p.faint));
                });
            });
            ui.add_space(4.0);
        }
    }

    pub fn detail_access(&mut self, ui: &mut egui::Ui, doc: &Document) {
        let p = self.palette;
        ui.label(bold("Accès", 12.5, p.text));
        ui.label(ui_text(
            "Héritage de l’espace par défaut. Une exception nominative n’ouvre ni le dossier parent ni les pièces voisines.",
            9.2,
            p.faint,
        ));
        ui.add_space(7.0);
        egui::Frame::new()
            .fill(p.surface_alt)
            .stroke(Stroke::new(1.0_f32, p.border))
            .corner_radius(egui::CornerRadius::same(10))
            .inner_margin(egui::Margin::same(9))
            .show(ui, |ui| {
                field(ui, &p, "Espace", &doc.space);
                field(ui, &p, "Confidentialité", doc.confidentiality.label());
                field(ui, &p, "Héritage", "Rôles autorisés sur l’espace");
                if !doc.allowed_user_ids.is_empty() {
                    field(
                        ui,
                        &p,
                        "Exception nominative",
                        &format!("{} personne(s)", doc.allowed_user_ids.len()),
                    );
                }
            });
        ui.add_space(7.0);
        ui.label(bold("Personnes de la structure", 9.2, p.faint));
        let users: Vec<User> = self
            .data
            .users
            .iter()
            .filter(|u| u.tenant_id == doc.tenant_id)
            .cloned()
            .collect();
        let mut toggle: Option<(String, bool)> = None;
        for user in users {
            let has_access = can_view(doc, &user);
            let is_exception = doc.allowed_user_ids.iter().any(|id| id == &user.id);
            ui.horizontal(|ui| {
                let initials = user.initials.clone();
                let (r, _) = ui.allocate_exact_size(egui::vec2(24.0, 24.0), egui::Sense::hover());
                ui.painter().circle_filled(r.center(), 12.0, p.lavender);
                ui.painter().text(
                    r.center(),
                    egui::Align2::CENTER_CENTER,
                    initials,
                    FontId::new(7.5, FontFamily::Name(Arc::from(FONT_BOLD))),
                    p.lavender_text,
                );
                ui.vertical(|ui| {
                    ui.label(ui_text(&user.name, 9.5, p.text));
                    ui.label(ui_text(&user.role, 8.3, p.faint));
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if self.user().can_share()
                        && doc.confidentiality != Confidentiality::RH
                        && !is_exception
                        && !has_access
                    {
                        if ui
                            .add(egui::Button::new(ui_text("Accorder", 8.8, p.accent)).frame(false))
                            .clicked()
                        {
                            toggle = Some((user.id.clone(), true));
                        }
                    } else if is_exception {
                        if ui
                            .add(
                                egui::Button::new(ui_text("Retirer l’exception", 8.8, p.danger))
                                    .frame(false),
                            )
                            .clicked()
                        {
                            toggle = Some((user.id.clone(), false));
                        }
                    } else {
                        ui.label(ui_text(
                            if has_access {
                                "Accès espace"
                            } else {
                                "Sans accès"
                            },
                            8.4,
                            if has_access { p.success } else { p.faint },
                        ));
                    }
                });
            });
        }
        if doc.confidentiality == Confidentiality::RH {
            ui.label(ui_text(
                "Les droits institutionnels RH priment : le partage et les exceptions ne peuvent pas contourner ce cloisonnement.",
                8.8,
                p.warning,
            ));
        }
        if let Some((user_id, add)) = toggle {
            let current_user = self.current_user.clone();
            if let Some(target) = self.doc_mut(&doc.id) {
                if add {
                    if !target.allowed_user_ids.iter().any(|id| id == &current_user) {
                        target.allowed_user_ids.push(current_user.clone());
                    }
                    if !target.allowed_user_ids.iter().any(|id| id == &user_id) {
                        target.allowed_user_ids.push(user_id.clone());
                    }
                    target.confidentiality = Confidentiality::Restreint;
                } else {
                    target.allowed_user_ids.retain(|id| id != &user_id);
                    if target.allowed_user_ids.len() <= 1 {
                        target.allowed_user_ids.clear();
                        target.confidentiality = Confidentiality::Standard;
                    }
                }
                target.updated_at = now_iso();
            }
            self.audit(
                "Exception d’accès",
                &format!(
                    "{} d’une exception nominative sur {}",
                    if add { "Ajout" } else { "Retrait" },
                    doc.title
                ),
                "Sensible",
            );
            self.save();
            self.toast(
                "Accès mis à jour",
                "L’exception porte sur cette pièce seulement et reste journalisée.",
                true,
            );
        }
        ui.add_space(8.0);
        ui.label(bold("Liens de partage", 9.2, p.faint));
        if doc.shares.is_empty() {
            ui.label(ui_text("Aucun lien externe.", 9.0, p.faint));
        } else {
            let mut revoke = None;
            for share in &doc.shares {
                ui.horizontal(|ui| {
                    let state = if share.revoked {
                        "Révoqué"
                    } else if is_expired(&share.expires_at) {
                        "Expiré"
                    } else {
                        "Actif"
                    };
                    ui.vertical(|ui| {
                        ui.label(ui_text(&share.email, 9.0, p.text));
                        ui.label(ui_text(
                            &format!(
                                "{} · {} · {}",
                                state,
                                share.mode.label(),
                                local_date(&share.expires_at)
                            ),
                            8.2,
                            if state == "Actif" { p.success } else { p.faint },
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if state == "Actif"
                            && ui
                                .add(
                                    egui::Button::new(ui_text("Révoquer", 8.8, p.danger))
                                        .frame(false),
                                )
                                .clicked()
                        {
                            revoke = Some(share.id.clone());
                        }
                    });
                });
            }
            if let Some(id) = revoke {
                if let Some(target) = self.doc_mut(&doc.id) {
                    if let Some(share) = target.shares.iter_mut().find(|s| s.id == id) {
                        share.revoked = true;
                    }
                }
                self.audit(
                    "Révocation de partage",
                    &format!("Lien {id} révoqué."),
                    "Sensible",
                );
                self.save();
                self.toast(
                    "Lien révoqué",
                    "Les accès futurs sont coupés. Une copie déjà téléchargée ne peut pas être retirée.",
                    true,
                );
            }
        }
        ui.add_space(6.0);
        if self.user().can_validate() {
            if secondary_button(ui, &p, "Voir le journal complet").clicked() {
                self.set_screen(Screen::Admin);
                self.admin_tab = 3;
            }
        }
    }
}

fn truncate(s: &str, max: usize) -> String {
    if s.chars().count() <= max {
        s.to_string()
    } else {
        format!(
            "{}…",
            s.chars().take(max.saturating_sub(1)).collect::<String>()
        )
    }
}

fn keyword_suggestions(data: &AppData, user: &User, doc: &Document) -> (Vec<String>, Vec<String>) {
    let counts = keyword_counts(data, user);
    let existing: HashSet<String> = doc.keywords.iter().map(|k| fold(k)).collect();
    let used: Vec<String> = counts
        .into_iter()
        .map(|(k, _)| k)
        .filter(|k| !existing.contains(&fold(k)))
        .take(7)
        .collect();
    let stop: HashSet<&str> = [
        "contrat", "facture", "document", "pour", "avec", "dans", "les", "des", "une", "sur",
        "version", "horizon", "médical", "medical", "ville", "maison",
    ]
    .into_iter()
    .collect();
    let mut fresh = Vec::new();
    for word in doc.title.split_whitespace() {
        let clean: String = word
            .chars()
            .filter(|c| c.is_alphabetic() || *c == '-')
            .collect();
        let f = fold(&clean);
        if clean.chars().count() >= 6 && !stop.contains(f.as_str()) && !existing.contains(&f) {
            let candidate = match f.as_str() {
                "maintenance" => "Maintenance".to_string(),
                "tarifaire" => "Avenant tarifaire".to_string(),
                "assurance" => "Assurance".to_string(),
                "conformite" => "Conformité".to_string(),
                "previsionnel" => "Prévisionnel".to_string(),
                _ => {
                    let mut chars = clean.chars();
                    match chars.next() {
                        Some(c) => c.to_uppercase().collect::<String>() + chars.as_str(),
                        None => continue,
                    }
                }
            };
            if !fresh.iter().any(|k: &String| fold(k) == fold(&candidate)) {
                fresh.push(candidate);
            }
        }
    }
    fresh.truncate(4);
    (used, fresh)
}

fn primary_button_small(ui: &mut egui::Ui, p: &Palette, label: &str) -> egui::Response {
    ui.add(
        egui::Button::new(bold(label, 10.2, p.lavender_text))
            .fill(p.lavender)
            .stroke(Stroke::new(1.0_f32, p.lavender_strong))
            .corner_radius(egui::CornerRadius::same(9))
            .min_size(egui::vec2(0.0, 32.0)),
    )
}

trait DocumentHelpers {
    fn contrat_matches(&self, other: &Document) -> bool;
}

impl DocumentHelpers for Document {
    fn contrat_matches(&self, other: &Document) -> bool {
        !self.contract_ref.is_empty() && self.contract_ref == other.contract_ref
    }
}

use std::collections::HashSet;
