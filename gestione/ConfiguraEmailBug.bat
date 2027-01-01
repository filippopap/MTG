@echo off
cd /d "%~dp0.."
set "DATA=%LOCALAPPDATA%\MTGDeckStudio"
if defined MTG_DATA_DIR set "DATA=%MTG_DATA_DIR%"
echo Configura la casella Gmail privata per le segnalazioni bug.
echo Genera prima una password per app Google: https://myaccount.google.com/apppasswords
if exist "%DATA%\server-venv\Scripts\python.exe" (
    "%DATA%\server-venv\Scripts\python.exe" -m gestione.configure_bug_mail --data-dir "%DATA%"
) else (
    where py >nul 2>nul
    if errorlevel 1 (
        python -m gestione.configure_bug_mail --data-dir "%DATA%"
    ) else (
        py -3 -m gestione.configure_bug_mail --data-dir "%DATA%"
    )
)
set "RC=%errorlevel%"
if not "%RC%"=="0" echo Configurazione non riuscita.
pause
exit /b %RC%
