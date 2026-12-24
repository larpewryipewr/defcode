[CmdletBinding()]
param([switch]$Purge)
$ErrorActionPreference = "Stop"
Write-Host "This removes Helium Code Lite, Rust Full, GUI, Pet, launchers and shortcuts." -ForegroundColor Yellow
if ($Purge) { Write-Host "WARNING: settings and installed plugins will also be deleted." -ForegroundColor Red }
$answer = Read-Host "Continue? Type YES"
if ($answer -ne "YES") { Write-Host "Cancelled."; exit 0 }

$InstallDir = if ($env:DEFCODE_HOME) { $env:DEFCODE_HOME } else { Join-Path $env:LOCALAPPDATA "DefCode" }
$ProgramDir = Join-Path $env:LOCALAPPDATA "Programs\DefCode"
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$Desktop = [Environment]::GetFolderPath("Desktop")
$ConfigDir = Join-Path $env:APPDATA "DefCode"

if ($Purge) {
    foreach ($path in @($InstallDir, $ProgramDir)) {
        if ($path -and (Test-Path $path)) { Remove-Item -LiteralPath $path -Recurse -Force }
    }
} else {
    # Preserve the Rust plugin directory under LOCALAPPDATA\DefCode\plugins.
    if (Test-Path $InstallDir) {
        Get-ChildItem -LiteralPath $InstallDir -Force |
            Where-Object { $_.Name -ne "plugins" } |
            Remove-Item -Recurse -Force
    }
    if (Test-Path $ProgramDir) { Remove-Item -LiteralPath $ProgramDir -Recurse -Force }
}
foreach ($path in @(
    (Join-Path $StartMenu "Helium Code.lnk"),
    (Join-Path $StartMenu "Helium Code Pet.lnk"),
    (Join-Path $Desktop "Helium Code.lnk"),
    (Join-Path $Desktop "Helium Code Pet.lnk"),
    (Join-Path $StartMenu "DefCode.lnk"),
    (Join-Path $StartMenu "DefCode Pet.lnk"),
    (Join-Path $Desktop "DefCode.lnk"),
    (Join-Path $Desktop "DefCode Pet.lnk")
)) { if (Test-Path $path) { Remove-Item -LiteralPath $path -Force } }

$userPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($userPath) {
    $remove = @()
    foreach ($entry in ($userPath -split ";")) {
        if ($entry -and ($entry -like "*\DefCode\venv\Scripts" -or $entry -like "*\Programs\DefCode")) { $remove += $entry }
    }
    $newPath = @($userPath -split ";" | Where-Object { $_ -and $_ -notin $remove }) -join ";"
    [Environment]::SetEnvironmentVariable("Path", $newPath, "User")
}
if ($Purge -and (Test-Path $ConfigDir)) { Remove-Item -LiteralPath $ConfigDir -Recurse -Force }
Write-Host "DefCode applications removed." -ForegroundColor Green
if (-not $Purge) { Write-Host "Settings and installed Python/Rust plugins were preserved." }
