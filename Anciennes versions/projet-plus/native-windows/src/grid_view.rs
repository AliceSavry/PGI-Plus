//! The Gridcraft workspace: ribbon, Name Box, formula bar, A1 grid and sheet
//! tabs. The layout follows the ArtCraft GridCraft desktop app; the colours are
//! the pastel / liquid-glass palette the person asked for.

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, Id, Layout, Pos2, Rect, RichText, ScrollArea, Sense, Stroke,
    StrokeKind, TextEdit, Ui, Vec2,
};

use crate::grid::{
    calculate, cell_ref, col_name, display, parse_ref, Align as CellAlign, CellStyle, Fill, GridBook, GridCell,
    GridSheet, GridValue, NumFormat, COL_COUNT, DEFAULT_COL_WIDTH, DEFAULT_ROW_HEIGHT, ROW_COUNT,
};
use crate::theme::{regular, semibold, Theme};
use crate::App;
use crate::{GridEditState, GridTab};

const HEADER_W: f32 = 52.0;
const HEADER_H: f32 = 30.0;
const RIBBON_TABS: [(GridTab, &str); 5] = [
    (GridTab::Home, "Accueil"),
    (GridTab::Insert, "Insertion"),
    (GridTab::Formulas, "Formules"),
    (GridTab::Data, "Données"),
    (GridTab::View, "Affichage"),
];

pub(crate) fn fill_color(f: Fill) -> Color32 {
    match f {
        Fill::None => Color32::TRANSPARENT,
        Fill::Header => Color32::from_rgb(226, 236, 250),
        Fill::Accent => Color32::from_rgb(219, 231, 252),
        Fill::Soft => Color32::from_rgb(240, 245, 252),
        Fill::Good => Color32::from_rgb(222, 244, 233),
        Fill::Warn => Color32::from_rgb(255, 239, 216),
        Fill::Rose => Color32::from_rgb(250, 225, 234),
        Fill::Lilac => Color32::from_rgb(236, 229, 250),
    }
}

fn fill_swatch(ui: &mut Ui, selected: bool, color: Color32, tip: &str) -> bool {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(20.0), Sense::click());
    ui.painter().rect_filled(rect.shrink(1.0), CornerRadius::same(5), color);
    if selected {
        ui.painter().rect_stroke(rect.shrink(1.0), CornerRadius::same(5), Stroke::new(1.8, Color32::from_rgb(80, 92, 120)), StrokeKind::Inside);
    }
    resp.on_hover_text(tip).clicked()
}

fn tool(ui: &mut Ui, t: &Theme, label: &str, active: bool, tip: &str) -> bool {
    let rich = RichText::new(label).font(semibold(10.0)).color(if active { t.accent.ink } else { t.ink });
    let btn = egui::Button::new(rich)
        .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 230) } else { Color32::TRANSPARENT })
        .stroke(Stroke::new(1.0, if active { t.accent.deep.gamma_multiply(0.5) } else { Color32::TRANSPARENT }))
        .corner_radius(CornerRadius::same(7))
        .min_size(Vec2::new(28.0, 26.0));
    ui.add(btn).on_hover_text(tip).clicked()
}

fn small_tool(ui: &mut Ui, t: &Theme, label: &str, tip: &str) -> bool {
    ui.add(
        egui::Button::new(RichText::new(label).font(regular(9.5)).color(t.ink))
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 120))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(6))
            .min_size(Vec2::new(24.0, 24.0)),
    )
    .on_hover_text(tip)
    .clicked()
}

fn group_label(ui: &mut Ui, t: &Theme, text: &str) {
    ui.label(RichText::new(text).font(regular(7.5)).color(t.faint));
}

fn sep(ui: &mut Ui, t: &Theme) {
    let (r, _) = ui.allocate_exact_size(Vec2::new(1.0, 30.0), Sense::hover());
    ui.painter().line_segment([r.center_top(), r.center_bottom()], Stroke::new(1.0, t.line));
    ui.add_space(5.0);
}

impl App {
    pub fn gridcraft_view(&mut self, ui: &mut Ui, t: &Theme) {
        if self.ws.gridbooks.is_empty() {
            let mut b = crate::grid::seed_workbook();
            b.id = "g-budget".into();
            self.ws.selected_grid_id = b.id.clone();
            self.ws.gridbooks.push(b);
        }
        if !self.ws.gridbooks.iter().any(|g| g.id == self.ws.selected_grid_id) {
            self.ws.selected_grid_id = self.ws.gridbooks[0].id.clone();
        }
        let bi = self.ws.gridbooks.iter().position(|g| g.id == self.ws.selected_grid_id).unwrap_or(0);
        self.grid.book = bi;
        let book = self.ws.gridbooks[bi].clone();
        let si = self.grid.sheet.min(book.sheets.len().saturating_sub(1));
        self.grid.sheet = si;
        let calc = calculate(&book);
        let sheet = &book.sheets[si];

        // ------------------------------------------------------------ heading
        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Gridcraft").font(semibold(23.0)).color(t.ink));
                ui.label(
                    RichText::new("Tableur · formules A1, feuilles et formats, dans l'esprit d'ArtCraft GridCraft.")
                        .font(regular(10.0))
                        .color(t.muted),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if small_tool(ui, t, "Nouveau classeur", "Créer un classeur Gridcraft") {
                    let mut b = GridBook::new("Nouveau classeur");
                    b.id = crate::model::new_id("gb");
                    b.sheets[0].name = "Feuille 1".into();
                    self.snapshot();
                    self.ws.selected_grid_id = b.id.clone();
                    self.ws.gridbooks.push(b);
                    self.grid.sheet = 0;
                    self.mark_changed();
                    self.toast("Classeur créé.");
                }
                if small_tool(ui, t, "Dupliquer", "Dupliquer le classeur") {
                    self.snapshot();
                    let mut b = book.clone();
                    b.id = crate::model::new_id("gb");
                    b.title = format!("{} (copie)", book.title);
                    self.ws.selected_grid_id = b.id.clone();
                    self.ws.gridbooks.push(b);
                    self.mark_changed();
                    self.toast("Classeur dupliqué.");
                }
                let mut title = book.title.clone();
                let resp = ui.add(
                    TextEdit::singleline(&mut title)
                        .font(semibold(11.0))
                        .desired_width(210.0)
                        .text_color(t.ink),
                );
                if resp.changed() {
                    if let Some(g) = self.ws.grid_book_mut(&book.id) {
                        g.title = title;
                        self.mark_changed();
                    }
                }
            });
        });
        ui.add_space(6.0);

        // -------------------------------------------------------------- ribbon
        let ribbon = Rect::from_min_size(ui.cursor().min, Vec2::new(ui.available_width(), 92.0));
        ui.painter().rect_filled(ribbon, CornerRadius::same(14), Color32::from_rgba_unmultiplied(255, 255, 255, 168));
        ui.painter().rect_stroke(ribbon, CornerRadius::same(14), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(ribbon.shrink2(Vec2::new(10.0, 6.0)), |ui| {
            ui.horizontal(|ui| {
                for (tab, label) in RIBBON_TABS {
                    let active = self.grid.tab == tab;
                    let rich = RichText::new(label)
                        .font(if active { semibold(10.0) } else { regular(10.0) })
                        .color(if active { t.accent.ink } else { t.muted });
                    let resp = ui.add(
                        egui::Button::new(rich)
                            .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 220) } else { Color32::TRANSPARENT })
                            .stroke(Stroke::new(1.0, Color32::TRANSPARENT))
                            .corner_radius(CornerRadius::same(7))
                            .min_size(Vec2::new(66.0, 22.0)),
                    );
                    if resp.clicked() {
                        self.grid.tab = tab;
                    }
                    if active {
                        let r = resp.rect;
                        ui.painter().line_segment(
                            [Pos2::new(r.left() + 12.0, r.bottom() + 3.0), Pos2::new(r.right() - 12.0, r.bottom() + 3.0)],
                            Stroke::new(2.0, t.accent.deep),
                        );
                    }
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(RichText::new("Formules A1 · 26 colonnes").font(regular(8.0)).color(t.faint));
                });
            });
            ui.add_space(2.0);
            ui.horizontal(|ui| {
                match self.grid.tab {
                    GridTab::Home => self.ribbon_home(ui, t, &book, si),
                    GridTab::Insert => self.ribbon_insert(ui, t, &book, si),
                    GridTab::Formulas => self.ribbon_formulas(ui, t, &book, si),
                    GridTab::Data => self.ribbon_data(ui, t, &book, si),
                    GridTab::View => self.ribbon_view(ui, t, &book, si),
                }
            });
        });
        ui.add_space(9.0);

        // ---------------------------------------------------------- formula bar
        ui.horizontal(|ui| {
            let name = cell_ref(self.grid.sel.0, self.grid.sel.1);
            let (nr, nresp) = ui.allocate_exact_size(Vec2::new(74.0, 26.0), Sense::click());
            ui.painter().rect_filled(nr, CornerRadius::same(6), Color32::from_rgba_unmultiplied(255, 255, 255, 190));
            ui.painter().rect_stroke(nr, CornerRadius::same(6), Stroke::new(1.0, t.line), StrokeKind::Inside);
            ui.painter().text(nr.center(), Align2::CENTER_CENTER, &name, semibold(10.0), t.ink);
            let _ = nresp;
            let (fx, _) = ui.allocate_exact_size(Vec2::new(28.0, 26.0), Sense::hover());
            ui.painter().text(fx.center(), Align2::CENTER_CENTER, "fx", semibold(11.0), t.accent.ink);
            let raw = if let Some(e) = &self.grid.editing {
                e.draft.clone()
            } else {
                sheet.raw(self.grid.sel.0, self.grid.sel.1)
            };
            let mut bar = raw;
            let resp = ui.add(
                TextEdit::singleline(&mut bar)
                    .font(regular(11.0))
                    .desired_width(f32::INFINITY)
                    .hint_text("Saisissez une valeur ou une formule, par exemple =SOMME(B5:B11)")
                    .text_color(t.ink),
            );
            if resp.changed() {
                self.set_cell(&book.id, si, self.grid.sel.0, self.grid.sel.1, bar);
            }
            if resp.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter)) {
                self.grid.scroll_to_sel = true;
            }
        });
        ui.add_space(6.0);

        // ---------------------------------------------------------------- body
        let bottom = 76.0;
        let body_h = (ui.available_height() - bottom).max(160.0);
        let show_side = self.grid.sidebar;
        let side_w = if show_side { 236.0 } else { 0.0 };
        ui.horizontal_top(|ui| {
            let grid_w = (ui.available_width() - side_w - if show_side { 10.0 } else { 0.0 }).max(240.0);
            ui.allocate_ui_with_layout(Vec2::new(grid_w, body_h), Layout::top_down(Align::Min), |ui| {
                self.grid_canvas(ui, t, &book, si, &calc, body_h);
            });
            if show_side {
                ui.add_space(10.0);
                ui.allocate_ui_with_layout(Vec2::new(side_w, body_h), Layout::top_down(Align::Min), |ui| {
                    self.grid_sidebar(ui, t, &book, si, &calc);
                });
            }
        });

        // ------------------------------------------------------------ sheet tabs
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            let mut switch = None;
            for (i, s) in book.sheets.iter().enumerate() {
                let active = i == si;
                let label = format!("  {}  ", s.name);
                let resp = ui.add(
                    egui::Button::new(
                        RichText::new(label)
                            .font(if active { semibold(9.5) } else { regular(9.5) })
                            .color(if active { t.accent.ink } else { t.muted }),
                    )
                    .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 210) } else { Color32::TRANSPARENT })
                    .stroke(Stroke::new(1.0, if active { t.accent.deep.gamma_multiply(0.45) } else { Color32::TRANSPARENT }))
                    .corner_radius(CornerRadius::same(6)),
                );
                if resp.clicked() {
                    switch = Some(i);
                }
                if resp.double_clicked() {
                    self.grid.rename_sheet = Some(s.name.clone());
                }
            }
            if let Some(i) = switch {
                self.grid.sheet = i;
                self.grid.editing = None;
                if let Some(g) = self.ws.grid_book_mut(&book.id) {
                    g.selected_sheet = i;
                }
            }
            if ui.add(egui::Button::new(RichText::new("+").font(semibold(13.0)).color(t.accent.ink)).frame(false)).clicked() {
                self.snapshot();
                if let Some(g) = self.ws.grid_book_mut(&book.id) {
                    let mut s = GridSheet::new(&format!("Feuille {}", g.sheets.len() + 1));
                    s.tab_color = (g.sheets.len() % 4) as u8;
                    g.sheets.push(s);
                    g.selected_sheet = g.sheets.len() - 1;
                    self.grid.sheet = g.selected_sheet;
                }
                self.mark_changed();
            }
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(
                    RichText::new(format!("{} feuille(s) · {} lignes · {} colonnes", book.sheets.len(), ROW_COUNT, COL_COUNT))
                        .font(regular(8.0))
                        .color(t.faint),
                );
            });
        });

        // rename dialog (small, in place)
        if let Some(mut name) = self.grid.rename_sheet.clone() {
            let mut open = true;
            egui::Window::new("Renommer la feuille")
                .open(&mut open)
                .collapsible(false)
                .resizable(false)
                .anchor(Align2::CENTER_CENTER, Vec2::ZERO)
                .show(ui.ctx(), |ui| {
                    ui.add(TextEdit::singleline(&mut name).desired_width(220.0));
                    ui.horizontal(|ui| {
                        if ui.button("Renommer").clicked() {
                            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                                if let Some(s) = g.sheets.get_mut(si) {
                                    s.name = name.clone();
                                }
                            }
                            self.grid.rename_sheet = None;
                            self.mark_changed();
                        }
                        if ui.button("Annuler").clicked() {
                            self.grid.rename_sheet = None;
                        }
                    });
                });
            if self.grid.rename_sheet.is_some() {
                self.grid.rename_sheet = Some(name);
            }
            if !open {
                self.grid.rename_sheet = None;
            }
        }
    }

    // -------------------------------------------------------------- ribbons

    fn ribbon_home(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize) {
        let style = book.sheets[si].style(self.grid.sel.0, self.grid.sel.1);
        group_label(ui, t, "Police");
        ui.add_space(2.0);
        if tool(ui, t, "B", style.bold, "Gras (Ctrl+B)") {
            self.toggle_style(book, si, |s| s.bold = !s.bold);
        }
        if tool(ui, t, "I", style.italic, "Italique (Ctrl+I)") {
            self.toggle_style(book, si, |s| s.italic = !s.italic);
        }
        if tool(ui, t, "U", style.underline, "Souligné (Ctrl+U)") {
            self.toggle_style(book, si, |s| s.underline = !s.underline);
        }
        if tool(ui, t, "A", style.size == 2, "Titre de cellule") {
            self.toggle_style(book, si, |s| s.size = if s.size == 2 { 0 } else { 2 });
        }
        sep(ui, t);
        group_label(ui, t, "Alignement");
        ui.add_space(2.0);
        for (label, a, tip) in [("⯐", CellAlign::Left, "Aligner à gauche"), ("≡", CellAlign::Center, "Centrer"), ("⯑", CellAlign::Right, "Aligner à droite")] {
            let active = style.align == Some(a);
            if tool(ui, t, label, active, tip) {
                self.toggle_style(book, si, |s| s.align = if s.align == Some(a) { None } else { Some(a) });
            }
        }
        sep(ui, t);
        group_label(ui, t, "Nombre");
        ui.add_space(2.0);
        for (label, f, tip) in [("€", NumFormat::Currency, "Comptabilité en euros"), ("%", NumFormat::Percent, "Pourcentage"), ("0,00", NumFormat::Decimal2, "Deux décimales"), ("123", NumFormat::Integer, "Nombre entier")] {
            if tool(ui, t, label, style.format == f, tip) {
                self.toggle_style(book, si, |s| s.format = f);
            }
        }
        if tool(ui, t, "⌫", false, "Format standard") {
            self.toggle_style(book, si, |s| s.format = NumFormat::General);
        }
        sep(ui, t);
        group_label(ui, t, "Couleur de fond");
        ui.add_space(2.0);
        for (fill, tip) in [
            (Fill::None, "Aucun remplissage"),
            (Fill::Header, "En-tête bleu"),
            (Fill::Accent, "Accent"),
            (Fill::Good, "Vert"),
            (Fill::Warn, "Ambre"),
            (Fill::Rose, "Rose"),
            (Fill::Lilac, "Lilas"),
        ] {
            if fill_swatch(ui, style.fill == fill, if fill == Fill::None { Color32::from_rgb(250, 250, 252) } else { fill_color(fill) }, tip) {
                self.toggle_style(book, si, |s| s.fill = fill);
            }
        }
        sep(ui, t);
        if small_tool(ui, t, "Σ", "Somme automatique de la sélection") {
            self.autosum(book, si);
        }
        if small_tool(ui, t, "Effacer", "Effacer le contenu (Suppr)") {
            self.clear_selection(book, si, false);
        }
    }

    fn ribbon_insert(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize) {
        group_label(ui, t, "Lignes et colonnes");
        ui.add_space(2.0);
        if small_tool(ui, t, "Insérer une ligne", "Insérer une ligne au-dessus") {
            self.insert_row(book, si);
        }
        if small_tool(ui, t, "Insérer une colonne", "Insérer une colonne à gauche") {
            self.insert_col(book, si);
        }
        if small_tool(ui, t, "Supprimer la ligne", "Supprimer la ligne sélectionnée") {
            self.delete_row(book, si);
        }
        if small_tool(ui, t, "Supprimer la colonne", "Supprimer la colonne sélectionnée") {
            self.delete_col(book, si);
        }
        sep(ui, t);
        group_label(ui, t, "Feuille");
        ui.add_space(2.0);
        if small_tool(ui, t, "Nouvelle feuille", "Ajouter une feuille") {
            self.snapshot();
            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                let mut s = GridSheet::new(&format!("Feuille {}", g.sheets.len() + 1));
                s.tab_color = (g.sheets.len() % 4) as u8;
                g.sheets.push(s);
                g.selected_sheet = g.sheets.len() - 1;
                self.grid.sheet = g.selected_sheet;
            }
            self.mark_changed();
        }
        if small_tool(ui, t, "Dupliquer la feuille", "Copier la feuille active") {
            self.snapshot();
            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                if let Some(s) = g.sheets.get(si).cloned() {
                    let mut copy = s;
                    copy.id = crate::model::new_id("gsh");
                    copy.name = format!("{} (2)", copy.name);
                    g.sheets.insert(si + 1, copy);
                    g.selected_sheet = si + 1;
                    self.grid.sheet = si + 1;
                }
            }
            self.mark_changed();
        }
        if small_tool(ui, t, "Renommer", "Renommer la feuille") {
            self.grid.rename_sheet = Some(book.sheets[si].name.clone());
        }
        if small_tool(ui, t, "Supprimer", "Supprimer la feuille") {
            if book.sheets.len() > 1 {
                self.snapshot();
                if let Some(g) = self.ws.grid_book_mut(&book.id) {
                    g.sheets.remove(si);
                    g.selected_sheet = si.saturating_sub(1);
                    self.grid.sheet = g.selected_sheet;
                }
                self.mark_changed();
            } else {
                self.toast("Un classeur garde au moins une feuille.");
            }
        }
        sep(ui, t);
        group_label(ui, t, "Données");
        ui.add_space(2.0);
        if small_tool(ui, t, "Coller les tâches", "Créer une feuille à partir des tâches du projet") {
            self.import_tasks_sheet(book);
        }
        if small_tool(ui, t, "Exporter CSV", "Copier la feuille au format CSV") {
            let csv = self.sheet_csv(book, si);
            ui.ctx().copy_text(csv);
            self.toast("Feuille copiée au format CSV.");
        }
    }

    fn ribbon_formulas(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize) {
        group_label(ui, t, "Bibliothèque");
        ui.add_space(2.0);
        for (label, formula, tip) in [
            ("SOMME", "=SUM()", "Somme d'une plage"),
            ("MOYENNE", "=AVERAGE()", "Moyenne d'une plage"),
            ("SI", "=IF()", "Condition"),
            ("NB", "=COUNT()", "Nombre de valeurs"),
            ("ARRONDI", "=ROUND()", "Arrondir"),
            ("MIN", "=MIN()", "Plus petite valeur"),
            ("MAX", "=MAX()", "Plus grande valeur"),
        ] {
            if small_tool(ui, t, label, tip) {
                self.start_formula(book, si, formula);
            }
        }
        sep(ui, t);
        group_label(ui, t, "Utilitaires");
        ui.add_space(2.0);
        if small_tool(ui, t, "Σ Somme", "Somme des cellules au-dessus") {
            self.autosum(book, si);
        }
        if small_tool(ui, t, "Moyenne", "Moyenne de la sélection") {
            self.start_formula(book, si, "=AVERAGE()");
        }
        if small_tool(ui, t, "Afficher les formules", "Basculer entre valeurs et formules") {
            self.toggle_formula_view(book, si);
        }
        if small_tool(ui, t, "Vérifier", "Signaler les cellules en erreur") {
            let calc = calculate(book);
            let mut errors = 0;
            for s in 0..book.sheets.len() {
                for (r, c) in book.sheets[s].cells.keys() {
                    if calc.value(s, *r, *c).error().is_some() {
                        errors += 1;
                    }
                }
            }
            let message = if errors == 0 { "Aucune erreur de formule.".to_string() } else { format!("{} cellule(s) en erreur.", errors) };
            self.toast(&message);
        }
        ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
            ui.label(
                RichText::new("Fonctions : SOMME, MOYENNE, MIN, MAX, NB, NBVAL, SI, ARRONDI, ABS, RACINE, PRODUIT, CONCATENER")
                    .font(regular(8.0))
                    .color(t.faint),
            );
        });
    }

    fn ribbon_data(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize) {
        group_label(ui, t, "Trier");
        ui.add_space(2.0);
        if small_tool(ui, t, "A → Z", "Trier la sélection par ordre croissant") {
            self.sort_selection(book, si, true);
        }
        if small_tool(ui, t, "Z → A", "Trier la sélection par ordre décroissant") {
            self.sort_selection(book, si, false);
        }
        sep(ui, t);
        group_label(ui, t, "Rechercher");
        ui.add_space(2.0);
        ui.add(TextEdit::singleline(&mut self.grid.find).desired_width(140.0).hint_text("Rechercher…"));
        if small_tool(ui, t, "Suivant", "Aller à la prochaine occurrence") {
            self.find_next(book, si);
        }
        sep(ui, t);
        group_label(ui, t, "Aller à");
        ui.add_space(2.0);
        ui.add(TextEdit::singleline(&mut self.grid.goto).desired_width(70.0).hint_text("A1"));
        if small_tool(ui, t, "Aller", "Sélectionner la référence saisie") {
            self.go_to();
        }
        sep(ui, t);
        if small_tool(ui, t, "Tout effacer", "Vider la feuille") {
            self.snapshot();
            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                if let Some(s) = g.sheets.get_mut(si) {
                    s.cells.clear();
                }
            }
            self.mark_changed();
            self.toast("Feuille vidée.");
        }
    }

    fn ribbon_view(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize) {
        group_label(ui, t, "Affichage");
        ui.add_space(2.0);
        if tool(ui, t, "Grille", self.grid.show_gridlines, "Afficher ou masquer le quadrillage") {
            self.grid.show_gridlines = !self.grid.show_gridlines;
        }
        if tool(ui, t, "Volets", book.sheets[si].frozen_rows > 0, "Figer la première ligne") {
            let frozen = book.sheets[si].frozen_rows > 0;
            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                if let Some(s) = g.sheets.get_mut(si) {
                    s.frozen_rows = if frozen { 0 } else { 1 };
                }
            }
        }
        if tool(ui, t, "Panneau", self.grid.sidebar, "Afficher l'analyse rapide") {
            self.grid.sidebar = !self.grid.sidebar;
        }
        sep(ui, t);
        group_label(ui, t, "Zoom");
        ui.add_space(2.0);
        if small_tool(ui, t, "−", "Réduire le zoom") {
            self.grid.zoom = (self.grid.zoom - 0.1).clamp(0.7, 1.4);
        }
        ui.label(RichText::new(format!("{:.0} %", self.grid.zoom * 100.0)).font(regular(9.0)).color(t.muted));
        if small_tool(ui, t, "+", "Agrandir le zoom") {
            self.grid.zoom = (self.grid.zoom + 0.1).clamp(0.7, 1.4);
        }
        if small_tool(ui, t, "100 %", "Zoom par défaut") {
            self.grid.zoom = 1.0;
        }
        sep(ui, t);
        group_label(ui, t, "Feuille");
        ui.add_space(2.0);
        ui.label(RichText::new(&book.sheets[si].name).font(semibold(10.0)).color(t.ink));
    }

    // ------------------------------------------------------------- grid body

    fn grid_canvas(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize, calc: &crate::grid::BookCalc, height: f32) {
        let book_id = book.id.clone();
        let sheet = &book.sheets[si];
        let zoom = self.grid.zoom;
        let col_w: Vec<f32> = (0..COL_COUNT).map(|c| sheet.col_width(c) * zoom).collect();
        let row_h = DEFAULT_ROW_HEIGHT * zoom;
        let total_w = HEADER_W + col_w.iter().sum::<f32>();
        let total_h = HEADER_H + ROW_COUNT as f32 * row_h;
        let (outer, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), height), Sense::hover());
        ui.painter().rect_filled(outer, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
        ui.painter().rect_stroke(outer, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        let grid_id = Id::new("gridcraft_grid");
        let resp = ui.interact(outer, grid_id, Sense::click_and_drag());
        let mut viewport = Rect::NOTHING;

        let mut body_ui = ui.new_child(egui::UiBuilder::new().max_rect(outer).layout(Layout::top_down(Align::Min)));
        ScrollArea::both()
            .id_salt("gridcraft_scroll")
            .auto_shrink([false, false])
            .show_viewport(&mut body_ui, |ui, vp| {
                viewport = vp;
                ui.allocate_exact_size(Vec2::new(total_w, total_h), Sense::hover());
            });

        let content_offset = viewport.min;
        let body_rect = Rect::from_min_max(Pos2::new(outer.left() + HEADER_W, outer.top() + HEADER_H), outer.max);
        let painter = ui.painter().with_clip_rect(outer);

        // cell geometry helpers
        let col_x = |c: u16| {
            let mut x = 0.0;
            for i in 0..c {
                x += col_w[i as usize];
            }
            x
        };
        let cell_rect = |r: u16, c: u16| {
            let x = body_rect.left() + col_x(c) - content_offset.x;
            let y = body_rect.top() + r as f32 * row_h - content_offset.y;
            Rect::from_min_size(Pos2::new(x, y), Vec2::new(col_w[c as usize], row_h))
        };

        // pointer hit test
        let mut clicked_cell = None;
        if let Some(pos) = resp.interact_pointer_pos() {
            if body_rect.contains(pos) {
                let gx = pos.x - body_rect.left() + content_offset.x;
                let gy = pos.y - body_rect.top() + content_offset.y;
                let row = (gy / row_h).floor().max(0.0) as u16;
                let mut col = 0u16;
                let mut acc = 0.0;
                while col < COL_COUNT - 1 && gx > acc + col_w[col as usize] {
                    acc += col_w[col as usize];
                    col += 1;
                }
                if row < ROW_COUNT {
                    clicked_cell = Some((row, col));
                }
            }
        };

        // column headers
        painter.rect_filled(
            Rect::from_min_size(outer.min, Vec2::new(total_w, HEADER_H)),
            CornerRadius::same(0),
            Color32::from_rgb(239, 244, 252),
        );
        for c in 0..COL_COUNT {
            let x = body_rect.left() + col_x(c) - content_offset.x;
            let rect = Rect::from_min_size(Pos2::new(x, outer.top()), Vec2::new(col_w[c as usize], HEADER_H));
            if rect.right() < body_rect.left() || rect.left() > outer.right() {
                continue;
            }
            let hl = self.grid.sel.1 == c;
            if hl {
                painter.rect_filled(rect, CornerRadius::same(0), Color32::from_rgb(216, 230, 250));
            }
            painter.text(rect.center(), Align2::CENTER_CENTER, col_name(c), if hl { semibold(9.0) } else { regular(9.0) }, if hl { t.accent.ink } else { t.muted });
            painter.line_segment([rect.right_top(), rect.right_bottom()], Stroke::new(1.0, Color32::from_rgb(220, 228, 240)));
        }
        // row headers
        painter.rect_filled(
            Rect::from_min_size(Pos2::new(outer.left(), body_rect.top()), Vec2::new(HEADER_W, outer.height())),
            CornerRadius::same(0),
            Color32::from_rgb(239, 244, 252),
        );
        for r in 0..ROW_COUNT {
            let y = body_rect.top() + r as f32 * row_h - content_offset.y;
            let rect = Rect::from_min_size(Pos2::new(outer.left(), y), Vec2::new(HEADER_W, row_h));
            if rect.bottom() < body_rect.top() || rect.top() > outer.bottom() {
                continue;
            }
            let hl = self.grid.sel.0 == r;
            if hl {
                painter.rect_filled(rect, CornerRadius::same(0), Color32::from_rgb(216, 230, 250));
            }
            painter.text(rect.center(), Align2::CENTER_CENTER, format!("{}", r + 1), if hl { semibold(9.0) } else { regular(9.0) }, if hl { t.accent.ink } else { t.muted });
            painter.line_segment([rect.left_bottom(), rect.right_bottom()], Stroke::new(1.0, Color32::from_rgb(224, 231, 242)));
        }
        // corner
        let corner = Rect::from_min_size(outer.min, Vec2::new(HEADER_W, HEADER_H));
        painter.rect_filled(corner, CornerRadius::same(0), Color32::from_rgb(228, 236, 248));
        painter.text(corner.center(), Align2::CENTER_CENTER, "▦", regular(10.0), t.faint);

        // selected range
        let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
        let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
        let sel_rect = Rect::from_min_max(cell_rect(r0, c0).min, cell_rect(r1, c1).max).intersect(body_rect);

        // cells
        let first_row = ((content_offset.y / row_h).floor().max(0.0) as u16).saturating_sub(1);
        let last_row = (((content_offset.y + body_rect.height()) / row_h).ceil() as u16 + 1).min(ROW_COUNT);
        let first_col = {
            let mut acc = 0.0;
            let target = content_offset.x;
            let mut c = 0u16;
            while c < COL_COUNT - 1 && acc + col_w[c as usize] < target {
                acc += col_w[c as usize];
                c += 1;
            }
            c
        };
        for r in first_row..last_row {
            for c in first_col..COL_COUNT {
                let rect = cell_rect(r, c);
                if rect.left() > outer.right() {
                    break;
                }
                if rect.right() < body_rect.left() {
                    continue;
                }
                if rect.top() > outer.bottom() {
                    break;
                }
                let style = sheet.style(r, c);
                let value = calc.value(si, r, c);
                let mut bg = fill_color(style.fill);
                if style.format == NumFormat::Percent {
                    if let GridValue::Number(n) = value {
                        if n > 1.0 {
                            bg = Color32::from_rgb(250, 225, 234);
                        } else if n >= 0.8 {
                            bg = Color32::from_rgb(255, 239, 216);
                        }
                    }
                }
                if let GridValue::Number(n) = value {
                    if n < 0.0 && style.format == NumFormat::Currency && bg == Color32::TRANSPARENT {
                        bg = Color32::from_rgb(253, 240, 240);
                    }
                }
                if bg != Color32::TRANSPARENT {
                    painter.rect_filled(rect, CornerRadius::same(0), bg);
                }
                if self.grid.show_gridlines {
                    painter.line_segment([rect.right_top(), rect.right_bottom()], Stroke::new(1.0, Color32::from_rgb(224, 231, 242)));
                    painter.line_segment([rect.left_bottom(), rect.right_bottom()], Stroke::new(1.0, Color32::from_rgb(224, 231, 242)));
                }
                let text = if self.grid.tab == GridTab::Formulas && self.grid.showing_formulas {
                    sheet.raw(r, c)
                } else {
                    display(&value, style.format)
                };
                if !text.is_empty() {
                    let font_size = match style.size {
                        2 => 14.0 * zoom,
                        1 => 12.0 * zoom,
                        _ => 10.5 * zoom,
                    };
                    let fid = if style.bold { semibold(font_size) } else { regular(font_size) };
                    let color = match style.ink {
                        1 => t.muted,
                        2 => t.accent.ink,
                        3 => Color32::from_rgb(190, 80, 94),
                        4 => Color32::from_rgb(52, 138, 108),
                        _ => t.ink,
                    };
                    let align = style.align.unwrap_or(if matches!(value, GridValue::Number(_)) { CellAlign::Right } else { CellAlign::Left });
                    let (anchor, pos, y) = match align {
                        CellAlign::Left => (Align2::LEFT_CENTER, rect.left() + 6.0, rect.center().y),
                        CellAlign::Center => (Align2::CENTER_CENTER, rect.center().x, rect.center().y),
                        CellAlign::Right => (Align2::RIGHT_CENTER, rect.right() - 6.0, rect.center().y),
                    };
                    let p = PainterText { painter: &painter, anchor, pos: Pos2::new(pos, y), text: &text, font: fid, color, underline: style.underline };
                    p.draw(rect);
                }
            }
        }
        // selection overlay
        if sel_rect.is_positive() {
            painter.rect_filled(sel_rect, CornerRadius::same(1), Color32::from_rgba_unmultiplied(120, 150, 220, 26));
            painter.rect_stroke(sel_rect, CornerRadius::same(1), Stroke::new(1.6, t.accent.ink), StrokeKind::Inside);
            if (r1 - r0) * (c1 - c0) > 0 {
                let sr = cell_rect(self.grid.sel.0, self.grid.sel.1);
                painter.rect_stroke(sr, CornerRadius::same(0), Stroke::new(1.0, t.accent.ink.gamma_multiply(0.5)), StrokeKind::Inside);
            }
            // fill handle
            painter.rect_filled(Rect::from_center_size(sel_rect.right_bottom(), Vec2::splat(6.0)), CornerRadius::same(1), t.accent.ink);
        }

        // interaction
        if resp.clicked() {
            ui.memory_mut(|m| m.request_focus(grid_id));
        }
        if let Some((r, c)) = clicked_cell {
            if resp.double_clicked() {
                self.begin_edit(book, si, r, c, true);
            } else {
                self.grid.editing = None;
                if ui.input(|i| i.modifiers.shift) {
                    self.grid.sel = (r, c);
                } else {
                    self.grid.sel = (r, c);
                    self.grid.anchor = (r, c);
                }
            }
        }
        if resp.dragged() {
            if let Some((r, c)) = clicked_cell {
                self.grid.sel = (r, c);
            }
        }

        // keyboard
        if self.grid.editing.is_none() && ui.memory(|m| m.has_focus(grid_id)) {
            let mut moved = false;
            let mut delta = (0i32, 0i32);
            let mut begin = false;
            let mut clear = false;
            let mut typed: Option<String> = None;
            let mut toggle_bold = false;
            let mut toggle_italic = false;
            let mut toggle_underline = false;
            let mut fill_down = false;
            let mut copy = false;
            let mut paste = false;
            let mut commit_bar = false;
            ui.input(|i| {
                if i.key_pressed(egui::Key::ArrowUp) {
                    delta = (-1, 0);
                    moved = true;
                }
                if i.key_pressed(egui::Key::ArrowDown) {
                    delta = (1, 0);
                    moved = true;
                }
                if i.key_pressed(egui::Key::ArrowLeft) {
                    delta = (0, -1);
                    moved = true;
                }
                if i.key_pressed(egui::Key::ArrowRight) {
                    delta = (0, 1);
                    moved = true;
                }
                if i.key_pressed(egui::Key::Tab) {
                    delta = (0, 1);
                    moved = true;
                }
                if i.key_pressed(egui::Key::Enter) {
                    delta = (1, 0);
                    moved = true;
                }
                if i.key_pressed(egui::Key::F2) {
                    begin = true;
                }
                if i.key_pressed(egui::Key::Delete) || i.key_pressed(egui::Key::Backspace) {
                    clear = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::B) {
                    toggle_bold = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::I) {
                    toggle_italic = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::U) {
                    toggle_underline = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::D) {
                    fill_down = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::C) {
                    copy = true;
                }
                if i.modifiers.command && i.key_pressed(egui::Key::V) {
                    paste = true;
                }
                if i.key_pressed(egui::Key::Escape) {
                    commit_bar = true;
                }
                for ev in &i.events {
                    if let egui::Event::Text(txt) = ev {
                        if !txt.is_empty() && !i.modifiers.command && !i.modifiers.ctrl && !i.modifiers.alt {
                            typed = Some(txt.clone());
                        }
                    }
                }
            });
            if moved && !begin {
                let r = (self.grid.sel.0 as i32 + delta.0).clamp(0, ROW_COUNT as i32 - 1) as u16;
                let c = (self.grid.sel.1 as i32 + delta.1).clamp(0, COL_COUNT as i32 - 1) as u16;
                self.grid.sel = (r, c);
                self.grid.anchor = (r, c);
                self.grid.scroll_to_sel = true;
            }
            if begin {
                self.begin_edit(book, si, self.grid.sel.0, self.grid.sel.1, true);
            }
            if clear {
                self.clear_selection(book, si, false);
            }
            if toggle_bold {
                self.toggle_style(book, si, |s| s.bold = !s.bold);
            }
            if toggle_italic {
                self.toggle_style(book, si, |s| s.italic = !s.italic);
            }
            if toggle_underline {
                self.toggle_style(book, si, |s| s.underline = !s.underline);
            }
            if fill_down {
                self.fill_down(book, si);
            }
            if copy {
                let text = self.selection_text(book, si);
                ui.ctx().copy_text(text);
            }
            if paste {
                if let Some(text) = ui.ctx().input(|i| i.events.iter().find_map(|e| if let egui::Event::Paste(t) = e { Some(t.clone()) } else { None })) {
                    self.paste_tsv(book, si, &text);
                }
            }
            if let Some(txt) = typed {
                self.begin_edit_with(book, si, self.grid.sel.0, self.grid.sel.1, &txt);
            }
            let _ = commit_bar;
        }

        // scroll the selected cell into view
        if self.grid.scroll_to_sel {
            let r = self.grid.sel.0;
            let c = self.grid.sel.1;
            let mut body_ui = ui.new_child(egui::UiBuilder::new().max_rect(outer).layout(Layout::top_down(Align::Min)));
            ScrollArea::both().id_salt("gridcraft_scroll").auto_shrink([false, false]).show_viewport(&mut body_ui, |ui, _vp| {
                let x = HEADER_W + col_x(c);
                let y = HEADER_H + r as f32 * row_h;
                ui.scroll_to_rect(Rect::from_min_size(Pos2::new(x, y), Vec2::new(col_w[c as usize], row_h)), Some(Align::Center));
            });
            self.grid.scroll_to_sel = false;
        }

        // inline editor
        if let Some(edit) = self.grid.editing.clone() {
            let rect = cell_rect(edit.row, edit.col);
            if rect.intersects(body_rect) {
                let mut draft = edit.draft.clone();
                let eid = Id::new(("grid_edit", edit.row, edit.col));
                let editor = TextEdit::singleline(&mut draft)
                    .id(eid)
                    .font(regular(11.0))
                    .margin(Vec2::new(4.0, 2.0))
                    .desired_width(rect.width().max(80.0));
                let er = ui.put(rect, editor);
                if self.grid.focus_edit {
                    er.request_focus();
                    self.grid.focus_edit = false;
                }
                if draft != edit.draft {
                    if let Some(e) = &mut self.grid.editing {
                        e.draft = draft.clone();
                    }
                }
                if ui.input(|i| i.key_pressed(egui::Key::Escape)) {
                    self.grid.editing = None;
                    ui.memory_mut(|m| m.request_focus(grid_id));
                } else if ui.input(|i| i.key_pressed(egui::Key::Tab)) {
                    let (r, c) = (edit.row, edit.col);
                    self.commit_edit(&book_id, si);
                    self.grid.sel = (r, (c + 1).min(COL_COUNT - 1));
                    self.grid.anchor = self.grid.sel;
                    self.begin_edit(book, si, self.grid.sel.0, self.grid.sel.1, true);
                } else if er.lost_focus() {
                    self.commit_edit(&book_id, si);
                }
            } else {
                self.grid.editing = None;
            }
        }
    }

    // -------------------------------------------------------------- side pane

    fn grid_sidebar(&mut self, ui: &mut Ui, t: &Theme, book: &GridBook, si: usize, calc: &crate::grid::BookCalc) {
        let rect = Rect::from_min_size(ui.cursor().min, Vec2::new(ui.available_width(), ui.available_height()));
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 178));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(rect.shrink(12.0), |ui| {
            ui.horizontal(|ui| {
                ui.label(RichText::new("Analyse rapide").font(semibold(11.5)).color(t.ink));
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    if ui.add(egui::Button::new(RichText::new("×").color(t.faint)).frame(false)).clicked() {
                        self.grid.sidebar = false;
                    }
                });
            });
            let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
            let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
            let range = if r0 == r1 && c0 == c1 { cell_ref(r0, c0) } else { format!("{}:{}", cell_ref(r0, c0), cell_ref(r1, c1)) };
            ui.label(RichText::new(&range).font(semibold(9.5)).color(t.accent.ink));
            ui.add_space(2.0);
            let mut nums = Vec::new();
            let mut count = 0;
            for r in r0..=r1 {
                for c in c0..=c1 {
                    let v = calc.value(si, r, c);
                    if matches!(v, GridValue::Number(_)) {
                        nums.push(v.to_number().unwrap_or(0.0));
                    }
                    if !v.is_empty() {
                        count += 1;
                    }
                }
            }
            let sum: f64 = nums.iter().sum();
            let avg = if nums.is_empty() { 0.0 } else { sum / nums.len() as f64 };
            for (label, value) in [("Somme", format!("{}", display(&GridValue::Number(sum), NumFormat::Currency))), ("Moyenne", format!("{}", display(&GridValue::Number(avg), NumFormat::Currency))), ("Nombre", format!("{}", count))] {
                ui.horizontal(|ui| {
                    ui.label(RichText::new(label).font(regular(9.0)).color(t.muted));
                    ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                        ui.label(RichText::new(value).font(semibold(9.5)).color(t.ink));
                    });
                });
            }
            ui.add_space(6.0);
            ui.separator();
            ui.add_space(4.0);
            ui.label(RichText::new("Répartition du budget").font(semibold(9.5)).color(t.muted));
            // Mini chart: values from column B (budget) rows 5..11
            let mut vals = Vec::new();
            let mut labels = Vec::new();
            for r in 4..11u16 {
                if let GridValue::Number(n) = calc.value(si, r, 1) {
                    vals.push(n);
                    labels.push(book.sheets[si].raw(r, 0));
                }
            }
            let max = vals.iter().copied().fold(1.0, f64::max);
            let bar_area = Rect::from_min_size(ui.cursor().min + Vec2::new(0.0, 4.0), Vec2::new(ui.available_width(), 138.0));
            for (i, (v, label)) in vals.iter().zip(labels.iter()).enumerate() {
                let y = bar_area.top() + i as f32 * 18.5;
                if y > bar_area.bottom() - 18.0 {
                    break;
                }
                ui.painter().text(Pos2::new(bar_area.left(), y), Align2::LEFT_TOP, truncate(label, 18), regular(7.4), t.muted);
                let w = (bar_area.width() - 4.0) * (*v / max) as f32;
                ui.painter().rect_filled(Rect::from_min_size(Pos2::new(bar_area.left(), y + 11.0), Vec2::new(w, 4.0)), CornerRadius::same(2), Color32::from_rgb(168, 198, 240));
            }
            ui.add_space(142.0);
            ui.separator();
            ui.label(RichText::new("Astuce").font(semibold(9.5)).color(t.accent.ink));
            ui.label(
                RichText::new("Tapez = puis une formule. SOMME, MOYENNE et SI acceptent les plages A1:B4. Les formats € et % s'appliquent à la sélection.")
                    .font(regular(8.5))
                    .color(t.muted),
            );
        });
    }

    // ------------------------------------------------------------- operations

    fn set_cell(&mut self, book_id: &str, si: usize, r: u16, c: u16, raw: String) {
        if let Some(g) = self.ws.grid_book_mut(book_id) {
            if let Some(s) = g.sheets.get_mut(si) {
                s.set(r, c, raw);
                self.mark_changed();
            }
        }
    }

    fn begin_edit(&mut self, book: &GridBook, si: usize, r: u16, c: u16, _existing: bool) {
        let raw = book.sheets[si].raw(r, c);
        self.grid.sel = (r, c);
        self.grid.anchor = (r, c);
        self.grid.editing = Some(GridEditState { row: r, col: c, draft: raw });
        self.grid.focus_edit = true;
    }

    fn begin_edit_with(&mut self, book: &GridBook, si: usize, r: u16, c: u16, seed: &str) {
        let _ = book;
        let _ = si;
        self.grid.sel = (r, c);
        self.grid.anchor = (r, c);
        self.grid.editing = Some(GridEditState { row: r, col: c, draft: seed.to_string() });
        self.grid.focus_edit = true;
    }

    fn commit_edit(&mut self, book_id: &str, si: usize) {
        if let Some(edit) = self.grid.editing.take() {
            if let Some(g) = self.ws.grid_book_mut(book_id) {
                if let Some(s) = g.sheets.get_mut(si) {
                    s.set(edit.row, edit.col, edit.draft);
                }
            }
            self.mark_changed();
            self.grid.sel = ((edit.row + 1).min(ROW_COUNT - 1), edit.col);
            self.grid.anchor = self.grid.sel;
            self.grid.scroll_to_sel = true;
        }
    }

    fn selected_cells(&self, book: &GridBook, si: usize) -> Vec<(u16, u16)> {
        let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
        let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
        let _ = book;
        let _ = si;
        let mut v = Vec::new();
        for r in r0..=r1 {
            for c in c0..=c1 {
                v.push((r, c));
            }
        }
        v
    }

    fn toggle_style(&mut self, book: &GridBook, si: usize, f: impl Fn(&mut CellStyle)) {
        self.snapshot();
        let cells = self.selected_cells(book, si);
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                for (r, c) in cells {
                    let mut st = s.style(r, c);
                    f(&mut st);
                    s.set_style(r, c, st);
                }
            }
        }
        self.mark_changed();
    }

    fn clear_selection(&mut self, book: &GridBook, si: usize, all: bool) {
        self.snapshot();
        let cells = self.selected_cells(book, si);
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                for (r, c) in cells {
                    if all {
                        s.cells.remove(&(r, c));
                    } else {
                        s.set(r, c, "");
                    }
                }
            }
        }
        self.mark_changed();
    }

    fn autosum(&mut self, book: &GridBook, si: usize) {
        let (r, c) = self.grid.sel;
        let calc = crate::grid::calculate(book);
        let mut top = r;
        let mut sum = 0.0;
        while top > 0 {
            let raw = book.sheets[si].raw(top - 1, c);
            if raw.trim().is_empty() {
                break;
            }
            top -= 1;
            if let GridValue::Number(n) = calc.value(si, top, c) {
                sum += n;
            }
        }
        if top < r {
            let formula = format!("=SUM({}:{})", cell_ref(top, c), cell_ref(r - 1, c));
            if let Some(g) = self.ws.grid_book_mut(&book.id) {
                if let Some(s) = g.sheets.get_mut(si) {
                    s.set(r, c, formula);
                }
            }
            self.mark_changed();
            self.toast(&format!("Somme : {}.", display(&GridValue::Number(sum), NumFormat::Currency)));
        } else {
            self.begin_edit(book, si, r, c, true);
            if let Some(e) = &mut self.grid.editing {
                e.draft = "=SUM(".into();
            }
            self.grid.editing = Some(GridEditState { row: r, col: c, draft: "=SUM(".into() });
        }
    }

    fn start_formula(&mut self, book: &GridBook, si: usize, formula: &str) {
        let (r, c) = self.grid.sel;
        self.grid.editing = Some(GridEditState { row: r, col: c, draft: formula.into() });
        self.grid.focus_edit = true;
        let _ = (book, si);
    }

    fn insert_row(&mut self, book: &GridBook, si: usize) {
        self.snapshot();
        let at = self.grid.sel.0;
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                let mut new_cells = std::collections::BTreeMap::new();
                for ((r, c), cell) in std::mem::take(&mut s.cells) {
                    let nr = if r >= at { r + 1 } else { r };
                    new_cells.insert((nr, c), cell);
                }
                s.cells = new_cells;
            }
        }
        self.mark_changed();
    }

    fn insert_col(&mut self, book: &GridBook, si: usize) {
        self.snapshot();
        let at = self.grid.sel.1;
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                let mut new_cells = std::collections::BTreeMap::new();
                for ((r, c), cell) in std::mem::take(&mut s.cells) {
                    let nc = if c >= at { c + 1 } else { c };
                    new_cells.insert((r, nc), cell);
                }
                s.cells = new_cells;
            }
        }
        self.mark_changed();
    }

    fn delete_row(&mut self, book: &GridBook, si: usize) {
        self.snapshot();
        let at = self.grid.sel.0;
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                let mut new_cells = std::collections::BTreeMap::new();
                for ((r, c), cell) in std::mem::take(&mut s.cells) {
                    if r == at {
                        continue;
                    }
                    let nr = if r > at { r - 1 } else { r };
                    new_cells.insert((nr, c), cell);
                }
                s.cells = new_cells;
            }
        }
        self.mark_changed();
    }

    fn delete_col(&mut self, book: &GridBook, si: usize) {
        self.snapshot();
        let at = self.grid.sel.1;
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                let mut new_cells = std::collections::BTreeMap::new();
                for ((r, c), cell) in std::mem::take(&mut s.cells) {
                    if c == at {
                        continue;
                    }
                    let nc = if c > at { c - 1 } else { c };
                    new_cells.insert((r, nc), cell);
                }
                s.cells = new_cells;
            }
        }
        self.mark_changed();
    }

    fn fill_down(&mut self, book: &GridBook, si: usize) {
        let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
        let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
        if r0 == r1 {
            self.toast("Sélectionnez plusieurs lignes pour recopier vers le bas.");
            return;
        }
        self.snapshot();
        let source: Vec<(u16, GridCell)> = (c0..=c1).filter_map(|c| book.sheets[si].cells.get(&(r0, c)).cloned().map(|x| (c, x))).collect();
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                for r in (r0 + 1)..=r1 {
                    for (c, cell) in &source {
                        s.cells.insert((r, *c), cell.clone());
                    }
                }
            }
        }
        self.mark_changed();
    }

    fn selection_text(&self, book: &GridBook, si: usize) -> String {
        let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
        let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
        let calc = crate::grid::calculate(book);
        let mut rows = Vec::new();
        for r in r0..=r1 {
            let mut cells = Vec::new();
            for c in c0..=c1 {
                cells.push(calc.display(book, si, r, c));
            }
            rows.push(cells.join("\t"));
        }
        rows.join("\n")
    }

    fn paste_tsv(&mut self, book: &GridBook, si: usize, text: &str) {
        self.snapshot();
        let (r0, c0) = self.grid.sel;
        let mut changed = false;
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                for (i, line) in text.lines().enumerate() {
                    for (j, value) in line.split('\t').enumerate() {
                        let r = r0 + i as u16;
                        let c = c0 + j as u16;
                        if r < ROW_COUNT && c < COL_COUNT {
                            s.set(r, c, value.to_string());
                            changed = true;
                        }
                    }
                }
            }
        }
        if changed {
            self.mark_changed();
        }
    }

    fn sheet_csv(&self, book: &GridBook, si: usize) -> String {
        let sheet = &book.sheets[si];
        let calc = crate::grid::calculate(book);
        let rows = sheet.used_rows().max(1);
        let cols = sheet.used_cols().max(1);
        let mut out = Vec::new();
        for r in 0..rows {
            let mut line = Vec::new();
            for c in 0..cols {
                let v = calc.display(book, si, r, c);
                line.push(if v.contains(';') || v.contains('\n') { format!("\"{}\"", v.replace('"', "\"\"")) } else { v });
            }
            out.push(line.join(";"));
        }
        out.join("\n")
    }

    fn sort_selection(&mut self, book: &GridBook, si: usize, asc: bool) {
        let (r0, r1) = (self.grid.sel.0.min(self.grid.anchor.0), self.grid.sel.0.max(self.grid.anchor.0));
        let (c0, c1) = (self.grid.sel.1.min(self.grid.anchor.1), self.grid.sel.1.max(self.grid.anchor.1));
        if r1 - r0 < 1 {
            self.toast("Sélectionnez au moins deux lignes à trier.");
            return;
        }
        self.snapshot();
        let calc = crate::grid::calculate(book);
        let mut rows: Vec<(String, Vec<Option<GridCell>>)> = Vec::new();
        for r in r0..=r1 {
            let mut row = Vec::new();
            for c in c0..=c1 {
                row.push(book.sheets[si].cells.get(&(r, c)).cloned());
            }
            let key = match calc.value(si, r, c0) {
                GridValue::Number(n) => format!("{:020.4}", n),
                other => other.to_text().to_lowercase(),
            };
            rows.push((key, row));
        }
        rows.sort_by(|a, b| {
            let ord = a.0.cmp(&b.0);
            if asc { ord } else { ord.reverse() }
        });
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            if let Some(s) = g.sheets.get_mut(si) {
                for (i, (_key, row)) in rows.into_iter().enumerate() {
                    for (j, cell) in row.into_iter().enumerate() {
                        let key = (r0 + i as u16, c0 + j as u16);
                        match cell {
                            Some(c) => {
                                s.cells.insert(key, c);
                            }
                            None => {
                                s.cells.remove(&key);
                            }
                        }
                    }
                }
            }
        }
        self.mark_changed();
        self.toast("Sélection triée.");
    }

    fn find_next(&mut self, book: &GridBook, si: usize) {
        let q = self.grid.find.trim().to_lowercase();
        if q.is_empty() {
            return;
        }
        let sheet = &book.sheets[si];
        let start = self.grid.sel;
        let keys: Vec<(u16, u16)> = sheet.cells.keys().copied().collect();
        let idx = keys.iter().position(|k| *k == start).unwrap_or(0);
        for step in 1..=keys.len() + 1 {
            let key = keys[(idx + step) % keys.len().max(1)];
            let raw = sheet.raw(key.0, key.1);
            if raw.to_lowercase().contains(&q) {
                self.grid.sel = key;
                self.grid.anchor = key;
                self.grid.sheet = si;
                return;
            }
        }
        self.toast("Aucune correspondance.");
    }

    fn go_to(&mut self) {
        if let Some((r, c)) = parse_ref(&self.grid.goto) {
            self.grid.sel = (r.min(ROW_COUNT - 1), c.min(COL_COUNT - 1));
            self.grid.anchor = self.grid.sel;
            self.grid.scroll_to_sel = true;
        }
    }

    fn import_tasks_sheet(&mut self, book: &GridBook) {
        self.snapshot();
        let mut sheet = GridSheet::new("Tâches");
        sheet.tab_color = 2;
        for (c, label) in ["Tâche", "Statut", "Priorité", "Avancement", "Budget"].iter().enumerate() {
            sheet.set(0, c as u16, *label);
            sheet.set_style(0, c as u16, CellStyle::header());
        }
        let tasks = self.ws.tasks.clone();
        for (i, task) in tasks.iter().enumerate() {
            let r = i as u16 + 1;
            sheet.set(r, 0, task.title.clone());
            sheet.set(r, 1, self.ws.status_name(task.status).to_string());
            sheet.set(r, 2, task.priority.label());
            sheet.set(r, 3, format!("{}", task.progress as f64 / 100.0));
            sheet.set_style(r, 3, CellStyle { format: NumFormat::Percent, ..Default::default() });
            sheet.set(r, 4, format!("{}", task.budget));
            sheet.set_style(r, 4, CellStyle { format: NumFormat::Currency, ..Default::default() });
        }
        sheet.widths.insert(0, 60.0);
        if let Some(g) = self.ws.grid_book_mut(&book.id) {
            g.sheets.push(sheet);
            g.selected_sheet = g.sheets.len() - 1;
            self.grid.sheet = g.selected_sheet;
        }
        self.mark_changed();
        self.toast("Feuille des tâches importée.");
    }

    fn toggle_formula_view(&mut self, book: &GridBook, si: usize) {
        self.grid.showing_formulas = !self.grid.showing_formulas;
        let _ = (book, si);
    }
}

struct PainterText<'a> {
    painter: &'a egui::Painter,
    anchor: Align2,
    pos: Pos2,
    text: &'a str,
    font: egui::FontId,
    color: Color32,
    underline: bool,
}

impl<'a> PainterText<'a> {
    fn draw(&self, rect: Rect) {
        let clip = self.painter.clip_rect().intersect(rect.shrink(1.0));
        let p = self.painter.with_clip_rect(clip);
        p.text(self.pos, self.anchor, self.text, self.font.clone(), self.color);
        if self.underline {
            let w = (self.text.chars().count() as f32 * self.font.size * 0.52).min(rect.width() - 6.0);
            let x = match self.anchor {
                Align2::RIGHT_CENTER => self.pos.x - w,
                Align2::CENTER_CENTER => self.pos.x - w / 2.0,
                _ => self.pos.x,
            };
            let y = self.pos.y + self.font.size * 0.52;
            p.line_segment([Pos2::new(x, y), Pos2::new(x + w, y)], Stroke::new(1.0, self.color));
        }
    }
}

fn truncate(s: &str, n: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    if chars.len() <= n {
        s.to_string()
    } else {
        format!("{}…", chars[..n].iter().collect::<String>())
    }
}
