//! Saisie au km : une grille clavier d'abord, pensée pour enchaîner les lignes
//! sans quitter le clavier. Entrée ajoute une ligne, Ctrl + Entrée valide.

use crate::app::App;
use crate::ui;
use crate::ui::*;
use crate::util::*;
use eframe::egui;
use egui::RichText;

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez ou créez un dossier depuis l'Accueil.", |_ui| {});
        return;
    };
    app.km_fill_defaults();
    let mut create_draft = false;
    let mut create_validate = false;
    let mut add_row = false;
    let mut remove_row: Option<String> = None;
    let mut focus_row: Option<String> = None;
    let mut balance_now = false;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Saisie au km");
            ui.add_space(2.0);
            muted(
                ui,
                "Grille rapide : tapez le compte, le montant, puis Entrée. Les comptes inconnus peuvent être créés à la volée.",
            );
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Créer et valider").clicked() {
                create_validate = true;
            }
            if ghost_button(ui, "Créer le brouillon").clicked() {
                create_draft = true;
            }
            if ui::text_button(ui, "Retour à la liste").clicked() {
                app.screen = crate::app::Screen::Saisie;
            }
        });
    });
    ui.add_space(12.0);

    card(ui, "km_header", |ui| {
        ui.horizontal(|ui| {
            ui.label(RichText::new("Journal").size(10.4).color(MUTED));
            egui::ComboBox::from_id_salt("km_journal")
                .selected_text(&app.km.journal)
                .width(110.0)
                .show_ui(ui, |ui| {
                    for j in d.journaux.iter().filter(|j| j.actif) {
                        if ui.selectable_label(app.km.journal == j.code, format!("{} — {}", j.code, j.libelle)).clicked() {
                            app.km.journal = j.code.clone();
                        }
                    }
                });
            ui.label(RichText::new("Date").size(10.4).color(MUTED));
            ui.add(egui::TextEdit::singleline(&mut app.km.date).hint_text("2025-01-15").desired_width(110.0));
            ui.label(RichText::new("Libellé").size(10.4).color(MUTED));
            ui.add(egui::TextEdit::singleline(&mut app.km.libelle).hint_text("Libellé de l'écriture").desired_width(340.0));
            ui.label(RichText::new("Référence").size(10.4).color(MUTED));
            ui.add(egui::TextEdit::singleline(&mut app.km.reference).hint_text("Pièce").desired_width(130.0));
        });
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            ui.checkbox(
                &mut app.km.auto_create_accounts,
                RichText::new("Créer automatiquement les comptes inconnus (numéro à 2–8 chiffres)").size(10.6),
            );
            if ui::text_button(ui, "Équilibrer sur 471").clicked() {
                balance_now = true;
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.label(
                    RichText::new("Entrée = nouvelle ligne · Tab = champ suivant · Ctrl + Entrée = valider")
                        .size(9.3)
                        .color(FAINT),
                );
            });
        });
    });
    ui.add_space(10.0);

    card(ui, "km_grid", |ui| {
        let w = ui.available_width();
        let num_w = 26.0;
        let acct_w = 80.0;
        let acct_lib_w = 130.0;
        let tiers_w = 82.0;
        let debit_w = 86.0;
        let credit_w = 86.0;
        let actions_w = 58.0;
        let label_w = (w - num_w - acct_w - acct_lib_w - tiers_w - debit_w - credit_w - actions_w - 48.0).max(120.0);
        ui.horizontal(|ui| {
            for (label, width) in [
                ("#", num_w),
                ("COMPTE", acct_w),
                ("INTITULÉ", acct_lib_w),
                ("TIERS", tiers_w),
                ("LIBELLÉ", label_w),
                ("DÉBIT", debit_w),
                ("CRÉDIT", credit_w),
                ("", actions_w),
            ] {
                if label == "DÉBIT" || label == "CRÉDIT" {
                    ui::cell_right(ui, width, 15.0, RichText::new(label).size(9.0).color(MUTED).strong());
                } else {
                    ui::cell(ui, width, 15.0, RichText::new(label).size(9.0).color(MUTED).strong());
                }
            }
        });
        let mut total_d = 0;
        let mut total_c = 0;
        egui::ScrollArea::vertical().id_salt("km_scroll").auto_shrink([false, false]).max_height(430.0).show(ui, |ui| {
            for (i, row) in app.km.rows.iter_mut().enumerate() {
                total_d += parse_money(&row.debit).unwrap_or(0);
                total_c += parse_money(&row.credit).unwrap_or(0);
                ui.push_id(&row.id, |ui| {
                    let mut enter = false;
                    ui.horizontal(|ui| {
                        ui.add_sized(
                            [num_w, 26.0],
                            egui::Label::new(RichText::new(format!("{}", i + 1)).size(9.4).color(FAINT)),
                        );
                        let acct_id = egui::Id::new(("km_acct", &row.id));
                        let acct = ui.add_sized(
                            [acct_w, 26.0],
                            egui::TextEdit::singleline(&mut row.compte)
                                .id(acct_id)
                                .hint_text("606"),
                        );
                        if acct.lost_focus() && ui.input(|k| k.key_pressed(egui::Key::Enter)) {
                            enter = true;
                        }
                        let lib = d.compte(row.compte.trim()).map(|c| c.libelle.clone()).unwrap_or_else(|| {
                            if row.compte.trim().is_empty() { "—".into() } else { "compte inconnu".into() }
                        });
                        ui.add_sized(
                            [acct_lib_w, 26.0],
                            egui::Label::new(RichText::new(lib).size(9.2).color(if d.compte(row.compte.trim()).is_some() { MUTED } else { GOLD })).truncate(),
                        );
                        let tiers = ui.add_sized(
                            [tiers_w, 26.0],
                            egui::TextEdit::singleline(&mut row.tiers).hint_text("code"),
                        );
                        if tiers.lost_focus() && ui.input(|k| k.key_pressed(egui::Key::Enter)) {
                            enter = true;
                        }
                        let label = ui.add_sized(
                            [label_w, 26.0],
                            egui::TextEdit::singleline(&mut row.libelle).hint_text("Libellé de ligne"),
                        );
                        if label.lost_focus() && ui.input(|k| k.key_pressed(egui::Key::Enter)) {
                            enter = true;
                        }
                        let debit = ui.add_sized(
                            [debit_w, 26.0],
                            egui::TextEdit::singleline(&mut row.debit).hint_text("0,00").horizontal_align(egui::Align::RIGHT),
                        );
                        if debit.lost_focus() && ui.input(|k| k.key_pressed(egui::Key::Enter)) {
                            enter = true;
                        }
                        let credit = ui.add_sized(
                            [credit_w, 26.0],
                            egui::TextEdit::singleline(&mut row.credit).hint_text("0,00").horizontal_align(egui::Align::RIGHT),
                        );
                        if credit.lost_focus() && ui.input(|k| k.key_pressed(egui::Key::Enter)) {
                            enter = true;
                        }
                        if ui.add(egui::Button::new(RichText::new("×").size(12.0).color(RED)).frame(false)).on_hover_text("Supprimer la ligne").clicked() {
                            remove_row = Some(row.id.clone());
                        }
                    });
                    if enter {
                        add_row = true;
                    }
                });
            }
        });
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            if ui::text_button(ui, "+ Ajouter une ligne").clicked() {
                add_row = true;
            }
            if app.km.rows.len() > 2 {
                if ui::text_button(ui, "Dupliquer la dernière").clicked() {
                    if let Some(last) = app.km.rows.last().cloned() {
                        app.km.next_row += 1;
                        app.km.rows.push(crate::app::KmRow {
                            id: format!("K{}", app.km.next_row),
                            ..last
                        });
                    }
                }
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let ecart = total_d - total_c;
                ui.label(
                    RichText::new(format!(
                        "Débit {} / crédit {} · écart {}",
                        fmt_money(total_d),
                        fmt_money(total_c),
                        fmt_money(ecart)
                    ))
                    .size(10.4)
                    .color(if ecart == 0 { GREEN } else { RED }),
                );
            });
        });
        if !app.km.msg.is_empty() {
            ui.add_space(5.0);
            small(ui, &app.km.msg);
        }
    });

    if add_row {
        let before = app.km.rows.last().map(|r| r.id.clone());
        app.km_add_row();
        focus_row = app.km.rows.last().map(|r| r.id.clone()).or(before);
    }
    if let Some(id) = remove_row {
        if app.km.rows.len() > 2 {
            app.km.rows.retain(|r| r.id != id);
        }
    }
    if balance_now {
        let ecart = app
            .km
            .rows
            .iter()
            .map(|r| parse_money(&r.debit).unwrap_or(0) - parse_money(&r.credit).unwrap_or(0))
            .sum::<Cents>();
        if ecart != 0 {
            app.km.next_row += 1;
            let mut row = crate::app::KmRow {
                id: format!("K{}", app.km.next_row),
                compte: "471".into(),
                libelle: "Équilibrage — compte d'attente".into(),
                ..Default::default()
            };
            if ecart > 0 {
                row.credit = fmt_money_plain(ecart);
            } else {
                row.debit = fmt_money_plain(-ecart);
            }
            app.km.rows.push(row);
        }
    }
    if let Some(id) = focus_row {
        let rid = egui::Id::new(("km_acct", id));
        ui.memory_mut(|m| m.request_focus(rid));
    }
    if create_draft || create_validate {
        app.km.validate = create_validate;
        let _ = app.km_create();
    }
    if ui.input(|i| i.modifiers.command && i.key_pressed(egui::Key::Enter)) {
        app.km.validate = true;
        let _ = app.km_create();
    }
}
