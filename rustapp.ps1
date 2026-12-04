[CmdletBinding()]
param()
$ErrorActionPreference = "Stop"
$Script = Join-Path $PSScriptRoot "desktop\install-desktop.ps1"
if (-not (Test-Path $Script)) { throw "desktop\install-desktop.ps1 was not found." }
& $Script
if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
