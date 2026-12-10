use crate::app::{App, ConfirmAction, ConfirmState};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::RichText;
use std::collections::{BTreeMap, BTreeSet};

#[derive(Clone, Copy, PartialEq, Eq)]
enum Action {
    None,
    NewTiers,
    Suggest,
    Letter,
    Unletter,
    OpenEntry,
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour consulter ses tiers.", |_ui| {});
        return;
    };
    let mut action = Action::None;
    let mut nav_entry: Option<String> = None;
    let mut switch_tab: Option<usize> = None;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Tiers");
            ui.add_space(2.0);
            muted(ui, "Auxiliaires clients et fournisseurs, lettrage, reste dû et balance âgée.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if ui::ghost_button(ui, "Nouveau tiers").clicked() {
                app.tiers.add_open = true;
            }
        });
    });
    ui.add_space(10.0);

    ui.horizontal(|ui| {
        for (i, label) in ["Tiers", "Lettrage", "Balance âgée"].iter().enumerate() {
            let active = app.tiers.tab == i;
            let r = ui.add(
                egui::Button::new(RichText::new(*label).size(12.0).color(if active { ACCENT_DARK } else { MUTED }))
                    .fill(if active { ACCENT_SOFT } else { egui::Color32::TRANSPARENT })
                    .stroke(if active { egui::Stroke::new(1.0, egui::Color32::from_rgb(198, 224, 218)) } else { egui::Stroke::NONE })
                    .corner_radius(egui::CornerRadius::same(7)),
            );
            if r.clicked() {
                switch_tab = Some(i);
            }
        }
    });
    if let Some(t) = switch_tab {
        app.tiers.tab = t;
        app.tiers.letter_lines.clear();
    }
    ui.add_space(8.0);

    if app.tiers.add_open {
        ui::card(ui, "new_tiers", |ui| {
            ui.horizontal(|ui| {
                h3(ui, "Nouveau tiers");
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui::text_button(ui, "Fermer").clicked() {
                        app.tiers.add_open = false;
                    }
                });
            });
            ui.horizontal(|ui| {
                ui.label(RichText::new("Code").size(10.3).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.tiers.new_code).hint_text("CLI003").desired_width(90.0));
                ui.label(RichText::new("Nom").size(10.3).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.tiers.new_nom).hint_text("Nom du tiers").desired_width(220.0));
                ui.label(RichText::new("Type").size(10.3).color(MUTED));
                egui::ComboBox::from_id_salt("new_tiers_type")
                    .selected_text(["Client", "Fournisseur", "Autre"][app.tiers.new_type.min(2)])
                    .width(100.0)
                    .show_ui(ui, |ui| {
                        for (i, l) in ["Client", "Fournisseur", "Autre"].iter().enumerate() {
                            if ui.selectable_label(app.tiers.new_type == i, *l).clicked() {
                                app.tiers.new_type = i;
                            }
                        }
                    });
                ui.label(RichText::new("Compte").size(10.3).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.tiers.new_compte).hint_text("411 / 401").desired_width(70.0));
                if primary_button(ui, "Créer").clicked() {
                    action = Action::NewTiers;
                }
            });
            small(ui, "Un auxiliaire peut porter un libellé identique à un autre, jamais le même identifiant dans le dossier.");
        });
        ui.add_space(10.0);
    }

    match app.tiers.tab {
        0 => tiers_tab(app, ui, &d, &mut nav_entry),
        1 => lettrage_tab(app, ui, &d, &mut action, &mut nav_entry),
        _ => aging_tab(app, ui, &d, &mut nav_entry),
    }

    if let Some(id) = nav_entry {
        app.saisie.selected = Some(id);
        app.screen = crate::app::Screen::Saisie;
    }
    match action {
        Action::NewTiers => {
            if !app.tiers.new_code.trim().is_empty() && !app.tiers.new_nom.trim().is_empty() {
                if app.tiers.new_code.trim().is_empty() {
                    app.toast("Code tiers obligatoire.", Tone::Red);
                } else if let Some(dm) = app.dossier.as_mut() {
                    if dm.tiers.iter().any(|t| t.code.eq_ignore_ascii_case(app.tiers.new_code.trim())) {
                        app.toast("Ce code existe déjà dans ce dossier.", Tone::Red);
                    } else {
                        let id = dm.next_id("T");
                        let code = app.tiers.new_code.trim().to_string();
                        let nom = app.tiers.new_nom.trim().to_string();
                        let typ = ["client", "fournisseur", "autre"][app.tiers.new_type.min(2)];
                        let compte = if app.tiers.new_compte.trim().is_empty() {
                            if typ == "fournisseur" { "401" } else { "411" }.to_string()
                        } else {
                            app.tiers.new_compte.trim().to_string()
                        };
                        dm.tiers.push(Tiers {
                            id: id.clone(),
                            code: code.clone(),
                            nom: nom.clone(),
                            type_tiers: typ.into(),
                            compte,
                            email: String::new(),
                            actif: true,
                            siret: String::new(),
                            compte_charge: if typ == "fournisseur" { "606".into() } else { String::new() },
                            tva_rate: if typ == "fournisseur" { 2000 } else { 0 },
                        });
                        dm.audit("creation_tiers", &code, &nom);
                        app.tiers.selected = id;
                        app.tiers.add_open = false;
                        app.tiers.new_code.clear();
                        app.tiers.new_nom.clear();
                        app.dirty = true;
                        app.save();
                        app.toast("Tiers créé dans ce dossier uniquement.", Tone::Green);
                    }
                }
            } else {
                app.toast("Renseignez le code et le nom du tiers.", Tone::Gold);
            }
        }
        _ => {}
    }
}

fn tiers_tab(app: &mut App, ui: &mut egui::Ui, d: &Dossier, nav_entry: &mut Option<String>) {
    let q = app.tiers.search.to_lowercase();
    let mut list: Vec<Tiers> = d
        .tiers
        .iter()
        .filter(|t| q.is_empty() || t.nom.to_lowercase().contains(&q) || t.code.to_lowercase().contains(&q))
        .cloned()
        .collect();
    list.sort_by(|a, b| a.code.cmp(&b.code));
    if app.tiers.selected.is_empty() {
        app.tiers.selected = list.first().map(|t| t.id.clone()).unwrap_or_default();
    }
    let selected = d.tiers_by_id(&app.tiers.selected).cloned();
    let total_w = ui.available_width();
    let left_w = (total_w * 0.42).clamp(320.0, 520.0);
    let mut select = String::new();
    let mut request_letter = false;
    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            ui::card(ui, "tiers_list", |ui| {
                ui.set_min_height(560.0);
                ui.horizontal(|ui| {
                    h2(ui, "Auxiliaires");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, &format!("{}", list.len()), Tone::Neutral);
                    });
                });
                ui.add(egui::TextEdit::singleline(&mut app.tiers.search).hint_text("Rechercher un code ou un nom…").desired_width(f32::INFINITY));
                ui.add_space(4.0);
                egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(520.0).show(ui, |ui| {
                    for t in &list {
                        let active = app.tiers.selected == t.id;
                        let (rect, resp) = ui.allocate_exact_size(egui::vec2(ui.available_width(), 52.0), egui::Sense::click());
                        if active {
                            ui.painter().rect_filled(rect, egui::CornerRadius::same(7), ACCENT_SOFT);
                        } else if resp.hovered() {
                            ui.painter().rect_filled(rect, egui::CornerRadius::same(7), ui::BG);
                        }
                        ui.painter().circle_filled(rect.min + egui::vec2(18.0, 26.0), 12.0, if t.type_tiers == "client" { ui::BLUE_SOFT } else { ui::GOLD_SOFT });
                        ui.painter().text(
                            rect.min + egui::vec2(18.0, 26.0),
                            egui::Align2::CENTER_CENTER,
                            t.code.chars().take(2).collect::<String>(),
                            egui::FontId::proportional(8.5),
                            if t.type_tiers == "client" { ui::ACCENT } else { egui::Color32::from_rgb(124, 89, 30) },
                        );
                        ui.painter().text(rect.min + egui::vec2(38.0, 17.0), egui::Align2::LEFT_CENTER, &t.nom, egui::FontId::proportional(10.8), ui::INK);
                        let (deb, cred) = d.tiers_balance(&app.exo, &t.id);
                        ui.painter().text(rect.min + egui::vec2(38.0, 33.0), egui::Align2::LEFT_CENTER, format!("{} · {} · solde {}", t.code, t.type_tiers, fmt_money(deb - cred)), egui::FontId::proportional(8.6), ui::MUTED);
                        let due: Cents = d.open_items(&app.exo, &t.id).iter().filter(|i| i.reste > 0).map(|i| i.reste).sum();
                        ui.painter().text(rect.right_top() + egui::vec2(-12.0, 26.0), egui::Align2::RIGHT_CENTER, fmt_money(due), egui::FontId::proportional(10.0), if due > 0 { ui::INK } else { ui::MUTED });
                        if resp.clicked() {
                            select = t.id.clone();
                        }
                    }
                });
            });
        });
        ui.add_space(12.0);
        ui.allocate_ui_with_layout(egui::vec2((total_w - left_w - 12.0).max(360.0), 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width((total_w - left_w - 12.0).max(360.0)); ui.set_width((total_w - left_w - 12.0).max(360.0));
            ui::card(ui, "tiers_detail", |ui| {
                ui.set_min_height(560.0);
                if let Some(t) = &selected {
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            h2(ui, &t.nom);
                            small(ui, &format!("{} · {} · compte {}", t.code, t.type_tiers, t.compte));
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui::ghost_button(ui, "Lettrer ses pièces").clicked() {
                                request_letter = true;
                            }
                        });
                    });
                    let (deb, cred) = d.tiers_balance(&app.exo, &t.id);
                    let solde = deb - cred;
                    let items = d.open_items(&app.exo, &t.id);
                    let due: Cents = items.iter().filter(|i| i.reste > 0).map(|i| i.reste).sum();
                    ui.add_space(7.0);
                    egui::Frame::new()
                        .fill(ui::BG)
                        .corner_radius(egui::CornerRadius::same(8))
                        .inner_margin(egui::Margin::symmetric(12, 9))
                        .show(ui, |ui| {
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    small(ui, "SOLDE AUXILIAIRE");
                                    ui.label(RichText::new(fmt_money(solde)).size(16.0).strong().color(INK));
                                });
                                ui.add_space(24.0);
                                ui.vertical(|ui| {
                                    small(ui, "RESTE DÛ");
                                    ui.label(RichText::new(fmt_money(due)).size(16.0).strong().color(if due > 0 { GOLD } else { GREEN }));
                                });
                                ui.add_space(24.0);
                                ui.vertical(|ui| {
                                    small(ui, "PIÈCES OUVERTES");
                                    ui.label(RichText::new(format!("{}", items.len())).size(16.0).strong().color(INK));
                                });
                            });
                        });
                    ui.add_space(8.0);
                    h3(ui, "Pièces ouvertes");
                    if items.is_empty() {
                        small(ui, "Aucune pièce ouverte : tout est lettré ou réglé.");
                    } else {
                        egui::Grid::new("tiers_items").num_columns(5).spacing([10.0, 6.0]).show(ui, |ui| {
                            for h in ["Date", "Pièce", "Échéance", "Reste dû", "Lettrage"] {
                                ui.label(RichText::new(h).size(9.0).color(MUTED).strong());
                            }
                            ui.end_row();
                            for i in &items {
                                ui.label(RichText::new(i.date.fr()).size(9.7).color(MUTED));
                                let resp = ui.add(egui::Button::new(RichText::new(&i.numero).size(9.7).color(ui::ACCENT_DARK)).frame(false));
                                if resp.clicked() {
                                    *nav_entry = Some(i.ecriture.clone());
                                }
                                ui.label(RichText::new(i.echeance.fr()).size(9.7).color(if i.echeance < Date::parse(&now_iso()[..10]).unwrap_or(Date::new(2025, 1, 1)) { RED } else { MUTED }));
                                ui.label(RichText::new(fmt_money(i.reste)).size(9.7).color(INK));
                                ui.label(RichText::new(if i.code.is_empty() { "—".into() } else { i.code.clone() }).size(9.3).color(if i.code.is_empty() { FAINT } else { ACCENT_DARK }));
                                ui.end_row();
                            }
                        });
                    }
                    ui.add_space(8.0);
                    h3(ui, "Dernières lignes");
                    egui::Grid::new("tiers_lines").num_columns(4).striped(true).spacing([10.0, 5.0]).show(ui, |ui| {
                        for l in d.lignes.iter().filter(|l| l.tiers == t.id).rev().take(8) {
                            if let Some(e) = d.ecriture(&l.ecriture) {
                                ui.label(RichText::new(e.date_compta.fr()).size(9.4).color(MUTED));
                                let resp = ui.add(egui::Button::new(RichText::new(if e.numero.is_empty() { "brouillon".into() } else { e.numero.clone() }).size(9.4).color(ui::ACCENT_DARK)).frame(false));
                                if resp.clicked() {
                                    *nav_entry = Some(e.id.clone());
                                }
                                ui.label(RichText::new(&l.libelle).size(9.6).color(INK));
                                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                    ui.label(RichText::new(fmt_money(l.debit - l.credit)).size(9.6).color(INK));
                                });
                                ui.end_row();
                            }
                        }
                    });
                } else {
                    empty_state(ui, "Sélectionnez un tiers", "La fiche affiche le solde, les échéances et les lettres.", |_ui| {});
                }
            });
        });
    });
    if !select.is_empty() {
        app.tiers.selected = select;
    }
    if request_letter {
        app.tiers.tab = 1;
        app.tiers.letter_lines.clear();
    }
}

fn lettrage_tab(app: &mut App, ui: &mut egui::Ui, d: &Dossier, action: &mut Action, nav_entry: &mut Option<String>) {
    let tiers_with_items: Vec<Tiers> = d
        .tiers
        .iter()
        .filter(|t| !d.open_items(&app.exo, &t.id).is_empty())
        .cloned()
        .collect();
    if app.tiers.selected.is_empty() || !tiers_with_items.iter().any(|t| t.id == app.tiers.selected) {
        app.tiers.selected = tiers_with_items.first().map(|t| t.id.clone()).unwrap_or_default();
    }
    let selected_tiers = d.tiers_by_id(&app.tiers.selected).cloned();
    let items = d.open_items(&app.exo, &app.tiers.selected);
    let mut toggle: Option<String> = None;
    let total_w = ui.available_width();
    let left_w = (total_w * 0.63).clamp(420.0, 820.0);
    let mut codes: BTreeSet<String> = BTreeSet::new();
    for e in &d.lettrages {
        if e.action == "lettrer" {
            codes.insert(e.code.clone());
        }
    }
    let mut do_unletter: Option<String> = None;

    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            ui::card(ui, "lettrage", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, "Lettrage");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, &format!("{} pièce(s) ouverte(s)", items.len()), if items.is_empty() { Tone::Green } else { Tone::Gold });
                    });
                });
                ui.add_space(3.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Tiers").size(10.2).color(MUTED));
                    let label = selected_tiers.as_ref().map(|t| format!("{} — {}", t.code, t.nom)).unwrap_or_else(|| "Aucun tiers avec pièce ouverte".into());
                    egui::ComboBox::from_id_salt("lettrage_tiers").selected_text(label).width(300.0).show_ui(ui, |ui| {
                        for t in &tiers_with_items {
                            if ui.selectable_label(app.tiers.selected == t.id, format!("{} — {}", t.code, t.nom)).clicked() {
                                app.tiers.selected = t.id.clone();
                                app.tiers.letter_lines.clear();
                            }
                        }
                    });
                    if ui::text_button(ui, "Tout sélectionner").clicked() {
                        for i in &items {
                            app.tiers.letter_lines.insert(i.ligne.clone());
                        }
                    }
                    if ui::text_button(ui, "Suggérer").clicked() {
                        *action = Action::Suggest;
                    }
                });
                ui.add_space(4.0);
                if items.is_empty() {
                    empty_state(ui, "Rien à lettrer", "Les pièces de ce tiers sont soldées.", |_ui| {});
                    return;
                }
                egui::Grid::new("lettrage_items")
                    .num_columns(8)
                    .striped(true)
                    .spacing([9.0, 6.0])
                    .show(ui, |ui| {
                        for h in ["", "Date", "Pièce", "Échéance", "Débit", "Crédit", "Reste dû", "Lettre"] {
                            ui.label(RichText::new(h).size(9.0).color(MUTED).strong());
                        }
                        ui.end_row();
                        for i in &items {
                            let mut checked = app.tiers.letter_lines.contains(&i.ligne);
                            if ui.checkbox(&mut checked, "").changed() {
                                toggle = Some(i.ligne.clone());
                            }
                            ui.label(RichText::new(i.date.fr()).size(9.5).color(MUTED));
                            let resp = ui.add(egui::Button::new(RichText::new(if i.numero.is_empty() { "brouillon".into() } else { i.numero.clone() }).size(9.4).color(ui::ACCENT_DARK)).frame(false));
                            if resp.clicked() {
                                *nav_entry = Some(i.ecriture.clone());
                            }
                            ui.label(RichText::new(i.echeance.fr()).size(9.5).color(MUTED));
                            ui.label(RichText::new(if i.debit > 0 { fmt_money(i.debit) } else { String::new() }).size(9.5).color(INK));
                            ui.label(RichText::new(if i.credit > 0 { fmt_money(i.credit) } else { String::new() }).size(9.5).color(INK));
                            ui.label(RichText::new(fmt_money(i.reste)).size(9.6).color(if i.reste > 0 { INK } else { MUTED }));
                            ui.label(RichText::new(if i.code.is_empty() { "—".into() } else { i.code.clone() }).size(9.2).color(ACCENT_DARK));
                            ui.end_row();
                        }
                    });
                let sel_items: Vec<&OpenItem> = items.iter().filter(|i| app.tiers.letter_lines.contains(&i.ligne)).collect();
                let sel_d: Cents = sel_items.iter().map(|i| i.debit).sum();
                let sel_c: Cents = sel_items.iter().map(|i| i.credit).sum();
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("{} ligne(s) sélectionnée(s) · débit {} / crédit {}", sel_items.len(), fmt_money(sel_d), fmt_money(sel_c))).size(10.2).color(MUTED));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if primary_button_enabled(ui, sel_items.len() >= 2, "Lettrer la sélection", "Sélectionnez au moins une facture et un règlement ou un avoir.").clicked() {
                            *action = Action::Letter;
                        }
                    });
                });
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Note de lettrage").size(10.0).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.tiers.note).hint_text("ex. acompte puis solde").desired_width(280.0));
                    ui.label(RichText::new("Motif audité ; aucun montant validé n'est modifié.").size(9.0).color(FAINT));
                });
            });
        });
        ui.add_space(12.0);
        ui.allocate_ui_with_layout(egui::vec2((total_w - left_w - 12.0).max(300.0), 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width((total_w - left_w - 12.0).max(300.0)); ui.set_width((total_w - left_w - 12.0).max(300.0));
            ui::card(ui, "lettrage_hist", |ui| {
                h2(ui, "Historique");
                small(ui, "Chaque lettrage et délettrage est daté et signé.");
                ui.add_space(4.0);
                for ev in d.lettrages.iter().rev().take(8) {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(&ev.code).size(9.8).strong().color(ui::ACCENT_DARK));
                        ui.label(RichText::new(if ev.action == "lettrer" { "lettrage" } else { "délettrage" }).size(9.4).color(if ev.action == "lettrer" { GREEN } else { GOLD }));
                        ui.label(RichText::new(&ev.date[..10.min(ev.date.len())]).size(9.2).color(MUTED));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(ev.montant)).size(9.5).color(INK));
                        });
                    });
                    ui.label(RichText::new(format!("{} · {}", ev.operateur, ev.note)).size(8.8).color(FAINT));
                    ui.add_space(3.0);
                }
                if !codes.is_empty() {
                    ui.separator();
                    ui.label(RichText::new("Délettrer un code").size(10.0).color(MUTED));
                    egui::ComboBox::from_id_salt("unletter_code").selected_text("Choisir…").width(120.0).show_ui(ui, |ui| {
                        for c in &codes {
                            if ui.selectable_label(false, c).clicked() {
                                do_unletter = Some(c.clone());
                            }
                        }
                    });
                    small(ui, "Le délettrage libère les allocations ; il est conservé dans l'historique.");
                }
            });
        });
    });

    if let Some(line) = toggle {
        if !app.tiers.letter_lines.remove(&line) {
            app.tiers.letter_lines.insert(line);
        }
    }
    if let Some(code) = do_unletter {
        app.confirm = Some(ConfirmState {
            title: format!("Délettrer {code} ?"),
            message: "Les lignes seront libérées et le reste dû recalculé. L'opération est conservée dans l'historique et l'audit.".into(),
            action: ConfirmAction::Unletter(code),
            confirm_label: "Délettrer".into(),
            danger: true,
        });
    }
    match action {
        Action::Suggest => {
            app.tiers.letter_lines.clear();
            let invoices: Vec<&OpenItem> = items.iter().filter(|i| i.debit > 0).collect();
            let credits: Vec<&OpenItem> = items.iter().filter(|i| i.credit > 0).collect();
            for inv in invoices.iter().take(1) {
                app.tiers.letter_lines.insert(inv.ligne.clone());
                let mut cover = 0;
                for c in &credits {
                    app.tiers.letter_lines.insert(c.ligne.clone());
                    cover += c.credit;
                    if cover >= inv.debit {
                        break;
                    }
                }
            }
            app.toast("Suggestion : facture la plus ancienne et crédits qui la couvrent. Vérifiez avant de lettrer.", Tone::Accent);
        }
        Action::Letter => {
            let ids: Vec<String> = items
                .iter()
                .filter(|i| app.tiers.letter_lines.contains(&i.ligne))
                .map(|i| i.ligne.clone())
                .collect();
            if ids.len() < 2 {
                app.toast("Sélectionnez au moins deux lignes.", Tone::Gold);
            } else if let Some(dm) = app.dossier.as_mut() {
                let note = app.tiers.note.clone();
                match dm.letter(&ids, &note) {
                    Ok(code) => {
                        app.tiers.letter_lines.clear();
                        app.tiers.note.clear();
                        app.dirty = true;
                        app.save();
                        app.toast(format!("Lettrage {code} enregistré. Reste dû recalculé, montants intacts."), Tone::Green);
                    }
                    Err(e) => app.toast(format!("Lettrage refusé : {}", e.join(" ")), Tone::Red),
                }
            }
        }
        _ => {}
    }
}

fn aging_tab(app: &mut App, ui: &mut egui::Ui, d: &Dossier, nav_entry: &mut Option<String>) {
    let items = d.open_items(&app.exo, "");
    let mut by_tiers: BTreeMap<String, [Cents; 5]> = BTreeMap::new();
    for i in &items {
        if i.reste <= 0 {
            continue;
        }
        let days = (d.exercice(&app.exo).map(|e| e.fin).unwrap_or_else(|| d.current_exercice().fin).days() - i.echeance.days()).max(0);
        let idx = if days == 0 { 0 } else if days <= 30 { 1 } else if days <= 60 { 2 } else if days <= 90 { 3 } else { 4 };
        let name = d.tiers_by_id(&i.tiers).map(|t| t.nom.clone()).unwrap_or_else(|| "Sans tiers".into());
        by_tiers.entry(name).or_insert([0; 5])[idx] += i.reste;
    }
    let mut sums = [0 as Cents; 5];
    for v in by_tiers.values() {
        for k in 0..5 {
            sums[k] += v[k];
        }
    }
    ui::card(ui, "aging", |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                h2(ui, "Balance âgée par échéance");
                small(ui, "Montants restant dus, après lettrage et avoirs. Aucun écart absorbé.");
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Exporter CSV").clicked() {
                    let mut csv = String::from("Tiers;Non échu;0-30;31-60;61-90;>90;Total\n");
                    for (name, v) in &by_tiers {
                        csv.push_str(&format!(
                            "{};{};{};{};{};{};{}\n",
                            csv_escape(name, ';'),
                            fmt_money_plain(v[0]),
                            fmt_money_plain(v[1]),
                            fmt_money_plain(v[2]),
                            fmt_money_plain(v[3]),
                            fmt_money_plain(v[4]),
                            fmt_money_plain(v.iter().sum::<Cents>())
                        ));
                    }
                    app.export_text(&format!("balance_agee_{}.csv", app.exo), &csv);
                }
            });
        });
        ui.add_space(6.0);
        egui::Grid::new("aging_grid").num_columns(7).striped(true).spacing([14.0, 7.0]).show(ui, |ui| {
            for h in ["Tiers", "Non échu", "0 à 30 j", "31 à 60 j", "61 à 90 j", "Plus de 90 j", "Total"] {
                ui.label(RichText::new(h).size(9.3).color(MUTED).strong());
            }
            ui.end_row();
            for (name, v) in &by_tiers {
                ui.label(RichText::new(name).size(10.2).color(INK));
                for k in 0..5 {
                    ui.label(RichText::new(if v[k] > 0 { fmt_money(v[k]) } else { "—".into() }).size(9.8).color(if k >= 4 && v[k] > 0 { RED } else { INK }));
                }
                ui.label(RichText::new(fmt_money(v.iter().sum::<Cents>())).size(9.9).strong().color(INK));
                ui.end_row();
            }
            ui.label(RichText::new("TOTAL").size(9.6).strong());
            for k in 0..5 {
                ui.label(RichText::new(if sums[k] > 0 { fmt_money(sums[k]) } else { "—".into() }).size(9.7).strong());
            }
            ui.label(RichText::new(fmt_money(sums.iter().sum::<Cents>())).size(10.0).strong().color(ACCENT_DARK));
            ui.end_row();
        });
        ui.add_space(6.0);
        if items.iter().any(|i| i.reste > 0) {
            h3(ui, "Détail des pièces non lettrées");
            egui::Grid::new("aging_detail").num_columns(5).spacing([12.0, 5.0]).show(ui, |ui| {
                for h in ["Tiers", "Pièce", "Échéance", "Reste dû", "Lettre"] {
                    ui.label(RichText::new(h).size(9.0).color(MUTED).strong());
                }
                ui.end_row();
                for i in items.iter().filter(|i| i.reste > 0) {
                    ui.label(RichText::new(d.tiers_by_id(&i.tiers).map(|t| t.nom.clone()).unwrap_or_default()).size(9.6));
                    let resp = ui.add(egui::Button::new(RichText::new(&i.numero).size(9.5).color(ui::ACCENT_DARK)).frame(false));
                    if resp.clicked() {
                        *nav_entry = Some(i.ecriture.clone());
                    }
                    ui.label(RichText::new(i.echeance.fr()).size(9.4).color(MUTED));
                    ui.label(RichText::new(fmt_money(i.reste)).size(9.5));
                    ui.label(RichText::new(if i.code.is_empty() { "—".into() } else { i.code.clone() }).size(9.0).color(FAINT));
                    ui.end_row();
                }
            });
        }
    });
}
