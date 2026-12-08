//! Gestion Plus design system: navy chrome, white rail, orange accent, flat cards.

use eframe::egui::{
    self, Align2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Margin,
    Rect, Shadow, Stroke, Style, TextStyle, Vec2,
};
use std::sync::Arc;

use crate::model::Tone;

pub const fn rgb(hex: u32) -> Color32 {
    Color32::from_rgb(
        ((hex >> 16) & 0xFF) as u8,
        ((hex >> 8) & 0xFF) as u8,
        (hex & 0xFF) as u8,
    )
}

pub fn rgba(r: u8, g: u8, b: u8, a: u8) -> Color32 {
    Color32::from_rgba_unmultiplied(r, g, b, a)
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
    rgb(0x1E3550)
}
pub fn topbar_text() -> Color32 {
    rgb(0xE8EEF5)
}
pub fn topbar_muted() -> Color32 {
    rgb(0x9FB0C4)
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
    rgba(20, 38, 61, 26)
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
    visuals.window_fill = glass(250);
    visuals.window_stroke = Stroke::new(1.0, border());
    visuals.window_corner_radius = CornerRadius::same(12);
    visuals.extreme_bg_color = rgb(0xF8FAFC);
    visuals.faint_bg_color = rgb(0xEDF2F7);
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
        w.corner_radius = CornerRadius::same(8);
    }
    visuals.widgets.noninteractive.bg_fill = rgba(255, 255, 255, 150);
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0, border_soft());
    visuals.widgets.inactive.bg_fill = rgba(255, 255, 255, 245);
    visuals.widgets.inactive.weak_bg_fill = rgba(255, 255, 255, 130);
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0, border());
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0, ink());
    visuals.widgets.hovered.bg_fill = rgb(0xFFF8F1);
    visuals.widgets.hovered.weak_bg_fill = primary_soft();
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.2, rgba(245, 130, 31, 180));
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0, ink());
    visuals.widgets.active.bg_fill = primary_soft();
    visuals.widgets.active.weak_bg_fill = primary_soft();
    visuals.widgets.active.bg_stroke = Stroke::new(1.2, primary());
    visuals.widgets.active.fg_stroke = Stroke::new(1.0, primary_dark());
    visuals.widgets.open.bg_fill = glass(250);
    visuals.widgets.open.bg_stroke = Stroke::new(1.0, border());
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

/// Flat paper surface, as in Gestion Plus: a very light top-to-bottom tint,
/// a warm highlight behind the header and a cool one near the lower left.
pub fn paint_background(painter: &egui::Painter, rect: Rect) {
    let top = rgb(0xF7F9FC);
    let bottom = rgb(0xEEF3F8);
    let steps = 48;
    for i in 0..steps {
        let t0 = i as f32 / steps as f32;
        let t1 = (i + 1) as f32 / steps as f32;
        let color = lerp_color(top, bottom, t0);
        let y0 = rect.top() + rect.height() * t0;
        let y1 = rect.top() + rect.height() * t1 + 1.0;
        painter.rect_filled(
            Rect::from_min_max(egui::pos2(rect.left(), y0), egui::pos2(rect.right(), y1)),
            0,
            color,
        );
    }
    // One faint warm pool in the upper right, kept well below card contrast.
    for i in 0..6 {
        let t = i as f32 / 5.0;
        let r = 520.0 * (0.45 + 0.55 * t);
        let a = (10.0 * (1.0 - t * 0.75) / 6.0) as u8 + 1;
        painter.circle_filled(
            rect.right_top() + Vec2::new(-90.0, 40.0),
            r,
            Color32::from_rgba_unmultiplied(245, 130, 31, a),
        );
    }
}

pub fn lerp_color(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    Color32::from_rgb(
        (a.r() as f32 + (b.r() as f32 - a.r() as f32) * t) as u8,
        (a.g() as f32 + (b.g() as f32 - a.g() as f32) * t) as u8,
        (a.b() as f32 + (b.b() as f32 - a.b() as f32) * t) as u8,
    )
}

/// White card frame used across the app: light border, soft shadow, compact radius.
pub fn glass_frame(inner: i8, radius: u8, alpha: u8) -> egui::Frame {
    egui::Frame::new()
        .fill(glass(alpha.max(246)))
        .stroke(Stroke::new(1.0, border()))
        .corner_radius(CornerRadius::same(radius.min(13)))
        .inner_margin(Margin::same(inner))
        .shadow(Shadow {
            offset: [0, 2],
            blur: 8,
            spread: 0,
            color: shadow_color(),
        })
}

pub fn glass_frame_flat(inner: i8, radius: u8, alpha: u8) -> egui::Frame {
    egui::Frame::new()
        .fill(glass(alpha.max(232)))
        .stroke(Stroke::new(1.0, border_soft()))
        .corner_radius(CornerRadius::same(radius.min(12)))
        .inner_margin(Margin::same(inner))
}

pub fn text(painter: &egui::Painter, pos: egui::Pos2, s: &str, size: f32, color: Color32, bold_align: Align2) {
    painter.text(pos, bold_align, s, FontId::proportional(size), color);
}

pub fn style() -> Style {
    Style::default()
}
