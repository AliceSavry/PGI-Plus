use crate::platform_fs::VirtualPath;
use crate::app::*;
use crate::model::*;
use crate::store;
use crate::theme::{self, bold, glass, mono, primary_button, secondary_button, ui_text, Palette};
use chrono::Local;
use eframe::egui::{self, Align, Color32, FontFamily, FontId, Layout, RichText, Stroke};
use std::path::PathBuf;
use std::sync::Arc;

fn dim(ctx: &egui::Context) {
    let rect = ctx.screen_rect();
    egui::Area::new(egui::Id::new("modal-dim"))
        .order(egui::Order::Foreground)
        .fixed_pos(rect.min)
        .show(ctx, |ui| {
            ui.allocate_exact_size(rect.size(), egui::Sense::click());
            ui.painter()
                .rect_filled(rect, 0.0, Color32::from_rgba_unmultiplied(18, 20, 36, 82));
        });
}

fn modal_header(ui: &mut egui::Ui, p: &Palette, title: &str, subtitle: &str) {
    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            ui.label(bold(title, 18.0, p.text));
            if !subtitle.is_empty() {
                ui.add_space(2.0);
                ui.label(ui_text(subtitle, 11.5, p.muted));
            }
        });
        ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
            let _ = theme::icon_button(ui, p, "×", "Fermer");
        });
    });
    ui.add_space(12.0);
}

impl App {
    // ---------------------------------------------------------------------
    // Search palette
    // ---------------------------------------------------------------------

    pub fn command_palette(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let mut open = self.command_open;
        let hits = self.command_hits();
        let keywords = keyword_counts(&self.data, self.user());
        egui::Window::new("commande")
            .id(egui::Id::new("command-palette"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_TOP, egui::vec2(0.0, 105.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(700.0).max_width(700.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 44,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(18)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.label(ui_text("⌕", 23.0, p.muted));
                    let response = ui.add(
                        egui::TextEdit::singleline(&mut self.command_query)
                            .hint_text("Rechercher un titre, un client, une référence, un mot-clé…")
                            .font(FontId::new(16.5, FontFamily::Proportional))
                            .frame(false)
                            .desired_width(ui.available_width() - 70.0)
                            .margin(egui::Margin::symmetric(8, 8)),
                    );
                    if self.command_focus {
                        response.request_focus();
                        self.command_focus = false;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ui
                            .add(
                                egui::Button::new(ui_text("Échap", 10.0, p.muted))
                                    .fill(p.surface_alt)
                                    .stroke(Stroke::new(1.0_f32, p.border))
                                    .corner_radius(egui::CornerRadius::same(7)),
                            )
                            .clicked()
                        {
                            open = false;
                        }
                    });
                });
                ui.add_space(7.0);
                ui.painter().hline(
                    ui.available_rect_before_wrap().x_range(),
                    ui.cursor().top(),
                    Stroke::new(1.0_f32, p.border),
                );
                ui.add_space(12.0);
                if self.command_query.trim().is_empty() {
                    ui.label(bold("REPRENDRE UNE PIÈCE", 9.5, p.faint));
                    ui.add_space(5.0);
                    let recent: Vec<Document> = visible_documents(&self.data, self.user())
                        .into_iter()
                        .filter(|d| d.is_open_for_results())
                        .take(4)
                        .cloned()
                        .collect();
                    for doc in recent {
                        self.command_result_row(ui, &doc, "Dernière consultation", true, &mut open);
                    }
                    ui.add_space(12.0);
                    ui.horizontal(|ui| {
                        ui.label(bold("MOTS-CLÉS VISIBLES", 9.5, p.faint));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(ui_text(
                                "Les suggestions respectent vos droits",
                                9.5,
                                p.faint,
                            ));
                        });
                    });
                    ui.add_space(4.0);
                    ui.horizontal_wrapped(|ui| {
                        for (kw, count) in keywords.iter().take(9) {
                            if theme::pill(
                                ui,
                                &p,
                                &format!("{}  {}", kw, count),
                                p.lavender_text,
                                p.lavender,
                            )
                            .clicked()
                            {
                                self.command_query = kw.clone();
                                self.command_focus = true;
                            }
                        }
                    });
                } else {
                    ui.horizontal(|ui| {
                        ui.label(bold(
                            &format!("{} RÉSULTAT{}", hits.len(), if hits.len() > 1 { "S" } else { "" }),
                            9.5,
                            p.faint,
                        ));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(ui_text(
                                "Références exactes d’abord · périmètre autorisé",
                                9.5,
                                p.faint,
                            ));
                        });
                    });
                    ui.add_space(4.0);
                    if hits.is_empty() {
                        egui::Frame::new()
                            .fill(p.surface_alt)
                            .corner_radius(egui::CornerRadius::same(12))
                            .inner_margin(egui::Margin::same(18))
                            .show(ui, |ui| {
                                ui.label(bold("Aucune pièce accessible ne correspond", 12.5, p.text));
                                ui.label(ui_text(
                                    "La recherche ne révèle ni les titres ni les références d’un espace interdit. Vérifiez le périmètre ou demandez un accès nominatif.",
                                    11.0,
                                    p.muted,
                                ));
                            });
                    } else {
                        for (idx, hit) in hits.iter().enumerate() {
                            if let Some(doc) = self.doc(&hit.doc_id).cloned() {
                                let selected = idx == self.command_selected;
                                self.command_hit_row(ui, &doc, hit, selected, &mut open);
                            }
                        }
                    }
                }
                ui.add_space(9.0);
                ui.horizontal(|ui| {
                    shortcut_hint(ui, &p, "↑ ↓", "parcourir");
                    shortcut_hint(ui, &p, "Entrée", "ouvrir");
                    shortcut_hint(ui, &p, "Échap", "fermer");
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(ui_text("Recherche globale · tous les espaces autorisés", 9.5, p.faint));
                    });
                });
            });
        self.command_open = open;
    }

    fn command_result_row(
        &mut self,
        ui: &mut egui::Ui,
        doc: &Document,
        reason: &str,
        keyboard: bool,
        open: &mut bool,
    ) {
        let p = self.palette;
        let response = ui.add(
            egui::Button::new(
                RichText::new(format!(
                    "{}   {}\n{}  ·  {}  ·  {}",
                    doc.type_glyph(),
                    doc.title,
                    doc.doc_type,
                    doc.primary_link_label(),
                    reason
                ))
                .font(FontId::new(11.5, FontFamily::Proportional))
                .color(p.text),
            )
            .fill(Color32::TRANSPARENT)
            .stroke(Stroke::NONE)
            .corner_radius(egui::CornerRadius::same(9))
            .min_size(egui::vec2(ui.available_width(), 45.0)),
        );
        if response.clicked() || (keyboard && false) {
            self.open_doc(&doc.id);
            *open = false;
        }
    }

    fn command_hit_row(
        &mut self,
        ui: &mut egui::Ui,
        doc: &Document,
        hit: &SearchHit,
        selected: bool,
        open: &mut bool,
    ) {
        let p = self.palette;
        let fill = if selected {
            p.lavender
        } else {
            Color32::TRANSPARENT
        };
        let response = ui
            .push_id(("hit", &hit.doc_id), |ui| {
                egui::Frame::new()
                    .fill(fill)
                    .corner_radius(egui::CornerRadius::same(10))
                    .inner_margin(egui::Margin::symmetric(10, 8))
                    .show(ui, |ui| {
                        ui.set_width(ui.available_width());
                        ui.horizontal(|ui| {
                            let accent = type_color(&doc.doc_type, &p);
                            let (r, _) = ui
                                .allocate_exact_size(egui::vec2(32.0, 32.0), egui::Sense::hover());
                            ui.painter()
                                .rect_filled(r, egui::CornerRadius::same(8), accent);
                            ui.painter().text(
                                r.center(),
                                egui::Align2::CENTER_CENTER,
                                doc.type_glyph(),
                                FontId::new(15.0, FontFamily::Proportional),
                                p.text,
                            );
                            ui.vertical(|ui| {
                                ui.label(bold(&doc.title, 11.8, p.text));
                                ui.horizontal_wrapped(|ui| {
                                    ui.label(ui_text(&doc.doc_type, 9.7, p.muted));
                                    ui.label(ui_text("·", 9.7, p.faint));
                                    ui.label(ui_text(&doc.primary_link_label(), 9.7, p.muted));
                                    ui.label(ui_text("·", 9.7, p.faint));
                                    ui.label(ui_text(&hit.reason, 9.7, p.accent));
                                });
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                ui.label(ui_text(
                                    &format!(
                                        "v{}",
                                        doc.latest_version().map(|v| v.number).unwrap_or(0)
                                    ),
                                    9.5,
                                    p.faint,
                                ));
                                theme::status_chip(ui, &p, doc.status);
                            });
                        });
                    });
            })
            .response;
        if response.clicked() || (selected && ui.input(|i| i.key_pressed(egui::Key::Enter))) {
            self.open_doc(&doc.id);
            *open = false;
        }
    }

    // ---------------------------------------------------------------------
    // File picker
    // ---------------------------------------------------------------------

    pub fn file_picker_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut picker) = self.file_picker.take() else {
            return;
        };
        let mut close = false;
        let title = match &picker.purpose {
            PickerPurpose::Deposit => "Choisir un fichier à déposer",
            PickerPurpose::NewVersion(_) => "Choisir le fichier de la nouvelle version",
            PickerPurpose::BackupRestoreCheck => "Choisir un dossier de sauvegarde",
            PickerPurpose::StorageRoot => "Choisir le dossier de données",
        };
        egui::Window::new("file-picker")
            .id(egui::Id::new("file-picker"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .fixed_size([720.0, 540.0])
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(20)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold(title, 18.0, p.text));
                        ui.label(ui_text(
                            "La sélection reste locale. Aucun fichier n’est envoyé à un service externe.",
                            11.0,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        if theme::icon_button(ui, &p, "×", "Fermer").clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if secondary_button(ui, &p, "↑  Dossier parent").clicked() {
                        if let Some(parent) = picker.cwd.parent() {
                            picker.cwd = parent.to_path_buf();
                            picker.selected = None;
                        }
                    }
                    let mut path_text = picker.cwd.display().to_string();
                    let resp = ui.add(
                        egui::TextEdit::singleline(&mut path_text)
                            .desired_width(ui.available_width() - 90.0)
                            .font(FontId::new(11.0, FontFamily::Monospace))
                            .margin(egui::Margin::symmetric(9, 7)),
                    );
                    if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                        let pth = PathBuf::from(path_text);
                        if pth.file_is_dir() {
                            picker.cwd = pth;
                            picker.selected = None;
                        } else {
                            picker.error = Some("Ce chemin n’est pas un dossier accessible.".into());
                        }
                    }
                });
                ui.add_space(6.0);
                let mut filter = picker.filter.clone();
                ui.add(
                    egui::TextEdit::singleline(&mut filter)
                        .hint_text("Filtrer les fichiers par nom…")
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(9, 7)),
                );
                picker.filter = filter;
                ui.add_space(8.0);
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(12))
                    .inner_margin(egui::Margin::same(8))
                    .show(ui, |ui| {
                        ui.set_height(292.0);
                        egui::ScrollArea::vertical()
                            .id_salt("picker-list")
                            .auto_shrink([false, false])
                            .show(ui, |ui| {
                                let entries = crate::platform_fs::read_dir(&picker.cwd);
                                match entries {
                                    Err(err) => {
                                        ui.label(ui_text(
                                            &format!("Dossier inaccessible : {err}"),
                                            11.0,
                                            p.danger,
                                        ));
                                    }
                                    Ok(entries) => {
                                        let mut dirs = Vec::new();
                                        let mut files = Vec::new();
                                        for entry in entries.flatten() {
                                            let path = entry.path();
                                            let name = entry.file_name().to_string_lossy().to_string();
                                            if name.starts_with('.') {
                                                continue;
                                            }
                                            if path.file_is_dir() {
                                                dirs.push((name, path));
                                            } else if path.file_is_file() {
                                                files.push((name, path));
                                            }
                                        }
                                        dirs.sort_by(|a, b| a.0.to_lowercase().cmp(&b.0.to_lowercase()));
                                        files.sort_by(|a, b| a.0.to_lowercase().cmp(&b.0.to_lowercase()));
                                        for (name, path) in dirs {
                                            if ui
                                                .add(
                                                    egui::Button::new(ui_text(
                                                        &format!("▸  {}", name),
                                                        11.5,
                                                        p.text,
                                                    ))
                                                    .fill(Color32::TRANSPARENT)
                                                    .stroke(Stroke::NONE)
                                                    .min_size(egui::vec2(ui.available_width(), 26.0)),
                                                )
                                                .clicked()
                                            {
                                                picker.cwd = path;
                                                picker.selected = None;
                                            }
                                        }
                                        let needle = picker.filter.to_lowercase();
                                        for (name, path) in files {
                                            if !needle.is_empty()
                                                && !name.to_lowercase().contains(&needle)
                                            {
                                                continue;
                                            }
                                            let is_sel = picker.selected.as_deref() == Some(path.as_path());
                                            let fill = if is_sel {
                                                p.lavender
                                            } else {
                                                Color32::TRANSPARENT
                                            };
                                            let ext = path
                                                .extension()
                                                .and_then(|e| e.to_str())
                                                .unwrap_or("")
                                                .to_uppercase();
                                            let response = ui.add(
                                                egui::Button::new(
                                                    RichText::new(format!(
                                                        "▤   {}        {}",
                                                        name,
                                                        ext
                                                    ))
                                                    .font(FontId::new(11.5, FontFamily::Proportional))
                                                    .color(p.text),
                                                )
                                                .fill(fill)
                                                .stroke(Stroke::NONE)
                                                .min_size(egui::vec2(ui.available_width(), 27.0)),
                                            );
                                            if response.clicked() {
                                                picker.selected = Some(path);
                                            }
                                        }
                                        if ui.available_height() > 0.0 {
                                            ui.allocate_space(egui::vec2(ui.available_width(), 2.0));
                                        }
                                    }
                                }
                            });
                    });
                if let Some(err) = &picker.error {
                    ui.add_space(5.0);
                    ui.label(ui_text(err, 11.0, p.danger));
                }
                ui.add_space(8.0);
                let folder_mode = matches!(picker.purpose, PickerPurpose::StorageRoot);
                let chosen = if folder_mode {
                    Some(picker.cwd.clone())
                } else {
                    picker.selected.clone()
                };
                ui.horizontal(|ui| {
                    if folder_mode {
                        ui.label(ui_text(
                            &format!("Dossier : {}", picker.cwd.display()),
                            10.5,
                            p.muted,
                        ));
                    } else if let Some(sel) = &picker.selected {
                        ui.label(ui_text(
                            &format!(
                                "{} · {}",
                                sel.file_name()
                                    .and_then(|n| n.to_str())
                                    .unwrap_or("fichier"),
                                human_size(
                                    crate::platform_fs::metadata(sel).map(|m| m.len()).unwrap_or(0)
                                )
                            ),
                            10.5,
                            p.muted,
                        ));
                    } else {
                        ui.label(ui_text("Aucun fichier sélectionné", 10.5, p.faint));
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let enabled = chosen.is_some();
                        let label = if folder_mode {
                            "Choisir ce dossier"
                        } else {
                            "Choisir ce fichier"
                        };
                        if ui
                            .add_enabled(
                                enabled,
                                egui::Button::new(bold(label, 12.5, p.lavender_text))
                                    .fill(p.lavender)
                                    .stroke(Stroke::new(1.0_f32, p.lavender_strong))
                                    .corner_radius(egui::CornerRadius::same(10))
                                    .min_size(egui::vec2(0.0, 36.0)),
                            )
                            .clicked()
                        {
                            if let Some(path) = chosen.clone() {
                                self.apply_picked_file(&picker.purpose, path);
                                close = true;
                            }
                        }
                        if secondary_button(ui, &p, "Annuler").clicked() {
                            close = true;
                        }
                    });
                });
            });
        if !close {
            self.file_picker = Some(picker);
        }
    }

    pub fn apply_picked_file(&mut self, purpose: &PickerPurpose, path: PathBuf) {
        match purpose {
            PickerPurpose::Deposit => {
                self.add_deposit_file(path);
                if self.screen != Screen::Deposit {
                    self.set_screen(Screen::Deposit);
                }
            }
            PickerPurpose::NewVersion(doc_id) => {
                self.add_new_version(doc_id.clone(), path);
            }
            PickerPurpose::BackupRestoreCheck => {
                let check = self.store.check_backup(&path);
                match check {
                    Ok(msg) => self.toast("Sauvegarde vérifiée", &msg, true),
                    Err(err) => self.toast("Vérification impossible", &err, false),
                }
            }
            PickerPurpose::StorageRoot => {
                let folder = path.display().to_string();
                self.storage_edit = folder.clone();
                if let Some(ob) = &mut self.onboarding {
                    ob.storage_root = folder.clone();
                    ob.write_test = None;
                }
                self.toast(
                    "Dossier sélectionné",
                    "Testez maintenant l’écriture avant de valider : GED&ON vérifie les droits réels du service.",
                    true,
                );
            }
        }
    }

    // ---------------------------------------------------------------------
    // Share
    // ---------------------------------------------------------------------

    pub fn open_share_dialog(&mut self, doc: &Document) {
        if !self.user().can_share() {
            self.toast(
                "Partage non autorisé",
                "Votre rôle ne permet pas de créer un lien pour cette pièce.",
                false,
            );
            return;
        }
        if doc.confidentiality == Confidentiality::RH && !self.user().is_rh() {
            self.toast(
                "Partage refusé",
                "Une pièce RH ne peut être partagée que par un profil RH habilité.",
                false,
            );
            return;
        }
        let Some(version) = doc.latest_version() else {
            self.toast(
                "Aucune version",
                "La pièce n’a pas encore de fichier.",
                false,
            );
            return;
        };
        let now =
            Local::now() + chrono::Duration::hours(self.data.settings.default_share_hours as i64);
        self.share_draft = Some(ShareDraft {
            doc_id: doc.id.clone(),
            version_id: version.id.clone(),
            email: String::new(),
            hours: self.data.settings.default_share_hours,
            download_allowed: true,
            mode: ShareMode::Local,
            expiry_date: now.format("%d/%m/%Y").to_string(),
            expiry_time: now.format("%H:%M").to_string(),
            error: None,
            created: None,
        });
    }

    pub fn share_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut draft) = self.share_draft.take() else {
            return;
        };
        let doc = self.doc(&draft.doc_id).cloned();
        let Some(doc) = doc else {
            return;
        };
        let mut close = false;
        egui::Window::new("share-modal")
            .id(egui::Id::new("share-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(620.0).max_width(620.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("Partager une version précise", 19.0, p.text));
                        ui.label(ui_text(
                            "Lien nominatif, temporaire et révocable. Aucun compte GED&ON requis.",
                            11.2,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        if theme::icon_button(ui, &p, "×", "Fermer").clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(12.0);
                if let Some(share) = &draft.created {
                    egui::Frame::new()
                        .fill(p.success_bg)
                        .stroke(Stroke::new(1.0_f32, p.border))
                        .corner_radius(egui::CornerRadius::same(14))
                        .inner_margin(egui::Margin::same(14))
                        .show(ui, |ui| {
                            ui.label(bold("Lien créé et prêt à être transmis", 13.0, p.success));
                            ui.label(ui_text(
                                "Le code de vérification doit être communiqué séparément du lien.",
                                10.8,
                                p.muted,
                            ));
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    ui.label(bold("LIEN", 9.0, p.faint));
                                    ui.label(mono(
                                        &format!("gedon.local/s/{}", share.token),
                                        11.0,
                                        p.text,
                                    ));
                                });
                                ui.add_space(16.0);
                                ui.vertical(|ui| {
                                    ui.label(bold("CODE À USAGE UNIQUE", 9.0, p.faint));
                                    ui.label(bold(&share.verification_code, 18.0, p.text));
                                });
                            });
                            ui.add_space(5.0);
                            ui.label(ui_text(
                                &format!(
                                    "Expire le {} · {}",
                                    fr_datetime_local(&share.expires_at),
                                    if share.download_allowed { "téléchargement autorisé" } else { "consultation seule" }
                                ),
                                10.5,
                                p.muted,
                            ));
                        });
                    ui.add_space(10.0);
                    ui.label(ui_text(
                        "La révocation met fin aux accès futurs mais ne peut pas retirer une copie déjà téléchargée. La consultation ne garantit pas l’absence de capture d’écran.",
                        10.5,
                        p.muted,
                    ));
                    ui.add_space(10.0);
                    if secondary_button(ui, &p, "Fermer").clicked() {
                        close = true;
                    }
                } else {
                    egui::Frame::new()
                        .fill(p.surface_alt)
                        .corner_radius(egui::CornerRadius::same(12))
                        .inner_margin(egui::Margin::same(10))
                        .show(ui, |ui| {
                            ui.label(bold(&doc.title, 12.0, p.text));
                            let ver = doc.version_by_id(&draft.version_id);
                            ui.label(ui_text(
                                &format!(
                                    "Version {} · {} · {}",
                                    ver.map(|v| v.number).unwrap_or(0),
                                    ver.map(|v| v.original_name.as_str()).unwrap_or("fichier"),
                                    ver.map(|v| human_size(v.size)).unwrap_or_default()
                                ),
                                10.5,
                                p.muted,
                            ));
                        });
                    ui.add_space(10.0);
                    ui.label(bold("DESTINATAIRE", 9.5, p.faint));
                    ui.add(
                        egui::TextEdit::singleline(&mut draft.email)
                            .hint_text("prenom.nom@organisation.fr")
                            .desired_width(ui.available_width())
                            .margin(egui::Margin::symmetric(10, 8)),
                    );
                    ui.add_space(8.0);
                    ui.label(bold("EXPIRATION", 9.5, p.faint));
                    ui.horizontal(|ui| {
                        ui.label(ui_text(
                            &format!("Par défaut {} h", self.data.settings.default_share_hours),
                            10.5,
                            p.muted,
                        ));
                        for hours in [24u32, 48, 72, 168] {
                            let selected = draft.hours == hours;
                            if ui
                                .add(
                                    egui::Button::new(ui_text(
                                        &format!("{} h", hours),
                                        10.5,
                                        if selected { p.lavender_text } else { p.muted },
                                    ))
                                    .fill(if selected { p.lavender } else { p.surface_alt })
                                    .stroke(Stroke::new(1.0_f32, p.border))
                                    .corner_radius(egui::CornerRadius::same(8)),
                                )
                                .clicked()
                            {
                                draft.hours = hours;
                                let t = Local::now() + chrono::Duration::hours(hours as i64);
                                draft.expiry_date = t.format("%d/%m/%Y").to_string();
                                draft.expiry_time = t.format("%H:%M").to_string();
                            }
                        }
                        ui.add(
                            egui::TextEdit::singleline(&mut draft.expiry_date)
                                .desired_width(100.0)
                                .font(FontId::new(10.5, FontFamily::Monospace)),
                        );
                        let mut time = draft.expiry_time.clone();
                        ui.add(
                            egui::TextEdit::singleline(&mut time)
                                .desired_width(58.0)
                                .font(FontId::new(10.5, FontFamily::Monospace)),
                        );
                        draft.expiry_time = time;
                        ui.label(ui_text(&format!("({})", timezone_label()), 9.5, p.faint));
                    });
                    ui.add_space(8.0);
                    ui.checkbox(
                        &mut draft.download_allowed,
                        RichText::new("Autoriser le téléchargement (sinon consultation seule)")
                            .font(FontId::new(11.0, FontFamily::Proportional))
                            .color(p.text),
                    );
                    ui.add_space(8.0);
                    ui.label(bold("DISPONIBILITÉ", 9.5, p.faint));
                    ui.horizontal(|ui| {
                        let local = mode_card(
                            ui,
                            &p,
                            "Lien local",
                            "La pièce reste sur cet hôte. Le lien ne fonctionne que si l’hôte est allumé.",
                            draft.mode == ShareMode::Local,
                            false,
                        );
                        if local.clicked() {
                            self.choose_share_mode(ShareMode::Local);
                        }
                        let temp = mode_card(
                            ui,
                            &p,
                            "Copie temporaire",
                            if self.data.settings.temp_share_configured {
                                "La version est servie par un service HTTPS configuré, sans déplacer l’original."
                            } else {
                                "Non configuré. Aucun connecteur fictif n’est utilisé."
                            },
                            draft.mode == ShareMode::CopieTemporaire,
                            !self.data.settings.temp_share_configured,
                        );
                        if temp.clicked() {
                            self.choose_share_mode(ShareMode::CopieTemporaire);
                        }
                    });
                    if draft.mode == ShareMode::Local {
                        ui.label(ui_text(
                            "Le lien n’est pas joignable hors du réseau local sans accès HTTPS dédié configuré par l’administrateur.",
                            10.0,
                            p.faint,
                        ));
                    }
                    if let Some(err) = &draft.error {
                        ui.add_space(6.0);
                        ui.label(ui_text(err, 10.8, p.danger));
                    }
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        ui.label(ui_text(
                            "Avant création : vérifiez la destinataire, la version et l’expiration.",
                            10.0,
                            p.faint,
                        ));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if primary_button(ui, &p, "Créer le lien nominatif").clicked() {
                                self.share_draft = Some(draft.clone());
                                self.generate_share();
                                if let Some(updated) = self.share_draft.clone() {
                                    draft = updated;
                                }
                            }
                            if secondary_button(ui, &p, "Annuler").clicked() {
                                close = true;
                            }
                        });
                    });
                }
            });
        if !close {
            self.share_draft = Some(draft);
        } else {
            self.share_draft = None;
        }
    }

    pub fn verify_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut verify) = self.verify_share.take() else {
            return;
        };
        let mut close = false;
        egui::Window::new("verify-modal")
            .id(egui::Id::new("verify-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(480.0).max_width(480.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("Ouvrir un lien partagé", 18.0, p.text));
                        ui.label(ui_text(
                            "La destinataire doit prouver qu’elle contrôle l’adresse désignée.",
                            11.0,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        if theme::icon_button(ui, &p, "×", "Fermer").clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(12.0);
                if verify.opened {
                    let doc = self
                        .data
                        .documents
                        .iter()
                        .find(|d| d.shares.iter().any(|s| s.token.eq_ignore_ascii_case(verify.token.trim())))
                        .cloned();
                    if let Some(doc) = doc {
                        let share = doc
                            .shares
                            .iter()
                            .find(|s| s.token.eq_ignore_ascii_case(verify.token.trim()))
                            .cloned();
                        ui.label(ui_text("Vérification réussie", 11.5, p.success));
                        ui.add_space(8.0);
                        egui::Frame::new()
                            .fill(p.surface_alt)
                            .corner_radius(egui::CornerRadius::same(12))
                            .inner_margin(egui::Margin::same(14))
                            .show(ui, |ui| {
                                ui.label(ui_text("PIÈCE PARTAGÉE", 9.0, p.faint));
                                ui.label(bold(&doc.title, 14.0, p.text));
                                ui.label(ui_text(
                                    &format!(
                                        "Version {} · consultable uniquement",
                                        doc.version_by_id(&share.as_ref().map(|s| s.version_id.clone()).unwrap_or_default())
                                            .map(|v| v.number)
                                            .unwrap_or(0)
                                    ),
                                    10.5,
                                    p.muted,
                                ));
                                ui.add_space(8.0);
                                let rect = egui::vec2(ui.available_width(), 120.0);
                                let (r, _) = ui.allocate_exact_size(rect, egui::Sense::hover());
                                ui.painter().rect_filled(r, egui::CornerRadius::same(6), Color32::WHITE);
                                ui.painter().rect_stroke(
                                    r,
                                    egui::CornerRadius::same(6),
                                    Stroke::new(1.0_f32, p.border),
                                    egui::StrokeKind::Inside,
                                );
                                for i in 0..5 {
                                    let y = r.top() + 18.0 + i as f32 * 16.0;
                                    ui.painter().line_segment(
                                        [egui::pos2(r.left() + 18.0, y), egui::pos2(r.right() - 24.0, y)],
                                        Stroke::new(3.0_f32, Color32::from_rgb(236, 239, 245)),
                                    );
                                }
                                ui.label(ui_text(
                                    "Aucune liste de fichiers, aucun accès au dossier parent.",
                                    9.8,
                                    p.faint,
                                ));
                            });
                        ui.add_space(10.0);
                        let download = share.as_ref().map(|s| s.download_allowed).unwrap_or(false);
                        ui.horizontal(|ui| {
                            if download {
                                if primary_button(ui, &p, "Télécharger la version").clicked() {
                                    if let Some(mut s) = share.clone() {
                                        s.downloaded_count += 1;
                                        s.opened_count += 1;
                                        if let Some(d) = self.doc_mut(&doc.id) {
                                            if let Some(target) = d.shares.iter_mut().find(|x| x.id == s.id) {
                                                target.downloaded_count += 1;
                                                target.opened_count += 1;
                                            }
                                        }
                                        self.audit(
                                            "Téléchargement de partage",
                                            &format!("Lien {} · destinataire {}", s.token, s.email),
                                            "Sensible",
                                        );
                                        self.save();
                                        self.toast(
                                            "Téléchargement autorisé",
                                            "Le nom d’origine est restitué. Aucun autre fichier n’est accessible.",
                                            true,
                                        );
                                    }
                                }
                            } else {
                                ui.label(ui_text("Consultation seule — téléchargement désactivé", 10.5, p.warning));
                            }
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                if secondary_button(ui, &p, "Fermer").clicked() {
                                    close = true;
                                }
                            });
                        });
                    }
                } else {
                    ui.label(bold("ADRESSE OU JETON DU LIEN", 9.5, p.faint));
                    ui.add(
                        egui::TextEdit::singleline(&mut verify.token)
                            .hint_text("ged-XXXXXXXXXXXX")
                            .desired_width(ui.available_width())
                            .margin(egui::Margin::symmetric(10, 8)),
                    );
                    ui.add_space(6.0);
                    ui.label(bold("CODE À USAGE UNIQUE", 9.5, p.faint));
                    ui.add(
                        egui::TextEdit::singleline(&mut verify.code)
                            .hint_text("6 chiffres")
                            .desired_width(160.0)
                            .margin(egui::Margin::symmetric(10, 8)),
                    );
                    if let Some(err) = &verify.error {
                        ui.add_space(6.0);
                        ui.label(ui_text(err, 10.8, p.danger));
                    }
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        if primary_button(ui, &p, "Vérifier et ouvrir").clicked() {
                            self.verify_share = Some(verify.clone());
                            self.verify_share_access();
                            if let Some(v) = self.verify_share.clone() {
                                verify = v;
                            }
                        }
                        if secondary_button(ui, &p, "Annuler").clicked() {
                            close = true;
                        }
                    });
                    ui.add_space(8.0);
                    ui.label(ui_text(
                        "Un lien transféré seul ne donne pas accès. L’expiration et la révocation sont contrôlées à chaque ouverture.",
                        10.0,
                        p.faint,
                    ));
                }
            });
        if !close {
            self.verify_share = Some(verify);
        } else {
            self.verify_share = None;
        }
    }

    // ---------------------------------------------------------------------
    // Confirmations
    // ---------------------------------------------------------------------

    pub fn confirm_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(confirm) = self.confirm.take() else {
            return;
        };
        let mut close = false;
        let mut approve = false;
        egui::Window::new("confirm-modal")
            .id(egui::Id::new("confirm-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(500.0).max_width(500.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.label(bold(&confirm.title, 18.0, p.text));
                ui.add_space(7.0);
                ui.label(ui_text(&confirm.body, 11.8, p.muted));
                ui.add_space(14.0);
                if confirm.danger {
                    egui::Frame::new()
                        .fill(p.warning_bg)
                        .corner_radius(egui::CornerRadius::same(10))
                        .inner_margin(egui::Margin::same(10))
                        .show(ui, |ui| {
                            ui.label(ui_text(
                                "Cette action est journalisée. L’objet reste réversible lorsque la loi et les liens de preuve le permettent.",
                                10.5,
                                p.warning,
                            ));
                        });
                    ui.add_space(10.0);
                }
                ui.horizontal(|ui| {
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let label = &confirm.confirm_label;
                        let fill = if confirm.danger { p.danger } else { p.lavender };
                        let fg = if confirm.danger { Color32::WHITE } else { p.lavender_text };
                        if ui
                            .add(
                                egui::Button::new(bold(label, 12.5, fg))
                                    .fill(fill)
                                    .stroke(Stroke::new(1.0_f32, fill))
                                    .corner_radius(egui::CornerRadius::same(10))
                                    .min_size(egui::vec2(0.0, 38.0)),
                            )
                            .clicked()
                        {
                            approve = true;
                        }
                        if secondary_button(ui, &p, "Annuler").clicked() {
                            close = true;
                        }
                    });
                });
            });
        if approve {
            self.apply_confirmation(confirm.action);
        } else if !close {
            self.confirm = Some(confirm);
        }
    }

    fn apply_confirmation(&mut self, action: ConfirmAction) {
        match action {
            ConfirmAction::ReplaceDocument { old_id, new_id } => {
                let old_title;
                if let Some(old) = self.doc_mut(&old_id) {
                    old.status = DocStatus::Remplace;
                    old.replaced_by = Some(new_id.clone());
                    old.updated_at = now_iso();
                    old_title = old.title.clone();
                } else {
                    return;
                }
                let new_title = self
                    .doc(&new_id)
                    .map(|d| d.title.clone())
                    .unwrap_or_default();
                self.audit(
                    "Remplacement confirmé",
                    &format!("{old_title} remplacé par {new_title}. Les liens et partages existants ne sont pas reportés."),
                    "Sensible",
                );
                self.save();
                self.toast(
                    "Pièce remplacée",
                    "L’ancienne pièce reste accessible par ses liens historiques. Aucun partage n’a été reporté.",
                    true,
                );
            }
            ConfirmAction::MoveStorage { new_root } => {
                self.update_storage_root(new_root);
            }
            ConfirmAction::PurgeDocument(id) => {
                let has_proof = self
                    .doc(&id)
                    .map(|d| {
                        d.links
                            .iter()
                            .any(|l| l.module == "Compta Plus" && l.version_id.is_some())
                    })
                    .unwrap_or(false);
                if has_proof {
                    self.toast(
                        "Purge bloquée",
                        "Cette pièce soutient une écriture figée. Elle peut être masquée mais pas purgée.",
                        false,
                    );
                    return;
                }
                if let Some(doc) = self.doc_mut(&id) {
                    doc.status = DocStatus::Archive;
                    doc.updated_at = now_iso();
                }
                self.audit(
                    "Mise à la corbeille",
                    &format!("Pièce {id} archivée de façon réversible."),
                    "Normal",
                );
                self.save();
                self.toast(
                    "Pièce mise à la corbeille",
                    "Elle reste accessible depuis la corbeille de l’administration.",
                    true,
                );
            }
            ConfirmAction::RestoreBackup(path) => {
                let check = self.store.check_backup(std::path::Path::new(&path));
                match check {
                    Ok(msg) => self.toast("Sauvegarde contrôlée", &msg, true),
                    Err(e) => self.toast("Restauration refusée", &e, false),
                }
            }
        }
    }

    // ---------------------------------------------------------------------
    // Business link to accounting
    // ---------------------------------------------------------------------

    pub fn open_link_dialog(&mut self, doc: &Document) {
        if doc.provenance.contains("Référencé") {
            self.toast(
                "Import préalable obligatoire",
                "Une pièce seulement référencée ne peut pas être liée à une écriture. Importez d’abord la pièce dans GED&ON.",
                false,
            );
            return;
        }
        if doc.latest_version().is_none() {
            self.toast(
                "Aucune version",
                "Importez le fichier avant de créer un lien comptable.",
                false,
            );
            return;
        }
        self.link_draft = Some(LinkDraft {
            doc_id: doc.id.clone(),
            entry_id: "ECR-2026-0042".into(),
            label: "Écriture de décembre 2026".into(),
            amount_ht: "1250.00".into(),
            vat: "250.00".into(),
            error: None,
        });
    }

    pub fn link_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut draft) = self.link_draft.take() else {
            return;
        };
        let doc = self.doc(&draft.doc_id).cloned();
        let Some(doc) = doc else { return };
        let mut close = false;
        let ht = parse_cents(&draft.amount_ht);
        let vat = parse_cents(&draft.vat);
        egui::Window::new("link-modal")
            .id(egui::Id::new("link-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(560.0).max_width(560.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("Relier à une écriture comptable", 18.0, p.text));
                        ui.label(ui_text(
                            "Le lien mémorise la version exacte. Compta Plus reste propriétaire de l’écriture.",
                            11.0,
                            p.muted,
                        ));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        if theme::icon_button(ui, &p, "×", "Fermer").clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .corner_radius(egui::CornerRadius::same(12))
                    .inner_margin(egui::Margin::same(11))
                    .show(ui, |ui| {
                        ui.label(bold(&doc.title, 11.5, p.text));
                        ui.label(ui_text(
                            &format!(
                                "Version {} · empreinte {}…",
                                doc.latest_version().map(|v| v.number).unwrap_or(0),
                                doc.latest_version().map(|v| &v.sha256[..12]).unwrap_or("")
                            ),
                            9.8,
                            p.muted,
                        ));
                    });
                ui.add_space(8.0);
                ui.label(bold("ÉCRITURE CIBLE", 9.5, p.faint));
                ui.add(
                    egui::TextEdit::singleline(&mut draft.entry_id)
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(10, 8)),
                );
                ui.label(bold("LIBELLÉ", 9.5, p.faint));
                ui.add(
                    egui::TextEdit::singleline(&mut draft.label)
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(10, 8)),
                );
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(bold("MONTANT HT (€)", 9.0, p.faint));
                        ui.add(
                            egui::TextEdit::singleline(&mut draft.amount_ht)
                                .desired_width(130.0)
                                .font(FontId::new(11.0, FontFamily::Monospace)),
                        );
                    });
                    ui.vertical(|ui| {
                        ui.label(bold("TVA (€)", 9.0, p.faint));
                        ui.add(
                            egui::TextEdit::singleline(&mut draft.vat)
                                .desired_width(110.0)
                                .font(FontId::new(11.0, FontFamily::Monospace)),
                        );
                    });
                    ui.vertical(|ui| {
                        ui.add_space(16.0);
                        let total = ht.saturating_add(vat);
                        ui.label(bold(&format!("TTC  {} €", cents_to_fr(total)), 12.0, p.text));
                        ui.label(ui_text("Calcul en centimes, sans flottant", 9.0, p.faint));
                    });
                });
                if let Some(err) = &draft.error {
                    ui.label(ui_text(err, 10.5, p.danger));
                }
                ui.add_space(9.0);
                ui.horizontal(|ui| {
                    if primary_button(ui, &p, "Créer le lien").clicked() {
                        if draft.entry_id.trim().len() < 4 {
                            draft.error = Some("Identifiant d’écriture trop court.".into());
                        } else if ht == 0 {
                            draft.error = Some("Le montant HT doit être supérieur à zéro.".into());
                        } else {
                            let version = doc.latest_version().cloned();
                            if let (Some(d), Some(v)) = (self.doc_mut(&doc.id), version) {
                                d.links.push(BusinessLink {
                                    id: format!("lnk-{}", &uuid::Uuid::new_v4().to_string()[..8]),
                                    module: "Compta Plus".into(),
                                    entity_type: "ecriture".into(),
                                    entity_id: draft.entry_id.trim().to_string(),
                                    label: draft.label.trim().to_string(),
                                    role: "Justificatif comptable".into(),
                                    version_id: Some(v.id.clone()),
                                });
                                d.updated_at = now_iso();
                            }
                            self.audit(
                                "Lien comptable",
                                &format!(
                                    "{} relié à {} · version figée",
                                    doc.title, draft.entry_id
                                ),
                                "Normal",
                            );
                            self.save();
                            self.toast(
                                "Lien comptable créé",
                                "L’écriture ouvre désormais la version exacte de la pièce.",
                                true,
                            );
                            close = true;
                        }
                    }
                    if secondary_button(ui, &p, "Annuler").clicked() {
                        close = true;
                    }
                });
            });
        if !close {
            self.link_draft = Some(draft);
        } else {
            self.link_draft = None;
        }
    }

    // ---------------------------------------------------------------------
    // Correction request
    // ---------------------------------------------------------------------

    pub fn correction_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut draft) = self.correction.take() else {
            return;
        };
        let doc_title = self
            .doc(&draft.doc_id)
            .map(|d| d.title.clone())
            .unwrap_or_default();
        let mut close = false;
        egui::Window::new("correction-modal")
            .id(egui::Id::new("correction-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(500.0)
            .max_width(500.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.label(bold("Demander une correction", 18.0, p.text));
                ui.label(ui_text(&doc_title, 11.0, p.muted));
                ui.add_space(10.0);
                ui.label(bold("MOTIF TRANSMIS", 9.5, p.faint));
                ui.add(
                    egui::TextEdit::multiline(&mut draft.reason)
                        .hint_text("Décrivez précisément ce qui doit être corrigé…")
                        .desired_rows(4)
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::same(10)),
                );
                ui.add_space(9.0);
                ui.horizontal(|ui| {
                    if primary_button(ui, &p, "Envoyer la demande").clicked() {
                        if draft.reason.trim().len() < 4 {
                            self.toast(
                                "Motif trop court",
                                "Précisez la correction attendue.",
                                false,
                            );
                        } else {
                            if let Some(doc) = self.doc_mut(&draft.doc_id) {
                                doc.status = DocStatus::AClasser;
                                doc.updated_at = now_iso();
                            }
                            self.audit(
                                "Correction demandée",
                                &format!("{} · motif : {}", doc_title, draft.reason.trim()),
                                "Normal",
                            );
                            self.save();
                            self.toast(
                                "Correction demandée",
                                "La version validée précédente reste conservée dans l’historique.",
                                true,
                            );
                            close = true;
                        }
                    }
                    if secondary_button(ui, &p, "Annuler").clicked() {
                        close = true;
                    }
                });
            });
        if !close {
            self.correction = Some(draft);
        } else {
            self.correction = None;
        }
    }

    // ---------------------------------------------------------------------
    // New document / onboarding / help
    // ---------------------------------------------------------------------

    pub fn new_document_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut dialog) = self.new_document.take() else {
            return;
        };
        let mut close = false;
        let mut create = false;
        egui::Window::new("new-document")
            .id(egui::Id::new("new-document"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(560.0).max_width(560.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.label(bold("Créer dans un atelier", 18.0, p.text));
                ui.label(ui_text(
                    "La création passera par le même formulaire de classement et les mêmes droits que tout dépôt.",
                    11.0,
                    p.muted,
                ));
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    for (kind, label, desc) in [
                        ("WordCraft", "WordCraft", "Document texte"),
                        ("Gridcraft", "Gridcraft", "Classeur"),
                        ("Deckcraft", "Deckcraft", "Présentation"),
                        ("PDFCraft", "PDFCraft", "Assemblage PDF"),
                    ] {
                        let selected = dialog.kind == kind;
                        let resp = ui.add(
                            egui::Button::new(
                                RichText::new(format!("{}\n{}", label, desc))
                                    .font(FontId::new(11.0, FontFamily::Proportional))
                                    .color(if selected { p.lavender_text } else { p.text }),
                            )
                            .fill(if selected { p.lavender } else { p.surface_alt })
                            .stroke(Stroke::new(
                                1.0,
                                if selected { p.lavender_strong } else { p.border },
                            ))
                            .corner_radius(egui::CornerRadius::same(11))
                            .min_size(egui::vec2(114.0, 58.0)),
                        );
                        if resp.clicked() {
                            dialog.kind = kind.to_string();
                        }
                    }
                });
                ui.add_space(10.0);
                ui.label(bold("TITRE DE LA PIÈCE", 9.5, p.faint));
                ui.add(
                    egui::TextEdit::singleline(&mut dialog.title)
                        .hint_text("Ex. Courrier d’accompagnement 2027")
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(10, 8)),
                );
                ui.label(bold("CLIENT / ADHÉRENT", 9.5, p.faint));
                ui.add(
                    egui::TextEdit::singleline(&mut dialog.client)
                        .hint_text("Laisser vide pour déposer dans À classer")
                        .desired_width(ui.available_width())
                        .margin(egui::Margin::symmetric(10, 8)),
                );
                ui.add_space(10.0);
                ui.horizontal(|ui| {
                    if primary_button(ui, &p, "Ouvrir l’atelier").clicked() {
                        if dialog.title.trim().is_empty() {
                            self.toast("Titre requis", "Saisissez un titre pour le brouillon.", false);
                        } else {
                            create = true;
                        }
                    }
                    if secondary_button(ui, &p, "Annuler").clicked() {
                        close = true;
                    }
                });
            });
        if create {
            self.workshops
                .new_draft(&dialog.kind, &dialog.title, &dialog.client);
            self.set_screen(Screen::Workshops);
        } else if !close {
            self.new_document = Some(dialog);
        }
    }

    /// Finishes the first-launch assistant. A protected folder never blocks the
    /// installation: the app switches to a folder it has just proved writable
    /// and explains why, without touching the person's chosen path first.
    fn complete_onboarding(&mut self, ob: &Onboarding) {
        self.data.settings.install_mode = ob.mode;
        self.data.settings.server_url = ob.server_url.clone();
        let mut storage_choice = None;
        if ob.mode != InstallMode::ClientSeul {
            let wanted = if ob.storage_root.trim().is_empty() {
                store::recommended_library_root().display().to_string()
            } else {
                ob.storage_root.trim().to_string()
            };
            let effective = match store::probe_write(std::path::Path::new(&wanted)) {
                Ok(folder) => folder.display().to_string(),
                Err(err) => {
                    let recommended = store::recommended_library_root();
                    let fallback = store::probe_write(&recommended)
                        .map(|p| p.display().to_string())
                        .unwrap_or_else(|_| self.store.library_root.display().to_string());
                    let short = err.split(". ").next().unwrap_or(&err).to_string();
                    storage_choice = Some(format!(
                        "Le dossier choisi n’a pas pu être utilisé ({short}). GED&ON a enregistré les données dans un dossier accessible : « {fallback} ». Vous pouvez le changer dans Paramètres → Stockage."
                    ));
                    fallback
                }
            };
            self.data.settings.storage_root = effective.clone();
            self.store.library_root = PathBuf::from(&effective);
            self.storage_edit = effective;
        }
        self.data.settings.onboarding_done = true;
        self.storage_notice = storage_choice.clone();
        self.audit(
            "Premier lancement",
            &format!("Mode {} configuré.", ob.mode.label()),
            "Normal",
        );
        self.save();
        match storage_choice {
            Some(detail) => {
                self.toast("Installation prête — stockage accessible", &detail, true)
            }
            None => self.toast(
                "Installation prête",
                "Les données de démonstration sont fictives et peuvent être remplacées.",
                true,
            ),
        }
    }

    pub fn onboarding_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let Some(mut ob) = self.onboarding.take() else {
            return;
        };
        let mut close = false;
        egui::Window::new("onboarding")
            .id(egui::Id::new("onboarding"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(800.0).max_width(800.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 24],
                        blur: 54,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(24)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    theme::draw_logo(ui, 38.0);
                    ui.vertical(|ui| {
                        ui.label(bold("Bienvenue dans GED&ON Plus", 20.0, p.text));
                        ui.label(ui_text(
                            "Choisissez le mode d’installation. Les trois modes partagent les mêmes règles et le même format de sauvegarde.",
                            11.5,
                            p.muted,
                        ));
                    });
                });
                ui.add_space(15.0);
                ui.horizontal(|ui| {
                    for (mode, title, desc) in [
                        (
                            InstallMode::Monoposte,
                            "Monoposte",
                            "Interface + service local sur ce poste. Fonctionne hors ligne.",
                        ),
                        (
                            InstallMode::ClientSeul,
                            "Client seul",
                            "Se connecte à un serveur GED&ON. Le serveur reste l’autorité.",
                        ),
                        (
                            InstallMode::ServeurSeul,
                            "Serveur seul",
                            "Service partagé, sur réseau privé, sans interface obligatoire.",
                        ),
                    ] {
                        let selected = ob.mode == mode;
                        let resp = ui.add_sized(
                            egui::vec2(244.0, 94.0),
                            egui::Button::new(
                                RichText::new(format!("{}\n\n{}", title, desc))
                                    .font(FontId::new(11.0, FontFamily::Proportional))
                                    .color(if selected { p.lavender_text } else { p.text }),
                            )
                            .fill(if selected { p.lavender } else { p.surface_alt })
                            .stroke(Stroke::new(
                                1.0,
                                if selected { p.lavender_strong } else { p.border },
                            ))
                            .corner_radius(egui::CornerRadius::same(12))
                            .wrap(),
                        );
                        if resp.clicked() {
                            ob.mode = mode;
                        }
                    }
                });
                ui.add_space(13.0);
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .stroke(Stroke::new(1.0_f32, p.border))
                    .corner_radius(egui::CornerRadius::same(13))
                    .inner_margin(egui::Margin::same(14))
                    .show(ui, |ui| {
                        if ob.mode == InstallMode::ClientSeul {
                            ui.label(bold("ADRESSE DU SERVEUR", 9.5, p.faint));
                            ui.add(
                                egui::TextEdit::singleline(&mut ob.server_url)
                                    .desired_width(ui.available_width())
                                    .margin(egui::Margin::symmetric(10, 8)),
                            );
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                #[cfg(target_arch = "wasm32")]
                                ui.label(ui_text("Cette édition fonctionne en monoposte dans le navigateur.", 10.5, p.muted));
                                #[cfg(not(target_arch = "wasm32"))]
                                if secondary_button(ui, &p, "Tester la connexion").clicked() {
                                    let url = ob.server_url.clone();
                                    let addr = url
                                        .trim_start_matches("https://")
                                        .trim_start_matches("http://")
                                        .trim_end_matches('/');
                                    let result = std::net::TcpStream::connect_timeout(
                                        &addr
                                            .parse()
                                            .unwrap_or_else(|_| "127.0.0.1:8787".parse().unwrap()),
                                        std::time::Duration::from_secs(2),
                                    );
                                    ob.connection_test = Some(match result {
                                        Ok(_) => "Connexion TCP établie. L’authentification nominative sera demandée.".into(),
                                        Err(e) => format!("Connexion impossible : {e}. Vérifiez l’adresse et le réseau privé."),
                                    });
                                }
                                if let Some(result) = &ob.connection_test {
                                    let ok = result.starts_with("Connexion TCP");
                                    ui.label(ui_text(result, 10.5, if ok { p.success } else { p.danger }));
                                }
                            });
                        } else {
                            if ob.storage_root.trim().is_empty() {
                                ob.storage_root =
                                    store::recommended_library_root().display().to_string();
                            }
                            ui.label(bold(
                                "RÉPERTOIRE DE LA BIBLIOTHÈQUE (FICHIERS)",
                                9.5,
                                p.faint,
                            ));
                            ui.horizontal(|ui| {
                                ui.add(
                                    egui::TextEdit::singleline(&mut ob.storage_root)
                                        .desired_width(ui.available_width() - 118.0)
                                        .font(FontId::new(10.5, FontFamily::Monospace))
                                        .margin(egui::Margin::symmetric(10, 8)),
                                );
                                if secondary_button(ui, &p, "Parcourir…").clicked() {
                                    self.open_file_picker(PickerPurpose::StorageRoot);
                                }
                            });
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                if secondary_button(ui, &p, "Tester l’écriture").clicked() {
                                    ob.write_test = Some(match store::probe_write(
                                        std::path::Path::new(ob.storage_root.trim()),
                                    ) {
                                        Ok(_) => "Droits vérifiés : le service peut écrire dans ce dossier.".into(),
                                        Err(e) => format!("Écriture impossible : {e}"),
                                    });
                                }
                                if secondary_button(ui, &p, "Utiliser le dossier recommandé").clicked()
                                {
                                    let recommended = store::recommended_library_root();
                                    ob.storage_root = recommended.display().to_string();
                                    ob.write_test = Some(match store::probe_write(&recommended) {
                                        Ok(_) => "Droits vérifiés : le service peut écrire dans ce dossier.".into(),
                                        Err(e) => format!("Écriture impossible : {e}"),
                                    });
                                }
                                if let Some(result) = &ob.write_test {
                                    let ok = result.starts_with("Droits vérifiés");
                                    let protected = result.contains("protège")
                                        || result.contains("Accès refusé")
                                        || result.contains("refusé l’accès");
                                    let label = if ok {
                                        " ✓ Droits vérifiés"
                                    } else if protected {
                                        " ! Dossier protégé par le système"
                                    } else {
                                        " ! Écriture impossible"
                                    };
                                    ui.label(ui_text(
                                        label,
                                        10.5,
                                        if ok { p.success } else { p.warning },
                                    ));
                                }
                            });
                            if let Some(result) = ob.write_test.clone() {
                                if !result.starts_with("Droits vérifiés") {
                                    let protected = result.contains("protège")
                                        || result.contains("Accès refusé")
                                        || result.contains("refusé l’accès");
                                    egui::Frame::new()
                                        .fill(p.warning_bg)
                                        .stroke(Stroke::new(1.0_f32, p.warning))
                                        .corner_radius(egui::CornerRadius::same(9))
                                        .inner_margin(egui::Margin::symmetric(10, 8))
                                        .show(ui, |ui| {
                                            ui.label(bold(
                                                if protected {
                                                    if cfg!(target_os = "windows") {
                                                        "Windows protège ce dossier"
                                                    } else if cfg!(target_os = "macos") {
                                                        "macOS protège ce dossier"
                                                    } else {
                                                        "Le système protège ce dossier"
                                                    }
                                                } else {
                                                    "Ce dossier ne peut pas être utilisé"
                                                },
                                                10.4,
                                                p.text,
                                            ));
                                            ui.label(ui_text(
                                                result
                                                    .strip_prefix("Écriture impossible : ")
                                                    .unwrap_or(&result),
                                                9.8,
                                                p.muted,
                                            ));
                                            ui.label(ui_text(
                                                if protected {
                                                    "GED&ON ne contourne pas cette protection. Rien n’a été déplacé ni supprimé ; votre choix de dossier reste en mémoire. Utilisez le dossier recommandé, ou autorisez GED&ON dans les réglages de sécurité du système."
                                                } else {
                                                    "Votre choix n’est pas perdu : vérifiez le chemin, l’espace libre ou le volume, puis réessayez. Vous pouvez aussi utiliser le dossier recommandé."
                                                },
                                                9.6,
                                                p.muted,
                                            ));
                                            ui.add_space(5.0);
                                            ui.horizontal(|ui| {
                                                if primary_button(
                                                    ui,
                                                    &p,
                                                    "Continuer avec le dossier recommandé",
                                                )
                                                .clicked()
                                                {
                                                    ob.storage_root = store::recommended_library_root()
                                                        .display()
                                                        .to_string();
                                                    self.complete_onboarding(&ob);
                                                    close = true;
                                                }
                                                #[cfg(target_os = "windows")]
                                                if secondary_button(ui, &p, "Sécurité Windows").clicked()
                                                {
                                                    match crate::trust::open_windows_security() {
                                                        Ok(()) => self.toast(
                                                            "Sécurité Windows ouverte",
                                                            "Vous seul pouvez autoriser GED&ON dans « Accès contrôlé aux dossiers ».",
                                                            true,
                                                        ),
                                                        Err(err) => {
                                                            self.toast("Ouverture impossible", &err, false)
                                                        }
                                                    }
                                                }
                                            });
                                        });
                                }
                            }
                            ui.add_space(4.0);
                            ui.label(ui_text(
                                &format!(
                                    "Dossier recommandé sur cet ordinateur : {}",
                                    store::recommended_library_root().display()
                                ),
                                9.4,
                                p.faint,
                            ));
                        }
                    });
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    ui.label(ui_text(
                        &format!(
                            "Aucun envoi automatique. Version {} · Confiance système dans Paramètres.",
                            env!("CARGO_PKG_VERSION")
                        ),
                        10.0,
                        p.faint,
                    ));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let write_failed = ob
                            .write_test
                            .as_deref()
                            .map(|result| !result.starts_with("Droits vérifiés"))
                            .unwrap_or(false);
                        let finish_label = if write_failed && ob.mode != InstallMode::ClientSeul {
                            "Terminer avec le dossier recommandé"
                        } else {
                            "Terminer l’installation"
                        };
                        if primary_button(ui, &p, finish_label).clicked() {
                            self.complete_onboarding(&ob);
                            close = true;
                        }
                    });
                });
            });
        if !close {
            self.onboarding = Some(ob);
        }
    }

    pub fn help_modal(&mut self, ctx: &egui::Context) {
        let p = self.palette;
        dim(ctx);
        let mut close = false;
        egui::Window::new("help-modal")
            .id(egui::Id::new("help-modal"))
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .movable(false)
            .resizable(false)
            .collapsible(false)
            .title_bar(false)
            .min_width(660.0).max_width(660.0)
            .frame(
                egui::Frame::new()
                    .fill(p.surface)
                    .stroke(Stroke::new(1.0_f32, p.border_strong))
                    .corner_radius(egui::CornerRadius::same(18))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 18],
                        blur: 42,
                        spread: 2,
                        color: p.shadow,
                    })
                    .inner_margin(egui::Margin::same(22)),
            )
            .show(ctx, |ui| {
                ui.horizontal(|ui| {
                    ui.label(bold("Guide de prise en main", 19.0, p.text));
                    ui.with_layout(Layout::right_to_left(Align::Min), |ui| {
                        if theme::icon_button(ui, &p, "×", "Fermer").clicked() {
                            close = true;
                        }
                    });
                });
                ui.label(ui_text(
                    "Le parcours V1 complet : déposer, classer, soumettre, approuver, relier et retrouver.",
                    11.2,
                    p.muted,
                ));
                ui.add_space(12.0);
                let steps = [
                    ("1", "Déposer une pièce", "Glissez un PDF ou utilisez Nouveau dépôt. Le fichier est copié dans le répertoire contrôlé, l’empreinte est vérifiée, la fiche reste À classer tant que le classement n’est pas confirmé."),
                    ("2", "Classer et relier", "Choisissez client, dossier, type, année et liens métier. Les champs incertains restent « À confirmer ». Aucun classement définitif n’est publié avant validation."),
                    ("3", "Valider une version", "Soumettez la version courante. Un valideur approuve cette version précise ou demande une correction. Une nouvelle version n’hérite jamais de l’approbation."),
                    ("4", "Partager sans élargir les droits", "Le lien nominatif est limité à une version, expire par défaut en 24 h, exige un code et journalise les ouvertures."),
                    ("5", "Retrouver", "⌘K cherche titres, mots-clés, références, clients et texte extrait dans votre périmètre uniquement. Les pièces remplacées sont exclues par défaut."),
                ];
                for (num, title, body) in steps {
                    ui.horizontal(|ui| {
                        let (r, _) = ui.allocate_exact_size(egui::vec2(28.0, 28.0), egui::Sense::hover());
                        ui.painter().circle_filled(r.center(), 14.0, p.lavender);
                        ui.painter().text(
                            r.center(),
                            egui::Align2::CENTER_CENTER,
                            num,
                            FontId::new(12.0, FontFamily::Name(Arc::from(theme::FONT_BOLD))),
                            p.lavender_text,
                        );
                        ui.vertical(|ui| {
                            ui.label(bold(title, 12.5, p.text));
                            ui.label(ui_text(body, 10.8, p.muted));
                        });
                    });
                    ui.add_space(4.0);
                }
                ui.add_space(8.0);
                egui::Frame::new()
                    .fill(p.surface_alt)
                    .corner_radius(egui::CornerRadius::same(10))
                    .inner_margin(egui::Margin::same(10))
                    .show(ui, |ui| {
                        ui.label(ui_text(
                            "Raccourcis · ⌘K recherche · ⌘N dépôt · Échap ferme · ↑↓ puis Entrée dans la recherche. Mode contraste et réduction des animations dans Paramètres → Apparence.",
                            10.3,
                            p.muted,
                        ));
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            if secondary_button(ui, &p, "Confiance et signature").clicked() {
                                self.settings_tab = 5;
                                self.set_screen(Screen::Settings);
                                close = true;
                            }
                            ui.label(ui_text(
                                "Le système peut avertir au premier lancement : vérifiez l’empreinte avant d’autoriser l’application.",
                                9.6,
                                p.faint,
                            ));
                        });
                    });
            });
        self.show_help = !close;
    }
}

fn shortcut_hint(ui: &mut egui::Ui, p: &Palette, key: &str, label: &str) {
    egui::Frame::new()
        .fill(p.surface_alt)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(6))
        .inner_margin(egui::Margin::symmetric(6, 2))
        .show(ui, |ui| {
            ui.label(ui_text(key, 9.5, p.muted));
        });
    ui.label(ui_text(label, 9.5, p.faint));
    ui.add_space(6.0);
}

fn mode_card(
    ui: &mut egui::Ui,
    p: &Palette,
    title: &str,
    desc: &str,
    selected: bool,
    disabled: bool,
) -> egui::Response {
    let fill = if selected { p.lavender } else { p.surface_alt };
    let mut frame = egui::Frame::new()
        .fill(fill)
        .stroke(Stroke::new(
            1.0,
            if selected {
                p.lavender_strong
            } else {
                p.border
            },
        ))
        .corner_radius(egui::CornerRadius::same(11))
        .inner_margin(egui::Margin::same(10));
    if disabled {
        frame = frame.fill(p.surface_alt);
    }
    let response = frame
        .show(ui, |ui| {
            ui.set_width(252.0);
            ui.label(bold(title, 11.5, if disabled { p.faint } else { p.text }));
            ui.label(ui_text(desc, 9.7, p.muted));
        })
        .response;
    let response = response.interact(if disabled {
        egui::Sense::hover()
    } else {
        egui::Sense::click()
    });
    response.on_hover_cursor(if disabled {
        egui::CursorIcon::NotAllowed
    } else {
        egui::CursorIcon::PointingHand
    })
}

fn parse_cents(input: &str) -> i64 {
    let cleaned = input.replace(' ', "").replace(',', ".");
    let mut parts = cleaned.split('.');
    let euros: i64 = parts.next().unwrap_or("0").parse().unwrap_or(0);
    let cents_str = parts.next().unwrap_or("0");
    let cents: i64 = format!("{:0<2}", &cents_str[..cents_str.len().min(2)])
        .parse()
        .unwrap_or(0);
    euros.saturating_mul(100).saturating_add(cents)
}

fn cents_to_fr(cents: i64) -> String {
    format!("{},{:02}", cents / 100, cents % 100)
}
