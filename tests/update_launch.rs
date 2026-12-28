use std::process::Command;

/// Local builds reject the upstream update protocol before using a profile.
#[test]
fn rustify_rejects_update_receipts() {
    for flags in [
        [
            "--update-receipt",
            "/missing/.spotifast-update-0000000000000000/handoff.json",
        ],
        [
            "--update-error",
            "The update could not start. The previous version has been restored.",
        ],
    ] {
        let output = Command::new(env!("CARGO_BIN_EXE_RustIfy"))
            .args(flags)
            .arg("--version")
            .output()
            .unwrap();
        assert_eq!(output.status.code(), Some(2), "{flags:?}: {output:?}");
        assert!(String::from_utf8_lossy(&output.stderr).contains(flags[0]));
    }
}

#[test]
fn rustify_refuses_update_jobs_without_touching_the_profile() {
    let scratch = std::env::temp_dir().join(format!(
        "spotifast-apply-update-{:016x}",
        rand::random::<u64>()
    ));
    std::fs::create_dir(&scratch).unwrap();
    let output = Command::new(env!("CARGO_BIN_EXE_RustIfy"))
        .arg("--apply-update")
        .arg(scratch.join("missing-job.json"))
        .env("HOME", &scratch)
        .env("XDG_CONFIG_HOME", scratch.join("config"))
        .env("XDG_STATE_HOME", scratch.join("state"))
        .env("XDG_CACHE_HOME", scratch.join("cache"))
        .env("XDG_DATA_HOME", scratch.join("data"))
        .env("APPDATA", scratch.join("appdata"))
        .env("LOCALAPPDATA", scratch.join("localappdata"))
        .output()
        .unwrap();
    let left = std::fs::read_dir(&scratch).unwrap().count();
    std::fs::remove_dir_all(&scratch).unwrap();
    assert_eq!(output.status.code(), Some(2), "{output:?}");
    assert!(String::from_utf8_lossy(&output.stderr).contains("--apply-update"));
    assert_eq!(left, 0, "the helper must not start the app");
}
