<#
.SYNOPSIS
    Installs a DefCode release build on Windows.
.DESCRIPTION
    Downloads the Windows .exe of the chosen edition from the latest GitHub release, installs it
    under %LOCALAPPDATA%\Programs\DefCode and adds that folder to your user PATH.
      gui   DefCode GUI  (command: defcode-desktop, plus defcode-pet and a Start Menu shortcut)
      full  DefCode Full (Rust terminal client, command: defcode-rs)
      lite  DefCode Lite (Python engine, command: defcode)
.EXAMPLE
    .\get-defcode.ps1 -Edition gui
.EXAMPLE
    & ([scriptblock]::Create((irm https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.ps1))) -Edition lite
#>
param(
    [ValidateSet('gui', 'full', 'lite', '')]
    [string]$Edition = '',
    [string]$Version = $env:DEFCODE_VERSION,
    [string]$InstallDir = $(if ($env:DEFCODE_INSTALL_DIR) { $env:DEFCODE_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA 'Programs\DefCode' })
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch { }
$Repo = 'larpewryipewr/defcode'

if (-not $Edition) {
    Write-Host 'Which DefCode edition do you want to install?'
    Write-Host '  1) GUI   - native desktop app'
    Write-Host '  2) Full  - Rust terminal client'
    Write-Host '  3) Lite  - Python engine / CLI'
    $choice = Read-Host 'Choose 1-3 [3]'
    switch ($choice) { '1' { $Edition = 'gui' } '2' { $Edition = 'full' } default { $Edition = 'lite' } }
}

switch ($Edition) {
    'gui'  { $Label = 'GUI';  $TagPattern = '^v[0-9][0-9.]*-gui$';  $Suffix = '-gui';  $Files = @{ 'DefCode-GUI-Windows.exe' = 'defcode-desktop.exe'; 'DefCode-Pet-Windows.exe' = 'defcode-pet.exe' } }
    'full' { $Label = 'Full'; $TagPattern = '^v[0-9][0-9.]*-rust$'; $Suffix = '-rust'; $Files = @{ 'DefCode-Full-Windows.exe' = 'defcode-rs.exe' } }
    'lite' { $Label = 'Lite'; $TagPattern = '^v[0-9][0-9.]*$';      $Suffix = '';      $Files = @{ 'DefCode-Lite-Windows.exe' = 'defcode.exe' } }
}

if ($Version) {
    $Version = $Version.TrimStart('v')
} else {
    # The Atom feed is used instead of the REST API: it is not subject to the anonymous API rate limit.
    $feed = (Invoke-WebRequest -Uri "https://github.com/$Repo/releases.atom" -UseBasicParsing).Content
    $tags = [regex]::Matches($feed, 'releases/tag/([^"<]+)') | ForEach-Object { $_.Groups[1].Value }
    $latestTag = $tags | Where-Object { ($_ -match $TagPattern) -or ($_ -match '^v0\.2\.[0-9]+$') } | Select-Object -First 1
    if (-not $latestTag) { throw "Could not find a published DefCode $Label release." }
    $Version = ($latestTag -replace '^v', '') -replace '-(gui|rust)$', ''
}
if ($Version -match '^0\.2\.') { $Suffix = "" }
$Tag = "v$Version$Suffix"
Write-Host "Installing DefCode $Label $Version ($Tag) to $InstallDir"

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
foreach ($asset in $Files.Keys) {
    $target = Join-Path $InstallDir $Files[$asset]
    $tmp = "$target.download"
    Write-Host "Downloading $asset ..."
    Invoke-WebRequest -Uri "https://github.com/$Repo/releases/download/$Tag/$asset" -OutFile $tmp -UseBasicParsing
    Move-Item -Force -Path $tmp -Destination $target
}

# Add the install folder to the user PATH (no admin rights needed).
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
$entries = @()
if ($userPath) { $entries = $userPath -split ';' | Where-Object { $_ } }
if ($entries -notcontains $InstallDir) {
    [Environment]::SetEnvironmentVariable('Path', (($entries + $InstallDir) -join ';'), 'User')
    Write-Host "Added $InstallDir to your user PATH (open a new terminal to use it)."
}

if ($Edition -eq 'gui') {
    $shortcutDir = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
    if (Test-Path $shortcutDir) {
        $shell = New-Object -ComObject WScript.Shell
        $link = $shell.CreateShortcut((Join-Path $shortcutDir 'DefCode GUI.lnk'))
        $link.TargetPath = Join-Path $InstallDir 'defcode-desktop.exe'
        $link.WorkingDirectory = $InstallDir
        $link.Save()
        Write-Host 'Created Start Menu shortcut "DefCode GUI".'
    }
}

Write-Host "Done. DefCode $Label $Version is installed."
if ($Edition -ne 'lite') {
    Write-Host "Note: DefCode $Label uses the DefCode Lite engine for AI requests. Install it with: .\get-defcode.ps1 -Edition lite"
}
Write-Host 'Windows SmartScreen may warn about the unsigned .exe: choose "More info" > "Run anyway".'
