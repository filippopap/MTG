@echo off
cd /d "%~dp0.."
where py >nul 2>nul
if errorlevel 1 (
    set "PYTHON=python"
) else (
    set "PYTHON=py -3"
)
echo Il supervisore verifica ogni nuovo commit pulito; non applica file non committati.
echo Se abiliti Git, i commit di origin/master saranno applicati solo dopo test e health check.
echo 1. Abilita aggiornamento Git automatico (solo fast-forward)
echo 2. Disabilita aggiornamento Git automatico
choice /c 12 /n /m "Scegli: "
if errorlevel 2 (
    %PYTHON% auto_restart.py --disable-git
) else (
    %PYTHON% auto_restart.py --enable-git
)
pause
