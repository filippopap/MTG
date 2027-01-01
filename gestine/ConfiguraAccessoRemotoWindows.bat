@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\ConfiguraAccessoRemotoWindows.bat" %*
exit /b %errorlevel%
