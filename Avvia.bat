@echo off
cd /d "%~dp0"
where py >nul 2>nul
if not errorlevel 1 (
    py -3 mtg_studio.py
) else (
    python mtg_studio.py
)
if errorlevel 1 (
    echo.
    echo Errore di avvio. Verifica di avere Python 3.10 o successivo installato.
    pause
)
