@echo off
cd /d "%~dp0.."
where py >nul 2>nul
if errorlevel 1 (
    set "PYTHON=python"
) else (
    set "PYTHON=py -3"
)
if not exist ".git" (
    echo Il supervisore verificato richiede un repository Git.
    echo Usa il checkout Git: la build viene generata soltanto durante la verifica di una release.
    goto error
)
echo Verifica delle release con Python, Git, Node.js/npm e Chromium.
echo Il primo avvio puo richiedere diversi minuti.
echo Le fasi, i tempi e gli eventuali errori sono mostrati in questa finestra.
echo.
echo Avvio MTG Deck Studio Web. Lascia aperta questa finestra.
echo Sul PC apri http://127.0.0.1:8000
echo Negli altri dispositivi usa l'indirizzo LAN indicato dal server.
%PYTHON% auto_restart.py --mode lan
if errorlevel 1 goto error
goto end
:error
echo.
echo Errore di avvio. Verifica Python, le dipendenze e la porta 8000.
pause
:end
