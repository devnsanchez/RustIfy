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
cargo build @opts --bin RustIfy
if ($LASTEXITCODE) { throw 'Échec de compilation' }
python -B tools/prepare_msi.py $kit $wix "$work\x86_64-pc-windows-msvc\release\RustIfy.exe"
if ($LASTEXITCODE) { throw 'Échec de production ou de contrôle du MSI' }
