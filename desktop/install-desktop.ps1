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
$TargetExe = Join-Path $InstallDir "DefCode.exe"
Copy-Item -Force $SourceExe $TargetExe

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

Write-Host "DefCode Desktop installed. Shortcuts created in Start Menu and Desktop." -ForegroundColor Green
