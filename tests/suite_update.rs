//! Exercise the real distribution module without launching the client or its UI.
use rustify::updates;
#[allow(dead_code)]
#[path = "../src/suite_update.rs"]
mod suite_update;

#[test]
fn suite_defaults_preserve_the_green_product_accent() {
    use egui::Color32;
    use rustify::theme::Palette;
    let palette = Palette::dark();
    assert_eq!(palette.window, Color32::from_rgb(17, 20, 25));
    assert_eq!(palette.panel, Color32::from_rgb(25, 29, 35));
    assert_eq!(palette.accent, Color32::from_rgb(30, 215, 96));
    assert_eq!(palette.on_accent, Color32::from_rgb(16, 27, 37));
}
