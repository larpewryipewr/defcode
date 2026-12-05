@echo off
rem DefCode release installer for Windows (cmd).
rem Usage: get-defcode.bat [gui^|full^|lite]
rem Runs get-defcode.ps1 (next to this file, or downloaded from GitHub) with PowerShell.
setlocal
set "EDITION=%~1"
set "PS1=%~dp0get-defcode.ps1"
if not exist "%PS1%" (
    set "PS1=%TEMP%\get-defcode.ps1"
    echo Downloading get-defcode.ps1 ...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://raw.githubusercontent.com/larpewryipewr/defcode/main/get-defcode.ps1' -OutFile '%TEMP%\get-defcode.ps1'"
    if errorlevel 1 (
        echo Could not download get-defcode.ps1.
        exit /b 1
    )
)
if "%EDITION%"=="" (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%"
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%PS1%" -Edition %EDITION%
)
exit /b %ERRORLEVEL%
