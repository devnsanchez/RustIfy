#requires -Version 7.0
# Run in a separate pwsh process. No installation, signing or upload.
param(
    [ValidateRange(1,32)][int]$Jobs = 5,
    [switch]$TestOnly,
    [switch]$RebuildSkins,
    [ValidatePattern('^share(-[a-zA-Z0-9_-]+)?$')][string]$WorkName = ('share-' + [guid]::NewGuid().ToString('N').Substring(0,8)),
    [switch]$ReuseFrozen,
    [ValidatePattern('^[0-9a-f]{40}$')][string]$Revision,
    [string]$ProjectMCheckout
)
$ErrorActionPreference = 'Stop'
if ($ReuseFrozen -and ($Revision -or $ProjectMCheckout -or $RebuildSkins)) { throw 'Instantané existant requis.' }
if ($Revision -and $RebuildSkins) { throw "Ne pas régénérer les ressources d’une révision figée." }
if (Get-Process cargo,rustc -ErrorAction SilentlyContinue) { throw 'Compilation déjà en cours.' }
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$root = $PWD.Path
$work = Join-Path $root "target\$WorkName"
$env:CARGO_HOME = Join-Path $env:LOCALAPPDATA 'RustIfy\cargo'
$env:CARGO_NET_OFFLINE = 'true'
$env:PYTHONUTF8 = '1'
$env:RUST_LOG = $null
$env:CARGO_TARGET_DIR = Join-Path $work 'cargo'
$env:CARGO_BUILD_JOBS = "$Jobs"
$env:CARGO_PROFILE_RELEASE_LTO = 'false'
$env:CARGO_PROFILE_RELEASE_CODEGEN_UNITS = '16'
$env:CARGO_PROFILE_RELEASE_DEBUG = '0'
$env:CARGO_INCREMENTAL = '0'
$maps = @('-C','target-feature=+crt-static','-C','link-arg=/PDBALTPATH:%_PDB%')
foreach ($prefix in @($env:USERPROFILE,$env:LOCALAPPDATA,$env:CARGO_HOME,$root)) {
    if (!$prefix) { throw 'Préfixe de compilation non défini' }
    foreach ($form in @($prefix,$prefix.Replace('\','/'),("\\?\" + $prefix))) {
        $maps += "--remap-path-prefix=$form=/rustify"
    }
}
$env:CARGO_ENCODED_RUSTFLAGS = $maps -join [char]31
$env:RUSTFLAGS = $null
$opts = @('--frozen','--release','--target','x86_64-pc-windows-msvc')
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'MSVC introuvable' }
& "$vs\Common7\Tools\Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
if ($RebuildSkins) {
    if (Test-Path -LiteralPath $work) { throw 'Dossier de travail déjà utilisé.' }
    $env:CARGO_TARGET_DIR = Join-Path $root 'target\skin-tools'
    foreach ($generator in 'default_skin','ribbon_skin') {
        cargo run @opts --example $generator
        if ($LASTEXITCODE) { throw "Échec de $generator" }
    }
    $env:CARGO_TARGET_DIR = Join-Path $work 'cargo'
}
$freeze = @($work)
$freeze += '--local'
if ($Revision) { $freeze += @('--revision', $Revision) }
if ($ProjectMCheckout) { $freeze += @('--checkout', $ProjectMCheckout) }
if ($ReuseFrozen) { $freeze += '--check' }
python -B tools\freeze_build.py @freeze
if ($LASTEXITCODE) { throw 'Échec de préparation des sources' }
pwsh -NoProfile -File "$work\source\Rebuild-projectM.ps1" -Jobs $Jobs
if ($LASTEXITCODE) { throw 'Compilation de la DLL interrompue' }
$native = "$work\source\build\src\libprojectM"
$env:PATH = "$native;$env:PATH"
Push-Location -LiteralPath "$work\frozen"
try {
    cargo fmt --all -- --check
    if ($LASTEXITCODE) { throw 'Formatage des sources à vérifier' }
    cargo metadata --frozen --format-version 1 --filter-platform x86_64-pc-windows-msvc > "$work\metadata.json"
    if ($LASTEXITCODE) { throw 'Impossible de relire le graphe des composants' }
    cargo test @opts --test branding --test localization --test packaging_icons --test packaging_macos -- --skip the_command_reports_the_local_brand_and_uses_no_upstream_updates
    if ($LASTEXITCODE) { throw 'Échec des tests sans interface' }
    if (!$TestOnly) {
        cargo build @opts --message-format=json-render-diagnostics > "$work\artifacts.jsonl"
        if ($LASTEXITCODE) { throw 'Échec de compilation de production' }
    }
} finally { Pop-Location }
python -B tools\freeze_build.py $work --check
if ($LASTEXITCODE) { throw 'Fichiers modifiés pendant la compilation' }
if (!$TestOnly) {
    $out = Join-Path $env:CARGO_TARGET_DIR 'x86_64-pc-windows-msvc\release'
    $digest = (Get-FileHash -LiteralPath "$out\RustIfy.exe" -Algorithm SHA256).Hash
    Copy-Item -LiteralPath "$native\projectM-4.dll" -Destination $out
    "Compilation isolée dans target\$WorkName\cargo\x86_64-pc-windows-msvc\release"
}
