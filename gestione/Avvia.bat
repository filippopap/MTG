@echo off
cd /d "%~dp0.."
where py >nul 2>nul
if errorlevel 1 (
    set "PYTHON=python"
) else (
    set "PYTHON=py -3"
)
%PYTHON% -c "from PIL import Image, ImageTk" >nul 2>nul
if errorlevel 1 (
    echo Primo avvio: installazione di Pillow per le anteprime ad alta qualita.
    %PYTHON% -m pip install --disable-pip-version-check -r requirements.txt
    if errorlevel 1 echo Installazione non riuscita. L'app si avviera in qualita base.
)
%PYTHON% mtg_studio.py
if errorlevel 1 (
    echo.
    echo Errore di avvio. Verifica di avere Python 3.10 o successivo installato.
    pause
)
