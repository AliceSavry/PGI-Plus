use crate::app::{App, ConfirmAction, ConfirmState, EntryEditor, EditLine, QuickKind, Screen, VentEdit};
use crate::file_picker::FilePickTarget;
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText};
use std::collections::BTreeMap;

/// `row_salt` must identify the row, never the selected value: two lines can
/// legitimately pick the same account (or no supplier at all), and keying the
/// dropdown by its value would give both the same widget id.
pub fn account_combo(ui: &mut egui::Ui, d: &Dossier, value: &mut String, width: f32, row_salt: impl std::hash::Hash) {
    let label = d
        .compte(value)
        .map(|c| format!("{} — {}", c.num, c.libelle))
        .unwrap_or_else(|| if value.is_empty() { "Choisir un compte".into() } else { value.clone() });
    let label = if label.chars().count() > 30 {
        format!("{}…", label.chars().take(30).collect::<String>())
    } else {
        label
    };
    egui::ComboBox::from_id_salt(("acct", row_salt))
        .width(width)
        .selected_text(RichText::new(label).size(10.6))
        .show_ui(ui, |ui| {
            for c in d.comptes.iter().filter(|c| c.actif) {
                if ui.selectable_label(value == &c.num, format!("{} — {}", c.num, c.libelle)).clicked() {
                    *value = c.num.clone();
                }
            }
        });
}

/// See [`account_combo`]: the id is the row's, so two empty supplier cells stay
/// two distinct widgets.
pub fn tiers_combo(ui: &mut egui::Ui, d: &Dossier, value: &mut String, width: f32, row_salt: impl std::hash::Hash) {
    let label = d
        .tiers_by_id(value)
        .map(|t| format!("{} — {}", t.code, t.nom))
        .unwrap_or_else(|| "Aucun".into());
    let label = if label.chars().count() > 24 {
        format!("{}…", label.chars().take(24).collect::<String>())
    } else {
        label
    };
    egui::ComboBox::from_id_salt(("tiers", row_salt))
        .width(width)
        .selected_text(RichText::new(label).size(10.4))
        .show_ui(ui, |ui| {
            if ui.selectable_label(value.is_empty(), "Aucun auxiliaire").clicked() {
                value.clear();
            }
            for t in d.tiers.iter().filter(|t| t.actif) {
                if ui.selectable_label(value == &t.id, format!("{} — {} ({})", t.code, t.nom, t.type_tiers)).clicked() {
                    *value = t.id.clone();
                }
            }
        });
}

#[derive(Clone, PartialEq, Eq)]
enum EditorAction {
    None,
    Save,
    Check,
    Validate,
    Close,
    Remove(String),
    Attach(String),
    ChooseFile,
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez ou créez un dossier depuis l'Accueil.", |_ui| {});
        return;
    };

    let mut open_quick = false;
    let mut new_free = false;
    let mut export = false;
    let mut bulk = false;
    let mut select: Option<String> = None;
    let mut open_editor: Option<String> = None;
    let mut delete: Option<String> = None;
    let mut extourne: Option<String> = None;
    let mut duplicate: Option<String> = None;
    let mut goto_piece: Option<String> = None;
    let mut attach = false;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Saisie");
            ui.add_space(2.0);
            muted(ui, &format!("Journal, brouillon, contrôle et validation — exercice {} · rôle {}", app.exo, d.role().label()));
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Saisie guidée").clicked() {
                open_quick = true;
            }
            if ui::ghost_button(ui, "Saisie au km").clicked() {
                app.screen = Screen::SaisieKm;
            }
            if ui::ghost_button(ui, "Lire un achat (OCR)").clicked() {
                app.open_ocr();
            }
            if ui::ghost_button(ui, "Écriture libre").clicked() {
                new_free = true;
            }
            if ui::ghost_button(ui, "Importer Gestion Plus").clicked() {
                app.open_gp_import();
            }
        });
    });
    ui.add_space(12.0);

    // Glisser-déposer directement dans l'éditeur ouvert : le document est copié
    // et rattaché à l'écriture en cours.
    if let Some(ed) = app.saisie.editor.as_ref() {
        let dropped = ui.ctx().input(|i| i.raw.dropped_files.clone());
        if !dropped.is_empty() {
            ui.ctx().input_mut(|i| i.raw.dropped_files.clear());
            if let Some(path) = dropped.first().and_then(|f| f.path.clone()) {
                let id = ed.id.clone();
                app.attach_document(&id, &path.to_string_lossy());
            }
        }
    }

    if app.saisie.editor.is_some() {
        let mut action = EditorAction::None;
        let mut attach_path = app.saisie.attach_path.clone();
        draw_editor(app, ui, &mut action, &mut attach_path);
        app.saisie.attach_path = attach_path;
        match action {
            EditorAction::Save => {
                let ed = app.saisie.editor.clone().unwrap();
                match persist_editor(app, &ed) {
                    Ok(()) => {
                        app.toast("Brouillon enregistré.", Tone::Accent);
                        let check = app.dossier.as_ref().map(|d| d.check_ecriture(&ed.id));
                        if let Some(c) = check {
                            if let Some(e) = app.saisie.editor.as_mut() {
                                e.errors = c.errors;
                                e.warnings = c.warnings;
                            }
                        }
                    }
                    Err(e) => {
                        if let Some(ed) = app.saisie.editor.as_mut() {
                            ed.errors = vec![e];
                        }
                    }
                }
            }
            EditorAction::Check => {
                let ed = app.saisie.editor.clone().unwrap();
                match persist_editor(app, &ed) {
                    Ok(()) => {
                        if let Some(check) = app.dossier.as_ref().map(|d| d.check_ecriture(&ed.id)) {
                            if let Some(e) = app.saisie.editor.as_mut() {
                                e.errors = check.errors.clone();
                                e.warnings = check.warnings.clone();
                            }
                            app.toast(
                                if check.errors.is_empty() { "Contrôle réussi : l'écriture peut être validée." } else { "Contrôle : des corrections sont nécessaires." },
                                if check.errors.is_empty() { Tone::Green } else { Tone::Red },
                            );
                        }
                    }
                    Err(e) => {
                        if let Some(ed) = app.saisie.editor.as_mut() {
                            ed.errors = vec![e];
                        }
                    }
                }
            }
            EditorAction::Validate => {
                let ed = app.saisie.editor.clone().unwrap();
                match persist_editor(app, &ed) {
                    Ok(()) => {
                        let res = app.dossier.as_mut().map(|d| d.validate_ecriture(&ed.id));
                        match res {
                            Some(Ok(num)) => {
                                app.saisie.editor = None;
                                app.saisie.selected = Some(ed.id.clone());
                                app.toast(format!("Écriture {num} validée."), Tone::Green);
                                app.dirty = true;
                                app.save();
                            }
                            Some(Err(errs)) => {
                                if let Some(e) = app.saisie.editor.as_mut() {
                                    e.errors = errs.clone();
                                }
                                app.toast(format!("Validation refusée : {}", errs.join(" ")), Tone::Red);
                            }
                            None => {}
                        }
                    }
                    Err(e) => {
                        if let Some(ed) = app.saisie.editor.as_mut() {
                            ed.errors = vec![e];
                        }
                    }
                }
            }
            EditorAction::Close => {
                app.saisie.editor = None;
            }
            EditorAction::Remove(id) => {
                if let Some(ed) = app.saisie.editor.as_mut() {
                    if ed.lines.len() > 2 {
                        ed.lines.retain(|l| l.id != id);
                    }
                }
            }
            EditorAction::Attach(path) => {
                if let Some(ed) = app.saisie.editor.as_ref() {
                    let id = ed.id.clone();
                    app.attach_document(&id, &path);
                }
            }
            EditorAction::ChooseFile => {
                if let Some(id) = app.saisie.editor.as_ref().map(|e| e.id.clone()) {
                    app.open_document_picker_for_entry(&id, FilePickTarget::EntryAttach);
                }
            }
            EditorAction::None => {}
        }
        return;
    }

    // Filters
    ui::card_plain(ui, |ui| {
        ui.horizontal(|ui| {
            ui.add(
                egui::TextEdit::singleline(&mut app.saisie.search)
                    .hint_text("Rechercher par numéro, libellé, référence, tiers…")
                    .desired_width(300.0)
                    .frame(false),
            );
            ui.separator();
            ui.label(RichText::new("Journal").size(10.0).color(MUTED));
            egui::ComboBox::from_id_salt("filter_journal")
                .selected_text(if app.saisie.journal.is_empty() { "Tous".to_string() } else { app.saisie.journal.clone() })
                .width(100.0)
                .show_ui(ui, |ui| {
                    if ui.selectable_label(app.saisie.journal.is_empty(), "Tous").clicked() {
                        app.saisie.journal.clear();
                    }
                    for j in &d.journaux {
                        if ui.selectable_label(app.saisie.journal == j.code, format!("{} — {}", j.code, j.libelle)).clicked() {
                            app.saisie.journal = j.code.clone();
                        }
                    }
                });
            ui.label(RichText::new("Statut").size(10.0).color(MUTED));
            egui::ComboBox::from_id_salt("filter_statut")
                .selected_text(if app.saisie.statut.is_empty() { "Tous".to_string() } else if app.saisie.statut == "brouillon" { "Brouillons".into() } else { "Validées".into() })
                .width(105.0)
                .show_ui(ui, |ui| {
                    for (v, l) in [("", "Tous"), ("brouillon", "Brouillons"), ("validee", "Validées")] {
                        if ui.selectable_label(app.saisie.statut == v, l).clicked() {
                            app.saisie.statut = v.into();
                        }
                    }
                });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Exporter CSV").clicked() {
                    export = true;
                }
                if ui::text_button(ui, "Tout valider…").clicked() {
                    bulk = true;
                }
            });
        });
    });
    ui.add_space(10.0);

    let q = app.saisie.search.to_lowercase();
    let mut entries: Vec<&Ecriture> = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == app.exo)
        .filter(|e| app.saisie.journal.is_empty() || e.journal == app.saisie.journal)
        .filter(|e| {
            app.saisie.statut.is_empty()
                || (app.saisie.statut == "brouillon" && e.statut == Statut::Brouillon)
                || (app.saisie.statut == "validee" && e.statut == Statut::Validee)
        })
        .filter(|e| {
            q.is_empty()
                || e.libelle.to_lowercase().contains(&q)
                || e.numero.to_lowercase().contains(&q)
                || e.reference.to_lowercase().contains(&q)
                || d.tiers_by_id(&d.entry_tiers(&e.id)).map(|t| t.nom.to_lowercase().contains(&q)).unwrap_or(false)
        })
        .collect();
    entries.sort_by(|a, b| b.date_compta.cmp(&a.date_compta).then_with(|| b.numero.cmp(&a.numero)));
    let count = entries.len();
    let total_d: Cents = entries.iter().map(|e| d.entry_totals(&e.id).0).sum();
    let total_c: Cents = entries.iter().map(|e| d.entry_totals(&e.id).1).sum();

    if app.saisie.selected.is_none() {
        app.saisie.selected = entries.first().map(|e| e.id.clone());
    }
    let selected = app.saisie.selected.clone().filter(|id| d.ecritures.iter().any(|e| &e.id == id));

    let wide = ui.available_width() > 980.0;
    let total_w = ui.available_width();
    let list_w = if wide { total_w * 0.52 } else { total_w };
    let mut detail_area = |ui: &mut egui::Ui, app: &mut App| {
        if let Some(id) = &selected {
            draw_detail(app, ui, &d, id, &mut open_editor, &mut delete, &mut extourne, &mut duplicate, &mut goto_piece, &mut attach);
        } else {
            ui::empty_state(ui, "Aucune écriture sélectionnée", "Choisissez une ligne ou créez une écriture guidée.", |ui| {
                if primary_button(ui, "Saisie guidée").clicked() {
                    open_quick = true;
                }
            });
        }
    };
    if wide {
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(egui::vec2(list_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_max_width(list_w); ui.set_width(list_w);
                draw_list(ui, &d, &entries, app.saisie.selected.as_deref(), count, total_d, total_c, &mut select);
            });
            ui.add_space(12.0);
            let right_w = (total_w - list_w - 12.0).max(360.0);
            ui.allocate_ui_with_layout(egui::vec2(right_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_max_width(right_w); ui.set_width(right_w);
                detail_area(ui, app);
            });
        });
    } else {
        draw_list(ui, &d, &entries, app.saisie.selected.as_deref(), count, total_d, total_c, &mut select);
        ui.add_space(12.0);
        detail_area(ui, app);
    }

    if let Some(id) = select {
        app.saisie.selected = Some(id);
    }
    if let Some(id) = open_editor {
        app.saisie.editor = Some(editor_from(&d, &id));
    }
    if let Some(id) = delete {
        let label = d.ecriture(&id).map(|e| format!("{} — {}", e.numero, e.libelle)).unwrap_or_default();
        app.confirm = Some(ConfirmState {
            title: "Supprimer ce brouillon ?".into(),
            message: format!("{label}\n\nLe brouillon sera retiré. L'audit conserve la trace de la suppression. Une écriture validée ne peut jamais être supprimée."),
            action: ConfirmAction::DeleteDraft(id),
            confirm_label: "Supprimer le brouillon".into(),
            danger: true,
        });
    }
    if let Some(id) = extourne {
        app.confirm = Some(ConfirmState {
            title: "Extourner l'écriture validée".into(),
            message: "Une écriture inverse sera créée en brouillon, avec un lien vers l'original. L'original reste intact et visible dans le grand livre.".into(),
            action: ConfirmAction::Extourner(id),
            confirm_label: "Créer l'extourne".into(),
            danger: false,
        });
    }
    if let Some(id) = duplicate {
        if let Some(dm) = app.dossier.as_mut() {
            if let Some(new_id) = dm.duplicate_draft(&id) {
                app.saisie.editor = Some(editor_from(dm, &new_id));
                app.toast("Copie en brouillon créée.", Tone::Accent);
            }
        }
    }
    if let Some(piece) = goto_piece {
        app.pieces.selected = Some(piece);
        app.screen = Screen::Pieces;
    }
    if attach {
        if let Some(id) = &selected {
            app.pieces.link_entry = id.clone();
            app.pieces.filter = "a_classer".into();
            if let Some(p) = d.pieces.iter().find(|p| p.statut == "a_classer") {
                app.pieces.selected = Some(p.id.clone());
            }
            app.screen = Screen::Pieces;
            app.toast("Choisissez une pièce à classer, puis « Lier à l'écriture ».", Tone::Accent);
        }
    }
    if open_quick {
        app.open_quick(QuickKind::Od, None);
    }
    if new_free {
        create_free_entry(app);
    }
    if bulk {
        let ids: Vec<String> = entries
            .iter()
            .filter(|e| e.statut == Statut::Brouillon)
            .map(|e| e.id.clone())
            .collect();
        if ids.is_empty() {
            app.toast("Aucun brouillon dans le filtre.", Tone::Gold);
        } else {
            app.confirm = Some(ConfirmState {
                title: "Valider les brouillons du filtre".into(),
                message: format!("{} brouillon(s) vont être contrôlés puis validés. Les écritures refusées resteront en brouillon avec leur motif. La numérotation est attribuée par le moteur, jamais par le formulaire.", ids.len()),
                action: ConfirmAction::BulkValidate(ids),
                confirm_label: "Valider".into(),
                danger: false,
            });
        }
    }
    if export {
        let mut csv = String::from("Date;Numero;Journal;Libelle;Reference;Debit;Credit;Statut\n");
        for e in &entries {
            let (dd, cc) = d.entry_totals(&e.id);
            csv.push_str(&format!(
                "{};{};{};{};{};{};{};{}\n",
                e.date_compta.fr(),
                e.numero,
                e.journal,
                csv_escape(&e.libelle, ';'),
                csv_escape(&e.reference, ';'),
                fmt_money_plain(dd),
                fmt_money_plain(cc),
                e.statut.label()
            ));
        }
        app.export_text(&format!("ecritures_{}.csv", app.exo), &csv);
    }
}

fn draw_list(
    ui: &mut egui::Ui,
    d: &Dossier,
    entries: &[&Ecriture],
    selected: Option<&str>,
    count: usize,
    total_d: Cents,
    total_c: Cents,
    select: &mut Option<String>,
) {
    card(ui, "entry_list", |ui| {
        ui.set_min_height(600.0);
        ui.horizontal(|ui| {
            h2(ui, "Journal des écritures");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &format!("{count}"), Tone::Neutral);
            });
        });
        ui.add_space(2.0);
        small(ui, &format!("Débit {} · Crédit {} · écart {}", fmt_money(total_d), fmt_money(total_c), fmt_money(total_d - total_c)));
        ui.add_space(6.0);
        if entries.is_empty() {
            empty_state(ui, "Aucune écriture", "Modifiez les filtres ou créez une écriture.", |_ui| {});
            return;
        }
        let w = ui.available_width();
        let date_w = 62.0;
        let num_w = 92.0;
        let amount_w = 90.0;
        let status_w = 62.0;
        let label_w = (w - date_w - num_w - amount_w - status_w - 36.0).max(150.0);
        ui.horizontal(|ui| {
            ui.add_sized([date_w, 15.0], egui::Label::new(RichText::new("DATE").size(9.0).color(MUTED).strong()));
            ui.add_sized([num_w, 15.0], egui::Label::new(RichText::new("N° / JOURNAL").size(9.0).color(MUTED).strong()));
            ui::cell(ui, label_w, 15.0, RichText::new("LIBELLÉ / TIERS").size(9.0).color(MUTED).strong());
            ui::cell_right(ui, amount_w, 15.0, RichText::new("MONTANT").size(9.0).color(MUTED).strong());
            ui::cell(ui, status_w, 15.0, RichText::new("STATUT").size(9.0).color(MUTED).strong());
        });
        egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(520.0).show(ui, |ui| {
            for e in entries {
                let active = selected == Some(e.id.as_str());
                let row_rect = ui.available_rect_before_wrap();
                if active {
                    ui.painter().rect_filled(
                        egui::Rect::from_min_size(row_rect.min, egui::vec2(row_rect.width(), 42.0)),
                        egui::CornerRadius::same(6),
                        ACCENT_SOFT,
                    );
                }
                ui.horizontal(|ui| {
                    let date = ui.add_sized([date_w, 40.0], egui::Button::new(RichText::new(e.date_compta.fr()).size(10.2).color(MUTED)).frame(false));
                    if date.clicked() {
                        *select = Some(e.id.clone());
                    }
                    ui.vertical(|ui| {
                        ui.add_sized([num_w, 16.0], egui::Label::new(RichText::new(if e.numero.is_empty() { "brouillon" } else { &e.numero }).size(10.0).color(if e.numero.is_empty() { GOLD } else { MUTED })));
                        ui.add_sized([num_w, 15.0], egui::Label::new(RichText::new(&e.journal).size(9.3).color(FAINT)));
                    });
                    let tiers = d.tiers_by_id(&d.entry_tiers(&e.id)).map(|t| t.nom.clone()).unwrap_or_default();
                    let resp = ui.add_sized(
                        [label_w, 40.0],
                        egui::Label::new(
                            RichText::new(format!("{}{}", e.libelle, if tiers.is_empty() { String::new() } else { format!(" · {tiers}") }))
                                .size(10.8)
                                .color(INK),
                        )
                        .truncate(),
                    );
                    if resp.clicked() {
                        *select = Some(e.id.clone());
                    }
                    let (dd, cc) = d.entry_totals(&e.id);
                    ui::money_cell(ui, amount_w, 40.0, RichText::new(fmt_money(dd.max(cc))).size(10.5).color(INK));
                    ui.allocate_ui_with_layout(egui::vec2(status_w, 40.0), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                        status_badge(ui, e.statut.label());
                    });
                });
                ui.painter().hline(ui.available_rect_before_wrap().x_range(), ui.cursor().top(), egui::Stroke::new(1.0, LINE_SOFT));
            }
        });
    });
}

fn draw_detail(
    app: &mut App,
    ui: &mut egui::Ui,
    d: &Dossier,
    id: &str,
    open_editor: &mut Option<String>,
    delete: &mut Option<String>,
    extourne: &mut Option<String>,
    duplicate: &mut Option<String>,
    goto_piece: &mut Option<String>,
    attach: &mut bool,
) {
    let Some(e) = d.ecriture(id).cloned() else {
        ui::empty_state(ui, "Écriture introuvable", "Elle a peut-être été supprimée.", |_ui| {});
        return;
    };
    card(ui, "entry_detail", |ui| {
        ui.set_min_height(600.0);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    h2(ui, if e.numero.is_empty() { "Écriture en brouillon" } else { &e.numero });
                    status_badge(ui, e.statut.label());
                    if !e.extourne_de.is_empty() {
                        badge(ui, "Extourne", Tone::Gold);
                    }
                });
                small(ui, &format!("{} · {} · {}", e.journal, d.journal(&e.journal).map(|j| j.libelle.clone()).unwrap_or_default(), e.doc_type.label()));
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if e.statut == Statut::Brouillon {
                    if primary_button(ui, "Modifier").clicked() {
                        *open_editor = Some(e.id.clone());
                    }
                } else {
                    if ui::ghost_button(ui, "Extourner").clicked() {
                        *extourne = Some(e.id.clone());
                    }
                    if ui::text_button(ui, "Dupliquer").clicked() {
                        *duplicate = Some(e.id.clone());
                    }
                }
            });
        });
        ui.add_space(7.0);
        if !e.extourne_de.is_empty() {
            ui.label(RichText::new(format!("Cette écriture est l'extourne de {}.", d.ecriture(&e.extourne_de).map(|x| x.numero.clone()).unwrap_or_default())).size(10.2).color(GOLD));
        }
        if !e.extourne_par.is_empty() {
            ui.label(RichText::new(format!("Extournée par {} ; l'original reste conservé.", d.ecriture(&e.extourne_par).map(|x| x.numero.clone()).unwrap_or_default())).size(10.2).color(GOLD));
        }
        egui::Grid::new("entry_meta")
            .num_columns(4)
            .spacing([12.0, 4.0])
            .show(ui, |ui| {
                ui.label(RichText::new("Date opération").size(9.5).color(MUTED));
                ui.label(RichText::new(e.date_op.fr()).size(10.4));
                ui.label(RichText::new("Date pièce").size(9.5).color(MUTED));
                ui.label(RichText::new(e.date_piece.fr()).size(10.4));
                ui.end_row();
                ui.label(RichText::new("Comptabilisation").size(9.5).color(MUTED));
                ui.label(RichText::new(e.date_compta.fr()).size(10.4));
                ui.label(RichText::new("Référence").size(9.5).color(MUTED));
                ui.label(RichText::new(if e.reference.is_empty() { "—" } else { &e.reference }).size(10.4));
                ui.end_row();
                ui.label(RichText::new("Validée par").size(9.5).color(MUTED));
                ui.label(RichText::new(if e.validated_by.is_empty() { "—" } else { &e.validated_by }).size(10.4));
                ui.label(RichText::new("Origine").size(9.5).color(MUTED));
                ui.label(RichText::new(&e.origine).size(10.4));
                ui.end_row();
            });
        ui.add_space(7.0);
        ui.separator();
        let w = ui.available_width();
        // Column widths follow the available width, and each cell keeps its
        // width whatever its text says: a long account or supplier name used
        // to widen its cell and push the debit/credit figures out of line.
        let num_w = w * 0.20;
        let tiers_w = w * 0.16;
        let debit_w = w * 0.14;
        let credit_w = w * 0.14;
        let label_w = (w - num_w - tiers_w - debit_w - credit_w - 22.0 - 45.0).max(60.0);
        ui.horizontal(|ui| {
            ui::cell(ui, num_w, 16.0, RichText::new("COMPTE").size(9.2).color(MUTED).strong());
            ui::cell(ui, tiers_w, 16.0, RichText::new("TIERS").size(9.2).color(MUTED).strong());
            ui::cell(ui, label_w, 16.0, RichText::new("LIBELLÉ").size(9.2).color(MUTED).strong());
            ui::cell_right(ui, debit_w, 16.0, RichText::new("DÉBIT").size(9.2).color(MUTED).strong());
            ui::cell_right(ui, credit_w, 16.0, RichText::new("CRÉDIT").size(9.2).color(MUTED).strong());
            ui::cell(ui, 22.0, 16.0, RichText::new("🔗").size(8.0).color(MUTED));
        });
        let mut dd = 0;
        let mut cc = 0;
        for l in d.lignes_of(&e.id) {
            dd += l.debit;
            cc += l.credit;
            let compte = format!("{} · {}", l.compte, d.compte(&l.compte).map(|c| c.libelle.clone()).unwrap_or_default());
            let tiers = d.tiers_by_id(&l.tiers).map(|t| t.nom.clone()).unwrap_or_else(|| "—".into());
            ui.horizontal(|ui| {
                let (r, g, b) = account_rgb(&l.compte);
                let _ = ui::cell(ui, num_w, 22.0, RichText::new(&compte).size(9.8).color(Color32::from_rgb(r, g, b))).on_hover_text(&compte);
                let _ = ui::cell(ui, tiers_w, 22.0, RichText::new(&tiers).size(9.6).color(MUTED)).on_hover_text(&tiers);
                let _ = ui::cell(ui, label_w, 22.0, RichText::new(&l.libelle).size(9.8).color(INK)).on_hover_text(&l.libelle);
                ui::money_cell(ui, debit_w, 22.0, RichText::new(if l.debit > 0 { fmt_money(l.debit) } else { String::new() }).size(9.8).color(INK));
                ui::money_cell(ui, credit_w, 22.0, RichText::new(if l.credit > 0 { fmt_money(l.credit) } else { String::new() }).size(9.8).color(INK));
                let code = d.letter_code(&l.id);
                ui::cell(ui, 22.0, 22.0, RichText::new(if code.is_empty() { String::new() } else { code }).size(8.8).color(ACCENT_DARK));
            });
        }
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let balanced = dd == cc;
                ui.label(RichText::new(format!("Débit {} = crédit {} · {}", fmt_money(dd), fmt_money(cc), if balanced { "équilibrée" } else { "déséquilibrée" })).size(10.3).color(if balanced { GREEN } else { RED }));
            });
        });

        ui.add_space(7.0);
        let pieces: Vec<Piece> = d
            .pieces
            .iter()
            .filter(|p| p.ecritures.contains(&e.id))
            .cloned()
            .collect();
        ui.horizontal(|ui| {
            ui.label(RichText::new(format!("Justificatifs ({})", pieces.len())).size(11.2).strong());
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Choisir une pièce existante").clicked() {
                    *attach = true;
                }
            });
        });
        ui.horizontal(|ui| {
            if primary_button(ui, "Choisir sur mon ordinateur").clicked() {
                app.open_document_picker_for_entry(&e.id, FilePickTarget::EntryAttach);
            }
            if ui::ghost_button(ui, "Choisir dans GED&ON").clicked() {
                app.open_gedon_picker_for_entry(&e.id, FilePickTarget::EntryAttach);
            }
        });
        ui.horizontal(|ui| {
            ui.label(RichText::new("ou coller un chemin").size(9.4).color(MUTED));
            let field_w = (ui.available_width() - 180.0).max(120.0);
            ui.add_sized(
                [field_w, 24.0],
                egui::TextEdit::singleline(&mut app.saisie.attach_path).hint_text("Chemin d'un PDF ou d'une photo"),
            );
            if ui::text_button(ui, "Joindre ce chemin").clicked() {
                let path = app.saisie.attach_path.clone();
                let eid = e.id.clone();
                app.attach_document(&eid, &path);
            }
        });
        if pieces.is_empty() {
            small(ui, "Aucun document rattaché. Joignez un fichier ici, ou cliquez « Choisir une pièce existante » pour lier une pièce déjà classée.");
        } else {
            for p in &pieces {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("▤").size(12.0).color(ACCENT));
                    ui.label(RichText::new(&p.nom).size(10.4).color(INK));
                    status_badge(ui, if p.statut == "classee" { "Classée" } else { "À classer" });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui::text_button(ui, "Consulter").clicked() {
                            *goto_piece = Some(p.id.clone());
                        }
                    });
                });
            }
        }
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            if e.statut == Statut::Brouillon {
                if ui::text_button(ui, "Supprimer le brouillon…").clicked() {
                    *delete = Some(e.id.clone());
                }
            }
        });
    });
}

fn draw_editor(app: &mut App, ui: &mut egui::Ui, action: &mut EditorAction, attach_path: &mut String) {
    let Some(d) = app.dossier.clone() else { return };
    let ed = app.saisie.editor.as_mut().unwrap();
    let mut add_line = false;
    let mut remove_vent: Option<(usize, usize)> = None;
    let mut add_vent: Option<(usize, String)> = None;
    card(ui, "entry_editor", |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                h2(ui, if ed.is_new { "Nouvelle écriture" } else { "Modifier le brouillon" });
                small(ui, "Le moteur refuse le déséquilibre, les comptes inconnus, les dates hors période et les auxiliaires manquants.");
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if primary_button(ui, "Valider").clicked() {
                    *action = EditorAction::Validate;
                }
                if ui::ghost_button(ui, "Contrôler").clicked() {
                    *action = EditorAction::Check;
                }
                if ui::ghost_button(ui, "Enregistrer").clicked() {
                    *action = EditorAction::Save;
                }
                if ui::text_button(ui, "Fermer").clicked() {
                    *action = EditorAction::Close;
                }
            });
        });
        ui.add_space(8.0);
        egui::Grid::new("editor_header")
            .num_columns(4)
            .spacing([12.0, 6.0])
            .show(ui, |ui| {
                ui.label(RichText::new("Journal").size(10.4).color(MUTED));
                egui::ComboBox::from_id_salt("ed_journal")
                    .selected_text(&ed.journal)
                    .width(110.0)
                    .show_ui(ui, |ui| {
                        for j in d.journaux.iter().filter(|j| j.actif) {
                            if ui.selectable_label(ed.journal == j.code, format!("{} — {}", j.code, j.libelle)).clicked() {
                                ed.journal = j.code.clone();
                            }
                        }
                    });
                ui.label(RichText::new("Date de comptabilisation").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut ed.date).hint_text("2025-01-15").desired_width(120.0));
                ui.end_row();
                ui.label(RichText::new("Libellé").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut ed.libelle).desired_width(360.0));
                ui.label(RichText::new("Référence").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut ed.reference).desired_width(160.0));
                ui.end_row();
                ui.label(RichText::new("Date pièce").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut ed.date_piece).desired_width(120.0));
                ui.label(RichText::new("Exonération / régime").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut ed.exoneration).hint_text("ex. AUTOLIQ, FRANCHISE, EXO").desired_width(160.0));
                ui.end_row();
            });
        ui.add_space(5.0);
        let attached: Vec<Piece> = d.pieces.iter().filter(|p| p.ecritures.contains(&ed.id)).cloned().collect();
        egui::Frame::new()
            .fill(ui::BG)
            .corner_radius(egui::CornerRadius::same(8))
            .inner_margin(egui::Margin::symmetric(10, 7))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("Justificatifs joints ({})", attached.len())).size(10.6).strong());
                    for p in &attached {
                        badge(ui, &p.nom, Tone::Neutral);
                    }
                });
                ui.horizontal(|ui| {
                    if primary_button(ui, "Choisir un document depuis mon ordinateur").clicked() {
                        *action = EditorAction::ChooseFile;
                    }
                });
                ui.horizontal(|ui| {
                    ui.label(RichText::new("ou coller un chemin").size(9.2).color(MUTED));
                    let field_w = (ui.available_width() - 170.0).max(120.0);
                    ui.add_sized(
                        [field_w, 24.0],
                        egui::TextEdit::singleline(attach_path).hint_text("Chemin d'un PDF ou d'une photo"),
                    );
                    if ui::text_button(ui, "Joindre ce chemin").clicked() {
                        *action = EditorAction::Attach(attach_path.clone());
                    }
                });
                ui.label(RichText::new("Le fichier est copié dans le dossier et conservé par empreinte SHA-256. Le glisser-déposer fonctionne aussi dans cet éditeur.").size(8.9).color(FAINT));
            });
        ui.add_space(8.0);
        ui.separator();
        let w = ui.available_width();
        let num_w = 185.0;
        let tiers_w = 150.0;
        let debit_w = 82.0;
        let credit_w = 82.0;
        let tva_w = 105.0;
        let rate_w = 52.0;
        let ax_w = 36.0;
        let label_w = (w - num_w - tiers_w - debit_w - credit_w - tva_w - rate_w - ax_w - 104.0).max(140.0);
        ui.horizontal(|ui| {
            ui.add_sized([num_w, 15.0], egui::Label::new(RichText::new("COMPTE").size(9.0).color(MUTED).strong()));
            ui.add_sized([tiers_w, 15.0], egui::Label::new(RichText::new("TIERS").size(9.0).color(MUTED).strong()));
            ui::cell(ui, label_w, 15.0, RichText::new("LIBELLÉ").size(9.0).color(MUTED).strong());
            ui::cell_right(ui, debit_w, 15.0, RichText::new("DÉBIT").size(9.0).color(MUTED).strong());
            ui::cell_right(ui, credit_w, 15.0, RichText::new("CRÉDIT").size(9.0).color(MUTED).strong());
            ui::cell(ui, tva_w, 15.0, RichText::new("TVA").size(9.0).color(MUTED).strong());
            ui::cell_right(ui, rate_w, 15.0, RichText::new("TAUX").size(9.0).color(MUTED).strong());
            ui.add_sized([ax_w, 15.0], egui::Label::new(RichText::new("ANALY.").size(8.4).color(MUTED).strong()));
        });
        let axis_defs: Vec<(String, String, bool, Vec<(String, String, String)>)> = d
            .axes
            .iter()
            .map(|a| {
                (
                    a.id.clone(),
                    a.libelle.clone(),
                    a.obligatoire,
                    d.sections
                        .iter()
                        .filter(|s| s.axe == a.id && s.actif)
                        .map(|s| (s.id.clone(), s.libelle.clone(), s.projet.clone()))
                        .collect(),
                )
            })
            .collect();
        let mut total_d = 0;
        let mut total_c = 0;
        let mut remove: Option<String> = None;
        for (i, l) in ed.lines.iter_mut().enumerate() {
            total_d += parse_money(&l.debit).unwrap_or(0);
            total_c += parse_money(&l.credit).unwrap_or(0);
            ui.horizontal(|ui| {
                ui.allocate_ui_with_layout(egui::vec2(num_w, 30.0), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                    account_combo(ui, &d, &mut l.compte, num_w - 2.0, (i, l.id.as_str()));
                });
                ui.allocate_ui_with_layout(egui::vec2(tiers_w, 30.0), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                    tiers_combo(ui, &d, &mut l.tiers, tiers_w - 2.0, (i, l.id.as_str()));
                });
                ui.add_sized([label_w, 28.0], egui::TextEdit::singleline(&mut l.libelle).hint_text("Libellé de ligne"));
                ui.add_sized([debit_w, 28.0], egui::TextEdit::singleline(&mut l.debit).hint_text("0,00").horizontal_align(egui::Align::RIGHT));
                ui.add_sized([credit_w, 28.0], egui::TextEdit::singleline(&mut l.credit).hint_text("0,00").horizontal_align(egui::Align::RIGHT));
                egui::ComboBox::from_id_salt(("ed_tva", i, l.id.as_str()))
                    .selected_text(l.tva_kind.label())
                    .width(tva_w - 10.0)
                    .show_ui(ui, |ui| {
                        for k in [TvaKind::Aucune, TvaKind::Collectee, TvaKind::Deductible, TvaKind::Autoliquidee, TvaKind::Exoneree, TvaKind::Franchise, TvaKind::HorsChamp] {
                            if ui.selectable_label(l.tva_kind == k, k.label()).clicked() {
                                l.tva_kind = k;
                            }
                        }
                    });
                ui.add_sized([rate_w, 28.0], egui::TextEdit::singleline(&mut l.rate).hint_text("20").horizontal_align(egui::Align::RIGHT));
                let has_ax = !l.analytique.is_empty();
                let ax_btn = egui::Button::new(RichText::new("AX").size(8.4).color(if has_ax { Color32::WHITE } else { ACCENT_DARK }).strong())
                    .fill(if has_ax { ACCENT } else { ACCENT_SOFT })
                    .corner_radius(egui::CornerRadius::same(5))
                    .min_size(egui::vec2(ax_w - 4.0, 24.0));
                if ui.add(ax_btn).on_hover_text("Ventilation analytique de cette ligne").clicked() {
                    l.show_analytique = !l.show_analytique;
                }
                if ui.add(egui::Button::new(RichText::new("×").size(12.0).color(RED)).frame(false)).on_hover_text("Supprimer la ligne").clicked() {
                    remove = Some(l.id.clone());
                }
            });
            if l.show_analytique || !l.analytique.is_empty() {
                let line_total = parse_money(&l.debit).unwrap_or(0).max(parse_money(&l.credit).unwrap_or(0));
                draw_analytic_panel(ui, l, &d, &axis_defs, line_total, i, &mut remove_vent, &mut add_vent);
            }
        }
        if let Some(id) = remove {
            *action = EditorAction::Remove(id);
        }
        if let Some((line_idx, vent_idx)) = remove_vent {
            if let Some(l) = ed.lines.get_mut(line_idx) {
                if vent_idx < l.analytique.len() {
                    l.analytique.remove(vent_idx);
                }
            }
        }
        if let Some((line_idx, axe_id)) = add_vent {
            let line_total = ed
                .lines
                .get(line_idx)
                .map(|l| parse_money(&l.debit).unwrap_or(0).max(parse_money(&l.credit).unwrap_or(0)))
                .unwrap_or(0);
            if let Some(l) = ed.lines.get_mut(line_idx) {
                let section = axis_defs
                    .iter()
                    .find(|(id, _, _, _)| *id == axe_id)
                    .and_then(|(_, _, _, secs)| secs.first().map(|(id, _, _)| id.clone()))
                    .unwrap_or_default();
                l.analytique.push(crate::app::VentEdit {
                    axe: axe_id,
                    section,
                    montant: if line_total > 0 { fmt_money_plain(line_total) } else { String::new() },
                });
            }
        }
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            if ui::text_button(ui, "+ Ajouter une ligne").clicked() {
                add_line = true;
            }
        });
        ui.label(RichText::new(format!("Débit {} / crédit {} · écart {}", fmt_money(total_d), fmt_money(total_c), fmt_money(total_d - total_c))).size(10.3).color(if total_d == total_c { GREEN } else { RED }));
        if !ed.errors.is_empty() {
            ui.add_space(6.0);
            egui::Frame::new().fill(RED_SOFT).corner_radius(egui::CornerRadius::same(7)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                for e in &ed.errors {
                    ui.label(RichText::new(format!("• {e}")).size(10.2).color(RED));
                }
            });
        }
        if !ed.warnings.is_empty() {
            ui.add_space(6.0);
            egui::Frame::new().fill(GOLD_SOFT).corner_radius(egui::CornerRadius::same(7)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                for e in &ed.warnings {
                    ui.label(RichText::new(format!("• {e}")).size(10.2).color(Color32::from_rgb(124, 89, 30)));
                }
            });
        }
        ui.add_space(6.0);
        ui.label(RichText::new("Ctrl + Entrée valide l'écriture ; Ctrl + S enregistre le dossier.").size(9.2).color(FAINT));
        if ui.input(|i| i.modifiers.command && i.key_pressed(egui::Key::Enter)) {
            *action = EditorAction::Validate;
        }
    });
    if add_line {
        let new_id = app.dossier.as_mut().map(|d| d.next_id("L")).unwrap_or_default();
        if let Some(ed) = app.saisie.editor.as_mut() {
            ed.lines.push(EditLine {
                id: new_id,
                compte: String::new(),
                tiers: String::new(),
                libelle: String::new(),
                debit: String::new(),
                credit: String::new(),
                tva_kind: TvaKind::Aucune,
                rate: String::new(),
                base: String::new(),
                analytique: Vec::new(),
                show_analytique: false,
            });
        }
    }
}

#[allow(clippy::too_many_arguments)]
fn draw_analytic_panel(
    ui: &mut egui::Ui,
    l: &mut EditLine,
    d: &Dossier,
    axis_defs: &[(String, String, bool, Vec<(String, String, String)>)],
    line_total: Cents,
    line_idx: usize,
    remove_vent: &mut Option<(usize, usize)>,
    add_vent: &mut Option<(usize, String)>,
) {
    let eligible: Vec<&(String, String, bool, Vec<(String, String, String)>)> = axis_defs
        .iter()
        .filter(|(id, _, _, _)| {
            d.axes
                .iter()
                .find(|a| a.id == *id)
                .map(|a| a.comptes.iter().any(|p| l.compte.starts_with(p)))
                .unwrap_or(false)
        })
        .collect();
    egui::Frame::new()
        .fill(egui::Color32::from_rgba_unmultiplied(237, 233, 255, 150))
        .corner_radius(egui::CornerRadius::same(7))
        .inner_margin(egui::Margin::symmetric(10, 7))
        .show(ui, |ui| {
            if eligible.is_empty() && l.analytique.is_empty() {
                ui.label(RichText::new("Aucun axe analytique éligible pour ce compte. Vérifiez les comptes autorisés dans Réglages → Analytique.").size(9.4).color(MUTED));
                return;
            }
            ui.horizontal(|ui| {
                ui.label(RichText::new("Ventilation analytique").size(9.8).strong().color(ACCENT_DARK));
                ui.label(RichText::new("Une même ligne peut être répartie sur plusieurs sections du même axe.").size(8.8).color(MUTED));
            });
            let modeles: Vec<(String, String)> = d
                .modeles_analytique
                .iter()
                .filter(|m| eligible.iter().any(|(id, _, _, _)| *id == m.axe))
                .map(|m| (m.id.clone(), m.nom.clone()))
                .collect();
            if !modeles.is_empty() {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Modèle").size(9.0).color(MUTED));
                    let mut chosen: Option<String> = None;
                    egui::ComboBox::from_id_salt(("modele_vent", line_idx, l.id.as_str()))
                        .selected_text(RichText::new("Appliquer un modèle réutilisable…").size(9.2))
                        .width(260.0)
                        .show_ui(ui, |ui| {
                            for (id, nom) in &modeles {
                                if ui.selectable_label(false, nom).clicked() {
                                    chosen = Some(id.clone());
                                }
                            }
                        });
                    if let Some(id) = chosen {
                        match d.appliquer_modele_ventilation(&id, line_total) {
                            Ok(parts) => {
                                if let Some(axe) = parts.first().map(|v| v.axe.clone()) {
                                    l.analytique.retain(|v| v.axe != axe);
                                }
                                for v in parts {
                                    l.analytique.push(VentEdit {
                                        axe: v.axe,
                                        section: v.section,
                                        montant: fmt_money_plain(v.montant),
                                    });
                                }
                            }
                            Err(e) => {
                                ui.label(RichText::new(e).size(8.8).color(RED));
                            }
                        }
                    }
                    ui.label(RichText::new("remplace la ventilation de l'axe, au centime près").size(8.4).color(FAINT));
                });
            }
            let empty_sections: Vec<(String, String, String)> = Vec::new();
            for (j, v) in l.analytique.iter_mut().enumerate() {
                let axis = eligible.iter().find(|(id, _, _, _)| *id == v.axe);
                let (axis_lib, obligatoire, secs) = match axis {
                    Some((_, lib, ob, secs)) => (lib.clone(), *ob, secs),
                    None => (v.axe.clone(), false, &empty_sections),
                };
                ui.horizontal(|ui| {
                    ui.add_space(12.0);
                    ui.add_sized(
                        [110.0, 20.0],
                        egui::Label::new(RichText::new(axis_lib).size(9.4).color(if obligatoire { ACCENT_DARK } else { MUTED })),
                    );
                    let label = secs
                        .iter()
                        .find(|(id, _, _)| *id == v.section)
                        .map(|(_, lib, projet)| if projet.is_empty() { lib.clone() } else { format!("{lib} · {projet}") })
                        .unwrap_or_else(|| "Choisir une section".into());
                    egui::ComboBox::from_id_salt(("vent_sec", line_idx, j))
                        .selected_text(RichText::new(label).size(9.2))
                        .width(220.0)
                        .show_ui(ui, |ui| {
                            for (id, lib, projet) in secs.iter() {
                                let txt = if projet.is_empty() { lib.clone() } else { format!("{lib} · {projet}") };
                                if ui.selectable_label(&v.section == id, txt).clicked() {
                                    v.section = id.clone();
                                }
                            }
                        });
                    ui.label(RichText::new("Montant").size(9.0).color(MUTED));
                    ui.add_sized([90.0, 20.0], egui::TextEdit::singleline(&mut v.montant).hint_text("0,00"));
                    if ui.add(egui::Button::new(RichText::new("×").size(11.0).color(RED)).frame(false)).clicked() {
                        *remove_vent = Some((line_idx, j));
                    }
                });
            }
            ui.horizontal_wrapped(|ui| {
                for (id, lib, _obligatoire, secs) in eligible.iter() {
                    if secs.is_empty() {
                        ui.label(RichText::new(format!("{lib} : ajoutez d'abord une section.")).size(8.8).color(GOLD));
                    } else if ui::text_button(ui, &format!("+ {lib}")).on_hover_text("Ajouter une ventilation sur cet axe").clicked() {
                        *add_vent = Some((line_idx, id.clone()));
                    }
                }
            });
            let mut all_ok = !eligible.is_empty();
            let mut detail = String::new();
            for (id, lib, obligatoire, _) in eligible.iter() {
                let total: Cents = l
                    .analytique
                    .iter()
                    .filter(|v| v.axe == *id)
                    .map(|v| parse_money(&v.montant).unwrap_or(0))
                    .sum();
                if *obligatoire && line_total > 0 && total != line_total {
                    all_ok = false;
                }
                if !detail.is_empty() {
                    detail.push_str(" · ");
                }
                detail.push_str(&format!("{lib} {} / {}", fmt_money(total), fmt_money(line_total)));
            }
            let (text, color) = if l.analytique.is_empty() {
                ("Aucune ventilation saisie", MUTED)
            } else if all_ok {
                ("Ventilation complète par axe", GREEN)
            } else {
                ("Ventilation à compléter : chaque axe doit totaliser la ligne", GOLD)
            };
            ui.label(RichText::new(text).size(8.9).color(color)).on_hover_text(detail);
        });
}

pub(crate) fn editor_from(d: &Dossier, id: &str) -> EntryEditor {
    let e = d.ecriture(id).cloned().unwrap_or_default();
    let lines = d
        .lignes_of(id)
        .iter()
        .map(|l| EditLine {
            id: l.id.clone(),
            compte: l.compte.clone(),
            tiers: l.tiers.clone(),
            libelle: l.libelle.clone(),
            debit: if l.debit == 0 { String::new() } else { fmt_money_plain(l.debit) },
            credit: if l.credit == 0 { String::new() } else { fmt_money_plain(l.credit) },
            tva_kind: l.tva_kind,
            rate: if l.tva_rate == 0 { String::new() } else { format!("{}", l.tva_rate as f64 / 100.0) },
            base: if l.tva_base == 0 { String::new() } else { fmt_money_plain(l.tva_base) },
            analytique: l
                .analytique
                .iter()
                .map(|v| crate::app::VentEdit {
                    axe: v.axe.clone(),
                    section: v.section.clone(),
                    montant: if v.montant == 0 { String::new() } else { fmt_money_plain(v.montant) },
                })
                .collect(),
            show_analytique: false,
        })
        .collect();
    EntryEditor {
        id: id.into(),
        is_new: e.origine == "saisie_libre" && e.statut == Statut::Brouillon && e.numero.is_empty(),
        journal: e.journal,
        date: e.date_compta.iso(),
        date_piece: e.date_piece.iso(),
        libelle: e.libelle,
        reference: e.reference,
        exoneration: e.exoneration,
        lines,
        dirty: false,
        errors: Vec::new(),
        warnings: Vec::new(),
    }
}

fn persist_editor(app: &mut App, ed: &EntryEditor) -> Result<(), String> {
    let date = Date::parse(&ed.date).ok_or("Date de comptabilisation invalide (AAAA-MM-JJ).")?;
    let date_piece = Date::parse(&ed.date_piece).unwrap_or(date);
    let Some(d) = app.dossier.as_mut() else { return Err("Aucun dossier.".into()) };
    let old: BTreeMap<String, Ligne> = d
        .lignes
        .iter()
        .filter(|l| l.ecriture == ed.id)
        .map(|l| (l.id.clone(), l.clone()))
        .collect();
    {
        let e = d.ecriture_mut(&ed.id).ok_or("Écriture introuvable.")?;
        if e.statut != Statut::Brouillon {
            return Err("Une écriture validée ne peut pas être modifiée ; utilisez une extourne.".into());
        }
        e.journal = ed.journal.clone();
        e.date_compta = date;
        e.date_op = date;
        e.date_piece = date_piece;
        e.libelle = if ed.libelle.trim().is_empty() { "Écriture sans libellé".into() } else { ed.libelle.trim().to_string() };
        e.reference = ed.reference.clone();
        e.exoneration = ed.exoneration.clone();
        e.origine = if ed.is_new { "saisie_libre".into() } else { e.origine.clone() };
    }
    d.lignes.retain(|l| l.ecriture != ed.id);
    for (i, l) in ed.lines.iter().enumerate() {
        let debit = parse_money(&l.debit).unwrap_or(0);
        let credit = parse_money(&l.credit).unwrap_or(0);
        let mut line = old.get(&l.id).cloned().unwrap_or_default();
        let new_id = if l.id.is_empty() { d.next_id("L") } else { l.id.clone() };
        line.id = new_id;
        line.ecriture = ed.id.clone();
        line.ordre = i as u32;
        line.compte = l.compte.clone();
        line.tiers = l.tiers.clone();
        line.libelle = l.libelle.clone();
        line.debit = debit;
        line.credit = credit;
        line.tva_kind = l.tva_kind;
        line.tva_rate = parse_rate(&l.rate).unwrap_or(0);
        line.tva_base = parse_money(&l.base).unwrap_or(0);
        line.analytique = l
            .analytique
            .iter()
            .filter_map(|v| {
                let montant = parse_money(&v.montant).unwrap_or(0);
                if v.axe.is_empty() || v.section.is_empty() || montant == 0 {
                    None
                } else {
                    Some(Ventilation {
                        axe: v.axe.clone(),
                        section: v.section.clone(),
                        montant,
                    })
                }
            })
            .collect();
        d.lignes.push(line);
    }
    d.audit("modification_brouillon", &ed.id, "En-tête et lignes mis à jour ; contrôle et validation restent requis.");
    Ok(())
}

fn create_free_entry(app: &mut App) {
    if !app.can_edit() {
        app.toast("Votre rôle ne permet pas de saisir.", Tone::Red);
        return;
    }
    let date = Date::parse(&app.default_quick_date()).unwrap_or(Date::new(2025, 1, 1));
    let Some(d) = app.dossier.as_mut() else { return };
    let id = d.next_id("E");
    let exo = d.exercice_courant.clone();
    d.ecritures.push(Ecriture {
        id: id.clone(),
        journal: "OD".into(),
        exercice: exo,
        date_op: date,
        date_piece: date,
        date_compta: date,
        libelle: "Nouvelle écriture".into(),
        statut: Statut::Brouillon,
        origine: "saisie_libre".into(),
        created_at: now_iso(),
        ..Default::default()
    });
    for (i, compte) in ["606", "512"].iter().enumerate() {
        let lid = d.next_id("L");
        d.lignes.push(Ligne {
            id: lid,
            ecriture: id.clone(),
            ordre: i as u32,
            compte: compte.to_string(),
            ..Default::default()
        });
    }
    d.audit("creation_brouillon", &id, "Écriture libre créée, deux lignes vides.");
    app.saisie.editor = Some(editor_from(d, &id));
    app.saisie.selected = Some(id);
    app.dirty = true;
    app.save();
}
