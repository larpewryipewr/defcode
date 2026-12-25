# Helium Code installer for Windows PowerShell 5.1+ and PowerShell 7+.
[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$culture = if ($env:LC_ALL) { $env:LC_ALL } elseif ($env:LANG) { $env:LANG } else { (Get-Culture).Name }
$lang = if ($culture -match "^ru") { "ru" } elseif ($culture -match "^nl") { "nl" } elseif ($culture -match "^de") { "de" } elseif ($culture -match "^es") { "es" } elseif ($culture -match "^fr") { "fr" } else { "en" }
$nextLabel = @{en="Next steps:";ru="Следующие шаги:";nl="Volgende stappen:";de="Nächste Schritte:";es="Siguientes pasos:";fr="Étapes suivantes :"}[$lang]
$doneLabel = @{en="Helium Code Lite 0.3.0.1 installed successfully.";ru="Helium Code Lite 0.3.0.1 успешно установлен.";nl="Helium Code Lite 0.3.0.1 is succesvol geïnstalleerd.";de="Helium Code Lite 0.3.0.1 wurde erfolgreich installiert.";es="Helium Code Lite 0.3.0.1 se instaló correctamente.";fr="Helium Code Lite 0.3.0.1 installé avec succès."}[$lang]
$RepoArchive = "https://github.com/larpewryipewr/defcode/archive/refs/heads/main.zip"
$InstallDir = if ($env:DEFCODE_HOME) { $env:DEFCODE_HOME } else { Join-Path $env:LOCALAPPDATA "DefCode" }
$VenvDir = Join-Path $InstallDir "venv"
$ScriptsDir = Join-Path $VenvDir "Scripts"

function Write-Info([string]$Message) {
    Write-Host "[Helium Code] $Message" -ForegroundColor Cyan
}

function Find-Python {
    $launcher = Get-Command "py.exe" -ErrorAction SilentlyContinue
    if ($launcher) {
        foreach ($version in @("-3.13", "-3.12", "-3.11", "-3")) {
            try {
                $output = & $launcher.Source $version -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
                if ($LASTEXITCODE -eq 0 -and $output) {
                    $parts = "$output".Trim().Split(".")
                    if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 11) {
                        return @{ Exe = $launcher.Source; Args = @($version) }
                    }
                }
            } catch {}
        }
    }

    foreach ($name in @("python.exe", "python3.exe")) {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) {
            try {
                $output = & $command.Source -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
                if ($LASTEXITCODE -eq 0 -and $output) {
                    $parts = "$output".Trim().Split(".")
                    if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 11) {
                        return @{ Exe = $command.Source; Args = @() }
                    }
                }
            } catch {}
        }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    throw "Python 3.11 or newer was not found. Install Python from https://www.python.org/downloads/windows/ and run install.ps1 again."
}

$tempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("defcode-install-" + [guid]::NewGuid().ToString("N"))
$sourceDir = $null
try {
    $localSource = $PSScriptRoot
    if ($localSource -and (Test-Path (Join-Path $localSource "pyproject.toml"))) {
        $sourceDir = $localSource
        Write-Info "Using local source: $sourceDir"
    } else {
        New-Item -ItemType Directory -Path $tempDir -Force | Out-Null
        $archive = Join-Path $tempDir "defcode.zip"
        Write-Info "Downloading Helium Code from GitHub..."
        Invoke-WebRequest -Uri $RepoArchive -OutFile $archive -UseBasicParsing
        Expand-Archive -Path $archive -DestinationPath $tempDir -Force
        $source = Get-ChildItem -Path $tempDir -Directory | Where-Object {
            Test-Path (Join-Path $_.FullName "pyproject.toml")
        } | Select-Object -First 1
        if (-not $source) {
            throw "The downloaded archive does not contain pyproject.toml."
        }
        $sourceDir = $source.FullName
    }

    if (-not (Test-Path $InstallDir)) {
        New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
    }

    $venvPython = Join-Path $ScriptsDir "python.exe"
    if (-not (Test-Path $venvPython)) {
        Write-Info "Creating virtual environment..."
        & $python.Exe @($python.Args) -m venv $VenvDir
        if ($LASTEXITCODE -ne 0) { throw "Could not create the Python virtual environment." }
    }

    Write-Info "Installing Helium Code..."
    & $venvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip." }
    & $venvPython -m pip install $sourceDir
    if ($LASTEXITCODE -ne 0) { throw "Could not install Helium Code." }

    # Add the virtual environment's Scripts directory to the current user's PATH.
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $pathEntries = @()
    if ($userPath) { $pathEntries = $userPath -split ";" | Where-Object { $_ } }
    $alreadyPresent = $false
    foreach ($entry in $pathEntries) {
        if ([string]::Equals($entry.TrimEnd([char]92), $ScriptsDir.TrimEnd([char]92), [StringComparison]::OrdinalIgnoreCase)) {
            $alreadyPresent = $true
            break
        }
    }
    if (-not $alreadyPresent) {
        $newUserPath = (@($pathEntries) + $ScriptsDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
    }
    if (($env:Path -split ";") -notcontains $ScriptsDir) {
        $env:Path = "$ScriptsDir;$env:Path"
    }

    Write-Info $doneLabel
    Write-Host ""
    Write-Host $nextLabel -ForegroundColor Green
    Write-Host "  defcode setup"
    Write-Host "  defcode doctor"
    Write-Host ""
    Write-Host "The user PATH has been updated. Reopen terminals to use Helium Code there."
    $videoLabel = @{en="For video attachments, install FFmpeg separately.";ru="Для обработки видео отдельно установи FFmpeg.";nl="Installeer FFmpeg apart voor videoverwerking.";de="Installiere FFmpeg separat für die Videoverarbeitung.";es="Instala FFmpeg por separado para procesar vídeos.";fr="Installez FFmpeg séparément pour traiter les vidéos."}[$lang]
    $rustLabel = @{en="Helium Code Full Rust CLI: .\rust.ps1 (Git, Rust/Cargo and Helium Code Lite engine required).";ru="Helium Code Full Rust CLI: .\rust.ps1 (нужны Git, Rust/Cargo и Helium Code Lite engine).";nl="Helium Code Full Rust CLI: .\rust.ps1 (Git, Rust/Cargo en Helium Code Lite engine vereist).";de="Helium Code Full Rust CLI: .\rust.ps1 (Git, Rust/Cargo und Helium Code Lite engine erforderlich).";es="Helium Code Full Rust CLI: .\rust.ps1 (requiere Git, Rust/Cargo y Helium Code Lite engine).";fr="Helium Code Full Rust CLI : .\rust.ps1 (Git, Rust/Cargo et Helium Code Lite engine requis)."}[$lang]
    $guiLabel = @{en="Desktop GUI + Pet: .\rustapp.ps1 (Rust/Cargo required).";ru="Desktop GUI + Pet: .\rustapp.ps1 (нужен Rust/Cargo).";nl="Desktop GUI + Pet: .\rustapp.ps1 (Rust/Cargo vereist).";de="Desktop GUI + Pet: .\rustapp.ps1 (Rust/Cargo erforderlich).";es="Desktop GUI + Pet: .\rustapp.ps1 (requiere Rust/Cargo).";fr="Desktop GUI + Pet : .\rustapp.ps1 (Rust/Cargo requis)."}[$lang]
    Write-Host $videoLabel
    Write-Host $rustLabel
    Write-Host $guiLabel
    & (Join-Path $ScriptsDir "defcode.exe") --version
} finally {
    if (Test-Path $tempDir) {
        Remove-Item -Path $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
