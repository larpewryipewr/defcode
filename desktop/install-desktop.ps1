[CmdletBinding()]
param([switch]$DesktopShortcut)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Cargo = Get-Command cargo -ErrorAction SilentlyContinue
if (-not $Cargo) { throw "Rust/Cargo is required. Install Rust stable, then rerun this script." }

Write-Host "[Helium Code] Building native desktop app..." -ForegroundColor Cyan
Push-Location $Root
try {
    cargo build --release --manifest-path desktop/Cargo.toml
    if ($LASTEXITCODE -ne 0) { throw "Cargo build failed." }
} finally { Pop-Location }

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\DefCode"
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$SourceExe = Join-Path $Root "desktop\target\release\defcode-desktop.exe"
$SourcePet = Join-Path $Root "desktop\target\release\defcode-pet.exe"
$TargetExe = Join-Path $InstallDir "DefCode.exe"
$PetExe = Join-Path $InstallDir "DefCode-Pet.exe"
Copy-Item -Force $SourceExe $TargetExe
if (Test-Path $SourcePet) { Copy-Item -Force $SourcePet $PetExe }

$Icon = Join-Path $InstallDir "helium.ico"
Copy-Item -Force (Join-Path $Root "assets\helium.ico") $Icon
$WshShell = New-Object -ComObject WScript.Shell
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
$StartShortcut = $WshShell.CreateShortcut((Join-Path $StartMenu "Helium Code.lnk"))
$StartShortcut.TargetPath = $TargetExe
$StartShortcut.WorkingDirectory = $InstallDir
$StartShortcut.Description = "Helium Code AI Desktop"
$StartShortcut.IconLocation = "$Icon,0"
$StartShortcut.Save()

$DesktopPath = [Environment]::GetFolderPath("Desktop")
$DesktopLink = $WshShell.CreateShortcut((Join-Path $DesktopPath "Helium Code.lnk"))
$DesktopLink.TargetPath = $TargetExe
$DesktopLink.WorkingDirectory = $InstallDir
$DesktopLink.Description = "Helium Code AI Desktop"
$DesktopLink.IconLocation = "$Icon,0"
$DesktopLink.Save()

if (Test-Path $PetExe) {
    $PetStart = $WshShell.CreateShortcut((Join-Path $StartMenu "Helium Code Pet.lnk"))
    $PetStart.TargetPath = $PetExe
    $PetStart.WorkingDirectory = $InstallDir
    $PetStart.Description = "Animated Helium Code desktop pet"
    $PetStart.IconLocation = "$Icon,0"
    $PetStart.Save()
    $PetDesktop = $WshShell.CreateShortcut((Join-Path $DesktopPath "Helium Code Pet.lnk"))
    $PetDesktop.TargetPath = $PetExe
    $PetDesktop.WorkingDirectory = $InstallDir
    $PetDesktop.Description = "Animated Helium Code desktop pet"
    $PetDesktop.IconLocation = "$Icon,0"
    $PetDesktop.Save()
}

Write-Host "Helium Code GUI 0.3.0.1 installed. Shortcuts created in Start Menu and Desktop. Helium Code Pet is included." -ForegroundColor Green
