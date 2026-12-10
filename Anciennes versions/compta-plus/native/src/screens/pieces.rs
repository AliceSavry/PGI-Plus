use crate::app::{App, Screen};
use crate::file_picker::FilePickTarget;
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::RichText;
use std::path::PathBuf;

#[derive(Clone, Copy, PartialEq, Eq)]
enum PieceAction {
    None,
    File,
    Classify,
    Link,
    Download,
    Open,
    Example,
    Ocr,
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour ranger ses justificatifs.", |_ui| {});
        return;
    };
    let mut action = PieceAction::None;
    let mut select: Option<String> = None;
    let mut search = app.pieces.search.clone();

    ui::page_header(
        ui,
        "Pièces",
        "Boîte « À classer », empreintes, versions, liens vers les écritures — consultation dans le volet, sans quitter l'écran.",
        |ui| {
            if primary_button(ui, "Choisir un document").clicked() {
                app.open_document_picker(FilePickTarget::PieceImport);
            }
            if ui::ghost_button(ui, "Importer un exemple").clicked() {
                action = PieceAction::Example;
            }
        },
    );

    if let Some(edu) = (d.type_dossier == TypeDossier::Education).then_some(()) {
        let _ = edu;
        egui::Frame::new()
            .fill(ui::GOLD_SOFT)
            .corner_radius(egui::CornerRadius::same(7))
            .inner_margin(egui::Margin::symmetric(12, 8))
            .show(ui, |ui| {
                ui.label(RichText::new("Simulation : les justificatifs sont fictifs, ne contiennent aucune donnée réelle et ne sont jamais transmis.").size(10.5).color(egui::Color32::from_rgb(124, 89, 30)));
            });
        ui.add_space(8.0);
    }

    ui::card_plain(ui, |ui| {
        ui.horizontal(|ui| {
            if primary_button(ui, "Choisir depuis mon ordinateur").clicked() {
                app.open_document_picker(FilePickTarget::PieceImport);
            }
            if ui::ghost_button(ui, "Choisir depuis GED&ON").clicked() {
                app.open_gedon_picker(FilePickTarget::PieceImport);
            }
            ui.vertical(|ui| {
                ui.label(RichText::new("Parcourir vos dossiers, ou prendre une pièce déjà classée dans GED&ON.").size(10.7).color(INK));
                small(ui, "GED&ON est la future GED de la suite : Compta Plus lit son dépôt local synchronisé, sans réseau. PDF, photo ou fichier texte, copiés dans le dossier et conservés par empreinte SHA-256.");
            });
        });
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("Ou coller un chemin").size(10.1).color(MUTED));
            let field_w = (ui.available_width() - 270.0).clamp(180.0, 460.0);
            ui.add(egui::TextEdit::singleline(&mut app.pieces.path).hint_text("C:\\Users\\…\\facture.pdf").desired_width(field_w));
            if ui::ghost_button(ui, "Importer ce chemin").clicked() {
                action = PieceAction::File;
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.label(RichText::new("Le glisser-déposer fonctionne aussi dans la fenêtre.").size(9.2).color(FAINT));
            });
        });
    });
    ui.add_space(10.0);

    let q = app.pieces.search.to_lowercase();
    let mut pieces: Vec<Piece> = d
        .pieces
        .iter()
        .filter(|p| app.pieces.filter.is_empty() || p.statut == app.pieces.filter)
        .filter(|p| {
            if q.is_empty() {
                return true;
            }
            p.nom.to_lowercase().contains(&q)
                || p.note.to_lowercase().contains(&q)
                || p.sha.contains(&q)
                || p.ecritures.iter().any(|id| {
                    d.ecriture(id)
                        .map(|e| e.libelle.to_lowercase().contains(&q) || e.reference.to_lowercase().contains(&q) || e.numero.to_lowercase().contains(&q))
                        .unwrap_or(false)
                })
        })
        .cloned()
        .collect();
    pieces.sort_by(|a, b| b.date_import.cmp(&a.date_import));
    if app.pieces.selected.is_none() {
        app.pieces.selected = pieces.first().map(|p| p.id.clone());
    }
    let selected = app.pieces
        .selected
        .clone()
        .filter(|id| d.pieces.iter().any(|p| &p.id == id))
        .or_else(|| pieces.first().map(|p| p.id.clone()));

    let total_w = ui.available_width();
    let left_w = (total_w * 0.46).clamp(340.0, 620.0);
    let mut link_target = app.pieces.link_entry.clone();
    let mut note = app.pieces.note.clone();

    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            ui::card(ui, "piece_list", |ui| {
                ui.set_min_height(600.0);
                ui.horizontal(|ui| {
                    h2(ui, "Justificatifs");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, &format!("{}", pieces.len()), Tone::Neutral);
                    });
                });
                ui.add_space(3.0);
                ui.horizontal(|ui| {
                    egui::ComboBox::from_id_salt("piece_filter")
                        .selected_text(if app.pieces.filter.is_empty() { "Toutes" } else if app.pieces.filter == "a_classer" { "À classer" } else { "Classées" })
                        .width(110.0)
                        .show_ui(ui, |ui| {
                            for (v, l) in [("", "Toutes"), ("a_classer", "À classer"), ("classee", "Classées")] {
                                if ui.selectable_label(app.pieces.filter == v, l).clicked() {
                                    app.pieces.filter = v.into();
                                }
                            }
                        });
                    ui.add(
                        egui::TextEdit::singleline(&mut app.pieces.search)
                            .hint_text("Nom, note, écriture, empreinte…")
                            .desired_width(f32::INFINITY),
                    );
                });
                ui.add_space(4.0);
                if pieces.is_empty() {
                    empty_state(ui, "Aucune pièce", "Importez un PDF, une photo ou chargez l'exemple.", |_ui| {});
                } else {
                    egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(560.0).show(ui, |ui| {
                        for p in &pieces {
                            let active = selected.as_deref() == Some(p.id.as_str());
                            let (rect, resp) = ui.allocate_exact_size(egui::vec2(ui.available_width(), 54.0), egui::Sense::click());
                            if active {
                                ui.painter().rect_filled(rect, egui::CornerRadius::same(7), ACCENT_SOFT);
                            } else if resp.hovered() {
                                ui.painter().rect_filled(rect, egui::CornerRadius::same(7), ui::BG);
                            }
                            ui.painter().rect_stroke(
                                egui::Rect::from_min_size(rect.min + egui::vec2(8.0, 10.0), egui::vec2(28.0, 34.0)),
                                egui::CornerRadius::same(3),
                                egui::Stroke::new(1.2, if p.mime == "application/pdf" { RED } else { ACCENT }),
                                egui::StrokeKind::Inside,
                            );
                            ui.painter().text(
                                rect.min + egui::vec2(22.0, 27.0),
                                egui::Align2::CENTER_CENTER,
                                if p.mime == "application/pdf" { "PDF" } else { "IMG" },
                                egui::FontId::proportional(7.5),
                                if p.mime == "application/pdf" { RED } else { ACCENT },
                            );
                            ui.painter().text(
                                rect.min + egui::vec2(46.0, 16.0),
                                egui::Align2::LEFT_CENTER,
                                if p.nom.chars().count() > 42 { format!("{}…", p.nom.chars().take(42).collect::<String>()) } else { p.nom.clone() },
                                egui::FontId::proportional(10.8),
                                ui::INK,
                            );
                            ui.painter().text(
                                rect.min + egui::vec2(46.0, 33.0),
                                egui::Align2::LEFT_CENTER,
                                format!("{} · {} · {} lien(s) · {}", human_size(p.taille), &p.date_import[..10.min(p.date_import.len())], p.ecritures.len(), &p.sha[..8.min(p.sha.len())]),
                                egui::FontId::proportional(8.8),
                                ui::MUTED,
                            );
                            let status = if p.statut == "classee" { "Classée" } else { "À classer" };
                            let col = if p.statut == "classee" { ui::GREEN } else { ui::GOLD };
                            ui.painter().text(
                                rect.right_top() + egui::vec2(-12.0, 18.0),
                                egui::Align2::RIGHT_CENTER,
                                status,
                                egui::FontId::proportional(8.6),
                                col,
                            );
                            if resp.clicked() {
                                select = Some(p.id.clone());
                            }
                        }
                    });
                }
            });
        });
        ui.add_space(12.0);
        ui.allocate_ui_with_layout(
            egui::vec2((total_w - left_w - 12.0).max(360.0), 0.0),
            egui::Layout::top_down(egui::Align::Min),
            |ui| {
                ui.set_max_width((total_w - left_w - 12.0).max(360.0)); ui.set_width((total_w - left_w - 12.0).max(360.0));
                ui::card(ui, "piece_preview", |ui| {
                    ui.set_min_height(600.0);
                    if let Some(id) = &selected {
                        if let Some(p) = d.pieces.iter().find(|p| &p.id == id) {
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    h2(ui, &p.nom);
                                    small(ui, &format!("{} · {} · importé {}", human_size(p.taille), p.mime, &p.date_import[..10.min(p.date_import.len())]));
                                });
                                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                    status_badge(ui, if p.statut == "classee" { "Classée" } else { "À classer" });
                                    if !p.sha.is_empty() {
                                        ui.label(RichText::new(format!("SHA-256 {}", &p.sha[..16])).size(8.3).color(FAINT)).on_hover_text(&p.sha);
                                    }
                                });
                            });
                            ui.add_space(6.0);
                            ui.horizontal(|ui| {
                                if ui::text_button(ui, "Télécharger l'original").clicked() {
                                    action = PieceAction::Download;
                                }
                                if ui::text_button(ui, "Ouvrir l'original").clicked() {
                                    action = PieceAction::Open;
                                }
                                if p.statut != "classee" && ui::text_button(ui, "Classer").clicked() {
                                    action = PieceAction::Classify;
                                }
                                if ui::text_button(ui, "Préparer l'achat (OCR)").clicked() {
                                    action = PieceAction::Ocr;
                                }
                                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                    if ui::text_button(ui, "Voir les écritures liées").clicked() {
                                        if let Some(eid) = p.ecritures.first() {
                                            app.saisie.selected = Some(eid.clone());
                                            app.screen = Screen::Saisie;
                                        }
                                    }
                                });
                            });
                            ui.add_space(6.0);
                            ui.separator();
                            let preview_w = ui.available_width();
                            let preview_h = 330.0;
                            egui::Frame::new()
                                .fill(egui::Color32::from_rgb(247, 245, 253))
                                .corner_radius(egui::CornerRadius::same(7))
                                .inner_margin(egui::Margin::same(8))
                                .show(ui, |ui| {
                                    egui::ScrollArea::both().id_salt("piece-preview").auto_shrink([false, false]).max_height(preview_h).show(ui, |ui| {
                                        draw_preview(app, ui, &d, p, preview_w);
                                    });
                                });
                            ui.add_space(8.0);
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Lier à une écriture").size(10.5).color(MUTED));
                                let current = if !link_target.is_empty() && d.ecritures.iter().any(|e| &e.id == &link_target) { link_target.clone() } else { String::new() };
                                let label = d
                                    .ecriture(&current)
                                    .map(|e| format!("{} — {}", if e.numero.is_empty() { "brouillon" } else { &e.numero }, e.libelle))
                                    .unwrap_or_else(|| "Choisir".into());
                                egui::ComboBox::from_id_salt("piece_link_entry")
                                    .selected_text(RichText::new(label).size(9.8))
                                    .width(290.0)
                                    .show_ui(ui, |ui| {
                                        for e in d.ecritures.iter().filter(|e| e.exercice == app.exo) {
                                            if ui.selectable_label(current == e.id, format!("{} — {}", if e.numero.is_empty() { "brouillon" } else { &e.numero }, e.libelle)).clicked() {
                                                link_target = e.id.clone();
                                            }
                                        }
                                    });
                                if ui::ghost_button(ui, "Lier").clicked() {
                                    action = PieceAction::Link;
                                }
                            });
                            if p.ecritures.is_empty() {
                                small(ui, "Aucune écriture liée. Une même pièce peut couvrir plusieurs écritures, sans dupliquer le fichier.");
                            } else {
                                ui.horizontal_wrapped(|ui| {
                                    small(ui, "Écritures :");
                                    for eid in &p.ecritures {
                                        let label = d.ecriture(eid).map(|e| format!("{} {}", if e.numero.is_empty() { "brouillon" } else { &e.numero }, e.libelle)).unwrap_or_default();
                                        if ui::text_button(ui, &label).clicked() {
                                            app.saisie.selected = Some(eid.clone());
                                            app.screen = Screen::Saisie;
                                        }
                                    }
                                });
                            }
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Note de classement").size(10.0).color(MUTED));
                                ui.add(egui::TextEdit::singleline(&mut note).hint_text("ex. facture BTP — autoliquidation").desired_width(300.0));
                            });
                            if let Some(dom) = p.note.strip_prefix("doublon possible") {
                                ui.label(RichText::new(format!("⚠ Doublon possible{dom} — vérifier avant de classer.")).size(9.5).color(GOLD));
                            }
                        }
                    } else {
                        empty_state(ui, "Aperçu", "Sélectionnez une pièce pour la consulter ici.", |_ui| {});
                    }
                });
            },
        );
    });

    app.pieces.link_entry = link_target;
    app.pieces.note = note;

    // Drag & drop: local files only.
    let dropped = ui.ctx().input(|i| i.raw.dropped_files.clone());
    if !dropped.is_empty() {
        ui.ctx().input_mut(|i| i.raw.dropped_files.clear());
        if let Some(f) = dropped.first() {
            if let Some(path) = &f.path {
                match crate::platform_fs::read(path) {
                    Ok(bytes) => {
                        import_bytes(app, &bytes, path.file_name().and_then(|x| x.to_str()).unwrap_or("document"), "glisser-déposer");
                        app.toast("Pièce importée dans le dossier et conservée localement.", Tone::Green);
                    }
                    Err(e) => app.toast(format!("Fichier illisible : {e}"), Tone::Red),
                }
            }
        }
    }

    match action {
        PieceAction::File => {
            let path = PathBuf::from(&app.pieces.path);
            match crate::platform_fs::read(&path) {
                Ok(bytes) => {
                    let name = path.file_name().and_then(|x| x.to_str()).unwrap_or("document.pdf");
                    import_bytes(app, &bytes, name, "import local");
                    app.toast("Pièce importée. Vérifiez l'empreinte et liez-la à son écriture.", Tone::Green);
                }
                Err(e) => app.toast(format!("Lecture impossible : {e}"), Tone::Red),
            }
        }
        PieceAction::Example => {
            let bytes = crate::pdf::invoice_pdf(&crate::pdf::InvoiceData {
                title: "NOTE DE FRAIS".into(),
                number: "NDF-2025-014".into(),
                date: "18/02/2025".into(),
                due: "18/03/2025".into(),
                seller: "AES — Atelier Électrique & Services".into(),
                seller_details: vec!["14 rue des Artisans, 69003 Lyon".into(), "SIRET 812 345 678 00021".into()],
                buyer: "AES — remboursement interne".into(),
                buyer_details: vec!["Déplacement chantier — Clinique des Tilleuls".into()],
                lines: vec![("Déplacement et repas — chantier".into(), "1".into(), "86,50 €".into(), "0 %".into(), "86,50 €".into())],
                total_ht: "86,50 €".into(),
                total_tva: "0,00 €".into(),
                total_ttc: "86,50 €".into(),
                vat_detail: "Aucune TVA — note interne de démonstration.".into(),
                note: "Pièce fictive de démonstration, à classer puis lier à une écriture.".into(),
            });
            import_bytes(app, &bytes, "note-frais-chantier.pdf", "exemple fictif");
            app.toast("Exemple de justificatif importé.", Tone::Green);
        }
        PieceAction::Classify => {
            if let Some(id) = &selected {
                if let Some(dm) = app.dossier.as_mut() {
                    if let Some(p) = dm.pieces.iter_mut().find(|p| &p.id == id) {
                        p.statut = "classee".into();
                        p.note = app.pieces.note.clone();
                    }
                    let pid = id.clone();
                    dm.audit("classement_piece", &pid, "Pièce classée ; original conservé.");
                }
                app.dirty = true;
                app.save();
                app.toast("Pièce classée.", Tone::Green);
            }
        }
        PieceAction::Link => {
            if let Some(pid) = &selected {
                let eid = &app.pieces.link_entry;
                if !eid.is_empty() {
                    if let Some(dm) = app.dossier.as_mut() {
                        if let Some(p) = dm.pieces.iter_mut().find(|p| &p.id == pid) {
                            if !p.ecritures.contains(eid) {
                                p.ecritures.push(eid.clone());
                            }
                            p.statut = "classee".into();
                        }
                        let audit_pid = pid.clone();
                        dm.audit("liaison_piece", &audit_pid, &format!("Pièce liée à l'écriture {eid}."));
                    }
                    app.dirty = true;
                    app.save();
                    app.toast("Pièce liée à l'écriture ; le fichier n'est pas dupliqué.", Tone::Green);
                }
            }
        }
        PieceAction::Download => {
            if let Some(id) = &selected {
                if let Some(p) = d.pieces.iter().find(|p| &p.id == id) {
                    if let Some(bytes) = app.store.read_document(&d.id, p) {
                        match app.store.export_bytes(&d.id, &format!("{}_{}", short_hash(&p.sha), p.nom), &bytes) {
                            Ok(path) => {
                                app.toast(format!("Original exporté : {}", path.display()), Tone::Green);
                                app.open_external(&path.to_string_lossy());
                            }
                            Err(e) => app.toast(format!("Export impossible : {e}"), Tone::Red),
                        }
                    }
                }
            }
        }
        PieceAction::Open => {
            if let Some(id) = &selected {
                if let Some(p) = d.pieces.iter().find(|p| &p.id == id) {
                    let path = app.store.document_path(&d.id, &p.sha, &p.nom);
                    app.open_external(&path.to_string_lossy());
                }
            }
        }
        PieceAction::Ocr => {
            if let Some(id) = &selected {
                if let Some(p) = d.pieces.iter().find(|p| &p.id == id) {
                    let path = app.store.document_path(&d.id, &p.sha, &p.nom);
                    app.open_ocr();
                    app.ocr.piece_id = p.id.clone();
                    app.ocr.path = path.to_string_lossy().to_string();
                    app.ocr.attach_piece = false;
                    app.analyze_ocr();
                    if app.ocr.error.is_empty() {
                        app.toast("Facture lue par l'OCR local : vérifiez les valeurs proposées.", Tone::Accent);
                    }
                }
            }
        }
        PieceAction::None => {}
    }
    if let Some(id) = select {
        app.pieces.selected = Some(id);
        app.pieces.texture = None;
        app.pieces.pdf = None;
        app.pieces.pdf_sha.clear();
    }
    let _ = search;
    search.clear();
}

pub(crate) fn import_bytes(app: &mut App, bytes: &[u8], name: &str, source: &str) -> bool {
    let Some(d) = app.dossier.as_mut() else { return false };
    let sha = sha256_hex(bytes);
    let duplicate = d.pieces.iter().find(|p| p.sha == sha).map(|p| p.nom.clone());
    let mut p = match app.store.copy_document(&d.id, name, bytes) {
        Ok(p) => p,
        Err(e) => {
            app.toast(format!("Import impossible : {e}"), Tone::Red);
            return false;
        }
    };
    p.id = d.next_id("P");
    p.source = source.into();
    if let Some(dup) = duplicate {
        p.note = format!("doublon possible de {dup} — contenu identique, import distinct conservé");
    }
    let pid = p.id.clone();
    d.pieces.push(p);
    d.audit("import_piece", &pid, &format!("{name} · empreinte {sha}"));
    app.pieces.selected = Some(pid);
    app.pieces.texture = None;
    app.pieces.pdf = None;
    app.pieces.pdf_sha.clear();
    app.dirty = true;
    app.save();
    true
}

fn draw_preview(app: &mut App, ui: &mut egui::Ui, d: &Dossier, p: &Piece, width: f32) {
    if p.mime.starts_with("image/") {
        let need = app.pieces.texture.as_ref().map(|(sha, _)| sha != &p.sha).unwrap_or(true);
        if need {
            if let Some(bytes) = app.store.read_document(&d.id, p) {
                if let Ok(img) = image::load_from_memory(&bytes) {
                    let rgba = img.to_rgba8();
                    let size = [rgba.width() as usize, rgba.height() as usize];
                    let color = egui::ColorImage::from_rgba_unmultiplied(size, rgba.as_raw());
                    let tex = ui.ctx().load_texture(format!("piece-{}", p.sha), color, egui::TextureOptions::LINEAR);
                    app.pieces.texture = Some((p.sha.clone(), tex));
                }
            }
        }
        if let Some((_, tex)) = &app.pieces.texture {
            let avail = width.min(600.0);
            ui.add(egui::Image::new(tex).max_size(egui::vec2(avail, 560.0)).maintain_aspect_ratio(true));
        } else {
            ui.label(RichText::new("Image illisible.").size(11.0).color(RED));
        }
    } else if p.mime == "application/pdf" {
        if app.pieces.pdf_sha != p.sha {
            if let Some(bytes) = app.store.read_document(&d.id, p) {
                app.pieces.pdf = Some(crate::pdf::pdf_text(&bytes));
                app.pieces.pdf_sha = p.sha.clone();
            }
        }
        if let Some(pdf) = &app.pieces.pdf {
            let (rect, _) = ui.allocate_exact_size(egui::vec2(width.min(560.0), pdf.lines.len() as f32 * 13.0 + 34.0), egui::Sense::hover());
            ui.painter().rect_filled(rect, egui::CornerRadius::same(2), egui::Color32::WHITE);
            ui.painter().rect_stroke(rect, egui::CornerRadius::same(2), egui::Stroke::new(1.0, ui::LINE), egui::StrokeKind::Inside);
            let mut y = rect.top() + 16.0;
            ui.painter().text(
                rect.left_top() + egui::vec2(16.0, 10.0),
                egui::Align2::LEFT_TOP,
                &pdf.note,
                egui::FontId::proportional(8.5),
                ui::FAINT,
            );
            for line in &pdf.lines {
                ui.painter().text(
                    egui::pos2(rect.left() + 16.0, y),
                    egui::Align2::LEFT_TOP,
                    if line.chars().count() > 78 { format!("{}…", line.chars().take(78).collect::<String>()) } else { line.clone() },
                    egui::FontId::proportional(8.6),
                    ui::INK,
                );
                y += 13.0;
            }
            ui.label(RichText::new(format!("{} page(s) · aperçu texte ; l'original reste la référence.", pdf.pages)).size(8.8).color(ui::FAINT));
        }
    } else {
        ui.label(RichText::new("Aperçu intégré disponible pour les PDF et les images. Ce format peut être ouvert avec l'application du système.").size(10.5).color(ui::MUTED));
    }
}
