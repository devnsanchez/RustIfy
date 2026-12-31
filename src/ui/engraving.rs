//! Decorative artwork drawn behind the controls. No playback data or timers.

use std::f32::consts::{PI, TAU};

use egui::{Color32, Mesh, Rect, Stroke, Ui, Vec2, pos2};

use crate::theme::Palette;

/// A fan of fine lines crossing like the grooves of two overlapping records.
/// The ends meet at zero amplitude so the ornament can sit alongside type.
pub(super) fn lines(ui: &Ui, rect: Rect, color: Color32) {
    if !ui.is_rect_visible(rect) || !rect.is_positive() {
        return;
    }
    let painter = ui.painter().with_clip_rect(rect);
    for row in 0..15 {
        let t = row as f32 / 14.0;
        let points = (0..=48)
            .map(|column| {
                let u = column as f32 / 48.0;
                let amplitude = (PI * u).sin();
                let y = 0.53 + amplitude * (0.25 * (TAU * u + 2.8 * t).sin() + 0.39 * (t - 0.5));
                pos2(
                    rect.left() + u * rect.width(),
                    rect.top() + y * rect.height(),
                )
            })
            .collect();
        painter.add(egui::Shape::line(points, Stroke::new(1.0, color)));
    }
}

/// A pressed record. Two opposite highlights are interpolated across the disc
/// by the mesh, with the grooves and paper label above it.
pub(super) fn record(ui: &Ui, rect: Rect, palette: &Palette, label: Color32) {
    let center = rect.center();
    let radius = rect.width() * 0.5;
    let painter = ui.painter();
    let mut disc = Mesh::default();
    let base = Color32::from_rgb(12, 14, 19);
    disc.colored_vertex(center, base);
    for i in 0..=80 {
        let angle = TAU * i as f32 / 80.0;
        let light = (angle + 0.86).cos().powi(12);
        let ink = base.lerp_to_gamma(Color32::from_rgb(101, 109, 119), light);
        disc.colored_vertex(center + Vec2::angled(angle) * radius, ink);
        if i > 0 {
            disc.add_triangle(0, i, i + 1);
        }
    }
    painter.add(egui::Shape::mesh(disc));
    painter.circle_stroke(center, radius, (1.0, Color32::from_white_alpha(55)));
    for i in 0..16 {
        let r = radius * (0.39 + 0.037 * i as f32);
        let alpha = if i % 5 == 0 { 44 } else { 17 };
        painter.circle_stroke(center, r, (0.9, Color32::from_white_alpha(alpha)));
    }
    painter.circle_filled(center, radius * 0.34, label);
    painter.circle_stroke(center, radius * 0.28, (1.0, Color32::from_white_alpha(98)));
    painter.circle_filled(center, radius * 0.055, base);
    painter.circle_filled(center, radius * 0.033, palette.window);
}

/// A fine inner edge keeps very dark and very light jackets visible against
/// matching artwork tints, without changing the cover's size or hit area.
pub(super) fn edge(ui: &Ui, rect: Rect, radius: f32, palette: &Palette) {
    ui.painter().rect_stroke(
        rect,
        radius,
        (1.0, palette.text.gamma_multiply(0.13)),
        egui::StrokeKind::Inside,
    );
}
