# Build and install Helium Code Full Rust Terminal UI on Windows.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"

# Detect Windows UI language and pass it to the Rust frontend.
$UiCulture = [Globalization.CultureInfo]::CurrentUICulture.Name
$UiLang = if ($UiCulture -match "^ru") { "ru" } elseif ($UiCulture -match "^nl") { "nl" } elseif ($UiCulture -match "^de") { "de" } elseif ($UiCulture -match "^es") { "es" } elseif ($UiCulture -match "^fr") { "fr" } else { "en" }
$env:DEFCODE_LANG = $UiLang
[Environment]::SetEnvironmentVariable("DEFCODE_LANG", $UiLang, "User")
$RepoUrl = "https://github.com/larpewryipewr/defcode.git"
$InstallHome = if ($env:DEFCODE_HOME) { $env:DEFCODE_HOME } else { Join-Path $env:LOCALAPPDATA "DefCode" }
$BinDir = Join-Path $env:LOCALAPPDATA "Programs\DefCode"
$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("defcode-rust-" + [guid]::NewGuid().ToString("N"))

try {
    if (-not (Get-Command cargo.exe -ErrorAction SilentlyContinue)) {
        throw "Rust/Cargo was not found. Install Rust from https://www.rust-lang.org/tools/install and retry."
    }

    $SourceDir = $PSScriptRoot
    if (-not (Test-Path (Join-Path $SourceDir "rust\Cargo.toml"))) {
        if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) {
            throw "Git is required to download Helium Code source."
        }
        New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
        & git.exe clone --depth 1 $RepoUrl (Join-Path $TempDir "defcode")
        if ($LASTEXITCODE -ne 0) { throw "Could not clone Helium Code." }
        $SourceDir = Join-Path $TempDir "defcode"
    }

    $Engine = Join-Path $InstallHome "venv\Scripts\defcode.exe"
    if (-not (Test-Path $Engine)) {
        $PythonInstaller = Join-Path $SourceDir "install.ps1"
        if (Test-Path $PythonInstaller) {
            Write-Host "[Helium Code] Installing the Python engine first..." -ForegroundColor Cyan
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $PythonInstaller
            if ($LASTEXITCODE -ne 0) { throw "Could not install the Python engine." }
        }
    }

    Push-Location (Join-Path $SourceDir "rust")
    try {
        & cargo.exe build --release
        if ($LASTEXITCODE -ne 0) { throw "Cargo build failed." }
    } finally {
        Pop-Location
    }

    New-Item -ItemType Directory -Path $BinDir -Force | Out-Null
    $Binary = Join-Path $SourceDir "rust\target\release\defcode-rs.exe"
    Copy-Item -Path $Binary -Destination (Join-Path $BinDir "defcode-rs.exe") -Force
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $Entries = @()
    if ($UserPath) { $Entries = $UserPath -split ";" | Where-Object { $_ } }
    if ($Entries -notcontains $BinDir) {
        [Environment]::SetEnvironmentVariable("Path", ((@($Entries) + $BinDir) -join ";"), "User")
    }
    if (Test-Path $Engine) {
        [Environment]::SetEnvironmentVariable("DEFCODE_ENGINE", $Engine, "User")
        $env:DEFCODE_ENGINE = $Engine
    }
    $env:Path = "$BinDir;$env:Path"
    Write-Host "[Helium Code] Rust terminal UI 0.3.0.1 installed." -ForegroundColor Green
    Write-Host "Run: defcode-rs"
    Write-Host "The Python Helium Code engine is required for AI requests."
} finally {
    if (Test-Path $TempDir) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
