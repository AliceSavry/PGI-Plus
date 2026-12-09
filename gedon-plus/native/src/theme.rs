use eframe::egui::{self, Color32, FontFamily, FontId, RichText, Stroke};
use std::sync::Arc;

pub const FONT_UI: &str = "gedon-ui";
pub const FONT_BOLD: &str = "gedon-bold";

#[derive(Clone, Copy, Debug)]
pub struct Palette {
    pub dark: bool,
    pub high_contrast: bool,
    pub bg_top: Color32,
    pub bg_bottom: Color32,
    pub surface: Color32,
    pub surface_alt: Color32,
    pub sidebar: Color32,
    pub topbar: Color32,
    pub text: Color32,
    pub muted: Color32,
    pub faint: Color32,
    pub border: Color32,
    pub border_strong: Color32,
    pub lavender: Color32,
    pub lavender_strong: Color32,
    pub lavender_text: Color32,
    pub coral: Color32,
    pub blue: Color32,
    pub mint: Color32,
    pub peach: Color32,
    pub accent: Color32,
    pub accent_soft: Color32,
    pub success: Color32,
    pub success_bg: Color32,
    pub warning: Color32,
    pub warning_bg: Color32,
    pub danger: Color32,
    pub danger_bg: Color32,
    pub info: Color32,
    pub info_bg: Color32,
    pub shadow: Color32,
}

impl Palette {
    pub fn light() -> Self {
        Self {
            dark: false,
            high_contrast: false,
            bg_top: Color32::from_rgb(247, 249, 255),
            bg_bottom: Color32::from_rgb(246, 241, 251),
            surface: Color32::WHITE,
            surface_alt: Color32::from_rgb(249, 250, 253),
            sidebar: Color32::from_rgba_premultiplied(255, 255, 255, 226),
            topbar: Color32::from_rgba_premultiplied(255, 255, 255, 235),
            text: Color32::from_rgb(29, 40, 65),
            muted: Color32::from_rgb(101, 113, 135),
            faint: Color32::from_rgb(141, 151, 168),
            border: Color32::from_rgb(219, 227, 238),
            border_strong: Color32::from_rgb(192, 204, 222),
            lavender: Color32::from_rgb(229, 218, 255),
            lavender_strong: Color32::from_rgb(205, 187, 255),
            lavender_text: Color32::from_rgb(62, 47, 105),
            coral: Color32::from_rgb(255, 217, 210),
            blue: Color32::from_rgb(216, 233, 255),
            mint: Color32::from_rgb(213, 242, 230),
            peach: Color32::from_rgb(255, 230, 207),
            accent: Color32::from_rgb(91, 74, 168),
            accent_soft: Color32::from_rgb(239, 234, 255),
            success: Color32::from_rgb(24, 111, 81),
            success_bg: Color32::from_rgb(225, 246, 236),
            warning: Color32::from_rgb(151, 94, 12),
            warning_bg: Color32::from_rgb(255, 244, 219),
            danger: Color32::from_rgb(171, 45, 45),
            danger_bg: Color32::from_rgb(255, 232, 232),
            info: Color32::from_rgb(45, 82, 159),
            info_bg: Color32::from_rgb(230, 239, 255),
            shadow: Color32::from_black_alpha(18),
        }
    }

    pub fn dark() -> Self {
        Self {
            dark: true,
            high_contrast: false,
            bg_top: Color32::from_rgb(20, 23, 34),
            bg_bottom: Color32::from_rgb(29, 24, 39),
            surface: Color32::from_rgb(32, 36, 51),
            surface_alt: Color32::from_rgb(38, 42, 58),
            sidebar: Color32::from_rgba_premultiplied(35, 37, 53, 238),
            topbar: Color32::from_rgba_premultiplied(32, 35, 50, 242),
            text: Color32::from_rgb(238, 241, 249),
            muted: Color32::from_rgb(174, 183, 201),
            faint: Color32::from_rgb(137, 147, 165),
            border: Color32::from_rgb(57, 64, 84),
            border_strong: Color32::from_rgb(84, 94, 119),
            lavender: Color32::from_rgb(72, 60, 103),
            lavender_strong: Color32::from_rgb(91, 76, 132),
            lavender_text: Color32::from_rgb(231, 224, 255),
            coral: Color32::from_rgb(106, 65, 60),
            blue: Color32::from_rgb(52, 79, 110),
            mint: Color32::from_rgb(44, 91, 78),
            peach: Color32::from_rgb(104, 75, 52),
            accent: Color32::from_rgb(183, 166, 255),
            accent_soft: Color32::from_rgb(56, 50, 79),
            success: Color32::from_rgb(125, 220, 183),
            success_bg: Color32::from_rgb(34, 68, 57),
            warning: Color32::from_rgb(245, 197, 112),
            warning_bg: Color32::from_rgb(75, 61, 36),
            danger: Color32::from_rgb(255, 157, 157),
            danger_bg: Color32::from_rgb(83, 45, 48),
            info: Color32::from_rgb(164, 194, 255),
            info_bg: Color32::from_rgb(41, 57, 88),
            shadow: Color32::from_black_alpha(66),
        }
    }

    pub fn with_contrast(mut self, high: bool) -> Self {
        self.high_contrast = high;
        if high {
            self.border = self.border_strong;
            self.muted = self.text;
            self.sidebar = if self.dark {
                Color32::from_rgb(27, 30, 43)
            } else {
                Color32::WHITE
            };
            self.topbar = self.sidebar;
            self.surface_alt = if self.dark {
                Color32::from_rgb(24, 27, 39)
            } else {
                Color32::from_rgb(246, 248, 252)
            };
        }
        self
    }

    pub fn text_alpha(&self, alpha: u8) -> Color32 {
        Color32::from_rgba_unmultiplied(self.text.r(), self.text.g(), self.text.b(), alpha)
    }

    pub fn surface_alpha(&self, alpha: u8) -> Color32 {
        Color32::from_rgba_unmultiplied(self.surface.r(), self.surface.g(), self.surface.b(), alpha)
    }
}

pub fn apply_theme(ctx: &egui::Context, dark: bool, high_contrast: bool, reduce_motion: bool) {
    let p = palette(dark, high_contrast);
    let mut fonts = egui::FontDefinitions::default();
    let candidates = if cfg!(target_os = "windows") {
        vec![
            ("C:\\Windows\\Fonts\\segoeui.ttf", FONT_UI),
            ("C:\\Windows\\Fonts\\seguisb.ttf", FONT_BOLD),
        ]
    } else if cfg!(target_os = "macos") {
        vec![
            ("/System/Library/Fonts/SFNS.ttf", FONT_UI),
            ("/System/Library/Fonts/SFNS.ttf", FONT_BOLD),
        ]
    } else {
        vec![
            ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", FONT_UI),
            (
                "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                FONT_BOLD,
            ),
        ]
    };
    for (path, family_name) in candidates {
        if let Ok(bytes) = std::fs::read(path) {
            fonts.font_data.insert(
                family_name.to_string(),
                egui::FontData::from_owned(bytes).into(),
            );
            if family_name == FONT_UI {
                fonts
                    .families
                    .entry(FontFamily::Proportional)
                    .or_default()
                    .insert(0, family_name.to_string());
            }
            if family_name == FONT_BOLD {
                fonts.families.insert(
                    FontFamily::Name(Arc::from(FONT_BOLD)),
                    vec![FONT_BOLD.to_string(), FONT_UI.to_string()],
                );
            }
        }
    }
    // Geometric symbols and arrows are not in the text face. Load the system
    // symbol font as a fallback so icons are not rendered as empty boxes.
    #[cfg(target_os = "windows")]
    if let Ok(bytes) = std::fs::read("C:\\Windows\\Fonts\\seguisym.ttf") {
        fonts.font_data.insert(
            "gedon-symbol".to_string(),
            egui::FontData::from_owned(bytes).into(),
        );
        if let Some(family) = fonts.families.get_mut(&FontFamily::Proportional) {
            if family.len() >= 2 {
                family.insert(1, "gedon-symbol".to_string());
            } else {
                family.push("gedon-symbol".to_string());
            }
        }
        if let Some(family) = fonts
            .families
            .get_mut(&FontFamily::Name(Arc::from(FONT_BOLD)))
        {
            family.push("gedon-symbol".to_string());
        }
    }
    // Keep the default family as the last resort for glyphs that the system UI
    // font does not contain.
    ctx.set_fonts(fonts);

    let mut style = (*ctx.style()).clone();
    style.spacing.item_spacing = egui::vec2(8.0, 8.0);
    style.spacing.button_padding = egui::vec2(14.0, 9.0);
    style.spacing.interact_size = egui::vec2(36.0, 34.0);
    style.animation_time = if reduce_motion { 0.0 } else { 0.12 };
    style.text_styles = [
        (
            egui::TextStyle::Small,
            FontId::new(12.5, FontFamily::Proportional),
        ),
        (
            egui::TextStyle::Body,
            FontId::new(14.0, FontFamily::Proportional),
        ),
        (
            egui::TextStyle::Button,
            FontId::new(13.5, FontFamily::Proportional),
        ),
        (
            egui::TextStyle::Heading,
            FontId::new(24.0, FontFamily::Name(Arc::from(FONT_BOLD))),
        ),
        (
            egui::TextStyle::Monospace,
            FontId::new(12.5, FontFamily::Monospace),
        ),
    ]
    .into();
    let mut visuals = if dark {
        egui::Visuals::dark()
    } else {
        egui::Visuals::light()
    };
    visuals.panel_fill = Color32::TRANSPARENT;
    visuals.window_fill = p.surface;
    visuals.extreme_bg_color = p.surface_alt;
    visuals.faint_bg_color = p.surface_alt;
    visuals.override_text_color = Some(p.text);
    visuals.selection.bg_fill = p.lavender_strong;
    visuals.selection.stroke = Stroke::new(1.0_f32, p.lavender_text);
    visuals.window_stroke = Stroke::new(1.0_f32, p.border);
    visuals.window_corner_radius = egui::CornerRadius::same(18);
    visuals.menu_corner_radius = egui::CornerRadius::same(14);
    visuals.widgets.noninteractive.bg_fill = p.surface;
    visuals.widgets.noninteractive.weak_bg_fill = p.surface;
    visuals.widgets.noninteractive.bg_stroke = Stroke::new(1.0_f32, p.border);
    visuals.widgets.noninteractive.fg_stroke = Stroke::new(1.0_f32, p.text);
    visuals.widgets.noninteractive.corner_radius = egui::CornerRadius::same(12);
    visuals.widgets.inactive.bg_fill = p.surface_alt;
    visuals.widgets.inactive.weak_bg_fill = p.surface_alt;
    visuals.widgets.inactive.bg_stroke = Stroke::new(1.0_f32, p.border);
    visuals.widgets.inactive.fg_stroke = Stroke::new(1.0_f32, p.text);
    visuals.widgets.inactive.corner_radius = egui::CornerRadius::same(12);
    visuals.widgets.hovered.bg_fill = p.accent_soft;
    visuals.widgets.hovered.weak_bg_fill = p.accent_soft;
    visuals.widgets.hovered.bg_stroke = Stroke::new(1.0_f32, p.lavender_strong);
    visuals.widgets.hovered.fg_stroke = Stroke::new(1.0_f32, p.text);
    visuals.widgets.hovered.corner_radius = egui::CornerRadius::same(12);
    visuals.widgets.active.bg_fill = p.lavender;
    visuals.widgets.active.weak_bg_fill = p.lavender;
    visuals.widgets.active.bg_stroke = Stroke::new(1.0_f32, p.accent);
    visuals.widgets.active.fg_stroke = Stroke::new(1.0_f32, p.lavender_text);
    visuals.widgets.active.corner_radius = egui::CornerRadius::same(12);
    visuals.widgets.open.bg_fill = p.surface;
    visuals.widgets.open.weak_bg_fill = p.surface;
    visuals.widgets.open.bg_stroke = Stroke::new(1.0_f32, p.border_strong);
    visuals.widgets.open.corner_radius = egui::CornerRadius::same(12);
    visuals.hyperlink_color = p.accent;
    visuals.warn_fg_color = p.warning;
    visuals.error_fg_color = p.danger;
    style.visuals = visuals;
    ctx.set_style(style);
}

pub fn palette(dark: bool, high_contrast: bool) -> Palette {
    if dark {
        Palette::dark().with_contrast(high_contrast)
    } else {
        Palette::light().with_contrast(high_contrast)
    }
}

pub fn bold(text: impl Into<String>, size: f32, color: Color32) -> RichText {
    RichText::new(text)
        .font(FontId::new(size, FontFamily::Name(Arc::from(FONT_BOLD))))
        .color(color)
}

pub fn ui_text(text: impl Into<String>, size: f32, color: Color32) -> RichText {
    RichText::new(text)
        .font(FontId::new(size, FontFamily::Proportional))
        .color(color)
}

pub fn mono(text: impl Into<String>, size: f32, color: Color32) -> RichText {
    RichText::new(text)
        .font(FontId::new(size, FontFamily::Monospace))
        .color(color)
}

pub fn card(p: &Palette) -> egui::Frame {
    egui::Frame::new()
        .fill(p.surface)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(18))
        .inner_margin(egui::Margin::same(20))
}

pub fn soft_card(p: &Palette) -> egui::Frame {
    egui::Frame::new()
        .fill(p.surface_alt)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(14))
        .inner_margin(egui::Margin::same(14))
}

pub fn glass(p: &Palette) -> egui::Frame {
    let fill = if p.dark {
        Color32::from_rgba_unmultiplied(39, 42, 60, 250)
    } else if p.high_contrast {
        p.surface
    } else {
        Color32::from_rgba_unmultiplied(255, 255, 255, 242)
    };
    egui::Frame::new()
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, p.border))
        .corner_radius(egui::CornerRadius::same(18))
        .inner_margin(egui::Margin::same(20))
}

pub fn pill(
    ui: &mut egui::Ui,
    p: &Palette,
    text: &str,
    fg: Color32,
    bg: Color32,
) -> egui::Response {
    let galley = ui.painter().layout_no_wrap(
        text.to_owned(),
        FontId::new(11.8, FontFamily::Name(Arc::from(FONT_BOLD))),
        fg,
    );
    let desired = egui::vec2(galley.size().x + 20.0, 24.0);
    let (rect, response) = ui.allocate_exact_size(desired, egui::Sense::hover());
    ui.painter()
        .rect_filled(rect, egui::CornerRadius::same(13), bg);
    ui.painter().galley(
        egui::pos2(rect.left() + 11.0, rect.center().y - galley.size().y / 2.0),
        galley,
        fg,
    );
    let _ = p;
    response
}

pub fn status_chip(ui: &mut egui::Ui, p: &Palette, status: crate::model::DocStatus) {
    let fg = if p.dark {
        match status {
            crate::model::DocStatus::AClasser => p.warning,
            crate::model::DocStatus::AValider => p.info,
            crate::model::DocStatus::Valide => p.success,
            _ => p.muted,
        }
    } else {
        status.color()
    };
    let bg = if p.dark {
        match status {
            crate::model::DocStatus::AClasser => p.warning_bg,
            crate::model::DocStatus::AValider => p.info_bg,
            crate::model::DocStatus::Valide => p.success_bg,
            _ => p.surface_alt,
        }
    } else {
        status.tint()
    };
    pill(
        ui,
        p,
        &format!("{}  {}", status.glyph(), status.label()),
        fg,
        bg,
    );
}

pub fn tag(ui: &mut egui::Ui, p: &Palette, text: &str, accent: Option<Color32>) {
    let bg = accent.unwrap_or(p.surface_alt);
    let fg = if p.dark { p.text } else { p.text };
    pill(ui, p, text, fg, bg);
}

pub fn icon_button(ui: &mut egui::Ui, p: &Palette, glyph: &str, tip: &str) -> egui::Response {
    let response = ui.add(
        egui::Button::new(ui_text(glyph, 16.0, p.muted))
            .fill(Color32::TRANSPARENT)
            .stroke(Stroke::NONE)
            .corner_radius(egui::CornerRadius::same(10))
            .min_size(egui::vec2(34.0, 34.0)),
    );
    response.on_hover_text(tip)
}

pub fn primary_button(ui: &mut egui::Ui, p: &Palette, label: &str) -> egui::Response {
    let button = egui::Button::new(bold(label, 13.5, p.lavender_text))
        .fill(p.lavender)
        .stroke(Stroke::new(1.0_f32, p.lavender_strong))
        .corner_radius(egui::CornerRadius::same(11))
        .min_size(egui::vec2(0.0, 38.0));
    ui.add(button)
}

pub fn dark_button(ui: &mut egui::Ui, p: &Palette, label: &str) -> egui::Response {
    let fill = if p.dark {
        p.lavender
    } else {
        Color32::from_rgb(45, 41, 72)
    };
    let text = if p.dark {
        p.lavender_text
    } else {
        Color32::WHITE
    };
    let button = egui::Button::new(bold(label, 13.5, text))
        .fill(fill)
        .stroke(Stroke::new(1.0_f32, fill))
        .corner_radius(egui::CornerRadius::same(11))
        .min_size(egui::vec2(0.0, 40.0));
    ui.add(button)
}

pub fn secondary_button(ui: &mut egui::Ui, p: &Palette, label: &str) -> egui::Response {
    let button = egui::Button::new(ui_text(label, 13.5, p.text))
        .fill(p.surface)
        .stroke(Stroke::new(1.0_f32, p.border_strong))
        .corner_radius(egui::CornerRadius::same(11))
        .min_size(egui::vec2(0.0, 38.0));
    ui.add(button)
}

pub fn ghost_button(ui: &mut egui::Ui, p: &Palette, label: &str) -> egui::Response {
    ui.add(
        egui::Button::new(ui_text(label, 13.0, p.muted))
            .fill(Color32::TRANSPARENT)
            .stroke(Stroke::NONE)
            .corner_radius(egui::CornerRadius::same(9))
            .min_size(egui::vec2(0.0, 34.0)),
    )
}

pub fn section_label(ui: &mut egui::Ui, p: &Palette, label: &str) {
    ui.add_space(2.0);
    ui.label(bold(label.to_uppercase(), 10.5, p.faint));
}

pub fn divider(ui: &mut egui::Ui, p: &Palette) {
    let rect = ui.available_rect_before_wrap();
    let y = rect.top() + 4.0;
    ui.painter().line_segment(
        [egui::pos2(rect.left(), y), egui::pos2(rect.right(), y)],
        Stroke::new(1.0_f32, p.border),
    );
    ui.add_space(9.0);
}

pub fn paint_background(ctx: &egui::Context, p: &Palette) {
    let rect = ctx.screen_rect();
    let painter = ctx.layer_painter(egui::LayerId::background());
    let bands = 72;
    for i in 0..bands {
        let t = i as f32 / (bands - 1) as f32;
        let color = lerp_color(p.bg_top, p.bg_bottom, t);
        let y0 = rect.top() + rect.height() * i as f32 / bands as f32;
        let y1 = rect.top() + rect.height() * (i + 1) as f32 / bands as f32 + 1.0;
        painter.rect_filled(
            egui::Rect::from_min_max(egui::pos2(rect.left(), y0), egui::pos2(rect.right(), y1)),
            0.0,
            color,
        );
    }
    if !p.dark {
        // Very soft pastel light pools, painted under the opaque work area.
        let blobs = [
            (
                egui::pos2(rect.right() - 160.0, rect.top() + 70.0),
                260.0,
                Color32::from_rgba_unmultiplied(229, 218, 255, 26),
            ),
            (
                egui::pos2(rect.left() + 340.0, rect.bottom() - 80.0),
                300.0,
                Color32::from_rgba_unmultiplied(216, 233, 255, 22),
            ),
            (
                egui::pos2(rect.right() - 420.0, rect.bottom() - 40.0),
                220.0,
                Color32::from_rgba_unmultiplied(255, 230, 207, 20),
            ),
        ];
        for (center, radius, color) in blobs {
            for step in (0..6).rev() {
                let r = radius * (0.45 + step as f32 * 0.11);
                let alpha = (color.a() as f32 * (1.0 - step as f32 / 7.0)) as u8;
                painter.circle_filled(
                    center,
                    r,
                    Color32::from_rgba_unmultiplied(color.r(), color.g(), color.b(), alpha),
                );
            }
        }
    }
}

pub fn lerp_color(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    let f = |x: u8, y: u8| (x as f32 + (y as f32 - x as f32) * t).round() as u8;
    Color32::from_rgb(f(a.r(), b.r()), f(a.g(), b.g()), f(a.b(), b.b()))
}

pub fn draw_logo(ui: &mut egui::Ui, size: f32) {
    let (rect, _) = ui.allocate_exact_size(egui::vec2(size, size), egui::Sense::hover());
    ui.painter().rect_filled(rect, egui::CornerRadius::same((size * 0.26) as u8), Color32::from_rgb(215, 186, 255));
    ui.painter().text(rect.center(), egui::Align2::CENTER_CENTER, "G+",
        FontId::new(size * 0.46, FontFamily::Name(Arc::from(FONT_BOLD))), Color32::from_rgb(19, 32, 54));
}

pub fn set_min_width(ui: &mut egui::Ui, width: f32) {
    ui.set_min_width(width);
    ui.set_width(width);
}
