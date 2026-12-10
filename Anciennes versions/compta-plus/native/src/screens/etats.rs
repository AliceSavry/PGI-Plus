use crate::app::{App, Screen};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText};
use std::collections::{BTreeMap, BTreeSet};

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour produire ses états.", |_ui| {});
        return;
    };
    let x = d.exercice(&app.exo).cloned().unwrap_or_else(|| d.current_exercice());
    if app.etats.from.is_empty() {
        app.etats.from = x.debut.iso();
        app.etats.to = x.fin.iso();
    }
    let from = Date::parse(&app.etats.from).unwrap_or(x.debut);
    let to = Date::parse(&app.etats.to).unwrap_or(x.fin);
    let mut nav_entry: Option<String> = None;
    let mut export: Option<(String, String)> = None;
    let mut gen_fec = false;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "États");
            ui.add_space(2.0);
            muted(ui, "Du journal à la pièce, du grand livre au FEC. Chaque chiffre est justifiable et comparable.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if ui::ghost_button(ui, "Exporter CSV").clicked() {
                export = Some(export_current(&d, &app.exo, &app.etats, from, to));
            }
        });
    });
    ui.add_space(4.0);
    ui.horizontal(|ui| {
        ui.label(RichText::new("Période").size(9.6).color(MUTED));
        ui.add(egui::TextEdit::singleline(&mut app.etats.from).desired_width(92.0));
        ui.label(RichText::new("au").size(9.4).color(MUTED));
        ui.add(egui::TextEdit::singleline(&mut app.etats.to).desired_width(92.0));
        ui.label(RichText::new("Format AAAA-MM-JJ · exercice courant").size(9.0).color(FAINT));
    });
    ui.add_space(6.0);

    ui.horizontal_wrapped(|ui| {
        for (i, label) in ["Grand livre", "Balance", "Journaux", "Bilan", "Compte de résultat", "FEC", "Analytique"].iter().enumerate() {
            let active = app.etats.tab == i;
            let r = ui.add(
                egui::Button::new(RichText::new(*label).size(11.4).color(if active { ACCENT_DARK } else { MUTED }))
                    .fill(if active { ACCENT_SOFT } else { Color32::TRANSPARENT })
                    .stroke(if active { egui::Stroke::new(1.0, Color32::from_rgb(198, 224, 218)) } else { egui::Stroke::NONE })
                    .corner_radius(egui::CornerRadius::same(7)),
            );
            if r.clicked() {
                app.etats.tab = i;
                app.etats.fec = None;
            }
        }
    });
    ui.add_space(8.0);

    match app.etats.tab {
        0 => grand_livre(app, ui, &d, from, to, &mut nav_entry),
        1 => balance(app, ui, &d, to),
        2 => journaux(app, ui, &d, from, to),
        3 => bilan(app, ui, &d, to),
        4 => resultat(app, ui, &d, to),
        5 => {
            if gen_fec {
                match d.build_fec(&app.exo) {
                    Ok(f) => {
                        app.etats.fec = Some(f);
                        app.toast("FEC généré depuis les seules écritures validées.", Tone::Green);
                    }
                    Err(e) => app.toast(e, Tone::Red),
                }
            }
            fec_view(app, ui, &d, &mut gen_fec);
            return;
        }
        6 => analytique(app, ui, &d, &mut export),
        _ => {}
    }

    if let Some(id) = nav_entry {
        app.saisie.selected = Some(id);
        app.screen = Screen::Saisie;
    }
    if let Some((name, content)) = export {
        app.export_text(&name, &content);
    }
}

fn entries_in(d: &Dossier, exo: &str, from: Date, to: Date) -> Vec<Ecriture> {
    let mut v: Vec<Ecriture> = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == exo && e.statut == Statut::Validee && e.date_compta >= from && e.date_compta <= to)
        .cloned()
        .collect();
    v.sort_by(|a, b| a.date_compta.cmp(&b.date_compta).then_with(|| a.numero.cmp(&b.numero)));
    v
}

fn grand_livre(app: &mut App, ui: &mut egui::Ui, d: &Dossier, from: Date, to: Date, nav: &mut Option<String>) {
    let entries = entries_in(d, &app.exo, from, to);
    let ids: BTreeSet<&str> = entries.iter().map(|e| e.id.as_str()).collect();
    let mut accounts: BTreeMap<String, (Cents, Cents)> = BTreeMap::new();
    for l in &d.lignes {
        if ids.contains(l.ecriture.as_str()) {
            let e = accounts.entry(l.compte.clone()).or_insert((0, 0));
            e.0 += l.debit;
            e.1 += l.credit;
        }
    }
    if !app.etats.search.is_empty() {
        let q = app.etats.search.to_lowercase();
        accounts.retain(|num, _| num.contains(&q) || d.compte(num).map(|c| c.libelle.to_lowercase().contains(&q)).unwrap_or(false));
    }
    ui::card(ui, "grand_livre", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Grand livre");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.add(egui::TextEdit::singleline(&mut app.etats.search).hint_text("Compte ou libellé…").desired_width(220.0));
                badge(ui, &format!("{} compte(s)", accounts.len()), Tone::Neutral);
            });
        });
        small(ui, &format!("Du {} au {} · seules les écritures validées · clic sur une ligne pour ouvrir la pièce.", from.fr(), to.fr()));
        ui.add_space(5.0);
        if accounts.is_empty() {
            empty_state(ui, "Aucun mouvement", "Aucune écriture validée sur la période.", |_ui| {});
            return;
        }
        egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(560.0).show(ui, |ui| {
            for (num, (td, tc)) in &accounts {
                let c = d.compte(num);
                let opening = d.account_balance(&app.exo, num, d.exercice(&app.exo).map(|e| e.debut).unwrap_or(from), from.add_days(-1));
                let opening_solde = opening.0 - opening.1;
                let closing = opening_solde + td - tc;
                let closing_label = if closing >= 0 {
                    format!("solde débiteur {}", fmt_money(closing))
                } else {
                    format!("solde créditeur {}", fmt_money(-closing))
                };
                egui::CollapsingHeader::new(
                    RichText::new(format!("{} — {}", num, c.map(|c| c.libelle.clone()).unwrap_or_default())).size(11.2).strong().color(INK),
                )
                .default_open(true)
                .show(ui, |ui| {
                    ui.horizontal(|ui| {
                        small(ui, &format!("À-nouveau {} · mouvements débit {} / crédit {} · {}",
                            fmt_money(opening_solde), fmt_money(*td), fmt_money(*tc), closing_label));
                    });
                    egui::Grid::new(format!("gl_{num}")).num_columns(8).striped(true).spacing([9.0, 5.0]).show(ui, |ui| {
                        for h in ["Date", "Journal", "N°", "Libellé", "Tiers", "Débit", "Crédit", "Lettre"] {
                            ui.label(RichText::new(h).size(8.8).color(MUTED).strong());
                        }
                        ui.end_row();
                        let mut running = opening_solde;
                        for e in &entries {
                            for l in d.lignes_of(&e.id).iter().filter(|l| &l.compte == num) {
                                running += l.debit - l.credit;
                                ui.label(RichText::new(e.date_compta.fr()).size(9.1).color(MUTED));
                                ui.label(RichText::new(&e.journal).size(9.1).color(MUTED));
                                let resp = ui.add(egui::Button::new(RichText::new(if e.numero.is_empty() { "—".into() } else { e.numero.clone() }).size(9.0).color(ACCENT_DARK)).frame(false));
                                if resp.clicked() {
                                    *nav = Some(e.id.clone());
                                }
                                ui.add_sized([210.0, 16.0], egui::Label::new(RichText::new(&l.libelle).size(9.3).color(INK)).truncate());
                                ui.label(RichText::new(d.tiers_by_id(&l.tiers).map(|t| t.nom.clone()).unwrap_or_default()).size(9.1).color(MUTED));
                                ui.label(RichText::new(if l.debit > 0 { fmt_money(l.debit) } else { String::new() }).size(9.2).color(INK));
                                ui.label(RichText::new(if l.credit > 0 { fmt_money(l.credit) } else { String::new() }).size(9.2).color(INK));
                                let code = d.letter_code(&l.id);
                                ui.label(RichText::new(if code.is_empty() { "—".into() } else { code }).size(8.8).color(ACCENT_DARK));
                                ui.end_row();
                            }
                        }
                        ui.label(RichText::new("").size(9.0));
                        ui.label(RichText::new("").size(9.0));
                        ui.label(RichText::new("").size(9.0));
                        ui.label(RichText::new("Total du compte").size(9.2).strong());
                        ui.label(RichText::new("").size(9.0));
                        ui.label(RichText::new(fmt_money(*td)).size(9.2).strong());
                        ui.label(RichText::new(fmt_money(*tc)).size(9.2).strong());
                        ui.label(RichText::new(&closing_label).size(8.8).color(ACCENT_DARK));
                        ui.end_row();
                    });
                });
            }
        });
    });
}

fn balance(app: &mut App, ui: &mut egui::Ui, d: &Dossier, to: Date) {
    let prev_label = (app.exo.parse::<i32>().unwrap_or(2025) - 1).to_string();
    let aux = app.etats.balance_aux;
    let mut rows: Vec<(String, String, String, Cents, Cents)> = Vec::new();
    if aux {
        for ((num, tiers), (dd, cc)) in d.balances_by_tiers(&app.exo, to) {
            if dd != 0 || cc != 0 {
                let nom = d
                    .tiers_by_id(&tiers)
                    .map(|t| t.nom.clone())
                    .unwrap_or_else(|| tiers.clone());
                rows.push((num, tiers, nom, dd, cc));
            }
        }
    } else {
        for (num, (dd, cc)) in d.balances_by_account(&app.exo, to) {
            if dd != 0 || cc != 0 {
                rows.push((
                    num.clone(),
                    String::new(),
                    d.compte(&num).map(|c| c.libelle.clone()).unwrap_or_default(),
                    dd,
                    cc,
                ));
            }
        }
    }
    rows.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| a.2.cmp(&b.2)));
    let prev_map = if aux {
        d.balances_by_tiers(&prev_label, d.exercice(&prev_label).map(|e| e.fin).unwrap_or(to))
    } else {
        d.balances_by_account(&prev_label, d.exercice(&prev_label).map(|e| e.fin).unwrap_or(to))
            .into_iter()
            .map(|(k, v)| ((k, String::new()), v))
            .collect()
    };
    let mut total_d = 0;
    let mut total_c = 0;
    for r in &rows {
        total_d += r.3;
        total_c += r.4;
    }
    let tier_count: BTreeSet<&str> = rows.iter().map(|r| r.1.as_str()).filter(|t| !t.is_empty()).collect();
    ui::card(ui, "balance", |ui| {
        ui.horizontal(|ui| {
            h2(ui, if aux { "Balance auxiliaire" } else { "Balance générale" });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.checkbox(&mut app.etats.compare, RichText::new(format!("Comparer N-1 ({prev_label})")).size(10.2));
                if aux {
                    badge(ui, &format!("{} tiers", tier_count.len()), Tone::Neutral);
                } else {
                    badge(ui, if total_d == total_c { "Équilibrée" } else { "Déséquilibrée" }, if total_d == total_c { Tone::Green } else { Tone::Red });
                }
            });
        });
        small(
            ui,
            if aux {
                "Compte par compte et tiers par tiers, au même périmètre que la balance générale. Les lignes sans auxiliaire restent dans la balance générale."
            } else {
                "Tous les comptes mouvementés, y compris les collectifs 401/411. Le détail par tiers est dans la balance auxiliaire."
            },
        );
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            for (label, value) in [("Générale", false), ("Auxiliaire (tiers)", true)] {
                let active = app.etats.balance_aux == value;
                let r = ui.add(
                    egui::Button::new(RichText::new(label).size(10.2).color(if active { ACCENT_DARK } else { MUTED }))
                        .fill(if active { ACCENT_SOFT } else { Color32::TRANSPARENT })
                        .stroke(if active { egui::Stroke::new(1.0, Color32::from_rgb(198, 224, 218)) } else { egui::Stroke::NONE })
                        .corner_radius(egui::CornerRadius::same(6)),
                );
                if r.clicked() {
                    app.etats.balance_aux = value;
                }
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.label(RichText::new(format!("Au {} · {} ligne(s)", to.fr(), rows.len())).size(9.2).color(MUTED));
            });
        });
        ui.add_space(4.0);
        if rows.is_empty() {
            empty_state(
                ui,
                if aux { "Aucun auxiliaire mouvementé" } else { "Aucun mouvement" },
                if aux {
                    "Aucune écriture validée portant un tiers sur la période. Renseignez le tiers sur les lignes 401/411."
                } else {
                    "Aucune écriture validée sur la période."
                },
                |_ui| {},
            );
            return;
        }
        egui::Grid::new(if aux { "balance_aux_grid" } else { "balance_grid" })
            .num_columns(if aux {
                if app.etats.compare { 8 } else { 6 }
            } else if app.etats.compare {
                7
            } else {
                5
            })
            .striped(true)
            .spacing([12.0, 5.0])
            .show(ui, |ui| {
                ui.label(RichText::new("Compte").size(9.1).color(MUTED).strong());
                if aux {
                    ui.label(RichText::new("Tiers").size(9.1).color(MUTED).strong());
                    ui.label(RichText::new("Nom du tiers").size(9.1).color(MUTED).strong());
                } else {
                    ui.label(RichText::new("Libellé").size(9.1).color(MUTED).strong());
                }
                ui.label(RichText::new("Débit").size(9.1).color(MUTED).strong());
                ui.label(RichText::new("Crédit").size(9.1).color(MUTED).strong());
                ui.label(RichText::new("Solde").size(9.1).color(MUTED).strong());
                if app.etats.compare {
                    ui.label(RichText::new(format!("Solde {prev_label}")).size(9.1).color(MUTED).strong());
                    ui.label(RichText::new("Variation").size(9.1).color(MUTED).strong());
                }
                ui.end_row();
                for (num, tiers, lib, dd, cc) in &rows {
                    ui.label(RichText::new(num).size(9.3).color(ACCENT_DARK));
                    if aux {
                        ui.label(RichText::new(tiers).size(9.2).color(MUTED));
                        ui.label(RichText::new(lib).size(9.3).color(INK));
                    } else {
                        ui.label(RichText::new(lib).size(9.3).color(INK));
                    }
                    ui.label(RichText::new(if *dd > 0 { fmt_money(*dd) } else { "—".into() }).size(9.2));
                    ui.label(RichText::new(if *cc > 0 { fmt_money(*cc) } else { "—".into() }).size(9.2));
                    let solde = dd - cc;
                    ui.label(RichText::new(fmt_money(solde)).size(9.2).color(INK));
                    if app.etats.compare {
                        let key = (num.clone(), tiers.clone());
                        let p = prev_map.get(&key).map(|(x, y)| x - y).unwrap_or(0);
                        ui.label(RichText::new(fmt_money(p)).size(9.0).color(MUTED));
                        ui.label(RichText::new(fmt_money(solde - p)).size(9.0).color(if solde >= p { GREEN } else { RED }));
                    }
                    ui.end_row();
                }
                ui.label(RichText::new("TOTAL").size(9.4).strong());
                if aux {
                    ui.label(RichText::new("").size(9.0));
                }
                ui.label(RichText::new("").size(9.0));
                ui.label(RichText::new(fmt_money(total_d)).size(9.4).strong());
                ui.label(RichText::new(fmt_money(total_c)).size(9.4).strong());
                ui.label(RichText::new(fmt_money(total_d - total_c)).size(9.4).strong().color(if total_d == total_c { GREEN } else { RED }));
                if app.etats.compare {
                    ui.label(RichText::new("").size(9.0));
                    ui.label(RichText::new("").size(9.0));
                }
                ui.end_row();
            });
        if !aux && total_d != total_c {
            ui.label(RichText::new("La balance n'est pas équilibrée : aucune édition ne doit être présentée comme définitive.").size(9.6).color(RED));
        }
        if aux {
            small(ui, "Les totaux auxiliaires ne s'équilibrent pas nécessairement : la contrepartie (TVA, charges, produits) est portée par des lignes sans tiers, visibles en balance générale. Les totaux par compte 401/411, eux, se rapprochent de la balance générale.");
            small(ui, "Une ligne sans tiers n'est pas reprise ici : elle reste dans la balance générale et dans le grand livre.");
        }
    });
}

fn journaux(app: &mut App, ui: &mut egui::Ui, d: &Dossier, from: Date, to: Date) {
    ui::card(ui, "journaux", |ui| {
        h2(ui, "Journaux");
        small(ui, &format!("Du {} au {}.", from.fr(), to.fr()));
        ui.add_space(4.0);
        egui::Grid::new("journal_totals").num_columns(5).striped(true).spacing([16.0, 6.0]).show(ui, |ui| {
            for h in ["Code", "Libellé", "Écritures", "Débit", "Crédit"] {
                ui.label(RichText::new(h).size(9.2).color(MUTED).strong());
            }
            ui.end_row();
            for j in &d.journaux {
                let es: Vec<&Ecriture> = d.ecritures.iter().filter(|e| e.exercice == app.exo && e.statut == Statut::Validee && e.journal == j.code && e.date_compta >= from && e.date_compta <= to).collect();
                if es.is_empty() {
                    continue;
                }
                let dd: Cents = es.iter().map(|e| d.entry_totals(&e.id).0).sum();
                let cc: Cents = es.iter().map(|e| d.entry_totals(&e.id).1).sum();
                ui.label(RichText::new(&j.code).size(9.5).color(ACCENT_DARK));
                ui.label(RichText::new(&j.libelle).size(9.5));
                ui.label(RichText::new(format!("{}", es.len())).size(9.4).color(MUTED));
                ui.label(RichText::new(fmt_money(dd)).size(9.4));
                ui.label(RichText::new(fmt_money(cc)).size(9.4));
                ui.end_row();
            }
        });
        ui.add_space(6.0);
        for j in &d.journaux {
            let es: Vec<&Ecriture> = d.ecritures.iter().filter(|e| e.exercice == app.exo && e.journal == j.code && e.date_compta >= from && e.date_compta <= to).collect();
            if es.is_empty() {
                continue;
            }
            egui::CollapsingHeader::new(RichText::new(format!("{} — {}", j.code, j.libelle)).size(10.8).strong()).show(ui, |ui| {
                for e in es.iter().rev().take(30) {
                    let (dd, cc) = d.entry_totals(&e.id);
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(e.date_compta.fr()).size(9.2).color(MUTED));
                        ui.label(RichText::new(if e.numero.is_empty() { "brouillon".into() } else { e.numero.clone() }).size(9.2).color(ACCENT_DARK));
                        ui.label(RichText::new(&e.libelle).size(9.5).color(INK));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(format!("{} / {}", fmt_money(dd), fmt_money(cc))).size(9.2).color(MUTED));
                            status_badge(ui, e.statut.label());
                        });
                    });
                }
            });
        }
    });
}

fn bilan(app: &mut App, ui: &mut egui::Ui, d: &Dossier, to: Date) {
    let map = d.balances_by_account(&app.exo, to);
    let mut actif: Vec<(String, String, Cents)> = Vec::new();
    let mut passif: Vec<(String, String, Cents)> = Vec::new();
    let mut charges = 0;
    let mut produits = 0;
    for (num, (dd, cc)) in &map {
        let solde = dd - cc;
        let first = num.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0);
        let lib = d.compte(num).map(|c| c.libelle.clone()).unwrap_or_default();
        if first == 6 {
            charges += solde;
        } else if first == 7 {
            produits += -solde;
        } else if first == 5 || first == 4 || first == 3 || first == 2 {
            if solde > 0 {
                actif.push((num.clone(), lib, solde));
            } else if solde < 0 {
                passif.push((num.clone(), lib, -solde));
            }
        } else if first == 1 {
            passif.push((num.clone(), lib, -solde));
        }
    }
    let resultat = produits - charges;
    let total_actif: Cents = actif.iter().map(|x| x.2).sum();
    let mut total_passif: Cents = passif.iter().map(|x| x.2).sum();
    if resultat >= 0 {
        total_passif += resultat;
    }
    ui::card(ui, "bilan", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Bilan — tableau interne");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, "Tableau interne", Tone::Gold);
                if total_actif == total_passif {
                    badge(ui, "Équilibré", Tone::Green);
                } else {
                    badge(ui, &format!("Écart {}", fmt_money(total_actif - total_passif)), Tone::Red);
                }
            });
        });
        ui.label(RichText::new("Ce tableau interne ne remplace ni les comptes annuels ni la liasse fiscale. Il prépare la clôture, il n'atteste pas la conformité d'une déclaration.").size(9.5).color(MUTED));
        ui.add_space(6.0);
        ui.columns(2, |cols| {
            ui::card(&mut cols[0], "bilan_actif", |ui| {
                h3(ui, "ACTIF");
                for (num, lib, v) in &actif {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{} — {}", num, lib)).size(9.5).color(INK));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(*v)).size(9.8).color(INK));
                        });
                    });
                }
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("TOTAL ACTIF").size(10.2).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(fmt_money(total_actif)).size(11.0).strong().color(ACCENT_DARK));
                    });
                });
            });
            ui::card(&mut cols[1], "bilan_passif", |ui| {
                h3(ui, "PASSIF");
                for (num, lib, v) in &passif {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{} — {}", num, lib)).size(9.5).color(INK));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(*v)).size(9.8).color(INK));
                        });
                    });
                }
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Résultat de l'exercice").size(9.5).color(if resultat >= 0 { GREEN } else { RED }));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(fmt_money(resultat)).size(9.8).color(if resultat >= 0 { GREEN } else { RED }));
                    });
                });
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("TOTAL PASSIF").size(10.2).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(fmt_money(total_passif)).size(11.0).strong().color(ACCENT_DARK));
                    });
                });
            });
        });
        if resultat < 0 {
            actif.push(("Résultat".into(), "Perte de l'exercice".into(), -resultat));
        }
    });
}

fn resultat(app: &mut App, ui: &mut egui::Ui, d: &Dossier, to: Date) {
    let map = d.balances_by_account(&app.exo, to);
    let mut charges: Vec<(String, String, Cents)> = Vec::new();
    let mut produits: Vec<(String, String, Cents)> = Vec::new();
    for (num, (dd, cc)) in &map {
        if num.starts_with('6') && dd - cc != 0 {
            charges.push((num.clone(), d.compte(num).map(|c| c.libelle.clone()).unwrap_or_default(), dd - cc));
        } else if num.starts_with('7') && cc - dd != 0 {
            produits.push((num.clone(), d.compte(num).map(|c| c.libelle.clone()).unwrap_or_default(), cc - dd));
        }
    }
    let tc: Cents = charges.iter().map(|x| x.2).sum();
    let tp: Cents = produits.iter().map(|x| x.2).sum();
    ui::card(ui, "resultat", |ui| {
        h2(ui, "Compte de résultat — tableau interne");
        small(ui, "Charges et produits de l'exercice, au jour demandé. Le résultat est repris au bilan interne.");
        ui.add_space(5.0);
        ui.columns(2, |cols| {
            ui::card(&mut cols[0], "charges", |ui| {
                h3(ui, "CHARGES");
                for (num, lib, v) in &charges {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{} — {}", num, lib)).size(9.5));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(*v)).size(9.6));
                        });
                    });
                }
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Total des charges").size(10.0).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(fmt_money(tc)).size(10.4).strong());
                    });
                });
            });
            ui::card(&mut cols[1], "produits", |ui| {
                h3(ui, "PRODUITS");
                for (num, lib, v) in &produits {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{} — {}", num, lib)).size(9.5));
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(*v)).size(9.6));
                        });
                    });
                }
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Total des produits").size(10.0).strong());
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(fmt_money(tp)).size(10.4).strong());
                    });
                });
            });
        });
        ui.add_space(6.0);
        let res = tp - tc;
        egui::Frame::new().fill(if res >= 0 { GREEN_SOFT } else { RED_SOFT }).corner_radius(egui::CornerRadius::same(7)).inner_margin(egui::Margin::symmetric(12, 8)).show(ui, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new(if res >= 0 { "Bénéfice de l'exercice" } else { "Perte de l'exercice" }).size(11.4).strong().color(if res >= 0 { GREEN } else { RED }));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new(fmt_money(res)).size(14.0).strong().color(if res >= 0 { GREEN } else { RED }));
                });
            });
        });
    });
}

fn fec_view(app: &mut App, ui: &mut egui::Ui, d: &Dossier, gen: &mut bool) {
    ui::card(ui, "fec", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "FEC — fichier des écritures comptables");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, "Article A47 A-1 du LPF", Tone::Neutral);
            });
        });
        ui.label(RichText::new("Export distinct des PDF et CSV usuels. Le FEC ne contient jamais les PDF ; un paquet d'audit séparé peut indexer les pièces et leurs empreintes.").size(10.2).color(MUTED));
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            if primary_button(ui, "Générer le FEC").clicked() {
                *gen = true;
            }
            if let Some(f) = app.etats.fec.clone() {
                if ui::ghost_button(ui, "Exporter le .txt").clicked() {
                    app.export_text(&f.filename, &f.content);
                }
                if !f.l47a_rows.is_empty() && ui::ghost_button(ui, "Exporter la table L. 47 A").clicked() {
                    app.export_text(&f.l47a_filename, &f.l47a_content);
                }
                if ui::text_button(ui, "Exporter le contrôle").clicked() {
                    let mut report = format!("Contrôle FEC — {}\n", f.filename);
                    report.push_str(&format!("Écritures : {}\nLignes : {}\nDébit : {}\nCrédit : {}\n", f.entries, f.lines, fmt_money(f.debit), fmt_money(f.credit)));
                    report.push_str(&format!("Comptes convertis L. 47 A : {}\n", f.l47a_rows.len()));
                    report.push_str(&format!("Erreurs : {}\n", if f.errors.is_empty() { "aucune".into() } else { f.errors.join(" ; ") }));
                    if !f.warnings.is_empty() {
                        report.push_str(&format!("Avertissements : {}\n", f.warnings.join(" ; ")));
                    }
                    app.export_text(&format!("{}.controle.txt", f.filename), &report);
                }
            }
        });
        ui.add_space(6.0);
        if let Some(f) = &app.etats.fec {
            egui::Grid::new("fec_stats").num_columns(4).spacing([16.0, 4.0]).show(ui, |ui| {
                ui.label(RichText::new("Fichier").size(9.4).color(MUTED));
                ui.label(RichText::new(&f.filename).size(9.8).color(INK));
                ui.label(RichText::new("Écritures / lignes").size(9.4).color(MUTED));
                ui.label(RichText::new(format!("{} / {}", f.entries, f.lines)).size(9.8));
                ui.end_row();
                ui.label(RichText::new("Débit").size(9.4).color(MUTED));
                ui.label(RichText::new(fmt_money(f.debit)).size(9.8));
                ui.label(RichText::new("Crédit").size(9.4).color(MUTED));
                ui.label(RichText::new(fmt_money(f.credit)).size(9.8));
                ui.end_row();
                ui.label(RichText::new("Contrôles").size(9.4).color(MUTED));
                ui.label(RichText::new(if f.errors.is_empty() { "Clés, chronologie et totaux cohérents" } else { "Anomalies à corriger" }).size(9.6).color(if f.errors.is_empty() { GREEN } else { RED }));
                ui.label(RichText::new("Encodage").size(9.4).color(MUTED));
                ui.label(RichText::new("UTF-8, séparateur tabulation, dates AAAAMMJJ").size(9.6));
                ui.end_row();
                ui.label(RichText::new("L. 47 A").size(9.4).color(MUTED));
                ui.label(RichText::new(if f.l47a_rows.is_empty() { "Aucune conversion".to_string() } else { format!("{} compte(s) converti(s)", f.l47a_rows.len()) }).size(9.6).color(if f.l47a_rows.is_empty() { GREEN } else { GOLD }));
                ui.label(RichText::new("Table").size(9.4).color(MUTED));
                ui.label(RichText::new(if f.l47a_rows.is_empty() { "non requise".to_string() } else { f.l47a_filename.clone() }).size(9.2));
                ui.end_row();
            });
            for w in &f.warnings {
                ui.label(RichText::new(format!("• {w}")).size(9.4).color(GOLD));
            }
            for e in &f.errors {
                ui.label(RichText::new(format!("• {e}")).size(9.4).color(RED));
            }
            ui.add_space(5.0);
            ui.label(RichText::new("Aperçu (8 premières lignes)").size(9.6).strong());
            let preview: Vec<&str> = f.content.lines().take(8).collect();
            egui::Frame::new().fill(Color32::from_rgb(246, 244, 253)).corner_radius(egui::CornerRadius::same(5)).inner_margin(egui::Margin::same(8)).show(ui, |ui| {
                for line in preview {
                    ui.label(RichText::new(line).monospace().size(8.2).color(INK));
                }
            });
            if !f.l47a_rows.is_empty() {
                ui.add_space(6.0);
                ui.label(RichText::new("Table de correspondance L. 47 A").size(9.6).strong());
                small(ui, "Le FEC emploie le numéro de droite ; le dossier conserve celui de gauche. Ces comptes ont un 3e caractère non numérique.");
                egui::Frame::new().fill(Color32::from_rgb(252, 248, 236)).corner_radius(egui::CornerRadius::same(5)).inner_margin(egui::Margin::same(8)).show(ui, |ui| {
                    for line in f.l47a_content.lines().take(5) {
                        ui.label(RichText::new(line).monospace().size(8.2).color(INK));
                    }
                    if f.l47a_rows.len() > 4 {
                        ui.label(RichText::new(format!("… {} autre(s) ligne(s)", f.l47a_rows.len() - 4)).size(8.4).color(MUTED));
                    }
                });
            }
            small(ui, "Un contrôle technique ne vaut pas attestation de conformité. La comparaison au validateur DGFiP et aux jeux de référence reste à faire lorsque ces ressources sont disponibles.");
        } else {
            small(ui, "Générez le fichier pour voir le nom, les totaux et le rapport de contrôle.");
        }
        if d.type_dossier == TypeDossier::Education {
            ui.label(RichText::new("Dossier Éducation : ce FEC est une simulation. Ne pas déposer.").size(9.6).color(GOLD));
        }
        if !app.is_education() {
            ui.label(RichText::new("FEC réservé au profil entreprise de droit commun en V1 ; les champs spécifiques BNC/BA ne sont pas encore produits.").size(9.0).color(FAINT));
        }
    });
}

fn analytique(app: &mut App, ui: &mut egui::Ui, d: &Dossier, export: &mut Option<(String, String)>) {
    let reports = d.analyse_par_axe(&app.exo);
    let charges: Cents = d.lignes.iter().filter(|l| l.compte.starts_with('6') && d.ecriture(&l.ecriture).map(|e| e.exercice == app.exo && e.statut == Statut::Validee).unwrap_or(false)).map(|l| l.debit - l.credit).sum();
    let produits: Cents = d.lignes.iter().filter(|l| l.compte.starts_with('7') && d.ecriture(&l.ecriture).map(|e| e.exercice == app.exo && e.statut == Statut::Validee).unwrap_or(false)).map(|l| l.credit - l.debit).sum();
    if reports.is_empty() {
        ui::card_plain(ui, |ui| {
            ui::empty_state(ui, "Aucun axe analytique", "Les axes s'ajoutent dans Réglages → Analytique. Les comptes de tiers ne sont pas ventilés par défaut.", |ui| {
                if primary_button(ui, "Configurer les axes").clicked() {
                    app.screen = Screen::Reglages;
                    app.reglages.tab = 4;
                }
            });
        });
        return;
    }
    ui::card(ui, "analytique", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Analytique par axe");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Exporter CSV").clicked() {
                    let mut csv = String::from("Axe;Section;Charges;Produits;Solde\n");
                    for r in &reports {
                        for (sec, ch, pr) in &r.sections {
                            csv.push_str(&format!("{};{};{};{};{}\n", csv_escape(&r.libelle, ';'), csv_escape(sec, ';'), fmt_money_plain(*ch), fmt_money_plain(*pr), fmt_money_plain(pr - ch)));
                        }
                    }
                    *export = Some((format!("analytique_{}.csv", app.exo), csv));
                }
                badge(ui, &format!("{} axe(s)", reports.len()), Tone::Neutral);
            });
        });
        small(ui, "Une ventilation sur deux axes ne double pas le chiffre global. Chaque axe obligatoire doit totaliser 100 % de la ligne.");
        ui.add_space(5.0);
        ui.columns(2, |cols| {
            ui::card(&mut cols[0], "axe_charges", |ui| {
                h3(ui, "Charges par axe");
                for r in &reports {
                    ui.label(RichText::new(&r.libelle).size(10.2).strong());
                    for (sec, ch, _) in &r.sections {
                        let name = section_label(d, &r.axe, sec);
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(name).size(9.4).color(MUTED));
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                ui.label(RichText::new(fmt_money(*ch)).size(9.5).color(INK));
                            });
                        });
                    }
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Total charges").size(9.2).strong());
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(r.total_charges)).size(9.4).strong());
                        });
                    });
                    ui.add_space(3.0);
                }
            });
            ui::card(&mut cols[1], "axe_produits", |ui| {
                h3(ui, "Produits par axe");
                for r in &reports {
                    ui.label(RichText::new(&r.libelle).size(10.2).strong());
                    for (sec, _, pr) in &r.sections {
                        let name = section_label(d, &r.axe, sec);
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(name).size(9.4).color(MUTED));
                            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                                ui.label(RichText::new(fmt_money(*pr)).size(9.5).color(INK));
                            });
                        });
                    }
                    ui.horizontal(|ui| {
                        ui.label(RichText::new("Total produits").size(9.2).strong());
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(r.total_produits)).size(9.4).strong());
                        });
                    });
                    ui.add_space(3.0);
                }
            });
        });
        ui.add_space(6.0);
        let control = reports.iter().all(|r| r.total_charges == charges && r.total_produits == produits);
        egui::Frame::new().fill(if control { GREEN_SOFT } else { GOLD_SOFT }).corner_radius(egui::CornerRadius::same(7)).inner_margin(egui::Margin::symmetric(12, 8)).show(ui, |ui| {
            ui.label(RichText::new(format!("Rapprochement balance : charges {} / produits {}. {}", fmt_money(charges), fmt_money(produits), if control { "Chaque axe est cohérent avec la balance." } else { "Un axe ne se rapproche pas encore de la balance." })).size(9.8).color(if control { GREEN } else { Color32::from_rgb(124, 89, 30) }));
        });
        let unalloc = d.unallocated_lines(&app.exo);
        if !unalloc.is_empty() {
            ui.add_space(5.0);
            h3(ui, "Lignes non ventilées");
            for (_, compte, montant) in unalloc.iter().take(12) {
                ui.label(RichText::new(format!("• compte {} — {}", compte, fmt_money(*montant))).size(9.3).color(GOLD));
            }
        }
    });
}

fn section_label(d: &Dossier, axe: &str, id: &str) -> String {
    match d.section(axe, id) {
        Some(s) if !s.projet.is_empty() => format!("{} · Projet Plus {}", s.libelle, s.projet),
        Some(s) => s.libelle.clone(),
        None => id.to_string(),
    }
}

fn export_current(d: &Dossier, exo: &str, st: &crate::app::EtatsState, from: Date, to: Date) -> (String, String) {
    let mut csv = String::new();
    match st.tab {
        0 => {
            csv.push_str("Date;Journal;Numero;Compte;Libelle;Tiers;Debit;Credit;Lettre\n");
            for e in d.ecritures.iter().filter(|e| e.exercice == exo && e.statut == Statut::Validee && e.date_compta >= from && e.date_compta <= to) {
                for l in d.lignes_of(&e.id) {
                    csv.push_str(&format!(
                        "{};{};{};{};{};{};{};{};{}\n",
                        e.date_compta.fr(),
                        e.journal,
                        e.numero,
                        l.compte,
                        csv_escape(&l.libelle, ';'),
                        csv_escape(d.tiers_by_id(&l.tiers).map(|t| t.nom.clone()).unwrap_or_default().as_str(), ';'),
                        fmt_money_plain(l.debit),
                        fmt_money_plain(l.credit),
                        d.letter_code(&l.id)
                    ));
                }
            }
            (format!("grand_livre_{}.csv", exo), csv)
        }
        _ => {
            if st.balance_aux {
                csv.push_str("Compte;Tiers;Nom;Debit;Credit;Solde\n");
                let map = d.balances_by_tiers(exo, to);
                for ((num, tiers), (dd, cc)) in map {
                    let nom = d
                        .tiers_by_id(&tiers)
                        .map(|t| t.nom.clone())
                        .unwrap_or_else(|| tiers.clone());
                    csv.push_str(&format!(
                        "{};{};{};{};{};{}\n",
                        num,
                        csv_escape(&tiers, ';'),
                        csv_escape(&nom, ';'),
                        fmt_money_plain(dd),
                        fmt_money_plain(cc),
                        fmt_money_plain(dd - cc)
                    ));
                }
                return (format!("balance_auxiliaire_{}.csv", exo), csv);
            }
            csv.push_str("Compte;Libelle;Debit;Credit;Solde\n");
            let map = d.balances_by_account(exo, to);
            for (num, (dd, cc)) in map {
                csv.push_str(&format!(
                    "{};{};{};{};{}\n",
                    num,
                    csv_escape(d.compte(&num).map(|c| c.libelle.clone()).unwrap_or_default().as_str(), ';'),
                    fmt_money_plain(dd),
                    fmt_money_plain(cc),
                    fmt_money_plain(dd - cc)
                ));
            }
            (format!("balance_{}.csv", exo), csv)
        }
    }
}
