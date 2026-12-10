//! Facturation par tranches.
//!
//! This is the screen the person asked for: a project is linked to a client of
//! the shared Gestion Plus directory, its contract base comes from a shared
//! quote (or its budget), and payment stages become billable as the project
//! advances. Creating an invoice writes it into the same shared ledger that the
//! Gestion Plus view lists, so both spaces read one database.

use eframe::egui::{
    self, Align, Color32, CornerRadius, DragValue, Frame, Layout, Margin, RichText, ScrollArea, Sense, Stroke, TextEdit, Ui, Vec2,
};

use crate::model::*;
use crate::theme::*;
use crate::views::stat_card;
use crate::{form_label, parse_hex, truncate, App, CrmForm, CrmTab, TrancheDraft, View};

#[derive(Default)]
struct ClientAction {
    link: Option<String>,
    unlink: bool,
    create: bool,
}

#[derive(Default)]
struct QuoteAction {
    link: Option<String>,
    unlink: bool,
}

#[derive(Default)]
struct ScheduleAction {
    release: Option<String>,
    invoice: Option<String>,
    delete: Option<String>,
    save: bool,
    cancel: bool,
    preset: Option<&'static str>,
    bill_ready: bool,
    open_ledger: bool,
    toggle_invoice: Option<String>,
}

impl App {
    pub fn billing_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        let client = self.gestion.client(&self.ws.client_id).cloned();
        let quote = self.gestion.quote(&self.ws.billing_quote_id).cloned();
        let base = self.ws.billing_base(quote.as_ref());
        let progress = self.ws.progress();
        let today = today_str();
        let mut client_action = ClientAction::default();
        let mut quote_action = QuoteAction::default();
        let mut schedule_action = ScheduleAction::default();
        let mut scroll = ScrollArea::vertical()
            .id_salt("billing_scroll")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            self.billing_header(ui, t, &mut schedule_action);
            ui.add_space(10.0);
            if client.is_none() {
                self.billing_no_client(ui, t, &mut client_action);
                ui.add_space(10.0);
            }
            self.billing_kpis(ui, t, width, &client, &quote, base, progress);
            ui.add_space(10.0);
            let right_w = (width * 0.34).clamp(310.0, 420.0);
            let left_w = (width - right_w - 12.0).max(420.0);
            ui.horizontal_top(|ui| {
                ui.allocate_ui_with_layout(Vec2::new(left_w, 0.0), Layout::top_down(Align::Min), |ui| {
                    ui.set_width(left_w);
                    self.billing_schedule(ui, t, left_w, base, progress, &today, &mut schedule_action);
                    ui.add_space(10.0);
                    self.billing_project_invoices(ui, t, left_w, &mut schedule_action);
                });
                ui.add_space(12.0);
                ui.allocate_ui_with_layout(Vec2::new(right_w, 0.0), Layout::top_down(Align::Min), |ui| {
                    ui.set_width(right_w);
                    self.billing_client_card(ui, t, right_w, &mut client_action);
                    ui.add_space(10.0);
                    self.billing_contract_card(ui, t, right_w, quote.as_ref(), base, &mut quote_action);
                });
            });
            ui.add_space(8.0);
        });

        // Apply the collected actions after drawing, so no widget mutates the
        // data it is still reading.
        if let Some(id) = client_action.link {
            self.link_project_client(&id);
        }
        if client_action.unlink {
            self.unlink_project_client();
        }
        if client_action.create {
            self.crm_form = Some(CrmForm::Client);
        }
        if let Some(id) = quote_action.link {
            self.link_project_quote(&id);
        }
        if quote_action.unlink {
            self.unlink_project_quote();
        }
        if let Some(id) = schedule_action.release {
            if let Some(t) = self.ws.tranches.iter_mut().find(|x| x.id == id) {
                t.released = true;
            }
            self.commit_active();
            self.mark_changed();
            self.toast("Tranche libérée : elle peut être facturée.");
        }
        if let Some(id) = schedule_action.invoice {
            self.create_invoice_for_tranche(&id);
        }
        if let Some(id) = schedule_action.delete {
            self.delete_tranche(&id);
        }
        if schedule_action.save {
            self.save_tranche_form();
        }
        if schedule_action.cancel {
            self.tranche_draft = TrancheDraft::default();
        }
        if let Some(preset) = schedule_action.preset {
            self.apply_tranche_preset(preset);
        }
        if schedule_action.bill_ready {
            self.bill_all_ready_tranches();
        }
        if schedule_action.open_ledger {
            self.view = View::Crm;
            self.crm_tab = CrmTab::Invoices;
            self.crm_query.clear();
        }
        if let Some(id) = schedule_action.toggle_invoice {
            if let Some(inv) = self.gestion.invoices.iter_mut().find(|i| i.id == id) {
                inv.paid = !inv.paid;
            }
            self.mark_changed();
        }
        self.crm_form_modal(ui.ctx(), t);
    }

    fn billing_header(&mut self, ui: &mut Ui, t: &Theme, action: &mut ScheduleAction) {
        let ready = self.ws.ready_tranche_count(&self.gestion);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Facturation").font(semibold(24.0)).color(t.ink));
                ui.label(
                    RichText::new("Facturez le projet par tranches, au rythme de son avancement. Le client et les factures vivent dans la base commune Gestion Plus.")
                        .font(regular(11.5))
                        .color(t.muted),
                );
                ui.horizontal(|ui| {
                    chip(ui, &format!("Projet · {}", truncate(&self.ws.project_name, 34)), t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 150));
                    if ready > 0 {
                        chip(ui, &format!("{ready} tranche(s) prête(s) à facturer"), parse_hex("#9A6325"), parse_hex("#FFF1E2"));
                    }
                    chip(ui, &format!("Base commune · {} clients · {} factures", self.gestion.clients.len(), self.gestion.invoices.len()), t.muted, t.accent.soft);
                });
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Toutes les factures", Some(Icon::Doc)).clicked() {
                    action.open_ledger = true;
                }
                if ready > 0 {
                    if primary_button(ui, t, "Facturer les tranches prêtes", Some(Icon::Euro)).clicked() {
                        action.bill_ready = true;
                    }
                } else if ghost_button(ui, t, "Gestion Plus", Some(Icon::Building)).clicked() {
                    self.view = View::Crm;
                    self.crm_tab = CrmTab::Invoices;
                }
            });
        });
    }

    fn billing_no_client(&mut self, ui: &mut Ui, t: &Theme, action: &mut ClientAction) {
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 244, 230, 190))
            .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(202, 150, 92, 90)))
            .corner_radius(CornerRadius::same(14))
            .inner_margin(Margin::symmetric(14, 10))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (dot, _) = ui.allocate_exact_size(Vec2::splat(10.0), Sense::hover());
                    ui.painter().circle_filled(dot.center(), 4.0, Color32::from_rgb(197, 132, 70));
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Liez ce projet à un client de Gestion Plus").font(semibold(11.5)).color(Color32::from_rgb(112, 74, 38)));
                        ui.label(RichText::new("Le client, le devis et les factures seront alors partagés par les deux applications.").font(regular(9.2)).color(Color32::from_rgb(140, 104, 66)));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, "Nouveau client", Some(Icon::Plus)).clicked() {
                            action.create = true;
                        }
                        let clients = self.gestion.clients.clone();
                        let mut chosen = String::new();
                        egui::ComboBox::from_id_salt("billing_top_client")
                            .width(220.0)
                            .selected_text("Choisir un client…")
                            .show_ui(ui, |ui| {
                                for c in &clients {
                                    if ui.selectable_label(false, &c.name).clicked() {
                                        chosen = c.id.clone();
                                    }
                                }
                            });
                        if !chosen.is_empty() {
                            action.link = Some(chosen);
                        }
                    });
                });
            });
    }

    #[allow(clippy::too_many_arguments)]
    fn billing_kpis(
        &self,
        ui: &mut Ui,
        t: &Theme,
        width: f32,
        client: &Option<CrmClient>,
        quote: &Option<CrmQuote>,
        base: f64,
        progress: i32,
    ) {
        let gap = 10.0;
        let w = ((width - gap * 3.0) / 4.0).max(150.0);
        let invoiced = self.ws.invoiced_for_project(&self.gestion);
        let paid = self.ws.paid_for_project(&self.gestion);
        let remaining = (base - invoiced).max(0.0);
        let roots = self.ws.root_tasks().len();
        let foot = match client {
            Some(c) => format!("Client · {}", truncate(&c.name, 22)),
            None => "Aucun client lié".into(),
        };
        let base_foot = match quote {
            Some(q) => format!("Devis {} · {}", q.number, q.status.label()),
            None => "Budget cumulé des étapes".into(),
        };
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = gap;
            stat_card(
                ui, t, w, "Avancement", &format!("{progress} %"), &format!("moyenne de {roots} étapes"), Icon::Chart,
                Color32::from_rgb(232, 241, 255), Color32::from_rgb(84, 122, 196), progress as f32 / 100.0, Color32::from_rgb(132, 168, 232),
            );
            stat_card(
                ui, t, w, "Contrat", &format_money(base.round() as i64), &base_foot, Icon::Doc,
                Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235),
            );
            stat_card(
                ui, t, w, "Facturé", &format_money(invoiced.round() as i64), &format!("dont {} encaissés", format_money(paid.round() as i64)), Icon::Euro,
                Color32::from_rgb(230, 244, 236), Color32::from_rgb(76, 148, 115), if base > 0.0 { (invoiced / base) as f32 } else { 0.0 }, Color32::from_rgb(140, 200, 170),
            );
            stat_card(
                ui, t, w, "Reste à facturer", &format_money(remaining.round() as i64), &foot, Icon::Timeline,
                Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), if base > 0.0 { (remaining / base) as f32 } else { 0.0 }, Color32::from_rgb(238, 176, 126),
            );
        });
    }

    fn billing_client_card(&mut self, ui: &mut Ui, t: &Theme, width: f32, action: &mut ClientAction) {
        let client = self.gestion.client(&self.ws.client_id).cloned();
        let clients = self.gestion.clients.clone();
        let invoices = self.gestion.invoices_for_client(&self.ws.client_id) as i64;
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(16))
            .inner_margin(Margin::same(14))
            .show(ui, |ui| {
                ui.set_width(width - 30.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Client Gestion Plus").font(semibold(12.5)).color(t.ink));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        chip(ui, "Base commune", t.accent.ink, t.accent.soft);
                    });
                });
                ui.add_space(8.0);
                if let Some(c) = &client {
                    ui.horizontal(|ui| {
                        let (avatar, _) = ui.allocate_exact_size(Vec2::splat(40.0), Sense::hover());
                        ui.painter().circle_filled(avatar.center(), 20.0, parse_hex(&c.color));
                        ui.painter().text(avatar.center(), egui::Align2::CENTER_CENTER, c.initials(), semibold(11.0), Color32::from_rgb(68, 60, 86));
                        ui.vertical(|ui| {
                            ui.label(RichText::new(truncate(&c.name, 28)).font(semibold(14.0)).color(t.ink));
                            ui.label(RichText::new(format!("{} · {}", c.segment, c.city)).font(regular(9.0)).color(t.faint));
                        });
                    });
                    ui.add_space(6.0);
                    for (label, value) in [("Contact", &c.contact), ("E-mail", &c.email), ("Téléphone", &c.phone)] {
                        if value.trim().is_empty() {
                            continue;
                        }
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(label).font(regular(8.5)).color(t.faint));
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                ui.label(RichText::new(truncate(value, 30)).font(regular(8.8)).color(t.muted));
                            });
                        });
                    }
                    ui.add_space(4.0);
                    ui.label(RichText::new(format!("{invoices} facture(s) · {} devis", self.gestion.quotes_for_client(&c.id))).font(regular(8.6)).color(t.faint));
                } else {
                    ui.label(RichText::new("Aucun client lié. Choisissez-en un dans la base commune ou créez-le.").font(regular(9.5)).color(t.muted));
                }
                ui.add_space(8.0);
                let mut chosen = String::new();
                egui::ComboBox::from_id_salt("billing_client_card")
                    .width(width - 48.0)
                    .selected_text(client.as_ref().map(|c| truncate(&c.name, 30)).unwrap_or_else(|| "Choisir un client…".into()))
                    .show_ui(ui, |ui| {
                        for c in &clients {
                            if ui.selectable_label(self.ws.client_id == c.id, &c.name).clicked() {
                                chosen = c.id.clone();
                            }
                        }
                    });
                if !chosen.is_empty() {
                    action.link = Some(chosen);
                }
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Nouveau client", Some(Icon::Plus)).clicked() {
                        action.create = true;
                    }
                    if client.is_some() && ghost_button(ui, t, "Délier", None).clicked() {
                        action.unlink = true;
                    }
                });
            });
    }

    fn billing_contract_card(&mut self, ui: &mut Ui, t: &Theme, width: f32, quote: Option<&CrmQuote>, base: f64, action: &mut QuoteAction) {
        let quotes = self.gestion.quotes.clone();
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(16))
            .inner_margin(Margin::same(14))
            .show(ui, |ui| {
                ui.set_width(width - 30.0);
                ui.label(RichText::new("Contrat et devis").font(semibold(12.5)).color(t.ink));
                ui.add_space(6.0);
                if let Some(q) = quote {
                    ui.horizontal(|ui| {
                        let (fg, bg) = (parse_hex(q.status.color()), parse_hex(q.status.soft()));
                        chip(ui, q.status.label(), fg, bg);
                        ui.label(RichText::new(&q.number).font(regular(8.8)).color(t.accent.ink));
                    });
                    ui.add_space(3.0);
                    ui.label(RichText::new(truncate(&q.title, 44)).font(semibold(11.0)).color(t.ink));
                    ui.horizontal(|ui| {
                        ui.label(RichText::new(format!("{} lignes", q.lines.len())).font(regular(8.6)).color(t.faint));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            ui.label(RichText::new(format_money(q.total().round() as i64)).font(semibold(15.0)).color(t.ink));
                        });
                    });
                } else {
                    ui.label(RichText::new("Aucun devis lié : le budget du projet sert de base.").font(regular(9.2)).color(t.muted));
                }
                ui.add_space(8.0);
                let mut chosen = String::new();
                egui::ComboBox::from_id_salt("billing_quote_card")
                    .width(width - 48.0)
                    .selected_text(quote.map(|q| truncate(&format!("{} · {}", q.number, q.title), 34)).unwrap_or_else(|| "Choisir un devis…".into()))
                    .show_ui(ui, |ui| {
                        for q in &quotes {
                            let client = self.gestion.client_name(&q.client_id);
                            if ui.selectable_label(self.ws.billing_quote_id == q.id, format!("{} · {} · {}", q.number, truncate(&q.title, 24), client)).clicked() {
                                chosen = q.id.clone();
                            }
                        }
                    });
                if !chosen.is_empty() {
                    action.link = Some(chosen);
                }
                if quote.is_some() && ghost_button(ui, t, "Délier le devis", None).clicked() {
                    action.unlink = true;
                }
                ui.add_space(8.0);
                ui.separator();
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Base de facturation").font(regular(9.0)).color(t.faint));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(format_money(base.round() as i64)).font(semibold(14.0)).color(t.ink));
                    });
                });
                let note = if let Some(q) = quote {
                    if q.status == QuoteStatus::Accepted {
                        "Devis accepté : les tranches en % portent sur ce montant.".to_string()
                    } else {
                        format!("Devis {} : la base reste indicative.", q.status.label().to_lowercase())
                    }
                } else {
                    "Somme des budgets des étapes racines.".into()
                };
                ui.label(RichText::new(note).font(regular(8.4)).color(t.faint));
            });
    }

    #[allow(clippy::too_many_arguments)]
    fn billing_schedule(&mut self, ui: &mut Ui, t: &Theme, width: f32, base: f64, progress: i32, today: &str, action: &mut ScheduleAction) {
        let tranches = self.ws.tranches.clone();
        let invoices = self.gestion.invoices.clone();
        let total = tranches.iter().map(|x| x.amount(base)).sum::<f64>();
        let planned_pct = tranches.iter().filter(|x| x.percent > 0.0).map(|x| x.percent).sum::<f64>();
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Échéancier de facturation").font(semibold(13.5)).color(t.ink));
                ui.label(
                    RichText::new(format!(
                        "{} tranche(s) · {} planifiés · {} % du contrat",
                        tranches.len(),
                        format_money(total.round() as i64),
                        trim_num(planned_pct)
                    ))
                    .font(regular(9.0))
                    .color(t.faint),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if progress > 0 {
                    chip(ui, &format!("Avancement {progress} %"), t.accent.ink, t.accent.soft);
                }
            });
        });
        ui.add_space(7.0);
        if tranches.is_empty() {
            Frame::new()
                .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130))
                .stroke(Stroke::new(1.0, t.line))
                .corner_radius(CornerRadius::same(14))
                .inner_margin(Margin::same(14))
                .show(ui, |ui| {
                    ui.set_width(width - 28.0);
                    ui.label(RichText::new("Aucune tranche pour ce projet.").font(semibold(11.5)).color(t.ink));
                    ui.label(RichText::new("Choisissez un modèle ou composez votre échéancier plus bas.").font(regular(9.2)).color(t.muted));
                    ui.add_space(6.0);
                    ui.horizontal_wrapped(|ui| {
                        if ghost_button(ui, t, "30 / 40 / 30", Some(Icon::Timeline)).clicked() {
                            action.preset = Some("30/40/30");
                        }
                        if ghost_button(ui, t, "50 / 50", Some(Icon::Timeline)).clicked() {
                            action.preset = Some("50/50");
                        }
                        if ghost_button(ui, t, "20 / 30 / 30 / 20", Some(Icon::Timeline)).clicked() {
                            action.preset = Some("20/30/30/20");
                        }
                    });
                });
            ui.add_space(8.0);
        }
        for (i, tr) in tranches.iter().enumerate() {
            let invoice = invoices.iter().find(|x| x.id == tr.invoice_id);
            let status = tranche_status(tr, progress, invoice, today);
            let (fg, bg) = (parse_hex(status.color()), parse_hex(status.soft()));
            let card = Frame::new()
                .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
                .stroke(Stroke::new(1.0, t.line))
                .corner_radius(CornerRadius::same(14))
                .inner_margin(Margin::symmetric(12, 10));
            card.show(ui, |ui| {
                ui.set_width(width - 26.0);
                ui.horizontal(|ui| {
                    let (num, _) = ui.allocate_exact_size(Vec2::splat(28.0), Sense::hover());
                    ui.painter().circle_filled(num.center(), 12.0, Color32::from_rgba_unmultiplied(255, 255, 255, 190));
                    ui.painter().circle_stroke(num.center(), 12.0, Stroke::new(1.0, t.line));
                    ui.painter().text(num.center(), egui::Align2::CENTER_CENTER, format!("{}", i + 1), semibold(9.0), t.muted);
                    ui.add_space(4.0);
                    ui.allocate_ui_with_layout(
                        Vec2::new((width * 0.42).clamp(150.0, 250.0), 42.0),
                        Layout::top_down(Align::Min),
                        |ui| {
                            ui.label(RichText::new(truncate(&tr.label, 34)).font(semibold(11.5)).color(t.ink));
                            ui.label(RichText::new(tr.trigger_label()).font(regular(8.6)).color(t.faint));
                            if tr.trigger == TrancheTrigger::Progress {
                                let (bar, _) = ui.allocate_exact_size(Vec2::new(170.0, 4.0), Sense::hover());
                                ui.painter().rect_filled(bar, CornerRadius::same(2), Color32::from_rgba_unmultiplied(120, 110, 150, 22));
                                let pct = (progress as f32 / 100.0).clamp(0.0, 1.0);
                                ui.painter().rect_filled(
                                    egui::Rect::from_min_size(bar.min, Vec2::new(bar.width() * pct, 4.0)),
                                    CornerRadius::same(2),
                                    if status == TrancheStatus::Planned { t.accent.color } else { parse_hex(status.color()) },
                                );
                            }
                        },
                    );
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.allocate_ui_with_layout(Vec2::new(84.0, 38.0), Layout::top_down(Align::Max), |ui| {
                            ui.label(RichText::new(format_money(tr.amount(base).round() as i64)).font(semibold(12.5)).color(t.ink));
                            ui.label(RichText::new(tr.mode_label()).font(regular(8.0)).color(t.faint));
                        });
                        ui.add_space(6.0);
                        let (chip_rect, _) = ui.allocate_exact_size(Vec2::new(74.0, 20.0), Sense::hover());
                        ui.painter().rect_filled(chip_rect, CornerRadius::same(7), bg);
                        ui.painter().text(chip_rect.center(), egui::Align2::CENTER_CENTER, status.label(), semibold(8.0), fg);
                        ui.add_space(6.0);
                        match status {
                            TrancheStatus::Ready => {
                                if primary_button(ui, t, "Facturer", Some(Icon::Euro)).clicked() {
                                    action.invoice = Some(tr.id.clone());
                                }
                            }
                            TrancheStatus::Planned => {
                                if ghost_button(ui, t, "Libérer", None).clicked() {
                                    action.release = Some(tr.id.clone());
                                }
                            }
                            TrancheStatus::Invoiced => {
                                if ghost_button(ui, t, "Encaisser", Some(Icon::Euro)).clicked() {
                                    if let Some(inv) = invoice {
                                        action.toggle_invoice = Some(inv.id.clone());
                                    }
                                }
                            }
                            TrancheStatus::Paid => {}
                        }
                        ui.add_space(4.0);
                        let armed = self.billing_delete_armed.as_deref() == Some(tr.id.as_str());
                        if armed {
                            if ghost_button(ui, t, "Supprimer ?", None).clicked() {
                                action.delete = Some(tr.id.clone());
                            }
                        } else if icon_button(ui, t, Icon::Trash, 12.0, false).clicked() {
                            self.billing_delete_armed = Some(tr.id.clone());
                        }
                        if icon_button(ui, t, Icon::Pencil, 12.0, false).clicked() {
                            self.tranche_draft = TrancheDraft {
                                label: tr.label.clone(),
                                percent_mode: tr.percent > 0.0,
                                value: if tr.percent > 0.0 { tr.percent } else { tr.amount_fixed },
                                trigger: tr.trigger,
                                threshold: tr.threshold,
                                due_date: if tr.due_date.is_empty() { today.to_string() } else { tr.due_date.clone() },
                                editing: Some(tr.id.clone()),
                            };
                        }
                    });
                });
            });
            ui.add_space(6.0);
        }
        // Add / edit form.
        let editing = self.tranche_draft.editing.clone();
        let title = if editing.is_some() { "Modifier la tranche" } else { "Ajouter une tranche" };
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(14))
            .inner_margin(Margin::same(12))
            .show(ui, |ui| {
                ui.set_width(width - 24.0);
                ui.horizontal(|ui| {
                    ui.label(RichText::new(title).font(semibold(11.5)).color(t.ink));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new("Une tranche peut être un % du contrat ou un montant fixe.").font(regular(8.4)).color(t.faint));
                    });
                });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        form_label(ui, t, "Libellé");
                        ui.add(TextEdit::singleline(&mut self.tranche_draft.label).desired_width(190.0).hint_text("Acompte, jalon, solde…"));
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        form_label(ui, t, "Montant");
                        ui.horizontal(|ui| {
                            egui::ComboBox::from_id_salt("tranche_mode")
                                .width(104.0)
                                .selected_text(if self.tranche_draft.percent_mode { "% du contrat" } else { "Montant fixe" })
                                .show_ui(ui, |ui| {
                                    if ui.selectable_label(self.tranche_draft.percent_mode, "% du contrat").clicked() {
                                        self.tranche_draft.percent_mode = true;
                                    }
                                    if ui.selectable_label(!self.tranche_draft.percent_mode, "Montant fixe").clicked() {
                                        self.tranche_draft.percent_mode = false;
                                    }
                                });
                            if self.tranche_draft.percent_mode {
                                ui.add(
                                    DragValue::new(&mut self.tranche_draft.value)
                                        .range(1.0..=100.0)
                                        .suffix(" %")
                                        .speed(0.5)
                                        .custom_formatter(|n, _| trim_num(n)),
                                );
                            } else {
                                ui.add(DragValue::new(&mut self.tranche_draft.value).range(0.0..=10_000_000.0).suffix(" €").speed(50.0));
                            }
                        });
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| {
                        form_label(ui, t, "Déclencheur");
                        egui::ComboBox::from_id_salt("tranche_trigger")
                            .width(104.0)
                            .selected_text(self.tranche_draft.trigger.label())
                            .show_ui(ui, |ui| {
                                for trig in TrancheTrigger::ALL {
                                    if ui.selectable_label(self.tranche_draft.trigger == trig, trig.label()).clicked() {
                                        self.tranche_draft.trigger = trig;
                                        if trig == TrancheTrigger::Date && self.tranche_draft.due_date.trim().is_empty() {
                                            self.tranche_draft.due_date = today.to_string();
                                        }
                                    }
                                }
                            });
                    });
                    ui.add_space(6.0);
                    ui.vertical(|ui| match self.tranche_draft.trigger {
                        TrancheTrigger::Progress => {
                            form_label(ui, t, "Dès l'avancement");
                            ui.add(DragValue::new(&mut self.tranche_draft.threshold).range(0..=100).suffix(" %").speed(1.0));
                        }
                        TrancheTrigger::Date => {
                            form_label(ui, t, "Le");
                            ui.add(TextEdit::singleline(&mut self.tranche_draft.due_date).desired_width(104.0).hint_text("2026-12-15"));
                        }
                        TrancheTrigger::Manual => {
                            form_label(ui, t, "Déclenchement");
                            ui.label(RichText::new("À libérer à la main").font(regular(9.2)).color(t.faint));
                        }
                    });
                });
                ui.add_space(6.0);
                let other_pct: f64 = self
                    .ws
                    .tranches
                    .iter()
                    .filter(|x| x.percent > 0.0 && Some(&x.id) != editing.as_ref())
                    .map(|x| x.percent)
                    .sum();
                if self.tranche_draft.percent_mode && other_pct + self.tranche_draft.value > 100.01 {
                    let full = other_pct >= 99.99;
                    let text = if full {
                        "Échéancier déjà complet (100 % du contrat). Réduisez une autre tranche pour ajouter celle-ci.".to_string()
                    } else {
                        format!(
                            "{} % seraient planifiés au total. Réduisez cette part ou utilisez un montant fixe.",
                            trim_num(other_pct + self.tranche_draft.value)
                        )
                    };
                    ui.label(
                        RichText::new(text)
                            .font(regular(8.6))
                            .color(if full { t.faint } else { Color32::from_rgb(176, 108, 60) }),
                    );
                }
                ui.add_space(4.0);
                ui.horizontal(|ui| {
                    if editing.is_some() && ghost_button(ui, t, "Annuler", None).clicked() {
                        action.cancel = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, if editing.is_some() { "Enregistrer la tranche" } else { "Ajouter la tranche" }, Some(if editing.is_some() { Icon::Save } else { Icon::Plus })).clicked() {
                            action.save = true;
                        }
                    });
                });
            });
    }

    fn billing_project_invoices(&mut self, ui: &mut Ui, t: &Theme, width: f32, action: &mut ScheduleAction) {
        let invoices: Vec<CrmInvoice> = self.gestion.invoices_for_project(&self.ws.id).into_iter().cloned().collect();
        ui.horizontal(|ui| {
            ui.label(RichText::new("Factures de ce projet").font(semibold(12.0)).color(t.ink));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Tout voir", Some(Icon::ArrowRight)).clicked() {
                    action.open_ledger = true;
                }
            });
        });
        ui.add_space(4.0);
        if invoices.is_empty() {
            ui.label(RichText::new("Aucune facture émise pour ce projet. Les tranches prêtes se facturent en un clic.").font(regular(9.0)).color(t.faint));
            return;
        }
        Frame::new()
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 130))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(12))
            .inner_margin(Margin::symmetric(12, 8))
            .show(ui, |ui| {
                ui.set_width(width - 24.0);
                for (i, inv) in invoices.iter().enumerate() {
                    if i > 0 {
                        ui.separator();
                    }
                    ui.horizontal(|ui| {
                        let status = inv.status();
                        let (dot, _) = ui.allocate_exact_size(Vec2::new(9.0, 9.0), Sense::hover());
                        ui.painter().circle_filled(dot.center(), 3.5, parse_hex(status.color()));
                        ui.label(RichText::new(&inv.number).font(semibold(8.6)).color(t.accent.ink));
                        ui.label(RichText::new(truncate(&inv.label, 26)).font(regular(9.2)).color(t.ink));
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ghost_button(ui, t, if inv.paid { "Payée" } else { "Encaisser" }, None).clicked() {
                                action.toggle_invoice = Some(inv.id.clone());
                            }
                            ui.add_space(4.0);
                            ui.label(RichText::new(format_money(inv.amount.round() as i64)).font(semibold(10.0)).color(t.ink));
                            ui.label(RichText::new(fmt_short(&inv.date)).font(regular(8.2)).color(t.faint));
                        });
                    });
                }
            });
    }

    // --- actions -----------------------------------------------------------

    pub fn link_project_client(&mut self, id: &str) {
        let Some(client) = self.gestion.client(id).cloned() else {
            self.toast("Ce client n'existe plus dans la base commune.");
            return;
        };
        self.ws.client_id = client.id.clone();
        self.ws.client_name = client.name.clone();
        self.commit_active();
        self.mark_changed();
        self.toast(format!("Projet lié au client « {} » de Gestion Plus.", client.name));
    }

    fn unlink_project_client(&mut self) {
        self.ws.client_id.clear();
        self.ws.client_name.clear();
        self.commit_active();
        self.mark_changed();
        self.toast("Client délié du projet. La fiche reste dans Gestion Plus.");
    }

    fn link_project_quote(&mut self, id: &str) {
        let Some(quote) = self.gestion.quote(id).cloned() else {
            self.toast("Ce devis n'existe plus dans la base commune.");
            return;
        };
        self.ws.billing_quote_id = quote.id.clone();
        // A contract is billed to the quote's client; keep the project link
        // coherent with the shared directory.
        if let Some(client) = self.gestion.client(&quote.client_id).cloned() {
            self.ws.client_id = client.id.clone();
            self.ws.client_name = client.name.clone();
        }
        for q in &mut self.gestion.quotes {
            if q.id == quote.id && q.project_id.trim().is_empty() {
                q.project_id = self.ws.id.clone();
            }
        }
        self.commit_active();
        self.mark_changed();
        let client = self.gestion.client_name(&quote.client_id);
        self.toast(format!("Devis {} lié. Base de facturation : {}. Client : {}.", quote.number, format_money(quote.total().round() as i64), client));
    }

    fn unlink_project_quote(&mut self) {
        self.ws.billing_quote_id.clear();
        self.commit_active();
        self.mark_changed();
        self.toast("Devis délié : le budget du projet devient la base de facturation.");
    }

    pub fn create_invoice_for_tranche(&mut self, tranche_id: &str) -> bool {
        let Some(tranche) = self.ws.tranches.iter().find(|t| t.id == tranche_id).cloned() else {
            return false;
        };
        if !tranche.invoice_id.is_empty() {
            self.toast("Cette tranche a déjà une facture.");
            return false;
        }
        let Some(client) = self.gestion.client(&self.ws.client_id).cloned() else {
            self.toast("Liez d'abord ce projet à un client de Gestion Plus.");
            return false;
        };
        let quote = self.gestion.quote(&self.ws.billing_quote_id).cloned();
        let base = self.ws.billing_base(quote.as_ref());
        let amount = tranche.amount(base);
        if amount <= 0.0 {
            self.toast("Le montant de cette tranche est nul : vérifiez le contrat ou la tranche.");
            return false;
        }
        let number = self.gestion.take_invoice_number();
        let date = today_str();
        let invoice = CrmInvoice {
            id: new_id("inv"),
            number: number.clone(),
            client_id: client.id.clone(),
            project_id: self.ws.id.clone(),
            project_name: self.ws.project_name.clone(),
            tranche_id: tranche.id.clone(),
            label: tranche.label.clone(),
            amount,
            date: date.clone(),
            due_date: add_days(&date, 30),
            paid: false,
            notes: match &quote {
                Some(q) => format!("Facture de la tranche « {} » · contrat {}.", tranche.label, q.number),
                None => format!("Facture de la tranche « {} » · base budget du projet.", tranche.label),
            },
        };
        if let Some(slot) = self.ws.tranches.iter_mut().find(|t| t.id == tranche.id) {
            slot.invoice_id = invoice.id.clone();
        }
        self.gestion.invoices.push(invoice);
        self.commit_active();
        self.mark_changed();
        self.toast(format!(
            "Facture {} créée pour {} · {}. Elle est visible dans Gestion Plus → Factures.",
            number,
            client.name,
            format_money(amount.round() as i64)
        ));
        true
    }

    fn bill_all_ready_tranches(&mut self) {
        let ids: Vec<String> = self
            .ws
            .tranches
            .iter()
            .filter(|t| self.ws.tranche_status(t, &self.gestion) == TrancheStatus::Ready)
            .map(|t| t.id.clone())
            .collect();
        let mut count = 0;
        for id in ids {
            if self.create_invoice_for_tranche(&id) {
                count += 1;
            }
        }
        if count > 1 {
            self.toast(format!("{count} factures créées dans Gestion Plus."));
        }
    }

    fn save_tranche_form(&mut self) {
        let draft = self.tranche_draft.clone();
        let label = if draft.label.trim().is_empty() { "Tranche".to_string() } else { draft.label.trim().to_string() };
        if draft.value <= 0.0 {
            self.toast("Donnez un montant supérieur à zéro à cette tranche.");
            return;
        }
        if draft.percent_mode {
            let other: f64 = self
                .ws
                .tranches
                .iter()
                .filter(|t| t.percent > 0.0 && Some(&t.id) != draft.editing.as_ref())
                .map(|t| t.percent)
                .sum();
            if other + draft.value > 100.01 {
                self.toast(format!(
                    "Ces tranches dépasseraient 100 % du contrat ({} %). Ajustez la part.",
                    trim_num(other + draft.value)
                ));
                return;
            }
        }
        if draft.trigger == TrancheTrigger::Date && draft.due_date.trim().is_empty() {
            self.toast("Indiquez la date de déclenchement de la tranche.");
            return;
        }
        let percent = if draft.percent_mode { draft.value } else { 0.0 };
        let amount_fixed = if draft.percent_mode { 0.0 } else { draft.value };
        if let Some(id) = &draft.editing {
            if let Some(t) = self.ws.tranches.iter_mut().find(|t| &t.id == id) {
                t.label = label.clone();
                t.percent = percent;
                t.amount_fixed = amount_fixed;
                t.trigger = draft.trigger;
                t.threshold = draft.threshold.clamp(0, 100);
                t.due_date = draft.due_date.trim().to_string();
                self.tranche_draft = TrancheDraft::default();
                self.commit_active();
                self.mark_changed();
                self.toast(format!("Tranche « {label} » mise à jour."));
            }
        } else {
            self.ws.tranches.push(Tranche {
                id: new_id("tr"),
                label: label.clone(),
                percent,
                amount_fixed,
                trigger: draft.trigger,
                threshold: draft.threshold.clamp(0, 100),
                due_date: draft.due_date.trim().to_string(),
                released: false,
                invoice_id: String::new(),
            });
            self.tranche_draft = TrancheDraft::default();
            self.commit_active();
            self.mark_changed();
            self.toast(format!("Tranche « {label} » ajoutée à l'échéancier."));
        }
    }

    fn delete_tranche(&mut self, id: &str) {
        if self.gestion.invoices.iter().any(|i| i.tranche_id == id) {
            self.billing_delete_armed = None;
            self.toast("Cette tranche est facturée : supprimez d'abord sa facture dans Gestion Plus.");
            return;
        }
        self.ws.tranches.retain(|t| t.id != id);
        if self.tranche_draft.editing.as_deref() == Some(id) {
            self.tranche_draft = TrancheDraft::default();
        }
        self.billing_delete_armed = None;
        self.commit_active();
        self.mark_changed();
        self.toast("Tranche supprimée de l'échéancier.");
    }

    fn apply_tranche_preset(&mut self, preset: &str) {
        if !self.ws.tranches.is_empty() {
            self.toast("Un échéancier existe déjà : ajoutez ou modifiez ses tranches.");
            return;
        }
        let parts: Vec<(&str, f64, i32)> = match preset {
            "50/50" => vec![("Acompte de 50 %", 50.0, 50), ("Solde à la livraison", 50.0, 100)],
            "20/30/30/20" => vec![
                ("Acompte de démarrage", 20.0, 20),
                ("Conception validée", 30.0, 50),
                ("Mise en production", 30.0, 80),
                ("Solde à la livraison", 20.0, 100),
            ],
            _ => vec![("Acompte de démarrage", 30.0, 30), ("À mi-parcours", 40.0, 70), ("Solde à la livraison", 30.0, 100)],
        };
        for (label, pct, threshold) in parts {
            self.ws.tranches.push(Tranche {
                id: new_id("tr"),
                label: label.into(),
                percent: pct,
                amount_fixed: 0.0,
                trigger: TrancheTrigger::Progress,
                threshold,
                due_date: String::new(),
                released: false,
                invoice_id: String::new(),
            });
        }
        self.commit_active();
        self.mark_changed();
        self.toast("Échéancier créé. Chaque tranche devient facturable à son seuil d'avancement.");
    }

    /// Delete an invoice from the shared ledger. The originating stage becomes
    /// billable again, so nothing is silently lost.
    pub fn delete_invoice(&mut self, id: &str) {
        let Some(inv) = self.gestion.invoices.iter().find(|i| i.id == id).cloned() else {
            return;
        };
        self.gestion.invoices.retain(|i| i.id != id);
        self.commit_active();
        for project in &mut self.projects {
            for t in &mut project.tranches {
                if t.invoice_id == id {
                    t.invoice_id.clear();
                    t.released = true;
                }
            }
        }
        for t in &mut self.ws.tranches {
            if t.invoice_id == id {
                t.invoice_id.clear();
                t.released = true;
            }
        }
        self.crm_delete_armed = None;
        self.mark_changed();
        self.toast(format!("Facture {} supprimée. La tranche « {} » redevient à facturer.", inv.number, inv.label));
    }
}
