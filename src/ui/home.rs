//! The Home page.

use std::sync::Arc;

use egui::{CornerRadius, Rect, Sense, Vec2, pos2, vec2};

use crate::api::models::{Album, Episode, PlayableItem, Playlist, Show, pick_image};
use crate::app::App;
use crate::i18n::gettext;
use crate::model::{Action, Loadable, Page, RowContext, TopPeriod};
use crate::theme::{self, Icon};

use super::widgets::{self, TrackRow};

pub fn show(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    if !app.network_reachable {
        let space = ((ui.available_height() - 160.0) / 2.0).max(48.0);
        ui.add_space(space);
        ui.vertical_centered(|ui| {
            theme::icon(ui, Icon::WifiOff, 54.0, palette.dim);
            ui.add_space(16.0);
            theme::text(
                ui,
                gettext(app.locale, "You're offline"),
                theme::bold(28.0),
                palette.text,
            );
            ui.add_space(8.0);
            theme::text(
                ui,
                gettext(
                    app.locale,
                    "RustIfy will reconnect automatically when your connection returns.",
                ),
                theme::regular(14.0),
                palette.secondary,
            );
        });
        return;
    }
    masthead(app, ui);
    ui.add_space(8.0);
    ui.scope(|ui| {
        ui.spacing_mut().item_spacing = Vec2::splat(TILE_GAP);
        quick_access(app, ui);
    });
    ui.add_space(12.0);

    if app.settings.home.made_for_you.visible {
        made_for_you(app, ui);
        top_mixes(app, ui);
    }
    new_releases(app, ui);
    recently_played(app, ui);
    podcasts(app, ui);
    top_artists(app, ui);
    top_tracks(app, ui);
    if app.settings.home.recommendations.visible {
        recommendations(app, ui);
    }
}

/// Keep all eight shortcuts near the top in small windows. A tall, wide
/// window can also show the playing sleeve and its album or podcast link.
fn masthead_height(width: f32, viewport_height: f32) -> f32 {
    if width < 560.0 || viewport_height < 480.0 {
        56.0
    } else if width < 760.0 || viewport_height < 620.0 {
        124.0
    } else {
        176.0
    }
}

fn sleeve_layout(rect: Rect, jacket: bool) -> (Rect, Rect, f32) {
    let side = rect.height() - 20.0;
    let disc = Rect::from_center_size(
        rect.right_center() - vec2(side * 0.56, 0.0),
        Vec2::splat(side * 0.96),
    );
    let cover = Rect::from_center_size(disc.center() - vec2(side * 0.62, 0.0), Vec2::splat(side));
    let art_left = if jacket { cover.left() } else { disc.left() };
    let wide = ((rect.width() - 640.0) / 480.0).clamp(0.0, 1.0);
    let text_right = egui::lerp(rect.left()..=art_left, 0.76 - 0.18 * wide);
    (disc, cover, text_right)
}

fn sleeve(app: &App, ui: &egui::Ui, rect: Rect, image: Option<&str>, reveal: f32) -> f32 {
    let palette = app.palette;
    let (disc, cover, text_right) = sleeve_layout(rect, image.is_some());
    // End the lines behind the sleeve, even when it slides open on hover.
    let stop = if image.is_some() {
        cover.center()
    } else {
        disc.center()
    };
    let ornament = Rect::from_min_max(pos2(text_right, rect.top()), pos2(stop.x, rect.bottom()));
    super::engraving::lines(ui, ornament, palette.accent.gamma_multiply(0.28));
    let label = image
        .filter(|_| app.settings.accent_from_art)
        .and_then(|url| app.accents.get(url))
        .map_or(palette.accent, |tint| {
            tint.lerp_to_gamma(palette.accent, 0.32)
        });
    widgets::paint_shadow(ui, &palette, disc, disc.width() / 2.0);
    super::engraving::record(ui, disc, &palette, label);
    if let Some(url) = image {
        let cover = cover.translate(vec2(-8.0 * reveal, 0.0));
        widgets::paint_shadow(ui, &palette, cover, 9.0);
        widgets::playing_cover(
            ui,
            &palette,
            app.backend.art(),
            "home",
            Some(url),
            cover,
            9.0,
        );
        super::engraving::edge(ui, cover, 9.0, &palette);
    }

    text_right
}

fn masthead(app: &mut App, ui: &mut egui::Ui) {
    let width = ui.available_width();
    let height = masthead_height(width, ui.clip_rect().height());
    let palette = app.palette;
    if height < 100.0 {
        ui.add_space(8.0);
        let heading = theme::text(
            ui,
            crate::util::greeting(app.locale).as_ref(),
            theme::bold(27.0),
            palette.text,
        );
        let right = ui.max_rect().right();
        if right - heading.rect.right() > 100.0 {
            let bounds = Rect::from_center_size(
                pos2(right - 44.0, heading.rect.center().y),
                vec2(88.0, 36.0),
            );
            super::engraving::lines(ui, bounds, palette.accent.gamma_multiply(0.35));
        }
        return;
    }
    let (rect, _) = ui.allocate_exact_size(vec2(width, height), Sense::hover());
    if !ui.is_rect_visible(rect) {
        return;
    }
    let now = app.now_playing().filter(|now| !now.title.trim().is_empty());
    let image = now.as_ref().and_then(|now| app.small_art(now, height));
    let target = now.as_ref().and_then(|now| {
        now.album_id
            .as_deref()
            .filter(|id| !id.is_empty())
            .map(|id| (id, true))
            .or_else(|| {
                now.show_id
                    .as_deref()
                    .filter(|id| !id.is_empty())
                    .map(|id| (id, false))
            })
    });
    let link =
        target.map(|_| ui.interact(rect, ui.make_persistent_id("home-album"), Sense::click()));
    let reveal = link.as_ref().map_or(0.0, |link| {
        ui.ctx()
            .animate_bool(link.id.with("sleeve"), link.hovered() || link.has_focus())
    });
    let text_right = sleeve(app, ui, rect, image, reveal);
    let playing = now.as_ref().is_some_and(|now| now.playing && !now.resuming);
    let (caption, title) = match now.as_ref() {
        Some(now) if playing => (
            gettext(app.locale, "Now playing"),
            std::borrow::Cow::Borrowed(now.title.as_str()),
        ),
        Some(now) => (
            crate::util::greeting(app.locale),
            std::borrow::Cow::Borrowed(now.title.as_str()),
        ),
        None => (
            gettext(app.locale, "Home"),
            crate::util::greeting(app.locale),
        ),
    };
    let icon = if playing {
        Icon::AudioLines
    } else {
        Icon::Music
    };
    let large = height > 140.0;
    let center = rect.center().y + if now.is_some() { 0.0 } else { 12.0 };
    let offset = if large { 48.0 } else { 36.0 };
    let left = rect.left() + 4.0;
    let line = |left, y, text: &str, font, color| {
        let galley = widgets::ellipsized(ui, text, font, color, text_right - left, 1);
        let bounds = Rect::from_min_max(pos2(left, y), pos2(text_right, y));
        let mut pos = crate::bidi::galley_pos(bounds, &galley);
        pos.y -= galley.size().y * 0.5;
        ui.painter().galley(pos, galley, color);
    };
    let glyph = Rect::from_center_size(pos2(left + 10.0, center - offset), Vec2::splat(20.0));
    theme::paint_icon(ui, icon, glyph, 20.0, palette.accent);
    line(
        left + 28.0,
        center - offset,
        &caption,
        theme::semibold(14.0),
        palette.accent,
    );
    let size = if large { 54.0 } else { 36.0 };
    let measured = ui
        .painter()
        .layout_no_wrap(title.to_string(), theme::bold(size), palette.text);
    let size = (size * (text_right - left) / measured.size().x.max(1.0)).clamp(24.0, size);
    line(left, center, &title, theme::bold(size), palette.text);
    if let Some(now) = &now {
        let detail =
            if now.album_name.is_empty() || now.subtitle == now.album_name || now.is_episode {
                now.subtitle.clone()
            } else if now.subtitle.is_empty() {
                now.album_name.clone()
            } else {
                format!("{}  ·  {}", now.subtitle, now.album_name)
            };
        line(
            left,
            center + offset,
            &detail,
            theme::medium(if large { 17.0 } else { 15.0 }),
            palette.text,
        );
        if let (Some((id, album)), Some(link)) = (target, link) {
            let hint = gettext(
                app.locale,
                if album {
                    "Go to album"
                } else {
                    "Go to podcast"
                },
            );
            let link = link
                .on_hover_cursor(egui::CursorIcon::PointingHand)
                .on_hover_text(format!("{hint} · {title}"));
            link.widget_info(|| {
                egui::WidgetInfo::labeled(
                    egui::Role::Button,
                    ui.is_enabled(),
                    format!("{hint} · {title}, {detail}"),
                )
            });
            theme::focus_ring(ui, &link);
            if link.clicked() {
                let page = if album {
                    Page::Album(id.to_owned())
                } else {
                    Page::Show(id.to_owned())
                };
                app.actions.push(Action::Open(page));
            }
        }
    }
}

struct Tile {
    image: Option<String>,
    name: String,
    page: Page,
    uri: Option<String>,
    liked: bool,
    owned_playlist: Option<Playlist>,
    /// A song played on its own, which the tile plays and whose menu it
    /// offers, rather than a playlist, album or artist.
    song: Option<crate::api::models::Track>,
}

/// The tile reserves four points around its jacket.
const TILE_HEIGHT: f32 = 56.0;
const TILE_GAP: f32 = 8.0;
/// How many quick-access tiles Home shows, as Spotify does.
const TILES: usize = 8;

/// Fit two rows of four on a desktop, giving up columns as the side panels
/// open. Even at the last breakpoint a title fits beside the play button.
fn tile_columns(available: f32) -> usize {
    const MIN_WIDTH: f32 = 176.0;
    (((available + TILE_GAP) / (MIN_WIDTH + TILE_GAP)) as usize).clamp(1, 4)
}

fn tile_tint_id() -> egui::Id {
    egui::Id::unique("home-tile-tint")
}

/// The header is painted before the tiles. Only use the last pass's cover,
/// so returning from another page cannot bring back an old hover.
pub(super) fn hovered_tint(ctx: &egui::Context) -> Option<String> {
    let pass = ctx.cumulative_pass_nr();
    ctx.data(|data| data.get_temp::<(u64, String)>(tile_tint_id()))
        .filter(|(last, _)| pass.saturating_sub(*last) <= 1)
        .map(|(_, url)| url)
}

fn set_hovered_tint(ctx: &egui::Context, url: Option<&str>) {
    let id = tile_tint_id();
    let pass = ctx.cumulative_pass_nr();
    let changed = ctx.data_mut(|data| {
        let Some(url) = url else {
            return data.remove_temp::<(u64, String)>(id).is_some();
        };
        let (last, old) = data.get_temp_mut_or_default::<(u64, String)>(id);
        let changed = old.as_str() != url || pass.saturating_sub(*last) > 1;
        if changed {
            url.clone_into(old);
        }
        *last = pass;
        changed
    });
    if changed {
        ctx.request_repaint();
    }
}

/// What was played most recently, as Spotify's Home shows it: the playlists,
/// albums, artists and podcasts songs were played from, Liked Songs, and
/// songs played on their own, newest first (#942). Until Spotify's play
/// history arrives, or when it holds fewer, Liked Songs and the first
/// playlists in the Library fill the rest.
fn quick_access_tiles(app: &App) -> Vec<Tile> {
    let tile_art = app.art_px(TILE_HEIGHT);
    let collection = app
        .user
        .as_ref()
        .map(|user| crate::link::liked_songs_uri(&user.id));
    let liked_tile = || Tile {
        image: None,
        name: gettext(app.locale, "Liked Songs").into_owned(),
        page: Page::LikedSongs,
        uri: collection.clone(),
        liked: true,
        owned_playlist: None,
        song: None,
    };
    let playlist_tile = |playlist: &Playlist| Tile {
        image: pick_image(&playlist.images, tile_art).map(str::to_string),
        name: playlist.name.clone(),
        page: Page::Playlist(playlist.id.clone()),
        uri: Some(playlist.uri.clone()),
        liked: false,
        owned_playlist: app
            .user_id()
            .is_some_and(|id| playlist.owned_by(id))
            .then(|| playlist.clone()),
        song: None,
    };
    let mut tiles: Vec<Tile> = Vec::new();
    let mut seen = std::collections::HashSet::new();
    for play in app.home.recently_played.get().into_iter().flatten() {
        if tiles.len() == TILES {
            break;
        }
        let track = &play.track;
        let context = play.context.as_ref().map(|context| context.uri.as_str());
        let tile = match context.map(|uri| (uri, uri.rsplit(':').next().unwrap_or(""))) {
            Some((uri, _)) if uri.ends_with(":collection") => Some(liked_tile()),
            Some((uri, id)) if uri.starts_with("spotify:playlist:") => {
                app.known_playlist(id).map(playlist_tile)
            }
            Some((uri, id)) if uri.starts_with("spotify:album:") => app
                .known_album(id)
                .or(track.album.as_ref().filter(|album| album.id == id))
                .map(|album| Tile {
                    image: pick_image(&album.images, tile_art).map(str::to_string),
                    name: album.name.clone(),
                    page: Page::Album(album.id.clone()),
                    uri: Some(uri.to_string()),
                    liked: false,
                    owned_playlist: None,
                    song: None,
                }),
            Some((uri, id)) if uri.starts_with("spotify:artist:") => {
                app.known_artist(id).map(|artist| Tile {
                    image: pick_image(&artist.images, tile_art).map(str::to_string),
                    name: artist.name.clone(),
                    page: Page::Artist(artist.id.clone()),
                    uri: Some(uri.to_string()),
                    liked: false,
                    owned_playlist: None,
                    song: None,
                })
            }
            Some((uri, id)) if uri.starts_with("spotify:show:") => {
                app.known_show(id).map(|show| Tile {
                    image: pick_image(&show.images, tile_art).map(str::to_string),
                    name: show.name.clone(),
                    page: Page::Show(show.id.clone()),
                    uri: Some(uri.to_string()),
                    liked: false,
                    owned_playlist: None,
                    song: None,
                })
            }
            // A song played on its own, or from somewhere Home cannot name.
            _ => track
                .album
                .as_ref()
                .filter(|album| !album.id.is_empty())
                .map(|album| Tile {
                    image: track.image(tile_art).map(str::to_string),
                    name: track.name.clone(),
                    page: Page::Album(album.id.clone()),
                    uri: Some(track.uri.clone()),
                    liked: false,
                    owned_playlist: None,
                    song: Some(track.clone()),
                }),
        };
        if let Some(tile) = tile
            && seen.insert(tile.page.clone())
        {
            tiles.push(tile);
        }
    }
    let library = app.library.playlists.get().into_iter().flatten();
    for tile in std::iter::once(liked_tile()).chain(library.map(playlist_tile)) {
        if tiles.len() == TILES {
            break;
        }
        if seen.insert(tile.page.clone()) {
            tiles.push(tile);
        }
    }
    tiles
}

fn quick_access(app: &mut App, ui: &mut egui::Ui) {
    let tiles = quick_access_tiles(app);
    let available = ui.available_width();
    let columns = tile_columns(available);
    let tile_width = (available - TILE_GAP * (columns - 1) as f32) / columns as f32;
    let context = app.playing_context_uri();
    let playing = app.believed_playing();
    let mut hovered_art = None;

    for row in tiles.chunks(columns) {
        ui.horizontal(|ui| {
            for tile in row {
                let (rect, response) =
                    ui.allocate_exact_size(vec2(tile_width, TILE_HEIGHT), Sense::click_and_drag());
                let response = response.on_hover_cursor(egui::CursorIcon::PointingHand);
                response.widget_info(|| {
                    egui::WidgetInfo::labeled(egui::Role::Button, ui.is_enabled(), &tile.name)
                });
                if let Some(uri) = tile
                    .uri
                    .as_deref()
                    .filter(|uri| crate::util::uri_kind(uri) == Some("album"))
                {
                    widgets::set_album_drag(
                        ui.ctx(),
                        &response,
                        uri,
                        &tile.name,
                        tile.image.as_deref(),
                    );
                }
                let context_here = tile.uri.is_some() && context == tile.uri;
                let hovered = ui.rect_contains_pointer(rect);
                if hovered && app.settings.accent_from_art {
                    hovered_art = tile.image.as_deref();
                }
                let play = ui.is_rect_visible(rect)
                    && paint_tile(
                        ui,
                        app,
                        tile,
                        rect,
                        &response,
                        hovered,
                        playing && context_here,
                    );
                theme::focus_ring(ui, &response);
                if play && let Some(uri) = &tile.uri {
                    if context_here {
                        app.actions.push(Action::TogglePlay);
                    } else if tile.song.is_some() {
                        app.actions.push(Action::PlayUris {
                            uris: vec![uri.clone()],
                            index: 0,
                        });
                    } else {
                        app.actions.push(Action::PlayContext {
                            uri: uri.clone(),
                            offset_uri: None,
                            offset_index: None,
                        });
                    }
                } else if response.clicked() {
                    app.actions.push(Action::Open(tile.page.clone()));
                }
                if !tile.liked
                    && let Some(uri) = &tile.uri
                {
                    fastframe_ui::Menu::new()
                        .id(ui.make_persistent_id(("quick-access-menu", uri)))
                        .show_context(&response, |ui| match &tile.song {
                            Some(track) => widgets::item_menu(
                                ui,
                                app,
                                &PlayableItem::Track(track.clone()),
                                None,
                                None,
                            ),
                            None => widgets::context_menu_items(
                                ui,
                                app,
                                uri,
                                &tile.name,
                                tile.owned_playlist.as_ref(),
                            ),
                        });
                }
            }
        });
    }
    set_hovered_tint(ui.ctx(), hovered_art);
}

/// The tile remains a navigation target. Its separate play control appears
/// on hover or keyboard focus, replacing the current context's speaker.
fn paint_tile(
    ui: &egui::Ui,
    app: &App,
    tile: &Tile,
    rect: Rect,
    response: &egui::Response,
    hovered: bool,
    playing: bool,
) -> bool {
    let palette = app.palette;
    let play_id = response.id.with("play");
    let reveal = hovered || response.has_focus() || ui.memory(|m| m.has_focus(play_id));
    let show_play = reveal && tile.uri.is_some();
    let strength = ui.ctx().animate_bool(response.id.with("highlight"), reveal);
    let fill = if playing {
        palette.accent.gamma_multiply(0.17 + 0.12 * strength)
    } else {
        palette
            .panel
            .gamma_multiply(0.78)
            .lerp_to_gamma(palette.surface_hover, strength)
    };
    let corner = theme::RADIUS;
    ui.painter()
        .rect_filled(rect, CornerRadius::same(corner), fill);
    ui.painter().rect_stroke(
        rect,
        corner,
        (
            1.0,
            if playing {
                palette.accent.gamma_multiply(0.53)
            } else {
                palette.text.gamma_multiply(0.07 + strength * 0.12)
            },
        ),
        egui::StrokeKind::Inside,
    );
    let cover = Rect::from_min_size(rect.min + Vec2::splat(4.0), Vec2::splat(TILE_HEIGHT - 8.0));
    if tile.liked {
        super::sidebar::liked_cover(ui, cover, f32::from(corner));
    } else {
        widgets::paint_cover(
            ui,
            &palette,
            tile.image.as_deref(),
            cover,
            f32::from(corner),
            Icon::Music,
            Some(app.backend.art()),
        );
    }

    let compact = rect.width() < 220.0;
    let inset = if compact { 8.0 } else { 12.0 };
    let diameter = if compact { 32.0 } else { 36.0 };
    let trailing = if show_play {
        diameter + 2.0 * inset
    } else if playing {
        18.0 + 2.0 * inset
    } else {
        inset
    };
    let text_rect = Rect::from_min_max(
        pos2(cover.right() + inset, rect.top()),
        pos2(rect.right() - trailing, rect.bottom()),
    );
    if text_rect.is_positive() {
        let title = widgets::ellipsized(
            ui,
            &tile.name,
            theme::semibold(if compact { 14.0 } else { 15.0 }),
            palette.text,
            text_rect.width(),
            2,
        );
        let mut pos = crate::bidi::galley_pos(text_rect, &title);
        pos.y = text_rect.center().y - title.size().y / 2.0;
        ui.painter()
            .with_clip_rect(text_rect)
            .galley(pos, title, palette.text);
    }

    let control = |size| {
        Rect::from_center_size(
            pos2(rect.right() - inset - size / 2.0, rect.center().y),
            Vec2::splat(size),
        )
    };
    if !show_play {
        if playing {
            theme::paint_icon(ui, Icon::Volume2, control(18.0), 18.0, palette.accent);
        }
        return false;
    }
    let button = control(diameter);
    ui.painter().add(
        egui::epaint::Shadow {
            offset: [0, 3],
            blur: 10,
            spread: 0,
            color: palette.shadow,
        }
        .as_shape(button, CornerRadius::same(127)),
    );
    theme::circle_button_in_cell(
        ui,
        play_id,
        button,
        if playing {
            Icon::PauseFilled
        } else {
            Icon::PlayFilled
        },
        diameter,
        palette.accent,
        palette.accent_hover,
        palette.on_accent,
        &gettext(
            app.locale,
            if playing {
                "Pause {name}"
            } else {
                "Play {name}"
            },
        )
        .replace("{name}", &tile.name),
    )
    .clicked()
}

/// Renders session Home cards or approximate fallback cards in the same shelf.
fn made_for_you(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let (playlists, loading, failure) = match &app.home.made_for_you {
        Loadable::Loaded(playlists) => (playlists.clone(), false, None),
        Loadable::Loading | Loadable::NotLoaded => (Vec::new(), true, None),
        Loadable::Failed(error) => (Vec::new(), false, Some(error.clone())),
    };
    if playlists.is_empty() && !loading && failure.is_none() {
        return;
    }
    widgets::shelf(
        ui,
        &palette,
        app.locale,
        "made-for-you",
        &gettext(app.locale, "Made for you"),
        |ui| {
            if playlists.is_empty() && loading {
                widgets::skeleton_cards(ui, &palette, app.locale, 7, false);
            } else if playlists.is_empty()
                && let Some(message) = &failure
            {
                widgets::error_row(ui, app, message, Some(Page::Home));
            }
            playlist_cards(app, ui, "home-made_for_you-menu", &playlists);
        },
    );
}

fn top_mixes(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let Some(playlists) = app
        .home
        .top_mixes
        .get()
        .filter(|playlists| !playlists.is_empty())
        .cloned()
    else {
        return;
    };
    widgets::shelf(
        ui,
        &palette,
        app.locale,
        "top-mixes",
        &gettext(app.locale, "Your top mixes"),
        |ui| playlist_cards(app, ui, "home-top_mixes-menu", &playlists),
    );
}

/// The latest releases from followed artists. A card opens its release;
/// the title opens the page that plays all their songs, newest first.
fn new_releases(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let (albums, loading, failure) = match &app.home.new_releases {
        Loadable::Loaded(albums) => (albums.clone(), false, None),
        Loadable::Loading | Loadable::NotLoaded => (Vec::new(), true, None),
        Loadable::Failed(error) => (Vec::new(), false, Some(error.clone())),
    };
    if albums.is_empty() && !loading && failure.is_none() {
        return;
    }
    let open = widgets::linked_shelf(
        ui,
        &palette,
        app.locale,
        "new-releases",
        &gettext(app.locale, "New releases"),
        |ui| {
            if albums.is_empty() && loading {
                widgets::skeleton_cards(ui, &palette, app.locale, 7, false);
            } else if albums.is_empty()
                && let Some(message) = &failure
            {
                widgets::error_row(ui, app, message, Some(Page::Home));
            }
            for album in &albums {
                release_card(app, ui, album);
            }
        },
    );
    if open {
        app.actions.push(Action::Open(Page::NewReleases));
    }
}

fn release_card(app: &mut App, ui: &mut egui::Ui, album: &Album) {
    let artists =
        crate::api::models::join_names(album.artists.iter().map(|artist| artist.name.as_str()));
    let subtitle = if artists.is_empty() {
        album.kind_label(app.locale).into_owned()
    } else {
        format!("{} • {artists}", album.kind_label(app.locale))
    };
    let context_here = app.playing_context_uri().as_deref() == Some(album.uri.as_str());
    let playing_here = context_here && app.believed_playing();
    let card_art = app.art_px(widgets::CARD_ART);
    let card = widgets::card(
        ui,
        app,
        pick_image(&album.images, card_art),
        &album.name,
        &subtitle,
        widgets::CardCover::square(playing_here),
    );
    widgets::set_album_drag(
        ui.ctx(),
        &card.response,
        &album.uri,
        &album.name,
        pick_image(&album.images, card_art),
    );
    if card.play {
        if context_here {
            app.actions.push(Action::TogglePlay);
        } else {
            app.actions.push(Action::PlayContext {
                uri: album.uri.clone(),
                offset_uri: None,
                offset_index: None,
            });
        }
    }
    if card.clicked {
        app.actions
            .push(Action::Open(Page::Album(album.id.clone())));
    }
    fastframe_ui::Menu::new()
        .id(ui.make_persistent_id(("home-new-releases-menu", &album.uri)))
        .show_context(&card.response, |ui| {
            widgets::context_menu_items(ui, app, &album.uri, &album.name, None);
        });
}

fn playlist_cards(app: &mut App, ui: &mut egui::Ui, menu: &str, playlists: &[Playlist]) {
    for playlist in playlists {
        let subtitle = playlist
            .description
            .as_deref()
            .map(crate::util::strip_html)
            .filter(|d| !d.is_empty())
            .unwrap_or_else(|| {
                // Translators: {owner} is the name of the playlist's owner.
                gettext(app.locale, "By {owner}").replace("{owner}", playlist.owner_name())
            });
        let context_here = app.playing_context_uri().as_deref() == Some(playlist.uri.as_str());
        let playing_here = context_here && app.believed_playing();
        let card_art = app.art_px(widgets::CARD_ART);
        let card = widgets::card(
            ui,
            app,
            pick_image(&playlist.images, card_art),
            &playlist.name,
            &subtitle,
            widgets::CardCover::square(playing_here),
        );
        if card.play {
            if context_here {
                app.actions.push(Action::TogglePlay);
            } else {
                app.actions.push(Action::PlayContext {
                    uri: playlist.uri.clone(),
                    offset_uri: None,
                    offset_index: None,
                });
            }
        }
        if card.clicked {
            app.actions
                .push(Action::Open(Page::Playlist(playlist.id.clone())));
        }
        fastframe_ui::Menu::new()
            .id(ui.make_persistent_id((menu, &playlist.uri)))
            .show_context(&card.response, |ui| {
                let owned = app.user_id().is_some_and(|id| playlist.owned_by(id));
                widgets::context_menu_items(
                    ui,
                    app,
                    &playlist.uri,
                    &playlist.name,
                    owned.then_some(playlist),
                );
            });
    }
}

fn recently_played(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let history = match app.home.recently_played.clone() {
        Loadable::Loaded(history) => history,
        Loadable::Loading | Loadable::NotLoaded => {
            widgets::shelf(
                ui,
                &palette,
                app.locale,
                "recent",
                &gettext(app.locale, "Recently played"),
                |ui| widgets::skeleton_cards(ui, &palette, app.locale, 7, false),
            );
            return;
        }
        Loadable::Failed(message) => {
            widgets::shelf(
                ui,
                &palette,
                app.locale,
                "recent",
                &gettext(app.locale, "Recently played"),
                |ui| {
                    widgets::error_row(ui, app, &message, Some(Page::Home));
                },
            );
            return;
        }
    };
    let mut seen = std::collections::HashSet::new();
    let tracks: Vec<_> = history
        .into_iter()
        .filter(|entry| {
            entry
                .track
                .id
                .as_ref()
                .is_some_and(|id| seen.insert(id.clone()))
        })
        .take(16)
        .collect();
    if tracks.is_empty() {
        return;
    }
    widgets::shelf(
        ui,
        &palette,
        app.locale,
        "recent",
        &gettext(app.locale, "Recently played"),
        |ui| {
            for entry in &tracks {
                let track = &entry.track;
                let card_art = app.art_px(widgets::CARD_ART);
                let card = widgets::card(
                    ui,
                    app,
                    track.image(card_art),
                    &track.name,
                    &track.artist_names(),
                    widgets::CardCover::square(false),
                );
                if card.play {
                    app.actions.push(Action::PlayUris {
                        uris: vec![track.uri.clone()],
                        index: 0,
                    });
                }
                if card.clicked
                    && let Some(album) = &track.album
                    && !album.id.is_empty()
                {
                    app.actions
                        .push(Action::Open(Page::Album(album.id.clone())));
                }
                fastframe_ui::Menu::new()
                    .id(ui.make_persistent_id(("home-recently_played-menu", &track.uri)))
                    .show_context(&card.response, |ui| {
                        widgets::item_menu(
                            ui,
                            app,
                            &PlayableItem::Track(track.clone()),
                            None,
                            None,
                        );
                    });
            }
        },
    );
}

/// Why an episode is on the podcast shelf.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum EpisodeReason {
    /// Started and not finished, with this much left.
    Continue { left_ms: u32 },
    /// The show's newest episode, recently released and not yet started.
    New,
}

/// How many days after its release an unplayed episode still counts as new.
const NEW_EPISODE_DAYS: i64 = 30;
/// The podcast shelf's card limit, as for Recently played.
const PODCAST_CARDS: usize = 16;

/// The episodes on the podcast shelf: those to continue first, then each
/// show's newest unstarted episode from the last month, each group newest
/// first. `skip` leaves out shows that are audiobooks or no longer saved.
pub(crate) fn podcast_episodes(
    podcasts: &[(Show, Vec<Episode>)],
    skip: impl Fn(&Show) -> bool,
    today: jiff::civil::Date,
) -> Vec<(Show, Episode, EpisodeReason)> {
    let oldest_new = today
        .checked_sub(jiff::Span::new().days(NEW_EPISODE_DAYS))
        .unwrap_or(today);
    let released = |episode: &Episode| {
        episode
            .release_date
            .as_deref()
            .and_then(|date| date.get(..10))
            .and_then(|date| date.parse::<jiff::civil::Date>().ok())
    };
    let mut continuing = Vec::new();
    let mut new = Vec::new();
    for (show, episodes) in podcasts {
        if skip(show) {
            continue;
        }
        for episode in episodes {
            if let Some(resume) = &episode.resume_point
                && !resume.fully_played
                && resume.resume_position_ms > 0
            {
                let left_ms = episode
                    .duration_ms
                    .saturating_sub(resume.resume_position_ms);
                continuing.push((show, episode, EpisodeReason::Continue { left_ms }));
            }
        }
        // Spotify lists a show's episodes newest first.
        if let Some(newest) = episodes.first()
            && newest
                .resume_point
                .as_ref()
                .is_none_or(|resume| !resume.fully_played && resume.resume_position_ms == 0)
            && released(newest).is_some_and(|date| date >= oldest_new)
        {
            new.push((show, newest, EpisodeReason::New));
        }
    }
    for group in [&mut continuing, &mut new] {
        group.sort_by_key(|(_, episode, _)| std::cmp::Reverse(released(episode)));
    }
    let mut seen = std::collections::HashSet::new();
    continuing
        .into_iter()
        .chain(new)
        .filter(|(_, episode, _)| !episode.uri.is_empty() && seen.insert(&episode.uri))
        .take(PODCAST_CARDS)
        .map(|(show, episode, reason)| {
            let mut episode = episode.clone();
            // A show's episode list leaves out the show; menus need it.
            if episode.show.is_none() {
                episode.show = Some(show.clone());
            }
            (show.clone(), episode, reason)
        })
        .collect()
}

fn podcasts(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let episodes = podcast_episodes(
        &app.home.podcasts,
        |show| app.audiobook_shows.contains(&show.uri) || app.is_saved(&show.uri) == Some(false),
        jiff::ZonedDateTime::now().date(),
    );
    if episodes.is_empty() {
        return;
    }
    widgets::shelf(
        ui,
        &palette,
        app.locale,
        "podcasts",
        &gettext(app.locale, "Your podcasts"),
        |ui| {
            for (show, episode, reason) in &episodes {
                // Only the podcast's paying subscribers can play it (#1361).
                let locked = app.is_subscriber_only(&episode.uri);
                let subtitle = match reason {
                    _ if locked => {
                        // Translators: {show} is the podcast's name.
                        gettext(app.locale, "Subscribers only • {show}")
                            .replace("{show}", &show.name)
                    }
                    EpisodeReason::Continue { left_ms } => {
                        // Translators: {time} is the time left in an episode, such as 12 min; {show} is the podcast's name.
                        gettext(app.locale, "{time} left • {show}")
                            .replace(
                                "{time}",
                                &crate::util::format_episode_ms(app.locale, *left_ms),
                            )
                            .replace("{show}", &show.name)
                    }
                    EpisodeReason::New => {
                        // Translators: {show} is the podcast's name.
                        gettext(app.locale, "New • {show}").replace("{show}", &show.name)
                    }
                };
                let card_art = app.art_px(widgets::CARD_ART);
                let card = widgets::card(
                    ui,
                    app,
                    pick_image(&episode.images, card_art)
                        .or_else(|| pick_image(&show.images, card_art)),
                    &episode.name,
                    &subtitle,
                    widgets::CardCover {
                        playable: !locked,
                        ..widgets::CardCover::square(false)
                    },
                );
                if card.play {
                    app.actions.push(Action::PlayEpisode {
                        uri: episode.uri.clone(),
                        resume_ms: episode.resume_ms(),
                    });
                }
                if card.clicked && !show.id.is_empty() {
                    app.actions.push(Action::Open(Page::Show(show.id.clone())));
                }
                fastframe_ui::Menu::new()
                    .id(ui.make_persistent_id(("home-podcasts-menu", &episode.uri)))
                    .show_context(&card.response, |ui| {
                        widgets::item_menu(
                            ui,
                            app,
                            &PlayableItem::Episode(episode.clone()),
                            None,
                            None,
                        );
                    });
            }
        },
    );
}

fn top_artists(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let artists = match app.home.top_artists.clone() {
        Loadable::Loaded(artists) => artists,
        Loadable::Loading | Loadable::NotLoaded => {
            widgets::shelf(
                ui,
                &palette,
                app.locale,
                "top-artists",
                &gettext(app.locale, "Your top artists"),
                |ui| widgets::skeleton_cards(ui, &palette, app.locale, 7, true),
            );
            return;
        }
        Loadable::Failed(message) => {
            widgets::shelf(
                ui,
                &palette,
                app.locale,
                "top-artists",
                &gettext(app.locale, "Your top artists"),
                |ui| {
                    widgets::error_row(ui, app, &message, Some(Page::Home));
                },
            );
            return;
        }
    };
    if artists.is_empty() {
        return;
    }
    widgets::shelf(
        ui,
        &palette,
        app.locale,
        "top-artists",
        &gettext(app.locale, "Your top artists"),
        |ui| {
            for artist in &artists {
                let context_here =
                    app.playing_context_uri().as_deref() == Some(artist.uri.as_str());
                let playing_here = context_here && app.believed_playing();
                let card_art = app.art_px(widgets::CARD_ART);
                let card = widgets::card(
                    ui,
                    app,
                    pick_image(&artist.images, card_art),
                    &artist.name,
                    &gettext(app.locale, "Artist"),
                    widgets::CardCover::portrait(playing_here),
                );
                if card.play {
                    if context_here {
                        app.actions.push(Action::TogglePlay);
                    } else {
                        app.actions.push(Action::PlayContext {
                            uri: artist.uri.clone(),
                            offset_uri: None,
                            offset_index: None,
                        });
                    }
                }
                if card.clicked {
                    app.actions
                        .push(Action::Open(Page::Artist(artist.id.clone())));
                }
                fastframe_ui::Menu::new()
                    .id(ui.make_persistent_id(("home-top_artists-menu", &artist.uri)))
                    .show_context(&card.response, |ui| {
                        widgets::context_menu_items(ui, app, &artist.uri, &artist.name, None);
                    });
            }
        },
    );
}

fn track_list(
    app: &mut App,
    ui: &mut egui::Ui,
    title: &str,
    tracks: Loadable<Vec<crate::api::models::Track>>,
    limit: usize,
    title_page: Option<Page>,
    more_label: Option<&str>,
) {
    let palette = app.palette;
    let tracks = match tracks {
        Loadable::Loaded(tracks) => tracks,
        Loadable::Loading | Loadable::NotLoaded => {
            if let Some(page) = title_page {
                if theme::link(ui, title, theme::bold(24.0), palette.text).clicked() {
                    app.actions.push(Action::Open(page));
                }
            } else {
                theme::section_title(ui, &palette, title);
            }
            widgets::skeleton_rows(ui, &palette, app.locale, 4);
            ui.add_space(12.0);
            return;
        }
        Loadable::Failed(message) => {
            theme::section_title(ui, &palette, title);
            widgets::error_row(ui, app, &message, Some(title_page.unwrap_or(Page::Home)));
            ui.add_space(12.0);
            return;
        }
    };
    if tracks.is_empty() {
        return;
    }
    if let Some(page) = title_page {
        if theme::link(ui, title, theme::bold(24.0), palette.text).clicked() {
            app.actions.push(Action::Open(page));
        }
    } else {
        theme::section_title(ui, &palette, title);
    }
    ui.add_space(4.0);
    let uris: Arc<[String]> = tracks
        .iter()
        .map(|track| track.uri.clone())
        .collect::<Vec<_>>()
        .into();
    let context = RowContext::Uris(Arc::clone(&uris));
    for (index, track) in tracks.iter().take(limit).enumerate() {
        let item = PlayableItem::Track(track.clone());
        widgets::track_row(
            ui,
            app,
            TrackRow {
                index,
                number: None,
                item: &item,
                context: &context,
                show_cover: !app.settings.tracklist_compact,
                show_album: true,
                added_at: None,
                added_by: None,
                added_by_id: None,
                show_added_by: false,
                show_plays: false,
                compact: false,
                thin: app.settings.tracklist_compact,
                shift: 0.0,
                picked: false,
                picked_songs: &[],
                picked_positions: &[],
                position: None,
            },
        );
    }
    if let Some(label) = more_label
        && tracks.len() > limit
        && theme::link(ui, label, theme::semibold(14.0), palette.secondary).clicked()
    {
        app.actions.push(Action::Open(Page::TopSongs));
    }
    ui.add_space(16.0);
}

fn top_tracks(app: &mut App, ui: &mut egui::Ui) {
    let palette = app.palette;
    let title = gettext(app.locale, "Your top songs");
    let more = gettext(app.locale, "Show more top songs");
    let tracks = app.home.top_tracks.clone();

    if theme::link(ui, &*title, theme::bold(24.0), palette.text).clicked() {
        app.actions.push(Action::Open(Page::TopSongs));
    }
    ui.add_space(4.0);

    let labels: Vec<_> = TopPeriod::ALL
        .iter()
        .map(|p| (*p, p.label(app.locale)))
        .collect();
    let options: Vec<(TopPeriod, &str)> = labels
        .iter()
        .map(|(period, label)| (*period, label.as_ref()))
        .collect();
    if let Some(period) = widgets::chips(ui, &palette, &options, app.home.top_period) {
        app.actions.push(Action::SetTopPeriod(period));
    }
    ui.add_space(8.0);

    let tracks = match tracks {
        Loadable::Loaded(tracks) => tracks,
        Loadable::Loading | Loadable::NotLoaded => {
            widgets::skeleton_rows(ui, &palette, app.locale, 4);
            ui.add_space(12.0);
            return;
        }
        Loadable::Failed(message) => {
            widgets::error_row(ui, app, &message, Some(Page::TopSongs));
            ui.add_space(12.0);
            return;
        }
    };

    let uris: Arc<[String]> = tracks
        .iter()
        .map(|track| track.uri.clone())
        .collect::<Vec<_>>()
        .into();
    let context = RowContext::Uris(Arc::clone(&uris));
    for (index, track) in tracks.iter().take(10).enumerate() {
        let item = PlayableItem::Track(track.clone());
        widgets::track_row(
            ui,
            app,
            TrackRow {
                index,
                number: None,
                item: &item,
                context: &context,
                show_cover: !app.settings.tracklist_compact,
                show_album: true,
                added_at: None,
                added_by: None,
                added_by_id: None,
                show_added_by: false,
                show_plays: false,
                compact: false,
                thin: app.settings.tracklist_compact,
                shift: 0.0,
                picked: false,
                picked_songs: &[],
                picked_positions: &[],
                position: None,
            },
        );
    }
    if tracks.len() > 10
        && theme::link(ui, &*more, theme::semibold(14.0), palette.secondary).clicked()
    {
        app.actions.push(Action::Open(Page::TopSongs));
    }
    ui.add_space(16.0);
}

fn recommendations(app: &mut App, ui: &mut egui::Ui) {
    let tracks = app.home.recommendations.clone();
    let title = gettext(app.locale, "Recommended for you");
    track_list(app, ui, &title, tracks, 20, None, None);
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::api::models::ResumePoint;

    #[test]
    fn home_keeps_shortcuts_close_in_small_windows() {
        assert_eq!(masthead_height(1080.0, 420.0), 56.0);
        assert_eq!(masthead_height(420.0, 800.0), 56.0);
        assert_eq!(masthead_height(650.0, 500.0), 124.0);
        assert_eq!(masthead_height(900.0, 650.0), 176.0);
    }

    #[test]
    fn the_sleeve_leaves_room_for_text_and_keeps_its_disc_inside_the_page() {
        for width in [560.0, 759.0, 760.0, 980.0, 2500.0] {
            for height in [480.0, 620.0, 900.0] {
                let rect = Rect::from_min_size(
                    pos2(32.0, 24.0),
                    vec2(width, masthead_height(width, height)),
                );
                let (disc, cover, end) = sleeve_layout(rect, true);
                assert!(rect.contains_rect(disc) && rect.contains_rect(cover));
                assert!(end - rect.left() > 280.0);
                assert!(end + 8.0 < cover.left() && cover.right() < disc.center().x);
                assert!(sleeve_layout(rect, false).2 > end);
            }
        }
    }

    #[test]
    fn quick_access_keeps_two_rows_when_four_columns_fit() {
        for width in [728.0, 960.0, 1280.0, 2560.0] {
            assert_eq!(TILES.div_ceil(tile_columns(width)), 2);
        }
        assert_eq!(tile_columns(727.0), 3);
        assert_eq!(tile_columns(480.0), 2);
        assert_eq!(tile_columns(260.0), 1);
    }

    #[test]
    fn quick_access_forgets_the_tint_after_leaving_home() {
        let ctx = egui::Context::default();
        set_hovered_tint(&ctx, Some("cover-a"));
        assert_eq!(hovered_tint(&ctx).as_deref(), Some("cover-a"));
        set_hovered_tint(&ctx, None);
        assert_eq!(hovered_tint(&ctx), None);
        set_hovered_tint(&ctx, Some("cover-b"));
        for _ in 0..2 {
            let mut output = ctx.run_ui(Default::default(), |_| {});
            output.textures_delta.clear();
        }
        assert_eq!(hovered_tint(&ctx), None);
    }

    fn show(id: &str) -> Show {
        Show {
            id: id.into(),
            uri: format!("spotify:show:{id}"),
            name: id.to_uppercase(),
            ..Show::default()
        }
    }

    fn episode(id: &str, date: &str, played: Option<u32>, finished: bool) -> Episode {
        Episode {
            id: id.into(),
            uri: format!("spotify:episode:{id}"),
            duration_ms: 3_600_000,
            release_date: Some(date.into()),
            resume_point: Some(ResumePoint {
                fully_played: finished,
                resume_position_ms: played.unwrap_or(0),
            }),
            ..Episode::default()
        }
    }

    fn ids(shelf: &[(Show, Episode, EpisodeReason)]) -> Vec<&str> {
        shelf
            .iter()
            .map(|(_, episode, _)| episode.id.as_str())
            .collect()
    }

    /// Ask for the full tile size to keep the inset cover crisp on high DPI.
    #[cfg(feature = "demo")]
    #[test]
    fn quick_access_tiles_ask_for_art_the_display_can_show() {
        let root = std::env::temp_dir().join(format!("spotifast-tiles-{}", std::process::id()));
        let mut app = App::new(
            &crate::backend::Waker::default(),
            crate::paths::AppDirs {
                config: root.join("config"),
                state: root.join("state"),
                cache: root.join("cache"),
            },
            crate::settings::Settings::default(),
            crate::app::AppOptions {
                media_controls: false,
                restore_sign_in: false,
                tray: false,
                autostart: false,
            },
        );
        crate::demo::populate(&mut app);
        // Only the Library's playlists, so the second tile is the first one.
        app.home.recently_played = Loadable::Loaded(Vec::new());
        let first = app.library.playlists.get().unwrap()[0].images.clone();
        let width = |url: Option<&str>| {
            first
                .iter()
                .find(|image| Some(image.url.as_str()) == url)
                .and_then(|image| image.width)
        };
        app.pixels_per_point = 1.0;
        assert_eq!(
            width(quick_access_tiles(&app)[1].image.as_deref()),
            Some(300)
        );
        app.pixels_per_point = 3.0;
        assert_eq!(
            width(quick_access_tiles(&app)[1].image.as_deref()),
            Some(300)
        );
        let _ = std::fs::remove_dir_all(root);
    }

    /// Home's tiles follow what was played, newest first: the playlist,
    /// album or Liked Songs a song came from, or the song itself, each once.
    /// The Library's playlists fill what history leaves, and stand in until
    /// it arrives (#942).
    #[cfg(feature = "demo")]
    #[test]
    fn quick_access_tiles_follow_what_was_played() {
        let root =
            std::env::temp_dir().join(format!("spotifast-recent-tiles-{}", std::process::id()));
        let mut app = App::new(
            &crate::backend::Waker::default(),
            crate::paths::AppDirs {
                config: root.join("config"),
                state: root.join("state"),
                cache: root.join("cache"),
            },
            crate::settings::Settings::default(),
            crate::app::AppOptions {
                media_controls: false,
                restore_sign_in: false,
                tray: false,
                autostart: false,
            },
        );
        crate::demo::populate(&mut app);
        let history = app.home.recently_played.get().unwrap().clone();
        let tiles = quick_access_tiles(&app);
        assert_eq!(tiles.len(), TILES);
        assert_eq!(
            tiles[0].page,
            Page::Playlist("pl1".into()),
            "played from it"
        );
        let song = &history[2].track;
        assert_eq!(
            tiles[1].uri.as_deref(),
            Some(song.uri.as_str()),
            "played on its own"
        );
        assert!(tiles[1].song.is_some());
        let pages: Vec<_> = tiles.iter().map(|tile| tile.page.clone()).collect();
        assert_eq!(
            pages
                .iter()
                .filter(|page| **page == Page::LikedSongs)
                .count(),
            1
        );
        let unique: std::collections::HashSet<_> = pages.iter().collect();
        assert_eq!(unique.len(), pages.len(), "each once");

        app.home.recently_played = Loadable::Loading;
        let tiles = quick_access_tiles(&app);
        assert_eq!(
            tiles[0].page,
            Page::LikedSongs,
            "the Library until history arrives"
        );
        let first = app.library.playlists.get().unwrap()[0].id.clone();
        assert_eq!(tiles[1].page, Page::Playlist(first));
        assert_eq!(tiles.len(), TILES);
        app.backend.shutdown();
        let _ = std::fs::remove_dir_all(root);
    }

    fn today() -> jiff::civil::Date {
        "2026-09-23".parse().unwrap()
    }

    #[test]
    fn episodes_to_continue_come_before_new_ones() {
        let podcasts = vec![
            (
                show("a"),
                vec![
                    episode("a-new", "2026-09-20", None, false),
                    episode("a-started", "2026-09-01", Some(600_000), false),
                    episode("a-done", "2026-08-25", Some(0), true),
                ],
            ),
            (
                show("b"),
                vec![
                    episode("b-started", "2026-09-10", Some(60_000), false),
                    episode("b-old", "2026-09-03", None, false),
                ],
            ),
            (show("c"), vec![episode("c-new", "2026-09-22", None, false)]),
        ];
        let shelf = podcast_episodes(&podcasts, |_| false, today());
        assert_eq!(ids(&shelf), ["b-started", "a-started", "c-new", "a-new"]);
        assert_eq!(shelf[1].2, EpisodeReason::Continue { left_ms: 3_000_000 });
        assert_eq!(shelf[2].2, EpisodeReason::New);
        assert_eq!(
            shelf[0].1.show.as_ref().map(|show| show.id.as_str()),
            Some("b"),
            "the episode menu can go to its podcast"
        );
    }

    #[test]
    fn only_a_recent_unstarted_newest_episode_is_new() {
        let podcasts = vec![
            (show("old"), vec![episode("old", "2026-07-01", None, false)]),
            (
                show("finished"),
                vec![episode("finished", "2026-09-20", Some(0), true)],
            ),
            (
                show("undated"),
                vec![episode("undated", "2026", None, false)],
            ),
            (
                show("second"),
                vec![
                    episode("second-done", "2026-09-21", Some(0), true),
                    episode("second-new", "2026-09-20", None, false),
                ],
            ),
        ];
        assert!(podcast_episodes(&podcasts, |_| false, today()).is_empty());
    }

    #[test]
    fn skipped_shows_leave_the_shelf_and_it_stays_bounded() {
        let podcasts: Vec<_> = (0..20)
            .map(|index| {
                let id = format!("s{index}");
                let started = episode(&format!("{id}-e"), "2026-09-01", Some(1), false);
                (show(&id), vec![started])
            })
            .collect();
        let shelf = podcast_episodes(&podcasts, |show| show.id == "s0", today());
        assert_eq!(shelf.len(), PODCAST_CARDS);
        assert!(!ids(&shelf).contains(&"s0-e"));
    }
}
