@echo off
cd /d "%~dp0.."
where py >nul 2>nul
if errorlevel 1 (set "PYTHON=python") else (set "PYTHON=py -3")
%PYTHON% -m pip install "playwright>=1.50,<2"
if errorlevel 1 goto end
%PYTHON% -m playwright install chromium
:end
pause
