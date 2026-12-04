@echo off
setlocal
set "SCRIPT_DIR=%~dp0"
set "INSTALLER=%SCRIPT_DIR%install.ps1"

where powershell.exe >nul 2>nul
if errorlevel 1 (
    echo DefCode installer requires Windows PowerShell.
    exit /b 1
)

if not exist "%INSTALLER%" (
    echo install.ps1 was not found.
    echo Download the DefCode repository or use install.ps1 directly.
    exit /b 1
)

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%INSTALLER%" %*
set "EXIT_CODE=%ERRORLEVEL%"
if not "%EXIT_CODE%"=="0" (
    echo.
    echo DefCode installation failed. See the error message above.
    exit /b %EXIT_CODE%
)
echo.
echo DefCode 0.1.6 Python engine installed.
echo Optional Rust UI: run installrust.ps1 in PowerShell after installing Git and Rust/Cargo.
exit /b 0
