#requires -Version 7.0
# Compile the current revision, bundle audited runtime files, never run the client.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$root = $PWD.Path
$work = Join-Path $root 'target'
$null = [IO.Directory]::CreateDirectory($work)
$env:CARGO_TARGET_DIR = $work
$env:CARGO_PROFILE_RELEASE_LTO = 'false'
$env:CARGO_PROFILE_RELEASE_CODEGEN_UNITS = '16'
$env:CARGO_PROFILE_RELEASE_DEBUG = '0'
$env:CARGO_INCREMENTAL = '0'
$env:PYTHONUTF8 = '1'
$maps = @('-C','target-feature=+crt-static','-C','link-arg=/PDBALTPATH:%_PDB%')
foreach ($prefix in @($env:USERPROFILE,$env:LOCALAPPDATA,$env:CARGO_HOME,$root)) {
    if (!$prefix) { continue }
    foreach ($form in @($prefix,$prefix.Replace('\','/'),("\\?\" + $prefix))) {
        $maps += "--remap-path-prefix=$form=/rustify"
    }
}
$env:CARGO_ENCODED_RUSTFLAGS = $maps -join [char]31
$kit = Join-Path $work 'licenses.zip'
$wix = Join-Path $work 'wix.nupkg'
Invoke-WebRequest -Uri 'https://github.com/devnsanchez/RustIfy/releases/download/dependencies-windows-1/RustIfy-dependencies-x86_64-pc-windows-msvc.zip' -OutFile $kit -MaximumRetryCount 3
Invoke-WebRequest -Uri 'https://api.nuget.org/v3-flatcontainer/wix/5.0.2/wix.5.0.2.nupkg' -OutFile $wix -MaximumRetryCount 3
# prepare_msi.read_kit verifies the archive SHA before opening it.
python -B -c "import sys; sys.path.insert(0,'tools'); import prepare_msi as m; m.write_file(m.ROOT / 'target/runtime',m.DLL,m.read_kit(m.ROOT / 'target/licenses.zip')[m.DLL])"
if ($LASTEXITCODE) { throw 'Kit de dépendances incorrect' }
$env:PATH = "$work\runtime;$env:PATH"
$opts = @('--locked','--release','--target','x86_64-pc-windows-msvc')
cargo test @opts --test suite_update -- --test-threads=1
if ($LASTEXITCODE) { throw 'Échec des tests de mise à jour' }
# Strictly headless. Temporary fixtures and loopback OAuth, no native account.
$privacyTests = @(
    'private_lyrics_',
    'private_profile_reset_',
    'auth::tests::',
    'credentials::tests::sign_out_deletes_the_sealed_copy_too',
    'credentials::tests::dpapi_seals_for_this_user_and_this_key_only',
    'credentials::tests::migration_requires_read_back_before_removing_original',
    'credentials::tests::late_write_after_signout_cannot_recreate_grant',
    'credentials::tests::failed_native_deletion_remains_revoked_across_restart',
    'credentials::tests::queued_deletion_cannot_erase_a_new_authorization',
    'credentials::tests::failed_migration_keeps_original_and_reports_warning_then_can_retry',
    'app::tests::a_playlist_page_asked_for_before_sign_out_is_not_taken',
    'app::tests::remote_playback_reports_the_device_kind_for_its_icon',
    'app::tests::a_late_play_search_never_overrides_a_newer_choice',
    'app::tests::sign_out_resets_period_caches_and_rejects_in_flight_answers'
)
cargo test @opts --lib -- @privacyTests --test-threads=1
if ($LASTEXITCODE) { throw 'Échec des tests de connexion, de confidentialité ou de lecture' }
cargo build @opts --bin RustIfy
if ($LASTEXITCODE) { throw 'Échec de compilation' }
python -B tools/prepare_msi.py $kit $wix "$work\x86_64-pc-windows-msvc\release\RustIfy.exe"
if ($LASTEXITCODE) { throw 'Échec de production ou de contrôle du MSI' }
