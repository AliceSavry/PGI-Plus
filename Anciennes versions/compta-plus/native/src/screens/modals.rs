//! Modal dialogs: new dossier, Gestion Plus import, bank import, guided entry,
//! confirmations and help. Everything stays local.

use crate::app::{App, QuickKind, Screen};
use crate::demo::{self, DemoKind};
use crate::file_picker::{format_size, kind_label, quick_locations, FilePickTarget, PickSource};
use crate::gp_dossier::{self};
use crate::imports;
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText, Stroke};
use std::path::PathBuf;

pub fn show(app: &mut App, ctx: &egui::Context) {
    if app.modal_open() {
        // Soft scrim so the frosted dialog stands away from the page.
        egui::Area::new(egui::Id::new("modal_scrim"))
            .order(egui::Order::Middle)
            .fixed_pos(egui::pos2(0.0, 0.0))
            .interactable(false)
            .show(ctx, |ui| {
                ui.painter().rect_filled(
                    ctx.screen_rect(),
                    egui::CornerRadius::same(0),
                    Color32::from_rgba_unmultiplied(42, 46, 72, 22),
                );
            });
    }
    help_window(app, ctx);
    new_dossier_window(app, ctx);
    gp_window(app, ctx);
    gp_dossier_window(app, ctx);
    bank_window(app, ctx);
    quick_window(app, ctx);
    ocr_window(app, ctx);
    file_picker_window(app, ctx);
    confirm_window(app, ctx);
}

fn window_style<'a>(w: egui::Window<'a>) -> egui::Window<'a> {
    w.collapsible(false)
        .resizable(false)
        .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
        .frame(
            egui::Frame::new()
                .fill(CARD)
                .stroke(Stroke::new(1.0, EDGE))
                .corner_radius(egui::CornerRadius::same(18))
                .inner_margin(egui::Margin::symmetric(22, 20))
                .shadow(egui::epaint::Shadow {
                    offset: [0, 14],
                    blur: 40,
                    spread: 0,
                    color: Color32::from_rgba_unmultiplied(72, 74, 140, 40),
                }),
        )
}

fn help_window(app: &mut App, ctx: &egui::Context) {
    if !app.show_help {
        return;
    }
    let mut open = true;
    window_style(egui::Window::new("Aide et raccourcis"))
        .open(&mut open)
        .default_width(560.0)
        .max_height(640.0)
        .collapsible(false)
        .show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui::draw_logo(ui, 26.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new("Compta Plus — mode d'emploi rapide").size(15.0).strong());
                    ui.label(RichText::new("Tout est local ; aucune donnée ne quitte cet ordinateur.").size(10.5).color(MUTED));
                });
            });
            ui.add_space(8.0);
            ui.separator();
            ui.label(RichText::new("Le premier parcours, sur le dossier AES").size(12.5).strong().color(ACCENT_DARK));
            for (n, text) in [
                (0, "Accueil → Importer de Gestion Plus : reprendre un dossier complet (identité, exercice, journaux, plan, tiers, TVA, analytique, soldes) dans un dossier isolé."),
                (1, "Accueil → Parcours de recette → Importer : la facture Gestion Plus, son avoir et le PDF arrivent en brouillon."),
                (2, "Valider les brouillons : contrôle du débit/crédit, de la période, des comptes et de la TVA."),
                (3, "Enregistrer le règlement de 700 € (saisie guidée), puis lettrer facture + avoir + règlement : reste dû 380 €."),
                (4, "Banque → importer le relevé de février, pointer le règlement existant, comptabiliser les frais de 20 €."),
                (5, "TVA → contrôler le brouillon du mois, enregistrer l'instantané daté, puis déposer manuellement sur impots.gouv.fr."),
                (6, "Clôture → vérifier la liste de contrôles, sauvegarder, clôturer : les à-nouveaux sont générés une seule fois."),
            ] {
                ui.horizontal(|ui| {
                    let (rect, _) = ui.allocate_exact_size(egui::vec2(18.0, 18.0), egui::Sense::hover());
                    ui.painter().circle_filled(rect.center(), 8.0, ACCENT_SOFT);
                    ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, format!("{n}"), egui::FontId::proportional(9.0), ACCENT_DARK);
                    ui.label(RichText::new(text).size(10.8).color(INK));
                });
                ui.add_space(3.0);
            }
            ui.add_space(6.0);
            ui.separator();
            egui::Grid::new("help_shortcuts")
                .num_columns(2)
                .spacing([22.0, 5.0])
                .show(ui, |ui| {
                    for (k, v) in [
                        ("Ctrl + N", "Nouvelle écriture guidée"),
                        ("Ctrl + S", "Enregistrer le dossier"),
                        ("Ctrl + Entrée", "Contrôler / valider l'écriture ouverte"),
                        ("Échap", "Fermer l'éditeur sans valider"),
                        ("F1", "Cette aide"),
                        ("Entrée", "Saisie au km : ajouter une ligne et passer au compte suivant"),
                    ] {
                        ui.label(RichText::new(k).strong().size(11.0).color(ACCENT_DARK));
                        ui.label(RichText::new(v).size(11.0).color(INK));
                        ui.end_row();
                    }
                });
            ui.add_space(6.0);
            ui.separator();
            ui.label(RichText::new("Personnaliser et accélérer la saisie").size(12.0).strong());
            for text in [
                "Pièces → Choisir un document depuis mon ordinateur (ou le même bouton dans l'éditeur d'écriture) : sélecteur local avec Documents, Bureau, Téléchargements, recherche et « Afficher tous les fichiers » ; le document choisi est copié dans le dossier, jamais seulement référencé.",
                "Réglages → Journaux : libellé, type, contrepartie proposée, activation ; suppression seulement si le journal n'a aucune écriture.",
                "Réglages → Plan comptable : ajout, libellé, indicateurs, filtre par classe, export CSV ; suppression seulement si le compte n'a aucune ligne.",
                "Réglages → Analytique : axes, sections et projets Projet Plus ; une section peut être rattachée à un projet et la ventilation se saisit dans l'éditeur d'écriture (bouton AX).",
                "Saisie au km : grille clavier, Entrée ajoute une ligne, Ctrl + Entrée valide ; les comptes inconnus peuvent être créés à la volée.",
                "Saisie → Lire un achat (OCR) : PDF texte ou photo via le moteur OCR local Windows, fournisseur reconnu, compte et taux appris, brouillon d'achat à contrôler ; le document peut être joint à l'écriture.",
            ] {
                ui.label(RichText::new(format!("• {text}")).size(10.3).color(MUTED));
                ui.add_space(2.0);
            }
            ui.add_space(6.0);
            ui.separator();
            ui.label(RichText::new("Ce qui reste manuel dans cette version").size(12.0).strong());
            for text in [
                "Le dépôt de la CA3 et son paiement sur impots.gouv.fr : Compta Plus prépare un brouillon de contrôle, jamais un envoi fiscal.",
                "Les connecteurs EDI-TVA, banque connectée, GED&ON Plus et facturation électronique : interfaces prévues, non opérationnelles sans contrat, identifiants de test et preuve.",
                "L'OCR des factures fournisseurs est local : le PDF texte est lu directement, une photo passe par le moteur OCR de Windows. La proposition reste un brouillon, avec contrôle humain et apprentissage du compte par fournisseur.",
                "La authentification multi-utilisateur par mot de passe : les rôles sont locaux dans cette version, sans réseau.",
            ] {
                ui.label(RichText::new(format!("• {text}")).size(10.4).color(MUTED));
                ui.add_space(2.0);
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if primary_button(ui, "Fermer").clicked() {
                    app.show_help = false;
                }
                ui.label(RichText::new("Version 1.0 · licence MIT · sources publiques citées dans le dossier app/.").size(9.5).color(FAINT));
            });
        });
    if !open {
        app.show_help = false;
    }
}

fn new_dossier_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_new_dossier {
        return;
    }
    let mut open = true;
    let mut create = false;
    let mut cancel = false;
    window_style(egui::Window::new("Nouveau dossier"))
        .open(&mut open)
        .default_width(500.0)
        .collapsible(false)
        .resizable(false)
        .show(ctx, |ui| {
            ui.label(RichText::new("Un dossier est une enveloppe isolée : plan, journaux, écritures, pièces, exports et sauvegardes ne sont jamais partagés.").size(10.8).color(MUTED));
            ui.add_space(8.0);
            egui::Grid::new("new_dossier_grid")
                .num_columns(2)
                .spacing([14.0, 8.0])
                .show(ui, |ui| {
                    ui.label(RichText::new("Raison sociale").size(11.0).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.new_dossier.nom).hint_text("Ex. Atelier Dupont").desired_width(320.0));
                    ui.end_row();
                    ui.label(RichText::new("Profil").size(11.0).color(MUTED));
                    egui::ComboBox::from_id_salt("new_type")
                        .selected_text(TypeDossier::Entreprise.label())
                        .width(220.0)
                        .show_ui(ui, |ui| {
                            let types = [TypeDossier::Entreprise, TypeDossier::Association, TypeDossier::Education];
                            for (i, t) in types.iter().enumerate() {
                                if ui.selectable_label(app.new_dossier.type_idx == i, t.label()).clicked() {
                                    app.new_dossier.type_idx = i;
                                }
                            }
                        });
                    ui.end_row();
                    ui.label(RichText::new("Exercice").size(11.0).color(MUTED));
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.new_dossier.exercice).desired_width(80.0));
                        ui.label(RichText::new("libellé").size(9.5).color(FAINT));
                        ui.add(egui::TextEdit::singleline(&mut app.new_dossier.debut).hint_text("2025-01-01").desired_width(100.0));
                        ui.label(RichText::new("→").size(9.5).color(FAINT));
                        ui.add(egui::TextEdit::singleline(&mut app.new_dossier.fin).hint_text("2025-12-31").desired_width(100.0));
                    });
                    ui.end_row();
                    ui.label(RichText::new("TVA").size(11.0).color(MUTED));
                    egui::ComboBox::from_id_salt("new_regime")
                        .selected_text(RegimeTva::from_code(["encaissement", "debits", "franchise", "exonere"][app.new_dossier.regime_idx.min(3)]).label())
                        .width(300.0)
                        .show_ui(ui, |ui| {
                            for (i, r) in [RegimeTva::Encaissement, RegimeTva::Debits, RegimeTva::Franchise, RegimeTva::Exonere].iter().enumerate() {
                                if ui.selectable_label(app.new_dossier.regime_idx == i, r.label()).clicked() {
                                    app.new_dossier.regime_idx = i;
                                }
                            }
                        });
                    ui.end_row();
                    ui.label(RichText::new("SIREN / ville").size(11.0).color(MUTED));
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.new_dossier.siren).hint_text("9 chiffres").desired_width(120.0));
                        ui.add(egui::TextEdit::singleline(&mut app.new_dossier.ville).hint_text("Ville").desired_width(170.0));
                    });
                    ui.end_row();
                });
            ui.add_space(8.0);
            if app.new_dossier.type_idx == 2 {
                egui::Frame::new()
                    .fill(GOLD_SOFT)
                    .corner_radius(egui::CornerRadius::same(6))
                    .inner_margin(egui::Margin::symmetric(10, 7))
                    .show(ui, |ui| {
                        ui.label(RichText::new("Profil Éducation : filigrane, exports de simulation, aucune émission ni dépôt réel. Le régime TVA est forcé à « exonéré » et reste modifiable ensuite avec un avertissement.").size(10.0).color(Color32::from_rgb(124, 89, 30)));
                    });
                ui.add_space(6.0);
            }
            ui.horizontal(|ui| {
                if primary_button(ui, "Créer et ouvrir").clicked() {
                    create = true;
                }
                if ui::text_button(ui, "Annuler").clicked() {
                    cancel = true;
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("Plan PCG 2025 et journaux standard créés automatiquement.").size(9.5).color(FAINT));
                });
            });
        });
    if create {
        let name = app.new_dossier.nom.trim().to_string();
        if name.is_empty() {
            app.toast("Indiquez une raison sociale.", Tone::Red);
        } else {
            let kind = match app.new_dossier.type_idx {
                1 => TypeDossier::Association,
                2 => TypeDossier::Education,
                _ => TypeDossier::Entreprise,
            };
            let exo = if app.new_dossier.exercice.trim().is_empty() { "2025" } else { app.new_dossier.exercice.trim() };
            match app.store.create_empty(&name, kind, exo) {
                Ok(mut d) => {
                    d.siren = app.new_dossier.siren.trim().to_string();
                    d.ville = app.new_dossier.ville.trim().to_string();
                    d.regime_tva = if kind == TypeDossier::Education {
                        RegimeTva::Exonere
                    } else {
                        RegimeTva::from_code(["encaissement", "debits", "franchise", "exonere"][app.new_dossier.regime_idx.min(3)])
                    };
                    d.periodicite = if d.regime_tva.assujetti() { Periodicite::Mensuelle } else { Periodicite::Annuelle };
                    let y: i32 = exo.parse().unwrap_or(2025);
                    let deb = Date::parse(&app.new_dossier.debut).unwrap_or(Date::new(y, 1, 1));
                    let fin = Date::parse(&app.new_dossier.fin).unwrap_or(Date::new(y, 12, 31));
                    if deb <= fin {
                        if let Some(x) = d.exercices.first_mut() {
                            x.debut = deb;
                            x.fin = fin;
                        }
                    }
                    let did = d.id.clone();
                    d.audit("creation", &did, "Dossier créé depuis l'interface ; plan PCG 2025 et journaux initialisés.");
                    let _ = app.store.save_dossier(&d);
                    app.store.touch_registry(&d);
                    app.exo = d.exercice_courant.clone();
                    app.dossier = Some(d);
                    app.reset_workspace();
                    app.modal_new_dossier = false;
                    app.screen = crate::app::Screen::Accueil;
                    app.toast("Dossier créé et isolé.", Tone::Green);
                }
                Err(e) => app.toast(format!("Création impossible : {e}"), Tone::Red),
            }
        }
    } else if !open || cancel {
        app.modal_new_dossier = false;
    }
}

fn gp_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_gp {
        return;
    }
    let mut open = true;
    let mut do_load = false;
    let mut do_preview = false;
    let mut do_import = false;
    let mut do_close = false;
    window_style(egui::Window::new("Importer depuis Gestion Plus"))
        .open(&mut open)
        .default_width(860.0)
        .max_height(700.0)
        .collapsible(false)
        .show(ctx, |ui| {
            ui.label(RichText::new("Contrat versionné GESTIONPLUS-COMPTA-V1 · factures validées, avoirs, acomptes, situations et règlements. Les devis et factures provisoires sont exclus.").size(10.6).color(MUTED));
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.gp.path).hint_text("Chemin du fichier CSV / TSV Gestion Plus").desired_width(560.0));
                if ui::ghost_button(ui, "Lire").clicked() {
                    do_load = true;
                }
                if ui::text_button(ui, "Charger l'exemple AES").clicked() {
                    if let Some(d) = &app.dossier {
                        let p = app.store.dossier_dir(&d.id).join("imports").join("aes-gestionplus-2025.csv");
                        app.gp.path = p.to_string_lossy().to_string();
                        do_load = true;
                    }
                }
            });
            ui.add_space(5.0);
            ui.add(
                egui::TextEdit::multiline(&mut app.gp.text)
                    .hint_text("Collez ici le contenu du fichier, ou utilisez Lire / le glisser-déposer.")
                    .desired_rows(5)
                    .desired_width(f32::INFINITY)
                    .font(egui::TextStyle::Monospace),
            );
            ui.horizontal(|ui| {
                if ui::ghost_button(ui, "Prévisualiser").clicked() {
                    do_preview = true;
                }
                ui.checkbox(&mut app.gp.validate_after, RichText::new("Valider les écritures après import").size(11.0));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("Clé d'idempotence : source + entité + type + identifiant + révision.").size(9.2).color(FAINT));
                });
            });
            if !app.gp.error.is_empty() {
                ui.label(RichText::new(&app.gp.error).size(10.5).color(RED));
            }
            ui.add_space(5.0);
            let report = app.gp.report.clone().or_else(|| app.gp.preview.clone());
            if let Some(rep) = report {
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Aperçu par document").size(12.0).strong());
                    badge(ui, &format!("{} nouveau(x)", rep.new_entries), if rep.new_entries > 0 { Tone::Green } else { Tone::Neutral });
                    badge(ui, &format!("{} doublon(s)", rep.duplicates), Tone::Neutral);
                    badge(ui, &format!("{} conflit(s)", rep.conflicts), if rep.conflicts > 0 { Tone::Red } else { Tone::Neutral });
                    badge(ui, &format!("{} rejet(s)", rep.rejected), if rep.rejected > 0 { Tone::Red } else { Tone::Neutral });
                    badge(ui, &format!("{} exclu(s)", rep.excluded), Tone::Gold);
                });
                ui.add_space(4.0);
                egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(250.0).show(ui, |ui| {
                    egui::Grid::new("gp_preview").num_columns(6).striped(true).spacing([10.0, 6.0]).show(ui, |ui| {
                        for h in ["Type", "Identifiant", "Date", "Total", "Statut", "Détail"] {
                            ui.label(RichText::new(h).size(9.3).color(MUTED).strong());
                        }
                        ui.end_row();
                        for r in &rep.rows {
                            ui.label(RichText::new(&r.doc_type).size(9.8).color(MUTED));
                            ui.label(RichText::new(&r.doc_id).size(10.2).color(INK));
                            ui.label(RichText::new(&r.date).size(9.8).color(MUTED));
                            ui.label(RichText::new(fmt_money(r.total)).size(10.2).color(INK));
                            status_badge(ui, &r.status);
                            ui.label(RichText::new(&r.message).size(9.2).color(MUTED));
                            ui.end_row();
                        }
                    });
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("Total débit {} / crédit {}", fmt_money(rep.debit), fmt_money(rep.credit))).size(10.0).color(MUTED));
                });
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if primary_button(ui, "Importer en brouillons").clicked() {
                    do_import = true;
                }
                if ui::text_button(ui, "Fermer").clicked() {
                    do_close = true;
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("Aucune écriture validée n'est remplacée ; un contenu modifié devient un conflit à analyser.").size(9.2).color(FAINT));
                });
            });
        });
    if do_load {
        match crate::platform_fs::read(&app.gp.path) {
            Ok(bytes) => {
                app.gp.text = decode_text(&bytes);
                app.gp.error.clear();
                app.gp.report = None;
                if let Some(d) = &app.dossier {
                    app.gp.preview = Some(imports::preview_gp(&app.gp.text, d));
                }
                app.toast("Fichier chargé.", Tone::Accent);
            }
            Err(e) => app.gp.error = format!("Lecture impossible : {e}"),
        }
    }
    if do_preview {
        if let Some(d) = &app.dossier {
            app.gp.preview = Some(imports::preview_gp(&app.gp.text, d));
            app.gp.report = None;
            app.gp.error.clear();
        }
    }
    if do_import {
        app.apply_gp_import();
    }
    if do_close || !open {
        app.modal_gp = false;
    }
}

fn gp_dossier_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_gp_dossier {
        return;
    }
    let mut open = true;
    let mut do_load = false;
    let mut do_analyse = false;
    let mut do_import = false;
    let mut do_close = false;
    let mut load_aes = false;
    let mut load_assoc = false;
    let mut open_existing: Option<String> = None;
    let preview = app.gp_dossier.preview.clone();
    let mut choices_changed = false;
    let preview_h = (ctx.screen_rect().height() - 440.0).clamp(150.0, 470.0);
    let window_h = (ctx.screen_rect().height() - 24.0).max(420.0);
    window_style(egui::Window::new("Importer un dossier depuis Gestion Plus"))
        .open(&mut open)
        .default_width(980.0)
        .max_height(window_h)
        .collapsible(false)
        .show(ctx, |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("Reprendre le dossier complet, pas seulement les factures").size(14.5).strong().color(INK));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    badge(ui, gp_dossier::GP_DOSSIER_CONTRACT, Tone::Accent);
                });
            });
            ui.label(
                RichText::new("Identité, exercice (même décalé), devise, journaux, plan comptable, tiers, banques, TVA, analytique, utilisateurs, modules et soldes d'ouverture. Le dossier créé est toujours une copie technique isolée : aucune fusion avec un dossier existant.")
                    .size(10.6)
                    .color(MUTED),
            );
            ui.add_space(7.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut app.gp_dossier.path)
                        .hint_text("Chemin du paquet .gpdossier exporté par Gestion Plus")
                        .desired_width(600.0),
                );
                if ui::ghost_button(ui, "Lire le fichier").clicked() {
                    do_load = true;
                }
                if ui::text_button(ui, "Exemple AES").clicked() {
                    load_aes = true;
                }
                if ui::text_button(ui, "Exemple association").clicked() {
                    load_assoc = true;
                }
            });
            ui.add_space(4.0);
            egui::ScrollArea::vertical()
                .id_salt("gp_dossier_source")
                .max_height(96.0)
                .auto_shrink([false, false])
                .show(ui, |ui| {
                    ui.add(
                        egui::TextEdit::multiline(&mut app.gp_dossier.text)
                            .hint_text("Collez ici le contenu du paquet Gestion Plus, ou utilisez Lire le fichier / un exemple.")
                            .desired_rows(4)
                            .desired_width(f32::INFINITY)
                            .font(egui::TextStyle::Monospace),
                    );
                });
            ui.horizontal(|ui| {
                if primary_button(ui, "Analyser le paquet").clicked() {
                    do_analyse = true;
                }
                ui.label(RichText::new("Aucune donnée n'est envoyée : le paquet reste local.").size(9.5).color(FAINT));
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("Clé d'idempotence : package_id + révision + empreinte.").size(9.2).color(FAINT));
                });
            });
            if !app.gp_dossier.error.is_empty() {
                ui.add_space(4.0);
                ui.label(RichText::new(&app.gp_dossier.error).size(10.6).color(RED));
            }
            if let Some(p) = &preview {
                ui.add_space(6.0);
                ui.separator();
                egui::ScrollArea::vertical().id_salt("gp_dossier_scroll").auto_shrink([false, false]).max_height(preview_h).show(ui, |ui| {
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(RichText::new(&p.entity_name).size(15.0).strong().color(INK));
                            ui.label(RichText::new(format!("{} · exercice {} · {} · {}", p.profile, p.exercise, p.period, p.vat)).size(10.4).color(MUTED));
                            ui.label(RichText::new(format!("Paquet {} · révision {} · source {} · généré le {}", p.package_id, p.revision, p.source, if p.generated_at.is_empty() { "—" } else { &p.generated_at })).size(9.5).color(FAINT));
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            status_badge(ui, &p.status);
                            badge(ui, &p.currency, Tone::Neutral);
                        });
                    });
                    ui.add_space(5.0);
                    ui.label(RichText::new(&p.message).size(10.8).color(if p.can_import { ACCENT_DARK } else { MUTED }));
                    ui.add_space(6.0);
                    egui::Frame::new()
                        .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 120))
                        .stroke(Stroke::new(1.0, RIM))
                        .corner_radius(egui::CornerRadius::same(9))
                        .inner_margin(egui::Margin::symmetric(10, 8))
                        .show(ui, |ui| {
                            ui.label(RichText::new("Ce qui sera repris").size(10.8).strong().color(INK));
                            ui.add_space(3.0);
                            ui.horizontal_wrapped(|ui| {
                                let mut locked = true;
                                ui.add_enabled(false, egui::Checkbox::new(&mut locked, RichText::new("Identité et exercice").size(10.4)));
                                if ui.checkbox(&mut app.gp_dossier.choices.journaux, RichText::new("Journaux").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.comptes, RichText::new("Plan comptable").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.tiers, RichText::new("Tiers").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.banques, RichText::new("Banques").size(10.4)).changed() { choices_changed = true; }
                                let mut tva_locked = true;
                                ui.add_enabled(false, egui::Checkbox::new(&mut tva_locked, RichText::new("TVA et règles").size(10.4)));
                                if ui.checkbox(&mut app.gp_dossier.choices.analytique, RichText::new("Analytique").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.utilisateurs, RichText::new("Utilisateurs").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.modules, RichText::new("Modules liés").size(10.4)).changed() { choices_changed = true; }
                                if ui.checkbox(&mut app.gp_dossier.choices.soldes, RichText::new("Soldes d'ouverture").size(10.4)).changed() { choices_changed = true; }
                            });
                            ui.label(RichText::new("L'identité, l'exercice et les paramètres de TVA sont obligatoires : ils verrouillent le dossier. Les comptes déjà utilisés ne sont jamais supprimés par un import.").size(9.2).color(FAINT));
                        });
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        for (label, n) in &p.counts {
                            ui.label(RichText::new(format!("{label} : {n}")).size(10.0).color(MUTED));
                            ui.label(RichText::new("·").size(9.5).color(FAINT));
                        }
                    });
                    if !p.modules.is_empty() {
                        ui.add_space(4.0);
                        ui.horizontal_wrapped(|ui| {
                            ui.label(RichText::new("Modules :").size(9.8).color(MUTED));
                            for m in p.modules.iter().take(6) {
                                badge(ui, m, if m.contains("inactif") { Tone::Neutral } else { Tone::Green });
                            }
                        });
                    }
                    ui.add_space(6.0);
                    ui.label(RichText::new("Contrôles avant création").size(11.0).strong().color(INK));
                    egui::Grid::new("gp_dossier_checks").num_columns(3).striped(true).spacing([10.0, 4.0]).show(ui, |ui| {
                        for c in &p.checks {
                            let tone = if c.ok { Tone::Green } else if c.blocking { Tone::Red } else { Tone::Gold };
                            badge(ui, if c.ok { "OK" } else if c.blocking { "BLOQUANT" } else { "À VOIR" }, tone);
                            ui.label(RichText::new(&c.label).size(10.4).color(INK));
                            ui.label(RichText::new(&c.detail).size(9.6).color(MUTED));
                            ui.end_row();
                        }
                    });
                    if !p.errors.is_empty() {
                        ui.add_space(5.0);
                        egui::Frame::new()
                            .fill(Color32::from_rgba_unmultiplied(255, 240, 238, 180))
                            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(190, 84, 70, 70)))
                            .corner_radius(egui::CornerRadius::same(7))
                            .inner_margin(egui::Margin::symmetric(9, 6))
                            .show(ui, |ui| {
                                ui.label(RichText::new("À corriger avant d'importer").size(10.6).strong().color(RED));
                                for e in p.errors.iter().take(8) {
                                    ui.label(RichText::new(format!("• {e}")).size(9.8).color(RED));
                                }
                            });
                    }
                    if !p.warnings.is_empty() {
                        ui.add_space(5.0);
                        for w in p.warnings.iter().take(6) {
                            ui.label(RichText::new(format!("• {w}")).size(9.5).color(Color32::from_rgb(140, 103, 38)));
                        }
                    }
                    if p.needs_copy || p.already_imported || p.revision_conflict {
                        ui.add_space(5.0);
                        egui::Frame::new()
                            .fill(GOLD_SOFT)
                            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(186, 135, 60, 80)))
                            .corner_radius(egui::CornerRadius::same(7))
                            .inner_margin(egui::Margin::symmetric(9, 7))
                            .show(ui, |ui| {
                                ui.label(RichText::new("Copie isolée et révision").size(10.6).strong().color(Color32::from_rgb(124, 89, 30)));
                                if p.already_imported {
                                    ui.label(RichText::new("Ce paquet a déjà été importé : aucune écriture ne sera recréée. Vous pouvez ouvrir le dossier existant.").size(9.8).color(MUTED));
                                } else {
                                    if ui.checkbox(&mut app.gp_dossier.allow_copy, RichText::new("Je confirme créer une copie technique isolée, sans fusion ni écrasement").size(10.2)).changed() {
                                        choices_changed = true;
                                    }
                                    ui.label(RichText::new("À cocher seulement si un dossier du même organisme/exercice ou une autre révision existe déjà. L'original reste intact.").size(9.2).color(MUTED));
                                }
                            });
                    }
                });
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                let can = preview.as_ref().map(|p| p.can_import).unwrap_or(false);
                ui.add_enabled_ui(can, |ui| {
                    if primary_button(ui, "Créer le dossier isolé").clicked() {
                        do_import = true;
                    }
                });
                if let Some(p) = &preview {
                    if p.already_imported && !p.existing_dossier.is_empty() {
                        if ui::ghost_button(ui, "Ouvrir le dossier existant").clicked() {
                            open_existing = Some(p.existing_dossier.clone());
                        }
                    } else if p.revision_conflict && !p.existing_dossier.is_empty() {
                        if ui::ghost_button(ui, "Ouvrir le dossier de la révision déjà importée").clicked() {
                            open_existing = Some(p.existing_dossier.clone());
                        }
                    }
                }
                if ui::text_button(ui, "Fermer").clicked() {
                    do_close = true;
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("Créer un dossier n'ajoute aucune écriture à un dossier existant.").size(9.2).color(FAINT));
                });
            });
        });
    if load_aes {
        app.load_gp_example(gp_dossier::ExampleKind::Aes);
    }
    if load_assoc {
        app.load_gp_example(gp_dossier::ExampleKind::Association);
    }
    if do_load {
        app.load_gp_dossier_file();
    }
    if choices_changed {
        app.analyse_gp_dossier();
    }
    if do_analyse {
        app.analyse_gp_dossier();
    }
    if do_import {
        app.apply_gp_dossier_import();
    }
    if let Some(id) = open_existing {
        app.load_dossier(&id);
        app.modal_gp_dossier = false;
    }
    if do_close || !open {
        app.modal_gp_dossier = false;
    }
}

fn bank_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_bank {
        return;
    }
    let mut open = true;
    let mut do_load = false;
    let mut do_import = false;
    let mut do_close = false;
    egui::Window::new("Importer un relevé bancaire")
        .open(&mut open)
        .default_width(760.0)
        .max_height(680.0)
        .collapsible(false)
        .show(ctx, |ui| {
            ui.label(RichText::new("Le fichier original est conservé, les opérations réellement identiques sont conservées séparément, et une empreinte empêche le double import du même relevé.").size(10.5).color(MUTED));
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.bank.path).hint_text("Chemin du CSV / OFX / CAMT.053").desired_width(520.0));
                if ui::ghost_button(ui, "Lire").clicked() {
                    do_load = true;
                }
                if ui::text_button(ui, "Exemple de relevé").clicked() {
                    if let Some(d) = &app.dossier {
                        let dir = app.store.dossier_dir(&d.id).join("imports");
                        if let Some(p) = crate::util::read_dir_sorted(&dir).into_iter().find(|p| p.extension().map(|e| e == "csv").unwrap_or(false)) {
                            app.bank.path = p.to_string_lossy().to_string();
                            do_load = true;
                        }
                    }
                }
            });
            ui.add(
                egui::TextEdit::multiline(&mut app.bank.text)
                    .hint_text("Collez le relevé ici. L'en-tête doit contenir date, libellé et débit/crédit (ou montant).")
                    .desired_rows(5)
                    .desired_width(f32::INFINITY)
                    .font(egui::TextStyle::Monospace),
            );
            ui.add_space(5.0);
            ui.horizontal(|ui| {
                ui.label(RichText::new("Séparateur").size(10.5).color(MUTED));
                egui::ComboBox::from_id_salt("bank_sep").selected_text(match app.bank.mapping.sep { ';' => "Point-virgule ;", '\t' => "Tabulation", _ => "Virgule ," }).width(130.0).show_ui(ui, |ui| {
                    if ui.selectable_label(app.bank.mapping.sep == ';', "Point-virgule ;").clicked() { app.bank.mapping.sep = ';'; }
                    if ui.selectable_label(app.bank.mapping.sep == ',', "Virgule ,").clicked() { app.bank.mapping.sep = ','; }
                    if ui.selectable_label(app.bank.mapping.sep == '\t', "Tabulation").clicked() { app.bank.mapping.sep = '\t'; }
                });
                ui.checkbox(&mut app.bank.mapping.has_header, RichText::new("En-tête").size(10.5));
                if ui::text_button(ui, "Détection automatique").clicked() {
                    app.bank.mapping = imports::BankMapping::auto(&app.bank.text);
                }
                ui.label(RichText::new(format!("Date col {} · Libellé col {} · Débit {} · Crédit {}",
                    app.bank.mapping.date_col,
                    app.bank.mapping.label_col,
                    app.bank.mapping.debit_col.map(|v| v.to_string()).unwrap_or_else(|| "—".into()),
                    app.bank.mapping.credit_col.map(|v| v.to_string()).unwrap_or_else(|| "—".into()))).size(9.3).color(FAINT));
            });
            egui::Grid::new("bank_meta").num_columns(4).spacing([12.0, 6.0]).show(ui, |ui| {
                ui.label(RichText::new("Solde initial").size(10.5).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.bank.solde_initial).hint_text("29 970,00").desired_width(110.0));
                ui.label(RichText::new("Solde final").size(10.5).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.bank.solde_final).hint_text("30 650,00").desired_width(110.0));
                ui.end_row();
                ui.label(RichText::new("Début").size(10.5).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.bank.debut).hint_text("2025-02-01").desired_width(110.0));
                ui.label(RichText::new("Fin").size(10.5).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.bank.fin).hint_text("2025-02-28").desired_width(110.0));
                ui.end_row();
            });
            if !app.bank.error.is_empty() {
                ui.label(RichText::new(&app.bank.error).size(10.5).color(RED));
            }
            if let Some(rep) = &app.bank.report {
                ui.separator();
                ui.horizontal(|ui| {
                    badge(ui, &format!("{} importée(s)", rep.imported), Tone::Green);
                    badge(ui, &format!("{} doublon(s)", rep.duplicates), Tone::Neutral);
                    badge(ui, &format!("{} rejet(s)", rep.rejected), if rep.rejected > 0 { Tone::Red } else { Tone::Neutral });
                    ui.label(RichText::new(format!("Solde calculé {} · final {} · écart {}", fmt_money(rep.solde_calcule), fmt_money(rep.solde_final), fmt_money(rep.ecart))).size(10.0).color(MUTED));
                });
                for e in &rep.errors {
                    ui.label(RichText::new(e).size(9.6).color(GOLD));
                }
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if primary_button(ui, "Importer le relevé").clicked() {
                    do_import = true;
                }
                if ui::text_button(ui, "Fermer").clicked() {
                    do_close = true;
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("CSV paramétrable ici ; OFX / CAMT.053 : interface prévue, non testée en V1.").size(9.2).color(FAINT));
                });
            });
        });
    if do_load {
        match crate::platform_fs::read(&app.bank.path) {
            Ok(bytes) => {
                app.bank.text = decode_text(&bytes);
                app.bank.mapping = imports::BankMapping::auto(&app.bank.text);
                app.bank.error.clear();
                if app.bank.solde_initial.is_empty() {
                    if let Some(d) = &app.dossier {
                        if let Some(r) = d.releves.first() {
                            app.bank.solde_initial = fmt_money_plain(r.solde_initial);
                            app.bank.solde_final = fmt_money_plain(r.solde_final);
                            app.bank.debut = r.debut.iso();
                            app.bank.fin = r.fin.iso();
                        }
                    }
                }
                app.toast("Relevé chargé, mappage détecté.", Tone::Accent);
            }
            Err(e) => app.bank.error = format!("Lecture impossible : {e}"),
        }
    }
    if do_import {
        app.import_bank();
    }
    if do_close || !open {
        app.modal_bank = false;
    }
}

fn quick_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_quick {
        return;
    }
    let mut open = true;
    let mut create = false;
    let mut as_draft = false;
    let mut cancel = false;
    let kinds = [
        QuickKind::Vente,
        QuickKind::Achat,
        QuickKind::Avoir,
        QuickKind::Encaissement,
        QuickKind::Paiement,
        QuickKind::Frais,
        QuickKind::Virement,
        QuickKind::Caisse,
        QuickKind::Od,
    ];
    egui::Window::new("Saisie guidée")
        .open(&mut open)
        .default_width(620.0)
        .collapsible(false)
        .resizable(false)
        .show(ctx, |ui| {
            ui.label(RichText::new("Choisissez un modèle : les lignes, la TVA et l'équilibre sont construits par le moteur, puis contrôlés avant validation.").size(10.6).color(MUTED));
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                for k in &kinds {
                    let selected = std::mem::discriminant(&app.quick.kind) == std::mem::discriminant(k);
                    if ui.selectable_label(selected, k.label()).clicked() {
                        app.quick.kind = k.clone();
                    }
                }
            });
            ui.add_space(6.0);
            egui::Grid::new("quick_grid").num_columns(2).spacing([14.0, 7.0]).show(ui, |ui| {
                ui.label(RichText::new("Date").size(11.0).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.quick.date).hint_text("2025-01-15").desired_width(160.0));
                ui.end_row();
                let ttc_kind = matches!(app.quick.kind, QuickKind::Vente | QuickKind::Achat | QuickKind::Avoir);
                let amount_label = if ttc_kind && app.quick.ttc {
                    "Montant TTC saisi"
                } else {
                    "Montant HT / principal"
                };
                ui.label(RichText::new(amount_label).size(11.0).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.quick.amount).hint_text("1 000,00").desired_width(160.0));
                ui.end_row();
                if ttc_kind {
                    ui.label(RichText::new("Base TVA").size(11.0).color(MUTED));
                    ui.checkbox(
                        &mut app.quick.ttc,
                        RichText::new("Montant TTC : le HT et la TVA sont extraits (règle EBP 411/401)").size(10.6),
                    );
                    ui.end_row();
                }
                ui.label(RichText::new("Libellé").size(11.0).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.quick.label).desired_width(360.0));
                ui.end_row();
                ui.label(RichText::new("Référence").size(11.0).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.quick.reference).desired_width(220.0));
                ui.end_row();
                ui.label(RichText::new("Tiers").size(11.0).color(MUTED));
                let mut selected = app.quick.tiers.clone();
                let tiers: Vec<Tiers> = app.dossier.as_ref().map(|d| d.tiers.clone()).unwrap_or_default();
                let label = tiers.iter().find(|t| t.id == selected).map(|t| format!("{} — {}", t.code, t.nom)).unwrap_or_else(|| "Aucun".into());
                egui::ComboBox::from_id_salt("quick_tiers").selected_text(label).width(330.0).show_ui(ui, |ui| {
                    if ui.selectable_label(selected.is_empty(), "Aucun tiers").clicked() {
                        selected.clear();
                    }
                    for t in &tiers {
                        if ui.selectable_label(selected == t.id, format!("{} — {} ({})", t.code, t.nom, t.type_tiers)).clicked() {
                            selected = t.id.clone();
                        }
                    }
                });
                app.quick.tiers = selected;
                ui.end_row();
                ui.label(RichText::new("TVA").size(11.0).color(MUTED));
                ui.horizontal(|ui| {
                    ui.checkbox(&mut app.quick.vat, RichText::new("Appliquer").size(11.0));
                    egui::ComboBox::from_id_salt("quick_rate")
                        .selected_text(["0 %", "20 %", "10 %", "5,5 %", "2,1 %"][app.quick.rate.min(4)])
                        .width(90.0)
                        .show_ui(ui, |ui| {
                            for (i, r) in ["0 %", "20 %", "10 %", "5,5 %", "2,1 %"].iter().enumerate() {
                                if ui.selectable_label(app.quick.rate == i, *r).clicked() {
                                    app.quick.rate = i;
                                }
                            }
                        });
                });
                ui.end_row();
                if matches!(app.quick.kind, QuickKind::Encaissement | QuickKind::Paiement | QuickKind::Avoir) {
                    ui.label(RichText::new("Facture liée").size(11.0).color(MUTED));
                    let invs: Vec<(String, String, Cents)> = app.dossier.as_ref().map(|d| {
                        d.open_items(&app.exo, "")
                            .into_iter()
                            .filter(|i| i.compte.starts_with("411"))
                            .map(|i| (i.ecriture.clone(), i.numero.clone(), i.reste))
                            .collect()
                    }).unwrap_or_default();
                    let label = invs.iter().find(|(id, _, _)| *id == app.quick.parent).map(|(_, n, m)| format!("{} — reste {}", n, fmt_money(*m))).unwrap_or_else(|| "Aucune".into());
                    egui::ComboBox::from_id_salt("quick_parent").selected_text(label).width(330.0).show_ui(ui, |ui| {
                        if ui.selectable_label(app.quick.parent.is_empty(), "Aucune").clicked() {
                            app.quick.parent.clear();
                        }
                        for (id, n, m) in &invs {
                            if ui.selectable_label(app.quick.parent == *id, format!("{} — reste {}", n, fmt_money(*m))).clicked() {
                                app.quick.parent = id.clone();
                            }
                        }
                    });
                    ui.end_row();
                }
            });
            if let Some(d) = &app.dossier {
                if d.period_locked(Date::parse(&app.quick.date).unwrap_or_else(|| d.current_exercice().debut)) {
                    ui.label(RichText::new("La période est verrouillée : la validation sera refusée.").size(10.2).color(RED));
                }
            }
            ui.add_space(8.0);
            ui.horizontal(|ui| {
                if primary_button(ui, "Créer et valider").clicked() {
                    create = true;
                }
                if ui::ghost_button(ui, "Créer un brouillon").clicked() {
                    as_draft = true;
                }
                if ui::text_button(ui, "Annuler").clicked() {
                    cancel = true;
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.label(RichText::new("TVA calculée au centime ; aucune écriture validée n'est modifiée.").size(9.2).color(FAINT));
                });
            });
        });
    if create {
        app.quick.validate = true;
        app.quick_create();
    }
    if as_draft {
        app.quick.validate = false;
        app.quick_create();
    }
    if !open || cancel {
        app.modal_quick = false;
    }
}

fn ocr_window(app: &mut App, ctx: &egui::Context) {
    if !app.modal_ocr {
        return;
    }
    let mut open = true;
    let mut analyze = false;
    let mut create = false;
    let mut create_validate = false;
    let mut example = false;
    let mut create_tiers = false;
    let mut close = false;
    let axes: Vec<(String, String)> = app
        .dossier
        .as_ref()
        .map(|d| d.axes.iter().filter(|a| a.obligatoire).map(|a| (a.id.clone(), a.libelle.clone())).collect())
        .unwrap_or_default();
    let tiers: Vec<Tiers> = app
        .dossier
        .as_ref()
        .map(|d| d.tiers.iter().filter(|t| t.actif && t.type_tiers != "client").cloned().collect())
        .unwrap_or_default();
    let charge_accounts: Vec<(String, String)> = app
        .dossier
        .as_ref()
        .map(|d| {
            d.comptes
                .iter()
                .filter(|c| c.actif && c.classe == 6)
                .map(|c| (c.num.clone(), c.libelle.clone()))
                .collect()
        })
        .unwrap_or_default();
    let sections: Vec<(String, String, String, String)> = app
        .dossier
        .as_ref()
        .map(|d| {
            d.sections
                .iter()
                .filter(|s| s.actif)
                .map(|s| (s.axe.clone(), s.id.clone(), s.libelle.clone(), s.projet.clone()))
                .collect()
        })
        .unwrap_or_default();

    window_style(egui::Window::new("OCR local — préparer une facture d'achat"))
        .open(&mut open)
        .default_width(900.0)
        .max_height(760.0)
        .collapsible(false)
        .show(ctx, |ui| {
            ui.label(
                RichText::new(
                    "Le document reste sur cet ordinateur. Le PDF est lu par sa couche texte ; une photo passe par le moteur OCR local de Windows. Aucune donnée n'est envoyée à un prestataire.",
                )
                .size(10.5)
                .color(MUTED),
            );
            ui.add_space(6.0);
            ui.horizontal(|ui| {
                ui.add(
                    egui::TextEdit::singleline(&mut app.ocr.path)
                        .hint_text("Chemin d'un PDF, d'une photo ou d'un fichier texte")
                        .desired_width(540.0),
                );
                if ui::ghost_button(ui, "Choisir un document").clicked() {
                    app.open_document_picker(FilePickTarget::Ocr);
                }
                if ui::ghost_button(ui, "Lire et analyser").clicked() {
                    analyze = true;
                }
                if ui::text_button(ui, "Exemple fournisseur").clicked() {
                    example = true;
                }
            });
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.checkbox(&mut app.ocr.show_text, RichText::new("Afficher / coller le texte lu").size(10.6));
                if !app.ocr.source.is_empty() {
                    badge(ui, &app.ocr.source, Tone::Blue);
                }
                if let Some(inv) = &app.ocr.parsed {
                    badge(ui, &format!("Confiance {}", inv.confiance), if inv.confiance == "haute" { Tone::Green } else if inv.confiance == "moyenne" { Tone::Gold } else { Tone::Red });
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui::text_button(ui, "Fermer").clicked() {
                        close = true;
                    }
                });
            });
            if app.ocr.show_text {
                ui.add(
                    egui::TextEdit::multiline(&mut app.ocr.text)
                        .hint_text("Collez ici le texte de la facture si vous ne joignez pas de fichier.")
                        .desired_rows(5)
                        .desired_width(f32::INFINITY)
                        .font(egui::TextStyle::Monospace),
                );
                if ui::text_button(ui, "Analyser le texte collé").clicked() {
                    analyze = true;
                }
            }
            if !app.ocr.note.is_empty() {
                ui.label(RichText::new(&app.ocr.note).size(9.4).color(FAINT));
            }
            if !app.ocr.error.is_empty() {
                egui::Frame::new().fill(RED_SOFT).corner_radius(egui::CornerRadius::same(6)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                    ui.label(RichText::new(&app.ocr.error).size(10.2).color(RED));
                });
            }
            if let Some(inv) = app.ocr.parsed.clone() {
                ui.add_space(5.0);
                ui.separator();
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Ce que l'OCR a reconnu").size(12.0).strong());
                    badge(ui, if inv.tiers_id.is_empty() { "Tiers non reconnu" } else { "Tiers reconnu" }, if inv.tiers_id.is_empty() { Tone::Gold } else { Tone::Green });
                    if inv.total_ttc > 0 {
                        badge(ui, &format!("TTC {}", fmt_money(inv.total_ttc)), Tone::Accent);
                    }
                });
                for indice in inv.indices.iter().take(5) {
                    ui.label(RichText::new(format!("• {indice}")).size(9.4).color(MUTED));
                }
                if !inv.lignes.is_empty() {
                    ui.add_space(2.0);
                    for l in inv.lignes.iter().take(4) {
                        ui.label(RichText::new(format!("  {} — {}", l.description, fmt_money(l.montant))).size(9.2).color(INK));
                    }
                }
                ui.add_space(6.0);
                egui::Grid::new("ocr_form").num_columns(4).spacing([12.0, 6.0]).show(ui, |ui| {
                    ui.label(RichText::new("Fournisseur reconnu").size(10.4).color(MUTED));
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.ocr.fournisseur).desired_width(230.0));
                        let label = tiers
                            .iter()
                            .find(|t| t.id == app.ocr.tiers)
                            .map(|t| format!("{} — {}", t.code, t.nom))
                            .unwrap_or_else(|| "Aucun tiers lié".into());
                        egui::ComboBox::from_id_salt("ocr_tiers")
                            .selected_text(RichText::new(label).size(9.8))
                            .width(260.0)
                            .show_ui(ui, |ui| {
                                if ui.selectable_label(app.ocr.tiers.is_empty(), "Aucun tiers lié").clicked() {
                                    app.ocr.tiers.clear();
                                }
                                for t in &tiers {
                                    if ui.selectable_label(app.ocr.tiers == t.id, format!("{} — {} ({})", t.code, t.nom, t.type_tiers)).clicked() {
                                        app.ocr_select_tiers(&t.id);
                                    }
                                }
                            });
                        if app.ocr.tiers.is_empty() && !app.ocr.fournisseur.trim().is_empty() {
                            if ui::text_button(ui, "Créer ce fournisseur").clicked() {
                                create_tiers = true;
                            }
                        }
                    });
                    ui.label(RichText::new("Compte de charge").size(10.4).color(MUTED));
                    ui.horizontal(|ui| {
                        let label = charge_accounts
                            .iter()
                            .find(|(n, _)| *n == app.ocr.compte)
                            .map(|(n, l)| format!("{n} — {l}"))
                            .unwrap_or_else(|| "Choisir".into());
                        egui::ComboBox::from_id_salt("ocr_account")
                            .selected_text(RichText::new(label).size(9.8))
                            .width(330.0)
                            .show_ui(ui, |ui| {
                                for (n, l) in &charge_accounts {
                                    if ui.selectable_label(app.ocr.compte == *n, format!("{n} — {l}")).clicked() {
                                        app.ocr.compte = n.clone();
                                    }
                                }
                            });
                        if let Some((_, l)) = charge_accounts.iter().find(|(n, _)| *n == app.ocr.compte) {
                            ui.label(RichText::new(l).size(9.0).color(FAINT));
                        }
                    });
                    ui.end_row();
                    ui.label(RichText::new("N° facture").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.reference).desired_width(180.0));
                    ui.label(RichText::new("Date").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.date).hint_text("AAAA-MM-JJ").desired_width(120.0));
                    ui.end_row();
                    ui.label(RichText::new("Libellé").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.libelle).desired_width(360.0));
                    ui.label(RichText::new("Échéance").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.echeance).hint_text("AAAA-MM-JJ").desired_width(120.0));
                    ui.end_row();
                    ui.label(RichText::new("Total TTC").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.ttc).hint_text("540,00").desired_width(120.0));
                    ui.label(RichText::new("Base HT").size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(&mut app.ocr.ht).hint_text("450,00").desired_width(120.0));
                    ui.end_row();
                    ui.label(RichText::new("TVA").size(10.4).color(MUTED));
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut app.ocr.tva).hint_text("90,00").desired_width(120.0));
                        egui::ComboBox::from_id_salt("ocr_rate")
                            .selected_text(["0 %", "20 %", "10 %", "5,5 %", "2,1 %"][app.ocr.rate_idx.min(4)])
                            .width(90.0)
                            .show_ui(ui, |ui| {
                                for (i, r) in ["0 %", "20 %", "10 %", "5,5 %", "2,1 %"].iter().enumerate() {
                                    if ui.selectable_label(app.ocr.rate_idx == i, *r).clicked() {
                                        app.ocr.rate_idx = i;
                                    }
                                }
                            });
                    });
                    ui.label(RichText::new("Document").size(10.4).color(MUTED));
                    ui.checkbox(&mut app.ocr.attach_piece, RichText::new("Joindre le fichier à l'écriture").size(10.6));
                    ui.end_row();
                });
                if !axes.is_empty() {
                    ui.add_space(5.0);
                    ui.label(RichText::new("Ventilation analytique obligatoire").size(10.8).strong().color(ACCENT_DARK));
                    for (axe_id, axe_label) in &axes {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(axe_label).size(10.2).color(MUTED));
                            let current = app
                                .ocr
                                .analytique
                                .iter()
                                .find(|(a, _)| a == axe_id)
                                .map(|(_, s)| s.clone())
                                .unwrap_or_default();
                            let label = sections
                                .iter()
                                .find(|(a, id, _, _)| a == axe_id && *id == current)
                                .map(|(_, _, lib, projet)| if projet.is_empty() { lib.clone() } else { format!("{lib} · {projet}") })
                                .unwrap_or_else(|| "Choisir une section".into());
                            egui::ComboBox::from_id_salt(("ocr_axe", axe_id))
                                .selected_text(RichText::new(label).size(9.8))
                                .width(300.0)
                                .show_ui(ui, |ui| {
                                    for (a, id, lib, projet) in sections.iter().filter(|(a, _, _, _)| a == axe_id) {
                                        let txt = if projet.is_empty() { lib.clone() } else { format!("{lib} · {projet}") };
                                        if ui.selectable_label(&current == id, txt).clicked() {
                                            if let Some((_, slot)) = app.ocr.analytique.iter_mut().find(|(x, _)| x == axe_id) {
                                                *slot = id.clone();
                                            } else {
                                                app.ocr.analytique.push((a.clone(), id.clone()));
                                            }
                                        }
                                    }
                                });
                        });
                    }
                }
                ui.add_space(7.0);
                ui.horizontal(|ui| {
                    if primary_button(ui, "Créer et valider").clicked() {
                        create_validate = true;
                    }
                    if ui::ghost_button(ui, "Créer le brouillon").clicked() {
                        create = true;
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.label(RichText::new("Un brouillon reste modifiable ; la validation vérifie équilibre, comptes, TVA et analytique.").size(9.2).color(FAINT));
                    });
                });
            } else if app.ocr.text.trim().is_empty() && app.ocr.path.trim().is_empty() {
                ui.add_space(6.0);
                ui.label(RichText::new("Choisissez un fichier, ou cliquez « Exemple fournisseur » pour essayer avec une facture fictive.").size(10.4).color(MUTED));
            }
        });
    if example {
        app.ocr_load_sample();
    }
    if analyze {
        app.analyze_ocr();
    }
    if create_tiers {
        app.ocr_create_fournisseur();
    }
    if create {
        app.apply_ocr(false);
    }
    if create_validate {
        app.apply_ocr(true);
    }
    if close || !open {
        app.modal_ocr = false;
    }
}

/// Sélecteur de document : soit on parcourt les dossiers de l'ordinateur, soit
/// on prend une pièce déjà classée dans GED&ON (dépôt local synchronisé, future
/// GED de la suite). Dans les deux cas le fichier n'est copié qu'après le clic
/// « Joindre ce document » et reste adressé par son empreinte SHA-256.
fn file_picker_window(app: &mut App, ctx: &egui::Context) {
    if !app.file_picker.open {
        return;
    }
    let mut visible = true;
    let mut navigate: Option<PathBuf> = None;
    let mut choose: Option<PathBuf> = None;
    let mut close = false;
    let mut refresh = false;
    let mut reload_gedon = false;
    let mut make_gedon_demo = false;
    let mut goto_gedon_settings = false;
    {
        let picker = &mut app.file_picker;
        egui::Window::new("Choisir un document")
            .open(&mut visible)
            .collapsible(false)
            .resizable(true)
            .anchor(egui::Align2::CENTER_CENTER, egui::vec2(0.0, 0.0))
            .default_width(900.0)
            .max_height(730.0)
            .frame(
                // Opaque surface: a file list must stay readable over the page.
                egui::Frame::new()
                    .fill(Color32::from_rgb(251, 251, 255))
                    .stroke(Stroke::new(1.0, EDGE))
                    .corner_radius(egui::CornerRadius::same(18))
                    .inner_margin(egui::Margin::symmetric(22, 20))
                    .shadow(egui::epaint::Shadow {
                        offset: [0, 14],
                        blur: 40,
                        spread: 0,
                        color: Color32::from_rgba_unmultiplied(72, 74, 140, 55),
                    }),
            )
            .show(ctx, |ui| {
                // The page's frosted cards use translucent widget fills; inside
                // a file list those would let the page text show through the
                // controls. Opaque controls keep paths and names readable.
                let v = ui.visuals_mut();
                v.extreme_bg_color = Color32::WHITE;
                v.faint_bg_color = Color32::from_rgb(246, 246, 252);
                v.widgets.inactive.bg_fill = Color32::WHITE;
                v.widgets.inactive.weak_bg_fill = Color32::WHITE;
                v.widgets.hovered.bg_fill = Color32::from_rgb(245, 243, 255);
                v.widgets.hovered.weak_bg_fill = Color32::from_rgb(245, 243, 255);
                v.widgets.active.bg_fill = ACCENT_SOFT;
                v.widgets.active.weak_bg_fill = ACCENT_SOFT;
                ui.horizontal(|ui| {
                    ui.label(RichText::new(picker.target.hint()).size(10.8).color(MUTED));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if picker.source.is_gedon() {
                            badge(ui, "GED&ON · future GED de la suite", Tone::Blue);
                        } else {
                            badge(ui, "Poste local", Tone::Blue);
                        }
                    });
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    let sources: Vec<PickSource> = if picker.target == FilePickTarget::PlanAnalytique {
                        vec![PickSource::Computer]
                    } else {
                        vec![PickSource::Computer, PickSource::Gedon]
                    };
                    for source in sources {
                        let text = match source {
                            PickSource::Computer => "Mon ordinateur".to_string(),
                            PickSource::Gedon => format!("GED&ON · {}", picker.gedon.docs.len()),
                        };
                        let active = picker.source == source;
                        let resp = ui.add(
                            egui::Button::new(
                                RichText::new(text)
                                    .size(10.9)
                                    .color(if active { ACCENT_DARK } else { MUTED }),
                            )
                            .fill(if active { ACCENT_SOFT } else { Color32::TRANSPARENT })
                            .stroke(if active {
                                Stroke::new(1.0, Color32::from_rgb(198, 224, 218))
                            } else {
                                Stroke::NONE
                            })
                            .corner_radius(egui::CornerRadius::same(6)),
                        );
                        if resp.clicked() {
                            picker.source = source;
                        }
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if picker.source == PickSource::Computer {
                            ui.label(RichText::new("Dossiers du poste, sans envoi externe.").size(9.2).color(FAINT));
                        } else {
                            ui.label(RichText::new("Dépôt local synchronisé, sans réseau ni identifiant.").size(9.2).color(FAINT));
                        }
                    });
                });
                ui.add_space(5.0);
                if picker.source == PickSource::Computer {
                    ui.horizontal_wrapped(|ui| {
                        ui.label(RichText::new("Accès rapide").size(9.4).color(MUTED));
                        for (label, path) in quick_locations() {
                            if ui
                                .selectable_label(picker.dir == path, RichText::new(label).size(10.2))
                                .clicked()
                            {
                                navigate = Some(path);
                            }
                        }
                    });
                    ui.add_space(4.0);
                    ui.horizontal(|ui| {
                        let parent = picker.dir.parent().map(|p| p.to_path_buf());
                        if ui
                            .add_enabled(
                                parent.is_some(),
                                egui::Button::new(RichText::new("Remonter").size(10.5)),
                            )
                            .clicked()
                        {
                            if let Some(p) = parent {
                                navigate = Some(p);
                            }
                        }
                        let avail = (ui.available_width() - 150.0).max(180.0);
                        let resp = ui.add(
                            egui::TextEdit::singleline(&mut picker.go_path)
                                .desired_width(avail)
                                .hint_text("Dossier, ou chemin d'un document"),
                        );
                        let enter = resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                        if ui::ghost_button(ui, "Ouvrir").clicked() || enter {
                            picker.go_typed();
                        }
                        if ui::text_button(ui, "Actualiser").clicked() {
                            refresh = true;
                        }
                    });
                    ui.horizontal(|ui| {
                        ui.add(
                            egui::TextEdit::singleline(&mut picker.search)
                                .hint_text("Rechercher dans ce dossier…")
                                .desired_width(300.0),
                        );
                        if ui
                            .checkbox(
                                &mut picker.show_all,
                                RichText::new("Afficher tous les fichiers").size(10.2),
                            )
                            .changed()
                        {
                            refresh = true;
                        }
                    });
                    if !picker.error.is_empty() {
                        egui::Frame::new()
                            .fill(RED_SOFT)
                            .corner_radius(egui::CornerRadius::same(6))
                            .inner_margin(egui::Margin::symmetric(10, 6))
                            .show(ui, |ui| {
                                ui.label(RichText::new(&picker.error).size(10.0).color(RED));
                            });
                    }
                    ui.add_space(3.0);
                    egui::Frame::new()
                        .fill(Color32::WHITE)
                        .stroke(Stroke::new(1.0, LINE))
                        .corner_radius(egui::CornerRadius::same(8))
                        .inner_margin(egui::Margin::symmetric(12, 10))
                        .show(ui, |ui| {
                            ui.set_min_height(300.0);
                            let entries = picker.filtered_entries();
                            if entries.is_empty() {
                                ui.vertical_centered(|ui| {
                                    ui.add_space(110.0);
                                    ui.label(RichText::new("Aucun document dans ce dossier").size(12.0).strong());
                                    ui.label(
                                        RichText::new(
                                            "Ouvrez un autre dossier, ou cochez « Afficher tous les fichiers ».",
                                        )
                                        .size(10.0)
                                        .color(MUTED),
                                    );
                                });
                            } else {
                                egui::ScrollArea::vertical()
                                    .id_salt("file_picker_list")
                                    .max_height(320.0)
                                    .auto_shrink([false, false])
                                    .show(ui, |ui| {
                                        for e in &entries {
                                            let selected = picker.selected.as_ref() == Some(&e.path);
                                            ui.horizontal(|ui| {
                                                let (tone, mark) = if e.is_dir {
                                                    (Tone::Accent, "Dossier")
                                                } else {
                                                    (Tone::Neutral, kind_label(&e.name, false))
                                                };
                                                badge(ui, mark, tone);
                                                let label = if e.is_dir {
                                                    format!("{}  ›", e.name)
                                                } else {
                                                    e.name.clone()
                                                };
                                                let resp = ui.selectable_label(
                                                    selected,
                                                    RichText::new(label).size(10.7),
                                                );
                                                if resp.clicked() {
                                                    if e.is_dir {
                                                        navigate = Some(e.path.clone());
                                                    } else {
                                                        picker.selected = Some(e.path.clone());
                                                    }
                                                }
                                                if resp.double_clicked() && !e.is_dir {
                                                    choose = Some(e.path.clone());
                                                }
                                                if !e.is_dir {
                                                    ui.with_layout(
                                                        egui::Layout::right_to_left(egui::Align::Center),
                                                        |ui| {
                                                            ui.label(
                                                                RichText::new(format_size(e.size))
                                                                    .size(9.2)
                                                                    .color(FAINT),
                                                            );
                                                        },
                                                    );
                                                }
                                            });
                                        }
                                    });
                            }
                        });
                } else {
                    // ------------------------------------------------ GED&ON
                    ui.horizontal(|ui| {
                        badge(ui, "Dépôt GED&ON", Tone::Blue);
                        ui.label(
                            RichText::new(picker.gedon.depot.to_string_lossy().to_string())
                                .size(9.2)
                                .color(FAINT),
                        );
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui::text_button(ui, "Actualiser").clicked() {
                                reload_gedon = true;
                            }
                            if picker.gedon.is_connected() {
                                badge(ui, &format!("{} document(s)", picker.gedon.docs.len()), Tone::Green);
                            }
                        });
                    });
                    ui.add_space(3.0);
                    if !picker.gedon.error.is_empty() {
                        egui::Frame::new()
                            .fill(RED_SOFT)
                            .corner_radius(egui::CornerRadius::same(6))
                            .inner_margin(egui::Margin::symmetric(10, 7))
                            .show(ui, |ui| {
                                ui.label(RichText::new(&picker.gedon.error).size(10.0).color(RED));
                            });
                        ui.add_space(4.0);
                        ui.horizontal(|ui| {
                            if ui::ghost_button(ui, "Relier un dépôt dans les réglages").clicked() {
                                goto_gedon_settings = true;
                            }
                            if ui::text_button(ui, "Créer un dépôt d'exemple").clicked() {
                                make_gedon_demo = true;
                            }
                        });
                        small(ui, "GED&ON n'est pas encore commercialisé : Compta Plus lit un simple dossier synchronisé, pour que le parcours soit déjà utilisable.");
                        ui.add_space(3.0);
                    }
                    ui.horizontal(|ui| {
                        ui.add(
                            egui::TextEdit::singleline(&mut picker.gedon_search)
                                .hint_text("Rechercher par nom, classement, référence ou tiers…")
                                .desired_width(430.0),
                        );
                        ui.label(
                            RichText::new("Le classement et la référence GED&ON sont conservés sur la pièce.")
                                .size(9.2)
                                .color(FAINT),
                        );
                    });
                    ui.add_space(3.0);
                    egui::Frame::new()
                        .fill(Color32::WHITE)
                        .stroke(Stroke::new(1.0, LINE))
                        .corner_radius(egui::CornerRadius::same(8))
                        .inner_margin(egui::Margin::symmetric(12, 10))
                        .show(ui, |ui| {
                            ui.set_min_height(300.0);
                            let docs = picker.gedon_docs();
                            if docs.is_empty() {
                                ui.vertical_centered(|ui| {
                                    ui.add_space(110.0);
                                    ui.label(
                                        RichText::new(if picker.gedon.error.is_empty() {
                                            "Aucun document GED&ON ne correspond"
                                        } else {
                                            "GED&ON n'est pas encore relié"
                                        })
                                        .size(12.0)
                                        .strong(),
                                    );
                                    ui.label(
                                        RichText::new(if picker.gedon.error.is_empty() {
                                            "Effacez la recherche ou actualisez le dépôt."
                                        } else {
                                            "Reliez le dossier de GED&ON dans Réglages → Connecteurs, ou créez un dépôt d'exemple."
                                        })
                                        .size(10.0)
                                        .color(MUTED),
                                    );
                                });
                            } else {
                                egui::ScrollArea::vertical()
                                    .id_salt("gedon_picker_list")
                                    .max_height(320.0)
                                    .auto_shrink([false, false])
                                    .show(ui, |ui| {
                                        for doc in &docs {
                                            let selected = picker.gedon_selected.as_deref() == Some(doc.id.as_str());
                                            ui.horizontal(|ui| {
                                                badge(ui, doc.kind(), if doc.mime == "application/pdf" { Tone::Red } else { Tone::Neutral });
                                                ui.vertical(|ui| {
                                                    let resp = ui.selectable_label(
                                                        selected,
                                                        RichText::new(&doc.nom).size(10.7),
                                                    );
                                                    if resp.clicked() {
                                                        picker.gedon_selected = Some(doc.id.clone());
                                                    }
                                                    if resp.double_clicked() {
                                                        picker.gedon_selected = Some(doc.id.clone());
                                                        choose = Some(doc.path.clone());
                                                    }
                                                    let mut meta = if doc.classement.is_empty() {
                                                        "Sans classement".to_string()
                                                    } else {
                                                        doc.classement.clone()
                                                    };
                                                    if !doc.reference.is_empty() {
                                                        meta.push_str(&format!(" · réf. {}", doc.reference));
                                                    }
                                                    if !doc.date.is_empty() {
                                                        meta.push_str(&format!(" · {}", doc.date_fr()));
                                                    }
                                                    if !doc.tiers.is_empty() {
                                                        meta.push_str(&format!(" · {}", doc.tiers));
                                                    }
                                                    ui.label(RichText::new(meta).size(9.2).color(MUTED));
                                                });
                                                ui.with_layout(
                                                    egui::Layout::right_to_left(egui::Align::Center),
                                                    |ui| {
                                                        ui.label(
                                                            RichText::new(format_size(doc.taille))
                                                                .size(9.2)
                                                                .color(FAINT),
                                                        );
                                                    },
                                                );
                                            });
                                            ui.add_space(2.0);
                                        }
                                    });
                            }
                        });
                }
                ui.add_space(6.0);
                if picker.source == PickSource::Computer {
                    if let Some(path) = &picker.selected {
                        ui.horizontal(|ui| {
                            badge(ui, "Sélection", Tone::Green);
                            ui.label(
                                RichText::new(
                                    path.file_name()
                                        .map(|n| n.to_string_lossy().to_string())
                                        .unwrap_or_default(),
                                )
                                .size(11.0)
                                .strong(),
                            );
                            ui.label(
                                RichText::new(format_size(
                                    crate::platform_fs::metadata(path).map(|m| m.len()).unwrap_or(0),
                                ))
                                .size(9.4)
                                .color(FAINT),
                            );
                        });
                        ui.label(
                            RichText::new(
                                path.parent()
                                    .map(|p| p.to_string_lossy().to_string())
                                    .unwrap_or_default(),
                            )
                            .size(8.8)
                            .color(FAINT),
                        );
                    } else {
                        ui.label(
                            RichText::new(
                                "Cliquez un dossier pour l'ouvrir, un document pour le sélectionner.",
                            )
                            .size(9.8)
                            .color(MUTED),
                        );
                    }
                } else if let Some(doc) = picker.selected_gedon().cloned() {
                    ui.horizontal(|ui| {
                        badge(ui, "Sélection GED&ON", Tone::Green);
                        ui.label(RichText::new(&doc.nom).size(11.0).strong());
                        ui.label(RichText::new(format_size(doc.taille)).size(9.4).color(FAINT));
                    });
                    let mut detail = if doc.classement.is_empty() {
                        "Sans classement".to_string()
                    } else {
                        doc.classement.clone()
                    };
                    if !doc.reference.is_empty() {
                        detail.push_str(&format!(" · réf. {}", doc.reference));
                    }
                    if !doc.date.is_empty() {
                        detail.push_str(&format!(" · {}", doc.date_fr()));
                    }
                    ui.label(RichText::new(detail).size(9.0).color(FAINT));
                } else {
                    ui.label(
                        RichText::new("Cliquez un document GED&ON pour le sélectionner.")
                            .size(9.8)
                            .color(MUTED),
                    );
                }
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    let ready = picker.picked_path().is_some();
                    if primary_button_enabled(
                        ui,
                        ready,
                        "Joindre ce document",
                        "Sélectionnez d'abord un document dans la liste.",
                    )
                    .clicked()
                    {
                        choose = picker.picked_path();
                    }
                    if ui::text_button(ui, "Annuler").clicked() {
                        close = true;
                    }
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if picker.source == PickSource::Gedon {
                            ui.label(
                                RichText::new(
                                    "La pièce est copiée dans le dossier ; GED&ON conserve l'original et ses versions.",
                                )
                                .size(8.8)
                                .color(FAINT),
                            );
                        } else {
                            ui.label(
                                RichText::new(
                                    "Le document est copié dans le dossier ; le chemin d'origine n'est plus nécessaire.",
                                )
                                .size(8.8)
                                .color(FAINT),
                            );
                        }
                    });
                });
            });
    }
    if reload_gedon {
        app.refresh_gedon();
        let cat = app.gedon.clone();
        app.file_picker.set_gedon(cat);
    }
    if make_gedon_demo {
        app.create_gedon_example();
        let cat = app.gedon.clone();
        app.file_picker.set_gedon(cat);
    }
    if goto_gedon_settings {
        app.file_picker.close();
        app.screen = Screen::Reglages;
        app.reglages.tab = 8;
        app.reglages.gedon_depot = app.store.gedon_depot().to_string_lossy().to_string();
    }
    if let Some(dir) = navigate {
        app.file_picker.navigate(dir);
    }
    if refresh {
        app.file_picker.refresh();
    }
    if let Some(path) = choose {
        app.pick_document(path);
    } else if close || !visible {
        app.file_picker.close();
    }
}

fn confirm_window(app: &mut App, ctx: &egui::Context) {
    let Some(c) = app.confirm.clone() else { return };
    let mut open = true;
    let mut go = false;
    let mut cancel = false;
    window_style(egui::Window::new(&c.title))
        .open(&mut open)
        .default_width(500.0)
        .collapsible(false)
        .resizable(false)
        .show(ctx, |ui| {
            ui.label(RichText::new(&c.message).size(11.5).color(INK));
            ui.add_space(10.0);
            ui.horizontal(|ui| {
                if c.danger {
                    let btn = egui::Button::new(RichText::new(&c.confirm_label).size(12.5).strong().color(Color32::WHITE))
                        .fill(RED)
                        .corner_radius(egui::CornerRadius::same(7))
                        .min_size(egui::vec2(0.0, 30.0));
                    if ui.add(btn).clicked() {
                        go = true;
                    }
                } else if primary_button(ui, &c.confirm_label).clicked() {
                    go = true;
                }
                if ui::text_button(ui, "Annuler").clicked() {
                    cancel = true;
                }
            });
        });
    if go {
        app.confirm_action();
    } else if cancel || !open {
        app.confirm = None;
    }
}

#[allow(dead_code)]
fn demo_card(_: &mut egui::Ui, _: DemoKind) {}
