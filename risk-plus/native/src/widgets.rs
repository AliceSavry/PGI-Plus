//! Reusable painted widgets: glass cards, pastel buttons, pills, bars, nav rows.

use eframe::egui::{
    self, Align2, Color32, CornerRadius, FontId, Rect, Response, RichText, Sense, Stroke,
    StrokeKind, Ui, Vec2,
};

use crate::model::{Page, Tone};
use crate::theme::*;

#[derive(Clone, Copy, PartialEq)]
pub enum Btn {
    Primary,
    Glass,
    Ghost,
    Danger,
    Soft(Tone),
    Mint,
}

pub fn button(ui: &mut Ui, label: &str, kind: Btn) -> Response {
    let font = FontId::proportional(12.8);
    let galley = ui.painter().layout_no_wrap(label.to_string(), font.clone(), Color32::WHITE);
    let pad = if matches!(kind, Btn::Ghost) { 10.0 } else { 16.0 };
    let size = Vec2::new((galley.size().x + pad * 2.0).max(54.0), 34.0);
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
    let hovered = resp.hovered();
    let pressed = resp.is_pointer_button_down_on();
    let (fill, stroke, fg) = button_colors(kind, hovered, pressed);
    paint_glass(ui, rect, CornerRadius::same(11), fill, stroke, hovered, 0.0);
    let text_color = fg;
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        label,
        font,
        text_color,
    );
    resp.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, label));
    resp
}

fn button_colors(kind: Btn, hovered: bool, pressed: bool) -> (Color32, Color32, Color32) {
    let lift = if pressed { 0.94 } else { 1.0 };
    match kind {
        Btn::Primary => (
            if hovered { orange_dark() } else { primary() }.gamma_multiply(lift),
            rgba(255, 255, 255, 130),
            Color32::WHITE,
        ),
        Btn::Glass => (
            if hovered { rgb(0xFFF8F1) } else { rgba(255, 255, 255, 235) },
            border(),
            ink(),
        ),
        Btn::Ghost => (Color32::TRANSPARENT, Color32::TRANSPARENT, if hovered { orange_dark() } else { muted() }),
        Btn::Danger => (rose_soft(), rgba(214, 104, 143, 90), rgb(0xA93A5C)),
        Btn::Mint => (mint_soft(), rgba(53, 169, 142, 80), rgb(0x1B7A65)),
        Btn::Soft(tone) => {
            let (fg, bg) = tone_colors(tone);
            (bg, rgba(255, 255, 255, 130), fg)
        }
    }
}

/// Paints a frosted rounded surface with a soft shadow, a top gloss and a border.
pub fn paint_glass(
    ui: &Ui,
    rect: Rect,
    radius: CornerRadius,
    fill: Color32,
    stroke: Color32,
    hovered: bool,
    shadow_offset: f32,
) {
    let p = ui.painter();
    if fill.a() > 0 {
        // Two soft shadow layers; the style is glass, not glossy.
        for i in 0..2 {
            let grow = 1.0 + i as f32 * 3.0;
            p.rect_filled(
                rect.translate(Vec2::new(0.0, 2.0 + shadow_offset)).expand(grow),
                CornerRadius::same((radius.nw as f32 + grow) as u8),
                rgba(90, 76, 142, (12 - i * 5).max(2) as u8),
            );
        }
        p.rect_filled(rect, radius, fill);
        // A single, barely visible top highlight keeps buttons tactile.
        let gloss = Rect::from_min_max(rect.min, egui::pos2(rect.max.x, rect.min.y + rect.height() * 0.44));
        p.rect_filled(
            gloss.shrink(1.0),
            CornerRadius { nw: radius.nw, ne: radius.ne, sw: 0, se: 0 },
            rgba(255, 255, 255, if hovered { 20 } else { 10 }),
        );
    }
    if stroke.a() > 0 {
        p.rect_stroke(rect, radius, Stroke::new(1.0, stroke), StrokeKind::Inside);
    }
}

pub fn pill(ui: &mut Ui, text: &str, tone: Tone) -> Response {
    let (fg, bg) = tone_colors(tone);
    let font = FontId::proportional(10.5);
    let galley = ui.painter().layout_no_wrap(text.to_string(), font.clone(), fg);
    let size = Vec2::new(galley.size().x + 16.0, 20.0);
    let (rect, resp) = ui.allocate_exact_size(size, Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same(10), bg);
    ui.painter().rect_stroke(
        rect,
        CornerRadius::same(10),
        Stroke::new(1.0, rgba(255, 255, 255, 150)),
        StrokeKind::Inside,
    );
    ui.painter().text(rect.center(), Align2::CENTER_CENTER, text, font, fg);
    resp
}

pub fn dot(ui: &mut Ui, tone: Tone, size: f32) -> Response {
    let (fg, _) = tone_colors(tone);
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(size + 4.0), Sense::hover());
    ui.painter().circle_filled(rect.center(), size / 2.0, fg);
    resp
}

pub fn monogram(ui: &mut Ui, page: Page, size: f32, active: bool) {
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    let radius = CornerRadius::same((size * 0.3) as u8);
    let (bg, fg) = page_pastel(page);
    if active {
        ui.painter().rect_filled(rect, radius, bg);
        ui.painter().rect_stroke(
            rect,
            radius,
            Stroke::new(1.0, rgba(255, 255, 255, 170)),
            StrokeKind::Inside,
        );
    } else {
        ui.painter().rect_filled(rect, radius, bg.gamma_multiply(0.72));
    }
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        page.monogram(),
        FontId::proportional(size * 0.32),
        fg,
    );
}

pub fn page_pastel(page: Page) -> (Color32, Color32) {
    match page {
        Page::Dashboard => (primary_soft(), orange_dark()),
        Page::Audit => (sky_soft(), rgb(0x2F62BF)),
        Page::Risks => (peach_soft(), rgb(0xB9602F)),
        Page::Priority => (rose_soft(), rgb(0xA8436C)),
        Page::Matrix => (amber_soft(), rgb(0x94651B)),
        Page::Actions => (mint_soft(), rgb(0x1B7A65)),
        Page::Kanban => (sky_soft(), rgb(0x2F62BF)),
        Page::Duerp => (mint_soft(), rgb(0x1E7C68)),
        Page::Objectives => (violet_soft(), rgb(0x6653D9)),
        Page::Bilan => (sky_soft(), rgb(0x3568C9)),
        Page::Guide => (rgb(0xF1F4F7), rgb(0x5E6B7A)),
        Page::Dossiers => (rgb(0xEDF2F7), rgb(0x294563)),
        Page::Documents => (rose_soft(), rgb(0xA8436C)),
        Page::Ecosystem => (primary_soft(), orange_dark()),
        Page::Assistant => (violet_soft(), rgb(0x5A49D6)),
    }
}

pub fn nav_item(ui: &mut Ui, page: Page, active: bool, badge: Option<String>) -> Response {
    let width = ui.available_width();
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(width, 31.0), Sense::click());
    if active {
        ui.painter()
            .rect_filled(rect, CornerRadius::same(7), rgba(255, 238, 218, 205));
        let bar = Rect::from_min_size(rect.left_top() + Vec2::new(0.0, 4.0), Vec2::new(3.0, rect.height() - 8.0));
        ui.painter().rect_filled(bar, CornerRadius::same(2), primary());
    } else if resp.hovered() {
        ui.painter()
            .rect_filled(rect, CornerRadius::same(7), rgba(255, 255, 255, 130));
    }
    let icon_rect = Rect::from_min_size(rect.min + Vec2::new(8.0, 5.0), Vec2::splat(21.0));
    let (bg, fg) = page_pastel(page);
    if active {
        ui.painter().rect_filled(icon_rect, CornerRadius::same(6), primary());
        ui.painter()
            .text(icon_rect.center(), Align2::CENTER_CENTER, page.monogram(), FontId::proportional(8.6), Color32::WHITE);
    } else {
        ui.painter().rect_filled(icon_rect, CornerRadius::same(6), bg);
        ui.painter()
            .text(icon_rect.center(), Align2::CENTER_CENTER, page.monogram(), FontId::proportional(8.4), fg);
    }
    ui.painter().text(
        egui::pos2(rect.left() + 39.0, rect.center().y),
        Align2::LEFT_CENTER,
        page.label(),
        FontId::proportional(12.0),
        if active { ink() } else { ink_soft() },
    );
    if let Some(b) = badge {
        let font = FontId::proportional(8.8);
        let galley = ui.painter().layout_no_wrap(b.clone(), font.clone(), muted());
        let w = galley.size().x + 12.0;
        let badge_rect = Rect::from_min_size(
            egui::pos2(rect.right() - w - 7.0, rect.center().y - 8.0),
            Vec2::new(w, 16.0),
        );
        ui.painter().rect_filled(
            badge_rect,
            CornerRadius::same(8),
            if active { Color32::WHITE } else { rgba(255, 255, 255, 160) },
        );
        ui.painter().text(badge_rect.center(), Align2::CENTER_CENTER, b, font, muted());
    }
    resp
}

pub fn section_title(ui: &mut Ui, title: &str, subtitle: Option<&str>) {
    ui.label(RichText::new(title).size(19.0).color(ink()));
    if let Some(s) = subtitle {
        ui.label(RichText::new(s).size(11.8).color(muted()));
    }
}

pub fn field_label(ui: &mut Ui, text: &str) {
    ui.add_space(1.0);
    ui.label(RichText::new(text.to_uppercase()).size(9.2).color(muted()));
}

pub fn progress_bar(ui: &mut Ui, value: Option<f64>, color: Color32, height: f32) {
    let width = ui.available_width();
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, height), Sense::hover());
    ui.painter().rect_filled(rect, CornerRadius::same((height / 2.0) as u8), rgba(255, 255, 255, 180));
    let v = value.unwrap_or(0.0) as f32;
    if v > 0.0 {
        let fill = Rect::from_min_size(rect.min, Vec2::new((width * v).max(height), height));
        ui.painter().rect_filled(fill, CornerRadius::same((height / 2.0) as u8), color);
    }
}

pub fn bar_row(ui: &mut Ui, label: &str, value: Option<f64>, tone: Tone, detail: &str) {
    let (fg, _) = tone_colors(tone);
    ui.horizontal(|ui| {
        ui.allocate_ui_with_layout(
            Vec2::new(170.0, 18.0),
            egui::Layout::left_to_right(egui::Align::Center),
            |ui| {
                ui.add_space(2.0);
                ui.painter().circle_filled(
                    ui.cursor().min + Vec2::new(5.0, 8.0),
                    3.2,
                    fg,
                );
                ui.add_space(12.0);
                ui.label(RichText::new(label).size(12.0).color(ink_soft()));
            },
        );
        ui.add_space(4.0);
        let pct_text = crate::model::pct(value);
        let w = ui.available_width();
        ui.allocate_ui_with_layout(
            Vec2::new((w - 62.0).max(40.0), 18.0),
            egui::Layout::left_to_right(egui::Align::Center),
            |ui| progress_bar(ui, value, fg, 6.0),
        );
        ui.allocate_ui_with_layout(
            Vec2::new(58.0, 18.0),
            egui::Layout::right_to_left(egui::Align::Center),
            |ui| {
                ui.label(RichText::new(pct_text).size(11.5).color(fg));
                if !detail.is_empty() {
                    ui.label(RichText::new(detail).size(9.5).color(faint()));
                }
            },
        );
    });
}

pub fn card<R>(ui: &mut Ui, add: impl FnOnce(&mut Ui) -> R) -> R {
    glass_frame(16, 18, 200).show(ui, |ui| add(ui)).inner
}

pub fn card_flat<R>(ui: &mut Ui, add: impl FnOnce(&mut Ui) -> R) -> R {
    glass_frame_flat(14, 16, 172).show(ui, |ui| add(ui)).inner
}

pub fn stat_card(
    ui: &mut Ui,
    title: &str,
    value: &str,
    detail: &str,
    tone: Tone,
    page: Page,
) {
    stat_card_glyph(ui, page.monogram(), title, value, detail, tone);
}

/// A KPI card with a chosen short glyph, so dashboard signals do not all
/// borrow the same page monogram.
pub fn stat_card_glyph(
    ui: &mut Ui,
    glyph: &str,
    title: &str,
    value: &str,
    detail: &str,
    tone: Tone,
) {
    glass_frame(14, 13, 205).show(ui, |ui| {
        let w = ui.available_width();
        ui.set_max_width(w);
        ui.set_min_height(104.0);
        ui.set_width(w);
        ui.horizontal(|ui| {
            let (fg, bg) = tone_colors(tone);
            let (r, _) = ui.allocate_exact_size(Vec2::splat(30.0), Sense::hover());
            ui.painter().rect_filled(r, CornerRadius::same(8), bg);
            ui.painter().text(
                r.center(),
                Align2::CENTER_CENTER,
                glyph,
                FontId::proportional(if glyph.chars().count() > 1 { 10.5 } else { 14.0 }),
                fg,
            );
            ui.add_space(2.0);
            ui.vertical(|ui| {
                ui.label(RichText::new(title).size(11.5).color(muted()));
                ui.label(RichText::new(value).size(25.0).color(ink()));
            });
        });
        ui.add_space(4.0);
        let (_, bg) = tone_colors(tone);
        egui::Frame::new()
            .fill(bg)
            .corner_radius(CornerRadius::same(8))
            .inner_margin(egui::Margin::symmetric(8, 4))
            .show(ui, |ui| {
                ui.set_max_width((w - 16.0).max(60.0));
                ui.add(
                    egui::Label::new(RichText::new(detail).size(10.2).color(muted()))
                        .wrap()
                        .truncate(),
                );
            });
    });
}

pub fn empty_state(ui: &mut Ui, title: &str, detail: &str) {
    ui.add_space(12.0);
    ui.vertical_centered(|ui| {
        ui.label(RichText::new(title).size(14.0).color(ink_soft()));
        ui.label(RichText::new(detail).size(11.5).color(muted()));
    });
    ui.add_space(12.0);
}

pub fn hline(ui: &mut Ui) {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 1.0), Sense::hover());
    ui.painter()
        .rect_filled(rect, 0, rgba(120, 108, 170, 18));
}

pub fn spacer(ui: &mut Ui, h: f32) {
    ui.add_space(h);
}

pub fn tab_bar(ui: &mut Ui, labels: &[&str], active: &mut usize) {
    ui.horizontal(|ui| {
        for (i, label) in labels.iter().enumerate() {
            let selected = *active == i;
            let fill = if selected { primary_soft() } else { rgba(255, 255, 255, 180) };
            let fg = if selected { orange_dark() } else { muted() };
            let font = FontId::proportional(11.8);
            let galley = ui.painter().layout_no_wrap(label.to_string(), font.clone(), fg);
            let size = Vec2::new(galley.size().x + 26.0, 30.0);
            let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
            paint_glass(ui, rect, CornerRadius::same(8), fill, if selected { rgba(245,130,31,70) } else { border_soft() }, resp.hovered(), 0.0);
            ui.painter().text(rect.center(), Align2::CENTER_CENTER, *label, font, fg);
            if resp.clicked() {
                *active = i;
            }
        }
    });
}

pub fn toggle_chip(ui: &mut Ui, label: &str, selected: &mut bool, tone: Tone) -> Response {
    let (fg, bg) = tone_colors(tone);
    let font = FontId::proportional(11.2);
    let galley = ui.painter().layout_no_wrap(label.to_string(), font.clone(), fg);
    let size = Vec2::new(galley.size().x + 24.0, 28.0);
    let (rect, resp) = ui.allocate_exact_size(size, Sense::click());
    let fill = if *selected { bg } else { rgba(255, 255, 255, 150) };
    paint_glass(
        ui,
        rect,
        CornerRadius::same(9),
        fill,
        if *selected { rgba(255, 255, 255, 220) } else { border_soft() },
        resp.hovered(),
        0.0,
    );
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        label,
        font,
        if *selected { fg } else { muted() },
    );
    if resp.clicked() {
        *selected = !*selected;
    }
    resp
}

/// A compact icon-ish round action button using a text glyph or letters.
pub fn round_button(ui: &mut Ui, label: &str, tone: Tone, tooltip: &str) -> Response {
    let (fg, bg) = tone_colors(tone);
    let (rect, resp) = ui.allocate_exact_size(Vec2::splat(32.0), Sense::click());
    paint_glass(
        ui,
        rect,
        CornerRadius::same(10),
        if resp.hovered() { bg } else { rgba(255, 255, 255, 170) },
        border(),
        resp.hovered(),
        0.0,
    );
    ui.painter().text(
        rect.center(),
        Align2::CENTER_CENTER,
        label,
        FontId::proportional(12.0),
        fg,
    );
    resp.widget_info(|| egui::WidgetInfo::labeled(egui::WidgetType::Button, true, label));
    resp.on_hover_text(tooltip)
}
