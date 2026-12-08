use crate::app::{App, ConfirmAction, ConfirmState, QuickKind, Screen};
use crate::demo::{self, DemoKind};
use crate::model::*;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText, Stroke};

#[derive(Clone, Debug, Default)]
struct Step {
    title: String,
    detail: String,
    done: bool,
    action: String,
    target: Option<Screen>,
    index: usize,
}

#[derive(Clone, Debug, Default)]
struct Recent {
    id: String,
    date: String,
    numero: String,
    libelle: String,
    journal: String,
    amount: Cents,
    statut: Statut,
}

#[derive(Clone, Debug, Default)]
struct AlertRow {
    text: String,
    detail: String,
    target: Screen,
    tone: Tone,
}

struct HomeData {
    cash: Cents,
    clients: Cents,
    clients_count: usize,
    suppliers: Cents,
    suppliers_count: usize,
    drafts: usize,
    pieces_to_file: usize,
    missing_docs: usize,
    vat_due: Cents,
    vat_credit: Cents,
    vat_label: String,
    vat_period: String,
    vat_ready: bool,
    monthly: Vec<Cents>,
    steps: Vec<Step>,
    recent: Vec<Recent>,
    alerts: Vec<AlertRow>,
    deadlines: Vec<(String, String, Cents, Date)>,
    docs: Vec<(String, String, String)>,
    last_entry: String,
    snapshot_exists: bool,
}

fn build_home(d: &Dossier, exo: &str) -> HomeData {
    let x = d.exercice(exo).cloned().unwrap_or_else(|| d.current_exercice());
    let (deb, fin) = (x.debut, x.fin);
    let cash = d.account_balance(exo, "512", deb, fin).0 - d.account_balance(exo, "512", deb, fin).1
        + d.account_balance(exo, "530", deb, fin).0
        - d.account_balance(exo, "530", deb, fin).1;
    let items = d.open_items(exo, "");
    let clients = items
        .iter()
        .filter(|i| i.compte.starts_with("411") && i.reste > 0)
        .map(|i| i.reste)
        .sum();
    let clients_count = items.iter().filter(|i| i.compte.starts_with("411") && i.reste > 0).count();
    let suppliers = items
        .iter()
        .filter(|i| i.compte.starts_with("401") && i.reste > 0)
        .map(|i| i.reste)
        .sum();
    let suppliers_count = items.iter().filter(|i| i.compte.starts_with("401") && i.reste > 0).count();
    let drafts = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == exo && e.statut == Statut::Brouillon)
        .count();
    let pieces_to_file = d.pieces.iter().filter(|p| p.statut == "a_classer").count();
    let missing_docs = d
        .ecritures
        .iter()
        .filter(|e| {
            e.exercice == exo
                && e.statut == Statut::Validee
                && matches!(e.doc_type, DocType::Facture | DocType::Achat)
                && !d.pieces.iter().any(|p| p.ecritures.contains(&e.id))
        })
        .count();
    let last_date = d
        .validated_for(exo)
        .iter()
        .map(|e| e.date_compta)
        .max()
        .unwrap_or(fin);
    let (pdeb, pfin) = d.periodicite.bounds(if last_date > fin { fin } else { last_date });
    let vat = d.tva_brouillon(pdeb, pfin, None);
    let snapshot_exists = d
        .snapshots
        .iter()
        .any(|s| s.debut >= deb && s.fin <= fin);
    let mut monthly = Vec::new();
    for m in 1..=12 {
        let e = Date::new(x.debut.y, m, 1).last_of_month().min(fin);
        if e < x.debut {
            monthly.push(0);
            continue;
        }
        let b = d.account_balance(exo, "512", deb, e);
        let c = d.account_balance(exo, "530", deb, e);
        monthly.push(b.0 - b.1 + c.0 - c.1);
    }

    let gp_invoice = d
        .ecritures
        .iter()
        .find(|e| e.exercice == exo && e.origine == "gestion_plus" && e.doc_type == DocType::Facture)
        .cloned();
    let gp_entries: Vec<&Ecriture> = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == exo && e.origine == "gestion_plus")
        .collect();
    let mut steps = Vec::new();
    let imported = !gp_entries.is_empty();
    steps.push(Step {
        index: 0,
        title: "Facture validée de Gestion Plus".into(),
        detail: if imported {
            format!("{} document(s) reçu(s), justificatif rattaché.", gp_entries.len())
        } else {
            "Importer la facture, son avoir et le PDF d'origine.".into()
        },
        done: imported,
        action: if imported { "Voir".into() } else { "Importer".into() },
        target: None,
    });
    let all_valid = imported && gp_entries.iter().all(|e| e.statut == Statut::Validee);
    steps.push(Step {
        index: 1,
        title: "Écritures contrôlées et validées".into(),
        detail: if all_valid {
            "Numérotation unique ; le grand livre est à jour.".into()
        } else if imported {
            "Les brouillons importés attendent une validation habilitée.".into()
        } else {
            "Rien à valider pour l'instant.".into()
        },
        done: all_valid,
        action: if !imported { "En attente".into() } else if !all_valid { "Valider".into() } else { "Voir".into() },
        target: None,
    });
    let invoice = gp_invoice.clone();
    let payment = invoice.as_ref().and_then(|inv| {
        d.ecritures
            .iter()
            .find(|e| e.exercice == exo && e.doc_type == DocType::Reglement && e.parent == inv.id && e.statut == Statut::Validee)
            .cloned()
    });
    steps.push(Step {
        index: 2,
        title: "Règlement de 700 € enregistré".into(),
        detail: if let Some(p) = &payment {
            format!("Règlement {} du {} — aucun doublon bancaire.", p.numero, p.date_op.fr())
        } else {
            "Encaissement à saisir, sans reposter le paiement au rapprochement.".into()
        },
        done: payment.is_some(),
        action: if payment.is_some() { "Voir".into() } else { "Enregistrer".into() },
        target: Some(Screen::Saisie),
    });
    let invoice_line = invoice.as_ref().and_then(|inv| {
        d.lignes
            .iter()
            .find(|l| l.ecriture == inv.id && l.compte.starts_with("411"))
    });
    let code = invoice_line.map(|l| d.letter_code(&l.id)).unwrap_or_default();
    steps.push(Step {
        index: 3,
        title: "Lettrage facture / avoir / règlement".into(),
        detail: if code.is_empty() {
            "Sélectionner les trois lignes ; le reste dû devient 380 €.".into()
        } else {
            format!("Lettrage {code} — reste dû {} €.", fmt_money_plain(invoice.as_ref().map(|i| d.remaining_due(&i.id)).unwrap_or(0)))
        },
        done: !code.is_empty(),
        action: if code.is_empty() { "Lettrer".into() } else { "Voir".into() },
        target: Some(Screen::Tiers),
    });
    let reconciled = d
        .rapprochements
        .iter()
        .any(|r| r.statut == "cloture" && r.ecart == 0);
    let has_statement = !d.releves.is_empty();
    steps.push(Step {
        index: 4,
        title: "Rapprochement bancaire".into(),
        detail: if reconciled {
            "Relevé clôturé, écart de solde nul, opérations tracées.".into()
        } else if has_statement {
            "Le règlement existant est pointé ; les frais restent à comptabiliser.".into()
        } else {
            "Importer le relevé CSV et pointer le règlement existant.".into()
        },
        done: reconciled,
        action: if reconciled { "Voir".into() } else { "Rapprocher".into() },
        target: Some(Screen::Banque),
    });
    steps.push(Step {
        index: 5,
        title: "Contrôle de TVA".into(),
        detail: if vat.coverage_ok {
            format!("Brouillon {} au {} — {} € de TVA due.", fmt_money(vat.due), pfin.fr(), fmt_money(vat.due))
        } else {
            "Couverture incomplète : le brouillon n'est pas déclarable.".into()
        },
        done: snapshot_exists,
        action: if snapshot_exists { "Voir".into() } else { "Contrôler".into() },
        target: Some(Screen::Tva),
    });

    let mut recent: Vec<Recent> = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == exo)
        .map(|e| {
            let (dd, cc) = d.entry_totals(&e.id);
            Recent {
                id: e.id.clone(),
                date: e.date_compta.fr(),
                numero: if e.numero.is_empty() { "—".into() } else { e.numero.clone() },
                libelle: e.libelle.clone(),
                journal: e.journal.clone(),
                amount: dd.max(cc),
                statut: e.statut,
            }
        })
        .collect();
    recent.sort_by(|a, b| b.date.cmp(&a.date));
    recent.truncate(7);

    let mut deadlines: Vec<(String, String, Cents, Date)> = items
        .iter()
        .filter(|i| (i.compte.starts_with("401") || i.compte.starts_with("411")) && i.reste > 0)
        .map(|i| {
            let name = d
                .tiers_by_id(&i.tiers)
                .map(|t| t.nom.clone())
                .unwrap_or_else(|| "Tiers".into());
            (name, i.libelle.clone(), i.reste, i.echeance)
        })
        .collect();
    deadlines.sort_by_key(|(_, _, _, e)| *e);
    deadlines.truncate(4);

    let mut alerts = Vec::new();
    if drafts > 0 {
        alerts.push(AlertRow {
            text: format!("{drafts} écriture(s) en brouillon"),
            detail: "À contrôler puis valider ; elles ne figurent pas au grand livre.".into(),
            target: Screen::Saisie,
            tone: Tone::Gold,
        });
    }
    if pieces_to_file > 0 {
        alerts.push(AlertRow {
            text: format!("{pieces_to_file} justificatif(s) à classer"),
            detail: "Ranger chaque pièce et la relier à son écriture.".into(),
            target: Screen::Pieces,
            tone: Tone::Gold,
        });
    }
    for r in &d.releves {
        let total: Cents = d.operations.iter().filter(|o| o.releve == r.id).map(|o| o.montant).sum();
        let calc = r.solde_initial + total;
        let ecart = calc - r.solde_final;
        let ledger = d.account_balance(exo, "512", deb, r.fin);
        let bank = ledger.0 - ledger.1;
        if ecart != 0 || bank != r.solde_final {
            alerts.push(AlertRow {
                text: format!("Relevé du {} : écart de {}", r.fin.fr(), fmt_money(bank - r.solde_final)),
                detail: "Un écart de solde bloque la clôture du rapprochement.".into(),
                target: Screen::Banque,
                tone: Tone::Red,
            });
        }
    }
    if !vat.coverage_ok {
        alerts.push(AlertRow {
            text: "TVA : couverture incomplète".into(),
            detail: format!("{} opération(s) sans qualification fiscale.", vat.unclassified.len()),
            target: Screen::Tva,
            tone: Tone::Red,
        });
    }
    if missing_docs > 0 {
        alerts.push(AlertRow {
            text: format!("{missing_docs} facture(s) sans justificatif"),
            detail: "Un document manquant peut être joint depuis l'écriture.".into(),
            target: Screen::Pieces,
            tone: Tone::Gold,
        });
    }
    if alerts.is_empty() {
        alerts.push(AlertRow {
            text: "Aucune anomalie bloquante".into(),
            detail: "Les contrôles de cohérence sont au vert sur cet exercice.".into(),
            target: Screen::Cloture,
            tone: Tone::Green,
        });
    }

    let last_entry = d
        .ecritures
        .iter()
        .filter(|e| e.exercice == exo)
        .max_by_key(|e| e.date_compta)
        .map(|e| e.date_compta.fr())
        .unwrap_or_else(|| "—".into());

    let docs = d
        .pieces
        .iter()
        .rev()
        .take(4)
        .map(|p| (p.id.clone(), p.nom.clone(), p.statut.clone()))
        .collect();
    HomeData {
        cash,
        clients,
        clients_count,
        suppliers,
        suppliers_count,
        drafts,
        pieces_to_file,
        missing_docs,
        vat_due: vat.due,
        vat_credit: vat.credit,
        vat_label: if vat.coverage_ok { "Brouillon à contrôler".into() } else { "Non déclarable".into() },
        vat_period: format!("{} – {}", pdeb.fr(), pfin.fr()),
        vat_ready: vat.coverage_ok,
        monthly,
        steps,
        recent,
        alerts,
        deadlines,
        docs,
        last_entry,
        snapshot_exists,
    }
}

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    if app.dossier.is_none() {
        welcome(app, ui);
        return;
    }
    let Some(d) = app.dossier.clone() else { return };
    let data = build_home(&d, &app.exo);
    let dname = d.nom.clone();
    let dtype = d.type_dossier;
    let exo = d.exercice(&app.exo).cloned().unwrap_or_else(|| d.current_exercice());
    let user = d.current_user.clone();
    let education = dtype == TypeDossier::Education;
    let mut open_gp = false;
    let mut open_gp_dossier = false;
    let mut action_step: Option<usize> = None;
    let mut nav: Option<(Screen, Option<String>)> = None;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            ui.horizontal(|ui| {
                h1(ui, "Tableau de bord");
                badge(ui, dtype.label(), if education { Tone::Blue } else { Tone::Accent });
                if education {
                    badge(ui, "SIMULATION", Tone::Red);
                }
            });
            ui.add_space(2.0);
            muted(
                ui,
                &format!(
                    "{} · exercice {} du {} au {} · {}",
                    dname,
                    exo.label,
                    exo.debut.fr(),
                    exo.fin.fr(),
                    d.regime_tva.label()
                ),
            );
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Saisir une écriture").clicked() {
                nav = Some((Screen::Saisie, None));
            }
            if ui::ghost_button(ui, "Importer Gestion Plus").clicked() {
                open_gp = true;
            }
            if ui::text_button(ui, "Importer un dossier").on_hover_text("Créer un dossier isolé avec tous les paramètres d'un dossier Gestion Plus.").clicked() {
                open_gp_dossier = true;
            }
            if ui::text_button(ui, "Sauvegarder").clicked() {
                app.save();
                app.toast("Dossier enregistré.", Tone::Green);
            }
        });
    });
    ui.add_space(12.0);
    if education {
        egui::Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 246, 229, 210))
            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(186, 135, 60, 80)))
            .corner_radius(egui::CornerRadius::same(12))
            .inner_margin(egui::Margin::symmetric(14, 9))
            .show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Dossier pédagogique fictif").strong().size(12.0).color(Color32::from_rgb(146, 99, 34)));
                    ui.label(RichText::new("Aucune émission, aucun paiement réel, aucun dépôt fiscal ou social n'est possible depuis ce dossier. Les exports portent la mention simulation.").size(11.5).color(MUTED));
                });
            });
        ui.add_space(10.0);
    }

    // KPI row
    ui.columns(4, |cols| {
        kpi(&mut cols[0], "Trésorerie", &fmt_money(data.cash), &format!("Banque et caisse au {}", exo.fin.fr()), Tone::Accent);
        kpi(&mut cols[1], "Créances clients", &fmt_money(data.clients), &format!("{} facture(s) ouverte(s)", data.clients_count), Tone::Blue);
        kpi(&mut cols[2], "Dettes fournisseurs", &fmt_money(data.suppliers), &format!("{} facture(s) ouverte(s)", data.suppliers_count), Tone::Gold);
        let val = if data.vat_credit > 0 { format!("{} €", fmt_money_plain(data.vat_credit)) } else { format!("{} €", fmt_money_plain(data.vat_due)) };
        let sub = if data.vat_credit > 0 { format!("Crédit — {}", data.vat_period) } else { format!("{} — {}", data.vat_label, data.vat_period) };
        kpi(&mut cols[3], if data.vat_credit > 0 { "Crédit de TVA" } else { "TVA estimée" }, &val, &sub, if data.vat_ready { Tone::Green } else { Tone::Red });
    });
    ui.add_space(14.0);

    let total_w = ui.available_width();
    let left_w = (total_w * 0.62).max(420.0);
    let right_w = total_w - left_w - 14.0;
    ui.horizontal_top(|ui| {
        ui.allocate_ui_with_layout(egui::vec2(left_w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(left_w); ui.set_width(left_w);
            journey(ui, &data, &mut action_step);
            ui.add_space(14.0);
            recent_card(ui, &data, &mut nav);
            ui.add_space(14.0);
            docs_card(ui, &data, &mut nav);
        });
        ui.add_space(14.0);
        ui.allocate_ui_with_layout(egui::vec2(right_w.max(300.0), 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
            ui.set_max_width(right_w.max(300.0)); ui.set_width(right_w.max(300.0));
            cash_card(ui, &data, &exo);
            ui.add_space(14.0);
            alerts_card(ui, &data, &mut nav);
            ui.add_space(14.0);
            deadlines_card(ui, &data, &mut nav);
        });
    });

    if open_gp {
        app.open_gp_import();
    }
    if open_gp_dossier {
        app.open_gp_dossier_import();
    }
    if let Some(step) = action_step {
        handle_step(app, step);
    }
    if let Some((screen, entry)) = nav {
        app.screen = screen;
        if let Some(id) = entry {
            if screen == Screen::Pieces {
                app.pieces.selected = Some(id);
            } else {
                app.saisie.selected = Some(id);
                if screen == Screen::Saisie {
                    app.saisie.editor = None;
                }
            }
        }
        if screen == Screen::Tiers {
            app.tiers.tab = 1;
        }
    }
    let _ = data.last_entry;
}

fn journey(ui: &mut egui::Ui, data: &HomeData, action: &mut Option<usize>) {
    let done = data.steps.iter().filter(|s| s.done).count();
    card(ui, "journey", |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                h2(ui, "Parcours de recette");
                small(ui, "Facture Gestion Plus → règlement → lettrage → banque → contrôle TVA");
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &format!("{done} / 6"), if done == 6 { Tone::Green } else { Tone::Gold });
            });
        });
        ui.add_space(9.0);
        progress(ui, done as f32 / 6.0);
        ui.add_space(11.0);
        for s in &data.steps {
            let mut clicked = false;
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(egui::vec2(24.0, 24.0), egui::Sense::hover());
                if s.done {
                    ui.painter().circle_filled(rect.center(), 9.0, ACCENT);
                    ui.painter().text(
                        rect.center(),
                        egui::Align2::CENTER_CENTER,
                        "✓",
                        egui::FontId::proportional(11.0),
                        Color32::WHITE,
                    );
                } else {
                    ui.painter().circle_stroke(rect.center(), 9.0, Stroke::new(1.2, LINE));
                    ui.painter().text(
                        rect.center(),
                        egui::Align2::CENTER_CENTER,
                        format!("{}", s.index + 1),
                        egui::FontId::proportional(9.5),
                        MUTED,
                    );
                }
                ui.add_space(2.0);
                ui.vertical(|ui| {
                    ui.label(RichText::new(&s.title).size(12.4).strong().color(INK));
                    ui.label(RichText::new(&s.detail).size(10.6).color(MUTED));
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    let label = &s.action;
                    if label == "En attente" {
                        ui.label(RichText::new("En attente de l'import").size(9.4).color(FAINT));
                    } else if s.done {
                        if ui::text_button(ui, label).clicked() {
                            clicked = true;
                        }
                    } else if ui::ghost_button(ui, label).clicked() {
                        clicked = true;
                    }
                });
            });
            if clicked {
                *action = Some(s.index);
            }
            if s.index < 5 {
                ui.add_space(4.0);
            }
        }
    });
}

fn recent_card(ui: &mut egui::Ui, data: &HomeData, nav: &mut Option<(Screen, Option<String>)>) {
    card(ui, "recent", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Activité récente");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Tout voir").clicked() {
                    *nav = Some((Screen::Saisie, None));
                }
            });
        });
        ui.add_space(4.0);
        if data.recent.is_empty() {
            empty_state(ui, "Aucune écriture", "Commencez par la saisie guidée ou l'import Gestion Plus.", |ui| {
                if primary_button(ui, "Saisir une écriture").clicked() {
                    *nav = Some((Screen::Saisie, None));
                }
            });
            return;
        }
        let total_w = ui.available_width();
        let date_w = 64.0;
        let num_w = 82.0;
        let amount_w = 92.0;
        let status_w = 68.0;
        let label_w = (total_w - date_w - num_w - amount_w - status_w - 34.0).max(140.0);
        ui.horizontal(|ui| {
            ui.add_sized([date_w, 16.0], egui::Label::new(RichText::new("DATE").size(9.3).color(MUTED).strong()));
            ui.add_sized([num_w, 16.0], egui::Label::new(RichText::new("PIÈCE").size(9.3).color(MUTED).strong()));
            ui.add_sized([label_w, 16.0], egui::Label::new(RichText::new("LIBELLÉ").size(9.3).color(MUTED).strong()));
            ui::cell_right(ui, amount_w, 16.0, RichText::new("MONTANT").size(9.3).color(MUTED).strong());
            ui.add_sized([status_w, 16.0], egui::Label::new(RichText::new("STATUT").size(9.3).color(MUTED).strong()));
        });
        for r in &data.recent {
            ui.add_space(2.0);
            ui.horizontal(|ui| {
                if ui
                    .add_sized([date_w, 22.0], egui::Button::new(RichText::new(&r.date).size(10.4).color(MUTED)).frame(false))
                    .clicked()
                {
                    *nav = Some((Screen::Saisie, Some(r.id.clone())));
                }
                ui.add_sized([num_w, 22.0], egui::Label::new(RichText::new(&r.numero).size(10.0).color(MUTED)));
                let label = ui.add_sized(
                    [label_w, 22.0],
                    egui::Label::new(RichText::new(&r.libelle).size(11.4).color(INK)).truncate(),
                );
                if label.clicked() {
                    *nav = Some((Screen::Saisie, Some(r.id.clone())));
                }
                ui::money_cell(ui, amount_w, 22.0, RichText::new(fmt_money(r.amount)).size(11.2).color(INK));
                ui.allocate_ui_with_layout(egui::vec2(status_w, 22.0), egui::Layout::left_to_right(egui::Align::Center), |ui| {
                    status_badge(ui, r.statut.label());
                });
            });
        }
    });
}

fn docs_card(ui: &mut egui::Ui, data: &HomeData, nav: &mut Option<(Screen, Option<String>)>) {
    card(ui, "home_docs", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Justificatifs récents");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Ouvrir les pièces").clicked() {
                    *nav = Some((Screen::Pieces, None));
                }
            });
        });
        ui.add_space(3.0);
        if data.docs.is_empty() {
            small(ui, "Aucune pièce. Glissez un PDF dans l'écran Pièces.");
            return;
        }
        for (id, nom, statut) in &data.docs {
            ui.horizontal(|ui| {
                badge(ui, if nom.ends_with(".pdf") { "PDF" } else { "IMG" }, Tone::Neutral);
                let resp = ui.add(egui::Button::new(RichText::new(nom).size(10.6).color(INK)).frame(false));
                if resp.clicked() {
                    *nav = Some((Screen::Pieces, Some(id.clone())));
                }
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    status_badge(ui, if statut == "classee" { "Classée" } else { "À classer" });
                });
            });
        }
    });
}

fn cash_card(ui: &mut egui::Ui, data: &HomeData, exo: &Exercice) {
    card(ui, "cash", |ui| {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                small(ui, "TRÉSORERIE");
                ui.label(RichText::new(fmt_money(data.cash)).size(24.0).strong().color(INK));
            });
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, "Au jour", Tone::Accent);
            });
        });
        small(ui, &format!("{} → {}", exo.debut.fr(), exo.fin.fr()));
        ui.add_space(8.0);
        sparkline(ui, &data.monthly, 82.0);
        if data.monthly.windows(2).all(|w| w[0] == w[1]) {
            ui.label(RichText::new("Aucun mouvement bancaire validé sur la période.").size(9.2).color(FAINT));
        }
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("Janv.").size(9.0).color(FAINT));
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                ui.label(RichText::new("Déc.").size(9.0).color(FAINT));
                ui.label(RichText::new(format!("{} brouillon(s)", data.drafts)).size(9.5).color(MUTED));
            });
        });
    });
}

fn alerts_card(ui: &mut egui::Ui, data: &HomeData, nav: &mut Option<(Screen, Option<String>)>) {
    card(ui, "alerts", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Points d'attention");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &format!("{}", data.alerts.len()), Tone::Neutral);
            });
        });
        ui.add_space(3.0);
        for a in data.alerts.iter().take(4) {
            ui.horizontal(|ui| {
                let (rect, _) = ui.allocate_exact_size(egui::vec2(8.0, 8.0), egui::Sense::hover());
                let col = match a.tone {
                    Tone::Red => RED,
                    Tone::Gold => GOLD,
                    Tone::Green => GREEN,
                    _ => ACCENT,
                };
                ui.painter().circle_filled(rect.center(), 3.0, col);
                ui.vertical(|ui| {
                    ui.label(RichText::new(&a.text).size(11.4).color(INK));
                    ui.label(RichText::new(&a.detail).size(9.9).color(MUTED));
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    if ui::text_button(ui, "Ouvrir").clicked() {
                        *nav = Some((a.target, None));
                    }
                });
            });
            ui.add_space(3.0);
        }
    });
}

fn deadlines_card(ui: &mut egui::Ui, data: &HomeData, nav: &mut Option<(Screen, Option<String>)>) {
    card(ui, "deadlines", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Échéances");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Balance âgée").clicked() {
                    *nav = Some((Screen::Tiers, None));
                }
            });
        });
        ui.add_space(3.0);
        if data.deadlines.is_empty() {
            small(ui, "Aucune échéance ouverte.");
            ui.add_space(2.0);
            return;
        }
        for (nom, lib, montant, echeance) in &data.deadlines {
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new(nom).size(11.2).strong().color(INK));
                    ui.label(RichText::new(lib).size(9.7).color(MUTED));
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new(fmt_money(*montant)).size(11.0).color(INK));
                        ui.label(RichText::new(echeance.fr()).size(9.5).color(if *echeance < Date::parse(&crate::util::now_iso()[..10]).unwrap_or(Date::new(2025, 1, 1)) { RED } else { MUTED }));
                    });
                });
            });
            ui.add_space(3.0);
        }
    });
}

fn handle_step(app: &mut App, step: usize) {
    match step {
        0 => app.open_gp_import(),
        1 => {
            if let Some(d) = app.dossier.as_ref() {
                let ids: Vec<String> = d
                    .ecritures
                    .iter()
                    .filter(|e| e.origine == "gestion_plus" && e.statut == Statut::Brouillon)
                    .map(|e| e.id.clone())
                    .collect();
                if ids.is_empty() {
                    app.screen = Screen::Saisie;
                } else {
                    app.confirm = Some(ConfirmState {
                        title: "Valider les écritures importées".into(),
                        message: format!("{} brouillon(s) vont être contrôlés et validés. Une écriture validée ne peut plus être supprimée ; seule une extourne est possible.", ids.len()),
                        action: ConfirmAction::BulkValidate(ids),
                        confirm_label: "Valider".into(),
                        danger: false,
                    });
                }
            }
        }
        2 => {
            let inv = app.dossier.as_ref().and_then(|d| {
                d.ecritures
                    .iter()
                    .find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Facture)
                    .map(|e| e.id.clone())
            });
            if let Some(inv) = inv {
                app.open_quick(QuickKind::Encaissement, Some(&inv));
                app.quick.amount = "700,00".into();
                app.quick.label = "Règlement facture GP-2025-0042".into();
                app.quick.reference = "VIR-GP0042".into();
                if let Some(d) = &app.dossier {
                    app.quick.tiers = d.entry_tiers(&inv);
                    if let Some(e) = d.ecriture(&inv) {
                        let due = d
                            .lignes_of(&inv)
                            .iter()
                            .filter_map(|l| l.echeance)
                            .min()
                            .unwrap_or_else(|| e.date_op.add_days(26));
                        app.quick.date = due.add_days(-4).iso();
                    }
                }
            } else {
                app.toast("Importez d'abord la facture Gestion Plus.", Tone::Gold);
            }
        }
        3 => {
            app.screen = Screen::Tiers;
            app.tiers.tab = 1;
            app.tiers.letter_lines.clear();
            if let Some(d) = app.dossier.as_ref() {
                if let Some(inv) = d.ecritures.iter().find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Facture) {
                    app.tiers.selected = d.entry_tiers(&inv.id);
                    for l in d.lignes_of(&inv.id).iter().filter(|l| l.compte.starts_with("411")) {
                        app.tiers.letter_lines.insert(l.id.clone());
                    }
                    let tiers = d.entry_tiers(&inv.id);
                    for e in d.ecritures.iter().filter(|e| {
                        e.exercice == inv.exercice
                            && ((e.parent == inv.id && matches!(e.doc_type, DocType::Reglement | DocType::Avoir))
                                || (e.parent.is_empty() && e.doc_type == DocType::Avoir && d.entry_tiers(&e.id) == tiers))
                    }) {
                        for l in d.lignes_of(&e.id).iter().filter(|l| l.compte.starts_with("411")) {
                            app.tiers.letter_lines.insert(l.id.clone());
                        }
                    }
                }
            }
        }
        4 => app.screen = Screen::Banque,
        5 => {
            app.screen = Screen::Tva;
            if let Some(d) = app.dossier.as_ref() {
                let inv = d.ecritures.iter().find(|e| e.origine == "gestion_plus" && e.doc_type == DocType::Facture);
                if let Some(inv) = inv {
                    let date = d
                        .ecritures
                        .iter()
                        .filter(|e| e.parent == inv.id && matches!(e.doc_type, DocType::Reglement | DocType::Avoir))
                        .map(|e| e.date_compta)
                        .max()
                        .unwrap_or(inv.date_compta);
                    if let Some(x) = d.exercice(&app.exo) {
                        let mut cur = x.debut;
                        let mut idx = 0;
                        let mut found = 0;
                        while cur <= x.fin && idx < 60 {
                            let (s, e) = d.periodicite.bounds(cur);
                            if date >= s && date <= e {
                                found = idx;
                                break;
                            }
                            cur = e.add_days(1);
                            idx += 1;
                        }
                        app.tva.period_index = found;
                        app.tva.initialized = true;
                    }
                }
            }
        }
        _ => {}
    }
}

fn welcome(app: &mut App, ui: &mut egui::Ui) {
    let mut load: Option<DemoKind> = None;
    let mut new_dossier = false;
    let mut import_gp_dossier = false;
    let mut load_id: Option<String> = None;
    let registry = app.store.registry.clone();

    // The hero's size is only known once its contents are laid out, so its
    // pastel glow is painted from the previous frame's rect.
    let hero_rect: Option<egui::Rect> = ui
        .ctx()
        .memory(|m| m.data.get_temp(egui::Id::new("compta_hero_rect")));
    let hero = egui::Frame::new()
        .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 92))
        .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 210)))
        .corner_radius(egui::CornerRadius::same(22))
        .inner_margin(egui::Margin::symmetric(32, 28))
        .shadow(egui::epaint::Shadow {
            offset: [0, 14],
            blur: 38,
            spread: 0,
            color: Color32::from_rgba_unmultiplied(74, 76, 145, 34),
        })
        .show(ui, |ui| {
            if let Some(r) = hero_rect {
                let gw = r.width().max(1.0);
                let gh = r.height().max(1.0);
                let p = ui.painter().with_clip_rect(r.shrink(6.0));
                soft_blob(&p, r.min + egui::vec2(gw * 0.72, -gh * 0.18), gh * 1.15, LAVENDER, 190.0);
                soft_blob(&p, r.min + egui::vec2(gw * 1.05, gh * 0.72), gh * 0.9, MINT, 150.0);
                soft_blob(&p, r.min + egui::vec2(gw * 0.34, gh * 1.16), gh * 0.92, PEACH, 140.0);
                soft_blob(&p, r.min + egui::vec2(-gw * 0.02, gh * 0.16), gh * 0.8, SKY, 95.0);
            }
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.set_max_width((ui.available_width() * 0.62).max(420.0));
                    ui.label(RichText::new("PGI PLUS · COMPTABILITÉ").size(10.0).color(ACCENT_DARK).strong());
                    ui.add_space(8.0);
                    ui.label(RichText::new("La comptabilité utile,\nsans dépendance obligatoire.").size(33.0).strong().color(INK));
                    ui.add_space(10.0);
                    ui.label(
                        RichText::new(
                            "Compta Plus reprend les gestes d'EBP Comptabilité PRO : journaux, grand livre, lettrage, rapprochement, TVA, clôture et FEC. Local, hors ligne, avec des dossiers strictement isolés.",
                        )
                        .size(13.0)
                        .color(MUTED),
                    );
                    ui.add_space(16.0);
                    ui.horizontal(|ui| {
                        let btn = egui::Button::new(RichText::new("Charger la démonstration AES").size(13.0).strong().color(Color32::WHITE))
                            .fill(ACCENT)
                            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 120)))
                            .corner_radius(egui::CornerRadius::same(11))
                            .min_size(egui::vec2(0.0, 36.0));
                        if ui.add(btn).clicked() {
                            load = Some(DemoKind::Aes);
                        }
                        let btn2 = egui::Button::new(RichText::new("Créer un dossier").size(12.5).color(ACCENT_DARK))
                            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 185))
                            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(124, 134, 190, 70)))
                            .corner_radius(egui::CornerRadius::same(11))
                            .min_size(egui::vec2(0.0, 36.0));
                        if ui.add(btn2).clicked() {
                            new_dossier = true;
                        }
                        let btn3 = egui::Button::new(RichText::new("Importer de Gestion Plus").size(12.0).color(ACCENT_DARK))
                            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 185))
                            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(124, 134, 190, 70)))
                            .corner_radius(egui::CornerRadius::same(11))
                            .min_size(egui::vec2(0.0, 36.0));
                        if ui.add(btn3).on_hover_text("Reprend l'identité, l'exercice et tous les paramètres du dossier, sans fusion.").clicked() {
                            import_gp_dossier = true;
                        }
                    });
                    ui.add_space(18.0);
                    ui.horizontal(|ui| {
                        for (color, text) in [(GREEN, "Hors ligne"), (ACCENT, "Dossiers isolés"), (GOLD, "FEC, clôture, sauvegarde")] {
                            let (dot, _) = ui.allocate_exact_size(egui::vec2(8.0, 8.0), egui::Sense::hover());
                            ui.painter().circle_filled(dot.center(), 3.0, color);
                            ui.label(RichText::new(text).size(10.5).color(MUTED));
                            ui.add_space(10.0);
                        }
                    });
                });
                ui.with_layout(egui::Layout::right_to_left(egui::Align::Min), |ui| {
                    let (rect, _) = ui.allocate_exact_size(egui::vec2(180.0, 200.0), egui::Sense::hover());
                    let p = ui.painter();
                    let c = rect.center() + egui::vec2(10.0, -14.0);
                    p.circle_filled(c, 84.0, Color32::from_rgb(238, 233, 255));
                    p.circle_filled(c, 70.0, Color32::from_rgb(255, 255, 255));
                    p.circle_filled(c, 66.0, Color32::from_rgb(214, 205, 255));
                    p.circle_filled(c + egui::vec2(-8.0, -10.0), 52.0, Color32::from_rgb(238, 233, 255));
                    p.circle_stroke(c, 66.0, Stroke::new(1.6, Color32::WHITE));
                    p.circle_filled(c + egui::vec2(-21.0, -26.0), 19.0, Color32::from_rgb(255, 255, 255));
                    p.circle_filled(c + egui::vec2(-24.0, -29.0), 9.0, Color32::from_rgb(255, 255, 255));
                    p.text(
                        c,
                        egui::Align2::CENTER_CENTER,
                        "CP",
                        egui::FontId::proportional(24.0),
                        ACCENT_DARK,
                    );
                    p.text(
                        c + egui::vec2(0.0, 100.0),
                        egui::Align2::CENTER_CENTER,
                        "PGI PLUS",
                        egui::FontId::proportional(9.0),
                        MUTED,
                    );
                });
            });
        });
    ui.ctx()
        .memory_mut(|m| m.data.insert_temp(egui::Id::new("compta_hero_rect"), hero.response.rect));
    ui.add_space(18.0);

    ui.horizontal(|ui| {
        h2(ui, "Dossiers de démonstration");
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            ui.label(RichText::new("Chargés uniquement sur demande, dans des dossiers séparés.").size(10.5).color(MUTED));
        });
    });
    ui.add_space(8.0);
    let w = (ui.available_width() - 28.0) / 3.0;
    ui.horizontal_top(|ui| {
        for (kind, tag, detail, tone) in [
            (DemoKind::Aes, "ENTREPRISE", "Reprise 204 186,50 €, facture Gestion Plus, règlement, lettrage, banque, TVA.", Tone::Accent),
            (DemoKind::Association, "ASSOCIATION", "Deux axes analytiques, subvention, cotisations, contributions volontaires.", Tone::Blue),
            (DemoKind::Education, "ÉDUCATION", "Simulation filigranée : aucune émission, aucun paiement, aucun dépôt.", Tone::Red),
        ] {
            ui.allocate_ui_with_layout(egui::vec2(w, 0.0), egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_width(w);
                card(ui, kind.id(), |ui| {
                    ui.set_min_height(150.0);
                    ui.horizontal(|ui| {
                        badge(ui, tag, tone);
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(RichText::new("→").size(14.0).color(ACCENT));
                        });
                    });
                    ui.add_space(6.0);
                    ui.label(RichText::new(kind.label()).size(13.5).strong().color(INK));
                    ui.add_space(2.0);
                    ui.label(RichText::new(detail).size(10.8).color(MUTED));
                    ui.add_space(6.0);
                    let exists = demo::demo_exists(&app.store, kind);
                    let label = if exists { "Ouvrir le dossier" } else { "Charger ce dossier" };
                    if ui::text_button(ui, label).clicked() {
                        load = Some(kind);
                    }
                });
            });
        }
    });
    ui.add_space(10.0);
    ui.horizontal(|ui| {
        ui.label(RichText::new("Jeux de recette ciblés :").size(10.5).color(MUTED));
        for kind in [DemoKind::RecetteTva, DemoKind::RecetteBanque] {
            if ui::text_button(ui, kind.label()).clicked() {
                load = Some(kind);
            }
            ui.label(RichText::new("·").size(10.0).color(FAINT));
        }
    });

    if !registry.is_empty() {
        ui.add_space(16.0);
        card(ui, "reopen", |ui| {
            h2(ui, "Vos dossiers");
            ui.add_space(2.0);
            for r in registry.iter().take(6) {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&r.nom).size(12.0).color(INK));
                    badge(ui, if r.type_dossier == "association" { "Association" } else if r.type_dossier == "education" { "Éducation" } else { "Entreprise" }, Tone::Neutral);
                    ui.label(RichText::new(format!("Exercice {}", r.exercice)).size(10.5).color(MUTED));
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui::text_button(ui, "Ouvrir").clicked() {
                            load_id = Some(r.id.clone());
                        }
                        ui.label(RichText::new(&r.updated[..r.updated.len().min(10)]).size(9.5).color(FAINT));
                    });
                });
            }
        });
    }
    ui.add_space(14.0);
    ui.vertical_centered(|ui| {
        ui.label(RichText::new("Données fictives. Aucune connexion externe, aucun envoi de document. Les connecteurs réels sont signalés comme non disponibles.").size(10.0).color(FAINT));
    });

    if new_dossier {
        app.modal_new_dossier = true;
    }
    if import_gp_dossier {
        app.open_gp_dossier_import();
    }
    if let Some(kind) = load {
        app.load_demo(kind);
    }
    if let Some(id) = load_id {
        app.load_dossier(&id);
    }
}

#[allow(dead_code)]
fn unused(_: &HomeData, _: &mut Option<(Screen, Option<String>)>) {}
