//! Liquid-glass design system on a pastel gradient: frosted cards with a
//! bright rim, a soft coloured shadow and a translucent white body.

use eframe::egui::{
    self, Align2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Margin,
    Rect, Shadow, Stroke, StrokeKind, Style, TextStyle, Ui, UiBuilder, Vec2,
};
use eframe::egui::epaint::{Mesh, RectShape};
use std::sync::Arc;

use crate::model::Tone;

pub const fn rgb(hex: u32) -> Color32 {
    Color32::from_rgb(
        ((hex >> 16) & 0xFF) as u8,
        ((hex >> 8) & 0xFF) as u8,
        (hex & 0xFF) as u8,
    )
}

/// A translucent colour premultiplied in gamma space. egui's own
/// `from_rgba_unmultiplied` premultiplies in linear space, which blows pale
/// whites out to solid white on a gamma-space framebuffer; this keeps a 35 %
/// white veil at 35 %.
pub fn rgba(r: u8, g: u8, b: u8, a: u8) -> Color32 {
    let a32 = a as u32;
    Color32::from_rgba_premultiplied(
        ((r as u32 * a32) / 255) as u8,
        ((g as u32 * a32) / 255) as u8,
        ((b as u32 * a32) / 255) as u8,
        a,
    )
}

// Gestion Plus palette (sibling project app/ui.py), cross-checked with the
// stylesheet shipped by the Projet Plus setup (--pp-* tokens).
pub fn ink() -> Color32 {
    rgb(0x1D2B3A)
}
pub fn ink_soft() -> Color32 {
    rgb(0x294563)
}
pub fn muted() -> Color32 {
    rgb(0x6F7F91)
}
pub fn faint() -> Color32 {
    rgb(0x93A1B1)
}
pub fn primary() -> Color32 {
    // Gestion Plus orange: the accent used for primary actions and active tabs.
    rgb(0xF5821F)
}
pub fn primary_dark() -> Color32 {
    rgb(0x14263D)
}
pub fn primary_soft() -> Color32 {
    rgb(0xFFF1E2)
}
pub fn orange_dark() -> Color32 {
    rgb(0xC2620D)
}
pub fn topbar_chip() -> Color32 {
    // Translucent chip on the frosted top bar.
    rgba(255, 255, 255, 110)
}
pub fn topbar_text() -> Color32 {
    ink()
}
pub fn topbar_muted() -> Color32 {
    muted()
}
pub fn peach() -> Color32 {
    rgb(0xF5821F)
}
pub fn peach_soft() -> Color32 {
    rgb(0xFFF1E2)
}
pub fn mint() -> Color32 {
    rgb(0x1B9A68)
}
pub fn mint_soft() -> Color32 {
    rgb(0xE7F7F0)
}
pub fn sky() -> Color32 {
    rgb(0x2F6FED)
}
pub fn sky_soft() -> Color32 {
    rgb(0xEAF1FF)
}
pub fn rose() -> Color32 {
    rgb(0xD64545)
}
pub fn rose_soft() -> Color32 {
    rgb(0xFDECEC)
}
pub fn amber() -> Color32 {
    rgb(0xE9A400)
}
pub fn amber_soft() -> Color32 {
    rgb(0xFFF3DA)
}
pub fn violet() -> Color32 {
    rgb(0x6C5CE7)
}
pub fn violet_soft() -> Color32 {
    rgb(0xF0EDFF)
}
pub fn border() -> Color32 {
    rgb(0xDCE3EB)
}
pub fn border_soft() -> Color32 {
    rgb(0xE8EDF3)
}
pub fn glass(a: u8) -> Color32 {
    rgba(255, 255, 255, a)
}
pub fn shadow_color() -> Color32 {
    rgba(96, 84, 150, 30)
}
/// The rim of a glass surface: bright white, slightly cool.
pub fn glass_rim() -> Color32 {
    rgba(255, 255, 255, 232)
}
/// A faint ink hairline so a white rim still separates two glass surfaces.
pub fn glass_edge() -> Color32 {
    rgba(108, 96, 160, 34)
}

pub fn tone_colors(tone: Tone) -> (Color32, Color32) {
    match tone {
        Tone::Neutral => (rgb(0x6F7F91), rgb(0xEDF2F7)),
        Tone::Green => (rgb(0x1B9A68), mint_soft()),
        Tone::Amber => (rgb(0x8A6400), amber_soft()),
        Tone::Red => (rgb(0xB93A3A), rose_soft()),
        Tone::Blue => (rgb(0x2F6FED), sky_soft()),
        Tone::Violet => (rgb(0x5A49D6), violet_soft()),
        Tone::Rose => (rgb(0xB8456E), rose_soft()),
        Tone::Peach => (rgb(0xB85E12), peach_soft()),
    }
}

pub fn install(ctx: &egui::Context) {
    install_fonts(ctx);
    let mut style = (*ctx.style()).clone();
    style.text_styles.insert(TextStyle::Small, FontId::proportional(11.0));
    style.text_styles.insert(TextStyle::Body, FontId::proportional(13.0));
    style.text_styles.insert(TextStyle::Button, FontId::proportional(12.5));
    style.text_styles.insert(TextStyle::Heading, FontId::proportional(23.0));
    style.text_styles.insert(TextStyle::Monospace, FontId::monospace(12.0));
    style.spacing.item_spacing = Vec2::new(8.0, 7.0);
    style.spacing.button_padding = Vec2::new(12.0, 7.0);
    style.spacing.indent = 18.0;
    style.spacing.scroll = egui::style::ScrollStyle::thin();

    let mut visuals = egui::Visuals::light();
    visuals.override_text_color = Some(ink());
    visuals.panel_fill = Color32::TRANSPARENT;
    visuals.window_fill = rgba(255, 255, 255, 216);
    visuals.window_stroke = Stroke::new(1.0, glass_rim());
    visuals.window_corner_radius = CornerRadius::same(16);
    visuals.window_shadow = Shadow {
        offset: [0, 16],
        blur: 40,
        spread: 2,
        color: rgba(88, 74, 140, 48),
    };
    visuals.popup_shadow = Shadow {
        offset: [0, 12],
        blur: 30,
        spread: 1,
        color: rgba(88, 74, 140, 42),
    };
    visuals.menu_corner_radius = CornerRadius::same(14);
    visuals.extreme_bg_color = rgb(0xF8FAFC);
    visuals.faint_bg_color = rgba(255, 255, 255, 156);
    visuals.selection.bg_fill = rgb(0xFBE0C6);
    visuals.selection.stroke = Stroke::new(1.0, peach());
    visuals.text_cursor.stroke = Stroke::new(1.6, primary());
    visuals.hyperlink_color = orange_dark();
    visuals.slider_trailing_fill = true;
    for w in [
        &mut visuals.widgets.noninteractive,
        &mut visuals.widgets.inactive,
        &mut visuals.widgets.hovered,
        &mut visuals.widgets.active,
        &mut visuals.widgets.open,
    ] {
        w.corner_radius = CornerRadius::same(9);
    }
    visuals.widgets.noninteractive.bg_fill = rgba(255, 255, 255, 120);
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, rgba(255, 255, 255, 170));
    visuals.widgets.inactive.bg_fill = rgba(255, 255, 255, 186);
    visuals.widgets.inactive.weak_bg_fill = rgba(255, 255, 255, 120);
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, rgba(255, 255, 255, 210));
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0, ink());
    visuals.widgets.hovered.bg_fill = rgba(255, 255, 255, 226);
    visuals.widgets.hovered.weak_bg_fill = primary_soft();
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.2, rgba(245, 130, 31, 180));
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0, ink());
    visuals.widgets.active.bg_fill = primary_soft();
    visuals.widgets.active.weak_bg_fill = primary_soft();
    visuals.widgets.active.bg_stroke = Stroke::new(1.2, primary());
    visuals.widgets.active.fg_stroke = Stroke::new(1.0, primary_dark());
    visuals.widgets.open.bg_fill = rgba(255, 255, 255, 208);
    visuals.widgets.open.bg_stroke = Stroke::new(1.0, glass_rim());
    style.visuals = visuals;
    ctx.set_style(style);

    let mut fonts = FontDefinitions::default();
    fonts.font_data.insert(
        "segoe".into(),
        Arc::new(FontData::from_owned(std::fs::read("C:/Windows/Fonts/segoeui.ttf").unwrap_or_default())),
    );
    if std::path::Path::new("C:/Windows/Fonts/segoeui.ttf").exists() {
        if let Some(list) = fonts.families.get_mut(&FontFamily::Proportional) {
            list.insert(0, "segoe".into());
        }
    } else {
        fonts.font_data.remove("segoe");
    }
    ctx.set_fonts(fonts);
}

fn install_fonts(_ctx: &egui::Context) {
    // Font installation is folded into install() so the same FontDefinitions
    // carries the Windows UI font and the fallback fonts.
}

// ---------------------------------------------------------------------------
// Background: a smooth pastel gradient with a few very soft colour pools.

fn mix_rgb(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    Color32::from_rgb(
        (a.r() as f32 + (b.r() as f32 - a.r() as f32) * t) as u8,
        (a.g() as f32 + (b.g() as f32 - a.g() as f32) * t) as u8,
        (a.b() as f32 + (b.b() as f32 - a.b() as f32) * t) as u8,
    )
}

/// One opaque pastel gradient: a soft four-corner base plus five wide colour
/// pools (rose, lavender, mint, sky, peach) mixed in vertex space. Building it
/// as a single mesh keeps the whole background smooth and fully opaque.
pub fn paint_background(painter: &egui::Painter, rect: Rect) {
    let tl = rgb(0xEFDDFF);
    let tr = rgb(0xD8E9FF);
    let bl = rgb(0xD8F6E7);
    let br = rgb(0xFFE1CD);

    // Centres are normalised so the pools scale with the window.
    let pools: [(f32, f32, f32, f32, Color32, f32); 5] = [
        (0.86, 0.08, 0.42, 0.40, rgb(0xFFC2DA), 0.52),
        (0.05, 0.56, 0.40, 0.46, rgb(0xCCB8FF), 0.46),
        (0.55, 1.02, 0.46, 0.32, rgb(0xBCEFD4), 0.40),
        (0.20, 0.00, 0.36, 0.26, rgb(0xBFDDFF), 0.46),
        (1.02, 0.80, 0.32, 0.36, rgb(0xFFD3AB), 0.40),
    ];

    const COLS: usize = 56;
    const ROWS: usize = 36;
    let mut mesh = Mesh::default();
    for iy in 0..=ROWS {
        for ix in 0..=COLS {
            let u = ix as f32 / COLS as f32;
            let v = iy as f32 / ROWS as f32;
            let top = mix_rgb(tl, tr, u);
            let bottom = mix_rgb(bl, br, u);
            let mut color = mix_rgb(top, bottom, v);
            for &(cu, cv, crx, cry, tint, strength) in pools.iter() {
                let dx = (u - cu) / crx;
                let dy = (v - cv) / cry;
                let d2 = dx * dx + dy * dy;
                let w = strength * (-1.7 * d2).exp();
                color = mix_rgb(color, tint, w.clamp(0.0, 0.62));
            }
            // A little extra light along the top edge.
            color = mix_rgb(color, rgb(0xFFFFFF), 0.16 * (1.0 - v).powi(2));
            mesh.colored_vertex(
                egui::pos2(rect.left() + rect.width() * u, rect.top() + rect.height() * v),
                color,
            );
        }
    }
    for iy in 0..ROWS {
        for ix in 0..COLS {
            let i = (iy * (COLS + 1) + ix) as u32;
            mesh.add_triangle(i, i + 1, i + (COLS as u32) + 2);
            mesh.add_triangle(i, i + (COLS as u32) + 2, i + (COLS as u32) + 1);
        }
    }
    painter.add(egui::Shape::mesh(mesh));
}

pub fn lerp_color(a: Color32, b: Color32, t: f32) -> Color32 {
    mix_rgb(a, b, t)
}

// ---------------------------------------------------------------------------
// Glass surfaces.

/// Fill height of the frosted body. The supplied `alpha` (120..=255) is kept as
/// a relative "density": larger cards stay more readable than inner chips.
fn glass_body_alpha(strength: u8, flat: bool) -> u8 {
    let s = strength as f32 / 255.0;
    if flat {
        ((0.26 + 0.18 * s) * 255.0) as u8
    } else {
        ((0.36 + 0.20 * s) * 255.0) as u8
    }
}

fn arc(center: egui::Pos2, r: f32, from: f32, to: f32, steps: usize) -> Vec<egui::Pos2> {    (0..=steps)
        .map(|i| {
            let t = from + (to - from) * i as f32 / steps as f32;
            center + Vec2::new(t.cos() * r, t.sin() * r)
        })
        .collect()
}

/// Build one glass surface: layered shadows, a translucent white body, a soft
/// top sheen and a bright rim that follows the rounded corners. The shapes are
/// inserted behind the frame content (see `GlassFrame::show`).
fn glass_surface_shapes(rect: Rect, radius: u8, strength: u8, flat: bool) -> Vec<egui::Shape> {
    let mut shapes: Vec<egui::Shape> = Vec::new();
    if rect.width() < 2.0 || rect.height() < 2.0 {
        return shapes;
    }
    let radius = radius as f32;
    let cr = CornerRadius::same(radius as u8);

    if !flat {
        let far = Shadow {
            offset: [0, 4],
            blur: 7,
            spread: 0,
            color: rgba(100, 85, 160, 14),
        };
        shapes.push(egui::Shape::from(far.as_shape(rect, cr)));
    }

    let body = glass_body_alpha(strength, flat);
    shapes.push(egui::Shape::Rect(RectShape::new(
        rect,
        cr,
        rgba(255, 255, 255, body),
        Stroke::NONE,
        StrokeKind::Inside,
    )));

    // Cool outer hairline, then the bright inner rim.
    shapes.push(egui::Shape::Rect(RectShape::new(
        rect,
        cr,
        Color32::TRANSPARENT,
        Stroke::new(0.8, glass_edge()),
        StrokeKind::Inside,
    )));
    shapes.push(egui::Shape::Rect(RectShape::new(
        rect.shrink(0.45),
        CornerRadius::same((radius - 0.45).max(0.0) as u8),
        Color32::TRANSPARENT,
        Stroke::new(1.0, if flat { rgba(255, 255, 255, 190) } else { glass_rim() }),
        StrokeKind::Inside,
    )));

    if !flat {
        // Specular rim: the top edge and its two corner arcs catch the light.
        let rim = Stroke::new(1.15, rgba(255, 255, 255, 242));
        let y = rect.top() + 1.15;
        shapes.push(egui::Shape::line_segment(
            [egui::pos2(rect.left() + radius, y), egui::pos2(rect.right() - radius, y)],
            rim,
        ));
        shapes.push(egui::Shape::line(
            arc(
                egui::pos2(rect.left() + radius, rect.top() + radius),
                radius - 0.5,
                std::f32::consts::PI,
                1.5 * std::f32::consts::PI,
                9,
            ),
            rim,
        ));
        shapes.push(egui::Shape::line(
            arc(
                egui::pos2(rect.right() - radius, rect.top() + radius),
                radius - 0.5,
                1.5 * std::f32::consts::PI,
                std::f32::consts::TAU,
                9,
            ),
            rim,
        ));
        // A cooler bottom rim gives the pane a little thickness.
        let low = Stroke::new(1.0, rgba(138, 122, 196, 38));
        shapes.push(egui::Shape::line_segment(
            [
                egui::pos2(rect.left() + radius, rect.bottom() - 1.0),
                egui::pos2(rect.right() - radius, rect.bottom() - 1.0),
            ],
            low,
        ));
        shapes.push(egui::Shape::line(
            arc(
                egui::pos2(rect.left() + radius, rect.bottom() - radius),
                radius - 0.6,
                0.5 * std::f32::consts::PI,
                std::f32::consts::PI,
                7,
            ),
            low,
        ));
        shapes.push(egui::Shape::line(
            arc(
                egui::pos2(rect.right() - radius, rect.bottom() - radius),
                radius - 0.6,
                0.0,
                0.5 * std::f32::consts::PI,
                7,
            ),
            low,
        ));
    }

    shapes
}

/// The soft white gloss over the top of a card. Kept as its own painter shape
/// (rather than inside the card's `Shape::Vec`) so the gradient stays smooth.
fn card_sheen_mesh(rect: Rect, radius: f32) -> Option<Mesh> {
    let top = rect.top() + 1.0;
    let bottom = rect.top() + (rect.height() * 0.62).min(rect.height());
    if bottom <= top + 2.0 {
        return None;
    }
    const ROWS: usize = 18;
    let mut mesh = Mesh::default();
    for i in 0..=ROWS {
        let v = i as f32 / ROWS as f32;
        let y = top + (bottom - top) * v;
        let mut inset = 1.0;
        if y < rect.top() + radius {
            let dy = rect.top() + radius - y;
            inset = radius - (radius * radius - dy * dy).max(0.0).sqrt() + 1.0;
        }
        let a = ((1.0 - v).powf(1.4) * 26.0) as u8;
        let color = rgba(255, 255, 255, a);
        mesh.colored_vertex(egui::pos2(rect.left() + inset, y), color);
        mesh.colored_vertex(egui::pos2(rect.right() - inset, y), color);
    }
    for i in 0..ROWS {
        let a = (i * 2) as u32;
        mesh.add_triangle(a, a + 1, a + 3);
        mesh.add_triangle(a, a + 3, a + 2);
    }
    Some(mesh)
}

/// The app's card type. It behaves like `egui::Frame` for layout, but paints
/// a liquid-glass surface behind the content instead of a flat fill.
#[derive(Clone, Copy, Debug)]
pub struct GlassFrame {
    inner: i8,
    radius: u8,
    strength: u8,
    flat: bool,
}

impl GlassFrame {
    pub fn inner_margin(mut self, inner: i8) -> Self {
        self.inner = inner;
        self
    }

    pub fn corner_radius(mut self, radius: u8) -> Self {
        self.radius = radius;
        self
    }

    /// Show the glass surface around `add`; identical shape to `Frame::show`.
    pub fn show<R>(self, ui: &mut Ui, add: impl FnOnce(&mut Ui) -> R) -> egui::InnerResponse<R> {
        let margin = self.inner as f32 + 1.0;
        let bounds = ui.available_rect_before_wrap();
        let max_content = Rect::from_min_max(
            egui::pos2(bounds.left() + margin, bounds.top() + margin),
            egui::pos2(
                (bounds.right() - margin).max(bounds.left() + margin),
                (bounds.bottom() - margin).max(bounds.top() + margin),
            ),
        );
        let shape_idx = ui.painter().add(egui::Shape::Noop);
        let sheen_idx = ui.painter().add(egui::Shape::Noop);
        let mut content_ui = ui.new_child(UiBuilder::new().max_rect(max_content));
        let ret = add(&mut content_ui);
        let content_rect = content_ui.min_rect();
        let widget_rect = Rect::from_min_max(
            egui::pos2(content_rect.left() - margin, content_rect.top() - margin),
            egui::pos2(content_rect.right() + margin, content_rect.bottom() + margin),
        );
        let shapes = glass_surface_shapes(widget_rect, self.radius, self.strength, self.flat);
        ui.painter().set(shape_idx, egui::Shape::Vec(shapes));
        if !self.flat {
            if let Some(mesh) = card_sheen_mesh(widget_rect, self.radius as f32) {
                ui.painter().set(sheen_idx, egui::Shape::mesh(mesh));
            }
        }
        let response = ui.allocate_rect(widget_rect, egui::Sense::hover());
        egui::InnerResponse::new(ret, response)
    }
}

impl From<GlassFrame> for egui::Frame {
    fn from(g: GlassFrame) -> Self {
        // Windows and popups are painted by egui itself, so they get a strong
        // frosted fill, a bright rim and a deep coloured shadow.
        let s = g.strength as f32 / 255.0;
        egui::Frame::new()
            .fill(rgba(255, 255, 255, ((0.60 + 0.24 * s) * 255.0) as u8))
            .stroke(Stroke::new(1.0, glass_rim()))
            .corner_radius(CornerRadius::same(g.radius.max(14)))
            .inner_margin(Margin::same(g.inner))
            .shadow(Shadow {
                offset: [0, 12],
                blur: 28,
                spread: 1,
                color: rgba(88, 74, 140, 36),
            })
    }
}

/// White card frame used across the app: translucent glass body, bright rim,
/// soft coloured shadow, compact radius.
pub fn glass_frame(inner: i8, radius: u8, alpha: u8) -> GlassFrame {
    GlassFrame {
        inner,
        radius,
        strength: alpha,
        flat: false,
    }
}

pub fn glass_frame_flat(inner: i8, radius: u8, alpha: u8) -> GlassFrame {
    GlassFrame {
        inner,
        radius,
        strength: alpha,
        flat: true,
    }
}

// ---------------------------------------------------------------------------
// Chrome: frosted top bar and navigation rail.

/// A translucent vertical gradient. `top`/`bottom` are white with alpha.
fn vertical_wash(painter: &egui::Painter, rect: Rect, top: Color32, bottom: Color32) {
    let mut mesh = Mesh::default();
    mesh.colored_vertex(rect.left_top(), top);
    mesh.colored_vertex(rect.right_top(), top);
    mesh.colored_vertex(rect.right_bottom(), bottom);
    mesh.colored_vertex(rect.left_bottom(), bottom);
    mesh.add_triangle(0, 1, 2);
    mesh.add_triangle(0, 2, 3);
    painter.add(egui::Shape::mesh(mesh));
}

pub fn paint_topbar(painter: &egui::Painter, rect: Rect) {
    vertical_wash(
        painter,
        rect,
        rgba(255, 255, 255, 196),
        rgba(255, 255, 255, 128),
    );
    // Bottom: a white hairline, then the signature orange thread.
    painter.rect_filled(
        Rect::from_min_max(
            egui::pos2(rect.left(), rect.bottom() - 3.0),
            egui::pos2(rect.right(), rect.bottom() - 2.0),
        ),
        0,
        rgba(255, 255, 255, 240),
    );
    painter.rect_filled(
        Rect::from_min_max(
            egui::pos2(rect.left(), rect.bottom() - 2.0),
            rect.right_bottom(),
        ),
        0,
        rgba(245, 130, 31, 232),
    );
}

pub fn paint_sidebar(painter: &egui::Painter, rect: Rect) {
    vertical_wash(
        painter,
        rect,
        rgba(255, 255, 255, 124),
        rgba(255, 255, 255, 84),
    );
    painter.vline(
        rect.right() - 0.5,
        rect.y_range(),
        Stroke::new(1.0, rgba(255, 255, 255, 210)),
    );
    painter.vline(
        rect.right() - 1.5,
        rect.y_range(),
        Stroke::new(0.8, rgba(118, 106, 170, 26)),
    );
}

pub fn text(painter: &egui::Painter, pos: egui::Pos2, s: &str, size: f32, color: Color32, bold_align: Align2) {
    painter.text(pos, bold_align, s, FontId::proportional(size), color);
}

pub fn style() -> Style {
    Style::default()
}
