//! Exercise the real distribution module without launching the client or its UI.
use rustify::updates;
#[allow(dead_code)]
#[path = "../src/suite_update.rs"]
mod suite_update;

#[test]
fn suite_defaults_use_shared_chrome_and_green_accents() {
    use egui::Color32;
    use rustify::theme::Palette;
    let palette = Palette::dark();
    assert_eq!(palette.window, Color32::from_rgb(17, 20, 25));
    assert_eq!(palette.panel, Color32::from_rgb(25, 29, 35));
    assert_eq!(palette.chrome(), palette.window);
    assert_eq!(palette.overlay, palette.panel);
    assert_eq!(palette.surface, Color32::from_rgb(36, 42, 50));
    assert_eq!(palette.accent, Color32::from_rgb(30, 215, 96));
    assert_eq!(palette.accent_hover, Color32::from_rgb(59, 228, 119));
    assert_eq!(palette.on_accent, Color32::BLACK);
    let light = Palette::light();
    assert_eq!(light.chrome(), Color32::from_rgb(242, 245, 248));
    assert_eq!(light.overlay, Color32::WHITE);
    assert_eq!(light.accent, Color32::from_rgb(12, 107, 49));
    assert_eq!(light.accent_hover, Color32::from_rgb(11, 91, 43));
    assert_eq!(light.on_accent, Color32::WHITE);
}

#[test]
fn rustify_checks_at_startup_then_every_six_hours_by_default() {
    assert!(rustify::settings::Settings::default().check_for_updates);
    assert_eq!(updates::CHECK_INTERVAL.as_secs(), 6 * 60 * 60);
}
