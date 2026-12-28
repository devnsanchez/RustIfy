#requires -Version 7.0
# Run in a new PowerShell process. This only builds a DLL, without installing it.
param([ValidateRange(1,32)][int]$Jobs = 5)
$ErrorActionPreference = 'Stop'
if (Get-Process cargo,rustc -ErrorAction SilentlyContinue) { throw 'Compilation déjà en cours.' }
$src = Join-Path $PSScriptRoot 'projectM'
$out = Join-Path $PSScriptRoot 'build'
if (!(Test-Path -LiteralPath "$src\CMakeLists.txt")) { throw 'Sources de projectM introuvables.' }
$find = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $find -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Visual Studio Build Tools x64 requis.' }
& "$vs\Common7\Tools\Launch-VsDevShell.ps1" -Arch amd64 -HostArch amd64 -SkipAutomaticLocation | Out-Null
$tools = "$vs\Common7\IDE\CommonExtensions\Microsoft\CMake"
$env:PATH = "$tools\CMake\bin;$tools\Ninja;$env:PATH"
$env:CMAKE_TOOLCHAIN_FILE = $null
$env:VCPKG_DISABLE_METRICS = '1'
$opts = @(
    '-DCMAKE_BUILD_TYPE=Release', '-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded',
    '-DCMAKE_DISABLE_FIND_PACKAGE_Git=ON', '-DFETCHCONTENT_FULLY_DISCONNECTED=ON',
    '-DENABLE_SYSTEM_PROJECTM_EVAL=OFF', '-DENABLE_SYSTEM_GLM=OFF',
    '-DENABLE_PLAYLIST=OFF', '-DENABLE_SDL_UI=OFF', '-DBUILD_TESTING=OFF',
    '-DBUILD_DOCS=OFF', '-DBUILD_SHARED_LIBS=ON', '-DENABLE_CXX_INTERFACE=OFF',
    '-DCMAKE_SHARED_LINKER_FLAGS=/Brepro /INCREMENTAL:NO /PDBALTPATH:%_PDB%',
    '-DPROJECTM_VCS_VERSION=ffb109857b9d31d71eef7df44f6e34b5a788e556-RustIfy'
)
cmake -S $src -B $out -G Ninja @opts
if ($LASTEXITCODE) { throw 'Configuration de projectM interrompue.' }
cmake --build $out --config Release --target projectM --parallel $Jobs
if ($LASTEXITCODE) { throw 'Échec de compilation de projectM.' }
$dll = Join-Path $out 'src\libprojectM\projectM-4.dll'
"projectM-4.dll SHA-256 " + (Get-FileHash -LiteralPath $dll -Algorithm SHA256).Hash
