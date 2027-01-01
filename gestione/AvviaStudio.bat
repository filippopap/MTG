@echo off
cd /d "%~dp0.."
echo 1. Desktop
echo 2. Web Standard
echo 3. Server Lite
echo 4. Server Performance
choice /c 1234 /n /m "Seleziona profilo: "
if errorlevel 4 goto performance
if errorlevel 3 goto lite
if errorlevel 2 goto web
call "%~dp0Avvia.bat"
goto :eof
:web
call "%~dp0AvviaWeb.bat"
goto :eof
:lite
set "PROFILE=server-lite"
goto server
:performance
set "PROFILE=server-performance"
:server
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0windows\server.ps1" -Action Choose -RequestedProfile %PROFILE%
pause
