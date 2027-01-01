@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\CambiaProfiloServerWindows.bat" %*
exit /b %errorlevel%
