@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "INSTALLER=%SCRIPT_DIR%install.ps1"

where powershell.exe >nul 2>nul
if errorlevel 1 (
    echo Helium Code installer requires Windows PowerShell.
    exit /b 1
)

if not exist "%INSTALLER%" (
    echo install.ps1 was not found.
    echo Download the Helium Code repository or use install.ps1 directly.
    exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%INSTALLER%" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" exit /b %EXIT_CODE%

rem install.ps1 detects the Windows system language and prints localized instructions.
exit /b 0
