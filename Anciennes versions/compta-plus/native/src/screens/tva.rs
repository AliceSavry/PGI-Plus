use crate::app::{App, ConfirmAction, ConfirmState, Screen};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText};

fn periods(d: &Dossier, exo: &str) -> Vec<(Date, Date)> {
    let x = d.exercice(exo).cloned().unwrap_or_else(|| d.current_exercice());
    let mut out = Vec::new();
    let mut cur = x.debut;
    let mut guard = 0;
    while cur <= x.fin && guard < 60 {
        let (s, e) = d.periodicite.bounds(cur);
        let s = s.max(x.debut);
        let e = e.min(x.fin);
        out.push((s, e));
        cur = e.add_days(1);
        guard += 1;
    }
    out
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let Some(d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Choisissez un dossier pour préparer la TVA.", |_ui| {});
        return;
    };
    let ps = periods(&d, &app.exo);
    if ps.is_empty() {
        return;
    }
    if !app.tva.initialized || app.tva.period_index >= ps.len() {
        let last = d
            .validated_for(&app.exo)
            .iter()
            .map(|e| e.date_compta)
            .max()
            .unwrap_or_else(|| ps[0].0);
        let idx = ps.iter().position(|(s, e)| last >= *s && last <= *e).unwrap_or(0);
        app.tva.period_index = idx;
        app.tva.initialized = true;
    }
    let (debut, fin) = ps[app.tva.period_index.min(ps.len() - 1)];
    let annuel = d.periodicite == Periodicite::Annuelle;
    let formulaire = formulaire_tva(d.periodicite);
    let formulaire_fichier = formulaire_tva_fichier(d.periodicite);
    let annuel_incompatible = periodicite_annuelle_incompatible_2027(d.periodicite, fin);
    let compare = app.tva.compare_debits;
    let b = d.tva_brouillon(debut, fin, if compare { Some(RegimeTva::Debits) } else { None });
    let assujetti = d.regime_tva.assujetti();
    let mut save_snapshot = false;
    let mut export = false;
    let mut select_snapshot: Option<String> = None;
    let mut open_gouv = false;
    let mut show_deposit = false;
    let mut do_deposit = false;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "TVA");
            ui.add_space(2.0);
            muted(ui, "Calcul, contrôle et brouillon de déclaration. Le dépôt reste manuel sur impots.gouv.fr ; aucune télétransmission.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if ui::ghost_button(ui, "Ouvrir impots.gouv.fr").clicked() {
                open_gouv = true;
            }
            if ui::ghost_button(ui, "Exporter le brouillon CSV").clicked() {
                export = true;
            }
            if primary_button_enabled(ui, !compare && assujetti && app.can_validate(), "Enregistrer l'instantané", "Instantané réservé à un rôle validation, hors simulation des débits.").clicked() {
                save_snapshot = true;
            }
        });
    });
    ui.add_space(10.0);

    if d.type_dossier == TypeDossier::Education {
        egui::Frame::new()
            .fill(GOLD_SOFT)
            .corner_radius(egui::CornerRadius::same(7))
            .inner_margin(egui::Margin::symmetric(12, 8))
            .show(ui, |ui| {
                ui.label(RichText::new("Dossier Éducation : aucun dépôt, aucune transmission, aucun paiement réel. Le brouillon reste un support pédagogique.").size(10.4).color(Color32::from_rgb(124, 89, 30)));
            });
        ui.add_space(8.0);
    }

    // Parameters + period
    ui::card_plain(ui, |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.horizontal(|ui| {
                    small(ui, "PARAMÉTRAGE DU DOSSIER");
                    badge(ui, if compare { "Simulation débits" } else { "Régime du dossier" }, if compare { Tone::Gold } else { Tone::Accent });
                    badge(ui, "À confirmer", Tone::Gold);
                });
                ui.label(RichText::new(format!("{} · {} · règles {} · crédit antérieur {}", d.regime_tva.label(), d.periodicite.label(), d.tva_regles_version, fmt_money(b.credit_anterieur))).size(11.0).color(INK));
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                egui::ComboBox::from_id_salt("tva_period")
                    .selected_text(format!("{} – {}", debut.fr(), fin.fr()))
                    .width(210.0)
                    .show_ui(ui, |ui| {
                        for (i, (s, e)) in ps.iter().enumerate() {
                            if ui.selectable_label(app.tva.period_index == i, format!("{} – {}", s.fr(), e.fr())).clicked() {
                                app.tva.period_index = i;
                                app.tva.selected_snapshot.clear();
                            }
                        }
                    });
                ui.checkbox(&mut app.tva.compare_debits, RichText::new("Comparer au régime des débits").size(10.4));
            });
        });
        ui.add_space(4.0);
        ui.label(RichText::new("Aucun seuil, taux ni échéance n'est figé dans l'écran. Les cas non couverts bloquent la mention « déclarable ».").size(9.4).color(MUTED));
    });
    ui.add_space(10.0);

    if !assujetti {
        ui::card_plain(ui, |ui| {
            h2(ui, "Aucune TVA à déclarer pour ce dossier");
            ui.label(RichText::new(match d.regime_tva {
                RegimeTva::Franchise => "Franchise en base : les factures ne portent pas de TVA. Ce régime est un paramètre du dossier, jamais déduit de la forme juridique. Surveillez les seuils applicables avec votre conseil.",
                _ => "Dossier exonéré : aucun brouillon de TVA n'est produit. Les opérations restent tracées avec leur motif d'exonération.",
            }).size(11.0).color(MUTED));
            ui.add_space(4.0);
            small(ui, "Le régime de TVA est indépendant de la forme juridique et du régime fiscal du résultat.");
        });
        return;
    }

    // KPIs
    ui.columns(4, |cols| {
        kpi(&mut cols[0], "TVA collectée", &fmt_money(b.collectee + b.autoliq_collectee), "Ventes, avoirs et autoliquidations de la période", Tone::Accent);
        kpi(&mut cols[1], "TVA déductible", &fmt_money(b.deductible + b.autoliq_deductible), "Achats, avoirs et autoliquidations", Tone::Blue);
        kpi(&mut cols[2], "Crédit antérieur", &fmt_money(b.credit_anterieur), "Repris depuis l'instantané précédent, sans double compte", Tone::Gold);
        kpi(&mut cols[3], if b.credit > 0 { "Crédit de TVA" } else { "TVA due" }, &fmt_money(if b.credit > 0 { b.credit } else { b.due }), if b.credit > 0 { "À reporter sur la période suivante" } else { "Montant du brouillon à contrôler" }, if b.coverage_ok { Tone::Green } else { Tone::Red });
    });
    ui.add_space(10.0);

    // Coverage banner
    let (bg, border, fg, title, detail) = if b.coverage_ok {
        (GREEN_SOFT, Color32::from_rgb(198, 224, 210), GREEN, "Couverture complète — brouillon de contrôle", "Toutes les opérations de la période sont qualifiées. Le brouillon peut être contrôlé puis déposé manuellement.")
    } else {
        (RED_SOFT, Color32::from_rgb(236, 204, 200), RED, "Couverture incomplète — NON DÉCLARABLE", "Des opérations ne sont rattachées à aucune règle de TVA. Corrigez-les avant d'utiliser le brouillon.")
    };
    egui::Frame::new().fill(bg).stroke(egui::Stroke::new(1.0, border)).corner_radius(egui::CornerRadius::same(8)).inner_margin(egui::Margin::symmetric(13, 9)).show(ui, |ui| {
        ui.horizontal(|ui| {
            ui.label(RichText::new("●").size(9.0).color(fg));
            ui.vertical(|ui| {
                ui.label(RichText::new(title).size(11.6).strong().color(fg));
                ui.label(RichText::new(detail).size(9.8).color(fg));
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if b.coverage_ok {
                    badge(ui, "Prêt au contrôle", Tone::Green);
                } else {
                    badge(ui, &format!("{} non classée(s)", b.unclassified.len()), Tone::Red);
                }
            });
        });
    });
    if !b.unclassified.is_empty() {
        ui.add_space(6.0);
        ui::card(ui, "tva_unclassified", |ui| {
            h3(ui, "Opérations à qualifier");
            for line in &b.unclassified {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("•").color(RED));
                    ui.label(RichText::new(line).size(10.3).color(INK));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui::text_button(ui, "Ouvrir dans la saisie").clicked() {
                            if let Some(e) = d.ecritures.iter().find(|e| line.contains(&e.numero) && !e.numero.is_empty()) {
                                app.saisie.selected = Some(e.id.clone());
                                app.screen = Screen::Saisie;
                            }
                        }
                    });
                });
            }
            small(ui, "Une exonération, une franchise ou un hors-champ doit être explicitement porté sur l'écriture. Jamais de « 0 € par défaut ».");
        });
    }
    ui.add_space(10.0);

    // CA3 table + reconciliation
    let total_w = ui.available_width();
    let left_w = (total_w * 0.63).max(480.0);
    let mut snapshot_pick: Option<String> = None;
    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            ui::card(ui, "ca3", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, &format!("Brouillon de {formulaire}"));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, "Millésime 2026.1", Tone::Neutral);
                        if compare {
                            badge(ui, "Simulation — non enregistrable", Tone::Gold);
                        }
                    });
                });
                if annuel {
                    small(ui, "Période annuelle : brouillon de contrôle du formulaire annuel CA12 (exercice civil) ou CA12E (exercice décalé). Les cases du formulaire annuel restent à confirmer sur la notice du millésime ; le calcul des bases et de la TVA est le même que pour la CA3.");
                    if annuel_incompatible {
                        ui.label(RichText::new("Après 2026, le régime simplifié de droit commun est remplacé par le réel normal : la périodicité annuelle n'est plus applicable hors régime agricole. Corrigez la périodicité du dossier ou confirmez votre situation avec votre conseil.").size(9.2).color(Color32::from_rgb(124, 89, 30)));
                    }
                } else {
                    small(ui, "Cases et bases issues des événements fiscaux, pas du solde du compte 445. Le format de travail n'est pas un fichier officiellement télétransmissible. Pour un exercice décalé, la première CA3 2027 suit la clôture du dernier exercice au RSI (règle officielle DGFiP du 22/09/2026).");
                }
                ui.add_space(5.0);
                egui::Grid::new("ca3_grid").num_columns(5).striped(true).spacing([12.0, 6.0]).show(ui, |ui| {
                    for h in ["Case", "Libellé", "Base", "Taux", "Taxe"] {
                        ui.label(RichText::new(h).size(9.2).color(MUTED).strong());
                    }
                    ui.end_row();
                    let mut collectee_details: Vec<&TvaLine> = b.details.iter().filter(|x| x.case == "01").collect();
                    collectee_details.sort_by_key(|x| -x.taux);
                    for x in &collectee_details {
                        ui.label(RichText::new(if x.libelle.contains("Avoir") { "01" } else { "01" }).size(9.6).color(ACCENT_DARK));
                        ui.label(RichText::new(&x.libelle).size(9.7).color(INK));
                        ui.label(RichText::new(fmt_money(x.base)).size(9.7).color(INK));
                        ui.label(RichText::new(if x.taux > 0 { fmt_rate(x.taux) } else { "—".into() }).size(9.4).color(MUTED));
                        ui.label(RichText::new(fmt_money(x.taxe)).size(9.7).color(INK));
                        ui.end_row();
                    }
                    for x in b.details.iter().filter(|x| x.case == "09") {
                        ui.label(RichText::new("09").size(9.6).color(ACCENT_DARK));
                        ui.label(RichText::new(&x.libelle).size(9.7).color(INK));
                        ui.label(RichText::new(fmt_money(x.base)).size(9.7).color(INK));
                        ui.label(RichText::new(if x.taux > 0 { fmt_rate(x.taux) } else { "—".into() }).size(9.4).color(MUTED));
                        ui.label(RichText::new(fmt_money(x.taxe)).size(9.7).color(INK));
                        ui.end_row();
                    }
                    ui.label(RichText::new("14").size(9.6).color(ACCENT_DARK));
                    ui.label(RichText::new("Crédit de TVA antérieur reporté").size(9.7));
                    ui.label(RichText::new("—").size(9.4).color(MUTED));
                    ui.label(RichText::new("—").size(9.4).color(MUTED));
                    ui.label(RichText::new(fmt_money(b.credit_anterieur)).size(9.7));
                    ui.end_row();
                    ui.label(RichText::new(if b.credit > 0 { "16" } else { "15" }).size(9.8).strong().color(ACCENT_DARK));
                    ui.label(RichText::new(if b.credit > 0 { "Crédit de TVA à reporter" } else { "TVA due" }).size(9.8).strong());
                    ui.label(RichText::new("—").size(9.4).color(MUTED));
                    ui.label(RichText::new("—").size(9.4).color(MUTED));
                    ui.label(RichText::new(fmt_money(if b.credit > 0 { b.credit } else { b.due })).size(10.0).strong().color(ACCENT_DARK));
                    ui.end_row();
                });
                ui.add_space(5.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new(format!("Contrôle : {} + {} − {} − {} − {} = {}", fmt_money(b.collectee), fmt_money(b.autoliq_collectee), fmt_money(b.deductible), fmt_money(b.autoliq_deductible), fmt_money(b.credit_anterieur), fmt_money(b.due))).size(9.3).color(MUTED));
                });
                // Bas de formulaire 13310CA3, formules lues dans le module EBP.
                let bas = b.ca3_bas_de_page();
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Bas de CA3 — cellules EBP 13310CA3").size(9.4).strong().color(ACCENT_DARK));
                    ui.label(RichText::new("KE = KB + NC + ND (millésimes 2024+)").size(8.7).color(FAINT));
                });
                egui::Grid::new("ca3_bas_ebp").num_columns(3).spacing([12.0, 4.0]).show(ui, |ui| {
                    for (code, libelle, montant, fort) in [
                        ("KB", "TVA collectée (y compris autoliquidation)", bas.kb, false),
                        ("NC", "TVA déductible, portée en négatif", bas.nc, false),
                        ("ND", "Crédit antérieur, porté en négatif", bas.nd, false),
                        ("KE", "TVA à payer — seulement si le total est > 0", bas.ke, true),
                        ("HD", "Crédit antérieur reporté", bas.hd, false),
                        ("JC", "Crédit de TVA à reporter", bas.jc, true),
                    ] {
                        ui.label(RichText::new(code).size(9.1).color(ACCENT_DARK).strong());
                        let mut t = RichText::new(libelle).size(9.2).color(INK);
                        if fort { t = t.strong(); }
                        ui.label(t);
                        ui.label(RichText::new(fmt_money(montant)).size(9.4).strong().color(if fort { ACCENT_DARK } else { INK }));
                        ui.end_row();
                    }
                });
                if bas.zero_explicite {
                    ui.label(RichText::new("Solde nul : EBP écrit « 0 » dans KE (ApplyCA3Changes, 0x060077e9), la cellule n'est jamais laissée vide.").size(8.6).color(FAINT));
                }
                if !b.details.is_empty() {
                    ui.add_space(4.0);
                    ui.label(RichText::new("Sources :").size(8.8).color(FAINT));
                    for x in b.details.iter().take(6) {
                        ui.label(RichText::new(format!("{} · case {} · {} · {}", x.libelle, x.case, fmt_money(x.taxe), x.sources)).size(8.4).color(FAINT));
                    }
                }
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if primary_button_enabled(ui, !compare && app.can_validate(), "Enregistrer le brouillon daté", "Instantané réservé au rôle validation, hors simulation.").clicked() {
                        save_snapshot = true;
                    }
                    if ui::text_button(ui, "Suivre le dépôt manuel").clicked() {
                        show_deposit = true;
                    }
                    if app.is_education() {
                        ui.label(RichText::new("Dépôt désactivé en Éducation.").size(9.3).color(GOLD));
                    }
                });
            });
        });
        ui.add_space(12.0);
        ui.allocate_ui_with_layout(egui::vec2((total_w - left_w - 12.0).max(300.0), 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width((total_w - left_w - 12.0).max(300.0)); ui.set_width((total_w - left_w - 12.0).max(300.0));
            ui::card(ui, "tva_rules", |ui| {
                h2(ui, "Règles et versions");
                small(ui, "Le jeu de règles est versionné et daté ; les cas non pris en charge bloquent, ils ne retombent pas à 0 €.");
                ui.add_space(4.0);
                ui::key_value(ui, "Jeu de règles", &d.tva_regles_version);
                ui::key_value(ui, "Régime de TVA", d.regime_tva.label());
                ui::key_value(ui, "Périodicité", d.periodicite.label());
                ui::key_value(ui, "Période contrôlée", &format!("{} – {}", debut.fr(), fin.fr()));
                ui::key_value(ui, "Taux disponibles", "20 % · 10 % · 5,5 % · 2,1 % · 0 %");
                ui::key_value(ui, "Territorialité", "France métropolitaine — à confirmer");
                ui.add_space(5.0);
                ui.label(RichText::new("Sources de référence : DGFiP — déclarer et payer la TVA ; fin du régime simplifié au 1er janvier 2027 ; partenaires EDI. Les seuils et formulaires 2027 ne sont pas codés en dur et restent à valider sur la documentation officielle du millésime.").size(9.2).color(MUTED));
                ui.add_space(5.0);
                if ui::text_button(ui, "Ouvrir la fiche DGFiP (TVA)").clicked() {
                    open_gouv = true;
                }
            });
            ui.add_space(10.0);
            ui::card(ui, "tva_snapshots", |ui| {
                ui.horizontal(|ui| {
                    h2(ui, "Instantanés et dépôts");
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        badge(ui, &format!("{}", d.snapshots.len()), Tone::Neutral);
                    });
                });
                if d.snapshots.is_empty() {
                    small(ui, "Aucun instantané. Enregistrez un brouillon daté pour figer le contrôle.");
                }
                for s in d.snapshots.iter().rev().take(6) {
                    ui.horizontal(|ui| {
                        let resp = ui.add(egui::Button::new(RichText::new(format!("{} → {}", s.debut.fr(), s.fin.fr())).size(9.5).color(ACCENT_DARK)).frame(false));
                        if resp.clicked() {
                            snapshot_pick = Some(s.id.clone());
                        }
                        status_badge(ui, if s.statut.starts_with("déposé") { "Déposé (manuel)" } else if s.coverage_ok { "Contrôlé" } else { "Incomplet" });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new(fmt_money(if s.credit > 0 { s.credit } else { s.due })).size(9.6).color(INK));
                        });
                    });
                    ui.label(RichText::new(format!("{} · {} · empreinte {}", &s.date[..16.min(s.date.len())], s.operateur, &s.hash[..10])).size(8.4).color(FAINT));
                    ui.add_space(2.0);
                }
            });
            if !app.tva.selected_snapshot.is_empty() {
                if let Some(s) = d.snapshots.iter().find(|s| s.id == app.tva.selected_snapshot) {
                    ui.add_space(10.0);
                    ui::card(ui, "tva_snapshot_detail", |ui| {
                        h3(ui, "Instantané figé");
                        small(ui, &format!("{} – {} · {} · {}", s.debut.fr(), s.fin.fr(), s.regime.label(), s.statut));
                        egui::Grid::new("snap_detail").num_columns(4).spacing([8.0, 4.0]).show(ui, |ui| {
                            for t in d.tva_details.iter().filter(|t| t.snapshot == s.id) {
                                ui.label(RichText::new(&t.case).size(9.2).color(ACCENT_DARK));
                                ui.label(RichText::new(&t.libelle).size(9.0).color(INK));
                                ui.label(RichText::new(fmt_money(t.taxe)).size(9.0).color(INK));
                                ui.label(RichText::new(fmt_money(t.base)).size(9.0).color(MUTED));
                                ui.end_row();
                            }
                        });
                        small(ui, "Réimpression identique possible depuis cet instantané ; le recalcul courant ne l'écrase pas.");
                    });
                }
            }
        });
    });

    if show_deposit {
        app.tva.show_deposit = true;
    }
    if app.tva.show_deposit {
        ui.add_space(10.0);
        ui::card(ui, "tva_deposit", |ui| {
            h2(ui, "Suivi manuel du dépôt");
            small(ui, "Compta Plus ne se connecte pas à impots.gouv.fr et ne stocke aucun identifiant administratif. Vous déposez, puis vous notez la référence et la date.");
            ui.horizontal(|ui| {
                ui.label(RichText::new("Date du dépôt").size(10.2).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.tva.deposit_date).hint_text("2026-02-15").desired_width(120.0));
                ui.label(RichText::new("Référence / accusé").size(10.2).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut app.tva.deposit_ref).hint_text("Référence de l'accusé").desired_width(220.0));
                if primary_button_enabled(ui, !app.is_education() && app.can_validate(), "Enregistrer le suivi", "Dépôt manuel désactivé pour ce dossier.").clicked() {
                    do_deposit = true;
                }
                if ui::text_button(ui, "Fermer").clicked() {
                    app.tva.show_deposit = false;
                }
            });
            if d.snapshots.is_empty() {
                small(ui, "Enregistrez d'abord un instantané daté du brouillon.");
            }
        });
    }

    if save_snapshot {
        if let Some(dm) = app.dossier.as_mut() {
            let id = dm.save_tva_snapshot(b.clone());
            app.tva.selected_snapshot = id.clone();
            app.dirty = true;
            app.save();
            app.toast(format!("Instantané TVA {id} enregistré ; le calcul reste consultable et réimprimable."), Tone::Green);
        }
    }
    if export {
        let mut csv = String::from("case;libelle;base;taux;taxe;sources\n");
        if !b.coverage_ok {
            csv.insert_str(0, "ATTENTION;Couverture incomplète — non déclarable;;;;\n");
        }
        for t in &b.details {
            csv.push_str(&format!(
                "{};{};{};{};{};{}\n",
                t.case,
                csv_escape(&t.libelle, ';'),
                fmt_money_plain(t.base),
                fmt_money_plain(if t.taux > 0 { t.taux } else { 0 }),
                fmt_money_plain(t.taxe),
                csv_escape(&t.sources, ';')
            ));
        }
        csv.push_str(&format!("15;TVA due;;;;{}\n", fmt_money_plain(b.due)));
        csv.push_str(&format!("16;Crédit de TVA;;;;{}\n", fmt_money_plain(b.credit)));
        app.export_text(&format!("brouillon_{}_{}_{}.csv", formulaire_fichier, debut.iso(), fin.iso()), &csv);
    }
    if open_gouv {
        if app.is_education() {
            app.toast("Dossier Éducation : consultation interdite pour un dépôt réel. Aucun envoi n'est effectué.", Tone::Gold);
        } else {
            app.open_external("https://www.impots.gouv.fr/professionnel");
        }
    }
    if let Some(id) = snapshot_pick {
        app.tva.selected_snapshot = id;
    }
    if do_deposit {
        let id = app.tva.selected_snapshot.clone();
        if id.is_empty() {
            app.toast("Sélectionnez un instantané à suivre.", Tone::Gold);
        } else {
            app.confirm = Some(ConfirmState {
                title: "Enregistrer le suivi d'un dépôt manuel".into(),
                message: "Cette action ne transmet rien. Elle note seulement que vous avez déposé la déclaration sur impots.gouv.fr. Aucun paiement n'est effectué.".into(),
                action: ConfirmAction::Deposit(id),
                confirm_label: "Enregistrer le suivi".into(),
                danger: false,
            });
        }
    }
    let _ = app.tva.deposit_ref;
}
