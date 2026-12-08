@echo off
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start-local.ps1" -WithTests -SetupOnly %*
set "result=%errorlevel%"
if not "%result%"=="0" if "%AGENTFORGE_NO_PAUSE%"=="" pause
exit /b %result%
