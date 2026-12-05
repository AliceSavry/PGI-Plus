//! DeckCraft: a slide editor with the ArtCraft ribbon, eleven layouts, eight
//! themes, a slide sorter and a full-screen show. Reference:
//! <https://github.com/storytold/deckcraft>.

use std::time::Duration;

use eframe::egui::{
    self, Align, Align2, Color32, CornerRadius, FontId, Id, Layout, Pos2, Rect, RichText, ScrollArea, Sense, Stroke,
    StrokeKind, TextEdit, Ui, Vec2,
};
use egui::text::{LayoutJob, TextFormat};

use crate::model::{Deck, Slide};
use crate::theme::{regular, semibold, Theme};
use crate::{App, DeckTab};

const LAYOUTS: [(&str, &str); 11] = [
    ("cover", "Couverture"),
    ("bullets", "Titre et contenu"),
    ("section", "Section"),
    ("twoCols", "Deux contenus"),
    ("comparison", "Comparaison"),
    ("titleOnly", "Titre seul"),
    ("blank", "Vide"),
    ("contentCaption", "Légende"),
    ("image", "Image"),
    ("quote", "Citation"),
    ("metric", "Chiffre clé"),
];

const THEMES: [(&str, &str); 8] = [
    ("brume", "Brume"),
    ("aube", "Aube"),
    ("jardin", "Jardin"),
    ("nuit", "Minuit"),
    ("sable", "Sable"),
    ("corail", "Corail"),
    ("lavande", "Lavande"),
    ("ardoise", "Ardoise"),
];

#[derive(Clone, Copy)]
struct Palette {
    top: Color32,
    bottom: Color32,
    ink: Color32,
    muted: Color32,
    accent: Color32,
    soft: Color32,
}

fn palette(id: &str) -> Palette {
    match id {
        "aube" => Palette {
            top: Color32::from_rgb(255, 246, 240),
            bottom: Color32::from_rgb(252, 230, 235),
            ink: Color32::from_rgb(72, 53, 64),
            muted: Color32::from_rgb(148, 108, 116),
            accent: Color32::from_rgb(224, 150, 142),
            soft: Color32::from_rgb(250, 224, 218),
        },
        "jardin" => Palette {
            top: Color32::from_rgb(240, 250, 244),
            bottom: Color32::from_rgb(226, 244, 236),
            ink: Color32::from_rgb(43, 64, 56),
            muted: Color32::from_rgb(101, 133, 117),
            accent: Color32::from_rgb(126, 187, 161),
            soft: Color32::from_rgb(219, 241, 230),
        },
        "nuit" => Palette {
            top: Color32::from_rgb(41, 38, 62),
            bottom: Color32::from_rgb(26, 27, 47),
            ink: Color32::from_rgb(240, 235, 255),
            muted: Color32::from_rgb(184, 174, 214),
            accent: Color32::from_rgb(185, 157, 245),
            soft: Color32::from_rgb(62, 56, 92),
        },
        "sable" => Palette {
            top: Color32::from_rgb(255, 250, 240),
            bottom: Color32::from_rgb(248, 238, 219),
            ink: Color32::from_rgb(74, 61, 44),
            muted: Color32::from_rgb(143, 122, 92),
            accent: Color32::from_rgb(214, 173, 110),
            soft: Color32::from_rgb(246, 231, 205),
        },
        "corail" => Palette {
            top: Color32::from_rgb(255, 244, 244),
            bottom: Color32::from_rgb(255, 226, 224),
            ink: Color32::from_rgb(84, 49, 52),
            muted: Color32::from_rgb(160, 106, 106),
            accent: Color32::from_rgb(240, 143, 125),
            soft: Color32::from_rgb(255, 218, 210),
        },
        "lavande" => Palette {
            top: Color32::from_rgb(248, 244, 255),
            bottom: Color32::from_rgb(236, 229, 252),
            ink: Color32::from_rgb(58, 48, 84),
            muted: Color32::from_rgb(125, 113, 157),
            accent: Color32::from_rgb(167, 140, 240),
            soft: Color32::from_rgb(230, 222, 250),
        },
        "ardoise" => Palette {
            top: Color32::from_rgb(244, 247, 252),
            bottom: Color32::from_rgb(228, 235, 245),
            ink: Color32::from_rgb(47, 57, 76),
            muted: Color32::from_rgb(112, 124, 146),
            accent: Color32::from_rgb(126, 156, 204),
            soft: Color32::from_rgb(219, 229, 243),
        },
        _ => Palette {
            top: Color32::from_rgb(250, 247, 255),
            bottom: Color32::from_rgb(238, 246, 255),
            ink: Color32::from_rgb(48, 45, 70),
            muted: Color32::from_rgb(120, 112, 148),
            accent: Color32::from_rgb(168, 148, 232),
            soft: Color32::from_rgb(235, 229, 250),
        },
    }
}

fn lerp(a: Color32, b: Color32, t: f32) -> Color32 {
    let t = t.clamp(0.0, 1.0);
    Color32::from_rgb(
        (a.r() as f32 + (b.r() as f32 - a.r() as f32) * t) as u8,
        (a.g() as f32 + (b.g() as f32 - a.g() as f32) * t) as u8,
        (a.b() as f32 + (b.b() as f32 - a.b() as f32) * t) as u8,
    )
}

fn back(painter: &egui::Painter, rect: Rect, p: Palette) {
    let clip = painter.clip_rect().intersect(rect);
    let painter = painter.with_clip_rect(clip);
    let steps = 22;
    for i in 0..steps {
        let t = i as f32 / (steps - 1) as f32;
        let y0 = rect.top() + rect.height() * i as f32 / steps as f32;
        let y1 = rect.top() + rect.height() * (i + 1) as f32 / steps as f32 + 1.0;
        painter.rect_filled(Rect::from_min_max(Pos2::new(rect.left(), y0), Pos2::new(rect.right(), y1)), CornerRadius::ZERO, lerp(p.top, p.bottom, t));
    }
    let glow = Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 46);
    painter.circle_filled(Pos2::new(rect.right() - rect.width() * 0.12, rect.top() + rect.height() * 0.18), rect.width() * 0.23, glow);
    painter.circle_filled(Pos2::new(rect.left() + rect.width() * 0.07, rect.bottom() - rect.height() * 0.08), rect.width() * 0.17, Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 30));
    painter.rect_stroke(rect, CornerRadius::same(10), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 90)), StrokeKind::Inside);
}

fn draw_lines(painter: &egui::Painter, text: &str, rect: Rect, size: f32, color: Color32, bullet: bool, max_lines: usize) -> f32 {
    let mut y = rect.top();
    let mut count = 0;
    for line in text.lines().filter(|l| !l.trim().is_empty()) {
        if count >= max_lines || y > rect.bottom() - size {
            break;
        }
        let mut job = LayoutJob::default();
        job.wrap.max_width = rect.width() - if bullet { size * 1.1 } else { 0.0 };
        job.append(line.trim(), 0.0, TextFormat { font_id: regular(size), color, ..Default::default() });
        let galley = painter.layout_job(job);
        if bullet {
            painter.circle_filled(Pos2::new(rect.left() + size * 0.26, y + size * 0.62), size * 0.16, color);
        }
        painter.galley(Pos2::new(rect.left() + if bullet { size * 1.1 } else { 0.0 }, y), galley.clone(), color);
        y += galley.size().y + size * 0.55;
        count += 1;
    }
    y - rect.top()
}

fn draw_title(painter: &egui::Painter, text: &str, rect: Rect, size: f32, color: Color32, align: Align2) -> f32 {
    let mut job = LayoutJob::default();
    job.wrap.max_width = rect.width();
    job.append(text, 0.0, TextFormat { font_id: semibold(size), color, ..Default::default() });
    let galley = painter.layout_job(job);
    let x = match align {
        Align2::CENTER_CENTER | Align2::CENTER_TOP | Align2::CENTER_BOTTOM => rect.center().x - galley.size().x * 0.5,
        Align2::RIGHT_TOP | Align2::RIGHT_CENTER | Align2::RIGHT_BOTTOM => rect.right() - galley.size().x,
        _ => rect.left(),
    };
    painter.galley(Pos2::new(x, rect.top()), galley.clone(), color);
    galley.size().y
}

pub fn paint_deck_slide(painter: &egui::Painter, rect: Rect, slide: &Slide, theme: &str, t: &Theme, show_footer: bool, number: (usize, usize)) {
    let p = palette(theme);
    back(painter, rect, p);
    let pad = rect.width() * 0.062;
    let w = rect.width();
    let h = rect.height();
    let title_size = (w * 0.047).max(12.0);
    let body_size = (w * 0.021).max(7.0);
    let brand = (w * 0.012).max(5.0);
    painter.text(
        Pos2::new(rect.left() + pad, rect.top() + pad * 0.62),
        Align2::LEFT_CENTER,
        "PROJET PLUS",
        semibold(brand),
        Color32::from_rgba_unmultiplied(p.muted.r(), p.muted.g(), p.muted.b(), 170),
    );
    let content = Rect::from_min_max(Pos2::new(rect.left() + pad, rect.top() + h * 0.20), Pos2::new(rect.right() - pad, rect.bottom() - h * 0.10));
    match slide.layout.as_str() {
        "cover" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + h * 0.16), Align2::LEFT_TOP, "PRÉSENTATION", semibold(brand * 1.2), p.accent);
            let ty = rect.top() + h * 0.30;
            let title_rect = Rect::from_min_size(Pos2::new(rect.left() + pad, ty), Vec2::new(w - pad * 2.0, h * 0.30));
            let th = draw_title(painter, &slide.title, title_rect, (w * 0.055).max(15.0), p.ink, Align2::LEFT_TOP);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + pad, ty + th + h * 0.04), Vec2::new(w * 0.10, 3.0)), CornerRadius::same(2), p.accent);
            let body_rect = Rect::from_min_size(Pos2::new(rect.left() + pad, ty + th + h * 0.10), Vec2::new(w * 0.68, h * 0.18));
            draw_lines(painter, &slide.body, body_rect, (w * 0.021).max(8.0), p.muted, false, 3);
        }
        "section" => {
            painter.text(Pos2::new(rect.right() - pad, rect.top() + h * 0.10), Align2::RIGHT_TOP, format!("{:02}", number.0), semibold(w * 0.18), Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 40));
            draw_title(painter, &slide.title, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.38), Vec2::new(w - pad * 2.0, h * 0.2)), (w * 0.052).max(14.0), p.ink, Align2::LEFT_TOP);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.57), Vec2::new(w * 0.12, 3.0)), CornerRadius::same(2), p.accent);
            draw_lines(painter, &slide.body, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.63), Vec2::new(w * 0.6, h * 0.16)), body_size, p.muted, false, 2);
        }
        "metric" => {
            let first = slide.title.lines().next().unwrap_or("");
            draw_title(painter, first, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.24), Vec2::new(w - pad * 2.0, h * 0.25)), (w * 0.11).max(24.0), p.accent, Align2::LEFT_TOP);
            draw_lines(painter, &slide.body, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.56), Vec2::new(w * 0.72, h * 0.22)), (w * 0.023).max(8.0), p.ink, false, 3);
        }
        "quote" => {
            painter.text(Pos2::new(rect.left() + pad, rect.top() + h * 0.18), Align2::LEFT_TOP, "“", semibold(w * 0.11), Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 110));
            draw_title(painter, &slide.title, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.36), Vec2::new(w - pad * 2.0, h * 0.26)), (w * 0.034).max(11.0), p.ink, Align2::LEFT_TOP);
            painter.text(Pos2::new(rect.left() + pad, rect.top() + h * 0.72), Align2::LEFT_TOP, &slide.body, regular((w * 0.018).max(7.5)), p.muted);
        }
        "twoCols" | "comparison" => {
            draw_title(painter, &slide.title, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.13), Vec2::new(w - pad * 2.0, h * 0.16)), title_size, p.ink, Align2::LEFT_TOP);
            let lines: Vec<&str> = slide.body.lines().filter(|l| !l.trim().is_empty()).collect();
            let mid = if lines.is_empty() { 0 } else { (lines.len() + 1) / 2 };
            let col_w = (w - pad * 2.0 - w * 0.03) / 2.0;
            for col in 0..2 {
                let x = rect.left() + pad + col as f32 * (col_w + w * 0.03);
                let card = Rect::from_min_size(Pos2::new(x, rect.top() + h * 0.33), Vec2::new(col_w, h * 0.52));
                if slide.layout == "comparison" {
                    painter.rect_filled(card, CornerRadius::same(9), Color32::from_rgba_unmultiplied(255, 255, 255, if theme == "nuit" { 18 } else { 110 }));
                }
                let part = if col == 0 { &lines[..mid] } else { &lines[mid..] };
                let text = part.join("\n");
                draw_lines(painter, &text, card.shrink(if slide.layout == "comparison" { w * 0.018 } else { 0.0 }), body_size, p.muted, true, 6);
            }
        }
        "titleOnly" => {
            let tr = Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.36), Vec2::new(w - pad * 2.0, h * 0.28));
            draw_title(painter, &slide.title, tr, (w * 0.055).max(15.0), p.ink, Align2::LEFT_TOP);
            draw_lines(painter, &slide.body, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.58), Vec2::new(w * 0.7, h * 0.12)), body_size, p.muted, false, 2);
        }
        "blank" => {
            if !slide.title.trim().is_empty() {
                painter.text(Pos2::new(rect.left() + pad, rect.top() + h * 0.2), Align2::LEFT_TOP, &slide.title, semibold(body_size), p.muted);
            }
        }
        "contentCaption" | "image" => {
            draw_title(painter, &slide.title, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.12), Vec2::new(w - pad * 2.0, h * 0.14)), title_size * 0.9, p.ink, Align2::LEFT_TOP);
            let img = Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.28), Vec2::new(w - pad * 2.0, h * 0.48));
            for i in 0..18 {
                let tt = i as f32 / 17.0;
                painter.rect_filled(
                    Rect::from_min_max(
                        Pos2::new(img.left(), img.top() + img.height() * i as f32 / 18.0),
                        Pos2::new(img.right(), img.top() + img.height() * (i + 1) as f32 / 18.0 + 1.0),
                    ),
                    CornerRadius::ZERO,
                    lerp(p.soft, Color32::from_rgba_unmultiplied(p.accent.r(), p.accent.g(), p.accent.b(), 110), tt),
                );
            }
            painter.rect_stroke(img, CornerRadius::same(8), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 140)), StrokeKind::Inside);
            painter.text(img.center(), Align2::CENTER_CENTER, "Zone image", regular((w * 0.014).max(6.0)), p.muted);
            draw_lines(painter, &slide.body, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.79), Vec2::new(w - pad * 2.0, h * 0.10)), body_size * 0.9, p.muted, false, 2);
        }
        _ => {
            draw_title(painter, &slide.title, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.16), Vec2::new(w - pad * 2.0, h * 0.18)), title_size, p.ink, Align2::LEFT_TOP);
            draw_lines(painter, &slide.body, Rect::from_min_size(Pos2::new(rect.left() + pad, rect.top() + h * 0.34), Vec2::new(w - pad * 2.0, h * 0.50)), body_size, p.muted, true, 7);
        }
    }
    if show_footer {
        painter.text(
            Pos2::new(rect.left() + pad, rect.bottom() - h * 0.035),
            Align2::LEFT_BOTTOM,
            format!("{} / {}", number.0, number.1),
            regular(brand),
            Color32::from_rgba_unmultiplied(p.muted.r(), p.muted.g(), p.muted.b(), 150),
        );
    }
    let _ = t;
}

fn mini_layout(painter: &egui::Painter, rect: Rect, layout: &str, p: Palette) {
    painter.rect_filled(rect, CornerRadius::same(4), p.top);
    let ink = Color32::from_rgba_unmultiplied(p.ink.r(), p.ink.g(), p.ink.b(), 180);
    let acc = p.accent;
    let w = rect.width();
    let h = rect.height();
    match layout {
        "cover" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.36), Vec2::new(w * 0.5, 3.0)), CornerRadius::same(1), ink);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.5), Vec2::new(w * 0.3, 2.0)), CornerRadius::same(1), p.muted);
        }
        "section" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.45), Vec2::new(w * 0.55, 3.0)), CornerRadius::same(1), ink);
        }
        "metric" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.3), Vec2::new(w * 0.32, 7.0)), CornerRadius::same(2), acc);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.62), Vec2::new(w * 0.55, 2.0)), CornerRadius::same(1), p.muted);
        }
        "quote" => {
            painter.text(Pos2::new(rect.left() + 5.0, rect.top() + 2.0), Align2::LEFT_TOP, "“", semibold(16.0), acc);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.58), Vec2::new(w * 0.6, 2.0)), CornerRadius::same(1), p.muted);
        }
        "twoCols" | "comparison" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.55), Vec2::new(w * 0.36, 2.0)), CornerRadius::same(1), p.muted);
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + w * 0.53, rect.top() + h * 0.55), Vec2::new(w * 0.36, 2.0)), CornerRadius::same(1), p.muted);
        }
        "image" | "contentCaption" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.3), Vec2::new(w - 10.0, h * 0.42)), CornerRadius::same(2), p.soft);
        }
        "blank" => {}
        "titleOnly" => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + w * 0.2, rect.top() + h * 0.45), Vec2::new(w * 0.6, 2.0)), CornerRadius::same(1), ink);
        }
        _ => {
            painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 5.0, rect.top() + h * 0.22), Vec2::new(w * 0.5, 2.5)), CornerRadius::same(1), ink);
            for i in 0..3 {
                painter.circle_filled(Pos2::new(rect.left() + 7.0, rect.top() + h * (0.46 + i as f32 * 0.14)), 1.4, acc);
                painter.rect_filled(Rect::from_min_size(Pos2::new(rect.left() + 11.0, rect.top() + h * (0.46 + i as f32 * 0.14) - 1.0), Vec2::new(w * 0.55, 1.6)), CornerRadius::same(1), p.muted);
            }
        }
    }
}

fn theme_swatch(ui: &mut Ui, id: &str, label: &str, selected: bool) -> bool {
    let p = palette(id);
    let (rect, resp) = ui.allocate_exact_size(Vec2::new(64.0, 34.0), Sense::click());
    for i in 0..10 {
        let t = i as f32 / 9.0;
        ui.painter().rect_filled(
            Rect::from_min_max(Pos2::new(rect.left(), rect.top() + 14.0 * t), Pos2::new(rect.right(), rect.top() + 14.0 * (t + 0.1) + 1.0)),
            CornerRadius::ZERO,
            lerp(p.top, p.bottom, t),
        );
    }
    ui.painter().text(Pos2::new(rect.center().x, rect.bottom() - 6.0), Align2::CENTER_CENTER, truncate(label, 8), regular(6.8), p.ink);
    if selected {
        ui.painter().rect_stroke(rect, CornerRadius::same(5), Stroke::new(1.8, p.accent), StrokeKind::Inside);
    }
    resp.on_hover_text(label).clicked()
}

fn tool(ui: &mut Ui, t: &Theme, label: &str, active: bool, tip: &str) -> bool {
    ui.add(
        egui::Button::new(RichText::new(label).font(semibold(9.8)).color(if active { t.accent.ink } else { t.ink }))
            .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 230) } else { Color32::TRANSPARENT })
            .stroke(Stroke::new(1.0, if active { t.accent.deep.gamma_multiply(0.5) } else { Color32::TRANSPARENT }))
            .corner_radius(CornerRadius::same(7))
            .min_size(Vec2::new(26.0, 25.0)),
    )
    .on_hover_text(tip)
    .clicked()
}

fn text_tool(ui: &mut Ui, t: &Theme, label: &str, tip: &str) -> bool {
    ui.add(
        egui::Button::new(RichText::new(label).font(regular(9.3)).color(t.ink))
            .fill(Color32::from_rgba_unmultiplied(255, 255, 255, 120))
            .stroke(Stroke::new(1.0, t.line))
            .corner_radius(CornerRadius::same(6))
            .min_size(Vec2::new(24.0, 24.0)),
    )
    .on_hover_text(tip)
    .clicked()
}

fn sep(ui: &mut Ui, t: &Theme) {
    let (r, _) = ui.allocate_exact_size(Vec2::new(1.0, 30.0), Sense::hover());
    ui.painter().line_segment([r.center_top(), r.center_bottom()], Stroke::new(1.0, t.line));
    ui.add_space(5.0);
}

fn group_label(ui: &mut Ui, t: &Theme, text: &str) {
    ui.label(RichText::new(text).font(regular(7.4)).color(t.faint));
}

impl App {
    pub fn deckcraft_view(&mut self, ui: &mut Ui, t: &Theme) {
        if self.ws.decks.is_empty() {
            self.new_deck();
        }
        if !self.ws.decks.iter().any(|d| d.id == self.ws.selected_deck_id) {
            self.ws.selected_deck_id = self.ws.decks[0].id.clone();
        }
        let Some(deck) = self.ws.decks.iter().find(|d| d.id == self.ws.selected_deck_id).cloned() else { return };
        self.deck.slide = self.deck.slide.min(deck.slides.len().saturating_sub(1));

        ui.horizontal(|ui| {
            ui.vertical(|ui| {
                ui.label(RichText::new("Deckcraft").font(semibold(23.0)).color(t.ink));
                ui.label(
                    RichText::new("Présentations · dispositions, thèmes, notes et diaporama, dans l'esprit d'ArtCraft DeckCraft.")
                        .font(regular(10.0))
                        .color(t.muted),
                );
            });
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                if text_tool(ui, t, "Diaporama", "Lancer le diaporama (F5)") {
                    self.deck.presenting = true;
                    self.deck.black = false;
                }
                if text_tool(ui, t, "Exporter", "Exporter le plan du deck dans exports/") {
                    self.deck_export(&deck);
                }
                if text_tool(ui, t, "Modèles", "Partir d'un modèle de présentation") {
                    self.templates_kind = crate::TemplateKind::Deck;
                    self.modal = crate::ModalKind::Templates;
                }
                if text_tool(ui, t, "Nouvelle", "Créer une présentation") {
                    self.new_deck();
                }
                let mut title = deck.title.clone();
                let resp = ui.add(TextEdit::singleline(&mut title).font(semibold(10.5)).desired_width(190.0).text_color(t.ink));
                if resp.changed() {
                    if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                        d.title = title;
                        self.mark_changed();
                    }
                }
            });
        });
        ui.add_space(5.0);
        let ribbon = Rect::from_min_size(ui.cursor().min, Vec2::new(ui.available_width(), 96.0));
        ui.painter().rect_filled(ribbon, CornerRadius::same(14), Color32::from_rgba_unmultiplied(255, 255, 255, 168));
        ui.painter().rect_stroke(ribbon, CornerRadius::same(14), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(ribbon.shrink2(Vec2::new(10.0, 6.0)), |ui| {
            ui.horizontal(|ui| {
                for (tab, label) in [(DeckTab::Home, "Accueil"), (DeckTab::Insert, "Insertion"), (DeckTab::SlideShow, "Diaporama"), (DeckTab::View, "Affichage")] {
                    let active = self.deck.tab == tab;
                    let resp = ui.add(
                        egui::Button::new(
                            RichText::new(label)
                                .font(if active { semibold(10.0) } else { regular(10.0) })
                                .color(if active { t.accent.ink } else { t.muted }),
                        )
                        .fill(if active { Color32::from_rgba_unmultiplied(255, 255, 255, 220) } else { Color32::TRANSPARENT })
                        .stroke(Stroke::new(1.0, Color32::TRANSPARENT))
                        .corner_radius(CornerRadius::same(7))
                        .min_size(Vec2::new(66.0, 22.0)),
                    );
                    if resp.clicked() {
                        self.deck.tab = tab;
                    }
                    if active {
                        let r = resp.rect;
                        ui.painter().line_segment(
                            [Pos2::new(r.left() + 13.0, r.bottom() + 3.0), Pos2::new(r.right() - 13.0, r.bottom() + 3.0)],
                            Stroke::new(2.0, t.accent.deep),
                        );
                    }
                }
                ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                    ui.label(RichText::new(format!("{} diapositive(s)", deck.slides.len())).font(regular(8.2)).color(t.faint));
                });
            });
            ui.add_space(2.0);
            ui.horizontal(|ui| match self.deck.tab {
                DeckTab::Home => self.deck_ribbon_home(ui, t, &deck),
                DeckTab::Insert => self.deck_ribbon_insert(ui, t, &deck),
                DeckTab::SlideShow => self.deck_ribbon_show(ui, t, &deck),
                DeckTab::View => self.deck_ribbon_view(ui, t, &deck),
            });
        });
        ui.add_space(7.0);

        let bottom = 30.0;
        let body_h = (ui.available_height() - bottom).max(180.0);
        if self.deck.sorter {
            self.deck_sorter(ui, t, &deck, body_h);
        } else {
            let left = ui.cursor().min.x;
            let right_limit = ui.clip_rect().right().min(left + ui.available_width());
            let total_w = (right_limit - left).max(300.0);
            let (row, _) = ui.allocate_exact_size(Vec2::new(total_w, body_h), Sense::hover());
            let inspector_w = 232.0f32.min(total_w * 0.28);
            let thumbs_w = 146.0f32.min(total_w * 0.18);
            let gap = 9.0;
            let thumbs_rect = Rect::from_min_size(row.min, Vec2::new(thumbs_w, body_h));
            let canvas_rect = Rect::from_min_max(
                Pos2::new(thumbs_rect.right() + gap, row.top()),
                Pos2::new(row.right() - inspector_w - gap, row.bottom()),
            );
            let insp_rect = Rect::from_min_max(Pos2::new(row.right() - inspector_w, row.top()), Pos2::new(row.right(), row.bottom()));
            ui.scope_builder(egui::UiBuilder::new().max_rect(thumbs_rect).layout(Layout::top_down(Align::Min)), |ui| {
                self.deck_thumbs(ui, t, &deck);
            });
            ui.scope_builder(egui::UiBuilder::new().max_rect(canvas_rect).layout(Layout::top_down(Align::Min)), |ui| {
                self.deck_canvas(ui, t, &deck);
            });
            ui.scope_builder(egui::UiBuilder::new().max_rect(insp_rect).layout(Layout::top_down(Align::Min)), |ui| {
                self.deck_inspector(ui, t, &deck);
            });
        }
        ui.add_space(4.0);
        ui.horizontal(|ui| {
            ui.label(RichText::new("● Prêt", ).font(regular(8.2)).color(t.faint));
            ui.label(RichText::new(format!("Diapositive {} / {}", self.deck.slide + 1, deck.slides.len())).font(regular(8.2)).color(t.faint));
            ui.with_layout(Layout::right_to_left(Align::Center), |ui| {
                ui.label(RichText::new(format!("Thème {} · {} · 16:9", theme_label(&deck.theme), transition_label(&deck.transition))).font(regular(8.0)).color(t.faint));
            });
        });
    }

    fn deck_ribbon_home(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        group_label(ui, t, "Nouvelle diapositive");
        ui.add_space(2.0);
        if text_tool(ui, t, "+ Diapositive", "Ajouter une diapositive") {
            self.deck_add(deck, "bullets");
        }
        if text_tool(ui, t, "Dupliquer", "Dupliquer la diapositive") {
            if let Some(s) = deck.slides.get(self.deck.slide) {
                self.deck_duplicate(deck, &s.id);
            }
        }
        sep(ui, t);
        group_label(ui, t, "Dispositions");
        ui.add_space(2.0);
        for (id, label) in LAYOUTS {
            let selected = deck.slides.get(self.deck.slide).map(|s| s.layout == id).unwrap_or(false);
            let p = palette(&deck.theme);
            let (rect, resp) = ui.allocate_exact_size(Vec2::new(46.0, 32.0), Sense::click());
            mini_layout(ui.painter(), rect, id, p);
            if selected {
                ui.painter().rect_stroke(rect, CornerRadius::same(4), Stroke::new(1.6, t.accent.ink), StrokeKind::Inside);
            }
            if resp.clicked() {
                self.deck_set_layout(deck, id);
            }
            resp.on_hover_text(label);
        }
        sep(ui, t);
        group_label(ui, t, "Thème");
        ui.add_space(2.0);
        for (id, label) in THEMES.iter().take(4) {
            if theme_swatch(ui, id, label, deck.theme == *id) {
                if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                    d.theme = (*id).into();
                    self.mark_changed();
                }
            }
        }
        ui.label(RichText::new("Tous les thèmes dans le panneau →").font(regular(7.6)).color(t.faint));
    }

    fn deck_ribbon_insert(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        group_label(ui, t, "Contenu");
        ui.add_space(2.0);
        if text_tool(ui, t, "Zone image", "Nouvelle diapositive avec image") {
            self.deck_add(deck, "image");
        }
        if text_tool(ui, t, "Comparaison", "Nouvelle diapositive de comparaison") {
            self.deck_add(deck, "comparison");
        }
        if text_tool(ui, t, "Citation", "Nouvelle diapositive de citation") {
            self.deck_add(deck, "quote");
        }
        if text_tool(ui, t, "Chiffre clé", "Nouvelle diapositive de chiffre clé") {
            self.deck_add(deck, "metric");
        }
        if text_tool(ui, t, "Section", "Nouvelle diapositive de section") {
            self.deck_add(deck, "section");
        }
        sep(ui, t);
        group_label(ui, t, "Texte");
        ui.add_space(2.0);
        if text_tool(ui, t, "Insérer un saut", "Ajouter une ligne vide au contenu") {
            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                if let Some(s) = d.slides.get_mut(self.deck.slide) {
                    if !s.body.ends_with('\n') {
                        s.body.push('\n');
                    }
                    self.mark_changed();
                }
            }
        }
        if text_tool(ui, t, "Notes", "Afficher ou masquer les notes du présentateur") {
            self.deck.notes = !self.deck.notes;
        }
        sep(ui, t);
        group_label(ui, t, "Depuis un modèle");
        ui.add_space(2.0);
        if text_tool(ui, t, "Modèles de deck", "Ouvrir la galerie Deckcraft") {
            self.templates_kind = crate::TemplateKind::Deck;
            self.modal = crate::ModalKind::Templates;
        }
    }

    fn deck_ribbon_show(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        group_label(ui, t, "Diaporama");
        ui.add_space(2.0);
        if text_tool(ui, t, "À partir du début", "Lancer depuis la première diapositive") {
            self.deck.slide = 0;
            self.deck.presenting = true;
            self.deck.black = false;
        }
        if text_tool(ui, t, "Dès cette diapositive", "Lancer depuis la diapositive active") {
            self.deck.presenting = true;
            self.deck.black = false;
        }
        if tool(ui, t, "Notes", self.deck.notes, "Afficher les notes en présentation") {
            self.deck.notes = !self.deck.notes;
        }
        sep(ui, t);
        group_label(ui, t, "Transition");
        ui.add_space(2.0);
        for (id, label) in [("none", "Aucune"), ("fade", "Fondu"), ("slide", "Glissement"), ("zoom", "Zoom")] {
            if text_tool(ui, t, label, "Transition entre les diapositives") {
                if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                    d.transition = id.into();
                    self.mark_changed();
                }
            }
        }
        sep(ui, t);
        if text_tool(ui, t, "Mode présentateur", "Ouvrir les notes du présentateur") {
            self.deck.notes = true;
            self.deck.presenting = true;
        }
    }

    fn deck_ribbon_view(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        group_label(ui, t, "Vues");
        ui.add_space(2.0);
        if tool(ui, t, "Normal", !self.deck.sorter, "Édition de la diapositive") {
            self.deck.sorter = false;
        }
        if tool(ui, t, "Trieuse", self.deck.sorter, "Toutes les diapositives en grille") {
            self.deck.sorter = true;
        }
        if tool(ui, t, "Notes", self.deck.notes, "Afficher le volet des notes") {
            self.deck.notes = !self.deck.notes;
        }
        sep(ui, t);
        group_label(ui, t, "Zoom");
        ui.add_space(2.0);
        if text_tool(ui, t, "−", "Réduire") {
            self.deck.zoom = (self.deck.zoom - 0.1).clamp(0.7, 1.2);
        }
        ui.label(RichText::new(format!("{:.0} %", self.deck.zoom * 100.0)).font(regular(9.0)).color(t.muted));
        if text_tool(ui, t, "+", "Agrandir") {
            self.deck.zoom = (self.deck.zoom + 0.1).clamp(0.7, 1.2);
        }
        sep(ui, t);
        group_label(ui, t, "Organisation");
        ui.add_space(2.0);
        if text_tool(ui, t, "Monter", "Déplacer la diapositive avant") {
            self.deck_move(deck, -1);
        }
        if text_tool(ui, t, "Descendre", "Déplacer la diapositive après") {
            self.deck_move(deck, 1);
        }
        if text_tool(ui, t, "Supprimer", "Supprimer la diapositive") {
            if let Some(s) = deck.slides.get(self.deck.slide) {
                self.deck_delete(deck, &s.id);
            }
        }
    }

    fn deck_thumbs(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        let rect = ui.max_rect();
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(rect.shrink(7.0), |ui| {
            ScrollArea::vertical().id_salt("deck_thumbs").auto_shrink([false, false]).show(ui, |ui| {
                for (i, slide) in deck.slides.iter().enumerate() {
                    let active = i == self.deck.slide;
                    let (r, resp) = ui.allocate_exact_size(Vec2::new(ui.available_width(), 76.0), Sense::click());
                    let sr = Rect::from_min_size(Pos2::new(r.left() + 4.0, r.top() + 3.0), Vec2::new(128.0, 62.0));
                    let p = palette(&deck.theme);
                    back(ui.painter(), sr, p);
                    ui.painter().text(Pos2::new(sr.left() + 7.0, sr.top() + 7.0), Align2::LEFT_TOP, format!("{:02}", i + 1), regular(6.5), Color32::from_rgba_unmultiplied(p.muted.r(), p.muted.g(), p.muted.b(), 200));
                    let mut job = LayoutJob::default();
                    job.wrap.max_width = sr.width() - 14.0;
                    job.append(&truncate(&slide.title, 36), 0.0, TextFormat { font_id: semibold(7.4), color: p.ink, ..Default::default() });
                    let galley = ui.painter().layout_job(job);
                    ui.painter().galley(Pos2::new(sr.left() + 7.0, sr.top() + 18.0), galley, p.ink);
                    let body_line = slide.body.lines().next().unwrap_or("");
                    ui.painter().text(Pos2::new(sr.left() + 7.0, sr.bottom() - 7.0), Align2::LEFT_BOTTOM, truncate(body_line, 30), regular(5.6), Color32::from_rgba_unmultiplied(p.muted.r(), p.muted.g(), p.muted.b(), 210));
                    if active {
                        ui.painter().rect_stroke(sr, CornerRadius::same(4), Stroke::new(2.0, t.accent.ink), StrokeKind::Inside);
                    } else if resp.hovered() {
                        ui.painter().rect_stroke(sr, CornerRadius::same(4), Stroke::new(1.5, t.accent.deep), StrokeKind::Inside);
                    }
                    if resp.clicked() {
                        self.deck.slide = i;
                        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                            d.selected_slide_id = slide.id.clone();
                        }
                    }
                }
                ui.add_space(3.0);
                if text_tool(ui, t, "+ Ajouter", "Ajouter une diapositive") {
                    self.deck_add(deck, "bullets");
                }
            });
        });
    }

    fn deck_canvas(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        let rect = ui.max_rect();
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(244, 246, 252, 190));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        let avail = rect.shrink(20.0);
        let scale = (avail.width() / 16.0).min(avail.height() / 9.0) * self.deck.zoom;
        let size = Vec2::new(16.0 * scale, 9.0 * scale);
        let sr = Rect::from_center_size(rect.center(), size);
        if let Some(slide) = deck.slides.get(self.deck.slide) {
            paint_deck_slide(ui.painter(), sr, slide, &deck.theme, t, true, (self.deck.slide + 1, deck.slides.len()));
            ui.painter().rect_stroke(sr, CornerRadius::same(10), Stroke::new(1.0, Color32::from_rgba_unmultiplied(255, 255, 255, 120)), StrokeKind::Inside);
        }
        if self.deck.notes {
            if let Some(slide) = deck.slides.get(self.deck.slide) {
                let notes = Rect::from_min_max(Pos2::new(rect.left() + 14.0, sr.bottom() + 8.0), Pos2::new(rect.right() - 14.0, rect.bottom() - 8.0));
                if notes.height() > 14.0 {
                    ui.painter().rect_filled(notes, CornerRadius::same(8), Color32::from_rgba_unmultiplied(255, 255, 255, 160));
                    ui.painter().text(Pos2::new(notes.left() + 9.0, notes.top() + 6.0), Align2::LEFT_TOP, "Notes du présentateur", semibold(7.6), t.faint);
                    let mut job = LayoutJob::default();
                    job.wrap.max_width = notes.width() - 18.0;
                    job.append(&slide.notes, 0.0, TextFormat { font_id: regular(8.2), color: t.muted, ..Default::default() });
                    let galley = ui.painter().layout_job(job);
                    ui.painter().galley(Pos2::new(notes.left() + 9.0, notes.top() + 18.0), galley, t.muted);
                }
            }
        }
    }

    fn deck_inspector(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck) {
        let rect = ui.max_rect();
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 168));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(rect.shrink(9.0), |ui| {
            ui.set_clip_rect(ui.clip_rect().intersect(rect.shrink(9.0)));
            ScrollArea::vertical().id_salt("deck_inspector").auto_shrink([false, false]).show(ui, |ui| {
                ui.label(RichText::new("Diapositive").font(semibold(10.5)).color(t.ink));
                let Some(slide) = deck.slides.get(self.deck.slide).cloned() else {
                    ui.label(RichText::new("Aucune diapositive.").font(regular(9.0)).color(t.faint));
                    return;
                };
                ui.add_space(3.0);
                ui.label(RichText::new("Disposition").font(regular(8.0)).color(t.muted));
                egui::ComboBox::from_id_salt("deck_layout")
                    .width(ui.available_width())
                    .selected_text(layout_label(&slide.layout))
                    .show_ui(ui, |ui| {
                        for (id, label) in LAYOUTS {
                            if ui.selectable_label(slide.layout == id, label).clicked() {
                                self.deck_set_layout(deck, id);
                            }
                        }
                    });
                ui.add_space(5.0);
                ui.label(RichText::new("Titre").font(regular(8.0)).color(t.muted));
                let mut title = slide.title.clone();
                if ui.add(TextEdit::multiline(&mut title).desired_rows(2).desired_width(f32::INFINITY)).changed() {
                    self.deck_update(deck, |s| s.title = title);
                }
                ui.add_space(5.0);
                ui.label(RichText::new("Contenu").font(regular(8.0)).color(t.muted));
                let mut body = slide.body.clone();
                if ui.add(TextEdit::multiline(&mut body).desired_rows(6).desired_width(f32::INFINITY)).changed() {
                    self.deck_update(deck, |s| s.body = body);
                }
                ui.add_space(5.0);
                ui.label(RichText::new("Notes du présentateur").font(regular(8.0)).color(t.muted));
                let mut notes = slide.notes.clone();
                if ui.add(TextEdit::multiline(&mut notes).desired_rows(3).desired_width(f32::INFINITY)).changed() {
                    self.deck_update(deck, |s| s.notes = notes);
                }
                ui.add_space(6.0);
                ui.separator();
                ui.label(RichText::new("Transition du deck").font(regular(8.0)).color(t.muted));
                egui::ComboBox::from_id_salt("deck_transition")
                    .width(ui.available_width())
                    .selected_text(transition_label(&deck.transition))
                    .show_ui(ui, |ui| {
                        for (id, label) in [("none", "Aucune"), ("fade", "Fondu"), ("slide", "Glissement"), ("zoom", "Zoom")] {
                            if ui.selectable_label(deck.transition == id, label).clicked() {
                                if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                    d.transition = id.into();
                                    self.mark_changed();
                                }
                            }
                        }
                    });
                ui.add_space(6.0);
                ui.horizontal(|ui| {
                    if text_tool(ui, t, "Dupliquer", "Dupliquer la diapositive") {
                        self.deck_duplicate(deck, &slide.id);
                    }
                    if text_tool(ui, t, "Supprimer", "Supprimer la diapositive") {
                        self.deck_delete(deck, &slide.id);
                    }
                });
                ui.add_space(8.0);
                ui.label(RichText::new("Thème").font(regular(8.0)).color(t.muted));
                ui.horizontal_wrapped(|ui| {
                    for (id, label) in THEMES {
                        if theme_swatch(ui, id, label, deck.theme == id) {
                            if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
                                d.theme = id.into();
                                self.mark_changed();
                            }
                        }
                    }
                });
            });
        });
    }

    fn deck_sorter(&mut self, ui: &mut Ui, t: &Theme, deck: &Deck, height: f32) {
        let (rect, _) = ui.allocate_exact_size(Vec2::new(ui.available_width(), height), Sense::hover());
        ui.painter().rect_filled(rect, CornerRadius::same(12), Color32::from_rgba_unmultiplied(255, 255, 255, 150));
        ui.painter().rect_stroke(rect, CornerRadius::same(12), Stroke::new(1.0, t.line), StrokeKind::Inside);
        ui.allocate_ui_at_rect(rect.shrink(12.0), |ui| {
            ui.label(RichText::new("Trieuse de diapositives").font(semibold(11.0)).color(t.ink));
            ui.add_space(4.0);
            ScrollArea::vertical().id_salt("deck_sorter").auto_shrink([false, false]).show(ui, |ui| {
                let cols = ((ui.available_width() / 210.0).floor() as usize).max(1);
                let mut i = 0;
                while i < deck.slides.len() {
                    ui.horizontal(|ui| {
                        for j in 0..cols {
                            let idx = i + j;
                            if idx >= deck.slides.len() {
                                continue;
                            }
                            let slide = &deck.slides[idx];
                            let (r, resp) = ui.allocate_exact_size(Vec2::new(196.0, 116.0), Sense::click());
                            let sr = Rect::from_min_size(r.min, Vec2::new(196.0, 110.0));
                            paint_deck_slide(ui.painter(), sr, slide, &deck.theme, t, true, (idx + 1, deck.slides.len()));
                            if idx == self.deck.slide {
                                ui.painter().rect_stroke(sr, CornerRadius::same(6), Stroke::new(2.0, t.accent.ink), StrokeKind::Inside);
                            }
                            if resp.clicked() {
                                self.deck.slide = idx;
                            }
                            if resp.double_clicked() {
                                self.deck.slide = idx;
                                self.deck.sorter = false;
                            }
                        }
                    });
                    i += cols;
                }
            });
        });
    }

    fn deck_add(&mut self, deck: &Deck, layout: &str) {
        self.snapshot();
        let mut s = Slide::new(layout);
        s.title = match layout {
            "cover" => "Titre de la présentation".into(),
            "section" => "Nouvelle partie".into(),
            "metric" => "42 %".into(),
            "quote" => "« Une idée à retenir. »".into(),
            _ => "Titre de la diapositive".into(),
        };
        s.body = match layout {
            "metric" => "Ce que le chiffre raconte, en une phrase.".into(),
            "quote" => "Auteur de la citation".into(),
            "cover" => "Sous-titre et contexte de la présentation.".into(),
            "blank" => String::new(),
            _ => "Premier point\nDeuxième point\nTroisième point".into(),
        };
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            let at = (self.deck.slide + 1).min(d.slides.len());
            d.slides.insert(at, s.clone());
            d.selected_slide_id = s.id.clone();
            d.updated_at = crate::model::now_ms();
            self.deck.slide = at;
        }
        self.mark_changed();
    }

    fn deck_set_layout(&mut self, deck: &Deck, layout: &str) {
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            if let Some(s) = d.slides.get_mut(self.deck.slide) {
                s.layout = layout.into();
                self.mark_changed();
            }
        }
    }

    fn deck_update(&mut self, deck: &Deck, f: impl FnOnce(&mut Slide)) {
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            if let Some(s) = d.slides.get_mut(self.deck.slide) {
                f(s);
                d.updated_at = crate::model::now_ms();
                self.mark_changed();
            }
        }
    }

    fn deck_duplicate(&mut self, deck: &Deck, id: &str) {
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            if let Some(pos) = d.slides.iter().position(|s| s.id == id) {
                let mut copy = d.slides[pos].clone();
                copy.id = crate::model::new_id("s");
                d.slides.insert(pos + 1, copy);
                d.updated_at = crate::model::now_ms();
                self.deck.slide = pos + 1;
            }
        }
        self.mark_changed();
    }

    fn deck_delete(&mut self, deck: &Deck, id: &str) {
        if deck.slides.len() <= 1 {
            self.toast("Une présentation garde au moins une diapositive.");
            return;
        }
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            d.slides.retain(|s| s.id != id);
            d.updated_at = crate::model::now_ms();
            d.selected_slide_id = d.slides.first().map(|s| s.id.clone()).unwrap_or_default();
            self.deck.slide = self.deck.slide.min(d.slides.len() - 1);
        }
        self.mark_changed();
    }

    fn deck_move(&mut self, deck: &Deck, delta: i32) {
        let to = self.deck.slide as i32 + delta;
        if to < 0 || to >= deck.slides.len() as i32 {
            return;
        }
        self.snapshot();
        if let Some(d) = self.ws.decks.iter_mut().find(|d| d.id == deck.id) {
            d.slides.swap(self.deck.slide, to as usize);
            d.updated_at = crate::model::now_ms();
        }
        self.deck.slide = to as usize;
        self.mark_changed();
    }

    fn deck_export(&mut self, deck: &Deck) {
        let dir = std::path::Path::new("exports");
        let _ = std::fs::create_dir_all(dir);
        let slug: String = deck.title.chars().map(|c| if c.is_alphanumeric() { c.to_ascii_lowercase() } else { '-' }).collect();
        let path = dir.join(format!("{}.md", slug.trim_matches('-')));
        let mut out = format!("# {}\n\n", deck.title);
        for (i, s) in deck.slides.iter().enumerate() {
            out.push_str(&format!("## {}. {}\n\n{}\n\n", i + 1, s.title, s.body));
            if !s.notes.trim().is_empty() {
                out.push_str(&format!("> Notes : {}\n\n", s.notes));
            }
        }
        match std::fs::write(&path, out) {
            Ok(_) => self.toast(&format!("Présentation exportée : {}.", path.display())),
            Err(e) => self.toast(&format!("Export impossible : {e}")),
        }
    }

    // ----------------------------------------------------------- presentation

    pub fn deck_present_overlay(&mut self, ctx: &egui::Context, t: &Theme) {
        if !self.deck.presenting {
            return;
        }
        let Some(deck) = self.ws.decks.iter().find(|d| d.id == self.ws.selected_deck_id).cloned() else { return };
        let screen = ctx.screen_rect();
        let slide_id = deck.slides.get(self.deck.slide).map(|s| s.id.clone()).unwrap_or_default();
        let anim = ctx.animate_bool_with_time(Id::new(("deck_tr", &slide_id)), true, 0.32);
        egui::Area::new(Id::new("deck_present"))
            .order(egui::Order::Foreground)
            .fixed_pos(screen.min)
            .show(ctx, |ui| {
                let (rect, _) = ui.allocate_exact_size(screen.size(), Sense::click());
                ui.painter().rect_filled(rect, CornerRadius::ZERO, Color32::from_rgb(14, 14, 22));
                if !self.deck.black {
                    ui.set_opacity(if deck.transition == "none" { 1.0 } else { 0.15 + 0.85 * anim });
                    if let Some(slide) = deck.slides.get(self.deck.slide) {
                        let reserve = if self.deck.notes { 104.0 } else { 0.0 };
                        let scale = (rect.width() / 16.0).min((rect.height() - 64.0 - reserve) / 9.0);
                        let size = Vec2::new(16.0 * scale, 9.0 * scale);
                        let offset = if deck.transition == "slide" { (1.0 - anim) * rect.width() * 0.06 } else { 0.0 };
                        let sr = Rect::from_center_size(rect.center() - Vec2::new(0.0, 12.0 + reserve * 0.5) + Vec2::new(offset, 0.0), size);
                        paint_deck_slide(ui.painter(), sr, slide, &deck.theme, t, false, (self.deck.slide + 1, deck.slides.len()));
                    }
                    ui.set_opacity(1.0);
                    let bar = Rect::from_min_size(Pos2::new(rect.left(), rect.bottom() - 5.0), Vec2::new(rect.width() * (self.deck.slide + 1) as f32 / deck.slides.len().max(1) as f32, 4.0));
                    ui.painter().rect_filled(bar, CornerRadius::ZERO, t.accent.color);
                    ui.painter().text(Pos2::new(rect.left() + 18.0, rect.bottom() - 20.0), Align2::LEFT_CENTER, format!("{} / {}", self.deck.slide + 1, deck.slides.len()), regular(9.0), Color32::from_rgb(200, 194, 215));
                    ui.painter().text(Pos2::new(rect.right() - 18.0, rect.bottom() - 20.0), Align2::RIGHT_CENTER, "← → · N notes · B noir · Échap", regular(9.0), Color32::from_rgb(200, 194, 215));
                    if self.deck.notes {
                        if let Some(s) = deck.slides.get(self.deck.slide) {
                            let notes_rect = Rect::from_min_size(Pos2::new(rect.left() + 18.0, rect.bottom() - 88.0), Vec2::new((rect.width() - 36.0).min(820.0), 66.0));
                            ui.painter().rect_filled(notes_rect, CornerRadius::same(10), Color32::from_rgba_unmultiplied(10, 10, 18, 200));
                            let mut job = LayoutJob::default();
                            job.wrap.max_width = notes_rect.width() - 20.0;
                            job.append(&s.notes, 0.0, TextFormat { font_id: regular(9.6), color: Color32::from_rgb(225, 220, 235), ..Default::default() });
                            let galley = ui.painter().layout_job(job);
                            ui.painter().galley(Pos2::new(notes_rect.left() + 10.0, notes_rect.top() + 8.0), galley, Color32::WHITE);
                        }
                    }
                }
            });
        let n = deck.slides.len();
        if ctx.input(|i| i.key_pressed(egui::Key::N)) {
            self.deck.notes = !self.deck.notes;
        }
        if ctx.input(|i| i.pointer.any_click()) {
            if let Some(pos) = ctx.input(|i| i.pointer.interact_pos()) {
                if pos.x < screen.center().x {
                    self.deck.slide = self.deck.slide.saturating_sub(1);
                } else if n > 0 {
                    self.deck.slide = (self.deck.slide + 1).min(n - 1);
                }
            }
        }
        let _ = Duration::from_millis(1);
    }
}

fn theme_label(id: &str) -> &'static str {
    THEMES.iter().find(|(k, _)| *k == id).map(|(_, l)| *l).unwrap_or("Brume")
}

fn transition_label(id: &str) -> &'static str {
    match id {
        "none" => "sans transition",
        "slide" => "glissement",
        "zoom" => "zoom",
        _ => "fondu",
    }
}

fn layout_label(id: &str) -> &'static str {
    LAYOUTS.iter().find(|(k, _)| *k == id).map(|(_, l)| *l).unwrap_or("Titre et contenu")
}

fn truncate(s: &str, n: usize) -> String {
    let chars: Vec<char> = s.chars().collect();
    if chars.len() <= n {
        s.to_string()
    } else {
        format!("{}…", chars[..n].iter().collect::<String>())
    }
}
