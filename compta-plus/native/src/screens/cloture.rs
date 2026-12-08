use crate::app::{App, ConfirmAction, ConfirmState, Screen};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText};

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour préparer sa clôture.", |_ui| {});
        return;
    };
    let checks = d.closing_checks();
    let failed = checks.iter().filter(|c| !c.ok).count();
    let x = d.exercice(&app.exo).cloned().unwrap_or_else(|| d.current_exercice());
    let mut nav: Option<Screen> = None;
    let mut backup = false;
    let mut close = false;
    let mut create_reg = false;
    let mut create_dotations = false;
    let mut add_immo = false;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Clôture");
            ui.add_space(2.0);
            muted(ui, "Contrôles, régularisations en brouillon, sauvegarde vérifiée, verrouillage et à-nouveaux générés une seule fois.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Sauvegarder et vérifier").clicked() {
                backup = true;
            }
            badge(ui, if failed == 0 { "Contrôles au vert" } else { "Contrôles à traiter" }, if failed == 0 { Tone::Green } else { Tone::Gold });
        });
    });
    ui.add_space(10.0);

    if d.type_dossier == TypeDossier::Education {
        egui::Frame::new().fill(GOLD_SOFT).corner_radius(egui::CornerRadius::same(7)).inner_margin(egui::Margin::symmetric(12, 8)).show(ui, |ui| {
            ui.label(RichText::new("Dossier Éducation : la clôture est un exercice de simulation. Aucun dépôt, paiement ou verrou de production n'en résulte.").size(10.4).color(Color32::from_rgb(124, 89, 30)));
        });
        ui.add_space(8.0);
    }

    let total_w = ui.available_width();
    let left_w = (total_w * 0.58).max(480.0);
    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            ui::card(ui, "closing_checks", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, &format!("Contrôles de fin d'exercice {}", x.label));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, &format!("{}/{}", checks.len() - failed, checks.len()), if failed == 0 { Tone::Green } else { Tone::Gold });
                    });
                });
                ui.add_space(2.0);
                progress(ui, (checks.len() - failed) as f32 / checks.len().max(1) as f32);
                ui.add_space(6.0);
                for c in &checks {
                    ui.horizontal(|ui| {
                        let (rect, _) = ui.allocate_exact_size(egui::vec2(18.0, 18.0), egui::Sense::hover());
                        if c.ok {
                            ui.painter().circle_filled(rect.center(), 7.0, GREEN);
                            ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, "✓", egui::FontId::proportional(9.0), Color32::WHITE);
                        } else {
                            ui.painter().circle_stroke(rect.center(), 7.0, egui::Stroke::new(1.4, GOLD));
                        }
                        ui.vertical(|ui| {
                            ui.label(RichText::new(&c.label).size(10.8).color(INK));
                            ui.label(RichText::new(&c.detail).size(9.4).color(if c.ok { MUTED } else { GOLD }));
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if !c.ok && ui::text_button(ui, "Traiter").clicked() {
                                nav = Some(match c.action.as_str() {
                                    "saisie" => Screen::Saisie,
                                    "banque" => Screen::Banque,
                                    "pieces" => Screen::Pieces,
                                    "tva" => Screen::Tva,
                                    "etats" => Screen::Etats,
                                    _ => Screen::Cloture,
                                });
                            }
                        });
                    });
                    ui.add_space(2.0);
                }
            });
            ui.add_space(10.0);
            ui::card(ui, "regularisations", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, "Régularisations en brouillon");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, "Jamais validées automatiquement", Tone::Gold);
                    });
                });
                small(ui, "Charges et produits constatés d'avance, factures non parvenues ou à établir, stocks, provisions. Chaque brouillon reste à contrôler et valider.");
                ui.add_space(5.0);
                egui::Grid::new("reg_form").num_columns(4).spacing([10.0, 6.0]).show(ui, |ui| {
                    ui.label(RichText::new("Type").size(10.2).color(MUTED));
                    egui::ComboBox::from_id_salt("reg_kind")
                        .selected_text(["Charges constatées d'avance", "Produits constatés d'avance", "Factures non parvenues", "Factures à établir", "Variation de stock", "Provision"][app.cloture.reg_kind.min(5)])
                        .width(240.0)
                        .show_ui(ui, |ui| {
                            for (i, l) in ["Charges constatées d'avance", "Produits constatés d'avance", "Factures non parvenues", "Factures à établir", "Variation de stock", "Provision"].iter().enumerate() {
                                if ui.selectable_label(app.cloture.reg_kind == i, *l).clicked() {
                                    app.cloture.reg_kind = i;
                                }
                            }
                        });
                    ui.label(RichText::new("Montant").size(10.2).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.cloture.reg_amount).hint_text("1 500,00").desired_width(120.0));
                    ui.end_row();
                    ui.label(RichText::new("Libellé").size(10.2).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.cloture.reg_label).hint_text("ex. assurance payée d'avance").desired_width(280.0));
                    ui.label(RichText::new("Date").size(10.2).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.cloture.reg_date).hint_text("2025-12-31").desired_width(120.0));
                    ui.end_row();
                });
                if ui::ghost_button(ui, "Créer le brouillon de régularisation").clicked() {
                    create_reg = true;
                }
                ui.add_space(5.0);
                let drafts: Vec<Ecriture> = d
                    .ecritures
                    .iter()
                    .filter(|e| e.exercice == app.exo && e.statut == Statut::Brouillon && e.reference.starts_with("REG-"))
                    .cloned()
                    .collect();
                if drafts.is_empty() {
                    small(ui, "Aucune régularisation en attente.");
                }
                for e in drafts.iter().rev().take(6) {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(e.date_compta.fr()).size(9.4).color(MUTED));
                        ui.label(RichText::new(&e.libelle).size(9.8).color(INK));
                        status_badge(ui, "Brouillon");
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(d.entry_totals(&e.id).0)).size(9.6));
                        });
                    });
                }
            });
            ui.add_space(10.0);
            ui::card(ui, "immos", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, "Immobilisations et dotations");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui::text_button(ui, "+ Ajouter").clicked() {
                            add_immo = true;
                        }
                        if ui::ghost_button(ui, "Générer les dotations en brouillon").clicked() {
                            create_dotations = true;
                        }
                    });
                });
                small(ui, "Registre et plan linéaire. La dotation suit le prorata temporis EBP (base 360 ou 365 jours, jours de mise en service inclus) ; le brouillon reste à vérifier.");
                if app.cloture.show_immo {
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_libelle).hint_text("Libellé").desired_width(220.0));
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_compte).hint_text("Compte 2183").desired_width(90.0));
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_amort).hint_text("Amort. 28183").desired_width(100.0));
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_base).hint_text("Base 8 000,00").desired_width(110.0));
                    });
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_duree).hint_text("Durée 3").desired_width(70.0));
                        ui.add(egui::TextEdit::singleline(&mut app.cloture.immo_date).hint_text("2025-01-01").desired_width(100.0));
                        ui.label(RichText::new("Base du prorata").size(9.2).color(MUTED));
                        egui::ComboBox::from_id_salt("immo_base_jours")
                            .selected_text(if app.cloture.immo_base_jours == 360 { "360 jours" } else { "365 jours" })
                            .width(96.0)
                            .show_ui(ui, |ui| {
                                ui.selectable_value(&mut app.cloture.immo_base_jours, 365, "365 jours");
                                ui.selectable_value(&mut app.cloture.immo_base_jours, 360, "360 jours");
                            });
                        if ui::ghost_button(ui, "Ajouter").clicked() {
                            add_immo = true;
                        }
                    });
                    small(ui, "365 jours par défaut ; 360 pour le décompte 30/360 d'EBP.");
                }
                egui::Grid::new("immo_grid").num_columns(6).striped(true).spacing([12.0, 6.0]).show(ui, |ui| {
                    for h in ["Libellé", "Base", "Durée", "Base j.", "Dotation exercice", "VNC fin"] {
                        ui.label(RichText::new(h).size(9.0).color(MUTED).strong());
                    }
                    ui.end_row();
                    for i in &d.immos {
                        let dot = d.dotation_annuelle(i, x.fin);
                        let vnc = (i.base - d.amortissement_cumule(i, x.fin)).max(0);
                        ui.label(RichText::new(&i.libelle).size(9.6).color(INK));
                        ui.label(RichText::new(fmt_money(i.base)).size(9.4));
                        ui.label(RichText::new(format!("{} ans", i.duree)).size(9.4).color(MUTED));
                        ui.label(RichText::new(format!("{}", if i.base_jours == 360 { 360 } else { 365 })).size(9.2).color(MUTED));
                        ui.label(RichText::new(fmt_money(dot)).size(9.5).color(ACCENT_DARK));
                        ui.label(RichText::new(fmt_money(vnc)).size(9.3).color(MUTED));
                        ui.end_row();
                    }
                });
                if d.immos.is_empty() {
                    small(ui, "Aucune immobilisation au registre.");
                }
            });
        });
        ui.add_space(12.0);
        ui.allocate_ui_with_layout(egui::vec2((total_w - left_w - 12.0).max(340.0), 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width((total_w - left_w - 12.0).max(340.0)); ui.set_width((total_w - left_w - 12.0).max(340.0));
            ui::card(ui, "close_panel", |ui| {
                h2(ui, "Clôturer l'exercice");
                small(ui, "La clôture verrouille la période, conserve l'historique et génère les à-nouveaux une seule fois. Elle exige un rôle habilité et une sauvegarde vérifiée.");
                ui.add_space(5.0);
                ui::key_value(ui, "Exercice", &format!("{} · {} au {}", x.label, x.debut.fr(), x.fin.fr()));
                ui::key_value(ui, "Rôle actif", d.role().label());
                ui::key_value(ui, "Contrôles en échec", &format!("{}", failed));
                ui::key_value(ui, "Sauvegarde vérifiée", if app.cloture.backup_ready { "Oui" } else { "Non" });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if ui::ghost_button(ui, "Sauvegarder maintenant").clicked() {
                        backup = true;
                    }
                });
                if !app.cloture.backup_report.is_empty() {
                    egui::Frame::new().fill(if app.cloture.backup_ready { GREEN_SOFT } else { GOLD_SOFT }).corner_radius(egui::CornerRadius::same(6)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                        ui.label(RichText::new(&app.cloture.backup_report).size(9.3).color(if app.cloture.backup_ready { GREEN } else { Color32::from_rgb(124, 89, 30) }));
                    });
                    if !app.cloture.backup_path.is_empty() {
                        ui.label(RichText::new(&app.cloture.backup_path).size(8.0).color(FAINT));
                    }
                }
                ui.add_space(6.0);
                ui.label(RichText::new("Date de clôture").size(10.0).color(MUTED));
                if app.cloture.close_date.is_empty() {
                    app.cloture.close_date = x.fin.iso();
                }
                ui.add(egui::TextEdit::singleline(&mut app.cloture.close_date).desired_width(120.0));
                ui.checkbox(&mut app.cloture.confirm, RichText::new("Je confirme la clôture définitive et l'écriture des à-nouveaux.").size(10.0));
                let ready = app.cloture.backup_ready && app.cloture.confirm && failed == 0 && app.can_validate() && !d.is_closed(&x.label);
                if primary_button_enabled(ui, ready, "Clôturer définitivement", "Sauvegarde vérifiée, contrôles au vert et rôle validation requis.").clicked() {
                    close = true;
                }
                if d.is_closed(&x.label) {
                    ui.label(RichText::new(format!("Exercice {} déjà clôturé. Les à-nouveaux existent ; aucune duplication n'est possible.", x.label)).size(9.6).color(GREEN));
                }
                if !app.cloture.result.is_empty() {
                    ui.label(RichText::new(&app.cloture.result).size(9.4).color(GREEN));
                }
            });
            ui.add_space(10.0);
            ui::card(ui, "close_history", |ui| {
                h2(ui, "Historique des clôtures");
                if d.clotures.is_empty() {
                    small(ui, "Aucune clôture enregistrée.");
                }
                for c in d.clotures.iter().rev().take(5) {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(&c.exercice).size(10.0).strong().color(ACCENT_DARK));
                        status_badge(ui, "Clôturé");
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(&c.date[..10.min(c.date.len())]).size(9.1).color(MUTED));
                        });
                    });
                    ui.label(RichText::new(&c.note).size(8.8).color(MUTED));
                }
            });
            ui.add_space(10.0);
            ui::card(ui, "close_an", |ui| {
                h2(ui, "À-nouveaux");
                small(ui, "Générés depuis les seuls comptes de bilan, détail 401/411 par auxiliaire, sans repasser charges, produits ni TVA. Une seconde exécution est refusée.");
                if let Some(next) = d.exercices.iter().find(|e| e.label != x.label && e.statut == "ouvert") {
                    ui::key_value(ui, "Exercice ouvert", &next.label);
                    if ui::text_button(ui, "Voir le grand livre").clicked() {
                        app.exo = next.label.clone();
                        nav = Some(Screen::Etats);
                    }
                } else {
                    small(ui, "Les à-nouveaux apparaîtront après la clôture.");
                }
            });
        });
    });

    if let Some(screen) = nav {
        app.screen = screen;
    }
    if backup {
        let _ = app.do_backup();
        app.cloture.confirm = false;
    }
    if create_reg {
        create_regularisation(app);
    }
    if create_dotations {
        generate_dotations(app);
    }
    if add_immo {
        if !app.cloture.show_immo {
            app.cloture.show_immo = true;
        } else if !app.cloture.immo_libelle.trim().is_empty() {
            if let Some(dm) = app.dossier.as_mut() {
                let base = parse_money(&app.cloture.immo_base).unwrap_or(0);
                let duree: u32 = app.cloture.immo_duree.parse().unwrap_or(0);
                let date = Date::parse(&app.cloture.immo_date).unwrap_or_else(|| Date::new(2025, 1, 1));
                if base > 0 && duree > 0 {
                    let id = dm.next_id("IM");
                    dm.immos.push(Immo {
                        id,
                        libelle: app.cloture.immo_libelle.trim().to_string(),
                        compte: if app.cloture.immo_compte.trim().is_empty() { "2183".into() } else { app.cloture.immo_compte.trim().to_string() },
                        compte_amort: if app.cloture.immo_amort.trim().is_empty() { "28183".into() } else { app.cloture.immo_amort.trim().to_string() },
                        date_service: date,
                        base,
                        duree,
                        base_jours: if app.cloture.immo_base_jours == 360 { 360 } else { 365 },
                        methode: "linéaire".into(),
                        cession_date: None,
                        cession_valeur: 0,
                        actif: true,
                    });
                    dm.audit("creation_immo", &app.cloture.immo_libelle.clone(), "Immobilisation ajoutée au registre.");
                    app.cloture.immo_libelle.clear();
                    app.cloture.immo_base.clear();
                    app.cloture.immo_duree.clear();
                    app.cloture.show_immo = false;
                    app.dirty = true;
                    app.save();
                    app.toast("Immobilisation ajoutée au registre.", Tone::Green);
                } else {
                    app.toast("Base et durée doivent être renseignées.", Tone::Gold);
                }
            }
        }
    }
    if close {
        app.confirm = Some(ConfirmState {
            title: "Clôture définitive".into(),
            message: format!(
                "Exercice {} : la clôture verrouille la période, enregistre l'état daté et génère les à-nouveaux. Aucune écriture ne pourra plus être ajoutée à cet exercice ; les corrections se feront sur l'exercice suivant. Sauvegarde : {}.",
                x.label,
                if app.cloture.backup_path.is_empty() { "à vérifier" } else { &app.cloture.backup_path }
            ),
            action: ConfirmAction::CloseExercice,
            confirm_label: "Confirmer la clôture".into(),
            danger: true,
        });
    }
    let _ = x;
}

fn create_regularisation(app: &mut App) {
    if !app.can_edit() {
        app.toast("Rôle insuffisant.", Tone::Red);
        return;
    }
    let amount = parse_money(&app.cloture.reg_amount).unwrap_or(0);
    if amount <= 0 {
        app.toast("Montant de régularisation invalide.", Tone::Gold);
        return;
    }
    let date = Date::parse(&app.cloture.reg_date)
        .or_else(|| Date::parse(&app.default_quick_date()))
        .unwrap_or_else(|| Date::new(2025, 12, 31));
    let label = if app.cloture.reg_label.trim().is_empty() { "Régularisation de clôture".into() } else { app.cloture.reg_label.trim().to_string() };
    let kind = app.cloture.reg_kind;
    let Some(d) = app.dossier.as_mut() else { return };
    let exo = d.exercice_courant.clone();
    let id = d.next_id("E");
    d.ecritures.push(Ecriture {
        id: id.clone(),
        journal: "OD".into(),
        exercice: exo,
        date_op: date,
        date_piece: date,
        date_compta: date,
        libelle: label.clone(),
        reference: format!("REG-{}-{}", kind, date.iso()),
        doc_type: DocType::Autre,
        origine: "regularisation".into(),
        exoneration: "HORS_CHAMP".into(),
        created_at: now_iso(),
        ..Default::default()
    });
    let (debit_account, credit_account) = match kind {
        0 => ("486", "606"),
        1 => ("706", "487"),
        2 => ("606", "408"),
        3 => ("4181", "706"),
        4 => ("3700", "6037"),
        _ => ("6815", "1511"),
    };
    for (i, (compte, sens)) in [(debit_account, 1), (credit_account, -1)].iter().enumerate() {
        let lid = d.next_id("L");
        d.lignes.push(Ligne {
            id: lid,
            ecriture: id.clone(),
            ordre: i as u32,
            compte: compte.to_string(),
            libelle: label.clone(),
            debit: if *sens > 0 { amount } else { 0 },
            credit: if *sens < 0 { amount } else { 0 },
            ..Default::default()
        });
    }
    d.audit("regularisation_brouillon", &id, &format!("{} — {}", label, fmt_money(amount)));
    app.cloture.reg_amount.clear();
    app.cloture.reg_label.clear();
    app.dirty = true;
    app.save();
    app.toast("Régularisation créée en brouillon ; contrôle et validation requis.", Tone::Accent);
}

fn generate_dotations(app: &mut App) {
    let date = Date::parse(&app.default_quick_date()).unwrap_or_else(|| Date::new(2025, 12, 31));
    let Some(d) = app.dossier.as_mut() else { return };
    let exo = d.exercice_courant.clone();
    let year = exo.clone();
    if d.ecritures.iter().any(|e| e.exercice == exo && e.reference.starts_with(&format!("IMMO-{year}"))) {
        app.toast("Les dotations de cet exercice existent déjà : aucune duplication.", Tone::Gold);
        return;
    }
    let fin = d.exercice(&exo).map(|e| e.fin).unwrap_or(date);
    let mut count = 0;
    let immos: Vec<Immo> = d.immos.iter().filter(|i| i.actif).cloned().collect();
    for im in immos {
        let dot = d.dotation_annuelle(&im, fin);
        if dot <= 0 {
            continue;
        }
        let id = d.next_id("E");
        d.ecritures.push(Ecriture {
            id: id.clone(),
            journal: "OD".into(),
            exercice: exo.clone(),
            date_op: fin,
            date_piece: fin,
            date_compta: fin,
            libelle: format!("Dotation aux amortissements — {}", im.libelle),
            reference: format!("IMMO-{year}-{}", im.id),
            doc_type: DocType::Autre,
            origine: "dotation".into(),
            exoneration: "HORS_CHAMP".into(),
            created_at: now_iso(),
            ..Default::default()
        });
        for (i, (compte, debit)) in [("6811", true), (im.compte_amort.as_str(), false)].iter().enumerate() {
            let lid = d.next_id("L");
            d.lignes.push(Ligne {
                id: lid,
                ecriture: id.clone(),
                ordre: i as u32,
                compte: compte.to_string(),
                libelle: format!("Dotation {}", im.libelle),
                debit: if *debit { dot } else { 0 },
                credit: if *debit { 0 } else { dot },
                ..Default::default()
            });
        }
        count += 1;
    }
    d.audit("dotations_brouillon", &exo, &format!("{count} dotation(s) générée(s) en brouillon."));
    app.dirty = true;
    app.save();
    app.toast(format!("{count} dotation(s) générée(s) en brouillon, à contrôler."), Tone::Accent);
}
