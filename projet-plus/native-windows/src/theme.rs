use eframe::egui::{
    self, Align2, Color32, CornerRadius, FontData, FontDefinitions, FontFamily, FontId, Frame, Margin, Painter,
    Pos2, Rect, Response, RichText, Sense, Stroke, StrokeKind, TextStyle, Ui, Vec2,
};
use std::sync::Arc;

use crate::model::Appearance;

#[derive(Clone, Copy, Debug)]
pub struct Accent {
    pub color: Color32,
    pub soft: Color32,
    pub ink: Color32,
    pub deep: Color32,
}

pub fn accent(name: &str) -> Accent {
    match name {
        "menthe" => Accent {
            color: Color32::from_rgb(159, 220, 198),
            soft: Color32::from_rgb(233, 250, 243),
            ink: Color32::from_rgb(52, 122, 102),
            deep: Color32::from_rgb(99, 184, 159),
        },
        "peche" => Accent {
            color: Color32::from_rgb(247, 196, 168),
            soft: Color32::from_rgb(255, 240, 231),
            ink: Color32::from_rgb(176, 99, 65),
            deep: Color32::from_rgb(224, 154, 120),
        },
        "ciel" => Accent {
            color: Color32::from_rgb(169, 205, 246),
            soft: Color32::from_rgb(234, 244, 255),
            ink: Color32::from_rgb(68, 113, 161),
            deep: Color32::from_rgb(127, 178, 232),
        },
        "rose" => Accent {
            color: Color32::from_rgb(243, 183, 207),
            soft: Color32::from_rgb(255, 237, 244),
            ink: Color32::from_rgb(172, 83, 115),
            deep: Color32::from_rgb(232, 143, 175),
        },
        "gestion" => Accent {
            color: Color32::from_rgb(166, 199, 241),
            soft: Color32::from_rgb(236, 244, 254),
            ink: Color32::from_rgb(55, 105, 166),
            deep: Color32::from_rgb(117, 165, 226),
        },
        _ => Accent {
            color: Color32::from_rgb(185, 167, 245),
            soft: Color32::from_rgb(240, 236, 255),
            ink: Color32::from_rgb(101, 82, 181),
            deep: Color32::from_rgb(139, 121, 230),
        },
    }
}

pub const ACCENTS: [(&str, &str); 6] = [
    ("gestion", "Gestion Plus"),
    ("lavande", "Lavande"),
    ("menthe", "Menthe"),
    ("peche", "Pêche"),
    ("ciel", "Ciel"),
    ("rose", "Rose"),
];

pub const AMBIANCES: [(&str, &str); 4] = [("gestion", "Gestion Plus"), ("aurore", "Aurore"), ("brume", "Brume"), ("creme", "Crème")];

pub struct Theme {
    pub accent: Accent,
    pub bg_top: Color32,
    pub bg_bottom: Color32,
    pub bg_mid: Color32,
    pub blob_a: Color32,
    pub blob_b: Color32,
    pub blob_c: Color32,
    pub ink: Color32,
    pub muted: Color32,
    pub faint: Color32,
    pub card: Color32,
    pub card_strong: Color32,
    pub line: Color32,
    pub white: Color32,
    pub shadow: Color32,
    pub status: [Color32; 4],
    pub status_soft: [Color32; 4],
    pub priority: [Color32; 4],
    pub priority_soft: [Color32; 4],
    pub tag_colors: Vec<(String, Color32, Color32)>,
    pub glass: f32,
}

impl Theme {
    pub fn new(a: &Appearance) -> Theme {
        let acc = accent(&a.accent);
        let (top, bottom, ba, bb, bc) = match a.ambiance.as_str() {
            "gestion" => (
                Color32::from_rgb(224, 238, 254),
                Color32::from_rgb(226, 246, 239),
                Color32::from_rgb(126, 174, 236),
                Color32::from_rgb(118, 208, 184),
                Color32::from_rgb(247, 186, 146),
            ),
            "brume" => (
                Color32::from_rgb(226, 241, 252),
                Color32::from_rgb(219, 235, 252),
                Color32::from_rgb(116, 178, 240),
                Color32::from_rgb(178, 148, 248),
                Color32::from_rgb(128, 214, 192),
            ),
            "creme" => (
                Color32::from_rgb(255, 242, 228),
                Color32::from_rgb(252, 224, 220),
                Color32::from_rgb(246, 166, 128),
                Color32::from_rgb(246, 145, 186),
                Color32::from_rgb(198, 172, 245),
            ),
            _ => (
                Color32::from_rgb(233, 218, 255),
                Color32::from_rgb(203, 231, 255),
                Color32::from_rgb(166, 128, 244),
                Color32::from_rgb(116, 205, 182),
                Color32::from_rgb(246, 144, 184),
            ),
        };
        Theme {
            accent: acc,
            bg_top: top,
            bg_bottom: bottom,
            bg_mid: Color32::from_rgb(
                ((top.r() as f32 * 0.55) + (bottom.r() as f32 * 0.45)) as u8,
                ((top.g() as f32 * 0.55) + (bottom.g() as f32 * 0.45)) as u8,
                ((top.b() as f32 * 0.55) + (bottom.b() as f32 * 0.45)) as u8,
            ),
            blob_a: ba,
            blob_b: bb,
            blob_c: bc,
            ink: Color32::from_rgb(43, 41, 60),
            muted: Color32::from_rgb(108, 103, 128),
            faint: Color32::from_rgb(150, 145, 168),
            card: Color32::from_rgba_unmultiplied(250, 246, 255, (70.0 + a.glass * 58.0) as u8),
            card_strong: Color32::from_rgba_unmultiplied(253, 250, 255, (214.0 + a.glass * 32.0).min(246.0) as u8),
            line: Color32::from_rgba_unmultiplied(255, 255, 255, 215),
            white: Color32::WHITE,
            shadow: Color32::from_rgba_unmultiplied(69, 52, 112, 54),
            status: [
                Color32::from_rgb(168, 163, 190),
                Color32::from_rgb(124, 160, 235),
                Color32::from_rgb(240, 168, 116),
                Color32::from_rgb(116, 196, 164),
            ],
            status_soft: [
                Color32::from_rgb(240, 237, 247),
                Color32::from_rgb(231, 239, 253),
                Color32::from_rgb(255, 240, 229),
                Color32::from_rgb(229, 247, 239),
            ],
            priority: [
                Color32::from_rgb(150, 145, 168),
                Color32::from_rgb(110, 148, 224),
                Color32::from_rgb(216, 138, 84),
                Color32::from_rgb(219, 110, 110),
            ],
            priority_soft: [
                Color32::from_rgb(242, 240, 247),
                Color32::from_rgb(233, 241, 253),
                Color32::from_rgb(255, 240, 229),
                Color32::from_rgb(253, 235, 235),
            ],
            tag_colors: vec![
                ("Produit".into(), Color32::from_rgb(124, 102, 210), Color32::from_rgb(240, 235, 253)),
                ("Design".into(), Color32::from_rgb(183, 91, 153), Color32::from_rgb(252, 236, 246)),
                ("Développement".into(), Color32::from_rgb(84, 126, 206), Color32::from_rgb(232, 240, 253)),
                ("Recherche".into(), Color32::from_rgb(53, 136, 130), Color32::from_rgb(228, 246, 244)),
                ("Marketing".into(), Color32::from_rgb(196, 121, 68), Color32::from_rgb(255, 240, 229)),
                ("Ops".into(), Color32::from_rgb(120, 112, 140), Color32::from_rgb(240, 237, 247)),
            ],
            glass: a.glass,
        }
    }

    pub fn tag(&self, tag: &str) -> (Color32, Color32) {
        self.tag_colors
            .iter()
            .find(|(t, _, _)| t == tag)
            .map(|(_, c, s)| (*c, *s))
            .unwrap_or((self.muted, Color32::from_rgb(240, 237, 247)))
    }
}

pub fn install_fonts(ctx: &egui::Context) {
    let mut fonts = FontDefinitions::default();
    let candidates = [
        ("segoe", "C:/Windows/Fonts/segoeui.ttf"),
        ("segoe-semibold", "C:/Windows/Fonts/seguisb.ttf"),
        ("segoe-bold", "C:/Windows/Fonts/segoeuib.ttf"),
        ("segoe-symbol", "C:/Windows/Fonts/seguisym.ttf"),
        ("segoe-emoji", "C:/Windows/Fonts/seguiemj.ttf"),
    ];
    for (name, path) in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            fonts.font_data.insert(name.to_string(), Arc::new(FontData::from_owned(bytes)));
        }
    }
    if fonts.font_data.contains_key("segoe") {
        if let Some(fam) = fonts.families.get_mut(&FontFamily::Proportional) {
            fam.insert(0, "segoe".into());
        }
        if let Some(fam) = fonts.families.get_mut(&FontFamily::Monospace) {
            fam.push("segoe".into());
        }
    }
    // Symboles et pictogrammes : Secgoe UI Symbol, puis Segoe UI Emoji en secours.
    for fam_name in [FontFamily::Proportional, FontFamily::Monospace] {
        if let Some(fam) = fonts.families.get_mut(&fam_name) {
            if fonts.font_data.contains_key("segoe-symbol") {
                fam.push("segoe-symbol".into());
            }
            if fonts.font_data.contains_key("segoe-emoji") {
                fam.push("segoe-emoji".into());
            }
        }
    }
    let mut bold_family = fonts.families.get(&FontFamily::Proportional).cloned().unwrap_or_default();
    let bold_name = if fonts.font_data.contains_key("segoe-semibold") {
        "segoe-semibold"
    } else if fonts.font_data.contains_key("segoe-bold") {
        "segoe-bold"
    } else {
        ""
    };
    if !bold_name.is_empty() {
        bold_family.insert(0, bold_name.into());
    }
    fonts.families.insert(FontFamily::Name("bold".into()), bold_family);
    ctx.set_fonts(fonts);

    let mut style = (*ctx.style()).clone();
    style.visuals = egui::Visuals::light();
    style.visuals.extreme_bg_color = Color32::from_rgba_unmultiplied(255, 255, 255, 235);
    style.visuals.faint_bg_color = Color32::from_rgba_unmultiplied(255, 255, 255, 140);
    style.visuals.code_bg_color = Color32::from_rgba_unmultiplied(245, 241, 255, 220);
    style.visuals.window_fill = Color32::TRANSPARENT;
    style.visuals.panel_fill = Color32::TRANSPARENT;
    style.spacing.scroll.bar_width = 7.0;
    style.spacing.scroll.floating = true;
    style.spacing.scroll.floating_width = 6.0;
    style.spacing.scroll.foreground_color = false;
    style.spacing.scroll.handle_min_length = 28.0;
    style.spacing.scroll.bar_inner_margin = 3.0;
    style.spacing.scroll.bar_outer_margin = 2.0;
    style.text_styles = [
        (TextStyle::Heading, FontId::new(22.0, FontFamily::Name("bold".into()))),
        (TextStyle::Body, FontId::new(13.5, FontFamily::Proportional)),
        (TextStyle::Monospace, FontId::new(12.5, FontFamily::Monospace)),
        (TextStyle::Button, FontId::new(13.0, FontFamily::Proportional)),
        (TextStyle::Small, FontId::new(11.5, FontFamily::Proportional)),
    ]
    .into();
    style.spacing.item_spacing = egui::vec2(8.0, 8.0);
    style.spacing.button_padding = egui::vec2(10.0, 6.0);
    style.visuals.override_text_color = Some(Color32::from_rgb(43, 41, 60));
    style.visuals.selection.bg_fill = Color32::from_rgb(185, 167, 245);
    style.visuals.widgets.inactive.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 120);
    style.visuals.widgets.inactive.weak_bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 110);
    style.visuals.widgets.inactive.fg_stroke = Stroke::new(1.0, Color32::from_rgb(90, 86, 110));
    style.visuals.widgets.hovered.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 190);
    style.visuals.widgets.hovered.weak_bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 180);
    style.visuals.widgets.active.bg_fill = Color32::from_rgba_unmultiplied(255, 255, 255, 220);
    style.visuals.widgets.inactive.corner_radius = CornerRadius::same(9);
    style.visuals.widgets.hovered.corner_radius = CornerRadius::same(9);
    style.visuals.widgets.active.corner_radius = CornerRadius::same(9);
    style.visuals.widgets.open.corner_radius = CornerRadius::same(9);
    ctx.set_style(style);
}

pub fn semibold(size: f32) -> FontId {
    FontId::new(size, FontFamily::Name("bold".into()))
}
pub fn regular(size: f32) -> FontId {
    FontId::new(size, FontFamily::Proportional)
}

pub fn heading(text: impl Into<String>, size: f32) -> RichText {
    RichText::new(text).font(semibold(size)).color(Color32::from_rgb(43, 41, 60))
}
pub fn label(text: impl Into<String>, size: f32) -> RichText {
    RichText::new(text).font(regular(size)).color(Color32::from_rgb(91, 86, 110))
}
pub fn muted(text: impl Into<String>, size: f32) -> RichText {
    RichText::new(text).font(regular(size)).color(Color32::from_rgb(137, 132, 157))
}

pub fn gradient_rect(painter: &Painter, rect: Rect, top: Color32, bottom: Color32) {
    // Horizontal bands rather than a mesh: consistent on every renderer, and cheap for a page background.
    let steps = 4;
    for i in 0..steps {
        let t0 = i as f32 / steps as f32;
        let t1 = (i + 1) as f32 / steps as f32;
        let t = (t0 + t1) * 0.5;
        let color = Color32::from_rgba_unmultiplied(
            (top.r() as f32 + (bottom.r() as f32 - top.r() as f32) * t) as u8,
            (top.g() as f32 + (bottom.g() as f32 - top.g() as f32) * t) as u8,
            (top.b() as f32 + (bottom.b() as f32 - top.b() as f32) * t) as u8,
            (top.a() as f32 + (bottom.a() as f32 - top.a() as f32) * t) as u8,
        );
        let y0 = rect.top() + rect.height() * t0;
        let y1 = rect.top() + rect.height() * t1 + 0.5;
        painter.rect_filled(Rect::from_min_max(Pos2::new(rect.left(), y0), Pos2::new(rect.right(), y1)), 0.0, color);
    }
}

fn blob(painter: &Painter, center: Pos2, radius: f32, color: Color32) {
    // Layered translucent circles make a soft "frosted glass" glow without a blur shader.
    let layers = 22;
    for i in 0..layers {
        let t = i as f32 / layers as f32;
        let r = radius * (1.0 - t * 0.66);
        let a = (color.a() as f32 * 0.078 * (1.0 - t) + 1.0) as u8;
        painter.circle_filled(center, r, Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), a));
    }
}

pub fn paint_background(painter: &Painter, rect: Rect, theme: &Theme) {
    painter.rect_filled(rect, 0.0, theme.bg_mid);
    let w = rect.width();
    let h = rect.height();
    let wash = |center: Pos2, radius: f32, color: Color32, alpha: u8| {
        painter.circle_filled(center, radius, Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), alpha));
        painter.circle_filled(center, radius * 0.70, Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), (alpha as f32 * 0.7) as u8));
        painter.circle_filled(center, radius * 0.42, Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), (alpha as f32 * 0.5) as u8));
    };
    wash(Pos2::new(rect.left() + w * 0.03, rect.top() + h * 0.02), w * 0.50, theme.blob_a, 92);
    wash(Pos2::new(rect.right() + w * 0.06, rect.top() + h * 0.18), w * 0.50, theme.blob_b, 76);
    wash(Pos2::new(rect.left() + w * 0.30, rect.bottom() + h * 0.04), w * 0.56, theme.blob_c, 82);
    wash(Pos2::new(rect.right() - w * 0.16, rect.bottom() - h * 0.01), w * 0.34, theme.blob_a, 70);
    let sheen = Rect::from_min_max(rect.left_top(), Pos2::new(rect.right(), rect.top() + 70.0));
    painter.rect_filled(sheen, 0.0, Color32::from_rgba_unmultiplied(255, 255, 255, 28));
}

pub fn glass(theme: &Theme, radius: u8, pad: i8) -> Frame {
    Frame::new()
        .fill(theme.card)
        .corner_radius(CornerRadius::same(radius))
        .inner_margin(Margin::same(pad))
        .stroke(Stroke::new(1.0, theme.line))
        .shadow(egui::epaint::Shadow {
            offset: [0, 10],
            blur: 28,
            spread: 0,
            color: theme.shadow,
        })
}

pub fn soft_frame(theme: &Theme, fill: Color32, radius: u8, pad: i8) -> Frame {
    Frame::new()
        .fill(fill)
        .corner_radius(CornerRadius::same(radius))
        .inner_margin(Margin::same(pad))
        .stroke(Stroke::new(1.0, theme.line))
}

pub fn glass_panel(painter: &Painter, rect: Rect, theme: &Theme, radius: u8, strong: bool) {
    // Liquid glass : voile laiteux, reflet diagonal très doux et liseré clair.
    painter.rect_filled(rect, CornerRadius::same(radius), if strong { theme.card_strong } else { theme.card });
    let r = radius as f32;
    let sheen = egui::Shape::convex_polygon(
        vec![
            Pos2::new(rect.left() + r, rect.top() + 1.0),
            Pos2::new(rect.right() - r, rect.top() + 1.0),
            Pos2::new(rect.right() - r * 2.4, rect.top() + rect.height() * 0.30),
            Pos2::new(rect.left() + r * 1.2, rect.top() + rect.height() * 0.16),
        ],
        Color32::from_rgba_unmultiplied(255, 255, 255, if strong { 30 } else { 20 }),
        Stroke::NONE,
    );
    painter.add(sheen);
    painter.rect_stroke(rect, CornerRadius::same(radius), Stroke::new(1.0_f32, Color32::from_rgba_unmultiplied(126, 116, 158, 42)), StrokeKind::Inside);
    let accent_edge = Color32::from_rgba_unmultiplied(theme.accent.color.r(), theme.accent.color.g(), theme.accent.color.b(), if strong { 130 } else { 66 });
    painter.rect_stroke(rect.shrink(1.0), CornerRadius::same(radius.saturating_sub(1)), Stroke::new(1.0, accent_edge), StrokeKind::Inside);
    // top highlight
    let hl = Rect::from_min_max(
        Pos2::new(rect.left() + 18.0, rect.top() + 1.0),
        Pos2::new(rect.right() - 18.0, rect.top() + 2.0),
    );
    painter.rect_filled(hl, CornerRadius::same(1), Color32::from_rgba_unmultiplied(255, 255, 255, 225));
}

pub fn pill(ui: &mut Ui, theme: &Theme, text: &str, active: bool, accent: bool) -> Response {
    let font = if active { semibold(12.5) } else { regular(12.5) };
    let color = if active {
        if accent { theme.accent.ink } else { theme.ink }
    } else {
        theme.muted
    };
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, color);
    let pad_x = 12.0;
    let h = 30.0;
    let w = galley.size().x + pad_x * 2.0;
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(w, h), Sense::click());
    let bg = if active {
        if accent { theme.accent.soft } else { Color32::from_rgba_unmultiplied(255, 255, 255, 220) }
    } else if resp.hovered() {
        Color32::from_rgba_unmultiplied(255, 255, 255, 140)
    } else {
        Color32::TRANSPARENT
    };
    if bg != Color32::TRANSPARENT {
        ui.painter().rect_filled(rect, CornerRadius::same(11), bg);
    }
    if active && accent {
        ui.painter().rect_stroke(rect, CornerRadius::same(11), Stroke::new(1.0, theme.accent.color), StrokeKind::Inside);
    }
    ui.painter().galley(rect.center() - galley.size() * 0.5, galley, color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

pub fn primary_button(ui: &mut Ui, theme: &Theme, text: &str, icon: Option<Icon>) -> Response {
    let font = semibold(12.5);
    let color = Color32::from_rgb(48, 40, 74);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, color);
    let pad_x = 14.0;
    let icon_w = if icon.is_some() { 19.0 } else { 0.0 };
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + pad_x * 2.0 + icon_w, 34.0), Sense::click());
    let top = Color32::from_rgba_unmultiplied(theme.accent.color.r(), theme.accent.color.g(), theme.accent.color.b(), 235);
    let bottom = theme.accent.color;
    gradient_rect(ui.painter(), rect, top, bottom);
    ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 170)), StrokeKind::Inside);
    if resp.hovered() {
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 30));
    }
    let content_w = galley.size().x + icon_w;
    let start = rect.center().x - content_w * 0.5;
    if let Some(i) = icon {
        paint_icon(ui.painter(), Pos2::new(start + 7.0, rect.center().y), 13.0, i, color);
    }
    ui.painter().galley(Pos2::new(start + icon_w, rect.center().y - galley.size().y * 0.5), galley, color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

pub fn ghost_button(ui: &mut Ui, theme: &Theme, text: &str, icon: Option<Icon>) -> Response {
    let font = regular(12.5);
    let color = theme.ink;
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, color);
    let pad_x = 12.0;
    let icon_w = if icon.is_some() { 19.0 } else { 0.0 };
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(galley.size().x + pad_x * 2.0 + icon_w, 32.0), Sense::click());
    let bg = if resp.hovered() { Color32::from_rgba_unmultiplied(255, 255, 255, 150) } else { Color32::from_rgba_unmultiplied(255, 255, 255, 80) };
    ui.painter().rect_filled(rect, CornerRadius::same(11), bg);
    ui.painter().rect_stroke(rect, CornerRadius::same(11), Stroke::new(1.0, theme.line), StrokeKind::Inside);
    let content_w = galley.size().x + icon_w;
    let start = rect.center().x - content_w * 0.5;
    if let Some(i) = icon {
        paint_icon(ui.painter(), Pos2::new(start + 7.0, rect.center().y), 13.0, i, color);
    }
    ui.painter().galley(Pos2::new(start + icon_w, rect.center().y - galley.size().y * 0.5), galley, color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

pub fn icon_button(ui: &mut Ui, theme: &Theme, kind: Icon, size: f32, active: bool) -> Response {
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(size + 12.0), Sense::click());
    let bg = if active {
        theme.accent.soft
    } else if resp.hovered() {
        Color32::from_rgba_unmultiplied(255, 255, 255, 150)
    } else {
        Color32::TRANSPARENT
    };
    if bg != Color32::TRANSPARENT {
        ui.painter().rect_filled(rect, CornerRadius::same(9), bg);
    }
    let color = if active { theme.accent.ink } else { theme.muted };
    paint_icon(ui.painter(), rect.center(), size * 0.55, kind, color);
    resp.on_hover_cursor(egui::CursorIcon::PointingHand)
}

pub fn chip(ui: &mut Ui, text: &str, fg: Color32, bg: Color32) {
    let font = regular(10.5);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font, fg);
    let (rect, _) = ui.allocate_exact_size(Vec2::new(galley.size().x + 14.0, 20.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(7), bg);
    ui.painter().galley(Pos2::new(rect.left() + 7.0, rect.center().y - galley.size().y * 0.5), galley, fg);
}

pub fn avatar(ui: &mut Ui, initials: &str, bg: Color32, size: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    ui.painter().circle_filled(rect.center(), size * 0.5, bg);
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        initials,
        semibold(size * 0.36),
        Color32::from_rgb(70, 62, 88),
    );
}

pub fn progress(ui: &mut Ui, theme: &Theme, value: f32, color: Color32, width: f32, height: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, height), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same((height * 0.5) as u8), Color32::from_rgba_unmultiplied(120, 110, 150, 26));
    let w = (width * value.clamp(0.0, 1.0)).max(2.0);
    let fill = Rect::from_min_size(rect.min, Vec2::new(w, height));
    ui.painter().rect_filled(fill, CornerRadius::same((height * 0.5) as u8), color);
}

pub fn divider(ui: &mut Ui, theme: &Theme) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 1.0), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(1), Color32::from_rgba_unmultiplied(150, 140, 175, 40));
}

pub fn dot(ui: &mut Ui, color: Color32, size: f32) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    ui.painter().circle_filled(rect.center(), size * 0.5, color);
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Icon {
    Portfolio,
    Home,
    Board,
    Timeline,
    Table,
    Doc,
    Pdf,
    Presentation,
    Copy,
    Chart,
    Plus,
    Search,
    Close,
    Check,
    Settings,
    Calendar,
    Flag,
    Link,
    Trash,
    Undo,
    Redo,
    Help,
    Palette,
    Download,
    Upload,
    ChevronDown,
    ChevronRight,
    PanelLeft,
    Sparkle,
    Warning,
    UserPlus,
    Fullscreen,
    Menu,
    Drag,
    ArrowRight,
    Play,
    Save,
    Server,
    Rss,
    Clip,
    Building,
    Euro,
    Box,
    Pencil,
}

pub fn paint_icon(painter: &Painter, center: Pos2, size: f32, kind: Icon, color: Color32) {
    let s = size;
    let stroke = Stroke::new(1.4, color);
    let x = center.x;
    let y = center.y;
    let p = |dx: f32, dy: f32| Pos2::new(x + dx * s, y + dy * s);
    let line = |a: Pos2, b: Pos2| painter.line_segment([a, b], stroke);
    let rect = |x0: f32, y0: f32, x1: f32, y1: f32| {
        painter.rect_stroke(
            Rect::from_min_max(p(x0, y0), p(x1, y1)),
            CornerRadius::same(2),
            stroke,
            StrokeKind::Inside,
        )
    };
    match kind {
        Icon::Portfolio => {
            rect(-0.8, -0.8, -0.1, -0.1);
            rect(0.1, -0.8, 0.8, -0.1);
            rect(-0.8, 0.1, -0.1, 0.8);
            rect(0.1, 0.1, 0.8, 0.8);
        }
        Icon::Home => {
            line(p(-0.75, 0.05), p(0.0, -0.65));
            line(p(0.0, -0.65), p(0.75, 0.05));
            line(p(-0.5, -0.05), p(-0.5, 0.7));
            line(p(-0.5, 0.7), p(0.5, 0.7));
            line(p(0.5, 0.7), p(0.5, -0.05));
        }
        Icon::Board => {
            rect(-0.75, -0.6, -0.28, 0.65);
            rect(-0.16, -0.6, 0.28, 0.15);
            rect(0.4, -0.6, 0.85, 0.35);
        }
        Icon::Timeline => {
            line(p(-0.8, -0.4), p(0.35, -0.4));
            line(p(-0.45, 0.0), p(0.8, 0.0));
            line(p(-0.7, 0.4), p(0.2, 0.4));
            painter.circle_filled(p(0.55, -0.4), 0.1 * s, color);
            painter.circle_filled(p(0.35, 0.4), 0.1 * s, color);
        }
        Icon::Table => {
            rect(-0.8, -0.65, 0.8, 0.65);
            line(p(-0.8, -0.18), p(0.8, -0.18));
            line(p(-0.8, 0.25), p(0.8, 0.25));
            line(p(-0.25, -0.18), p(-0.25, 0.65));
        }
        Icon::Doc => {
            painter.rect_stroke(
                Rect::from_min_max(p(-0.6, -0.75), p(0.6, 0.75)),
                CornerRadius::same(2),
                stroke,
                StrokeKind::Inside,
            );
            line(p(-0.35, -0.35), p(0.35, -0.35));
            line(p(-0.35, 0.0), p(0.35, 0.0));
            line(p(-0.35, 0.35), p(0.1, 0.35));
        }
        Icon::Pdf => {
            painter.rect_stroke(
                Rect::from_min_max(p(-0.6, -0.8), p(0.6, 0.8)),
                CornerRadius::same(2),
                stroke,
                StrokeKind::Inside,
            );
            // Folded top-right corner.
            line(p(0.15, -0.8), p(0.6, -0.38));
            line(p(0.15, -0.8), p(0.15, -0.38));
            line(p(0.15, -0.38), p(0.6, -0.38));
            painter.text(p(0.0, 0.22), Align2::CENTER_CENTER, "P", semibold(size * 0.9), color);
        }
        Icon::Presentation => {
            rect(-0.8, -0.65, 0.8, 0.35);
            line(p(0.0, 0.35), p(0.0, 0.7));
            line(p(-0.35, 0.7), p(0.35, 0.7));
            painter.circle_filled(p(-0.4, -0.15), 0.08 * s, color);
            line(p(-0.15, 0.1), p(0.15, -0.2));
            line(p(0.15, -0.2), p(0.45, 0.1));
        }
        Icon::Copy => {
            rect(-0.8, -0.8, 0.18, 0.2);
            rect(-0.18, -0.18, 0.8, 0.8);
        }
        Icon::Chart => {
            line(p(-0.8, 0.75), p(0.8, 0.75));
            line(p(-0.75, 0.75), p(-0.75, -0.75));
            painter.rect_filled(Rect::from_min_max(p(-0.45, 0.15), p(-0.2, 0.7)), CornerRadius::same(1), color);
            painter.rect_filled(Rect::from_min_max(p(-0.1, -0.15), p(0.15, 0.7)), CornerRadius::same(1), color);
            painter.rect_filled(Rect::from_min_max(p(0.25, -0.45), p(0.5, 0.7)), CornerRadius::same(1), color);
        }
        Icon::Plus => {
            line(p(0.0, -0.6), p(0.0, 0.6));
            line(p(-0.6, 0.0), p(0.6, 0.0));
        }
        Icon::Search => {
            painter.circle_stroke(p(-0.15, -0.15), 0.45 * s, stroke);
            line(p(0.2, 0.2), p(0.7, 0.7));
        }
        Icon::Close => {
            line(p(-0.5, -0.5), p(0.5, 0.5));
            line(p(0.5, -0.5), p(-0.5, 0.5));
        }
        Icon::Check => {
            line(p(-0.55, 0.0), p(-0.15, 0.45));
            line(p(-0.15, 0.45), p(0.6, -0.45));
        }
        Icon::Settings => {
            painter.circle_stroke(center, 0.32 * s, stroke);
            for i in 0..8 {
                let a = i as f32 / 8.0 * std::f32::consts::TAU;
                line(p(a.cos() * 0.55, a.sin() * 0.55), p(a.cos() * 0.78, a.sin() * 0.78));
            }
        }
        Icon::Calendar => {
            rect(-0.7, -0.55, 0.7, 0.7);
            line(p(-0.7, -0.15), p(0.7, -0.15));
            line(p(-0.4, -0.75), p(-0.4, -0.4));
            line(p(0.4, -0.75), p(0.4, -0.4));
            painter.circle_filled(p(0.2, 0.25), 0.09 * s, color);
        }
        Icon::Flag => {
            line(p(-0.55, -0.7), p(-0.55, 0.75));
            painter.add(egui::Shape::convex_polygon(
                vec![p(-0.55, -0.65), p(0.65, -0.35), p(-0.55, -0.05)],
                color,
                Stroke::NONE,
            ));
        }
        Icon::Link => {
            painter.circle_stroke(p(-0.25, 0.0), 0.35 * s, stroke);
            painter.circle_stroke(p(0.25, 0.0), 0.35 * s, stroke);
        }
        Icon::Trash => {
            rect(-0.5, -0.35, 0.5, 0.7);
            line(p(-0.7, -0.4), p(0.7, -0.4));
            line(p(-0.2, -0.4), p(-0.2, -0.7));
            line(p(0.2, -0.4), p(0.2, -0.7));
        }
        Icon::Undo => {
            painter.add(egui::Shape::line(
                vec![p(0.55, 0.5), p(-0.35, 0.5), p(-0.35, 0.5)],
                stroke,
            ));
            painter.add(egui::Shape::line(vec![p(0.55, 0.5), p(0.2, 0.15)], stroke));
            painter.add(egui::Shape::line(vec![p(-0.35, 0.5), p(-0.6, 0.2)], stroke));
            line(p(-0.35, 0.5), p(-0.35, -0.55));
            line(p(-0.75, -0.15), p(-0.35, -0.55));
            line(p(-0.35, -0.55), p(0.05, -0.15));
        }
        Icon::Redo => {
            line(p(-0.55, 0.5), p(0.35, 0.5));
            line(p(-0.55, 0.5), p(-0.2, 0.15));
            line(p(0.35, 0.5), p(0.6, 0.2));
            line(p(0.35, 0.5), p(0.35, -0.55));
            line(p(0.75, -0.15), p(0.35, -0.55));
            line(p(0.35, -0.55), p(-0.05, -0.15));
        }
        Icon::Help => {
            painter.circle_stroke(center, 0.7 * s, stroke);
            painter.text(p(0.0, 0.0), Align2::CENTER_CENTER, "?", semibold(size * 0.9), color);
        }
        Icon::Palette => {
            painter.circle_stroke(center, 0.7 * s, stroke);
            for (dx, dy) in [(-0.3, -0.25), (0.25, -0.3), (0.32, 0.22), (-0.25, 0.3)] {
                painter.circle_filled(p(dx, dy), 0.1 * s, color);
            }
        }
        Icon::Download => {
            line(p(0.0, -0.7), p(0.0, 0.35));
            line(p(-0.4, -0.05), p(0.0, 0.35));
            line(p(0.4, -0.05), p(0.0, 0.35));
            line(p(-0.65, 0.65), p(0.65, 0.65));
        }
        Icon::Upload => {
            line(p(0.0, 0.7), p(0.0, -0.35));
            line(p(-0.4, 0.05), p(0.0, -0.35));
            line(p(0.4, 0.05), p(0.0, -0.35));
            line(p(-0.65, 0.65), p(0.65, 0.65));
        }
        Icon::ChevronDown => {
            line(p(-0.45, -0.2), p(0.0, 0.25));
            line(p(0.45, -0.2), p(0.0, 0.25));
        }
        Icon::ChevronRight => {
            line(p(-0.2, -0.45), p(0.25, 0.0));
            line(p(0.25, 0.0), p(-0.2, 0.45));
        }
        Icon::PanelLeft => {
            rect(-0.75, -0.6, 0.75, 0.6);
            line(p(-0.25, -0.6), p(-0.25, 0.6));
        }
        Icon::Sparkle => {
            line(p(0.0, -0.75), p(0.0, 0.75));
            line(p(-0.75, 0.0), p(0.75, 0.0));
            line(p(-0.4, -0.4), p(0.4, 0.4));
            line(p(0.4, -0.4), p(-0.4, 0.4));
        }
        Icon::Warning => {
            painter.add(egui::Shape::convex_polygon(
                vec![p(0.0, -0.7), p(0.75, 0.6), p(-0.75, 0.6)],
                Color32::TRANSPARENT,
                Stroke::NONE,
            ));
            line(p(0.0, -0.7), p(0.75, 0.6));
            line(p(0.75, 0.6), p(-0.75, 0.6));
            line(p(-0.75, 0.6), p(0.0, -0.7));
            line(p(0.0, -0.2), p(0.0, 0.15));
            painter.circle_filled(p(0.0, 0.38), 0.07 * s, color);
        }
        Icon::UserPlus => {
            painter.circle_stroke(p(-0.2, -0.25), 0.28 * s, stroke);
            painter.add(egui::Shape::line(
                vec![p(-0.7, 0.65), p(-0.65, 0.35), p(-0.35, 0.2), p(-0.05, 0.2), p(0.2, 0.35)],
                stroke,
            ));
            line(p(0.5, 0.0), p(0.5, 0.6));
            line(p(0.2, 0.3), p(0.8, 0.3));
        }
        Icon::Fullscreen => {
            line(p(-0.7, -0.4), p(-0.7, -0.7));
            line(p(-0.7, -0.7), p(-0.4, -0.7));
            line(p(0.7, -0.4), p(0.7, -0.7));
            line(p(0.7, -0.7), p(0.4, -0.7));
            line(p(-0.7, 0.4), p(-0.7, 0.7));
            line(p(-0.7, 0.7), p(-0.4, 0.7));
            line(p(0.7, 0.4), p(0.7, 0.7));
            line(p(0.7, 0.7), p(0.4, 0.7));
        }
        Icon::Menu => {
            for dy in [-0.4, 0.0, 0.4] {
                line(p(-0.7, dy), p(0.7, dy));
            }
        }
        Icon::Drag => {
            for dx in [-0.35, 0.35] {
                for dy in [-0.45, 0.0, 0.45] {
                    painter.circle_filled(p(dx, dy), 0.08 * s, color);
                }
            }
        }
        Icon::ArrowRight => {
            line(p(-0.6, 0.0), p(0.55, 0.0));
            line(p(0.15, -0.4), p(0.55, 0.0));
            line(p(0.15, 0.4), p(0.55, 0.0));
        }
        Icon::Play => {
            painter.add(egui::Shape::convex_polygon(
                vec![p(-0.4, -0.65), p(0.65, 0.0), p(-0.4, 0.65)],
                color,
                Stroke::NONE,
            ));
        }
        Icon::Save => {
            rect(-0.65, -0.65, 0.65, 0.65);
            rect(-0.35, -0.65, 0.35, -0.15);
            rect(-0.4, 0.15, 0.4, 0.65);
        }
        Icon::Server => {
            rect(-0.7, -0.65, 0.7, -0.1);
            rect(-0.7, 0.1, 0.7, 0.65);
            painter.circle_filled(p(-0.45, -0.37), 0.08 * s, color);
            painter.circle_filled(p(-0.45, 0.38), 0.08 * s, color);
            line(p(-0.15, -0.37), p(0.45, -0.37));
            line(p(-0.15, 0.38), p(0.45, 0.38));
        }
        Icon::Rss => {
            painter.circle_filled(p(-0.5, 0.5), 0.12 * s, color);
            painter.circle_stroke(p(-0.5, 0.5), 0.36 * s, stroke);
            painter.circle_stroke(p(-0.5, 0.5), 0.72 * s, stroke);
            line(p(0.35, -0.7), p(0.35, -0.35));
        }
        Icon::Clip => {
            painter.add(egui::Shape::line(
                vec![p(-0.35, -0.55), p(0.35, -0.55), p(0.55, -0.35), p(0.55, 0.55), p(-0.55, 0.55), p(-0.55, -0.35), p(-0.35, -0.55)],
                stroke,
            ));
            line(p(-0.2, -0.1), p(-0.2, 0.3));
            line(p(-0.2, 0.3), p(0.2, 0.3));
        }
        Icon::Building => {
            rect(-0.62, -0.72, 0.62, 0.72);
            for row in 0..3 {
                for col in 0..2 {
                    let x0 = -0.40 + col as f32 * 0.46;
                    let y0 = -0.48 + row as f32 * 0.30;
                    painter.rect_filled(Rect::from_min_max(p(x0, y0), p(x0 + 0.20, y0 + 0.16)), CornerRadius::same(1), color);
                }
            }
            rect(-0.16, 0.34, 0.16, 0.72);
        }
        Icon::Euro => {
            painter.text(center, Align2::CENTER_CENTER, "€", egui::FontId::proportional(s * 1.75), color);
        }
        Icon::Box => {
            rect(-0.65, -0.25, 0.65, 0.68);
            line(p(-0.65, -0.25), p(-0.34, -0.66));
            line(p(0.65, -0.25), p(0.34, -0.66));
            line(p(-0.34, -0.66), p(0.34, -0.66));
            line(p(0.0, -0.25), p(0.0, 0.34));
        }
        Icon::Pencil => {
            line(p(-0.55, 0.55), p(0.42, -0.42));
            line(p(-0.55, 0.55), p(-0.66, 0.66));
            line(p(0.42, -0.42), p(0.62, -0.22));
            line(p(-0.44, 0.44), p(-0.24, 0.64));
            line(p(0.42, -0.42), p(0.62, -0.62));
        }
    }
}
