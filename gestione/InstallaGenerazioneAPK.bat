@echo off
cd /d "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\android-setup.ps1"
set "RC=%errorlevel%"
if not "%RC%"=="0" echo Installazione Android non riuscita. Leggi il messaggio.
pause
exit /b %RC%
