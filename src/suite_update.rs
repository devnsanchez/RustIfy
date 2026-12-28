//! Windows updates use RustIfy's own public releases. RustPilot independently
//! checks the release, MSI and checksums before requesting confirmation.
//! This channel never consumes a staged Spotifast download or a Spotify token.
use crate::updates::{Release, VERSION};
use anyhow::{Context, Result, ensure};
use serde::Deserialize;

pub const AVAILABLE: bool = cfg!(all(target_os = "windows", target_arch = "x86_64"));
pub const REPOSITORY: &str = "https://github.com/devnsanchez/RustIfy";
pub const RELEASES: &str = "https://github.com/devnsanchez/RustIfy/releases";
const API: &str = "https://api.github.com/repos/devnsanchez/RustIfy";

#[derive(Deserialize)]
struct Published {
    tag_name: String,
    prerelease: bool,
    draft: bool,
    assets: Vec<Asset>,
}

#[derive(Deserialize)]
struct Asset {
    name: String,
    browser_download_url: String,
    size: u64,
}

fn version(text: &str) -> Option<[u32; 3]> {
    let mut parts = text.split('.');
    let mut numbers = [0u32; 3];
    for number in &mut numbers {
        let part = parts.next()?;
        *number = part.parse().ok()?;
        if number.to_string() != part {
            return None;
        }
    }
    parts.next().is_none().then_some(numbers)
}

impl Published {
    fn offer(self, current: &str) -> Result<Option<Release>> {
        ensure!(
            !self.draft && !self.prerelease,
            "Unpublished GitHub release"
        );
        let tag = self.tag_name;
        let next = tag.strip_prefix('v').context("Invalid release tag")?;
        if version(next).context("Invalid release tag")?
            <= version(current).context("Invalid version")?
        {
            return Ok(None);
        }
        let msi = format!("RustIfy-{tag}-x86_64-pc-windows-msvc.msi");
        for name in [msi.as_str(), "checksums.txt"] {
            let mut matching = self.assets.iter().filter(|a| a.name == name);
            let asset = matching.next().context("Incomplete Windows release")?;
            ensure!(
                matching.next().is_none()
                    && asset.size > 0
                    && asset.browser_download_url == format!("{RELEASES}/download/{tag}/{name}"),
                "Invalid Windows release"
            );
        }
        Ok(Some(Release {
            version: next.to_owned(),
            url: format!("{RELEASES}/tag/{tag}"),
            published_at: None,
        }))
    }
}

pub fn owns(release: &Release) -> bool {
    version(&release.version).is_some()
        && release.url == format!("{RELEASES}/tag/v{}", release.version)
}

/// No releases is a normal initial state. Distinguish it from a missing
/// repository or an API error so a manual check never invents success.
pub async fn check(client: reqwest::Client) -> Result<Option<Release>> {
    let request = |url: String| {
        client
            .get(url)
            .header(
                reqwest::header::USER_AGENT,
                concat!("RustIfy/", env!("CARGO_PKG_VERSION")),
            )
            .header(reqwest::header::ACCEPT, "application/vnd.github+json")
            .timeout(std::time::Duration::from_secs(15))
    };
    let response = request(format!("{API}/releases/latest")).send().await?;
    if response.status() == reqwest::StatusCode::NOT_FOUND {
        let info: serde_json::Value = request(API.to_owned())
            .send()
            .await?
            .error_for_status()?
            .json()
            .await?;
        ensure!(
            info["full_name"] == "devnsanchez/RustIfy",
            "Unknown repository"
        );
        return Ok(None);
    }
    response
        .error_for_status()?
        .json::<Published>()
        .await?
        .offer(VERSION)
}

#[cfg(windows)]
fn resolve(
    local: Option<&std::path::Path>,
    home: Option<&std::path::Path>,
    exists: impl Fn(&std::path::Path) -> bool,
) -> Option<std::path::PathBuf> {
    [
        local.map(|p| p.join(r"Programs\RustApps\RustPilot\rustpilot.exe")),
        home.map(|p| p.join(r".cargo\bin\rustpilot.exe")),
    ]
    .into_iter()
    .flatten()
    .find(|path| path.is_absolute() && exists(path))
}

#[cfg(windows)]
fn opened(success: bool, output: &[u8]) -> bool {
    success
        && serde_json::from_slice::<serde_json::Value>(output)
            .is_ok_and(|value| value["opened"] == true)
}

/// This function is called only after an explicit request in the update
/// dialog. Never use PATH, arguments from a release or unattended batch mode.
#[cfg(all(windows, not(test)))]
pub fn open_assistant() -> bool {
    use std::{
        os::windows::process::CommandExt,
        path::Path,
        process::{Command, Stdio},
    };
    let Some(pilot) = resolve(
        std::env::var_os("LOCALAPPDATA").as_deref().map(Path::new),
        std::env::var_os("USERPROFILE").as_deref().map(Path::new),
        Path::is_file,
    ) else {
        return false;
    };
    Command::new(pilot)
        .args(["update", "rustify"])
        .env_remove("RUSTPILOT_BATCH_V1")
        .env_remove("RUSTPILOT_UPDATE_STARTUP")
        .env_remove("RUSTPILOT_CLOSED_ONLY")
        .creation_flags(0x08000000)
        .stdin(Stdio::null())
        .stderr(Stdio::null())
        .output()
        .is_ok_and(|o| opened(o.status.success(), &o.stdout))
}

/// An accepted upgrade targets this instance, never an old process with a
/// recycled PID. The marker contains no command line or installation path.
#[cfg(windows)]
fn close_marker(bytes: &[u8], pid: u32, started: u64, now: u64) -> bool {
    if bytes.len() > 1024 {
        return false;
    }
    let Ok(value) = serde_json::from_slice::<serde_json::Value>(bytes) else {
        return false;
    };
    value["app"] == "rustify"
        && value["pid"] == pid
        && value["updated"]
            .as_u64()
            .is_some_and(|t| started <= t && t <= now && now - t <= 30)
}

#[cfg(all(windows, not(test)))]
pub struct CloseMonitor {
    path: Option<std::path::PathBuf>,
    started: u64,
    next: std::time::Instant,
}

#[cfg(all(windows, not(test)))]
impl CloseMonitor {
    fn now() -> u64 {
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs()
    }

    pub fn new() -> Self {
        let path = std::env::var_os("LOCALAPPDATA")
            .map(std::path::PathBuf::from)
            .filter(|root| root.is_absolute())
            .map(|root| {
                root.join(r"RustPilot\Updates\rustify")
                    .join(format!("close-{}.json", std::process::id()))
            });
        Self {
            path,
            started: Self::now(),
            next: std::time::Instant::now(),
        }
    }

    pub fn requested(&mut self, ctx: &egui::Context) -> bool {
        use std::io::Read;
        let Some(path) = self.path.as_deref() else {
            return false;
        };
        let now = std::time::Instant::now();
        if self.next > now {
            ctx.request_repaint_after(self.next - now);
            return false;
        }
        let delay = std::time::Duration::from_secs(2);
        self.next = now + delay;
        ctx.request_repaint_after(delay);
        let Ok(file) = std::fs::File::open(path) else {
            return false;
        };
        let mut bytes = vec![];
        file.take(1025).read_to_end(&mut bytes).is_ok()
            && close_marker(&bytes, std::process::id(), self.started, Self::now())
    }
}

#[cfg(any(not(windows), test))]
pub fn open_assistant() -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;
    #[cfg(windows)]
    #[test]
    fn prefer_rustapps_and_require_an_opened_reply() {
        use std::path::Path;
        let local = Some(Path::new(r"C:\User Test\AppData\Local"));
        let home = Some(Path::new(r"C:\User Test"));
        assert_eq!(
            resolve(local, home, |_| true).unwrap(),
            Path::new(r"C:\User Test\AppData\Local\Programs\RustApps\RustPilot\rustpilot.exe")
        );
        assert_eq!(
            resolve(None, home, |_| true).unwrap(),
            Path::new(r"C:\User Test\.cargo\bin\rustpilot.exe")
        );
        assert!(resolve(Some(Path::new("relative")), None, |_| true).is_none());
        assert!(resolve(local, home, |_| false).is_none());
        let ok = br#"{"opened":true}"#;
        assert!(opened(true, ok));
        assert!(!opened(false, ok));
        assert!(!opened(true, br#"{"opened":"true"}"#));
    }

    #[cfg(windows)]
    #[test]
    fn close_only_with_a_fresh_request_for_this_session() {
        let marker = br#"{"app":"rustify","pid":42,"updated":90}"#;
        assert!(close_marker(marker, 42, 80, 120));
        assert!(!close_marker(marker, 42, 80, 121));
        assert!(!close_marker(marker, 42, 80, 89));
        assert!(!close_marker(marker, 42, 91, 91));
        assert!(!close_marker(marker, 43, 80, 90));
        assert!(!close_marker(
            br#"{"app":"luma","pid":42,"updated":90}"#,
            42,
            80,
            90
        ));
        assert!(!close_marker(&[b' '; 1025], 42, 80, 90));
    }

    fn sample() -> Published {
        let tag = "v0.20.0";
        let names = [
            "RustIfy-v0.20.0-x86_64-pc-windows-msvc.msi",
            "checksums.txt",
        ];
        Published {
            tag_name: tag.into(),
            prerelease: false,
            draft: false,
            assets: names
                .into_iter()
                .map(|name| Asset {
                    name: name.into(),
                    size: 45,
                    browser_download_url: format!("{RELEASES}/download/{tag}/{name}"),
                })
                .collect(),
        }
    }
    #[test]
    fn only_a_new_complete_rustify_msi_is_offered() {
        let release = sample().offer("0.9.9").unwrap().unwrap();
        assert!(owns(&release));
        assert_eq!(
            release.url,
            "https://github.com/devnsanchez/RustIfy/releases/tag/v0.20.0"
        );
        for old in ["0.20.0", "0.20.1", "1.0.0"] {
            assert!(sample().offer(old).unwrap().is_none());
        }
        for tag in [
            "v0.21.0-beta",
            "v0.3.0/../x",
            "v2",
            "v+1.0.0",
            "v1.02.0",
            "0.21.0",
        ] {
            let mut r = sample();
            r.tag_name = tag.into();
            assert!(r.offer("0.1.0").is_err());
        }
    }
    #[test]
    fn reject_other_publishers_preview_and_incomplete_releases() {
        let mut r = sample();
        r.assets[0].browser_download_url = r.assets[0]
            .browser_download_url
            .replace("devnsanchez/RustIfy", "crmne/spotifast");
        assert!(r.offer("0.1.0").is_err());
        let mut r = sample();
        r.prerelease = true;
        assert!(r.offer("0.1.0").is_err());
        let mut r = sample();
        r.assets.pop();
        assert!(r.offer("0.1.0").is_err());
        let mut r = sample();
        r.assets[0].name = "portable.zip".into();
        assert!(r.offer("0.1.0").is_err());
        let mut r = sample();
        r.assets[1].size = 0;
        assert!(r.offer("0.1.0").is_err());
    }
}
