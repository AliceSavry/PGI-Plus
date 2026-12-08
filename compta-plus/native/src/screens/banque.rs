use crate::app::{App, ConfirmAction, ConfirmState, QuickKind};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::RichText;

#[derive(Clone, Debug, Default)]
struct BankLine {
    line_id: String,
    entry_id: String,
    date: Date,
    numero: String,
    label: String,
    amount: Cents,
    pointed: bool,
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour rapprocher sa banque.", |_ui| {});
        return;
    };
    let mut open_import = false;
    let mut quick_transfer = false;
    let mut select_releve: Option<String> = None;
    let mut action_point: Option<(String, String)> = None;
    let mut action_unpoint: Option<String> = None;
    let mut action_suggest_all = false;
    let mut action_close = false;
    let mut action_create_fees = false;
    let mut action_suspense = false;

    let stored_account = if app.banque.bank_account.is_empty() { None } else { Some(app.banque.bank_account.clone()) };
    let account = stored_account
        .filter(|c| d.banques.iter().any(|b| &b.compte == c))
        .or_else(|| d.banques.first().map(|b| b.compte.clone()))
        .unwrap_or_else(|| "512".into());
    app.banque.bank_account = account.clone();
    let bank = d.banques.iter().find(|b| b.compte == account).cloned();
    let releves: Vec<Releve> = d.releves.iter().filter(|r| r.compte == account).cloned().collect();
    if app.banque.selected_releve.is_empty() || !releves.iter().any(|r| r.id == app.banque.selected_releve) {
        app.banque.selected_releve = releves.first().map(|r| r.id.clone()).unwrap_or_default();
    }
    let selected = d.releves.iter().find(|r| r.id == app.banque.selected_releve).cloned();
    if app.banque.selected_op.is_empty() || selected.as_ref().map(|s| !d.operations.iter().any(|o| o.id == app.banque.selected_op && o.releve == s.id)).unwrap_or(true) {
        app.banque.selected_op = selected
            .as_ref()
            .and_then(|s| d.operations.iter().find(|o| o.releve == s.id && o.pointage_ligne.is_empty()).map(|o| o.id.clone()))
            .unwrap_or_default();
    }

    let (bank_bal, statement_bal, gap, ops, lines) = if let Some(r) = &selected {
        let bal = d.account_balance(&app.exo, &r.compte, d.exercice(&app.exo).map(|e| e.debut).unwrap_or(r.debut), r.fin);
        let bank_bal = bal.0 - bal.1;
        let total: Cents = d.operations.iter().filter(|o| o.releve == r.id).map(|o| o.montant).sum();
        let statement_bal = r.solde_initial + total;
        let gap = bank_bal - r.solde_final;
        let ops: Vec<Operation> = d.operations.iter().filter(|o| o.releve == r.id).cloned().collect();
        let mut lines = Vec::new();
        for l in d.lignes.iter().filter(|l| l.compte == account) {
            if let Some(e) = d.ecriture(&l.ecriture) {
                if e.exercice == app.exo && e.statut == Statut::Validee && e.date_compta >= r.debut && e.date_compta <= r.fin {
                    let pointed = d.operations.iter().any(|o| o.releve == r.id && o.pointage_ligne == l.id);
                    lines.push(BankLine {
                        line_id: l.id.clone(),
                        entry_id: e.id.clone(),
                        date: e.date_compta,
                        numero: e.numero.clone(),
                        label: if l.libelle.is_empty() { e.libelle.clone() } else { l.libelle.clone() },
                        amount: l.debit - l.credit,
                        pointed,
                    });
                }
            }
        }
        lines.sort_by_key(|l| l.date);
        (bank_bal, statement_bal, gap, ops, lines)
    } else {
        (0, 0, 0, Vec::new(), Vec::new())
    };

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Banque");
            ui.add_space(2.0);
            muted(ui, "Relevé original, pointage, suspens, virements internes et écart de solde bloquant.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Importer un relevé").clicked() {
                open_import = true;
            }
            if ui::ghost_button(ui, "Virement interne").clicked() {
                quick_transfer = true;
            }
        });
    });
    ui.add_space(10.0);

    // Account + statement summary
    ui.columns(3, |cols| {
        ui::card(&mut cols[0], "bank_account", |ui| {
            small(ui, "COMPTE BANCAIRE");
            ui.label(RichText::new(bank.as_ref().map(|b| b.nom.clone()).unwrap_or_else(|| "Aucun compte".into())).size(12.4).strong());
            ui.label(RichText::new(bank.as_ref().map(|b| b.iban.clone()).unwrap_or_default()).size(9.2).color(MUTED));
            ui.add_space(4.0);
            ui.label(RichText::new(format!("Solde comptable au {} : {}", selected.as_ref().map(|r| r.fin.fr()).unwrap_or_else(|| "—".into()), fmt_money(bank_bal))).size(10.6).color(INK));
            if d.banques.len() > 1 {
                egui::ComboBox::from_id_salt("bank_pick").selected_text(account.clone()).width(120.0).show_ui(ui, |ui| {
                    for b in &d.banques {
                        if ui.selectable_label(b.compte == account, format!("{} — {}", b.compte, b.nom)).clicked() {
                            app.banque.bank_account = b.compte.clone();
                        }
                    }
                });
            }
        });
        ui::card(&mut cols[1], "statement_summary", |ui| {
            small(ui, "RELEVÉ SÉLECTIONNÉ");
            if let Some(r) = &selected {
                ui.label(RichText::new(format!("{} → {}", r.debut.fr(), r.fin.fr())).size(12.0).strong());
                ui.label(RichText::new(format!("Initial {} · final {}", fmt_money(r.solde_initial), fmt_money(r.solde_final))).size(10.0).color(MUTED));
                ui.label(RichText::new(format!("Calculé {} · écart relevé {}", fmt_money(statement_bal), fmt_money(statement_bal - r.solde_final))).size(9.6).color(if statement_bal == r.solde_final { GREEN } else { RED }));
            } else {
                ui.label(RichText::new("Aucun relevé importé").size(11.5).color(MUTED));
            }
        });
        ui::card(&mut cols[2], "gap_summary", |ui| {
            small(ui, "ÉCART DE RAPPROCHEMENT");
            ui.label(RichText::new(fmt_money(gap)).size(22.0).strong().color(if gap == 0 { GREEN } else { RED }));
            ui.label(RichText::new(if gap == 0 { "Solde comptable = solde du relevé. Clôture possible." } else { "Un écart de solde bloque la clôture du rapprochement." }).size(9.6).color(if gap == 0 { GREEN } else { RED }));
            let open_ops = ops.iter().filter(|o| o.pointage_ligne.is_empty()).count();
            ui.label(RichText::new(format!("{} opération(s) non pointée(s)", open_ops)).size(9.4).color(MUTED));
        });
    });
    ui.add_space(10.0);

    // Statements list
    ui::card(ui, "statements", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Relevés");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if let Some(r) = &selected {
                    if ui::text_button(ui, "Voir le fichier original").clicked() {
                        let path = app.store.document_path(&d.id, &r.sha, &r.fichier);
                        app.open_external(&path.to_string_lossy());
                    }
                }
                badge(ui, &format!("{}", releves.len()), Tone::Neutral);
            });
        });
        if releves.is_empty() {
            small(ui, "Aucun relevé. Importez un CSV paramétrable ; OFX et CAMT.053 sont prévus mais non testés en V1.");
        } else {
            ui.horizontal_wrapped(|ui| {
                for r in &releves {
                    let active = app.banque.selected_releve == r.id;
                    let closed = d.rapprochements.iter().any(|p| p.releve == r.id && p.statut == "cloture" && p.ecart == 0);
                    let r_total: Cents = d.operations.iter().filter(|o| o.releve == r.id).map(|o| o.montant).sum();
                    let r_gap = r.solde_initial + r_total - r.solde_final;
                    let btn = egui::Button::new(
                        RichText::new(format!(
                            "{} → {} · {} {}",
                            r.debut.fr(),
                            r.fin.fr(),
                            fmt_money(r.solde_final),
                            if closed { "· clôturé" } else if r_gap != 0 { "· écart" } else { "· en cours" }
                        ))
                        .size(10.2)
                        .color(if active { ACCENT_DARK } else { INK }),
                    )
                    .fill(if active { ACCENT_SOFT } else { CARD })
                    .stroke(egui::Stroke::new(1.0, if active { ACCENT } else { LINE }))
                    .corner_radius(egui::CornerRadius::same(7));
                    if ui.add(btn).clicked() {
                        select_releve = Some(r.id.clone());
                    }
                }
            });
        }
    });
    ui.add_space(10.0);

    if selected.is_some() {
        ui.horizontal(|ui| {
            ui.label(RichText::new("Mode EBP").size(9.2).color(MUTED));
            egui::ComboBox::from_id_salt("recon_mode")
                .selected_text(app.banque.mode.label())
                .width(110.0)
                .show_ui(ui, |ui| {
                    for m in [ModeRapprochement::ParCompte, ModeRapprochement::ParJournal] {
                        ui.selectable_value(&mut app.banque.mode, m, m.label());
                    }
                });
            ui.checkbox(&mut app.banque.only_doc, RichText::new("Pièce/document").size(9.2))
                .on_hover_text("EBP : ne rapprocher que si la référence du relevé correspond au numéro de pièce ou au document.");
            if ui::ghost_button(ui, "Suggérer les rapprochements").clicked() {
                action_suggest_all = true;
            }
            let fee_count = ops.iter().filter(|o| o.pointage_ligne.is_empty() && o.montant < 0).count();
            if ui::ghost_button(ui, &format!("Créer {} frais manquant(s)", fee_count)).clicked() {
                action_create_fees = true;
            }
            let suspense_count = ops.iter().filter(|o| o.pointage_ligne.is_empty() && o.montant > 0).count();
            if suspense_count > 0 && ui::ghost_button(ui, &format!("Créer {} suspens", suspense_count)).clicked() {
                action_suspense = true;
            }
            if ui::ghost_button(ui, "Clôturer le rapprochement").clicked() {
                action_close = true;
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.label(RichText::new(if app.banque.mode == ModeRapprochement::ParCompte {
                    "EBP · montants égaux au centime"
                } else {
                    "EBP · montants opposés au centime"
                }).size(9.2).color(FAINT));
            });
        });
        ui.add_space(8.0);
        let total_w = ui.available_width();
        let half = (total_w - 12.0) / 2.0;
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(egui::vec2(half, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_max_width(half); ui.set_width(half);
                ui::card(ui, "statement_ops", |ui| {
                    ui.set_min_height(520.0);
                    ui.horizontal(|ui| {
                        h2(ui, "Relevé");
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            badge(ui, &format!("{} opération(s)", ops.len()), Tone::Neutral);
                        });
                    });
                    small(ui, "Cliquez une opération, puis pointez l'écriture correspondante à droite.");
                    ui.add_space(4.0);
                    egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(460.0).show(ui, |ui| {
                        for o in &ops {
                            let selected_op = app.banque.selected_op == o.id;
                            let (rect, resp) = ui.allocate_exact_size(egui::vec2(ui.available_width(), 44.0), egui::Sense::click());
                            if selected_op {
                                ui.painter().rect_filled(rect, egui::CornerRadius::same(6), ACCENT_SOFT);
                            } else if resp.hovered() {
                                ui.painter().rect_filled(rect, egui::CornerRadius::same(6), ui::BG);
                            }
                            ui.painter().text(rect.min + egui::vec2(8.0, 14.0), egui::Align2::LEFT_CENTER, o.date_op.fr(), egui::FontId::proportional(9.3), ui::MUTED);
                            ui.painter().text(rect.min + egui::vec2(8.0, 31.0), egui::Align2::LEFT_CENTER, format!("{} · {}", o.libelle, o.reference), egui::FontId::proportional(9.6), ui::INK);
                            ui.painter().text(rect.right_top() + egui::vec2(-8.0, 15.0), egui::Align2::RIGHT_CENTER, fmt_money(o.montant), egui::FontId::proportional(10.2), if o.montant < 0 { RED } else { INK });
                            let pointed = !o.pointage_ligne.is_empty();
                            ui.painter().text(rect.right_top() + egui::vec2(-8.0, 31.0), egui::Align2::RIGHT_CENTER, if pointed { "Pointée" } else { "Non pointée" }, egui::FontId::proportional(8.3), if pointed { GREEN } else { GOLD });
                            if resp.clicked() {
                                app.banque.selected_op = o.id.clone();
                            }
                            if pointed {
                                let btn = egui::Button::new(RichText::new("Dépointer").size(8.8).color(GOLD)).frame(false);
                                if ui.put(egui::Rect::from_min_size(egui::pos2(rect.left() + 8.0, rect.bottom() - 15.0), egui::vec2(60.0, 14.0)), btn).clicked() {
                                    action_unpoint = Some(o.id.clone());
                                }
                            }
                        }
                    });
                });
            });
            ui.add_space(12.0);
            ui.allocate_ui_with_layout(egui::vec2(half, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_max_width(half); ui.set_width(half);
                ui::card(ui, "bank_lines", |ui| {
                    ui.set_min_height(520.0);
                    ui.horizontal(|ui| {
                        h2(ui, "Écritures de banque");
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            badge(ui, &format!("{} ligne(s)", lines.len()), Tone::Neutral);
                        });
                    });
                    small(ui, "Lignes validées du compte sur la période. Aucune régénération à partir du relevé.");
                    ui.add_space(4.0);
                    egui::ScrollArea::vertical().id_salt(("scroll",2)).auto_shrink([false, false]).max_height(460.0).show(ui, |ui| {
                        for l in &lines {
                            let (rect, _) = ui.allocate_exact_size(egui::vec2(ui.available_width(), 44.0), egui::Sense::hover());
                            ui.painter().text(rect.min + egui::vec2(8.0, 14.0), egui::Align2::LEFT_CENTER, l.date.fr(), egui::FontId::proportional(9.3), ui::MUTED);
                            ui.painter().text(rect.min + egui::vec2(8.0, 31.0), egui::Align2::LEFT_CENTER, format!("{} · {}", l.numero, l.label), egui::FontId::proportional(9.6), ui::INK);
                            ui.painter().text(rect.right_top() + egui::vec2(-8.0, 15.0), egui::Align2::RIGHT_CENTER, fmt_money(l.amount), egui::FontId::proportional(10.2), ui::INK);
                            ui.painter().text(rect.right_top() + egui::vec2(-8.0, 31.0), egui::Align2::RIGHT_CENTER, if l.pointed { "Pointée" } else { "Disponible" }, egui::FontId::proportional(8.3), if l.pointed { GREEN } else { MUTED });
                            if let Some(o) = ops.iter().find(|o| o.id == app.banque.selected_op) {
                                if o.pointage_ligne.is_empty()
                                    && !l.pointed
                                    && ebp_is_amount_reconciliable(app.banque.mode, o.montant, l.amount)
                                {
                                    let label = if app.banque.mode == ModeRapprochement::ParJournal {
                                        "Pointer · journal"
                                    } else {
                                        "Pointer · compte"
                                    };
                                    let btn = egui::Button::new(RichText::new(label).size(9.0).color(ACCENT_DARK))
                                        .fill(ACCENT_SOFT)
                                        .stroke(egui::Stroke::new(1.0, ACCENT))
                                        .corner_radius(egui::CornerRadius::same(5));
                                    let pos = egui::pos2(rect.left() + 8.0, rect.bottom() - 18.0);
                                    if ui.put(egui::Rect::from_min_size(pos, egui::vec2(92.0, 18.0)), btn).clicked() {
                                        action_point = Some((o.id.clone(), l.line_id.clone()));
                                    }
                                }
                            }
                        }
                    });
                });
            });
        });
        ui.add_space(8.0);
        ui::card(ui, "recon_history", |ui| {
            h2(ui, "Historique du rapprochement");
            if d.rapprochements.iter().filter(|r| r.releve == selected.as_ref().map(|s| s.id.clone()).unwrap_or_default()).count() == 0 {
                small(ui, "Aucun rapprochement clôturé sur ce relevé.");
            }
            for r in d.rapprochements.iter().filter(|r| Some(r.releve.clone()) == selected.as_ref().map(|s| s.id.clone())).rev().take(5) {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&r.date[..10.min(r.date.len())]).size(9.4).color(MUTED));
                    status_badge(ui, if r.statut == "cloture" { "Clôturé" } else { "Rouvert" });
                    ui.label(RichText::new(&r.operateur).size(9.4).color(INK));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new(format!("écart {}", fmt_money(r.ecart))).size(9.4).color(if r.ecart == 0 { GREEN } else { RED }));
                    });
                });
                ui.label(RichText::new(&r.detail).size(9.0).color(FAINT));
            }
        });
    } else {
        ui::card_plain(ui, |ui| {
            ui::empty_state(ui, "Aucun relevé pour ce compte", "Importez un CSV ou chargez un exemple depuis l'écran Banque.", |ui| {
                if primary_button(ui, "Importer un relevé").clicked() {
                    open_import = true;
                }
            });
        });
    }

    // Apply actions
    if let Some(id) = select_releve {
        app.banque.selected_releve = id;
        app.banque.selected_op.clear();
    }
    if let Some((op, line)) = action_point {
        if let Some(dm) = app.dossier.as_mut() {
            if let Some(o) = dm.operations.iter_mut().find(|o| o.id == op) {
                o.pointage_ligne = line.clone();
                o.rapproche = dm.releves.iter().find(|r| r.id == o.releve).map(|r| r.id.clone()).unwrap_or_default();
            }
            let pid = dm.next_id("PT");
            let releve = dm.operations.iter().find(|o| o.id == op).map(|o| o.releve.clone()).unwrap_or_default();
            dm.pointages.push(Pointage {
                id: pid,
                releve,
                operation: op.clone(),
                ligne: line,
                date: now_iso(),
                operateur: dm.current_user.clone(),
                action: "pointer".into(),
            });
            dm.audit("pointage", &op, "Opération de relevé pointée sur une écriture existante ; aucun doublon créé.");
            app.dirty = true;
            app.save();
            app.toast("Opération pointée sur l'écriture existante.", Tone::Green);
        }
    }
    if let Some(op) = action_unpoint {
        if let Some(dm) = app.dossier.as_mut() {
            if let Some(o) = dm.operations.iter_mut().find(|o| o.id == op) {
                o.pointage_ligne.clear();
            }
            let pid = dm.next_id("PT");
            let releve = dm.operations.iter().find(|o| o.id == op).map(|o| o.releve.clone()).unwrap_or_default();
            dm.pointages.push(Pointage {
                id: pid,
                releve,
                operation: op.clone(),
                ligne: String::new(),
                date: now_iso(),
                operateur: dm.current_user.clone(),
                action: "depointer".into(),
            });
            dm.audit("depointage", &op, "Pointage annulé ; historique conservé.");
            app.dirty = true;
            app.save();
            app.toast("Pointage annulé et audité.", Tone::Gold);
        }
    }
    if action_suggest_all {
        let mode = app.banque.mode;
        let only_doc = app.banque.only_doc;
        if let Some(dm) = app.dossier.as_mut() {
            let Some(r) = dm.releves.iter().find(|r| r.id == app.banque.selected_releve).cloned() else { return };
            let count = dm.suggest_rapprochements(&r.id, mode, only_doc);
            app.dirty = true;
            app.save();
            app.toast(
                format!(
                    "{count} opération(s) pointée(s) par montant ({}){}.",
                    mode.label().to_lowercase(),
                    if only_doc { ", référence ou pièce correspondante" } else { "" }
                ),
                if count > 0 { Tone::Green } else { Tone::Gold },
            );
        }
    }
    if action_create_fees {
        if let Some(dm) = app.dossier.as_mut() {
            let r_id = app.banque.selected_releve.clone();
            let pending: Vec<Operation> = dm.operations.iter().filter(|o| o.releve == r_id && o.pointage_ligne.is_empty() && o.montant < 0).cloned().collect();
            if pending.is_empty() {
                app.toast("Aucun frais non pointé à créer.", Tone::Gold);
            } else {
                app.confirm = Some(ConfirmState {
                    title: "Comptabiliser les frais manquants".into(),
                    message: format!("{} opération(s) négative(s) non pointée(s) vont créer une écriture de frais (627 / banque), puis être pointées. Vérifiez les libellés et le compte de charge.", pending.len()),
                    action: ConfirmAction::BankCreateFees(r_id),
                    confirm_label: "Créer et pointer".into(),
                    danger: false,
                });
            }
        }
    }
    if action_suspense {
        let releve = app.banque.selected_releve.clone();
        app.confirm = Some(ConfirmState {
            title: "Créer les suspens bancaires".into(),
            message: "Chaque encaissement non pointé sans écriture correspondante va être porté en compte d'attente 471, puis pointé. Aucun produit n'est constaté et aucun paiement n'est créé.".into(),
            action: ConfirmAction::BankSuspense(releve),
            confirm_label: "Créer les suspens".into(),
            danger: false,
        });
    }
    if action_close {
        let releve = app.banque.selected_releve.clone();
        app.confirm = Some(ConfirmState {
            title: "Clôturer le rapprochement".into(),
            message: "La clôture enregistre un état daté. Elle n'est possible que si le solde comptable égale le solde final du relevé. Les opérations non pointées restent visibles.".into(),
            action: ConfirmAction::CloseRapprochement(releve),
            confirm_label: "Clôturer".into(),
            danger: false,
        });
    }
    if open_import {
        app.modal_bank = true;
        app.bank.text.clear();
        app.bank.report = None;
        app.bank.error.clear();
        if let Some(r) = &selected {
            app.bank.solde_initial = fmt_money_plain(r.solde_initial);
            app.bank.solde_final = fmt_money_plain(r.solde_final);
            app.bank.debut = r.debut.iso();
            app.bank.fin = r.fin.iso();
        } else {
            app.bank.solde_initial = fmt_money_plain(bank_bal);
            app.bank.debut = d.exercice(&app.exo).map(|e| e.debut.iso()).unwrap_or_default();
            app.bank.fin = d.exercice(&app.exo).map(|e| e.fin.iso()).unwrap_or_default();
        }
    }
    if quick_transfer {
        app.open_quick(QuickKind::Virement, None);
        app.quick.amount = "1 000,00".into();
        app.quick.label = "Virement interne".into();
    }
    let _ = action_unpoint;
}
