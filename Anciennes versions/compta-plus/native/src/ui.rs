//! Visual language for Compta Plus: pastel aurora, liquid glass, soft ink.

use crate::util::{fmt_money, Cents};
use eframe::egui;
use egui::{Color32, FontData, FontDefinitions, FontFamily, FontId, Response, RichText, Stroke, Ui};

pub const BG: Color32 = Color32::from_rgb(244, 245, 253);
// Translucent palette entries are premultiplied because egui 0.31 only exposes
// the const constructor in premultiplied form. Their unmultiplied colours are
// white except LINE / LINE_SOFT / the selection tint.
pub const CARD: Color32 = Color32::from_rgba_premultiplied(238, 238, 238, 238);
/// Frosted surface used by cards: the aurora shows through, text stays crisp.
pub const GLASS: Color32 = Color32::from_rgba_premultiplied(140, 140, 140, 140);
pub const GLASS_BAR: Color32 = Color32::from_rgb(242, 246, 252);
pub const GLASS_NAV: Color32 = Color32::from_rgba_premultiplied(105, 105, 105, 105);
pub const RIM: Color32 = Color32::from_rgba_premultiplied(215, 215, 215, 215);
/// Thin cool border that keeps glass panels readable on a pale aurora.
pub const EDGE: Color32 = Color32::from_rgba_premultiplied(29, 31, 45, 58);
pub const INK: Color32 = Color32::from_rgb(19, 32, 54);
pub const MUTED: Color32 = Color32::from_rgb(107, 113, 140);
pub const FAINT: Color32 = Color32::from_rgb(154, 159, 182);
pub const LINE: Color32 = Color32::from_rgba_premultiplied(25, 27, 39, 52);
pub const LINE_SOFT: Color32 = Color32::from_rgba_premultiplied(14, 15, 21, 28);
pub const NAVY: Color32 = Color32::from_rgb(42, 46, 72);
pub const ACCENT: Color32 = Color32::from_rgb(112, 92, 236);
pub const ACCENT_DARK: Color32 = Color32::from_rgb(79, 62, 190);
pub const ACCENT_SOFT: Color32 = Color32::from_rgb(237, 233, 255);
pub const LAVENDER: Color32 = Color32::from_rgb(169, 155, 255);
pub const MINT: Color32 = Color32::from_rgb(126, 226, 205);
pub const PEACH: Color32 = Color32::from_rgb(255, 193, 174);
pub const SKY: Color32 = Color32::from_rgb(160, 204, 255);
pub const GOLD: Color32 = Color32::from_rgb(186, 135, 60);
pub const GOLD_SOFT: Color32 = Color32::from_rgb(255, 246, 229);
pub const RED: Color32 = Color32::from_rgb(190, 74, 100);
pub const RED_SOFT: Color32 = Color32::from_rgb(253, 235, 240);
pub const GREEN: Color32 = Color32::from_rgb(47, 140, 116);
pub const GREEN_SOFT: Color32 = Color32::from_rgb(230, 250, 243);
pub const BLUE_SOFT: Color32 = Color32::from_rgb(234, 243, 255);

pub fn setup(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    for path in [
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/SegoeUI.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ] {
        if let Ok(bytes) = crate::platform_fs::read(path) {
            fonts
                .font_data
                .insert("ui".to_owned(), std::sync::Arc::new(FontData::from_owned(bytes)));
            fonts
                .families
                .entry(FontFamily::Proportional)
                .or_default()
                .insert(0, "ui".to_owned());
            break;
        }
    }
    ctx.set_fonts(fonts);
    let mut style = (*ctx.style()).clone();
    style.text_styles = [
        (egui::TextStyle::Small, FontId::proportional(11.0)),
        (egui::TextStyle::Body, FontId::proportional(13.5)),
        (egui::TextStyle::Button, FontId::proportional(13.0)),
        (egui::TextStyle::Heading, FontId::proportional(21.0)),
        (egui::TextStyle::Monospace, FontId::monospace(12.0)),
    ]
    .into();
    let mut v = egui::Visuals::light();
    v.panel_fill = BG;
    v.window_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 244);
    v.extreme_bg_color = Color32::from_rgba_unmultiplied(255, 255, 255, 205);
    v.faint_bg_color = Color32::from_rgba_unmultiplied(240, 238, 255, 120);
    v.override_text_color = Some(INK);
    v.selection.bg_fill = Color32::from_rgba_unmultiplied(169, 155, 255, 110);
    v.selection.stroke = Stroke::new(1.0, ACCENT);
    v.hyperlink_color = ACCENT_DARK;
    v.window_corner_radius = egui::CornerRadius::same(18);
    v.menu_corner_radius = egui::CornerRadius::same(12);
    v.window_shadow = egui::epaint::Shadow {
        offset: [0, 14],
        blur: 40,
        spread: 0,
        color: Color32::from_rgba_unmultiplied(72, 74, 140, 40),
    };
    v.popup_shadow = egui::epaint::Shadow {
        offset: [0, 8],
        blur: 26,
        spread: 0,
        color: Color32::from_rgba_unmultiplied(72, 74, 140, 34),
    };
    for w in [
        &mut v.widgets.noninteractive,
        &mut v.widgets.inactive,
        &mut v.widgets.hovered,
        &mut v.widgets.active,
        &mut v.widgets.open,
    ] {
        w.corner_radius = egui::CornerRadius::same(10);
    }
    v.widgets.noninteractive.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 110);
    v.widgets.noninteractive.bg_stroke = Stroke::new(1.0, LINE);
    v.widgets.noninteractive.fg_stroke = Stroke::new(1.0, MUTED);
    v.widgets.inactive.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 172);
    v.widgets.inactive.weak_bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 172);
    v.widgets.inactive.bg_stroke = Stroke::new(1.0, LINE);
    v.widgets.inactive.fg_stroke = Stroke::new(1.0, INK);
    v.widgets.hovered.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 230);
    v.widgets.hovered.weak_bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 230);
    v.widgets.hovered.bg_stroke = Stroke::new(1.0, Color32::from_rgba_unmultiplied(112, 92, 236, 90));
    v.widgets.hovered.fg_stroke = Stroke::new(1.2, ACCENT_DARK);
    v.widgets.active.bg_fill = ACCENT_SOFT;
    v.widgets.active.weak_bg_fill = ACCENT_SOFT;
    v.widgets.active.bg_stroke = Stroke::new(1.0, ACCENT);
    v.widgets.active.fg_stroke = Stroke::new(1.2, ACCENT_DARK);
    style.visuals = v;
    style.spacing.item_spacing = egui::vec2(9.0, 8.0);
    style.spacing.button_padding = egui::vec2(12.0, 6.5);
    style.spacing.menu_margin = egui::Margin::same(9);
    style.spacing.scroll.bar_width = 8.0;
    ctx.set_style(style);
}

/// A very soft pastel halo, drawn as one radial-gradient mesh so the edge melts
/// into the background without rings or banding.
pub fn soft_blob(painter: &egui::Painter, center: egui::Pos2, radius: f32, color: Color32, peak: f32) {
    if radius <= 1.0 || peak <= 0.0 {
        return;
    }
    let (r, g, b) = (color.r(), color.g(), color.b());
    let stop = |a: f32| {
        Color32::from_rgba_unmultiplied(r, g, b, a.round().clamp(0.0, 255.0) as u8)
    };
    let n: usize = 48;
    let mut mesh = egui::Mesh::default();
    mesh.colored_vertex(center, stop(peak));
    for i in 0..=n {
        let a = i as f32 / n as f32 * std::f32::consts::TAU;
        let dir = egui::vec2(a.cos(), a.sin());
        mesh.colored_vertex(center + dir * (radius * 0.52), stop(peak * 0.6));
    }
    let outer_base = (n + 2) as u32;
    for i in 0..=n {
        let a = i as f32 / n as f32 * std::f32::consts::TAU;
        let dir = egui::vec2(a.cos(), a.sin());
        mesh.colored_vertex(center + dir * radius, stop(0.0));
    }
    for i in 1..=n {
        mesh.add_triangle(0, i as u32, (i + 1) as u32);
    }
    for i in 1..=n {
        let (mi, mj) = (i as u32, (i + 1) as u32);
        let (oi, oj) = (outer_base + i as u32 - 1, outer_base + i as u32);
        mesh.add_triangle(mi, oi, oj);
        mesh.add_triangle(mi, oj, mj);
    }
    painter.add(egui::Shape::mesh(mesh));
}

/// Paint the app-wide aurora backdrop on the background layer. Panels remain
/// translucent so this glow shows through them.
pub fn paint_backdrop(ctx: &egui::Context) {
    let rect = ctx.screen_rect();
    if rect.width() < 2.0 || rect.height() < 2.0 {
        return;
    }
    let painter = ctx.layer_painter(egui::LayerId::background());

    // Bilinear corner gradient on a fine grid (one quad would show its diagonal).
    type Rgb = (f32, f32, f32);
    let tl: Rgb = (236.0, 228.0, 255.0);
    let tr: Rgb = (216.0, 236.0, 255.0);
    let bl: Rgb = (255.0, 226.0, 238.0);
    let br: Rgb = (216.0, 248.0, 238.0);
    let lerp = |a: Rgb, b: Rgb, t: f32| {
        (
            a.0 + (b.0 - a.0) * t,
            a.1 + (b.1 - a.1) * t,
            a.2 + (b.2 - a.2) * t,
        )
    };
    let (nx, ny) = (16usize, 10usize);
    let mut mesh = egui::Mesh::default();
    for j in 0..=ny {
        let v = j as f32 / ny as f32;
        for i in 0..=nx {
            let u = i as f32 / nx as f32;
            let c = lerp(lerp(tl, tr, u), lerp(bl, br, u), v);
            let pos = egui::pos2(
                rect.left() + rect.width() * u,
                rect.top() + rect.height() * v,
            );
            mesh.colored_vertex(pos, Color32::from_rgb(c.0 as u8, c.1 as u8, c.2 as u8));
        }
    }
    let row = (nx + 1) as u32;
    for j in 0..ny as u32 {
        for i in 0..nx as u32 {
            let a = j * row + i;
            let b = a + 1;
            let c = a + row;
            let d = c + 1;
            mesh.add_triangle(a, b, d);
            mesh.add_triangle(a, d, c);
        }
    }
    painter.add(egui::Shape::mesh(mesh));

    let w = rect.width();
    let h = rect.height();
    let base = w.min(h);
    soft_blob(&painter, rect.min + egui::vec2(w * 0.78, -h * 0.06), base * 0.74, LAVENDER, 80.0);
    soft_blob(&painter, rect.min + egui::vec2(w * 1.04, h * 0.44), base * 0.64, MINT, 70.0);
    soft_blob(&painter, rect.min + egui::vec2(w * 0.28, h * 0.10), base * 0.50, SKY, 58.0);
    soft_blob(&painter, rect.min + egui::vec2(-w * 0.05, h * 0.92), base * 0.66, PEACH, 64.0);
    soft_blob(&painter, rect.min + egui::vec2(w * 0.92, h * 1.04), base * 0.48, Color32::from_rgb(247, 160, 200), 44.0);
}

pub fn h1(ui: &mut Ui, text: &str) -> Response {
    ui.label(RichText::new(text).size(23.0).strong().color(INK))
}
pub fn h2(ui: &mut Ui, text: &str) -> Response {
    ui.label(RichText::new(text).size(16.0).strong().color(INK))
}
pub fn h3(ui: &mut Ui, text: &str) -> Response {
    ui.label(RichText::new(text).size(13.5).strong().color(INK))
}
pub fn small(ui: &mut Ui, text: &str) -> Response {
    ui.label(RichText::new(text).size(11.0).color(MUTED))
}
pub fn muted(ui: &mut Ui, text: &str) -> Response {
    ui.label(RichText::new(text).size(12.5).color(MUTED))
}
pub fn money_text(c: Cents, strong: bool) -> RichText {
    let t = RichText::new(fmt_money(c)).size(if strong { 15.0 } else { 12.5 }).color(INK);
    if strong {
        t.strong()
    } else {
        t
    }
}
pub fn signed(c: Cents) -> RichText {
    let col = if c < 0 { RED } else if c > 0 { INK } else { MUTED };
    RichText::new(fmt_money(c)).size(12.5).color(col)
}

/// Fixed-width table cell, left-aligned, that truncates instead of growing:
/// a long account label must never push the columns that follow it sideways.
pub fn cell(ui: &mut Ui, width: f32, height: f32, text: RichText) -> Response {
    ui.allocate_ui_with_layout(
        egui::vec2(width, height),
        egui::Layout::left_to_right(egui::Align::Center),
        |ui| {
            // `allocate_ui_with_layout` only reserves the space actually used,
            // so pin the cell to its full width or short values would drag the
            // following columns left.
            ui.set_min_size(egui::vec2(width, height));
            ui.add(egui::Label::new(text).truncate())
        },
    )
    .inner
}

/// Fixed-width table cell aligned on the right, the accounting convention for
/// money: every amount ends on the same edge, under a right-aligned header.
pub fn cell_right(ui: &mut Ui, width: f32, height: f32, text: RichText) -> Response {
    ui.allocate_ui_with_layout(
        egui::vec2(width, height),
        egui::Layout::right_to_left(egui::Align::Center),
        |ui| {
            ui.set_min_size(egui::vec2(width, height));
            ui.add(egui::Label::new(text).truncate())
        },
    )
    .inner
}

/// Money cell: flush right in tabular (monospace) figures, so units, comma and
/// cents line up from row to row instead of floating in the middle of the cell.
pub fn money_cell(ui: &mut Ui, width: f32, height: f32, text: RichText) -> Response {
    cell_right(ui, width, height, text.monospace())
}

pub fn card<R>(ui: &mut Ui, id: &str, add: impl FnOnce(&mut Ui) -> R) -> R {
    let frame = egui::Frame::new()
        .fill(GLASS)
        .stroke(Stroke::new(1.0, EDGE))
        .corner_radius(egui::CornerRadius::same(16))
        .inner_margin(egui::Margin::symmetric(17, 15))
        .shadow(egui::epaint::Shadow {
            offset: [0, 10],
            blur: 30,
            spread: 0,
            color: Color32::from_rgba_unmultiplied(74, 76, 145, 34),
        });
    let r = frame.show(ui, add);
    let rect = r.response.rect;
    // Specular sheen along the top edge: the "glass" highlight.
    let sheen_w = (rect.width() - 36.0).max(0.0);
    let sheen = egui::Rect::from_min_size(rect.min + egui::vec2(18.0, 1.0), egui::vec2(sheen_w, 1.0));
    ui.painter()
        .rect_filled(sheen, egui::CornerRadius::same(1), Color32::from_rgba_unmultiplied(255, 255, 255, 210));
    ui.ctx().memory_mut(|m| m.data.insert_temp(egui::Id::new(("card", id)), r.response.rect));
    r.inner
}

pub fn card_plain(ui: &mut Ui, add: impl FnOnce(&mut Ui)) {
    egui::Frame::new()
        .fill(GLASS)
        .stroke(Stroke::new(1.0, EDGE))
        .corner_radius(egui::CornerRadius::same(16))
        .inner_margin(egui::Margin::symmetric(17, 15))
        .shadow(egui::epaint::Shadow {
            offset: [0, 10],
            blur: 30,
            spread: 0,
            color: Color32::from_rgba_unmultiplied(74, 76, 145, 34),
        })
        .show(ui, add);
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Tone {
    #[default]
    Neutral,
    Accent,
    Green,
    Red,
    Gold,
    Blue,
}

pub fn badge(ui: &mut Ui, text: &str, tone: Tone) -> Response {
    let (fg, bg, border) = match tone {
        Tone::Neutral => (MUTED, Color32::from_rgba_unmultiplied(255, 255, 255, 150), LINE),
        Tone::Accent => (ACCENT_DARK, Color32::from_rgba_unmultiplied(237, 233, 255, 235), Color32::from_rgba_unmultiplied(112, 92, 236, 90)),
        Tone::Green => (GREEN, Color32::from_rgba_unmultiplied(230, 250, 243, 235), Color32::from_rgba_unmultiplied(47, 140, 116, 80)),
        Tone::Red => (RED, Color32::from_rgba_unmultiplied(253, 235, 240, 235), Color32::from_rgba_unmultiplied(190, 74, 100, 80)),
        Tone::Gold => (Color32::from_rgb(146, 99, 34), Color32::from_rgba_unmultiplied(255, 246, 229, 235), Color32::from_rgba_unmultiplied(186, 135, 60, 80)),
        Tone::Blue => (Color32::from_rgb(56, 98, 168), Color32::from_rgba_unmultiplied(234, 243, 255, 235), Color32::from_rgba_unmultiplied(76, 127, 209, 80)),
    };
    let galley = ui.painter().layout_no_wrap(
        text.to_string(),
        FontId::proportional(10.6),
        fg,
    );
    let size = egui::vec2(galley.size().x + 16.0, 20.0);
    let (rect, resp) = ui.allocate_exact_size(size, egui::Sense::hover());
    ui.painter().rect(
        rect,
        egui::CornerRadius::same(10),
        bg,
        Stroke::new(1.0, border),
        egui::StrokeKind::Inside,
    );
    ui.painter().text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        text,
        FontId::proportional(10.6),
        fg,
    );
    resp
}

pub fn status_badge(ui: &mut Ui, status: &str) -> Response {
    let s = status.to_lowercase();
    let tone = if s.contains("valid") || s.contains("clôtur") || s.contains("classée") || s.contains("payé") {
        Tone::Green
    } else if s.contains("brouillon") || s.contains("à classer") || s.contains("à faire") || s.contains("incomplet") {
        Tone::Gold
    } else if s.contains("rejet") || s.contains("conflit") || s.contains("écart") || s.contains("manqu") {
        Tone::Red
    } else if s.contains("import") || s.contains("simulation") {
        Tone::Blue
    } else {
        Tone::Neutral
    };
    badge(ui, status, tone)
}

pub fn primary_button(ui: &mut Ui, text: &str) -> Response {
    let btn = egui::Button::new(RichText::new(text).size(12.8).color(Color32::WHITE).strong())
        .fill(ACCENT)
        .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 110)))
        .corner_radius(egui::CornerRadius::same(10))
        .min_size(egui::vec2(0.0, 32.0));
    ui.add(btn)
}

pub fn primary_button_enabled(ui: &mut Ui, enabled: bool, text: &str, hint: &str) -> Response {
    if enabled {
        primary_button(ui, text)
    } else {
        ui.add_enabled(
            false,
            egui::Button::new(RichText::new(text).size(12.8).color(Color32::WHITE))
                .fill(Color32::from_rgb(186, 184, 208))
                .corner_radius(egui::CornerRadius::same(10))
                .min_size(egui::vec2(0.0, 32.0)),
        )
        .on_disabled_hover_text(hint)
    }
}

pub fn ghost_button(ui: &mut Ui, text: &str) -> Response {
    let btn = egui::Button::new(RichText::new(text).size(12.6).color(INK))
        .fill(GLASS)
        .stroke(Stroke::new(1.0, Color32::from_rgba_unmultiplied(124, 134, 190, 66)))
        .corner_radius(egui::CornerRadius::same(10))
        .min_size(egui::vec2(0.0, 31.0));
    ui.add(btn)
}

pub fn text_button(ui: &mut Ui, text: &str) -> Response {
    ui.add(
        egui::Button::new(RichText::new(text).size(12.2).color(ACCENT_DARK))
            .frame(false),
    )
}

pub fn divider(ui: &mut Ui) {
    ui.add_space(6.0);
    let rect = ui.available_rect_before_wrap();
    ui.painter()
        .hline(rect.x_range(), rect.top(), Stroke::new(1.0, LINE_SOFT));
    ui.add_space(7.0);
}

pub fn page_header(ui: &mut Ui, title: &str, subtitle: &str, actions: impl FnOnce(&mut Ui)) {
    ui.horizontal(|ui| {
        ui.vertical(|ui| {
            h1(ui, title);
            ui.add_space(2.0);
            muted(ui, subtitle);
        });
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), actions);
    });
    ui.add_space(12.0);
}

pub fn kpi(ui: &mut Ui, label: &str, value: &str, sub: &str, tone: Tone) {
    let accent = match tone {
        Tone::Accent => ACCENT,
        Tone::Green => GREEN,
        Tone::Red => RED,
        Tone::Gold => GOLD,
        Tone::Blue => Color32::from_rgb(76, 127, 209),
        Tone::Neutral => MUTED,
    };
    card(ui, label, |ui| {
        ui.set_min_height(84.0);
        ui.horizontal(|ui| {
            small(ui, label);
            ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                let (rect, _) = ui.allocate_exact_size(egui::vec2(6.0, 6.0), egui::Sense::hover());
                ui.painter().circle_filled(rect.center(), 3.0, accent);
            });
        });
        ui.add_space(6.0);
        ui.label(RichText::new(value).size(22.0).strong().color(INK));
        ui.add_space(2.0);
        ui.label(RichText::new(sub).size(10.5).color(MUTED));
    });
}

pub fn empty_state(ui: &mut Ui, title: &str, detail: &str, action: impl FnOnce(&mut Ui)) {
    ui.vertical_centered(|ui| {
        ui.add_space(18.0);
        let (rect, _) = ui.allocate_exact_size(egui::vec2(40.0, 40.0), egui::Sense::hover());
        ui.painter().circle_stroke(rect.center(), 18.0, Stroke::new(1.2, LINE));
        ui.painter().line_segment(
            [rect.center() + egui::vec2(-7.0, 0.0), rect.center() + egui::vec2(7.0, 0.0)],
            Stroke::new(1.2, FAINT),
        );
        ui.add_space(9.0);
        ui.label(RichText::new(title).size(14.0).strong().color(INK));
        ui.label(RichText::new(detail).size(11.5).color(MUTED));
        ui.add_space(8.0);
        action(ui);
        ui.add_space(16.0);
    });
}

pub fn draw_logo(ui: &mut Ui, size: f32) {
    let (rect, _) = ui.allocate_exact_size(egui::vec2(size, size), egui::Sense::hover());
    let p = ui.painter();
    p.rect_filled(rect, egui::CornerRadius::same((size * 0.26) as u8), Color32::from_rgb(170, 201, 255));
    p.text(rect.center(), egui::Align2::CENTER_CENTER, "C+",
        FontId::proportional(size * 0.44), Color32::from_rgb(19, 32, 54));
}

pub fn nav_icon(ui: &mut Ui, kind: crate::app::Screen, active: bool) {
    let (rect, _) = ui.allocate_exact_size(egui::vec2(20.0, 20.0), egui::Sense::hover());
    let p = ui.painter();
    let c = if active { ACCENT } else { MUTED };
    let s = Stroke::new(1.45, c);
    let center = rect.center();
    let r = 7.0;
    match kind {
        crate::app::Screen::Accueil => {
            p.line_segment([egui::pos2(center.x - r, center.y), egui::pos2(center.x, center.y - 6.5)], s);
            p.line_segment([egui::pos2(center.x, center.y - 6.5), egui::pos2(center.x + r, center.y)], s);
            p.rect_stroke(
                egui::Rect::from_min_max(
                    egui::pos2(center.x - 5.2, center.y - 0.5),
                    egui::pos2(center.x + 5.2, center.y + 6.2),
                ),
                egui::CornerRadius::same(1),
                s,
                egui::StrokeKind::Inside,
            );
        }
        crate::app::Screen::Saisie => {
            p.line_segment([egui::pos2(center.x - 6.0, center.y + 5.0), egui::pos2(center.x + 3.5, center.y - 5.0)], s);
            p.line_segment([egui::pos2(center.x + 2.0, center.y - 6.5), egui::pos2(center.x + 5.5, center.y - 3.0)], s);
            p.line_segment([egui::pos2(center.x - 6.5, center.y + 5.5), egui::pos2(center.x - 3.5, center.y + 6.0)], s);
        }
        crate::app::Screen::SaisieKm => {
            p.rect_stroke(
                egui::Rect::from_center_size(center + egui::vec2(0.0, 1.0), egui::vec2(14.0, 9.0)),
                egui::CornerRadius::same(2),
                s,
                egui::StrokeKind::Inside,
            );
            for dx in [-4.5, -1.5, 1.5, 4.5] {
                p.line_segment(
                    [egui::pos2(center.x + dx, center.y - 2.0), egui::pos2(center.x + dx, center.y + 0.5)],
                    s,
                );
            }
            p.line_segment(
                [egui::pos2(center.x - 4.5, center.y + 4.5), egui::pos2(center.x + 4.5, center.y + 4.5)],
                s,
            );
        }
        crate::app::Screen::Pieces => {
            p.rect_stroke(
                egui::Rect::from_center_size(center, egui::vec2(9.0, 12.0)),
                egui::CornerRadius::same(1),
                s,
                egui::StrokeKind::Inside,
            );
            p.line_segment([egui::pos2(center.x - 2.5, center.y - 3.0), egui::pos2(center.x + 3.0, center.y - 3.0)], s);
            p.line_segment([egui::pos2(center.x - 2.5, center.y + 1.0), egui::pos2(center.x + 2.0, center.y + 1.0)], s);
        }
        crate::app::Screen::Tiers => {
            p.circle_stroke(egui::pos2(center.x - 3.0, center.y - 3.5), 2.6, s);
            p.circle_stroke(egui::pos2(center.x + 4.0, center.y - 2.5), 2.2, s);
            p.line_segment([egui::pos2(center.x - 7.0, center.y + 6.0), egui::pos2(center.x - 7.0, center.y + 3.0)], s);
            p.line_segment([egui::pos2(center.x - 7.0, center.y + 3.0), egui::pos2(center.x + 1.0, center.y + 3.0)], s);
            p.line_segment([egui::pos2(center.x + 1.0, center.y + 3.0), egui::pos2(center.x + 1.0, center.y + 6.0)], s);
            p.line_segment([egui::pos2(center.x + 3.0, center.y + 2.0), egui::pos2(center.x + 7.0, center.y + 2.0)], s);
        }
        crate::app::Screen::Banque => {
            p.line_segment([egui::pos2(center.x - 7.0, center.y - 1.0), egui::pos2(center.x, center.y - 6.0)], s);
            p.line_segment([egui::pos2(center.x, center.y - 6.0), egui::pos2(center.x + 7.0, center.y - 1.0)], s);
            p.line_segment([egui::pos2(center.x - 7.0, center.y + 6.0), egui::pos2(center.x + 7.0, center.y + 6.0)], s);
            for dx in [-4.5, 0.0, 4.5] {
                p.line_segment([egui::pos2(center.x + dx, center.y + 1.0), egui::pos2(center.x + dx, center.y + 4.0)], s);
            }
        }
        crate::app::Screen::Tva => {
            p.circle_stroke(egui::pos2(center.x - 3.5, center.y - 3.5), 2.2, s);
            p.circle_stroke(egui::pos2(center.x + 3.5, center.y + 3.5), 2.2, s);
            p.line_segment([egui::pos2(center.x - 6.0, center.y + 6.0), egui::pos2(center.x + 6.0, center.y - 6.0)], s);
        }
        crate::app::Screen::Etats => {
            p.line_segment([egui::pos2(center.x - 6.0, center.y + 6.0), egui::pos2(center.x - 6.0, center.y - 2.0)], Stroke::new(2.0, c));
            p.line_segment([egui::pos2(center.x, center.y + 6.0), egui::pos2(center.x, center.y - 6.0)], Stroke::new(2.0, c));
            p.line_segment([egui::pos2(center.x + 6.0, center.y + 6.0), egui::pos2(center.x + 6.0, center.y - 4.0)], Stroke::new(2.0, c));
        }
        crate::app::Screen::Cloture => {
            p.rect_stroke(
                egui::Rect::from_center_size(center + egui::vec2(0.0, 2.0), egui::vec2(10.0, 8.0)),
                egui::CornerRadius::same(1),
                s,
                egui::StrokeKind::Inside,
            );
            p.circle_stroke(center + egui::vec2(0.0, -2.5), 3.0, s);
            p.line_segment([egui::pos2(center.x, center.y + 1.0), egui::pos2(center.x, center.y + 3.5)], s);
        }
        crate::app::Screen::Reglages => {
            p.circle_stroke(center, 3.2, s);
            p.circle_stroke(center, 7.2, s);
            for i in 0..8 {
                let a = i as f32 * std::f32::consts::PI / 4.0;
                p.line_segment(
                    [
                        center + egui::vec2(a.cos() * 6.0, a.sin() * 6.0),
                        center + egui::vec2(a.cos() * 8.0, a.sin() * 8.0),
                    ],
                    s,
                );
            }
        }
    }
}

pub fn sparkline(ui: &mut Ui, values: &[Cents], height: f32) {
    let width = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(egui::vec2(width, height), egui::Sense::hover());
    let p = ui.painter();
    if values.len() < 2 {
        return;
    }
    let min = *values.iter().min().unwrap_or(&0) as f32;
    let max = *values.iter().max().unwrap_or(&1) as f32;
    let flat = (max - min).abs() < 1.0;
    let span = (max - min).max(1.0);
    let pts: Vec<egui::Pos2> = values
        .iter()
        .enumerate()
        .map(|(i, v)| {
            let y = if flat {
                rect.center().y
            } else {
                rect.bottom() - 6.0 - ((*v as f32 - min) / span) * (rect.height() - 16.0)
            };
            egui::pos2(rect.left() + i as f32 * rect.width() / (values.len() - 1) as f32, y)
        })
        .collect();
    if !flat {
        let fill = egui::Color32::from_rgba_unmultiplied(112, 92, 236, 34);
        let mut poly = pts.clone();
        poly.push(egui::pos2(rect.right(), rect.bottom()));
        poly.push(egui::pos2(rect.left(), rect.bottom()));
        p.add(egui::Shape::convex_polygon(poly, fill, Stroke::NONE));
    }
    p.add(egui::Shape::line(pts, Stroke::new(1.8, ACCENT)));
}

pub fn key_value(ui: &mut Ui, key: &str, value: &str) {
    ui.horizontal(|ui| {
        ui.label(RichText::new(key).size(11.0).color(MUTED));
        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
            ui.label(RichText::new(value).size(11.5).color(INK));
        });
    });
}

pub fn text_field(ui: &mut Ui, value: &mut String, hint: &str) -> Response {
    ui.add(
        egui::TextEdit::singleline(value)
            .hint_text(RichText::new(hint).size(12.0).color(FAINT))
            .desired_width(f32::INFINITY)
            .margin(egui::Margin::symmetric(8, 6)),
    )
}

pub fn search_field(ui: &mut Ui, value: &mut String, hint: &str) {
    ui.horizontal(|ui| {
        ui.label(RichText::new("⌕").size(17.0).color(MUTED));
        ui.add(
            egui::TextEdit::singleline(value)
                .hint_text(RichText::new(hint).size(12.0).color(FAINT))
                .desired_width(f32::INFINITY)
                .frame(false),
        );
    });
}

pub fn section_label(ui: &mut Ui, text: &str) {
    ui.label(RichText::new(text.to_uppercase()).size(9.5).color(MUTED).strong());
}

pub fn progress(ui: &mut Ui, ratio: f32) {
    let width = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(egui::vec2(width, 5.0), egui::Sense::hover());
    ui.painter().rect_filled(rect, egui::CornerRadius::same(3), Color32::from_rgba_unmultiplied(124, 134, 190, 36));
    let mut filled = rect;
    filled.set_width(rect.width() * ratio.clamp(0.0, 1.0));
    ui.painter().rect_filled(filled, egui::CornerRadius::same(3), ACCENT);
}
