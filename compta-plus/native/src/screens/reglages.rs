use crate::app::{App, ConfirmAction, ConfirmState, Screen};
use crate::file_picker::FilePickTarget;
use crate::model::*;
use crate::plan_analytique;
use crate::ui::{self, *};
use crate::util::*;
use eframe::egui;
use egui::{Color32, RichText};
use std::collections::BTreeMap;

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let backups = app.store.list_backups();
    let root = app.store.root.clone();
    let Some(mut d) = app.dossier.clone() else {
        ui::empty_state(ui, "Aucun dossier", "Créez ou ouvrez un dossier depuis l'Accueil.", |_ui| {});
        return;
    };
    let mut save_now = false;
    let mut backup_now = false;
    let mut restore_now = false;
    let mut open_help = false;
    let mut open_gp_dossier = false;
    let mut open_url: Option<&'static str> = None;
    let mut gedon_save = false;
    let mut gedon_demo = false;
    let mut tab = app.reglages.tab;

    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, "Réglages");
            ui.add_space(2.0);
            muted(ui, "Dossier, plan, journaux, TVA, analytique, accès, sauvegarde et traçabilité. Chaque changement est audité.");
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            if primary_button(ui, "Enregistrer").clicked() {
                save_now = true;
            }
            badge(ui, "Données locales", Tone::Accent);
        });
    });
    ui.add_space(8.0);
    ui.horizontal_wrapped(|ui| {
        for (i, label) in ["Dossier", "Journaux", "Plan comptable", "TVA", "Analytique", "Accès", "Sauvegarde", "Audit", "Connecteurs", "À propos"].iter().enumerate() {
            let active = tab == i;
            let r = ui.add(
                egui::Button::new(RichText::new(*label).size(10.9).color(if active { ACCENT_DARK } else { MUTED }))
                    .fill(if active { ACCENT_SOFT } else { Color32::TRANSPARENT })
                    .stroke(if active { egui::Stroke::new(1.0, Color32::from_rgb(198, 224, 218)) } else { egui::Stroke::NONE })
                    .corner_radius(egui::CornerRadius::same(6)),
            );
            if r.clicked() {
                tab = i;
            }
        }
    });
    app.reglages.tab = tab;
    ui.add_space(8.0);

    match tab {
        0 => dossier_tab(ui, &mut d, &mut save_now, &mut open_gp_dossier),
        1 => journaux_tab(app, ui, &mut d, &mut save_now),
        2 => plan_tab(app, ui, &mut d, &mut save_now),
        3 => tva_tab(app, ui, &mut d, &mut save_now, &mut open_url),
        4 => analytique_tab(app, ui, &mut d, &mut save_now),
        5 => acces_tab(app, ui, &mut d, &mut save_now),
        6 => sauvegarde_tab(app, ui, &d, &backups, &root, &mut backup_now, &mut restore_now),
        7 => audit_tab(ui, &d),
        8 => connecteurs_tab(app, ui, &mut open_url, &mut gedon_save, &mut gedon_demo),
        _ => about_tab(ui, &d, &root, &mut open_help),
    }
    app.dossier = Some(d);
    if gedon_save {
        let raw = app.reglages.gedon_depot.clone();
        app.connect_gedon(&raw);
    }
    if gedon_demo {
        app.create_gedon_example();
    }
    if save_now {
        app.save();
        app.toast("Réglages enregistrés et audités.", Tone::Green);
    } else {
        app.dirty = true;
    }
    if backup_now {
        if let Some(r) = app.do_backup() {
            app.reglages.backup_report = r.detail;
        }
    }
    if restore_now {
        if app.reglages.restore_path.trim().is_empty() {
            app.toast("Indiquez le chemin d'une sauvegarde.", Tone::Gold);
        } else {
            app.confirm = Some(ConfirmState {
                title: "Restaurer la sauvegarde".into(),
                message: "La restauration crée un nouveau dossier isolé et n'écrase jamais le dossier courant. La sauvegarde sera relue et vérifiée.".into(),
                action: ConfirmAction::Restore,
                confirm_label: "Restaurer".into(),
                danger: false,
            });
        }
    }
    if let Some(url) = open_url {
        app.open_external(url);
    }
    if open_help {
        app.show_help = true;
    }
    if open_gp_dossier {
        app.open_gp_dossier_import();
    }
}

fn dossier_tab(ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool, open_gp_dossier: &mut bool) {
    let mut save = false;
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "identity", |ui| {
            h2(ui, "Identité du dossier");
            small(ui, "Le dossier est une enveloppe technique isolée. Les données ne sont jamais mélangées avec un autre dossier ou un autre exercice.");
            ui.add_space(4.0);
            egui::Grid::new("identity_grid").num_columns(2).spacing([12.0, 7.0]).show(ui, |ui| {
                for (label, value) in [("Raison sociale", &mut d.nom), ("Forme juridique", &mut d.forme)] {
                    ui.label(RichText::new(label).size(10.4).color(MUTED));
                    ui.add(egui::TextEdit::singleline(value).desired_width(300.0));
                    ui.end_row();
                }
                ui.label(RichText::new("SIREN").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.siren).desired_width(160.0));
                ui.end_row();
                ui.label(RichText::new("SIRET").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.siret).desired_width(180.0));
                ui.end_row();
                ui.label(RichText::new("Adresse").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.adresse).desired_width(300.0));
                ui.end_row();
                ui.label(RichText::new("Ville").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.ville).desired_width(220.0));
                ui.end_row();
                ui.label(RichText::new("Activité (APE)").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.ape).desired_width(280.0));
                ui.end_row();
                ui.label(RichText::new("Devise de tenue").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.devise).desired_width(80.0));
                ui.end_row();
            });
            ui.add_space(5.0);
            ui.label(RichText::new("Profil et référentiel").size(10.2).color(MUTED));
            ui.horizontal(|ui| {
                badge(ui, d.type_dossier.label(), Tone::Accent);
                badge(ui, &d.plan_version, Tone::Neutral);
                badge(ui, "PCG versionné", Tone::Neutral);
            });
            ui.add_space(5.0);
            ui.label(RichText::new("Note du dossier").size(10.2).color(MUTED));
            ui.add(egui::TextEdit::multiline(&mut d.note).desired_rows(3).desired_width(f32::INFINITY));
            if d.type_dossier == TypeDossier::Association {
                ui.label(RichText::new("Profil association : adaptations ANC 2018-06, axes activité/projet/financeur, contributions volontaires. Le régime fiscal n'est jamais déduit de la forme.").size(9.2).color(MUTED));
            }
            ui.add_space(7.0);
            ui.horizontal(|ui| {
                if ui::ghost_button(ui, "Importer un dossier depuis Gestion Plus").clicked() {
                    *open_gp_dossier = true;
                }
                ui.label(RichText::new("Crée un dossier isolé avec tous les paramètres ; ne fusionne jamais avec celui-ci.").size(9.1).color(FAINT));
            });
        });
        ui::card(&mut cols[1], "exercise", |ui| {
            h2(ui, "Exercices et période");
            small(ui, "Un exercice décalé est accepté ; les dates sont contrôlées par le moteur et la période verrouillée bloque les validations.");
            for e in &d.exercices {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&e.label).size(11.0).strong());
                    ui.label(RichText::new(format!("{} → {}", e.debut.fr(), e.fin.fr())).size(9.8).color(MUTED));
                    status_badge(ui, if e.statut == "clos" { "Clôturé" } else { "Ouvert" });
                });
            }
            ui.add_space(6.0);
            egui::Grid::new("dossier_tva").num_columns(2).spacing([10.0, 6.0]).show(ui, |ui| {
                ui.label(RichText::new("Régime de TVA").size(10.2).color(MUTED));
                egui::ComboBox::from_id_salt("set_regime").selected_text(d.regime_tva.label()).width(270.0).show_ui(ui, |ui| {
                    for r in [RegimeTva::Encaissement, RegimeTva::Debits, RegimeTva::Franchise, RegimeTva::Exonere] {
                        if ui.selectable_label(d.regime_tva == r, r.label()).clicked() {
                            d.regime_tva = r;
                            save = true;
                        }
                    }
                });
                ui.end_row();
                ui.label(RichText::new("Périodicité TVA").size(10.2).color(MUTED));
                egui::ComboBox::from_id_salt("set_periodicite").selected_text(d.periodicite.label()).width(200.0).show_ui(ui, |ui| {
                    for p in [Periodicite::Mensuelle, Periodicite::Trimestrielle, Periodicite::Annuelle] {
                        if ui.selectable_label(d.periodicite == p, p.label()).clicked() {
                            d.periodicite = p;
                            save = true;
                        }
                    }
                });
                ui.end_row();
            });
            ui.add_space(5.0);
            ui.label(RichText::new("Ces choix sont des paramètres du dossier, jamais une conséquence automatique de la forme juridique. Toute modification est auditée.").size(9.3).color(MUTED));
            ui.add_space(8.0);
            ui::key_value(ui, "Dossier technique", &d.id);
            ui::key_value(ui, "Créé le", &d.created_at[..16.min(d.created_at.len())]);
            ui::key_value(ui, "Dernière mise à jour", &d.updated_at[..16.min(d.updated_at.len())]);
            ui::key_value(ui, "Utilisateur actif", &format!("{} ({})", d.current_user, d.role().label()));
            if !d.gp_package_id.is_empty() {
                ui.add_space(5.0);
                egui::Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 120))
                    .stroke(egui::Stroke::new(1.0, RIM))
                    .corner_radius(egui::CornerRadius::same(8))
                    .inner_margin(egui::Margin::symmetric(9, 7))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            badge(ui, "Importé de Gestion Plus", Tone::Accent);
                            ui.label(RichText::new(format!("révision {} · {}", d.gp_revision, d.gp_contract)).size(9.4).color(MUTED));
                        });
                        ui::key_value(ui, "Paquet d'origine", &d.gp_package_id);
                        ui::key_value(ui, "Entité d'origine", &d.gp_entity_id);
                        ui::key_value(ui, "Importé le", &d.gp_imported_at[..16.min(d.gp_imported_at.len())]);
                        ui.label(RichText::new("Lien de consultation seulement : Gestion Plus reste maître des pièces commerciales, Compta Plus reste maître des écritures et de leur validation. Aucune mise à jour en place.").size(9.0).color(FAINT));
                    });
            }
            if !d.modules.is_empty() {
                ui.add_space(5.0);
                ui.label(RichText::new("Modules liés (paramètres repris du dossier)").size(10.0).color(MUTED));
                ui.horizontal_wrapped(|ui| {
                    for m in &d.modules {
                        let mut parts = m.split('|');
                        let code = parts.next().unwrap_or("");
                        let libelle = parts.next().unwrap_or(code);
                        let actif = parts.next().unwrap_or("0") == "1";
                        badge(ui, &format!("{} {}", libelle, if actif { "· actif" } else { "· inactif" }), if actif { Tone::Green } else { Tone::Neutral });
                    }
                });
            }
            if d.type_dossier == TypeDossier::Education {
                badge(ui, "SIMULATION — aucune transmission", Tone::Red);
            }
            if primary_button(ui, "Enregistrer ces paramètres").clicked() {
                save = true;
            }
        });
    });
    if save {
        let did = d.id.clone();
        d.audit("parametres_dossier", &did, "Identité, régime ou périodicité modifiés.");
        *save_now = true;
    }
}

fn journaux_tab(app: &mut App, ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool) {
    let usage: BTreeMap<String, usize> = d
        .journaux
        .iter()
        .map(|j| (j.code.clone(), d.journal_usage(&j.code)))
        .collect();
    let comptes: Vec<(String, String)> = d
        .comptes
        .iter()
        .filter(|c| c.actif)
        .map(|c| (c.num.clone(), c.libelle.clone()))
        .collect();
    let mut delete_journal: Option<String> = None;
    let journal_count = d.journaux.len();
    ui::card(ui, "journaux_cfg", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Journaux personnalisés");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &format!("{} journal(aux)", d.journaux.len()), Tone::Neutral);
            });
        });
        small(ui, "Créez, renommez le libellé, choisissez le groupe EBP, la numérotation et la contrepartie proposée. Un journal utilisé ne peut pas être supprimé : désactivez-le pour le retirer de la saisie sans toucher aux écritures.");
        ui.add_space(4.0);
        egui::ScrollArea::vertical().id_salt("journaux_scroll").auto_shrink([false, false]).max_height(390.0).show(ui, |ui| {
            egui::Grid::new("journal_cfg_grid").num_columns(7).striped(true).spacing([12.0, 6.0]).show(ui, |ui| {
                for h in ["Code", "Libellé", "Type", "Numérotation", "Contrepartie proposée", "Actif", "Utilisation"] {
                    ui.label(RichText::new(h).size(9.0).color(MUTED).strong());
                }
                ui.end_row();
                for j in d.journaux.iter_mut() {
                    ui.label(RichText::new(&j.code).size(10.0).strong().color(ACCENT_DARK));
                    if ui
                        .add_sized([260.0, 24.0], egui::TextEdit::singleline(&mut j.libelle))
                        .changed()
                    {
                        *save_now = true;
                    }
                    let type_resp = egui::ComboBox::from_id_salt(format!("jtype-{}", j.code)).selected_text(j.type_journal.label()).width(118.0).show_ui(ui, |ui| {
                        for t in [TypeJournal::Vente, TypeJournal::Achat, TypeJournal::Banque, TypeJournal::Caisse, TypeJournal::Od, TypeJournal::ANotaux] {
                            if ui.selectable_label(j.type_journal == t, t.label()).clicked() {
                                j.type_journal = t;
                                *save_now = true;
                            }
                        }
                    });
                    type_resp.response.on_hover_text(format!(
                        "Groupe EBP {} (code {}). Codes historiques lus dans le programme : {}.",
                        j.type_journal.label(),
                        j.type_journal.ebp_id(),
                        j.type_journal.tokens()
                    ));
                    let num_resp = egui::ComboBox::from_id_salt(format!("jnum-{}", j.code)).selected_text(j.numerotation.label()).width(178.0).show_ui(ui, |ui| {
                        for mode in [NumerotationJournal::Manuelle, NumerotationJournal::Exercice, NumerotationJournal::Periode] {
                            if ui.selectable_label(j.numerotation == mode, mode.label()).clicked() {
                                j.numerotation = mode;
                                *save_now = true;
                            }
                        }
                    });
                    num_resp.response.on_hover_text(format!(
                        "Réglage EBP VoucherNumbering = {}. Manuelle : le numéro reprend la référence de pièce ; exercice : VE2025-0001 ; période : VE202501-0001.",
                        j.numerotation.ebp_id()
                    ));
                    ui.horizontal(|ui| {
                        ui.add(egui::TextEdit::singleline(&mut j.compte_contrepartie).hint_text("512").desired_width(72.0));
                        let lib = comptes.iter().find(|(n, _)| *n == j.compte_contrepartie).map(|(_, l)| l.clone()).unwrap_or_default();
                        if !lib.is_empty() {
                            ui.label(RichText::new(lib).size(8.4).color(FAINT)).on_hover_text("Compte proposé par ce journal");
                        }
                    });
                    if ui.checkbox(&mut j.actif, "").changed() {
                        *save_now = true;
                    }
                    let n = usage.get(&j.code).copied().unwrap_or(0);
                    let used = n > 0;
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{n} écr.")).size(8.8).color(if used { MUTED } else { FAINT }));
                        if !used && journal_count > 1 {
                            if ui.add(egui::Button::new(RichText::new("Supprimer").size(8.4).color(RED)).frame(false)).clicked() {
                                delete_journal = Some(j.code.clone());
                            }
                        }
                    });
                    ui.end_row();
                }
            });
        });
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_journal_code).hint_text("Code").desired_width(64.0));
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_journal_lib).hint_text("Libellé du journal").desired_width(230.0));
            egui::ComboBox::from_id_salt("new_journal_type").selected_text(["Ventes", "Achats", "Banque", "Caisse", "OD", "À Nouveaux"][app.reglages.new_journal_type.min(5)]).width(112.0).show_ui(ui, |ui| {
                for (i, l) in ["Ventes", "Achats", "Banque", "Caisse", "OD", "À Nouveaux"].iter().enumerate() {
                    if ui.selectable_label(app.reglages.new_journal_type == i, *l).clicked() {
                        app.reglages.new_journal_type = i;
                    }
                }
            });
            if ui::ghost_button(ui, "Ajouter").clicked() {
                let code = app.reglages.new_journal_code.trim().to_uppercase();
                if code.is_empty() || !code.chars().all(|c| c.is_ascii_alphanumeric()) {
                    app.toast("Code journal vide ou invalide (lettres et chiffres).", Tone::Red);
                } else if d.journaux.iter().any(|j| j.code == code) {
                    app.toast(&format!("Le journal {code} existe déjà"), Tone::Red);
                } else {
                    let typ = [TypeJournal::Vente, TypeJournal::Achat, TypeJournal::Banque, TypeJournal::Caisse, TypeJournal::Od, TypeJournal::ANotaux][app.reglages.new_journal_type.min(5)];
                    d.journaux.push(Journal {
                        code: code.clone(),
                        libelle: if app.reglages.new_journal_lib.trim().is_empty() { format!("Journal {code}") } else { app.reglages.new_journal_lib.trim().to_string() },
                        type_journal: typ,
                        actif: true,
                        compte_contrepartie: match typ {
                            TypeJournal::Banque => "512".into(),
                            TypeJournal::Caisse => "530".into(),
                            _ => String::new(),
                        },
                        numerotation: if typ == TypeJournal::ANotaux {
                            NumerotationJournal::Manuelle
                        } else {
                            NumerotationJournal::Exercice
                        },
                    });
                    d.audit("creation_journal", &code, "Journal personnalisé ajouté au dossier.");
                    app.reglages.new_journal_code.clear();
                    app.reglages.new_journal_lib.clear();
                    *save_now = true;
                }
            }
        });
        ui.add_space(4.0);
        ui.horizontal_wrapped(|ui| {
            for t in [
                "Le code reste stable : il identifie les écritures et les exports.",
                "Un journal inactif disparaît des listes de saisie mais reste dans l'historique.",
                "Numérotation : manuelle (reprend la référence de pièce), par exercice ou par période (remise à zéro chaque mois).",
                "La contrepartie proposée (512, 530…) est utilisée par la saisie guidée et la saisie au km.",
                "Un journal utilisé ne peut pas être supprimé : désactivez-le.",
            ] {
                badge(ui, t, Tone::Neutral);
            }
        });
    });
    if let Some(code) = delete_journal {
        if d.journal_usage(&code) > 0 || d.journaux.len() <= 1 {
            app.toast("Ce journal est utilisé ou c'est le dernier : désactivez-le plutôt.", Tone::Gold);
        } else {
            d.journaux.retain(|j| j.code != code);
            d.audit("suppression_journal", &code, "Journal inutilisé supprimé.");
            *save_now = true;
            app.toast("Journal supprimé (aucune écriture concernée).", Tone::Green);
        }
    }
}

fn plan_tab(app: &mut App, ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool) {
    let usage: BTreeMap<String, usize> = d
        .comptes
        .iter()
        .map(|c| (c.num.clone(), d.compte_usage(&c.num)))
        .collect();
    let mut referenced: Vec<String> = Vec::new();
    for t in &d.tiers {
        referenced.push(t.compte.clone());
        referenced.push(t.compte_charge.clone());
    }
    for j in &d.journaux {
        referenced.push(j.compte_contrepartie.clone());
    }
    for b in &d.banques {
        referenced.push(b.compte.clone());
    }
    referenced.retain(|x| !x.is_empty());
    let mut delete_account: Option<String> = None;
    let mut export_plan = false;
    ui::card(ui, "plan_cfg", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Plan comptable personnalisable");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &d.plan_version, Tone::Neutral);
                egui::ComboBox::from_id_salt("plan_class_filter")
                    .selected_text(if app.reglages.plan_class.is_empty() { "Toutes classes".to_string() } else { format!("Classe {}", app.reglages.plan_class) })
                    .width(125.0)
                    .show_ui(ui, |ui| {
                        if ui.selectable_label(app.reglages.plan_class.is_empty(), "Toutes classes").clicked() {
                            app.reglages.plan_class.clear();
                        }
                        for c in 1..=9 {
                            let s = c.to_string();
                            if ui.selectable_label(app.reglages.plan_class == s, format!("Classe {c}")).clicked() {
                                app.reglages.plan_class = s;
                            }
                        }
                    });
                ui.add_sized([190.0, 26.0], egui::TextEdit::singleline(&mut app.reglages.search).hint_text("Compte ou libellé…"));
            });
        });
        small(ui, "Chaque dossier a son propre plan. Vous pouvez ajouter un compte, changer son libellé, ses indicateurs (collectif, lettrable, analytique) et le désactiver. La suppression n'est proposée que pour un compte sans aucune ligne.");
        ui.horizontal(|ui| {
            ui.label(RichText::new("Version du plan").size(9.6).color(MUTED));
            if ui.add(egui::TextEdit::singleline(&mut d.plan_version).desired_width(150.0)).changed() {
                *save_now = true;
            }
            ui.checkbox(&mut app.reglages.plan_show_inactive, RichText::new("Afficher les comptes inactifs").size(10.2));
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                if ui::text_button(ui, "Exporter le plan (CSV)").clicked() {
                    export_plan = true;
                }
                let inactive = d.comptes.iter().filter(|c| !c.actif).count();
                badge(ui, &format!("{} comptes · {inactive} inactif(s)", d.comptes.len()), Tone::Neutral);
            });
        });
        ui.add_space(4.0);
        let q = app.reglages.search.to_lowercase();
        let class = app.reglages.plan_class.clone();
        egui::ScrollArea::vertical().id_salt(("scroll",1)).auto_shrink([false, false]).max_height(430.0).show(ui, |ui| {
            egui::Grid::new("plan_grid").num_columns(8).striped(true).spacing([10.0, 4.0]).show(ui, |ui| {
                for h in ["Compte", "Libellé", "Cl.", "Collectif", "Lettrable", "Analytique", "Actif", "Utilisation"] {
                    ui.label(RichText::new(h).size(8.6).color(MUTED).strong());
                }
                ui.end_row();
                for c in d.comptes.iter_mut() {
                    if !q.is_empty() && !c.num.contains(&q) && !c.libelle.to_lowercase().contains(&q) {
                        continue;
                    }
                    if !class.is_empty() && c.classe.to_string() != class {
                        continue;
                    }
                    if !app.reglages.plan_show_inactive && !c.actif {
                        continue;
                    }
                    ui.label(RichText::new(&c.num).size(9.2).strong().color(ACCENT_DARK));
                    if ui
                        .add_sized([300.0, 24.0], egui::TextEdit::singleline(&mut c.libelle))
                        .changed()
                    {
                        *save_now = true;
                    }
                    ui.label(RichText::new(format!("{}", c.classe)).size(9.2).color(MUTED));
                    for flag in [&mut c.collectif, &mut c.lettrable, &mut c.analytique, &mut c.actif] {
                        if ui.checkbox(flag, "").changed() {
                            *save_now = true;
                        }
                    }
                    let n = usage.get(&c.num).copied().unwrap_or(0);
                    let linked = referenced.iter().any(|x| x == &c.num);
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{n} ligne(s)")).size(8.5).color(if n > 0 { MUTED } else { FAINT }));
                        if linked {
                            ui.label(RichText::new("· référencé").size(8.0).color(GOLD));
                        }
                        if n == 0 && !linked {
                            if ui.add(egui::Button::new(RichText::new("Suppr.").size(8.3).color(RED)).frame(false)).clicked() {
                                delete_account = Some(c.num.clone());
                            }
                        }
                    });
                    ui.end_row();
                }
            });
        });
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_account_num).hint_text("Numéro").desired_width(74.0));
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_account_lib).hint_text("Libellé du compte").desired_width(300.0));
            if ui::ghost_button(ui, "Ajouter un compte").clicked() {
                let num = app.reglages.new_account_num.trim().to_ascii_uppercase();
                let check = ebp_check_general_account_number(&num);
                if let Some(err) = check.errors.first() {
                    app.toast(err, Tone::Red);
                } else if d.comptes.iter().any(|c| c.num == num) {
                    app.toast("Ce numéro de compte existe déjà dans le plan de comptes.", Tone::Red);
                } else {
                    let classe = num.chars().next().and_then(|c| c.to_digit(10)).unwrap_or(0) as u8;
                    d.comptes.push(Compte {
                        num: num.clone(),
                        libelle: if app.reglages.new_account_lib.trim().is_empty() { format!("Compte {num}") } else { app.reglages.new_account_lib.trim().to_string() },
                        classe,
                        collectif: num.starts_with("401") || num.starts_with("411"),
                        lettrable: num.starts_with("401") || num.starts_with("411"),
                        analytique: classe == 6 || classe == 7,
                        actif: true,
                        plan_version: d.plan_version.clone(),
                    });
                    d.audit("creation_compte", &num, "Compte ajouté au plan personnalisé du dossier.");
                    app.reglages.new_account_num.clear();
                    app.reglages.new_account_lib.clear();
                    *save_now = true;
                    match check.warnings.first() {
                        Some(w) => app.toast(format!("Compte ajouté. {w}"), Tone::Gold),
                        None => app.toast("Compte ajouté au plan du dossier.", Tone::Green),
                    }
                }
            }
            if ui::text_button(ui, "Réactiver tous les comptes").clicked() {
                for c in d.comptes.iter_mut() {
                    if !c.actif {
                        c.actif = true;
                    }
                }
                *save_now = true;
                app.toast("Tous les comptes du dossier sont actifs.", Tone::Accent);
            }
        });
        let history: Vec<&AuditEvent> = d.audit.iter().filter(|a| a.action.contains("compte") || a.action.contains("plan")).rev().take(4).collect();
        if !history.is_empty() {
            ui.add_space(4.0);
            small(ui, "Historique du plan");
            for a in history {
                ui.label(RichText::new(format!("{} · {} · {}", &a.date[..16.min(a.date.len())], a.action, a.cible)).size(8.6).color(MUTED));
            }
        }
    });
    if let Some(num) = delete_account {
        if d.compte_usage(&num) > 0 || referenced.iter().any(|x| *x == num) {
            app.toast("Ce compte est utilisé par une ligne, un tiers, un journal ou une banque : désactivez-le plutôt.", Tone::Gold);
        } else {
            d.comptes.retain(|c| c.num != num);
            d.audit("suppression_compte", &num, "Compte inutilisé supprimé du plan personnalisé.");
            *save_now = true;
            app.toast("Compte supprimé (aucune ligne concernée).", Tone::Green);
        }
    }
    if export_plan {
        let mut csv = String::from("Numero;Libelle;Classe;Collectif;Lettrable;Analytique;Actif;Version\n");
        for c in &d.comptes {
            csv.push_str(&format!(
                "{};{};{};{};{};{};{};{}\n",
                c.num,
                csv_escape(&c.libelle, ';'),
                c.classe,
                if c.collectif { "oui" } else { "non" },
                if c.lettrable { "oui" } else { "non" },
                if c.analytique { "oui" } else { "non" },
                if c.actif { "oui" } else { "non" },
                csv_escape(&c.plan_version, ';')
            ));
        }
        app.export_text("plan_comptable.csv", &csv);
    }
}

fn tva_tab(app: &mut App, ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool, open_url: &mut Option<&'static str>) {
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "tva_cfg", |ui| {
            h2(ui, "Paramètres de TVA");
            small(ui, "Les seuils, taux et échéances ne sont pas figés dans l'interface. Le jeu de règles est versionné et daté.");
            egui::Grid::new("tva_cfg_grid").num_columns(2).spacing([12.0, 7.0]).show(ui, |ui| {
                ui.label(RichText::new("Régime").size(10.4).color(MUTED));
                egui::ComboBox::from_id_salt("tva_cfg_regime").selected_text(d.regime_tva.label()).width(280.0).show_ui(ui, |ui| {
                    for r in [RegimeTva::Encaissement, RegimeTva::Debits, RegimeTva::Franchise, RegimeTva::Exonere] {
                        if ui.selectable_label(d.regime_tva == r, r.label()).clicked() {
                            d.regime_tva = r;
                            *save_now = true;
                        }
                    }
                });
                ui.end_row();
                ui.label(RichText::new("Périodicité").size(10.4).color(MUTED));
                egui::ComboBox::from_id_salt("tva_cfg_period").selected_text(d.periodicite.label()).width(200.0).show_ui(ui, |ui| {
                    for p in [Periodicite::Mensuelle, Periodicite::Trimestrielle, Periodicite::Annuelle] {
                        if ui.selectable_label(d.periodicite == p, p.label()).clicked() {
                            d.periodicite = p;
                            *save_now = true;
                        }
                    }
                });
                ui.end_row();
                ui.label(RichText::new("Jeu de règles").size(10.4).color(MUTED));
                ui.add(egui::TextEdit::singleline(&mut d.tva_regles_version).desired_width(160.0));
                ui.end_row();
            });
            ui.add_space(5.0);
            egui::Frame::new().fill(GOLD_SOFT).corner_radius(egui::CornerRadius::same(6)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                ui.label(RichText::new("À valider avec votre conseil : territorialité, autoliquidation BTP, exigibilité par nature, franchise et exonérations. Un cas non couvert bloque la mention « déclarable ».").size(9.5).color(Color32::from_rgb(124, 89, 30)));
            });
            ui.add_space(5.0);
            ui.label(RichText::new("Taux disponibles : 20 % · 10 % · 5,5 % · 2,1 % · 0 %. Les taux sont stockés en points de base et calculés au centime, jamais en flottant.").size(9.4).color(MUTED));
            ui.add_space(5.0);
            if ui::text_button(ui, "Ouvrir la fiche DGFiP « déclarer et payer la TVA »").clicked() {
                *open_url = Some("https://www.impots.gouv.fr/sites/default/files/media/3_Documentation/fiches_focus/declarer_payer_tva.pdf");
            }
        });
        ui::card(&mut cols[1], "tva_2027", |ui| {
            h2(ui, "Millésime et transition 2027");
            small(ui, "Règles officielles DGFiP, page publiée le 22/09/2026 et modifiée le 23/09/2026. Elles sont affichées comme référence datée : Compta Plus ne déduit jamais votre régime ni votre périodicité de votre SIRET.");
            ui.add_space(5.0);
            for t in [
                "Au 1er janvier 2027, le régime simplifié de droit commun est remplacé par le réel normal ; les déclarations se font en CA3 (n° 3310-CA3).",
                "CA3 trimestrielle si le CA majoré des acquisitions taxables ne dépasse pas 1 000 000 € sur l'année précédente et 1 100 000 € sur l'année en cours ; sinon mensuelle. En cas de dépassement : mensuelle dès le mois du dépassement, avec les opérations du trimestre civil en cours.",
                "Première CA3 : janvier ou 1er trimestre 2027 pour un exercice civil ; premier mois ou trimestre suivant la clôture du dernier exercice au RSI pour un exercice décalé.",
                "Dernière CA12 / CA12E : au plus tard le 4 mai 2027 pour un exercice clos au 31/12/2026, ou dans les 3 mois de la clôture pour un exercice clos entre janvier et novembre 2027.",
                "Acompte de juillet 2027 : dû seulement pour une clôture entre juillet et novembre 2027, si la TVA exigible de l'exercice précédent dépasse 1 000 €. Acompte de décembre 2027 : aucun.",
                "Le régime simplifié agricole (RSA) n'est pas concerné : une seule déclaration annuelle et des acomptes trimestriels restent possibles selon les seuils propres.",
                "Compta Plus prépare un brouillon de contrôle ; aucun format de travail n'est présenté comme télétransmissible. La télétransmission EDI-TVA viendra après, via un partenaire EDI contractualisé.",
            ] {
                ui.label(RichText::new(format!("• {t}")).size(9.6).color(MUTED));
                ui.add_space(2.0);
            }
            ui.add_space(5.0);
            if ui::text_button(ui, "Ouvrir l'actualité DGFiP (fin du régime simplifié)").clicked() {
                *open_url = Some("https://www.impots.gouv.fr/actualite/le-regime-simplifie-dimposition-la-tva-est-supprime-compter-du-1er-janvier-2027");
            }
            ui.add_space(5.0);
            ui::key_value(ui, "Règles actives", &d.tva_regles_version);
            ui::key_value(ui, "Assujetti", if d.regime_tva.assujetti() { "Oui" } else { "Non" });
            if periodicite_annuelle_incompatible_2027(d.periodicite, d.current_exercice().fin) {
                ui.add_space(4.0);
                ui.label(RichText::new("Périodicité annuelle après 2026 : incompatible avec le réel normal de droit commun. Choisissez mensuelle ou trimestrielle après confirmation de votre situation (le RSA agricole reste à part).").size(9.3).color(Color32::from_rgb(124, 89, 30)));
            }
        });
    });
}

fn analytique_tab(app: &mut App, ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool) {
    let section_count: BTreeMap<String, usize> = d
        .axes
        .iter()
        .map(|a| (a.id.clone(), d.sections.iter().filter(|s| s.axe == a.id).count()))
        .collect();
    let project_links: BTreeMap<String, usize> = d
        .projets
        .iter()
        .map(|p| (p.code.clone(), d.sections.iter().filter(|s| s.projet == p.code).count()))
        .collect();
    let section_usage: BTreeMap<(String, String), usize> = d
        .sections
        .iter()
        .map(|s| ((s.axe.clone(), s.id.clone()), d.section_usage(&s.axe, &s.id)))
        .collect();
    let projects: Vec<(String, String)> = d.projets.iter().map(|p| (p.code.clone(), p.nom.clone())).collect();
    let mut delete_axis: Option<String> = None;
    let mut delete_section: Option<(String, String)> = None;
    let mut delete_project: Option<String> = None;
    let mut delete_model: Option<String> = None;
    let mut plan_browse = false;
    let mut plan_analyze = false;
    let mut plan_apply = false;
    let mut plan_template = false;

    ui::card(ui, "axes", |ui| {
        ui.horizontal(|ui| {
            h2(ui, "Analytique & Projet Plus");
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, &format!("{} axe(s) · {} section(s)", d.axes.len(), d.sections.len()), Tone::Accent);
                badge(ui, &format!("{} projet(s)", d.projets.len()), Tone::Blue);
            });
        });
        small(ui, "Un axe est une dimension indépendante (activité, projet, financeur, site). Une section est une valeur de cet axe. Une section peut être rattachée à un projet de la suite Projet Plus : la ventilation analytique alimente alors le suivi de projet, sans double comptage.");
        ui.add_space(4.0);
    });
    ui.add_space(8.0);
    ui::card(ui, "import_plan_analytique", |ui| {
        h3(ui, "Importer un plan analytique existant");
        small(ui, plan_analytique::help_text());
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            let avail = (ui.available_width() - 360.0).max(260.0);
            ui.add(
                egui::TextEdit::singleline(&mut app.reglages.plan_analytique_path)
                    .hint_text("Fichier CSV du plan analytique…")
                    .desired_width(avail),
            );
            if ui::ghost_button(ui, "Parcourir…").clicked() {
                plan_browse = true;
            }
            if ui::ghost_button(ui, "Analyser").clicked() {
                plan_analyze = true;
            }
            if ui::text_button(ui, "Modèle CSV").clicked() {
                plan_template = true;
            }
        });
        if let Some(plan) = &app.reglages.plan_analytique_preview {
            ui.add_space(6.0);
            ui.horizontal_wrapped(|ui| {
                badge(ui, &plan.source, Tone::Blue);
                badge(ui, &format!("{} à créer", plan.sections_nouvelles()), Tone::Green);
                badge(ui, &format!("{} déjà présente(s)", plan.deja_presentes()), Tone::Neutral);
                if plan.axes_nouveaux() > 0 {
                    badge(ui, &format!("{} axe(s) à créer", plan.axes_nouveaux()), Tone::Accent);
                }
                if plan.conflits() > 0 {
                    badge(ui, &format!("{} conflit(s)", plan.conflits()), Tone::Red);
                }
            });
            if !plan.errors.is_empty() {
                ui.add_space(3.0);
                for e in plan.errors.iter().take(8) {
                    ui.label(RichText::new(format!("• {e}")).size(9.2).color(RED));
                }
                if plan.errors.len() > 8 {
                    ui.label(RichText::new(format!("… et {} autre(s) anomalie(s).", plan.errors.len() - 8)).size(9.0).color(RED));
                }
            }
            if !plan.warnings.is_empty() {
                ui.add_space(3.0);
                for w in plan.warnings.iter().take(4) {
                    ui.label(RichText::new(format!("• {w}")).size(9.0).color(GOLD));
                }
            }
            if !plan.rows.is_empty() {
                ui.add_space(4.0);
                egui::Grid::new("plan_analytique_apercu").num_columns(6).striped(true).spacing([10.0, 4.0]).show(ui, |ui| {
                    for h in ["Ligne", "Axe", "Section", "Libellé", "Projet", "État"] {
                        ui.label(RichText::new(h).size(8.8).color(MUTED).strong());
                    }
                    ui.end_row();
                    for r in plan.rows.iter().take(10) {
                        ui.label(RichText::new(format!("{}", r.ligne)).size(8.8).color(FAINT));
                        ui.label(RichText::new(format!("{} · {}", r.axe, r.libelle_axe)).size(9.0).color(ACCENT_DARK));
                        ui.label(RichText::new(&r.section).size(9.0).color(ACCENT_DARK));
                        ui.label(RichText::new(&r.libelle).size(9.0).color(INK));
                        ui.label(RichText::new(if r.projet.is_empty() { "—".into() } else { r.projet.clone() }).size(9.0).color(MUTED));
                        let (tone, color) = match r.etat {
                            plan_analytique::EtatLigne::Nouvelle => (Tone::Green, GREEN),
                            plan_analytique::EtatLigne::DejaPresente => (Tone::Neutral, MUTED),
                            plan_analytique::EtatLigne::Conflit => (Tone::Red, RED),
                            plan_analytique::EtatLigne::Invalide => (Tone::Red, RED),
                        };
                        let _ = tone;
                        ui.label(RichText::new(r.etat.label()).size(8.9).color(color));
                        ui.end_row();
                    }
                });
                if plan.rows.len() > 10 {
                    small(ui, &format!("… {} autre(s) ligne(s) dans le fichier.", plan.rows.len() - 10));
                }
            }
            ui.add_space(5.0);
            if plan.is_already_complete() {
                ui.label(RichText::new("Rien à importer : toutes les sections du fichier sont déjà présentes à l'identique. Aucun doublon ne sera créé.").size(9.4).color(GREEN));
            } else if plan.is_applicable() {
                ui.horizontal(|ui| {
                    if primary_button(ui, &format!("Importer {} section(s)", plan.sections_nouvelles())).clicked() {
                        plan_apply = true;
                    }
                    small(ui, "L'import ajoute les axes et sections manquants, sans modifier une ligne existante.");
                });
            } else if plan.conflits() == 0 && plan.errors.is_empty() {
                ui.label(RichText::new("Aucune section nouvelle dans ce fichier.").size(9.4).color(GOLD));
            } else {
                ui.label(RichText::new("Import bloqué tant que les anomalies ne sont pas corrigées : rien n'a été modifié.").size(9.4).color(RED));
            }
        }
    });
    if plan_browse {
        app.open_document_picker(FilePickTarget::PlanAnalytique);
    }
    if plan_template {
        app.export_text("modele_plan_analytique.csv", &plan_analytique::sample_csv());
    }
    if plan_analyze {
        let raw = app.reglages.plan_analytique_path.trim().trim_matches('"').to_string();
        if raw.is_empty() {
            app.toast("Indiquez le fichier CSV du plan analytique.", Tone::Gold);
        } else {
            let path = crate::file_picker::expand_user_path(&raw);
            let name = path
                .file_name()
                .map(|x| x.to_string_lossy().to_string())
                .unwrap_or_else(|| "plan.csv".into());
            match crate::platform_fs::read(&path) {
                Ok(bytes) => {
                    let plan = plan_analytique::preview_bytes(&bytes, &name, &d);
                    let detail = if !plan.errors.is_empty() {
                        format!("{} anomalie(s) à corriger ; aucun import possible.", plan.errors.len())
                    } else {
                        format!("{} section(s) à créer, {} déjà présente(s).", plan.sections_nouvelles(), plan.deja_presentes())
                    };
                    app.reglages.plan_analytique_preview = Some(plan);
                    app.toast(format!("Plan analytique analysé : {detail}"), Tone::Accent);
                }
                Err(e) => app.toast(format!("Fichier illisible : {e}"), Tone::Red),
            }
        }
    }
    if plan_apply {
        if let Some(plan) = app.reglages.plan_analytique_preview.clone() {
            match plan_analytique::apply_plan_analytique(&plan, &mut *d) {
                Ok((axes, sections)) => {
                    *save_now = true;
                    app.toast(
                        &format!("Plan analytique importé : {axes} axe(s) et {sections} section(s) ajoutés ; aucun doublon."),
                        Tone::Green,
                    );
                    if let Ok(bytes) = crate::platform_fs::read(crate::file_picker::expand_user_path(&app.reglages.plan_analytique_path.trim().trim_matches('"'))) {
                        app.reglages.plan_analytique_preview =
                            Some(plan_analytique::preview_bytes(&bytes, &plan.source, &d));
                    }
                }
                Err(e) => app.toast(e, Tone::Red),
            }
        }
    }
    ui.add_space(8.0);
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "axes_cfg", |ui| {
            h3(ui, "Axes analytiques");
            for a in d.axes.iter_mut() {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&a.id).size(9.8).strong().color(ACCENT_DARK));
                    ui.add(egui::TextEdit::singleline(&mut a.libelle).desired_width(180.0));
                    if ui.checkbox(&mut a.obligatoire, RichText::new("Obligatoire").size(9.6)).changed() {
                        *save_now = true;
                    }
                    ui.label(RichText::new("Comptes").size(9.0).color(MUTED));
                    let mut txt = a.comptes.join(", ");
                    if ui.add(egui::TextEdit::singleline(&mut txt).desired_width(110.0)).changed() {
                        a.comptes = txt.split(',').map(|x| x.trim().to_string()).filter(|x| !x.is_empty()).collect();
                        *save_now = true;
                    }
                });
                ui.horizontal(|ui| {
                    let n = section_count.get(&a.id).copied().unwrap_or(0);
                    ui.label(RichText::new(format!("{n} section(s)")).size(8.8).color(FAINT));
                    if n == 0 {
                        if ui.add(egui::Button::new(RichText::new("Supprimer l'axe").size(8.5).color(RED)).frame(false)).clicked() {
                            delete_axis = Some(a.id.clone());
                        }
                    } else {
                        ui.label(RichText::new("Utilisé : désactivez ou videz d'abord ses sections.").size(8.5).color(FAINT));
                    }
                });
                ui.add_space(2.0);
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_axis_id).hint_text("id (ex. site)").desired_width(110.0));
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_axis_lib).hint_text("Libellé de l'axe").desired_width(200.0));
                if ui::ghost_button(ui, "Ajouter l'axe").clicked() {
                    let id = app.reglages.new_axis_id.trim().to_lowercase();
                    if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') {
                        app.toast("Identifiant d'axe vide ou invalide.", Tone::Red);
                    } else if d.axes.iter().any(|a| a.id == id) {
                        app.toast("Cet axe existe déjà.", Tone::Red);
                    } else {
                        d.axes.push(Axe { id: id.clone(), libelle: app.reglages.new_axis_lib.trim().to_string(), obligatoire: false, comptes: vec!["6".into(), "7".into()] });
                        d.audit("creation_axe", &id, "Axe analytique ajouté.");
                        app.reglages.new_axis_id.clear();
                        app.reglages.new_axis_lib.clear();
                        *save_now = true;
                    }
                }
            });
        });
        ui::card(&mut cols[1], "projets_cfg", |ui| {
            h3(ui, "Projets Plus");
            small(ui, "Le référentiel de projets est local au dossier. Chaque section peut pointer vers un projet ; le rapport analytique affiche alors le code projet, sans dépendre d'un connecteur réseau.");
            for p in d.projets.iter_mut() {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&p.code).size(9.6).strong().color(ACCENT_DARK));
                    ui.add(egui::TextEdit::singleline(&mut p.nom).desired_width(230.0));
                    egui::ComboBox::from_id_salt(format!("projet_statut_{}", p.code))
                        .selected_text(if p.statut == "clos" { "Clos" } else { "Actif" })
                        .width(78.0)
                        .show_ui(ui, |ui| {
                            for st in ["actif", "clos"] {
                                if ui.selectable_label(p.statut == st, if st == "actif" { "Actif" } else { "Clos" }).clicked() {
                                    p.statut = st.into();
                                    *save_now = true;
                                }
                            }
                        });
                    let n = project_links.get(&p.code).copied().unwrap_or(0);
                    ui.label(RichText::new(format!("{n} section(s)")).size(8.6).color(FAINT));
                    if n == 0 {
                        if ui.add(egui::Button::new(RichText::new("Suppr.").size(8.3).color(RED)).frame(false)).clicked() {
                            delete_project = Some(p.code.clone());
                        }
                    }
                });
            }
            if d.projets.is_empty() {
                ui.label(RichText::new("Aucun projet : créez-en un ci-dessous, puis rattachez une section.").size(9.2).color(GOLD));
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_project_code).hint_text("PRJ-2025-001").desired_width(120.0));
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_project_nom).hint_text("Nom du projet").desired_width(230.0));
                if ui::ghost_button(ui, "Ajouter").clicked() {
                    let code = app.reglages.new_project_code.trim().to_uppercase();
                    if code.is_empty() || d.projets.iter().any(|p| p.code == code) {
                        app.toast("Code projet vide ou déjà utilisé.", Tone::Red);
                    } else {
                        d.projets.push(Projet { code: code.clone(), nom: app.reglages.new_project_nom.trim().to_string(), statut: "actif".into() });
                        d.audit("creation_projet", &code, "Projet Projet Plus ajouté au dossier.");
                        app.reglages.new_project_code.clear();
                        app.reglages.new_project_nom.clear();
                        *save_now = true;
                    }
                }
            });
        });
    });
    ui.add_space(8.0);
    ui::card(ui, "sections_cfg", |ui| {
        h3(ui, "Sections et rattachement aux projets");
        for a in d.axes.iter() {
            let mut has = false;
            for s in d.sections.iter_mut().filter(|s| s.axe == a.id) {
                has = true;
                ui.horizontal(|ui| {
                    ui.add_sized(
                        [110.0, 22.0],
                        egui::Label::new(RichText::new(&s.id).size(9.4).color(ACCENT_DARK)),
                    );
                    ui.add(egui::TextEdit::singleline(&mut s.libelle).desired_width(230.0));
                    let project_label = if s.projet.is_empty() {
                        "Aucun projet".to_string()
                    } else {
                        projects
                            .iter()
                            .find(|(c, _)| *c == s.projet)
                            .map(|(c, n)| format!("{c} — {n}"))
                            .unwrap_or_else(|| s.projet.clone())
                    };
                    egui::ComboBox::from_id_salt(format!("section_projet_{}_{}", s.axe, s.id))
                        .selected_text(RichText::new(project_label).size(9.2))
                        .width(220.0)
                        .show_ui(ui, |ui| {
                            if ui.selectable_label(s.projet.is_empty(), "Aucun projet").clicked() {
                                s.projet.clear();
                                *save_now = true;
                            }
                            for (code, nom) in &projects {
                                if ui.selectable_label(s.projet == *code, format!("{code} — {nom}")).clicked() {
                                    s.projet = code.clone();
                                    *save_now = true;
                                }
                            }
                        });
                    if ui.checkbox(&mut s.actif, RichText::new("Active").size(9.2)).changed() {
                        *save_now = true;
                    }
                    let n = section_usage.get(&(s.axe.clone(), s.id.clone())).copied().unwrap_or(0);
                    ui.label(RichText::new(format!("{n} ligne(s)")).size(8.5).color(FAINT));
                    if n == 0 {
                        if ui.add(egui::Button::new(RichText::new("Suppr.").size(8.3).color(RED)).frame(false)).clicked() {
                            delete_section = Some((s.axe.clone(), s.id.clone()));
                        }
                    }
                });
            }
            if !has {
                ui.label(RichText::new(format!("{} : aucune section.", a.libelle)).size(9.0).color(FAINT));
            }
            ui.add_space(2.0);
        }
        ui.add_space(5.0);
        ui.horizontal(|ui| {
            let axes: Vec<String> = d.axes.iter().map(|a| a.id.clone()).collect();
            if !axes.is_empty() && app.reglages.new_section_axe.is_empty() {
                app.reglages.new_section_axe = axes[0].clone();
            }
            egui::ComboBox::from_id_salt("section_axe").selected_text(if app.reglages.new_section_axe.is_empty() { "Axe".into() } else { app.reglages.new_section_axe.clone() }).width(110.0).show_ui(ui, |ui| {
                for a in &axes {
                    if ui.selectable_label(app.reglages.new_section_axe == *a, a).clicked() {
                        app.reglages.new_section_axe = a.clone();
                    }
                }
            });
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_section_id).hint_text("id section").desired_width(100.0));
            ui.add(egui::TextEdit::singleline(&mut app.reglages.new_section_lib).hint_text("Libellé").desired_width(190.0));
            egui::ComboBox::from_id_salt("new_section_projet")
                .selected_text(if app.reglages.new_section_projet.is_empty() { "Projet Plus (facultatif)".into() } else { app.reglages.new_section_projet.clone() })
                .width(190.0)
                .show_ui(ui, |ui| {
                    if ui.selectable_label(app.reglages.new_section_projet.is_empty(), "Aucun projet").clicked() {
                        app.reglages.new_section_projet.clear();
                    }
                    for (code, nom) in &projects {
                        if ui.selectable_label(app.reglages.new_section_projet == *code, format!("{code} — {nom}")).clicked() {
                            app.reglages.new_section_projet = code.clone();
                        }
                    }
                });
            if ui::ghost_button(ui, "Ajouter la section").clicked() {
                let id = app.reglages.new_section_id.trim().to_lowercase();
                if id.is_empty() || d.sections.iter().any(|s| s.axe == app.reglages.new_section_axe && s.id == id) {
                    app.toast("Section vide ou déjà présente sur cet axe.", Tone::Red);
                } else if d.axes.iter().all(|a| a.id != app.reglages.new_section_axe) {
                    app.toast("Choisissez d'abord un axe.", Tone::Red);
                } else {
                    d.sections.push(Section {
                        axe: app.reglages.new_section_axe.clone(),
                        id: id.clone(),
                        libelle: if app.reglages.new_section_lib.trim().is_empty() { id.clone() } else { app.reglages.new_section_lib.trim().to_string() },
                        projet: app.reglages.new_section_projet.clone(),
                        actif: true,
                    });
                    d.audit("creation_section", &id, "Section analytique ajoutée, projet Projet Plus facultatif.");
                    app.reglages.new_section_id.clear();
                    app.reglages.new_section_lib.clear();
                    app.reglages.new_section_projet.clear();
                    *save_now = true;
                }
            }
        });
        ui.add_space(4.0);
        ui.label(RichText::new("Le montant d'une ventilation est contrôlé par axe obligatoire : la somme doit égaler le montant de la ligne. Une même ligne peut être répartie sur plusieurs sections du même axe.").size(9.2).color(MUTED));
    });
    ui.add_space(8.0);
    let axis_labels: BTreeMap<String, String> =
        d.axes.iter().map(|a| (a.id.clone(), a.libelle.clone())).collect();
    let section_labels: BTreeMap<(String, String), String> = d
        .sections
        .iter()
        .map(|s| ((s.axe.clone(), s.id.clone()), s.libelle.clone()))
        .collect();
    ui::card(ui, "modeles_ventilation", |ui| {
        h3(ui, "Modèles de ventilation réutilisables");
        small(ui, "Un modèle répartit le montant d'une ligne entre plusieurs sections d'un même axe, selon des parts (60 / 40, 1 / 1 / 1…). La répartition au centime est exacte : la somme des parts égale toujours la ligne. Il reste propre au dossier et ne s'applique que sur demande, depuis le bouton AX de la saisie.");
        if d.modeles_analytique.is_empty() {
            ui.label(RichText::new("Aucun modèle : composez-en un ci-dessous, ou utilisez le modèle livré avec le dossier association.").size(9.2).color(GOLD));
        }
        for m in d.modeles_analytique.iter_mut() {
            ui.horizontal(|ui| {
                ui.label(RichText::new(&m.id).size(9.2).strong().color(ACCENT_DARK));
                if ui
                    .add(egui::TextEdit::singleline(&mut m.nom).desired_width(250.0).hint_text("Nom du modèle"))
                    .changed()
                {
                    *save_now = true;
                }
                let ax = axis_labels
                    .get(&m.axe)
                    .map(|x| x.as_str())
                    .unwrap_or(m.axe.as_str());
                badge(ui, &format!("Axe {ax}"), Tone::Accent);
                ui.label(RichText::new(format!("{} part(s) · total {}", m.parts.len(), m.total_poids())).size(8.8).color(MUTED));
                if ui.add(egui::Button::new(RichText::new("Suppr.").size(8.4).color(RED)).frame(false)).clicked() {
                    delete_model = Some(m.id.clone());
                }
            });
            for part in m.parts.iter_mut() {
                ui.horizontal(|ui| {
                    ui.add_space(18.0);
                    let lib = section_labels
                        .get(&(m.axe.clone(), part.section.clone()))
                        .map(|x| x.as_str())
                        .unwrap_or(part.section.as_str());
                    ui.add_sized([190.0, 20.0], egui::Label::new(RichText::new(lib).size(9.2)));
                    ui.label(RichText::new("part").size(8.6).color(MUTED));
                    if ui.add(egui::DragValue::new(&mut part.poids).range(0..=1000).speed(1)).changed() {
                        *save_now = true;
                    }
                });
            }
            ui.add_space(3.0);
        }
        ui.add_space(4.0);
        ui.separator();
        let axes: Vec<(String, String)> =
            d.axes.iter().map(|a| (a.id.clone(), a.libelle.clone())).collect();
        if !axes.is_empty() {
            if app.reglages.new_model_axe.is_empty() {
                app.reglages.new_model_axe = axes[0].0.clone();
            }
            let mut axis_changed = false;
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_model_nom).hint_text("Nom du nouveau modèle").desired_width(240.0));
                egui::ComboBox::from_id_salt("new_model_axe")
                    .selected_text(
                        axes.iter()
                            .find(|(id, _)| *id == app.reglages.new_model_axe)
                            .map(|(_, l)| l.as_str())
                            .unwrap_or("Axe"),
                    )
                    .width(180.0)
                    .show_ui(ui, |ui| {
                        for (id, lib) in &axes {
                            if ui.selectable_label(app.reglages.new_model_axe == *id, lib).clicked() {
                                app.reglages.new_model_axe = id.clone();
                                axis_changed = true;
                            }
                        }
                    });
                ui.label(RichText::new("Cochez les sections et réglez les parts.").size(8.8).color(MUTED));
            });
            if axis_changed || app.reglages.new_model_parts.is_empty() {
                app.reglages.new_model_parts = d
                    .sections
                    .iter()
                    .filter(|s| s.axe == app.reglages.new_model_axe && s.actif)
                    .map(|s| (s.id.clone(), 50, true))
                    .collect();
            }
            if app.reglages.new_model_parts.is_empty() {
                ui.label(RichText::new("Cet axe n'a aucune section active : ajoutez-en une dans la liste ci-dessus.").size(9.2).color(GOLD));
            }
            for (sid, poids, inc) in app.reglages.new_model_parts.iter_mut() {
                ui.horizontal(|ui| {
                    ui.checkbox(inc, "");
                    let lib = section_labels
                        .get(&(app.reglages.new_model_axe.clone(), sid.clone()))
                        .map(|x| x.as_str())
                        .unwrap_or(sid.as_str());
                    ui.add_sized([190.0, 20.0], egui::Label::new(RichText::new(lib).size(9.2)));
                    ui.label(RichText::new("part").size(8.6).color(MUTED));
                    ui.add(egui::DragValue::new(poids).range(0..=1000).speed(1));
                });
            }
            ui.horizontal(|ui| {
                if ui::ghost_button(ui, "Créer le modèle").clicked() {
                    let nom = app.reglages.new_model_nom.trim().to_string();
                    let parts: Vec<PartModeleVentilation> = app
                        .reglages
                        .new_model_parts
                        .iter()
                        .filter(|(_, _, inc)| *inc)
                        .map(|(s, p, _)| PartModeleVentilation { section: s.clone(), poids: *p })
                        .collect();
                    let total: i64 = parts.iter().map(|p| p.poids.max(0)).sum();
                    if nom.is_empty() {
                        app.toast("Donnez un nom au modèle de ventilation.", Tone::Red);
                    } else if parts.len() < 2 {
                        app.toast("Un modèle de répartition doit cocher au moins deux sections.", Tone::Red);
                    } else if total <= 0 {
                        app.toast("Réglez au moins une part positive.", Tone::Red);
                    } else {
                        let axe = app.reglages.new_model_axe.clone();
                        let id = d.next_id("MV-");
                        d.modeles_analytique.push(ModeleVentilation {
                            id: id.clone(),
                            nom,
                            axe: axe.clone(),
                            parts,
                        });
                        d.audit(
                            "creation_modele_analytique",
                            &id,
                            &format!("Modèle de ventilation créé sur l'axe {axe}."),
                        );
                        app.reglages.new_model_nom.clear();
                        app.reglages.new_model_parts.clear();
                        *save_now = true;
                        app.toast("Modèle de ventilation créé.", Tone::Green);
                    }
                }
            });
        } else {
            ui.label(RichText::new("Créez d'abord un axe et ses sections pour composer un modèle.").size(9.2).color(MUTED));
        }
    });
    if let Some(id) = delete_model {
        d.modeles_analytique.retain(|m| m.id != id);
        d.audit(
            "suppression_modele_analytique",
            &id,
            "Modèle de ventilation supprimé ; les ventilations déjà saisies ne changent pas.",
        );
        *save_now = true;
    }
    if let Some(id) = delete_axis {
        if d.sections.iter().any(|s| s.axe == id) {
            app.toast("Cet axe a encore des sections : supprimez-les d'abord.", Tone::Gold);
        } else {
            d.axes.retain(|a| a.id != id);
            d.audit("suppression_axe", &id, "Axe analytique inutilisé supprimé.");
            *save_now = true;
        }
    }
    if let Some((axe, id)) = delete_section {
        if d.section_usage(&axe, &id) > 0 {
            app.toast("Cette section est utilisée : désactivez-la plutôt.", Tone::Gold);
        } else {
            d.sections.retain(|s| !(s.axe == axe && s.id == id));
            d.audit("suppression_section", &format!("{axe}/{id}"), "Section analytique inutilisée supprimée.");
            *save_now = true;
        }
    }
    if let Some(code) = delete_project {
        if d.sections.iter().any(|s| s.projet == code) {
            app.toast("Ce projet est rattaché à des sections : détachez-les d'abord.", Tone::Gold);
        } else {
            d.projets.retain(|p| p.code != code);
            d.audit("suppression_projet", &code, "Projet inutilisé supprimé du dossier.");
            *save_now = true;
        }
    }
}

fn acces_tab(app: &mut App, ui: &mut egui::Ui, d: &mut Dossier, save_now: &mut bool) {
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "users", |ui| {
            h2(ui, "Utilisateurs et rôles");
            small(ui, "Rôles : administrateur, saisie, validation, lecture/comptable. En V1 locale, le changement de rôle est une convention d'usage tracée, pas une authentification réseau.");
            let mut activate: Option<String> = None;
            for u in d.users.iter_mut() {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(&u.nom).size(10.6).color(INK));
                    egui::ComboBox::from_id_salt(format!("role-{}", u.id)).selected_text(u.role.label()).width(150.0).show_ui(ui, |ui| {
                        for r in [Role::Admin, Role::Saisie, Role::Validation, Role::Lecture] {
                            if ui.selectable_label(u.role == r, r.label()).clicked() {
                                u.role = r;
                                *save_now = true;
                            }
                        }
                    });
                    if u.nom == d.current_user {
                        badge(ui, "Actif", Tone::Green);
                    } else if ui::text_button(ui, "Activer").clicked() {
                        activate = Some(u.nom.clone());
                    }
                });
            }
            if let Some(nom) = activate {
                d.current_user = nom.clone();
                d.audit("connexion", &nom, "Utilisateur actif changé depuis les réglages.");
                *save_now = true;
            }
            ui.add_space(5.0);
            ui.horizontal(|ui| {
                ui.add(egui::TextEdit::singleline(&mut app.reglages.new_user_nom).hint_text("Nom").desired_width(160.0));
                egui::ComboBox::from_id_salt("new_user_role").selected_text(["Administrateur", "Saisie", "Validation", "Lecture / comptable"][app.reglages.new_user_role.min(3)]).width(170.0).show_ui(ui, |ui| {
                    for (i, l) in ["Administrateur", "Saisie", "Validation", "Lecture / comptable"].iter().enumerate() {
                        if ui.selectable_label(app.reglages.new_user_role == i, *l).clicked() {
                            app.reglages.new_user_role = i;
                        }
                    }
                });
                if ui::ghost_button(ui, "Ajouter").clicked() {
                    let nom = app.reglages.new_user_nom.trim().to_string();
                    if nom.is_empty() || d.users.iter().any(|u| u.nom == nom) {
                        app.toast("Nom vide ou déjà présent.", Tone::Red);
                    } else {
                        let role = [Role::Admin, Role::Saisie, Role::Validation, Role::Lecture][app.reglages.new_user_role.min(3)];
                        let id = d.next_id("U");
                        d.users.push(User { id, nom: nom.clone(), role });
                        d.audit("creation_utilisateur", &nom, role.label());
                        app.reglages.new_user_nom.clear();
                        *save_now = true;
                    }
                }
            });
        });
        ui::card(&mut cols[1], "access_limits", |ui| {
            h2(ui, "Cloisonnement et limites");
            for t in [
                "Chaque dossier a son propre identifiant technique et son propre répertoire de données ; aucun export ou recherche ne traverse les dossiers.",
                "Les actions sensibles (validation, extourne, lettrage, rapprochement, clôture, import, restauration) sont inscrites dans un journal d'audit chaîné par empreinte.",
                "Le dossier Éducation est marqué simulation : aucun dépôt, paiement ou envoi fiscal n'est possible.",
                "Limite V1 : pas de mot de passe local, pas de multi-utilisateur réseau, pas de base PostgreSQL. Ces éléments relèvent du lot 2.",
                "Aucun secret n'est stocké dans le code ni dans les journaux. Les connecteurs réels exigent un coffre système et une activation documentée.",
            ] {
                ui.label(RichText::new(format!("• {t}")).size(9.6).color(MUTED));
                ui.add_space(2.0);
            }
        });
    });
}

fn sauvegarde_tab(
    app: &mut App,
    ui: &mut egui::Ui,
    d: &Dossier,
    backups: &[crate::store::BackupInfo],
    root: &std::path::Path,
    backup_now: &mut bool,
    restore_now: &mut bool,
) {
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "backup", |ui| {
            h2(ui, "Sauvegarde et restauration");
            small(ui, "La sauvegarde copie les écritures, paramètres et pièces, puis se relit sur une destination neuve. Aucun effacement automatique de données comptables.");
            ui::key_value(ui, "Dossier de données", &root.to_string_lossy());
            ui::key_value(ui, "Exports", &app.store.exports_dir(&d.id).to_string_lossy());
            ui.add_space(5.0);
            if primary_button(ui, "Sauvegarder et vérifier maintenant").clicked() {
                *backup_now = true;
            }
            if !app.reglages.backup_report.is_empty() {
                egui::Frame::new().fill(ui::GREEN_SOFT).corner_radius(egui::CornerRadius::same(6)).inner_margin(egui::Margin::symmetric(10, 7)).show(ui, |ui| {
                    ui.label(RichText::new(&app.reglages.backup_report).size(9.4).color(ui::GREEN));
                });
            }
            ui.add_space(5.0);
            ui.label(RichText::new("Chiffrement de la sauvegarde").size(10.0).color(MUTED));
            ui.label(RichText::new("Non activé en V1 : la copie locale est en clair, protégée par les droits du système de fichiers. Le chiffrement configurable reste une limite à traiter avant un usage hors poste de confiance.").size(9.2).color(ui::GOLD));
            ui.add_space(5.0);
            ui.label(RichText::new("Restaurer une sauvegarde").size(10.2).strong());
            ui.add(egui::TextEdit::singleline(&mut app.reglages.restore_path).hint_text("Chemin du dossier de sauvegarde").desired_width(f32::INFINITY));
            ui.add(egui::TextEdit::singleline(&mut app.reglages.restore_name).hint_text("Nom du nouveau dossier (jamais d'écrasement)").desired_width(f32::INFINITY));
            if ui::ghost_button(ui, "Restaurer dans un nouveau dossier").clicked() {
                *restore_now = true;
            }
            if !app.reglages.restore_report.is_empty() {
                ui.label(RichText::new(&app.reglages.restore_report).size(9.3).color(ui::INK));
            }
        });
        ui::card(&mut cols[1], "backup_list", |ui| {
            h2(ui, "Sauvegardes disponibles");
            if backups.is_empty() {
                small(ui, "Aucune sauvegarde. Créez-en une avant la clôture.");
            }
            egui::ScrollArea::vertical().id_salt(("scroll",2)).auto_shrink([false, false]).max_height(430.0).show(ui, |ui| {
                for b in backups.iter().rev().take(12) {
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(&b.nom).size(10.2).strong().color(ui::INK));
                        if b.verified {
                            badge(ui, "Vérifiée", Tone::Green);
                        } else {
                            badge(ui, "À vérifier", Tone::Gold);
                        }
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui::text_button(ui, "Restaurer").clicked() {
                                app.reglages.restore_path = b.path.clone();
                                app.reglages.restore_name = format!("{} — restauration", b.nom);
                            }
                        });
                    });
                    ui.label(RichText::new(format!("{} · exercice {} · {} document(s) · {} / {}", &b.created[..16.min(b.created.len())], b.exercice, b.documents, fmt_money(b.debit), fmt_money(b.credit))).size(8.7).color(ui::MUTED));
                    ui.label(RichText::new(&b.verification).size(8.5).color(ui::FAINT));
                    ui.add_space(3.0);
                }
            });
        });
    });
}

fn audit_tab(ui: &mut egui::Ui, d: &Dossier) {
    ui::card(ui, "audit", |ui| {
        h2(ui, "Journal d'audit");
        small(ui, "Chaque action est horodatée, signée par l'utilisateur et chaînée par empreinte. Une rupture de chaîne serait visible.");
        let mut chain_ok = true;
        let mut prev = String::new();
        for e in &d.audit {
            if !prev.is_empty() && e.hash_prev != prev {
                chain_ok = false;
            }
            prev = e.hash.clone();
        }
        ui.horizontal(|ui| {
            if chain_ok {
                badge(ui, "Chaîne d'audit intègre", Tone::Green);
            } else {
                badge(ui, "Rupture de chaîne détectée", Tone::Red);
            }
            badge(ui, &format!("{} événement(s)", d.audit.len()), Tone::Neutral);
        });
        ui.add_space(4.0);
        egui::ScrollArea::vertical().id_salt(("scroll",3)).auto_shrink([false, false]).max_height(520.0).show(ui, |ui| {
            egui::Grid::new("audit_grid").num_columns(5).striped(true).spacing([12.0, 5.0]).show(ui, |ui| {
                for h in ["Date", "Utilisateur", "Action", "Cible", "Détail"] {
                    ui.label(RichText::new(h).size(8.8).color(MUTED).strong());
                }
                ui.end_row();
                for a in d.audit.iter().rev().take(120) {
                    ui.label(RichText::new(&a.date[..16.min(a.date.len())]).size(8.8).color(MUTED));
                    ui.label(RichText::new(format!("{} · {}", a.utilisateur, a.role)).size(8.8).color(INK));
                    ui.label(RichText::new(&a.action).size(8.8).color(ACCENT_DARK));
                    ui.label(RichText::new(&a.cible).size(8.8).color(INK));
                    ui.add_sized([360.0, 15.0], egui::Label::new(RichText::new(&a.details).size(8.6).color(MUTED)).truncate());
                    ui.end_row();
                }
            });
        });
    });
}

fn connecteurs_tab(
    app: &mut App,
    ui: &mut egui::Ui,
    open_url: &mut Option<&'static str>,
    gedon_save: &mut bool,
    gedon_demo: &mut bool,
) {
    let gedon_ok = app.gedon.is_connected();
    let gedon_count = app.gedon.docs.len();
    let gedon_status = if gedon_ok {
        format!("Disponible — dépôt local · {gedon_count} document(s)")
    } else {
        "Aucun dépôt GED&ON accessible".to_string()
    };
    let gedon_path = if gedon_ok {
        format!(
            "Dépôt relié : {}. Choisissez une pièce depuis GED&ON dans Pièces, l'éditeur d'écriture et l'OCR ; l'original reste dans GED&ON.",
            app.gedon.depot.display()
        )
    } else {
        "Reliez le dossier synchronisé de GED&ON ci-dessous, ou créez un dépôt d'exemple fictif. Le choix d'une pièce est déjà branché sur les pièces, l'éditeur et l'OCR.".to_string()
    };
    let rows: Vec<(&str, &str, String, Tone, String)> = vec![
        (
            "Gestion Plus".into(),
            "Local CSV / TSV versionné".into(),
            "Disponible — fichier local, aucun réseau".into(),
            Tone::Green,
            "Contrat GESTIONPLUS-COMPTA-V1, clé d'idempotence, aperçu et conflit de révision.".into(),
        ),
        (
            "GED&ON",
            "Pièces, classement et versions",
            gedon_status,
            if gedon_ok { Tone::Green } else { Tone::Gold },
            gedon_path,
        ),
        (
            "EDI-TVA".into(),
            "Télétransmission fiscale".into(),
            "Non disponible".into(),
            Tone::Red,
            "Activation : partenaire EDI, contrat, environnement bac à sable et schéma de campagne. Aucun identifiant administratif stocké en clair.".into(),
        ),
        (
            "Banque connectée".into(),
            "Alimentation automatique".into(),
            "Non disponible".into(),
            Tone::Red,
            "Activation : prestataire agréé, consentement explicite, intégration officielle. Jamais de collecte de mot de passe bancaire.".into(),
        ),
        (
            "Net-entreprises".into(),
            "DSN et démarches sociales".into(),
            "Lien externe seulement".into(),
            Tone::Blue,
            "Ce n'est pas une passerelle TVA. Aucun écran de connexion n'est présenté comme une intégration.".into(),
        ),
        (
            "Facturation électronique".into(),
            "Plateforme agréée".into(),
            "Non disponible".into(),
            Tone::Red,
            "Activation : plateforme agréée, formats et tests. Hors V1.".into(),
        ),
        (
            "OCR local".into(),
            "Lecture des factures fournisseurs".into(),
            "Disponible — PDF texte et OCR Windows local".into(),
            Tone::Green,
            "Aucun document n'est envoyé à un prestataire. La proposition reste un brouillon à valider ; le compte et le taux appris sont réutilisés pour le même tiers.".into(),
        ),
    ];
    ui::card(ui, "connecteurs", |ui| {
        h2(ui, "Connecteurs et dépendances");
        small(ui, "Aucun connecteur réel n'est marqué opérationnel sans documentation, autorisation, identifiants de test et preuve de fonctionnement. Les adaptateurs de test sont explicitement simulés.");
        for (name, role, status, tone, path) in &rows {
            egui::Frame::new().fill(ui::BG).corner_radius(egui::CornerRadius::same(8)).inner_margin(egui::Margin::symmetric(12, 9)).show(ui, |ui| {
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(*name).size(11.5).strong().color(INK));
                            badge(ui, role, *tone);
                        });
                        ui.label(RichText::new(status.as_str()).size(9.8).color(match tone { Tone::Green => GREEN, Tone::Red => RED, Tone::Gold => Color32::from_rgb(124, 89, 30), _ => MUTED }));
                        ui.label(RichText::new(path.as_str()).size(9.0).color(MUTED));
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        match *name {
                            "Net-entreprises" => {
                                if ui::text_button(ui, "Ouvrir le site officiel").clicked() {
                                    *open_url = Some("https://www.net-entreprises.fr/declaration/dsn-info/");
                                }
                            }
                            "EDI-TVA" => {
                                if ui::text_button(ui, "Documentation DGFiP").clicked() {
                                    *open_url = Some("https://www.impots.gouv.fr/international-professionnel/questions/comment-proceder-la-teledeclaration-selon-la-procedure-edi");
                                }
                            }
                            "Facturation électronique" => {
                                if ui::text_button(ui, "Page officielle").clicked() {
                                    *open_url = Some("https://www.economie.gouv.fr/tout-savoir-sur-la-facturation-electronique-pour-les-entreprises");
                                }
                            }
                            _ => {}
                        }
                    });
                });
            });
            ui.add_space(4.0);
        }
        ui.add_space(5.0);
        ui.label(RichText::new("Registre des dépendances : eframe/egui 0.31, image 0.25, flate2 1.0. Licence MIT pour Compta Plus. Aucune bibliothèque propriétaire EBP n'est utilisée.").size(9.0).color(FAINT));
    });
    ui.add_space(8.0);
    ui::card(ui, "gedon_cfg", |ui| {
        h2(ui, "Relier un dépôt GED&ON");
        small(ui, "GED&ON n'est pas encore commercialisé. Compta Plus lit un dossier local synchronisé et son index index.tsv : aucun service, aucun identifiant, aucun envoi externe. Quand GED&ON exposera son API, seul ce connecteur changera.");
        ui.add_space(6.0);
        if app.reglages.gedon_depot.trim().is_empty() {
            app.reglages.gedon_depot = app.store.gedon_depot().to_string_lossy().to_string();
        }
        ui.horizontal(|ui| {
            ui.label(RichText::new("Dossier du dépôt").size(10.2).color(MUTED));
            let w = (ui.available_width() - 240.0).clamp(200.0, 520.0);
            ui.add(
                egui::TextEdit::singleline(&mut app.reglages.gedon_depot)
                    .desired_width(w)
                    .hint_text("C:\\...\\GED&ON"),
            );
            if ui::ghost_button(ui, "Relier ce dépôt").clicked() {
                *gedon_save = true;
            }
        });
        ui.horizontal(|ui| {
            if ui::text_button(ui, "Créer un dépôt d'exemple fictif").clicked() {
                *gedon_demo = true;
            }
            if ui::text_button(ui, "Actualiser l'état").clicked() {
                app.refresh_gedon();
            }
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                badge(ui, if gedon_ok { "Dépôt relié" } else { "Non relié" }, if gedon_ok { Tone::Green } else { Tone::Gold });
            });
        });
        ui.add_space(4.0);
        ui::key_value(ui, "Documents indexés", &gedon_count.to_string());
        ui::key_value(ui, "Classements", &if gedon_ok {
            let mut names: Vec<String> = app
                .gedon
                .docs
                .iter()
                .map(|d| {
                    if d.classement.trim().is_empty() {
                        "Sans classement".to_string()
                    } else {
                        d.classement.clone()
                    }
                })
                .collect();
            names.sort();
            names.dedup();
            names.join(" · ")
        } else {
            "—".to_string()
        });
        ui::key_value(ui, "Format d'index", "index.tsv — #GEDON 1 (identifiant, chemin, nom, classement, référence, date, tiers)");
        ui::key_value(ui, "Réseau", "Aucun — le dépôt est un dossier de l'ordinateur");
        if !app.gedon.error.is_empty() {
            egui::Frame::new()
                .fill(ui::RED_SOFT)
                .corner_radius(egui::CornerRadius::same(6))
                .inner_margin(egui::Margin::symmetric(10, 7))
                .show(ui, |ui| {
                    ui.label(RichText::new(&app.gedon.error).size(10.0).color(RED));
                });
        }
        ui.add_space(4.0);
        small(ui, "Chaque pièce choisie dans GED&ON est copiée dans le dossier de comptabilité et conservée par son empreinte SHA-256 ; l'original et ses versions restent dans GED&ON.");
    });
}

fn about_tab(ui: &mut egui::Ui, d: &Dossier, root: &std::path::Path, open_help: &mut bool) {
    ui.columns(2, |cols| {
        ui::card(&mut cols[0], "about", |ui| {
            h2(ui, "Compta Plus 1.0");
            small(ui, "Module de comptabilité générale et analytique de PGI Plus. Reconstruction fonctionnelle, pas une copie d'EBP Comptabilité PRO.");
            ui.add_space(5.0);
            ui::key_value(ui, "Version", "1.0.0");
            ui::key_value(ui, "Licence", "MIT");
            ui::key_value(ui, "Interface", "Rust / eframe-egui 0.31");
            ui::key_value(ui, "Stockage", "Fichier texte atomique par dossier, documents à empreinte");
            ui::key_value(ui, "Dossier courant", &d.id);
            ui::key_value(ui, "Données", &root.to_string_lossy());
            ui.add_space(5.0);
            if ui::text_button(ui, "Ouvrir l'aide et les raccourcis").clicked() {
                *open_help = true;
            }
            ui.label(RichText::new("Sources : EBP Comptabilité PRO (référence fonctionnelle), ANC — PCG et règlement 2018-06, DGFiP — TVA et FEC, Légifrance — article A47 A-1 du LPF. Les textes officiels priment sur toute reformulation de l'application.").size(8.8).color(ui::MUTED));
        });
        ui::card(&mut cols[1], "limits", |ui| {
            h2(ui, "Limites connues de la V1");
            for t in [
                "Le dépôt de la CA3 et son paiement restent manuels sur impots.gouv.fr ; aucun envoi fiscal n'est simulé comme réel.",
                "Les connecteurs EDI-TVA, banque connectée, GED&ON Plus et facturation électronique restent des interfaces non opérationnelles, sans identifiants réels. L'OCR est local (PDF texte ou moteur Windows) et ne transmet rien.",
                "Le multi-utilisateur réseau, PostgreSQL et l'authentification par mot de passe relèvent du lot 2 ; la V1 est un poste local.",
                "Le chiffrement de sauvegarde, les profils BNC/BA et la liasse fiscale multi-régimes ne sont pas livrés.",
                "Le FEC est contrôlé techniquement ; il n'est pas attesté conforme par un validateur DGFiP externe.",
                "La transition 2027 est affichée d'après la page DGFiP du 22/09/2026 ; les numéros de case CA3 et certains cas (territorialité, autoliquidation BTP complexe) restent à confirmer sur la notice officielle du millésime.",
            ] {
                ui.label(RichText::new(format!("• {t}")).size(9.4).color(ui::MUTED));
                ui.add_space(2.0);
            }
            ui.add_space(4.0);
            badge(ui, "Aucune mention « certifié » ou « agréé » n'est revendiquée", Tone::Gold);
        });
    });
}
