[CmdletBinding()]
param([switch]$DesktopShortcut)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Cargo = Get-Command cargo -ErrorAction SilentlyContinue
if (-not $Cargo) { throw "Rust/Cargo is required. Install Rust stable, then rerun this script." }

Write-Host "[DefCode] Building native desktop app..." -ForegroundColor Cyan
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

$WshShell = New-Object -ComObject WScript.Shell
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
$StartShortcut = $WshShell.CreateShortcut((Join-Path $StartMenu "DefCode.lnk"))
$StartShortcut.TargetPath = $TargetExe
$StartShortcut.WorkingDirectory = $InstallDir
$StartShortcut.Description = "DefCode AI Desktop"
$StartShortcut.Save()

$DesktopPath = [Environment]::GetFolderPath("Desktop")
$DesktopLink = $WshShell.CreateShortcut((Join-Path $DesktopPath "DefCode.lnk"))
$DesktopLink.TargetPath = $TargetExe
$DesktopLink.WorkingDirectory = $InstallDir
$DesktopLink.Description = "DefCode AI Desktop"
$DesktopLink.Save()

if (Test-Path $PetExe) {
    $PetStart = $WshShell.CreateShortcut((Join-Path $StartMenu "DefCode Pet.lnk"))
    $PetStart.TargetPath = $PetExe
    $PetStart.WorkingDirectory = $InstallDir
    $PetStart.Description = "Animated DefCode desktop pet"
    $PetStart.Save()
    $PetDesktop = $WshShell.CreateShortcut((Join-Path $DesktopPath "DefCode Pet.lnk"))
    $PetDesktop.TargetPath = $PetExe
    $PetDesktop.WorkingDirectory = $InstallDir
    $PetDesktop.Description = "Animated DefCode desktop pet"
    $PetDesktop.Save()
}

Write-Host "DefCode GUI 0.1.9 installed. Shortcuts created in Start Menu and Desktop. DefCode Pet is included." -ForegroundColor Green
