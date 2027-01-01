@echo off
cd /d "%~dp0.."
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\server.ps1" -Action Remote
if errorlevel 1 echo Operazione non riuscita. Leggi il messaggio.
pause
