@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
    set "PYTHON=python"
) else (
    set "PYTHON=py -3"
)
%PYTHON% -c "import flask,waitress,pydantic,PIL; assert int(pydantic.__version__.split('.')[0]) >= 2" >nul 2>nul
if errorlevel 1 (
    echo Primo avvio: installazione delle dipendenze Web.
    %PYTHON% -m pip install --disable-pip-version-check -r requirements.txt -r requirements-web.txt
    if errorlevel 1 goto error
)
if not exist "web_dist\index.html" (
    where npm >nul 2>nul
    if errorlevel 1 goto error
    pushd frontend
    call npm ci
    if errorlevel 1 goto error
    call npm run build
    if errorlevel 1 goto error
    popd
)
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
