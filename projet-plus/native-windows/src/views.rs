use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, DragValue, Frame, Id, Layout, Margin, Modal, Pos2, Rect, RichText, ScrollArea, Sense, Stroke,
    StrokeKind, TextEdit, Ui, Vec2,
};

use crate::model::*;
use crate::theme::*;
use crate::{form_label, parse_hex, truncate, App, ChartDim, ChartKind, ChartMeasure, CrmForm, CrmTab, SettingsSort, View};

/// One line of the Gantt list: a step plus the depth it is drawn at.
struct GanttRow {
    task: Task,
    depth: usize,
    child_count: usize,
    expanded: bool,
}

/// Depth-first list of the steps in `scope` (the whole project when empty),
/// folding the sub-steps of every collapsed step.
fn flatten_gantt(ws: &Workspace, scope: &str, hide_done: bool, collapsed: &[String], out: &mut Vec<GanttRow>) {
    fn walk(ws: &Workspace, parent: &str, depth: usize, hide_done: bool, collapsed: &[String], out: &mut Vec<GanttRow>) {
        if depth > 10 {
            return;
        }
        for child in ws.children(parent) {
            if hide_done && child.status == Status::Done {
                continue;
            }
            let kids = ws.child_count(&child.id);
            let expanded = !collapsed.iter().any(|c| c == &child.id);
            out.push(GanttRow { task: child.clone(), depth, child_count: kids, expanded });
            if expanded && kids > 0 {
                walk(ws, &child.id, depth + 1, hide_done, collapsed, out);
            }
        }
    }
    if scope.is_empty() {
        walk(ws, "", 0, hide_done, collapsed, out);
    } else if let Some(root) = ws.task(scope) {
        let kids = ws.child_count(scope);
        let expanded = !collapsed.iter().any(|c| c == scope);
        out.push(GanttRow { task: root.clone(), depth: 0, child_count: kids, expanded });
        if expanded && kids > 0 {
            walk(ws, scope, 1, hide_done, collapsed, out);
        }
    }
}

impl App {
    // -------------------------------------------------------------- portfolio

    /// All projects at once: aggregate indicators, then one card per project.
    /// The person asked to manage several projects at the same time, not to
    /// rename a single shared workspace, so each card is an independent
    /// Workspace with its own tasks, documents and budget.
    pub fn projects_view(&mut self, ui: &mut Ui, t: &Theme) {
        self.commit_active();
        let width = ui.available_width();
        let all: Vec<ProjectSummary> = self
            .projects
            .iter()
            .enumerate()
            .map(|(idx, p)| {
                let manager = self.people.iter().find(|m| m.id == p.manager_id).map(|m| (m.name.clone(), m.initials.clone(), m.color.clone()));
                let next = p.next_deadlines().first().map(|task| (task.title.clone(), task.end.clone()));
                ProjectSummary {
                    idx,
                    name: p.project_name.clone(),
                    description: p.project_description.clone(),
                    client: p.client_name.clone(),
                    reference: p.reference.clone(),
                    accent: p.accent.clone(),
                    progress: p.progress(),
                    open: p.open_count(),
                    done: p.done_count(),
                    total: p.root_tasks().len(),
                    budget: p.total_budget(),
                    consumed: p.consumed_budget(),
                    attention: p.attention_count(),
                    blocked: p.blocked_count(),
                    overdue: p.overdue_count(),
                    next,
                    manager,
                }
            })
            .collect();
        let count = all.len();
        let avg = if count == 0 { 0 } else { (all.iter().map(|p| p.progress as f64).sum::<f64>() / count as f64).round() as i32 };
        let budget: i64 = all.iter().map(|p| p.budget).sum();
        let consumed: i64 = all.iter().map(|p| p.consumed).sum();
        let attention: usize = all.iter().map(|p| p.attention).sum();
        let watched = all.iter().filter(|p| p.attention > 0).count();
        let mut risky: Vec<(usize, String, String, String, String, i32)> = self
            .projects
            .iter()
            .enumerate()
            .flat_map(|(idx, p)| {
                p.tasks
                    .iter()
                    .filter(|task| p.is_root(task))
                    .filter(|task| task.status != Status::Done && (task.progress < 40 || task.end.as_str() < DEMO_TODAY || p.is_blocked(task)))
                    .map(move |task| (idx, p.project_name.clone(), task.id.clone(), task.title.clone(), task.end.clone(), task.progress))
            })
            .collect();
        risky.sort_by(|a, b| a.4.cmp(&b.4).then(a.5.cmp(&b.5)));
        risky.truncate(6);
        let active_idx = self.active_project;
        let mut action: Option<PortfolioAction> = None;

        let mut scroll = ScrollArea::vertical()
            .id_salt("projects_scroll")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::AlwaysVisible);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("Tous les projets").font(semibold(24.0)).color(t.ink));
                    ui.label(RichText::new("Un portefeuille, des données séparées : passez de l'un à l'autre sans rien perdre.").font(regular(11.5)).color(t.muted));
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if primary_button(ui, t, "Nouveau projet", Some(Icon::Plus)).clicked() {
                        action = Some(PortfolioAction::NewProject);
                    }
                    ui.add_space(6.0);
                    if toggle_chip(ui, t, "À surveiller", self.portfolio_attention_only) {
                        self.portfolio_attention_only = !self.portfolio_attention_only;
                    }
                    ui.add_space(6.0);
                    search_field(ui, t, &mut self.portfolio_search, "Rechercher un projet", 190.0);
                });
            });
            ui.add_space(12.0);

            let gap = 10.0;
            let card_w = ((width - gap * 3.0) / 4.0).max(155.0);
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                stat_card(ui, t, card_w, "Projets", &count.to_string(), &format!("{watched} à surveiller · {} ouverts", all.iter().filter(|p| p.progress < 100).count()), Icon::Portfolio, Color32::from_rgb(238, 235, 252), Color32::from_rgb(112, 96, 170), 0.0, Color32::from_rgb(185, 166, 240));
                stat_card(ui, t, card_w, "Avancement moyen", &format!("{avg} %"), "moyenne des projets", Icon::Sparkle, Color32::from_rgb(234, 241, 255), Color32::from_rgb(84, 120, 200), avg as f32 / 100.0, Color32::from_rgb(127, 164, 235));
                stat_card(ui, t, card_w, "Budget global", &format_money(budget), &format!("{} consommé", format_money(consumed)), Icon::Chart, Color32::from_rgb(255, 243, 230), Color32::from_rgb(184, 122, 72), if budget == 0 { 0.0 } else { consumed as f32 / budget as f32 }, Color32::from_rgb(240, 178, 126));
                stat_card(ui, t, card_w, "Points d'attention", &attention.to_string(), &format!("{} projet(s) concerné(s)", watched), Icon::Warning, Color32::from_rgb(253, 235, 235), Color32::from_rgb(190, 95, 100), 0.0, Color32::from_rgb(228, 142, 142));
            });
            ui.add_space(12.0);

            let query = self.portfolio_search.trim().to_lowercase();
            let filtered: Vec<&ProjectSummary> = all
                .iter()
                .filter(|p| {
                    let hay = format!("{} {} {} {}", p.name, p.client, p.reference, p.description).to_lowercase();
                    (query.is_empty() || hay.contains(&query)) && (!self.portfolio_attention_only || p.attention > 0)
                })
                .collect();
            let cols = if width > 1000.0 { 3 } else if width > 660.0 { 2 } else { 1 };
            let project_w = ((width - gap * (cols as f32 - 1.0)) / cols as f32).max(260.0);
            for row in filtered.chunks(cols) {
                ui.horizontal_top(|ui| {
                    ui.spacing_mut().item_spacing.x = gap;
                    for project in row {
                        if let Some(a) = project_card(ui, t, project_w, project, active_idx == project.idx) {
                            action = Some(a);
                        }
                    }
                });
                ui.add_space(gap);
            }
            if filtered.is_empty() {
                let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 90.0), Sense::hover());
                glass_panel(ui.painter(), rect, t, 16, true);
                ui.painter().text(rect.center() - Vec2::new(0.0, 10.0), Align2::CENTER_CENTER, "Aucun projet ne correspond à cette recherche.", regular(12.0), t.muted);
                ui.painter().text(rect.center() + Vec2::new(0.0, 10.0), Align2::CENTER_CENTER, "Effacez la recherche ou créez un nouveau projet.", regular(9.5), t.faint);
            }

            ui.add_space(4.0);
            ui.horizontal(|ui| {
                ui.vertical(|ui| {
                    ui.label(RichText::new("À traiter en priorité").font(semibold(15.0)).color(t.ink));
                    ui.label(RichText::new("Tâches ouvertes de tous les projets, classées par échéance.").font(regular(9.8)).color(t.faint));
                });
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ghost_button(ui, t, "Voir tous les projets", Some(Icon::ArrowRight)).clicked() {
                        self.portfolio_search.clear();
                        self.portfolio_attention_only = false;
                    }
                });
            });
            ui.add_space(6.0);
            let risk_h = 48.0 + risky.len() as f32 * 40.0;
            let (risk_rect, _) = ui.allocate_exact_size(Vec2::new(width, risk_h), Sense::hover());
            glass_panel(ui.painter(), risk_rect, t, 16, true);
            if risky.is_empty() {
                ui.painter().text(risk_rect.center(), Align2::CENTER_CENTER, "Rien d'urgent : tous les projets sont sous contrôle.", regular(11.0), t.faint);
            } else {
                let mut y = risk_rect.top() + 16.0;
                for (idx, project, task_id, title, end, progress) in &risky {
                    let row = Rect::from_min_size(Pos2::new(risk_rect.left() + 12.0, y), Vec2::new(width - 24.0, 36.0));
                    let accent = parse_hex(all.get(*idx).map(|p| p.accent.as_str()).unwrap_or("#B9A6F0"));
                    let resp = ui.interact(row, Id::new(("risk_row", idx, task_id)), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
                    if resp.hovered() {
                        ui.painter().rect_filled(row, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 145));
                    }
                    ui.painter().circle_filled(Pos2::new(row.left() + 12.0, row.center().y), 5.0, accent);
                    ui.painter().text(Pos2::new(row.left() + 26.0, row.center().y - 7.0), Align2::LEFT_CENTER, truncate(title, 58), regular(10.5), t.ink);
                    ui.painter().text(Pos2::new(row.left() + 26.0, row.center().y + 8.0), Align2::LEFT_CENTER, format!("{} · {} % · {}", truncate(project, 24), progress, if end.is_empty() { "sans date" } else { end }), regular(8.6), t.faint);
                    ui.painter().text(Pos2::new(row.right() - 8.0, row.center().y), Align2::RIGHT_CENTER, "Ouvrir →", regular(9.0), t.accent.ink);
                    if resp.clicked() {
                        action = Some(PortfolioAction::OpenTask(*idx, task_id.clone()));
                    }
                    y += 40.0;
                }
            }
            ui.add_space(8.0);
        });

        match action {
            Some(PortfolioAction::Open(idx)) => {
                self.switch_project(idx);
                self.go(View::Dashboard);
            }
            Some(PortfolioAction::Edit(idx)) => self.open_project_edit(idx),
            Some(PortfolioAction::Duplicate(idx)) => self.duplicate_project(idx),
            Some(PortfolioAction::Delete(idx)) => {
                self.delete_project = Some(idx);
                self.modal = crate::ModalKind::ConfirmDeleteProject;
            }
            Some(PortfolioAction::NewProject) => self.apply_action(crate::MenuAction::NewProject),
            Some(PortfolioAction::OpenTask(idx, task_id)) => {
                if idx != self.active_project {
                    self.switch_project(idx);
                }
                self.open_task(&task_id);
            }
            None => {}
        }
    }

    // ---------------------------------------------------------------- dashboard

    pub fn dashboard(&mut self, ui: &mut Ui, t: &Theme) {
        let w = ui.available_width();
        let mut dash_scroll = ScrollArea::vertical()
            .id_salt("dashboard_scroll")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::AlwaysVisible);
        if self.screenshot_path.is_some() {
            dash_scroll = dash_scroll.vertical_scroll_offset(0.0);
        }
        dash_scroll
            .show(ui, |ui| {
                ui.set_width(w);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Tableau de bord").font(semibold(24.0)).color(t.ink));
                        ui.label(RichText::new("Le pouls du projet, en un coup d'œil.").font(regular(11.5)).color(t.muted));
                        ui.add_space(3.0);
                        ui.horizontal(|ui| {
                            let manager = self.people.iter().find(|p| p.id == self.ws.manager_id).cloned();
                            if let Some(m) = manager {
                                let (r, _) = ui.allocate_exact_size(Vec2::new(20.0, 20.0), Sense::hover());
                                ui.painter().circle_filled(r.center(), 9.0, parse_hex(&m.color));
                                ui.painter().text(r.center(), Align2::CENTER_CENTER, &m.initials, semibold(6.5), Color32::from_rgb(70, 62, 88));
                                ui.label(RichText::new(format!("{} · {}", m.name, m.role)).font(regular(9.2)).color(t.muted));
                                ui.add_space(6.0);
                            }
                            if !self.ws.client_name.trim().is_empty() {
                                chip(ui, &format!("Client · {}", self.ws.client_name), t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 150));
                            }
                            if !self.ws.reference.trim().is_empty() {
                                chip(ui, &self.ws.reference, t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 120));
                            }
                            chip(ui, &format!("{} % réalisé", self.ws.progress()), t.accent.ink, t.accent.soft);
                            // The project module also states its own PGI connections,
                            // so it never looks like a stand-alone tool.
                            let (links, missing, _) = self.pgi_module_status(crate::pgi::SuiteModule::Projet);
                            chip(
                                ui,
                                &if missing > 0 { format!("PGI Plus · {links} liens · {missing} à relier") } else { format!("PGI Plus · {links} liens") },
                                t.muted,
                                Color32::from_rgba_unmultiplied(255, 255, 255, 150),
                            );
                        });
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, "Personnaliser", Some(Icon::Settings)).clicked() {
                            self.settings_tab = crate::SettingsTab::Project;
                            self.modal = crate::ModalKind::Settings;
                        }
                        if ghost_button(ui, t, "Voir la timeline", Some(Icon::Timeline)).clicked() {
                            self.go(View::Gantt);
                        }
                    });
                });
                ui.add_space(12.0);

                let prog = self.ws.progress();
                let done = self.ws.done_count();
                let total = self.ws.root_tasks().len();
                let consumed = self.ws.consumed_budget();
                let budget = self.ws.total_budget();
                let attention = self.ws.attention_count();
                let blocked = self.ws.blocked_count();
                let overdue = self.ws.overdue_count();
                // Original: DashboardView.tsx lines 86-121. Both curves are
                // recomputed from the tasks, not stored as fixed arrays.
                let today_index = days_between(PROJECT_START, DEMO_TODAY) as f32 / 7.0;
                let week_dates: Vec<String> = (0..8).map(|i| add_days(PROJECT_START, i * 7)).collect();
                let planned: Vec<f32> = week_dates.iter().map(|d| self.ws.planned_at(d) as f32).collect();
                let mut actual_points: Vec<(f32, f32)> = week_dates
                    .iter()
                    .enumerate()
                    .filter(|(_, d)| days_between(PROJECT_START, d) <= days_between(PROJECT_START, DEMO_TODAY))
                    .map(|(i, d)| (i as f32, self.ws.actual_at(d) as f32))
                    .collect();
                if actual_points.last().map(|(i, _)| *i < today_index).unwrap_or(true) {
                    actual_points.push((today_index, self.ws.actual_at(DEMO_TODAY) as f32));
                }
                let delta = self.ws.weekly_gain();

                let gap = 10.0;
                let card_w = ((w - gap * 3.0) / 4.0).max(160.0);
                ui.horizontal(|ui| {
                    ui.spacing_mut().item_spacing.x = gap;
                    stat_card(ui, t, card_w, "Avancement global", &format!("{prog} %"), &format!("+{} points cette semaine", delta.max(0)), Icon::Sparkle, Color32::from_rgb(234, 241, 255), Color32::from_rgb(84, 120, 200), prog as f32 / 100.0, Color32::from_rgb(127, 164, 235));
                    stat_card(ui, t, card_w, "Tâches terminées", &format!("{done} / {total}"), &format!("{} tâches encore ouvertes", total - done), Icon::Check, Color32::from_rgb(232, 247, 239), Color32::from_rgb(70, 150, 120), if total == 0 { 0.0 } else { done as f32 / total as f32 }, Color32::from_rgb(123, 196, 166));
                    stat_card(ui, t, card_w, "Budget consommé", &format_money(consumed), &format!("sur {} planifiés", format_money(budget)), Icon::Chart, Color32::from_rgb(255, 243, 230), Color32::from_rgb(184, 122, 72), if budget == 0 { 0.0 } else { consumed as f32 / budget as f32 }, Color32::from_rgb(240, 178, 126));
                    stat_card(ui, t, card_w, "Points d'attention", &attention.to_string(), &format!("{} bloquée{} · {} en retard", blocked, if blocked > 1 { "s" } else { "" }, overdue), Icon::Warning, Color32::from_rgb(253, 235, 235), Color32::from_rgb(190, 95, 100), 0.0, Color32::from_rgb(228, 142, 142));
                });
                ui.add_space(12.0);

                // row: progress chart + status donut
                let main_w = w;
                let left_w = (main_w * 0.655).max(380.0);
                let right_w = (main_w - left_w - 10.0).max(240.0);
                ui.horizontal_top(|ui| {
                    ui.allocate_ui_with_layout(Vec2::new(left_w, 306.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(left_w, 306.0), |ui| {
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    ui.label(RichText::new("Avancement du projet").font(semibold(13.0)).color(t.ink));
                                    ui.label(RichText::new("Réalisé comparé au plan de charge").font(regular(9.5)).color(t.faint));
                                });
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    legend_dot(ui, t, Color32::from_rgb(147, 159, 178), "Planifié");
                                    legend_dot(ui, t, t.accent.deep, "Réalisé");
                                });
                            });
                            ui.add_space(6.0);
                            line_chart(ui, t, &planned, &actual_points);
                        });
                    });
                    ui.add_space(10.0);
                    ui.allocate_ui_with_layout(Vec2::new(right_w, 306.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(right_w, 306.0), |ui| {
                            ui.label(RichText::new("Répartition par statut").font(semibold(13.0)).color(t.ink));
                            ui.label(RichText::new("Toutes les tâches du projet").font(regular(9.5)).color(t.faint));
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                let counts = [self.ws.count_status(Status::Backlog), self.ws.count_status(Status::Todo), self.ws.count_status(Status::Doing), self.ws.count_status(Status::Done)];
                                donut_chart(ui, t, 150.0, total, counts);
                                ui.add_space(6.0);
                                ui.vertical(|ui| {
                                    ui.add_space(18.0);
                                    for st in Status::ALL {
                                        let n = self.ws.count_status(st);
                                        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width().min(150.0), 25.0), Sense::hover());
                                        ui.painter().circle_filled(Pos2::new(rect.left() + 8.0, rect.center().y), 4.0, t.status[st.order()]);
                                        ui.painter().text(Pos2::new(rect.left() + 20.0, rect.center().y), Align2::LEFT_CENTER, self.ws.status_name(st), regular(10.5), t.muted);
                                        ui.painter().text(Pos2::new(rect.right() - 6.0, rect.center().y), Align2::RIGHT_CENTER, n.to_string(), semibold(11.0), t.ink);
                                    }
                                });
                            });
                        });
                    });
                });
                ui.add_space(12.0);

                // row: deadlines + workload
                ui.horizontal_top(|ui| {
                    ui.allocate_ui_with_layout(Vec2::new(left_w, 300.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(left_w, 300.0), |ui| {
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    ui.label(RichText::new("Prochaines échéances").font(semibold(13.0)).color(t.ink));
                                    ui.label(RichText::new("Les cinq prochaines étapes").font(regular(9.5)).color(t.faint));
                                });
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    if ghost_button(ui, t, "Tout voir", Some(Icon::ArrowRight)).clicked() {
                                        self.go(View::Table);
                                    }
                                });
                            });
                            ui.add_space(2.0);
                            let deadlines: Vec<Task> = self.ws.next_deadlines().into_iter().cloned().collect();
                            if deadlines.is_empty() {
                                ui.label(RichText::new("Aucune échéance pour le moment. Créez une première tâche.").font(regular(10.0)).color(t.faint));
                            }
                            for task in deadlines {
                                let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 40.0), Sense::click());
                                if resp.hovered() {
                                    ui.painter().rect_filled(rect, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 110));
                                }
                                ui.painter().text(Pos2::new(rect.left() + 6.0, rect.center().y), Align2::LEFT_CENTER, fmt_short(&task.end), semibold(10.0), t.accent.ink);
                                ui.painter().text(Pos2::new(rect.left() + 70.0, rect.center().y - 8.0), Align2::LEFT_CENTER, truncate(&task.title, 40), regular(10.5), t.ink);
                                ui.painter().circle_filled(Pos2::new(rect.left() + 76.0, rect.center().y + 9.0), 3.5, t.status[task.status.order()]);
                                ui.painter().text(Pos2::new(rect.left() + 86.0, rect.center().y + 9.0), Align2::LEFT_CENTER, format!("{} · {}", self.ws.status_name(task.status), task.tag), regular(8.8), t.faint);
                                if let Some(p) = self.people.iter().find(|p| p.id == task.assignee) {
                                    ui.painter().circle_filled(Pos2::new(rect.right() - 17.0, rect.center().y), 11.0, parse_hex(&p.color));
                                    ui.painter().text(Pos2::new(rect.right() - 17.0, rect.center().y), Align2::CENTER_CENTER, &p.initials, semibold(8.0), Color32::from_rgb(70, 62, 88));
                                }
                                if resp.clicked() {
                                    self.open_task(&task.id);
                                }
                            }
                        });
                    });
                    ui.add_space(10.0);
                    ui.allocate_ui_with_layout(Vec2::new(right_w, 300.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(right_w, 300.0), |ui| {
                            ui.label(RichText::new("Charge de l'équipe").font(semibold(13.0)).color(t.ink));
                            ui.label(RichText::new("Tâches ouvertes par personne").font(regular(9.5)).color(t.faint));
                            ui.add_space(4.0);
                            let workload = self.ws.workload(&self.people);
                            let max = workload.iter().map(|(_, n)| *n).max().unwrap_or(1).max(1);
                            for (p, n) in workload.iter().take(5) {
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(Vec2::splat(22.0), Sense::hover());
                                    ui.painter().circle_filled(r.center(), 10.0, parse_hex(&p.color));
                                    ui.painter().text(r.center(), Align2::CENTER_CENTER, &p.initials, semibold(7.5), Color32::from_rgb(70, 62, 88));
                                    ui.add_space(2.0);
                                    ui.label(RichText::new(p.name.split_whitespace().next().unwrap_or("")).font(regular(9.8)).color(t.muted));
                                    let bar_w = (ui.available_width() - 32.0).max(60.0);
                                    crate::theme::progress(ui, t, *n as f32 / max as f32, t.accent.deep, bar_w, 6.0);
                                    ui.add_space(4.0);
                                    ui.label(RichText::new(n.to_string()).font(semibold(10.0)).color(t.ink));
                                });
                            }
                            ui.add_space(6.0);
                            ui.label(RichText::new("Rééquilibrez la charge en réassignant une tâche depuis le Kanban.").font(regular(8.8)).color(t.faint));
                        });
                    });
                });
                ui.add_space(12.0);

                // row: activity + meeting
                ui.horizontal_top(|ui| {
                    ui.allocate_ui_with_layout(Vec2::new(left_w, 264.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(left_w, 264.0), |ui| {
                            ui.label(RichText::new("Activité récente").font(semibold(13.0)).color(t.ink));
                            ui.label(RichText::new("Les dernières modifications").font(regular(9.5)).color(t.faint));
                            ui.add_space(3.0);
                            let mut recent: Vec<Task> = self.ws.tasks.clone();
                            recent.sort_by(|a, b| b.updated_at.cmp(&a.updated_at));
                            for task in recent.iter().take(4) {
                                let person = self.people.iter().find(|p| p.id == task.assignee).cloned();
                                let (ini, color, first) = person
                                    .map(|p| (p.initials.clone(), p.color.clone(), p.name.split_whitespace().next().unwrap_or("").to_string()))
                                    .unwrap_or_else(|| ("—".into(), "#E7E3EF".into(), "Quelqu'un".into()));
                                let mins = ((now_ms() - task.updated_at).max(0)) / 60_000;
                                let when = if mins < 2 {
                                    "à l'instant".to_string()
                                } else if mins < 60 {
                                    format!("il y a {mins} min")
                                } else if mins < 1440 {
                                    format!("il y a {} h", mins / 60)
                                } else {
                                    format!("il y a {} j", mins / 1440)
                                };
                                let action = if task.status == Status::Done {
                                    format!("a terminé « {} »", truncate(&task.title, 38))
                                } else if task.progress > 0 {
                                    format!("a avancé « {} » à {} %", truncate(&task.title, 36), task.progress)
                                } else {
                                    format!("a planifié « {} »", truncate(&task.title, 36))
                                };
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(Vec2::splat(24.0), Sense::hover());
                                    ui.painter().circle_filled(r.center(), 11.0, parse_hex(&color));
                                    ui.painter().text(r.center(), Align2::CENTER_CENTER, ini, semibold(7.5), Color32::from_rgb(70, 62, 88));
                                    ui.add_space(2.0);
                                    ui.vertical(|ui| {
                                        ui.horizontal(|ui| {
                                            ui.label(RichText::new(first).font(semibold(9.8)).color(t.ink));
                                            ui.label(RichText::new(action).font(regular(9.5)).color(t.muted));
                                        });
                                        ui.label(RichText::new(when).font(regular(8.2)).color(t.faint));
                                    });
                                });
                                ui.add_space(2.0);
                            }
                        });
                    });
                    ui.add_space(10.0);
                    ui.allocate_ui_with_layout(Vec2::new(right_w, 264.0), Layout::top_down(Align::Min), |ui| {
                        card(ui, t, Vec2::new(right_w, 264.0), |ui| {
                            ui.horizontal(|ui| {
                                ui.vertical(|ui| {
                                    ui.label(RichText::new("Avancement par étape").font(semibold(13.0)).color(t.ink));
                                    ui.label(RichText::new("La moyenne réelle de chaque colonne").font(regular(9.5)).color(t.faint));
                                });
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    chip(ui, &format!("{} tâches", total), t.accent.ink, t.accent.soft);
                                });
                            });
                            ui.add_space(8.0);
                            for st in Status::ALL {
                                let n = self.ws.count_status(st);
                                let avg = self.ws.avg_progress_status(st);
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(Vec2::new(12.0, 12.0), Sense::hover());
                                    ui.painter().circle_filled(r.center(), 4.0, t.status[st.order()]);
                                    ui.add_space(2.0);
                                    ui.label(RichText::new(self.ws.status_name(st)).font(regular(9.5)).color(t.muted));
                                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                        ui.label(RichText::new(format!("{n} · {avg} %")).font(semibold(9.0)).color(t.ink));
                                    });
                                });
                                let bar_w = ui.available_width().max(80.0);
                                crate::theme::progress(ui, t, avg as f32 / 100.0, t.status[st.order()], bar_w, 5.0);
                                ui.add_space(4.0);
                            }
                            ui.add_space(2.0);
                            ui.horizontal(|ui| {
                                if ghost_button(ui, t, "Ouvrir le Kanban", Some(Icon::Board)).clicked() {
                                    self.go(View::Kanban);
                                }
                            });
                            ui.label(RichText::new(format!("{} % global · {} tâche(s) terminée(s)", prog, done)).font(regular(8.8)).color(t.faint));
                        });
                    });
                });
                ui.add_space(12.0);
            });
    }

    // ------------------------------------------------------------------- kanban

    pub fn kanban_view(&mut self, ui: &mut Ui, t: &Theme) {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Tableau Kanban").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new("Glissez une carte pour changer son statut. Cliquez sur le nom d'une catégorie pour la renommer.").font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Exporter", Some(Icon::Download)).clicked() {
                    self.export_copy();
                }
            });
        });
        ui.add_space(8.0);
        // toolbar
        ui.horizontal(|ui| {
            let search_w = (ui.available_width() * 0.40).clamp(180.0, 330.0);
            search_field(ui, t, &mut self.kanban.search, "Rechercher une tâche…", search_w);
            ui.add_space(4.0);
            let mut all = !self.kanban.mine_only;
            if pill(ui, t, "Toutes", !self.kanban.mine_only, true).clicked() {
                all = true;
            }
            if pill(ui, t, "Mes tâches", self.kanban.mine_only, true).clicked() {
                all = false;
            }
            self.kanban.mine_only = !all;
            ui.add_space(4.0);
            let prio_label = self.kanban.priority.map(|p| p.label()).unwrap_or("Toutes priorités");
            egui::ComboBox::from_id_salt("kanban_prio")
                .selected_text(prio_label)
                .width(145.0)
                .show_ui(ui, |ui| {
                    if ui.selectable_label(self.kanban.priority.is_none(), "Toutes priorités").clicked() {
                        self.kanban.priority = None;
                    }
                    for p in Priority::ALL {
                        if ui.selectable_label(self.kanban.priority == Some(p), p.label()).clicked() {
                            self.kanban.priority = Some(p);
                        }
                    }
                });
            egui::ComboBox::from_id_salt("kanban_sort")
                .selected_text(match self.kanban.sort {
                    SettingsSort::Due => "Échéance",
                    SettingsSort::Priority => "Priorité",
                    SettingsSort::Progress => "Avancement",
                })
                .width(112.0)
                .show_ui(ui, |ui| {
                    ui.selectable_value(&mut self.kanban.sort, SettingsSort::Due, "Échéance");
                    ui.selectable_value(&mut self.kanban.sort, SettingsSort::Priority, "Priorité");
                    ui.selectable_value(&mut self.kanban.sort, SettingsSort::Progress, "Avancement");
                });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new(format!("{} tâches", self.filtered_kanban_count())).font(regular(9.5)).color(t.faint));
            });
        });
        ui.add_space(8.0);

        let me = self.ws.manager_id.clone();
        let mut tasks: Vec<Task> = self
            .ws
            .tasks
            .iter()
            .filter(|task| !self.kanban.mine_only || task.assignee == me)
            .filter(|task| self.kanban.priority.map(|p| task.priority == p).unwrap_or(true))
            .filter(|task| {
                let q = self.kanban.search.trim().to_lowercase();
                if q.is_empty() {
                    return true;
                }
                let person = self.people.iter().find(|p| p.id == task.assignee).map(|p| p.name.clone()).unwrap_or_default();
                task.title.to_lowercase().contains(&q) || task.tag.to_lowercase().contains(&q) || person.to_lowercase().contains(&q)
            })
            .cloned()
            .collect();
        tasks.sort_by(|a, b| match self.kanban.sort {
            SettingsSort::Priority => b.priority.rank().cmp(&a.priority.rank()),
            SettingsSort::Progress => b.progress.cmp(&a.progress),
            SettingsSort::Due => a.end.cmp(&b.end),
        });
        let total_w = (ui.ctx().screen_rect().width() - 360.0).clamp(880.0, 1800.0);
        let col_gap = 10.0;
        let col_w = ((total_w - col_gap * 3.0) / 4.0).max(215.0);
        let mut cols: Vec<(Status, Rect)> = Vec::new();
        let mut open_after: Option<String> = None;
        let mut drag_started: Option<String> = None;
        ScrollArea::horizontal().auto_shrink([false, false]).show(ui, |ui| {
            ui.horizontal_top(|ui| {
                for st in Status::ALL {
                    ui.allocate_ui_with_layout(Vec2::new(col_w, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                        ui.set_width(col_w);
                        ui.set_max_width(col_w);
                        let body_h = ui.available_height().max(250.0);
                        let (rect, _) = ui.allocate_exact_size(Vec2::new(col_w, body_h), Sense::hover());
                        cols.push((st, rect));
                        let hovered_col = self.kanban.drag.is_some() && self.kanban.hover_column == Some(st);
                        let col_fill = if hovered_col {
                            Color32::from_rgb(224, 214, 247)
                        } else {
                            Color32::from_rgb(237, 232, 250)
                        };
                        ui.painter().rect_filled(rect.translate(Vec2::new(0.0, 2.0)), CornerRadius::same(14), Color32::from_rgba_unmultiplied(70, 58, 105, 18));
                        ui.painter().rect_filled(rect, CornerRadius::same(14), col_fill);
                        ui.painter().rect_stroke(
                            rect,
                            CornerRadius::same(14),
                            Stroke::new(if hovered_col { 1.8 } else { 1.0 }, if hovered_col { t.accent.deep } else { Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 58) }),
                            StrokeKind::Inside,
                        );
                        let inner = rect.shrink2(Vec2::new(10.0, 9.0));
                        ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
                            ui.set_clip_rect(ui.clip_rect().intersect(inner));
                            ui.horizontal(|ui| {
                                ui.painter().circle_filled(Pos2::new(ui.cursor().left() + 5.0, ui.cursor().top() + 9.0), 4.5, t.status[st.order()]);
                                ui.add_space(14.0);
                                if self.kanban.renaming == Some(st) {
                                    let resp = ui.add(
                                        TextEdit::singleline(&mut self.kanban.rename_text)
                                            .id_salt(("kanban_rename", st.key()))
                                            .font(semibold(11.0))
                                            .desired_width((col_w - 112.0).max(58.0))
                                            .margin(Vec2::new(5.0, 2.0)),
                                    );
                                    ui.painter().rect_stroke(
                                        resp.rect.expand(2.0),
                                        CornerRadius::same(7),
                                        Stroke::new(1.4_f32, t.accent.deep),
                                        StrokeKind::Inside,
                                    );
                                    if self.kanban.rename_focus {
                                        resp.request_focus();
                                        self.kanban.rename_focus = false;
                                    }
                                    let escape = ui.input(|i| i.key_pressed(egui::Key::Escape));
                                    let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
                                    let commit = enter || (resp.lost_focus() && !escape);
                                    if escape {
                                        self.kanban.renaming = None;
                                        self.kanban.rename_text.clear();
                                    } else if commit {
                                        let candidate = self.kanban.rename_text.clone();
                                        let old = self.ws.status_name(st).to_string();
                                        match self.ws.validate_status_name(st, &candidate) {
                                            Ok(cleaned) if cleaned == old => {
                                                self.kanban.renaming = None;
                                            }
                                            Ok(cleaned) => {
                                                self.snapshot();
                                                if self.ws.rename_status(st, &cleaned).is_ok() {
                                                    self.kanban.renaming = None;
                                                    self.mark_changed();
                                                    self.toast(format!("Catégorie renommée en « {cleaned} »."));
                                                }
                                            }
                                            Err(e) => {
                                                self.toast(e);
                                                self.kanban.rename_focus = true;
                                            }
                                        }
                                    }
                                } else {
                                    let name = self.ws.status_name(st).to_string();
                                    let label = ui.add(
                                        egui::Label::new(RichText::new(name).font(semibold(11.5)).color(t.ink))
                                            .sense(Sense::click())
                                            .truncate(),
                                    );
                                    if label.hovered() {
                                        paint_icon(ui.painter(), Pos2::new(label.rect.right() + 9.0, label.rect.center().y), 5.0, Icon::Pencil, t.faint);
                                    }
                                    if label.on_hover_text("Cliquez sur le nom pour renommer cette catégorie").clicked() {
                                        self.kanban.renaming = Some(st);
                                        self.kanban.rename_text = self.ws.status_name(st).to_string();
                                        self.kanban.rename_focus = true;
                                    }
                                }
                                let count = tasks.iter().filter(|x| x.status == st).count();
                                ui.label(RichText::new(count.to_string()).font(regular(9.5)).color(t.faint));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    if icon_button(ui, t, Icon::Plus, 10.0, false).clicked() {
                                        self.kanban.compose = Some(st);
                                        self.kanban.compose_text.clear();
                                    }
                                });
                            });
                            ui.add_space(4.0);
                            ScrollArea::vertical()
                                .id_salt(("kanban_col", st.key()))
                                .auto_shrink([false, false])
                                .max_height(body_h - 50.0)
                                .show(ui, |ui| {
                                    ui.set_width(ui.available_width());
                                    for task in tasks.iter().filter(|x| x.status == st) {
                                        let person = self.people.iter().find(|p| p.id == task.assignee);
                                        let parent_title = if task.parent.is_empty() { None } else { self.ws.task(&task.parent).map(|p| p.title.clone()) };
                                        let (card_rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 124.0), Sense::click_and_drag());
                                        let resp = match &parent_title {
                                            Some(parent) => resp.on_hover_text(format!("Sous-étape de « {parent} »\n{}", task.title)),
                                            None => resp,
                                        };
                                        let hovered = resp.hovered();
                                        ui.painter().rect_filled(card_rect.translate(Vec2::new(0.0, 3.0)), CornerRadius::same(12), Color32::from_rgba_unmultiplied(70, 58, 105, 34));
                                        ui.painter().rect_filled(
                                            card_rect,
                                            CornerRadius::same(12),
                                            if hovered { Color32::from_rgb(255, 254, 255) } else { Color32::from_rgb(255, 253, 255) },
                                        );
                                        ui.painter().rect_stroke(card_rect, CornerRadius::same(12), Stroke::new(1.0, Color32::from_rgba_unmultiplied(t.accent.color.r(), t.accent.color.g(), t.accent.color.b(), 110)), StrokeKind::Inside);
                                        let (tag_fg, tag_bg) = t.tag(&task.tag);
                                        chip_abs(ui, Pos2::new(card_rect.left() + 10.0, card_rect.top() + 9.0), &task.tag, tag_fg, tag_bg);
                                        let pf = t.priority[task.priority.rank() as usize];
                                        ui.painter().circle_filled(Pos2::new(card_rect.right() - 62.0, card_rect.top() + 19.0), 3.0, pf);
                                        ui.painter().text(Pos2::new(card_rect.right() - 55.0, card_rect.top() + 19.0), Align2::LEFT_CENTER, task.priority.label(), regular(8.5), pf);
                                        let card_title = if parent_title.is_some() { format!("↳ {}", task.title) } else { task.title.clone() };
                                        ui.painter().text(Pos2::new(card_rect.left() + 10.0, card_rect.top() + 40.0), Align2::LEFT_CENTER, truncate(&card_title, 28), semibold(11.0), t.ink);
                                        // Avancement : toujours visible, y compris à 0 % et à 100 %.
                                        {
                                            let bar = Rect::from_min_size(Pos2::new(card_rect.left() + 10.0, card_rect.top() + 62.0), Vec2::new(card_rect.width() - 58.0, 6.0));
                                            ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 30));
                                            let pct = task.progress.clamp(0, 100) as f32 / 100.0;
                                            if pct > 0.0 {
                                                ui.painter().rect_filled(
                                                    Rect::from_min_size(bar.min, Vec2::new(bar.width() * pct, 6.0)),
                                                    CornerRadius::same(3),
                                                    if task.status == Status::Done { t.status[3] } else { pf },
                                                );
                                            }
                                            ui.painter().text(Pos2::new(card_rect.right() - 10.0, card_rect.top() + 65.0), Align2::RIGHT_CENTER, format!("{} %", task.progress.clamp(0, 100)), semibold(8.5), if task.progress > 0 { t.accent.ink } else { t.faint });
                                        }
                                        let mut meta_x = card_rect.left() + 14.0;
                                        if !task.deps.is_empty() {
                                            paint_icon(ui.painter(), Pos2::new(meta_x, card_rect.top() + 82.0), 6.0, Icon::Link, t.faint);
                                            ui.painter().text(Pos2::new(meta_x + 9.0, card_rect.top() + 82.0), Align2::LEFT_CENTER, format!("{} ant.", task.deps.len()), regular(8.0), t.faint);
                                            meta_x += 46.0;
                                        }
                                        if !task.attachments.is_empty() {
                                            paint_icon(ui.painter(), Pos2::new(meta_x, card_rect.top() + 82.0), 6.0, Icon::Clip, t.faint);
                                            ui.painter().text(Pos2::new(meta_x + 9.0, card_rect.top() + 82.0), Align2::LEFT_CENTER, format!("{} doc{}", task.attachments.len(), if task.attachments.len() > 1 { "s" } else { "" }), regular(8.0), t.faint);
                                            meta_x += 46.0;
                                        }
                                        if !task.gp.is_empty() {
                                            let gp_chip = Rect::from_min_size(Pos2::new(meta_x, card_rect.top() + 75.0), Vec2::new(66.0, 15.0));
                                            ui.painter().rect_filled(gp_chip, CornerRadius::same(6), t.accent.soft);
                                            paint_icon(ui.painter(), Pos2::new(gp_chip.left() + 8.0, gp_chip.center().y), 5.5, Icon::Link, t.accent.ink);
                                            ui.painter().text(Pos2::new(gp_chip.left() + 17.0, gp_chip.center().y), Align2::LEFT_CENTER, "Gestion +", semibold(7.2), t.accent.ink);
                                        }
                                        if let Some(p) = person {
                                            ui.painter().circle_filled(Pos2::new(card_rect.left() + 18.0, card_rect.bottom() - 16.0), 9.0, parse_hex(&p.color));
                                            ui.painter().text(Pos2::new(card_rect.left() + 18.0, card_rect.bottom() - 16.0), Align2::CENTER_CENTER, &p.initials, semibold(6.8), Color32::from_rgb(70, 62, 88));
                                        }
                                        paint_icon(ui.painter(), Pos2::new(card_rect.left() + 40.0, card_rect.bottom() - 16.0), 6.0, Icon::Calendar, t.faint);
                                        ui.painter().text(Pos2::new(card_rect.left() + 49.0, card_rect.bottom() - 16.0), Align2::LEFT_CENTER, fmt_short(&task.end), regular(8.5), t.muted);
                                        // Treated notes at a glance: green when every note is ticked.
                                        let (notes_done, notes_total) = task.note_stats();
                                        if notes_total > 0 {
                                            let note_color = if notes_done == notes_total { Color32::from_rgb(38, 140, 100) } else { t.faint };
                                            paint_icon(ui.painter(), Pos2::new(card_rect.right() - 52.0, card_rect.bottom() - 16.0), 6.0, Icon::Check, note_color);
                                            ui.painter().text(
                                                Pos2::new(card_rect.right() - 43.0, card_rect.bottom() - 16.0),
                                                Align2::LEFT_CENTER,
                                                format!("{notes_done}/{notes_total}"),
                                                regular(8.5),
                                                note_color,
                                            );
                                        }
                                        paint_icon(ui.painter(), Pos2::new(card_rect.right() - 14.0, card_rect.bottom() - 16.0), 7.0, Icon::Drag, t.faint);
                                        if resp.drag_started() {
                                            drag_started = Some(task.id.clone());
                                        }
                                        if resp.clicked() {
                                            open_after = Some(task.id.clone());
                                        }
                                        ui.add_space(7.0);
                                    }
                                    if self.kanban.compose == Some(st) {
                                        let (comp_rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 112.0), Sense::hover());
                                        ui.painter().rect_filled(comp_rect, CornerRadius::same(11), Color32::from_rgba_unmultiplied(255, 255, 255, 235));
                                        ui.painter().rect_stroke(comp_rect, CornerRadius::same(11), Stroke::new(1.0, t.accent.color), StrokeKind::Inside);
                                        let mut add = false;
                                        let mut cancel = false;
                                        ui.scope_builder(egui::UiBuilder::new().max_rect(comp_rect.shrink2(Vec2::new(9.0, 8.0))), |ui| {
                                            let edit = ui.add(
                                                TextEdit::multiline(&mut self.kanban.compose_text)
                                                    .desired_rows(2)
                                                    .hint_text("Titre de la tâche…")
                                                    .desired_width(f32::INFINITY)
                                                    .frame(false),
                                            );
                                            if self.kanban.compose_text.is_empty() {
                                                edit.request_focus();
                                            }
                                            ui.horizontal(|ui| {
                                                if small_primary(ui, t, "Ajouter").clicked() {
                                                    add = true;
                                                }
                                                if small_text(ui, t, "Annuler").clicked() {
                                                    cancel = true;
                                                }
                                            });
                                        });
                                        if add && !self.kanban.compose_text.trim().is_empty() {
                                            let mut task = Task::new(st);
                                            task.title = self.kanban.compose_text.trim().to_string();
                                            task.assignee = if self.people.iter().any(|p| p.id == self.ws.manager_id) {
                                                self.ws.manager_id.clone()
                                            } else {
                                                self.people.first().map(|p| p.id.clone()).unwrap_or_else(|| "u1".into())
                                            };
                                            self.snapshot();
                                            self.ws.tasks.push(task);
                                            self.kanban.compose_text.clear();
                                            self.kanban.compose = None;
                                            self.toast("Tâche ajoutée.");
                                        }
                                        if cancel {
                                            self.kanban.compose = None;
                                            self.kanban.compose_text.clear();
                                        }
                                    } else if tasks.iter().all(|x| x.status != st) {
                                        ui.vertical_centered(|ui| {
                                            ui.add_space(16.0);
                                            ui.label(RichText::new("Aucune tâche ici.").font(regular(10.0)).color(t.faint));
                                            if small_text(ui, t, "+ Ajouter une tâche").clicked() {
                                                self.kanban.compose = Some(st);
                                                self.kanban.compose_text.clear();
                                            }
                                        });
                                    }
                                });
                        });
                    });
                    ui.add_space(col_gap);
                }
            });
        });
        if let Some(id) = drag_started {
            self.kanban.drag = Some(id);
        }
        let (pointer, released) = ui.ctx().input(|i| (i.pointer.interact_pos(), i.pointer.any_released()));
        if let Some(pos) = pointer {
            if self.kanban.drag.is_some() {
                self.kanban.hover_column = cols.iter().find(|(_, r)| r.contains(pos)).map(|(s, _)| *s);
            }
        }
        if released {
            if let (Some(id), Some(col)) = (self.kanban.drag.clone(), self.kanban.hover_column) {
                if let Some(task) = self.ws.tasks.iter().find(|t| t.id == id) {
                    if task.status != col {
                        self.snapshot();
                        if let Some(task) = self.ws.tasks.iter_mut().find(|t| t.id == id) {
                            task.status = col;
                            if col == Status::Done {
                                task.progress = 100;
                            } else if task.progress >= 100 {
                                task.progress = 90;
                            }
                            task.updated_at = now_ms();
                        }
                        self.toast(format!("Tâche déplacée vers « {} ».", self.ws.status_name(col)));
                    }
                }
            }
            self.kanban.drag = None;
            self.kanban.hover_column = None;
        }
        if let Some(id) = open_after {
            self.open_task(&id);
        }
        ui.add_space(6.0);
        ui.label(RichText::new("Astuce : ouvrez une fiche pour gérer les antériorités et les dates de la timeline.").font(regular(9.0)).color(t.faint));
    }

    fn filtered_kanban_count(&self) -> usize {
        let q = self.kanban.search.trim().to_lowercase();
        self.ws
            .tasks
            .iter()
            .filter(|task| !self.kanban.mine_only || task.assignee == self.ws.manager_id)
            .filter(|task| self.kanban.priority.map(|p| task.priority == p).unwrap_or(true))
            .filter(|task| {
                if q.is_empty() {
                    return true;
                }
                let person = self.people.iter().find(|p| p.id == task.assignee).map(|p| p.name.clone()).unwrap_or_default();
                task.title.to_lowercase().contains(&q) || task.tag.to_lowercase().contains(&q) || person.to_lowercase().contains(&q)
            })
            .count()
    }

    // -------------------------------------------------------------------- gantt

    #[allow(dead_code)]
    pub fn gantt_view_old(&mut self, ui: &mut Ui, t: &Theme) {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Timeline Gantt").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new("Visualisez les échéances et les antériorités. Glissez une barre pour déplacer une tâche.").font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Nouvelle tâche", Some(Icon::Plus)).clicked() {
                    self.new_task(Status::Todo);
                }
                if ghost_button(ui, t, "Aujourd'hui", Some(Icon::Calendar)).clicked() {
                    // Scroll position is reset next frame by the horizontal scroll; feedback is the today marker.
                    self.toast(format!("Aujourd'hui : {}", fmt_long(DEMO_TODAY)));
                }
            });
        });
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            for (px, label) in [(64.0, "Jour"), (32.0, "Semaine"), (16.0, "Mois")] {
                if pill(ui, t, label, (self.gantt.px_day - px).abs() < 0.1, true).clicked() {
                    self.gantt.px_day = px;
                }
            }
            ui.add_space(6.0);
            ui.checkbox(&mut self.gantt.hide_done, RichText::new("Masquer les tâches terminées").font(regular(10.0)).color(t.muted));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                for st in Status::ALL.iter().rev() {
                    legend_dot(ui, t, t.status[st.order()], self.ws.status_name(*st));
                }
            });
        });
        ui.add_space(6.0);

        let tasks: Vec<Task> = self.ws.tasks.iter().filter(|x| !self.gantt.hide_done || x.status != Status::Done).cloned().collect();
        let days = (parse_date(PROJECT_END) - parse_date(PROJECT_START) + 1).max(1) as usize;
        let px = self.gantt.px_day;
        let header_h = 50.0;
        let row_h = 36.0;
        let left_w = 286.0;
        let canvas_w = days as f32 * px + 30.0;
        let canvas_h = header_h + row_h * tasks.len() as f32 + 8.0;
        let mut open_after = None;

        ScrollArea::vertical()
            .id_salt("gantt_v")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
            .show(ui, |ui| {
                ui.horizontal_top(|ui| {
                    // left list
                    ui.allocate_ui_with_layout(Vec2::new(left_w, canvas_h), Layout::top_down(Align::Min), |ui| {
                        let (hrect, _) = ui.allocate_exact_size(Vec2::new(left_w, header_h), Sense::hover());
                        ui.painter().rect_filled(hrect, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 100));
                        ui.painter().text(Pos2::new(hrect.left() + 12.0, hrect.center().y), Align2::LEFT_CENTER, "Tâches", semibold(10.5), t.muted);
                        ui.painter().text(Pos2::new(hrect.right() - 12.0, hrect.center().y), Align2::RIGHT_CENTER, tasks.len().to_string(), regular(9.5), t.faint);
                        for task in &tasks {
                            let (r, resp) = ui.allocate_exact_size(Vec2::new(left_w, row_h), Sense::click());
                            if resp.hovered() {
                                ui.painter().rect_filled(r, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 120));
                            }
                            paint_icon(ui.painter(), Pos2::new(r.left() + 12.0, r.center().y), 6.0, Icon::Drag, t.faint);
                            ui.painter().text(Pos2::new(r.left() + 25.0, r.center().y - 6.0), Align2::LEFT_CENTER, truncate(&task.title, 31), regular(10.0), t.ink);
                            let pf = t.priority[task.priority.rank() as usize];
                            ui.painter().circle_filled(Pos2::new(r.left() + 28.0, r.center().y + 8.0), 2.8, pf);
                            ui.painter().text(Pos2::new(r.left() + 34.0, r.center().y + 8.0), Align2::LEFT_CENTER, task.priority.label(), regular(7.8), pf);
                            if let Some(p) = self.people.iter().find(|p| p.id == task.assignee) {
                                ui.painter().circle_filled(Pos2::new(r.right() - 22.0, r.center().y), 8.0, parse_hex(&p.color));
                                ui.painter().text(Pos2::new(r.right() - 22.0, r.center().y), Align2::CENTER_CENTER, &p.initials, semibold(6.5), Color32::from_rgb(70, 62, 88));
                            }
                            if resp.clicked() {
                                open_after = Some(task.id.clone());
                            }
                        }
                    });
                    ui.add_space(12.0);
                    // timeline
                    ScrollArea::horizontal()
                        .id_salt("gantt_h")
                        .auto_shrink([false, false])
                        .show(ui, |ui| {
                            let (canvas, resp) = ui.allocate_exact_size(Vec2::new(canvas_w, canvas_h), Sense::click_and_drag());
                            ui.painter().rect_filled(canvas, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 80));
                            let x0 = canvas.left() + 10.0;
                            let base = parse_date(PROJECT_START);
                            let row_top = canvas.top() + header_h;
                            // month labels
                            let mut last_month = 0u32;
                            for d in 0..days {
                                let date = date_str(base + d as i64);
                                let (_, m, _) = civil_from_days(parse_date(&date));
                                let x = x0 + d as f32 * px;
                                if m != last_month {
                                    last_month = m;
                                    let label = ["", "novembre 2026", "décembre 2026"][m.saturating_sub(10) as usize % 3.max(1)].to_string();
                                    if m == 11 {
                                        ui.painter().text(Pos2::new(x + 4.0, canvas.top() + 12.0), Align2::LEFT_CENTER, "novembre 2026", semibold(9.5), t.muted);
                                    } else if m == 12 {
                                        ui.painter().text(Pos2::new(x + 4.0, canvas.top() + 12.0), Align2::LEFT_CENTER, "décembre 2026", semibold(9.5), t.muted);
                                    }
                                    let _ = label;
                                }
                            }
                            // week labels
                            for d in 0..days {
                                let date = date_str(base + d as i64);
                                let (_, _, day) = civil_from_days(parse_date(&date));
                                let wd = (parse_date(&date) + 3).rem_euclid(7);
                                let x = x0 + d as f32 * px;
                                if wd == 0 {
                                    ui.painter().text(Pos2::new(x + 2.0, canvas.top() + 32.0), Align2::LEFT_CENTER, format!("{day} {}", MONTH_SHORT[(civil_from_days(parse_date(&date)).1 as usize - 1).min(11)]), regular(7.8), t.faint);
                                }
                                if wd >= 5 {
                                    ui.painter().rect_filled(
                                        Rect::from_min_size(Pos2::new(x, row_top), Vec2::new(px, row_h * tasks.len() as f32)),
                                        CornerRadius::ZERO,
                                        Color32::from_rgba_unmultiplied(150, 150, 180, 10),
                                    );
                                }
                                if px >= 16.0 || d % 2 == 0 {
                                    ui.painter().line_segment(
                                        [Pos2::new(x, canvas.top() + header_h - 8.0), Pos2::new(x, canvas.bottom() - 4.0)],
                                        Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 22)),
                                    );
                                }
                            }
                            // rows separators
                            for i in 0..tasks.len() {
                                let y = row_top + i as f32 * row_h;
                                ui.painter().line_segment(
                                    [Pos2::new(x0, y), Pos2::new(canvas.right() - 4.0, y)],
                                    Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 18)),
                                );
                            }
                            // deps
                            let mut bars: Vec<(String, Rect)> = Vec::new();
                            for (i, task) in tasks.iter().enumerate() {
                                let s = parse_date(&task.start).clamp(base, parse_date(PROJECT_END));
                                let e = parse_date(&task.end).clamp(s, parse_date(PROJECT_END));
                                let left = x0 + (s - base) as f32 * px;
                                let width = ((e - s + 1) as f32 * px - 3.0).max(px * 0.7);
                                let y = row_top + i as f32 * row_h + 9.0;
                                let bar = Rect::from_min_size(Pos2::new(left, y), Vec2::new(width, 18.0));
                                bars.push((task.id.clone(), bar));
                                let color = gantt_bar_color(task.status);
                                ui.painter().rect_filled(bar.translate(Vec2::new(0.0, 2.0)), CornerRadius::same(6), Color32::from_rgba_unmultiplied(60, 50, 90, 22));
                                ui.painter().rect_filled(bar, CornerRadius::same(6), color);
                                if task.progress > 0 {
                                    ui.painter().rect_filled(
                                        Rect::from_min_size(bar.min, Vec2::new(bar.width() * task.progress as f32 / 100.0, bar.height())),
                                        CornerRadius::same(6),
                                        Color32::from_rgba_unmultiplied(255, 255, 255, 34),
                                    );
                                }
                                ui.painter().rect_stroke(bar, CornerRadius::same(6), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 130)), StrokeKind::Inside);
                                if width > 110.0 {
                                    ui.painter().text(Pos2::new(bar.left() + 7.0, bar.center().y), Align2::LEFT_CENTER, truncate(&task.title, ((width / 6.0) as usize).max(8)), regular(8.0), Color32::WHITE);
                                }
                                ui.painter().circle_filled(Pos2::new(bar.left() - 3.0, bar.center().y), 3.0, color);
                            }
                            for (i, task) in tasks.iter().enumerate() {
                                let Some(to) = bars.iter().find(|(id, _)| id == &task.id) else { continue };
                                for dep in &task.deps {
                                    let Some((_, from)) = bars.iter().find(|(id, _)| id == dep) else { continue };
                                    let x1 = from.right();
                                    let y1 = from.center().y;
                                    let x2 = to.1.left();
                                    let y2 = to.1.center().y;
                                    let mid = ((x1 + x2) * 0.5).max(x1 + 8.0);
                                    let pts = vec![
                                        Pos2::new(x1, y1),
                                        Pos2::new(mid, y1),
                                        Pos2::new(mid, y2),
                                        Pos2::new(x2 - 2.0, y2),
                                    ];
                                    ui.painter().add(egui::Shape::line(pts, Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 140, 165, 150))));
                                }
                                let _ = i;
                            }
                            // today marker
                            if let Some(d) = Some((parse_date(DEMO_TODAY) - base) as f32) {
                                if d >= 0.0 && d < days as f32 {
                                    let x = x0 + d * px;
                                    ui.painter().line_segment([Pos2::new(x, canvas.top() + header_h - 4.0), Pos2::new(x, canvas.bottom() - 4.0)], Stroke::new(1.2, t.accent.deep));
                                    let badge = Rect::from_min_size(Pos2::new(x + 4.0, canvas.top() + 2.0), Vec2::new(58.0, 17.0));
                                    ui.painter().rect_filled(badge, CornerRadius::same(5), t.accent.soft);
                                    ui.painter().text(badge.center(), Align2::CENTER_CENTER, "Aujourd'hui", regular(7.5), t.accent.ink);
                                }
                            }
                            // interactions: drag and click
                            if resp.drag_started() {
                                if let Some(pos) = ui.ctx().input(|i| i.pointer.press_origin()) {
                                    if let Some((id, _)) = bars.iter().find(|(_, r)| r.expand(4.0).contains(pos)) {
                                        if let Some(task) = self.ws.task(id) {
                                            self.gantt.drag = Some(crate::GanttDrag { id: id.clone(), base_start: task.start.clone(), base_end: task.end.clone(), start_x: pos.x, moved: false, resize: false });
                                        }
                                    }
                                }
                            }
                            if resp.dragged() {
                                if let Some(drag) = self.gantt.drag.clone() {
                                    if let Some(pos) = ui.ctx().input(|i| i.pointer.interact_pos()) {
                                        let delta = ((pos.x - drag.start_x) / px).round() as i64;
                                        if delta != 0 {
                                            if let Some(task) = self.ws.tasks.iter_mut().find(|t| t.id == drag.id) {
                                                task.start = add_days(&drag.base_start, delta);
                                                task.end = add_days(&drag.base_end, delta);
                                            }
                                            self.mark_changed();
                                        }
                                    }
                                }
                            }
                            if resp.drag_stopped() {
                                if self.gantt.drag.is_some() {
                                    self.toast("Dates de la tâche mises à jour.");
                                }
                                self.gantt.drag = None;
                            }
                            if resp.clicked() {
                                if let Some(pos) = ui.ctx().input(|i| i.pointer.interact_pos()) {
                                    if let Some((id, _)) = bars.iter().find(|(_, r)| r.contains(pos)) {
                                        open_after = Some(id.clone());
                                    }
                                }
                            }
                        });
                });
            });
        if let Some(id) = open_after {
            self.open_task(&id);
        }
    }

    // -------------------------------------------------------------------- gantt

    pub fn gantt_view(&mut self, ui: &mut Ui, t: &Theme) {
        if !self.gantt.scope.is_empty() && self.ws.task(&self.gantt.scope).is_none() {
            self.gantt.scope.clear();
        }
        let scope_now = self.gantt.scope.clone();
        let intro = if scope_now.is_empty() {
            "Naviguez de gauche à droite, zoomez et lisez les antériorités. Glissez une barre pour déplacer l'étape, son bord droit pour l'allonger.".to_string()
        } else {
            let name = self.ws.task(&scope_now).map(|x| x.title.clone()).unwrap_or_default();
            format!("Gantt de l'étape « {name} » : seules cette étape et ses sous-étapes sont affichées. Revenez à « Tout le projet » pour voir l'ensemble.")
        };
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Timeline Gantt").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new(intro).font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                // Le bouton « Nouvelle tâche » est déjà dans la barre d'onglets.
            });
        });
        ui.add_space(6.0);

        let left_w = 276.0;
        let gap = 10.0;
        let px_guess = self.gantt.px_day;
        let chart_guess = (ui.available_width() - left_w - gap).max(220.0);
        let base = parse_date(PROJECT_START) - 2;
        let end_day = parse_date(PROJECT_END) + 2;
        let today = parse_date(DEMO_TODAY);
        let days_all = (end_day - base + 1) as f32;
        let max_scroll_guess = (days_all * px_guess + 24.0 - chart_guess).max(0.0);

        ui.horizontal_wrapped(|ui| {
            // Original: GanttView.tsx `ZOOMS` lines 23-27 (Jour 64, Semaine 32, Mois 16).
            for (px, label) in [(64.0, "Jour"), (32.0, "Semaine"), (16.0, "Mois")] {
                if pill(ui, t, label, (self.gantt.px_day - px).abs() < 0.1, true).clicked() {
                    self.gantt.px_day = px;
                }
            }
            ui.add_space(6.0);
            ui.checkbox(&mut self.gantt.hide_done, RichText::new("Masquer les tâches terminées").font(regular(10.0)).color(t.muted));
            ui.add_space(8.0);
            if small_text(ui, t, "◀").on_hover_text("Reculer dans le temps").clicked() {
                self.gantt.scroll_x = (self.gantt.scroll_x - 160.0).max(0.0);
            }
            if small_text(ui, t, "▶").on_hover_text("Avancer dans le temps").clicked() {
                self.gantt.scroll_x = (self.gantt.scroll_x + 160.0).min(max_scroll_guess);
            }
            if small_text(ui, t, "Aujourd'hui").clicked() {
                self.gantt.scroll_x = ((today - base) as f32 * self.gantt.px_day - chart_guess * 0.5).clamp(0.0, max_scroll_guess);
            }
            if small_text(ui, t, "Début").clicked() {
                self.gantt.scroll_x = 0.0;
            }

        });
        ui.horizontal_wrapped(|ui| {
            for st in Status::ALL {
                legend_dot(ui, t, t.status[st.order()], self.ws.status_name(st));
            }
        });
        ui.add_space(6.0);

        // ---- Périmètre : tout le projet, ou le Gantt d'une seule étape ----
        // The person asked for one shared Gantt and, on demand, the Gantt of a
        // single step. The chips below are that switch; the row's ⛶ button
        // does the same from the list.
        let roots_with_children: Vec<Task> = self
            .ws
            .root_tasks()
            .into_iter()
            .filter(|x| self.ws.has_children(&x.id))
            .cloned()
            .collect();
        let mut set_scope: Option<String> = None;
        let mut add_sub: Option<String> = None;
        ui.horizontal_wrapped(|ui| {
            ui.label(RichText::new("Périmètre").font(semibold(9.0)).color(t.faint));
            if pill(ui, t, "Tout le projet", scope_now.is_empty(), true).clicked() {
                set_scope = Some(String::new());
            }
            for parent in &roots_with_children {
                let label = truncate(&parent.title, 26);
                let active = scope_now == parent.id;
                if pill(ui, t, &label, active, true).clicked() {
                    set_scope = Some(parent.id.clone());
                }
            }
            if scope_now.is_empty() && roots_with_children.is_empty() {
                ui.label(RichText::new("Ouvrez une étape puis créez sa première sous-étape.").font(regular(9.0)).color(t.faint));
            }
            if !scope_now.is_empty() {
                ui.add_space(2.0);
                if small_primary(ui, t, "+ Sous-étape").clicked() {
                    add_sub = Some(scope_now.clone());
                }
            }
        });
        // The ancestor trail, so a sub-step's own Gantt is never a dead end.
        if !scope_now.is_empty() {
            let mut chain: Vec<(String, String)> = Vec::new();
            let mut cur = scope_now.clone();
            let mut guard = 0;
            while let Some(task) = self.ws.task(&cur) {
                chain.push((task.id.clone(), task.title.clone()));
                cur = task.parent.clone();
                guard += 1;
                if cur.is_empty() || guard > 12 {
                    break;
                }
            }
            chain.reverse();
            ui.horizontal_wrapped(|ui| {
                ui.label(RichText::new("Fil").font(regular(8.5)).color(t.faint));
                if small_text(ui, t, "Tout le projet").clicked() {
                    set_scope = Some(String::new());
                }
                for (idx, (id, title)) in chain.iter().enumerate() {
                    ui.label(RichText::new("›").font(regular(9.0)).color(t.faint));
                    if idx + 1 == chain.len() {
                        chip(ui, &truncate(title, 32), t.accent.ink, t.accent.soft);
                    } else if small_text(ui, t, &truncate(title, 22)).clicked() {
                        set_scope = Some(id.clone());
                    }
                }
            });
        }
        if let Some(s) = set_scope {
            self.gantt.scope = s;
            self.gantt.scroll_x = 0.0;
            self.gantt.collapsed.clear();
        }
        if let Some(parent) = add_sub {
            self.new_subtask(&parent);
        }
        ui.add_space(4.0);

        let scope_id = self.gantt.scope.clone();
        let hide_done = self.gantt.hide_done;
        let collapsed = self.gantt.collapsed.clone();
        let mut rows: Vec<GanttRow> = Vec::new();
        flatten_gantt(&self.ws, &scope_id, hide_done, &collapsed, &mut rows);
        let scope_ids: Vec<String> = if scope_id.is_empty() {
            self.ws.tasks.iter().map(|x| x.id.clone()).collect()
        } else {
            let mut ids = vec![scope_id.clone()];
            ids.extend(self.ws.descendant_ids(&scope_id));
            ids
        };
        let mut first = if scope_id.is_empty() {
            base
        } else {
            self.ws.task(&scope_id).map(|x| parse_date(&x.start) - 2).unwrap_or(base)
        };
        let mut last = if scope_id.is_empty() {
            end_day
        } else {
            self.ws.task(&scope_id).map(|x| parse_date(&x.end) + 2).unwrap_or(end_day)
        };
        for id in &scope_ids {
            if let Some(task) = self.ws.task(id) {
                if hide_done && task.status == Status::Done {
                    continue;
                }
                first = first.min(parse_date(&task.start) - 1);
                last = last.max(parse_date(&task.end) + 1);
            }
        }
        if scope_id.is_empty() {
            first = first.min(today - 1);
            last = last.max(today + 1);
        }
        let days = (last - first + 1).max(1) as f32;
        let header_h = 50.0;
        let row_h = 50.0; // Original: GanttView.tsx line 21 (ROW_HEIGHT).
        let px = self.gantt.px_day;
        let content_w = days * px + 24.0;
        let list_h = (ui.available_height() - 36.0).max(240.0);
        let mut bars: Vec<(String, Rect, bool)> = Vec::new();
        let mut open_after: Option<String> = None;
        let mut focus_after: Option<String> = None;
        let mut toggle_after: Option<String> = None;

        ScrollArea::vertical()
            .id_salt("gantt_v")
            .auto_shrink([false, false])
            .max_height(list_h)
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
            .show(ui, |ui| {
                let full_w = ui.available_width();
                let time_w = (full_w - left_w - gap).max(180.0);
                let max_scroll = (content_w - time_w).max(0.0);
                self.gantt.scroll_x = self.gantt.scroll_x.clamp(0.0, max_scroll);
                let content_h = header_h + row_h * rows.len() as f32 + 14.0;
                let (canvas, resp) = ui.allocate_exact_size(Vec2::new(full_w, content_h), Sense::click_and_drag());
                let time_rect = Rect::from_min_size(Pos2::new(canvas.left() + left_w + gap, canvas.top()), Vec2::new(time_w, content_h));

                // fonds
                let left_rect = Rect::from_min_size(canvas.min, Vec2::new(left_w, content_h));
                ui.painter().rect_filled(left_rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 72));
                ui.painter().rect_filled(time_rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 96));
                let hp = ui.painter().with_clip_rect(time_rect);
                let x0 = time_rect.left() + 8.0 - self.gantt.scroll_x;
                let row_top = time_rect.top() + header_h;

                // En-tête mois
                hp.rect_filled(Rect::from_min_size(time_rect.min, Vec2::new(time_w, header_h)), CornerRadius::same(0), Color32::from_rgba_unmultiplied(246, 250, 255, 150));
                let months_full = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
                let mut last_month = 0u32;
                for d in 0..days as i64 {
                    let date = date_str(first + d);
                    let (_, m, day) = civil_from_days(parse_date(&date));
                    let x = x0 + d as f32 * px;
                    if day == 1 && m != last_month {
                        last_month = m;
                        if x < time_rect.right() - 20.0 && x > time_rect.left() - 60.0 {
                            hp.text(Pos2::new(x + 5.0, time_rect.top() + 14.0), Align2::LEFT_CENTER, format!("{} {}", months_full[(m as usize - 1).min(11)], civil_from_days(first + d).0), semibold(10.0), t.muted);
                        }
                    }
                }
                // Semaines + week-ends + grille
                for d in 0..days as i64 {
                    let date = date_str(first + d);
                    let (_, _, day) = civil_from_days(parse_date(&date));
                    let wd = (parse_date(&date) + 3).rem_euclid(7);
                    let x = x0 + d as f32 * px;
                    if wd == 0 {
                        if x > time_rect.left() - 30.0 && x < time_rect.right() - 20.0 {
                            hp.text(Pos2::new(x + 3.0, time_rect.top() + 33.0), Align2::LEFT_CENTER, format!("{} {}", day, MONTH_SHORT[(civil_from_days(parse_date(&date)).1 as usize - 1).min(11)]), regular(7.8), t.faint);
                        }
                    }
                    if wd >= 5 {
                        hp.rect_filled(Rect::from_min_size(Pos2::new(x, row_top), Vec2::new(px, row_h * rows.len() as f32)), CornerRadius::ZERO, Color32::from_rgba_unmultiplied(150, 150, 180, 11));
                    }
                    if px >= 16.0 || d % 2 == 0 {
                        hp.line_segment([Pos2::new(x, row_top - 8.0), Pos2::new(x, time_rect.bottom() - 4.0)], Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 24)));
                    }
                }
                // En-tête liste
                ui.painter().text(
                    Pos2::new(left_rect.left() + 14.0, time_rect.top() + 24.0),
                    Align2::LEFT_CENTER,
                    if scope_id.is_empty() { "Étapes" } else { "Étape et sous-étapes" },
                    semibold(10.5),
                    t.muted,
                );
                ui.painter().text(Pos2::new(left_rect.right() - 14.0, time_rect.top() + 24.0), Align2::RIGHT_CENTER, format!("{} · {} jours", scope_ids.len(), days as i32), regular(8.8), t.faint);
                ui.painter().line_segment([Pos2::new(left_rect.left() + 10.0, row_top), Pos2::new(time_rect.right() - 6.0, row_top)], Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 30)));

                // Lignes, libellés et barres
                let hover_pos = ui.ctx().input(|i| i.pointer.hover_pos()).unwrap_or(Pos2::new(-1000.0, -1000.0));
                for (i, row) in rows.iter().enumerate() {
                    let task = &row.task;
                    let depth = row.depth.min(6);
                    let indent = depth as f32 * 14.0;
                    let y = row_top + i as f32 * row_h;
                    let row_rect = Rect::from_min_size(Pos2::new(left_rect.left(), y), Vec2::new(left_w, row_h));
                    let late = task.deps.iter().filter_map(|d| self.ws.task(d)).any(|d| parse_date(&task.start) < parse_date(&d.end) + 1);
                    if row_rect.contains(hover_pos) {
                        ui.painter().rect_filled(row_rect.shrink2(Vec2::new(0.0, 1.0)), CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
                    }
                    // Fine vertical guide: keeps the nesting readable without
                    // moving the bars off their dates.
                    if depth > 0 {
                        let gx = left_rect.left() + 14.0 + (depth as f32 - 1.0) * 14.0;
                        ui.painter().line_segment(
                            [Pos2::new(gx, y), Pos2::new(gx, y + row_h)],
                            Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 45)),
                        );
                    }
                    let tree_x = left_rect.left() + 12.0 + indent;
                    if row.child_count > 0 {
                        paint_icon(
                            ui.painter(),
                            Pos2::new(tree_x + 4.0, y + 15.0),
                            7.0,
                            if row.expanded { Icon::ChevronDown } else { Icon::ChevronRight },
                            t.muted,
                        );
                    }
                    let title_x = if row.child_count > 0 { tree_x + 15.0 } else { tree_x };
                    let title_chars = (((left_w - (title_x - left_rect.left()) - 8.0) / 5.5) as usize).clamp(10, 40);
                    ui.painter().text(Pos2::new(title_x, y + 13.0), Align2::LEFT_CENTER, truncate(&task.title, title_chars), regular(10.2), t.ink);
                    let pf = t.priority[task.priority.rank() as usize];
                    ui.painter().circle_filled(Pos2::new(tree_x + 2.0, y + 27.0), 2.8, pf);
                    let dep_titles: Vec<String> = task.deps.iter().filter_map(|d| self.ws.task(d)).map(|d| truncate(&d.title, 13)).collect();
                    let mut meta = if row.child_count > 0 {
                        format!(
                            "{} sous-étape{} · {}",
                            row.child_count,
                            if row.child_count > 1 { "s" } else { "" },
                            task.priority.label()
                        )
                    } else {
                        format!("{}", task.priority.label())
                    };
                    if dep_titles.is_empty() {
                        if row.child_count == 0 {
                            meta.push_str(" · aucune antériorité");
                        }
                    } else {
                        meta.push_str(&format!(" · après {}", dep_titles.join(" + ")));
                    }
                    if !task.attachments.is_empty() {
                        meta.push_str(&format!(" · {} doc.", task.attachments.len()));
                    }
                    let meta_chars = (((left_w - (tree_x - left_rect.left()) - 66.0) / 4.1) as usize).clamp(12, 56);
                    ui.painter().text(Pos2::new(tree_x + 8.0, y + 27.0), Align2::LEFT_CENTER, truncate(&meta, meta_chars), regular(7.9), if late { t.priority[2] } else { t.faint });
                    if late {
                        paint_icon(ui.painter(), Pos2::new(row_rect.right() - 66.0, y + 14.0), 6.0, Icon::Warning, t.priority[2]);
                    }
                    if let Some(p) = self.people.iter().find(|p| p.id == task.assignee) {
                        ui.painter().circle_filled(Pos2::new(row_rect.right() - 20.0, y + 20.0), 8.0, parse_hex(&p.color));
                        ui.painter().text(Pos2::new(row_rect.right() - 20.0, y + 20.0), Align2::CENTER_CENTER, &p.initials, semibold(6.3), Color32::from_rgb(70, 62, 88));
                    }
                    // "Voir seulement cette étape": a quiet button on rows
                    // that actually have sub-steps.
                    if row.child_count > 0 {
                        let focus_rect = Rect::from_min_size(Pos2::new(row_rect.right() - 48.0, y + 11.0), Vec2::splat(18.0));
                        if focus_rect.contains(hover_pos) {
                            ui.painter().rect_filled(focus_rect, CornerRadius::same(6), t.accent.soft);
                        }
                        paint_icon(
                            ui.painter(),
                            focus_rect.center(),
                            7.5,
                            Icon::Fullscreen,
                            if focus_rect.contains(hover_pos) { t.accent.ink } else { t.faint },
                        );
                    }
                    ui.painter().line_segment([Pos2::new(left_rect.left(), y), Pos2::new(time_rect.right() - 6.0, y)], Stroke::new(1.0, Color32::from_rgba_unmultiplied(140, 130, 165, 18)));

                    let s = parse_date(&task.start).clamp(first, last);
                    let e = parse_date(&task.end).clamp(s, last);
                    let left = x0 + (s - first) as f32 * px;
                    let width = ((e - s + 1) as f32 * px - 3.0).max(px * 0.7);
                    let bar = Rect::from_min_size(Pos2::new(left, y + 13.0), Vec2::new(width, 22.0));
                    let color = gantt_bar_color(task.status);
                    hp.rect_filled(bar.translate(Vec2::new(0.0, 2.0)), CornerRadius::same(6), Color32::from_rgba_unmultiplied(60, 50, 90, 22));
                    hp.rect_filled(bar, CornerRadius::same(6), color);
                    if task.progress > 0 {
                        hp.rect_filled(
                            Rect::from_min_size(bar.min, Vec2::new(bar.width() * (task.progress.clamp(0, 100) as f32 / 100.0), bar.height())),
                            CornerRadius::same(6),
                            Color32::from_rgba_unmultiplied(255, 255, 255, 38),
                        );
                    }
                    hp.rect_stroke(bar, CornerRadius::same(6), Stroke::new(if late { 1.6 } else { 1.0 }, if late { t.priority[2] } else { Color32::from_rgba_unmultiplied(255, 255, 255, 140) }), StrokeKind::Inside);
                    // A milestone with sub-steps gets the classic summary
                    // end-caps, so it reads as containing the rows below it.
                    if row.child_count > 0 {
                        for cx in [bar.left() + 1.0, bar.right() - 7.0] {
                            hp.add(egui::Shape::convex_polygon(
                                vec![Pos2::new(cx, bar.bottom() - 1.0), Pos2::new(cx + 6.0, bar.bottom() - 1.0), Pos2::new(cx + 3.0, bar.bottom() + 5.0)],
                                color,
                                Stroke::NONE,
                            ));
                        }
                    }
                    if width > 104.0 {
                        hp.text(Pos2::new(bar.left() + 8.0, bar.center().y), Align2::LEFT_CENTER, truncate(&task.title, ((width / 6.2) as usize).max(8)), regular(8.0), Color32::WHITE);
                    }
                    hp.text(Pos2::new(bar.right() - 5.0, bar.center().y), Align2::RIGHT_CENTER, format!("{} %", task.progress.clamp(0, 100)), semibold(7.4), Color32::from_rgba_unmultiplied(255, 255, 255, 230));
                    bars.push((task.id.clone(), bar, late));
                }

                // Antériorités : flèches orthogonales avec pointe
                for row in &rows {
                    let task = &row.task;
                    let Some((_, to, _)) = bars.iter().find(|(id, _, _)| id == &task.id) else { continue };
                    for dep in &task.deps {
                        let Some((_, from, _)) = bars.iter().find(|(id, _, _)| id == dep) else { continue };
                        let dep_end = self.ws.task(dep).map(|d| d.end.clone()).unwrap_or_else(|| task.start.clone());
                        let late = parse_date(&task.start) < parse_date(&dep_end) + 1;
                        let color = if late { t.priority[2] } else { Color32::from_rgba_unmultiplied(116, 126, 152, 165) };
                        let stroke = Stroke::new(if late { 1.6 } else { 1.2 }, color);
                        let (x1, y1) = (from.right(), from.center().y);
                        let (x2, y2) = (to.left(), to.center().y);
                        if x2 >= x1 + 6.0 {
                            let mid = ((x1 + x2) * 0.5).max(x1 + 10.0);
                            hp.line_segment([Pos2::new(x1, y1), Pos2::new(mid, y1)], stroke);
                            hp.line_segment([Pos2::new(mid, y1), Pos2::new(mid, y2)], stroke);
                            hp.line_segment([Pos2::new(mid, y2), Pos2::new(x2 - 5.0, y2)], stroke);
                        } else {
                            let out = x1 + 12.0;
                            hp.line_segment([Pos2::new(x1, y1), Pos2::new(out, y1)], stroke);
                            hp.line_segment([Pos2::new(out, y1), Pos2::new(out, y2 + 12.0)], stroke);
                            hp.line_segment([Pos2::new(out, y2 + 12.0), Pos2::new(x2 - 10.0, y2 + 12.0)], stroke);
                            hp.line_segment([Pos2::new(x2 - 10.0, y2 + 12.0), Pos2::new(x2 - 10.0, y2 + 3.0)], stroke);
                            hp.line_segment([Pos2::new(x2 - 10.0, y2 + 3.0), Pos2::new(x2 - 6.0, y2 + 3.0)], stroke);
                        }
                        hp.add(egui::Shape::convex_polygon(
                            vec![Pos2::new(x2 - 6.0, y2 - 4.0), Pos2::new(x2, y2), Pos2::new(x2 - 6.0, y2 + 4.0)],
                            color,
                            Stroke::NONE,
                        ));
                    }
                }

                // Repère du jour
                let today_x = x0 + (today - first) as f32 * px;
                if today_x >= time_rect.left() - 2.0 && today_x <= time_rect.right() {
                    hp.line_segment([Pos2::new(today_x, row_top - 4.0), Pos2::new(today_x, time_rect.bottom() - 4.0)], Stroke::new(1.3, t.accent.deep));
                    if today_x + 64.0 <= time_rect.right() {
                        let badge = Rect::from_min_size(Pos2::new(today_x + 4.0, time_rect.top() + 3.0), Vec2::new(60.0, 17.0));
                        hp.rect_filled(badge, CornerRadius::same(5), t.accent.soft);
                        hp.text(badge.center(), Align2::CENTER_CENTER, "Aujourd'hui", regular(7.5), t.accent.ink);
                    }
                }

                // Interactions
                let pointer = ui.ctx().input(|i| i.pointer.interact_pos());
                if resp.drag_started() {
                    if let Some(pos) = ui.ctx().input(|i| i.pointer.press_origin()) {
                        if let Some((id, bar, _)) = bars.iter().find(|(_, r, _)| r.expand(4.0).contains(pos)) {
                            let resize = (pos.x - bar.right()).abs() < 9.0;
                            if let Some(task) = self.ws.task(id) {
                                self.gantt.drag = Some(crate::GanttDrag {
                                    id: id.clone(),
                                    base_start: task.start.clone(),
                                    base_end: task.end.clone(),
                                    start_x: pos.x,
                                    moved: false,
                                    resize,
                                });
                            }
                        } else if time_rect.contains(pos) {
                            self.gantt.pan_from = Some((pos.x, self.gantt.scroll_x));
                        }
                    }
                }
                if resp.dragged() {
                    if let Some(pos) = pointer {
                        if let Some(drag) = self.gantt.drag.clone() {
                            let delta = ((pos.x - drag.start_x) / px).round() as i64;
                            if let Some(task) = self.ws.tasks.iter_mut().find(|t| t.id == drag.id) {
                                if drag.resize {
                                    let mut new_end = add_days(&drag.base_end, delta);
                                    if parse_date(&new_end) < parse_date(&task.start) {
                                        new_end = task.start.clone();
                                    }
                                    if new_end != task.end {
                                        task.end = new_end;
                                        task.updated_at = now_ms();
                                        self.mark_changed();
                                    }
                                } else if delta != 0 {
                                    task.start = add_days(&drag.base_start, delta);
                                    task.end = add_days(&drag.base_end, delta);
                                    task.updated_at = now_ms();
                                    self.mark_changed();
                                }
                            }
                        } else if let Some((start_x, base_scroll)) = self.gantt.pan_from {
                            let dx = pos.x - start_x;
                            self.gantt.scroll_x = (base_scroll - dx).clamp(0.0, max_scroll);
                        }
                    }
                }
                if resp.drag_stopped() {
                    if self.gantt.drag.is_some() {
                        self.toast("Dates de la tâche mises à jour. Antériorités recalculées.");
                    }
                    self.gantt.drag = None;
                    self.gantt.pan_from = None;
                }
                if resp.clicked() {
                    if let Some(pos) = pointer {
                        let mut consumed = false;
                        let idx = ((pos.y - row_top) / row_h).floor() as i32;
                        let row = if idx >= 0 { rows.get(idx as usize) } else { None };
                        if let Some(row) = row {
                            let y = row_top + idx as f32 * row_h;
                            let indent = row.depth.min(6) as f32 * 14.0;
                            let tree_x = left_rect.left() + 12.0 + indent;
                            if row.child_count > 0 {
                                let chevron = Rect::from_center_size(Pos2::new(tree_x + 4.0, y + 15.0), Vec2::splat(18.0));
                                let focus = Rect::from_min_size(Pos2::new(left_rect.right() - 48.0, y + 11.0), Vec2::splat(18.0));
                                if chevron.contains(pos) {
                                    toggle_after = Some(row.task.id.clone());
                                    consumed = true;
                                } else if focus.contains(pos) {
                                    focus_after = Some(row.task.id.clone());
                                    consumed = true;
                                }
                            }
                        }
                        if !consumed {
                            if let Some((id, _, _)) = bars.iter().find(|(_, r, _)| r.contains(pos)) {
                                open_after = Some(id.clone());
                            } else if left_rect.contains(pos) {
                                if let Some(row) = row {
                                    open_after = Some(row.task.id.clone());
                                }
                            }
                        }
                    }
                }
                // Molette : Maj pour naviguer, Ctrl pour zoomer.
                if resp.hovered() {
                    let (scroll, shift, ctrl) = ui.ctx().input(|i| (i.smooth_scroll_delta, i.modifiers.shift, i.modifiers.command));
                    if shift && scroll.y.abs() > 0.0 {
                        self.gantt.scroll_x = (self.gantt.scroll_x - scroll.y).clamp(0.0, max_scroll);
                    } else if scroll.x.abs() > 0.0 {
                        self.gantt.scroll_x = (self.gantt.scroll_x - scroll.x).clamp(0.0, max_scroll);
                    } else if ctrl && scroll.y.abs() > 0.0 {
                        let factor = if scroll.y > 0.0 { 1.12 } else { 0.9 };
                        self.gantt.px_day = (self.gantt.px_day * factor).clamp(8.0, 48.0);
                    }
                }
                // Curseur : main sur le fond, lien sur les deux petits boutons.
                let mut cursor = if self.gantt.pan_from.is_some() { egui::CursorIcon::Grabbing } else { egui::CursorIcon::Grab };
                let idx = ((hover_pos.y - row_top) / row_h).floor() as i32;
                if idx >= 0 {
                    if let Some(row) = rows.get(idx as usize) {
                        if row.child_count > 0 {
                            let y = row_top + idx as f32 * row_h;
                            let indent = row.depth.min(6) as f32 * 14.0;
                            let tree_x = left_rect.left() + 12.0 + indent;
                            let chevron = Rect::from_center_size(Pos2::new(tree_x + 4.0, y + 15.0), Vec2::splat(18.0));
                            let focus = Rect::from_min_size(Pos2::new(left_rect.right() - 48.0, y + 11.0), Vec2::splat(18.0));
                            if chevron.contains(hover_pos) || focus.contains(hover_pos) {
                                cursor = egui::CursorIcon::PointingHand;
                            }
                        }
                    }
                }
                let _ = resp.on_hover_cursor(cursor);
            });

        if let Some(id) = toggle_after {
            if let Some(pos) = self.gantt.collapsed.iter().position(|c| c == &id) {
                self.gantt.collapsed.remove(pos);
            } else {
                self.gantt.collapsed.push(id);
            }
        }
        if let Some(id) = focus_after {
            let name = self.ws.task(&id).map(|x| x.title.clone()).unwrap_or_default();
            self.gantt.scope = id;
            self.gantt.scroll_x = 0.0;
            self.gantt.collapsed.clear();
            self.toast(format!("Gantt de « {name} » : utilisez « Tout le projet » pour revenir."));
        }

        // Barre de défilement horizontale, toujours visible.
        let sb_h = 28.0;
        let (sb, sb_resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), sb_h), Sense::click_and_drag());
        let track = Rect::from_min_size(Pos2::new(sb.left() + left_w + gap, sb.center().y - 4.0), Vec2::new((sb.width() - left_w - gap).max(80.0), 8.0));
        let chart_w = track.width();
        let max_scroll = (content_w - chart_w).max(0.0);
        ui.painter().rect_filled(track, CornerRadius::same(4), Color32::from_rgba_unmultiplied(120, 110, 150, 28));
        let ratio = if content_w <= 0.0 { 1.0 } else { (chart_w / content_w).clamp(0.0, 1.0) };
        let thumb_w = (chart_w * ratio).max(36.0).min(chart_w);
        let travel = (chart_w - thumb_w).max(0.0);
        let thumb_x = track.left() + if max_scroll > 0.0 { self.gantt.scroll_x / max_scroll * travel } else { 0.0 };
        let thumb = Rect::from_min_size(Pos2::new(thumb_x, track.top()), Vec2::new(thumb_w, 8.0));
        ui.painter().rect_filled(thumb, CornerRadius::same(4), t.accent.deep);
        ui.painter().text(Pos2::new(sb.left() + 4.0, sb.center().y), Align2::LEFT_CENTER, "◀  défiler  ▶", regular(8.2), t.faint);
        if max_scroll > 0.0 {
            if sb_resp.dragged() {
                let dx = sb_resp.drag_delta().x;
                self.gantt.scroll_x = (self.gantt.scroll_x + dx * max_scroll / travel.max(1.0)).clamp(0.0, max_scroll);
            }
            if sb_resp.clicked() {
                if let Some(pos) = ui.ctx().input(|i| i.pointer.interact_pos()) {
                    if !thumb.expand(3.0).contains(pos) {
                        let want = ((pos.x - thumb_w * 0.5 - track.left()) / travel.max(1.0)).clamp(0.0, 1.0);
                        self.gantt.scroll_x = want * max_scroll;
                    }
                }
            }
        }
        let _ = sb_resp.on_hover_cursor(egui::CursorIcon::PointingHand);
        ui.add_space(4.0);
        ui.label(RichText::new("Astuce : cliquez sur ▣ dans une ligne pour n'afficher que son Gantt, sur le chevron pour replier ses sous-étapes. Maj + molette pour défiler, Ctrl + molette pour zoomer.").font(regular(8.8)).color(t.faint));
        if let Some(id) = open_after {
            self.open_task(&id);
        }
    }

    // -------------------------------------------------------------------- table

    pub fn table_view(&mut self, ui: &mut Ui, t: &Theme) {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Gridcraft").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new("Toutes les données du projet, avec vos colonnes calculées et vos modèles de formules.").font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Nouvelle formule", Some(Icon::Table)).clicked() {
                    self.formula_draft = Formula { id: String::new(), name: String::new(), expression: String::new(), format: "currency".into() };
                    self.modal = crate::ModalKind::Formula;
                }
                if ghost_button(ui, t, "Exporter", Some(Icon::Download)).clicked() {
                    self.export_copy();
                }
            });
        });
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            search_field(ui, t, &mut self.table.search, "Rechercher…", 260.0);
            ui.label(RichText::new(format!("{} lignes · {} colonne(s) calculée(s)", self.ws.tasks.len(), self.ws.formulas.len())).font(regular(9.0)).color(t.faint));
        });
        ui.add_space(6.0);
        let formulas = self.ws.formulas.clone();
        let people = self.people.clone();
        let mut tasks: Vec<Task> = self
            .ws
            .tasks
            .iter()
            .filter(|t| {
                let q = self.table.search.trim().to_lowercase();
                q.is_empty() || t.title.to_lowercase().contains(&q) || t.tag.to_lowercase().contains(&q)
            })
            .cloned()
            .collect();
        let sort_col = self.table.sort_col;
        let asc = self.table.asc;
        tasks.sort_by(|a, b| {
            let ord = match sort_col {
                1 => a.status.order().cmp(&b.status.order()),
                2 => a.priority.rank().cmp(&b.priority.rank()),
                3 => a.assignee.cmp(&b.assignee),
                4 => a.start.cmp(&b.start),
                5 => a.end.cmp(&b.end),
                6 => a.progress.cmp(&b.progress),
                7 => a.budget.cmp(&b.budget),
                _ => a.title.to_lowercase().cmp(&b.title.to_lowercase()),
            };
            if asc { ord } else { ord.reverse() }
        });
        let mut open_after = None;
        let table_h = (ui.available_height() - 44.0).max(220.0);
        ScrollArea::both()
            .id_salt("table_scroll")
            .auto_shrink([false, false])
            .max_height(table_h)
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded)
            .show(ui, |ui| {
            let widths = [250.0, 100.0, 92.0, 120.0, 70.0, 70.0, 108.0, 92.0];
            let header_h = 34.0;
            let row_h = 38.0;
            let total_w: f32 = widths.iter().sum::<f32>() + 120.0 * formulas.len() as f32 + 24.0;
            let (hrect, _) = ui.allocate_exact_size(Vec2::new(total_w, header_h), Sense::hover());
            ui.painter().rect_filled(hrect, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 120));
            let headers = ["Tâche", "Statut", "Priorité", "Assigné", "Début", "Fin", "Avancement", "Budget"];
            let mut x = hrect.left() + 10.0;
            ui.horizontal(|ui| {
                for (i, (label, w)) in headers.iter().zip(widths.iter()).enumerate() {
                    let (r, resp) = ui.allocate_exact_size(Vec2::new(*w, header_h), Sense::click());
                    let _ = r;
                    let active = sort_col == i;
                    ui.painter().text(Pos2::new(x, hrect.center().y), Align2::LEFT_CENTER, *label, if active { semibold(9.5) } else { semibold(9.0) }, if active { t.accent.ink } else { t.muted });
                    if active {
                        paint_icon(ui.painter(), Pos2::new(x + 60.0, hrect.center().y), 6.0, if asc { Icon::ChevronDown } else { Icon::ChevronRight }, t.accent.ink);
                    }
                    if resp.clicked() {
                        if self.table.sort_col == i { self.table.asc = !self.table.asc; } else { self.table.sort_col = i; self.table.asc = true; }
                    }
                    x += w;
                }
                for f in &formulas {
                    let (r, _) = ui.allocate_exact_size(Vec2::new(120.0, header_h), Sense::hover());
                    let _ = r;
                    ui.painter().text(Pos2::new(x, hrect.center().y), Align2::LEFT_CENTER, &f.name, semibold(9.0), t.accent.ink);
                    ui.painter().text(Pos2::new(x, hrect.center().y + 11.0), Align2::LEFT_CENTER, match f.format.as_str() { "currency" => "€", "percent" => "%", _ => "" }, regular(7.0), t.faint);
                    x += 120.0;
                }
            });
            for (ri, task) in tasks.iter().enumerate() {
                let (rect, resp) = ui.allocate_exact_size(Vec2::new(total_w, row_h), Sense::click());
                if resp.hovered() {
                    ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 145));
                } else if ri % 2 == 1 {
                    ui.painter().rect_filled(rect, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 55));
                }
                let mut cx = rect.left() + 10.0;
                let cy = rect.center().y;
                let depth = self.ws.task_depth(&task.id).min(5);
                let tree = if task.parent.is_empty() { String::new() } else { format!("{}↳ ", "  ".repeat(depth.saturating_sub(1))) };
                ui.painter().circle_filled(Pos2::new(cx + 3.0, cy), 3.5, t.status[task.status.order()]);
                ui.painter().text(Pos2::new(cx + 12.0, cy), Align2::LEFT_CENTER, format!("{tree}{}", truncate(&task.title, 32 - depth * 2)), regular(10.0), t.ink);
                cx += widths[0];
                chip_abs(ui, Pos2::new(cx, cy - 9.0), self.ws.status_name(task.status), t.status[task.status.order()], t.status_soft[task.status.order()]);
                cx += widths[1];
                let pf = t.priority[task.priority.rank() as usize];
                ui.painter().circle_filled(Pos2::new(cx + 4.0, cy), 3.0, pf);
                ui.painter().text(Pos2::new(cx + 12.0, cy), Align2::LEFT_CENTER, task.priority.label(), regular(9.2), pf);
                cx += widths[2];
                let name = people.iter().find(|p| p.id == task.assignee).map(|p| p.name.clone()).unwrap_or_else(|| "—".into());
                if let Some(p) = people.iter().find(|p| p.id == task.assignee) {
                    ui.painter().circle_filled(Pos2::new(cx + 8.0, cy), 8.0, parse_hex(&p.color));
                    ui.painter().text(Pos2::new(cx + 8.0, cy), Align2::CENTER_CENTER, &p.initials, semibold(6.0), Color32::from_rgb(70, 62, 88));
                }
                ui.painter().text(Pos2::new(cx + 20.0, cy), Align2::LEFT_CENTER, truncate(name.split_whitespace().next().unwrap_or(""), 10), regular(9.0), t.muted);
                cx += widths[3];
                ui.painter().text(Pos2::new(cx, cy), Align2::LEFT_CENTER, fmt_short(&task.start), regular(8.8), t.muted);
                cx += widths[4];
                ui.painter().text(Pos2::new(cx, cy), Align2::LEFT_CENTER, fmt_short(&task.end), regular(8.8), t.muted);
                cx += widths[5];
                {
                    let bar = Rect::from_min_size(Pos2::new(cx, cy - 3.0), Vec2::new(54.0, 6.0));
                    ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 26));
                    ui.painter().rect_filled(
                        Rect::from_min_size(bar.min, Vec2::new(bar.width() * task.progress as f32 / 100.0, 6.0)),
                        CornerRadius::same(3),
                        t.status[task.status.order()],
                    );
                }
                cx += 58.0;
                ui.painter().text(Pos2::new(cx, cy), Align2::LEFT_CENTER, format!("{} %", task.progress), regular(8.5), t.faint);
                cx += widths[6] - 58.0;
                ui.painter().text(Pos2::new(cx, cy), Align2::LEFT_CENTER, format_money(task.budget), regular(9.0), t.ink);
                cx += widths[7];
                for f in &formulas {
                    let v = eval_formula(&f.expression, task, &people);
                    ui.painter().text(Pos2::new(cx, cy), Align2::LEFT_CENTER, format_formula_value(&v, &f.format), regular(9.0), t.ink);
                    cx += 120.0;
                }
                if resp.clicked() {
                    open_after = Some(task.id.clone());
                }
            }
        });
        if let Some(id) = open_after {
            self.open_task(&id);
        }
        ui.add_space(8.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("Colonnes calculées").font(semibold(10.0)).color(t.muted));
            for f in &self.ws.formulas {
                chip_abs(ui, ui.cursor().min, &f.name, t.accent.ink, t.accent.soft);
                ui.add_space(80.0);
            }
        });
    }

    // --------------------------------------------------------------------- docs

    pub fn docs_view(&mut self, ui: &mut Ui, t: &Theme) {
        if self.ws.pages.is_empty() {
            ui.label("Aucun document.");
            return;
        }
        if !self.ws.pages.iter().any(|p| p.id == self.ws.selected_page_id) {
            self.ws.selected_page_id = self.ws.pages[0].id.clone();
        }
        let w = ui.available_width();
        let page_h = ui.available_height();
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(Vec2::new(190.0, page_h), Layout::top_down(Align::Min), |ui| {
                ui.label(RichText::new("Wordcraft").font(semibold(16.0)).color(t.ink));
                ui.label(RichText::new("Documents du projet").font(regular(9.0)).color(t.faint));
                ui.add_space(4.0);
                if small_primary(ui, t, "+ Nouveau document").clicked() {
                    self.templates_kind = crate::TemplateKind::Doc;
                    self.modal = crate::ModalKind::Templates;
                }
                if small_text(ui, t, "Partir d'un modèle").clicked() {
                    self.templates_kind = crate::TemplateKind::Doc;
                    self.modal = crate::ModalKind::Templates;
                }
                if small_text(ui, t, "Page vierge").clicked() {
                    self.new_page();
                }
                ui.add_space(4.0);
                ScrollArea::vertical().id_salt("docs_pages").auto_shrink([false, false]).show(ui, |ui| {
                    let pages: Vec<(String, String, String)> = self.ws.pages.iter().map(|p| (p.id.clone(), p.emoji.clone(), p.title.clone())).collect();
                    for (id, emoji, title) in pages {
                        let active = id == self.ws.selected_page_id;
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 32.0), Sense::click());
                        if active || resp.hovered() {
                            ui.painter().rect_filled(rect, CornerRadius::same(8), if active { Color32::from_rgba_unmultiplied(255, 255, 255, 190) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 100) });
                        }
                        ui.painter().text(Pos2::new(rect.left() + 8.0, rect.center().y), Align2::LEFT_CENTER, emoji, regular(12.0), t.ink);
                        ui.painter().text(Pos2::new(rect.left() + 28.0, rect.center().y), Align2::LEFT_CENTER, truncate(&title, 20), regular(10.0), t.ink);
                        if resp.clicked() {
                            self.ws.selected_page_id = id;
                            self.docs.editing = false;
                        }
                    }
                });
            });
            ui.add_space(14.0);
            // page
            ui.allocate_ui_with_layout(Vec2::new(w - 204.0, page_h), Layout::top_down(Align::Min), |ui| {
                let page = self.ws.page(&self.ws.selected_page_id).cloned();
                let Some(page) = page else { return };
                ui.horizontal(|ui| {
                    ui.painter().text(Pos2::new(ui.cursor().left() + 18.0, ui.cursor().top() + 18.0), Align2::CENTER_CENTER, &page.emoji, regular(26.0), t.ink);
                    ui.add_space(44.0);
                    ui.vertical(|ui| {
                        let mut title = page.title.clone();
                        if ui.add(TextEdit::singleline(&mut title).font(semibold(22.0)).frame(false).desired_width(520.0)).changed() {
                            if let Some(p) = self.ws.pages.iter_mut().find(|p| p.id == page.id) {
                                p.title = title;
                                self.mark_changed();
                            }
                        }
                        ui.label(RichText::new("Enregistré automatiquement sur cet ordinateur").font(regular(8.8)).color(t.faint));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if ghost_button(ui, t, "Supprimer", Some(Icon::Trash)).clicked() && self.ws.pages.len() > 1 {
                            self.snapshot();
                            self.ws.pages.retain(|p| p.id != page.id);
                            for task in &mut self.ws.tasks {
                                task.attachments.retain(|a| !(a.kind == AttachKind::Page && a.id == page.id));
                            }
                            self.ws.selected_page_id = self.ws.pages.first().map(|p| p.id.clone()).unwrap_or_default();
                            self.docs.editing = false;
                            self.toast("Page supprimée.");
                        }
                        if ghost_button(ui, t, "Dupliquer", Some(Icon::Doc)).clicked() {
                            self.snapshot();
                            let mut copy = page.clone();
                            copy.id = new_id("p");
                            copy.title = format!("{} (copie)", page.title);
                            copy.updated_at = now_ms();
                            let idx = self.ws.pages.iter().position(|p| p.id == page.id).unwrap_or(0);
                            self.ws.pages.insert(idx + 1, copy.clone());
                            self.ws.selected_page_id = copy.id;
                            self.toast("Page dupliquée.");
                        }
                        if ghost_button(ui, t, if self.docs.editing { "Aperçu" } else { "Modifier" }, Some(Icon::Doc)).clicked() {
                            if self.docs.editing {
                                self.docs.editing = false;
                            } else {
                                self.docs.editing = true;
                                self.docs.draft = page.body.clone();
                            }
                        }
                    });
                });
                ui.add_space(8.0);
                let card_h = (page_h - 64.0).max(200.0);
                let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), card_h), Sense::hover());
                ui.painter().rect_filled(rect, CornerRadius::same(16), Color32::from_rgba_unmultiplied(255, 253, 255, 236));
                ui.painter().rect_stroke(rect, CornerRadius::same(16), Stroke::new(1.0, t.line), StrokeKind::Inside);
                let inner = rect.shrink2(Vec2::new(28.0, 22.0));
                ui.scope_builder(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)), |ui| {
                    ui.set_clip_rect(ui.clip_rect().intersect(inner));
                    ScrollArea::vertical().id_salt("doc_editor").max_height(inner.height()).auto_shrink([false, false]).show(ui, |ui| {
                        ui.set_width(inner.width());
                        if self.docs.editing {
                            let mut draft = self.docs.draft.clone();
                            let resp = ui.add(
                                TextEdit::multiline(&mut draft)
                                    .desired_width(f32::INFINITY)
                                    .desired_rows(30)
                                    .frame(false)
                                    .font(regular(12.5)),
                            );
                            if resp.changed() || draft != self.docs.draft {
                                self.docs.draft = draft.clone();
                                if let Some(p) = self.ws.pages.iter_mut().find(|p| p.id == page.id) {
                                    p.body = draft;
                                    p.updated_at = now_ms();
                                }
                                self.mark_changed();
                            }
                            ui.label(RichText::new("Écrivez librement. # Titre, ## Sous-titre, - liste, > citation, - [ ] tâche.").font(regular(8.5)).color(t.faint));
                        } else {
                            render_doc(ui, t, &page.body);
                        }
                    });
                });
            });
        });
    }

    // -------------------------------------------------------------- presentation

    pub fn presentation_view(&mut self, ui: &mut Ui, t: &Theme) {
        let deck = self.ws.decks.iter().find(|d| d.id == self.ws.selected_deck_id).cloned();
        let Some(deck) = deck else {
            ui.label("Aucune présentation.");
            return;
        };
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Deckcraft").font(semibold(24.0)).color(t.ink));
                ui.vertical(|ui| {
                    let mut title = deck.title.clone();
                    if ui.add(TextEdit::singleline(&mut title).font(regular(10.5)).frame(false).desired_width(300.0)).changed() {
                        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                            d.title = title;
                            self.mark_changed();
                        }
                    }
                });
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Diaporama", Some(Icon::Play)).clicked() {
                    self.deck.presenting = true;
                    self.deck.slide = self.deck.slide.min(deck.slides.len().saturating_sub(1));
                }
                let mut theme = deck.theme.clone();
                egui::ComboBox::from_id_salt("deck_theme")
                    .selected_text(match theme.as_str() { "nuit" => "Minuit", "aube" => "Aube", "jardin" => "Jardin", _ => "Brume" })
                    .width(110.0)
                    .show_ui(ui, |ui| {
                        for (id, label) in [("brume", "Brume"), ("aube", "Aube"), ("jardin", "Jardin"), ("nuit", "Minuit")] {
                            if ui.selectable_label(theme == id, label).clicked() {
                                theme = id.to_string();
                                if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                    d.theme = theme.clone();
                                    self.mark_changed();
                                }
                            }
                        }
                    });
                if ghost_button(ui, t, "Nouvelle", Some(Icon::Plus)).clicked() {
                    self.new_deck();
                }
                if ghost_button(ui, t, "Modèles", Some(Icon::Sparkle)).clicked() {
                    self.templates_kind = crate::TemplateKind::Deck;
                    self.modal = crate::ModalKind::Templates;
                }
            });
        });
        ui.add_space(8.0);
        ui.horizontal_top(|ui| {
            // thumbs
            ui.allocate_ui_with_layout(Vec2::new(154.0, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                ScrollArea::vertical().id_salt("deck_thumbs").auto_shrink([false, false]).show(ui, |ui| {
                    for (i, slide) in deck.slides.iter().enumerate() {
                        let active = i == self.deck.slide;
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(140.0, 91.0), Sense::click());
                        slide_bg(ui.painter(), rect, &deck.theme, t);
                        ui.painter().rect_stroke(rect, CornerRadius::same(8), Stroke::new(if active { 2.0 } else { 1.0 }, if active { t.accent.deep } else { Color32::from_rgba_unmultiplied(255, 255, 255, 170) }), StrokeKind::Inside);
                        ui.painter().text(Pos2::new(rect.left() + 7.0, rect.top() + 8.0), Align2::LEFT_TOP, format!("{:02}", i + 1), regular(8.0), t.faint);
                        ui.painter().text(Pos2::new(rect.left() + 10.0, rect.top() + 30.0), Align2::LEFT_TOP, truncate(&slide.title, 20), semibold(8.0), t.ink);
                        if resp.clicked() {
                            self.deck.slide = i;
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                d.selected_slide_id = slide.id.clone();
                            }
                        }
                    }
                    if small_text(ui, t, "+ Ajouter une diapositive").clicked() {
                        self.add_slide(&deck.id);
                    }
                });
            });
            ui.add_space(10.0);
            // canvas
            ui.allocate_ui_with_layout(Vec2::new(ui.available_width() - 250.0, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                let avail = ui.available_size();
                let scale = (avail.x / 16.0).min(avail.y / 9.0).min(54.0);
                let size = Vec2::new(16.0 * scale, 9.0 * scale);
                let (rect, _) = ui.allocate_exact_size(avail, Sense::hover());
                let slide_rect = Rect::from_center_size(rect.center(), size);
                if let Some(slide) = deck.slides.get(self.deck.slide) {
                    paint_slide(ui, slide_rect, slide, &deck.theme, t);
                } else {
                    ui.painter().rect_filled(slide_rect, CornerRadius::same(10), t.card_strong);
                }
            });
            ui.add_space(10.0);
            // inspector
            ui.allocate_ui_with_layout(Vec2::new(238.0, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                ScrollArea::vertical().id_salt("deck_inspector").auto_shrink([false, false]).show(ui, |ui| {
                    if let Some(slide) = deck.slides.get(self.deck.slide).cloned() {
                        ui.label(RichText::new("Diapositive").font(semibold(12.0)).color(t.ink));
                        ui.add_space(3.0);
                        form_label(ui, t, "Mise en page");
                        let mut layout = slide.layout.clone();
                        egui::ComboBox::from_id_salt("slide_layout")
                            .selected_text(layout_label(&layout))
                            .width(210.0)
                            .show_ui(ui, |ui| {
                                for (id, label) in [("cover", "Couverture"), ("section", "Section"), ("bullets", "Puces"), ("metric", "Chiffre clé"), ("quote", "Citation"), ("twoCols", "Deux colonnes"), ("image", "Image"), ("diagram", "Diagramme")] {
                                    ui.selectable_value(&mut layout, id.to_string(), label);
                                }
                            });
                        if layout != slide.layout {
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                if let Some(s) = d.slides.iter_mut().find(|s| s.id == slide.id) {
                                    s.layout = layout;
                                    self.mark_changed();
                                }
                            }
                        }
                        ui.add_space(5.0);
                        form_label(ui, t, "Titre");
                        let mut title = slide.title.clone();
                        if ui.add(TextEdit::multiline(&mut title).desired_rows(2).desired_width(f32::INFINITY)).changed() {
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                if let Some(s) = d.slides.iter_mut().find(|s| s.id == slide.id) {
                                    s.title = title;
                                    self.mark_changed();
                                }
                            }
                        }
                        ui.add_space(5.0);
                        form_label(ui, t, "Contenu");
                        let mut body = slide.body.clone();
                        if ui.add(TextEdit::multiline(&mut body).desired_rows(7).desired_width(f32::INFINITY)).changed() {
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                if let Some(s) = d.slides.iter_mut().find(|s| s.id == slide.id) {
                                    s.body = body;
                                    self.mark_changed();
                                }
                            }
                        }
                        ui.add_space(5.0);
                        form_label(ui, t, "Notes du présentateur");
                        let mut notes = slide.notes.clone();
                        if ui.add(TextEdit::multiline(&mut notes).desired_rows(3).desired_width(f32::INFINITY)).changed() {
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                if let Some(s) = d.slides.iter_mut().find(|s| s.id == slide.id) {
                                    s.notes = notes;
                                    self.mark_changed();
                                }
                            }
                        }
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            if icon_button(ui, t, Icon::Doc, 12.0, false).on_hover_text("Dupliquer").clicked() {
                                self.duplicate_slide(&deck.id, &slide.id);
                            }
                            if icon_button(ui, t, Icon::Trash, 12.0, false).on_hover_text("Supprimer").clicked() {
                                self.delete_slide(&deck.id, &slide.id);
                            }
                        });
                    }
                });
            });
        });
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            for (i, _) in deck.slides.iter().enumerate() {
                let (r, resp) = ui.allocate_exact_size(Vec2::new(18.0, 5.0), Sense::click());
                ui.painter().rect_filled(r, CornerRadius::same(3), if i == self.deck.slide { t.accent.deep } else { Color32::from_rgba_unmultiplied(150, 140, 170, 40) });
                if resp.clicked() {
                    self.deck.slide = i;
                }
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new("F5 pour présenter · cliquez une diapositive pour la modifier").font(regular(8.5)).color(t.faint));
            });
        });
    }

    fn add_slide(&mut self, deck_id: &str) {
        self.snapshot();
        let s = Slide::new("bullets");
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck_id) {
            d.slides.insert(self.deck.slide + 1, s.clone());
            d.selected_slide_id = s.id;
            d.updated_at = now_ms();
        }
        self.deck.slide = (self.deck.slide + 1).min(self.ws.decks.iter().find(|d| d.id == deck_id).map(|d| d.slides.len() - 1).unwrap_or(0));
        self.mark_changed();
    }

    fn duplicate_slide(&mut self, deck_id: &str, slide_id: &str) {
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck_id) {
            if let Some(pos) = d.slides.iter().position(|s| s.id == slide_id) {
                let mut copy = d.slides[pos].clone();
                copy.id = new_id("s");
                d.slides.insert(pos + 1, copy);
                d.updated_at = now_ms();
            }
        }
        self.mark_changed();
        self.toast("Diapositive dupliquée.");
    }

    fn delete_slide(&mut self, deck_id: &str, slide_id: &str) {
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck_id) {
            if d.slides.len() > 1 {
                d.slides.retain(|s| s.id != slide_id);
                d.updated_at = now_ms();
                if d.selected_slide_id == slide_id {
                    d.selected_slide_id = d.slides[0].id.clone();
                }
            }
        }
        self.deck.slide = self.deck.slide.min(self.ws.decks.iter().find(|d| d.id == deck_id).map(|d| d.slides.len().saturating_sub(1)).unwrap_or(0));
        self.mark_changed();
        self.toast("Diapositive supprimée.");
    }

    pub fn present_overlay(&mut self, ctx: &egui::Context, t: &Theme) {
        if !self.deck.presenting {
            return;
        }
        let deck = self.ws.decks.iter().find(|d| d.id == self.ws.selected_deck_id).cloned();
        let Some(deck) = deck else { return };
        let screen = ctx.screen_rect();
        egui::Area::new(Id::new("present_overlay"))
            .order(egui::Order::Foreground)
            .fixed_pos(screen.min)
            .show(ctx, |ui| {
                let (rect, _) = ui.allocate_exact_size(screen.size(), Sense::click());
                ui.painter().rect_filled(rect, CornerRadius::ZERO, if self.deck.black { Color32::BLACK } else { Color32::from_rgb(22, 20, 34) });
                if !self.deck.black {
                    if let Some(slide) = deck.slides.get(self.deck.slide) {
                        let scale = (rect.width() / 16.0).min((rect.height() - 70.0) / 9.0);
                        let size = Vec2::new(16.0 * scale, 9.0 * scale);
                        let sr = Rect::from_center_size(rect.center() - Vec2::new(0.0, 14.0), size);
                        paint_slide(ui, sr, slide, &deck.theme, t);
                    }
                    // progress
                    let bar = Rect::from_min_size(Pos2::new(rect.left(), rect.bottom() - 5.0), Vec2::new(rect.width() * (self.deck.slide + 1) as f32 / deck.slides.len().max(1) as f32, 4.0));
                    ui.painter().rect_filled(bar, CornerRadius::ZERO, t.accent.color);
                    ui.painter().text(Pos2::new(rect.left() + 18.0, rect.bottom() - 20.0), Align2::LEFT_CENTER, format!("{} / {}", self.deck.slide + 1, deck.slides.len()), regular(9.0), Color32::from_rgb(200, 194, 215));
                    ui.painter().text(Pos2::new(rect.right() - 18.0, rect.bottom() - 20.0), Align2::RIGHT_CENTER, "â† → · B noir · Échap", regular(9.0), Color32::from_rgb(200, 194, 215));
                    if self.deck.notes {
                        if let Some(s) = deck.slides.get(self.deck.slide) {
                            let notes_rect = Rect::from_min_size(Pos2::new(rect.left() + 18.0, rect.bottom() - 110.0), Vec2::new((rect.width() - 36.0).min(700.0), 80.0));
                            ui.painter().rect_filled(notes_rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(255, 255, 255, 30));
                            ui.painter().text(Pos2::new(notes_rect.left() + 12.0, notes_rect.top() + 10.0), Align2::LEFT_TOP, &s.notes, regular(10.0), Color32::from_rgb(225, 220, 235));
                        }
                    }
                }
            });
        if ctx.input(|i| i.pointer.any_click()) {
            if let Some(pos) = ctx.input(|i| i.pointer.interact_pos()) {
                if pos.x < screen.center().x {
                    self.deck.slide = self.deck.slide.saturating_sub(1);
                } else {
                    self.deck.slide = (self.deck.slide + 1).min(deck.slides.len().saturating_sub(1));
                }
            }
        }
    }

    // -------------------------------------------------------------------- charts

    pub fn charts_view(&mut self, ui: &mut Ui, t: &Theme) {
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Graphiques").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new("Transformez vos données en indicateurs clairs, sans quitter le projet.").font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Exporter", Some(Icon::Download)).clicked() {
                    self.export_copy();
                }
                if primary_button(ui, t, "Ajouter au tableau de bord", Some(Icon::Plus)).clicked() {
                    self.toast("Graphique enregistré sur le tableau de bord (démo).");
                }
            });
        });
        ui.add_space(8.0);
        let total_w = ui.available_width();
        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(Vec2::new(236.0, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                card(ui, t, Vec2::new(236.0, 500.0), |ui| {
                    ui.label(RichText::new("Type de graphique").font(semibold(10.5)).color(t.ink));
                    ui.horizontal_wrapped(|ui| {
                        for (kind, label, icon) in [(ChartKind::Bar, "Barres", Icon::Chart), (ChartKind::Donut, "Donut", Icon::Timeline), (ChartKind::Line, "Courbe", Icon::Timeline)] {
                            let active = self.charts.kind == kind;
                            let (rect, resp) = ui.allocate_exact_size(Vec2::new(68.0, 48.0), Sense::click());
                            if active || resp.hovered() {
                                ui.painter().rect_filled(rect, CornerRadius::same(9), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 110) });
                            }
                            paint_icon(ui.painter(), Pos2::new(rect.center().x, rect.top() + 16.0), 10.0, icon, if active { t.accent.ink } else { t.muted });
                            ui.painter().text(Pos2::new(rect.center().x, rect.bottom() - 11.0), Align2::CENTER_CENTER, label, regular(8.8), t.muted);
                            if resp.clicked() {
                                self.charts.kind = kind;
                            }
                        }
                    });
                    ui.add_space(12.0);
                    ui.label(RichText::new("Axe des catégories").font(semibold(10.0)).color(t.ink));
                    egui::ComboBox::from_id_salt("chart_dim")
                        .selected_text(match self.charts.dim { ChartDim::Status => "Statut", ChartDim::Assignee => "Personne assignée", ChartDim::Tag => "Étiquette" })
                        .width(210.0)
                        .show_ui(ui, |ui| {
                            ui.selectable_value(&mut self.charts.dim, ChartDim::Status, "Statut");
                            ui.selectable_value(&mut self.charts.dim, ChartDim::Assignee, "Personne assignée");
                            ui.selectable_value(&mut self.charts.dim, ChartDim::Tag, "Étiquette");
                        });
                    ui.add_space(8.0);
                    ui.label(RichText::new("Valeur mesurée").font(semibold(10.0)).color(t.ink));
                    egui::ComboBox::from_id_salt("chart_measure")
                        .selected_text(match self.charts.measure { ChartMeasure::Count => "Nombre de tâches", ChartMeasure::Budget => "Budget (€)", ChartMeasure::Progress => "Avancement moyen (%)" })
                        .width(210.0)
                        .show_ui(ui, |ui| {
                            ui.selectable_value(&mut self.charts.measure, ChartMeasure::Count, "Nombre de tâches");
                            ui.selectable_value(&mut self.charts.measure, ChartMeasure::Budget, "Budget (€)");
                            ui.selectable_value(&mut self.charts.measure, ChartMeasure::Progress, "Avancement moyen (%)");
                        });
                    ui.add_space(8.0);
                    ui.checkbox(&mut self.charts.values, RichText::new("Afficher les valeurs").font(regular(10.0)).color(t.muted));
                    ui.add_space(10.0);
                    ui.label(RichText::new("Les données viennent du projet. Chaque barre regroupe les tâches d'une catégorie.").font(regular(8.8)).color(t.faint));
                });
            });
            ui.add_space(10.0);
            ui.allocate_ui_with_layout(Vec2::new(total_w - 246.0, ui.available_height()), Layout::top_down(Align::Min), |ui| {
                ScrollArea::vertical().id_salt("charts_scroll").auto_shrink([false, false]).show(ui, |ui| {
                    let cats = self.chart_categories();
                    let total: f32 = cats.iter().map(|c| c.2).sum();
                    let title = match (self.charts.kind, self.charts.measure) {
                        (ChartKind::Line, _) => "Avancement dans le temps".to_string(),
                        (_, ChartMeasure::Count) => format!("Tâches par {}", dim_label(self.charts.dim).to_lowercase()),
                        (_, ChartMeasure::Budget) => format!("Budget par {}", dim_label(self.charts.dim).to_lowercase()),
                        _ => format!("Avancement moyen par {}", dim_label(self.charts.dim).to_lowercase()),
                    };
                    let sub = if self.charts.kind == ChartKind::Line {
                        "Planifié et réalisé sur les huit semaines du projet".to_string()
                    } else {
                        format!("{} tâches · {} au total", self.ws.tasks.len(), measure_value(total, self.charts.measure))
                    };
                    card(ui, t, Vec2::new(ui.available_width(), 430.0), |ui| {
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(RichText::new(title).font(semibold(13.0)).color(t.ink));
                                ui.label(RichText::new(sub).font(regular(9.5)).color(t.faint));
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                chip(ui, if self.charts.kind == ChartKind::Bar { "Barres" } else if self.charts.kind == ChartKind::Donut { "Donut" } else { "Courbe" }, t.accent.ink, t.accent.soft);
                            });
                        });
                        ui.add_space(4.0);
                        if self.charts.kind == ChartKind::Line {
                            chart_line(ui, t);
                        } else if self.charts.kind == ChartKind::Donut {
                            ui.horizontal(|ui| {
                                donut_custom(ui, t, 220.0, &cats, total);
                                ui.add_space(20.0);
                                ui.vertical(|ui| {
                                    ui.add_space(24.0);
                                    let mut legend_h = 0.0;
                                    for (label, color, value, _count) in &cats {
                                        ui.horizontal(|ui| {
                                            let (r, _) = ui.allocate_exact_size(Vec2::new(10.0, 10.0), Sense::hover());
                                            ui.painter().circle_filled(r.center(), 4.0, *color);
                                            ui.label(RichText::new(label).font(regular(10.0)).color(t.muted));
                                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                                ui.label(RichText::new(measure_value(*value, self.charts.measure)).font(semibold(10.0)).color(t.ink));
                                                ui.label(RichText::new(format!("{} %", if total > 0.0 { (value / total * 100.0).round() as i32 } else { 0 })).font(regular(8.5)).color(t.faint));
                                            });
                                        });
                                        legend_h += 24.0;
                                    }
                                    let _ = legend_h;
                                });
                            });
                        } else {
                            bar_custom(ui, t, &cats, self.charts.values, self.charts.measure);
                        }
                    });
                    if self.charts.kind != ChartKind::Line {
                        ui.add_space(10.0);
                        card(ui, t, Vec2::new(ui.available_width(), 220.0), |ui| {
                            ui.label(RichText::new("Données").font(semibold(13.0)).color(t.ink));
                            ui.label(RichText::new("Le détail derrière le graphique").font(regular(9.5)).color(t.faint));
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                for (h, w) in [(dim_label(self.charts.dim), 150.0), ("Tâches", 60.0), ("Budget", 110.0), ("Avancement", 110.0)] {
                                    let (r, _) = ui.allocate_exact_size(Vec2::new(w, 24.0), Sense::hover());
                                    ui.painter().text(r.left_center(), Align2::LEFT_CENTER, h, semibold(9.0), t.muted);
                                }
                            });
                            for (label, color, value, _count) in &cats {
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(Vec2::new(150.0, 24.0), Sense::hover());
                                    ui.painter().circle_filled(Pos2::new(r.left() + 5.0, r.center().y), 3.5, *color);
                                    ui.painter().text(Pos2::new(r.left() + 14.0, r.center().y), Align2::LEFT_CENTER, label, regular(9.5), t.ink);
                                    let n = cats.iter().find(|(l, _, _, _)| l == label).map(|c| c.3).unwrap_or(0);
                                    let (r2, _) = ui.allocate_exact_size(Vec2::new(60.0, 24.0), Sense::hover());
                                    ui.painter().text(r2.left_center(), Align2::LEFT_CENTER, n.to_string(), regular(9.0), t.muted);
                                    let (sum_budget, avg_progress) = self.category_metrics(label);
                                    let (r3, _) = ui.allocate_exact_size(Vec2::new(110.0, 24.0), Sense::hover());
                                    ui.painter().text(r3.left_center(), Align2::LEFT_CENTER, format_money(sum_budget), regular(9.0), t.muted);
                                    let (r4, _) = ui.allocate_exact_size(Vec2::new(110.0, 24.0), Sense::hover());
                                    let bar = Rect::from_min_size(Pos2::new(r4.left(), r4.center().y - 3.0), Vec2::new(60.0, 6.0));
                                    ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 26));
                                    ui.painter().rect_filled(Rect::from_min_size(bar.min, Vec2::new(60.0 * (avg_progress / 100.0).clamp(0.0, 1.0), 6.0)), CornerRadius::same(3), t.accent.deep);
                                    let _ = value;
                                });
                            }
                        });
                    }
                    ui.add_space(10.0);
                    ui.horizontal(|ui| {
                        let items = [
                            ("Avancement moyen", format!("{} %", self.ws.progress())),
                            ("Budget total", format_money(self.ws.total_budget())),
                            ("Tâches à risque", self.ws.attention_count().to_string()),
                            ("Personnes impliquées", self.people.len().to_string()),
                        ];
                        for (label, value) in items {
                            let w = (ui.available_width() - 24.0) / 4.0;
                            let (rect, _) = ui.allocate_exact_size(Vec2::new(w, 64.0), Sense::hover());
                            ui.painter().rect_filled(rect, CornerRadius::same(11), Color32::from_rgba_unmultiplied(255, 255, 255, 120));
                            ui.painter().text(Pos2::new(rect.left() + 12.0, rect.top() + 14.0), Align2::LEFT_CENTER, label, regular(8.8), t.faint);
                            ui.painter().text(Pos2::new(rect.left() + 12.0, rect.bottom() - 18.0), Align2::LEFT_CENTER, value, semibold(17.0), t.ink);
                            ui.add_space(8.0);
                        }
                    });
                    ui.add_space(10.0);
                });
            });
        });
    }

    fn category_metrics(&self, label: &str) -> (i64, f32) {
        let tasks: Vec<&Task> = self
            .ws
            .tasks
            .iter()
            .filter(|task| self.ws.is_root(task))
            .filter(|task| match self.charts.dim {
                ChartDim::Status => self.ws.status_name(task.status) == label,
                ChartDim::Assignee => self
                    .people
                    .iter()
                    .find(|p| p.id == task.assignee)
                    .map(|p| p.name.split_whitespace().next().unwrap_or(""))
                    .unwrap_or("")
                    == label,
                ChartDim::Tag => task.tag == label,
            })
            .collect();
        let budget = tasks.iter().map(|t| t.budget).sum();
        let progress = if tasks.is_empty() { 0.0 } else { tasks.iter().map(|t| t.progress as f32).sum::<f32>() / tasks.len() as f32 };
        (budget, progress)
    }

    fn chart_categories(&self) -> Vec<(String, Color32, f32, usize)> {
        use std::collections::HashMap;
        let t = self.theme();
        let mut map: HashMap<String, (String, Color32, f32, usize, f32)> = HashMap::new();
        for task in &self.ws.tasks {
            if !self.ws.is_root(task) {
                continue;
            }
            let (key, label, color) = match self.charts.dim {
                ChartDim::Status => (task.status.key().to_string(), self.ws.status_name(task.status).to_string(), t.status[task.status.order()]),
                ChartDim::Assignee => {
                    let p = self.people.iter().find(|p| p.id == task.assignee);
                    (task.assignee.clone(), p.map(|p| p.name.split_whitespace().next().unwrap_or("").to_string()).unwrap_or_else(|| "—".into()), Color32::from_rgb(127, 164, 235))
                }
                ChartDim::Tag => (task.tag.clone(), task.tag.clone(), t.tag(&task.tag).0),
            };
            let e = map.entry(key).or_insert((label, color, 0.0, 0, 0.0));
            e.2 += 1.0;
            e.3 += 1;
            e.4 += task.progress as f32;
        }
        let mut v: Vec<(String, Color32, f32, usize)> = map
            .into_values()
            .map(|(label, color, count, n, progress_sum)| {
                let value = match self.charts.measure {
                    ChartMeasure::Count => count,
                    ChartMeasure::Budget => 0.0,
                    ChartMeasure::Progress => progress_sum / n.max(1) as f32,
                };
                (label, color, value, n)
            })
            .collect();
        if self.charts.measure == ChartMeasure::Budget {
            for (label, _, value, n) in &mut v {
                *value = self
                    .ws
                    .tasks
                    .iter()
                    .filter(|task| match self.charts.dim {
                        ChartDim::Status => self.ws.status_name(task.status) == label,
                        ChartDim::Assignee => self.people.iter().find(|p| p.id == task.assignee).map(|p| p.name.split_whitespace().next().unwrap_or("")).unwrap_or("") == label,
                        ChartDim::Tag => &task.tag == label,
                    })
                    .map(|task| task.budget as f32)
                    .sum();
                let _ = n;
            }
        }
        v.sort_by(|a, b| {
            let by_value = b.2.partial_cmp(&a.2).unwrap_or(std::cmp::Ordering::Equal);
            if by_value != std::cmp::Ordering::Equal {
                return by_value;
            }
            if self.charts.dim == ChartDim::Status {
                let order = |label: &str| Status::ALL.iter().find(|s| self.ws.status_name(**s) == label).map(|s| s.order()).unwrap_or(9);
                order(&a.0).cmp(&order(&b.0))
            } else {
                a.0.cmp(&b.0)
            }
        });
        v
    }

    // -------------------------------------------------------------------- veille

    pub fn watch_view(&mut self, ui: &mut Ui, t: &Theme) {
        if !self.ws.feeds.iter().any(|f| f.id == self.ws.selected_feed_id) {
            self.ws.selected_feed_id = self.ws.feeds.first().map(|f| f.id.clone()).unwrap_or_default();
        }
        let total: usize = self.ws.feeds.iter().map(|f| f.items.len()).sum();
        let pending = self.ws.watch_count(Curation::AQualifier);
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Veille & curation").font(semibold(24.0)).color(t.ink));
                ui.label(RichText::new("Collecter, trier, qualifier et transformer la veille en décisions. Les flux RSS arrivent ici.").font(regular(11.0)).color(t.muted));
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if primary_button(ui, t, "Actualiser tout", Some(Icon::Rss)).clicked() {
                    self.refresh_all_feeds();
                }
                if ghost_button(ui, t, if self.watch.method_open { "Masquer la méthode" } else { "Méthode de curation" }, Some(Icon::Sparkle)).clicked() {
                    self.watch.method_open = !self.watch.method_open;
                }
                if ghost_button(ui, t, "Ajouter un flux", Some(Icon::Plus)).clicked() {
                    self.watch.show_add = !self.watch.show_add;
                }
            });
        });
        ui.add_space(6.0);
        ui.horizontal(|ui| {
            chip(ui, &format!("{} flux", self.ws.feeds.len()), t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 160));
            chip(ui, &format!("{total} articles"), t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 140));
            chip(ui, &format!("{pending} à qualifier"), t.accent.ink, t.accent.soft);
            chip(ui, &format!("{} retenus", self.ws.watch_count(Curation::Retenu)), Color32::from_rgb(52, 122, 102), Color32::from_rgb(226, 247, 238));
            chip(ui, &format!("{} à explorer", self.ws.watch_count(Curation::AExplorer)), Color32::from_rgb(176, 99, 65), Color32::from_rgb(255, 240, 231));
            if !self.watch_pending.is_empty() || self.watch_rx.is_some() {
                ui.label(RichText::new(format!("Réception en cours · {} flux en attente", self.watch_pending.len())).font(regular(9.0)).color(t.accent.ink));
            }
        });
        ui.add_space(8.0);

        let body_h = (ui.available_height() - 4.0).max(300.0);
        ui.horizontal_top(|ui| {
            // colonne des flux
            ui.allocate_ui_with_layout(Vec2::new(258.0, body_h), Layout::top_down(Align::Min), |ui| {
                ScrollArea::vertical().id_salt("watch_feeds").auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.label(RichText::new("Vos sources").font(semibold(11.0)).color(t.ink));
                    ui.label(RichText::new("Un flux par sujet, à qualifier régulièrement.").font(regular(8.8)).color(t.faint));
                    ui.add_space(5.0);
                    let feeds: Vec<(String, String, String, usize, usize, String)> = self
                        .ws
                        .feeds
                        .iter()
                        .map(|f| (f.id.clone(), f.title.clone(), f.last_error.clone(), f.items.len(), f.count(Curation::AQualifier), f.category.clone()))
                        .collect();
                    for (id, title, err, n, new, category) in feeds {
                        let active = id == self.ws.selected_feed_id;
                        let (rect, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 58.0), Sense::click());
                        ui.painter().rect_filled(rect, CornerRadius::same(11), if active { Color32::from_rgba_unmultiplied(255, 255, 255, 220) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 80) });
                        if active {
                            ui.painter().rect_stroke(rect, CornerRadius::same(11), Stroke::new(1.0, t.accent.color), StrokeKind::Inside);
                        }
                        paint_icon(ui.painter(), Pos2::new(rect.left() + 16.0, rect.top() + 18.0), 8.0, Icon::Rss, if active { t.accent.ink } else { t.muted });
                        ui.painter().text(Pos2::new(rect.left() + 30.0, rect.top() + 17.0), Align2::LEFT_CENTER, truncate(&title, 24), semibold(10.3), t.ink);
                        ui.painter().text(Pos2::new(rect.left() + 30.0, rect.top() + 33.0), Align2::LEFT_CENTER, format!("{category} · {n} article{}", if n > 1 { "s" } else { "" }), regular(8.2), t.faint);
                        if new > 0 {
                            let badge = Rect::from_min_size(Pos2::new(rect.right() - 40.0, rect.top() + 12.0), Vec2::new(28.0, 16.0));
                            ui.painter().rect_filled(badge, CornerRadius::same(7), t.accent.soft);
                            ui.painter().text(badge.center(), Align2::CENTER_CENTER, new.to_string(), semibold(7.8), t.accent.ink);
                        }
                        if !err.is_empty() {
                            paint_icon(ui.painter(), Pos2::new(rect.right() - 16.0, rect.bottom() - 13.0), 5.5, Icon::Warning, t.priority[2]);
                        }
                        if resp.clicked() {
                            self.ws.selected_feed_id = id;
                        }
                        ui.add_space(5.0);
                    }
                    ui.add_space(6.0);
                    if self.watch.show_add || self.ws.feeds.is_empty() {
                        Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 160)).corner_radius(CornerRadius::same(11)).inner_margin(Margin::same(10)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(RichText::new("Nouveau flux RSS").font(semibold(10.0)).color(t.ink));
                            ui.add(TextEdit::singleline(&mut self.watch.feed_url).desired_width(f32::INFINITY).hint_text("https://exemple.fr/feed"));
                            ui.add_space(3.0);
                            ui.add(TextEdit::singleline(&mut self.watch.feed_title).desired_width(f32::INFINITY).hint_text("Nom du flux (optionnel)"));
                            ui.add_space(3.0);
                            ui.add(TextEdit::singleline(&mut self.watch.feed_category).desired_width(f32::INFINITY).hint_text("Catégorie"));
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                if small_primary(ui, t, "Ajouter").clicked() {
                                    self.add_feed();
                                }
                                if small_text(ui, t, "Annuler").clicked() {
                                    self.watch.show_add = false;
                                }
                            });
                            ui.label(RichText::new("Le contenu est lu automatiquement (RSS 2.0 ou Atom).").font(regular(8.3)).color(t.faint));
                        });
                    }
                    ui.add_space(8.0);
                    ui.label(RichText::new("Importer un fichier RSS").font(regular(8.6)).color(t.faint));
                    ui.add(TextEdit::singleline(&mut self.watch.import_path).desired_width(f32::INFINITY).hint_text("C:\\…\\veille.xml"));
                    if small_text(ui, t, "Lire le fichier").clicked() {
                        self.import_watch_file();
                    }
                    ui.add_space(8.0);
                    if !self.ws.feeds.is_empty() {
                        if small_text(ui, t, "Supprimer ce flux").clicked() {
                            let id = self.ws.selected_feed_id.clone();
                            self.snapshot();
                            self.ws.feeds.retain(|f| f.id != id);
                            self.ws.selected_feed_id = self.ws.feeds.first().map(|f| f.id.clone()).unwrap_or_default();
                            self.mark_changed();
                            self.toast("Flux retiré.");
                        }
                    }
                });
            });
            ui.add_space(12.0);

            // contenu du flux sélectionné
            ui.allocate_ui_with_layout(Vec2::new(ui.available_width(), body_h), Layout::top_down(Align::Min), |ui| {
                let feed = self.ws.feed(&self.ws.selected_feed_id).cloned();
                let Some(feed) = feed else {
                    ui.centered_and_justified(|ui| {
                        ui.vertical_centered(|ui| {
                            ui.add_space(60.0);
                            paint_icon(ui.painter(), Pos2::new(ui.cursor().left() + ui.available_width() * 0.5, ui.cursor().top()), 22.0, Icon::Rss, t.faint);
                            ui.add_space(24.0);
                            ui.label(RichText::new("Ajoutez un premier flux pour commencer votre veille.").font(regular(11.0)).color(t.faint));
                        });
                    });
                    return;
                };
                ScrollArea::vertical().id_salt("watch_items").auto_shrink([false, false]).show(ui, |ui| {
                    ui.set_width(ui.available_width());
                    ui.horizontal(|ui| {
                        ui.vertical(|ui| {
                            ui.label(RichText::new(&feed.title).font(semibold(16.0)).color(t.ink));
                            let sync = if feed.last_sync > 0 {
                                let mins = ((now_ms() - feed.last_sync).max(0)) / 60_000;
                                if mins < 60 { format!("synchronisé il y a {mins} min") } else { format!("synchronisé il y a {} h", mins / 60) }
                            } else if feed.url.is_empty() {
                                "Aucun flux associé : ajoutez son adresse RSS.".to_string()
                            } else {
                                "Jamais synchronisé".to_string()
                            };
                            ui.label(RichText::new(format!("{} · {sync}", feed.category)).font(regular(9.0)).color(t.faint));
                            if !feed.url.is_empty() {
                                ui.label(RichText::new(&feed.url).font(regular(8.2)).color(t.accent.ink));
                            }
                        });
                        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                            if ghost_button(ui, t, "Actualiser", Some(Icon::Rss)).clicked() {
                                self.queue_feed(&feed.id);
                            }
                        });
                    });
                    if !feed.last_error.is_empty() {
                        Frame::new().fill(Color32::from_rgb(255, 244, 238)).corner_radius(CornerRadius::same(9)).inner_margin(Margin::same(9)).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.label(RichText::new(format!("Dernière réception : {}", feed.last_error)).font(regular(9.2)).color(Color32::from_rgb(170, 100, 70)));
                        });
                    }
                    ui.add_space(6.0);

                    if self.watch.method_open {
                        Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 155)).corner_radius(CornerRadius::same(13)).inner_margin(Margin::same(12)).stroke(Stroke::new(1.0, t.line)).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.horizontal(|ui| {
                                ui.label(RichText::new("Méthode de curation").font(semibold(11.5)).color(t.ink));
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    chip(ui, "4 étapes", t.accent.ink, t.accent.soft);
                                });
                            });
                            ui.add_space(3.0);
                            let steps = [
                                ("1. Collecter", format!("{} flux suivis, {} articles reçus.", self.ws.feeds.len(), total), Icon::Rss),
                                ("2. Trier", format!("{} articles à qualifier, {} déjà lus.", self.ws.watch_count(Curation::AQualifier), total - self.ws.watch_count(Curation::AQualifier)), Icon::Check),
                                ("3. Qualifier", format!("{} retenus, {} à explorer, {} écartés.", self.ws.watch_count(Curation::Retenu), self.ws.watch_count(Curation::AExplorer), self.ws.watch_count(Curation::Ecarte)), Icon::Flag),
                                ("4. Diffuser", "Transformez un article retenu en tâche pour l'équipe, avec sa source.".to_string(), Icon::ArrowRight),
                            ];
                            for (title, detail, icon) in steps {
                                ui.horizontal(|ui| {
                                    let (r, _) = ui.allocate_exact_size(Vec2::new(22.0, 22.0), Sense::hover());
                                    ui.painter().circle_filled(r.center(), 9.0, t.accent.soft);
                                    paint_icon(ui.painter(), r.center(), 6.0, icon, t.accent.ink);
                                    ui.vertical(|ui| {
                                        ui.label(RichText::new(title).font(semibold(9.5)).color(t.ink));
                                        ui.label(RichText::new(detail).font(regular(8.6)).color(t.muted));
                                    });
                                });
                                ui.add_space(1.0);
                            }
                            ui.add_space(4.0);
                            form_label(ui, t, "Objectif de la veille");
                            let mut objective = self.ws.watch_objective.clone();
                            if ui.add(TextEdit::multiline(&mut objective).desired_rows(2).desired_width(f32::INFINITY)).changed() {
                                self.ws.watch_objective = objective;
                                self.mark_changed();
                            }
                            form_label(ui, t, "Rythme");
                            let mut cadence = self.ws.watch_cadence.clone();
                            if ui.add(TextEdit::singleline(&mut cadence).desired_width(f32::INFINITY)).changed() {
                                self.ws.watch_cadence = cadence;
                                self.mark_changed();
                            }
                        });
                        ui.add_space(7.0);
                    }

                    // filtres
                    ui.horizontal(|ui| {
                        if pill(ui, t, "Tous", self.watch.filter.is_none(), true).clicked() {
                            self.watch.filter = None;
                        }
                        for c in Curation::ALL {
                            if pill(ui, t, c.label(), self.watch.filter == Some(c), true).clicked() {
                                self.watch.filter = Some(c);
                            }
                        }
                        ui.add_space(4.0);
                        search_field(ui, t, &mut self.watch.search, "Chercher dans la veille…", 220.0);
                    });
                    ui.add_space(5.0);

                    let q = self.watch.search.trim().to_lowercase();
                    let mut items: Vec<FeedItem> = feed
                        .items
                        .iter()
                        .filter(|i| self.watch.filter.map(|c| i.status == c).unwrap_or(true))
                        .filter(|i| q.is_empty() || i.title.to_lowercase().contains(&q) || i.summary.to_lowercase().contains(&q) || i.note.to_lowercase().contains(&q))
                        .cloned()
                        .collect();
                    items.sort_by(|a, b| a.status.order().cmp(&b.status.order()).then(b.score.cmp(&a.score)).then(b.added_at.cmp(&a.added_at)));
                    if items.is_empty() {
                        ui.add_space(18.0);
                        ui.label(RichText::new("Aucun article dans ce filtre. Actualisez le flux ou changez de filtre.").font(regular(10.0)).color(t.faint));
                    }
                    for item in items {
                        let (fg, bg) = match item.status {
                            Curation::Retenu => (Color32::from_rgb(52, 122, 102), Color32::from_rgb(230, 248, 241)),
                            Curation::AExplorer => (Color32::from_rgb(176, 99, 65), Color32::from_rgb(255, 241, 232)),
                            Curation::Ecarte => (t.faint, Color32::from_rgb(242, 239, 246)),
                            Curation::AQualifier => (t.muted, Color32::from_rgba_unmultiplied(255, 255, 255, 160)),
                        };
                        Frame::new().fill(Color32::from_rgba_unmultiplied(255, 255, 255, 205)).corner_radius(CornerRadius::same(12)).inner_margin(Margin::same(12)).stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 220))).show(ui, |ui| {
                            ui.set_width(ui.available_width());
                            ui.horizontal(|ui| {
                                chip(ui, item.status.label(), fg, bg);
                                if !item.published.is_empty() {
                                    ui.label(RichText::new(truncate(&item.published, 28)).font(regular(8.5)).color(t.faint));
                                }
                                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                    if small_text(ui, t, "+").on_hover_text("Plus pertinent").clicked() {
                                        if let Some(it) = self.ws.feeds.iter_mut().flat_map(|f| f.items.iter_mut()).find(|i| i.id == item.id) {
                                            it.score = (it.score + 1).min(3);
                                        }
                                        self.mark_changed();
                                    }
                                    ui.label(RichText::new(format!("{}", item.score)).font(semibold(9.0)).color(t.accent.ink));
                                    if small_text(ui, t, "−").clicked() {
                                        if let Some(it) = self.ws.feeds.iter_mut().flat_map(|f| f.items.iter_mut()).find(|i| i.id == item.id) {
                                            it.score = (it.score - 1).max(-1);
                                        }
                                        self.mark_changed();
                                    }
                                });
                            });
                            ui.add_space(2.0);
                            ui.label(RichText::new(&item.title).font(semibold(13.0)).color(t.ink));
                            if !item.summary.is_empty() {
                                ui.label(RichText::new(truncate(&item.summary, 360)).font(regular(9.5)).color(t.muted));
                            }
                            ui.add_space(4.0);
                            ui.horizontal(|ui| {
                                for c in Curation::ALL {
                                    let (cfg, cbg) = match c {
                                        Curation::Retenu => (Color32::from_rgb(52, 122, 102), Color32::from_rgb(230, 248, 241)),
                                        Curation::AExplorer => (Color32::from_rgb(176, 99, 65), Color32::from_rgb(255, 241, 232)),
                                        Curation::Ecarte => (t.muted, Color32::from_rgb(242, 239, 246)),
                                        Curation::AQualifier => (t.muted, Color32::from_rgb(238, 236, 244)),
                                    };
                                    if pill(ui, t, c.label(), item.status == c, true).on_hover_text(c.hint()).clicked() {
                                        if let Some(it) = self.ws.feeds.iter_mut().flat_map(|f| f.items.iter_mut()).find(|i| i.id == item.id) {
                                            it.status = c;
                                        }
                                        self.mark_changed();
                                    }
                                    let _ = (cfg, cbg);
                                }
                                if !item.link.trim().is_empty() && small_text(ui, t, "Ouvrir l'article").clicked() {
                                    ui.ctx().open_url(egui::OpenUrl { url: item.link.clone(), new_tab: true });
                                }
                                if small_text(ui, t, "Créer une tâche").clicked() {
                                    self.convert_watch_item(&feed.id, &item.id);
                                }
                            });
                            ui.add_space(3.0);
                            let mut note = item.note.clone();
                            if ui.add(TextEdit::singleline(&mut note).desired_width(f32::INFINITY).hint_text("Pourquoi c'est utile au projet ? (note de curation)").font(regular(9.2))).changed() {
                                if let Some(it) = self.ws.feeds.iter_mut().flat_map(|f| f.items.iter_mut()).find(|i| i.id == item.id) {
                                    it.note = note;
                                }
                                self.mark_changed();
                            }
                        });
                        ui.add_space(7.0);
                    }
                    ui.add_space(10.0);
                });
            });
        });
    }
}

// -------------------------------------------------------------- project cards

#[derive(Clone)]
struct ProjectSummary {
    idx: usize,
    name: String,
    description: String,
    client: String,
    reference: String,
    accent: String,
    progress: i32,
    open: usize,
    done: usize,
    total: usize,
    budget: i64,
    consumed: i64,
    attention: usize,
    blocked: usize,
    overdue: usize,
    next: Option<(String, String)>,
    manager: Option<(String, String, String)>,
}

#[derive(Clone)]
enum PortfolioAction {
    Open(usize),
    Edit(usize),
    Duplicate(usize),
    Delete(usize),
    NewProject,
    OpenTask(usize, String),
}

fn project_initials(name: &str) -> String {
    name.split_whitespace()
        .filter_map(|word| word.chars().next())
        .take(2)
        .collect::<String>()
        .to_uppercase()
}

fn toggle_chip(ui: &mut Ui, t: &Theme, label: &str, active: bool) -> bool {
    let galley = ui.painter().layout_no_wrap(label.to_string(), if active { semibold(9.3) } else { regular(9.3) }, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 26.0, 28.0), Sense::click());
    ui.painter().rect_filled(
        rect,
        CornerRadius::same(9),
        if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 135) },
    );
    ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, if active { t.accent.color } else { t.line }), StrokeKind::Inside);
    ui.painter().circle_filled(Pos2::new(rect.left() + 12.0, rect.center().y), 3.2, if active { t.accent.deep } else { t.faint });
    ui.painter().galley(Pos2::new(rect.left() + 19.0, rect.center().y - galley.size().y * 0.5), galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand).clicked()
}

fn project_card(ui: &mut Ui, t: &Theme, w: f32, p: &ProjectSummary, active: bool) -> Option<PortfolioAction> {
    let h = 224.0;
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, h), Sense::hover());
    let accent = parse_hex(&p.accent);
    glass_panel(ui.painter(), rect, t, 16, true);
    let header = Rect::from_min_size(rect.min, Vec2::new(w, 80.0));
    ui.painter().rect_filled(header, CornerRadius::same(16), Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 30));
    ui.painter().rect_filled(Rect::from_min_size(rect.min + Vec2::new(14.0, 0.0), Vec2::new(w - 28.0, 3.0)), CornerRadius::same(2), accent);
    if active {
        ui.painter().rect_stroke(rect, CornerRadius::same(16), Stroke::new(1.6, accent), StrokeKind::Inside);
    }

    let badge = Rect::from_min_size(rect.min + Vec2::new(16.0, 18.0), Vec2::splat(38.0));
    ui.painter().rect_filled(badge, CornerRadius::same(11), Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 150));
    ui.painter().rect_stroke(badge, CornerRadius::same(11), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 190)), StrokeKind::Inside);
    ui.painter().text(badge.center(), Align2::CENTER_CENTER, project_initials(&p.name), semibold(11.0), Color32::from_rgb(66, 58, 82));

    let chip_w = 58.0;
    let title_w = (w - 16.0 - 62.0 - if active { chip_w + 8.0 } else { 0.0 }).max(80.0);
    let title_font = semibold(13.2);
    let title_galley = ui.painter().layout_no_wrap(truncate(&p.name, ((title_w / 6.7) as usize).max(8)), title_font, t.ink);
    ui.painter().galley(Pos2::new(rect.left() + 62.0, rect.top() + 21.0), title_galley, t.ink);
    if active {
        let chip = Rect::from_min_size(Pos2::new(rect.right() - chip_w - 14.0, rect.top() + 20.0), Vec2::new(chip_w, 20.0));
        ui.painter().rect_filled(chip, CornerRadius::same(7), Color32::from_rgba_unmultiplied(255, 255, 255, 180));
        ui.painter().text(chip.center(), Align2::CENTER_CENTER, "Ouvert", semibold(8.0), t.accent.ink);
    }
    let meta = if !p.client.trim().is_empty() {
        format!("{} · {}", p.client, p.reference)
    } else if !p.reference.trim().is_empty() {
        p.reference.clone()
    } else {
        "Sans client renseigné".to_string()
    };
    ui.painter().text(
        Pos2::new(rect.left() + 62.0, rect.top() + 41.0),
        Align2::LEFT_CENTER,
        truncate(&meta, ((w - 80.0) / 5.0) as usize),
        regular(8.8),
        t.faint,
    );
    ui.painter().text(
        Pos2::new(rect.left() + 16.0, rect.top() + 60.0),
        Align2::LEFT_CENTER,
        truncate(&p.description, ((w - 32.0) / 5.1) as usize),
        regular(9.0),
        t.muted,
    );

    // progress + alerts
    ui.painter().text(Pos2::new(rect.left() + 16.0, rect.top() + 88.0), Align2::LEFT_CENTER, "Avancement", regular(8.5), t.faint);
    ui.painter().text(Pos2::new(rect.right() - 16.0, rect.top() + 88.0), Align2::RIGHT_CENTER, format!("{} %", p.progress), semibold(10.0), t.ink);
    let bar = Rect::from_min_size(Pos2::new(rect.left() + 16.0, rect.top() + 97.0), Vec2::new(w - 32.0, 5.0));
    ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 24));
    ui.painter().rect_filled(Rect::from_min_size(bar.min, Vec2::new(bar.width() * p.progress as f32 / 100.0, 5.0)), CornerRadius::same(3), accent);

    ui.painter().line_segment(
        [Pos2::new(rect.left() + 16.0, rect.top() + 114.0), Pos2::new(rect.right() - 16.0, rect.top() + 114.0)],
        Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 28)),
    );
    let cell_w = (w - 32.0) / 3.0;
    let stats = [
        ("TERMINÉES", format!("{} / {}", p.done, p.total)),
        ("BUDGET", format_money(p.budget)),
        ("ALERTES", format!("{}", p.attention)),
    ];
    for (i, (label, value)) in stats.iter().enumerate() {
        let x = rect.left() + 16.0 + cell_w * i as f32;
        ui.painter().text(Pos2::new(x, rect.top() + 128.0), Align2::LEFT_CENTER, *label, semibold(7.2), t.faint);
        let color = if *label == "ALERTES" && p.attention > 0 { Color32::from_rgb(190, 95, 100) } else { t.ink };
        ui.painter().text(Pos2::new(x, rect.top() + 141.0), Align2::LEFT_CENTER, truncate(value, ((cell_w - 6.0) / 5.6) as usize), semibold(10.2), color);
    }
    let deadline = match &p.next {
        Some((title, end)) => format!("Prochaine : {} · {}", truncate(title, 26), fmt_short(end)),
        None => "Aucune échéance ouverte".to_string(),
    };
    ui.painter().text(Pos2::new(rect.left() + 16.0, rect.top() + 161.0), Align2::LEFT_CENTER, deadline, regular(8.8), t.muted);
    if let Some((name, initials, color)) = &p.manager {
        let avatar = Rect::from_center_size(Pos2::new(rect.right() - 24.0, rect.top() + 161.0), Vec2::splat(20.0));
        ui.painter().circle_filled(avatar.center(), 10.0, parse_hex(color));
        ui.painter().text(avatar.center(), Align2::CENTER_CENTER, initials, semibold(7.0), Color32::from_rgb(70, 62, 88));
        let _ = name;
    }
    ui.painter().line_segment(
        [Pos2::new(rect.left() + 16.0, rect.bottom() - 38.0), Pos2::new(rect.right() - 16.0, rect.bottom() - 38.0)],
        Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 24)),
    );

    let mut out = None;
    let body = Rect::from_min_max(rect.min, Pos2::new(rect.right(), rect.bottom() - 40.0));
    let body_resp = ui
        .interact(body, Id::new(("project_body", p.idx, p.name.clone())), Sense::click())
        .on_hover_cursor(egui::CursorIcon::PointingHand);
    if body_resp.clicked() {
        out = Some(PortfolioAction::Open(p.idx));
    }

    let open_rect = Rect::from_min_size(Pos2::new(rect.left() + 16.0, rect.bottom() - 30.0), Vec2::new(78.0, 22.0));
    let open_resp = ui.interact(open_rect, Id::new(("project_open", p.idx)), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
    ui.painter().rect_filled(
        open_rect,
        CornerRadius::same(7),
        if open_resp.hovered() { accent } else { Color32::from_rgba_unmultiplied(accent.r(), accent.g(), accent.b(), 165) },
    );
    ui.painter().text(open_rect.center(), Align2::CENTER_CENTER, if active { "Tableau de bord" } else { "Ouvrir" }, semibold(8.8), Color32::from_rgb(58, 50, 76));
    if open_resp.clicked() {
        out = Some(PortfolioAction::Open(p.idx));
    }

    let icon_size = 22.0;
    let actions = [("Modifier", Icon::Settings, PortfolioAction::Edit(p.idx)), ("Dupliquer", Icon::Copy, PortfolioAction::Duplicate(p.idx)), ("Supprimer", Icon::Trash, PortfolioAction::Delete(p.idx))];
    for (i, (tip, icon, act)) in actions.into_iter().enumerate() {
        let x = rect.right() - 16.0 - icon_size - (2 - i) as f32 * (icon_size + 4.0);
        let ir = Rect::from_min_size(Pos2::new(x, rect.bottom() - 30.0), Vec2::splat(icon_size));
        let resp = ui
            .interact(ir, Id::new(("project_action", p.idx, i)), Sense::click())
            .on_hover_text(tip)
            .on_hover_cursor(egui::CursorIcon::PointingHand);
        if resp.hovered() {
            ui.painter().rect_filled(ir, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 200));
        }
        paint_icon(ui.painter(), ir.center(), 7.0, icon, if tip == "Supprimer" { Color32::from_rgb(184, 108, 112) } else { t.muted });
        if resp.clicked() {
            out = Some(act);
        }
    }
    out
}

// ---------------------------------------------------------------- Gestion Plus

impl App {
    pub fn crm_view(&mut self, ui: &mut Ui, t: &Theme) {
        let width = ui.available_width();
        if self.crm_quote_client.is_empty() {
            self.crm_quote_client = self.gestion.clients.first().map(|c| c.id.clone()).unwrap_or_default();
        }
        if self.crm_line_product.is_empty() {
            self.crm_line_product = self.gestion.products.first().map(|p| p.id.clone()).unwrap_or_default();
        }
        if self.crm_selected_quote.is_empty() {
            self.crm_selected_quote = self.gestion.quotes.first().map(|q| q.id.clone()).unwrap_or_default();
        }
        if !self.gestion.quotes.iter().any(|q| q.id == self.crm_selected_quote) {
            self.crm_selected_quote = self.gestion.quotes.first().map(|q| q.id.clone()).unwrap_or_default();
        }
        let mut scroll = ScrollArea::vertical()
            .id_salt("crm_scroll")
            .auto_shrink([false, false])
            .max_height(ui.available_height())
            .scroll_bar_visibility(egui::scroll_area::ScrollBarVisibility::VisibleWhenNeeded);
        if self.screenshot_path.is_some() {
            scroll = scroll.vertical_scroll_offset(0.0);
        }
        scroll.show(ui, |ui| {
            ui.set_width(width);
            self.crm_header(ui, t);
            ui.add_space(10.0);
            self.crm_stats(ui, t, width);
            ui.add_space(10.0);
            self.crm_tabs(ui, t, width);
            ui.add_space(10.0);
            match self.crm_tab {
                CrmTab::Clients => self.crm_clients(ui, t, width),
                CrmTab::Products => self.crm_products(ui, t, width),
                CrmTab::Quotes => self.crm_quotes(ui, t, width),
                CrmTab::Invoices => self.crm_invoices(ui, t, width),
            }
            ui.add_space(8.0);
        });
        self.crm_form_modal(ui.ctx(), t);
    }

    fn crm_header(&mut self, ui: &mut Ui, t: &Theme) {
        let live = format!(
            "Base commune · {} clients · {} devis · {} factures · {} tâches reliées",
            self.gestion.clients.len(),
            self.gestion.quotes.len(),
            self.gestion.invoices.len(),
            self.ws.crm_linked_task_count()
        );
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.set_max_width((ui.available_width() - 330.0).max(380.0));
                ui.label(RichText::new("Gestion Plus").font(semibold(24.0)).color(t.ink));
                ui.label(
                    RichText::new("Une base commune : clients, catalogue, devis et factures partagés par tous les projets.")
                        .font(regular(11.5))
                        .color(t.muted),
                );
                Frame::new()
                    .fill(t.accent.soft)
                    .corner_radius(CornerRadius::same(8))
                    .inner_margin(Margin::symmetric(8, 3))
                    .show(ui, |ui| {
                        ui.horizontal(|ui| {
                            let (dot, _) = ui.allocate_exact_size(Vec2::splat(7.0), Sense::hover());
                            ui.painter().circle_filled(dot.center(), 3.0, t.accent.deep);
                            ui.label(RichText::new(&live).font(regular(8.8)).color(t.accent.ink));
                        });
                    });
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                let (label, form) = match self.crm_tab {
                    CrmTab::Clients => ("Nouveau client", CrmForm::Client),
                    CrmTab::Products => ("Nouveau produit", CrmForm::Product),
                    CrmTab::Quotes => ("Nouveau devis", CrmForm::Quote),
                    CrmTab::Invoices => ("Facturer une tranche", CrmForm::Quote),
                };
                if self.crm_tab == CrmTab::Invoices {
                    if primary_button(ui, t, "Facturation du projet", Some(Icon::Euro)).clicked() {
                        self.go(View::Billing);
                    }
                } else if primary_button(ui, t, label, Some(Icon::Plus)).clicked() {
                    self.crm_form = Some(form);
                }
                ui.add_space(6.0);
                if ghost_button(ui, t, "Voir les tâches", Some(Icon::Board)).clicked() {
                    self.go(View::Kanban);
                }
            });
        });
    }

    fn crm_stats(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        let gap = 8.0;
        let w = ((width - gap * 4.0) / 5.0).max(130.0);
        let revenue = format_money(self.gestion.accepted_revenue().round() as i64);
        let pipeline = format_money(self.gestion.pipeline().round() as i64);
        let pending = self.gestion.pending();
        let invoiced = format_money(self.gestion.invoiced_total().round() as i64);
        let invoices = self.gestion.invoices.len();
        let clients = self.gestion.clients.len();
        let products = self.gestion.products.len();
        let quotes = self.gestion.quotes.len();
        ui.horizontal(|ui| {
            ui.spacing_mut().item_spacing.x = gap;
            stat_card(
                ui, t, w, "CA accepté", &revenue, "devis acceptés", Icon::Euro,
                Color32::from_rgb(230, 244, 236), Color32::from_rgb(76, 148, 115), 0.0, Color32::from_rgb(140, 200, 170),
            );
            stat_card(
                ui, t, w, "Pipeline", &pipeline, &format!("{pending} devis en attente"), Icon::Timeline,
                Color32::from_rgb(255, 240, 228), Color32::from_rgb(186, 123, 74), 0.0, Color32::from_rgb(238, 176, 126),
            );
            stat_card(
                ui, t, w, "Facturé", &invoiced, &format!("{invoices} facture(s)"), Icon::Doc,
                Color32::from_rgb(233, 240, 254), Color32::from_rgb(84, 122, 196), 0.0, Color32::from_rgb(140, 171, 232),
            );
            stat_card(
                ui, t, w, "Clients", &clients.to_string(), &format!("{quotes} devis au total"), Icon::Building,
                Color32::from_rgb(240, 235, 252), Color32::from_rgb(122, 100, 176), 0.0, Color32::from_rgb(183, 166, 235),
            );
            stat_card(
                ui, t, w, "Produits", &products.to_string(), "catalogue partagé", Icon::Box,
                Color32::from_rgb(232, 244, 238), Color32::from_rgb(74, 138, 110), 0.0, Color32::from_rgb(150, 200, 178),
            );
        });
    }

    fn crm_tabs(&mut self, ui: &mut Ui, t: &Theme, _width: f32) {
        ui.horizontal(|ui| {
            for tab in [CrmTab::Clients, CrmTab::Products, CrmTab::Quotes, CrmTab::Invoices] {
                let count = match tab {
                    CrmTab::Clients => self.gestion.clients.len(),
                    CrmTab::Products => self.gestion.products.len(),
                    CrmTab::Quotes => self.gestion.quotes.len(),
                    CrmTab::Invoices => self.gestion.invoices.len(),
                };
                if crm_tab_chip(ui, t, tab.label(), count, self.crm_tab == tab).clicked() {
                    self.crm_tab = tab;
                    self.crm_query.clear();
                    self.crm_delete_armed = None;
                }
                ui.add_space(4.0);
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                search_field(ui, t, &mut self.crm_query, "Rechercher…", 190.0);
            });
        });
    }

    fn crm_clients(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        struct ClientRow {
            client: CrmClient,
            tasks: Vec<(String, String, i32, Color32)>,
            task_count: usize,
            quotes: usize,
            revenue: f64,
        }
        let query = self.crm_query.trim().to_lowercase();
        let rows: Vec<ClientRow> = self
            .gestion
            .clients
            .iter()
            .filter(|c| {
                query.is_empty()
                    || c.name.to_lowercase().contains(&query)
                    || c.contact.to_lowercase().contains(&query)
                    || c.city.to_lowercase().contains(&query)
            })
            .map(|c| {
                let tasks = self
                    .ws
                    .crm_tasks_for_client(&c.id)
                    .into_iter()
                    .map(|task| (task.id.clone(), task.title.clone(), task.progress, gantt_bar_color(task.status)))
                    .collect::<Vec<_>>();
                ClientRow {
                    client: c.clone(),
                    task_count: tasks.len(),
                    tasks,
                    quotes: self.gestion.quotes_for_client(&c.id),
                    revenue: self.gestion.revenue_for_client(&c.id),
                }
            })
            .collect();
        if rows.is_empty() {
            crm_empty(ui, t, "Aucun client ne correspond. Créez-en un pour relier vos tâches.", Icon::Building);
            return;
        }
        let gap = 10.0;
        let cols = if width > 1080.0 { 3 } else if width > 720.0 { 2 } else { 1 };
        let cw = ((width - gap * (cols as f32 - 1.0)) / cols as f32).max(248.0);
        let mut delete: Option<String> = None;
        let mut open_task: Option<String> = None;
        for row in rows.chunks(cols) {
            ui.horizontal(|ui| {
                ui.spacing_mut().item_spacing.x = gap;
                for item in row {
                    let (rect, _) = ui.allocate_exact_size(Vec2::new(cw, 192.0), Sense::hover());
                    glass_panel(ui.painter(), rect, t, 16, true);
                    let inner = rect.shrink2(Vec2::new(14.0, 12.0));
                    ui.scope_builder(egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)), |ui| {
                        ui.set_width(inner.width());
                        ui.set_clip_rect(ui.clip_rect().intersect(inner));
                        ui.horizontal(|ui| {
                            let (avatar, _) = ui.allocate_exact_size(Vec2::splat(32.0), Sense::hover());
                            ui.painter().circle_filled(avatar.center(), 16.0, parse_hex(&item.client.color));
                            ui.painter().text(avatar.center(), Align2::CENTER_CENTER, item.client.initials(), semibold(9.0), Color32::from_rgb(68, 60, 86));
                            ui.vertical(|ui| {
                                ui.label(RichText::new(truncate(&item.client.name, 24)).font(semibold(13.0)).color(t.ink));
                                ui.label(RichText::new(&item.client.segment).font(regular(8.8)).color(t.faint));
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                let armed = self.crm_delete_armed.as_deref() == Some(item.client.id.as_str());
                                let clicked = if armed {
                                    ghost_button(ui, t, "Supprimer ?", None).clicked()
                                } else {
                                    icon_button(ui, t, Icon::Trash, 13.0, false).clicked()
                                };
                                if clicked {
                                    if armed {
                                        delete = Some(item.client.id.clone());
                                    } else {
                                        self.crm_delete_armed = Some(item.client.id.clone());
                                    }
                                }
                            });
                        });
                        ui.add_space(4.0);
                        let facts = [
                            ("Contact", if item.client.contact.is_empty() { "—".to_string() } else { item.client.contact.clone() }),
                            ("Ville", if item.client.city.is_empty() { "—".to_string() } else { item.client.city.clone() }),
                            ("E-mail", if item.client.email.is_empty() { "—".to_string() } else { item.client.email.clone() }),
                        ];
                        for (label, value) in facts {
                            ui.horizontal(|ui| {
                                ui.label(RichText::new(format!("{label}  ")).font(regular(8.5)).color(t.faint));
                                ui.label(RichText::new(truncate(&value, 28)).font(regular(9.2)).color(t.muted));
                            });
                        }
                        ui.add_space(3.0);
                        ui.label(
                            RichText::new(format!(
                                "{} tâche(s) dans ce projet · {} devis · {} signés",
                                item.task_count,
                                item.quotes,
                                format_money(item.revenue.round() as i64)
                            ))
                            .font(regular(8.8))
                            .color(t.faint),
                        );
                        ui.add_space(3.0);
                        for (id, title, progress, color) in item.tasks.iter().take(2) {
                            ui.horizontal(|ui| {
                                let (dot, _) = ui.allocate_exact_size(Vec2::splat(7.0), Sense::hover());
                                ui.painter().circle_filled(dot.center(), 3.0, *color);
                                if small_text(ui, t, &format!("{} · {} %", truncate(title, 20), progress)).clicked() {
                                    open_task = Some(id.clone());
                                }
                            });
                        }
                    });
                }
            });
            ui.add_space(gap);
        }
        if let Some(id) = delete {
            self.delete_crm_client(&id);
        }
        if let Some(id) = open_task {
            self.open_task(&id);
        }
    }

    fn crm_products(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        let query = self.crm_query.trim().to_lowercase();
        let rows: Vec<(CrmProduct, Vec<(String, String)>)> = self
            .gestion
            .products
            .iter()
            .filter(|p| query.is_empty() || p.name.to_lowercase().contains(&query) || p.category.to_lowercase().contains(&query))
            .map(|p| {
                (p.clone(), self.ws.crm_tasks_for_product(&p.id).into_iter().map(|task| (task.id.clone(), task.title.clone())).collect())
            })
            .collect();
        if rows.is_empty() {
            crm_empty(ui, t, "Aucun produit. Ajoutez votre première offre.", Icon::Box);
            return;
        }
        let mut delete: Option<String> = None;
        let mut open_task: Option<String> = None;
        let card_h = 46.0 + rows.len() as f32 * 56.0 + 8.0;
        let (rect, _) = ui.allocate_exact_size(Vec2::new(width, card_h), Sense::hover());
        glass_panel(ui.painter(), rect, t, 16, true);
        let x0 = rect.left() + 16.0;
        let right = rect.right() - 16.0;
        let head_y = rect.top() + 20.0;
        let cols = [0.0, 300.0, 410.0, 520.0, 610.0];
        for (i, label) in ["PRODUIT / SERVICE", "CATÉGORIE", "PRIX", "UNITÉ", "TÂCHES"].iter().enumerate() {
            ui.painter().text(Pos2::new(x0 + cols[i], head_y), Align2::LEFT_CENTER, *label, semibold(7.2), t.faint);
        }
        ui.painter().line_segment(
            [Pos2::new(x0, head_y + 13.0), Pos2::new(right, head_y + 13.0)],
            Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 26)),
        );
        for (i, (product, tasks)) in rows.iter().enumerate() {
            let ry = head_y + 22.0 + i as f32 * 56.0;
            if i > 0 {
                ui.painter().line_segment(
                    [Pos2::new(x0, ry - 8.0), Pos2::new(right, ry - 8.0)],
                    Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 18)),
                );
            }
            ui.painter().text(Pos2::new(x0, ry + 5.0), Align2::LEFT_CENTER, truncate(&product.name, 40), semibold(10.2), t.ink);
            ui.painter().text(Pos2::new(x0, ry + 21.0), Align2::LEFT_CENTER, truncate(&product.description, 44), regular(8.0), t.faint);
            let galley = ui.painter().layout_no_wrap(product.category.clone(), regular(8.0), t.accent.ink);
            let chip = Rect::from_min_size(Pos2::new(x0 + 300.0, ry + 1.0), Vec2::new(galley.size().x + 12.0, 17.0));
            ui.painter().rect_filled(chip, CornerRadius::same(6), t.accent.soft);
            ui.painter().galley(Pos2::new(chip.left() + 6.0, chip.center().y - galley.size().y * 0.5), galley, t.accent.ink);
            ui.painter().text(Pos2::new(x0 + 410.0, ry + 10.0), Align2::LEFT_CENTER, format_money(product.price.round() as i64), semibold(10.0), t.ink);
            ui.painter().text(Pos2::new(x0 + 520.0, ry + 10.0), Align2::LEFT_CENTER, &product.unit, regular(9.0), t.muted);
            ui.painter().text(Pos2::new(x0 + 610.0, ry + 4.0), Align2::LEFT_CENTER, tasks.len().to_string(), regular(9.2), t.muted);
            if let Some((id, title)) = tasks.first() {
                let hit = Rect::from_min_size(Pos2::new(x0 + 610.0, ry + 15.0), Vec2::new(170.0, 17.0));
                let resp = ui.interact(hit, Id::new(("crm_ptask", &product.id)), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
                ui.painter().text(Pos2::new(x0 + 610.0, ry + 23.0), Align2::LEFT_CENTER, truncate(title, 24), regular(8.2), if resp.hovered() { t.ink } else { t.accent.ink });
                if resp.clicked() {
                    open_task = Some(id.clone());
                }
            }
            let armed = self.crm_delete_armed.as_deref() == Some(product.id.as_str());
            let dr = Rect::from_center_size(Pos2::new(right - 10.0, ry + 10.0), Vec2::splat(24.0));
            let resp = ui.interact(dr, Id::new(("crm_pdelete", &product.id)), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
            if armed {
                ui.painter().text(Pos2::new(dr.left() - 4.0, dr.center().y), Align2::RIGHT_CENTER, "Supprimer ?", semibold(8.0), Color32::from_rgb(184, 108, 112));
            } else {
                paint_icon(ui.painter(), dr.center(), 7.5, Icon::Trash, if resp.hovered() { t.ink } else { t.muted });
            }
            if resp.clicked() {
                if armed {
                    delete = Some(product.id.clone());
                } else {
                    self.crm_delete_armed = Some(product.id.clone());
                }
            }
        }
        if let Some(id) = delete {
            self.delete_crm_product(&id);
        }
        if let Some(id) = open_task {
            self.open_task(&id);
        }
    }

    fn crm_quotes(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        if self.gestion.quotes.is_empty() {
            crm_empty(ui, t, "Aucun devis pour l'instant. Créez-en un pour suivre vos propositions.", Icon::Euro);
            return;
        }
        let query = self.crm_query.trim().to_lowercase();
        let rows: Vec<(String, String, String, String, String, f64, QuoteStatus)> = self
            .gestion
            .quotes
            .iter()
            .filter(|q| {
                if query.is_empty() {
                    return true;
                }
                let client = self.gestion.client_name(&q.client_id);
                q.number.to_lowercase().contains(&query) || q.title.to_lowercase().contains(&query) || client.to_lowercase().contains(&query)
            })
            .map(|q| {
                (
                    q.id.clone(),
                    q.number.clone(),
                    q.title.clone(),
                    self.gestion.client(&q.client_id).map(|c| c.name.clone()).unwrap_or_else(|| "Client supprimé".into()),
                    q.valid_until.clone(),
                    q.total(),
                    q.status,
                )
            })
            .collect();
        let left_w = (width * 0.38).clamp(280.0, 430.0);
        let right_w = (width - left_w - 10.0).max(400.0);
        let mut selected = self.crm_selected_quote.clone();
        let mut delete: Option<String> = None;
        let mut open_task: Option<String> = None;

        ui.horizontal_top(|ui| {
            ui.allocate_ui_with_layout(Vec2::new(left_w, 0.0), Layout::top_down(Align::Min), |ui| {
                ui.set_width(left_w);
                let card_h = 54.0 + rows.len() as f32 * 62.0;
                let (rect, _) = ui.allocate_exact_size(Vec2::new(left_w, card_h), Sense::hover());
                glass_panel(ui.painter(), rect, t, 16, true);
                ui.painter().text(
                    Pos2::new(rect.left() + 15.0, rect.top() + 20.0),
                    Align2::LEFT_CENTER,
                    format!("{} devis", rows.len()),
                    semibold(11.0),
                    t.ink,
                );
                ui.painter().text(
                    Pos2::new(rect.right() - 15.0, rect.top() + 20.0),
                    Align2::RIGHT_CENTER,
                    format!("{} en cours", format_money(self.gestion.pipeline().round() as i64)),
                    regular(8.5),
                    t.faint,
                );
                for (i, (id, number, title, client, valid_until, total, status)) in rows.iter().enumerate() {
                    let top = rect.top() + 42.0 + i as f32 * 62.0;
                    let row = Rect::from_min_size(Pos2::new(rect.left() + 8.0, top), Vec2::new(left_w - 16.0, 56.0));
                    let resp = ui.interact(row, Id::new(("crm_quote_row", id.as_str())), Sense::click()).on_hover_cursor(egui::CursorIcon::PointingHand);
                    let active = *id == selected;
                    if active || resp.hovered() {
                        ui.painter().rect_filled(row, CornerRadius::same(10), if active { t.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 120) });
                    }
                    ui.painter().text(Pos2::new(row.left() + 10.0, row.top() + 13.0), Align2::LEFT_CENTER, number, semibold(8.4), t.accent.ink);
                    ui.painter().text(Pos2::new(row.left() + 10.0, row.top() + 29.0), Align2::LEFT_CENTER, truncate(title, 30), semibold(9.8), t.ink);
                    ui.painter().text(Pos2::new(row.left() + 10.0, row.top() + 44.0), Align2::LEFT_CENTER, truncate(&format!("{client} · valable jusqu'au {}", fmt_short(valid_until)), 44), regular(8.0), t.faint);
                    ui.painter().text(Pos2::new(row.right() - 10.0, row.top() + 13.0), Align2::RIGHT_CENTER, format_money(total.round() as i64), semibold(9.8), t.ink);
                    let fg = parse_hex(status.color());
                    let bg = parse_hex(status.soft());
                    let galley = ui.painter().layout_no_wrap(status.label().to_string(), regular(7.8), fg);
                    let chip = Rect::from_min_size(Pos2::new(row.right() - 10.0 - galley.size().x - 12.0, row.top() + 29.0), Vec2::new(galley.size().x + 12.0, 17.0));
                    ui.painter().rect_filled(chip, CornerRadius::same(6), bg);
                    ui.painter().galley(Pos2::new(chip.left() + 6.0, chip.center().y - galley.size().y * 0.5), galley, fg);
                    if resp.clicked() {
                        selected = id.clone();
                    }
                }
            });
            ui.add_space(10.0);
            ui.vertical(|ui| {
                ui.set_width(right_w);
                let quote_id = if selected.is_empty() { rows.first().map(|r| r.0.clone()).unwrap_or_default() } else { selected.clone() };
                let Some(q) = self.gestion.quote(&quote_id).cloned() else {
                    crm_empty(ui, t, "Sélectionnez un devis pour voir ses lignes, son statut et les tâches liées.", Icon::Euro);
                    return;
                };
                let clients = self.gestion.clients.clone();
                let products = self.gestion.products.clone();
                let linked: Vec<(String, String)> = self.ws.crm_tasks_for_quote(&q.id).into_iter().map(|task| (task.id.clone(), task.title.clone())).collect();
                let mut draft = q.clone();
                let mut changed = false;
                let mut remove = false;
                Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 145))
                    .stroke(Stroke::new(1.0, t.line))
                    .corner_radius(CornerRadius::same(16))
                    .inner_margin(Margin::same(16))
                    .show(ui, |ui| {
                        ui.set_width(right_w - 32.0);
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                ui.label(RichText::new(&draft.number).font(semibold(8.8)).color(t.accent.ink));
                                ui.label(RichText::new(truncate(&draft.title, 44)).font(semibold(15.0)).color(t.ink));
                                ui.label(RichText::new(truncate(&clients.iter().find(|c| c.id == draft.client_id).map(|c| c.name.clone()).unwrap_or_else(|| "Client supprimé".into()), 34)).font(regular(9.2)).color(t.muted));
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                let fg = parse_hex(draft.status.color());
                                let bg = parse_hex(draft.status.soft());
                                egui::ComboBox::from_id_salt(("crm_status", &draft.id))
                                    .width(120.0)
                                    .selected_text(RichText::new(draft.status.label()).font(semibold(9.0)).color(fg))
                                    .show_ui(ui, |ui| {
                                        for st in QuoteStatus::ALL {
                                            if ui.selectable_label(draft.status == st, st.label()).clicked() {
                                                draft.status = st;
                                                changed = true;
                                            }
                                        }
                                    });
                                let _ = bg;
                            });
                        });
                        ui.add_space(8.0);
                        ui.horizontal(|ui| {
                            for (label, value, mutate) in [
                                ("Émis le", &mut draft.date, 0),
                                ("Valable jusqu'au", &mut draft.valid_until, 1),
                            ] {
                                let _ = mutate;
                                ui.vertical(|ui| {
                                    form_label(ui, t, label);
                                    let resp = ui.add(TextEdit::singleline(value).desired_width(104.0).font(regular(9.2)));
                                    if resp.changed() {
                                        changed = true;
                                    }
                                });
                            }
                            ui.vertical(|ui| {
                                form_label(ui, t, "Client");
                                egui::ComboBox::from_id_salt(("crm_client", &draft.id))
                                    .width(160.0)
                                    .selected_text(truncate(&clients.iter().find(|c| c.id == draft.client_id).map(|c| c.name.clone()).unwrap_or_else(|| "Client supprimé".into()), 20))
                                    .show_ui(ui, |ui| {
                                        for client in &clients {
                                            if ui.selectable_label(draft.client_id == client.id, &client.name).clicked() {
                                                draft.client_id = client.id.clone();
                                                changed = true;
                                            }
                                        }
                                    });
                            });
                        });
                        ui.add_space(10.0);
                        egui::Grid::new(("crm_lines", &draft.id))
                            .num_columns(6)
                            .spacing([8.0, 5.0])
                            .striped(false)
                            .show(ui, |ui| {
                                for head in ["PRESTATION", "QTÉ", "PRIX UNITAIRE", "REMISE", "TOTAL", ""] {
                                    ui.label(RichText::new(head).font(semibold(7.2)).color(t.faint));
                                }
                                ui.end_row();
                                let mut remove_line: Option<String> = None;
                                for line in &mut draft.lines {
                                    ui.label(RichText::new(truncate(&line.label, 30)).font(regular(9.2)).color(t.ink));
                                    if ui.add(DragValue::new(&mut line.qty).range(1..=999).speed(0.2)).changed() {
                                        changed = true;
                                    }
                                    if ui.add(DragValue::new(&mut line.unit_price).range(0.0..=1_000_000.0).speed(50.0)).changed() {
                                        changed = true;
                                    }
                                    if ui.add(DragValue::new(&mut line.discount).range(0.0..=100.0).suffix(" %").speed(0.5)).changed() {
                                        changed = true;
                                    }
                                    ui.label(RichText::new(format_money(line.total().round() as i64)).font(semibold(9.2)).color(t.ink));
                                    if icon_button(ui, t, Icon::Close, 10.0, false).clicked() {
                                        remove_line = Some(line.id.clone());
                                    }
                                    ui.end_row();
                                }
                                if let Some(id) = remove_line {
                                    draft.lines.retain(|line| line.id != id);
                                    changed = true;
                                }
                            });
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            let selected_product = products.iter().find(|p| p.id == self.crm_line_product).map(|p| p.name.clone()).unwrap_or_else(|| "Choisir un produit".into());
                            egui::ComboBox::from_id_salt("crm_add_line")
                                .width(230.0)
                                .selected_text(truncate(&selected_product, 30))
                                .show_ui(ui, |ui| {
                                    for product in &products {
                                        if ui.selectable_label(self.crm_line_product == product.id, format!("{} · {}", product.name, format_money(product.price.round() as i64))).clicked() {
                                            self.crm_line_product = product.id.clone();
                                        }
                                    }
                                });
                            if ghost_button(ui, t, "Ajouter une ligne", Some(Icon::Plus)).clicked() {
                                if let Some(product) = products.iter().find(|p| p.id == self.crm_line_product) {
                                    draft.lines.push(QuoteLine {
                                        id: new_id("ql"),
                                        product_id: product.id.clone(),
                                        label: product.name.clone(),
                                        qty: 1,
                                        unit_price: product.price,
                                        discount: 0.0,
                                    });
                                    changed = true;
                                }
                            }
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                ui.label(RichText::new(format_money(draft.total().round() as i64)).font(semibold(16.0)).color(t.ink));
                                ui.label(RichText::new("Total HT").font(regular(9.0)).color(t.faint));
                            });
                        });
                        ui.add_space(8.0);
                        form_label(ui, t, "Notes du devis");
                        if ui.add(TextEdit::multiline(&mut draft.notes).desired_rows(2).desired_width(f32::INFINITY).hint_text("Conditions, options, points à valider…").font(regular(9.2))).changed() {
                            changed = true;
                        }
                        ui.add_space(6.0);
                        ui.horizontal(|ui| {
                            ui.horizontal_wrapped(|ui| {
                                for (id, title) in &linked {
                                    if small_text(ui, t, &format!("🔗 {}", truncate(title, 18))).clicked() {
                                        open_task = Some(id.clone());
                                    }
                                    ui.add_space(6.0);
                                }
                            });
                            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                                let armed = self.crm_delete_armed.as_deref() == Some(draft.id.as_str());
                                let label = if armed { "Confirmer la suppression" } else { "Supprimer" };
                                if ghost_button(ui, t, label, Some(Icon::Trash)).clicked() {
                                    if armed {
                                        remove = true;
                                    } else {
                                        self.crm_delete_armed = Some(draft.id.clone());
                                    }
                                }
                            });
                        });
                    });
                if remove {
                    delete = Some(draft.id.clone());
                } else if changed {
                    if let Some(slot) = self.gestion.quotes.iter_mut().find(|q| q.id == draft.id) {
                        *slot = draft;
                    }
                    self.mark_changed();
                }
            });
        });
        if !selected.is_empty() && selected != self.crm_selected_quote {
            self.crm_selected_quote = selected;
        }
        if let Some(id) = delete {
            self.delete_crm_quote(&id);
        }
        if let Some(id) = open_task {
            self.open_task(&id);
        }
    }

    /// The shared invoice ledger: every project's invoices, one list, visible
    /// from both Projet Plus and Gestion Plus.
    fn crm_invoices(&mut self, ui: &mut Ui, t: &Theme, width: f32) {
        let query = self.crm_query.trim().to_lowercase();
        let mut rows: Vec<(CrmInvoice, String)> = self
            .gestion
            .invoices
            .iter()
            .filter(|inv| {
                if query.is_empty() {
                    return true;
                }
                let client = self.gestion.client_name(&inv.client_id);
                inv.number.to_lowercase().contains(&query)
                    || inv.project_name.to_lowercase().contains(&query)
                    || inv.label.to_lowercase().contains(&query)
                    || client.to_lowercase().contains(&query)
            })
            .map(|inv| (inv.clone(), self.gestion.client_name(&inv.client_id)))
            .collect();
        rows.sort_by(|a, b| b.0.date.cmp(&a.0.date).then_with(|| b.0.number.cmp(&a.0.number)));
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new(format!("{} facture(s)", rows.len())).font(semibold(13.0)).color(t.ink));
                ui.label(
                    RichText::new(format!(
                        "{} facturés · {} encaissés · {} en attente",
                        format_money(self.gestion.invoiced_total().round() as i64),
                        format_money(self.gestion.paid_total().round() as i64),
                        format_money(self.gestion.outstanding_total().round() as i64)
                    ))
                    .font(regular(9.5))
                    .color(t.faint),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if ghost_button(ui, t, "Ouvrir la facturation du projet", Some(Icon::Euro)).clicked() {
                    self.go(View::Billing);
                }
            });
        });
        ui.add_space(8.0);
        if rows.is_empty() {
            crm_empty(ui, t, "Aucune facture. Facturez une tranche depuis l'onglet Facturation du projet.", Icon::Doc);
            return;
        }
        let mut toggle: Option<String> = None;
        let mut open_project: Option<String> = None;
        let mut delete: Option<String> = None;
        for (inv, client) in &rows {
            let frame = Frame::new()
                .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 150))
                .stroke(Stroke::new(1.0, t.line))
                .corner_radius(CornerRadius::same(14))
                .inner_margin(Margin::symmetric(14, 10));
            frame.show(ui, |ui| {
                ui.set_width(width - 30.0);
                ui.horizontal(|ui| {
                    let status = inv.status();
                    let (dot, _) = ui.allocate_exact_size(Vec2::new(10.0, 10.0), Sense::hover());
                    ui.painter().circle_filled(dot.center(), 4.0, parse_hex(status.color()));
                    ui.vertical(|ui| {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&inv.number).font(semibold(9.0)).color(t.accent.ink));
                            ui.label(RichText::new(truncate(&inv.label, 34)).font(semibold(11.0)).color(t.ink));
                        });
                        ui.label(
                            RichText::new(format!(
                                "{}  ·  {}  ·  échéance {}",
                                truncate(client, 26),
                                truncate(&inv.project_name, 30),
                                if inv.due_date.trim().is_empty() { "—".to_string() } else { fmt_short(&inv.due_date) }
                            ))
                            .font(regular(8.6))
                            .color(t.faint),
                        );
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        let armed = self.crm_delete_armed.as_deref() == Some(inv.id.as_str());
                        if armed {
                            if ghost_button(ui, t, "Supprimer ?", None).clicked() {
                                delete = Some(inv.id.clone());
                            }
                        } else if icon_button(ui, t, Icon::Trash, 13.0, false).clicked() {
                            self.crm_delete_armed = Some(inv.id.clone());
                        }
                        ui.add_space(6.0);
                        if ghost_button(ui, t, if inv.paid { "Marquer non payée" } else { "Encaisser" }, Some(if inv.paid { Icon::Close } else { Icon::Check })).clicked() {
                            toggle = Some(inv.id.clone());
                        }
                        ui.add_space(6.0);
                        if small_text(ui, t, "Projet ↗").clicked() {
                            open_project = Some(inv.project_id.clone());
                        }
                        ui.add_space(8.0);
                        let (fg, bg) = (parse_hex(status.color()), parse_hex(status.soft()));
                        let galley = ui.painter().layout_no_wrap(status.label().to_string(), semibold(8.2), fg);
                        let (chip_rect, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 14.0, 19.0), Sense::hover());
                        ui.painter().rect_filled(chip_rect, CornerRadius::same(7), bg);
                        ui.painter().galley(chip_rect.left_top() + Vec2::new(7.0, 3.0), galley, fg);
                        ui.add_space(10.0);
                        ui.label(RichText::new(format_money(inv.amount.round() as i64)).font(semibold(13.0)).color(t.ink));
                    });
                });
            });
            ui.add_space(6.0);
        }
        if let Some(id) = toggle {
            if let Some(inv) = self.gestion.invoices.iter_mut().find(|i| i.id == id) {
                inv.paid = !inv.paid;
            }
            self.mark_changed();
            self.toast("Statut de la facture mis à jour.");
        }
        if let Some(pid) = open_project {
            if let Some(idx) = self.projects.iter().position(|p| p.id == pid) {
                if idx != self.active_project {
                    self.switch_project(idx);
                }
                self.go(View::Billing);
            } else {
                self.toast("Le projet de cette facture n'existe plus ; la facture reste dans l'historique.");
            }
        }
        if let Some(id) = delete {
            self.delete_invoice(&id);
        }
    }

    fn delete_crm_client(&mut self, id: &str) {
        // Accounting must not silently lose its debtor: a client with invoices
        // stays in the shared directory.
        if self.gestion.invoices.iter().any(|i| i.client_id == id) {
            self.crm_delete_armed = None;
            self.toast("Ce client a des factures : conservez-le pour l'historique.");
            return;
        }
        self.commit_active();
        self.gestion.clients.retain(|c| c.id != id);
        for project in &mut self.projects {
            if project.client_id == id {
                project.client_id.clear();
                project.client_name.clear();
            }
            for task in &mut project.tasks {
                if task.client_id == id {
                    task.client_id.clear();
                }
            }
        }
        self.ws.client_id = self.projects[self.active_project].client_id.clone();
        self.ws.client_name = self.projects[self.active_project].client_name.clone();
        self.crm_delete_armed = None;
        self.mark_changed();
        self.toast("Client supprimé de la base commune. Les tâches ont été détachées.");
    }

    fn delete_crm_product(&mut self, id: &str) {
        self.commit_active();
        self.gestion.products.retain(|p| p.id != id);
        for project in &mut self.projects {
            for task in &mut project.tasks {
                if task.product_id == id {
                    task.product_id.clear();
                }
            }
        }
        self.crm_delete_armed = None;
        self.mark_changed();
        self.toast("Produit supprimé de la base commune.");
    }

    fn delete_crm_quote(&mut self, id: &str) {
        if self
            .projects
            .iter()
            .any(|p| p.billing_quote_id == id && !self.gestion.invoices_for_project(&p.id).is_empty())
        {
            self.crm_delete_armed = None;
            self.toast("Ce devis sert de base à des factures : conservez-le pour l'historique.");
            return;
        }
        self.commit_active();
        self.gestion.quotes.retain(|q| q.id != id);
        for project in &mut self.projects {
            if project.billing_quote_id == id {
                project.billing_quote_id.clear();
            }
            for task in &mut project.tasks {
                if task.quote_id == id {
                    task.quote_id.clear();
                }
            }
        }
        self.ws.billing_quote_id = self.projects[self.active_project].billing_quote_id.clone();
        if self.crm_selected_quote == id {
            self.crm_selected_quote = self.gestion.quotes.first().map(|q| q.id.clone()).unwrap_or_default();
        }
        self.crm_delete_armed = None;
        self.mark_changed();
        self.toast("Devis supprimé. Les factures déjà émises sont conservées.");
    }

    pub(crate) fn crm_form_modal(&mut self, ctx: &egui::Context, t: &Theme) {
        let Some(kind) = self.crm_form else { return };
        let mut close = false;
        let mut submit = false;
        let title = match kind {
            CrmForm::Client => "Nouveau client",
            CrmForm::Product => "Nouveau produit",
            CrmForm::Quote => "Nouveau devis",
        };
        Modal::new(Id::new("crm_form"))
            .backdrop_color(Color32::from_rgba_unmultiplied(35, 28, 55, 90))
            .frame(
                Frame::new()
                    .fill(Color32::from_rgba_unmultiplied(250, 248, 255, 250))
                    .corner_radius(CornerRadius::same(18))
                    .inner_margin(Margin::same(20))
                    .stroke(Stroke::new(1.0, t.line)),
            )
            .show(ctx, |ui| {
                ui.set_width(430.0);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.label(RichText::new("Gestion Plus").font(regular(10.0)).color(t.faint));
                        ui.label(RichText::new(title).font(semibold(19.0)).color(t.ink));
                    });
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if icon_button(ui, t, Icon::Close, 16.0, false).clicked() {
                            close = true;
                        }
                    });
                });
                ui.add_space(10.0);
                match kind {
                    CrmForm::Client => {
                        form_label(ui, t, "Nom de la société");
                        ui.add(TextEdit::singleline(&mut self.crm_client_draft.name).desired_width(f32::INFINITY).hint_text("Atelier, groupe, collectivité…"));
                        ui.add_space(8.0);
                        form_label(ui, t, "Contact");
                        ui.add(TextEdit::singleline(&mut self.crm_client_draft.contact).desired_width(f32::INFINITY).hint_text("Prénom Nom"));
                        ui.add_space(8.0);
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                form_label(ui, t, "E-mail");
                                ui.add(TextEdit::singleline(&mut self.crm_client_draft.email).desired_width(190.0).hint_text("contact@exemple.fr"));
                            });
                            ui.add_space(8.0);
                            ui.vertical(|ui| {
                                form_label(ui, t, "Téléphone");
                                ui.add(TextEdit::singleline(&mut self.crm_client_draft.phone).desired_width(190.0).hint_text("01 00 00 00 00"));
                            });
                        });
                        ui.add_space(8.0);
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                form_label(ui, t, "Ville");
                                ui.add(TextEdit::singleline(&mut self.crm_client_draft.city).desired_width(190.0).hint_text("Paris"));
                            });
                            ui.add_space(8.0);
                            ui.vertical(|ui| {
                                form_label(ui, t, "Segment");
                                ui.add(TextEdit::singleline(&mut self.crm_client_draft.segment).desired_width(190.0).hint_text("PME"));
                            });
                        });
                    }
                    CrmForm::Product => {
                        form_label(ui, t, "Nom du produit ou du service");
                        ui.add(TextEdit::singleline(&mut self.crm_product_draft.name).desired_width(f32::INFINITY).hint_text("Licence, forfait, formation…"));
                        ui.add_space(8.0);
                        ui.horizontal(|ui| {
                            ui.vertical(|ui| {
                                form_label(ui, t, "Catégorie");
                                ui.add(TextEdit::singleline(&mut self.crm_product_draft.category).desired_width(190.0));
                            });
                            ui.add_space(8.0);
                            ui.vertical(|ui| {
                                form_label(ui, t, "Prix (€)");
                                ui.add(DragValue::new(&mut self.crm_product_draft.price).range(0.0..=1_000_000.0).speed(50.0));
                            });
                        });
                        ui.add_space(8.0);
                        form_label(ui, t, "Unité");
                        ui.add(TextEdit::singleline(&mut self.crm_product_draft.unit).desired_width(f32::INFINITY).hint_text("forfait, an, session…"));
                        ui.add_space(8.0);
                        form_label(ui, t, "Description");
                        ui.add(TextEdit::multiline(&mut self.crm_product_draft.description).desired_rows(2).desired_width(f32::INFINITY));
                    }
                    CrmForm::Quote => {
                        form_label(ui, t, "Client");
                        let clients = self.gestion.clients.clone();
                        let selected = clients.iter().find(|c| c.id == self.crm_quote_client).map(|c| c.name.clone()).unwrap_or_else(|| "Choisir un client".into());
                        egui::ComboBox::from_id_salt("crm_form_client")
                            .width(390.0)
                            .selected_text(selected)
                            .show_ui(ui, |ui| {
                                for client in &clients {
                                    if ui.selectable_label(self.crm_quote_client == client.id, &client.name).clicked() {
                                        self.crm_quote_client = client.id.clone();
                                    }
                                }
                            });
                        ui.add_space(8.0);
                        form_label(ui, t, "Objet du devis");
                        ui.add(TextEdit::singleline(&mut self.crm_quote_title).desired_width(f32::INFINITY).hint_text("Nouveau devis"));
                        ui.add_space(6.0);
                        ui.label(RichText::new("Le devis démarre en brouillon, valable 30 jours. Vous ajouterez les lignes ensuite.").font(regular(8.8)).color(t.faint));
                    }
                }
                ui.add_space(12.0);
                ui.horizontal(|ui| {
                    if ghost_button(ui, t, "Annuler", None).clicked() {
                        close = true;
                    }
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        if primary_button(ui, t, "Créer", Some(Icon::Plus)).clicked() {
                            submit = true;
                        }
                    });
                });
            });
        if close {
            self.crm_form = None;
            self.crm_delete_armed = None;
        }
        if submit {
            self.submit_crm_form(kind);
        }
    }

    fn submit_crm_form(&mut self, kind: CrmForm) {
        match kind {
            CrmForm::Client => {
                let name = self.crm_client_draft.name.trim().to_string();
                if name.is_empty() {
                    self.toast("Donnez un nom au client.");
                    return;
                }
                let mut client = std::mem::replace(&mut self.crm_client_draft, CrmClient::new());
                let colors = ["#d8d3f0", "#d5e2f2", "#f2d7e2", "#cfe3d4", "#f2d6c1"];
                client.id = new_id("c");
                client.name = name.clone();
                client.color = colors[self.gestion.clients.len() % colors.len()].to_string();
                self.gestion.clients.push(client);
                // Created from the project billing screen: link it right away.
                if self.view == View::Billing {
                    let new_id = self.gestion.clients.last().map(|c| c.id.clone()).unwrap_or_default();
                    self.ws.client_id = new_id;
                    self.ws.client_name = name.clone();
                    self.commit_active();
                }
                self.crm_tab = CrmTab::Clients;
                self.crm_form = None;
                self.mark_changed();
                self.toast(format!("Client « {name} » créé dans la base commune."));
            }
            CrmForm::Product => {
                let name = self.crm_product_draft.name.trim().to_string();
                if name.is_empty() {
                    self.toast("Donnez un nom au produit.");
                    return;
                }
                let mut product = std::mem::replace(&mut self.crm_product_draft, CrmProduct::new());
                product.id = new_id("pr");
                product.name = name.clone();
                product.price = product.price.max(0.0);
                self.crm_line_product = product.id.clone();
                self.gestion.products.push(product);
                self.crm_tab = CrmTab::Products;
                self.crm_form = None;
                self.mark_changed();
                self.toast(format!("Produit « {name} » créé dans la base commune."));
            }
            CrmForm::Quote => {
                if self.crm_quote_client.is_empty() {
                    self.toast("Choisissez un client.");
                    return;
                }
                let quote = CrmQuote {
                    id: new_id("q"),
                    number: self.gestion.next_quote_number(),
                    client_id: self.crm_quote_client.clone(),
                    project_id: self.ws.id.clone(),
                    title: if self.crm_quote_title.trim().is_empty() { "Nouveau devis".into() } else { self.crm_quote_title.trim().to_string() },
                    status: QuoteStatus::Draft,
                    date: DEMO_TODAY.into(),
                    valid_until: add_days(DEMO_TODAY, 30),
                    notes: String::new(),
                    lines: vec![],
                };
                let number = quote.number.clone();
                self.crm_selected_quote = quote.id.clone();
                self.gestion.quotes.push(quote);
                self.crm_quote_title.clear();
                self.crm_tab = CrmTab::Quotes;
                self.crm_form = None;
                self.mark_changed();
                self.toast(format!("Devis {number} créé dans la base commune."));
            }
        }
    }
}

fn crm_tab_chip(ui: &mut Ui, t: &Theme, label: &str, count: usize, active: bool) -> egui::Response {
    let text = format!("{label}  {count}");
    let galley = ui.painter().layout_no_wrap(text, if active { semibold(9.8) } else { regular(9.8) }, if active { t.accent.ink } else { t.muted });
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 24.0, 30.0), Sense::click());
    if active {
        ui.painter().rect_filled(rect, CornerRadius::same(9), t.accent.soft);
    } else if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 140));
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if active { t.accent.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn crm_empty(ui: &mut Ui, t: &Theme, text: &str, icon: Icon) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 120.0), Sense::hover());
    glass_panel(ui.painter(), rect, t, 16, true);
    paint_icon(ui.painter(), Pos2::new(rect.center().x, rect.center().y - 14.0), 9.0, icon, t.faint);
    ui.painter().text(rect.center() + Vec2::new(0.0, 12.0), Align2::CENTER_CENTER, text, regular(10.0), t.muted);
}

// ---------------------------------------------------------------- shared helpers

fn card(ui: &mut Ui, t: &Theme, size: Vec2, add: impl FnOnce(&mut Ui)) {
    let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
    glass_panel(ui.painter(), rect, t, 16, true);
    let inner = rect.shrink2(Vec2::new(16.0, 13.0));
    ui.scope_builder(
        egui::UiBuilder::new().max_rect(inner).layout(Layout::top_down(Align::Min)),
        |ui| {
            ui.set_width(inner.width());
            ui.set_height(inner.height());
            ui.set_clip_rect(ui.clip_rect().intersect(inner));
            add(ui);
        },
    );
}

pub(crate) fn stat_card(
    ui: &mut Ui,
    t: &Theme,
    w: f32,
    label: &str,
    value: &str,
    foot: &str,
    icon: Icon,
    icon_bg: Color32,
    icon_fg: Color32,
    progress_value: f32,
    progress_color: Color32,
) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(w, 128.0), Sense::hover());
    glass_panel(ui.painter(), rect, t, 15, true);
    ui.painter().rect_filled(Rect::from_min_size(rect.min + Vec2::new(12.0, 12.0), Vec2::new(w - 24.0, 2.0)), CornerRadius::same(1), Color32::from_rgba_unmultiplied(255, 255, 255, 180));
    ui.painter().text(Pos2::new(rect.left() + 15.0, rect.top() + 24.0), Align2::LEFT_CENTER, label, regular(9.8), t.muted);
    let icon_rect = Rect::from_center_size(Pos2::new(rect.right() - 28.0, rect.top() + 26.0), Vec2::splat(28.0));
    ui.painter().circle_filled(icon_rect.center(), 14.0, icon_bg);
    paint_icon(ui.painter(), icon_rect.center(), 8.0, icon, icon_fg);
    ui.painter().text(Pos2::new(rect.left() + 15.0, rect.top() + 55.0), Align2::LEFT_CENTER, value, semibold(23.0), t.ink);
    if progress_value > 0.0 {
        let bar = Rect::from_min_size(Pos2::new(rect.left() + 15.0, rect.top() + 78.0), Vec2::new(w - 30.0, 6.0));
        ui.painter().rect_filled(bar, CornerRadius::same(3), Color32::from_rgba_unmultiplied(120, 110, 150, 24));
        ui.painter().rect_filled(Rect::from_min_size(bar.min, Vec2::new(bar.width() * progress_value.clamp(0.0, 1.0), 6.0)), CornerRadius::same(3), progress_color);
    }
    ui.painter().text(Pos2::new(rect.left() + 15.0, rect.bottom() - 17.0), Align2::LEFT_CENTER, truncate(foot, ((w - 34.0) / 5.2) as usize), regular(8.8), t.faint);
}

fn legend_dot(ui: &mut Ui, t: &Theme, color: Color32, label: &str) {
    ui.horizontal(|ui| {
        let (r, _) = ui.allocate_exact_size(Vec2::new(9.0, 9.0), Sense::hover());
        ui.painter().circle_filled(r.center(), 3.5, color);
        ui.label(RichText::new(label).font(regular(8.8)).color(t.faint));
    });
}

pub const MONTH_SHORT: [&str; 12] = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."];

fn line_chart(ui: &mut Ui, t: &Theme, planned: &[f32], actual: &[(f32, f32)]) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 226.0), Sense::hover());
    let painter = ui.painter();
    let plot = Rect::from_min_max(Pos2::new(rect.left() + 36.0, rect.top() + 12.0), Pos2::new(rect.right() - 12.0, rect.bottom() - 26.0));
    let labels = ["2 nov.", "9 nov.", "16 nov.", "23 nov.", "30 nov.", "7 déc.", "14 déc.", "21 déc."];
    let last_index = labels.len().saturating_sub(1).max(1) as f32;
    let x = |i: f32| plot.left() + i / last_index * plot.width();
    let y = |v: f32| plot.bottom() - (v / 100.0).clamp(0.0, 1.0) * plot.height();
    for v in [0, 25, 50, 75, 100] {
        painter.line_segment([Pos2::new(plot.left(), y(v as f32)), Pos2::new(plot.right(), y(v as f32))], Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 28)));
        painter.text(Pos2::new(plot.left() - 8.0, y(v as f32)), Align2::RIGHT_CENTER, format!("{v} %"), regular(8.0), t.faint);
    }
    for (i, label) in labels.iter().enumerate() {
        painter.text(Pos2::new(x(i as f32), plot.bottom() + 12.0), Align2::CENTER_CENTER, *label, regular(7.8), t.faint);
    }
    let planned_pts: Vec<Pos2> = planned.iter().enumerate().map(|(i, v)| Pos2::new(x(i as f32), y(*v))).collect();
    painter.add(egui::Shape::line(planned_pts, Stroke::new(1.6, Color32::from_rgb(171, 180, 197))));
    let actual_pts: Vec<Pos2> = actual.iter().map(|(i, v)| Pos2::new(x(*i), y(*v))).collect();
    if actual_pts.len() >= 2 {
        let mut poly = actual_pts.clone();
        poly.push(Pos2::new(actual.last().map(|(i, _)| x(*i)).unwrap_or(plot.left()), plot.bottom()));
        poly.push(Pos2::new(x(0.0), plot.bottom()));
        painter.add(egui::Shape::convex_polygon(poly, Color32::from_rgba_unmultiplied(t.accent.deep.r(), t.accent.deep.g(), t.accent.deep.b(), 42), Stroke::NONE));
        painter.add(egui::Shape::line(actual_pts.clone(), Stroke::new(2.2, t.accent.deep)));
        for p in &actual_pts {
            painter.circle_filled(*p, 3.2, Color32::WHITE);
            painter.circle_stroke(*p, 3.2, Stroke::new(1.6, t.accent.deep));
        }
        // The marker sits on the real "today" index, not on the last sample.
        let today_idx = days_between(PROJECT_START, DEMO_TODAY) as f32 / 7.0;
        let now = actual.last().map(|(_, v)| *v).unwrap_or(0.0);
        painter.line_segment([Pos2::new(x(today_idx), plot.top()), Pos2::new(x(today_idx), plot.bottom())], Stroke::new(1.0, t.accent.deep));
        let badge = Rect::from_min_size(Pos2::new(x(today_idx) + 5.0, plot.top()), Vec2::new(64.0, 17.0));
        painter.rect_filled(badge, CornerRadius::same(5), t.accent.soft);
        painter.text(badge.center(), Align2::CENTER_CENTER, format!("Aujourd'hui · {:.0} %", now), regular(7.0), t.accent.ink);
    }
}

fn donut_chart(ui: &mut Ui, t: &Theme, size: f32, total: usize, counts: [usize; 4]) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    let center = rect.center();
    let radius = size * 0.38;
    let width = size * 0.105;
    ui.painter().circle_stroke(center, radius, Stroke::new(width, Color32::from_rgba_unmultiplied(140, 130, 165, 22)));
    let mut angle = -std::f32::consts::FRAC_PI_2;
    let denom = total.max(1) as f32;
    for (i, st) in Status::ALL.iter().enumerate() {
        let frac = counts[i] as f32 / denom;
        let sweep = frac * std::f32::consts::TAU;
        if sweep <= 0.001 {
            continue;
        }
        let segments = ((sweep / 0.10).ceil() as usize).max(2);
        let mut pts = Vec::new();
        for s in 0..=segments {
            let a = angle + sweep * s as f32 / segments as f32;
            pts.push(Pos2::new(center.x + a.cos() * radius, center.y + a.sin() * radius));
        }
        ui.painter().add(egui::Shape::line(pts, Stroke::new(width, t.status[st.order()])));
        angle += sweep;
    }
    ui.painter().text(center - Vec2::new(0.0, 7.0), Align2::CENTER_CENTER, total.to_string(), semibold(26.0), t.ink);
    ui.painter().text(center + Vec2::new(0.0, 12.0), Align2::CENTER_CENTER, "tâches", regular(8.5), t.faint);
}

fn search_field(ui: &mut Ui, t: &Theme, value: &mut String, hint: &str, width: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 30.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, 130));
    ui.painter().rect_stroke(rect, CornerRadius::same(9), Stroke::new(1.0, t.line), StrokeKind::Inside);
    paint_icon(ui.painter(), Pos2::new(rect.left() + 14.0, rect.center().y), 8.0, Icon::Search, t.faint);
    let inner = Rect::from_min_max(Pos2::new(rect.left() + 26.0, rect.top() + 3.0), Pos2::new(rect.right() - 6.0, rect.bottom() - 3.0));
    ui.scope_builder(egui::UiBuilder::new().max_rect(inner), |ui| {
        ui.add(TextEdit::singleline(value).hint_text(hint).frame(false).margin(Vec2::new(0.0, 5.0)).desired_width(inner.width()));
    });
}

fn chip_abs(ui: &mut Ui, pos: Pos2, text: &str, fg: Color32, bg: Color32) {
    let galley = ui.painter().layout_no_wrap(text.to_string(), regular(8.5), fg);
    let rect = Rect::from_min_size(pos, Vec2::new(galley.size().x + 14.0, 18.0));
    ui.painter().rect_filled(rect, CornerRadius::same(6), bg);
    ui.painter().galley(Pos2::new(rect.left() + 7.0, rect.center().y - galley.size().y * 0.5), galley, fg);
}

fn small_primary(ui: &mut Ui, t: &Theme, label: &str) -> egui::Response {
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(140.0, 28.0), Sense::click());
    ui.painter().rect_filled(rect, CornerRadius::same(8), t.accent.color);
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, label, semibold(9.5), Color32::from_rgb(48, 40, 74));
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn small_text(ui: &mut Ui, t: &Theme, label: &str) -> egui::Response {
    let galley = ui.painter().layout_no_wrap(label.to_string(), regular(9.5), t.muted);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + 8.0, 24.0), Sense::click());
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, if resp.hovered() { t.ink } else { t.muted });
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

fn render_doc(ui: &mut Ui, t: &Theme, body: &str) {
    let lines: Vec<&str> = body.lines().collect();
    let mut i = 0;
    while i < lines.len() {
        let line = lines[i].trim_end();
        if line.trim().is_empty() {
            ui.add_space(6.0);
            i += 1;
            continue;
        }
        if line.trim_start().starts_with('|') {
            let mut block: Vec<&str> = Vec::new();
            while i < lines.len() && lines[i].trim_start().starts_with('|') {
                block.push(lines[i]);
                i += 1;
            }
            let rows: Vec<Vec<String>> = block.iter().map(|r| table_cells(r)).collect();
            let has_header = rows.len() >= 2 && rows[1].iter().all(|c| c.chars().all(|ch| ch == '-' || ch == ':' || ch == ' '));
            ScrollArea::horizontal().id_salt(("doc_table", i)).show(ui, |ui| {
                egui::Grid::new(("doc_grid", i)).striped(true).spacing([18.0, 5.0]).show(ui, |ui| {
                    for (ri, row) in rows.iter().enumerate() {
                        if has_header && ri == 1 {
                            continue;
                        }
                        for cell in row {
                            let text = strip_bold(cell);
                            if has_header && ri == 0 {
                                ui.label(RichText::new(text).font(semibold(9.8)).color(t.ink));
                            } else {
                                ui.label(RichText::new(text).font(regular(9.8)).color(t.muted));
                            }
                        }
                        ui.end_row();
                    }
                });
            });
            ui.add_space(4.0);
            continue;
        }
        if let Some(rest) = line.strip_prefix("### ") {
            ui.label(RichText::new(strip_bold(rest)).font(semibold(13.0)).color(t.ink));
            ui.add_space(2.0);
        } else if let Some(rest) = line.strip_prefix("## ") {
            ui.label(RichText::new(strip_bold(rest)).font(semibold(16.0)).color(t.ink));
            ui.add_space(3.0);
        } else if let Some(rest) = line.strip_prefix("# ") {
            ui.label(RichText::new(strip_bold(rest)).font(semibold(23.0)).color(t.ink));
            ui.add_space(4.0);
        } else if let Some(rest) = line.strip_prefix("> ") {
            Frame::new().fill(t.accent.soft).corner_radius(CornerRadius::same(4)).inner_margin(Margin::symmetric(10, 7)).show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.label(RichText::new(strip_bold(rest)).font(regular(11.0)).color(t.accent.ink));
            });
        } else if let Some(rest) = line.strip_prefix("- [x] ").or_else(|| line.strip_prefix("- [X] ")) {
            ui.horizontal(|ui| {
                let (r, resp) = ui.allocate_exact_size(Vec2::splat(14.0), Sense::click());
                ui.painter().rect_filled(r, CornerRadius::same(4), t.accent.color);
                paint_icon(ui.painter(), r.center(), 6.0, Icon::Check, Color32::from_rgb(48, 40, 74));
                let _ = resp;
                ui.label(RichText::new(strip_bold(rest)).font(regular(11.0)).color(t.muted));
            });
        } else if let Some(rest) = line.strip_prefix("- [ ] ") {
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::splat(14.0), Sense::hover());
                ui.painter().rect_stroke(r, CornerRadius::same(4), Stroke::new(1.2_f32, t.faint), StrokeKind::Inside);
                ui.label(RichText::new(strip_bold(rest)).font(regular(11.0)).color(t.ink));
            });
        } else if let Some(rest) = line.strip_prefix("- ") {
            ui.horizontal(|ui| {
                let (r, _) = ui.allocate_exact_size(Vec2::new(14.0, 16.0), Sense::hover());
                ui.painter().circle_filled(Pos2::new(r.left() + 5.0, r.center().y), 2.5, t.accent.deep);
                ui.label(RichText::new(strip_bold(rest)).font(regular(11.0)).color(t.muted));
            });
        } else {
            let bold = line.trim().starts_with("**") && line.trim().ends_with("**");
            let text = strip_bold(line);
            ui.label(RichText::new(text).font(if bold { semibold(11.0) } else { regular(11.0) }).color(if bold { t.ink } else { t.muted }));
        }
        i += 1;
    }
}

fn table_cells(line: &str) -> Vec<String> {
    let mut v: Vec<String> = line.split('|').map(|c| c.trim().to_string()).collect();
    if v.first().map(|s| s.is_empty()).unwrap_or(false) {
        v.remove(0);
    }
    if v.last().map(|s| s.is_empty()).unwrap_or(false) {
        v.pop();
    }
    v
}

fn strip_bold(s: &str) -> String {
    s.replace("**", "").replace("__", "")
}

fn format_number(v: f32) -> String {
    if v.fract().abs() < 0.05 {
        format!("{}", v.round() as i64)
    } else {
        format!("{v:.1}")
    }
}

fn measure_value(v: f32, measure: ChartMeasure) -> String {
    match measure {
        ChartMeasure::Budget => format_money(v.round() as i64),
        ChartMeasure::Progress => format!("{} %", v.round() as i64),
        ChartMeasure::Count => format_number(v),
    }
}

fn dim_label(dim: ChartDim) -> &'static str {
    match dim {
        ChartDim::Status => "Statut",
        ChartDim::Assignee => "Assigné",
        ChartDim::Tag => "Étiquette",
    }
}

fn bar_custom(ui: &mut Ui, t: &Theme, cats: &[(String, Color32, f32, usize)], show_values: bool, measure: ChartMeasure) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 330.0), Sense::hover());
    let painter = ui.painter();
    let plot = Rect::from_min_max(Pos2::new(rect.left() + 52.0, rect.top() + 16.0), Pos2::new(rect.right() - 16.0, rect.bottom() - 32.0));
    let max = cats.iter().map(|c| c.2).fold(1.0f32, f32::max);
    for i in 0..=4 {
        let v = max * i as f32 / 4.0;
        let y = plot.bottom() - (v / max) * plot.height();
        painter.line_segment([Pos2::new(plot.left(), y), Pos2::new(plot.right(), y)], Stroke::new(1.0, Color32::from_rgba_unmultiplied(130, 120, 155, 26)));
        painter.text(Pos2::new(plot.left() - 8.0, y), Align2::RIGHT_CENTER, measure_value(v, measure), regular(7.5), t.faint);
    }
    if cats.is_empty() {
        painter.text(plot.center(), Align2::CENTER_CENTER, "Aucune donnée", regular(10.0), t.faint);
        return;
    }
    let slot = plot.width() / cats.len() as f32;
    let bw = (slot * 0.48).min(58.0);
    for (i, (label, color, value, _)) in cats.iter().enumerate() {
        let x = plot.left() + slot * i as f32 + (slot - bw) * 0.5;
        let h = ((value / max) * plot.height()).max(3.0);
        let bar = Rect::from_min_size(Pos2::new(x, plot.bottom() - h), Vec2::new(bw, h));
        painter.rect_filled(bar, CornerRadius::same(6), *color);
        if show_values {
            painter.text(Pos2::new(x + bw * 0.5, bar.top() - 8.0), Align2::CENTER_CENTER, measure_value(*value, measure), semibold(8.5), t.ink);
        }
        painter.text(Pos2::new(x + bw * 0.5, plot.bottom() + 14.0), Align2::CENTER_CENTER, truncate(label, 13), regular(8.5), t.muted);
    }
}

fn donut_custom(ui: &mut Ui, t: &Theme, size: f32, cats: &[(String, Color32, f32, usize)], total: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    let center = rect.center();
    let radius = size * 0.34;
    let width = size * 0.095;
    ui.painter().circle_stroke(center, radius, Stroke::new(width, Color32::from_rgba_unmultiplied(140, 130, 165, 24)));
    let mut angle = -std::f32::consts::FRAC_PI_2;
    for (_, color, value, _) in cats {
        let frac = if total > 0.0 { value / total } else { 0.0 };
        let sweep = frac * std::f32::consts::TAU;
        if sweep <= 0.0 {
            continue;
        }
        let segments = ((sweep / 0.12).ceil() as usize).max(2);
        let mut pts = Vec::new();
        for i in 0..=segments {
            let a = angle + sweep * i as f32 / segments as f32;
            pts.push(Pos2::new(center.x + a.cos() * radius, center.y + a.sin() * radius));
        }
        ui.painter().add(egui::Shape::line(pts, Stroke::new(width, *color)));
        angle += sweep;
    }
    ui.painter().text(center - Vec2::new(0.0, 7.0), Align2::CENTER_CENTER, format_number(total), semibold(28.0), t.ink);
    ui.painter().text(center + Vec2::new(0.0, 14.0), Align2::CENTER_CENTER, "tâches", regular(9.0), t.faint);
}

fn chart_line(ui: &mut Ui, t: &Theme) {
    // Original: ChartsView.tsx `WEEKS` lines 20-29 — a fixed illustrative
    // history (unlike the dashboard, which recomputes from the tasks).
    let planned = [0.0, 10.0, 24.0, 40.0, 56.0, 72.0, 88.0, 100.0];
    let actual = [4.0, 16.0, 33.0, 48.0, 58.0, 66.0];
    let points: Vec<(f32, f32)> = actual.iter().enumerate().map(|(i, v)| (i as f32, *v)).collect();
    line_chart(ui, t, &planned, &points);
}

// --------------------------------------------------------------- slide visuals

fn slide_palette(theme: &str, t: &Theme) -> (Color32, Color32, Color32, Color32, Color32) {
    match theme {
        "nuit" => (
            Color32::from_rgb(37, 34, 57),
            Color32::from_rgb(29, 30, 52),
            Color32::from_rgb(238, 232, 255),
            Color32::from_rgb(196, 184, 235),
            Color32::from_rgba_unmultiplied(160, 140, 220, 60),
        ),
        "aube" => (
            Color32::from_rgb(255, 245, 239),
            Color32::from_rgb(252, 232, 238),
            Color32::from_rgb(71, 54, 72),
            Color32::from_rgb(140, 100, 110),
            Color32::from_rgba_unmultiplied(247, 180, 190, 70),
        ),
        "jardin" => (
            Color32::from_rgb(238, 249, 242),
            Color32::from_rgb(231, 245, 238),
            Color32::from_rgb(46, 66, 58),
            Color32::from_rgb(102, 133, 118),
            Color32::from_rgba_unmultiplied(160, 215, 190, 70),
        ),
        _ => (
            Color32::from_rgb(247, 244, 255),
            Color32::from_rgb(238, 247, 255),
            Color32::from_rgb(48, 45, 70),
            Color32::from_rgb(120, 112, 148),
            Color32::from_rgba_unmultiplied(190, 175, 240, 65),
        ),
    }
}

fn slide_bg(painter: &egui::Painter, rect: Rect, theme: &str, t: &Theme) {
    let painter = &painter.with_clip_rect(rect);
    let (top, _bottom, _, _, glow) = slide_palette(theme, t);
    painter.rect_filled(rect, 0.0, top);
    painter.circle_filled(Pos2::new(rect.right() - rect.width() * 0.10, rect.top() + rect.height() * 0.16), rect.width() * 0.22, Color32::from_rgba_unmultiplied(glow.r(), glow.g(), glow.b(), 60));
    painter.circle_filled(Pos2::new(rect.left() + rect.width() * 0.08, rect.bottom() - rect.height() * 0.10), rect.width() * 0.18, Color32::from_rgba_unmultiplied(glow.r(), glow.g(), glow.b(), 42));
}

fn paint_slide(ui: &mut Ui, rect: Rect, slide: &Slide, theme: &str, t: &Theme) {
    let (_, _, ink, muted, glow) = slide_palette(theme, t);
    let painter = ui.painter().with_clip_rect(rect);
    let painter = &painter;
    slide_bg(painter, rect, theme, t);
    painter.rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 150)), StrokeKind::Inside);
    let pad = rect.width() * 0.055;
    let small = rect.width() * 0.014;
    let brand = rect.width() * 0.022;
    painter.text(Pos2::new(rect.left() + pad, rect.top() + pad * 0.7), Align2::LEFT_CENTER, "PROJET PLUS", semibold(brand.max(7.0)), Color32::from_rgba_unmultiplied(muted.r(), muted.g(), muted.b(), 190));
    let title_size = match slide.layout.as_str() {
        "cover" => (rect.width() * 0.062).max(20.0),
        "section" => (rect.width() * 0.050).max(18.0),
        "metric" => (rect.width() * 0.11).max(30.0),
        "quote" => (rect.width() * 0.034).max(14.0),
        _ => (rect.width() * 0.038).max(14.0),
    };
    match slide.layout.as_str() {
        "cover" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.30), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.47), Align2::LEFT_TOP, &slide.body, regular((rect.width() * 0.018).max(8.0)), muted);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.62), Vec2::new(rect.width() * 0.10, 3.0)), CornerRadius::same(2), t.accent.deep);
        }
        "section" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.40), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.56), Vec2::new(rect.width() * 0.14, 3.0)), CornerRadius::same(2), t.accent.deep);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.62), Align2::LEFT_TOP, &slide.body, regular((rect.width() * 0.017).max(8.0)), muted);
        }
        "metric" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.26), Align2::LEFT_TOP, &slide.title, semibold(title_size), t.accent.ink);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.55), Align2::LEFT_TOP, &slide.body, regular((rect.width() * 0.020).max(9.0)), muted);
        }
        "quote" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.30), Align2::LEFT_TOP, "“", semibold(title_size * 2.2), t.accent.color);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.42), Align2::LEFT_TOP, &slide.title, regular(title_size), ink);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.66), Align2::LEFT_TOP, &slide.body, regular((rect.width() * 0.016).max(8.0)), muted);
        }
        "twoCols" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.22), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            let lines: Vec<&str> = slide.body.lines().filter(|l| !l.trim().is_empty()).collect();
            let mid = (lines.len() + 1) / 2;
            for (i, line) in lines.iter().enumerate() {
                let col = if i < mid { 0.0 } else { 0.48 };
                let row = if i < mid { i } else { i - mid };
                painter.text(
                    Pos2::new(rect.left() + pad + rect.width() * col, rect.top() + rect.height() * 0.38 + row as f32 * (rect.height() * 0.075)),
                    Align2::LEFT_TOP,
                    format!("• {line}"),
                    regular((rect.width() * 0.016).max(8.0)),
                    muted,
                );
            }
        }
        "image" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.20), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            let img = Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.34), Vec2::new(rect.width() - pad * 2.0, rect.height() * 0.46));
            gradient_rect(painter, img, Color32::from_rgba_unmultiplied(glow.r(), glow.g(), glow.b(), 80), Color32::from_rgba_unmultiplied(255, 255, 255, 120));
            painter.rect_stroke(img, CornerRadius::same(8), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 160)), StrokeKind::Inside);
            painter.text(img.center(), Align2::CENTER_CENTER, "Zone image", regular(9.0), muted);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.86), Align2::LEFT_TOP, &slide.body, regular((rect.width() * 0.014).max(7.5)), muted);
        }
        "diagram" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.16), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            let center = Pos2::new(rect.center().x, rect.top() + rect.height() * 0.58);
            let r = rect.height() * 0.22;
            let labels: Vec<&str> = slide.body.lines().filter(|l| !l.trim().is_empty()).take(6).collect();
            for i in 0..6 {
                let a = -std::f32::consts::FRAC_PI_2 + i as f32 * std::f32::consts::TAU / 6.0;
                let p = Pos2::new(center.x + a.cos() * r * 1.9, center.y + a.sin() * r);
                painter.circle_filled(p, rect.height() * 0.052, Color32::from_rgba_unmultiplied(glow.r(), glow.g(), glow.b(), 120));
                let label = labels.get(i).copied().unwrap_or("Étape");
                painter.text(p, Align2::CENTER_CENTER, truncate(label, 14), regular(7.0), ink);
            }
        }
        _ => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + rect.height() * 0.20), Align2::LEFT_TOP, &slide.title, semibold(title_size), ink);
            let lines: Vec<&str> = slide.body.lines().filter(|l| !l.trim().is_empty()).collect();
            for (i, line) in lines.iter().enumerate() {
                let y = rect.top() + rect.height() * 0.36 + i as f32 * (rect.height() * 0.105);
                painter.circle_filled(Pos2::new(rect.left() + pad + 6.0, y + 7.0), rect.width() * 0.005 + 2.0, t.accent.deep);
                painter.text(Pos2::new(rect.left() + pad + 20.0, y), Align2::LEFT_TOP, *line, regular((rect.width() * 0.018).max(8.0)), muted);
            }
            let _ = small;
        }
    }
    painter.text(Pos2::new(rect.left() + pad, rect.bottom() - pad * 0.7), Align2::LEFT_BOTTOM, &slide.notes.chars().take(60).collect::<String>(), regular((rect.width() * 0.010).max(5.5)), Color32::from_rgba_unmultiplied(muted.r(), muted.g(), muted.b(), 130));
}

fn layout_label(layout: &str) -> &'static str {
    match layout {
        "cover" => "Couverture",
        "section" => "Section",
        "bullets" => "Puces",
        "metric" => "Chiffre clé",
        "quote" => "Citation",
        "twoCols" => "Deux colonnes",
        "image" => "Image",
        "diagram" => "Diagramme",
        _ => "Puces",
    }
}


fn gantt_bar_color(status: Status) -> Color32 {
    match status {
        Status::Backlog => Color32::from_rgb(126, 117, 150),
        Status::Todo => Color32::from_rgb(79, 127, 212),
        Status::Doing => Color32::from_rgb(216, 120, 58),
        Status::Done => Color32::from_rgb(62, 154, 118),
    }
}
