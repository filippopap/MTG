@echo off
rem Compatibility: moved to gestione.
call "%~dp0..\gestione\StatoServerWindows.bat" %*
exit /b %errorlevel%
