//! Minimal declarations for the projectM 4 C ABI. The shared library can be
//! rebuilt or replaced without rebuilding the player. projectM uses GLAD and
//! resolves OpenGL functions itself when the current context is ready.

use std::ffi::{c_char, c_int, c_uint, c_void};

pub(super) type Handle = *mut c_void;
pub(super) const STEREO: c_int = 2;
type Failure = unsafe extern "C" fn(*const c_char, *const c_char, *mut c_void);

#[cfg_attr(windows, link(name = "projectM-4", kind = "raw-dylib"))]
#[cfg_attr(not(windows), link(name = "projectM-4"))]
unsafe extern "C" {
    pub(super) fn projectm_create() -> Handle;
    pub(super) fn projectm_destroy(handle: Handle);
    pub(super) fn projectm_set_preset_switch_failed_event_callback(
        handle: Handle,
        callback: Option<Failure>,
        context: *mut c_void,
    );
    pub(super) fn projectm_set_texture_search_paths(
        handle: Handle,
        paths: *mut *const c_char,
        count: usize,
    );
    pub(super) fn projectm_set_preset_duration(handle: Handle, seconds: f64);
    pub(super) fn projectm_set_easter_egg(handle: Handle, value: f32);
    pub(super) fn projectm_set_soft_cut_duration(handle: Handle, seconds: f64);
    pub(super) fn projectm_set_hard_cut_enabled(handle: Handle, enabled: bool);
    pub(super) fn projectm_set_aspect_correction(handle: Handle, enabled: bool);
    pub(super) fn projectm_set_mesh_size(handle: Handle, width: usize, height: usize);
    pub(super) fn projectm_set_fps(handle: Handle, fps: i32);
    pub(super) fn projectm_load_preset_file(handle: Handle, path: *const c_char, smooth: bool);
    pub(super) fn projectm_pcm_add_float(
        handle: Handle,
        samples: *const f32,
        count: c_uint,
        channels: c_int,
    );
    pub(super) fn projectm_opengl_render_frame(handle: Handle);
    pub(super) fn projectm_opengl_render_frame_fbo(handle: Handle, framebuffer: u32);
    pub(super) fn projectm_set_window_size(handle: Handle, width: usize, height: usize);
}
